"""What a lead's status and tags make the agent do (docs/tag-change-plan.md, changes B, G and E; piece T3).

This module only gathers: it reads the ledger rows of one lead (its status in force, the complaint flag,
its tags with their specifics) and the shop's tag list (each tag's `action` and `rule`), and returns one
plain dict, `care`. The rules themselves are in core/guardrails.py (`status_blocks`, `hand_off_reason`,
`hold_reason`, `check_timed_quote`): they read `care` and nothing else. The model is given the same
facts as text (`model_lines`), but no rule depends on what the model does with them.

  care(led, tag_list, cid)      one lead
  cares(led, tag_list)          every lead that has a status or a tag, for the planner
  model_lines(care, ...)        the status and the tags as lines for a request (plan section 2)
  fits(day, start_min, prefer)  does an open time match a tag's days and part of the day (rule prefer_slots)
  timed_prices(...)             the catalog prices a timed message may state for this lead, or an empty set
  first_message_case(lead)      change E: which opening an honest first message has, from the record alone
  decide_stop(...)              the user's answer to a "do not contact" tag in the page's "Needs you"

A tag row counts whatever its origin: a tag from real history and a tag from a conversation both apply,
each keeps its origin, and `simulate --reset` removes only the conversation's.
"""
from datetime import date

from core import ledger

NO_SIGNAL = "no_signal"
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
PARTS = {"morning": (0, 720), "afternoon": (720, 1020), "evening": (1020, 1440)}      # minutes from midnight, shop time
STATUS_NOTES = {
    "satisfied": "",
    "neutral": "",
    "confused": "Explain plainly, one thing at a time. If you cannot answer, the hand-off rules apply.",
    "unhappy": "Do not promote anything and do not nudge. Everything you write for this customer waits for the owner's approval.",
    "angry": "This lead goes straight to the owner. Write nothing for it.",
}
FIRST_CASES = {
    "left_at_time": "left the online booking at choosing a time",
    "left_earlier": "left the online booking before choosing a time",
    "form_with_pet": "sent an intake form with a pet on it",
    "source_only": "nothing on file but the source",
}


def stop_key(row) -> str:
    """Which tag row a stop review answers: the snapshot message behind it, or its conversation note."""
    return str(row["evidence_message_id"]) if row.get("evidence_message_id") is not None else (row.get("note") or "")


def _specifics(row) -> str:
    days = [d for d in (row.get("days") or "").split(",") if d in DAYS]
    part = row.get("part_of_day") or ""
    return ", ".join([d.capitalize() for d in days] + ([part] if part in PARTS else []))


times_words = _specifics      # piece T4: a tag row's days and part of the day in words, for the priority reason line


def _care(status_rows, tag_rows, reviews, by_key) -> dict:
    row = ledger.status_in_force(status_rows)
    known = row is not None and not row["cleared_at"]
    answered = {(r["tag"], r["origin"], r["evidence"]) for r in reviews}
    tags, hand_off, pending, prefer = [], [], [], None
    no_nudge = quote = False
    for r in tag_rows or ():
        if r["tag"] == NO_SIGNAL:
            continue
        entry = by_key.get(r["tag"]) or {}
        rule = entry.get("rule") or ""
        if rule == "confirm_stop":
            if (r["tag"], r["origin"], stop_key(r)) in answered:
                continue                     # the user answered this tag row: confirmed (the suppression list) or not a stop
            pending.append({"tag": r["tag"], "origin": r["origin"], "evidence": stop_key(r),
                            "evidence_message_id": r.get("evidence_message_id"), "note": r.get("note") or ""})
        elif rule == "hand_off":
            hand_off.append(r["tag"])
        elif rule == "no_nudge":
            no_nudge = True
        elif rule == "quote_price":
            quote = True
        elif rule == "prefer_slots":
            days = [d for d in (r.get("days") or "").split(",") if d in DAYS]
            part = r.get("part_of_day") if r.get("part_of_day") in PARTS else ""
            if days or part:
                prefer = {"days": days, "part_of_day": part, "words": _specifics(r)}
        tags.append({"key": r["tag"], "label": entry.get("label") or r["tag"].replace("_", " "), "origin": r["origin"],
                     "confidence": r.get("confidence") or "", "times": _specifics(r), "detail": r.get("detail") or "",
                     "action": entry.get("action") or "", "rule": rule})
    return {"status": row["status"] if known else None, "status_origin": row["origin"] if known else None,
            "open_complaint": bool(known and row["open_complaint"]), "since": row["since"] if known else None,
            "status_note": row["note"] if known else "", "status_evidence": row["evidence_message_id"] if known else None,
            "tags": tags, "hand_off_tags": hand_off, "stop_pending": pending, "no_nudge": no_nudge,
            "quote_price": quote, "prefer": prefer}


def _by_key(tag_list) -> dict:
    return {t["key"]: t for t in ((tag_list or {}).get("tags") or [])}


def cares(led: ledger.Ledger, tag_list) -> dict:
    """{customer_id: care} for every lead that has a status row or a tag row."""
    statuses, tags, by_key = led.statuses(), led.tags(), _by_key(tag_list)
    reviews = {}
    for r in led.stop_reviews():
        reviews.setdefault(r["customer_id"], []).append(r)
    return {cid: _care(statuses.get(cid), tags.get(cid), reviews.get(cid, ()), by_key) for cid in set(statuses) | set(tags)}


def care(led: ledger.Ledger, tag_list, cid) -> dict:
    return _care(led.statuses().get(cid), led.tags().get(cid), led.stop_reviews(cid), _by_key(tag_list))


# ── what the model is told (plan section 2, rows "Write a timed message" and "Reply in a conversation") ──
def model_lines(one: dict, with_detail: bool) -> list:
    """The status and the tags as lines for a request. Labels, the fixed fields (days, part of the day),
    the short `detail` and each tag's action. with_detail: the shop's `use_message_text` switch; when it
    is off no `detail` goes to any call. Never the message behind a tag (plan 1.9). A tag with no action
    is a description only: its label is listed, with no instruction."""
    if one is None:
        return ["customer status: unknown (the customer has written nothing)", "tags: none"]
    status = one["status"]
    line = f"customer status: {status or 'unknown (the customer has written nothing)'}"
    if status:
        line += f" ({one['status_origin']})"
    if one["open_complaint"]:
        line += "; open complaint: yes"
    out = [line]
    if STATUS_NOTES.get(status):
        out.append("what the status means for you: " + STATUS_NOTES[status])
    if not one["tags"]:
        return out + ["tags: none"]
    out.append("tags (label, then what to do; a tag with no instruction is a description only):")
    for t in one["tags"]:
        bits = f"- {t['label']} ({t['confidence'] or 'no confidence'}, {t['origin']})"
        if t["times"]:
            bits += f"; times: {t['times']}"
        if t["detail"] and with_detail:
            bits += f"; note: {t['detail']}"
        if t["action"]:
            bits += f". Do: {t['action']}"
        out.append(bits)
    return out


# ── rule prefer_slots ──
def fits(day_iso, start_min, prefer) -> bool:
    """Does an open time match the tag's days and part of the day. No day listed = any day."""
    if not prefer:
        return False
    if prefer["days"] and DAYS[date.fromisoformat(day_iso).weekday()] not in prefer["days"]:
        return False
    lo, hi = PARTS.get(prefer["part_of_day"], (0, 1440))
    return lo <= start_min < hi


# ── a price in a timed message ──
def weight_on_file(con, cid):
    """The weight of the lead's one active pet, when the record holds a plain number. Else None."""
    rows = con.execute("SELECT weight FROM pets WHERE customer_id = ? AND (status = 1 OR status IS NULL)", (cid,)).fetchall()
    if len(rows) != 1:
        return None
    try:
        weight = float(str(rows[0][0] or "").lower().replace("lbs", "").replace("lb", "").strip())
    except ValueError:
        return None
    return int(weight) if 0 < weight < 400 else None


def price_lookup(catalog, one, talk, weight=None):
    """(family, weight, found) when a timed message may state a price for this lead, else None. The
    conditions (the user's decision, 2026-12-22): the lead has a tag with the rule quote_price ("asks about
    price"), and both the service family and the weight are known. The family comes from the conversation
    only: no lead record says which service is wanted. The weight is the conversation's, else the record's."""
    from core import catalog as shop_catalog
    if not one or not one.get("quote_price") or not talk or not talk.get("family"):
        return None
    weight = talk.get("weight_lbs") or weight
    if not weight:
        return None
    found = shop_catalog.get_service_prices(catalog, talk["family"], weight)
    if not found["known"] or not found["tier_known"]:
        return None
    return talk["family"], weight, found


def timed_prices(catalog, one, talk, weight=None) -> set:
    """The amounts a timed message for this lead may state: the listed price of the service that fits its
    family and weight (two near a band edge). Empty = no price may be stated."""
    found = price_lookup(catalog, one, talk, weight)
    return {float(s["price"]) for s in found[2]["services"]} if found else set()


# ── change E: the first message for a lead with no usable messages ──
def first_message_case(lead):
    """Which opening an honest first message has, from the record alone; None when the lead or the shop's
    staff already wrote something (then it is not a first message to a silent record)."""
    if lead.get("inbound_messages") or lead.get("staff_texts"):
        return None
    if lead.get("abandon_step") == "select_time":
        return "left_at_time"
    if lead.get("abandon_step"):
        return "left_earlier"
    if lead.get("source") == "if" and lead.get("has_pet"):
        return "form_with_pet"
    return "source_only"


def first_message_lines(lead, now) -> list:
    """The lines a request carries for such a lead: the case, and what the record does not hold."""
    case = first_message_case(lead)
    if case is None:
        return []
    out = ["first message to a lead with no messages on file. The record holds: " + FIRST_CASES[case] + ".",
           "Open as the shop's table \"What the first message opens with\" says for this case. State only what this card "
           "shows: no service, no price, no time they wanted, no groomer, and nothing that implies they wrote to the shop."]
    if not lead.get("has_pet"):
        out.append("No pet is on file: do not guess a pet, a breed or a size. {pet_name} will read \"your dog\".")
    return out


# ── rule confirm_stop: the user's answer in "Needs you" ──
class Refused(Exception):
    def __init__(self, why, message):
        super().__init__(message)
        self.why, self.message, self.status = why, message, 404 if why == "not_found" else 409


def decide_stop(led: ledger.Ledger, tag_list, cid, confirm: bool, actor=ledger.ACTOR_USER) -> dict:
    """The user confirms a "do not contact" tag, or says it is not a stop request. Local rows only.

    confirmed    the lead joins the local suppression list as the user's action; a reply that waits is
                 withdrawn and an open conversation ends as opted out. Waiting drafts are withdrawn by
                 the next `plan`, as for any opt-out.
    not a stop   the tag row is removed from that lead and the hold ends.
    Nothing is written to MoeGo, and a tag alone never does either of these."""
    pending = care(led, tag_list, cid)["stop_pending"]
    if not pending:
        raise Refused("not_found", "This lead has no \"do not contact\" tag waiting for your answer")
    for p in pending:
        led.add_stop_review(cid, p["tag"], p["origin"], p["evidence"], "confirmed" if confirm else "not_a_stop", actor=actor)
    if confirm:
        for h in led.held(cid, statuses=["held"]):
            led.decide_held(h["id"], "withdrawn", actor, note="the lead was opted out")
        talk = led.talk(cid)
        if talk and talk["status"] == "open":
            led.say(cid, "system", "system", "opt-out recorded", led.clock(cid, talk["updated_at"]), origin=talk["origin"],
                    action="record_opt_out")
            led.set_talk(cid, origin=talk["origin"], status="ended", outcome="opted_out")
    return {"ok": True, "decision": "confirmed" if confirm else "not_a_stop", "tags": len(pending)}


def summary(plan: dict) -> dict:
    """Counts for `plan` and the page: how many leads each status rule holds. A lead counts once per rule."""
    out = {}
    for d in plan["leads"].values():
        for reason in {b.reason for b in d["blocks"] if b.guardrail == "status"}:
            out[reason] = out.get(reason, 0) + 1
    return out
