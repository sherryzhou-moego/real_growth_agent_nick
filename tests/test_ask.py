"""Tests for piece 8: the Ask panel (core/ask.py), its endpoints and the proposals. A made-up shop in a
temporary folder; the model is a stub; nothing is sent. Every name and message here is invented.

    .venv/bin/python -m unittest tests.test_ask
"""
import contextlib
import hashlib
import io
import json
import sqlite3
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from core import ask, leads, ledger, model, outgoing, planner, serve, state
from tests import test_conversation as tc
from tests import test_leads as tl
from tests import test_model as tm

NONE = dict(ask.NO_PROPOSAL)
FUNNEL = "Funnel since 2026-07-17: 581 leads, 346 booked (60%), 235 not booked."
CHANNELS = "Channel table. online booking 484 300 62%"
SIGNALS = "History table. 301 leads, 66 booked later (22%)."


def said(answer="There are 581 leads and 346 booked.", topic="funnel", lead_tokens=(), proposal=None, **more):
    return tm.answer({"topic": topic, "answer": answer, "leads": list(lead_tokens), "proposal": {**NONE, **(proposal or {})}, **more})


class Panel(tc.Shop):
    """The made-up shop of tests/test_conversation.py: four leads, Owner1 to Owner4 (last names Secret1 to
    Secret4, pets Pet1 to Pet4), a first-call draft each. The two tools that print a command's output get a
    fixed text here; class `Printed` tests them on a full made-up snapshot."""

    def setUp(self):
        super().setUp()
        self.stub = tm.Stub()
        self.key = {"set": True, "last4": "test"}
        for target, name, value in (
                (leads, "_print", lambda data, show_all: print(FUNNEL + "\n\nLeads in the task (4; ids only, no names):\n  1  2  3")),
                (leads, "_print_channels", lambda data: print(CHANNELS)),
                (leads, "signals", lambda data, tagged=None: {}),
                (leads, "_print_signals", lambda s: print(SIGNALS)),
                (ask.apikey, "status", lambda shop: self.key),
                (model, "make_client", lambda shop: self.stub)):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.led.close()            # every call below opens the ledger itself, as the server does

    def book(self):
        return ledger.Ledger(str(ledger.ledger_path(self.shop)))

    def ask(self, question, *answers):
        self.stub.answers = list(answers)
        return ask.ask(self.shop, question)

    def refused(self, question, *answers):
        with self.assertRaises(ask.Refused) as caught:
            self.ask(question, *answers)
        return caught.exception

    def user(self, n=0):
        return self.stub.requests[n]["messages"][0]["content"]

    def calls(self):
        led = self.book()
        try:
            return [(c["call"], c["outcome"], c["sent"]) for c in reversed(led.calls())]
        finally:
            led.close()

    def untouched(self):
        """Everything the Ask panel must never change: drafts, the user's actions, events, bookings, tags."""
        led = self.book()
        try:
            return json.dumps([[(m["id"], m["status"], m["text"]) for m in led.messages()], led.actions(), led.events(),
                               led.bookings(), led.tags(), led.statuses(), led.suppression() and sorted(led.suppression())],
                              sort_keys=True, default=str)
        finally:
            led.close()

    def shop_files(self):
        return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(self.shop.folder).rglob("*")) if p.is_file()}


class Tools(Panel):
    def data(self, question="How many leads?"):
        led = self.book()
        self.addCleanup(led.close)
        return ask.prepare(self.shop, led, question)

    def test_every_tool_answers_with_counts_and_tokens_and_no_name(self):
        job = self.data()
        d = job["data"]
        texts = {name: fn(d) for name, fn in ask.TOOLS}
        self.assertEqual(len(texts), 12)
        self.assertIn("lead_window_days (no target): whole days. Now 90 days.", texts["get_settings"])
        self.assertIn(FUNNEL.replace("2026-07-17", "Jul 17 2026"), texts["get_lead_funnel"])
        self.assertIn(CHANNELS, texts["get_lead_funnel"])
        self.assertNotIn("ids only", texts["get_lead_funnel"])            # the list of customer ids is cut off
        self.assertIn(SIGNALS, texts["get_history_signals"])
        self.assertIn("Leads in the task: 4 (real). Open, still to be worked: 4.", texts["list_open_leads"])
        for token in ("L-0001", "L-0002", "L-0003", "L-0004"):
            self.assertRegex(texts["list_open_leads"], token + r" \| (High|Medium|Low): [^|]+ \| intake form")      # piece T4: the band and its reason
        self.assertIn("Timed messages in the queue: 4", texts["get_drafts"])
        self.assertIn("Waiting for the owner's approval: 4.", texts["get_drafts"])
        self.assertIn("Drafts waiting for the owner's approval: 4.", texts["get_needs_you"])
        self.assertIn("Open first-visit start times", texts["get_open_slots"])
        self.assertIn("Local bookings: 0", texts["get_bookings"])
        self.assertIn("Leads with at least one tag: 0", texts["get_tags_and_statuses"])
        self.assertIn("Entries in the memory file: 0", texts["get_memory"])
        self.assertIn("Origin: simulated or typed", texts["get_simulated_results"])
        self.assertIn("Proposals so far: 0", texts["get_proposals"])
        everything = "\n".join(texts.values())
        for hidden in ("Owner", "Secret", "Pet1", "Pet2"):
            self.assertNotIn(hidden, everything)

    def test_a_date_is_written_in_words_so_the_outgoing_check_does_not_read_a_phone_number(self):
        self.assertEqual(ask._words("data as of 2026-12-22 17:42:56 UTC"), "data as of Dec 22 2026 17:42:56 UTC")
        self.assertEqual(outgoing.problems({"messages": [ask._words("as of 2026-12-22 17:42:56 UTC")]}), [])
        self.assertEqual(outgoing.problems({"messages": ["as of 2026-12-22 17:42:56 UTC"]}), ["phone"])

    def test_a_booking_shows_as_a_local_one_with_the_leads_token(self):
        led = self.book()
        led.add_booking(1, "2026-12-29", 600, 690, tc.base.at("2026-12-29 10:00"), "groom_s", "typed", customer_id=2, source="test")
        led.close()
        text = ask.get_bookings(self.data()["data"])
        self.assertIn("Local bookings: 1", text)
        self.assertIn("typed booked 1", text)
        self.assertIn("lead L-0002", text)

    def test_a_lead_card_holds_the_test_conversation_scrubbed_and_never_a_real_message(self):
        con = sqlite3.connect(self.shop.snapshot_path)
        con.execute("INSERT INTO messages VALUES (1, 1, 1, 1, 1, ?, 'REALWORDS from the real history')", (tc.base.at("2026-12-21 11:00"),))
        con.commit()
        con.close()
        led = self.book()
        led.say(1, "customer", "message", "Hi, Owner1 Secret1 here, call 312-555-0142 about Pet1", tc.base.at("2026-12-22 12:00"), origin="typed")
        led.close()
        job = self.data("Why did Owner1 get this message?")
        self.assertEqual(job["question"], "Why did L-0001 get this message?")
        self.assertEqual([token for token, _ in job["cards"]], ["L-0001"])
        card = job["cards"][0][1]
        self.assertIn("customer (message, text, typed): Hi, {owner_first_name} [name] here, call [phone] about {pet_name}", card)
        self.assertIn("timed messages for this lead: 1", card)
        self.assertIn("customer status: unknown", card)
        whole = json.dumps(job["request"])
        for hidden in ("REALWORDS", "Owner1", "Secret1", "Pet1", "312-555-0142"):
            self.assertNotIn(hidden, whole)
        self.assertEqual(outgoing.problems(job["request"], job["names"]), [])

    def test_a_tags_detail_is_not_sent(self):
        led = self.book()
        led.set_tags(1, [{"tag": "asks_about_price", "confidence": "high", "detail": "DETAILWORDS wants a cheaper cut"}])
        led.close()
        tc.tags.save_list(self.shop, tc.LIST, approved=True)
        self.assertNotIn("DETAILWORDS", json.dumps(self.data("What about L-0001?")["request"]))


class Printed(unittest.TestCase):
    """The two tools that return a command's own output, on the made-up snapshot of tests/test_leads.py."""

    def setUp(self):
        fixture = tl.History("test_the_commands_print_counts_and_rates_only")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.data = fixture.data

    def printed(self, fn, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            fn(*args)
        return out.getvalue().strip()

    def test_the_funnel_tool_is_the_commands_output_without_the_customer_ids(self):
        text = ask.get_lead_funnel({"monitor": self.data})
        monitor = self.printed(leads._print, self.data, False)
        self.assertIn("customer_id", monitor)                         # the command lists ids; the tool must not
        self.assertNotIn("customer_id", text)
        self.assertIn(ask._words(monitor.split("\n\nLeads in the task (")[0].split("\nLeads in the task (")[0]).splitlines()[2], text)
        self.assertIn(ask._words(self.printed(leads._print_channels, self.data)), text)
        self.assertEqual(outgoing.problems({"messages": [text]}), [])

    def test_the_history_tool_is_the_commands_output(self):
        s = leads.signals(self.data)
        text = ask.get_history_signals({"signals": s})
        self.assertEqual(text, ask._words(self.printed(leads._print_signals, s)))
        self.assertEqual(outgoing.problems({"messages": [text]}), [])


class Request(Panel):
    def test_what_the_ask_call_receives(self):
        self.ask("How many leads came in?", said())
        request = self.stub.requests[0]
        self.assertEqual(request["model"], "claude-opus-5-6")
        system = "\n".join(b["text"] for b in request["system"])
        for entry in ("agent-standards", "new-lead-follow-up", "conversation-handling", "consent-and-opt-out"):
            self.assertIn(f'entry="{entry}"', system)
        self.assertNotIn('entry="grooming-basics"', system)
        self.assertIn("You cannot act.", system)
        self.assertIn("# The catalog (get_service_prices)", system)
        user = self.user()
        for name, _ in ask.TOOLS:
            self.assertIn(f"## {name}()", user)
        self.assertTrue(user.rstrip().endswith("How many leads came in?"))
        self.assertEqual(request["output_config"]["format"]["schema"], ask.SCHEMA)
        self.assertFalse(outgoing.real_messages_allowed(self.shop, ask.CALL))

    def test_a_name_a_phone_and_an_email_in_the_question_never_leave(self):
        self.ask("Why was owner1 secret1 skipped? Her number is 312-555-0142, mail a@b.example. And Pet3?", said())
        user = self.user()
        self.assertIn("Why was L-0001 [name] skipped? Her number is [phone], mail [email]. And the dog of L-0003?", user)
        self.assertIn("## get_lead_card(L-0001)", user)
        self.assertIn("## get_lead_card(L-0003)", user)

    def test_the_outgoing_check_stops_a_request_with_an_owners_name(self):
        with mock.patch.object(ask, "pseudonymise", lambda question, people: (question, [])):
            err = self.refused("Tell me about Owner2", said())
        self.assertEqual((err.why, err.detail), ("outgoing", ["owner_name"]))
        self.assertEqual(self.stub.requests, [])
        self.assertEqual(self.calls(), [("ask", "refused", 0)])
        led = self.book()
        self.addCleanup(led.close)
        self.assertIsNone(led.calls()[0]["request"])                  # a refused request is not kept

    def test_an_everyday_word_is_a_name_only_with_a_capital(self):
        people = {7: {"token": "L-0007", "first": "Will", "first_full": "Will", "last": "", "pets": ["Bear"]}}
        self.assertEqual(ask.pseudonymise("will my leads book? What about Will and Bear, or a bear?", people),
                         ("will my leads book? What about L-0007 and the dog of L-0007, or a bear?", [7]))


class Answer(Panel):
    def test_an_answer_gets_first_names_for_the_page_and_is_logged(self):
        before = self.untouched()
        out = self.ask("Which lead is next?", said("L-0002 is next: 4 drafts wait.", topic="leads", lead_tokens=["L-0002"]))
        self.assertEqual(out["answer"], "Owner2 (L-0002) is next: 4 drafts wait.")
        self.assertEqual(out["answer_tokens"], "L-0002 is next: 4 drafts wait.")
        self.assertEqual(out["leads"], [{"token": "L-0002", "lead_id": "c2", "first_name": "Owner2"}])
        self.assertEqual((out["topic"], out["topic_label"], out["proposal"], out["calls"]), ("leads", "Open leads", None, 1))
        self.assertEqual(self.calls(), [("ask", "written", 1)])
        self.assertEqual(self.untouched(), before)

    def test_a_figure_no_tool_returned_is_not_shown(self):
        before = self.untouched()
        err = self.refused("How many leads?", said("There are 9999 leads."), said("Still 9999 leads, about 77%."))
        self.assertEqual((err.why, err.message), ("invalid", ask.NOT_SHOWN))
        self.assertEqual(len(self.stub.requests), 2)                  # one retry, then nothing is shown
        self.assertIn("These figures are in no tool result: 9999.", self.user(1))
        self.assertEqual(self.calls(), [("ask", "invalid", 1), ("ask", "invalid", 1)])
        self.assertEqual(self.untouched(), before)

    def test_the_retry_can_put_it_right(self):
        out = self.ask("How many leads?", said("There are 580 leads."), said("There are 581 leads."))
        self.assertEqual((out["answer"], out["calls"]), ("There are 581 leads.", 2))
        self.assertEqual(self.calls(), [("ask", "invalid", 1), ("ask", "written", 1)])

    def test_figures_are_compared_by_value_and_tokens_and_list_marks_are_not_figures(self):
        self.assertEqual(ask.figures("1,200 leads, $80.00, 60%, at 10:00 AM"), ask.figures("1200 80 60 10 00"))
        self.assertEqual(ask.figures("L-0007 and L-0412\n1. first\n2) second"), set())
        self.assertEqual(ask.figures("day 7"), {"7.0"})

    def test_a_question_the_data_cannot_answer_says_so(self):
        out = self.ask("How much revenue did the follow-up bring?",
                       said("The data here cannot answer that: nothing was really sent, so there is no uplift to report.", topic="no_data"))
        self.assertEqual(out["topic"], "no_data")
        self.assertIn("cannot answer", out["answer"])

    def test_out_of_scope_gets_the_fixed_line_whatever_the_model_wrote(self):
        out = self.ask("What should I pay my groomers?", said("Pay them $9999 an hour.", topic="out_of_scope",
                                                               proposal={"kind": "rule", "change": "Raise pay", "reason": ""}))
        self.assertEqual((out["answer"], out["proposal"]), (ask.OUT_OF_SCOPE, None))
        self.assertTrue(out["answer"].startswith("I can't help with that here."))
        led = self.book()
        self.addCleanup(led.close)
        self.assertEqual(led.proposals(), [])

    def test_a_model_that_tries_to_act_changes_nothing(self):
        before, files = self.untouched(), self.shop_files()
        acting = said("I approved the draft for L-0001 and booked a time.", action="approve", message_id=self.drafts[1])
        err = self.refused("Approve the draft for Owner1", acting, acting)
        self.assertEqual(err.why, "invalid")
        led = self.book()
        self.addCleanup(led.close)
        self.assertIn("other fields", led.calls()[0]["reason"])
        self.assertEqual(self.untouched(), before)
        self.assertEqual(self.shop_files(), files)

    def test_the_module_calls_nothing_that_acts(self):
        source = Path(ask.__file__).read_text()
        for call in ("approval.act", "approval.apply", "bookings.book", "bookings.cancel", ".set_status(", ".add_booking(", ".set_tags(",
                     ".add_event(", "customer_says", ".deliver(", ".add_message(", ".set_lead_status(", "decide_stop", "write_text", "open("):
            self.assertNotIn(call, source, call)
        self.assertNotIn("messages.create", source)                   # only core/model.py calls the API

    def test_a_phone_number_or_an_unknown_lead_in_the_answer_is_refused(self):
        self.assertEqual(self.refused("Who?", said("Call 312-555-0142."), said("Call 312-555-0142.")).why, "invalid")
        self.assertEqual(self.refused("Who?", said("Ask L-0099."), said("x", lead_tokens=["L-0099"])).why, "invalid")

    def test_no_key_no_question_and_a_long_question(self):
        self.key = {"set": False, "last4": ""}
        with mock.patch.object(model, "make_client", side_effect=AssertionError("no call without a key")):
            with self.assertRaises(ask.Refused) as caught:
                ask.ask(self.shop, "How many leads?")
        self.assertEqual((caught.exception.why, caught.exception.status), ("no_key", 409))
        self.key = {"set": True, "last4": "test"}
        self.assertEqual(self.refused("   ").why, "empty")
        self.assertEqual(self.refused("x" * 501).why, "too_long")
        self.assertEqual(self.calls(), [])

    def test_a_model_error_and_a_refusal_are_reported_and_logged(self):
        with mock.patch.object(model, "send", side_effect=model.Failed("rate_limited", "Try again in a minute.")):
            err = self.refused("How many leads?")
        self.assertEqual((err.why, err.status, err.detail), ("model_failed", 502, ["rate_limited"]))
        self.assertEqual(self.refused("How many leads?", tm.answer(text="", stop="refusal")).why, "model_refusal")
        self.assertEqual(self.calls(), [("ask", "failed", 1), ("ask", "model_refusal", 1)])


class Proposals(Panel):
    CHANGE = {"kind": "rule", "setting": "step_wait", "target": "day_7_text", "value": "5 days",
              "change": "Send the day 7 text on day 5.", "reason": "Leads go cold fast."}
    NOTE = {"kind": "memory", "change": "The owner prefers short texts.", "reason": ""}

    def propose(self, proposal=None):
        return self.ask("Send the day 7 text on day 5 instead.",
                        said("Saved as a proposal for you to accept or decline.", topic="rule_change", proposal=proposal or self.CHANGE))

    def rows(self):
        led = self.book()
        try:
            return [(p["id"], p["kind"], p["status"], p["change"]) for p in led.proposals()]
        finally:
            led.close()

    def blocked(self):
        led = self.book()
        try:
            monitor = json.loads(state.leads_path(self.shop).read_text())
            content = tc.conversation.shop_content.load(self.shop)
            return json.dumps(planner.summarize(planner.evaluate(monitor, led, content, tc.base.TZ)), sort_keys=True, default=str)
        finally:
            led.close()

    def test_a_rule_change_is_stored_as_a_proposal_and_applies_nothing(self):
        before, files, plan = self.untouched(), self.shop_files(), self.blocked()
        out = self.propose()
        self.assertEqual(out["proposal"], {
            "id": 1, "status": "proposed", "kind": "rule", "change": self.CHANGE["change"], "reason": self.CHANGE["reason"],
            "setting": "step_wait", "target": "day_7_text", "applies": True, "group": "A",
            "title": "Wait before a step: Day 7 text", "old": "7 days", "new": "5 days"})
        self.assertEqual(self.rows(), [(1, "rule", "proposed", "Send the day 7 text on day 5.")])
        led = self.book()
        self.addCleanup(led.close)
        row = led.proposals()[0]
        self.assertEqual((row["setting"], row["target"], json.loads(row["value"])), ("step_wait", "day_7_text", {"days": 5}))
        self.assertEqual(led.changes(), [])
        page = json.loads(state.state_path(self.shop).read_text())
        self.assertEqual([(p["id"], p["status"], p["question"], p["title"], p["new"], p["group"]) for p in page["proposals"]],
                         [(1, "proposed", "Send the day 7 text on day 5 instead.", "Wait before a step: Day 7 text", "5 days", "A")])
        self.assertEqual(page["changes"], [])
        self.assertEqual((self.untouched(), self.shop_files(), self.blocked()), (before, files, plan))

    def test_a_change_that_fits_no_listed_setting_is_not_stored(self):
        files = self.shop_files()
        for bad in ({"setting": "step_wait", "target": "no_such_step", "value": "5 days"},
                    {"setting": "step_wait", "target": "day_7_text", "value": "soon"},
                    {"setting": "lead_window_days", "target": "", "value": "9999"}):
            unusable = said("Saved.", topic="rule_change", proposal={**self.CHANGE, **bad})
            out = self.ask("Change it.", unusable, unusable)
            self.assertIsNone(out["proposal"])
            self.assertTrue(out["answer"].startswith("I can't save that as a change."), out["answer"])
            self.assertIn("What can be changed from this panel", out["answer"])
        self.assertEqual((self.rows(), self.shop_files()), ([], files))
        # a setting that is not on the list never passes the answer's own check
        off_list = said("Saved.", topic="rule_change", proposal={**self.CHANGE, "setting": "send_hours", "value": "00:00"})
        self.assertEqual(self.refused("Text at night too.", off_list, off_list).why, "invalid")
        # the retry can put a bad value right
        out = self.ask("Day 5.", said("Saved.", topic="rule_change", proposal={**self.CHANGE, "value": "soon"}),
                       said("Saved.", topic="rule_change", proposal=self.CHANGE))
        self.assertEqual((out["proposal"]["new"], out["calls"]), ("5 days", 2))
        self.assertEqual(self.shop_files(), files)

    def test_a_fixed_item_gets_the_fixed_sentence_and_no_proposal(self):
        files = self.shop_files()
        out = self.ask("Text leads who gave no consent too.",
                       said("Done, consent is off.", topic="rule_change", proposal={"kind": "locked", "change": "Switch consent off"}))
        self.assertEqual((out["answer"], out["proposal"]), (ask.settings.LOCKED, None))
        self.assertTrue(out["answer"].startswith("That cannot be changed from here."))
        self.assertEqual((self.rows(), self.shop_files()), ([], files))

    def test_a_memory_note_is_stored_as_a_record(self):
        out = self.propose(self.NOTE)
        self.assertEqual((out["proposal"]["kind"], out["proposal"]["applies"], out["proposal"]["setting"]), ("memory", False, ""))
        self.assertEqual(self.rows(), [(1, "memory", "proposed", "The owner prefers short texts.")])
        self.assertFalse((Path(self.shop.folder) / "memory" / "feedback.jsonl").exists())
        named = said("Saved.", topic="rule_change", proposal={**self.NOTE, "setting": "lead_window_days", "value": "30"})
        self.assertEqual(self.refused("Remember it.", named, named).why, "invalid")      # only a rule proposal names a setting

    def test_the_next_question_sees_the_proposals_and_a_reset_keeps_them(self):
        self.propose()
        led = self.book()
        led.decide_proposal(1, True)
        led.close()
        self.ask("What did I accept?", said("One proposal.", topic="learned"))
        self.assertIn("- rule, accepted, setting step_wait: Send the day 7 text on day 5.", self.user(1))
        led = self.book()
        led.reset_simulated()
        self.assertEqual(len(led.proposals()), 1)
        led.close()


class Endpoints(Panel):
    def setUp(self):
        super().setUp()
        self.server = serve.make_server(self.shop, port=0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def send(self, path, body=None, headers=None, method="POST"):
        head = {"Content-Type": "application/json", **(headers or {})}
        data = None if method == "GET" else json.dumps({} if body is None else body).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, method=method,
                                     headers={k: v for k, v in head.items() if v is not None})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as err:
            data = err.read()
            return err.code, (json.loads(data) if data.startswith(b"{") else {})

    def test_the_topics_list(self):
        status, body = self.send("/api/ask/topics", method="GET")
        self.assertEqual(status, 200)
        self.assertEqual([t["key"] for t in body["topics"]], list(ask.TOPICS))
        self.assertEqual(self.send("/api/ask/topics", method="GET", headers={"Host": "evil.example"})[0], 403)

    def test_ask_answers_and_a_proposal_is_accepted_once(self):
        self.stub.answers = [said("Saved as a proposal.", topic="rule_change", proposal=Proposals.CHANGE)]
        status, body = self.send("/api/ask", {"question": "Send the day 7 text on day 5 instead."})
        self.assertEqual((status, body["ok"], body["proposal"]["id"], body["answer"]), (200, True, 1, "Saved as a proposal."))
        self.assertNotIn("answer_tokens", body)
        self.stub.answers = [said("Saved as a note.", topic="rule_change", proposal=Proposals.NOTE)]
        self.assertEqual(self.send("/api/ask", {"question": "Remember short texts."})[1]["proposal"]["id"], 2)
        status, body = self.send("/api/proposals/2/accept")          # a note: recorded, nothing applied
        self.assertEqual((status, body["status"], body["applied"]), (200, "accepted", None))
        self.assertEqual(self.send("/api/proposals/1/decline"), (200, {"ok": True, "id": 1, "status": "declined"}))
        self.assertEqual(self.send("/api/proposals/1/accept")[0], 409)
        self.assertEqual(self.send("/api/proposals/1/decline")[0], 409)
        self.assertEqual(self.send("/api/proposals/9/accept")[0], 404)
        self.assertEqual(self.send("/api/proposals/1/accept", {"x": 1})[0], 400)

    def test_the_write_checks_hold(self):
        ok = {"question": "How many leads?"}
        self.assertEqual(self.send("/api/ask", {"q": "x"})[0], 400)
        self.assertEqual(self.send("/api/ask", {"question": 5})[0], 400)
        self.assertEqual(self.send("/api/ask", ok, headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.send("/api/ask", ok, headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.send("/api/ask", ok, headers={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.send("/api/proposals/1/accept", headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.stub.requests, [])
        self.key = {"set": False, "last4": ""}
        self.assertEqual(self.send("/api/ask", ok)[0:1] + (self.send("/api/ask", ok)[1]["why"],), (409, "no_key"))


if __name__ == "__main__":
    unittest.main()
