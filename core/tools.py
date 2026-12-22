"""The read tools of plan 1.5, as code: fixed queries, typed arguments, pseudonymised results.

There is no free SQL and the model passes no scope: every function takes the shop from the caller.
What each returns is what plan section 2 allows a model call to receive:

  get_lead_card      a lead as a token with its facts (pet, breed, source, dates). No owner name, no
                     pet name (the model writes {owner_first_name} and {pet_name}; code fills them in
                     locally), no phone, no email, no real message text
  get_open_slots     a few real open first-visit times, each with an id the model refers to
  get_shop_rules     the shop's content: tone, playbook, rules, wording fields
  get_memory         what the owner told the agent while approving drafts (already scrubbed)
  owner_names        not for the model: the owner names the outgoing check looks for

In piece 5 code calls these and puts the results in the request (one call per draft). The pieces
that let the model call tools itself (7a, 8) expose the same functions through the SDK's tool runner.
Everything returned is plain text or plain data with no digit run that reads as a phone number:
dates are written "Tue Dec 29", times "10:00 AM".
"""
import sqlite3
from datetime import datetime

from core import approval, handling, memory, slots
from core.leads import LEAD_SOURCES
from core.shop import Shop

MAX_SLOTS = 6
MAX_FIELD = 60              # characters of a free-text field (breed, weight)
# Words the booking system stores in a name field when no name was given. They name nobody, and as
# "names" they would make the outgoing check refuse every request that says "lead". Found on the
# snapshot of 2026-12-22: 9 of the 45 task leads have the last name "lead".
NOT_NAMES = ("lead", "customer", "client", "unknown")


def owner_names(con: sqlite3.Connection, customer_ids) -> list:
    """First and last names of these leads' owners, for core.outgoing.check. Never sent anywhere."""
    ids = list(customer_ids)
    marks = ",".join("?" * len(ids)) or "NULL"
    names = []
    for first, last in con.execute(f"SELECT first_name, last_name FROM customers WHERE customer_id IN ({marks})", ids):
        names += [n.strip() for n in (first or "", last or "") if n and n.strip() and n.strip().lower() not in NOT_NAMES]
    return names


def _day(dt: datetime) -> str:
    return dt.strftime("%a %b ") + str(dt.day)


def _clock(minute: int) -> str:
    h, m = divmod(int(minute), 60)
    return f"{(h + 11) % 12 + 1}:{m:02d} {'AM' if h < 12 else 'PM'}"


def _days_between(later: int, earlier) -> int:
    return max(0, int((later - int(earlier)) // 86400))


def get_lead_card(shop: Shop, con: sqlite3.Connection, lead: dict, token: str, now: int, tz, names: dict = None) -> dict:
    """lead = the lead's entry in leads.json. names = approval.lead_names(...) for the scrub."""
    from core.state import ABANDON_LABELS, CONSENT_LABELS, STATE_LABELS
    cid = lead["customer_id"]
    names = names if names is not None else approval.lead_names(shop, cid)
    clean = lambda v: memory.scrub(str(v or ""), approval._scrub_pairs(names))[:MAX_FIELD]
    pets = []
    for name, breed, weight in con.execute(
            "SELECT pet_name, breed, weight FROM pets WHERE customer_id = ? AND (status = 1 OR status IS NULL) ORDER BY id", (cid,)):
        pets.append({"name_on_file": bool((name or "").strip()), "breed": clean(breed), "weight": clean(weight)})
    created = datetime.fromtimestamp(lead["created_at"], tz)
    return {
        "token": token,
        "source": LEAD_SOURCES.get(lead.get("source"), lead.get("source") or "unknown"),
        "created": _day(created),
        "days_since_created": _days_between(now, lead["created_at"]),
        "state": STATE_LABELS.get(lead["state"], lead["state"]),
        "left_booking_at": ABANDON_LABELS.get(lead.get("abandon_step"), lead.get("abandon_step")) or "",
        "shop_texts_so_far": int(lead.get("staff_texts") or 0),
        "days_since_first_shop_text": (_days_between(now, lead["first_staff_text_at"])
                                       if lead.get("first_staff_text_at") else None),
        "customer_messages_so_far": int(lead.get("inbound_messages") or 0),
        "days_since_last_customer_message": (_days_between(now, lead["last_inbound_at"])
                                             if lead.get("last_inbound_at") else None),
        "consent": CONSENT_LABELS.get(lead.get("consent_tier"), lead.get("consent_tier") or ""),
        "pets": pets,
        # Piece T3 (change E): MoeGo's automatic "finish your booking" text already went out, and how long ago.
        # None = it did not. So the agent does not repeat the same push.
        "days_since_recovery_text": (_days_between(now, lead["first_recovery_text_at"])
                                     if lead.get("got_recovery_text") and lead.get("first_recovery_text_at") else None),
    }


def card_text(card: dict, messages_shown=False) -> str:
    """The card as lines for a request. Labels are lower case and fixed.
    messages_shown: the request also carries the lead's messages (the tagger), so the card does not say they are hidden."""
    lines = [f"lead: {card['token']}",
             f"source: {card['source']}",
             f"created: {card['created']} ({card['days_since_created']} days ago)",
             f"state: {card['state']}"]
    if card["left_booking_at"]:
        lines.append(f"left the online booking at: {card['left_booking_at']}")
    lines.append(f"texts the shop already sent: {card['shop_texts_so_far']}"
                 + (f" (the first one {card['days_since_first_shop_text']} days ago)"
                    if card["days_since_first_shop_text"] is not None else ""))
    lines.append(f"messages from the customer: {card['customer_messages_so_far']}"
                 + (f" (the last one {card['days_since_last_customer_message']} days ago{'' if messages_shown else '; you cannot see what it said'})"
                    if card["days_since_last_customer_message"] is not None else ""))
    if card.get("days_since_recovery_text") is not None:
        lines.append(f"automatic booking-recovery text already sent: yes, {card['days_since_recovery_text']} days ago "
                     "(a link-only push from the booking system; do not repeat it)")
    if card["consent"]:
        lines.append(f"consent: {card['consent']}")
    if not card["pets"]:
        lines.append("pet: none on file ({pet_name} will read \"your dog\")")
    for i, p in enumerate(card["pets"][:3]):
        bits = ["name on file" if p["name_on_file"] else "no name on file ({pet_name} will read \"your dog\")"]
        if p["breed"]:
            bits.append(f"breed {p['breed']}")
        if p["weight"]:
            bits.append(f"weight on file {p['weight']}")
        lines.append(f"pet {i + 1}: " + ", ".join(bits) + (" ({pet_name} is this pet)" if i == 0 and p["name_on_file"] else ""))
    if len(card["pets"]) > 3:
        lines.append(f"more pets on file: {len(card['pets']) - 3}")
    return "\n".join(lines)


def pick_slots(view: dict, limit=MAX_SLOTS, prefer=None) -> list:
    """A few open times from slots.view: per day the first morning and the first afternoon start.
    prefer (piece T3, tag rule prefer_slots): {"days", "part_of_day"} of a "limited times" tag. The open
    times that match come first, from all 14 days, and are marked `fits`."""
    first, rest = [], []
    for day in view["days"]:
        starts = sorted({s for st in day["staff"] for s in st["starts"]})
        chosen = [next((s for s in starts if s < 720), None), next((s for s in starts if s >= 720), None)]
        match = next((s for s in starts if handling.fits(day["day"], s, prefer)), None) if prefer else None
        if match is not None:
            first.append((day, match, True))
        rest += [(day, s, False) for s in chosen if s is not None and s != match]
    out = []
    for day, s, good in (first + rest)[:limit]:
        out.append({"id": f"S{len(out) + 1}", "day": day["day"], "start_min": s, "label": f"{day['label']} at {_clock(s)}",
                    "fits": good})
    return out


def get_open_slots(shop: Shop, con: sqlite3.Connection, as_of_utc: str, taken=(), clock: int = None, tz=None, prefer=None) -> dict:
    """{"available", "verified", "slots": [{"id", "label", ...}]}. Not available = offer no time.
    prefer: see `pick_slots`; the result then also says what the customer's times are (`prefer`)."""
    from zoneinfo import ZoneInfo
    from core import catalog as shop_catalog, content as shop_content
    try:
        view = slots.view(slots.load_inputs(con), shop_catalog.read(shop), shop_content.load(shop).rules,
                          slots.local_now(as_of_utc, tz or ZoneInfo(shop.timezone), clock), taken)
    except (ValueError, sqlite3.OperationalError, SystemExit) as err:
        return {"available": False, "verified": False, "slots": [], "why": str(err)}
    return {"available": True, "verified": bool(view["verified"]), "slots": pick_slots(view, prefer=prefer),
            "prefer": (prefer or {}).get("words", "")}


def slots_text(open_slots: dict) -> str:
    if not open_slots["slots"]:
        return "open first-visit times: none to offer. Do not offer a time; invite a reply instead."
    lines = ["open first-visit times (real; refer to them by id, at most two):"]
    lines += [f"{s['id']}: {s['label']}" + (" (fits the customer's times)" if s.get("fits") else "") for s in open_slots["slots"]]
    if open_slots.get("prefer"):
        lines.append(f"the customer's times, from a tag: {open_slots['prefer']}. "
                     + ("Offer only the times marked as fitting." if any(s.get("fits") for s in open_slots["slots"])
                        else "No open time in the next 14 days fits: say so and offer the nearest."))
    if not open_slots["verified"]:
        lines.append("these times are unverified: say the shop will confirm the time.")
    return "\n".join(lines)


def get_shop_rules(shop: Shop, content) -> str:
    """The shop's content for a prompt: tone, playbook, the rules a timed message touches, wording fields."""
    rules = content.rules
    steps = "\n".join(f"- {s.id}: {s.label}; channel {s.channel}; for leads in state {', '.join(s.for_states)}; "
                      f"{s.wait_minutes} minutes after {s.after}" for s in content.steps)
    never = (rules.get("price_rule") or {}).get("never") or []
    hours = rules.get("send_hours") or {}
    parts = [
        f"Shop: {shop.name}.",
        "Tone and wording (the shop's own; DEFAULT means the shop has not confirmed it yet):\n" + (content.tone or "(no tone file)"),
        "The playbook, in order:\n" + steps,
        f"Timed messages go out between {hours.get('start')} and {hours.get('end')} shop time. Code enforces it.",
        "Never: " + "; ".join(never) + "." if never else "",
        "Groomers: you are not given staff names for a timed message, so name no groomer.",
        f"The opt-out line the shop uses ({{opt_out_line}}): \"{shop.opt_out_line}\"",
        "The booking link ({booking_link}) " + ("is set." if shop.booking_link else
                                                  "is not set yet: the page shows a marker in its place. You may still use the placeholder."),
        f"The shop's address ({{shop_address}}): {shop.address}" if shop.address else "",
    ]
    return "\n\n".join(p for p in parts if p)


def get_memory(shop: Shop) -> str:
    text = memory.as_text(shop)
    return text or "(nothing yet)"
