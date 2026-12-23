"""Step 1 for new leads: the funnel and the state of every lead that has not booked.

Reads the local snapshot only (no Redshift, no model). Definitions come from the build plan
(docs/plan.md, sections 1.2, 1.5, 3 and question 4) and from the demo's
lead facts (demos/nick/data/agent-data-needs.md, L1 to L6 and S25). They are kept here, in one place:

Lead      a customer record created from online booking ("ob"), an intake form ("if"), a call or a
          text, on or after LEAD_START, whatever its type is now. Deleted records are left out.
Booked    the record (or the record it was merged into) has at least one real appointment, of any
          status. Not read from the record type.
State     one of STATES, worked out by `classify` from a lead's events in time order. An event is
          {"at": epoch seconds, "kind": one of EVENT_KINDS, "origin": where it came from}.
            booked                 has an appointment (or a "booking" event)
            opted_out              an "opt_out" event
            handed_off             a "hand_off" event
            declined               a "declined" event: said they are not interested. The follow-up
                                   ends; the lead is not suppressed
            replied_not_booked     the lead sent at least one message
            contacted_no_reply     a staff-written text (or a delivered agent message) went out,
                                   the lead never wrote
            not_contacted          none of the above
          The state in leads.json is the REAL state: it comes from the snapshot only (origin
          "snapshot"): staff_text and inbound events, plus an opt_out event when a real inbound text
          is a STOP word or the record's blocked flag is set (core/guardrails.py, plan 1.7).
          hand_off and declined come only from the ledger (simulated or typed rows, later pieces):
          `overlay_state(real_state, ledger_events)` gives the state with those applied, which is
          kept beside the real one and never merged into it (plan 1.3, 1.6).
Worked    the agent may draft for a lead only if it is open and `skip` is empty. Skip reasons:
            already_customer       the record type is no longer LEAD            (guardrail)
            same_phone_as_client   another record with the same phone already has an appointment (guardrail)
            source_not_worked      came from a call or a text (listed, not worked)
            older_than_window      created before the lead window (counted only). The window is the shop's
                                   rule `lead_follow_up.window_days` in rules.yaml; WORK_WINDOW_DAYS is
                                   the default when the file does not say
          The two marked "guardrail" come from core/guardrails.skip_reasons, with booked and deleted.
In task   `in_task`: a worked lead, or one that would be worked had it not been closed (opted out,
          handed off, declined). The page lists these; `worked` are the open ones among them.
Entry     how a worked lead enters the playbook (the user's decision, 2026-12-22):
            - every worked lead starts at the playbook's first step, whatever its age and whether or
              not the shop wrote to it before; later steps count from the agent's own earlier step;
            - a lead the shop contacted in the last `lead_follow_up.wait_after_shop_contact_days`
              days (rules.yaml; default WAIT_AFTER_SHOP_CONTACT_DAYS) gets nothing until that many
              days have passed. "Contacted by the shop" (`last_shop_contact_at`) = the newest
              outgoing message of any kind in the snapshot (staff text, automatic MoeGo text, email)
              or call on the record. A message from the customer does not count. The call table has
              no direction column, so every call counts: the careful reading.
          core/planner.py applies both; the values are read by `follow_up_rules`.
Consent   explicit: marketing texts allowed and consent recorded. flag_only: allowed, no consent
          record. none: cannot be texted ("cannot contact").

Message codes are inferred, not confirmed by engineering (see MESSAGE_CODES).
The output has no names, phones or emails: leads are identified by customer_id only.
"""
import json
import os
import sqlite3
import threading
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from statistics import median
from zoneinfo import ZoneInfo

from core import guardrails
from core.shop import Shop
from core.snapshot import META

LEAD_START = date(2026, 7, 17)          # lead records exist only from this day
LEAD_SOURCES = {"ob": "online booking", "if": "intake form", "call": "call", "text": "text"}
WORKED_SOURCES = ("ob", "if")
WORK_WINDOW_DAYS = 90                   # default lead window; the shop's value is rules.yaml lead_follow_up.window_days
WAIT_AFTER_SHOP_CONTACT_DAYS = 3        # default; the shop's value is rules.yaml lead_follow_up.wait_after_shop_contact_days
WINDOW_LIMITS = (1, 365)                # what rules.yaml may set the window to, in days
WAIT_LIMITS = (0, 30)                   # and the wait after the shop's last contact, in days (0 = no wait)
OLD_LEAD_DAYS = 30                      # the channel table's "over 30d" column: a fixed history figure, not the window
FORM_LINK_MINUTES = 10                  # an intake form is linked to an "if" lead created this close to it
FIRST_HOUR = 3600                       # a lead that books within it booked in the visit that created the record
MIN_RATE_LEADS = 20                     # a rate is shown only for a group of this many leads or more
TRUST_LEADS = 30                        # a group under this many leads is marked "small" in the history table
WEB_SOURCES = {"referral": "referral (a link from another site)", "organic_search": "search", "direct": "direct",
               "paid_click": "paid ad", "unknown": "unknown", "all": "all"}
BOOKING_DELAYS = (("within 10 minutes", 600), ("10 minutes to 1 hour", 3600), ("1 hour to 1 day", 86400),
                  ("1 to 7 days", 7 * 86400), ("7 to 30 days", 30 * 86400))
STATES = ("not_contacted", "contacted_no_reply", "replied_not_booked", "booked", "declined", "opted_out", "handed_off")
OPEN_STATES = ("not_contacted", "contacted_no_reply", "replied_not_booked")   # still to be worked
CLOSED_STATES = ("declined", "opted_out", "handed_off")                       # closed without a booking
EVENT_KINDS = ("staff_text", "agent_message", "inbound", "booking", "opt_out", "hand_off", "declined")
# The events a real state stands for, so ledger events can be laid over it (overlay_state).
_IMPLIED = {"not_contacted": (), "contacted_no_reply": ("staff_text",), "replied_not_booked": ("inbound",),
            "booked": ("booking",), "declined": ("declined",), "opted_out": ("opt_out",), "handed_off": ("hand_off",)}


def classify(events, has_appointment=False):
    """State of one lead from its events. The first rule that fits wins."""
    kinds = {e["kind"] for e in events}
    if has_appointment or "booking" in kinds:
        return "booked"
    if "opt_out" in kinds:
        return "opted_out"
    if "hand_off" in kinds:
        return "handed_off"
    if "declined" in kinds:
        return "declined"
    if "inbound" in kinds:
        return "replied_not_booked"
    if "staff_text" in kinds or "agent_message" in kinds:
        return "contacted_no_reply"
    return "not_contacted"


def overlay_state(real_state, ledger_events):
    """The state once the ledger's events (simulated, typed) are laid over the real one."""
    return classify([{"kind": k} for k in _IMPLIED[real_state]] + list(ledger_events))

# Inferred from volumes and from the demo export; to confirm with engineering.
MESSAGE_CODES = {
    "inbound": {"type": 2},
    "outbound": {"type": 1},
    "sms": {"method": 1},
    "staff_written_text": {"type": 1, "method": 1, "source": 4, "target_type": 1},
    "booking_recovery_text": {"type": 1, "method": 1, "target_type": 152},
}

# The demo's figures for its 8 full weeks, as exported on 2026-12-14. Piece 1 must reproduce them.
DEMO_WINDOW = (date(2026, 10, 19), date(2026, 12, 13))
DEMO_EXPECTED = {"leads": 224, "booked": 127, "not_booked": 97}


def follow_up_rules(rules=None) -> dict:
    """The two values of rules.yaml `lead_follow_up`, checked. Raises ValueError with the reason."""
    section = (rules or {}).get("lead_follow_up") or {}
    out = {"window_days": section.get("window_days", WORK_WINDOW_DAYS),
           "wait_after_shop_contact_days": section.get("wait_after_shop_contact_days", WAIT_AFTER_SHOP_CONTACT_DAYS)}
    for key, (low, high) in (("window_days", WINDOW_LIMITS), ("wait_after_shop_contact_days", WAIT_LIMITS)):
        if type(out[key]) is not int or not low <= out[key] <= high:
            raise ValueError(f"lead_follow_up.{key} must be a whole number from {low} to {high}")
    return out


def shop_follow_up_rules(shop) -> dict:
    """`follow_up_rules` for a shop folder; the defaults when the shop has no rules file."""
    import yaml
    folder = getattr(shop, "folder", None)
    path = folder / "rules.yaml" if folder else None
    try:
        return follow_up_rules(yaml.safe_load(path.read_text()) if path and path.is_file() else None)
    except ValueError as err:
        raise SystemExit(f"Shop content for {shop.slug} is not usable: {err}")


def _utc(text):
    return datetime.strptime(text[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)


def _monday(d):
    return d - timedelta(days=d.weekday())


def snapshot_as_of(shop: Shop) -> str:
    """The as-of time of the shop's snapshot: its oldest pull time, as text (UTC)."""
    if not shop.snapshot_path.exists():
        raise SystemExit("No snapshot yet. Run: python -m runtime snapshot")
    con = sqlite3.connect(f"file:{shop.snapshot_path}?mode=ro", uri=True)
    try:
        return min(r[0] for r in con.execute(f"SELECT pulled_at_utc FROM {META}"))[:19]
    finally:
        con.close()


def build(shop: Shop, extra_events=None):
    """Return the lead monitor as one JSON-ready dict.

    extra_events: {customer_id: [event, ...]} from another origin (the local conversation log, later).
    """
    extra_events = extra_events or {}
    if not shop.snapshot_path.exists():
        raise SystemExit("No snapshot yet. Run: python -m runtime snapshot")
    con = sqlite3.connect(f"file:{shop.snapshot_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    tz = ZoneInfo(shop.timezone)
    follow_up = shop_follow_up_rules(shop)
    window_days = follow_up["window_days"]
    pulled = {r[0]: r[1] for r in con.execute(f"SELECT table_name, pulled_at_utc FROM {META}")}
    as_of = _utc(min(pulled.values()))   # the as-of date is the oldest pull time in the snapshot
    today = as_of.astimezone(tz).date()

    marks = ",".join("?" * len(LEAD_SOURCES))
    records = con.execute(
        f"""SELECT customer_id, customer_type, client_created_from, utc_create_time, is_deleted,
                   convert_to_customer_id, is_block_message
            FROM customers WHERE client_created_from IN ({marks})""", list(LEAD_SOURCES)).fetchall()
    rows = []
    for r in records:
        created = _utc(r["utc_create_time"]).astimezone(tz)
        if created.date() >= LEAD_START:
            rows.append((r, created))
    deleted = sum(1 for r, _ in rows if r["is_deleted"])
    rows = [(r, c) for r, c in rows if not r["is_deleted"]]

    # appointments per customer: count, first start, and when the first appointment record was created
    appts = {r[0]: (r[1], r[2], r[3]) for r in con.execute(
        """SELECT customer_id, count(*), min(appointment_date), min(utc_create_time) FROM appointments
           WHERE is_block_name = 'Appointment' AND is_deprecate_name = 'No deprecate' GROUP BY customer_id""")}

    # phones: lead -> phones, phone -> customers
    phones, by_phone, has_email = defaultdict(set), defaultdict(set), set()
    for cid, phone, email in con.execute(
            "SELECT customer_id, phone, email FROM contacts WHERE deleted_time IS NULL"):
        if phone:
            digits = "".join(ch for ch in phone if ch.isdigit())[-10:]
            phones[cid].add(digits)
            by_phone[digits].add(cid)
        if email:
            has_email.add(cid)

    consent = {r["customer_id"]: r for r in con.execute(
        """SELECT customer_id, marketing_campaigns_channels AS ch, is_consented FROM notification_configs
           WHERE deleted_at IS NULL OR deleted_at = 0""")}
    pets = defaultdict(list)
    for r in con.execute("SELECT customer_id, breed, weight, utc_create_time FROM pets WHERE status = 1 OR status IS NULL"):
        pets[r["customer_id"]].append(r)
    # For the channel table and the history table (docs/tag-change-plan.md, changes F and H). Counts only.
    has_request = {r[0] for r in con.execute("SELECT DISTINCT customer_id FROM booking_requests")}
    web_source = {r[0]: r[1] for r in con.execute(
        "SELECT customer_id, source_group FROM lead_attribution WHERE COALESCE(source_group, '') <> ''")}
    calls = defaultdict(list)
    for r in con.execute("SELECT customer_id, create_time FROM calls WHERE COALESCE(is_deleted, 0) = 0 ORDER BY create_time"):
        calls[r[0]].append(r[1])
    abandon = {}
    for r in con.execute("SELECT customer_id, abandon_step, create_time FROM abandoned_bookings "
                         "WHERE customer_id > 0 ORDER BY create_time"):
        abandon[r["customer_id"]] = r["abandon_step"]

    lead_ids = {r["customer_id"] for r, _ in rows}
    msgs = defaultdict(list)
    for r in con.execute("SELECT customer_id, type, method, source, target_type, create_time, message_text FROM messages "
                         "WHERE create_time >= ? ORDER BY create_time",
                         (int(datetime(LEAD_START.year, LEAD_START.month, LEAD_START.day, tzinfo=tz).timestamp()),)):
        if r["customer_id"] in lead_ids:
            msgs[r["customer_id"]].append(r)

    def is_code(m, name):
        return all(m[k] == v for k, v in MESSAGE_CODES[name].items())

    leads = []
    for r, created in rows:
        cid = r["customer_id"]
        merged = r["convert_to_customer_id"] or 0
        n_appt, first_appt, appt_made = appts.get(cid) or appts.get(merged) or (0, None, None)
        created_ts = created.timestamp()
        early_pets = [p for p in pets.get(cid, []) if p["utc_create_time"]
                      and _utc(p["utc_create_time"]).timestamp() <= created_ts + FIRST_HOUR]
        mine = [m for m in msgs.get(cid, []) if m["create_time"] >= created_ts - 300]
        staff = [m for m in mine if is_code(m, "staff_written_text")]
        inbound = [m for m in mine if is_code(m, "inbound")]
        recovery = [m for m in mine if is_code(m, "booking_recovery_text")]
        # Opt-out honoured (plan 1.7): the blocked flag, or a STOP word in a real inbound text.
        stops = [m for m in inbound if guardrails.is_stop_message(m["message_text"])]
        opt_out = "blocked_flag" if r["is_block_message"] else "stop_word" if stops else None
        events = sorted(
            [{"at": m["create_time"], "kind": "staff_text", "origin": "snapshot"} for m in staff]
            + [{"at": m["create_time"], "kind": "inbound", "origin": "snapshot"} for m in inbound]
            + ([{"at": stops[0]["create_time"] if stops else int(created_ts), "kind": "opt_out", "origin": "snapshot"}] if opt_out else [])
            + list(extra_events.get(cid, [])), key=lambda e: e["at"])
        state = classify(events, has_appointment=n_appt > 0)
        is_open = state in OPEN_STATES
        cfg = consent.get(cid)
        channels = (cfg["ch"] or "").upper() if cfg else ""
        sms_ok = "SMS" in channels and not r["is_block_message"]
        tier = "none" if not sms_ok else "explicit" if cfg["is_consented"] == 1 else "flag_only"
        age = (today - created.date()).days
        same_phone = any(other != cid and other in appts for p in phones.get(cid, ()) for other in by_phone[p])
        # Guardrail "skip", run here as the lead list is built (deleted records were left out above).
        skip = [x for x in guardrails.skip_reasons({"booked": state == "booked", "record_type": r["customer_type"],
                                                    "same_phone_as_client": same_phone}) if x != "booked"]
        if r["client_created_from"] not in WORKED_SOURCES:
            skip.append("source_not_worked")
        if age > window_days:
            skip.append("older_than_window")
        # The shop's last contact: any outgoing message, or a call (direction unknown: every call counts).
        shop_contacts = [m["create_time"] for m in msgs.get(cid, ()) if is_code(m, "outbound")] + list(calls.get(cid, ()))
        mypets = pets.get(cid, [])
        leads.append({
            "customer_id": cid,
            "source": r["client_created_from"],
            "created_local": created.strftime("%Y-%m-%d %H:%M"),
            "week": _monday(created.date()).isoformat(),
            "age_days": age,
            "record_type": r["customer_type"],
            "booked": state == "booked",
            "first_appointment_date": first_appt[:10] if first_appt else None,
            "state": state,
            "skip": skip if state != "booked" else [],
            "worked": is_open and not skip,
            "in_task": state != "booked" and not skip,
            "same_phone_as_client": same_phone,
            "opt_out": opt_out,
            "created_at": int(created_ts),
            "first_staff_text_at": staff[0]["create_time"] if staff else None,
            "last_shop_contact_at": max(shop_contacts, default=None),
            "last_inbound_at": inbound[-1]["create_time"] if inbound else None,
            "messages_in_snapshot": len(mine),
            "consent_tier": tier,
            "email_allowed": "EMAIL" in channels and cid in has_email,
            "has_phone": bool(phones.get(cid)),
            "has_email": cid in has_email,
            "staff_texts": len(staff),
            "hours_to_first_staff_text": round((staff[0]["create_time"] - created_ts) / 3600, 1) if staff else None,
            "inbound_messages": len(inbound),
            "last_inbound_local": datetime.fromtimestamp(inbound[-1]["create_time"], tz).strftime("%Y-%m-%d %H:%M")
                                  if inbound else None,
            "got_recovery_text": bool(recovery),
            "has_pet": bool(mypets),
            "has_breed": any(p["breed"] for p in mypets),
            "has_weight": any(_has_weight(p) for p in mypets),
            "abandon_step": abandon.get(cid),
            # History, real rows only (the snapshot). `booked_at`: when the first appointment record was made.
            "booked_at": int(_utc(appt_made).timestamp()) if appt_made else None,
            "web_source": web_source.get(cid),
            "has_booking_request": cid in has_request or merged in has_request,
            "pets_at_creation": len(early_pets),
            "weight_at_creation": any(_has_weight(p) for p in early_pets),
            "inbound_at": [m["create_time"] for m in inbound],
            "staff_text_at": [m["create_time"] for m in staff],
            "first_recovery_text_at": recovery[0]["create_time"] if recovery else None,
            "call_at": [t for t in calls.get(cid, ()) if t >= created_ts - 300],
        })

    open_leads = [x for x in leads if x["state"] in OPEN_STATES]
    worked = [x for x in open_leads if x["worked"]]

    def summary(group):
        waits = [x["hours_to_first_staff_text"] for x in group if x["hours_to_first_staff_text"] is not None]
        return {
            "leads": len(group),
            "by_state": {s: sum(x["state"] == s for x in group) for s in OPEN_STATES},
            "by_source": dict(Counter(x["source"] for x in group)),
            "consent": dict(Counter(x["consent_tier"] for x in group)),
            "cannot_contact": sum(x["consent_tier"] == "none" for x in group),
            "got_recovery_text": sum(x["got_recovery_text"] for x in group),
            "median_hours_to_first_staff_text": round(median(waits), 1) if waits else None,
            "fill": {k: sum(x[k] for x in group) for k in ("has_phone", "has_email", "has_pet", "has_breed", "has_weight")},
            "left_booking_at_a_step": sum(x["abandon_step"] is not None for x in group),
        }

    weeks = defaultdict(lambda: {"leads": 0, "booked": 0})
    for x in leads:
        weeks[x["week"]]["leads"] += 1
        weeks[x["week"]]["booked"] += x["booked"]
    by_week = [{"week": w, "leads": v["leads"], "booked": v["booked"], "not_booked": v["leads"] - v["booked"],
                "full_week": date.fromisoformat(w) + timedelta(days=6) < today and date.fromisoformat(w) >= LEAD_START}
               for w, v in sorted(weeks.items())]

    # intake forms: linked to an "if" lead by create time
    if_times = sorted(_utc(r["utc_create_time"]).timestamp() for r, _ in rows if r["client_created_from"] == "if")
    forms = [r[0] for r in con.execute("SELECT create_time FROM intake_forms WHERE create_time > 0")]
    linked = sum(any(abs(t - f) <= FORM_LINK_MINUTES * 60 for t in if_times) for f in forms)

    lo, hi = DEMO_WINDOW
    demo = [x for x in leads if lo.isoformat() <= x["created_local"][:10] <= hi.isoformat()]
    demo_now = {"leads": len(demo), "booked": sum(x["booked"] for x in demo),
                "not_booked": sum(not x["booked"] for x in demo)}

    skip_counts = Counter(reason for x in open_leads for reason in x["skip"])
    in_task = [x for x in leads if x["in_task"]]
    booked_total = sum(x["booked"] for x in leads)
    return {
        "shop": shop.slug,
        "as_of_utc": as_of.strftime("%Y-%m-%d %H:%M:%S"),
        "as_of_local_date": today.isoformat(),
        "definitions": {
            "lead_start": LEAD_START.isoformat(), "lead_sources": LEAD_SOURCES, "worked_sources": list(WORKED_SOURCES),
            "work_window_days": window_days, "wait_after_shop_contact_days": follow_up["wait_after_shop_contact_days"],
            "message_codes_inferred": MESSAGE_CODES,
            "booked": "has at least one real appointment, any status",
        },
        "funnel": {
            "leads": len(leads), "booked": booked_total, "not_booked": len(leads) - booked_total,
            "by_state": {s: sum(x["state"] == s for x in leads) for s in STATES},
            "booked_rate": round(booked_total / len(leads), 3) if leads else None,
            "deleted_left_out": deleted,
            "by_source": {s: {"leads": sum(x["source"] == s for x in leads),
                              "booked": sum(x["source"] == s and x["booked"] for x in leads)} for s in LEAD_SOURCES},
            "by_week": by_week,
            "channels": channel_table(leads, lambda x: x["source"], list(LEAD_SOURCES), LEAD_SOURCES),
            "web_sources": channel_table(leads, lambda x: x["web_source"] or "unknown",
                                         [k for k in WEB_SOURCES if k not in ("unknown", "all")]
                                         + sorted({x["web_source"] for x in leads if x["web_source"]} - set(WEB_SOURCES)),
                                         WEB_SOURCES),
        },
        "open_leads": {"all": summary(open_leads), "worked": summary(worked),
                       "skipped": len(open_leads) - len(worked), "skip_reasons": dict(skip_counts)},
        # The task's leads: the worked ones plus those closed without a booking. Real states only.
        "task": {"leads": len(in_task), "by_state": {s: sum(x["state"] == s for x in in_task) for s in OPEN_STATES + CLOSED_STATES},
                 "consent": dict(Counter(x["consent_tier"] for x in in_task)),
                 "opt_out": dict(Counter(x["opt_out"] for x in in_task if x["opt_out"]))},
        "intake_forms": {"forms": len(forms), "linked_to_a_lead": linked, "unlinked": len(forms) - linked},
        "demo_check": {"window": [lo.isoformat(), hi.isoformat()], "demo_2026_12_14": DEMO_EXPECTED, "now": demo_now},
        "threads": {"leads_with_any_message": sum(x["messages_in_snapshot"] > 0 for x in leads),
                    "leads_who_wrote": sum(x["inbound_messages"] > 0 for x in leads)},
        "leads": sorted(leads, key=lambda x: x["created_local"], reverse=True),
    }


# ── the channel table and the history table (docs/tag-change-plan.md, changes F and H 9.1) ──
# Code only, from the snapshot: real rows, no model, counts and rates only. "Booked" is the definition at
# the top of this file. The time of booking is when the lead's first appointment record was created.
def _has_weight(pet) -> bool:
    return pet["weight"] not in (None, "", "0", "0.0")


def _is_booked(x) -> bool:
    """Booked by a real appointment (not by a simulated or typed event laid over the lead)."""
    return x["booked_at"] is not None


def followable(x) -> bool:
    """No appointment one hour after the record was created: the leads a follow-up can still move."""
    return not _is_booked(x) or x["booked_at"] - x["created_at"] > FIRST_HOUR


def _before_booking(x, times) -> list:
    """The times that came before the lead booked (all of them when it never booked)."""
    return [t for t in times if not _is_booked(x) or t < x["booked_at"]]


def _rate(part, whole):
    """A rate is given only for MIN_RATE_LEADS leads or more; below that the counts stand alone."""
    return round(part / whole, 3) if whole >= MIN_RATE_LEADS else None


def _counts(group) -> dict:
    booked = sum(_is_booked(x) for x in group)
    return {"leads": len(group), "booked": booked, "rate": _rate(booked, len(group))}


def channel_table(leads, key, order, labels) -> list:
    """One row per value of `key`, then "all" and, for a split that has it, "unknown" before "all"."""
    rows = []
    groups = [(k, [x for x in leads if key(x) == k]) for k in order]
    if any(key(x) == "unknown" for x in leads):
        groups.append(("unknown", [x for x in leads if key(x) == "unknown"]))
    for k, group in groups + [("all", leads)]:
        late, old = [x for x in group if followable(x)], [x for x in group if x["age_days"] > OLD_LEAD_DAYS]
        c = _counts(group)
        rows.append({
            "key": k, "label": labels.get(k, k.replace("_", " ")),
            "leads": c["leads"], "booked": c["booked"], "booked_rate": c["rate"], "not_booked": c["leads"] - c["booked"],
            "after_first_hour": _counts(late),          # leads with no appointment after one hour; booked = booked later
            "older_than_30_days": _counts(old),
            "shop_texted": sum(x["staff_texts"] > 0 for x in group),
            "customer_wrote": sum(x["inbound_messages"] > 0 for x in group),
        })
    return rows


def _pct(rate) -> str:
    return "" if rate is None else f"{rate:.0%}"


def _print_channels(data):
    f = data["funnel"]
    head = (f"{'':38} {'leads':>6} {'booked':>7} {'rate':>5} {'not booked':>11}   {'after 1h':>8} {'booked':>7} {'rate':>5}   "
            f"{'over 30d':>8} {'booked':>7} {'rate':>5}   {'shop texted':>11} {'customer wrote':>14}")

    def table(rows):
        print(head)
        for r in rows:
            a, o = r["after_first_hour"], r["older_than_30_days"]
            print(f"{r['label'][:38]:38} {r['leads']:>6} {r['booked']:>7} {_pct(r['booked_rate']):>5} {r['not_booked']:>11}   "
                  f"{a['leads']:>8} {a['booked']:>7} {_pct(a['rate']):>5}   {o['leads']:>8} {o['booked']:>7} {_pct(o['rate']):>5}   "
                  f"{r['shop_texted']:>11} {r['customer_wrote']:>14}")

    print(f"Channel table, {data['shop']}, data as of {data['as_of_utc']} UTC. Real rows only (the snapshot); no model.")
    print(f"Leads since {data['definitions']['lead_start']} by how the record was created. Booked = at least one real appointment, "
          f"a cancelled one included; a merged record is followed.")
    print(f"A rate is shown only for {MIN_RATE_LEADS} leads or more. \"after 1h\": leads with no appointment one hour after the record "
          f"was created, and how many of them booked later. \"over 30d\": leads created more than {OLD_LEAD_DAYS} days before the snapshot.\n")
    table(f["channels"])
    known = sum(r["leads"] for r in f["web_sources"] if r["key"] not in ("unknown", "all"))
    print(f"\nBy web source. Limit: the web source is known for {known} of the {f['leads']} leads only "
          f"(it was recorded for a few weeks in 2026); the other {f['leads'] - known} are the row \"unknown\".\n")
    table(f["web_sources"])


AGE_STEPS = (("1 hour", 3600), ("1 day", 86400), ("3 days", 3 * 86400), ("7 days", 7 * 86400), ("14 days", 14 * 86400),
             ("30 days", 30 * 86400))


def signals(data, tagged=None) -> dict:
    """Booking rates per signal over the leads a follow-up can still move (not booked after one hour).
    A signal counts only if it happened before the lead booked. Code only: nothing here reads a message.

    tagged (piece T2; `core.tags.signal_times`): {"labels": {tag key: label}, "statuses": [keys],
    "leads": {customer id: {"tags": {key: time of the message behind it}, "status": (key, time)}}}. With it
    the table gains the rows of change plan 9.2: a tag or a status counts only when the message behind it
    is older than the booking. Those rows come from the tagger, a model; every other row is code only."""
    leads = data["leads"]
    as_of = int(_utc(data["as_of_utc"]).timestamp())
    base = [x for x in leads if followable(x)]

    def row(label, group, note=""):
        c = _counts(group)
        return {"group": label, "leads": c["leads"], "booked": c["booked"], "rate": c["rate"],
                "small": c["leads"] < TRUST_LEADS, "note": note}

    def split(pairs):
        rows = [row(label, [x for x in base if test(x)]) for label, test in pairs]
        return [r for r in rows if r["leads"]] or rows[:1]      # an empty group is not listed

    delay = Counter()
    for x in leads:
        wait = None if not _is_booked(x) else x["booked_at"] - x["created_at"]
        delay["never" if wait is None else next((name for name, top in BOOKING_DELAYS if wait <= top), "after 30 days")] += 1

    ages = []
    for label, t in AGE_STEPS:        # only leads old enough for the next 30 days to be in the snapshot
        group = [x for x in leads if (not _is_booked(x) or x["booked_at"] - x["created_at"] > t)
                 and as_of - x["created_at"] >= t + 30 * 86400]
        booked = sum(_is_booked(x) and x["booked_at"] - x["created_at"] <= t + 30 * 86400 for x in group)
        ages.append({"group": f"still not booked at {label}", "leads": len(group), "booked": booked,
                     "rate": _rate(booked, len(group)), "small": len(group) < TRUST_LEADS, "note": ""})

    wrote = lambda x: _before_booking(x, x["inbound_at"])
    texted = lambda x: _before_booking(x, x["staff_text_at"])
    first_text_hours = lambda x: (texted(x)[0] - x["created_at"]) / 3600
    recovery = lambda x: bool(_before_booking(x, [x["first_recovery_text_at"]] if x["first_recovery_text_at"] else []))
    weekend = lambda x: date.fromisoformat(x["created_local"][:10]).weekday() >= 5
    replied_then_booked = [x for x in base if _is_booked(x) and wrote(x)]
    soon = sum(x["booked_at"] - wrote(x)[-1] <= 3 * 86400 for x in replied_then_booked)

    tag_signals = []
    if tagged:
        of = lambda x: tagged["leads"].get(x["customer_id"]) or {}
        has = lambda x, key: key in (of(x).get("tags") or {}) and bool(_before_booking(x, [of(x)["tags"][key]]))
        mood = lambda x: (of(x)["status"][0] if of(x).get("status") and _before_booking(x, [of(x)["status"][1]]) else "unknown")
        rows = [row(label, [x for x in base if has(x, key)]) for key, label in tagged["labels"].items()]
        tag_signals = [
            {"signal": "A tag, read from a message older than the booking", "note": "from the tagger, a model; not code",
             "rows": [r for r in rows if r["leads"]]},
            {"signal": "Status before booking", "note": "from the tagger; unknown = the customer had written nothing by then",
             "rows": [r for r in (row(k, [x for x in base if mood(x) == k]) for k in list(tagged["statuses"]) + ["unknown"]) if r["leads"]]},
        ]

    return {
        "tag_signals": tag_signals,
        "shop": data["shop"], "as_of_utc": data["as_of_utc"],
        "all": _counts(leads), "base": _counts(base),
        "time_to_booking": [{"group": name, "leads": delay[name]} for name in [n for n, _ in BOOKING_DELAYS] + ["after 30 days", "never"]],
        "not_signals": [
            row("has a booking request on file", [x for x in base if x["has_booking_request"]],
                "the request is the booking, waiting for the shop to accept: not a lead to chase"),
            row("has an abandoned-booking step on file", [x for x in base if not x["has_booking_request"] and x["abandon_step"] is not None],
                "too clean to be behaviour; to confirm with engineering before it is used either way"),
            row("neither", [x for x in base if not x["has_booking_request"] and x["abandon_step"] is None],
                "the leads whose outcome was really open"),
        ],
        "signals": [
            {"signal": "Age of the lead (share that book in the next 30 days)", "rows": ages},
            {"signal": "A pet on file when the record was created", "rows": split((
                ("none", lambda x: x["pets_at_creation"] == 0), ("one", lambda x: x["pets_at_creation"] == 1),
                ("two or more", lambda x: x["pets_at_creation"] >= 2)))},
            {"signal": "A weight on file when the record was created", "rows": split((
                ("no", lambda x: not x["weight_at_creation"]), ("yes", lambda x: x["weight_at_creation"])))},
            {"signal": "Source", "rows": split((
                ("online booking", lambda x: x["source"] == "ob"), ("intake form", lambda x: x["source"] == "if"),
                ("call, text", lambda x: x["source"] not in WORKED_SOURCES)))},
            {"signal": "The customer wrote before booking", "rows": split((
                ("no", lambda x: not wrote(x)), ("yes", lambda x: bool(wrote(x))),
                ("  one message", lambda x: len(wrote(x)) == 1), ("  two or more", lambda x: len(wrote(x)) >= 2)))},
            {"signal": "The staff texted before booking", "note": "the staff text the leads who had not booked, so a lower rate "
                                                                  "does not mean texting hurts",
             "rows": split((
                ("no", lambda x: not texted(x)), ("yes", lambda x: bool(texted(x))),
                ("  first text within a day", lambda x: bool(texted(x)) and first_text_hours(x) <= 24),
                ("  first text in 1 to 3 days", lambda x: bool(texted(x)) and 24 < first_text_hours(x) <= 72),
                ("  first text later", lambda x: bool(texted(x)) and first_text_hours(x) > 72)))},
            {"signal": "The automatic recovery text went out", "rows": split((
                ("no", lambda x: not recovery(x)), ("yes", recovery)))},
            {"signal": "Consent for texts, as recorded now", "note": "not usable: consent is often recorded at booking, so it "
                                                                     "follows the booking",
             "rows": split((
                ("none", lambda x: x["consent_tier"] == "none"), ("flag only", lambda x: x["consent_tier"] == "flag_only"),
                ("explicit", lambda x: x["consent_tier"] == "explicit")))},
            {"signal": "Created on", "rows": split((
                ("a weekday", lambda x: not weekend(x)), ("a weekend", weekend)))},
            {"signal": "A call before booking", "rows": split((
                ("yes", lambda x: bool(_before_booking(x, x["call_at"]))),))},
        ],
        "booked_within_3_days_of_a_customer_message": {"booked_after_writing": len(replied_then_booked), "within_3_days": soon},
        "needs_tags": [] if tagged else ["asked about price", "asked about a time, or limited times", "said which service",
                                         "attitude (status)", "several dogs wanting service"],
    }


def _print_signals(s):
    a, b = s["all"], s["base"]
    print(f"History table, {s['shop']}, data as of {s['as_of_utc']} UTC. Real rows only (the snapshot); code only, no model.")
    print(f"\nTime from the lead record to the first appointment record, all {a['leads']} leads:")
    for r in s["time_to_booking"]:
        print(f"  {r['group']:22} {r['leads']:>5}")
    print(f"\nThe leads a follow-up can still move: not booked one hour after the record was created. "
          f"{b['leads']} leads, {b['booked']} booked later ({_pct(b['rate'])}). Every rate below is over these {b['leads']}.")
    print(f"A signal counts only if it happened before the lead booked. A rate is shown for {MIN_RATE_LEADS} leads or more; "
          f"a group under {TRUST_LEADS} leads is marked \"small\" and settles nothing.\n")
    line = lambda r: (f"  {r['group']:40} {r['leads']:>6} {r['booked']:>7} {_pct(r['rate']):>5}  "
                      f"{'small' if r['small'] else '':6}{r.get('note') or ''}")
    print(f"  {'':40} {'leads':>6} {'booked':>7} {'rate':>5}")
    print("Two groups that look like signals and are not")
    for r in s["not_signals"]:
        print(line(r))
    for sig in s["signals"]:
        print(sig["signal"] + (f"   ({sig['note']})" if sig.get("note") else ""))
        for r in sig["rows"]:
            print(line(r))
    w = s["booked_within_3_days_of_a_customer_message"]
    print(f"\nOf the {w['booked_after_writing']} leads that wrote and then booked, {w['within_3_days']} booked within 3 days "
          f"of their last message. Too few to settle anything.")
    if s["tag_signals"]:
        print("\nFrom the lead tags and statuses (a model read the messages; local rows). A tag or a status counts only when "
              "the message behind it is older than the booking.\nFew of these leads wrote before booking, so every group is "
              "small: the counts settle nothing.")
        for sig in s["tag_signals"]:
            print(sig["signal"] + (f"   ({sig['note']})" if sig.get("note") else ""))
            for r in sig["rows"]:
                print(line(r))
    if s["needs_tags"]:
        print("Not in this table yet, because the leads have not been tagged (`tags --run`): " + "; ".join(s["needs_tags"]) + ".")
    print("Not measurable from the snapshot: how fast the first contact was (the shop almost never texted within an hour), "
          "and no uplift from follow-up can be read from this history.")


def _print(data, show_all):
    f, o = data["funnel"], data["open_leads"]
    print(f"Lead monitor, {data['shop']}, data as of {data['as_of_utc']} UTC")
    print(f"\nFunnel since {data['definitions']['lead_start']}: {f['leads']} leads, {f['booked']} booked "
          f"({f['booked_rate']:.0%}), {f['not_booked']} not booked. {f['deleted_left_out']} deleted records left out.")
    print("  " + ", ".join(f"{LEAD_SOURCES[s]} {v['leads']} ({v['booked']} booked)" for s, v in f["by_source"].items()))
    print(f"\n{'week of':12} {'leads':>6} {'booked':>7} {'not booked':>11}")
    for w in f["by_week"]:
        print(f"{w['week']:12} {w['leads']:>6} {w['booked']:>7} {w['not_booked']:>11}{'' if w['full_week'] else '  (part week)'}")

    for label, key in (("All leads that have not booked", "all"), (f"Leads the agent works on (last {data['definitions']['work_window_days']} days, form or online booking, not skipped)", "worked")):
        s = o[key]
        print(f"\n{label}: {s['leads']}")
        print("  state:    " + ", ".join(f"{k} {v}" for k, v in s["by_state"].items()))
        print("  consent:  " + ", ".join(f"{k} {v}" for k, v in sorted(s["consent"].items())) + f"  (cannot contact: {s['cannot_contact']})")
        print(f"  first staff text, middle wait: {s['median_hours_to_first_staff_text']} hours; got the automatic recovery text: {s['got_recovery_text']}")
        print("  filled:   " + ", ".join(f"{k[4:]} {v}" for k, v in s["fill"].items()) + f", left booking at a known step {s['left_booking_at_a_step']}")
    k = data["task"]
    print(f"\nLeads in the task (the worked ones plus those closed without a booking, real states): {k['leads']}")
    print("  state:    " + ", ".join(f"{s} {n}" for s, n in k["by_state"].items()))
    print("  consent:  " + ", ".join(f"{s} {n}" for s, n in sorted(k["consent"].items()))
          + "   real opt-outs: " + (", ".join(f"{s} {n}" for s, n in sorted(k["opt_out"].items())) or "none"))
    print(f"\nSkipped: {o['skipped']}  " + ", ".join(f"{k} {v}" for k, v in sorted(o["skip_reasons"].items())) + "  (a lead can have several reasons)")
    i = data["intake_forms"]
    print(f"Intake forms: {i['forms']}, linked to a lead by create time {i['linked_to_a_lead']}, unlinked {i['unlinked']}")
    d = data["demo_check"]
    print(f"\nDemo check, leads created {d['window'][0]} to {d['window'][1]}:")
    print(f"  demo on 2026-12-14: {d['demo_2026_12_14']}")
    print(f"  snapshot now:       {d['now']}")

    t = data["threads"]
    print(f"Message history: {t['leads_with_any_message']} of {f['leads']} leads have at least one message, {t['leads_who_wrote']} wrote something")
    rows = [x for x in data["leads"] if (x["state"] in OPEN_STATES if show_all else x["in_task"])]
    print(f"\n{'Every open lead' if show_all else 'Leads in the task'} ({len(rows)}; ids only, no names):")
    print(f"{'customer_id':>11}  {'created':16} {'src':4} {'age':>4}  {'state':19} {'consent':9} {'texts':>5} {'in':>3}  skip")
    for x in rows:
        print(f"{x['customer_id']:>11}  {x['created_local']:16} {x['source']:4} {x['age_days']:>4}  {x['state']:19} "
              f"{x['consent_tier']:9} {x['staff_texts']:>5} {x['inbound_messages']:>3}  {', '.join(x['skip'])}")


def monitor(shop: Shop, show_all=False, quiet=False, by_source=False):
    data = build(shop)
    out = shop.snapshot_path.parent / "leads.json"
    tmp = out.with_name(f"leads.json.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(data, indent=1))
    tmp.chmod(0o600)
    os.replace(tmp, out)      # a reader on another thread (an approval, a conversation) never gets half a file
    if by_source:
        _print_channels(data)
    elif not quiet:
        _print(data, show_all)
        from core import priority      # here, not at the top: core.priority imports this module
        priority.print_bands(shop, data)      # piece T4: leads per band and per rule, counts only
    print(f"\nWritten: {out}")
    return 0


def print_signals(shop: Shop):
    """`leads --signals`: the history table. Reads the snapshot, writes nothing."""
    from core import tags      # here, not at the top: core.tags imports this module
    _print_signals(signals(build(shop), tagged=tags.signal_times(shop)))
    return 0
