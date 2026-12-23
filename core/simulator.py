"""`simulate`: the customer simulator and the run that plays each simulated lead to an end (plan 1.4, 1.8; piece 7a).

Nobody real is contacted. The simulator is a second agent with its own prompt: it sees only its persona
and the messages delivered to it, never the Growth Agent's rules, notes or memory. Everything it and
the Growth Agent write is a row of origin `simulated` in the ledger.

  pick          about 20 of the task's leads that have a step to take, spread over starting states and sources
  personas      the customer (shops/<shop>/attitudes.yaml: background, wants, situation, how they reply,
                whether they reply at all, a weight), and two things only the customer knows: the dog's
                weight and the service wanted. Code sets those two from the pet record and the first-visit
                mix (services.yaml). Everything else about a customer is in the yaml file, none of it here.
                `settings.reply_share` of that file decides how many of the simulated leads answer
  play          one lead on its own clock: the next step becomes due, the draft waits for approval (or
                `--auto-approve` approves it for the simulation), it is delivered, the customer answers,
                the conversation runs (core/conversation.py) until it ends
  run           the command. `--reset` puts the simulation back to its start (Ledger.reset_simulated)

The clock (plan 1.4): one per lead, starting at the as-of time. It moves only here: to a step's send
time when the step is delivered, and by the customer's reply time. It never moves while a draft waits.
"""
import json
import random
import re
import sqlite3
from collections import Counter
from datetime import datetime

import yaml

from core import apikey, approval, catalog as shop_catalog, conversation, guardrails, ledger, memory, model, outgoing, planner, tools, writer
from core.shop import Shop

CALL = "simulator"
LEADS = 20                  # plan 1.8: about 20 simulated leads; the shop's attitudes.yaml (settings.leads) overrides it
REPLY_SHARE = 1.0           # used only when attitudes.yaml has no settings.reply_share
PARTS = (("background", ""), ("wants", "What you want: "), ("situation", "Your situation: "), ("how_they_reply", "How you reply: "))
SEED = 7                    # the same leads and personas on every run of one snapshot
MAX_ROUNDS = 14             # steps of `play` for one lead in one run: a backstop against a loop
MAX_CHARS = 500
FILE_NAME = "attitudes.yaml"
APPROVE_NOTE = "approved for the simulation by simulate --auto-approve, not by the user"
_NUMBER = re.compile(r"\d+(?:\.\d+)?")

TASK = """# Your task

You play a customer of a dog grooming shop in a test. You are the customer, not the shop. The shop's
assistant writes to you; you write the customer's next message. Nobody real reads this.

- Write like a real person texting a shop: short, plain, one or two sentences. No greeting formulas, no sign-off.
- Stay in the character described under "who you are". Do not be more helpful than that person would be.
- You know your dog's weight and what you want done, but you say them only when you are asked, or when
  your character would bring them up.
- Never write a name. Call your dog {pet_name}, written exactly like that, in braces. If the shop
  writes a groomer as {groomer_2}, write it the same way.
- Never write a phone number, an email address or an address.
- If a message is "on the call", you are speaking on the phone; answer the same way, as written words.
- Answer with action "reply" and your message in `text`. Answer with action "silent" and an empty `text`
  when a real customer would simply not answer: the conversation is finished (you are booked, you said
  no, they said someone will be in touch) or there is nothing left to say.

# What you can read on the shop's menu

"""
SCHEMA = {
    "type": "object",
    "properties": {"action": {"type": "string", "enum": ["reply", "silent"]}, "text": {"type": "string"}},
    "required": ["action", "text"], "additionalProperties": False,
}


# ── attitudes and personas ──
def _file(shop: Shop) -> dict:
    path = shop.folder / FILE_NAME
    if not path.is_file():
        raise SystemExit(f"Missing shop content: {path}")
    return yaml.safe_load(path.read_text()) or {}


def brief_of(attitude: dict) -> str:
    """What the simulator is told about this customer: the plain fields of the file, in one text. An
    older file's `brief` is used as it is."""
    if attitude.get("brief"):
        return " ".join(str(attitude["brief"]).split())
    return " ".join(lead + " ".join(str(attitude[k]).split()) for k, lead in PARTS if attitude.get(k))


def attitudes_of(doc, where=FILE_NAME) -> list:
    """The customers of a loaded file. `where` names the file in the refusal. Also used by core/simedit.py
    to check a text before it is written."""
    out = (doc.get("attitudes") if isinstance(doc, dict) else None) or []
    if (not isinstance(out, list) or not out
            or any(not isinstance(a, dict) or not a.get("key") or not brief_of(a) for a in out)):
        raise SystemExit(f"{where} is not usable: every customer needs a key and a description "
                         f"(background, wants, situation, how_they_reply)")
    return out


def settings_of(doc, where=FILE_NAME) -> dict:
    """{"leads", "reply_share"} from a loaded file's `settings`, with the defaults above for what is missing."""
    raw = (doc.get("settings") if isinstance(doc, dict) else None) or {}
    try:
        share = min(1.0, max(0.0, float(raw.get("reply_share", REPLY_SHARE))))
        count = max(1, int(raw.get("leads", LEADS)))
    except (TypeError, ValueError, AttributeError):
        raise SystemExit(f"{where}: settings.leads must be a whole number and settings.reply_share a number from 0 to 1")
    return {"leads": count, "reply_share": share}


def load_attitudes(shop: Shop) -> list:
    return attitudes_of(_file(shop), shop.folder / FILE_NAME)


def load_settings(shop: Shop) -> dict:
    return settings_of(_file(shop), shop.folder / FILE_NAME)


def _weight(attitude: dict) -> float:
    try:
        return max(0.0, float(attitude.get("weight", attitude.get("count", 1))))
    except (TypeError, ValueError):
        return 1.0


def spread(kinds: list, n: int) -> list:
    """n customers drawn from `kinds` by weight, with no chance in it: every kind once before any twice
    (the heaviest first when n is smaller than the list), the rest by weight. File order is kept."""
    kinds = [a for a in kinds if _weight(a) > 0]
    if not kinds or n <= 0:
        return []
    ranked = sorted(range(len(kinds)), key=lambda i: (-_weight(kinds[i]), i))
    if n <= len(kinds):
        return [kinds[i] for i in sorted(ranked[:n])]
    total, extra = sum(_weight(a) for a in kinds), n - len(kinds)
    shares = [extra * _weight(a) / total for a in kinds]
    counts = [1 + int(x) for x in shares]
    for i in sorted(range(len(kinds)), key=lambda i: (-(shares[i] - int(shares[i])), ranked.index(i)))[:n - sum(counts)]:
        counts[i] += 1
    return [a for a, c in zip(kinds, counts) for _ in range(c)]


def deck(attitudes: list, n: int, reply_share: float) -> list:
    """Which customer each of n simulated leads gets: `reply_share` of them one who answers, the rest one
    marked `reply: false`. With no silent customer in the file everybody answers, and the other way round."""
    talkers = [a for a in attitudes if a.get("reply", True)]
    silent = [a for a in attitudes if not a.get("reply", True)]
    quiet = 0 if not silent else n if not talkers else min(n, int(n * (1 - reply_share) + 0.5))
    return spread(talkers, n - quiet) + spread(silent, quiet)


def pick(monitor: dict, plan: dict, count=LEADS) -> list:
    """The simulated leads: task leads that have a step waiting, due or scheduled and no guardrail in the
    way, taken in turn from each starting state and source so that all are covered. No invented leads."""
    groups = {}
    for x in sorted(monitor["leads"], key=lambda x: x["customer_id"]):
        d = plan["leads"].get(x["customer_id"])
        if d and d["status"] in ("queued", "due", "scheduled") and not d["blocks"]:
            groups.setdefault((x["state"], x["source"]), []).append(x["customer_id"])
    out = []
    while len(out) < count and any(groups.values()):
        for key in sorted(groups):
            if groups[key] and len(out) < count:
                out.append(groups[key].pop(0))
    return out


def coat_group(raw: dict, breed) -> str:
    breed = (breed or "").lower()
    for key, group in (raw.get("coat_groups") or {}).items():
        if any(word in breed for word in group.get("examples") or []):
            return key
    return ""


def _draw(rng, weights: dict):
    keys = [k for k, v in weights.items() if v > 0]
    return rng.choices(keys, weights=[weights[k] for k in keys])[0] if keys else None


def persona(rng, catalog, attitude: dict, pet, nth: int, groomers=()) -> dict:
    """One simulated customer. pet = (breed, weight text) from the pet record, or None. nth = which lead
    with this attitude this is (0, 1, ...). The weight and the wish are the two things the Growth Agent
    does not know (plan 1.8)."""
    raw = catalog.raw
    first = raw.get("first_visit") or {}
    breed, on_file = (pet or ("", ""))[0] or "", _NUMBER.search(str((pet or ("", ""))[1] or ""))
    tiers = {t["tier"]: t for t in catalog.tiers}
    if on_file and 1 <= float(on_file.group()) < 250:
        weight = int(float(on_file.group()))
    else:                                    # none on file: drawn from what first visits really weigh
        mix = {t: sum(v.values()) for t, v in (first.get("by_weight") or {}).items() if t in tiers}
        t = tiers.get(_draw(rng, mix)) or (catalog.tiers[0] if catalog.tiers else {"min_lbs": 10, "max_lbs": 30})
        weight = rng.randint(max(t["min_lbs"], 6), t["max_lbs"] if t.get("max_lbs") is not None else t["min_lbs"] + 30)
    tier = shop_catalog.tier_for(catalog, weight)
    group = coat_group(raw, breed)
    family = _draw(rng, (first.get("by_coat_group") or {}).get(group) or (first.get("by_weight") or {}).get(tier)
                   or first.get("all") or {"groom": 1}) or "groom"
    addon = ""
    rate = (first.get("addon_rate") or {}).get(family) or {}
    if rate.get("of") and rng.random() < rate["with_addon"] / rate["of"]:
        allowed = {a["key"]: a["name"] for a in shop_catalog.addons_for(catalog, family, tier)}
        top = {k: v for k, v in ((first.get("top_addons") or {}).get(family) or {}).items() if k in allowed}
        addon = allowed.get(_draw(rng, top), "")
    says = attitude.get("says") or []                       # an older file: one first message per lead with this attitude
    first = str(attitude.get("first_message") or (says[nth] if nth < len(says) else "") or "")
    brief, wish = brief_of(attitude), ""
    if "{groomer}" in brief:                                 # the file names "a groomer"; code picks which, as a placeholder
        who = groomers[nth % len(groomers)] if groomers else ""
        brief = brief.replace("{groomer}", "{" + who + "}" if who else "one particular groomer")
        wish = f"When you name the groomer, write {{{who}}} exactly like that, in braces." if who else ""
    return {"attitude": attitude["key"], "label": attitude.get("label") or attitude["key"], "brief": brief,
            "replies": bool(attitude.get("reply", True)), "books": bool(attitude.get("books", False)),
            "picks_up_call": bool(attitude.get("picks_up_call", True)), "reply_minutes": int(attitude.get("reply_minutes") or 5),
            "quiet_after": int(attitude.get("quiet_after") or 0), "says": first,
            "weight_lbs": weight, "knows_weight": True, "family": family, "addon": addon, "breed": breed[:60], "wish": wish}


def cover(catalog, people: list):
    """Service coverage (plan 1.8): at least one groom, one bath, one nails-only, one dog near a band
    edge and one owner who does not know the weight. Set on the customers who mean to book (`books` in
    the shop's attitudes.yaml), so the change is seen in a conversation that gets to the service."""
    talkers = [p for p in people if p.get("books")]
    edges = [t["max_lbs"] for t in catalog.tiers if t.get("max_lbs") is not None]
    changes = [{"family": "groom"}, {"family": "bath"}, {"family": "nails", "addon": ""},
               {"family": "groom", "weight_lbs": (edges[0] - 1) if edges else None}, {"knows_weight": False}]
    for p, change in zip(talkers, changes):
        p.update({k: v for k, v in change.items() if v is not None})


def assign(shop: Shop, con: sqlite3.Connection, catalog, ids: list, groomers=(), seed=SEED) -> dict:
    """{customer_id: persona}. The file decides the mix: `settings.reply_share` of the leads get a
    customer who answers, each kind by its `weight`; which lead gets which is a seeded shuffle."""
    rng = random.Random(seed)
    cards = deck(load_attitudes(shop), len(ids), load_settings(shop)["reply_share"])
    order = list(ids)
    rng.shuffle(order)
    seen, people = Counter(), []
    for cid, attitude in zip(order, cards):
        try:
            pet = con.execute("SELECT breed, weight FROM pets WHERE customer_id = ? AND (status = 1 OR status IS NULL) ORDER BY id",
                              (cid,)).fetchone()
        except sqlite3.OperationalError:
            pet = None
        people.append(persona(rng, catalog, attitude, tuple(pet) if pet else None, seen[attitude["key"]], groomers))
        seen[attitude["key"]] += 1
    cover(catalog, people)
    return dict(zip(order, people))


# ── the simulator call (plan section 2: persona only, the messages delivered to it, the public menu) ──
def persona_text(p: dict, lead: dict) -> str:
    from core.state import ABANDON_LABELS
    from core.leads import LEAD_SOURCES
    wants = {"groom": "a full haircut (a groom)", "bath": "a bath and brush-out with no haircut", "nails": "only a nail trim"}
    facts = [f"You came to the shop through its {LEAD_SOURCES.get(lead.get('source'), 'website')} and have not booked yet."]
    if ABANDON_LABELS.get(lead.get("abandon_step")):
        facts.append(f"You left the online booking at: {ABANDON_LABELS[lead['abandon_step']]}.")
    facts.append(f"Your dog: {p['breed'] or 'a mixed breed'}. You call the dog {{pet_name}}.")
    facts.append(f"The dog weighs about {p['weight_lbs']} lbs." if p["knows_weight"] else
                 "You do not know how much the dog weighs and cannot find out; you say so when asked, also when offered ranges.")
    facts.append(f"You want {wants.get(p['family'], 'a groom')}.")
    if p["addon"]:
        facts.append(f"If the talk gets to extras, you would like to hear about: {p['addon']}.")
    if p["wish"]:
        facts.append(p["wish"])
    return "who you are: " + p["brief"] + "\n\nyour facts:\n" + "\n".join(f"- {f}" for f in facts)


def delivered_lines(rows) -> list:
    """The conversation as the customer saw it: the shop's messages and their own. No system lines."""
    out = []
    for r in rows:
        if r["sender"] == "system":
            continue
        who = "the shop" if r["sender"] == "agent" else "you"
        how = " (on the call)" if r["channel"] == "call" else f" ({r['channel']})" if r["sender"] == "agent" and r["kind"] == "timed" else ""
        out.append(f"{who}{how}: {memory.scrub(r['text'])}")
    return out


def customer_message(ctx, cid) -> str:
    """The simulated customer's next message, or '' when they stay silent (or the call gave nothing usable)."""
    talk = ctx.led.talk(cid)
    p = json.loads(talk["persona"])
    rows = ctx.led.conversation(cid)
    mine = sum(1 for r in rows if r["sender"] == "customer")
    if not p.get("replies", True):
        return ""                                # a customer who never answers (attitudes.yaml, `reply: false`): no call
    if mine == 0 and p.get("says"):
        return p["says"]
    if p["quiet_after"] and mine == p["quiet_after"] and not talk["silences"]:
        return ""                                # goes quiet once, so the "replied, then quiet" nudge follows
    text = (persona_text(p, ctx.lead(cid)) + "\n\nthe messages so far, oldest first:\n" + "\n".join(delivered_lines(rows))
            + "\n\nWrite your next message, or stay silent.")
    request = model.build([TASK + shop_catalog.menu_text(ctx.catalog)], text, SCHEMA, call=CALL)
    log = lambda outcome, sent, reason="", result=None: ctx.led.log_call(
        CALL, outcome, sent, cid, reason=reason, model=request["model"], request=json.dumps(request),
        response=(result or {}).get("text"), stop_reason=(result or {}).get("stop_reason"), usage=(result or {}).get("usage"))
    try:
        result = model.send(ctx.shop, request, names=ctx.names, client=ctx.client)
    except outgoing.Refused as err:
        log("refused", False, ",".join(err.reasons))
        ctx.counts["simulator:refused"] += 1
        return ""
    except model.NoKey:
        raise conversation.Stop(model.NO_KEY)
    except model.Failed as err:
        log("failed", True, err.code)
        if err.code in ("bad_key", "no_permission", "no_model"):
            raise conversation.Stop(err.message)
        ctx.counts["simulator:failed"] += 1
        return ""
    try:
        if result["stop_reason"] != "end_turn":
            raise ValueError(f"stopped with {result['stop_reason']}")
        answer = json.loads(result["text"])
        if not isinstance(answer, dict) or answer.get("action") not in ("reply", "silent"):
            raise ValueError("not the expected JSON")
    except ValueError as err:
        log("model_refusal" if result["stop_reason"] == "refusal" else "invalid", True, str(err)[:200], result)
        ctx.counts["simulator:invalid"] += 1
        return ""
    log("written", True, answer["action"], result)
    ctx.counts["simulator:" + answer["action"]] += 1
    return " ".join(str(answer.get("text") or "").split())[:MAX_CHARS] if answer["action"] == "reply" else ""


# ── one lead, on its own clock ──
def _write(ctx, message_id):
    """The model writes a draft the simulation queued, as `write` would (plan 1.3 step 3). When it cannot,
    the placeholder wording stays; the draft still waits for approval."""
    if ctx.client is None and apikey.load(ctx.shop) is None:
        return
    try:
        job = writer.prepare(ctx.shop, ctx.led, ctx.monitor, ctx.content, ctx.tz, message_id, ctx.con)
        result = model.send(ctx.shop, job["request"], names=job["names"], client=ctx.client)
    except (writer.Refused, outgoing.Refused, model.Failed) as err:
        ctx.counts["write:" + type(err).__name__.lower()] += 1
        return
    except model.NoKey:
        return
    ctx.counts["write:" + writer.finish(ctx.shop, ctx.led, job, result)["outcome"]] += 1


def _deliver(ctx, cid, msg, p) -> str:
    """An approved timed message reaches the simulated customer: a row in the conversation log, and the
    lead's clock moves to that moment. Returns "no_answer" for a call nobody picked up, else "delivered"."""
    # Piece T3: the guardrails once more, when the message is about to be stored as delivered: the status
    # and tag rules on the lead as it is now, and the price check on the text. A blocked message stays where it is.
    d = planner.evaluate(ctx.monitor, ctx.led, ctx.content, ctx.tz)["leads"].get(cid) or {}
    blocks = list(d.get("blocks") or ()) + approval.price_blocks(ctx.shop, ctx.led, ctx.content, cid, msg["text"], d.get("care"))
    if blocks:
        ctx.hit(cid, blocks, "simulated", step=msg["step"])
        ctx.led.set_status(msg["id"], "rejected", reason=planner.GUARDRAIL_REJECT + ",".join(b.reason for b in blocks))
        ctx.counts["not delivered: a guardrail blocks it"] += 1
        return ""
    at = max(ctx.clock(cid), msg["send_at"])
    at = int(guardrails.next_allowed(datetime.fromtimestamp(at, ctx.tz), ctx.content.hours).timestamp())
    missed = msg["channel"] == "call" and not p["picks_up_call"]
    outcome = "no_answer" if missed else "delivered"
    if not ctx.led.deliver(msg["id"], at, outcome):
        return ""
    ctx.led.set_clock(cid, at)
    ctx.led.say(cid, "agent", "timed", msg["text"], at, channel=msg["channel"], timed_message_id=msg["id"], action=msg["step"])
    if missed:
        ctx.led.say(cid, "system", "system", "call not answered", at, channel="call")
    ctx.counts["delivered:" + msg["step"]] += 1
    ctx.told()
    return outcome


def _talk(ctx, cid, p, channel) -> str:
    """The customer answers and the conversation runs until it ends or the customer goes quiet."""
    while True:
        text = customer_message(ctx, cid)
        talk = ctx.led.talk(cid)
        if not text:
            ctx.led.set_talk(cid, silences=talk["silences"] + 1)
            return "quiet"
        at = ctx.clock(cid) + p["reply_minutes"] * 60
        result = conversation.customer_says(ctx, cid, text, origin="simulated", channel=channel, at=at)
        if result in ("ended", "held"):          # held (piece T3): the agent's reply waits for the user; the customer has nothing to answer yet
            return result
        ctx.led.set_clock(cid, ctx.clock(cid) + 60)           # the agent's reply took a minute


def play(ctx, cid, auto_approve=False) -> str:
    """Run one simulated lead until its conversation ends, a draft waits for the user, or nothing is left
    to do. Returns how it stands: an outcome of the conversation, `waiting_for_approval`, or `no_reply`."""
    talk = ctx.led.talk(cid)
    p = json.loads(talk["persona"])
    for _ in range(MAX_ROUNDS):
        talk = ctx.led.talk(cid)
        if talk["status"] == "ended":
            return talk["outcome"]
        if talk.get("paused"):
            return "paused"                                    # plan 1.8: the user types as this customer (piece 7b)
        held = ctx.led.held(cid, statuses=["held"])
        if held:                                               # piece T3: a reply waits for the user; the simulator waits too
            if not auto_approve:
                return "waiting_for_approval"
            try:                                               # approved for the simulation, as the actor `simulate`, never as the user
                result = conversation.release_held(ctx, held[0]["id"], "approve", actor=ledger.ACTOR_SIMULATE, note=APPROVE_NOTE)
            except conversation.HeldRefused:
                return "waiting_for_you"                       # a "do not contact" tag only the user can answer, or a text that fails a check
            ctx.counts["auto-approved held reply"] += 1
            if result == "open":
                ctx.led.set_clock(cid, ctx.clock(cid) + 60)
                _talk(ctx, cid, p, held[0]["channel"])
            continue
        d = planner.evaluate(ctx.monitor, ctx.led, ctx.content, ctx.tz)["leads"].get(cid)
        if d is None:
            break
        if d["status"] == "scheduled":                         # plan 1.4: code advances the lead to its next due step
            ctx.led.set_clock(cid, max(d["due_at"], ctx.clock(cid)))
            continue
        if d["status"] == "due":
            mid = ctx.led.add_message(cid, d["step"], d["channel"], ctx.content.templates[d["step"]], send_at=d["send_at"],
                                      due_at=d["due_at"], consent_tier=d["consent_tier"], origin="simulated", sim=True)
            ctx.counts["queued:" + d["step"]] += 1
            _write(ctx, mid)
            continue
        if d["status"] == "queued":
            msg = d["message"]
            if msg["status"] == "draft":
                if not auto_approve or msg["rewrite_requested"]:
                    return "waiting_for_approval"              # plan 1.4: the clock never moves while a draft waits
                ctx.led.act(msg["id"], "approve", note=APPROVE_NOTE, actor=ledger.ACTOR_SIMULATE)
                ctx.counts["auto-approved"] += 1
                msg = ctx.led.message(msg["id"])
            outcome = _deliver(ctx, cid, msg, p)
            if outcome == "no_answer" or not outcome:
                continue
            if _talk(ctx, cid, p, "call" if msg["channel"] == "call" else "text") == "quiet" and talk["silences"] >= 1:
                break                                          # silent again after a second contact: leave it there
            continue
        if d["status"] == "blocked":
            ctx.hit(cid, d["blocks"], "simulated", step=d["step"])
            reasons = {b.reason for b in d["blocks"] if b.guardrail == "status"}
            if "stop_unconfirmed" in reasons:                  # piece T3: only the user can answer a "do not contact" tag
                return "waiting_for_you"
            if reasons & set(guardrails.HAND_OFF_REASONS):     # the lead goes to the user; the simulation has nothing to play
                conversation.end(ctx, cid, "needs_you", "simulated")
                return "needs_you"
        break                                                  # blocked, rejected, ended or finished: no step left
    talk = ctx.led.talk(cid)
    if talk["status"] != "ended":
        conversation.end(ctx, cid, "no_reply" if not ctx.led.turns(cid) else "went_quiet", "simulated")
    return ctx.led.talk(cid)["outcome"]


# ── the command ──
def _line(counts) -> str:
    return ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "none"


def _states(ctx, ids) -> Counter:
    events = ctx.led.events()
    return Counter(planner.leads.overlay_state(ctx.lead(cid)["state"], events.get(cid, [])) for cid in ids)


def _calls(led, since_id) -> list:
    rows = led.con.execute(
        "SELECT call, model, COUNT(*), SUM(input_tokens), SUM(output_tokens), SUM(cache_read_tokens), SUM(cache_write_tokens) "
        "FROM model_calls WHERE id > ? AND sent = 1 GROUP BY call, model ORDER BY call", (since_id,)).fetchall()
    return [tuple(r) for r in rows]


RESET_TABLES = ("conversations", "conversation_messages", "bookings", "lead_tags", "lead_events", "timed_messages", "message_actions")


def reset_counts(shop: Shop) -> dict:
    """Put the simulation back to its start (Ledger.reset_simulated) and say what went, counts only.
    The one reset: `simulate --reset` and the page's button (POST /api/simulation/reset) both call this.
    No model is reached. {"before", "after", "removed": {table: rows}, "kept_user_actions", "statuses"}."""
    with ledger.session(shop) as led:
        count = lambda: {t: led.con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in RESET_TABLES}
        before = count()
        user = led.con.execute("SELECT COUNT(*) FROM message_actions WHERE actor = ?", (ledger.ACTOR_USER,)).fetchone()[0]
        led.reset_simulated()
        after = count()
        statuses = Counter(m["status"] for m in led.messages())
    return {"before": before, "after": after, "removed": {t: before[t] - after[t] for t in before},
            "kept_user_actions": user, "statuses": dict(statuses)}


def reset(shop: Shop) -> int:
    done = reset_counts(shop)
    before, after, user, statuses = done["before"], done["after"], done["kept_user_actions"], Counter(done["statuses"])
    print(f"Reset, {shop.slug}. The simulation is back at its start; nothing you did was removed.")
    for table in before:
        print(f"  {table}: {before[table]} -> {after[table]}")
    print(f"  your own actions on drafts, kept: {user}")
    print(f"  timed messages by status now: {_line(statuses)}")
    print("Kept as they were: the model log, real tags, the tag list, the feedback file.")
    return 0


def aims(shop: Shop, people: dict) -> str:
    """One line: how many tags and statuses of the shop's tag list the customers of this run are meant to
    show (`reaches` in attitudes.yaml). What the tagger really gives is seen only after a run."""
    from core import tags as shop_tags
    used = {p["attitude"] for p in people.values()}
    reach = [a.get("reaches") or {} for a in load_attitudes(shop) if a["key"] in used]
    tag_list = shop_tags.load_list(shop)
    listed = {t["key"] for t in (tag_list or {}).get("tags") or []}
    want = {t for r in reach for t in r.get("tags") or []}
    statuses = {r.get("status") for r in reach if r.get("status")}
    return (f"meant to show: {len(want & listed)} of the {len(listed)} tags in the tag list, {len(statuses)} statuses"
            f"{', the complaint flag' if any(r.get('complaint') for r in reach) else ''}"
            f"{'' if want <= listed else f'; {len(want - listed)} named tags are not in the tag list'}")


def people_of(ctx, count=None) -> tuple:
    """({customer_id: persona}, new). The simulated customers a run stored; when none is stored yet they
    are picked now (`new` is True) and the caller stores them. Typed conversations have no persona."""
    people = {t["customer_id"]: json.loads(t["persona"]) for t in ctx.led.talks() if t["persona"]}
    if people:
        return people, False
    plan = planner.evaluate(ctx.monitor, ctx.led, ctx.content, ctx.tz)
    staff = conversation.groomer_names(ctx.inp)
    groomers = [staff[sid] for sid in sorted(ctx.inp.staff) if ctx.inp.staff[sid]["active"]
                and ctx.inp.staff[sid]["role"] in ctx.catalog.roles_for("groom")]
    count = count or load_settings(ctx.shop)["leads"]
    return assign(ctx.shop, ctx.con, ctx.catalog, pick(ctx.monitor, plan, count), groomers), True


def answer(ctx, cid) -> str:
    """Piece 7b, after the user hands a lead back: when the agent's reply is the last message, the
    simulated customer answers it first. Then `play` carries on as usual."""
    talk = ctx.led.talk(cid)
    rows = [r for r in ctx.led.conversation(cid) if r["sender"] != "system"]
    if talk["status"] == "open" and rows and rows[-1]["sender"] == "agent" and rows[-1]["kind"] == "reply":
        p = json.loads(talk["persona"])
        if _talk(ctx, cid, p, rows[-1]["channel"]) == "ended":
            return ctx.led.talk(cid)["outcome"]
    return play(ctx, cid)


def run(shop: Shop, auto_approve=False, limit=None, attitude=None, dry_run=False, client=None, count=None, follow=True) -> int:
    """`simulate`. Counts only: no name and no message text is printed."""
    from core import state
    after = (lambda: state.write_state(shop, rebuild_leads=False)) if follow and not dry_run else None
    with ledger.session(shop) as led:
        ctx = conversation.open_ctx(shop, led, client=client, after_message=after)
        try:
            people, new = people_of(ctx, count)
            ids = sorted(people)
            print(f"Simulate, {shop.slug}, data as of {ctx.monitor['as_of_utc']} UTC. Nobody is contacted: every message is a local row.")
            in_task = sum(1 for x in ctx.monitor["leads"] if x.get("in_task", x.get("worked")))
            print(f"Simulated leads: {len(ids)} of {in_task} in the task"
                  f"{'' if new else ' (picked by an earlier run)'}")
            answer_n = sum(1 for p in people.values() if p.get("replies", True))
            print(f"  customers who answer: {answer_n}; who never answer: {len(people) - answer_n}"
                  f"  (reply share in {FILE_NAME}: {load_settings(shop)['reply_share']:g}); who mean to book: "
                  f"{sum(1 for p in people.values() if p.get('books'))}")
            print(f"  by attitude: {_line(Counter(p['attitude'] for p in people.values()))}")
            print(f"  {aims(shop, people)}")
            print(f"  by service wanted: {_line(Counter(p['family'] for p in people.values()))}; "
                  f"weight not known to the owner: {sum(not p['knows_weight'] for p in people.values())}")
            print(f"  by starting state: {_line(Counter(ctx.lead(c)['state'] for c in ids))}; "
                  f"by source: {_line(Counter(ctx.lead(c)['source'] for c in ids))}")
            if dry_run:
                print("Dry run: nothing was called and nothing was written.")
                return 0
            if client is None and apikey.load(shop) is None:
                raise SystemExit(model.NO_KEY + " The simulator and the replies need the model.")
            if new:
                for cid, p in people.items():
                    led.set_talk(cid, origin="simulated", persona=json.dumps(p))
            if ctx.tag_list is None:
                print("Live tags: off. The tag list in tags.yaml is not approved yet (`tags --approve`).")
            todo = [c for c in ids if led.talk(c)["status"] != "ended" and (not attitude or people[c]["attitude"] == attitude)]
            todo = todo[:limit] if limit else todo
            before, last_call = _states(ctx, ids), led.con.execute("SELECT COALESCE(MAX(id), 0) FROM model_calls").fetchone()[0]
            results, stopped = Counter(), ""
            for n, cid in enumerate(todo, 1):
                try:
                    results[play(ctx, cid, auto_approve)] += 1
                except conversation.Stop as err:
                    stopped = str(err)
                    break
                print(f"  lead {n} of {len(todo)}: {led.talk(cid)['outcome'] or ('paused, you type as this customer' if led.talk(cid)['paused'] else 'waiting for you (an approval, or a tag to confirm)')}", flush=True)
            if stopped:
                print(f"Stopped: {stopped}")
            print(f"\nThis run: {sum(results.values())} leads played. {_line(results)}")
            print(f"All simulated leads by conversation: {_line(Counter(t['outcome'] or 'open' for t in led.talks()))}")
            print(f"Lead states with the simulation laid over the real ones (the real counts do not move):")
            print(f"  before: {_line(before)}")
            print(f"  after:  {_line(_states(ctx, ids))}")
            bookings = [b for b in led.bookings(statuses=['booked']) if b['origin'] == 'simulated']
            print(f"Simulated bookings: {len(bookings)}  ({_line(Counter(b['service_key'] for b in bookings))})")
            sim_tags = [r for rows in led.tags(origins=['simulated']).values() for r in rows]
            print(f"Simulated tag rows: {len(sim_tags)} on {len(led.tags(origins=['simulated']))} leads")
            print(f"Messages in the conversation log: {_line(Counter(r[0] for r in led.con.execute('SELECT sender FROM conversation_messages')))}")
            print(f"What happened: {_line(ctx.counts)}")
            print("Model calls of this run (call, model: calls; input, output, cache read, cache write tokens):")
            for call, name, n, i, o, r, w in _calls(led, last_call):
                print(f"  {call}, {name}: {n}; {i}, {o}, {r}, {w}")
        finally:
            ctx.con.close()
    return 0
