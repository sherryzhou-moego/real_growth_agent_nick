"""The ledger: data/<shop>/state.sqlite. Everything the agent writes locally; never the snapshot file.

Tables (piece 3a; later pieces add the conversation log, bookings, tags and proposals here):

  timed_messages   the approval queue. One row per timed message: step, channel, text (with
                   placeholders, no names), status (draft, approved, delivered, rejected), origin
  message_actions  what the user did with a timed message (piece 3b): approve, edit, reject, comment.
                   Who, when, the note, the text before and after. One row per action
  lead_events      what happened to a lead outside the snapshot: opt_out, hand_off, declined, booking.
                   The opt_out rows are the local suppression list
  guardrail_hits   every time a guardrail blocked a lead or a message, by run
  runs             one row per run of a command that wrote here
  bookings         local bookings (piece 4): staff, day, start and end, service, origin. Simulated or
                   typed only, never real: the shop's real appointments are read from the snapshot.
                   Two live bookings of one staff member never overlap
  lead_tokens      the token a lead goes by in a model request (piece 5), e.g. L-0007
  model_calls      the log of what went to the model (piece 5): the request exactly as sent, the answer,
                   how it ended. A request the outgoing check refused is logged without its content
  lead_tags        a lead's tags (piece 6): tag key, confidence, the id of the message behind it (the text
                   stays in the snapshot), origin. Tags from real history are `real`; a conversation's
                   tags carry its origin and never replace the real ones
  tag_proposals    a new tag the tagger proposed for a lead; it applies only after the user accepts it
  lead_status      one status per customer and origin (piece T2): satisfied, neutral, confused, unhappy or
                   angry, the open-complaint flag, the message behind it and its date. No row = unknown.
                   At most one real row (from real messages) and one conversation row (simulated or typed)
  lead_status_history  every status row that was replaced, with when
  lead_clock      a lead's own clock, once code has advanced it (plan 1.4); absent = the as-of time
  conversation_messages  the conversation log (piece 7a): every delivered timed message, reply, customer
                   message and system line of a simulated or typed conversation, in time order
  conversations    one row per lead with a conversation: open or ended, how it ended, what it settled
                   (weight, service), and the simulated customer's persona
  rule_changes     an accepted proposal that changed one value of a shop file: old and new value, when, which
                   proposal, and when it was undone (core/changes.py)
  proposals        a change the user asked the Ask panel for (piece 8): proposed, accepted or declined.
                   A row changes nothing by itself and nothing reads it but the Ask panel
  meta             schema version and the snapshot this ledger belongs to

Rules kept here:
- Every row carries `origin`: real, simulated or typed (plan 1.6); the database refuses anything else.
  The agent's own messages are `simulated`. Real facts come from the snapshot (core/leads.py); the
  only `real` rows written here are tags read from a lead's real message history (piece 6).
- No names, phones or emails: leads are customer ids and message text keeps its placeholders.
- A ledger belongs to one snapshot. When a new pull changes the as-of time, the old file is moved
  to state-<as-of>.sqlite and a clean one is started (plan 1.6).
- Nothing here sends anything. `delivered` means "handed to the customer simulator" (piece 7a): a row
  in the conversation log, read by the simulator call or by the user typing as the customer.

After any change, state.json must be rewritten so the page sees it. Use `session(shop)`:

    with ledger.session(shop) as led:
        led.set_status(message_id, "approved")
    # on leaving the block, if anything was written, core.state.write_state(shop) has run
"""
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from core.shop import Shop

ORIGINS = ("real", "simulated", "typed")
STATUSES = ("draft", "approved", "delivered", "rejected")
EVENT_KINDS = ("opt_out", "hand_off", "declined", "booking")
ACTIONS = ("approve", "edit", "reject", "comment")      # what the user can do with a waiting draft (plan 1.3, step 4)
ACTOR_USER = "user"
USER_REJECT = "user: "                 # prefix of timed_messages.reason when the user rejected a draft
REWRITTEN = "rewritten: "              # prefix when a rewrite replaced it (piece 5 writes the new draft)
BOOKING_ORIGINS = ("simulated", "typed")  # a local booking is never real
BOOKING_STATUSES = ("booked", "cancelled")
SCHEMA_VERSION = "12"
# Piece T3 (docs/tag-change-plan.md, changes B and G).
HELD_STATUSES = ("held", "approved", "rejected", "withdrawn")     # a reply that waits for the user, and how it ended
STOP_DECISIONS = ("confirmed", "not_a_stop")                      # the user's answer to a "do not contact" tag
CONFIRMED = "confirmed"                # the "origin" of a suppression the user confirmed by hand (`suppression`)
# Columns added to timed_messages after version 1; added to an older file on open (`_migrate`).
# sim = 1: queued by a simulation run on a lead's own clock (piece 7a), so `reset_simulated` may remove it.
_ADDED_COLUMNS = {"original_text": "TEXT", "rewrite_requested": "INTEGER NOT NULL DEFAULT 0", "rewrite_of": "INTEGER",
                  "agent_note": "TEXT", "sim": "INTEGER NOT NULL DEFAULT 0",
                  "planned_send_at": "INTEGER"}       # send_at before a simulation run delivered it; reset puts it back
ACTOR_SIMULATE = "simulate"            # `simulate --auto-approve` approved it, not the user
SENDERS = ("agent", "customer", "system")
# What a conversation row is: a delivered timed message, a reply, a customer's message, or a system line
# ("opt-out recorded", "handed off", "call not answered").
MESSAGE_KINDS = ("timed", "reply", "message", "system")
CONVERSATION_STATUSES = ("open", "ended")
# How a model call ended (piece 5). Only `written` and `ask_owner` changed a draft.
CALL_OUTCOMES = ("written", "ask_owner", "invalid", "refused", "failed", "model_refusal")


TAG_CONFIDENCES = ("high", "medium", "low", "")      # '' = the "no signal" row, which claims nothing
PROPOSAL_STATUSES = ("proposed", "accepted", "declined")
PROPOSAL_KINDS = ("rule", "memory")      # piece 8: what the Ask panel may propose (plan 1.5: propose_rule, propose_memory)
# Piece T2 (docs/tag-change-plan.md, changes A and B).
_TAG_SPECIFICS = {"days": "TEXT NOT NULL DEFAULT ''",            # "sat,sun": a tag that needs times; '' = any day
                  "part_of_day": "TEXT NOT NULL DEFAULT ''",     # morning, afternoon, evening, any or ''
                  "detail": "TEXT NOT NULL DEFAULT ''"}          # one short phrase in the model's words, checked by core/tags.py
LEAD_STATUSES = ("satisfied", "neutral", "confused", "unhappy", "angry")    # no row = unknown: the customer wrote nothing
_STATUS_COLUMNS = ("customer_id", "origin", "status", "open_complaint", "complaint_source", "evidence_message_id", "note",
                   "last_message_id", "since", "set_at", "cleared_at")


def status_in_force(rows):
    """The status row that counts for a customer: the conversation's (simulated or typed) when there is
    one, else the real one. None = unknown. A row the user cleared is returned too: check `cleared_at`."""
    rows = list(rows or ())
    talk = [r for r in rows if r["origin"] != "real"]
    return (talk or rows or [None])[-1]


class Refused(Exception):
    """An action on a timed message or a booking that the ledger does not allow. `why` is a short code."""
    def __init__(self, why, message):
        super().__init__(message)
        self.why = why

_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, kind TEXT NOT NULL, at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS timed_messages (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    step TEXT NOT NULL,
    channel TEXT NOT NULL,
    text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN {STATUSES}),
    origin TEXT NOT NULL CHECK (origin IN {ORIGINS}),
    consent_tier TEXT,
    due_at INTEGER,
    send_at INTEGER NOT NULL,
    outcome TEXT,
    reason TEXT,
    written_by TEXT NOT NULL DEFAULT 'template',
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    original_text TEXT,                             -- the text before the user's first edit; NULL = never edited
    rewrite_requested INTEGER NOT NULL DEFAULT 0,   -- 1 = the user commented and asked for a rewrite; still a draft
    rewrite_of INTEGER,                             -- the draft this one rewrites
    agent_note TEXT                                 -- the model's one-line reason, or why it asks the owner (piece 5)
);
CREATE TABLE IF NOT EXISTS lead_tokens (            -- the name a lead goes by in a model request (plan section 2)
    customer_id INTEGER PRIMARY KEY,
    token TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS model_calls (            -- the log of what went to the model (piece 5)
    id INTEGER PRIMARY KEY,
    at INTEGER NOT NULL,
    call TEXT NOT NULL,                             -- which call of plan section 2, e.g. write_timed_message
    customer_id INTEGER,
    message_id INTEGER,
    sent INTEGER NOT NULL,                          -- 1 = the request left this machine
    outcome TEXT NOT NULL CHECK (outcome IN {CALL_OUTCOMES}),
    reason TEXT NOT NULL DEFAULT '',
    model TEXT,
    request TEXT,                                   -- the request exactly as sent, JSON; NULL when it was not sent
    response TEXT,
    stop_reason TEXT,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    cache_read_tokens INTEGER NOT NULL DEFAULT 0,
    cache_write_tokens INTEGER NOT NULL DEFAULT 0   -- tokens written to the prompt cache; billed above the input price
);
CREATE TABLE IF NOT EXISTS message_actions (
    id INTEGER PRIMARY KEY,
    message_id INTEGER NOT NULL,
    customer_id INTEGER NOT NULL,
    action TEXT NOT NULL CHECK (action IN {ACTIONS}),
    actor TEXT NOT NULL,
    origin TEXT NOT NULL CHECK (origin IN {ORIGINS}),
    at INTEGER NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    text_before TEXT,
    text_after TEXT,
    status_before TEXT NOT NULL,
    status_after TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS message_actions_message ON message_actions (message_id);
CREATE INDEX IF NOT EXISTS timed_messages_lead ON timed_messages (customer_id);
CREATE TABLE IF NOT EXISTS lead_events (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN {EVENT_KINDS}),
    origin TEXT NOT NULL CHECK (origin IN {ORIGINS}),
    at INTEGER NOT NULL,
    reason TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS lead_events_lead ON lead_events (customer_id);
CREATE TABLE IF NOT EXISTS guardrail_hits (
    id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL,
    customer_id INTEGER NOT NULL,
    step TEXT,
    guardrail TEXT NOT NULL,
    reason TEXT NOT NULL,
    origin TEXT NOT NULL CHECK (origin IN {ORIGINS}),
    at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER,                            -- the lead; NULL = a test booking for nobody
    staff_id INTEGER NOT NULL,
    service_key TEXT NOT NULL,                      -- a key of the shop's services.yaml
    day TEXT NOT NULL,                              -- shop date, YYYY-MM-DD
    start_min INTEGER NOT NULL,                     -- minutes from midnight, shop time
    end_min INTEGER NOT NULL CHECK (end_min > start_min),
    start_at INTEGER NOT NULL,                      -- the same start as epoch seconds
    status TEXT NOT NULL DEFAULT 'booked' CHECK (status IN {BOOKING_STATUSES}),
    origin TEXT NOT NULL CHECK (origin IN {BOOKING_ORIGINS}),
    source TEXT NOT NULL DEFAULT '',                -- where it came from: a conversation, a test from the page, ...
    slot_verified INTEGER NOT NULL DEFAULT 0,       -- 1 = the slot backtest passed when it was booked
    event_id INTEGER,                               -- the lead_events row (kind booking) written with it
    created_at INTEGER NOT NULL,
    cancelled_at INTEGER
);
CREATE INDEX IF NOT EXISTS bookings_staff_day ON bookings (staff_id, day);
CREATE TABLE IF NOT EXISTS lead_tags (              -- piece 6. One row per tag of a lead; "no_signal" is a row too
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    tag TEXT NOT NULL,                              -- a key of the shop's tags.yaml, or no_signal
    confidence TEXT NOT NULL DEFAULT '' CHECK (confidence IN {TAG_CONFIDENCES}),
    evidence_message_id INTEGER,                    -- the snapshot message behind it; the text is never copied here
    origin TEXT NOT NULL CHECK (origin IN {ORIGINS}),
    note TEXT NOT NULL DEFAULT '',                  -- for no_signal: why (no thread, automatic messages only, the model found none)
    created_at INTEGER NOT NULL,
    days TEXT NOT NULL DEFAULT '',                  -- piece T2: the tag's specifics (see _TAG_SPECIFICS)
    part_of_day TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS lead_tags_lead ON lead_tags (customer_id);
CREATE TABLE IF NOT EXISTS lead_status (            -- piece T2. One row per customer and origin; no row = unknown
    customer_id INTEGER NOT NULL,
    origin TEXT NOT NULL CHECK (origin IN {ORIGINS}),
    status TEXT NOT NULL CHECK (status IN {LEAD_STATUSES}),
    open_complaint INTEGER NOT NULL DEFAULT 0 CHECK (open_complaint IN (0, 1)),
    complaint_source TEXT NOT NULL DEFAULT '',      -- model, words (the scan in code), or both
    evidence_message_id INTEGER,                    -- real: the snapshot message behind the status; the text is never copied here
    note TEXT NOT NULL DEFAULT '',                  -- a conversation's status: "conversation message <id>"
    last_message_id INTEGER,                        -- the newest customer message that was read for it
    since INTEGER NOT NULL,                         -- when the message behind it was written
    set_at INTEGER NOT NULL,
    cleared_at INTEGER,                             -- the user cleared it; the next customer message sets it again
    PRIMARY KEY (customer_id, origin)
);
CREATE TABLE IF NOT EXISTS lead_status_history (    -- a status row that was replaced
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    origin TEXT NOT NULL CHECK (origin IN {ORIGINS}),
    status TEXT NOT NULL,
    open_complaint INTEGER NOT NULL DEFAULT 0,
    complaint_source TEXT NOT NULL DEFAULT '',
    evidence_message_id INTEGER,
    note TEXT NOT NULL DEFAULT '',
    last_message_id INTEGER,
    since INTEGER NOT NULL,
    set_at INTEGER NOT NULL,
    cleared_at INTEGER,
    replaced_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS lead_status_history_lead ON lead_status_history (customer_id);
CREATE TABLE IF NOT EXISTS tag_proposals (          -- a tag that is not on the list yet; applies only after the user accepts
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    key TEXT NOT NULL,
    label TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    confidence TEXT NOT NULL DEFAULT '' CHECK (confidence IN {TAG_CONFIDENCES}),
    evidence_message_id INTEGER,
    origin TEXT NOT NULL CHECK (origin IN {ORIGINS}),
    status TEXT NOT NULL DEFAULT 'proposed' CHECK (status IN {PROPOSAL_STATUSES}),
    created_at INTEGER NOT NULL,
    decided_at INTEGER
);
CREATE TABLE IF NOT EXISTS lead_clock (customer_id INTEGER PRIMARY KEY, now INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS conversation_messages (  -- piece 7a: the conversation log, every message in time order
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    at INTEGER NOT NULL,                            -- on the lead's own clock
    sender TEXT NOT NULL CHECK (sender IN {SENDERS}),
    kind TEXT NOT NULL CHECK (kind IN {MESSAGE_KINDS}),
    channel TEXT NOT NULL DEFAULT 'text',
    text TEXT NOT NULL,                             -- keeps its placeholders: no names
    origin TEXT NOT NULL CHECK (origin IN {BOOKING_ORIGINS}),   -- simulated or typed, never real
    timed_message_id INTEGER,                       -- kind timed: the approved timed message that was delivered
    action TEXT NOT NULL DEFAULT '',                -- what the agent did with this row: book_slot, hand_off, ...
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS conversation_messages_lead ON conversation_messages (customer_id);
CREATE TABLE IF NOT EXISTS conversations (          -- piece 7a: one row per lead that has a conversation
    customer_id INTEGER PRIMARY KEY,
    origin TEXT NOT NULL CHECK (origin IN {BOOKING_ORIGINS}),
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN {CONVERSATION_STATUSES}),
    outcome TEXT NOT NULL DEFAULT '',               -- how it ended: booked, handed_off, opted_out, declined, ...
    persona TEXT NOT NULL DEFAULT '',               -- the simulated customer, JSON. Only the simulator call reads it
    weight_lbs INTEGER,                             -- what the conversation settled (plan 1.5 `wanted_service`)
    family TEXT NOT NULL DEFAULT '',
    service_key TEXT NOT NULL DEFAULT '',
    silences INTEGER NOT NULL DEFAULT 0,            -- contacts the simulated customer left unanswered
    paused INTEGER NOT NULL DEFAULT 0,              -- piece 7b: 1 while the user types as this customer; the simulator waits
    updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS held_replies (           -- piece T3: a reply that waits for the user (an unhappy customer,
    id INTEGER PRIMARY KEY,                         -- or a "do not contact" tag the user has not answered yet)
    customer_id INTEGER NOT NULL,
    origin TEXT NOT NULL CHECK (origin IN {BOOKING_ORIGINS}),   -- the conversation's: simulated or typed, never real
    channel TEXT NOT NULL DEFAULT 'text',
    text TEXT NOT NULL,                             -- keeps its placeholders: no names
    original_text TEXT,                             -- the agent's wording, when the user edited it
    action TEXT NOT NULL DEFAULT 'reply',           -- what the agent wanted to do: reply, send_link, mark_declined, book_slot
    payload TEXT NOT NULL DEFAULT '',               -- JSON: the slot and the service of a book_slot, the reason of a mark_declined
    why TEXT NOT NULL,                              -- status_unhappy or stop_unconfirmed
    status TEXT NOT NULL DEFAULT 'held' CHECK (status IN {HELD_STATUSES}),
    actor TEXT NOT NULL DEFAULT '',                 -- who decided: user, or simulate (`simulate --auto-approve`)
    note TEXT NOT NULL DEFAULT '',
    at INTEGER NOT NULL,                            -- on the lead's own clock
    created_at INTEGER NOT NULL,
    decided_at INTEGER
);
CREATE INDEX IF NOT EXISTS held_replies_lead ON held_replies (customer_id);
CREATE TABLE IF NOT EXISTS stop_reviews (           -- piece T3: the user's answer to a tag with the rule confirm_stop.
    id INTEGER PRIMARY KEY,                         -- A tag alone never suppresses a lead: only a `confirmed` row here does
    customer_id INTEGER NOT NULL,
    tag TEXT NOT NULL,
    origin TEXT NOT NULL CHECK (origin IN {ORIGINS}),           -- the tag row's origin; a simulated or typed one goes at reset
    evidence TEXT NOT NULL DEFAULT '',              -- which tag row was answered: the snapshot message id, or "conversation message <id>"
    decision TEXT NOT NULL CHECK (decision IN {STOP_DECISIONS}),
    actor TEXT NOT NULL,
    decided_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS stop_reviews_lead ON stop_reviews (customer_id);
CREATE TABLE IF NOT EXISTS proposals (              -- piece 8: a change the Ask panel was asked for. It changes nothing by
    id INTEGER PRIMARY KEY,                         -- itself: the user accepts or declines it, and accepting only records that
    kind TEXT NOT NULL CHECK (kind IN {PROPOSAL_KINDS}),        -- rule: a rule, playbook or wording change; memory: a note to remember
    change TEXT NOT NULL,                           -- the change in plain words; scrubbed, no names
    reason TEXT NOT NULL DEFAULT '',
    question TEXT NOT NULL DEFAULT '',              -- what the user asked, scrubbed (leads as tokens)
    status TEXT NOT NULL DEFAULT 'proposed' CHECK (status IN {PROPOSAL_STATUSES}),
    created_at INTEGER NOT NULL,
    decided_at INTEGER,
    setting TEXT NOT NULL DEFAULT '',               -- a key of core/settings.py SETTINGS, or '' for a record that applies nothing
    target TEXT NOT NULL DEFAULT '',                -- the step, priority rule or tag the setting is about
    value TEXT NOT NULL DEFAULT ''                  -- the new value as JSON, checked by core/settings.py when it was stored
);
CREATE TABLE IF NOT EXISTS rule_changes (           -- a proposal the user accepted that changed a shop file (core/changes.py)
    id INTEGER PRIMARY KEY,
    proposal_id INTEGER NOT NULL,
    setting TEXT NOT NULL,
    target TEXT NOT NULL DEFAULT '',
    file TEXT NOT NULL,                             -- the shop file, relative to the shop's folder
    old_value TEXT NOT NULL,                        -- JSON
    new_value TEXT NOT NULL,                        -- JSON
    old_text TEXT NOT NULL,                         -- the text of that one value in the file before, put back by an undo
    new_text TEXT NOT NULL,
    summary TEXT NOT NULL,                          -- "Lead window: 90 days → 45 days"
    actor TEXT NOT NULL,
    applied_at INTEGER NOT NULL,
    undone_at INTEGER
);
"""


def ledger_path(shop: Shop) -> Path:
    return shop.snapshot_path.parent / "state.sqlite"


class Ledger:
    def __init__(self, path=":memory:", as_of=None):
        """as_of: the snapshot's as-of time (text), stored on first use."""
        self.path = path
        if path != ":memory:":
            fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)      # real lead ids: owner-only
            os.close(fd)
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(_SCHEMA)
        self._migrate()
        if as_of is not None:
            self.con.execute("INSERT OR IGNORE INTO meta VALUES ('snapshot_as_of', ?)", (as_of,))
        self.con.commit()
        self.dirty = False

    def _migrate(self):
        """Bring a file made by an earlier piece up to this schema. Adds, never drops."""
        have = {r[1] for r in self.con.execute("PRAGMA table_info(timed_messages)")}
        for name, kind in _ADDED_COLUMNS.items():
            if name not in have:
                self.con.execute(f"ALTER TABLE timed_messages ADD COLUMN {name} {kind}")
        if "paused" not in {r[1] for r in self.con.execute("PRAGMA table_info(conversations)")}:      # piece 7b
            self.con.execute("ALTER TABLE conversations ADD COLUMN paused INTEGER NOT NULL DEFAULT 0")
        if "cache_write_tokens" not in {r[1] for r in self.con.execute("PRAGMA table_info(model_calls)")}:
            self.con.execute("ALTER TABLE model_calls ADD COLUMN cache_write_tokens INTEGER NOT NULL DEFAULT 0")
        have = {r[1] for r in self.con.execute("PRAGMA table_info(lead_tags)")}                       # piece T2
        for name, kind in _TAG_SPECIFICS.items():
            if name not in have:
                self.con.execute(f"ALTER TABLE lead_tags ADD COLUMN {name} {kind}")
        have = {r[1] for r in self.con.execute("PRAGMA table_info(proposals)")}                       # applied proposals
        for name in ("setting", "target", "value"):
            if name not in have:
                self.con.execute(f"ALTER TABLE proposals ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")
        self.con.execute("INSERT INTO meta VALUES ('schema_version', ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                         (SCHEMA_VERSION,))

    # ── reading ──
    @property
    def snapshot_as_of(self):
        row = self.con.execute("SELECT value FROM meta WHERE key = 'snapshot_as_of'").fetchone()
        return row[0] if row else None

    def messages(self, customer_id=None, statuses=None) -> list:
        sql, args = "SELECT * FROM timed_messages WHERE 1=1", []
        if customer_id is not None:
            sql, args = sql + " AND customer_id = ?", args + [customer_id]
        if statuses:
            sql, args = sql + f" AND status IN ({','.join('?' * len(statuses))})", args + list(statuses)
        return [dict(r) for r in self.con.execute(sql + " ORDER BY id", args)]

    def message(self, message_id):
        row = self.con.execute("SELECT * FROM timed_messages WHERE id = ?", (message_id,)).fetchone()
        return dict(row) if row else None

    def actions(self, message_id=None) -> list:
        sql, args = "SELECT * FROM message_actions", []
        if message_id is not None:
            sql, args = sql + " WHERE message_id = ?", [message_id]
        return [dict(r) for r in self.con.execute(sql + " ORDER BY id", args)]

    def events(self, origins=None) -> dict:
        """{customer_id: [event, ...]} in the shape core.leads.classify reads: at, kind, origin.

        Lead events, plus one "agent_message" per delivered timed message.
        """
        out = {}
        for r in self.con.execute("SELECT customer_id, kind, origin, at, reason FROM lead_events ORDER BY at, id"):
            out.setdefault(r["customer_id"], []).append(dict(r))
        for r in self.con.execute("SELECT customer_id, origin, send_at, step, outcome FROM timed_messages "
                                  "WHERE status = 'delivered' ORDER BY send_at, id"):
            out.setdefault(r["customer_id"], []).append(
                {"customer_id": r["customer_id"], "kind": "agent_message", "origin": r["origin"], "at": r["send_at"],
                 "step": r["step"], "outcome": r["outcome"]})
        # The conversation log (piece 7a): a customer's message counts as a reply, with its origin.
        for r in self.con.execute("SELECT customer_id, origin, at FROM conversation_messages WHERE sender = 'customer' ORDER BY at, id"):
            out.setdefault(r["customer_id"], []).append(
                {"customer_id": r["customer_id"], "kind": "inbound", "origin": r["origin"], "at": r["at"]})
        if origins is not None:
            out = {cid: [e for e in evs if e["origin"] in origins] for cid, evs in out.items()}
        return {cid: sorted(evs, key=lambda e: e["at"]) for cid, evs in out.items() if evs}

    def suppression(self) -> dict:
        """The local suppression list: {customer_id: set of origins} from recorded opt-outs, plus `confirmed`
        for a lead whose "do not contact" tag the user confirmed by hand (piece T3). A tag that nobody
        confirmed is never here."""
        out = {}
        for cid, origin in self.con.execute("SELECT customer_id, origin FROM lead_events WHERE kind = 'opt_out'"):
            out.setdefault(cid, set()).add(origin)
        for (cid,) in self.con.execute("SELECT customer_id FROM stop_reviews WHERE decision = 'confirmed'"):
            out.setdefault(cid, set()).add(CONFIRMED)
        return out

    # ── piece T3: "do not contact" tags the user answers, and replies that wait for the user ──
    def stop_reviews(self, customer_id=None) -> list:
        sql, args = "SELECT * FROM stop_reviews", []
        if customer_id is not None:
            sql, args = sql + " WHERE customer_id = ?", [customer_id]
        return [dict(r) for r in self.con.execute(sql + " ORDER BY id", args)]

    def add_stop_review(self, customer_id, tag, origin, evidence, decision, actor=ACTOR_USER, at=None) -> int:
        """The user's answer to one "do not contact" tag row. `confirmed` puts the lead on the local
        suppression list (`suppression`); `not_a_stop` removes that tag row and ends the hold."""
        if decision not in STOP_DECISIONS:
            raise ValueError("not a decision")
        cur = self.con.execute("INSERT INTO stop_reviews (customer_id, tag, origin, evidence, decision, actor, decided_at) "
                               "VALUES (?,?,?,?,?,?,?)", (customer_id, tag, origin, str(evidence or ""), decision, actor,
                                                          int(time.time()) if at is None else int(at)))
        if decision == "not_a_stop":
            self.con.execute("DELETE FROM lead_tags WHERE customer_id = ? AND tag = ? AND origin = ?", (customer_id, tag, origin))
            left = self.con.execute("SELECT COUNT(*) FROM lead_tags WHERE customer_id = ? AND origin = ?", (customer_id, origin)).fetchone()[0]
            if not left:
                self.con.execute("INSERT INTO lead_tags (customer_id, tag, confidence, evidence_message_id, origin, note, created_at) "
                                 "VALUES (?, 'no_signal', '', NULL, ?, 'the only tag was removed by you: not a stop request', ?)",
                                 (customer_id, origin, int(time.time())))
        self._wrote()
        return cur.lastrowid

    def held(self, customer_id=None, statuses=None) -> list:
        sql, args = "SELECT * FROM held_replies WHERE 1=1", []
        if customer_id is not None:
            sql, args = sql + " AND customer_id = ?", args + [customer_id]
        if statuses:
            sql, args = sql + f" AND status IN ({','.join('?' * len(statuses))})", args + list(statuses)
        return [dict(r) for r in self.con.execute(sql + " ORDER BY id", args)]

    def held_reply(self, held_id):
        row = self.con.execute("SELECT * FROM held_replies WHERE id = ?", (held_id,)).fetchone()
        return dict(row) if row else None

    def hold_reply(self, customer_id, text, why, at, origin="simulated", channel="text", action="reply", payload="") -> int:
        """A reply the agent wrote that is not delivered: it waits for the user. Nothing is sent."""
        cur = self.con.execute(
            "INSERT INTO held_replies (customer_id, origin, channel, text, action, payload, why, at, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (customer_id, origin, channel, text, action, payload, why, int(at), int(time.time())))
        self._wrote()
        return cur.lastrowid

    def decide_held(self, held_id, status, actor, note="", text=None) -> bool:
        """Close a held reply: approved, rejected or withdrawn. False when it is not waiting any more."""
        if status not in HELD_STATUSES[1:]:
            raise ValueError("not a decision")
        cur = self.con.execute(
            "UPDATE held_replies SET status = ?, actor = ?, note = ?, decided_at = ?, "
            "original_text = CASE WHEN ? IS NULL THEN original_text ELSE text END, text = COALESCE(?, text) "
            "WHERE id = ? AND status = 'held'", (status, actor, note, int(time.time()), text, text, held_id))
        if cur.rowcount != 1:
            return False
        self._wrote()
        return True

    def bookings(self, statuses=None) -> list:
        sql, args = "SELECT * FROM bookings", []
        if statuses:
            sql, args = sql + f" WHERE status IN ({','.join('?' * len(statuses))})", list(statuses)
        return [dict(r) for r in self.con.execute(sql + " ORDER BY start_at, id", args)]

    def booking(self, booking_id):
        row = self.con.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        return dict(row) if row else None

    def clock(self, customer_id, default):
        row = self.con.execute("SELECT now FROM lead_clock WHERE customer_id = ?", (customer_id,)).fetchone()
        return row[0] if row else default

    def last_run(self, kind):
        row = self.con.execute("SELECT id, at FROM runs WHERE kind = ? ORDER BY id DESC LIMIT 1", (kind,)).fetchone()
        return dict(row) if row else None

    def hits(self, run_id) -> list:
        return [dict(r) for r in self.con.execute("SELECT * FROM guardrail_hits WHERE run_id = ? ORDER BY id", (run_id,))]

    # ── writing ──
    def _wrote(self):
        self.con.commit()
        self.dirty = True

    def start_run(self, kind) -> int:
        cur = self.con.execute("INSERT INTO runs (kind, at) VALUES (?, ?)", (kind, int(time.time())))
        self._wrote()
        return cur.lastrowid

    def add_message(self, customer_id, step, channel, text, send_at, due_at=None, consent_tier=None,
                    origin="simulated", status="draft", written_by="template", sim=False) -> int:
        """sim: queued by a simulation run on the lead's own clock (piece 7a), not by `plan` on the as-of time."""
        now = int(time.time())
        cur = self.con.execute(
            "INSERT INTO timed_messages (customer_id, step, channel, text, status, origin, consent_tier, due_at, send_at, "
            "written_by, created_at, updated_at, sim) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (customer_id, step, channel, text, status, origin, consent_tier, due_at, int(send_at), written_by, now, now,
             1 if sim else 0))
        self._wrote()
        return cur.lastrowid

    def set_status(self, message_id, status, reason=None, outcome=None):
        self.con.execute("UPDATE timed_messages SET status = ?, reason = COALESCE(?, reason), outcome = COALESCE(?, outcome), "
                         "updated_at = ? WHERE id = ?", (status, reason, outcome, int(time.time()), message_id))
        self._wrote()

    def act(self, message_id, action, note="", text=None, actor=ACTOR_USER, at=None) -> dict:
        """The user's decision on a waiting draft (plan 1.3, step 4). Returns the message as it is now.

          approve   draft -> approved
          edit      the text is replaced (the first text is kept in original_text), then draft -> approved
          reject    draft -> rejected, with the user's reason; `plan` never queues that step again
          comment   stays a draft, marked rewrite_requested: it waits for a new draft (piece 5)

        One action per message: anything that is not a draft, or a draft already waiting for a
        rewrite, raises Refused. Nothing is delivered: `delivered` is set by the simulator (piece 7a).
        The caller runs the guardrails before approve and edit (core/approval.py).
        """
        if action not in ACTIONS:
            raise Refused("unknown_action", f"unknown action {action!r}")
        msg = self.message(message_id)
        if msg is None:
            raise Refused("not_found", "no such message")
        if msg["status"] != "draft":
            raise Refused("not_draft", f"this message is already {msg['status']}")
        if msg["rewrite_requested"]:
            raise Refused("awaiting_rewrite", "this draft is already waiting for a rewrite")
        note = (note or "").strip()
        if action in ("reject", "comment") and not note:
            raise Refused("note_required", "a reason is needed" if action == "reject" else "a comment is needed")
        if action == "edit" and (not (text or "").strip() or text == msg["text"]):
            raise Refused("text_required", "the edited text is empty or unchanged")
        now = int(time.time() if at is None else at)
        after = {"approve": "approved", "edit": "approved", "reject": "rejected", "comment": "draft"}[action]
        sets, args = ["status = ?", "updated_at = ?"], [after, now]
        if action == "edit":
            sets += ["text = ?", "original_text = COALESCE(original_text, text)", "written_by = ?"]
            args += [text, "user_edit"]
        elif action == "reject":
            sets, args = sets + ["reason = ?"], args + [USER_REJECT + note]
        elif action == "comment":
            sets.append("rewrite_requested = 1")
        # The WHERE repeats the checks, so two requests at once cannot both act on one draft.
        cur = self.con.execute(f"UPDATE timed_messages SET {', '.join(sets)} WHERE id = ? AND status = 'draft' "
                               f"AND rewrite_requested = 0", args + [message_id])
        if cur.rowcount != 1:
            self.con.rollback()
            raise Refused("not_draft", "this message was changed by another action")
        self.con.execute(
            "INSERT INTO message_actions (message_id, customer_id, action, actor, origin, at, note, text_before, text_after, "
            "status_before, status_after) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (message_id, msg["customer_id"], action, actor, msg["origin"], now, note, msg["text"],
             text if action == "edit" else msg["text"], msg["status"], after))
        self._wrote()
        return self.message(message_id)

    # ── the model's side (piece 5) ──
    def token(self, customer_id) -> str:
        """The lead's token for model requests, e.g. L-0007. Given on first use, then kept."""
        row = self.con.execute("SELECT token FROM lead_tokens WHERE customer_id = ?", (customer_id,)).fetchone()
        if row:
            return row[0]
        n = self.con.execute("SELECT COUNT(*) FROM lead_tokens").fetchone()[0] + 1
        token = f"L-{n:04d}"
        self.con.execute("INSERT INTO lead_tokens (customer_id, token) VALUES (?, ?)", (customer_id, token))
        self._wrote()
        return token

    def set_model_text(self, message_id, text, agent_note="", written_by="model") -> bool:
        """The model's wording in place of the placeholder template, on a draft nobody has acted on.
        False (and nothing changed) when the draft is no longer a waiting template draft."""
        cur = self.con.execute(
            "UPDATE timed_messages SET text = ?, written_by = ?, agent_note = ?, updated_at = ? WHERE id = ? "
            "AND status = 'draft' AND rewrite_requested = 0 AND written_by = 'template'",
            (text, written_by, agent_note, int(time.time()), message_id))
        if cur.rowcount != 1:
            self.con.rollback()
            return False
        self._wrote()
        return True

    def set_note(self, message_id, agent_note):
        """Why the model wrote nothing for this draft ("ask owner"). The draft itself is unchanged."""
        self.con.execute("UPDATE timed_messages SET agent_note = ?, updated_at = ? WHERE id = ? AND status = 'draft'",
                         (agent_note, int(time.time()), message_id))
        self._wrote()

    def log_call(self, call, outcome, sent, customer_id=None, message_id=None, reason="", model=None, request=None,
                 response=None, stop_reason=None, usage=None) -> int:
        """One row per model call or refused request. `request` is stored only when it was sent."""
        u = usage or {}
        cur = self.con.execute(
            "INSERT INTO model_calls (at, call, customer_id, message_id, sent, outcome, reason, model, request, response, "
            "stop_reason, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (int(time.time()), call, customer_id, message_id, 1 if sent else 0, outcome, reason, model,
             request if sent else None, response, stop_reason, u.get("input_tokens", 0), u.get("output_tokens", 0),
             u.get("cache_read_input_tokens", 0), u.get("cache_creation_input_tokens", 0)))
        self._wrote()
        return cur.lastrowid

    def calls(self, limit=None, message_id=None) -> list:
        """Model calls, newest first."""
        sql, args = "SELECT * FROM model_calls", []
        if message_id is not None:
            sql, args = sql + " WHERE message_id = ?", [message_id]
        sql += " ORDER BY id DESC"
        if limit:
            sql, args = sql + " LIMIT ?", args + [int(limit)]
        return [dict(r) for r in self.con.execute(sql, args)]

    def add_rewrite(self, message_id, text, written_by="model", agent_note=None) -> int:
        """A new draft in place of one the user commented on (plan 1.3: "a rewrite comes back as a new
        draft and waits again"). The old draft becomes `rejected` with a reason starting `rewritten:`.
        Called by core/writer.py with the model's rewrite (piece 5)."""
        msg = self.message(message_id)
        if msg is None or msg["status"] != "draft" or not msg["rewrite_requested"]:
            raise Refused("not_awaiting_rewrite", "this message is not waiting for a rewrite")
        now = int(time.time())
        cur = self.con.execute(
            "INSERT INTO timed_messages (customer_id, step, channel, text, status, origin, consent_tier, due_at, send_at, "
            "written_by, created_at, updated_at, rewrite_of, agent_note) VALUES (?,?,?,?,'draft',?,?,?,?,?,?,?,?,?)",
            (msg["customer_id"], msg["step"], msg["channel"], text, msg["origin"], msg["consent_tier"], msg["due_at"],
             msg["send_at"], written_by, now, now, message_id, agent_note))
        self.con.execute("UPDATE timed_messages SET status = 'rejected', reason = ?, updated_at = ? WHERE id = ?",
                         (f"{REWRITTEN}replaced by message {cur.lastrowid}", now, message_id))
        self._wrote()
        return cur.lastrowid

    # ── tags (piece 6) ──
    def tags(self, origins=None) -> dict:
        """{customer_id: [tag row, ...]}, oldest first."""
        out = {}
        for r in self.con.execute("SELECT * FROM lead_tags ORDER BY id"):
            if origins is None or r["origin"] in origins:
                out.setdefault(r["customer_id"], []).append(dict(r))
        return out

    def set_tags(self, customer_id, tags, origin="real", note="") -> int:
        """Replace this lead's tags of one origin. tags = [{"tag", "confidence", "evidence_message_id"}, and
        the specifics a tag may carry (piece T2): "days" (a list), "part_of_day", "detail"];
        an empty list writes the one row `no_signal` with `note`. Rows of another origin are not touched,
        so a conversation's tags never overwrite the tags from real history (plan 1.9)."""
        now = int(time.time())
        self.con.execute("DELETE FROM lead_tags WHERE customer_id = ? AND origin = ?", (customer_id, origin))
        # note: for a conversation's tag, "conversation message <id>": its evidence is a row of the
        # conversation log, not a snapshot message, so evidence_message_id stays empty (piece 7a).
        rows = [(customer_id, t["tag"], t.get("confidence") or "", t.get("evidence_message_id"), origin, t.get("note") or "", now,
                 ",".join(t.get("days") or ()), t.get("part_of_day") or "", t.get("detail") or "")
                for t in tags]
        rows = rows or [(customer_id, "no_signal", "", None, origin, note, now, "", "", "")]
        self.con.executemany("INSERT INTO lead_tags (customer_id, tag, confidence, evidence_message_id, origin, note, created_at, "
                             "days, part_of_day, detail) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
        self._wrote()
        return len(rows)

    # ── one status per customer (piece T2; docs/tag-change-plan.md, change B) ──
    def statuses(self, origins=None) -> dict:
        """{customer_id: [status row, ...]}: at most one real row and one conversation row each."""
        out = {}
        for r in self.con.execute("SELECT * FROM lead_status ORDER BY customer_id, origin = 'real' DESC"):
            if origins is None or r["origin"] in origins:
                out.setdefault(r["customer_id"], []).append(dict(r))
        return out

    def lead_status(self, customer_id):
        """The status row in force for this customer (`status_in_force`), or None = unknown."""
        return status_in_force(self.statuses().get(customer_id))

    def status_history(self, customer_id) -> list:
        return [dict(r) for r in self.con.execute("SELECT * FROM lead_status_history WHERE customer_id = ? ORDER BY id", (customer_id,))]

    def set_lead_status(self, customer_id, status, origin="real", open_complaint=False, evidence_message_id=None, note="",
                   last_message_id=None, since=None, complaint_source="") -> bool:
        """Replace this customer's status of one side: the real row, or the conversation row (simulated and
        typed are one side). The row it replaces goes to the history. A conversation's status never
        replaces the real one. Returns False, and changes nothing, when the user cleared the status and no
        newer customer message has been read since (a status does not come back from the same messages)."""
        if status not in LEAD_STATUSES:
            raise ValueError("not a status")
        side = ("real",) if origin == "real" else BOOKING_ORIGINS
        marks = ",".join("?" * len(side))
        old = [dict(r) for r in self.con.execute(f"SELECT * FROM lead_status WHERE customer_id = ? AND origin IN ({marks})",
                                                 (customer_id, *side))]
        if any(r["cleared_at"] and last_message_id is not None and r["last_message_id"] == last_message_id for r in old):
            return False
        now = int(time.time())
        since = now if since is None else int(since)
        for r in old:
            if origin != "real" and not r["cleared_at"] and (r["status"], bool(r["open_complaint"])) == (status, bool(open_complaint)):
                since = min(since, r["since"])          # the same status, one message later: it began earlier
            self.con.execute(f"INSERT INTO lead_status_history ({', '.join(_STATUS_COLUMNS)}, replaced_at) "
                             f"VALUES ({','.join('?' * len(_STATUS_COLUMNS))}, ?)", (*(r[c] for c in _STATUS_COLUMNS), now))
        self.con.execute(f"DELETE FROM lead_status WHERE customer_id = ? AND origin IN ({marks})", (customer_id, *side))
        self.con.execute(f"INSERT INTO lead_status ({', '.join(_STATUS_COLUMNS)}) VALUES ({','.join('?' * len(_STATUS_COLUMNS))})",
                         (customer_id, origin, status, int(bool(open_complaint)), complaint_source if open_complaint else "",
                          evidence_message_id, note, last_message_id, since, now, None))
        self._wrote()
        return True

    def clear_lead_status(self, customer_id, at=None) -> int:
        """The user clears this customer's status and complaint flag (their decision, 2026-12-22: a status
        does not wear off, the user can clear it). The rows stay, marked; the next customer message sets a
        status again. Returns how many rows were cleared."""
        cur = self.con.execute("UPDATE lead_status SET cleared_at = ? WHERE customer_id = ? AND cleared_at IS NULL",
                               (int(time.time()) if at is None else int(at), customer_id))
        if cur.rowcount:
            self._wrote()
        return cur.rowcount

    def add_tag_proposal(self, customer_id, key, label, description="", confidence="", evidence_message_id=None,
                         origin="real") -> int:
        cur = self.con.execute(
            "INSERT INTO tag_proposals (customer_id, key, label, description, confidence, evidence_message_id, origin, created_at) "
            "VALUES (?,?,?,?,?,?,?,?)", (customer_id, key, label, description, confidence, evidence_message_id, origin, int(time.time())))
        self._wrote()
        return cur.lastrowid

    def tag_proposals(self, status="proposed") -> list:
        return [dict(r) for r in self.con.execute("SELECT * FROM tag_proposals WHERE status = ? ORDER BY id", (status,))]

    def decide_tag_proposal(self, key, accept: bool) -> int:
        """The user's answer to every waiting proposal of this key. Accepted = each lead it was proposed
        for gets the tag (and loses its `no_signal` row of that origin). Returns how many leads."""
        rows = [r for r in self.tag_proposals() if r["key"] == key]
        now = int(time.time())
        for r in rows:
            if accept:
                self.con.execute("DELETE FROM lead_tags WHERE customer_id = ? AND origin = ? AND tag IN ('no_signal', ?)",
                                 (r["customer_id"], r["origin"], key))
                self.con.execute("INSERT INTO lead_tags (customer_id, tag, confidence, evidence_message_id, origin, note, created_at) "
                                 "VALUES (?,?,?,?,?,'',?)", (r["customer_id"], key, r["confidence"], r["evidence_message_id"], r["origin"], now))
            self.con.execute("UPDATE tag_proposals SET status = ?, decided_at = ? WHERE id = ?",
                             ("accepted" if accept else "declined", now, r["id"]))
        if rows:
            self._wrote()
        return len(rows)

    # ── piece 8: proposals from the Ask panel. A row here changes no rule, no file and no other row ──
    def proposals(self, status=None) -> list:
        sql, args = "SELECT * FROM proposals", []
        if status:
            sql, args = sql + " WHERE status = ?", [status]
        return [dict(r) for r in self.con.execute(sql + " ORDER BY id", args)]

    def add_proposal(self, kind, change, reason="", question="", setting="", target="", value="") -> int:
        """setting, target, value: the one listed setting the proposal would change (core/settings.py), the
        value as JSON. Empty = a record only: accepting it applies nothing."""
        if kind not in PROPOSAL_KINDS:
            raise ValueError(f"proposal kind must be one of {PROPOSAL_KINDS}")
        cur = self.con.execute("INSERT INTO proposals (kind, change, reason, question, created_at, setting, target, value) "
                               "VALUES (?,?,?,?,?,?,?,?)", (kind, change, reason, question, int(time.time()), setting, target, value))
        self._wrote()
        return cur.lastrowid

    def decide_proposal(self, proposal_id, accept: bool):
        """The user's answer to a waiting proposal. Returns the row, or None when it is unknown or already
        answered. It records the answer and does nothing else."""
        cur = self.con.execute("UPDATE proposals SET status = ?, decided_at = ? WHERE id = ? AND status = 'proposed'",
                               ("accepted" if accept else "declined", int(time.time()), proposal_id))
        if not cur.rowcount:
            return None
        self._wrote()
        return dict(self.con.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,)).fetchone())

    # ── applied proposals (core/changes.py): what changed in a shop file, and its undo ──
    def changes(self) -> list:
        return [dict(r) for r in self.con.execute("SELECT * FROM rule_changes ORDER BY id")]

    def change(self, change_id):
        row = self.con.execute("SELECT * FROM rule_changes WHERE id = ?", (change_id,)).fetchone()
        return dict(row) if row else None

    def add_change(self, proposal_id, setting, target, file, old_value, new_value, old_text, new_text, summary, actor=ACTOR_USER) -> int:
        cur = self.con.execute(
            "INSERT INTO rule_changes (proposal_id, setting, target, file, old_value, new_value, old_text, new_text, summary, actor, applied_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (proposal_id, setting, target, file, old_value, new_value, old_text, new_text, summary, actor, int(time.time())))
        self._wrote()
        return cur.lastrowid

    def mark_undone(self, change_id) -> bool:
        cur = self.con.execute("UPDATE rule_changes SET undone_at = ? WHERE id = ? AND undone_at IS NULL", (int(time.time()), change_id))
        if cur.rowcount:
            self._wrote()
        return bool(cur.rowcount)

    def add_event(self, customer_id, kind, origin, at, reason="") -> int:
        cur = self.con.execute("INSERT INTO lead_events (customer_id, kind, origin, at, reason) VALUES (?,?,?,?,?)",
                               (customer_id, kind, origin, int(at), reason))
        self._wrote()
        return cur.lastrowid

    def add_hit(self, run_id, customer_id, step, guardrail, reason, origin="simulated"):
        self.con.execute("INSERT INTO guardrail_hits (run_id, customer_id, step, guardrail, reason, origin, at) VALUES (?,?,?,?,?,?,?)",
                         (run_id, customer_id, step, guardrail, reason, origin, int(time.time())))
        self._wrote()

    def add_booking(self, staff_id, day, start_min, end_min, start_at, service_key, origin, customer_id=None,
                    source="", slot_verified=False, at=None) -> dict:
        """A local booking that takes its slot. Returns the row.

        The same slot cannot be booked twice: the INSERT itself refuses a time that overlaps a live
        booking of that staff member on that day, so two requests at once cannot both get it. The
        caller checks the slot against the computed open slots first (core/bookings.py runs the
        `double_booking` guardrail); this is the last line, inside the database.
        A booking for a lead also writes a `booking` lead event of the same origin, so the lead shows
        as booked in the simulation. Never `real`, and nothing is written to MoeGo.
        """
        if origin not in BOOKING_ORIGINS:
            raise Refused("bad_origin", "a local booking is simulated or typed, never real")
        now = int(time.time() if at is None else at)
        cur = self.con.execute(
            "INSERT INTO bookings (customer_id, staff_id, service_key, day, start_min, end_min, start_at, origin, source, "
            "slot_verified, created_at) SELECT ?,?,?,?,?,?,?,?,?,?,? WHERE NOT EXISTS (SELECT 1 FROM bookings "
            "WHERE status = 'booked' AND staff_id = ? AND day = ? AND start_min < ? AND end_min > ?)",
            (customer_id, staff_id, service_key, day, int(start_min), int(end_min), int(start_at), origin, source,
             int(bool(slot_verified)), now, staff_id, day, int(end_min), int(start_min)))
        if cur.rowcount != 1:
            self.con.rollback()
            raise Refused("slot_taken", "this time is already booked")
        booking_id = cur.lastrowid
        if customer_id is not None:
            ev = self.con.execute("INSERT INTO lead_events (customer_id, kind, origin, at, reason) VALUES (?,?,?,?,?)",
                                  (customer_id, "booking", origin, now, f"booking {booking_id}"))
            self.con.execute("UPDATE bookings SET event_id = ? WHERE id = ?", (ev.lastrowid, booking_id))
        self._wrote()
        return self.booking(booking_id)

    def cancel_booking(self, booking_id, at=None) -> dict:
        """Cancel a live local booking: its time is free again and its lead event is removed."""
        row = self.booking(booking_id)
        if row is None:
            raise Refused("not_found", "no such booking")
        cur = self.con.execute("UPDATE bookings SET status = 'cancelled', cancelled_at = ? WHERE id = ? AND status = 'booked'",
                               (int(time.time() if at is None else at), booking_id))
        if cur.rowcount != 1:
            self.con.rollback()
            raise Refused("not_booked", "this booking is already cancelled")
        if row["event_id"] is not None:
            self.con.execute("DELETE FROM lead_events WHERE id = ? AND kind = 'booking'", (row["event_id"],))
        self._wrote()
        return self.booking(booking_id)

    def set_clock(self, customer_id, now):
        self.con.execute("INSERT INTO lead_clock VALUES (?, ?) ON CONFLICT (customer_id) DO UPDATE SET now = excluded.now",
                         (customer_id, int(now)))
        self._wrote()

    # ── the conversation log (piece 7a) ──
    def say(self, customer_id, sender, kind, text, at, origin="simulated", channel="text", timed_message_id=None,
            action="") -> int:
        """One row of the conversation log. Nothing is sent: a row is all a message ever is."""
        cur = self.con.execute(
            "INSERT INTO conversation_messages (customer_id, at, sender, kind, channel, text, origin, timed_message_id, action, "
            "created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (customer_id, int(at), sender, kind, channel, text, origin, timed_message_id, action, int(time.time())))
        self._wrote()
        return cur.lastrowid

    def conversation(self, customer_id) -> list:
        return [dict(r) for r in self.con.execute(
            "SELECT * FROM conversation_messages WHERE customer_id = ? ORDER BY at, id", (customer_id,))]

    def conversation_log(self) -> dict:
        """{customer_id: [row, ...]}: every conversation, for the page (piece 7b)."""
        out = {}
        for r in self.con.execute("SELECT * FROM conversation_messages ORDER BY at, id"):
            out.setdefault(r["customer_id"], []).append(dict(r))
        return out

    def turns(self, customer_id) -> int:
        """How many messages the customer wrote in the conversation (plan 1.7: at 8 the lead is handed off)."""
        return self.con.execute("SELECT COUNT(*) FROM conversation_messages WHERE customer_id = ? AND sender = 'customer'",
                                (customer_id,)).fetchone()[0]

    def last_inbound(self) -> dict:
        """{customer_id: when the customer last wrote in a conversation}, for the playbook's "replied, then quiet" step."""
        return dict(self.con.execute("SELECT customer_id, MAX(at) FROM conversation_messages WHERE sender = 'customer' "
                                     "GROUP BY customer_id").fetchall())

    def talk(self, customer_id):
        row = self.con.execute("SELECT * FROM conversations WHERE customer_id = ?", (customer_id,)).fetchone()
        return dict(row) if row else None

    def talks(self) -> list:
        return [dict(r) for r in self.con.execute("SELECT * FROM conversations ORDER BY customer_id")]

    def set_talk(self, customer_id, origin="simulated", **fields):
        """Create or update a lead's conversation row. fields: status, outcome, persona, weight_lbs, family,
        service_key, silences, paused (1 while the user types as this customer, piece 7b)."""
        allowed = {"status", "outcome", "persona", "weight_lbs", "family", "service_key", "silences", "paused"}
        if set(fields) - allowed:
            raise ValueError(f"unknown conversation field {sorted(set(fields) - allowed)}")
        now = int(time.time())
        self.con.execute("INSERT OR IGNORE INTO conversations (customer_id, origin, updated_at) VALUES (?,?,?)",
                         (customer_id, origin, now))
        sets = ", ".join(f"{k} = ?" for k in fields)
        self.con.execute(f"UPDATE conversations SET {sets + ', ' if sets else ''}updated_at = ? WHERE customer_id = ?",
                         list(fields.values()) + [now, customer_id])
        self._wrote()

    def deliver(self, message_id, at, outcome="delivered") -> bool:
        """An approved timed message is handed to the simulated customer (plan 1.3 step 5). Nothing is sent.
        False when the message is not approved."""
        cur = self.con.execute("UPDATE timed_messages SET status = 'delivered', outcome = ?, "
                               "planned_send_at = COALESCE(planned_send_at, send_at), send_at = ?, updated_at = ? "
                               "WHERE id = ? AND status = 'approved'", (outcome, int(at), int(time.time()), message_id))
        if cur.rowcount != 1:
            self.con.rollback()
            return False
        self._wrote()
        return True

    def reset_simulated(self):
        """Put the simulation back to its start, so a run can be repeated (plan 1.6): every conversation,
        booking, opt-out, hand-off, tag and clock of origin simulated or typed goes.

        What the user did is never removed. A timed message that `plan` queued stays, with the wording it
        has; one a simulation run queued (`sim`) goes unless the user acted on it. A message the simulation
        approved or delivered goes back to where the user left it: `draft`, or the status after the user's
        own last action. The user's actions, the feedback file, real tags, tag proposals from real history,
        the tag list, the model log and the lead tokens are not touched.
        """
        for table in ("lead_events", "guardrail_hits", "bookings", "lead_tags", "tag_proposals", "conversation_messages",
                      "conversations", "lead_status", "lead_status_history",        # a real status, cleared or not, stays
                      "held_replies", "stop_reviews"):       # piece T3: the user's answer about a tag from real history stays
            self.con.execute(f"DELETE FROM {table} WHERE origin IN ('simulated', 'typed')")
        self.con.execute("DELETE FROM lead_clock")
        self.con.execute("DELETE FROM message_actions WHERE actor <> ?", (ACTOR_USER,))
        self.con.execute("DELETE FROM timed_messages WHERE sim = 1 AND id NOT IN (SELECT message_id FROM message_actions)")
        now = int(time.time())
        for m in self.messages():
            mine = self.actions(m["id"])
            before = mine[-1]["status_after"] if mine else "draft"
            if m["status"] == "delivered" or (m["status"] == "approved" and before != "approved"):
                self.con.execute("UPDATE timed_messages SET status = ?, outcome = NULL, send_at = COALESCE(planned_send_at, send_at), "
                                 "updated_at = ? WHERE id = ?", (before, now, m["id"]))
        self.con.execute("UPDATE timed_messages SET planned_send_at = NULL")
        self._wrote()

    def close(self):
        self.con.close()

    def __del__(self):
        try:
            self.con.close()
        except Exception:
            pass


def open_ledger(shop: Shop, as_of: str) -> Ledger:
    """The shop's ledger for the snapshot with this as-of time. A ledger from an older pull is archived."""
    path = ledger_path(shop)
    if path.exists():
        old = Ledger(str(path))
        stored = old.snapshot_as_of
        old.close()
        if stored is not None and stored != as_of:
            stamp = "".join(ch for ch in stored if ch.isdigit())
            path.rename(path.with_name(f"state-{stamp}.sqlite"))
    return Ledger(str(path), as_of=as_of)


@contextmanager
def session(shop: Shop):
    """Open the ledger for the current snapshot; on leaving, rewrite state.json if anything was written."""
    from core import leads, state
    led = open_ledger(shop, leads.snapshot_as_of(shop))
    try:
        yield led
        wrote = led.dirty
    finally:
        led.close()
    if wrote:
        state.write_state(shop)
