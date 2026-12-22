"""Piece 3b: approve, edit, reject and comment on a waiting draft; the memory file; the write endpoints.

No Redshift, no model. Nothing touches the real shop: the ledger is in memory, or the whole shop
(content files, snapshot, leads.json, ledger, memory) is a made-up one in a temporary folder.
"""
import json
import shutil
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from core import approval, ledger, leads, memory, planner, serve, shop as shop_module, state
from core.shop import ROOT, Shop
from tests.test_planner import AS_OF, CONTENT, TZ, at, lead, monitor

REAL = ROOT / "shops" / "liberty-dog-spa"
NAMES = {"first": "Ada", "first_full": "Ada Marie", "last": "Secretlast", "pets": ["Rex"]}


class TempShop(unittest.TestCase):
    """A made-up shop on disk, with core.shop pointed at it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        for name, value in (("SHOPS_DIR", root / "shops"), ("DATA_DIR", root / "data")):
            patcher = mock.patch.object(shop_module, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.shop = Shop(slug="test-shop", name="Test Shop", company_id=1, business_id=2, timezone="America/Chicago",
                         address="Town, ST 00000")
        (self.shop.folder / "playbooks").mkdir(parents=True)
        for f in ("rules.yaml", "playbooks/new-lead.yaml", "playbooks/new-lead-templates.yaml"):
            shutil.copy(REAL / f, self.shop.folder / f)
        self.assertNotIn("liberty", str(memory.memory_path(self.shop)))
        self.assertNotIn("liberty", str(ledger.ledger_path(self.shop)))


def queued(*the_leads):
    """An in-memory ledger with one draft per due lead. Returns (ledger, monitor, {customer_id: message id})."""
    led, mon = ledger.Ledger(), monitor(*the_leads)
    planner.apply(led, planner.evaluate(mon, led, CONTENT, TZ), CONTENT)
    return led, mon, {m["customer_id"]: m["id"] for m in led.messages()}


class LedgerTransitions(unittest.TestCase):
    def setUp(self):
        self.led, self.mon, ids = queued(lead(1), lead(2), lead(3), lead(4))
        self.a, self.b, self.c, self.d = (ids[i] for i in (1, 2, 3, 4))

    def test_approve_moves_a_draft_to_approved_and_records_who_when_origin(self):
        row = self.led.act(self.a, "approve", at=1000)
        self.assertEqual((row["status"], row["original_text"], row["written_by"]), ("approved", None, "template"))
        act = self.led.actions(self.a)[0]
        self.assertEqual((act["action"], act["actor"], act["origin"], act["at"], act["status_before"], act["status_after"]),
                         ("approve", "user", "simulated", 1000, "draft", "approved"))

    def test_edit_replaces_the_text_keeps_the_original_and_approves(self):
        before = self.led.message(self.a)["text"]
        row = self.led.act(self.a, "edit", text="Hi {owner_first_name}, new words.")
        self.assertEqual((row["status"], row["text"], row["original_text"], row["written_by"]),
                         ("approved", "Hi {owner_first_name}, new words.", before, "user_edit"))
        act = self.led.actions(self.a)[0]
        self.assertEqual((act["action"], act["text_before"], act["text_after"]), ("edit", before, "Hi {owner_first_name}, new words."))

    def test_reject_needs_a_reason_and_is_never_queued_again(self):
        with self.assertRaises(ledger.Refused) as ctx:
            self.led.act(self.a, "reject", note="  ")
        self.assertEqual(ctx.exception.why, "note_required")
        row = self.led.act(self.a, "reject", note="too pushy")
        self.assertEqual((row["status"], row["reason"]), ("rejected", "user: too pushy"))
        plan = planner.evaluate(self.mon, self.led, CONTENT, TZ)
        self.assertEqual(plan["leads"][1]["status"], "rejected")
        self.assertEqual(planner.apply(self.led, plan, CONTENT)["queued"], {})

    def test_comment_keeps_the_draft_waiting_for_a_rewrite_and_plan_queues_no_duplicate(self):
        row = self.led.act(self.a, "comment", note="shorter please")
        self.assertEqual((row["status"], row["rewrite_requested"]), ("draft", 1))
        self.assertEqual(self.led.actions(self.a)[0]["note"], "shorter please")
        plan = planner.evaluate(self.mon, self.led, CONTENT, TZ)
        self.assertEqual(plan["leads"][1]["status"], "queued")
        self.assertEqual(planner.apply(self.led, plan, CONTENT)["queued"], {})
        self.assertEqual(len(self.led.messages(customer_id=1)), 1)

    def test_a_second_action_is_refused_whatever_the_first_was(self):
        self.led.act(self.a, "approve")
        self.led.act(self.b, "reject", note="no")
        self.led.act(self.c, "comment", note="again")
        self.led.act(self.d, "edit", text="other words")
        for mid, why in ((self.a, "not_draft"), (self.b, "not_draft"), (self.c, "awaiting_rewrite"), (self.d, "not_draft")):
            for action, more in (("approve", {}), ("edit", {"text": "x y"}), ("reject", {"note": "n"}), ("comment", {"note": "n"})):
                with self.assertRaises(ledger.Refused) as ctx:
                    self.led.act(mid, action, **more)
                self.assertEqual(ctx.exception.why, why)
        self.assertEqual(len(self.led.actions()), 4)      # one row per message, none for a refused action

    def test_unknown_message_unknown_action_and_empty_or_same_text_are_refused(self):
        same = self.led.message(self.a)["text"]
        for args, why in (((999, "approve"), "not_found"), ((self.a, "send"), "unknown_action"),
                          ((self.a, "edit"), "text_required"), ((self.a, "comment"), "note_required")):
            with self.assertRaises(ledger.Refused) as ctx:
                self.led.act(*args)
            self.assertEqual(ctx.exception.why, why)
        with self.assertRaises(ledger.Refused):
            self.led.act(self.a, "edit", text=same)
        self.assertEqual(self.led.message(self.a)["status"], "draft")
        self.assertEqual(self.led.actions(), [])

    def test_a_rewrite_replaces_the_commented_draft_with_a_new_one(self):
        with self.assertRaises(ledger.Refused):
            self.led.add_rewrite(self.a, "new words")           # nobody asked for a rewrite
        self.led.act(self.a, "comment", note="shorter")
        new = self.led.add_rewrite(self.a, "Short. {opt_out_line}")
        old, row = self.led.message(self.a), self.led.message(new)
        self.assertEqual((old["status"], old["reason"].startswith("rewritten:")), ("rejected", True))
        self.assertEqual((row["status"], row["rewrite_of"], row["rewrite_requested"], row["step"], row["written_by"]),
                         ("draft", self.a, 0, old["step"], "model"))
        plan = planner.evaluate(self.mon, self.led, CONTENT, TZ)
        self.assertEqual((plan["leads"][1]["status"], plan["leads"][1]["message"]["id"]), ("queued", new))
        self.assertEqual(planner.apply(self.led, plan, CONTENT)["queued"], {})
        self.led.act(new, "approve")                             # the new draft waits again, and can be approved

    def test_reset_keeps_what_the_user_did(self):
        # Piece 7a: `simulate --reset` clears the simulation, never the user's own approvals.
        self.led.act(self.a, "approve")
        self.led.reset_simulated()
        self.assertEqual([(a["action"], a["actor"]) for a in self.led.actions()], [("approve", "user")])
        self.assertEqual(self.led.message(self.a)["status"], "approved")

    def test_a_ledger_file_from_piece_3a_gets_the_new_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "state.sqlite")
            con = sqlite3.connect(path)
            con.executescript("""
                CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
                INSERT INTO meta VALUES ('schema_version', '1');
                CREATE TABLE timed_messages (id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL, step TEXT NOT NULL,
                    channel TEXT NOT NULL, text TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft', origin TEXT NOT NULL,
                    consent_tier TEXT, due_at INTEGER, send_at INTEGER NOT NULL, outcome TEXT, reason TEXT,
                    written_by TEXT NOT NULL DEFAULT 'template', created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL);
                INSERT INTO timed_messages (customer_id, step, channel, text, origin, send_at, created_at, updated_at)
                    VALUES (1, 'first_call', 'call', 'old draft', 'simulated', 5, 5, 5);
            """)
            con.commit()
            con.close()
            led = ledger.Ledger(path)
            self.assertEqual(led.message(1)["rewrite_requested"], 0)
            self.assertEqual(led.act(1, "approve")["status"], "approved")
            led.close()
            led = ledger.Ledger(path)                            # opening it again changes nothing
            self.assertEqual(led.message(1)["status"], "approved")
            led.close()


class Approval(TempShop):
    """core.approval.apply: validation, placeholders, the guardrails again, the memory file."""

    def setUp(self):
        super().setUp()
        self.led, self.mon, ids = queued(lead(1), lead(2))
        self.a, self.b = ids[1], ids[2]

    def do(self, mid, action, **more):
        return approval.apply(self.led, self.mon, CONTENT, TZ, self.shop, mid, action, names=NAMES, **more)

    def refused(self, mid, action, **more):
        with self.assertRaises(approval.Refused) as ctx:
            self.do(mid, action, **more)
        return ctx.exception

    def test_approve_passes_the_guardrails_and_writes_no_memory(self):
        out = self.do(self.a, "approve")
        self.assertEqual((out["ok"], out["message"]["status"], out["memory"]), (True, "approved", None))
        self.assertEqual(memory.load(self.shop), [])

    def test_approve_is_refused_when_a_guardrail_now_blocks_it(self):
        self.led.add_event(1, "opt_out", "typed", at=at("2026-12-22 12:00"))
        out = self.do(self.a, "approve")
        self.assertEqual((out["ok"], out["why"]), (False, "guardrail"))
        self.assertTrue(out["detail"] and all(isinstance(x, str) and x for x in out["detail"]))
        row = self.led.message(self.a)
        self.assertEqual(row["status"], "rejected")
        self.assertTrue(row["reason"].startswith("guardrail:"))
        self.assertEqual(self.led.actions(), [])                 # the user approved nothing
        self.assertIn("opt_out", {h["guardrail"] for h in self.led.hits(self.led.last_run("approve")["id"])})

    def test_an_edit_is_checked_by_the_guardrails_too(self):
        self.mon["leads"][0]["consent_tier"] = "none"
        out = self.do(self.a, "edit", text="Hello Ada, other words.")
        self.assertEqual((out["ok"], self.led.message(self.a)["status"]), (False, "rejected"))
        self.assertEqual(memory.load(self.shop), [])

    def test_an_edit_stores_placeholders_not_names_and_lands_in_memory(self):
        out = self.do(self.a, "edit", text="Hello Ada, is Rex ready for a visit to Test Shop?  Reply STOP to opt out.")
        row = out["message"]
        self.assertEqual(row["text"], "Hello {owner_first_name}, is {pet_name} ready for a visit to {shop_name}? {opt_out_line}")
        self.assertEqual((row["status"], row["written_by"]), ("approved", "user_edit"))
        entry = memory.load(self.shop)[0]
        self.assertEqual((entry["kind"], entry["step"], entry["after"]), ("edit", row["step"], row["text"]))
        self.assertEqual(entry["before"], " ".join(row["original_text"].split()))

    def test_an_unchanged_or_empty_or_too_long_edit_is_refused(self):
        from core.content import render
        shown = render(self.led.message(self.a)["text"], self.shop, "Ada", "Rex")      # what the page shows
        self.assertEqual(self.refused(self.a, "edit", text=shown).why, "text_required")
        self.assertEqual(self.refused(self.a, "edit", text="   ").why, "text_required")
        self.assertEqual(self.refused(self.a, "edit", text="x" * (approval.MAX_TEXT + 1)).why, "too_long")
        self.assertEqual((self.led.message(self.a)["status"], self.led.actions(), memory.load(self.shop)), ("draft", [], []))

    def test_reject_and_comment_need_words_and_land_in_memory_without_personal_data(self):
        self.assertEqual(self.refused(self.a, "reject").why, "note_required")
        self.assertEqual(self.refused(self.a, "comment", note=" ").why, "note_required")
        self.assertEqual(self.refused(self.a, "reject", note="x" * (approval.MAX_NOTE + 1)).why, "too_long")
        self.do(self.a, "reject", note="Ada Marie Secretlast hates calls, her number is (847) 555-0100, mail ada@example.com")
        self.do(self.b, "comment", note="Mention Rex by name and keep it short")
        text = memory.memory_path(self.shop).read_text()
        for secret in ("Ada", "Secretlast", "Rex", "555-0100", "ada@example.com"):
            self.assertNotIn(secret, text)
        first, second = memory.load(self.shop)
        self.assertEqual((first["kind"], first["note"]),
                         ("reject", "{owner_first_name} [name] hates calls, her number is [phone], mail [email]"))
        self.assertEqual((second["kind"], second["note"]), ("comment", "Mention {pet_name} by name and keep it short"))
        self.assertEqual(self.led.message(self.b)["rewrite_requested"], 1)
        self.assertNotIn("customer", " ".join(first))            # no lead id in a memory entry
        self.assertIn("rejected a draft", memory.as_text(self.shop))
        self.assertIn("asked for a rewrite", memory.as_text(self.shop))

    def test_refusals_change_nothing(self):
        self.do(self.a, "approve")
        self.do(self.b, "comment", note="again")
        for mid, action, more, why, status in (
                (self.a, "reject", {"note": "n"}, "not_draft", 409), (self.b, "approve", {}, "awaiting_rewrite", 409),
                (999, "approve", {}, "not_found", 404), (self.a, "send", {}, "unknown_action", 400)):
            err = self.refused(mid, action, **more)
            self.assertEqual((err.why, err.status), (why, status))
        self.assertEqual(len(self.led.actions()), 2)
        self.assertEqual(len(memory.load(self.shop)), 1)

    def test_memory_entries_can_be_removed_by_id(self):
        self.do(self.a, "reject", note="one")
        self.do(self.b, "reject", note="two")
        one, two = memory.load(self.shop)
        self.assertEqual(memory.remove(self.shop, [one["id"]]), 1)
        self.assertEqual([e["note"] for e in memory.load(self.shop)], ["two"])
        memory.remove(self.shop, [two["id"]])
        self.assertFalse(memory.memory_path(self.shop).exists())

    def test_the_page_data_says_what_the_user_did(self):
        from tests.test_state import lead as page_lead, monitor as page_monitor, snapshot
        fields = {"in_task": True, "record_type": "LEAD", "same_phone_as_client": False, "opt_out": None,
                  "first_staff_text_at": None, "last_inbound_at": None, "email_allowed": True}
        people = [page_lead(i, "not_contacted", "2026-12-21 10:00", **{**fields, "created_at": at("2026-12-21 10:00")}) for i in (1, 2, 3)]
        mon, led = page_monitor(people), ledger.Ledger()
        planner.apply(led, planner.evaluate(mon, led, CONTENT, TZ), CONTENT)
        ids = {m["customer_id"]: m["id"] for m in led.messages()}
        go = lambda cid, action, **more: approval.apply(led, mon, CONTENT, TZ, self.shop, ids[cid], action, names=NAMES, **more)
        go(1, "edit", text="Hello Ada, new words for Rex.")
        go(2, "comment", note="shorter, call 847-555-0100")
        go(3, "reject", note="not this one")
        s = state.build_state(self.shop, mon, snapshot(), plan=planner.evaluate(mon, led, CONTENT, TZ), content=CONTENT,
                              actions=led.actions(), memory=memory.load(self.shop))
        by = {l["customer_id"]: l["plan"] for l in s["leads"]}
        m1, m2, m3 = (by[i]["message"] for i in (1, 2, 3))
        self.assertEqual((by[1]["status"], m1["status"], m1["state"], m1["edited"], m1["text"]),
                         ("queued", "approved", "approved", True, "Hello Ada, new words for Rex."))
        self.assertIn("Ada", m1["original_text"])
        self.assertIn("Not delivered", m1["state_label"])
        self.assertEqual((m2["status"], m2["state"], m2["awaiting_rewrite"], m2["note"]), ("draft", "rewrite", True, "shorter, call [phone]"))
        self.assertEqual((by[3]["status"], m3["state"], m3["note"]), ("rejected", "rejected", "not this one"))
        self.assertEqual([a["actor"] for a in m3["actions"]], ["user"])
        self.assertEqual([(q["id"], q["awaiting_rewrite"]) for q in s["queue"]], [(ids[2], True)])
        self.assertEqual([e["kind"] for e in s["memory"]["entries"]], ["reject", "comment", "edit"])      # newest first
        self.assertTrue(all(e["step_label"] for e in s["memory"]["entries"]))
        self.assertEqual(s["simulated"]["approval"], {"approved": 1, "rewrite": 1, "rejected": 1})
        self.assertEqual(s["task"]["by_state"]["not_contacted"], 3)       # real counts do not move


class Endpoints(TempShop):
    """The write endpoints, end to end on the made-up shop: request, ledger file, memory file, state.json."""

    def setUp(self):
        super().setUp()
        from tests.test_state import lead as page_lead, monitor as page_monitor
        self.shop.snapshot_path.parent.mkdir(parents=True)
        con = sqlite3.connect(self.shop.snapshot_path)
        con.executescript("""
            CREATE TABLE _snapshot_meta (pulled_at_utc TEXT);
            INSERT INTO _snapshot_meta VALUES ('2026-12-22 17:42:56');
            CREATE TABLE customers (customer_id INTEGER, first_name TEXT, last_name TEXT);
            CREATE TABLE pets (id INTEGER, customer_id INTEGER, pet_name TEXT, breed TEXT, status INTEGER);
            CREATE TABLE messages (customer_id INTEGER, type INTEGER, method INTEGER, source INTEGER,
                                   target_type INTEGER, create_time INTEGER, message_text TEXT);
        """)
        con.executemany("INSERT INTO customers VALUES (?,?,?)", [(i, f"Owner{i}", f"Last{i}") for i in range(1, 6)])
        con.executemany("INSERT INTO pets VALUES (?,?,?,?,1)", [(i, i, f"Pet{i}", "Poodle") for i in range(1, 6)])
        con.commit()
        con.close()
        fields = {"in_task": True, "record_type": "LEAD", "same_phone_as_client": False, "opt_out": None,
                  "first_staff_text_at": None, "last_inbound_at": None, "email_allowed": True}
        people = [page_lead(i, "not_contacted", "2026-12-21 10:00", **{**fields, "created_at": at("2026-12-21 10:00")}) for i in range(1, 6)]
        state.leads_path(self.shop).write_text(json.dumps(page_monitor(people)))
        patcher = mock.patch.object(leads, "monitor", lambda *a, **k: None)      # leads.json is the made-up one above
        patcher.start()
        self.addCleanup(patcher.stop)
        planner_content = CONTENT
        with ledger.session(self.shop) as led:
            planner.apply(led, planner.evaluate(page_monitor(people), led, planner_content, TZ), planner_content)
        self.server = serve.make_server(self.shop, port=0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.ids = {q["lead_id"]: q["id"] for q in self.page()["queue"]}

    def page(self):
        return json.loads(state.state_path(self.shop).read_text())

    def ledger_row(self, mid):
        led = ledger.Ledger(str(ledger.ledger_path(self.shop)))
        try:
            return led.message(mid), led.actions(mid)
        finally:
            led.close()

    def post(self, path, body=None, headers=None, raw=None):
        data = raw if raw is not None else json.dumps(body or {}).encode()
        head = {"Content-Type": "application/json"}
        head.update(headers or {})
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, method="POST",
                                     headers={k: v for k, v in head.items() if v is not None})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read()), r.headers
        except urllib.error.HTTPError as err:
            body = err.read()
            return err.code, (json.loads(body) if body.startswith(b"{") else {}), err.headers

    def message(self, lead_id):
        return next(l for l in self.page()["leads"] if l["id"] == lead_id)["plan"]["message"]

    def test_approve(self):
        mid = self.ids["c1"]
        status, body, headers = self.post(f"/api/messages/{mid}/approve")
        self.assertEqual((status, body["ok"], body["message"]["status"], body["delivered"]), (200, True, "approved", False))
        self.assertIsNone(headers.get("Access-Control-Allow-Origin"))
        row, acts = self.ledger_row(mid)
        self.assertEqual((row["status"], [(a["action"], a["actor"]) for a in acts]), ("approved", [("approve", "user")]))
        self.assertEqual(self.message("c1")["state"], "approved")          # state.json was rewritten
        self.assertNotIn(mid, [q["id"] for q in self.page()["queue"]])
        self.assertEqual(self.page()["memory"]["entries"], [])

    def test_edit_and_approve(self):
        mid = self.ids["c2"]
        status, body, _ = self.post(f"/api/messages/{mid}/edit", {"text": "Hi Owner2, shall we see Pet2 this week?"})
        self.assertEqual((status, body["message"]["status"], body["message"]["edited"]), (200, "approved", True))
        row, acts = self.ledger_row(mid)
        self.assertEqual(row["text"], "Hi {owner_first_name}, shall we see {pet_name} this week?")
        self.assertIsNotNone(row["original_text"])
        self.assertEqual(acts[0]["action"], "edit")
        m = self.message("c2")
        self.assertEqual((m["text"], m["edited"]), ("Hi Owner2, shall we see Pet2 this week?", True))
        entry = self.page()["memory"]["entries"][0]
        self.assertEqual((entry["kind"], entry["after"], body["memory_id"]), ("edit", row["text"], entry["id"]))
        self.assertNotIn("Owner2", memory.memory_path(self.shop).read_text())

    def test_reject_with_a_reason(self):
        mid = self.ids["c3"]
        self.assertEqual(self.post(f"/api/messages/{mid}/reject", {"note": ""})[0], 400)
        status, body, _ = self.post(f"/api/messages/{mid}/reject", {"note": "Owner3 already called us"})
        self.assertEqual((status, body["message"]["status"]), (200, "rejected"))
        row, acts = self.ledger_row(mid)
        self.assertEqual((row["status"], row["reason"], acts[0]["note"]), ("rejected", "user: Owner3 already called us", "Owner3 already called us"))
        lead_now = next(l for l in self.page()["leads"] if l["id"] == "c3")
        self.assertEqual((lead_now["plan"]["status"], lead_now["plan"]["message"]["state"]), ("rejected", "rejected"))
        self.assertEqual(self.page()["memory"]["entries"][0]["note"], "{owner_first_name} already called us")

    def test_comment_waits_for_a_rewrite(self):
        mid = self.ids["c4"]
        status, body, _ = self.post(f"/api/messages/{mid}/comment", {"note": "warmer please"})
        self.assertEqual((status, body["message"]["status"], body["message"]["awaiting_rewrite"]), (200, "draft", True))
        m = self.message("c4")
        self.assertEqual((m["state"], m["note"]), ("rewrite", "warmer please"))
        self.assertTrue(next(q for q in self.page()["queue"] if q["id"] == mid)["awaiting_rewrite"])
        self.assertEqual(self.page()["memory"]["entries"][0]["kind"], "comment")
        self.assertEqual(self.post(f"/api/messages/{mid}/approve")[0], 409)
        with ledger.session(self.shop) as led:                                    # `plan` queues no duplicate
            done = planner.apply(led, planner.evaluate(json.loads(state.leads_path(self.shop).read_text()), led, CONTENT, TZ), CONTENT)
        self.assertEqual(done["queued"], {})

    def test_a_second_action_an_unknown_id_and_a_non_draft_are_refused(self):
        mid = self.ids["c1"]
        self.assertEqual(self.post(f"/api/messages/{mid}/approve")[0], 200)
        for action, body in (("approve", {}), ("edit", {"text": "other"}), ("reject", {"note": "n"}), ("comment", {"note": "n"})):
            status, answer, _ = self.post(f"/api/messages/{mid}/{action}", body)
            self.assertEqual((status, answer["ok"], answer["why"]), (409, False, "not_draft"))
        status, answer, _ = self.post("/api/messages/99999/approve")
        self.assertEqual((status, answer["why"]), (404, "not_found"))
        self.assertEqual(len(self.ledger_row(mid)[1]), 1)

    def test_a_guardrail_refuses_the_approval_and_says_why(self):
        mid = self.ids["c5"]
        with ledger.session(self.shop) as led:
            led.add_event(5, "opt_out", "typed", at=at("2026-12-22 12:00"))
        waiting = next(q for q in self.page()["queue"] if q["id"] == mid)       # the page already says it cannot be approved
        self.assertIn("opt_out", {b["guardrail"] for b in waiting["blocked"]})
        self.assertEqual(next(q for q in self.page()["queue"] if q["id"] != mid)["blocked"], [])
        status, answer, _ = self.post(f"/api/messages/{mid}/approve")
        self.assertEqual((status, answer["why"]), (409, "guardrail"))
        self.assertTrue(answer["detail"])
        self.assertEqual(self.ledger_row(mid)[0]["status"], "rejected")
        plan = next(l for l in self.page()["leads"] if l["id"] == "c5")["plan"]      # the page: no message, and why
        self.assertEqual((plan["status"], plan["message"]), ("blocked", None))
        self.assertIn("opt_out", {b["guardrail"] for b in plan["blocked"]})

    def test_input_is_validated(self):
        mid = self.ids["c1"]
        path = f"/api/messages/{mid}/"
        for sub, body, raw, want in (
                ("edit", {}, None, 400), ("edit", {"text": 5}, None, 400), ("edit", {"text": "  "}, None, 400),
                ("comment", {"note": "x", "other": "y"}, None, 400), ("reject", None, b"not json", 400),
                ("reject", None, b"[1]", 400), ("comment", {"note": "x" * 600}, None, 400),
                ("edit", {"text": "x" * 20000}, None, 413), ("send", {}, None, 404), ("", {}, None, 404)):
            self.assertEqual(self.post(path + sub, body, raw=raw)[0], want, (sub, body, raw))
        for bad in ("/api/messages/0/approve", "/api/messages/abc/approve", "/api/messages/1;2/approve", "/api/state", "/api/other"):
            self.assertEqual(self.post(bad)[0], 404, bad)
        self.assertEqual(self.ledger_row(mid)[0]["status"], "draft")

    def test_a_write_from_anywhere_else_is_refused(self):
        mid = self.ids["c1"]
        path = f"/api/messages/{mid}/approve"
        own = f"http://127.0.0.1:{self.port}"
        for headers, want in (
                ({"Host": "evil.example"}, 403), ({"Origin": "http://evil.example"}, 403), ({"Origin": "null"}, 403),
                ({"Origin": own, "Sec-Fetch-Site": "cross-site"}, 403), ({"Sec-Fetch-Site": "same-site"}, 403),
                ({"Content-Type": "text/plain"}, 415), ({"Content-Type": "application/x-www-form-urlencoded"}, 415)):
            status, answer, got = self.post(path, headers=headers)
            self.assertEqual((status, answer.get("ok")), (want, False), headers)
            self.assertIsNone(got.get("Access-Control-Allow-Origin"))
        self.assertEqual(self.ledger_row(mid)[0]["status"], "draft")
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method="OPTIONS",
                                     headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"})
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(ctx.exception.code, 405)
        self.assertIsNone(ctx.exception.headers.get("Access-Control-Allow-Origin"))
        for method in ("PUT", "DELETE", "PATCH"):
            req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=b"{}", method=method,
                                         headers={"Content-Type": "application/json"})
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req, timeout=5)
            self.assertEqual(ctx.exception.code, 501)
        status, answer, _ = self.post(path, headers={"Origin": own, "Sec-Fetch-Site": "same-origin"})      # the page's own request
        self.assertEqual((status, answer["ok"]), (200, True))
        self.assertEqual(serve.HOST, "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
