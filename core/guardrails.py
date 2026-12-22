"""Guardrails (plan section 1.7). Code only: shop rules and the model cannot change them.

Pure functions on plain dicts: no database, no files, no model. They run twice:
  1. when the lead list is built   core/leads.py calls `skip_reasons` and `is_stop_message`
  2. on every queued message       core/planner.py calls `check_message` before a draft is queued,
                                   and again on every waiting draft each time the plan runs.
     Piece 3b must call `check_message` once more when a draft is approved, and piece 7a must call
     `check_reply` before every reply.

A check returns a list of `Block`; an empty list means allowed. Each block names its guardrail:

  skip          booked (any appointment, a cancelled one included), already a customer, deleted,
                or shares a phone with a client who has an appointment
  opt_out       the suppression list: a STOP word in a real inbound text, the blocked flag, or an
                opt-out recorded in the ledger. After it nothing more is written for that lead
  consent       a call or a text needs marketing texts allowed; an email needs email allowed and
                an address. No permission means no draft
  step          one timed message per playbook step, no step outside the playbook, no more timed
                messages than the playbook has steps, none after the playbook ended
  hours         a timed message never goes out outside the allowed hours (shop time)
  conversation  a reply is allowed at any hour unless the lead opted out; at 8 turns the lead is
                handed off (`check_reply`; first used by piece 7a)

  double_booking  a local booking must fit a computed open slot and takes it (`check_booking`,
                piece 4). The open slots are computed in core/slots.py from appointments that are
                not cancelled; the ledger repeats the check inside its INSERT (Ledger.add_booking)
  catalog       the booking half (`check_booking`): the service must be in the shop's catalog
                and the staff member's role must be one that performs it, so a groom is never
                booked with a bather. The price half (`check_quote`, piece 7a): every price in a
                reply must equal a catalog price of a service or of an add-on a customer may be
                offered; a discount is never promised. It runs on every reply before it is stored
                as delivered (core/conversation.py)

The outgoing check (plan 1.7, last row) is core/outgoing.py: it guards requests to the model, not messages.
"""
import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta

SKIP_REASONS = ("booked", "already_customer", "deleted", "same_phone_as_client")
ENDED_STATES = ("booked", "opted_out", "handed_off", "declined")      # the playbook stops here
TEXT_CHANNELS = ("call", "text")          # the first-step call follows the same consent and hours as a text
CHANNELS = TEXT_CHANNELS + ("email",)
ACTIVE_STATUSES = ("draft", "approved", "delivered")       # a rejected message does not use up its step
MAX_TURNS = 8
# Shop rules set the send hours, but never wider than this.
EARLIEST_START, LATEST_END = time(8, 0), time(21, 0)

# A whole inbound message that is one of these words, or a message that contains one of the phrases.
# Anything said in other words is for `record_opt_out` (the model, piece 7a).
STOP_WORDS = ("stop", "stopall", "stop all", "unsubscribe", "cancel", "end", "quit", "optout", "opt out")
_STOP_PHRASE = re.compile(r"\b(unsubscribe|opt(?:ing)?[ -]?out|stop (?:texting|messaging|contacting|calling|emailing))\b", re.I)


@dataclass(frozen=True)
class Block:
    guardrail: str
    reason: str

    def as_dict(self):
        return {"guardrail": self.guardrail, "reason": self.reason}


def is_stop_message(text) -> bool:
    """True when an inbound text asks to stop, by keyword."""
    if not text:
        return False
    whole = re.sub(r"[^a-z ]", "", text.strip().lower()).strip()
    return whole in STOP_WORDS or bool(_STOP_PHRASE.search(text))


# Piece T2 (docs/tag-change-plan.md, change B): words that mark an open complaint. A second net beside the
# tagger's own answer: the scan can only add a complaint, never remove one.
_COMPLAINT = re.compile(
    r"\b(refunds?|refunded|money back|complaints?|complain(?:ing|ed|s)?|(?:bad|negative|terrible|one[- ]star|1[- ]star) reviews?|"
    r"charge ?backs?|dispute (?:the|this|my) charge|report (?:you|this|the shop)|unacceptable)\b", re.I)


def mentions_complaint(text) -> bool:
    """True when a customer's message holds a complaint word (refund, complaint, bad review and the like)."""
    return bool(text) and bool(_COMPLAINT.search(text))


def skip_reasons(lead) -> list:
    """Why a lead is never contacted. `lead` is None for a record that is not in the lead list."""
    if lead is None:
        return ["deleted"]          # deleted records are left out of the lead list, so an unknown id is treated as one
    out = []
    if lead.get("booked") or lead.get("state") == "booked":
        out.append("booked")
    if lead.get("record_type", "LEAD") != "LEAD":
        out.append("already_customer")
    if lead.get("deleted"):
        out.append("deleted")
    if lead.get("same_phone_as_client"):
        out.append("same_phone_as_client")
    return out


def opt_out_reasons(lead, suppressed=()) -> list:
    """`suppressed`: the origins of the opt-outs the ledger holds for this lead (real, simulated, typed)."""
    out = []
    if lead and lead.get("opt_out"):
        out.append(f"real_{lead['opt_out']}")            # from the snapshot: stop_word or blocked_flag
    out += [f"{origin}_opt_out" for origin in sorted(set(suppressed))]
    if lead and lead.get("state") == "opted_out" and not out:
        out.append("opted_out")
    return out


def check_lead(lead, suppressed=()) -> list:
    """The checks that depend on the lead only. Run when the lead list is built."""
    return ([Block("skip", r) for r in skip_reasons(lead)]
            + [Block("opt_out", r) for r in opt_out_reasons(lead, suppressed)])


def consent_blocks(lead, channel) -> list:
    if channel in TEXT_CHANNELS:
        if lead.get("consent_tier") not in ("explicit", "flag_only"):
            return [Block("consent", "no_text_permission")]
        return []
    if channel == "email":
        return [] if lead.get("email_allowed") else [Block("consent", "no_email_permission_or_address")]
    return [Block("consent", "unknown_channel")]


def parse_hours(send_hours) -> tuple:
    """(start, end) as times, from rules.yaml. Refuses hours wider than the fixed outer limit."""
    start = datetime.strptime(str(send_hours["start"]), "%H:%M").time()
    end = datetime.strptime(str(send_hours["end"]), "%H:%M").time()
    if not (EARLIEST_START <= start < end <= LATEST_END):
        raise ValueError(f"send_hours must lie inside {EARLIEST_START:%H:%M} to {LATEST_END:%H:%M} and start before it ends")
    return start, end


def in_hours(local: datetime, hours) -> bool:
    start, end = hours
    return start <= local.time().replace(tzinfo=None) < end


def next_allowed(local: datetime, hours) -> datetime:
    """The same moment if it is inside the hours, otherwise the next start time."""
    start, _ = hours
    if in_hours(local, hours):
        return local
    day = local if local.time().replace(tzinfo=None) < start else local + timedelta(days=1)
    return day.replace(hour=start.hour, minute=start.minute, second=0, microsecond=0)


def step_blocks(message, history, step_ids, state=None) -> list:
    """history: the lead's other ledger messages ({"step", "status"}); step_ids: the playbook's steps."""
    out = []
    active = [m for m in history if m["status"] in ACTIVE_STATUSES]
    if state in ENDED_STATES:
        out.append(Block("step", f"playbook_ended_{state}"))
    if message["step"] not in step_ids:
        out.append(Block("step", "not_a_playbook_step"))
    if any(m["step"] == message["step"] for m in active):
        out.append(Block("step", "step_already_used"))
    if len(active) >= len(step_ids):
        out.append(Block("step", "more_messages_than_steps"))
    return out


def check_message(lead, message, history, step_ids, hours, tz, suppressed=(), state=None) -> list:
    """Every check for one timed message. Run before it is queued and again while it waits.

    lead      the lead's entry from the lead list (None if it is not in the list)
    message   {"step", "channel", "send_at": epoch seconds}
    history   the lead's other timed messages in the ledger
    state     the lead's state with the ledger applied (simulated outcomes included)
    """
    blocks = check_lead(lead, suppressed)
    if lead is None:
        return blocks
    blocks += consent_blocks(lead, message["channel"])
    blocks += step_blocks(message, history, step_ids, state or lead.get("state"))
    if not in_hours(datetime.fromtimestamp(message["send_at"], tz), hours):
        blocks.append(Block("hours", "outside_send_hours"))
    return blocks


def check_reply(lead, turns, suppressed=(), state=None):
    """A reply inside a conversation. Returns (blocks, action): action is "hand_off" at MAX_TURNS.

    Any hour is allowed; a reply is not a playbook step. First used by piece 7a.
    """
    blocks = [Block("opt_out", r) for r in opt_out_reasons(lead, suppressed)]
    if state == "opted_out" and not blocks:
        blocks.append(Block("opt_out", "opted_out"))
    return blocks, ("hand_off" if not blocks and turns >= MAX_TURNS else None)


_AMOUNT = re.compile(r"\$\s?(\d+(?:,\d{3})*(?:\.\d{1,2})?)|(?<![\w.])(\d+(?:\.\d{1,2})?)\s?(?:dollars?|bucks|usd)\b", re.I)
_DISCOUNT = re.compile(r"\d+\s?%\s?(?:off|discount)|\bhalf[ -]price\b|\bfor free\b|\bfree of charge\b|\bon the house\b", re.I)
_PERSON = re.compile(r"\b(?:talk|speak|chat)(?:ing)? (?:to|with) (?:a |an |the |some)?(?:real |actual |live )?"
                     r"(?:person|human|someone|somebody|manager|owner|staff|groomer)\b|\b(?:real|actual|live) (?:person|human)\b"
                     r"|\bcall me\b|\bhave (?:someone|somebody) call\b", re.I)


def quoted_amounts(text) -> list:
    """Every money amount a message states: "$80", "$ 80.00", "80 dollars"."""
    return [float((a or b).replace(",", "")) for a, b in _AMOUNT.findall(text or "")]


def check_quote(text, prices) -> list:
    """The price half of "catalog only" (plan 1.7). prices = core.catalog.quotable_prices(...): the listed
    price of every service and of every add-on a customer may be offered. A reply that states any other
    amount, or promises a discount or something free, is blocked. Run on every reply before it is delivered."""
    blocks = []
    if any(a not in prices for a in quoted_amounts(text)):
        blocks.append(Block("catalog", "price_not_in_catalog"))
    if _DISCOUNT.search(text or ""):
        blocks.append(Block("catalog", "invented_discount"))
    return blocks


def asks_for_person(text) -> bool:
    """True when an incoming message asks for a person in plain words (plan 1.7: hand off at once).
    Anything said in other words, and every complaint, is the model's judgment (`hand_off`)."""
    return bool(_PERSON.search(text or ""))


def check_booking(booking, free, service=None, staff_role=None, roles=(), lead=None, suppressed=()) -> list:
    """A local booking (plan 1.7: no double booking, and the booking half of catalog only).

    booking     {"start_min", "end_min"}: minutes from midnight on the booking's day, shop time
    free        that staff member's free stretches on that day, [(start, end)], as core/slots.py
                computes them: availability inside shop hours, minus real booked services and blocks
                that are not cancelled, minus the live local bookings, and nothing before the clock
    service     the catalog's entry for the booking's service key, None when the key is not in it
    staff_role  the staff member's role; roles: the roles the catalog lets perform that service
    lead        the lead's entry when the booking is for a lead; an opted-out lead gets no booking
    """
    blocks = []
    if service is None:
        blocks.append(Block("catalog", "unknown_service"))
    elif staff_role not in roles:
        blocks.append(Block("catalog", "staff_cannot_perform"))
    start, end = booking["start_min"], booking["end_min"]
    if not (end > start and any(s <= start and end <= e for s, e in free)):
        blocks.append(Block("double_booking", "slot_not_open"))
    if lead is not None or suppressed:
        blocks += [Block("opt_out", r) for r in opt_out_reasons(lead, suppressed)]
    return blocks


# How a block reads in the page and in the command's output.
REASON_LABELS = {
    "slot_not_open": "This time is not open: it is taken, outside the hours, in the past or more than 14 days ahead",
    "unknown_service": "The service is not in the shop's catalog",
    "price_not_in_catalog": "The reply states a price that is not a catalog price",
    "invented_discount": "The reply promises a discount or something free",
    "max_turns": "8 customer messages: handed off to a person",
    "asks_for_a_person": "The customer asked for a person",
    "staff_cannot_perform": "This staff member's role does not perform this service",
    "no_text_permission": "No permission for marketing texts on file, so no call or text is drafted",
    "no_email_permission_or_address": "No email permission, or no address on file",
    "unknown_channel": "Unknown channel",
    "booked": "Has an appointment (a cancelled one counts)",
    "already_customer": "Already a customer",
    "deleted": "Record deleted or unknown",
    "same_phone_as_client": "Shares a phone with a client who has an appointment",
    "real_stop_word": "Opted out: replied STOP in the real messages",
    "real_blocked_flag": "Opted out: messages are blocked on the record",
    "real_opt_out": "Opted out (real)",
    "simulated_opt_out": "Opted out in the simulation",
    "typed_opt_out": "Opted out (typed by you as the customer)",
    "opted_out": "Opted out",
    "not_a_playbook_step": "Not a step of the playbook",
    "step_already_used": "This step already has a message",
    "more_messages_than_steps": "The playbook has no steps left",
    "outside_send_hours": "Outside the allowed hours",
    "playbook_ended_booked": "Booked: the follow-up is over",
    "playbook_ended_opted_out": "Opted out: nothing more is written",
    "playbook_ended_handed_off": "Handed off to a person",
    "playbook_ended_declined": "Not interested: the follow-up is over",
}


def label(block) -> str:
    return REASON_LABELS.get(block.reason, block.reason)
