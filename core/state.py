"""state.json: what the page reads (plan sections 1.6 and 1.10).

Built by code from leads.json (states, counts, funnel; see core/leads.py) and from the local snapshot
(first name, pet, message history). No Redshift, no model.

Since piece 3a it also holds the plan: each lead's next step and queued message, the approval queue
and what the guardrails blocked, from the ledger (core/ledger.py) through core/planner.evaluate.
Since piece 3b a message also says what the user did with it (approved, edited, rejected, waiting
for a rewrite), and `memory` holds the entries of the shop's memory file (core/memory.py).

Rules kept here:
- Every record carries `origin`. Leads, real events, the funnel and the task counts are "real" (from
  the snapshot). The agent's messages and anything the ledger decides are "simulated" or "typed";
  they sit in their own keys (`plan`, `queue`, `simulated`, a lead's `shown_state`) and never change
  a real count.
- Personal data in the page: owner first name, pet name and breed, and message text. Never a last
  name, phone or email: they are not selected, and phone numbers and email addresses inside message
  text are masked (`mask`).
- Time: the page's clock counts minutes from Monday 00:00 (shop time) of the week of the as-of date.
  `clock.now_min` is the as-of time on that scale; every event has `at_min` on the same scale.
- The file is real customer data: it is written to data/<shop>/ with owner-only permissions.
"""
import hashlib
import json
import os
import re
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from core import guardrails
from core.content import render
from core.memory import FILE_NAME as MEMORY_FILE
from core.model import MODEL as MODEL_NAME
from core.leads import CLOSED_STATES, LEAD_SOURCES, MESSAGE_CODES, OPEN_STATES, WAIT_AFTER_SHOP_CONTACT_DAYS
from core.shop import Shop

_WRITE = threading.Lock()     # see write_state

ORIGIN_REAL = "real"
STATE_LABELS = {
    "not_contacted": "Not contacted",
    "contacted_no_reply": "Contacted, no reply",
    "replied_not_booked": "Replied, not booked",
    "booked": "Booked",
    "declined": "Not interested",
    "opted_out": "Opted out",
    "handed_off": "Handed off",
}
PLAN_LABELS = {
    "queued": "Draft waiting for your approval",
    "due": "Due now, not queued yet (run: python -m runtime plan)",
    "scheduled": "Next step planned, not due yet",
    "blocked": "No message: blocked by a guardrail",
    "rejected": "You rejected the last draft",
    "ended": "Follow-up ended",
    "finished": "No step left in the playbook",
}
TALK_LABELS = {          # how a conversation ended (core/conversation.py, core/simulator.py)
    "booked": "Booked", "handed_off": "Handed off to a person", "opted_out": "Opted out", "declined": "Not interested",
    "link_sent": "Booking link sent", "went_quiet": "The customer went quiet", "no_reply": "No reply",
    "needs_you": "Goes straight to you: the status or a tag stops the agent",        # piece T3
}
CHANNEL_LABELS = {"call": "call", "text": "text", "email": "email"}
CONSENT_LABELS = {
    "explicit": "Can be texted (consent recorded)",
    "flag_only": "Can be texted (allowed, no consent record)",
    "none": "Cannot be texted",
}
ABANDON_LABELS = {
    "basic_info": "basic info", "personal_info": "personal info", "prepay": "prepayment",
    "select_groomer": "choosing a groomer", "select_pet": "choosing a pet",
    "select_service": "choosing a service", "select_time": "choosing a time",
}
MAX_MESSAGES = 40          # per lead, newest kept
MAX_TEXT = 1200            # characters per message

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<!\w)\+?\(?\d(?:[\s().-]{0,2}\d){9,14}(?!\w)")      # 10 to 15 digits, with the usual separators


def mask(text):
    """Message text for the page: email addresses and phone numbers are replaced."""
    if not text:
        return ""
    text = _EMAIL.sub("[email]", text)
    text = _PHONE.sub("[phone]", text)
    return text[:MAX_TEXT] + ("…" if len(text) > MAX_TEXT else "")


def state_path(shop: Shop) -> Path:
    return shop.snapshot_path.parent / "state.json"


def leads_path(shop: Shop) -> Path:
    return shop.snapshot_path.parent / "leads.json"


def _is_code(m, name):
    return all(m[k] == v for k, v in MESSAGE_CODES[name].items())


def message_kind(m):
    """inbound, staff_text (written by the shop's staff) or auto_text (sent by a MoeGo automation)."""
    if _is_code(m, "inbound"):
        return "inbound"
    if _is_code(m, "staff_written_text"):
        return "staff_text"
    return "auto_text"


def message_state(m) -> tuple:
    """(word, sentence) for what stands with a timed message, for the page (piece 3b)."""
    reason = m["reason"] or ""
    if m["status"] == "draft":
        return (("rewrite", "You asked for a rewrite. The agent writes a new draft, which then waits for your approval again")
                if m.get("rewrite_requested") else ("draft", "Draft waiting for your approval"))
    if m["status"] == "approved":
        return "approved", "Approved. Not delivered yet: `simulate` hands it to the simulated customer; nothing is ever sent"
    if m["status"] == "delivered":
        return "delivered", ("Delivered to the simulated customer: the call was not answered" if m.get("outcome") == "no_answer"
                             else "Delivered to the simulated customer. Nothing was sent")
    if m["status"] == "rejected":
        if reason.startswith("guardrail:"):
            return "withdrawn", "Withdrawn: a guardrail blocks this message"
        if reason.startswith("rewritten:"):
            return "rewritten", "Replaced by a rewrite"
        return "rejected", "Rejected by you"
    return m["status"], m["status"].capitalize()


def schedule_state(schedule, bookings, briefs, clock_time) -> dict:
    """The Schedule page's data (piece 4): local bookings and the computed open slots.

    schedule = core.slots.page_view(...); bookings = Ledger.bookings(); briefs = {customer_id:
    (first name, pet name)} of the task's leads. Local bookings are simulated or typed, never real;
    the shop's real appointments appear only as a count per day (`real_services`).
    """
    out = dict(schedule or {"available": False, "why": "not computed"})
    staff = out.pop("staff_names", {})
    services = {s["key"]: s["name"] for s in out.get("services", [])}
    for s in out.get("staff", []):
        s["first_name"] = mask(s["first_name"])
    rows = []
    for b in bookings or ():
        who, cid = staff.get(str(b["staff_id"]), {}), b["customer_id"]
        first_name, pet = briefs.get(cid, ("", "")) if cid is not None else ("", "")
        day = datetime.strptime(b["day"], "%Y-%m-%d")
        rows.append({
            "id": b["id"], "status": b["status"], "origin": b["origin"], "day": b["day"],
            "day_label": f"{day.strftime('%a %b')} {day.day}", "start_min": b["start_min"], "end_min": b["end_min"],
            "start": f"{b['start_min'] // 60:02d}:{b['start_min'] % 60:02d}", "end": f"{b['end_min'] // 60:02d}:{b['end_min'] % 60:02d}",
            "at": clock_time(b["start_at"]), "staff_id": b["staff_id"], "staff_first_name": mask(who.get("first_name", "")),
            "staff_role": who.get("role", ""), "service_key": b["service_key"],
            "service_name": services.get(b["service_key"], b["service_key"]),
            "lead_id": f"c{cid}" if cid is not None else None, "first_name": mask(first_name), "pet": mask(pet),
            "source": mask(b["source"]), "slot_verified": bool(b["slot_verified"]),
        })
    out["bookings"] = rows
    out["booked"] = sum(r["status"] == "booked" for r in rows)
    return out


def build_state(shop: Shop, monitor: dict, con: sqlite3.Connection, plan=None, content=None, actions=None, memory=None,
                schedule=None, bookings=None, tags=None, tag_labels=None, tag_summary=None, talks=None, chats=None,
                groomers=None, tag_needs=None, statuses=None, status_labels=None, held=None, proposals=None,
                ranks=None, changes=None) -> dict:
    """monitor = the dict in leads.json; con = the snapshot (read-only).

    plan = core.planner.evaluate(...) and content = the shop content it used; without them the
    state has no planned steps and an empty queue.
    actions = Ledger.actions(): what the user did with each message. memory = core.memory.load(shop).
    schedule = core.slots.page_view(...) and bookings = Ledger.bookings(): the Schedule page (piece 4).
    talks = {customer_id: Ledger.talk row}, chats = Ledger.conversation_log(), groomers = {"groomer_1":
    first name}: the conversations (piece 7b). Their rows are simulated or typed, never real.
    """
    talks, chats, groomers = talks or {}, chats or {}, groomers or {}
    from core import priority, tags as shop_tags
    # Piece T4: ranks = core.priority.evaluate(...). `position` is a lead's place in the working order.
    ranks = ranks or {}
    positions = {cid: i + 1 for i, cid in enumerate(sorted((c for c, e in ranks.items() if "shown" in e),
                                                           key=lambda c: priority.sort_key(ranks, c)))}

    def page_priority(cid):
        """None = not ranked because the lead is closed. `ranked: False` = outside the ranking, with why.
        Else the band from real rows, and `shown` when a simulated or typed conversation gives another view."""
        entry = ranks.get(cid)
        if not entry:
            return None
        if "excluded" in entry:
            return {"ranked": False, "excluded": entry["excluded"], "label": entry["excluded_label"],
                    "needs_you": entry["excluded"] != "opted_out"}
        view = lambda r, origin: {"band": r["band"], "band_label": r["band_label"], "rule": r["rule"],
                                  "backed_by": r["backed_by"], "backed_label": priority.BACKED_LABELS[r["backed_by"]],
                                  "reason": mask(r["reason"]), "origin": origin}
        return {"ranked": True, **view(entry["priority"], ORIGIN_REAL), "position": positions[cid],
                "shown": view(entry["shown"], entry["shown_origin"]) if entry["shown_origin"] != ORIGIN_REAL else None}
    by_message = {}
    for a in actions or ():
        by_message.setdefault(a["message_id"], []).append(a)
    con.row_factory = sqlite3.Row
    tz = ZoneInfo(shop.timezone)
    as_of_utc = datetime.strptime(monitor["as_of_utc"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    as_of = as_of_utc.astimezone(tz)
    monday = (as_of - timedelta(days=as_of.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)

    def minutes(dt):
        # wall-clock minutes from that Monday 00:00, so a time of day reads the same on the page
        return int((dt.replace(tzinfo=None) - monday.replace(tzinfo=None)).total_seconds() // 60)

    def clock_time(epoch):
        local = datetime.fromtimestamp(epoch, tz)
        return {"at_min": minutes(local), "at_local": local.strftime("%Y-%m-%d %H:%M")}

    decisions = plan["leads"] if plan else {}
    queue, asks = [], []
    worked = [x for x in monitor["leads"] if x.get("in_task", x["worked"])]      # the task's leads: open ones and closed ones
    ids = [x["customer_id"] for x in worked]
    marks = ",".join("?" * len(ids)) or "NULL"
    names = {r["customer_id"]: r["first_name"] for r in con.execute(
        f"SELECT customer_id, first_name FROM customers WHERE customer_id IN ({marks})", ids)}
    pets = {}
    for r in con.execute(f"SELECT customer_id, pet_name, breed FROM pets WHERE customer_id IN ({marks}) "
                         f"AND (status = 1 OR status IS NULL) ORDER BY id", ids):
        pets.setdefault(r["customer_id"], []).append({"name": (r["pet_name"] or "").strip(), "breed": (r["breed"] or "").strip()})
    msgs = {}
    for r in con.execute(f"SELECT customer_id, type, method, source, target_type, create_time, message_text "
                         f"FROM messages WHERE customer_id IN ({marks}) ORDER BY create_time", ids):
        msgs.setdefault(r["customer_id"], []).append(r)

    leads = []
    for x in worked:
        cid = x["customer_id"]
        created = datetime.strptime(x["created_local"], "%Y-%m-%d %H:%M")
        created_ts = created.replace(tzinfo=tz).timestamp()
        events = [{"at_min": minutes(created), "at_local": x["created_local"], "kind": "created",
                   "channel": None, "text": "", "origin": ORIGIN_REAL}]
        mine = [m for m in msgs.get(cid, []) if m["create_time"] >= created_ts - 300][-MAX_MESSAGES:]
        for m in mine:
            when = datetime.fromtimestamp(m["create_time"], tz)
            events.append({"at_min": minutes(when), "at_local": when.strftime("%Y-%m-%d %H:%M"),
                           "kind": message_kind(m), "channel": "text" if m["method"] == 1 else "other",
                           "text": mask(m["message_text"]), "origin": ORIGIN_REAL})
        events.sort(key=lambda e: e["at_min"])
        my_pets = [p for p in pets.get(cid, []) if p["name"]]
        first_name = ((names.get(cid) or "").strip().split(" ")[0]) or f"Lead {cid}"
        d = decisions.get(cid)
        lead_plan = None
        if d:
            step = content.step(d["step"]) if d["step"] else None
            lead_plan = {
                "status": d["status"], "status_label": PLAN_LABELS[d["status"]],
                "step": d["step"], "step_label": step.label if step else d["step"], "channel": d["channel"],
                "due": clock_time(d["due_at"]) if d["due_at"] else None,
                "send": clock_time(d["send_at"]) if d["send_at"] else None,
                "is_due": d["due_at"] is not None and d["due_at"] <= d["now"],
                "blocked": [{**b.as_dict(), "label": guardrails.label(b)} for b in d["blocks"]],
                "message": None,
            }
            m = d["message"]
            if m:
                fill = lambda t: mask(render(t, shop, first_name if names.get(cid) else "", my_pets[0]["name"] if my_pets else ""))
                acts = by_message.get(m["id"], [])
                word, sentence = message_state(m)
                lead_plan["status_label"] = sentence if d["status"] in ("queued", "rejected") else lead_plan["status_label"]
                lead_plan["message"] = {
                    # Piece 3b: what the user did with it. `state` is one word for the page: draft, rewrite
                    # (a draft waiting for a rewrite), approved, rejected, withdrawn (by a guardrail), rewritten.
                    "state": word, "state_label": sentence,
                    "awaiting_rewrite": bool(m.get("rewrite_requested")), "edited": m.get("original_text") is not None,
                    "original_text": fill(m["original_text"]) if m.get("original_text") is not None else None,
                    "note": mask(acts[-1]["note"]) if acts else "",
                    # Piece 5: the model's one-line reason (or why it asks the owner), and what the model may
                    # still do with this draft: "first" (it has the placeholder wording), "rewrite" or "".
                    "agent_note": mask(m.get("agent_note") or ""),
                    "can_write": ("" if m["status"] != "draft" else "rewrite" if m.get("rewrite_requested")
                                  else "first" if m["written_by"] == "template" else ""),
                    # A draft a guardrail blocks now: it cannot be approved, and `plan` withdraws it at its next run.
                    "blocked": lead_plan["blocked"] if m["status"] in ("draft", "approved") else [],
                    "actions": [{"action": a["action"], "actor": a["actor"], "origin": a["origin"],
                                 "at": clock_time(a["at"]), "note": mask(a["note"])} for a in acts],
                    "id": m["id"], "status": m["status"], "origin": m["origin"], "step": m["step"],
                    "step_label": lead_plan["step_label"], "channel": m["channel"], "consent_tier": m["consent_tier"],
                    "consent_label": CONSENT_LABELS.get(m["consent_tier"], ""), "written_by": m["written_by"],
                    "text": fill(m["text"]),
                    "send": clock_time(m["send_at"]), "reason": m["reason"],
                }
                if m["status"] == "draft":
                    queue.append({**lead_plan["message"], "lead_id": f"c{cid}", "first_name": first_name,
                                  "pet": my_pets[0]["name"] if my_pets else ""})
        shown = d["state"] if d else x["state"]
        # Piece 7b: the conversation log of this lead, names filled in locally and masked. Each row keeps its
        # origin (simulated or typed); the real history stays in `events`.
        said = []
        for r in chats.get(cid, ()):
            text = r["text"]
            for placeholder, name in groomers.items():
                text = text.replace("{" + placeholder + "}", name)
            said.append({"id": r["id"], **clock_time(r["at"]), "sender": r["sender"], "kind": r["kind"], "channel": r["channel"],
                         "text": mask(render(text, shop, first_name if names.get(cid) else "", my_pets[0]["name"] if my_pets else "")),
                         "origin": r["origin"], "action": r["action"], "timed_message_id": r["timed_message_id"]})
        t = talks.get(cid)
        persona = json.loads(t["persona"]) if t and t["persona"] else None
        talk = None if not t else {
            "status": t["status"], "outcome": t["outcome"], "outcome_label": TALK_LABELS.get(t["outcome"], t["outcome"]),
            "paused": bool(t.get("paused")), "simulated": persona is not None,
            # The simulated customer's attitude, for the user only: the Growth Agent never sees the persona.
            "attitude": mask(persona.get("label") or persona.get("attitude") or "") if persona else "",
            "turns": sum(1 for r in said if r["sender"] == "customer"),
        }
        # Piece T3: what only the user can decide for this lead (docs/tag-change-plan.md, changes B and G).
        #   stop     a "do not contact" tag: the user confirms it (the lead is then suppressed) or says it is not one
        #   status   angry, an open complaint or a tag with the rule hand_off: the lead goes straight to the user
        #   reply    a reply the agent wrote that waits for the user (an unhappy customer)
        # Every text is masked; a held reply has its names filled in locally, like a draft.
        page_tags = shop_tags.page_tags(con, tags[cid], tag_labels or {}, tz, tag_needs) if tags and cid in tags else None
        page_status = shop_tags.page_status(con, (statuses or {}).get(cid), status_labels or {}, tz, (chats or {}).get(cid, ()))
        care, needs = (d or {}).get("care"), []
        fill_reply = lambda t: mask(render(t, shop, first_name if names.get(cid) else "", my_pets[0]["name"] if my_pets else ""))
        if care and shown in OPEN_STATES + ("handed_off",):
            said_by_id = {str(r["id"]): r for r in said}
            for p in care["stop_pending"] if shown in OPEN_STATES and not x.get("opt_out") else ():
                tag = next((t for t in page_tags or () if t["key"] == p["tag"] and t["origin"] == p["origin"]), None)
                behind = (tag or {}).get("evidence")
                if behind is None and p["note"].startswith("conversation message "):
                    row = said_by_id.get(p["note"].rsplit(" ", 1)[-1])
                    behind = {"text": row["text"], "from": "customer", "at_local": row["at_local"]} if row else None
                needs.append({"kind": "stop", "title": f"Tagged “{(tag or {}).get('label') or p['tag']}”: is it a stop request?",
                              "detail": "Nothing is drafted for this lead until you answer. Confirm: the lead joins the local "
                                        "suppression list. Not a stop request: the tag is removed and the follow-up goes on.",
                              "origin": p["origin"], "confidence": (tag or {}).get("confidence", ""), "evidence": behind})
            reason = guardrails.hand_off_reason(care)
            if reason:
                needs.append({"kind": "status", "reason": reason, "title": guardrails.REASON_LABELS[reason],
                              "detail": "The agent does not reply and drafts nothing. Clear the status in the lead's drawer once you have dealt with it.",
                              "origin": care["status_origin"] or "", "evidence": (page_status or {}).get("evidence") if reason != "tag_hand_off" else None})
        for h in held or ():
            if h["customer_id"] == cid and h["status"] == "held":
                needs.append({"kind": "reply", "id": h["id"], "title": guardrails.REASON_LABELS.get(h["why"], h["why"]),
                              "detail": "Approve delivers it to the simulated customer (or to you, typing as the customer). Nothing is sent.",
                              "origin": h["origin"], "why": h["why"], "action": h["action"], "text": fill_reply(h["text"]),
                              "evidence": None, **clock_time(h["at"])})
        asks.extend({**n, "lead_id": f"c{cid}", "first_name": first_name, "pet": my_pets[0]["name"] if my_pets else ""} for n in needs)
        leads.append({
            "id": f"c{cid}",
            "customer_id": cid,
            "origin": ORIGIN_REAL,
            "first_name": first_name,
            "pets": my_pets,
            "source": x["source"],
            "source_label": LEAD_SOURCES.get(x["source"], x["source"]),
            "created_local": x["created_local"],
            "created_min": minutes(created),
            "age_days": x["age_days"],
            "state": x["state"],
            "state_label": STATE_LABELS[x["state"]],
            "state_origin": ORIGIN_REAL,
            # The state with the ledger applied (simulated or typed outcomes). Equal to `state` until
            # a conversation changes it; the real state above is never overwritten.
            "shown_state": shown,
            "shown_state_label": STATE_LABELS[shown],
            "shown_state_origin": d["state_origin"] if d else ORIGIN_REAL,
            "is_open": shown in OPEN_STATES,
            "opt_out": {"origin": ORIGIN_REAL, "source": x["opt_out"]} if x.get("opt_out") else None,
            "plan": lead_plan,
            "consent_tier": x["consent_tier"],
            "consent_label": CONSENT_LABELS[x["consent_tier"]],
            "can_text": x["consent_tier"] != "none",
            "email_allowed": x["email_allowed"],
            "staff_texts": x["staff_texts"],
            "inbound_messages": x["inbound_messages"],
            "hours_to_first_staff_text": x["hours_to_first_staff_text"],
            "got_recovery_text": x["got_recovery_text"],
            "abandon_step": x["abandon_step"],
            "abandon_label": ABANDON_LABELS.get(x["abandon_step"], x["abandon_step"]),
            # Piece 6: the lead's tags, each with its origin, confidence and the message behind it (masked).
            # None = this lead has not been tagged yet.
            # Piece T2: each tag also carries its specifics (days, part_of_day, detail, `specifics` in words,
            # `specifics_missing`).
            "tags": page_tags,
            # Piece T2: the customer's one status, apart from the tags: {key, label, origin, open_complaint,
            # since_local, cleared, evidence}. None = unknown (the customer wrote nothing, or not tagged yet).
            "status": page_status,
            # Piece T3: this lead's "Needs you" items (see above). `has_pet`: for "No messages yet", what is known.
            "needs_you": needs,
            "has_pet": bool(x.get("has_pet")),
            # Piece T4: the lead's priority band and its one-line reason (see page_priority above). The band
            # only orders the list; nothing else reads it.
            "priority": page_priority(cid),
            "events": events,
            "talk": talk,
            "chat": said,
        })

    f, w = monitor["funnel"], monitor["open_leads"]["worked"]
    by_state = {s: sum(l["state"] == s for l in leads) for s in OPEN_STATES}
    closed = {s: sum(l["state"] == s for l in leads) for s in CLOSED_STATES}
    open_leads = [l for l in leads if l["state"] in OPEN_STATES]
    # Piece T4: drafts of ranked leads first, in the working order; inside that, oldest send time first.
    place = lambda q: positions.get(int(q["lead_id"][1:]), len(positions) + 1)
    queue.sort(key=lambda q: (place(q), q["send"]["at_min"], q["id"]))
    blocked = [l for l in leads if l["plan"] and l["plan"]["status"] == "blocked"]
    sim_changed = [l for l in leads if l["shown_state"] != l["state"]]
    statuses = {}
    for d in decisions.values():
        if d["message"]:
            statuses[d["message"]["status"]] = statuses.get(d["message"]["status"], 0) + 1
    state = {
        "shop": shop.slug,
        "shop_name": shop.name,
        "as_of": {
            "utc": monitor["as_of_utc"],
            "local": as_of.strftime("%Y-%m-%d %H:%M"),
            "label": f"{as_of.strftime('%b')} {as_of.day}, {as_of.year}, {as_of.strftime('%I:%M %p').lstrip('0')}",
            "timezone": shop.timezone,
        },
        "clock": {"week_start_local": monday.strftime("%Y-%m-%d"), "now_min": minutes(as_of)},
        "funnel": {
            "origin": ORIGIN_REAL,
            "since": monitor["definitions"]["lead_start"],
            "leads": f["leads"], "booked": f["booked"], "not_booked": f["not_booked"],
            "booked_rate": f["booked_rate"],
            "by_state": f["by_state"],
            "by_source": f["by_source"],
            # Piece T1: the channel table (core.leads.channel_table). Real rows only; counts and rates.
            "channels": f.get("channels", []),
            "not_booked_all": monitor["open_leads"]["all"]["by_state"],
        },
        "task": {
            "id": "lead",
            "origin": ORIGIN_REAL,
            "work_window_days": monitor["definitions"]["work_window_days"],
            # The shop's rule (rules.yaml: lead_follow_up), with the lead window above. The page's settings
            # dialog shows both and saves them through POST /api/rules/lead-follow-up.
            "wait_after_shop_contact_days": monitor["definitions"].get("wait_after_shop_contact_days", WAIT_AFTER_SHOP_CONTACT_DAYS),
            "waiting_for_shop_contact": sum(1 for d in (plan or {"leads": {}})["leads"].values()
                                            if d.get("waits_for_shop_contact") and d["status"] == "scheduled"),
            "worked": len(open_leads),              # open leads: the ones still to be worked
            "in_task": len(leads),                  # with the ones closed without a booking
            "by_state": by_state,
            "closed_by_state": closed,
            "state_labels": {s: STATE_LABELS[s] for s in OPEN_STATES + CLOSED_STATES},
            "can_text": sum(l["can_text"] for l in open_leads),
            "cannot_text": sum(not l["can_text"] for l in open_leads),
            "consent": w["consent"],
            "skipped": monitor["open_leads"]["skipped"],
            "median_hours_to_first_staff_text": w["median_hours_to_first_staff_text"],
        },
        "leads": leads,
        # Piece 6: where tagging stands, counts only (every lead in the snapshot, not only the task's).
        "tags": tag_summary or {"list_size": 0, "list_approved": False, "leads_tagged": 0, "leads_no_signal": 0,
                                "per_tag": {}, "proposals": []},
        # The approval queue: every draft, oldest send time first. One with `awaiting_rewrite` is not
        # waiting for the user any more: it waits for a rewrite.
        "queue": queue,
        # Piece T3: what only the user can decide, beside the drafts: "do not contact" tags to confirm, leads
        # that go straight to the user by status, and replies that wait. `held_by_status`: leads per rule.
        "needs_you": asks,
        "held_by_status": _count(b["reason"] for l in blocked for b in l["plan"]["blocked"] if b["guardrail"] == "status"),
        # Piece T4: open leads per band and per matched rule, from real rows, and the rules as the shop's
        # rules.yaml states them, each with what backs it (history or the owner's judgment). Counts only.
        "priority": {"origin": ORIGIN_REAL, **priority.summarize(ranks),
                     "rules": priority.rules_view(content.priority) if content else [],
                     "excluded_labels": priority.EXCLUDED_LABELS, "band_labels": priority.BAND_LABELS},
        # Piece 8: what the Ask panel was asked to change. A proposal changes nothing by itself; the user accepts or
        # declines it. One that names a listed setting (core/settings.py) is applied by core/changes.py on accept.
        "proposals": proposals_view(proposals, shop),
        # The accepted proposals that changed a shop file, newest first, each with whether it can be undone.
        "changes": _changes_view(shop, changes),
        # The shop's memory file (core/memory.py), newest first: the user's edits, rejection reasons and
        # comments. No customer data in it.
        "memory": {
            "file": f"shops/{shop.slug}/memory/{MEMORY_FILE}",
            "entries": [{**e, "step_label": (content.step(e["step"]).label if content and content.step(e["step"]) else e["step"])}
                        for e in reversed(memory or [])],
        },
        # Piece 4: local bookings (simulated or typed, never real) and the computed open slots.
        "schedule": schedule_state(schedule, bookings,
                                   {l["customer_id"]: (l["first_name"], l["pets"][0]["name"] if l["pets"] else "") for l in leads},
                                   clock_time),
        # Piece 5: which model writes, and the master switch for real message text. Never the API key:
        # the page asks GET /api/key, which answers only "set" and the last four characters.
        "model": {"name": MODEL_NAME, "use_message_text": shop.use_message_text,
                  "written_by": _count(q["written_by"] for q in queue),
                  "to_write": sum(1 for q in queue if q["can_write"] and not q["blocked"])},
        "playbook": [{"id": s.id, "label": s.label, "channel": s.channel, "after": s.after, "wait_minutes": s.wait_minutes}
                     for s in (content.steps if content else ())],
        "guardrails": {
            "blocked_leads": len(blocked),
            "by_guardrail": _count(g for l in blocked for g in {b["guardrail"] for b in l["plan"]["blocked"]}),
            "by_reason": _count(b["reason"] for l in blocked for b in l["plan"]["blocked"]),
        },
        # Simulated and typed outcomes, apart from the real numbers above (plan 1.6).
        "simulated": {
            "origin": "simulated",
            "plan_by_status": _count(l["plan"]["status"] for l in leads if l["plan"]),
            "messages_by_status": statuses,
            "approval": _count(l["plan"]["message"]["state"] for l in leads if l["plan"] and l["plan"]["message"]),
            "state_changes": _count(l["shown_state"] for l in sim_changed),
            "bookings": _count(b["origin"] for b in bookings or () if b["status"] == "booked"),
            # Piece 7b: conversations by how they stand, and their messages by origin. Never part of a real count.
            "conversations": _count((l["talk"]["outcome"] or "open") for l in leads if l["talk"] and l["chat"]),
            "simulated_customers": sum(1 for l in leads if l["talk"] and l["talk"]["simulated"]),
            "chat_messages": _count(r["origin"] for l in leads for r in l["chat"]),
        },
    }
    body = json.dumps(state, sort_keys=True)
    state["version"] = hashlib.sha256(body.encode()).hexdigest()[:12]
    return state


def _count(items) -> dict:
    out = {}
    for item in items:
        out[item] = out.get(item, 0) + 1
    return out


def proposals_view(rows, shop=None) -> list:
    """Piece 8: the Ask panel's proposals for the page, newest first. The text was scrubbed when it was stored.
    A proposal that names a listed setting also carries the setting's title, the new value and its group."""
    from core import changes as shop_changes
    out = []
    for r in reversed(rows or []):
        more = shop_changes.proposal_fields(shop, r) if shop is not None else {"setting": "", "applies": False}
        out.append({"id": r["id"], "kind": r["kind"], "change": mask(r["change"]), "reason": mask(r["reason"]),
                    "question": mask(r["question"]), "status": r["status"],
                    **{k: (mask(v) if isinstance(v, str) else v) for k, v in more.items()}})
    return out


def _changes_view(shop, rows) -> list:
    from core import changes as shop_changes
    return [{**c, "summary": mask(c["summary"])} for c in shop_changes.view(shop, rows)]


def write_state(shop: Shop, rebuild_leads=True) -> dict:
    """Refresh leads.json from the snapshot (unless told not to), then write state.json."""
    with _WRITE:              # one writer at a time: the server answers on threads, and a conversation may run in the background
        state = load_state(shop, rebuild_leads)[0]
        out = state_path(shop)
        tmp = out.with_suffix(".json.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump(state, fh, indent=1)
        os.replace(tmp, out)      # the page never reads a half-written file
    return state


def load_state(shop: Shop, rebuild_leads=True) -> tuple:
    """(state, monitor): what `write_state` writes and the leads.json it was built from, without writing
    state.json. Piece 8: the Ask panel's tools read their figures from these two, so an answer and the page
    cannot disagree."""
    if not shop.snapshot_path.exists():
        raise SystemExit("No snapshot yet. Run: python -m runtime snapshot")
    if rebuild_leads or not leads_path(shop).exists():
        from core import leads
        leads.monitor(shop, quiet=True)
    monitor = json.loads(leads_path(shop).read_text())
    from core import content as shop_content, ledger, memory, planner, priority, slots, tags as shop_tags
    content = shop_content.load(shop)
    led = ledger.open_ledger(shop, monitor["as_of_utc"])
    con = sqlite3.connect(f"file:{shop.snapshot_path}?mode=ro", uri=True)
    try:
        plan = planner.evaluate(monitor, led, content, ZoneInfo(shop.timezone))
        schedule = slots.page_view(shop, con, monitor["as_of_utc"], led.bookings(statuses=["booked"]))
        tag_list = shop_tags.load_list(shop)
        tag_summary = shop_tags.summary(led, tag_list["tags"] if tag_list else [])
        tag_summary["list_approved"] = bool(tag_list and tag_list["approved"])
        chats = led.conversation_log()
        groomers = {}
        if chats:                                # the staff placeholders of core/conversation.py, as first names
            from core import conversation
            inp = slots.load_inputs(con)
            groomers = {key: inp.staff[sid]["first_name"] for sid, key in conversation.groomer_names(inp).items()}
        state = build_state(shop, monitor, con, plan=plan, content=content, actions=led.actions(), memory=memory.load(shop),
                            schedule=schedule, bookings=led.bookings(), tags=led.tags(), tag_labels=shop_tags.labels(shop),
                            tag_summary=tag_summary, talks={t["customer_id"]: t for t in led.talks()}, chats=chats,
                            groomers=groomers, tag_needs=shop_tags.needs_of(tag_list["tags"] if tag_list else []),
                            statuses=led.statuses(), status_labels=shop_tags.status_labels(shop),
                            held=led.held(statuses=["held"]), proposals=led.proposals(), changes=led.changes(),
                            ranks=priority.evaluate(monitor, led, content, plan, con))
    finally:
        con.close()
        led.close()
    return state, monitor
