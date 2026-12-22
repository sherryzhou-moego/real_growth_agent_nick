"""Tests for piece 7b: conversations from the page (core/chat.py), their three endpoints, and what
state.json gives the page. A made-up shop in a temporary folder; the model is a stub; nothing is sent.

    .venv/bin/python -m unittest tests.test_chat
"""
import json
import threading
import urllib.error
import urllib.request
from unittest import mock

from core import chat, conversation, ledger, serve, simulator, state
from tests import test_conversation as tc
from tests import test_model as tm


class Page(tc.Shop):
    """The made-up shop of tests/test_conversation.py, used the way the server uses it: every call opens
    the ledger itself. `self.model(...)` sets what the stub model answers; a key counts as saved."""

    def setUp(self):
        super().setUp()
        self.stub = tm.Stub()
        self.key = {"set": True, "last4": "test"}
        real_open = conversation.open_ctx
        for target, name, value in (
                (chat.apikey, "status", lambda shop: self.key),
                (chat.conversation, "open_ctx", lambda shop, led, client=None, after_message=None:
                    real_open(shop, led, client=self.stub, after_message=after_message)),
                (simulator, "_write", lambda ctx, mid: None)):          # writing a draft is piece 5's
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def model(self, *answers):
        self.stub.answers = list(answers)

    def page(self):
        return json.loads(state.state_path(self.shop).read_text())

    def lead(self, cid):
        return next(l for l in self.page()["leads"] if l["customer_id"] == cid)

    def rows(self, cid):
        return [(r["sender"], r["kind"], r["origin"]) for r in self.led.conversation(cid)]

    def refused(self, call, *args):
        with self.assertRaises(chat.Refused) as caught:
            call(self.shop, *args)
        return caught.exception


class Typed(Page):
    def test_a_typed_message_gets_a_reply_and_every_row_is_typed(self):
        self.model(tc.reply())
        out = chat.say(self.shop, 1, "  How much is a   haircut? ")
        self.assertEqual((out["ok"], out["result"], out["status"], out["paused"]), (True, "open", "open", True))
        self.assertEqual(self.rows(1), [("customer", "message", "typed"), ("agent", "reply", "typed")])
        self.assertEqual(self.led.conversation(1)[0]["text"], "How much is a haircut?")
        self.assertEqual(self.led.talk(1)["origin"], "typed")
        self.assertEqual(len(self.stub.requests), 1)                    # no tag list: the reply call only

    def test_the_page_gets_the_chat_with_names_filled_and_the_real_counts_do_not_move(self):
        state.write_state(self.shop, rebuild_leads=False)
        before = self.page()
        self.model(tc.reply(text="Hi {owner_first_name}, about how much does {pet_name} weigh?"))
        chat.say(self.shop, 1, "Hello, my number is 312-555-0142 and my mail is owner@example.com")
        after, lead = self.page(), self.lead(1)
        self.assertEqual([(c["sender"], c["origin"]) for c in lead["chat"]], [("customer", "typed"), ("agent", "typed")])
        self.assertEqual(lead["chat"][1]["text"], "Hi Owner1, about how much does Pet1 weigh?")
        self.assertNotIn("0142", lead["chat"][0]["text"])
        self.assertNotIn("@", lead["chat"][0]["text"])
        self.assertNotIn("Secret", json.dumps(after))                   # no last name reaches the page
        self.assertEqual(lead["talk"], {"status": "open", "outcome": "", "outcome_label": "", "paused": True, "simulated": False,
                                        "attitude": "", "turns": 1})
        self.assertEqual((lead["state"], lead["shown_state"], lead["shown_state_origin"]), ("not_contacted", "replied_not_booked", "typed"))
        for key in ("funnel", "task"):                                  # real rows only
            self.assertEqual(after[key], before[key])
        self.assertEqual(after["simulated"]["chat_messages"], {"typed": 2})
        self.assertEqual(after["simulated"]["conversations"], {"open": 1})

    def test_a_staff_placeholder_is_shown_as_a_first_name(self):
        ctx = conversation.open_ctx(self.shop, self.led)
        self.addCleanup(ctx.con.close)
        key, name = next((k, ctx.inp.staff[sid]["first_name"]) for sid, k in conversation.groomer_names(ctx.inp).items())
        self.led.say(1, "agent", "reply", "{" + key + "} can see {pet_name}.", self.led.clock(1, ctx.as_of()))
        state.write_state(self.shop, rebuild_leads=False)
        self.assertEqual(self.lead(1)["chat"][0]["text"], f"{name} can see Pet1.")

    def test_an_approved_message_is_delivered_before_the_customer_writes(self):
        self.led.act(self.drafts[1], "approve")
        self.model(tc.reply())
        chat.say(self.shop, 1, "Hi, I got your message")
        self.assertEqual(self.rows(1), [("agent", "timed", "simulated"), ("customer", "message", "typed"), ("agent", "reply", "typed")])
        self.assertEqual(self.led.message(self.drafts[1])["status"], "delivered")
        self.assertEqual(self.led.message(self.drafts[2])["status"], "draft")          # another lead's draft is not touched

    def test_a_draft_is_never_approved_by_typing(self):
        self.model(tc.reply())
        chat.say(self.shop, 1, "Hello?")
        self.assertEqual(self.led.actions(), [])
        self.assertNotEqual(self.led.message(self.drafts[1])["status"], "approved")

    def test_a_reply_that_fails_the_price_guardrail_is_not_stored(self):
        self.model(*[tc.reply(text="A haircut is $3 today, a special price.")] * conversation.MAX_CALLS)
        out = chat.say(self.shop, 1, "How much?")
        self.assertEqual(out["outcome"], "handed_off")
        self.assertFalse(any("$3" in r["text"] for r in self.led.conversation(1)))

    def test_what_is_refused(self):
        self.assertEqual(self.refused(chat.say, 1, "   ").why, "text_required")
        self.assertEqual(self.refused(chat.say, 1, "x" * (chat.MAX_TEXT + 1)).why, "too_long")
        self.assertEqual(self.refused(chat.say, 1, None).why, "text_required")
        err = self.refused(chat.say, 99, "Hello")
        self.assertEqual((err.why, err.status), ("not_found", 404))
        self.led.set_talk(2, origin="typed", status="ended", outcome="booked")
        err = self.refused(chat.say, 2, "Hello again")
        self.assertEqual((err.why, err.status), ("ended", 409))
        self.assertEqual(self.led.conversation(1) + self.led.conversation(2), [])
        self.assertEqual(self.stub.requests, [])

    def test_without_a_key_nothing_is_logged_but_a_stop_word_still_works(self):
        self.key = {"set": False, "last4": ""}
        err = self.refused(chat.say, 1, "How much is a haircut?")
        self.assertEqual((err.why, err.status), ("no_key", 409))
        self.assertEqual(self.led.conversation(1), [])
        out = chat.say(self.shop, 1, "STOP")
        self.assertEqual(out["outcome"], "opted_out")
        self.assertEqual(self.rows(1), [("customer", "message", "typed"), ("system", "system", "typed")])
        self.assertEqual(self.led.suppression(), {1: {"typed"}})         # inside the simulation only, never a real opt-out
        self.assertEqual(self.stub.requests, [])

    def test_one_request_at_a_time_for_a_lead(self):
        chat._BUSY.add(1)
        self.addCleanup(chat._BUSY.discard, 1)
        err = self.refused(chat.say, 1, "Hello")
        self.assertEqual((err.why, err.status), ("busy", 409))
        self.model(tc.reply())
        self.assertTrue(chat.say(self.shop, 2, "Hello")["ok"])           # another lead is free
        self.assertNotIn(2, chat._BUSY)

    def test_a_model_that_cannot_be_used_is_reported(self):
        with mock.patch.object(conversation, "agent_turn", side_effect=conversation.Stop("The key cannot use this model.")):
            err = self.refused(chat.say, 1, "Hello")
        self.assertEqual((err.why, err.status, err.message), ("model", 502, "The key cannot use this model."))
        self.assertNotIn(1, chat._BUSY)


class PauseAndHandBack(Page):
    def persona(self, cid, **changes):
        self.led.set_talk(cid, persona=json.dumps({**tc.PERSONA, **changes}))

    def test_typing_pauses_the_simulator_for_that_lead_only(self):
        self.persona(1)
        self.persona(2)
        self.model(tc.reply())
        chat.say(self.shop, 1, "Hi, it is really me")
        self.assertEqual((self.led.talk(1)["paused"], self.led.talk(2)["paused"]), (1, 0))
        self.assertEqual(self.lead(1)["talk"]["simulated"], True)
        calls = len(self.stub.requests)
        ctx = conversation.open_ctx(self.shop, self.led, client=self.stub)
        self.addCleanup(ctx.con.close)
        self.assertEqual(simulator.play(ctx, 1), "paused")
        self.assertEqual(len(self.stub.requests), calls)                 # the simulator said nothing
        err = self.refused(chat.advance, 1)
        self.assertEqual((err.why, err.status), ("paused", 409))
        self.assertEqual(self.rows(1), [("customer", "message", "typed"), ("agent", "reply", "typed")])

    def test_hand_back_lets_the_simulated_customer_answer(self):
        self.persona(1)
        self.model(tc.reply())
        chat.say(self.shop, 1, "Hi, how much is a haircut?")
        self.model(tc.customer("He is about 18 lbs."), tc.reply(text="Thanks. A small groom it is."), tc.customer("", action="silent"))
        out = chat.hand_back(self.shop, 1)
        self.assertEqual((out["ok"], out["paused"]), (True, False))
        self.assertEqual(self.led.talk(1)["paused"], 0)
        self.assertEqual(self.rows(1)[:4], [("customer", "message", "typed"), ("agent", "reply", "typed"),
                                            ("customer", "message", "simulated"), ("agent", "reply", "simulated")])
        self.assertEqual(self.page()["simulated"]["chat_messages"], {"typed": 2, "simulated": len(self.rows(1)) - 2})

    def test_hand_back_and_advance_need_a_simulated_customer(self):
        self.persona(1)
        for call in (chat.hand_back, chat.advance):
            err = self.refused(call, 2)
            self.assertEqual((err.why, err.status), ("no_simulator", 409))
        self.assertIsNone(self.led.talk(2))
        self.key = {"set": False, "last4": ""}
        self.assertEqual(self.refused(chat.advance, 1).why, "no_key")

    def test_advance_stops_at_a_draft_and_never_approves_it(self):
        out = chat.advance(self.shop, 1)                                 # no run yet: the simulated customers are picked now
        self.assertEqual(out["result"], "waiting_for_approval")
        self.assertEqual(len([t for t in self.led.talks() if t["persona"]]), 4)
        self.assertEqual(self.page()["simulated"]["simulated_customers"], 4)
        self.assertEqual(self.led.actions(), [])
        self.assertEqual(self.led.message(self.drafts[1])["status"], "draft")
        self.assertEqual(self.stub.requests, [])

    def test_advance_delivers_an_approved_message_and_the_conversation_runs(self):
        self.persona(1)
        self.led.act(self.drafts[1], "approve")
        self.model(tc.customer("Hi! How much for a small poodle?"), tc.reply(action="mark_declined", text="No problem. Take care."))
        out = chat.advance(self.shop, 1)
        self.assertEqual((out["status"], out["outcome"]), ("ended", "declined"))
        self.assertEqual(self.rows(1), [("agent", "timed", "simulated"), ("customer", "message", "simulated"), ("agent", "reply", "simulated")])
        lead = self.lead(1)
        self.assertEqual((lead["talk"]["outcome_label"], lead["talk"]["attitude"]), ("Not interested", "Books quickly"))
        self.assertEqual(lead["chat"][0]["kind"], "timed")
        self.assertEqual(self.page()["task"]["by_state"]["not_contacted"], 4)          # the real count stays

    def test_reset_clears_the_pause_and_typed_rows(self):
        self.model(tc.reply())
        chat.say(self.shop, 1, "Hello")
        self.led.reset_simulated()
        self.assertEqual((self.led.talk(1), self.led.conversation(1)), (None, []))

    def test_an_older_ledger_gets_the_paused_column(self):
        led = ledger.Ledger()
        led.con.execute("ALTER TABLE conversations DROP COLUMN paused")
        led._migrate()
        led.set_talk(1, paused=1)
        self.assertEqual(led.talk(1)["paused"], 1)


class Endpoints(Page):
    def setUp(self):
        super().setUp()
        self.server = serve.make_server(self.shop, port=0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def post(self, path, body=None, headers=None):
        head = {"Content-Type": "application/json", **(headers or {})}
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=json.dumps({} if body is None else body).encode(),
                                     method="POST", headers={k: v for k, v in head.items() if v is not None})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as err:
            data = err.read()
            return err.code, (json.loads(data) if data.startswith(b"{") else {})

    def test_say_answers_and_the_state_file_follows(self):
        self.model(tc.reply())
        status, body = self.post("/api/leads/c1/say", {"text": "How much is a haircut?"})
        self.assertEqual((status, body["ok"], body["result"], body["paused"]), (200, True, "open", True))
        self.assertEqual([c["origin"] for c in self.lead(1)["chat"]], ["typed", "typed"])

    def test_the_write_checks_of_the_other_endpoints_hold(self):
        for path in ("/api/leads/c1/say", "/api/leads/c1/hand-back", "/api/leads/c1/advance"):
            self.assertEqual(self.post(path, {"text": "Hi"}, {"Host": "evil.example"})[0], 403)
            self.assertEqual(self.post(path, {"text": "Hi"}, {"Origin": "http://evil.example"})[0], 403)
            self.assertEqual(self.post(path, {"text": "Hi"}, {"Sec-Fetch-Site": "cross-site"})[0], 403)
            self.assertEqual(self.post(path, {"text": "Hi"}, {"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.led.talks(), [])
        self.assertEqual(self.stub.requests, [])

    def test_bad_bodies_and_unknown_leads(self):
        for body in ({}, {"text": 5}, {"text": "Hi", "origin": "real"}, ["Hi"]):
            status, answer = self.post("/api/leads/c1/say", body)
            self.assertEqual((status, answer["why"]), (400, "bad_fields"))
        for path in ("/api/leads/c1/hand-back", "/api/leads/c1/advance"):
            self.assertEqual(self.post(path, {"text": "Hi"})[1]["why"], "bad_fields")
        self.assertEqual(self.post("/api/leads/c99/say", {"text": "Hi"})[0], 404)
        for path in ("/api/leads/1/say", "/api/leads/c1/reset", "/api/leads/c0/say", "/api/leads/c1/say/x"):
            self.assertEqual(self.post(path, {"text": "Hi"})[1]["why"], "not_found")
        self.assertEqual(self.led.talks(), [])

    def test_hand_back_and_advance_over_http(self):
        self.assertEqual(self.post("/api/leads/c1/advance")[1]["result"], "waiting_for_approval")
        self.model(tc.reply())
        self.assertEqual(self.post("/api/leads/c1/say", {"text": "Hello"})[0], 200)
        status, body = self.post("/api/leads/c1/advance")
        self.assertEqual((status, body["why"]), (409, "paused"))
        self.model(tc.customer("", action="silent"))
        status, body = self.post("/api/leads/c1/hand-back")
        self.assertEqual((status, body["ok"], body["paused"]), (200, True, False))
