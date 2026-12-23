"""`serve`: the local server for the page (plan section 1.10).

Bound to 127.0.0.1 and nothing else. It serves the files in web/ and these endpoints:

    GET  /api/state                     data/<shop>/state.json, read from disk on every request, with an
                                        ETag (the page polls it and gets 304 while nothing changed)
    POST /api/messages/<id>/approve     the user's decision on a waiting draft (piece 3b; core/approval.py).
    POST /api/messages/<id>/edit        Body: JSON. edit needs {"text": ...}; reject and comment need
    POST /api/messages/<id>/reject      {"note": ...}. The answer is JSON: {"ok": true, ...} or
    POST /api/messages/<id>/comment     {"ok": false, "why": code, "error": words, "detail": [...]}
    POST /api/bookings                  a local test booking (piece 4; core/bookings.py). Body: JSON
                                        {"staff_id", "day", "start_min", "service_key", "lead_id" optional}.
                                        Origin `typed`, never real; refused (409) when the time is not open
    POST /api/bookings/<id>/cancel      cancel a local booking. Body: {}
    GET  /api/key                       piece 5: {"set", "last4", "model"}. Never the key itself
    POST /api/key                       save the user's API key. Body: {"key": ...}. Stored in
                                        data/<shop>/api-key (owner-only), never echoed, never logged
    POST /api/key/test                  one small call with the saved key. Body: {}
    POST /api/key/remove                delete the saved key. Body: {}
    POST /api/messages/<id>/write       the model writes (or rewrites) that waiting draft. Body: {}.
                                        The only endpoint that reaches a model; the outgoing check runs first
    GET  /api/model-log                 the newest model calls: what went out (tokens, no names) and what came back
    POST /api/leads/<id>/say            piece 7b (core/chat.py): the user types as this customer. Body: {"text": ...}.
                                        Origin `typed`; the simulator pauses for the lead; the agent answers
    POST /api/leads/<id>/hand-back      the lead goes back to its simulated customer, who answers. Body: {}
    POST /api/leads/<id>/advance        the lead moves on its own clock: an approved message reaches the simulated
                                        customer and the conversation runs. Body: {}. These three reach a model
                                        and answer when the turn is over; the page follows through /api/state
    POST /api/leads/<id>/clear-status   piece T2 (core/tags.py): the user clears that lead's status and complaint flag.
                                        Body: {}. A local row; no model is reached
    GET  /api/ask/topics                piece 8 (core/ask.py): the topics the Ask panel answers, each with a question to try
    POST /api/ask                       the user asks as the shop's owner. Body: {"question": ...}. One model call (one
                                        retry) after the outgoing check; the answer's figures are checked by code. It
                                        cannot act: the only rows it writes are the model log and a proposal
    POST /api/proposals/<id>/accept     the user's answer to a proposal (core/changes.py, never core/ask.py). Body: {}.
                                        A proposal that names a setting of group A (core/settings.py) is applied: one
                                        value of one shop file changes, then the lead list and the plan are rebuilt.
                                        Group B: nothing is written; the answer is the second screen (`preview`: old
                                        value, new value, how many leads it touches, `seen`). A proposal with no
                                        setting is recorded only
    POST /api/proposals/<id>/confirm    group B, the second click. Body: {"seen": ...} from the preview; if the file
                                        changed since, nothing is written. Then as accept for group A
    POST /api/proposals/<id>/decline    records the answer; changes nothing else. Body: {}
    POST /api/changes/<id>/undo         puts back the value from before an applied change, then rebuilds. Body: {}.
                                        Refused when the setting was changed again since. No guardrail, no consent
                                        rule, no send hour and nothing in shop.yaml can be changed by these four
    POST /api/simulation/reset          the page's "Reset the simulation" button: the same code as `simulate --reset`
                                        (core/simulator.py reset_counts → Ledger.reset_simulated). Body: {}. Simulated
                                        and typed conversations, bookings and tags go; what the user did stays. The
                                        answer holds counts only. No model is reached. Refused (409 `busy`) while a
                                        simulated conversation waits or runs
    GET  /api/simulation/auto-run       core/autorun.py: {"on", "runs": {lead id: {"state", "why", "message", "result",
                                        "outcome"}}, "active"}. `on` is the user's switch "Run the simulated conversation
                                        when I approve a message" (data/<shop>/page-settings.json, local; on by default).
                                        With it on, an approve or an edit that went through also answers `run` and the
                                        approved message goes to that lead's simulated customer in the background: the
                                        same code as /api/leads/<id>/advance, one conversation at a time. Nothing is
                                        approved by it: the next timed message and a held reply still wait for the user
    POST /api/simulation/auto-run       save the switch. Body: {"on": true or false}

    POST /api/rules/lead-follow-up      the settings dialog "New lead follow-up": the lead window and the wait after
                                        the shop's last contact. Body: {"window_days": N} and/or
                                        {"wait_after_shop_contact_days": N}, whole numbers inside the limits of
                                        core/leads.py. It changes those two lines of the shop's rules.yaml
                                        (core/content.py save_follow_up), then runs the plan and rewrites state.json,
                                        as a restart of `serve` would. No guardrail can be changed here. No model

    GET  /api/simulation/customers      the Memory page's card "Simulated customers": the customers the simulator plays
                                        and its two settings, from the shop's attitudes.yaml (core/simedit.py view).
                                        Made-up text only, masked
    POST /api/simulation/customers      one change to that file and to nothing else (core/simedit.py save). Body is
                                        exactly one of {"settings": {"leads", "reply_share"}}, {"customer": {...},
                                        "replaces": key or null}, {"remove": key}. Every field is checked; a text with
                                        a phone or an email is refused; the simulator's own loader reads the new text
                                        before it is written. It applies to the next simulation run. No model

A write is answered only when all of these hold (`_write_ok`):
  - the Host header is this server's own address (the same check as every GET);
  - the Origin header, when the browser sends one, is this server's own origin, and Sec-Fetch-Site,
    when sent, is same-origin: a page on another site cannot post here;
  - the body is declared `application/json`, which a cross-site form cannot send without a
    preflight, and no preflight (OPTIONS) is ever answered. No CORS header is ever sent.

It never touches Redshift and sends nothing to a customer: an approved message stays in the ledger.
It reaches a model only when the user saved a key and asks for a draft or tests the key.
On start it runs the plan (core/planner.py), which queues drafts in the local ledger; see `run`.
Later pieces add their endpoints here (send as customer, advance the clock, ask, the API key, ...).
"""
import json
import re
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from core import apikey, approval, ask, autorun, bookings, changes, chat, content, model, simedit, simulator, tags, writer
from core.shop import ROOT, Shop
from core.state import state_path, write_state

_REBUILD = threading.Lock()   # one rebuild of the lead list and the plan at a time
HOST = "127.0.0.1"          # fixed on purpose: the page holds real customer data
DEFAULT_PORT = 8775
WEB_DIR = ROOT / "web"
SERVED_SUFFIXES = (".html", ".js", ".css", ".svg", ".png", ".jpg", ".ico", ".woff2")
MAX_BODY = 16 * 1024        # bytes of a POST body
_MESSAGE_ACTION = re.compile(r"^/api/messages/([1-9]\d{0,11})/(approve|edit|reject|comment)$")
_MESSAGE_WRITE = re.compile(r"^/api/messages/([1-9]\d{0,11})/write$")
_KEY = "/api/key"
_BOOKINGS = "/api/bookings"
_BOOKING_CANCEL = re.compile(r"^/api/bookings/([1-9]\d{0,11})/cancel$")
# Piece 7b; the id is a lead's id from the page. Piece T3 added the last five: the user's answer to a
# "do not contact" tag, and to a reply that waits for approval.
_LEAD_CHAT = re.compile(r"^/api/leads/c([1-9]\d{0,15})/(say|hand-back|advance|clear-status|confirm-stop|not-a-stop|"
                        r"approve-reply|edit-reply|reject-reply)$")
_ASK = "/api/ask"                                   # piece 8
_RESET = "/api/simulation/reset"                    # the page's reset button; the same code as `simulate --reset`
_AUTO_RUN = "/api/simulation/auto-run"              # approve, then the simulated conversation runs: the switch and the runs
_FOLLOW_UP = "/api/rules/lead-follow-up"          # the settings dialog: the two numbers of rules.yaml lead_follow_up
_SIM_CUSTOMERS = "/api/simulation/customers"        # the simulator's customers: the shop's attitudes.yaml, that file only
_PROPOSAL = re.compile(r"^/api/proposals/([1-9]\d{0,11})/(accept|confirm|decline)$")
_CHANGE_UNDO = re.compile(r"^/api/changes/([1-9]\d{0,11})/undo$")      # an applied proposal, put back


class Handler(SimpleHTTPRequestHandler):
    shop: Shop = None
    allowed_hosts = ()

    def _host_ok(self):
        # A page on another site cannot reach this server through a made-up host name.
        return (self.headers.get("Host") or "") in self.allowed_hosts

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        if not self._host_ok():
            return self.send_error(403, "Local use only")
        path = self.path.split("?", 1)[0]
        if path == "/api/state":
            return self._state()
        if path == _KEY:                  # piece 5: only "a key is set" and its last four characters, never the key
            return self._json(200, {"ok": True, **apikey.status(self.shop), "model": model.MODEL})
        if path == "/api/model-log":      # piece 5: what went to the model (tokens and placeholders, no names)
            return self._json(200, {"ok": True, **writer.log_view(self.shop)})
        if path == _ASK + "/topics":      # piece 8: fixed labels and example questions; no data
            return self._json(200, {"ok": True, "topics": ask.topics()})
        if path == _AUTO_RUN:             # the switch, and each lead's background run: lead ids and fixed words, no text
            return self._json(200, {"ok": True, **autorun.view(self.shop)})
        if path == _SIM_CUSTOMERS:        # the simulator's customers: made-up text from the shop's file, masked
            try:
                return self._json(200, {"ok": True, **simedit.view(self.shop)})
            except (simedit.Bad, SystemExit) as err:
                return self._refuse(409, "bad_file", str(err))
        if path.startswith("/api/"):
            return self.send_error(404)
        if path != "/" and not path.endswith(SERVED_SUFFIXES):
            return self.send_error(404)      # notes and anything else in web/ are not served
        return super().do_GET()

    def do_HEAD(self):
        return self.send_error(405)

    def do_OPTIONS(self):
        return self.send_error(405)          # no preflight is answered: nothing here is for another origin

    # ── writes (piece 3b) ──
    def _json(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _refuse(self, status, why, error, detail=None):
        return self._json(status, {"ok": False, "why": why, "error": error, "detail": detail or []})

    def _write_ok(self):
        """None when the request may write, else (status, why, words)."""
        if not self._host_ok():
            return 403, "local_only", "Local use only"
        origin = self.headers.get("Origin")
        if origin is not None and origin not in {f"http://{h}" for h in self.allowed_hosts}:
            return 403, "other_origin", "Local use only"
        if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin"):
            return 403, "other_origin", "Local use only"
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            return 415, "not_json", "Send JSON"
        return None

    def do_POST(self):
        self.close_connection = True         # a refused body is not read, so the connection is not reused
        bad = self._write_ok()
        if bad:
            return self._refuse(*bad)
        path = self.path.split("?", 1)[0]
        found, cancel, write = _MESSAGE_ACTION.match(path), _BOOKING_CANCEL.match(path), _MESSAGE_WRITE.match(path)
        key = path in (_KEY, _KEY + "/test", _KEY + "/remove")
        talk = _LEAD_CHAT.match(path)
        proposal = _PROPOSAL.match(path)
        undo = _CHANGE_UNDO.match(path)
        if not found and not cancel and not write and not key and not talk and not proposal and not undo and path not in (_BOOKINGS, _ASK, _RESET, _AUTO_RUN, _FOLLOW_UP, _SIM_CUSTOMERS):
            return self._refuse(404, "not_found", "No such endpoint")
        try:
            length = int(self.headers.get("Content-Length") or "")
        except ValueError:
            return self._refuse(411, "no_length", "Content-Length is needed")
        if length < 0 or length > MAX_BODY:
            return self._refuse(413, "too_long", "The request is too large")
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            return self._refuse(400, "bad_json", "The request is not valid JSON")
        if key:
            return self._key(path, body)
        if path == _RESET:
            return self._reset(body)
        if path == _AUTO_RUN:
            return self._auto_run(body)
        if path == _FOLLOW_UP:
            return self._follow_up(body)
        if path == _SIM_CUSTOMERS:
            return self._sim_customers(body)
        if write:
            return self._write(int(write.group(1)), body)
        if talk:
            return self._chat(int(talk.group(1)), talk.group(2), body)
        if proposal or undo:
            return self._change(body, proposal, undo)
        if path == _ASK:
            return self._ask(body)
        if not found:
            return self._booking(body, int(cancel.group(1)) if cancel else None)
        if not isinstance(body, dict) or set(body) - {"text", "note"} or any(not isinstance(v, str) for v in body.values()):
            return self._refuse(400, "bad_fields", "Only the text fields `text` and `note` are accepted")
        message_id, action = int(found.group(1)), found.group(2)
        if action == "edit" and "text" not in body:
            return self._refuse(400, "text_required", "The message is empty")
        try:
            result = approval.act(self.shop, message_id, action, text=body.get("text") if action == "edit" else None,
                                  note=body.get("note") if action in ("reject", "comment") else None)
        except approval.Refused as err:
            return self._refuse(err.status, err.why, err.message, err.detail)
        if action in ("approve", "edit"):
            # The approval went through, guardrails included. With the switch on, the message goes to the lead's
            # simulated customer and that conversation runs in the background (core/autorun.py); this answers at once.
            result["run"] = autorun.start(self.shop, int(result["lead_id"][1:]))
        return self._json(200, result)

    # ── the API key and the model (piece 5) ──
    def _key(self, path, body):
        """Save, test or remove the user's API key. The key goes to data/<shop>/api-key and nowhere
        else: it is never logged (this server logs request lines, not bodies) and never sent back."""
        if path == _KEY:
            if not isinstance(body, dict) or set(body) != {"key"} or not isinstance(body["key"], str):
                return self._refuse(400, "bad_fields", "Send the key as the one field `key`")
            try:
                return self._json(200, {"ok": True, **apikey.save(self.shop, body["key"])})
            except apikey.BadKey as err:
                return self._refuse(400, "bad_key", str(err))
        if body != {}:
            return self._refuse(400, "bad_fields", "This takes no fields")
        if path.endswith("/remove"):
            return self._json(200, {"ok": True, **apikey.remove(self.shop)})
        try:
            return self._json(200, {**model.test_key(self.shop), **apikey.status(self.shop)})
        except model.NoKey:
            return self._refuse(409, "no_key", model.NO_KEY)
        except model.Failed as err:
            return self._refuse(502, err.code, err.message)

    def _write(self, message_id, body):
        """The model writes, or rewrites, one waiting draft (core/writer.py). It stays a draft."""
        if body != {}:
            return self._refuse(400, "bad_fields", "This takes no fields")
        try:
            return self._json(200, writer.write_one(self.shop, message_id))
        except writer.Refused as err:
            return self._refuse(err.status, err.why, err.message, err.detail)

    # ── conversations (piece 7b): the user as a customer, and the simulator for one lead. Local rows only ──
    def _chat(self, customer_id, action, body):
        """Nobody is contacted. A typed message is origin `typed`; every reply goes through
        conversation.customer_says and is stored only after the guardrails pass (core/chat.py)."""
        try:
            if action == "say":
                if not isinstance(body, dict) or set(body) != {"text"} or not isinstance(body["text"], str):
                    return self._refuse(400, "bad_fields", "Send the message as the one text field `text`")
                return self._json(200, chat.say(self.shop, customer_id, body["text"]))
            if action in ("edit-reply", "reject-reply"):       # piece T3: the edited reply, or the reason for rejecting it
                if not isinstance(body, dict) or set(body) != {"text"} or not isinstance(body["text"], str) or len(body["text"]) > 1000:
                    return self._refuse(400, "bad_fields", "Send the one text field `text`, at most 1,000 characters")
                return self._json(200, chat.held(self.shop, customer_id, action.split("-")[0], text=body["text"]))
            if body != {}:
                return self._refuse(400, "bad_fields", "This takes no fields")
            if action == "approve-reply":      # piece T3: local rows only; every guardrail runs again before anything is stored
                return self._json(200, chat.held(self.shop, customer_id, "approve"))
            if action in ("confirm-stop", "not-a-stop"):       # piece T3: the user's own answer; a tag alone never suppresses
                return self._json(200, chat.stop(self.shop, customer_id, action == "confirm-stop"))
            if action == "clear-status":       # piece T2: the user's own action on a local row; no model, nobody contacted
                return self._json(200, tags.clear_status(self.shop, customer_id))
            out = (chat.hand_back if action == "hand-back" else chat.advance)(self.shop, customer_id)
            autorun.forget(self.shop, customer_id)      # moved on by hand: the last automatic run's note is out of date
            return self._json(200, out)
        except chat.Refused as err:
            return self._refuse(err.status, err.why, err.message, err.detail)

    # ── the user's answer to a proposal, and the undo of an applied one (core/changes.py). No model, nobody contacted ──
    def _change(self, body, proposal, undo):
        """Accept, confirm or decline a proposal; undo an applied change. core/changes.py writes at most one
        value of one listed shop file, checked by core/settings.py; after a write the lead list and the plan
        are rebuilt, as a restart of `serve` would."""
        action = proposal.group(2) if proposal else "undo"
        if action == "confirm":
            if not isinstance(body, dict) or set(body) != {"seen"} or not isinstance(body["seen"], str) or len(body["seen"]) > 64:
                return self._refuse(400, "bad_fields", "Send the one text field `seen` from the confirmation screen")
        elif body != {}:
            return self._refuse(400, "bad_fields", "This takes no fields")
        try:
            if action == "undo":
                out = changes.undo(self.shop, int(undo.group(1)))
            elif action == "decline":
                out = changes.decline(self.shop, int(proposal.group(1)))
            elif action == "confirm":
                out = changes.confirm(self.shop, int(proposal.group(1)), body["seen"])
            else:
                out = changes.accept(self.shop, int(proposal.group(1)))
        except changes.Refused as err:
            return self._refuse(err.status, err.why, err.message, err.detail)
        if out.get("applied") or out.get("undone"):
            from core import planner
            with _REBUILD:
                planner.run(self.shop, quiet=True)
                state = write_state(self.shop)
            out["in_task"], out["waiting_for_approval"] = state["task"]["in_task"], len(state["queue"])
        return self._json(200, out)

    # ── the Ask panel (piece 8): answers and proposals. It cannot act; a proposal changes nothing by itself ──
    def _ask(self, body):
        try:
            if not isinstance(body, dict) or set(body) != {"question"} or not isinstance(body["question"], str):
                return self._refuse(400, "bad_fields", "Send the question as the one text field `question`")
            answer = ask.ask(self.shop, body["question"])
            answer.pop("answer_tokens", None)        # the page gets the masked answer only
            return self._json(200, answer)
        except ask.Refused as err:
            return self._refuse(err.status, err.why, err.message, err.detail)

    # ── the reset button: the simulation back to its start. Local rows only; no model, nobody contacted ──
    def _reset(self, body):
        """Exactly `simulate --reset`: simulator.reset_counts, which calls Ledger.reset_simulated through
        ledger.session. What the user did is never removed. The answer is counts only."""
        if body != {}:
            return self._refuse(400, "bad_fields", "This takes no fields")
        try:
            with autorun.reset(self.shop):       # refused while a simulated conversation waits or runs
                done = simulator.reset_counts(self.shop)
        except autorun.Busy as err:
            return self._refuse(409, "busy", str(err))
        return self._json(200, {"ok": True, "removed": done["removed"], "kept_user_actions": done["kept_user_actions"]})

    # ── approve, then the simulated conversation runs by itself: the user's switch, and how each run stands ──
    def _auto_run(self, body):
        """The switch is one local file, data/<shop>/page-settings.json (core/autorun.py). No model, no ledger row."""
        if not isinstance(body, dict) or set(body) != {"on"} or type(body["on"]) is not bool:
            return self._refuse(400, "bad_fields", "Send the one field `on`: true or false")
        autorun.set_enabled(self.shop, body["on"])
        return self._json(200, {"ok": True, **autorun.view(self.shop)})

    # ── the simulator's customers: one change to the shop's attitudes.yaml. No ledger row, no model, nobody contacted ──
    def _sim_customers(self, body):
        """core/simedit.py checks every field and writes that one file, or refuses and writes nothing.
        The change applies to the next simulation run; conversations in the ledger are not rewritten."""
        try:
            return self._json(200, {"ok": True, **simedit.save(self.shop, body)})
        except simedit.Bad as err:
            return self._refuse(400, "bad_customers", str(err))

    # ── the settings dialog: the lead window and the wait after the shop's last contact (rules.yaml) ──
    def _follow_up(self, body):
        """Two numbers of the shop's rules.yaml, nothing else. Then the plan runs, as it does when `serve`
        starts: drafts that are now due are queued, a waiting message a rule now holds is withdrawn."""
        if not isinstance(body, dict):
            return self._refuse(400, "bad_fields", "Send window_days or wait_after_shop_contact_days")
        try:
            saved = content.save_follow_up(self.shop, body)
        except content.BadRule as err:
            return self._refuse(400, "bad_rule", str(err))
        from core import planner
        with _REBUILD:
            planner.run(self.shop, quiet=True)
            state = write_state(self.shop)
        return self._json(200, {"ok": True, "lead_follow_up": saved, "in_task": state["task"]["in_task"],
                                "waiting_for_approval": len(state["queue"])})

    # ── bookings (piece 4): local rows only, origin typed; nothing is written to MoeGo ──
    def _booking(self, body, cancel_id):
        try:
            if cancel_id is not None:
                if body != {}:
                    return self._refuse(400, "bad_fields", "Cancelling takes no fields")
                return self._json(200, bookings.cancel(self.shop, cancel_id))
            fields = {"staff_id": int, "day": str, "start_min": int, "service_key": str}
            if (not isinstance(body, dict) or set(body) - set(fields) - {"lead_id"}
                    or any(type(body.get(k)) is not t for k, t in fields.items())):
                return self._refuse(400, "bad_fields", "A booking needs staff_id, day, start_min and service_key; lead_id is optional")
            lead = body.get("lead_id")
            if lead is not None and not (isinstance(lead, str) and re.fullmatch(r"c[1-9]\d{0,15}", lead)):
                return self._refuse(400, "bad_fields", "lead_id is a lead's id from the page, or left out")
            return self._json(200, bookings.book(
                self.shop, body["staff_id"], body["day"], body["start_min"], body["service_key"],
                customer_id=int(lead[1:]) if lead else None, origin="typed", source="test booking, made by you in the page"))
        except bookings.Refused as err:
            return self._refuse(err.status, err.why, err.message, err.detail)

    def _state(self):
        path = state_path(self.shop)
        try:
            stat = path.stat()
            body = path.read_bytes()
        except FileNotFoundError:
            return self.send_error(404, "state.json is missing; restart serve")
        etag = f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            return self.end_headers()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("ETag", etag)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        if "/api/state" not in (args[0] if args and isinstance(args[0], str) else ""):
            super().log_message(fmt, *args)      # the poll is not logged


def make_server(shop: Shop, port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    handler = partial(Handler, directory=str(WEB_DIR))
    Handler.shop = shop
    server = ThreadingHTTPServer((HOST, port), handler)
    actual = server.server_address[1]
    Handler.allowed_hosts = (f"{HOST}:{actual}", f"localhost:{actual}")
    return server


def run(shop: Shop, port: int = DEFAULT_PORT, rebuild: bool = True):
    if rebuild or not state_path(shop).exists():
        # Piece 3a: the plan runs first, so every lead that is due has its draft in the queue. It writes
        # local rows only (data/<shop>/state.sqlite) and sends nothing; running it again changes nothing.
        from core import planner
        planner.run(shop, quiet=True)
        state = write_state(shop, rebuild_leads=False)
        t = state["task"]
        print(f"state.json written: {t['in_task']} leads in the task ({t['worked']} open), {len(state['queue'])} drafts waiting "
              f"for approval, data as of {state['as_of']['utc']} UTC. Nothing is sent.")
    server = make_server(shop, port)
    print(f"Page: http://{HOST}:{server.server_address[1]}/   (local only; Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0
