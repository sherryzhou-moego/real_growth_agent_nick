"""The ledger: data/<shop>/state.sqlite. Everything the agent writes locally; never the snapshot file.

Tables (piece 3a; later pieces add the conversation log, bookings, tags and proposals here):

  timed_messages   the approval queue. One row per timed message: step, channel, text (with
                   placeholders, no names), status (draft, approved, delivered, rejected), origin
  lead_events      what happened to a lead outside the snapshot: opt_out, hand_off, declined, booking.
                   The opt_out rows are the local suppression list
  guardrail_hits   every time a guardrail blocked a lead or a message, by run
  runs             one row per run of a command that wrote here
  lead_clock       a lead's own clock, once code has advanced it (plan 1.4); absent = the as-of time
  meta             schema version and the snapshot this ledger belongs to

Rules kept here:
- Every row carries `origin`: real, simulated or typed (plan 1.6); the database refuses anything else.
  The agent's own messages are `simulated`. Real facts come from the snapshot (core/leads.py), so no
  command writes a `real` row today; the column still takes one, for a later import.
- No names, phones or emails: leads are customer ids and message text keeps its placeholders.
- A ledger belongs to one snapshot. When a new pull changes the as-of time, the old file is moved
  to state-<as-of>.sqlite and a clean one is started (plan 1.6).
- Nothing here sends anything. `delivered` will mean "handed to the customer simulator" (piece 7a).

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
SCHEMA_VERSION = "1"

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
    updated_at INTEGER NOT NULL
);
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
CREATE TABLE IF NOT EXISTS lead_clock (customer_id INTEGER PRIMARY KEY, now INTEGER NOT NULL);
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
        self.con.execute("INSERT OR IGNORE INTO meta VALUES ('schema_version', ?)", (SCHEMA_VERSION,))
        if as_of is not None:
            self.con.execute("INSERT OR IGNORE INTO meta VALUES ('snapshot_as_of', ?)", (as_of,))
        self.con.commit()
        self.dirty = False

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
        if origins is not None:
            out = {cid: [e for e in evs if e["origin"] in origins] for cid, evs in out.items()}
        return {cid: sorted(evs, key=lambda e: e["at"]) for cid, evs in out.items() if evs}

    def suppression(self) -> dict:
        """The local suppression list: {customer_id: set of origins} from recorded opt-outs."""
        out = {}
        for cid, origin in self.con.execute("SELECT customer_id, origin FROM lead_events WHERE kind = 'opt_out'"):
            out.setdefault(cid, set()).add(origin)
        return out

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
                    origin="simulated", status="draft", written_by="template") -> int:
        now = int(time.time())
        cur = self.con.execute(
            "INSERT INTO timed_messages (customer_id, step, channel, text, status, origin, consent_tier, due_at, send_at, "
            "written_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (customer_id, step, channel, text, status, origin, consent_tier, due_at, int(send_at), written_by, now, now))
        self._wrote()
        return cur.lastrowid

    def set_status(self, message_id, status, reason=None, outcome=None):
        self.con.execute("UPDATE timed_messages SET status = ?, reason = COALESCE(?, reason), outcome = COALESCE(?, outcome), "
                         "updated_at = ? WHERE id = ?", (status, reason, outcome, int(time.time()), message_id))
        self._wrote()

    def add_event(self, customer_id, kind, origin, at, reason="") -> int:
        cur = self.con.execute("INSERT INTO lead_events (customer_id, kind, origin, at, reason) VALUES (?,?,?,?,?)",
                               (customer_id, kind, origin, int(at), reason))
        self._wrote()
        return cur.lastrowid

    def add_hit(self, run_id, customer_id, step, guardrail, reason, origin="simulated"):
        self.con.execute("INSERT INTO guardrail_hits (run_id, customer_id, step, guardrail, reason, origin, at) VALUES (?,?,?,?,?,?,?)",
                         (run_id, customer_id, step, guardrail, reason, origin, int(time.time())))
        self._wrote()

    def set_clock(self, customer_id, now):
        self.con.execute("INSERT INTO lead_clock VALUES (?, ?) ON CONFLICT (customer_id) DO UPDATE SET now = excluded.now",
                         (customer_id, int(now)))
        self._wrote()

    def reset_simulated(self):
        """Clear simulated and typed rows and nothing else, so a run can be repeated (plan 1.6)."""
        for table in ("timed_messages", "lead_events", "guardrail_hits"):
            self.con.execute(f"DELETE FROM {table} WHERE origin IN ('simulated', 'typed')")
        self.con.execute("DELETE FROM lead_clock")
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
