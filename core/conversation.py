"""The Growth Agent's side of a conversation (plan 1.3 step 5, 1.5, 1.7, 1.9; piece 7a).

A conversation is rows in the ledger's conversation log and nothing else: nobody is contacted. The
customer is the simulator (core/simulator.py, origin `simulated`) or, from piece 7b, the user typing
(origin `typed`). Both come in through `customer_says`, which does everything one incoming message needs:

  1. the message is logged, with its origin
  2. guardrails, in code: a STOP word records an opt-out and nothing more is written; a plain request
     for a person hands off at once; the 8th message of the customer hands off
  3. live tags: the tagger reads the conversation and replaces this lead's tags of that origin (1.9)
  4. the reply call: the model answers with ONE action, the tools of plan 1.5:
       reply            a message
       look_up_slots    open first-visit times for a service (`get_open_slots`); the model is called again with them
       book_slot        a local booking through core/bookings.py, which runs the booking guardrails
       hand_off         the lead goes to the hand-off list and the conversation ends
       record_opt_out   an opt-out asked for in other words; the conversation ends, nothing more is written
       mark_declined    "not interested": the follow-up ends, the lead is not suppressed
       send_link        nails only: the shop takes nail trims online, so the booking link is sent
  5. every text the model wants to send is checked before it is stored as delivered: the price half of
     "catalog only" (guardrails.check_quote), known placeholders only, no phone or email. A reply that
     fails is not delivered; the model is told why and asked again, and after MAX_CALLS the lead is handed off.

What the reply call receives is plan section 2, "Reply in a conversation": the lead card as a token,
its tags, the conversation, scrubbed real past messages (only while `use_message_text` is on), open
slots, the whole catalog, the rules; knowledge entries through core/knowledge.py. Owner and pet names
are placeholders, staff are {groomer_N}, times are written in words. Every request goes through
core/model.send and so through the outgoing check, and is logged in `model_calls`.
"""
import json
import re
import sqlite3
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from core import approval, bookings, catalog as shop_catalog, content as shop_content, guardrails, knowledge, ledger, memory
from core import handling, model, outgoing, planner, slots, tags as shop_tags, tools
from core.shop import Shop

CALL = "reply"
MAX_CALLS = 4               # model calls for one customer message: look-ups and retries included
MAX_CHARS = 700             # characters of one reply
MAX_REASON = 300
MAX_SLOTS = 16
REAL_MESSAGES = 12          # newest real written messages shown to the reply call
ACTIONS = ("reply", "look_up_slots", "book_slot", "hand_off", "record_opt_out", "mark_declined", "send_link")
RUN = "conversation"        # the run name guardrail hits of a conversation are recorded under
_BRACES = re.compile(r"\{([^{}]*)\}")
_SLOT = re.compile(r"S[1-9][0-9]?")
_GROOMER = re.compile(r"groomer_[1-9][0-9]?")
OPT_OUT_LINE = "opt-out recorded"

TASK = """# Your task

You are the AI assistant of a dog grooming shop, in a written conversation with one new lead. Each time
the customer writes, you answer with exactly one action. This is a test system: your messages are shown
to a simulated customer or to the shop owner playing the customer. Nothing is sent to a real person.

The actions:
- reply: send `text` to the customer.
- look_up_slots: ask for the open first-visit times of one service. Set `service_key`. You get them and
  are asked again; `text` is ignored. Use it as soon as weight and family are known, before offering a time.
- book_slot: book one of the open times you were shown. Set `slot_id` (for example S3) and `service_key`;
  `text` is the confirmation the customer gets. Book only a time the customer accepted.
- hand_off: pass the lead to a person at the shop. `reason` is the brief for that person. `text` is the one
  line the customer gets. The conversation ends.
- record_opt_out: the customer asked, in any words, not to be contacted. Nothing is sent, so leave `text` empty.
- mark_declined: the customer is not interested. `text` is one short, warm line. Nothing follows it.
- send_link: the customer wants only a nail service. `text` tells them to book it with {booking_link}.

Always fill these, whatever the action: `weight_lbs` (the dog's weight in pounds once the customer has
said it or confirmed the one on file, else 0), `family` (groom, bath or nails once known, else empty) and
`service_key` (the catalog key for that family and weight once both are known, else empty).

Writing `text`:
- Plain text, a few short sentences, in the shop's tone. No sign-off block, no opt-out line.
- Never write a person's name. Write {owner_first_name} and {pet_name}; code fills them in.
- A groomer is written as the placeholder you were shown, for example {groomer_2}. Never describe or rank staff.
- A time is written as its id in braces, for example {S3}; code turns it into "Tue Dec 29 at 10:00 AM".
  You can only offer or confirm a time from the list you were shown.
- A price is written with a dollar sign, for example $80, and must be a listed price from the catalog
  below: say "from $X" for the service that fits weight and family. Do not add prices up into a total,
  do not round, do not state any other amount. Code checks every amount you write.
- Never promise a discount, a package or anything free. Never offer an add-on marked staff or fee.
- No phone number, no email address, no link except {booking_link}.

The customer's status and tags come with each request: a label, sometimes fixed times (days, part of the
day) or one short note, and for most tags one instruction ("Do: ..."). Follow the instruction where the
conversation allows it; a tag with no instruction is a description only. Never quote a note back as the
customer's words, and never tell the customer they were tagged. A tag never overrides a rule above: a
"prefers phone" tag does not allow a call, and a price is still a listed price. The status rules are
enforced by code: an angry customer or an open complaint is handed to the owner before you are asked,
and what you write for an unhappy customer waits for the owner's approval, so write it for the owner to
read first: calm, short, no promotion, no push to book.

Code checks every answer. If a check fails you are told why and asked again; after a few failed tries the
lead is handed to a person.

# The shop

"""

SCHEMA_BASE = {
    "action": {"type": "string", "enum": list(ACTIONS)},
    "text": {"type": "string"},
    "weight_lbs": {"type": "integer"},
    "family": {"type": "string", "enum": ["", "groom", "bath", "nails"]},
    "slot_id": {"type": "string"},
    "reason": {"type": "string"},
}


class Stop(Exception):
    """Nothing more can be done in this run: no key, or the key cannot use the model."""


@dataclass
class Ctx:
    """Everything a conversation reads, opened once by the caller (core/simulator.py, or the server in 7b)."""
    shop: Shop
    led: ledger.Ledger
    con: sqlite3.Connection          # the snapshot, read only
    monitor: dict                    # leads.json
    content: object                  # core.content.Content
    catalog: object                  # core.catalog.Catalog
    inp: object                      # core.slots.Inputs
    tz: object
    client: object = None            # tests only: a stand-in for the model
    tag_list: object = None          # the approved tag list, or None: then no live tags
    names: list = field(default_factory=list)        # owner names of the task's leads, for the outgoing check
    staff_pattern: object = None
    counts: Counter = field(default_factory=Counter)
    after_message: object = None     # called after every message, so the page can follow (state.json)
    _run_id: int = None

    def lead(self, cid):
        return next((x for x in self.monitor["leads"] if x["customer_id"] == cid), None)

    def as_of(self) -> int:
        return planner._epoch(self.monitor["as_of_utc"])

    def clock(self, cid) -> int:
        return self.led.clock(cid, self.as_of())

    def run_id(self) -> int:
        if self._run_id is None:
            self._run_id = self.led.start_run(RUN)
        return self._run_id

    def hit(self, cid, blocks, origin, step=None):
        for b in blocks:
            self.led.add_hit(self.run_id(), cid, step, b.guardrail, b.reason, origin=origin)
            self.counts["guardrail:" + b.reason] += 1

    def told(self):
        if self.after_message:
            self.after_message()


def open_ctx(shop: Shop, led: ledger.Ledger, client=None, after_message=None) -> Ctx:
    """Open what a conversation reads. The caller closes `ctx.con`."""
    from core.state import leads_path
    monitor = json.loads(leads_path(shop).read_text())
    con = sqlite3.connect(f"file:{shop.snapshot_path}?mode=ro", uri=True)
    from zoneinfo import ZoneInfo
    tag_list = shop_tags.load_list(shop)
    in_task = [x["customer_id"] for x in monitor["leads"] if x.get("in_task", x.get("worked"))]
    return Ctx(shop=shop, led=led, con=con, monitor=monitor, content=shop_content.load(shop),
               catalog=shop_catalog.load(shop), inp=slots.load_inputs(con), tz=ZoneInfo(shop.timezone), client=client,
               tag_list=tag_list if tag_list and tag_list["approved"] and tag_list["tags"] else None,
               names=tools.owner_names(con, in_task), staff_pattern=shop_tags._forms_pattern(shop_tags.staff_names(con)),
               after_message=after_message)


# ── what the reply call is given ──
def groomer_names(inp) -> dict:
    """{staff_id: "groomer_3"}: the placeholder a staff member goes by in every model request."""
    return {sid: f"groomer_{i + 1}" for i, sid in enumerate(sorted(inp.staff))}


def schema(catalog) -> dict:
    props = dict(SCHEMA_BASE, service_key={"type": "string", "enum": [""] + list(catalog.services)})
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def shop_rules(shop: Shop, content, catalog) -> str:
    """The shop's content for the reply call: tone, hand-off rule, groomers, then the whole catalog."""
    rules = content.rules
    hand = rules.get("hand_off") or {}
    groomers = rules.get("groomers") or {}
    parts = [
        f"Shop: {shop.name}.",
        "Tone and wording (the shop's own; DEFAULT means the shop has not confirmed it yet):\n" + (content.tone or "(no tone file)"),
        "Hand off at once for: " + ", ".join(hand.get("at_once") or []) + ". Hand off when the customer cannot say: "
        + ", ".join(hand.get("when_customer_cannot_say") or []) + ".",
        "The shop has not answered these yet, so each one is a hand-off, never a guess:\n"
        + "\n".join(f"- {t}" for t in hand.get("topics_not_in_catalog") or []),
        "What the customer is told at a hand-off (use this line, or one like it; promise no time, give no number): \""
        + (hand.get("customer_line") or "").replace("{shop_name}", shop.name) + "\"",
        ("Groomers may be named, by the placeholder only. A request for one is honoured when that groomer has an open "
         "time for the service; otherwise offer the next open time." if groomers.get("may_be_named")
         else "Do not name a groomer."),
        "Never: " + "; ".join((rules.get("price_rule") or {}).get("never") or []) + ".",
        "The booking link ({booking_link}) " + ("is set." if shop.booking_link else
                                                  "is not set yet: the page shows a marker in its place. You may still use the placeholder."),
        "# The catalog\n\n" + shop_catalog.agent_text(catalog),
    ]
    return "\n\n".join(p for p in parts if p)


def system_blocks(shop: Shop, content, catalog) -> list:
    """Knowledge first, then the shop (plan section 2). The same for every reply of one shop, so it is cached."""
    return [knowledge.load(CALL), TASK + shop_rules(shop, content, catalog)]


def slot_list(ctx: Ctx, cid, service_key) -> dict:
    """Open first-visit times for one service on the lead's own clock, as the model is shown them.
    {"service_key", "verified", "slots": [{"id", "day", "start_min", "staff_id", "label", "groomer"}]}"""
    now = slots.local_now(ctx.monitor["as_of_utc"], ctx.tz, ctx.led.clock(cid, None))
    view = slots.view(ctx.inp, ctx.catalog, ctx.content.rules, now, ctx.led.bookings(statuses=["booked"]), service_key=service_key)
    who = groomer_names(ctx.inp)
    # Piece T3, tag rule prefer_slots: the open times that match a "limited times" tag come first, from all
    # 14 days, and are marked. Code picks them, so "which times fit" is not left to the model.
    prefer = care_of(ctx, cid)["prefer"]
    first, rest = [], []
    for day in view["days"]:
        starts = sorted((s, st["staff_id"]) for st in day["staff"] for s in st["starts"])
        chosen = []
        for want in (lambda s: s[0] < 720, lambda s: s[0] >= 720, lambda s: True):
            pick = next((s for s in starts if want(s) and s not in chosen and s[1] not in {c[1] for c in chosen}), None)
            if pick:
                chosen.append(pick)
        match = next((s for s in starts if handling.fits(day["day"], s[0], prefer)), None) if prefer else None
        if match:
            first.append((day, match, True))
        rest += [(day, s, False) for s in sorted(chosen) if s != match]
    out = []
    for day, (start, staff_id), good in (first + rest)[:MAX_SLOTS]:
        out.append({"id": f"S{len(out) + 1}", "day": day["day"], "start_min": start, "staff_id": staff_id,
                    "label": f"{day['label']} at {tools._clock(start)}", "groomer": who.get(staff_id, ""), "fits": good})
    return {"service_key": service_key, "verified": bool(view["verified"]), "slots": out,
            "prefer": (prefer or {}).get("words", "")}


def slots_text(shown, catalog, may_name=True) -> str:
    if shown is None:
        return ("open times: none looked up yet. Once weight and family are known, use look_up_slots with the service key "
                "before you offer a time.")
    name = catalog.service(shown["service_key"]).name
    if not shown["slots"]:
        return f"open times for {shown['service_key']} ({name}): none in the next 14 days. Offer no time; hand off."
    lines = [f"open first-visit times for {shown['service_key']} ({name}); write one as its id in braces, for example {{S1}}:"]
    lines += [f"{s['id']}: {s['label']}" + (f" with {{{s['groomer']}}}" if may_name and s["groomer"] else "")
              + (" (fits the customer's times)" if s.get("fits") else "") for s in shown["slots"]]
    if shown.get("prefer"):
        lines.append(f"the customer's times, from a tag: {shown['prefer']}. "
                     + ("Offer only the times marked as fitting." if any(s.get("fits") for s in shown["slots"])
                        else "No open time in the next 14 days fits: say so and offer the nearest."))
    if not shown["verified"]:
        lines.append("these times are unverified: say the shop will confirm the time.")
    return "\n".join(lines)


def prices_text(catalog, family, weight_lbs) -> str:
    """`get_service_prices` (plan 1.5) for what the conversation has settled, as lines."""
    found = shop_catalog.get_service_prices(catalog, family, weight_lbs or None)
    if not found["known"]:
        return ""
    lines = [f"price lookup for family {family}" + (f", {weight_lbs} lbs:" if weight_lbs else ", weight unknown:")]
    if not found["tier_known"]:
        lo, hi = found["price_range"]
        lines.append(f"the tier is unknown: give the range ${lo:g} to ${hi:g} and book no tier")
    else:
        for s in found["services"]:
            lines.append(f"- {s['key']}: {s['name']}, from ${s['price']:g}, {s['duration']} minutes; includes " + ", ".join(s["includes"]))
        if found["near_edge"]:
            lines.append("the weight is near a band edge: give both prices and say the shop confirms at drop-off")
    if found["addons"]:
        lines.append("add-ons a customer may ask for with it: " + "; ".join(f"{a['name']} ${a['price']:g}" for a in found["addons"]))
    return "\n".join(lines)


def _scrub(ctx: Ctx, cid):
    pairs = approval._scrub_pairs(approval.lead_names(ctx.shop, cid))
    return lambda text: memory.scrub(text, pairs)


def conversation_lines(rows, scrub, with_ids=False) -> tuple:
    """(lines, {"M1": row id}) for a request: who said what, in order. Times are left out on purpose."""
    lines, ids = [], {}
    for i, r in enumerate(rows):
        who = {"agent": "you", "customer": "customer", "system": "system"}[r["sender"]]
        if r["sender"] == "agent" and r["kind"] == "timed":
            who = f"you ({r['channel']}, timed message)"
        elif r["channel"] == "call" and r["sender"] != "system":
            who += " (on the call)"
        mark = f"M{i + 1} " if with_ids else ""
        ids[f"M{i + 1}"] = r["id"]
        lines.append(f"{mark}{who}: {scrub(r['text'])}")
    return lines, ids


def real_history(ctx: Ctx, cid, lead) -> list:
    """The lead's real past messages, scrubbed, when the shop's switch allows them (plan section 2)."""
    if not outgoing.real_messages_allowed(ctx.shop, CALL):
        return []
    try:
        messages = shop_tags.thread(_rows(ctx.con), cid, since=int(lead["created_at"]) - 300)
    except sqlite3.OperationalError:
        return []
    pattern = shop_tags._forms_pattern(tools.owner_names(ctx.con, [cid]))
    lines, _ = shop_tags.render(messages, ctx.tz, shop_tags.scrubber(ctx.shop, cid, ctx.staff_pattern, pattern), REAL_MESSAGES)
    return lines


def _rows(con):
    con.row_factory = sqlite3.Row
    return con


def care_of(ctx: Ctx, cid) -> dict:
    """Piece T3: the lead's status in force, the complaint flag and its tags with their rules, read from
    the ledger now (core/handling.py). The rules need no approved list: they act on the rows that exist."""
    return handling.care(ctx.led, getattr(ctx.content, "tag_list", None) or ctx.tag_list, cid)


def tag_labels(ctx: Ctx, cid) -> list:
    """The lead's tags as labels, real and conversation ones. Never the evidence (plan 1.9)."""
    labels = {t["key"]: t["label"] for t in (ctx.tag_list["tags"] if ctx.tag_list else [])}
    return [f"{labels.get(r['tag'], r['tag'])} ({r['confidence']}, {r['origin']})"
            for r in ctx.led.tags().get(cid, []) if r["tag"] != shop_tags.NO_SIGNAL]


def user_text(ctx: Ctx, cid, shown=None, notes=()) -> str:
    lead, talk = ctx.lead(cid), ctx.led.talk(cid) or {}
    now = ctx.clock(cid)
    local = datetime.fromtimestamp(now, ctx.tz)
    real = real_history(ctx, cid, lead)
    card = tools.get_lead_card(ctx.shop, ctx.con, lead, ctx.led.token(cid), now, ctx.tz)
    rows = ctx.led.conversation(cid)
    lines, _ = conversation_lines(rows, _scrub(ctx, cid))
    settled = [f"weight {talk['weight_lbs']} lbs" if talk.get("weight_lbs") else "weight not known yet",
               f"family {talk['family']}" if talk.get("family") else "family not known yet"]
    if talk.get("service_key"):
        settled.append(f"wanted_service {talk['service_key']}")
    may_name = bool((ctx.content.rules.get("groomers") or {}).get("may_be_named"))
    parts = [
        "now: " + tools._day(local) + ", " + tools._clock(local.hour * 60 + local.minute) + " shop time",
        tools.card_text(card, messages_shown=bool(real)),
        # Piece T3 (plan section 2): the status, and per tag its label, specifics and action. A `detail` goes
        # only while `use_message_text` is on. Never the message behind a tag.
        "\n".join(handling.model_lines(care_of(ctx, cid), ctx.shop.use_message_text)),
        "settled in this conversation: " + ", ".join(settled),
    ]
    if real:
        parts.append("earlier real messages between the shop and this customer, scrubbed, oldest first:\n" + "\n".join(real))
    if talk.get("family"):
        parts.append(prices_text(ctx.catalog, talk["family"], talk.get("weight_lbs")))
    parts.append(slots_text(shown, ctx.catalog, may_name))
    parts.append("the conversation so far, oldest first:\n" + "\n".join(lines))
    parts.append(f"the customer has written {ctx.led.turns(cid)} of {guardrails.MAX_TURNS} messages; "
                 f"at {guardrails.MAX_TURNS} the lead is handed off")
    if notes:
        parts.append("from code, about your last answer:\n" + "\n".join(f"- {n}" for n in notes))
    return "\n\n".join(p for p in parts if p)


# ── checking what the model wants to send ──
def check_text(ctx: Ctx, text, shown=None) -> tuple:
    """(text ready to store, [what is wrong in words], [guardrail blocks]). The text keeps its name
    placeholders; a time id is replaced by its label here, so only a time that was shown can appear."""
    text = " ".join(str(text or "").split())
    if not text:
        return "", ["the text is empty"], []
    wrong = []
    labels = {s["id"]: s["label"] for s in (shown or {}).get("slots", [])}
    known = set(groomer_names(ctx.inp).values())
    for name in set(_BRACES.findall(text)):
        if _SLOT.fullmatch(name):
            if name not in labels:
                wrong.append(f"{{{name}}} is not a time you were shown")
        elif _GROOMER.fullmatch(name):
            if name not in known:
                wrong.append(f"{{{name}}} is not a groomer you were shown")
        elif name not in shop_content.PLACEHOLDERS:
            wrong.append(f"{{{name}}} is not a known placeholder")
    if wrong:
        return "", sorted(wrong), []
    for slot_id, label in labels.items():
        text = text.replace("{" + slot_id + "}", label)
    blocks = guardrails.check_quote(text, shop_catalog.quotable_prices(ctx.catalog))
    wrong += [guardrails.label(b) for b in blocks]
    if memory._EMAIL.search(text) or memory._PHONE.search(text):
        wrong.append("a phone number or an email address")
    if len(text) > MAX_CHARS:
        wrong.append(f"longer than {MAX_CHARS} characters")
    return ("", wrong, blocks) if wrong else (text, [], [])


# ── the tools that change something (plan 1.5) ──
def end(ctx: Ctx, cid, outcome, origin):
    ctx.led.set_talk(cid, origin=origin, status="ended", outcome=outcome)
    ctx.counts["ended:" + outcome] += 1


def hand_off(ctx: Ctx, cid, reason, origin, text="", channel="text", line=True) -> str:
    """Plan 1.5 `hand_off`: the lead goes to the hand-off list and the conversation ends. The customer
    gets one line: the model's when it passed the checks, else the shop's own (rules.yaml).
    line=False: the customer gets no line (the owner rejected a held reply and takes over)."""
    at = ctx.clock(cid)
    line = (text or ((ctx.content.rules.get("hand_off") or {}).get("customer_line") or "")) if line else ""
    if line:
        ctx.led.say(cid, "agent", "reply", line, at, origin=origin, channel=channel, action="hand_off")
    ctx.led.add_event(cid, "hand_off", origin, at, reason=memory.scrub(reason)[:MAX_REASON])
    ctx.led.say(cid, "system", "system", "handed off to a person", at, origin=origin, channel=channel, action="hand_off")
    end(ctx, cid, "handed_off", origin)
    return "ended"


_STATUS_BRIEFS = {
    "status_angry": "Status angry: the customer's last message is angry. The assistant did not reply; please take over.",
    "open_complaint": "Open complaint: the customer raised a problem and wants the shop to deal with it. "
                      "The assistant did not reply; please take over.",
    "tag_hand_off": "A tag on this lead sends it straight to you. The assistant did not reply; please take over.",
}


def status_hand_off(ctx: Ctx, cid, one, origin, channel="text") -> str:
    """Piece T3 (change B): angry, an open complaint, or a tag with the rule hand_off. Code hands the lead
    off; the reply call is not made. The customer gets the shop's fixed line, never one the model wrote."""
    reason = guardrails.hand_off_reason(one)
    ctx.hit(cid, [guardrails.Block("status", reason)], origin)
    ctx.counts["handed off by status"] += 1
    return hand_off(ctx, cid, _STATUS_BRIEFS[reason], origin, channel=channel)


def _state(ctx: Ctx, cid):
    return planner.leads.overlay_state(ctx.lead(cid)["state"], ctx.led.events().get(cid, []))


def store(ctx: Ctx, cid, origin, channel, text, action="", payload=None) -> str:
    """The one place a reply is stored. The status rule is checked again here, just before the text would
    be delivered (`guardrails.check_reply` with the lead's care): "delivered", "held" (it waits for the
    user: an unhappy customer, or a "do not contact" tag nobody answered yet) or "ended" (the lead was
    handed off or is opted out; nothing was delivered)."""
    one = care_of(ctx, cid)
    blocks, rule = guardrails.check_reply(ctx.lead(cid), 0, ctx.led.suppression().get(cid, ()), _state(ctx, cid), one)
    if blocks:
        ctx.hit(cid, blocks, origin, step=action or "reply")
        end(ctx, cid, "opted_out", origin)
        return "ended"
    if rule == "hand_off":
        status_hand_off(ctx, cid, one, origin, channel)
        return "ended"
    if rule == "hold":
        why = guardrails.hold_reason(one)
        ctx.led.hold_reply(cid, text, why, ctx.clock(cid), origin=origin, channel=channel, action=action or "reply",
                           payload=json.dumps(payload or {}))
        ctx.hit(cid, [guardrails.Block("status", why)], origin, step=action or "reply")
        ctx.counts["held for you"] += 1
        return "held"
    ctx.led.say(cid, "agent", "reply", text, ctx.clock(cid), origin=origin, channel=channel, action=action)
    return "delivered"


class HeldRefused(Exception):
    """A held reply that was not released. status = the HTTP status the server answers with."""
    def __init__(self, why, message):
        super().__init__(message)
        self.why, self.message = why, message
        self.status = {"not_found": 404}.get(why, 409)


def release_held(ctx: Ctx, held_id, decision, actor=ledger.ACTOR_USER, text=None, note="") -> str:
    """The user's answer to a reply that waits (piece T3): approve, edit or reject. Returns "open" or
    "ended". Every rule runs again on the lead as it is now, and the text is checked again, the user's own
    edit included: a guardrail is code. `simulate --auto-approve` calls it as the actor `simulate`.

      approve, edit   the text is delivered and what the agent wanted to do is carried out (a booking,
                      the booking link, "not interested")
      reject          nothing is delivered; the lead is handed to the owner, with no line to the customer
    """
    h = ctx.led.held_reply(held_id)
    if h is None:
        raise HeldRefused("not_found", "This reply does not exist")
    if h["status"] != "held":
        raise HeldRefused("not_held", f"This reply is already {h['status']}; nothing was changed")
    if decision not in ("approve", "edit", "reject"):
        raise HeldRefused("unknown_action", "Unknown action")
    cid, origin, channel = h["customer_id"], h["origin"], h["channel"]
    try:
        talk = ctx.led.talk(cid)
        if not talk or talk["status"] == "ended":
            ctx.led.decide_held(held_id, "withdrawn", actor, note="the conversation had ended")
            return "ended"
        one = care_of(ctx, cid)
        blocks, rule = guardrails.check_reply(ctx.lead(cid), 0, ctx.led.suppression().get(cid, ()), _state(ctx, cid), one)
        if blocks:
            ctx.led.decide_held(held_id, "withdrawn", actor, note="the lead is opted out")
            ctx.hit(cid, blocks, origin, step="held reply")
            end(ctx, cid, "opted_out", origin)
            return "ended"
        if rule == "hand_off":
            ctx.led.decide_held(held_id, "withdrawn", actor, note=guardrails.hand_off_reason(one))
            return status_hand_off(ctx, cid, one, origin, channel)
        if one["stop_pending"]:
            raise HeldRefused("confirm_first", "Answer the \"do not contact\" tag first: confirm it, or say it is not a stop request")
        note = " ".join(str(note or "").split())[:MAX_REASON]
        if decision == "reject":
            if not note:
                raise HeldRefused("note_required", "Give a reason")
            ctx.led.decide_held(held_id, "rejected", actor, note=memory.scrub(note))
            return hand_off(ctx, cid, "The owner rejected the assistant's reply and takes over this conversation. Reason: "
                            + memory.scrub(note), origin, channel=channel, line=False)
        final, edited = h["text"], None
        if decision == "edit":
            edited = approval.to_placeholders(text, ctx.shop, approval.lead_names(ctx.shop, cid))
            if not edited or edited == " ".join(h["text"].split()):
                raise HeldRefused("text_required", "The text is empty or unchanged; approve it instead")
            final = edited
        final, wrong, blocks = check_text(ctx, final)
        if wrong:
            if blocks:
                ctx.hit(cid, blocks, origin, step="held reply")
            raise HeldRefused("guardrail", "Not delivered: " + "; ".join(wrong))
        payload = json.loads(h["payload"] or "{}")
        if h["action"] == "book_slot":
            try:
                book_slot(ctx, cid, payload["slot"], payload["service_key"], origin)
            except bookings.Refused as err:
                ctx.led.decide_held(held_id, "withdrawn", actor, note="the time was no longer open")
                return hand_off(ctx, cid, f"A reply that confirmed a booking was approved, but the booking was refused "
                                          f"({err.message}). Please take over this conversation.", origin, channel=channel)
        ctx.led.decide_held(held_id, "approved", actor, note=note, text=edited)
        ctx.led.say(cid, "agent", "reply", final, ctx.clock(cid), origin=origin, channel=channel,
                    action="" if h["action"] == "reply" else h["action"])
        ctx.counts["held replies released"] += 1
        if h["action"] == "book_slot":
            end(ctx, cid, "booked", origin)
        elif h["action"] == "send_link":
            end(ctx, cid, "link_sent", origin)
        elif h["action"] == "mark_declined":
            ctx.led.add_event(cid, "declined", origin, ctx.clock(cid), reason=memory.scrub(str(payload.get("reason") or ""))[:MAX_REASON])
            end(ctx, cid, "declined", origin)
        else:
            return "open"
        return "ended"
    finally:
        ctx.told()


def record_opt_out(ctx: Ctx, cid, reason, origin, channel="text") -> str:
    """Plan 1.5 `record_opt_out`, 1.7: after it nothing more is written for the lead, not even a
    confirmation. The log gets the system line the page shows."""
    at = ctx.clock(cid)
    ctx.led.add_event(cid, "opt_out", origin, at, reason=memory.scrub(reason)[:MAX_REASON])
    ctx.led.say(cid, "system", "system", OPT_OUT_LINE, at, origin=origin, channel=channel, action="record_opt_out")
    end(ctx, cid, "opted_out", origin)
    return "ended"


def book_slot(ctx: Ctx, cid, slot, service_key, origin) -> dict:
    """Plan 1.5 `book_slot`: a local booking of a time that was shown, through core/bookings.py, which runs
    the booking guardrails (no double booking, catalog only, no opt-out). Raises bookings.Refused."""
    with bookings._LOCK:
        return bookings.apply(ctx.led, ctx.inp, ctx.catalog, ctx.monitor, ctx.tz, slot["staff_id"], slot["day"], slot["start_min"],
                              service_key, customer_id=cid, origin=origin, source=f"conversation with {ctx.led.token(cid)}")


# ── live tags (plan 1.9) ──
def live_tags(ctx: Ctx, cid, origin) -> str:
    """After a customer message: the tagger reads the conversation and this lead's tags of that origin
    are replaced. Tags from real history stay. Needs the approved tag list; without one nothing is called."""
    if ctx.tag_list is None:
        ctx.counts["tags:no approved list"] += 1
        return "no_list"
    keys = [t["key"] for t in ctx.tag_list["tags"]]
    lead = ctx.lead(cid)
    log = ctx.led.conversation(cid)
    lines, ids = conversation_lines(log, _scrub(ctx, cid), with_ids=True)
    card = tools.get_lead_card(ctx.shop, ctx.con, lead, ctx.led.token(cid), ctx.clock(cid), ctx.tz)
    text = (tools.card_text(card, messages_shown=True) + "\n\nmessages of a test conversation, oldest first "
            "(\"you\" is the shop's assistant; tag the customer only):\n" + "\n".join(lines))
    request = model.build(shop_tags.tag_system(ctx.tag_list["tags"], ctx.tag_list.get("statuses")), text,
                          shop_tags.tag_schema(keys), call=shop_tags.CALL_TAG)
    try:
        output, outcome = shop_tags._call(ctx.shop, ctx.led, shop_tags.CALL_TAG, request, ctx.names, ctx.client, cid)
    except shop_tags.Stop as err:
        raise Stop(str(err))
    ctx.counts["tagger:" + outcome] += 1
    if output is None:
        return outcome
    found, new = shop_tags.read_answer(output, ids, keys, shop_tags.needs_of(ctx.tag_list["tags"]), ctx.names)
    rows = [{**t, "evidence_message_id": None, "note": f"conversation message {t['evidence_message_id']}"} for t in found]
    ctx.led.set_tags(cid, rows, origin=origin, note="the model found none")
    # Piece T2 (change B, the data half): the same answer carries the customer's status and the complaint
    # flag. It is stored with the conversation's origin, so it never replaces the real status. When the
    # call fails nothing is written and the last status stays. No rule reads it yet (piece T3).
    said = [(f"M{i + 1}", r) for i, r in enumerate(log) if r["sender"] == "customer"]
    mood = shop_tags.read_status(output, [k for k, _ in said], [r["text"] for _, r in said])
    if mood is not None:
        behind = dict(said)[mood["evidence"]]
        ctx.led.set_lead_status(cid, mood["status"], origin, mood["open_complaint"], note=f"conversation message {behind['id']}",
                           last_message_id=ids[mood["last"]], since=behind["at"], complaint_source=mood["complaint_source"])
        ctx.counts["status:" + mood["status"]] += 1
    for t in new:
        ctx.led.add_tag_proposal(cid, t["key"], t["label"], t["description"], t["confidence"], None, origin=origin)
    return outcome


# ── one model call ──
def _ask(ctx: Ctx, cid, request):
    """Send one reply request and log it. Returns (answer dict or None, outcome)."""
    def log(outcome, sent, reason="", result=None):
        result = result or {}
        ctx.led.log_call(CALL, outcome, sent, cid, reason=reason, model=request["model"], request=json.dumps(request),
                         response=result.get("text"), stop_reason=result.get("stop_reason"), usage=result.get("usage"))
        ctx.counts["reply:" + outcome] += 1
    try:
        result = model.send(ctx.shop, request, names=ctx.names, client=ctx.client)
    except outgoing.Refused as err:
        log("refused", False, ",".join(err.reasons))
        return None, "refused"
    except model.NoKey:
        raise Stop(model.NO_KEY)
    except model.Failed as err:
        log("failed", True, err.code)
        if err.code in ("bad_key", "no_permission", "no_model"):
            raise Stop(err.message)
        return None, "failed"
    if result["stop_reason"] == "refusal":
        log("model_refusal", True, "the model declined", result)
        return None, "model_refusal"
    try:
        if result["stop_reason"] != "end_turn":
            raise ValueError(f"stopped with {result['stop_reason']}")
        answer = json.loads(result["text"])
        if not isinstance(answer, dict) or answer.get("action") not in ACTIONS:
            raise ValueError("not the expected JSON")
    except ValueError as err:
        log("invalid", True, str(err)[:200], result)
        return None, "invalid"
    log("written", True, answer["action"], result)
    return answer, "written"


def _settle(ctx: Ctx, cid, answer, origin):
    """Keep what the conversation settled: the weight, the family and the service (plan 1.5 `wanted_service`)."""
    fields = {}
    weight = answer.get("weight_lbs")
    if type(weight) is int and 0 < weight < 400:
        fields["weight_lbs"] = weight
    if answer.get("family") in ("groom", "bath", "nails"):
        fields["family"] = answer["family"]
    if ctx.catalog.service(answer.get("service_key")):
        fields["service_key"] = answer["service_key"]
    if fields:
        ctx.led.set_talk(cid, origin=origin, **fields)


def agent_turn(ctx: Ctx, cid, origin, channel="text") -> str:
    """The reply call for the customer's last message, until one action is carried out. Returns
    "open" (a reply was delivered and the conversation goes on) or "ended"."""
    system = system_blocks(ctx.shop, ctx.content, ctx.catalog)
    shown, notes = None, []
    talk = ctx.led.talk(cid) or {}
    if talk.get("service_key") and talk.get("family") != "nails":
        shown = slot_list(ctx, cid, talk["service_key"])      # a time offered earlier may be gone: always fresh
    # Piece T3: every text goes through `store`, which checks the status rule again and either delivers it
    # or holds it for the user. `holding`: this lead's replies wait, so nothing with an effect happens yet.
    put = lambda text, action="", payload=None: store(ctx, cid, origin, channel, text, action, payload)
    holding = guardrails.hold_reason(care_of(ctx, cid))
    for _ in range(MAX_CALLS):
        request = model.build(system, user_text(ctx, cid, shown, notes), schema(ctx.catalog), call=CALL)
        answer, outcome = _ask(ctx, cid, request)
        if answer is None:
            return hand_off(ctx, cid, f"The assistant could not answer ({outcome}). Please take over this conversation.", origin,
                            channel=channel)
        _settle(ctx, cid, answer, origin)
        action, reason = answer["action"], str(answer.get("reason") or "")
        if action == "record_opt_out":
            return record_opt_out(ctx, cid, reason or "asked not to be contacted", origin, channel)
        if action == "look_up_slots":
            key = answer.get("service_key")
            if not ctx.catalog.service(key):
                notes = ["look_up_slots needs a service_key from the catalog"]
            else:
                shown, notes = slot_list(ctx, cid, key), []
            continue
        text, wrong, blocks = check_text(ctx, answer.get("text"), shown)
        if blocks:
            ctx.hit(cid, blocks, origin, step=action)
        if action == "hand_off":
            # While replies wait for the user, the customer gets the shop's own line, not one the model wrote.
            return hand_off(ctx, cid, reason or "the assistant handed this lead off", origin, text="" if holding else text,
                            channel=channel)
        if action == "mark_declined":
            if text and holding:
                return {"held": "held"}.get(put(text, "mark_declined", {"reason": reason}), "ended")
            if text and put(text, "mark_declined") == "ended":
                return "ended"
            ctx.led.add_event(cid, "declined", origin, ctx.clock(cid), reason=memory.scrub(reason)[:MAX_REASON])
            end(ctx, cid, "declined", origin)
            return "ended"
        if wrong:
            notes = ["your text was not delivered: " + "; ".join(wrong)]
            continue
        if action == "send_link":
            if "{booking_link}" not in text:
                notes = ["send_link needs {booking_link} in the text"]
                continue
            done = put(text, "send_link")
            if done == "delivered":
                end(ctx, cid, "link_sent", origin)
            return "held" if done == "held" else "ended"
        if action == "book_slot":
            slot = next((s for s in (shown or {}).get("slots", []) if s["id"] == answer.get("slot_id")), None)
            key = answer.get("service_key")
            if slot is None or key != (shown or {}).get("service_key"):
                notes = ["book_slot needs a slot_id from the list you were shown and the service_key that list is for"]
                continue
            if holding:         # the booking is made when the user approves the confirmation, not before
                return {"held": "held"}.get(put(text, "book_slot", {"slot": slot, "service_key": key}), "ended")
            try:
                book_slot(ctx, cid, slot, key, origin)
            except bookings.Refused as err:
                ctx.counts["booking refused"] += 1
                shown = slot_list(ctx, cid, key)
                notes = [f"the booking was refused ({err.message}). The open times were looked up again; offer another"]
                continue
            if put(text, "book_slot") == "delivered":
                end(ctx, cid, "booked", origin)
            return "ended"
        return {"delivered": "open", "held": "held"}.get(put(text), "ended")
    return hand_off(ctx, cid, "The assistant's answers kept failing the checks. Please take over this conversation.", origin,
                    channel=channel)


# ── one incoming message ──
def customer_says(ctx: Ctx, cid, text, origin="simulated", channel="text", at=None) -> str:
    """Everything one incoming message needs (see the top of this file). Returns "open" or "ended".
    origin: `simulated` (the simulator) or `typed` (the user as the customer); every row written carries it."""
    if origin not in ledger.BOOKING_ORIGINS:
        raise ValueError("a conversation is simulated or typed, never real")
    lead = ctx.lead(cid)
    if lead is None:
        raise ValueError("not a lead")
    talk = ctx.led.talk(cid)
    if talk and talk["status"] == "ended":
        return "ended"
    at = ctx.clock(cid) if at is None else int(at)
    ctx.led.set_clock(cid, at)
    text = memory.scrub(text)[:MAX_CHARS]
    ctx.led.set_talk(cid, origin=origin)
    ctx.led.say(cid, "customer", "message", text, at, origin=origin, channel=channel)
    ctx.counts["customer messages"] += 1
    for h in ctx.led.held(cid, statuses=["held"]):         # piece T3: a reply that still waited is out of date now
        ctx.led.decide_held(h["id"], "withdrawn", "code", note="the customer wrote again before it was approved")
    try:
        if guardrails.is_stop_message(text):                          # plan 1.7: a STOP word, found by code
            return record_opt_out(ctx, cid, "replied with a STOP word", origin, channel)
        suppressed = ctx.led.suppression().get(cid, ())
        state = planner.leads.overlay_state(lead["state"], ctx.led.events().get(cid, []))
        blocks, action = guardrails.check_reply(lead, ctx.led.turns(cid), suppressed, state)
        if blocks:                                                    # opted out: nothing more is written
            ctx.hit(cid, blocks, origin)
            end(ctx, cid, "opted_out", origin)
            return "ended"
        if guardrails.asks_for_person(text):                          # plan 1.7: hands off at once
            ctx.counts["guardrail:asks_for_a_person"] += 1
            return hand_off(ctx, cid, "The customer asked to talk to a person.", origin, channel=channel)
        live_tags(ctx, cid, origin)
        # Piece T3 (change B): right after the live tagger and before the reply call. Angry, an open
        # complaint or a tag with the rule hand_off: code hands the lead off and the reply call is not made.
        one = care_of(ctx, cid)
        if guardrails.mentions_complaint(text):      # the word scan in code: it holds with no tag list and when the tagger call failed
            one = {**one, "open_complaint": True}
        if guardrails.check_reply(lead, 0, suppressed, state, one)[1] == "hand_off":
            return status_hand_off(ctx, cid, one, origin, channel)
        if action == "hand_off":                                      # plan 1.7: at 8 turns
            ctx.hit(cid, [guardrails.Block("conversation", "max_turns")], origin)
            return hand_off(ctx, cid, f"The conversation reached {guardrails.MAX_TURNS} customer messages without a booking.",
                            origin, channel=channel)
        return agent_turn(ctx, cid, origin, channel)
    finally:
        ctx.told()
