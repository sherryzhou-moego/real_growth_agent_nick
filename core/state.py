"""state.json: what the page reads (plan sections 1.6 and 1.10).

Built by code from leads.json (states, counts, funnel; see core/leads.py) and from the local snapshot
(first name, pet, message history). No Redshift, no model.

Since piece 3a it also holds the plan: each lead's next step and queued message, the approval queue
and what the guardrails blocked, from the ledger (core/ledger.py) through core/planner.evaluate.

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
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from core import guardrails
from core.content import render
from core.leads import CLOSED_STATES, LEAD_SOURCES, MESSAGE_CODES, OPEN_STATES
from core.shop import Shop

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


def build_state(shop: Shop, monitor: dict, con: sqlite3.Connection, plan=None, content=None) -> dict:
    """monitor = the dict in leads.json; con = the snapshot (read-only).

    plan = core.planner.evaluate(...) and content = the shop content it used; without them the
    state has no planned steps and an empty queue.
    """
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
    queue = []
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
                lead_plan["message"] = {
                    "id": m["id"], "status": m["status"], "origin": m["origin"], "step": m["step"],
                    "step_label": lead_plan["step_label"], "channel": m["channel"], "consent_tier": m["consent_tier"],
                    "consent_label": CONSENT_LABELS.get(m["consent_tier"], ""), "written_by": m["written_by"],
                    "text": mask(render(m["text"], shop, first_name if names.get(cid) else "", my_pets[0]["name"] if my_pets else "")),
                    "send": clock_time(m["send_at"]), "reason": m["reason"],
                }
                if m["status"] == "draft":
                    queue.append({**lead_plan["message"], "lead_id": f"c{cid}", "first_name": first_name,
                                  "pet": my_pets[0]["name"] if my_pets else ""})
        shown = d["state"] if d else x["state"]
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
            "events": events,
        })

    f, w = monitor["funnel"], monitor["open_leads"]["worked"]
    by_state = {s: sum(l["state"] == s for l in leads) for s in OPEN_STATES}
    closed = {s: sum(l["state"] == s for l in leads) for s in CLOSED_STATES}
    open_leads = [l for l in leads if l["state"] in OPEN_STATES]
    queue.sort(key=lambda q: (q["send"]["at_min"], q["id"]))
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
            "not_booked_all": monitor["open_leads"]["all"]["by_state"],
        },
        "task": {
            "id": "lead",
            "origin": ORIGIN_REAL,
            "work_window_days": monitor["definitions"]["work_window_days"],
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
        # The approval queue: every draft waiting for the user, oldest send time first. Piece 3b adds the actions.
        "queue": queue,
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
            "state_changes": _count(l["shown_state"] for l in sim_changed),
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


def write_state(shop: Shop, rebuild_leads=True) -> dict:
    """Refresh leads.json from the snapshot (unless told not to), then write state.json."""
    if not shop.snapshot_path.exists():
        raise SystemExit("No snapshot yet. Run: python -m runtime snapshot")
    if rebuild_leads or not leads_path(shop).exists():
        from core import leads
        leads.monitor(shop, quiet=True)
    monitor = json.loads(leads_path(shop).read_text())
    from core import content as shop_content, ledger, planner
    content = shop_content.load(shop)
    led = ledger.open_ledger(shop, monitor["as_of_utc"])
    con = sqlite3.connect(f"file:{shop.snapshot_path}?mode=ro", uri=True)
    try:
        plan = planner.evaluate(monitor, led, content, ZoneInfo(shop.timezone))
        state = build_state(shop, monitor, con, plan=plan, content=content)
    finally:
        con.close()
        led.close()
    out = state_path(shop)
    tmp = out.with_suffix(".json.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(state, fh, indent=1)
    os.replace(tmp, out)      # the page never reads a half-written file
    return state
