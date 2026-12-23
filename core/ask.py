"""The Ask panel (plan 1.5, 1.10, section 2 row "Ask panel"; piece 8): the user asks as the shop's owner,
the agent answers from the data.

How one question is answered:

  1. Code runs every read tool below and writes the results into the request. Every figure is computed
     by code, from the same two sources the page and the commands use: leads.json (core/leads.py) and
     the state that `serve` writes (core/state.load_state). The model is given no raw rows to add up.
  2. One model call (`model.send`, after the outgoing check) picks the topic and words the answer.
  3. Code checks the answer (`validate`): the fields, the lead tokens, and every figure in it, which
     must be a figure that is in the request. One retry; then the answer is not shown.
  4. Code puts first names in place of lead tokens, masks, and returns it to the page.

What the call receives (plan section 2): lead facts as tokens, simulated and typed messages, bookings,
rules, memory. Never: a real past message, a tag's `detail` (a paraphrase of one), an owner or pet
name, a staff name, a phone, an email, a customer id. A name the user types in the question is
replaced by the lead's token before anything leaves (`pseudonymise`).

The Ask panel cannot act. This module calls nothing that approves, sends, books, tags or changes a
file: its only writes are the model log and a row in `proposals`. A proposal changes nothing by
itself. A rule proposal must name one setting from the fixed list of core/settings.py, with a value
that code checks here before it is stored; anything else is not stored. The user accepts or declines
it in the page, and it is core/changes.py, never this module and never the model call, that then
writes the one value. Guardrails are code (core/guardrails.py) and no proposal reaches them: they are
not on the list, and a request for one gets a fixed sentence.
"""
import contextlib
import io
import json
import re
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo

from core import apikey, approval, catalog as shop_catalog, content as shop_content, guardrails, handling, knowledge
from core import leads, ledger, memory, model, outgoing, settings, tools
from core.shop import Shop

CALL = "ask"
MAX_QUESTION = 500          # characters of one question
MAX_ANSWER = 2500
MAX_CHANGE = 400
MAX_VALUE = 700             # the new value of a setting, as the model writes it (a step's text is the longest)
MAX_REASON = 300
MAX_CALLS = 2               # the call, and one retry when the answer fails a check
MAX_CARDS = 3               # full lead cards in one request: the leads the question names
MAX_ROWS = 12               # conversation rows, drafts or bookings listed for one lead or one tool
ORIGINS_SENT = ("simulated", "typed")       # conversation rows that may go to the model; a real message never does

# The topics list (plan 1.10): what the panel answers, and a question the page offers for each.
TOPICS = {
    "funnel": ("Lead funnel", "How many leads came in and how many booked?"),
    "channels": ("Leads by channel", "Which channel brings the leads that book?"),
    "history": ("What past leads show", "Which signals went with booking later?"),
    "leads": ("Open leads", "Which leads are still open, and what is next for each?"),
    "why": ("Why a lead got a message or was skipped", "Why are some leads skipped?"),
    "drafts": ("Drafts and approvals", "How many drafts wait for me, and for which steps?"),
    "needs_you": ("What needs you", "What is waiting for my decision?"),
    "slots": ("Open times", "How many first-visit times are open in the next two weeks?"),
    "bookings": ("Bookings", "Which bookings did the agent make?"),
    "tags": ("Tags and statuses", "What do the lead tags and statuses say?"),
    "prices": ("Service prices", "What does a groom cost for a 30 lb dog?"),
    "learned": ("What the agent learned", "What have you learned from my edits and comments?"),
    "simulated": ("Simulated conversations", "How did the simulated conversations end?"),
    "rule_change": ("Change a rule (saved as a proposal)", "Send the day 7 text on day 5 instead."),
}
OTHER_TOPICS = ("no_data", "out_of_scope")
OUT_OF_SCOPE = ("I can't help with that here. I can answer about the new-lead follow-up: "
                + "; ".join(label.lower() for label, _ in TOPICS.values()) + ".")
NOT_SHOWN = ("The agent's answer held a figure that none of the tools returned, so it is not shown. "
             "Try asking in another way.")

SCHEMA = {
    "type": "object",
    "properties": {
        "topic": {"type": "string", "enum": list(TOPICS) + list(OTHER_TOPICS)},
        "answer": {"type": "string"},
        "leads": {"type": "array", "items": {"type": "string"}},
        "proposal": {
            "type": "object",
            "properties": {"kind": {"type": "string", "enum": ["none", "rule", "memory", "locked"]},
                           "setting": {"type": "string", "enum": ["none"] + list(settings.SETTINGS)},
                           "target": {"type": "string"}, "value": {"type": "string"},
                           "change": {"type": "string"}, "reason": {"type": "string"}},
            "required": ["kind", "setting", "target", "value", "change", "reason"], "additionalProperties": False},
    },
    "required": ["topic", "answer", "leads", "proposal"], "additionalProperties": False,
}
NO_PROPOSAL = {"kind": "none", "setting": "none", "target": "", "value": "", "change": "", "reason": ""}
_PROPOSAL_KEYS = set(NO_PROPOSAL)

TASK = """# Your task

You are the Growth Agent of a dog grooming shop. The shop's owner is asking you a question in the Ask panel
of the agent's page. You run one Autopilot, the new-lead follow-up. This is a test set-up: no message is
really sent to anyone. Timed messages are drafts that wait for the owner; conversations are with simulated
customers, or with the owner typing as a customer.

The user message holds the results of your read tools, already run by code, and then the owner's question.

## Where an answer comes from

- Answer only from the tool results, the shop content below and the knowledge entries above.
- A figure is a count, a rate, an amount, a date or a time. State a figure only as it stands in a tool
  result or in the shop content. Do no arithmetic of your own: no sum, no difference, no percentage, no
  average, no count of list rows. Code checks every figure in your answer and drops the answer when one is
  not in what you were given.
- When the figure the owner wants is not there, say that the data here cannot answer it, and give the
  nearest figure that is there, if one helps. Never estimate.
- A lead is a token such as L-0007. Write the token; the page puts the owner's first name next to it.
  You know no names, phone numbers or emails, and you cannot see the customers' real past messages: only
  how many there are, and what code derived from them (status, tag labels).
- Real and simulated never mix. The funnel, the channel table, the history table, the task counts, the
  tags and the statuses are real rows from the shop's data. Bookings, conversations and their outcomes
  are simulated or typed: always say so, and never set one beside the shop's real numbers as a rate.
  Nothing was really sent, so there is no uplift to report: say that when asked what the follow-up earned.
- Leads have a priority band (high, medium, low) set by fixed rules in code, with one line of reason each.
  `list_open_leads` gives every lead's band and reason, in working order. When asked whom to follow up
  first, answer from that order and give each lead's reason as written. Do not rank leads yourself and do
  not change a band. The band only orders the work: it changes no step, timing or guardrail. Only the
  lead-age rules and the pet-and-weight rule are backed by the shop's history; the others are the owner's
  judgment: say so when asked how sure the ranking is. Leads outside the ranking (opted out, a "do not
  contact" tag waiting for the owner, angry, an open complaint) are not ranked: they are the owner's.

## What you cannot do

You cannot act. You approve nothing, send nothing, book nothing, tag nothing, and change no rule, playbook,
tag list, wording or guardrail. Never write that you did one of these, or that a setting is changed: a
proposal is only stored until the owner accepts it.
- Asked to approve, edit or reject a draft, to book, or to answer a "Needs you" item: say where in the
  page the owner does it (Dashboard, "Needs you", or the lead's drawer).
- Asked to change a rule, a step, a timing or a wording: the tool result `get_settings` lists the only
  settings that can be changed from here, each with its value now. When the owner's words fit exactly one
  of them, put it in `proposal`: `kind` "rule", `setting` = its name from the list, `target` = the step id,
  priority rule or tag key it is about ("" when the setting has none), `value` = the new value in the
  form the list shows, `change` = the change in one plain sentence, `reason` = why the owner wants it, if
  they said. One proposal holds one setting; when the owner asks for several, propose the first and say
  so. Say in `answer` that it is saved as a proposal to accept or decline here, and what accepting does:
  a setting of the first group is changed in the shop's file as soon as the owner accepts; one of the
  second group shows a confirmation screen first. Code checks the setting and the value and writes the
  file; you never do. Topic `rule_change`.
- When the owner's words fit no setting on the list, or you cannot tell which one or which value: say
  that this cannot be changed from here and what can, and propose nothing (`kind` "none"). Do not guess a
  setting.
- Asked to remember something: `kind` "memory", `setting` "none", `change` = the thing to remember. It is
  a note the owner accepts or declines; accepting records it and changes no file.
- Fixed in code, and no proposal changes them: consent and opt-outs, the allowed hours, the frequency
  caps, one timed message per step, catalog prices only, no double booking, the status rules (angry and
  complaints go to the owner, unhappy replies are held, a tag alone never suppresses a lead), the check
  on what goes to a model, real sending, writing to MoeGo, the API key. Asked to change or switch off one
  of these: `kind` "locked", `setting` "none". The page then shows a fixed sentence, so keep `answer` to
  one sentence.
- With no change asked for, `proposal` is {"kind": "none", "setting": "none", "target": "", "value": "",
  "change": "", "reason": ""}.

## Out of scope

The other Autopilots (reviews, rebooking, recurring visits, win-back), the shop's policies the catalog does
not answer (vaccination, deposit, cancellation, matting cost), the team, pay, and anything the tool results
do not cover: topic `out_of_scope`. The page then shows a fixed line, so keep `answer` to one sentence.
A question inside the scope that the data cannot answer is topic `no_data`.

## The answer

JSON with four fields: `topic` (the one that fits best), `answer`, `leads` (the tokens the answer is
about, at most 10, [] when none), `proposal`.
`answer` is plain text for a narrow chat panel: a few short sentences, or a short list with one "- " line
per item. No headings, no tables, no bold. Plain words; lead with the answer."""

_TOKEN = re.compile(r"\bL-\d{4,}\b")
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
_LIST_MARK = re.compile(r"(?m)^\s*\d{1,2}[.)]\s")
# A name that is also an everyday word is replaced only when it is written with a capital.
_EVERYDAY = {"will", "may", "june", "april", "august", "rose", "grace", "hope", "joy", "mark", "bill", "art", "pat",
             "sue", "an", "bo", "summer", "dawn", "faith", "ray", "sunny", "penny", "rich", "frank", "max", "bear"}
_STATUS = {"no_key": 409, "empty": 400, "too_long": 400, "outgoing": 409, "model_failed": 502, "invalid": 502,
           "model_refusal": 502, "not_found": 404, "not_waiting": 409}


class Refused(Exception):
    def __init__(self, why, message, detail=None):
        super().__init__(message)
        self.why, self.message, self.detail = why, message, detail or []
        self.status = _STATUS.get(why, 409)


# ── helpers ──
def _words(text) -> str:
    """Dates as words. "2026-12-22 17:42" would read as a phone number to the outgoing check."""
    def day(m):
        try:
            d = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return m.group(0)
        return f"{d.strftime('%b')} {d.day} {d.year}"
    return _ISO.sub(day, text or "")


def _printed(fn, *args) -> str:
    """What a command prints, as text: the tool result is the command's own output, so the two cannot differ."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        fn(*args)
    return out.getvalue().strip()


def _counts(d) -> str:
    return ", ".join(f"{k} {v}" for k, v in (d or {}).items()) or "none"


def _pct(rate) -> str:
    return "" if rate is None else f"{rate:.0%}"


def figures(text) -> set:
    """Every number in a text, in one spelling: "1,200", "$1200" and "1200.0" are the same figure.
    Lead tokens and list marks ("1. ") are not figures."""
    text = _LIST_MARK.sub(" ", _TOKEN.sub(" ", text or ""))
    out = set()
    for m in _NUMBER.finditer(text):
        try:
            out.add(repr(round(float(m.group(0).replace(",", "")), 4)))
        except ValueError:
            continue
    return out


# ── names: never to the model ──
def people_of(con: sqlite3.Connection, tokens: dict) -> dict:
    """{customer_id: {"token", "first", "first_full", "last", "pets"}} for the task's leads. Local only."""
    ids = list(tokens)
    marks = ",".join("?" * len(ids)) or "NULL"
    out = {cid: {"token": tokens[cid], "first": "", "first_full": "", "last": "", "pets": []} for cid in ids}
    for cid, first, last in con.execute(f"SELECT customer_id, first_name, last_name FROM customers WHERE customer_id IN ({marks})", ids):
        full, last = " ".join((first or "").split()), " ".join((last or "").split())
        out[cid].update(first_full=full, first=full.split(" ")[0] if full else "",
                        last="" if last.lower() in tools.NOT_NAMES else last)
    for cid, name in con.execute(f"SELECT customer_id, pet_name FROM pets WHERE customer_id IN ({marks}) "
                                 "AND (status = 1 OR status IS NULL) ORDER BY id", ids):
        if (name or "").strip():
            out[cid]["pets"].append(name.strip())
    return out


def _replace(text, name, put, any_case=True):
    """Whole-word replace of a name. A name that is an everyday word (Will, May) is replaced only when it
    is written with a capital; a pet's name too (any_case False)."""
    name = (name or "").strip()
    if len(name) < 2:
        return text, False
    loose = any_case and name.lower() not in _EVERYDAY
    found = []

    def swap(m):
        if not loose and m.group(0)[:1].islower():
            return m.group(0)
        found.append(1)
        return put
    return re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", swap, text, flags=re.IGNORECASE), bool(found)


def pseudonymise(question, people: dict) -> tuple:
    """(the question with tokens in place of names, the customer ids it mentions). Phones and emails are
    masked. A first name several leads share becomes all their tokens. A last name becomes "[name]"."""
    text = memory.scrub(question)
    by_token = {p["token"]: cid for cid, p in people.items()}
    mentioned = [by_token[t] for t in _TOKEN.findall(text) if t in by_token]
    firsts, pets = {}, {}
    for cid, p in people.items():
        for name in {p["first_full"], p["first"]}:
            if name:
                firsts.setdefault(name.lower(), (name, []))[1].append(cid)
        for name in p["pets"]:
            pets.setdefault(name.lower(), (name, []))[1].append(cid)
    for name, cids in sorted(firsts.values(), key=lambda x: -len(x[0])):
        text, hit = _replace(text, name, " or ".join(people[c]["token"] for c in cids[:MAX_CARDS]))
        mentioned += cids[:MAX_CARDS] if hit else []
    for cid, p in people.items():
        text, _ = _replace(text, p["last"], "[name]")
    for name, cids in sorted(pets.values(), key=lambda x: -len(x[0])):
        text, hit = _replace(text, name, "the dog of " + " or ".join(people[c]["token"] for c in cids[:MAX_CARDS]), any_case=False)
        mentioned += cids[:MAX_CARDS] if hit else []
    seen = []
    for cid in mentioned:
        if cid not in seen:
            seen.append(cid)
    return text, seen


# ── the data every tool reads ──
def open_data(shop: Shop, led: ledger.Ledger, con: sqlite3.Connection, assign_tokens=True) -> dict:
    from core import state as shop_state, tags as shop_tags
    state, monitor = shop_state.load_state(shop, rebuild_leads=False)
    ids = [l["customer_id"] for l in state["leads"]]
    known = dict(led.con.execute("SELECT customer_id, token FROM lead_tokens").fetchall())
    tokens = {cid: (led.token(cid) if assign_tokens else known.get(cid, f"L-{i:04d}")) for i, cid in enumerate(ids, 1)}
    tag_list = shop_tags.load_list(shop)
    return {
        "shop": shop, "state": state, "monitor": monitor, "tokens": tokens,
        "people": people_of(con, tokens),
        "content": shop_content.load(shop), "catalog": shop_catalog.read(shop), "tag_list": tag_list,
        "signals": leads.signals(monitor, tagged=shop_tags.signal_times(shop)),
        "actions": led.actions(), "proposals": led.proposals(), "changes": led.changes(),
        "tz": ZoneInfo(shop.timezone), "now": int(datetime.strptime(monitor["as_of_utc"][:19] + "+0000", "%Y-%m-%d %H:%M:%S%z").timestamp()),
    }


# ── the read tools (plan 1.5). Each returns plain text: counts, labels and lead tokens ──
def get_lead_funnel(d) -> str:
    """Leads by week, booked or not, counts per state and the channel table. Real rows only: the same
    text `leads --monitor` and `leads --monitor --by-source` print, without the list of customer ids."""
    funnel = _printed(leads._print, d["monitor"], False)
    funnel = re.split(r"\n+Leads in the task \(\d+; ids only", funnel)[0]
    channels = _printed(leads._print_channels, d["monitor"])
    return _words("Origin: real (the shop's data). Booked = at least one real appointment, a cancelled one included.\n\n"
                  + funnel + "\n\n" + channels)


def get_history_signals(d) -> str:
    """The history table: booking rates per signal over the leads a follow-up can still move. Real rows
    only: the same text `leads --signals` prints."""
    return _words(_printed(leads._print_signals, d["signals"]))


def list_open_leads(d) -> str:
    """The task's leads as tokens, in working order, each with its priority band and reason, source, age,
    state, consent, next step and what holds it."""
    st, t = d["state"], d["state"]["task"]
    labels = t["state_labels"]
    g = st["guardrails"]
    lines = [
        f"Leads in the task: {t['in_task']} (real). Open, still to be worked: {t['worked']}. "
        f"Window: created in the last {t['work_window_days']} days, from online booking or an intake form.",
        "Open by state (real): " + _counts({labels[k]: v for k, v in t["by_state"].items()}),
        "Closed without a booking (real): " + _counts({labels[k]: v for k, v in t["closed_by_state"].items()}),
        f"Of the open leads: may be texted {t['can_text']}, may not {t['cannot_text']}. Consent: {_counts(t['consent'])}.",
        f"Open leads outside the task, skipped: {t['skipped']} ({_counts(d['monitor']['open_leads'].get('skip_reasons'))}; "
        "a lead can have several reasons).",
        f"Leads a guardrail holds now: {g['blocked_leads']}. By reason: "
        + _counts({guardrails.REASON_LABELS.get(k, k): v for k, v in g["by_reason"].items()}),
        "Next step by status (the agent's plan; simulated): " + _counts(st["simulated"]["plan_by_status"]),
    ]
    # Piece T4: the priority band and its reason, as code set them (core/priority.py). Real rows only.
    pr = st.get("priority") or {}
    if pr.get("rules"):
        lines += [
            "Priority of the open leads (real; fixed rules in code, no model score; the band only orders the work): "
            + _counts({pr["band_labels"][k]: v for k, v in pr["by_band"].items()})
            + f". Outside the ranking, the owner's: {pr['excluded']}"
            + (" (" + _counts({pr["excluded_labels"].get(k, k): v for k, v in pr["excluded_by_reason"].items()}) + ")"
               if pr["excluded"] else "") + ".",
            "The rules, the first that fits decides: " + "; ".join(
                f"{r['band_label']} when {r['text']} [{r['backed_label']}]" for r in pr["rules"]) + ".",
        ]
    lines += ["", "One line per lead, in working order (ranked leads first, then the rest): "
                  "token | priority and its reason | source | age | state (real) | consent | next step | what holds it | draft | notes"]

    def place(l):
        p = l.get("priority") or {}
        return (0, p["position"]) if p.get("ranked") else (1, 0)

    def band(l):
        p = l.get("priority")
        if not p:
            return "not ranked: closed"
        if not p["ranked"]:
            return "not ranked: " + p["label"]
        s = p.get("shown")
        return f"{p['band_label']}: {p['reason']}" + (f" (in the test now, {s['origin']}: {s['band_label']}: {s['reason']})" if s else "")

    for l in sorted(st["leads"], key=place):
        p, bits = l.get("plan"), []
        if p:
            bits.append(f"next: {p['step_label']} by {p['channel']}, {p['status_label']}"
                        + (f", due {p['due']['at_local']}" if (p.get("due") or {}).get("at_local") else ""))
            bits.append("held by: " + "; ".join(b["label"] for b in p["blocked"]) if p.get("blocked") else "held by: nothing")
            m = p.get("message")
            bits.append(f"draft: {m['state_label']}, written by {m['written_by']}" if m else "draft: none")
        else:
            bits += ["next: no step", "held by: nothing", "draft: none"]
        notes = []
        if l["shown_state"] != l["state"]:
            notes.append(f"in the test now: {l['shown_state_label']} ({l['shown_state_origin']})")
        if l.get("status") and not l["status"].get("cleared"):
            notes.append(f"status {l['status']['key']}" + (", open complaint" if l["status"].get("open_complaint") else ""))
        named = sorted({x["label"] for x in l.get("tags") or [] if x["key"] != handling.NO_SIGNAL})
        if named:
            notes.append("tags: " + ", ".join(named))
        if l.get("needs_you"):
            notes.append("needs you: " + ", ".join(sorted({n["kind"] for n in l["needs_you"]})))
        if l.get("talk"):
            notes.append("conversation: " + (l["talk"].get("outcome_label") or l["talk"]["status"])
                         + (" (simulated customer)" if l["talk"].get("simulated") else ""))
        lines.append(" | ".join([d["tokens"][l["customer_id"]], band(l), l["source_label"], f"{l['age_days']} days",
                                 l["state_label"], l["consent_label"] or "no consent on file"] + bits
                                + ["; ".join(notes) or "-"]))
    return _words("\n".join(lines))


def get_lead_card(d, led: ledger.Ledger, con: sqlite3.Connection, cid) -> str:
    """One lead in full: its facts, status and tags (labels and actions, never a tag's note), its plan, its
    timed messages and what the owner did with each, and its simulated or typed conversation."""
    token, shop = d["tokens"][cid], d["shop"]
    lead = next(x for x in d["monitor"]["leads"] if x["customer_id"] == cid)
    page = next(l for l in d["state"]["leads"] if l["customer_id"] == cid)
    p = d["people"][cid]
    pairs = approval._scrub_pairs(p)
    scrub = lambda text: memory.scrub(text, pairs)
    card = tools.get_lead_card(shop, con, lead, token, d["now"], d["tz"], names=p)
    lines = [tools.card_text(card)]
    lines += handling.model_lines(handling.care(led, d["tag_list"], cid) if d["tag_list"] else None, with_detail=False)
    plan = page.get("plan")
    if plan:
        lines.append(f"next step: {plan['step_label']} by {plan['channel']}, {plan['status_label']}"
                     + (f", due {plan['due']['at_local']}" if (plan.get("due") or {}).get("at_local") else ""))
        lines += [f"held by guardrail {b['guardrail']}: {b['label']}" for b in plan.get("blocked") or []]
    else:
        lines.append("next step: none")
    by_message = {}
    for a in d["actions"]:
        by_message.setdefault(a["message_id"], []).append(a["action"])
    step = lambda s: (d["content"].step(s).label if d["content"].step(s) else s)
    messages = led.messages(cid)
    lines.append(f"timed messages for this lead: {len(messages)} (the agent's own; simulated, nothing was sent)")
    for m in messages[-MAX_ROWS:]:
        lines.append(f"- {step(m['step'])} by {m['channel']}: {m['status']}, written by {m.get('written_by') or 'template'}"
                     + (f"; the owner's actions: {', '.join(by_message[m['id']])}" if by_message.get(m["id"]) else "")
                     + (f"; reason: {scrub(m['reason'])}" if m.get("reason") else "")
                     + (f"; the agent's note: {scrub(m['agent_note'])}" if m.get("agent_note") else "")
                     + f"; text: \"{scrub(m['text'])}\"")
    rows = [r for r in led.conversation(cid) if r["origin"] in ORIGINS_SENT]
    lines.append(f"conversation in the test: {len(rows)} rows (simulated or typed, never real)")
    for r in rows[-MAX_ROWS:]:
        lines.append(f"- {r['sender']} ({r['kind']}, {r['channel']}, {r['origin']}): {scrub(r['text'])}")
    talk = page.get("talk")
    if talk:
        lines.append(f"conversation stands: {talk.get('outcome_label') or talk['status']}"
                     + (" (a simulated customer plays this lead)" if talk.get("simulated") else ""))
    for n in page.get("needs_you") or []:
        lines.append(f"needs the owner: {n['title']}")
    return _words("\n".join(lines))


def get_drafts(d) -> str:
    """The approval queue: timed messages that wait, and what the owner did so far. Nothing is ever sent."""
    queue = d["state"]["queue"]
    count = lambda key: _counts(_tally(q[key] for q in queue))
    waiting = [q for q in queue if q["status"] == "draft" and not q["awaiting_rewrite"] and not q["blocked"]]
    lines = [
        f"Timed messages in the queue: {len(queue)} (the agent's own; simulated, nothing is sent).",
        f"Waiting for the owner's approval: {len(waiting)}. Waiting for a rewrite: {sum(1 for q in queue if q['awaiting_rewrite'])}. "
        f"Held by a guardrail: {sum(1 for q in queue if q['blocked'])}.",
        "By state: " + count("state_label"),
        "By step: " + count("step_label"),
        "By channel: " + count("channel"),
        "Written by: " + count("written_by"),
        "The owner's actions on drafts so far: " + _counts(_tally(a["action"] for a in d["actions"] if a.get("actor") == ledger.ACTOR_USER)),
        "",
        "One line per message: lead | step | channel | state | send time",
    ]
    tokens = {f"c{cid}": t for cid, t in d["tokens"].items()}
    for q in queue[:60]:
        lines.append(" | ".join([tokens.get(q["lead_id"], "a lead outside the task"), q["step_label"], q["channel"], q["state_label"],
                                 (q.get("send") or {}).get("at_local") or "-"]))
    return _words("\n".join(lines))


def _tally(items) -> dict:
    out = {}
    for item in items:
        out[item] = out.get(item, 0) + 1
    return out


def get_needs_you(d) -> str:
    """What only the owner can decide: drafts to approve, "do not contact" tags to confirm, leads that go
    straight to the owner by status, replies that are held."""
    st = d["state"]
    asks = st.get("needs_you") or []
    waiting = sum(1 for q in st["queue"] if q["status"] == "draft" and not q["awaiting_rewrite"] and not q["blocked"])
    kinds = {"stop": "a \"do not contact\" tag to confirm or dismiss", "status": "a lead that goes straight to the owner",
             "reply": "a reply held for approval"}
    lines = [f"Drafts waiting for the owner's approval: {waiting}.",
             f"Other items for the owner: {len(asks)}. By kind: " + _counts(_tally(kinds.get(n["kind"], n["kind"]) for n in asks)),
             "Leads each status rule holds: " + _counts({guardrails.REASON_LABELS.get(k, k): v for k, v in (st.get("held_by_status") or {}).items()})]
    tokens = {f"c{cid}": t for cid, t in d["tokens"].items()}
    for n in asks[:30]:
        lines.append(f"- {tokens.get(n['lead_id'], 'a lead')}: {n['title']} ({n.get('origin') or 'real'})")
    lines.append("Where the owner answers: Dashboard, \"Needs you\", or the lead's drawer.")
    return _words("\n".join(lines))


def get_open_slots(d) -> str:
    """Open first-visit times in the next 14 days, computed from the snapshot, as counts per day."""
    s = d["state"]["schedule"]
    if not s.get("available"):
        return "Open times are not available: " + str(s.get("why") or "not computed") + "."
    b = s.get("backtest") or {}
    lines = [f"Open first-visit start times for {s['service']['name']} ({s['service']['duration']} minutes), from {s['from_local']} "
             f"to {s['to_local']}: {s['open']} in all, counted per groomer and start time, every {s['step']} minutes.",
             ("The times are verified" if s["verified"] else "The times are NOT verified (every slot shows \"slot unverified\")")
             + f": the backtest found {b.get('inside')} of {b.get('checked')} real booked services inside the computed hours "
             f"({_pct(b.get('rate'))}; the pass mark is {_pct(b.get('pass_mark'))}).",
             f"Groomers who can take this service: {len(s.get('staff') or [])}.",
             "Per day: open start times | the shop's real booked services that day"]
    lines += [f"- {day['label']}: {day['open']} open | {day['real_services']} real services" for day in s["days"]]
    return _words("\n".join(lines))


def get_bookings(d) -> str:
    """Local test bookings: made in a simulated or typed conversation, or by the owner in the page. Never real."""
    rows = d["state"]["schedule"].get("bookings") or []
    lines = [f"Local bookings: {len(rows)} (simulated or typed; none is a real appointment and nothing is written to MoeGo).",
             "By origin and status: " + _counts(_tally(f"{r['origin']} {r['status']}" for r in rows))]
    tokens = {f"c{cid}": t for cid, t in d["tokens"].items()}
    for r in rows[:MAX_ROWS * 2]:
        hour = tools._clock(r["start_min"])
        lines.append(f"- {r['day_label']} at {hour}: {r['service_name']}, {r['status']}, {r['origin']}, "
                     f"lead {tokens.get(r['lead_id'], 'none')}, slot {'verified' if r['slot_verified'] else 'unverified'}")
    return _words("\n".join(lines))


def get_tags_and_statuses(d) -> str:
    """Leads per tag and per status, real rows only: a model read the real messages, code stores the result."""
    t = d["state"]["tags"]
    labels = {x["key"]: x["label"] for x in (d["tag_list"] or {}).get("tags") or []}
    lines = [
        "Origin: real. A model read each lead's real messages once; these are counts over every lead in the shop's data, "
        "not only the task's.",
        f"The tag list has {t['list_size']} tags; {'approved' if t.get('list_approved') else 'not approved yet'} by the owner.",
        f"Leads with at least one tag: {t['leads_tagged']}. Leads read with no signal: {t['leads_no_signal']}.",
        "Leads per tag: " + _counts({labels.get(k, k): v for k, v in sorted(t["per_tag"].items(), key=lambda kv: -kv[1])}),
        "Leads per status: " + _counts(t.get("statuses")) + f". Open complaints: {t.get('open_complaints', 0)}.",
        f"\"Do not contact\" tags waiting for the owner's answer: {t.get('stops_waiting', 0)}; answered: {t.get('stops_answered', 0)}.",
    ]
    return "\n".join(lines)


def get_memory(d) -> str:
    """What the owner told the agent while approving drafts (the shop's memory file), and how often."""
    entries = d["state"]["memory"]["entries"]
    return (f"Entries in the memory file: {len(entries)}. By kind: " + _counts(_tally(e["kind"] for e in entries)) + ".\n"
            + tools.get_memory(d["shop"]))


def get_simulated_results(d) -> str:
    """Outcomes of the test conversations. Simulated or typed, never real, never a rate against the shop's history."""
    s = d["state"]["simulated"]
    return "\n".join([
        "Origin: simulated or typed. These are test conversations with simulated customers (or the owner typing as one). "
        "They say how the agent behaves, not how real customers would answer.",
        f"Leads with a simulated customer: {s.get('simulated_customers', 0)}.",
        "Conversations by how they stand: " + _counts(s.get("conversations")),
        "Conversation rows by origin: " + _counts(s.get("chat_messages")),
        "Local bookings by origin: " + _counts(s.get("bookings")),
        "Timed messages by status: " + _counts(s.get("messages_by_status")),
        "Lead states changed inside the test: " + _counts(s.get("state_changes")),
    ])


def get_proposals(d) -> str:
    """Changes the owner asked for here, and the ones that were applied to the shop's files. A proposal with
    no setting is a record only."""
    rows = d["proposals"]
    lines = [f"Proposals so far: {len(rows)}. By status: " + _counts(_tally(r["status"] for r in rows)) + "."]
    lines += [f"- {r['kind']}, {r['status']}" + (f", setting {r['setting']}" if r.get("setting") else ", a record only")
              + f": {r['change']}" for r in rows[-MAX_ROWS:]]
    done = d.get("changes") or []
    lines.append(f"Changes applied to the shop's files from accepted proposals: {len(done)}; undone since: "
                 f"{sum(1 for c in done if c['undone_at'])}.")
    lines += [f"- {c['summary']}" + (" (undone)" if c["undone_at"] else "") for c in done[-MAX_ROWS:]]
    return "\n".join(lines)


def get_settings(d) -> str:
    """The fixed list of settings a proposal may change, each with its value now (core/settings.py). Read only."""
    return settings.describe(d["shop"])


TOOLS = (("get_settings", get_settings), ("get_lead_funnel", get_lead_funnel), ("get_history_signals", get_history_signals),
         ("list_open_leads", list_open_leads), ("get_drafts", get_drafts), ("get_needs_you", get_needs_you),
         ("get_open_slots", get_open_slots), ("get_bookings", get_bookings),
         ("get_tags_and_statuses", get_tags_and_statuses), ("get_memory", get_memory),
         ("get_simulated_results", get_simulated_results), ("get_proposals", get_proposals))


def get_shop_rules(d) -> str:
    """Shop content for the system prompt: tone, playbook, hours, hand-off topics, the tag list's actions
    and rules, and the whole catalog (`get_service_prices`: shop data, not customer data)."""
    shop, content = d["shop"], d["content"]
    hand = content.rules.get("hand_off") or {}
    tag_list = d["tag_list"] or {}
    tags = [f"- {t['label']}: {t.get('action') or 'a description only, no action'}" + (f" (rule {t['rule']})" if t.get("rule") else "")
            for t in tag_list.get("tags") or []]
    parts = [
        tools.get_shop_rules(shop, content),
        "The shop has not answered these yet, so the agent hands each one to a person, never a guess:\n"
        + "\n".join(f"- {t}" for t in hand.get("topics_not_in_catalog") or []) if hand.get("topics_not_in_catalog") else "",
        "The tag list (what each tag makes the agent do):\n" + "\n".join(tags) if tags else "",
        "# The catalog (get_service_prices)\n\n" + shop_catalog.agent_text(d["catalog"]),
    ]
    return "\n\n".join(p for p in parts if p)


def sheet(d, cards=()) -> str:
    """Every tool's result, as the request carries it."""
    parts = [f"## {name}()\n{fn(d)}" for name, fn in TOOLS]
    parts += [f"## get_lead_card({token})\n{text}" for token, text in cards]
    return "\n\n".join(parts)


def build(d, question, cards=(), note="") -> dict:
    """The request, exactly as it is sent and logged."""
    now = datetime.fromtimestamp(d["now"], d["tz"])
    user = (f"now (the data's as-of time): {tools._day(now)}, {tools._clock(now.hour * 60 + now.minute)} shop time\n\n"
            f"# Tool results\n\n{sheet(d, cards)}\n\n# The owner's question\n\n{question}")
    if note:
        user += f"\n\n# Your last answer was not shown\n\n{note}"
    system = [knowledge.load(CALL), TASK + "\n\n# The shop (get_shop_rules)\n\n" + get_shop_rules(d)]
    return model.build(system, user, SCHEMA, call=CALL)


# ── the answer, checked by code ──
def allowed_figures(request: dict) -> set:
    """Every figure in a request: what the tools returned, the shop content, the knowledge and the question."""
    return figures("\n".join(outgoing.strings(request.get("system"))) + "\n" + "\n".join(outgoing.strings(request.get("messages"))))


def validate(result: dict, allowed: set, known_tokens) -> tuple:
    """(output, problem, bad figures). problem '' = the answer may be shown.
    allowed = `allowed_figures` of the first request of the question: a retry's note repeats the figures
    that were refused, and they must not become allowed by being quoted back."""
    if result["stop_reason"] == "refusal":
        return None, "model_refusal", []
    if result["stop_reason"] == "max_tokens":
        return None, "the answer was cut off", []
    try:
        out = json.loads(result["text"])
    except ValueError:
        return None, "the answer is not JSON", []
    if not isinstance(out, dict) or set(out) != set(SCHEMA["required"]):
        return None, "the answer has other fields than topic, answer, leads and proposal", []      # an "action" field lands here
    prop = out["proposal"]
    if (out["topic"] not in SCHEMA["properties"]["topic"]["enum"] or not isinstance(out["answer"], str)
            or not isinstance(out["leads"], list) or not isinstance(prop, dict)
            or set(prop) != _PROPOSAL_KEYS or prop["kind"] not in SCHEMA["properties"]["proposal"]["properties"]["kind"]["enum"]
            or any(not isinstance(prop[k], str) for k in _PROPOSAL_KEYS)):
        return None, "a field of the answer has the wrong form", []
    out["answer"] = out["answer"].strip()
    if out["topic"] == "out_of_scope":
        return {"topic": "out_of_scope", "answer": OUT_OF_SCOPE, "leads": [], "proposal": dict(NO_PROPOSAL)}, "", []
    if prop["kind"] == "locked":                # a guardrail or another fixed item: the fixed sentence, whatever the model wrote
        return {"topic": "rule_change", "answer": settings.LOCKED, "leads": [], "proposal": dict(NO_PROPOSAL)}, "", []
    if not out["answer"] or len(out["answer"]) > MAX_ANSWER:
        return None, "the answer is empty or too long", []
    if prop["kind"] in ("rule", "memory") and (not prop["change"].strip() or len(prop["change"]) > MAX_CHANGE
                                               or len(prop["reason"]) > MAX_REASON or len(prop["value"]) > MAX_VALUE):
        return None, "the proposal is empty or too long", []
    if prop["kind"] == "rule" and prop["setting"] not in settings.SETTINGS:
        return None, "a rule proposal must name one setting from the list in get_settings", []
    if prop["kind"] != "rule" and (prop["setting"] != "none" or prop["target"] or prop["value"]):
        return None, "only a rule proposal names a setting, a target and a value", []
    said = out["answer"] + " " + prop["change"] + " " + prop["reason"] + " " + prop["target"] + " " + prop["value"]
    if outgoing._EMAIL.search(said) or outgoing._PHONE.search(said):
        return None, "the answer holds a phone number or an email address", []
    if any(not isinstance(t, str) for t in out["leads"]) or (set(_TOKEN.findall(said)) | set(out["leads"])) - set(known_tokens):
        return None, "the answer names a lead that is not in the task", []
    bad = sorted(f[:-2] if f.endswith(".0") else f for f in figures(out["answer"]) - allowed)
    if bad:
        return None, "a figure no tool returned", bad
    out["leads"] = list(dict.fromkeys(out["leads"]))[:10]
    return out, "", []


def show(text, people: dict) -> str:
    """The answer for the page: the owner's first name beside each lead token, then the mask."""
    from core.state import mask
    by_token = {p["token"]: p for p in people.values()}

    def name(m):
        p = by_token.get(m.group(0))
        return f"{p['first']} ({m.group(0)})" if p and p["first"] else m.group(0)
    return mask(_TOKEN.sub(name, text))


def prepare(shop: Shop, led: ledger.Ledger, question, assign_tokens=True) -> dict:
    """Everything one question needs: the data, the question with tokens for names, and the request."""
    con = sqlite3.connect(f"file:{shop.snapshot_path}?mode=ro", uri=True)
    try:
        d = open_data(shop, led, con, assign_tokens)
        asked, mentioned = pseudonymise(question, d["people"])
        cards = [(d["tokens"][cid], get_lead_card(d, led, con, cid)) for cid in mentioned[:MAX_CARDS]]
        names = tools.owner_names(con, list(d["tokens"]))
    finally:
        con.close()
    return {"data": d, "question": asked, "cards": cards, "names": names, "request": build(d, asked, cards)}


def ask(shop: Shop, question, client=None) -> dict:
    """One question from the owner. Returns what the page shows; raises Refused when there is no answer.
    `client` is for tests; without it the key the user saved is used."""
    question = " ".join(question.split()) if isinstance(question, str) else ""
    if not question:
        raise Refused("empty", "Type a question first.")
    if len(question) > MAX_QUESTION:
        raise Refused("too_long", f"A question can be at most {MAX_QUESTION} characters.")
    if client is None and not apikey.status(shop)["set"]:
        raise Refused("no_key", model.NO_KEY)
    as_of = leads.snapshot_as_of(shop)
    led = ledger.open_ledger(shop, as_of)
    try:
        job = prepare(shop, led, question)
    finally:
        led.close()
    d, request, logs, out, failure = job["data"], job["request"], [], None, None
    checked, unusable = None, ""        # a rule proposal's setting and value, checked by code; or why it cannot be used
    allowed = allowed_figures(request)
    for _ in range(MAX_CALLS):
        try:
            result = model.send(shop, request, names=job["names"], client=client)
        except outgoing.Refused as err:
            logs.append(dict(outcome="refused", sent=False, reason=",".join(err.reasons), model=request["model"]))
            failure = Refused("outgoing", "Not sent: the outgoing check found " + ", ".join(outgoing.REASONS[r] for r in err.reasons)
                              + " in the request. Ask without a name, a phone number or an email address.", err.reasons)
            break
        except model.NoKey:
            raise Refused("no_key", model.NO_KEY)
        except model.Failed as err:
            logs.append(dict(outcome="failed", sent=True, reason=err.code, model=request["model"], request=json.dumps(request)))
            failure = Refused("model_failed", err.message, [err.code])
            break
        out, problem, bad = validate(result, allowed, set(d["tokens"].values()))
        checked, unusable = None, ""
        if out and out["proposal"]["kind"] == "rule":       # the setting, the target and the value, against the fixed list
            prop = out["proposal"]
            try:
                checked = settings.edit(shop, prop["setting"], prop["target"], prop["value"])
            except settings.Bad as err:
                out, unusable, problem = None, str(err), "the proposal cannot be used: " + str(err)
        logs.append(dict(outcome="written" if out else ("model_refusal" if problem == "model_refusal" else "invalid"), sent=True,
                         reason=problem + (": " + ", ".join(bad) if bad else ""), model=request["model"], request=json.dumps(request),
                         response=result["text"], stop_reason=result["stop_reason"], usage=result["usage"]))
        if out or problem == "model_refusal":
            failure = None if out else Refused("model_refusal", "The model declined to answer this question.")
            break
        failure = Refused("invalid", NOT_SHOWN if bad else f"The agent's answer could not be used ({problem}). Try asking in another way.")
        request = build(d, job["question"], job["cards"], note=(
            (f"These figures are in no tool result: {', '.join(bad)}. " if bad else f"Problem: {problem}. ")
            + "Answer again. State only figures that stand in a tool result, exactly as they stand, and do no arithmetic."))
    if unusable and out is None:
        # The owner asked for a change that is not one listed setting with a usable value: nothing is
        # stored, and the page says so in fixed words (code's reason, not the model's).
        failure = None
        out = {"topic": "rule_change", "leads": [], "proposal": dict(NO_PROPOSAL),
               "answer": settings.LOCKED if unusable == settings.LOCKED else f"I can't save that as a change. {unusable} {settings.CAN_CHANGE}"}
    proposal = None
    with ledger.session(shop) as led:
        for row in logs:
            led.log_call(CALL, **row)
        if out and out["proposal"]["kind"] in ("rule", "memory"):
            pairs = [pair for p in d["people"].values() for pair in approval._scrub_pairs(p)]
            change = memory.scrub(out["proposal"]["change"], pairs)[:MAX_CHANGE]
            reason = memory.scrub(out["proposal"]["reason"], pairs)[:MAX_REASON]
            proposal = {"kind": out["proposal"]["kind"], "change": change, "reason": reason, "status": "proposed",
                        "setting": "", "applies": False}
            if checked is not None:
                docs = settings.read(shop)
                proposal.update(setting=checked.setting, target=checked.target, applies=True, group=checked.group,
                                title=settings.title(docs, checked.setting, checked.target),
                                old=settings.show(checked.setting, checked.old_value), new=settings.show(checked.setting, checked.new_value))
            pid = led.add_proposal(proposal["kind"], change, reason, job["question"], setting=proposal["setting"],
                                   target=proposal.get("target", ""), value=json.dumps(checked.new_value) if checked is not None else "")
            proposal = {"id": pid, **proposal}
    if failure:
        raise failure
    by_token = {p["token"]: (cid, p) for cid, p in d["people"].items()}
    from core.state import mask
    return {"ok": True, "topic": out["topic"], "topic_label": TOPICS.get(out["topic"], ("",))[0],
            "answer": show(out["answer"], d["people"]), "answer_tokens": out["answer"],
            "leads": [{"token": t, "lead_id": f"c{by_token[t][0]}", "first_name": mask(by_token[t][1]["first"])} for t in out["leads"]],
            "proposal": proposal and {k: (mask(v) if isinstance(v, str) else v) for k, v in proposal.items()},
            "calls": len(logs)}


# The user's answer to a proposal (accept, confirm, decline) and the undo of an applied change are not here:
# they are core/changes.py, called by the server after the user's click. This module never decides.


def topics() -> list:
    return [{"key": k, "label": label, "example": example} for k, (label, example) in TOPICS.items()]


# ── the command line: counts and tokens only, never a name ──
def run(shop: Shop, question=None, dry_run=False, show_tools=False, client=None) -> int:
    """`python -m runtime ask`. --tools prints the tool results; --dry-run builds the request and runs the
    outgoing check (calls nothing, writes nothing); with a question it asks and prints the answer with tokens."""
    if question and not dry_run and not show_tools:
        try:
            a = ask(shop, question, client=client)
        except Refused as err:
            print(f"No answer ({err.why}): {err.message}")
            return 1
        print(f"Topic: {a['topic']}   model calls: {a['calls']}\n\n{a['answer_tokens']}")
        if a["proposal"]:
            print(f"\nSaved as proposal {a['proposal']['id']} ({a['proposal']['kind']}), waiting for you in the page: {a['proposal']['change']}")
        return 0
    led = ledger.open_ledger(shop, leads.snapshot_as_of(shop))
    try:
        job = prepare(shop, led, question or TOPICS["funnel"][1], assign_tokens=False)
    finally:
        led.close()
    if show_tools:
        print(sheet(job["data"], job["cards"]))
        return 0
    found = outgoing.problems(job["request"], job["names"])
    size = len(json.dumps(job["request"]))
    print(f"Dry run, {shop.slug}: one Ask request built from {len(TOOLS)} tools, {len(job['cards'])} lead cards. "
          "Nothing was sent and nothing was written.")
    print(f"  outgoing check: {'refused (' + ', '.join(found) + ')' if found else 'passes'}   request: {size} characters   "
          f"model: {job['request']['model']}   API key set: {'yes' if apikey.status(shop)['set'] else 'no'}")
    return 0
