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
            older_than_30_days     counted only
          The two marked "guardrail" come from core/guardrails.skip_reasons, with booked and deleted.
In task   `in_task`: a worked lead, or one that would be worked had it not been closed (opted out,
          handed off, declined). The page lists these; `worked` are the open ones among them.
Consent   explicit: marketing texts allowed and consent recorded. flag_only: allowed, no consent
          record. none: cannot be texted ("cannot contact").

Message codes are inferred, not confirmed by engineering (see MESSAGE_CODES).
The output has no names, phones or emails: leads are identified by customer_id only.
"""
import json
import sqlite3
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
WORK_WINDOW_DAYS = 30
FORM_LINK_MINUTES = 10                  # an intake form is linked to an "if" lead created this close to it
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

    # appointments per customer: count and first start
    appts = {r[0]: (r[1], r[2]) for r in con.execute(
        """SELECT customer_id, count(*), min(appointment_date) FROM appointments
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
    for r in con.execute("SELECT customer_id, breed, weight FROM pets WHERE status = 1 OR status IS NULL"):
        pets[r["customer_id"]].append(r)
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
        n_appt, first_appt = appts.get(cid) or appts.get(merged) or (0, None)
        created_ts = created.timestamp()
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
        if age > WORK_WINDOW_DAYS:
            skip.append("older_than_30_days")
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
            "has_weight": any(p["weight"] not in (None, "", "0", "0.0") for p in mypets),
            "abandon_step": abandon.get(cid),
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
            "work_window_days": WORK_WINDOW_DAYS, "message_codes_inferred": MESSAGE_CODES,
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


def _print(data, show_all):
    f, o = data["funnel"], data["open_leads"]
    print(f"Lead monitor, {data['shop']}, data as of {data['as_of_utc']} UTC")
    print(f"\nFunnel since {data['definitions']['lead_start']}: {f['leads']} leads, {f['booked']} booked "
          f"({f['booked_rate']:.0%}), {f['not_booked']} not booked. {f['deleted_left_out']} deleted records left out.")
    print("  " + ", ".join(f"{LEAD_SOURCES[s]} {v['leads']} ({v['booked']} booked)" for s, v in f["by_source"].items()))
    print(f"\n{'week of':12} {'leads':>6} {'booked':>7} {'not booked':>11}")
    for w in f["by_week"]:
        print(f"{w['week']:12} {w['leads']:>6} {w['booked']:>7} {w['not_booked']:>11}{'' if w['full_week'] else '  (part week)'}")

    for label, key in (("All leads that have not booked", "all"), ("Leads the agent works on (last 30 days, form or online booking, not skipped)", "worked")):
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


def monitor(shop: Shop, show_all=False, quiet=False):
    data = build(shop)
    out = shop.snapshot_path.parent / "leads.json"
    out.write_text(json.dumps(data, indent=1))
    out.chmod(0o600)
    if not quiet:
        _print(data, show_all)
    print(f"\nWritten: {out}")
    return 0
