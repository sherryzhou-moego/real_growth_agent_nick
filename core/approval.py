"""Approval: what the user does with a waiting timed message (plan 1.3 step 4, 1.10; piece 3b).

Four actions on a draft, each called by the page through core/serve.py:

  approve   the draft becomes `approved`
  edit      the user's text replaces the draft's, then it is `approved`; the first text is kept
  reject    the draft becomes `rejected`, with the user's reason
  comment   the draft stays a draft, marked as waiting for a rewrite. The rewrite needs the model
            (piece 5: `Ledger.add_rewrite`); until then nothing else can be done with that draft

Rules kept here:
- The guardrails run again before approve and edit (`guardrails.check_message`, through
  `planner.evaluate`, the same call `plan` makes). A draft that no longer passes is not approved:
  it is withdrawn exactly as `plan` would (rejected, reason `guardrail:...`) and the user is told why.
- Nothing is delivered. An approved message stays `approved` until the customer simulator exists
  (piece 7a). There is no sending code here or anywhere.
- Every action is a row in the ledger (`message_actions`): who, when, origin, note, text before and after.
- An edit, a rejection reason and a comment are also written to the shop's memory (core/memory.py),
  scrubbed: that folder is tracked by git.
- The stored text keeps its placeholders. The user edits the text with the names filled in;
  `to_placeholders` puts the placeholders back, so the ledger and the memory hold no names.
"""
import json
import re
import sqlite3
import threading
from zoneinfo import ZoneInfo

from core import content as shop_content
from core import ledger, memory, planner
from core.guardrails import Block, label
from core.shop import Shop

MAX_TEXT = 1000            # characters of an edited message
MAX_NOTE = memory.MAX_NOTE
_LOCK = threading.Lock()   # one action at a time: the server answers each request on its own thread
_STATUS = {"not_found": 404, "not_draft": 409, "awaiting_rewrite": 409, "guardrail": 409}


class Refused(Exception):
    """An action that was not carried out. status = the HTTP status the server answers with."""
    def __init__(self, why, message, detail=None):
        super().__init__(message)
        self.why, self.message, self.detail = why, message, detail or []
        self.status = _STATUS.get(why, 400)


def lead_names(shop: Shop, customer_id) -> dict:
    """The lead's names from the snapshot, to put placeholders back and to scrub memory entries."""
    con = sqlite3.connect(f"file:{shop.snapshot_path}?mode=ro", uri=True)
    try:
        row = con.execute("SELECT first_name, last_name FROM customers WHERE customer_id = ?", (customer_id,)).fetchone()
        pets = [(r[0] or "").strip() for r in con.execute(
            "SELECT pet_name FROM pets WHERE customer_id = ? AND (status = 1 OR status IS NULL) ORDER BY id", (customer_id,))]
    finally:
        con.close()
    first_full, last = ((row[0] or "").strip(), (row[1] or "").strip()) if row else ("", "")
    return {"first": first_full.split(" ")[0] if first_full else "", "first_full": first_full, "last": last,
            "pets": [p for p in pets if p]}


def _scrub_pairs(names: dict) -> list:
    pairs = [("{owner_first_name}", names.get("first_full", "")), ("{owner_first_name}", names.get("first", "")),
             ("[name]", names.get("last", ""))]
    return pairs + [("{pet_name}", p) for p in names.get("pets", [])]


def to_placeholders(text, shop: Shop, names: dict) -> str:
    """The reverse of content.render: the shop's wording and the lead's names become placeholders again."""
    text = " ".join((text or "").split())
    fixed = [("{opt_out_line}", shop.opt_out_line), ("{booking_link}", shop.booking_link or shop_content.NO_LINK),
             ("{shop_address}", shop.address), ("{shop_name}", shop.name)]
    for placeholder, value in sorted(fixed, key=lambda x: -len(x[1] or "")):
        if value:
            text = text.replace(value, placeholder)
    pets = names.get("pets") or []
    for placeholder, value in (("{owner_first_name}", names.get("first", "")), ("{pet_name}", pets[0] if pets else "")):
        if len(value) >= 2:
            text = re.sub(rf"(?<!\w){re.escape(value)}(?!\w)", lambda _m, p=placeholder: p, text)
    return text


def price_blocks(shop: Shop, led: ledger.Ledger, content, customer_id, text, care=None) -> list:
    """The price guardrail on a timed message, run again when it is approved and when it is about to be
    delivered (piece T3; the user's decision, 2026-12-22): a catalog price only, and only for a lead who
    asked about price with weight and service known. A text with no amount needs no look-up."""
    from core import catalog as shop_catalog, handling
    from core.guardrails import check_timed_quote, quoted_amounts
    if not (quoted_amounts(text) or "$" in (text or "")):
        return check_timed_quote(text)
    care = care or handling.care(led, getattr(content, "tag_list", None), customer_id)
    allowed = set()
    if care.get("quote_price") and led.talk(customer_id):
        con = sqlite3.connect(f"file:{shop.snapshot_path}?mode=ro", uri=True)
        try:
            weight = handling.weight_on_file(con, customer_id)
        finally:
            con.close()
        allowed = handling.timed_prices(shop_catalog.read(shop), care, led.talk(customer_id), weight)
    return check_timed_quote(text, allowed)


def apply(led: ledger.Ledger, monitor: dict, content, tz, shop: Shop, message_id, action, text=None, note=None,
          names=None, at=None) -> dict:
    """Carry out one action on an open ledger. Raises Refused when nothing was changed.

    Returns {"ok": True, "message": row, "memory": entry or None}, or, when a guardrail stopped an
    approval, {"ok": False, "why": "guardrail", "message": row, "detail": [reasons in words]}: in that
    case the draft was withdrawn, which is a ledger write, so the caller must still leave the
    session normally and report the refusal afterwards (see `act`).
    names: the dict `lead_names` returns, or a function giving it for a customer id.
    """
    if action not in ledger.ACTIONS:
        raise Refused("unknown_action", f"Unknown action: {action}")
    note = " ".join((note or "").split())
    if len(note) > MAX_NOTE:
        raise Refused("too_long", f"Keep it under {MAX_NOTE} characters")
    if text is not None and len(text) > MAX_TEXT:
        raise Refused("too_long", f"Keep the message under {MAX_TEXT} characters")
    msg = led.message(message_id)
    if msg is None:
        raise Refused("not_found", "This message does not exist")
    if msg["status"] != "draft":
        raise Refused("not_draft", f"This message is already {msg['status']}; nothing was changed")
    if msg["rewrite_requested"]:
        raise Refused("awaiting_rewrite", "This draft is already waiting for a rewrite; nothing was changed")
    if action in ("reject", "comment") and not note:
        raise Refused("note_required", "Give a reason" if action == "reject" else "Write a comment")
    who = (names(msg["customer_id"]) if callable(names) else names) or {}
    stored = None
    if action == "edit":
        stored = to_placeholders(text, shop, who)
        if not stored:
            raise Refused("text_required", "The message is empty")
        if stored == " ".join(msg["text"].split()):
            raise Refused("text_required", "The text is unchanged; approve it instead")

    if action in ("approve", "edit"):
        # Guardrails again, on the lead as it is now (plan 1.7: "again on every draft").
        d = planner.evaluate(monitor, led, content, tz)["leads"].get(msg["customer_id"])
        if d is None or not d["message"] or d["message"]["id"] != message_id:
            blocks = [Block("step", "not_the_waiting_message")]
        else:
            blocks = list(d["blocks"]) + price_blocks(shop, led, content, msg["customer_id"], stored or msg["text"], d.get("care"))
        if blocks and action == "edit" and not d["blocks"]:
            # Only the user's own new wording fails the price check: the draft stays as it was and waits.
            raise Refused("guardrail", "Not saved: " + "; ".join(label(b) for b in blocks))
        if blocks:
            run_id = led.start_run("approve")
            for b in blocks:
                led.add_hit(run_id, msg["customer_id"], msg["step"], b.guardrail, b.reason)
            led.set_status(message_id, "rejected", reason=planner.GUARDRAIL_REJECT + ",".join(b.reason for b in blocks))
            return {"ok": False, "why": "guardrail", "message": led.message(message_id),
                    "detail": [label(b) if b.reason != "not_the_waiting_message" else "This is not the lead's waiting message"
                               for b in blocks]}
    try:
        row = led.act(message_id, action, note=note, text=stored, at=at)
    except ledger.Refused as err:
        raise Refused(err.why, str(err).capitalize())
    entry = None
    if action != "approve":
        entry = memory.add(shop, action, msg["step"], msg["channel"], note=note, before=msg["text"],
                           after=stored or "", names=_scrub_pairs(who), message_id=message_id, at=at)
    return {"ok": True, "message": row, "memory": entry}


def act(shop: Shop, message_id, action, text=None, note=None) -> dict:
    """The server's entry point: one action on the shop's real ledger. state.json is rewritten on the
    way out, so the page sees the change at its next poll. Raises Refused."""
    from core.state import leads_path
    with _LOCK:
        monitor = json.loads(leads_path(shop).read_text())
        content = shop_content.load(shop)
        with ledger.session(shop) as led:
            result = apply(led, monitor, content, ZoneInfo(shop.timezone), shop, message_id, action, text=text, note=note,
                           names=lambda cid: lead_names(shop, cid))
    if not result["ok"]:
        raise Refused("guardrail", "Not approved: a guardrail now blocks this message, so the draft was withdrawn",
                      detail=result["detail"])
    m = result["message"]
    return {"ok": True, "message": {"id": m["id"], "status": m["status"], "awaiting_rewrite": bool(m["rewrite_requested"]),
                                    "edited": m["original_text"] is not None},
            "memory_id": result["memory"]["id"] if result["memory"] else None,
            "lead_id": f"c{m['customer_id']}",      # the page's lead id; core/serve.py starts the simulated conversation for it
            "delivered": False}
