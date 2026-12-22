"""state.json: what the page reads (plan sections 1.6 and 1.10).

Built by code from leads.json (states, counts, funnel; see core/leads.py) and from the local snapshot
(first name, pet, message history). No Redshift, no model.

Rules kept here:
- Every record carries `origin`. Today everything is "real" (from the snapshot). Later pieces add
  "simulated" and "typed" records next to these without reshaping.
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

from core.leads import LEAD_SOURCES, MESSAGE_CODES, OPEN_STATES
from core.shop import Shop

ORIGIN_REAL = "real"
STATE_LABELS = {
    "not_contacted": "Not contacted",
    "contacted_no_reply": "Contacted, no reply",
    "replied_not_booked": "Replied, not booked",
    "booked": "Booked",
    "opted_out": "Opted out",
    "handed_off": "Handed off",
}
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


def build_state(shop: Shop, monitor: dict, con: sqlite3.Connection) -> dict:
    """monitor = the dict in leads.json; con = the snapshot (read-only)."""
    con.row_factory = sqlite3.Row
    tz = ZoneInfo(shop.timezone)
    as_of_utc = datetime.strptime(monitor["as_of_utc"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    as_of = as_of_utc.astimezone(tz)
    monday = (as_of - timedelta(days=as_of.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)

    def minutes(dt):
        # wall-clock minutes from that Monday 00:00, so a time of day reads the same on the page
        return int((dt.replace(tzinfo=None) - monday.replace(tzinfo=None)).total_seconds() // 60)

    worked = [x for x in monitor["leads"] if x["worked"]]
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
        leads.append({
            "id": f"c{cid}",
            "customer_id": cid,
            "origin": ORIGIN_REAL,
            "first_name": ((names.get(cid) or "").strip().split(" ")[0]) or f"Lead {cid}",
            "pets": my_pets,
            "source": x["source"],
            "source_label": LEAD_SOURCES.get(x["source"], x["source"]),
            "created_local": x["created_local"],
            "created_min": minutes(created),
            "age_days": x["age_days"],
            "state": x["state"],
            "state_label": STATE_LABELS[x["state"]],
            "state_origin": ORIGIN_REAL,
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
            "worked": len(leads),
            "by_state": by_state,
            "state_labels": {s: STATE_LABELS[s] for s in OPEN_STATES},
            "can_text": sum(l["can_text"] for l in leads),
            "cannot_text": sum(not l["can_text"] for l in leads),
            "consent": w["consent"],
            "skipped": monitor["open_leads"]["skipped"],
            "median_hours_to_first_staff_text": w["median_hours_to_first_staff_text"],
        },
        "leads": leads,
    }
    body = json.dumps(state, sort_keys=True)
    state["version"] = hashlib.sha256(body.encode()).hexdigest()[:12]
    return state


def write_state(shop: Shop, rebuild_leads=True) -> dict:
    """Refresh leads.json from the snapshot (unless told not to), then write state.json."""
    if not shop.snapshot_path.exists():
        raise SystemExit("No snapshot yet. Run: python -m runtime snapshot")
    if rebuild_leads or not leads_path(shop).exists():
        from core import leads
        leads.monitor(shop, quiet=True)
    monitor = json.loads(leads_path(shop).read_text())
    con = sqlite3.connect(f"file:{shop.snapshot_path}?mode=ro", uri=True)
    try:
        state = build_state(shop, monitor, con)
    finally:
        con.close()
    out = state_path(shop)
    tmp = out.with_suffix(".json.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(state, fh, indent=1)
    os.replace(tmp, out)      # the page never reads a half-written file
    return state
