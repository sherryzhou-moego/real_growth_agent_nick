"""Tests for "approve, then the simulated conversation runs by itself" (core/autorun.py and its hooks in
core/serve.py). A made-up shop in a temporary folder; the model is a stub; nothing is sent.

    .venv/bin/python -m unittest tests.test_autorun
"""
import inspect
import json
import threading
import urllib.error
import urllib.request
from unittest import mock

from core import approval, autorun, chat, conversation, ledger, serve, simulator, state
from tests import test_chat as tch
from tests import test_conversation as tc


class Auto(tch.Page):
    def setUp(self):
        super().setUp()
        self.addCleanup(autorun._RUNS.clear)
        self.addCleanup(autorun.wait)
        self.server = serve.make_server(self.shop, port=0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, path, body=None, method="POST"):
        data = None if method == "GET" else json.dumps({} if body is None else body).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as err:
            raw = err.read()
            return err.code, (json.loads(raw) if raw.startswith(b"{") else {})

    def approve(self, cid, action="approve", body=None):
        return self.call(f"/api/messages/{self.drafts[cid]}/{action}", body)

    def runs(self):
        return self.call("/api/simulation/auto-run", method="GET")[1]

    def persona(self, *cids):
        for cid in cids:
            self.led.set_talk(cid, origin="simulated", persona=json.dumps(tc.PERSONA))

    def status(self, cid):
        return self.led.message(self.drafts[cid])["status"]

    def held_up(self):
        """chat.advance held at a gate, to look at a run while it is running. Returns (gate, entered, calls)."""
        gate, entered, calls, real = threading.Event(), threading.Event(), [], chat.advance

        def slow(shop, cid, client=None):
            calls.append(cid)
            entered.set()
            gate.wait(10)
            return real(shop, cid, client)
        patcher = mock.patch.object(chat, "advance", slow)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(gate.set)
        return gate, entered, calls


class ApproveRuns(Auto):
    def test_an_approval_delivers_the_message_and_the_conversation_runs_to_its_end(self):
        self.persona(1)
        state.write_state(self.shop, rebuild_leads=False)
        before = self.page()
        self.model(tc.customer("Hi! How much for a small poodle?"), tc.reply(action="mark_declined", text="No problem. Take care."))
        status, body = self.approve(1)
        self.assertEqual((status, body["ok"], body["lead_id"]), (200, True, "c1"))
        self.assertIn(body["run"]["state"], ("queued", "running", "done"))            # the click does not wait for the conversation
        self.assertTrue(autorun.wait())
        self.assertEqual(self.rows(1), [("agent", "timed", "simulated"), ("customer", "message", "simulated"), ("agent", "reply", "simulated")])
        self.assertEqual(self.status(1), "delivered")
        talk = self.led.talk(1)
        self.assertEqual((talk["status"], talk["outcome"], talk["origin"]), ("ended", "declined", "simulated"))
        run = self.runs()["runs"]["c1"]
        self.assertEqual((run["state"], run["outcome"], run["message"]), ("done", "declined", ""))
        after = self.page()
        for key in ("funnel", "task"):                                                 # real rows only
            self.assertEqual(after[key], before[key])
        self.assertEqual(self.lead(1)["talk"]["outcome_label"], "Not interested")      # state.json followed

    def test_an_edit_that_approves_runs_too(self):
        self.persona(3)
        self.model(tc.customer("", action="silent"))
        status, body = self.approve(3, "edit", {"text": "Hi {first_name}, we have times open this week. Want one?"})
        self.assertEqual((status, body["ok"]), (200, True))
        self.assertTrue(autorun.wait())
        self.assertEqual(self.rows(3)[0], ("agent", "timed", "simulated"))

    def test_nothing_is_ever_approved_by_a_run(self):
        self.persona(1)
        self.model(tc.customer("", action="silent"))
        self.approve(1)
        self.assertTrue(autorun.wait())
        actions = self.led.actions()
        self.assertEqual([(a["action"], a["actor"]) for a in actions], [("approve", ledger.ACTOR_USER)])
        self.assertNotIn("approved", {m["status"] for m in self.led.messages(1)})      # a later timed message waits as a draft
        for cid in (2, 3, 4):
            self.assertEqual(self.status(cid), "draft")                                # other leads' drafts are not touched

    def test_a_lead_with_no_simulated_customer_stays_approved_and_says_why(self):
        self.persona(1)
        status, body = self.approve(2)
        self.assertEqual((status, body["ok"]), (200, True))
        self.assertTrue(autorun.wait())
        run = self.runs()["runs"]["c2"]
        self.assertEqual((run["state"], run["why"]), ("skipped", "no_simulator"))
        self.assertIn("No simulated customer", run["message"])
        self.assertEqual((self.status(2), self.led.conversation(2)), ("approved", []))
        self.assertEqual(self.stub.requests, [])

    def test_a_guardrail_that_refuses_the_approval_starts_nothing(self):
        self.persona(1)
        with ledger.session(self.shop) as led:
            led.add_event(1, "opt_out", "typed", at=tc.base.at("2026-12-22 12:00"))
        status, body = self.approve(1)
        self.assertEqual((status, body["why"]), (409, "guardrail"))
        self.assertTrue(autorun.wait())
        self.assertEqual(self.runs()["runs"], {})
        self.assertEqual(self.led.conversation(1), [])
        self.assertEqual(self.stub.requests, [])

    def test_the_command_line_and_the_approval_code_do_not_come_through_here(self):
        self.persona(1)
        approval.act(self.shop, self.drafts[1], "approve")                              # not the server: no run
        self.assertEqual((autorun._RUNS, self.status(1)), ({}, "approved"))
        for module in (approval, simulator, chat, conversation):
            self.assertNotIn("autorun", inspect.getsource(module))
        source = inspect.getsource(autorun)
        self.assertNotIn("auto_approve", source.replace("without auto-approve", ""))    # it plays, it never approves
        for word in (".act(", "release_held", "add_message", "set_status", "customer_says"):
            self.assertNotIn(word, source)                                              # no conversation logic of its own


class Failures(Auto):
    def test_without_a_key_the_message_stays_approved_and_the_button_still_works(self):
        self.persona(1)
        self.key = {"set": False, "last4": ""}
        status, body = self.approve(1)
        self.assertEqual((status, body["run"]["state"], body["run"]["why"]), (200, "failed", "no_key"))
        self.assertIn("no API key", body["run"]["message"])
        self.assertEqual((self.status(1), self.led.conversation(1)), ("approved", []))
        self.key = {"set": True, "last4": "test"}
        self.model(tc.customer("", action="silent"))
        status, body = self.call("/api/leads/c1/advance")                               # the manual button
        self.assertEqual((status, body["ok"]), (200, True))
        self.assertEqual(self.status(1), "delivered")
        self.assertEqual(self.runs()["runs"], {})                                       # the old note is gone

    def test_a_model_error_is_said_in_plain_words_and_the_message_stays_approved(self):
        self.persona(1)
        with mock.patch.object(simulator, "play", side_effect=conversation.Stop("The key cannot use this model.")):
            self.approve(1)
            self.assertTrue(autorun.wait())
        run = self.runs()["runs"]["c1"]
        self.assertEqual((run["state"], run["why"]), ("failed", "model"))
        self.assertIn("The key cannot use this model.", run["message"])
        self.assertIn("Deliver to the simulated customer", run["message"])
        self.assertEqual(self.status(1), "approved")
        self.assertNotIn(1, chat._BUSY)

    def test_an_unexpected_error_does_not_kill_the_worker(self):
        self.persona(1, 2)
        with mock.patch.object(simulator, "play", side_effect=RuntimeError("Owner1 Secret1")):
            self.approve(1)
            self.assertTrue(autorun.wait())
        run = self.runs()["runs"]["c1"]
        self.assertEqual((run["state"], run["why"]), ("failed", "error"))
        self.assertNotIn("Secret1", json.dumps(run))                                    # the error's own text never reaches the page
        self.model(tc.customer("", action="silent"))
        self.approve(2)
        self.assertTrue(autorun.wait())
        self.assertEqual(self.runs()["runs"]["c2"]["state"], "done")

    def test_a_lead_the_user_types_for_is_not_played(self):
        self.persona(1)
        self.led.set_talk(1, paused=1)
        self.approve(1)
        self.assertTrue(autorun.wait())
        run = self.runs()["runs"]["c1"]
        self.assertEqual((run["state"], run["why"]), ("skipped", "paused"))
        self.assertEqual(self.status(1), "approved")


class Switch(Auto):
    def test_on_by_default_and_saved_outside_the_shops_content(self):
        self.assertEqual((autorun.enabled(self.shop), self.runs()["on"]), (True, True))
        status, body = self.call("/api/simulation/auto-run", {"on": False})
        self.assertEqual((status, body["ok"], body["on"]), (200, True, False))
        path = self.shop.snapshot_path.parent / autorun.FILE
        self.assertEqual(json.loads(path.read_text()), {"run_on_approve": False})
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertFalse(any(p.name == autorun.FILE for p in self.shop.folder.rglob("*")))     # not in the git-tracked shop folder
        self.assertFalse(autorun.enabled(self.shop))
        self.assertEqual(self.call("/api/simulation/auto-run", {"on": True})[1]["on"], True)

    def test_off_is_the_manual_behaviour(self):
        self.persona(1)
        self.call("/api/simulation/auto-run", {"on": False})
        status, body = self.approve(1)
        self.assertEqual((status, body["run"]["state"]), (200, "off"))
        self.assertTrue(autorun.wait())
        self.assertEqual((self.status(1), self.led.conversation(1), self.stub.requests), ("approved", [], []))
        self.assertEqual(self.runs()["runs"], {})

    def test_bad_bodies_and_other_origins_are_refused(self):
        for body in ({}, {"on": 1}, {"on": "true"}, {"on": True, "more": 1}, [True]):
            status, answer = self.call("/api/simulation/auto-run", body)
            self.assertEqual((status, answer["why"]), (400, "bad_fields"))
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/simulation/auto-run", data=b'{"on": false}', method="POST",
                                     headers={"Content-Type": "application/json", "Origin": "http://evil.example"})
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(req, timeout=10)
        self.assertEqual(caught.exception.code, 403)
        self.assertTrue(autorun.enabled(self.shop))

    def test_the_answer_holds_lead_ids_and_fixed_words_only(self):
        self.persona(1)
        self.model(tc.customer("Hi, it is Owner1 here"), tc.reply(action="mark_declined", text="No problem, {owner_first_name}."))
        self.approve(1)
        self.assertTrue(autorun.wait())
        view = self.runs()
        self.assertEqual(set(view), {"ok", "on", "runs", "active"})
        self.assertEqual(set(view["runs"]["c1"]), {"state", "why", "message", "result", "outcome"})
        self.assertNotIn("Owner1", json.dumps(view))


class OneAtATime(Auto):
    def test_several_quick_approvals_run_one_after_the_other_and_all_finish(self):
        self.persona(1, 2, 3)
        self.model(*[tc.customer("", action="silent")] * 12)
        running, most, real = [], [0], chat.advance

        def watched(shop, cid, client=None):
            running.append(cid)
            most[0] = max(most[0], len(running))
            try:
                return real(shop, cid, client)
            finally:
                running.remove(cid)
        with mock.patch.object(chat, "advance", watched):
            answers = [self.approve(cid) for cid in (1, 2, 3)]
            self.assertTrue(autorun.wait())
        self.assertEqual([a[0] for a in answers], [200, 200, 200])
        self.assertEqual(most[0], 1)                                                    # never two conversations at once
        for cid in (1, 2, 3):
            self.assertEqual(self.rows(cid)[0], ("agent", "timed", "simulated"))
            self.assertEqual(self.status(cid), "delivered")
        self.assertEqual(self.status(4), "draft")
        self.assertEqual(len(self.led.actions()), 3)
        self.assertEqual(self.led.con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual({r["state"] for r in self.runs()["runs"].values()}, {"done"})
        self.assertEqual(len(self.page()["leads"]), 4)                                  # state.json is whole

    def test_one_run_per_lead_and_a_second_approval_plays_it_once_more(self):
        self.persona(1)
        gate, entered, calls = self.held_up()
        self.model(tc.customer("", action="silent"))
        self.approve(1)
        self.assertTrue(entered.wait(5))
        self.assertEqual(self.runs()["runs"]["c1"]["state"], "running")
        self.assertEqual(self.runs()["active"], 1)
        again = autorun.start(self.shop, 1)                                             # approved again while it runs
        self.assertEqual(again["state"], "running")
        self.assertEqual(len(autorun._WAITING), 0)                                      # not a second run beside the first
        gate.set()
        self.assertTrue(autorun.wait())
        self.assertEqual(calls, [1, 1])
        self.assertEqual(self.runs()["runs"]["c1"]["state"], "done")

    def test_a_reset_is_refused_while_a_conversation_waits_or_runs(self):
        self.persona(1, 2)
        gate, entered, _ = self.held_up()
        self.model(*[tc.customer("", action="silent")] * 4)
        self.approve(1)
        self.approve(2)
        self.assertTrue(entered.wait(5))
        self.assertEqual({r["state"] for r in self.runs()["runs"].values()}, {"running", "queued"})
        status, body = self.call("/api/simulation/reset")
        self.assertEqual((status, body["why"]), (409, "busy"))
        self.assertEqual(self.status(1), "approved")                                    # nothing was reset
        gate.set()
        self.assertTrue(autorun.wait())
        self.assertEqual(self.status(1), "delivered")
        status, body = self.call("/api/simulation/reset")
        self.assertEqual((status, body["ok"]), (200, True))
        self.assertEqual(self.runs()["runs"], {})                                       # the old notes went with it
        self.assertEqual(self.led.conversation(1), [])
