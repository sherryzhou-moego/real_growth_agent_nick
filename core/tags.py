"""Lead tags (plan 1.9, section 2; piece 6).

Two steps, each its own model call of plan section 2:

  tag list   `tags --propose`. The model reads 200 real threads, sampled from every customer who wrote
             something, and proposes a list. The threads go in batches (BATCH per call); a last call
             merges the batches' candidates and sees no message. The list is written to
             shops/<shop>/tags.yaml with `approved: false`: tag names, descriptions and counts, never
             a quoted message. The user edits it and approves it (`tags --approve`).
  tagger     `tags --run`. One call per lead in the snapshot, booked or not, and nobody else. A lead
             with no thread, or only automatic messages, gets `no_signal` with no call. Each tag keeps
             a confidence and the id of the message behind it; the text stays in the snapshot and is
             shown in the page only. A tag that is not on the list becomes a proposal, which applies
             only after the user accepts it (`tags --accept KEY`).

What a request holds:
  tag list   real messages only, scrubbed. No lead facts, no token, no name
  tagger     the lead card (a token and its facts), the lead's real messages, scrubbed, and the tag list
Scrubbed = phones and emails masked, the owner's and the pets' names replaced by placeholders, staff
names by [staff], and every owner name the outgoing check will look for by [name]. Times are written
as "day 3, 14:05" counted from the thread's first shown message, so no date reads as a phone number.
Both calls need `outgoing.real_messages_allowed`: with the shop's `use_message_text` off nothing runs.
`core.model.send` runs the outgoing check on every request; a refused one is logged and not sent.

What is never a tag (health, money, family, ethnicity, religion, any other sensitive trait) is in the
prompt and is also code: `sensitive` drops such a tag from a proposed list, from a tagger's new tag
and from a list read from the file. Rules files and the model cannot switch it off.

Tags are local rows in the ledger (`lead_tags`), origin `real`: nothing is written to MoeGo.

Piece T2 (docs/tag-change-plan.md, changes A, B and the file format of G):
  specifics  a tag the list marks `needs: times` comes with days and a part of the day; one marked
             `needs: note` comes with `detail`, one short phrase in the model's words. `clean_detail` drops a
             detail that holds a phone, an email, a known name, a placeholder or a sensitive word; the tag
             stays, marked "specifics missing".
  status     the same answer carries one status for the customer (satisfied, neutral, confused, unhappy,
             angry) and the open-complaint flag. Code adds a complaint when a customer message holds a
             complaint word (`guardrails.mentions_complaint`); it never removes one. A lead whose customer
             wrote nothing has no status row: unknown. Rows: `lead_status` in the ledger.
  tags.yaml  each tag may carry `needs`, `action` (one sentence for the model, used from piece T3) and
             `rule` (one of RULES, enforced by code from piece T3); the five statuses have their own
             section `statuses:` and are not tags.
"""
import html
import json
import os
import random
import re
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo

import yaml

from core import apikey, approval, guardrails, handling, ledger, memory, model, outgoing, textclean, tools
from core.shop import Shop

CALL_LIST, CALL_TAG = "tag_list", "tagger"
THREADS = 200               # plan 1.9
BATCH = 50                  # threads per tag-list call
SEED = 6                    # the sample is the same on every run of one snapshot
LIST_MESSAGES = 16          # newest written messages of a thread, tag list
LEAD_MESSAGES = 40          # the same, tagger
MAX_CHARS = 300             # characters of one message
MAX_LIST = 25               # tags on a proposed list
MAX_TAGS = 5                # tags on one lead
MAX_LABEL, MAX_DESCRIPTION = 40, 200
NO_SIGNAL = "no_signal"
CONFIDENCES = ("high", "medium", "low")
REVIEW_LEADS = 30           # plan 1.9, "Check"
FILE_NAME = "tags.yaml"
REVIEW_NAME = "tags-review.html"
_KEY = re.compile(r"[a-z][a-z0-9_]{1,39}$")
# Piece T2. What a tag on the list may ask for, and the fixed names a tag's `rule` may be (change G: the
# user picks one, and cannot invent one; code enforces them from piece T3).
NEEDS = ("none", "times", "note")
# What code does for each rule is in core/guardrails.py and core/handling.py (piece T3). quote_price was
# added by T3: it marks the tag that lets a timed message state a catalog price ("asks about price").
RULES = ("hand_off", "confirm_stop", "no_nudge", "prefer_slots", "quote_price")
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
PARTS = ("morning", "afternoon", "evening", "any")
MAX_DETAIL = 80             # characters of a tag's `detail`
MAX_ACTION = 300
STATUSES = ledger.LEAD_STATUSES
UNKNOWN = "unknown"         # no status row: the customer wrote nothing
# Used when tags.yaml has no `statuses:` entry for a status. The shop's own wording is in the file.
STATUS_DEFAULTS = {
    "satisfied": ("Status: satisfied", "The customer's latest messages are happy or thankful."),
    "neutral": ("Status: neutral", "The customer's latest messages just handle business, with no clear feeling either way."),
    "confused": ("Status: confused", "The customer is unsure or does not understand something and shows no displeasure."),
    "unhappy": ("Status: unhappy", "The customer voices displeasure in a restrained tone. Outranks confused."),
    "angry": ("Status: angry", "The customer is displeased in a heated tone."),
}
_DIGITS = re.compile(r"\d(?:[\s().-]{0,2}\d){6,}")       # seven digits or more: reads as a phone number
# Stems of words a tag may not be about (plan 1.9, "What is never a tag"). Checked on the key, the
# label and the description of anything a model proposes, and on key and label of the file's list.
_SENSITIVE = re.compile(
    r"\b(health|medic|illness|disease|sick|disab|diagnos|surgery|cancer|pregnan|mental|allerg|injur|"
    r"income|salary|debt|poor|wealth|financ|afford|bankrupt|unemploy|"
    r"famil|marri|marital|divorc|spouse|husband|wife|child|kids|widow|death|died|funeral|"
    r"ethnic|race|racial|nationalit|immigra|religio|church|faith|politic|gender|sexual|elderly)", re.IGNORECASE)

WHAT_A_TAG_IS = """A tag describes how a customer behaves and what they prefer around dog grooming, as shown by what they wrote:
replies fast or slow, asks about price, asks for one groomer, reschedules often, cancels late, complained before,
prefers text or call, asked not to be contacted, and the like.

Never a tag, even if a message mentions it: health (the person's or the pet's), money or what someone can afford,
family, ethnicity, religion, politics, age, or any other sensitive trait. Do not turn such a detail into a tag under
another name.

The messages are scrubbed: {owner_first_name}, {pet_name}, [name], [staff], [phone] and [email] stand for what was
removed. Never try to guess them. Lines that only count automatic messages are reminders and confirmations the
booking system sent; they say nothing about the customer."""

LIST_TASK = """# Your task

You are helping a dog grooming shop build a short list of lead tags. Below are message threads between the shop
and its customers. Read them and propose the tags this shop would find useful.

""" + WHAT_A_TAG_IS + """

Propose at most 15 tags. Each tag must be general (it fits many customers), observable in messages, and useful
for deciding how to follow up with a new lead. Give each:
- key: lower case letters and underscores, for example asks_about_price
- label: two to four plain words
- description: one sentence saying when the tag applies. Do not quote or paraphrase any one customer's message
- threads: in how many of the threads below you saw it
"""

MERGE_TASK = """# Your task

Several readers each proposed lead tags for the same dog grooming shop from different message threads. Below are
their candidates, each with an id and the number of threads it was seen in. Merge them into one list of at most
""" + str(MAX_LIST) + """ tags: join candidates that mean the same, drop ones seen once that would not help, keep the wording plain.

""" + WHAT_A_TAG_IS + """

Give each tag a key (lower case letters and underscores), a label (two to four plain words), a description (one
sentence saying when it applies) and `from`: the ids of every candidate it stands for.
"""

TAG_TASK = """# Your task

You tag one lead of a dog grooming shop from the lead's facts and messages. Use only the tags on the list below.

""" + WHAT_A_TAG_IS + """

Rules:
- Give a tag only when a message shows it. For each tag name the one message that shows it best, by its id (M3),
  and a confidence: high, medium or low.
- At most """ + str(MAX_TAGS) + """ tags. No tags at all is a good answer when the messages show nothing: return an empty list.
- If the messages clearly show a behaviour the list has no tag for, you may propose one new tag in `new_tags`
  (label, one-sentence description, the message id, a confidence). It will not apply until the owner accepts it.
  Otherwise leave `new_tags` empty.
- Specifics. Some tags on the list are marked [needs times] or [needs a note].
  [needs times]: give `days`, every day of the week the customer can come (leave it empty when any day fits), and
  `part_of_day`: morning, afternoon, evening, or any. Give the standing preference only; leave out one-off dates
  such as "not this week".
  [needs a note]: give `detail`, one short phrase of at most """ + str(MAX_DETAIL) + """ characters in your own words that says what
  exactly, for example "no shaving" or "full groom with nail trim". Say "the dog" and "the owner": never a name,
  a placeholder, a phone number or an email, and nothing about health, money or family.
  For every other tag leave `days` empty and `part_of_day` and `detail` as "".
- Status. Apart from the tags, pick exactly one `status` for the customer from the list of statuses below. Read
  it from the customer's own messages only, the latest ones counting most; a message from the shop says nothing
  about it. If the customer wrote nothing, answer neutral. `status_evidence` is the id of the customer message
  that shows the status best.
- `open_complaint` is true only when the customer raised a problem and asked the shop to deal with it: a refund,
  a redo, an explanation. The tone does not matter: a calm complaint is still a complaint.

The tag list:
"""

LIST_SCHEMA = {
    "type": "object",
    "properties": {"tags": {"type": "array", "items": {
        "type": "object",
        "properties": {"key": {"type": "string"}, "label": {"type": "string"}, "description": {"type": "string"},
                       "threads": {"type": "integer"}},
        "required": ["key", "label", "description", "threads"], "additionalProperties": False}}},
    "required": ["tags"], "additionalProperties": False,
}
MERGE_SCHEMA = {
    "type": "object",
    "properties": {"tags": {"type": "array", "items": {
        "type": "object",
        "properties": {"key": {"type": "string"}, "label": {"type": "string"}, "description": {"type": "string"},
                       "from": {"type": "array", "items": {"type": "string"}}},
        "required": ["key", "label", "description", "from"], "additionalProperties": False}}},
    "required": ["tags"], "additionalProperties": False,
}


def tag_schema(keys) -> dict:
    return {
        "type": "object",
        "properties": {
            "tags": {"type": "array", "items": {
                "type": "object",
                "properties": {"tag": {"type": "string", "enum": list(keys)},
                               "confidence": {"type": "string", "enum": list(CONFIDENCES)},
                               "evidence": {"type": "string"},
                               "days": {"type": "array", "items": {"type": "string", "enum": list(DAYS)}},
                               "part_of_day": {"type": "string", "enum": list(PARTS) + [""]},
                               "detail": {"type": "string"}},
                "required": ["tag", "confidence", "evidence", "days", "part_of_day", "detail"], "additionalProperties": False}},
            "new_tags": {"type": "array", "items": {
                "type": "object",
                "properties": {"label": {"type": "string"}, "description": {"type": "string"},
                               "confidence": {"type": "string", "enum": list(CONFIDENCES)},
                               "evidence": {"type": "string"}},
                "required": ["label", "description", "confidence", "evidence"], "additionalProperties": False}},
            # Piece T2, change B: one required field with a fixed set of values, so exactly one status comes back.
            "status": {"type": "string", "enum": list(STATUSES)},
            "status_evidence": {"type": "string"},
            "open_complaint": {"type": "boolean"},
        },
        "required": ["tags", "new_tags", "status", "status_evidence", "open_complaint"], "additionalProperties": False,
    }


class Stop(Exception):
    """The command cannot go on; the message is for the user."""


# ── the tag list file ──
def list_path(shop: Shop):
    return shop.folder / FILE_NAME


def sensitive(*texts) -> bool:
    return any(_SENSITIVE.search(t or "") for t in texts)


def slug(text) -> str:
    key = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")[:40].strip("_")
    return key if _KEY.match(key) else ""


def clean_tag(raw, check_description=True):
    """A tag as the file keeps it, or None when it is unusable or about a sensitive trait."""
    if not isinstance(raw, dict):
        return None
    label = " ".join(str(raw.get("label") or "").split())[:MAX_LABEL]
    key = slug(raw.get("key")) or slug(label)
    description = " ".join(str(raw.get("description") or "").split())[:MAX_DESCRIPTION]
    if not key or key == NO_SIGNAL or not label:
        return None
    if sensitive(key.replace("_", " "), label, description if check_description else ""):
        return None
    return {"key": key, "label": label, "description": description}


def _words(value, limit) -> str:
    return " ".join(str(value or "").split())[:limit]


def clean_statuses(raw) -> list:
    """The five statuses, always all five and in their fixed order: the file's label and description where
    it gives them, else the defaults. The set of statuses is code; the wording is the shop's."""
    given = {str(s.get("key") or ""): s for s in (raw or []) if isinstance(s, dict)}
    out = []
    for key in STATUSES:
        s = given.get(key) or {}
        out.append({"key": key, "label": _words(s.get("label"), MAX_LABEL) or STATUS_DEFAULTS[key][0],
                    "description": _words(s.get("description"), MAX_DESCRIPTION) or STATUS_DEFAULTS[key][1]})
    return out


def load_list(shop: Shop):
    """The shop's tag list: {"approved", "tags": [...], "statuses": [...], "dropped": n, ...}; None when there
    is no file. Every tag has `needs` (none, times or note), `action` (may be empty: a description only) and
    `rule` (one of RULES or empty; a name that is not on the list is ignored)."""
    path = list_path(shop)
    if not path.is_file():
        return None
    data = yaml.safe_load(path.read_text()) or {}
    tags, seen, dropped = [], set(), 0
    for raw in data.get("tags") or []:
        tag = clean_tag(raw, check_description=False)
        if tag is None or tag["key"] in seen:
            dropped += 1
            continue
        seen.add(tag["key"])
        if isinstance(raw.get("threads"), int):
            tag["threads"] = raw["threads"]
        tag["needs"] = raw.get("needs") if raw.get("needs") in NEEDS else "none"
        tag["action"] = _words(raw.get("action"), MAX_ACTION)
        tag["rule"] = raw.get("rule") if raw.get("rule") in RULES else ""
        tags.append(tag)
    return {"approved": data.get("approved") is True, "tags": tags, "dropped": dropped,
            "statuses": clean_statuses(data.get("statuses")),
            "proposed_on": str(data.get("proposed_on") or ""), "threads_read": data.get("threads_read")}


def save_list(shop: Shop, tags, approved, proposed_on="", threads_read=None, statuses=None):
    """Write tags.yaml. The file is shop content and tracked by git: names, descriptions and counts only.
    statuses: None keeps the ones the file has now (the shop's wording), or the defaults for a new file."""
    head = ("# Lead tags for this shop (plan 1.9). Written by `python -m runtime tags`; edit it freely: change a label\n"
            "# or a description, delete a tag, add one. Comments you add are not kept when a command rewrites the file.\n"
            "# A tag is behaviour or preference around grooming. Never health, money, family, ethnicity, religion or any\n"
            "# other sensitive trait: code drops such a tag whatever this file says.\n"
            "# `threads` = in how many of the threads read the model saw the tag. `approved: true` (or\n"
            "# `python -m runtime tags --approve`) lets `tags --run` use the list.\n"
            "# `statuses`: one status per customer, apart from the tags. The five keys are fixed by code; the label and\n"
            "# the description are yours. A complaint is a separate yes or no beside the status, not a status.\n"
            "# Per tag: `needs` = what the tagger must add: none, times (days and part of the day) or note (one short\n"
            "# phrase). `action` = one sentence telling the agent what to do for a lead with this tag; a tag with no\n"
            "# action is a description only: shown in the page, given to the agent as no instruction. `rule` = optional,\n"
            "# one of the names below; code enforces it whatever the agent writes. Both are in use (build piece T3).\n"
            "#   hand_off      the lead goes straight to you: no reply, no timed message\n"
            "#   confirm_stop  the lead becomes a \"Needs you\" item; nothing is drafted until you confirm or release it.\n"
            "#                 The tag alone never puts a lead on the suppression list\n"
            "#   no_nudge      no playbook step of kind nudge\n"
            "#   prefer_slots  open times that match the tag's days and part of the day are offered first\n"
            "#   quote_price   a timed message may state the catalog price, once weight and service are known\n")
    if statuses is None:
        current = load_list(shop)
        statuses = current["statuses"] if current else clean_statuses(None)
    rows = []
    for t in tags:
        row = {k: t[k] for k in ("key", "label", "description", "threads") if k in t}
        row["needs"] = t.get("needs") if t.get("needs") in NEEDS else "none"
        if t.get("action"):
            row["action"] = t["action"]
        if t.get("rule") in RULES:
            row["rule"] = t["rule"]
        rows.append(row)
    body = {"approved": bool(approved), "proposed_on": proposed_on, "threads_read": threads_read,
            "statuses": [{k: s[k] for k in ("key", "label", "description")} for s in statuses], "tags": rows}
    list_path(shop).write_text(head + yaml.safe_dump(body, sort_keys=False, allow_unicode=True, width=120))


# ── threads from the snapshot ──
def _snapshot(shop: Shop) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{shop.snapshot_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def staff_names(con: sqlite3.Connection) -> list:
    try:
        rows = con.execute("SELECT first_name, last_name FROM staff").fetchall()
    except sqlite3.OperationalError:          # a snapshot without the table
        return []
    return [n.strip() for r in rows for n in (r[0] or "", r[1] or "") if len(n.strip()) >= 3 and n.strip().lower() not in tools.NOT_NAMES]


def _forms_pattern(names):
    forms = sorted(outgoing._name_forms(names), key=len, reverse=True)
    return re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, forms)) + r")(?!\w)") if forms else None


def thread(con: sqlite3.Connection, customer_id, since=None, stats=None) -> list:
    """The customer's messages, oldest first: {"id", "kind", "at", "text"}. kind = inbound, staff_text or
    auto_text (core.state.message_kind). `id` is the message's row id in the snapshot.

    The text is cleaned first (core.textclean: no web code, no quoted old email, no signature line). A
    message that is empty after cleaning is left out, as if it was not written. `stats`, when given, is a
    dict that counts the messages a person wrote: "cleaned" (something was removed) and "empty" (nothing
    was left)."""
    from core.state import message_kind
    sql, args = ("SELECT rowid AS id, type, method, source, target_type, create_time, message_text FROM messages "
                 "WHERE customer_id = ?"), [customer_id]
    if since is not None:
        sql, args = sql + " AND create_time >= ?", args + [since]
    out = []
    for r in con.execute(sql + " ORDER BY create_time, rowid", args):
        raw = r["message_text"] or ""
        if not raw.strip():
            continue
        text, kind = textclean.clean_message(raw), message_kind(r)
        if stats is not None and kind != "auto_text":
            stats["cleaned"] = stats.get("cleaned", 0) + textclean.was_cleaned(raw, text)
            stats["empty"] = stats.get("empty", 0) + (not text)
        if text:
            out.append({"id": r["id"], "kind": kind, "at": int(r["create_time"] or 0), "text": text})
    return out


def written(messages) -> list:
    """The messages a person wrote: the customer's and the staff's own texts."""
    return [m for m in messages if m["kind"] != "auto_text"]


def render(messages, tz, scrub, limit) -> tuple:
    """(lines, {"M1": message id, ...}). The newest `limit` written messages, each scrubbed and cut; runs of
    automatic messages between them are one count line. Times count days from the first shown message."""
    keep = written(messages)[-limit:]
    if not keep:
        return [], {}
    first = keep[0]["at"]
    shown = [m for m in messages if m["at"] >= first]
    day0 = datetime.fromtimestamp(first, tz).date()
    lines, ids, auto, n = [], {}, 0, 0
    hidden = len(written(messages)) - len(keep)
    if hidden:
        lines.append(f"earlier written messages not shown: {hidden}")
    for m in shown:
        if m["kind"] == "auto_text":
            auto += 1
            continue
        if auto:
            lines.append(f"automatic messages from the shop: {auto}")
            auto = 0
        n += 1
        ids[f"M{n}"] = m["id"]
        local = datetime.fromtimestamp(m["at"], tz)
        who = "customer" if m["kind"] == "inbound" else "shop staff"
        lines.append(f"M{n} (day {(local.date() - day0).days + 1}, {local:%H:%M}) {who}: {scrub(m['text'])[:MAX_CHARS]}")
    if auto:
        lines.append(f"automatic messages from the shop: {auto}")
    return lines, ids


def scrubber(shop: Shop, customer_id, staff_pattern, names_pattern):
    """A function that makes one message of this customer fit for a request."""
    pairs = approval._scrub_pairs(approval.lead_names(shop, customer_id))

    def scrub(text):
        text = memory.scrub(text, pairs)
        if names_pattern is not None:
            text = names_pattern.sub("[name]", text)
        if staff_pattern is not None:
            text = staff_pattern.sub("[staff]", text)
        return text
    return scrub


def sample(con: sqlite3.Connection, count=THREADS, seed=SEED) -> list:
    """Customer ids for the tag list: a fixed-seed sample of every customer who wrote something."""
    ids = [r[0] for r in con.execute(
        "SELECT DISTINCT customer_id FROM messages WHERE type = 2 AND customer_id IS NOT NULL "
        "AND TRIM(COALESCE(message_text, '')) <> '' ORDER BY customer_id")]
    return sorted(random.Random(seed).sample(ids, min(count, len(ids))))


def list_requests(shop: Shop, con: sqlite3.Connection, count=THREADS, batch=BATCH, seed=SEED, stats=None) -> list:
    """One request per batch of sampled threads: [{"request", "names", "threads"}]. `stats`: see `thread`."""
    tz, staff = ZoneInfo(shop.timezone), _forms_pattern(staff_names(con))
    ids, jobs = sample(con, count, seed), []
    for i in range(0, len(ids), batch):
        part = ids[i:i + batch]
        names = tools.owner_names(con, part)
        pattern = _forms_pattern(names)
        blocks = []
        for n, cid in enumerate(part, 1):
            lines, _ = render(thread(con, cid, stats=stats), tz, scrubber(shop, cid, staff, pattern), LIST_MESSAGES)
            if lines:
                blocks.append(f"thread {n}\n" + "\n".join(lines))
        text = "\n\n".join(blocks)
        if pattern is not None:                 # the labels too: nothing the outgoing check looks for is left
            text = pattern.sub("[name]", text)
        jobs.append({"request": model.build([LIST_TASK], text, LIST_SCHEMA), "names": names, "threads": len(blocks)})
    return jobs


# ── calling the model ──
def _call(shop: Shop, led: ledger.Ledger, call, request, names=(), client=None, customer_id=None):
    """Send one request and log it. Returns (output dict or None, outcome). Raises Stop on a key problem."""
    def log(outcome, sent, reason="", result=None):
        result = result or {}
        led.log_call(call, outcome, sent, customer_id, reason=reason, model=request["model"], request=json.dumps(request),
                     response=result.get("text"), stop_reason=result.get("stop_reason"), usage=result.get("usage"))
    try:
        result = model.send(shop, request, names=names, client=client)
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
        output = json.loads(result["text"])
        if not isinstance(output, dict) or not isinstance(output.get("tags"), list):
            raise ValueError("not the expected JSON")
    except ValueError as err:
        log("invalid", True, str(err)[:200], result)
        return None, "invalid"
    log("written", True, "", result)
    return output, "written"


def _need_messages(shop: Shop, call):
    if not outgoing.real_messages_allowed(shop, call):
        raise Stop(f"`use_message_text` is off in shops/{shop.slug}/shop.yaml, so no real message text may go to the "
                   f"model and there is nothing to read tags from. Nothing was sent.")


def merge_text(candidates) -> str:
    return "\n".join(f"{c['id']}: {c['key']} | {c['label']} | {c['description']} | seen in {c['threads']} threads"
                     for c in candidates)


def propose(shop: Shop, dry_run=False, again=False, client=None, count=THREADS, batch=BATCH) -> int:
    """`tags --propose`. Prints tag names and counts only."""
    try:
        _need_messages(shop, CALL_LIST)
        current = load_list(shop)
        con = _snapshot(shop)
        try:
            cleaning = {}
            jobs = list_requests(shop, con, count, batch, stats=cleaning)
        finally:
            con.close()
        read = sum(j["threads"] for j in jobs)
        if dry_run:
            found = [outgoing.problems(j["request"], j["names"]) for j in jobs]
            kinds = sorted({k for f in found for k in f})
            print(f"Dry run, {shop.slug}: {read} threads in {len(jobs)} requests, then 1 request to merge. "
                  f"Nothing was sent and nothing was written.")
            print(f"  would be sent: {sum(not f for f in found)}   refused by the outgoing check: {sum(bool(f) for f in found)}"
                  + (f" ({', '.join(kinds)})" if kinds else ""))
            print(f"  largest request: {max((len(json.dumps(j['request'])) for j in jobs), default=0)} characters   "
                  f"model: {model.MODEL}   API key set: {'yes' if apikey.status(shop)['set'] else 'no'}")
            print(f"  messages cleaned: {cleaning.get('cleaned', 0)}   messages empty after cleaning: {cleaning.get('empty', 0)}"
                  f"   (messages a person wrote, in the sampled threads)")
            return 0
        if current and current["approved"] and not again:
            raise Stop(f"shops/{shop.slug}/{FILE_NAME} is already approved ({len(current['tags'])} tags). "
                       f"Add --again to propose a new list in its place.")
        if client is None and not apikey.status(shop)["set"]:
            raise Stop(f"No API key is set, so no list was proposed. Save a key in the page's Settings "
                       f"(python -m runtime serve), then run this again.")
        candidates, outcomes, dropped = [], {}, 0
        with ledger.session(shop) as led:
            for job in jobs:
                output, outcome = _call(shop, led, CALL_LIST, job["request"], job["names"], client)
                outcomes[outcome] = outcomes.get(outcome, 0) + 1
                for raw in (output or {}).get("tags", []):
                    tag = clean_tag(raw)
                    if tag is None:
                        dropped += 1
                        continue
                    seen = raw.get("threads") if isinstance(raw.get("threads"), int) else 0
                    candidates.append({**tag, "threads": max(0, min(seen, job["threads"])), "id": f"C{len(candidates) + 1}"})
            if not candidates:
                raise Stop("No list: " + ", ".join(f"{k} {v}" for k, v in sorted(outcomes.items()))
                           + ". See the model log in the page's Settings.")
            final = None
            if len(jobs) > 1:
                output, outcome = _call(shop, led, CALL_LIST, model.build([MERGE_TASK], merge_text(candidates), MERGE_SCHEMA),
                                        client=client)
                outcomes["merge " + outcome] = 1
                if output is not None:
                    by_id, final = {c["id"]: c for c in candidates}, []
                    for raw in output["tags"]:
                        tag = clean_tag(raw)
                        if tag is None:
                            dropped += 1
                            continue
                        src = {i for i in raw.get("from") or [] if i in by_id}
                        final.append({**tag, "threads": min(read, sum(by_id[i]["threads"] for i in src))})
            if final is None:                   # one batch, or the merge failed: join the candidates by key
                joined = {}
                for c in candidates:
                    if c["key"] in joined:
                        joined[c["key"]]["threads"] += c["threads"]
                    else:
                        joined[c["key"]] = {k: c[k] for k in ("key", "label", "description", "threads")}
                final = list(joined.values())
        seen, tags = set(), []
        for t in sorted(final, key=lambda t: -t["threads"]):
            if t["key"] not in seen and len(tags) < MAX_LIST:
                seen.add(t["key"])
                tags.append(t)
        save_list(shop, tags, approved=False, proposed_on=datetime.now().strftime("%Y-%m-%d"), threads_read=read)
    except Stop as err:
        print(str(err))
        return 1
    print(f"Tag list, {shop.slug}: {len(tags)} tags proposed from {read} threads "
          f"({', '.join(f'{k} {v}' for k, v in sorted(outcomes.items()))}; dropped as sensitive or unusable: {dropped}).")
    for t in tags:
        print(f"  {t['key']:<32} {t['threads']:>4} threads   {t['label']}")
    print(f"Written to shops/{shop.slug}/{FILE_NAME} with approved: false. Edit it, then run: python -m runtime tags --approve")
    return 0


def approve(shop: Shop) -> int:
    current = load_list(shop)
    if current is None or not current["tags"]:
        print(f"There is no tag list yet (shops/{shop.slug}/{FILE_NAME}). Run: python -m runtime tags --propose")
        return 1
    save_list(shop, current["tags"], True, current["proposed_on"], current["threads_read"])
    print(f"Approved: {len(current['tags'])} tags in shops/{shop.slug}/{FILE_NAME}"
          + (f" ({current['dropped']} dropped as sensitive, unusable or repeated)" if current["dropped"] else "")
          + ". Next: python -m runtime tags --run")
    return 0


# ── tagging leads ──
_NEEDS_MARK = {"times": " [needs times]", "note": " [needs a note]"}


def tag_system(tag_list, statuses=None) -> list:
    lines = "\n".join(f"- {t['key']}: {t['label']}. {t['description']}{_NEEDS_MARK.get(t.get('needs'), '')}" for t in tag_list)
    moods = "\n".join(f"- {s['key']}: {s['description']}" for s in (statuses or clean_statuses(None)))
    return [TAG_TASK + lines + "\n\nThe statuses (pick exactly one):\n" + moods]


def needs_of(tag_list) -> dict:
    return {t["key"]: t.get("needs") or "none" for t in tag_list}


def clean_detail(text, names=()) -> str:
    """A tag's `detail` as it may be stored, or "" when it must be dropped (docs/tag-change-plan.md,
    section 3): it holds an email or an `@`, a run of digits that reads as a phone, a name the outgoing
    check looks for, a placeholder, or a sensitive word. The checks run on the whole phrase, then it is
    cut to MAX_DETAIL characters. The tag itself stays."""
    text = " ".join(str(text or "").split())
    if not text:
        return ""
    if "@" in text or memory._EMAIL.search(text) or memory._PHONE.search(text) or _DIGITS.search(text):
        return ""
    if any(ch in text for ch in "[]{}"):          # a placeholder: it stands for a name, a phone or an email
        return ""
    pattern = _forms_pattern(names)
    if pattern is not None and pattern.search(text):
        return ""
    if sensitive(text):
        return ""
    return text[:MAX_DETAIL].rstrip()


def specifics_missing(row, needs) -> bool:
    """A tag that needs specifics and has none: kept, and shown as "specifics missing"."""
    if needs == "times":
        return not row.get("days") and (row.get("part_of_day") or "any") == "any"
    if needs == "note":
        return not row.get("detail")
    return False


def specifics_text(row) -> str:
    """A tag's specifics in words, for the page and the review file: "Sat, Sun, morning" or the detail."""
    days = row.get("days") or []
    days = [d for d in (days.split(",") if isinstance(days, str) else days) if d in DAYS]
    part = row.get("part_of_day") or ""
    words = [d.capitalize() for d in days] + ([part] if part in PARTS[:3] else [])
    return ", ".join(words) or (row.get("detail") or "")


def lead_job(shop: Shop, con: sqlite3.Connection, lead: dict, token, tag_list, now, tz, staff_pattern, stats=None,
             statuses=None) -> dict:
    """What one tagger call needs, or {"skip": why} when the lead has nothing a person wrote (after
    cleaning: a message that is only web code or a quoted old email does not count). `stats`: see `thread`.
    `customer`: the ids (M3) of the messages the customer wrote, oldest first; `texts`: those messages, for
    the complaint word scan in code (never sent anywhere); `times`: when each shown message was written."""
    cid = lead["customer_id"]
    messages = thread(con, cid, since=int(lead["created_at"]) - 300, stats=stats)
    if not written(messages):
        return {"skip": "no messages" if not messages else "automatic messages only"}
    names = tools.owner_names(con, [cid])
    pattern = _forms_pattern(names)
    lines, ids = render(messages, tz, scrubber(shop, cid, staff_pattern, pattern), LEAD_MESSAGES)
    card = tools.get_lead_card(shop, con, lead, token, now, tz)
    text = tools.card_text(card, messages_shown=True) + "\n\nmessages, oldest first:\n" + "\n".join(lines)
    if pattern is not None:
        text = pattern.sub("[name]", text)
    by_id = {m["id"]: m for m in messages}
    customer = [k for k, v in ids.items() if by_id[v]["kind"] == "inbound"]
    return {"names": names, "ids": ids, "customer": customer, "texts": [by_id[ids[k]]["text"] for k in customer],
            "times": {k: by_id[v]["at"] for k, v in ids.items()},
            "request": model.build(tag_system(tag_list, statuses), text, tag_schema([t["key"] for t in tag_list]), call=CALL_TAG)}


def read_status(output: dict, customer, texts=()):
    """The customer's status from a tagger answer, or None when there is none to set: the customer wrote
    nothing (the status is then unknown, whatever the model said), or the answer names no known status.
    customer: the ids of the customer's messages that were shown, oldest first. texts: those messages; a
    complaint word in one of them sets the complaint flag even when the model did not (it never removes one).
    Returns {"status", "open_complaint", "complaint_source", "evidence", "last"}; the last two are ids."""
    if not customer or output.get("status") not in STATUSES:
        return None
    said = output.get("open_complaint") is True
    scanned = any(guardrails.mentions_complaint(t) for t in texts)
    return {"status": output["status"], "open_complaint": said or scanned,
            "complaint_source": "both" if said and scanned else "model" if said else "words" if scanned else "",
            "evidence": output.get("status_evidence") if output.get("status_evidence") in customer else customer[-1],
            "last": customer[-1]}


def read_answer(output: dict, ids: dict, keys, needs=None, names=(), stats=None) -> tuple:
    """(tags, new tags) the answer may claim: a tag on the list, a known confidence, a message that was shown.
    needs: {tag key: none, times or note}. A tag keeps only the specifics its `needs` asks for: days and
    part of the day, or a detail that passed `clean_detail` (names: what the outgoing check looks for).
    stats, when given, counts "detail dropped" and "specifics missing"."""
    tags, seen, needs = [], set(), needs or {}
    for t in output.get("tags") or []:
        if not isinstance(t, dict) or t.get("tag") not in keys or t["tag"] in seen:
            continue
        if t.get("confidence") not in CONFIDENCES or t.get("evidence") not in ids:
            continue
        seen.add(t["tag"])
        row = {"tag": t["tag"], "confidence": t["confidence"], "evidence_message_id": ids[t["evidence"]],
               "days": [], "part_of_day": "", "detail": ""}
        need = needs.get(t["tag"], "none")
        if need == "times":
            given = t.get("days") if isinstance(t.get("days"), list) else []
            row["days"] = [d for d in DAYS if d in given]
            row["part_of_day"] = t.get("part_of_day") if t.get("part_of_day") in PARTS else ""
        elif need == "note":
            row["detail"] = clean_detail(t.get("detail"), names)
            if stats is not None and not row["detail"] and str(t.get("detail") or "").strip():
                stats["detail dropped"] = stats.get("detail dropped", 0) + 1
        if stats is not None and specifics_missing(row, need):
            stats["specifics missing"] = stats.get("specifics missing", 0) + 1
        tags.append(row)
    new = []
    for t in (output.get("new_tags") or [])[:1]:
        tag = clean_tag(t)
        if tag is None or t.get("confidence") not in CONFIDENCES or t.get("evidence") not in ids:
            continue
        found = {"tag": tag["key"], "confidence": t["confidence"], "evidence_message_id": ids[t["evidence"]],
                 "days": [], "part_of_day": "", "detail": ""}
        if tag["key"] in keys:                  # it is on the list after all
            if tag["key"] not in seen:
                tags.append(found)
        else:
            new.append({**tag, **found})
    return tags[:MAX_TAGS], new


def run(shop: Shop, dry_run=False, again=False, limit=None, client=None) -> int:
    """`tags --run`: tag every lead in the snapshot, and only leads. Prints counts only."""
    from core.state import leads_path
    try:
        _need_messages(shop, CALL_TAG)
        current = load_list(shop)
        if not dry_run:
            if current is None or not current["tags"]:
                raise Stop(f"There is no tag list yet. Run: python -m runtime tags --propose")
            if not current["approved"]:
                raise Stop(f"The tag list is not approved yet. Read shops/{shop.slug}/{FILE_NAME}, edit it, then run: "
                           f"python -m runtime tags --approve")
            if client is None and not apikey.status(shop)["set"]:
                raise Stop("No API key is set, so no lead was tagged. Save a key in the page's Settings "
                           "(python -m runtime serve), then run this again.")
        tag_list = current["tags"] if current else []
        keys, needs = {t["key"] for t in tag_list}, needs_of(tag_list)
        statuses = current["statuses"] if current else None
        monitor = json.loads(leads_path(shop).read_text())
        tz, con = ZoneInfo(shop.timezone), _snapshot(shop)
        now = int(datetime.strptime(monitor["as_of_utc"] + " +0000", "%Y-%m-%d %H:%M:%S %z").timestamp())
        counts = {k: 0 for k in ("leads", "already tagged", "no signal, no call", "calls", "tagged", "no signal, model",
                                 "new tag proposed", "customer wrote", "status set", "status kept as you cleared it")}
        refused, size, cleaning, checks = {}, 0, {}, {}
        try:
            staff = _forms_pattern(staff_names(con))
            with ledger.session(shop) as led:
                have = set(led.tags(origins=("real",)))
                for lead in monitor["leads"]:
                    cid = lead["customer_id"]
                    counts["leads"] += 1
                    if cid in have and not again:
                        counts["already tagged"] += 1
                        continue
                    token = "L-0000" if dry_run else led.token(cid)
                    job = lead_job(shop, con, lead, token, tag_list, now, tz, staff, stats=cleaning, statuses=statuses)
                    if "skip" in job:
                        counts["no signal, no call"] += 1
                        if not dry_run:
                            led.set_tags(cid, [], note=job["skip"])
                        continue
                    if limit is not None and counts["calls"] >= limit:
                        continue
                    counts["calls"] += 1
                    counts["customer wrote"] += bool(job["customer"])
                    if dry_run:
                        for k in outgoing.problems(job["request"], job["names"]):
                            refused[k] = refused.get(k, 0) + 1
                        size = max(size, len(json.dumps(job["request"])))
                        continue
                    try:
                        output, outcome = _call(shop, led, CALL_TAG, job["request"], job["names"], client, customer_id=cid)
                    except KeyboardInterrupt:
                        print("Stopped by you; what was tagged so far is kept.")
                        break
                    if output is None:
                        counts[outcome] = counts.get(outcome, 0) + 1
                        continue
                    tags, new = read_answer(output, job["ids"], keys, needs, job["names"], stats=checks)
                    led.set_tags(cid, tags, note="the model found none")
                    counts["tagged" if tags else "no signal, model"] += 1
                    mood = read_status(output, job["customer"], job["texts"])
                    if mood is not None:        # None: the customer wrote nothing, so the status stays unknown (no row)
                        kept = led.set_lead_status(cid, mood["status"], "real", mood["open_complaint"],
                                              evidence_message_id=job["ids"][mood["evidence"]], last_message_id=job["ids"][mood["last"]],
                                              since=job["times"][mood["evidence"]], complaint_source=mood["complaint_source"])
                        counts["status set" if kept else "status kept as you cleared it"] += 1
                    for t in new:
                        led.add_tag_proposal(cid, t["key"], t["label"], t["description"], t["confidence"], t["evidence_message_id"])
                        counts["new tag proposed"] += 1
        finally:
            con.close()
    except Stop as err:
        print(str(err))
        return 1
    if dry_run:
        print(f"Dry run, {shop.slug}: {counts['leads']} leads; {counts['already tagged']} already tagged, "
              f"{counts['no signal, no call']} would get \"no signal\" with no call, {counts['calls']} would be one call each. "
              f"Nothing was sent and nothing was written.")
        print(f"  refused by the outgoing check: {sum(refused.values())}"
              + (f" ({', '.join(f'{k} {v}' for k, v in sorted(refused.items()))})" if refused else "")
              + f"   largest request: {size} characters   tags on the list: {len(tag_list)}"
              + ("" if current and current["approved"] else " (not approved yet)")
              + f"   model: {model.model_for(CALL_TAG)}"
              + f"   API key set: {'yes' if apikey.status(shop)['set'] else 'no'}")
        print(f"  messages cleaned: {cleaning.get('cleaned', 0)}   messages empty after cleaning: {cleaning.get('empty', 0)}"
              f"   (messages a person wrote, of the leads not already tagged)")
        print(f"  calls for a lead whose customer wrote, so a status can be read: {counts['customer wrote']}; "
              f"the other leads stay \"unknown\"   tags that need specifics: {sum(n != 'none' for n in needs.values())}")
        return 0
    print(f"Tags, {shop.slug}: " + ", ".join(f"{k} {v}" for k, v in counts.items() if v or k in ("leads", "calls", "tagged"))
          + ". Leads only; local rows, nothing is written to MoeGo.")
    print(f"  specifics: a detail dropped by the checks {checks.get('detail dropped', 0)}, "
          f"tags kept with their specifics missing {checks.get('specifics missing', 0)}")
    print("Next: python -m runtime tags --review   (30 leads for you to check before the tags are relied on)")
    return 0


# ── the user's side: status, proposals, the review file ──
def summary(led: ledger.Ledger, tag_list) -> dict:
    """Counts for the command line and the page. No lead is named."""
    per_tag, tagged, none = {}, 0, 0
    needs, specifics = needs_of(tag_list), {}
    for rows in led.tags(origins=("real",)).values():
        real = [r for r in rows if r["tag"] != NO_SIGNAL]
        tagged += bool(real)
        none += not real
        for r in real:
            per_tag[r["tag"]] = per_tag.get(r["tag"], 0) + 1
            need = needs.get(r["tag"], "none")
            if need != "none":      # piece T2: how many leads carry the tag with, and without, its specifics
                missing = specifics_missing({**r, "days": r.get("days") or ""}, need)
                specifics.setdefault(r["tag"], {"with": 0, "missing": 0})["missing" if missing else "with"] += 1
    proposals = {}
    for p in led.tag_proposals():
        proposals.setdefault(p["key"], {"key": p["key"], "label": p["label"], "leads": 0})["leads"] += 1
    # Piece T2: leads per status, real rows only. A lead with no row is unknown; the caller knows how many leads there are.
    moods, complaints, cleared = {k: 0 for k in STATUSES}, 0, 0
    for rows in led.statuses(origins=("real",)).values():
        for r in rows:
            if r["cleared_at"]:
                cleared += 1
                continue
            moods[r["status"]] += 1
            complaints += bool(r["open_complaint"])
    return {"list_size": len(tag_list), "leads_tagged": tagged, "leads_no_signal": none, "per_tag": per_tag,
            "proposals": sorted(proposals.values(), key=lambda p: -p["leads"]),
            "specifics": specifics, "statuses": moods, "open_complaints": complaints, "statuses_cleared": cleared,
            "tags_without_action": sum(not t.get("action") for t in tag_list),
            "tags_with_rule": sum(bool(t.get("rule")) for t in tag_list),
            # Piece T3: "do not contact" tags from real history, waiting for the user's answer and answered.
            "stops_waiting": sum(bool(c["stop_pending"]) for c in handling.cares(led, {"tags": tag_list}).values()),
            "stops_answered": len({(r["customer_id"]) for r in led.stop_reviews()})}


def status(shop: Shop) -> int:
    from core import leads
    current = load_list(shop)
    led = ledger.open_ledger(shop, leads.snapshot_as_of(shop))
    try:
        s = summary(led, current["tags"] if current else [])
    finally:
        led.close()
    if current is None:
        print(f"Tags, {shop.slug}: no tag list yet. Run: python -m runtime tags --propose")
    else:
        print(f"Tags, {shop.slug}: {len(current['tags'])} tags on the list, {'approved' if current['approved'] else 'NOT approved yet'} "
              f"(shops/{shop.slug}/{FILE_NAME}).")
    print(f"  leads with a tag: {s['leads_tagged']}   leads with no signal: {s['leads_no_signal']}")
    for t in (current["tags"] if current else []):
        sp = s["specifics"].get(t["key"])
        print(f"  {t['key']:<32} {s['per_tag'].get(t['key'], 0):>4} leads   {t['label']}"
              + (f"   needs {t['needs']}: {sp['with'] if sp else 0} with specifics, {sp['missing'] if sp else 0} without" if t["needs"] != "none" else "")
              + (f"   rule {t['rule']}" if t["rule"] else "") + ("" if t["action"] else "   no action (description only)"))
    if current is not None:
        print(f"  tags with no action: {s['tags_without_action']} of {len(current['tags'])} (shown, not used)"
              f"   tags with a code rule: {s['tags_with_rule']}")
        by_rule = {}
        for t in current["tags"]:
            if t["rule"]:
                by_rule[t["rule"]] = by_rule.get(t["rule"], 0) + s["per_tag"].get(t["key"], 0)
        print("  leads per rule (real tags): " + (", ".join(f"{k} {v}" for k, v in sorted(by_rule.items())) or "none")
              + f"   \"do not contact\" tags waiting for your answer: {s.get('stops_waiting', 0)}, answered: {s.get('stops_answered', 0)}")
    known = sum(s["statuses"].values())
    total = None
    try:
        from core.state import leads_path
        total = len(json.loads(leads_path(shop).read_text())["leads"])
    except (OSError, ValueError, KeyError):
        pass
    print("  status, one per lead (from real messages): " + ", ".join(f"{k} {v}" for k, v in s["statuses"].items())
          + (f", unknown {total - known - s['statuses_cleared']}" if total is not None else "")
          + (f", cleared by you {s['statuses_cleared']}" if s["statuses_cleared"] else "")
          + f"   open complaint: {s['open_complaints']}")
    for p in s["proposals"]:
        print(f"  new tag proposed by the tagger: {p['key']} ({p['label']}), for {p['leads']} leads. "
              f"--accept {p['key']} or --decline {p['key']}")
    return 0


def decide(shop: Shop, key, accept: bool) -> int:
    with ledger.session(shop) as led:
        waiting = [p for p in led.tag_proposals() if p["key"] == key]
        if not waiting:
            print(f"No waiting proposal with the key {key!r}. Run `python -m runtime tags` to list them.")
            return 1
        current = load_list(shop) or {"tags": [], "approved": False, "proposed_on": "", "threads_read": None, "statuses": None}
        if accept and key not in {t["key"] for t in current["tags"]}:
            p = waiting[0]
            tags = current["tags"] + [{"key": key, "label": p["label"], "description": p["description"]}]
            save_list(shop, tags, current["approved"], current["proposed_on"], current["threads_read"], current["statuses"])
        n = led.decide_tag_proposal(key, accept)
    print(f"{'Accepted' if accept else 'Declined'}: {key}, proposed for {n} leads."
          + (f" It is now on the list and on those leads." if accept else " Nothing was tagged with it."))
    return 0


def labels(shop: Shop) -> dict:
    current = load_list(shop)
    out = {t["key"]: t["label"] for t in (current["tags"] if current else [])}
    out[NO_SIGNAL] = "No signal"
    return out


def status_labels(shop: Shop) -> dict:
    current = load_list(shop)
    return {s["key"]: s["label"] for s in (current["statuses"] if current else clean_statuses(None))}


def needs_for(shop: Shop) -> dict:
    current = load_list(shop)
    return needs_of(current["tags"] if current else [])


def signal_times(shop: Shop):
    """For the history table (`core.leads.signals`, change plan 9.2): per lead, when the message behind
    each real tag and behind the real status was written. Keys and times only; None when no lead carries
    a tag from the model yet. Reads the ledger and the snapshot, writes nothing."""
    from core import leads
    current = load_list(shop)
    if current is None or not ledger.ledger_path(shop).exists():
        return None
    led = ledger.open_ledger(shop, leads.snapshot_as_of(shop))
    try:
        rows, moods = led.tags(origins=("real",)), led.statuses(origins=("real",))
    finally:
        led.close()
    out = {}
    con = _snapshot(shop)
    try:
        for cid, mine in rows.items():
            for r in mine:
                if r["tag"] == NO_SIGNAL or r["evidence_message_id"] is None:
                    continue
                m = con.execute("SELECT create_time FROM messages WHERE rowid = ?", (r["evidence_message_id"],)).fetchone()
                if m is not None:
                    out.setdefault(cid, {"tags": {}})["tags"][r["tag"]] = int(m[0] or 0)
    finally:
        con.close()
    if not out:
        return None
    for cid, mine in moods.items():
        out.setdefault(cid, {"tags": {}})["status"] = (mine[0]["status"], mine[0]["since"])
    return {"labels": {t["key"]: t["label"] for t in current["tags"]}, "statuses": list(STATUSES), "leads": out}


def clear_status(shop: Shop, customer_id) -> dict:
    """The user clears a lead's status and complaint flag in the page. A local row only."""
    with ledger.session(shop) as led:
        cleared = led.clear_lead_status(customer_id)
    return {"ok": True, "cleared": cleared}


def shown(con: sqlite3.Connection, customer_id, text) -> str:
    """A real message as the page may show it: phones and emails masked, and the lead's last name too
    (the page shows a first name and never a last name)."""
    from core.state import mask
    row = con.execute("SELECT last_name FROM customers WHERE customer_id = ?", (customer_id,)).fetchone()
    last = (row[0] or "").strip() if row else ""
    pairs = [("[name]", last)] if last.lower() not in tools.NOT_NAMES else []
    return mask(memory.scrub(text or "", pairs))


def _evidence(con: sqlite3.Connection, customer_id, message_id, tz):
    """The snapshot message behind a tag or a status, as the page may show it; None when there is none."""
    if message_id is None:
        return None
    m = con.execute("SELECT message_text, create_time, type FROM messages WHERE rowid = ?", (message_id,)).fetchone()
    if m is None:
        return None
    return {"text": shown(con, customer_id, textclean.clean_message(m[0])), "from": "customer" if m[2] == 2 else "shop",
            "at_local": datetime.fromtimestamp(int(m[1] or 0), tz).strftime("%Y-%m-%d %H:%M")}


def page_tags(con: sqlite3.Connection, rows, tag_labels, tz, tag_needs=None) -> list:
    """A lead's tag rows as the page shows them: label, confidence, origin, the specifics (piece T2) and
    the message behind each, masked (plan 1.9: the evidence is shown in the page only)."""
    from core.state import mask
    out, tag_needs = [], tag_needs or {}
    for r in rows:
        need = tag_needs.get(r["tag"], "none")
        spec = {"days": [d for d in (r.get("days") or "").split(",") if d in DAYS],
                "part_of_day": r.get("part_of_day") or "", "detail": mask(r.get("detail") or "")}
        out.append({"key": r["tag"], "label": tag_labels.get(r["tag"]) or r["tag"].replace("_", " ").capitalize(),
                    "confidence": r["confidence"], "origin": r["origin"], "note": r["note"],
                    "evidence": _evidence(con, r["customer_id"], r["evidence_message_id"], tz),
                    **spec, "needs": need, "specifics": mask(specifics_text(spec)), "specifics_missing": specifics_missing(spec, need)})
    return out


def page_status(con: sqlite3.Connection, rows, labels, tz, chat=()):
    """A lead's status as the page shows it, or None = unknown. The status in force: the conversation's
    row when there is one, else the real one. `chat`: the lead's conversation log, for the message behind a
    conversation's status. Every text is masked."""
    from core.state import mask
    r = ledger.status_in_force(rows)
    if r is None:
        return None
    evidence = _evidence(con, r["customer_id"], r["evidence_message_id"], tz)
    if evidence is None and r["note"].startswith("conversation message "):
        row = next((c for c in chat if str(c["id"]) == r["note"].rsplit(" ", 1)[-1]), None)
        if row is not None:
            evidence = {"text": mask(row["text"]), "from": "customer",
                        "at_local": datetime.fromtimestamp(int(row["at"]), tz).strftime("%Y-%m-%d %H:%M")}
    day = lambda t: datetime.fromtimestamp(int(t), tz).strftime("%Y-%m-%d")
    return {"key": r["status"], "label": labels.get(r["status"]) or r["status"].capitalize(), "origin": r["origin"],
            "open_complaint": bool(r["open_complaint"]), "complaint_source": r["complaint_source"],
            "since_local": day(r["since"]), "set_local": day(r["set_at"]),
            "cleared": bool(r["cleared_at"]), "cleared_local": day(r["cleared_at"]) if r["cleared_at"] else "", "evidence": evidence}


def review(shop: Shop, count=REVIEW_LEADS, seed=SEED) -> int:
    """`tags --review`: data/<shop>/tags-review.html, 30 tagged leads with their tags, the message behind
    each tag and the messages a person wrote, for the user to check. Real data: the file stays under data/."""
    from core import leads
    from core.state import leads_path, mask
    monitor = json.loads(leads_path(shop).read_text())
    by_id = {x["customer_id"]: x for x in monitor["leads"]}
    tz, tag_labels = ZoneInfo(shop.timezone), labels(shop)
    tag_needs, mood_labels = needs_for(shop), status_labels(shop)
    led = ledger.open_ledger(shop, leads.snapshot_as_of(shop))
    try:
        all_tags = {cid: rows for cid, rows in led.tags(origins=("real",)).items() if cid in by_id}
        moods = led.statuses(origins=("real",))
        tokens = {cid: led.con.execute("SELECT token FROM lead_tokens WHERE customer_id = ?", (cid,)).fetchone() for cid in all_tags}
    finally:
        led.close()
    rng = random.Random(seed)
    with_tags = sorted(c for c, rows in all_tags.items() if any(r["tag"] != NO_SIGNAL for r in rows))
    by_model = sorted(c for c, rows in all_tags.items() if c not in with_tags and rows[0]["note"] == "the model found none")
    rng.shuffle(with_tags)
    rng.shuffle(by_model)
    quiet = by_model[:max(count // 5, count - len(with_tags))]
    picked = with_tags[:count - len(quiet)] + quiet
    if not picked:
        print("No lead has been tagged by the model yet, so there is nothing to review. Run: python -m runtime tags --run")
        return 1
    e = lambda t: html.escape(mask(str(t or "")))
    con = _snapshot(shop)
    try:
        cards = []
        for n, cid in enumerate(picked, 1):
            lead = by_id[cid]
            first = (con.execute("SELECT first_name FROM customers WHERE customer_id = ?", (cid,)).fetchone() or [""])[0] or ""
            tag_html = []
            for t in page_tags(con, all_tags[cid], tag_labels, tz, tag_needs):
                ev = t["evidence"]
                spec = (f": <i>{e(t['specifics'])}</i>" if t["specifics"] else
                        " <i>(specifics missing 缺具体内容)</i>" if t["specifics_missing"] else "")
                tag_html.append(f"<li><b>{e(t['label'])}</b>{spec}" + (f" · {e(t['confidence'])}" if t["confidence"] else "")
                                + (f"<blockquote>{e(ev['from'])}, {html.escape(ev['at_local'])}: {html.escape(ev['text'])}</blockquote>" if ev else "") + "</li>")
            mood = page_status(con, moods.get(cid), mood_labels, tz)
            if mood is None:
                mood_html = "<p class=\"mood\"><b>Status 状态: unknown</b> (the customer wrote nothing 客户没写过消息)</p>"
            else:
                ev = mood["evidence"]
                mood_html = (f"<p class=\"mood\"><b>{e(mood['label'])}</b> · since {e(mood['since_local'])}"
                             + (" · <b>open complaint 有未解决的投诉</b>" if mood["open_complaint"] else " · no open complaint 无投诉")
                             + (" · cleared by you 你已清除" if mood["cleared"] else "") + "</p>"
                             + (f"<blockquote>{e(ev['from'])}, {html.escape(ev['at_local'])}: {html.escape(ev['text'])}</blockquote>" if ev else ""))
            msgs = written(thread(con, cid, since=int(lead["created_at"]) - 300))[-LEAD_MESSAGES:]
            rows = "".join(f"<p class=\"{m['kind']}\"><small>{'customer' if m['kind'] == 'inbound' else 'shop staff'} · "
                           f"{datetime.fromtimestamp(m['at'], tz):%Y-%m-%d %H:%M}</small><br>{html.escape(shown(con, cid, m['text']))}</p>" for m in msgs)
            token = tokens[cid][0] if tokens.get(cid) else ""
            cards.append(
                f"<section><h2>{n}. {e(first.split(' ')[0])} <small>{e(token)} · {e(lead['state'].replace('_', ' '))}</small></h2>"
                f"<ul>{''.join(tag_html)}</ul>{mood_html}"
                f"<div class=\"verdict\">" + "".join(
                    f"<label><input type=\"radio\" name=\"v{n}\" value=\"{v}\"> {words}</label>"
                    for v, words in (("right", "Tags and status are right 标签和状态都对"), ("wrong", "A tag, its specifics or the status is wrong 标签、具体内容或状态有错"),
                                     ("missing", "A tag is missing 漏了标签")))
                + f"</div><details><summary>Messages a person wrote ({len(msgs)}) 人写的消息</summary>{rows}</details></section>")
    finally:
        con.close()
    page = f"""<!doctype html><meta charset="utf-8"><title>Tag review</title>
<style>body{{font:14px/1.5 -apple-system,sans-serif;max-width:760px;margin:24px auto;padding:0 16px;color:#222}}
section{{border:1px solid #ddd;border-radius:10px;padding:8px 16px;margin:14px 0}}h2{{font-size:16px}}small{{color:#777;font-weight:400}}
blockquote{{margin:4px 0 8px;padding:6px 10px;background:#f4f4f4;border-radius:6px}}.verdict label{{margin-right:16px}}
p.inbound{{background:#eef5ff;padding:6px 10px;border-radius:6px}}p.staff_text{{padding:6px 10px}}#tally{{position:sticky;top:0;background:#fff;padding:8px 0;border-bottom:1px solid #ddd}}</style>
<h1>Tag review: {len(picked)} leads 标签抽查</h1>
<p>Local file with real customer messages. Do not share or copy it. 本地文件，含真实客户消息，请勿外传。</p>
<p>For each lead: read the tags, the specifics in italics after a tag, the status under the tags and the message behind
each; open the messages if you need them, and pick one answer.
The tally on top counts your answers; nothing is saved or sent anywhere.<br>
每个 lead：看标签、标签后面斜体的具体内容、标签下方的状态，以及各自依据的那条消息，需要时展开全部消息，然后选一个答案。顶部会统计你的选择；不会保存，也不会发到任何地方。</p>
<div id="tally"></div>
{''.join(cards)}
<script>
const tally = () => {{ const c = {{right: 0, wrong: 0, missing: 0}}; document.querySelectorAll('input:checked').forEach(i => c[i.value]++);
  document.getElementById('tally').textContent = `Reviewed ${{c.right + c.wrong + c.missing}} of {len(picked)} · right ${{c.right}} · wrong ${{c.wrong}} · missing ${{c.missing}}`; }};
document.addEventListener('change', tally); tally();
</script>"""
    out = shop.snapshot_path.parent / REVIEW_NAME
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(page)
    print(f"Review file written: data/{shop.slug}/{REVIEW_NAME} ({len(picked)} leads: {len(picked) - len(quiet)} with tags, "
          f"{len(quiet)} where the model found none). Open it in a browser. It holds real messages: local only.")
    return 0
