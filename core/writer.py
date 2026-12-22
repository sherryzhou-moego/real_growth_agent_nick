"""The model writes the timed messages (plan 1.3 step 3, section 2; piece 5).

`plan` still queues every due lead's draft with the placeholder template, so the product works
with no API key. This module then replaces a draft's wording with the model's:

  first write   a waiting draft that still carries the template text gets the model's text in place
  rewrite       a draft the user commented on ("Ask for a rewrite") gets a new draft with the model's
                text (`Ledger.add_rewrite`); the old one is closed as "rewritten". The new draft waits
                for approval again (plan 1.3 step 4)

One call per draft, "Write a timed message" in plan section 2. What the request holds:
  system    knowledge entries (rules part only), then the shop's content: files git tracks
  user      the owner's saved feedback (shops/<shop>/memory/feedback.jsonl, scrubbed), the lead as a
            token with its facts, the step that is due, a few real open times, and for a rewrite the
            draft and the owner's comment
Never in it: the owner's or the pet's name (the model writes {owner_first_name} and {pet_name}),
a phone, an email, real message text. `core.model.send` runs the outgoing check on every request.

The model does not queue anything itself. It returns JSON (structured output) with the arguments
of plan 1.5's `write_draft`: decision, text, slots, reason. Code checks that answer (`validate`),
fills the chosen open times in, and writes to the ledger. The guardrails of plan 1.7 run before the
call (a draft a guardrail blocks is not written for) and again when the user approves.

Every call and every refused request is a row in the ledger's `model_calls`: the log of exactly
what went to the model.
"""
import json
import re
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo

from core import apikey, approval, guardrails, handling, knowledge, ledger, memory, model, outgoing, planner, tools
from core import catalog as shop_catalog
from core import content as shop_content
from core.shop import Shop

CALL = "write_timed_message"
MAX_CHARS = {"call": 600, "text": 480, "email": 1000}
MAX_NOTE = 300
ASK_OWNER = "Ask owner: "
SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["write", "ask_owner"]},
        "text": {"type": "string"},
        "slots": {"type": "array", "items": {"type": "string"}},
        "reason": {"type": "string"},
    },
    "required": ["decision", "text", "slots", "reason"],
    "additionalProperties": False,
}
_BRACES = re.compile(r"\{([^{}]*)\}")
_TIME = re.compile(r"time_([1-9])")
_STATUS = {"not_found": 404, "model_failed": 502, "invalid": 502, "model_refusal": 502}

TASK = """# Your task

You are the Growth Agent of a pet grooming shop. You write one timed follow-up message for one new lead: a person who started an online booking or sent an intake form and has not booked. The shop's owner reads every message and approves, edits or rejects it before anything else happens. Nothing you write is sent to anyone by this program.

The knowledge entries above are true for any shop. The shop's content below wins where the two differ. Consent, send hours, which step is due and opt-outs are enforced by code: do not work around them and do not ask for an exception.

# What you are given, and what you never see

The lead is a token. You are never given the owner's name, the pet's name, a phone number or an email address, and you must not write any. Use these placeholders; code fills them in on the owner's machine:

- {owner_first_name}: the owner's first name
- {pet_name}: the pet's name, or "your dog" when none is on file
- {shop_name}, {booking_link}, {opt_out_line}, {shop_address}: the shop's wording
- {time_1}, {time_2}: open times you chose. List their ids in `slots`, in the same order: `slots[0]` is {time_1}. Offer only times from the list you are given, at most two. With no list, offer no time.

You cannot see past messages. For a lead who wrote to the shop you know only that they wrote, not what they said: do not pretend to know, and do not restart with a full introduction either.

What you do get from the lead's messages is its status and its tags: a label, sometimes fixed times (days, part of the day) or one short note, and for most tags one instruction ("Do: ..."). Follow the instruction where the step allows it. A tag with no instruction is a description only. Never quote a note back as the customer's words. The status rules are enforced by code: an angry customer, an open complaint and a "do not contact" tag never reach you, and an unhappy customer gets no nudge.

A lead with no messages on file: the request says so and names what the record holds. Say only that. With no pet on file do not guess one. Never imply the customer wrote to the shop.

A timed message names no service and no price: no lead record says which service is wanted. The one exception is a "price lookup" block in the request: it is there only when the lead asked about price and its weight and service are known. Then you may state that service's listed price as "from $X", exactly as given, and name that service. Without that block write no amount at all: ask the dog's weight instead when a tag says the customer asked about price. Code checks every amount. No discount, no offer.

The owner's saved feedback on earlier drafts comes with each request. Follow it: an edit shows the wording the owner prefers, a rejection or a comment says what to avoid. It applies to later drafts of the same kind, not only to the draft it was given on.

# Your answer

JSON with four fields.
- `decision`: "write", or "ask_owner" when something on the card makes the due message wrong and the owner should decide.
- `text`: the message, with placeholders. For a call it is what the agent says when the call is answered. Empty for "ask_owner".
- `slots`: the ids of the open times used in the text, in order. Empty when none.
- `reason`: one short sentence for the owner: why this wording, or what you need the owner to decide. No names.

# This shop

"""


class Refused(Exception):
    """Nothing was written for this draft. status = the HTTP status the server answers with."""
    def __init__(self, why, message, detail=None):
        super().__init__(message)
        self.why, self.message, self.detail = why, message, detail or []
        self.status = _STATUS.get(why, 409)


def conversation_prices(found) -> str:
    """The price lookup block of a request, or '' when no price may be stated (handling.price_lookup)."""
    if not found:
        return ""
    family, weight, got = found
    lines = [f"price lookup (the lead asked about price; family {family}, {weight} lbs). You may state one of these, as \"from $X\":"]
    lines += [f"- {s['name']}: from ${s['price']:g}" for s in got["services"]]
    if got["near_edge"]:
        lines.append("the weight is near a band edge: give both prices and say the shop confirms at drop-off")
    return "\n".join(lines)


def system_blocks(shop: Shop, content) -> list:
    """Knowledge first, then the shop's content (plan section 2). Both are the same for every draft."""
    return [knowledge.load(CALL), TASK + tools.get_shop_rules(shop, content)]


def writable(msg) -> str:
    """'rewrite', 'first' or '' for a timed message row: what this module may do with it."""
    if msg is None or msg["status"] != "draft":
        return ""
    if msg["rewrite_requested"]:
        return "rewrite"
    return "first" if msg["written_by"] == "template" else ""


def user_text(card: dict, step, msg, now_local: datetime, due_local: datetime, open_slots: dict, memory_text: str,
              history=(), comment=None, care_lines=(), first_lines=(), prices="") -> str:
    """care_lines: the status and the tags (handling.model_lines; piece T3, plan section 2). first_lines: change E,
    for a lead with no messages on file. prices: the price lookup, only when a price may be stated."""
    late = (now_local.date() - due_local.date()).days
    parts = [
        "the owner's feedback on earlier drafts (oldest first):\n" + memory_text,
        "now: " + tools._day(now_local) + ", " + tools._clock(now_local.hour * 60 + now_local.minute) + " shop time",
        tools.card_text(card),
    ]
    if care_lines:
        parts.append("\n".join(care_lines))
    if first_lines:
        parts.append("\n".join(first_lines))
    parts.append(f"step due: {step.id} ({step.label}), channel {msg['channel']}\n"
                 + (f"due since: {tools._day(due_local)} ({late} days late)" if late > 0 else "due: now"))
    if history:
        parts.append("earlier timed messages for this lead: " + "; ".join(history))
    if prices:
        parts.append(prices)
    parts.append(tools.slots_text(open_slots))
    if comment is not None:
        parts.append("This is a rewrite. The draft the owner saw:\n\"" + msg["text"] + "\"\n"
                     "The owner's comment:\n\"" + comment + "\"")
    return "\n\n".join(parts)


def validate(output, channel, open_slots: dict, prices=()) -> tuple:
    """(text ready to store, []) or ("", [what is wrong]). The text keeps its placeholders, except the
    open times, which are filled in here: only a time from the list can appear.
    prices: the amounts this message may state (handling.timed_prices); empty = no amount at all."""
    wrong = []
    text = " ".join(str(output.get("text") or "").split())
    chosen = output.get("slots") or []
    labels = {s["id"]: s["label"] for s in open_slots["slots"]}
    if not text:
        return "", ["empty text"]
    if any(c not in labels for c in chosen) or len(chosen) > 2:
        wrong.append("a time that is not in the list of open times")
    for name in _BRACES.findall(text):
        t = _TIME.fullmatch(name)
        if t:
            if int(t.group(1)) > len(chosen):
                wrong.append(f"{{{name}}} without a chosen open time")
        elif name not in shop_content.PLACEHOLDERS:
            wrong.append("an unknown placeholder")
    if wrong:
        return "", sorted(set(wrong))
    for i, c in enumerate(chosen):
        text = text.replace("{time_%d}" % (i + 1), labels[c])
    # The price guardrail on a timed message (piece T3): a catalog price only, and only when one may be stated.
    wrong += [guardrails.label(b) for b in guardrails.check_timed_quote(text, prices)]
    if memory._EMAIL.search(text) or memory._PHONE.search(text):
        wrong.append("a phone number or an email address")
    # What every text and email must carry (knowledge: consent-and-opt-out). Code adds it when the
    # model left it out, so it cannot be missing.
    if channel == "email" and "{shop_address}" not in text:
        text += " {shop_name}, {shop_address}."
    if channel in ("text", "email") and "{opt_out_line}" not in text:
        text += " {opt_out_line}"
    if len(text) > MAX_CHARS[channel]:
        wrong.append(f"longer than {MAX_CHARS[channel]} characters")
    return ("", wrong) if wrong else (text, [])


def prepare(shop: Shop, led: ledger.Ledger, monitor: dict, content, tz, message_id, con: sqlite3.Connection,
            assign_token=True) -> dict:
    """Everything one call needs, read under the lock. Raises Refused when there is nothing to write."""
    msg = led.message(message_id)
    if msg is None:
        raise Refused("not_found", "This message does not exist")
    kind = writable(msg)
    if not kind:
        raise Refused("not_writable", "The agent writes only a waiting draft that still has the placeholder wording, "
                                      "or one you asked to rewrite")
    cid = msg["customer_id"]
    lead = next((x for x in monitor["leads"] if x["customer_id"] == cid), None)
    d = planner.evaluate(monitor, led, content, tz)["leads"].get(cid)
    if lead is None or d is None or not d["message"] or d["message"]["id"] != message_id:
        raise Refused("guardrail", "This is not the lead's waiting message")
    if d["blocks"]:
        from core.guardrails import label
        raise Refused("guardrail", "A guardrail blocks this message, so nothing was written", [label(b) for b in d["blocks"]])
    who = approval.lead_names(shop, cid)
    step = content.step(msg["step"])
    now = d["now"]
    token = led.token(cid) if assign_token else "L-0000"
    card = tools.get_lead_card(shop, con, lead, token, now, tz, names=who)
    # Piece T3: the lead's status and tags (labels, specifics, actions), approved by the user on 2026-12-22
    # (docs/tag-change-plan.md section 10). A tag's `detail` goes only while `use_message_text` is on.
    one = d.get("care") or handling.care(led, content.tag_list, cid)
    open_slots = tools.get_open_slots(shop, con, monitor["as_of_utc"], led.bookings(statuses=["booked"]),
                                      led.clock(cid, None), tz, prefer=one["prefer"])
    found = None
    if one["quote_price"] and led.talk(cid):        # a price may be stated only for a lead who asked about price
        found = handling.price_lookup(shop_catalog.read(shop), one, led.talk(cid), handling.weight_on_file(con, cid))
    prices = conversation_prices(found)
    history = [f"{m['step']} ({m['status']})" for m in led.messages(cid) if m["id"] != message_id and not m["rewrite_of"]
               and m["step"] != msg["step"]]
    comment = None
    if kind == "rewrite":
        acts = [a for a in led.actions(message_id) if a["action"] == "comment"]
        comment = memory.scrub(acts[-1]["note"] if acts else "", approval._scrub_pairs(who))
    text = user_text(card, step, msg, datetime.fromtimestamp(now, tz), datetime.fromtimestamp(msg["due_at"] or now, tz),
                     open_slots, tools.get_memory(shop), history, comment,
                     care_lines=handling.model_lines(one, shop.use_message_text),
                     first_lines=handling.first_message_lines(lead, now) if step.first_contact else (), prices=prices)
    in_task = [x["customer_id"] for x in monitor["leads"] if x.get("in_task", x.get("worked"))] + [cid]
    return {"message_id": message_id, "customer_id": cid, "kind": kind, "channel": msg["channel"], "who": who,
            "open_slots": open_slots, "names": tools.owner_names(con, in_task),
            "prices": {float(s["price"]) for s in found[2]["services"]} if found else set(),
            "request": model.build(system_blocks(shop, content), text, SCHEMA)}


def finish(shop: Shop, led: ledger.Ledger, job: dict, result: dict) -> dict:
    """Check the model's answer and write it to the ledger. Returns {"outcome", "message_id", "reason"}."""
    log = lambda outcome, reason="": led.log_call(
        CALL, outcome, True, job["customer_id"], job["message_id"], reason=reason, model=job["request"]["model"],
        request=json.dumps(job["request"]), response=result["text"], stop_reason=result["stop_reason"], usage=result["usage"])
    mid = job["message_id"]
    if result["stop_reason"] == "refusal":
        log("model_refusal", "the model declined")
        return {"outcome": "model_refusal", "message_id": mid, "reason": "The model declined to write this one"}
    try:
        if result["stop_reason"] != "end_turn":
            raise ValueError(f"stopped with {result['stop_reason']}")
        output = json.loads(result["text"])
        if not isinstance(output, dict) or output.get("decision") not in ("write", "ask_owner"):
            raise ValueError("not the expected JSON")
    except ValueError as err:
        log("invalid", str(err)[:200])
        return {"outcome": "invalid", "message_id": mid, "reason": "The model's answer could not be used"}
    note = approval.to_placeholders(memory.scrub(str(output.get("reason") or "")), shop, job["who"])[:MAX_NOTE]
    if output["decision"] == "ask_owner":
        led.set_note(mid, ASK_OWNER + (note or "the agent did not say why"))
        log("ask_owner", note)
        return {"outcome": "ask_owner", "message_id": mid, "reason": note}
    text, wrong = validate(output, job["channel"], job["open_slots"], job.get("prices") or ())
    if wrong:
        log("invalid", "; ".join(wrong))
        return {"outcome": "invalid", "message_id": mid, "reason": "The model's draft was not usable: " + "; ".join(wrong)}
    text = approval.to_placeholders(text, shop, job["who"])
    try:
        if job["kind"] == "rewrite":
            mid = led.add_rewrite(mid, text, written_by="model", agent_note=note)
        elif not led.set_model_text(mid, text, agent_note=note):
            raise ledger.Refused("changed", "the draft was changed while the agent was writing")
    except ledger.Refused as err:
        log("invalid", str(err))
        return {"outcome": "invalid", "message_id": job["message_id"], "reason": str(err).capitalize()}
    log("written")
    return {"outcome": "written", "message_id": mid, "reason": note}


def _open(shop: Shop):
    from core.state import leads_path
    monitor = json.loads(leads_path(shop).read_text())
    return monitor, shop_content.load(shop), ZoneInfo(shop.timezone), sqlite3.connect(f"file:{shop.snapshot_path}?mode=ro", uri=True)


def write_one(shop: Shop, message_id, client=None) -> dict:
    """Write (or rewrite) one draft with the model. Raises Refused when nothing was written.
    `client` is for tests; without it the key the user saved is used."""
    if client is None and apikey.load(shop) is None:
        raise Refused("no_key", model.NO_KEY)
    with approval._LOCK:
        monitor, content, tz, con = _open(shop)
        try:
            with ledger.session(shop) as led:
                job = prepare(shop, led, monitor, content, tz, message_id, con)
        finally:
            con.close()
    failure = None
    try:
        result = model.send(shop, job["request"], names=job["names"], client=client)      # the lock is not held while waiting
    except outgoing.Refused as err:
        failure = ("refused", False, ",".join(err.reasons),
                   Refused("outgoing", "Not sent: the outgoing check found " + ", ".join(outgoing.REASONS[r] for r in err.reasons)
                           + " in the request. The draft keeps its wording.", err.reasons))
    except model.NoKey:
        raise Refused("no_key", model.NO_KEY)
    except model.Failed as err:
        failure = ("failed", True, err.code, Refused("model_failed", err.message, [err.code]))
    with approval._LOCK:
        with ledger.session(shop) as led:
            if failure:
                outcome, sent, reason, refusal = failure
                led.log_call(CALL, outcome, sent, job["customer_id"], message_id, reason=reason, model=job["request"]["model"],
                             request=json.dumps(job["request"]))
                raise_after = refusal
            else:
                raise_after = None
                done = finish(shop, led, job, result)
    if raise_after:
        raise raise_after
    if done["outcome"] in ("invalid", "model_refusal"):
        raise Refused(done["outcome"], done["reason"])
    return {"ok": True, **done}


def log_view(shop: Shop, limit=30) -> dict:
    """The log of what went to the model, for the page: the newest calls, each with the part of its
    request that differs (the user message), and the system prompt of the newest sent call once.
    Requests hold tokens and placeholders, no names; `mask` is applied all the same."""
    from core import leads
    from core.state import mask
    led = ledger.open_ledger(shop, leads.snapshot_as_of(shop))
    try:
        rows = led.calls(limit=limit)
    finally:
        led.close()
    tz, calls, system = ZoneInfo(shop.timezone), [], ""
    big = _mask_long
    for r in rows:
        request = json.loads(r["request"]) if r["request"] else None
        if request and not system:
            system = "\n\n".join(b["text"] for b in request.get("system", []))
        calls.append({
            "id": r["id"], "at_local": datetime.fromtimestamp(r["at"], tz).strftime("%Y-%m-%d %H:%M"), "call": r["call"],
            "message_id": r["message_id"], "sent": bool(r["sent"]), "outcome": r["outcome"], "reason": mask(r["reason"]),
            "model": r["model"], "stop_reason": r["stop_reason"],
            "input_tokens": r["input_tokens"], "output_tokens": r["output_tokens"], "cache_read_tokens": r["cache_read_tokens"],
            "user": big(request["messages"][0]["content"]) if request else "",
            "response": big(r["response"] or ""),
        })
    return {"model": model.MODEL, "use_message_text": shop.use_message_text, "calls": calls, "system": _mask_long(system)}


def _mask_long(text) -> str:
    """`mask` cuts long text; a logged request is long, so mask it piece by piece."""
    from core.state import MAX_TEXT, mask
    return "".join(mask(text[i:i + MAX_TEXT]) for i in range(0, min(len(text), 60000), MAX_TEXT))


def pending(led: ledger.Ledger) -> list:
    """Ids of the drafts a bulk run writes: template drafts the model has not looked at, and rewrites."""
    return [m["id"] for m in led.messages(statuses=["draft"])
            if writable(m) == "rewrite" or (writable(m) == "first" and not m["agent_note"])]


def run(shop: Shop, dry_run=False, limit=None, client=None) -> int:
    """`python -m runtime write`: every pending draft, one call each. Prints counts only.
    --dry-run builds each request and runs the outgoing check, calls nothing and writes nothing."""
    monitor, content, tz, con = _open(shop)
    try:
        led = ledger.open_ledger(shop, monitor["as_of_utc"])
        try:
            from core import priority      # piece T4: the band orders the drafts; it adds and drops none
            ids = priority.order_messages(monitor, led, content, tz, con, pending(led))[:limit]
            if dry_run:
                would, refused, skipped, size = 0, {}, 0, 0
                for mid in ids:
                    try:
                        job = prepare(shop, led, monitor, content, tz, mid, con, assign_token=False)
                    except Refused:
                        skipped += 1
                        continue
                    found = outgoing.problems(job["request"], job["names"])
                    for r in found:
                        refused[r] = refused.get(r, 0) + 1
                    would += not found
                    size = max(size, len(json.dumps(job["request"])))
        finally:
            led.close()
    finally:
        con.close()
    key = apikey.status(shop)["set"]
    if dry_run:
        print(f"Dry run, {shop.slug}: {len(ids)} drafts to write. Nothing was sent and nothing was written.")
        print(f"  would be sent: {would}   blocked by a guardrail: {skipped}   refused by the outgoing check: "
              f"{len(ids) - would - skipped}" + (f" ({', '.join(f'{k} {v}' for k, v in sorted(refused.items()))})" if refused else ""))
        print(f"  largest request: {size} characters   model: {model.MODEL}   API key set: {'yes' if key else 'no'}")
        return 0
    if client is None and not key:
        print(f"No API key is set, so nothing was written; {len(ids)} drafts keep their wording. "
              f"Save a key in the page's Settings (python -m runtime serve).")
        return 1
    counts = {}
    for mid in ids:
        try:
            outcome = write_one(shop, mid, client=client)["outcome"]
        except Refused as err:
            outcome = err.why
            if err.why == "model_failed" and err.detail and err.detail[0] in ("bad_key", "no_permission", "no_model"):
                counts[outcome] = counts.get(outcome, 0) + 1
                print(f"Stopped: {err.message}")
                break
        counts[outcome] = counts.get(outcome, 0) + 1
    print(f"Write, {shop.slug}: {len(ids)} drafts. " + (", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "nothing to do")
          + ". Every draft still waits for your approval; nothing is sent.")
    return 0
