"""Tests for the page's reset button: POST /api/simulation/reset (core/serve.py), which runs the same
code as `simulate --reset` (core/simulator.py reset_counts → Ledger.reset_simulated). A made-up shop in a
temporary folder; the model is a stub; nothing is sent.

    .venv/bin/python -m unittest tests.test_reset
"""
import contextlib
import inspect
import io
import json
import threading
import urllib.error
import urllib.request
from unittest import mock

from core import approval, chat, serve, simulator
from tests import test_chat as tch
from tests import test_conversation as tc


class ResetEndpoint(tch.Page):
    def setUp(self):
        super().setUp()
        self.server = serve.make_server(self.shop, port=0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def post(self, body=None, headers=None, path="/api/simulation/reset"):
        head = {"Content-Type": "application/json", **(headers or {})}
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=json.dumps({} if body is None else body).encode(),
                                     method="POST", headers=head)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as err:
            data = err.read()
            return err.code, (json.loads(data) if data.startswith(b"{") else {})

    def count(self, table, where="1"):
        return self.led.con.execute(f"SELECT COUNT(*) FROM {table} WHERE {where}").fetchone()[0]

    def fill(self):
        """A typed conversation on lead 1, simulated and real tags on lead 2, and the user's own edit of lead 3's draft."""
        self.model(tc.reply())
        chat.say(self.shop, 1, "How much is a haircut?")
        self.led.set_tags(2, [{"tag": "price_question", "confidence": "high"}], origin="simulated")
        self.led.set_tags(2, [{"tag": "price_question", "confidence": "high"}], origin="real")
        approval.act(self.shop, self.drafts[3], "edit", text="Hi {first_name}, we have times open this week. Want one?")

    def test_reset_removes_the_simulated_rows_and_keeps_the_users(self):
        self.fill()
        self.assertEqual((self.count("conversations"), self.count("conversation_messages")), (1, 2))
        calls = len(self.stub.requests)
        log = self.count("model_calls")
        text = self.led.message(self.drafts[3])["text"]
        status, body = self.post()
        self.assertEqual((status, body["ok"]), (200, True))
        removed = body["removed"]
        self.assertEqual((removed["conversations"], removed["conversation_messages"], removed["lead_tags"]), (1, 2, 1))
        self.assertEqual(body["kept_user_actions"], 1)
        self.assertEqual((self.count("conversations"), self.count("conversation_messages")), (0, 0))
        self.assertEqual(self.count("lead_tags", "origin <> 'real'"), 0)
        self.assertEqual(self.count("lead_tags", "origin = 'real'"), 1)            # the tag from real history stays
        self.assertEqual(self.count("message_actions"), 1)                         # the user's edit stays
        self.assertEqual(self.count("timed_messages"), len(self.drafts))           # the planned drafts stay
        self.assertEqual(self.led.message(self.drafts[3])["text"], text)           # with the user's wording
        self.assertEqual(self.count("model_calls"), log)                           # the model log stays
        self.assertEqual(len(self.stub.requests), calls)                           # and no model was reached
        self.assertEqual(self.lead(1)["chat"], [])                                 # state.json was rewritten

    def test_the_answer_holds_counts_only(self):
        self.fill()
        body = self.post()[1]
        self.assertEqual(set(body), {"ok", "removed", "kept_user_actions"})
        self.assertTrue(all(type(v) is int for v in body["removed"].values()))

    def test_a_second_reset_removes_nothing(self):
        self.fill()
        self.post()
        status, body = self.post()
        self.assertEqual(status, 200)
        self.assertEqual(set(body["removed"].values()), {0})

    def test_a_wrong_host_or_origin_is_refused_and_nothing_is_reset(self):
        self.fill()
        self.assertEqual(self.post(headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.post(headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.post(headers={"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.post(headers={"Content-Type": "text/plain"})[0], 415)
        status, body = self.post({"all": True})
        self.assertEqual((status, body["why"]), (400, "bad_fields"))
        self.assertEqual(self.post(path="/api/simulation/reset/x")[1]["why"], "not_found")
        self.assertEqual((self.count("conversations"), self.count("lead_tags", "origin = 'simulated'")), (1, 1))

    def test_the_endpoint_and_the_command_share_one_reset(self):
        with mock.patch.object(simulator, "reset_counts", wraps=simulator.reset_counts) as shared:
            self.post()
            with contextlib.redirect_stdout(io.StringIO()):
                simulator.reset(self.shop)
        self.assertEqual(shared.call_count, 2)
        self.assertNotIn("DELETE", inspect.getsource(serve))                      # no second reset logic in the server
