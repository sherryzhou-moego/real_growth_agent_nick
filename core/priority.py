"""Lead priority: three bands from fixed rules, one line of reason per lead (docs/tag-change-plan.md, change H; piece T4).

The band only orders the work: the list in the page, the drafts waiting for approval, and the order in
which `plan` and `write` go through leads. It never changes which step a lead gets, its timing, its draft
or a guardrail. No model is called and no score comes from a model.

Mechanism only. The rules themselves (the day limits, which tags count, the order inside a band) are the
`priority:` section of shops/<shop>/rules.yaml, content the user edits:

  priority:
    high:    [rule, ...]        the first rule that fits decides, high before medium
    medium:  [rule, ...]
    within_band: {status_first: [...], status_last: [...], value_tags: [...]}

A rule is an `id`, `backed_by` (history or judgment) and one or more conditions that must all hold:
  lead_age_days: N               the lead record is at most N days old
  wrote_within_days: N           the customer wrote in the last N days
  tags: [...] + tag_within_days  the lead carries one of these tags and the message behind it is at most N days old
  pet_with_weight: true          a pet with a weight is on file
A lead no rule fits is low.

Out of the ranking, decided before any rule is read (`excluded`, which asks core/guardrails.py only): a
lead on the suppression list, a "do not contact" tag the user has not answered, an angry customer, an
open complaint, a tag with the rule hand_off. `rank` is never called for these leads, so nothing in a
rules file can rank them back in.

Real and simulated: `priority` on a lead is computed from real rows only (the snapshot, real tags, the real
status, the snapshot's as-of time). A lead with conversation rows (simulated or typed) also gets `shown`,
computed with those rows and the lead's own clock, and marked with its origin.

The reason line is built here from the rule that matched and the lead's own facts: ages, a tag's label and
its fixed fields (days, part of the day). It never holds message text or a tag's free note.
"""
import sqlite3
from collections import Counter

from core import guardrails, handling, ledger, leads
from core.shop import Shop

BANDS = ("high", "medium", "low")
BACKED = ("history", "judgment")
CONDITIONS = ("lead_age_days", "wrote_within_days", "tags", "tag_within_days", "pet_with_weight")
REST = "rest"                         # the id of "everything else that is still worked"
DAY = 86400
BAND_LABELS = {"high": "High", "medium": "Medium", "low": "Low"}
BACKED_LABELS = {"history": "backed by the shop's history", "judgment": "the owner's judgment, not measured"}
EXCLUDED_LABELS = {
    "opted_out": "opted out: not listed for follow-up",
    "stop_unconfirmed": "asked not to be contacted: waits for you in Needs you",
    "status_angry": "angry: goes to you first, no nudge",
    "open_complaint": "open complaint: goes to you first, no nudge",
    "tag_hand_off": "a tag hands this lead to you",
}
_NOTE = "conversation message "


# ── the shop's rules ──
def parse(section) -> dict:
    """Check the `priority:` section of rules.yaml. Raises ValueError with the reason. No section = no rule:
    every ranked lead is low."""
    section = section or {}
    unknown = set(section) - {"high", "medium", "within_band"}
    if unknown:
        raise ValueError(f"priority: unknown key(s) {sorted(unknown)}")
    rules, seen = [], set()
    for band in ("high", "medium"):
        for raw in section.get(band) or []:
            rid = raw.get("id")
            if not rid or rid in seen or rid == REST:
                raise ValueError(f"priority: every rule needs its own id ({rid!r})")
            seen.add(rid)
            cond = {k: raw[k] for k in CONDITIONS if k in raw}
            extra = set(raw) - set(CONDITIONS) - {"id", "backed_by"}
            if extra:
                raise ValueError(f"priority rule {rid}: unknown key(s) {sorted(extra)}")
            for k in ("lead_age_days", "wrote_within_days", "tag_within_days"):
                if k in cond and (isinstance(cond[k], bool) or not isinstance(cond[k], (int, float)) or cond[k] <= 0):
                    raise ValueError(f"priority rule {rid}: {k} must be a number of days above 0")
            if ("tags" in cond) != ("tag_within_days" in cond) or ("tags" in cond and not cond["tags"]):
                raise ValueError(f"priority rule {rid}: `tags` and `tag_within_days` go together")
            if "pet_with_weight" in cond and cond["pet_with_weight"] is not True:
                raise ValueError(f"priority rule {rid}: pet_with_weight can only be true")
            if not cond:
                raise ValueError(f"priority rule {rid}: no condition")
            backed = raw.get("backed_by", "judgment")
            if backed not in BACKED:
                raise ValueError(f"priority rule {rid}: backed_by must be one of {BACKED}")
            rules.append({"id": rid, "band": band, "backed_by": backed, **cond,
                          "tags": tuple(cond.get("tags") or ())})
    inside = section.get("within_band") or {}
    extra = set(inside) - {"status_first", "status_last", "value_tags"}
    if extra:
        raise ValueError(f"priority within_band: unknown key(s) {sorted(extra)}")
    return {"rules": rules, "status_first": tuple(inside.get("status_first") or ()),
            "status_last": tuple(inside.get("status_last") or ()), "value_tags": tuple(inside.get("value_tags") or ())}


def rule_text(rule) -> str:
    """One rule in words, for the command and the page (the rules as the shop's file states them)."""
    bits = []
    if rule.get("pet_with_weight"):
        bits.append("a pet with a weight is on file")
    if "lead_age_days" in rule:
        bits.append(f"the lead is at most {_n(rule['lead_age_days'], 'day')} old")
    if "wrote_within_days" in rule:
        bits.append(f"the customer wrote in the last {_n(rule['wrote_within_days'], 'day')}")
    if rule.get("tags"):
        bits.append(f"a tag ({', '.join(rule['tags'])}) whose message is at most {_n(rule['tag_within_days'], 'day')} old")
    return " and ".join(bits) if bits else "no rule above fits (everything else that is still worked)"


def rules_view(cfg) -> list:
    """Every rule in order, then the rest: what the page and the command show beside the counts."""
    rows = [{"id": r["id"], "band": r["band"], "band_label": BAND_LABELS[r["band"]], "text": rule_text(r),
             "backed_by": r["backed_by"], "backed_label": BACKED_LABELS[r["backed_by"]]} for r in cfg["rules"]]
    return rows + [{"id": REST, "band": "low", "band_label": BAND_LABELS["low"], "text": rule_text({}),
                    "backed_by": "history", "backed_label": BACKED_LABELS["history"]}]


# ── one lead ──
def _n(count, unit) -> str:
    count = int(count) if float(count).is_integer() else count
    return f"{count} {unit}" + ("" if count == 1 else "s")


def _ago(seconds) -> str:
    seconds = max(0, int(seconds))
    if seconds < 3600:
        return "under an hour ago"
    if seconds < DAY:
        return _n(seconds // 3600, "hour") + " ago"
    return "yesterday" if seconds < 2 * DAY else _n(seconds // DAY, "day") + " ago"


def _old(seconds) -> str:
    seconds = max(0, int(seconds))
    return _n(seconds // 3600, "hour") if seconds < DAY else _n(seconds // DAY, "day")


def _recent_tag(facts, rule):
    """The newest tag of this rule whose message is inside the rule's window, or None."""
    limit = rule["tag_within_days"] * DAY
    hits = [t for t in facts["tags"] if t["key"] in rule["tags"] and t.get("at") is not None
            and 0 <= facts["now"] - t["at"] <= limit]
    return max(hits, key=lambda t: t["at"]) if hits else None


def _fits(facts, rule) -> bool:
    now = facts["now"]
    if "lead_age_days" in rule and not now - facts["created_at"] <= rule["lead_age_days"] * DAY:
        return False
    if "wrote_within_days" in rule and not (facts.get("wrote_at") is not None
                                            and now - facts["wrote_at"] <= rule["wrote_within_days"] * DAY):
        return False
    if rule.get("tags") and _recent_tag(facts, rule) is None:
        return False
    return not rule.get("pet_with_weight") or bool(facts.get("pet_with_weight"))


def _reason(facts, rule) -> str:
    """The line the user reads: the rule that matched, filled with this lead's facts. No message text."""
    now, age = facts["now"], facts["now"] - facts["created_at"]
    if rule is None:
        if facts.get("wrote_at") is not None:
            return f"Last wrote {_ago(now - facts['wrote_at'])}"
        return f"Came in {_ago(age)}, has not written"
    if rule.get("tags"):
        tag = _recent_tag(facts, rule)
        return tag["label"] + (f": {tag['specifics']}" if tag.get("specifics") else "") + f" ({_ago(now - tag['at'])})"
    if "wrote_within_days" in rule:
        return f"Wrote {_ago(now - facts['wrote_at'])}"
    if rule.get("pet_with_weight"):
        return f"Pet and weight on file, {_old(age)} old"
    return f"New: came in {_ago(age)}" if age <= DAY else f"Came in {_ago(age)}"


def rank(facts, cfg) -> dict:
    """The band of one lead the guardrails let through.

    facts = {"now", "created_at", "wrote_at" or None, "pet_with_weight", "status" or None,
             "tags": [{"key", "label", "specifics", "at" or None}]}; times are epoch seconds.
    Returns {"band", "rule", "backed_by", "reason", "order"}; a smaller `order` is worked first. The band is
    the first number of `order`, so the status and the value tags move a lead inside its band only."""
    rule = next((r for r in cfg["rules"] if _fits(facts, r)), None)
    band = rule["band"] if rule else "low"
    status = facts.get("status")
    mood = 0 if status in cfg["status_first"] else 2 if status in cfg["status_last"] else 1
    value = 0 if any(t["key"] in cfg["value_tags"] for t in facts["tags"]) else 1
    counted = {k for r in cfg["rules"] for k in r["tags"]}
    newest = max([facts["created_at"]] + ([facts["wrote_at"]] if facts.get("wrote_at") is not None else [])
                 + [t["at"] for t in facts["tags"] if t["key"] in counted and t.get("at") is not None])
    return {"band": band, "band_label": BAND_LABELS[band], "rule": rule["id"] if rule else REST,
            "backed_by": rule["backed_by"] if rule else "history", "reason": _reason(facts, rule),
            "order": [BANDS.index(band), mood, value, -int(newest)]}


def excluded(lead, suppressed, care):
    """Why a lead is outside the ranking, or None. Asked before `rank`, from the guardrails alone."""
    if guardrails.check_lead(lead, suppressed):
        return "opted_out"
    if care and care.get("stop_pending"):
        return "stop_unconfirmed"
    return guardrails.hand_off_reason(care)


# ── every lead of the task ──
def message_times(con, tag_rows) -> dict:
    """{snapshot message id: when it was written} for the messages behind real tags. Times only."""
    ids = sorted({r["evidence_message_id"] for rows in tag_rows.values() for r in rows
                  if r["origin"] == "real" and r["evidence_message_id"] is not None})
    out = {}
    for i in range(0, len(ids), 500):
        part = ids[i:i + 500]
        for rowid, at in con.execute(f"SELECT rowid, create_time FROM messages WHERE rowid IN ({','.join('?' * len(part))})", part):
            out[rowid] = int(at or 0)
    return out


def _tag_facts(rows, by_key, times, said) -> list:
    out = []
    for r in rows:
        if r["tag"] == handling.NO_SIGNAL:
            continue
        if r["origin"] == "real":
            at = times.get(r["evidence_message_id"])
        else:
            note = r.get("note") or ""
            at = said.get(note[len(_NOTE):]) if note.startswith(_NOTE) else None
        entry = by_key.get(r["tag"]) or {}
        out.append({"key": r["tag"], "label": entry.get("label") or r["tag"].replace("_", " "),
                    "specifics": handling.times_words(r), "at": at, "origin": r["origin"]})
    return out


def evaluate(monitor: dict, led: ledger.Ledger, content, plan: dict, con: sqlite3.Connection) -> dict:
    """{customer_id: entry} for every lead of the plan that is still open.

    entry = {"excluded": reason} for a lead outside the ranking, else {"priority": rank from real rows,
    "shown": rank with the conversation's rows (the same object when there is no conversation),
    "shown_origin": real, simulated or typed}. Reads only; writes nothing."""
    cfg = content.priority
    by_id = {x["customer_id"]: x for x in monitor["leads"]}
    by_key = {t["key"]: t for t in ((content.tag_list or {}).get("tags") or [])}
    tag_rows, status_rows, suppression = led.tags(), led.statuses(), led.suppression()
    times, chats, wrote = message_times(con, tag_rows), led.conversation_log(), led.last_inbound()
    out = {}
    for cid, d in plan["leads"].items():
        lead = by_id.get(cid)
        if lead is None or d["state"] not in leads.OPEN_STATES:
            continue
        why = excluded(lead, suppression.get(cid, ()), d.get("care"))
        if why:
            out[cid] = {"excluded": why, "excluded_label": EXCLUDED_LABELS.get(why, why)}
            continue
        said = {str(r["id"]): r["at"] for r in chats.get(cid, ())}
        tags = _tag_facts(tag_rows.get(cid, ()), by_key, times, said)
        moods = status_rows.get(cid) or []
        real_mood = next((r for r in moods if r["origin"] == "real" and not r["cleared_at"]), None)
        base = {"created_at": lead["created_at"], "pet_with_weight": bool(lead.get("has_pet") and lead.get("has_weight"))}
        real = rank({**base, "now": plan["as_of"], "wrote_at": lead.get("last_inbound_at"),
                     "status": real_mood["status"] if real_mood else None,
                     "tags": [t for t in tags if t["origin"] == "real"]}, cfg)
        entry = {"priority": real, "shown": real, "shown_origin": "real"}
        talk_mood = next((r for r in moods if r["origin"] != "real"), None)
        if chats.get(cid) or talk_mood or any(t["origin"] != "real" for t in tags) or d["now"] != plan["as_of"]:
            care = d.get("care") or {}
            entry["shown"] = rank({**base, "now": d["now"], "status": care.get("status"), "tags": tags,
                                   "wrote_at": max([t for t in (lead.get("last_inbound_at"), wrote.get(cid)) if t is not None],
                                                   default=None)}, cfg)
            entry["shown_origin"] = (chats[cid][-1]["origin"] if chats.get(cid) else talk_mood["origin"] if talk_mood
                                     else next((t["origin"] for t in tags if t["origin"] != "real"), "simulated"))
        out[cid] = entry
    return out


def sort_key(ranks, cid) -> tuple:
    """Ranked leads first, in their order; then the leads outside the ranking and the closed ones."""
    entry = ranks.get(cid) or {}
    return (0, entry["shown"]["order"], cid) if "shown" in entry else (1, [], cid)


def order(plan: dict, ranks: dict) -> dict:
    """The same plan with its leads in working order. Every decision is the same object as before."""
    return {**plan, "leads": {cid: plan["leads"][cid] for cid in sorted(plan["leads"], key=lambda c: sort_key(ranks, c))}}


def order_messages(monitor: dict, led: ledger.Ledger, content, tz, con, ids) -> list:
    """Message ids in working order, for `write`: the drafts of ranked leads first. The same ids, no more, no fewer."""
    from core import planner
    plan = planner.evaluate(monitor, led, content, tz)
    ranks = evaluate(monitor, led, content, plan, con)
    owner = {m["id"]: m["customer_id"] for m in led.messages()}
    return sorted(ids, key=lambda i: (sort_key(ranks, owner.get(i))[:2], i))


def summarize(ranks: dict, which="priority") -> dict:
    """Counts only: leads per band, per matched rule and per reason for being outside the ranking."""
    ranked = [e[which] for e in ranks.values() if which in e]
    return {"ranked": len(ranked),
            "by_band": {b: sum(r["band"] == b for r in ranked) for b in BANDS},
            "by_rule": dict(Counter(r["rule"] for r in ranked)),
            "excluded": sum("excluded" in e for e in ranks.values()),
            "excluded_by_reason": dict(Counter(e["excluded"] for e in ranks.values() if "excluded" in e))}


def for_shop(shop: Shop, monitor: dict, led: ledger.Ledger, content, plan: dict) -> dict:
    """`evaluate`, opening the snapshot read-only for the times of the messages behind real tags."""
    con = sqlite3.connect(f"file:{shop.snapshot_path}?mode=ro", uri=True)
    try:
        return evaluate(monitor, led, content, plan, con)
    finally:
        con.close()


def print_bands(shop: Shop, monitor=None) -> int:
    """`leads --priority`: open leads per band and per matched rule. Counts only; writes nothing."""
    from zoneinfo import ZoneInfo
    from core import content as shop_content, planner
    monitor = monitor or leads.build(shop)
    content = shop_content.load(shop)
    led = ledger.open_ledger(shop, monitor["as_of_utc"])
    try:
        plan = planner.evaluate(monitor, led, content, ZoneInfo(shop.timezone))
        ranks = for_shop(shop, monitor, led, content, plan)
    finally:
        led.close()
    s, cfg = summarize(ranks), content.priority
    print(f"\nLead priority, {shop.slug}: open leads in the task {s['ranked'] + s['excluded']}; ranked {s['ranked']}, "
          f"outside the ranking {s['excluded']}. Real rows only. The band only orders the work.")
    print("  band:  " + ", ".join(f"{BAND_LABELS[b]} {n}" for b, n in s["by_band"].items()))
    print("  by rule (the first that fits decides):")
    for r in rules_view(cfg):
        print(f"    {r['band_label']:7} {s['by_rule'].get(r['id'], 0):>4}  {r['id']}: {r['text']}  [{r['backed_label']}]")
    print("  outside the ranking, decided by the guardrails before any rule: "
          + (", ".join(f"{EXCLUDED_LABELS.get(k, k)} {v}" for k, v in sorted(s["excluded_by_reason"].items())) or "none"))
    talk = summarize({c: e for c, e in ranks.items() if e.get("shown_origin", "real") != "real"}, "shown")
    if talk["ranked"]:
        print(f"  leads with a simulated or typed conversation, their band with those rows: "
              + ", ".join(f"{BAND_LABELS[b]} {n}" for b, n in talk["by_band"].items()) + "  (never part of the real counts)")
    print("  Only the lead-age rules and the pet-and-weight rule are backed by history; the rest is the owner's "
          "judgment. Edit them in rules.yaml, section priority.")
    return 0
