"""state.json builder and the local server. No Redshift, no model: a made-up snapshot in memory."""
import json
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from core import serve, state
from core.shop import Shop

SHOP = Shop(slug="test-shop", name="Test Shop", company_id=1, business_id=2, timezone="America/Chicago")
TZ = ZoneInfo("America/Chicago")


def ts(text):
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=TZ).timestamp())


def lead(cid, state_name, created, worked=True, consent="explicit", **more):
    base = {
        "customer_id": cid, "source": "if", "created_local": created, "age_days": 3, "state": state_name,
        "worked": worked, "consent_tier": consent, "email_allowed": False, "staff_texts": 0, "inbound_messages": 0,
        "hours_to_first_staff_text": None, "got_recovery_text": False, "abandon_step": None,
    }
    base.update(more)
    return base


def monitor(leads):
    return {
        "as_of_utc": "2026-12-22 17:42:56",          # Tuesday 11:42 in Chicago
        "definitions": {"lead_start": "2026-07-17", "work_window_days": 30},
        "funnel": {"leads": 10, "booked": 6, "not_booked": 4, "booked_rate": 0.6,
                   "by_state": {}, "by_source": {}},
        "open_leads": {"all": {"by_state": {"not_contacted": 2, "contacted_no_reply": 1, "replied_not_booked": 1}},
                       "worked": {"consent": {"explicit": 2, "none": 1}, "median_hours_to_first_staff_text": 5.0},
                       "skipped": 1},
        "leads": leads,
    }


def snapshot():
    con = sqlite3.connect(":memory:")
    con.executescript("""
        CREATE TABLE customers (customer_id INTEGER, first_name TEXT, last_name TEXT);
        CREATE TABLE pets (id INTEGER, customer_id INTEGER, pet_name TEXT, breed TEXT, status INTEGER);
        CREATE TABLE messages (customer_id INTEGER, type INTEGER, method INTEGER, source INTEGER,
                               target_type INTEGER, create_time INTEGER, message_text TEXT);
    """)
    con.executemany("INSERT INTO customers VALUES (?,?,?)",
                    [(1, "Ada Marie", "Secretlast"), (2, "Bo", "Hiddenlast"), (3, None, None), (9, "Zed", "Other")])
    con.executemany("INSERT INTO pets VALUES (?,?,?,?,?)",
                    [(1, 1, "Rex", "Poodle", 1), (2, 1, "Old", "Pug", 0), (3, 2, "Mo", None, None)])
    con.executemany("INSERT INTO messages VALUES (?,?,?,?,?,?,?)", [
        (1, 1, 1, 4, 1, ts("2026-12-20 10:00"), "Hi, call us at (847) 555-0100 or a@b.com"),     # staff text
        (1, 2, 1, 0, 1, ts("2026-12-21 09:30"), "Tomorrow is better"),                            # inbound
        (1, 1, 1, 0, 152, ts("2026-12-19 15:05"), "Finish your booking"),                         # automatic
        (1, 2, 1, 0, 1, ts("2026-11-01 09:00"), "from before this lead record"),                  # too old
        (9, 2, 1, 0, 1, ts("2026-12-21 09:30"), "another customer"),
    ])
    return con


LEADS = [
    lead(1, "replied_not_booked", "2026-12-19 15:00", staff_texts=1, inbound_messages=1),
    lead(2, "not_contacted", "2026-12-21 08:00", consent="none", abandon_step="select_time"),
    lead(3, "contacted_no_reply", "2026-12-10 12:00"),
    lead(9, "booked", "2026-12-01 12:00", worked=False),
]


class BuildState(unittest.TestCase):
    def setUp(self):
        self.s = state.build_state(SHOP, monitor(LEADS), snapshot())
        self.by_id = {l["customer_id"]: l for l in self.s["leads"]}

    def test_only_worked_leads_are_listed_and_counts_add_up(self):
        self.assertEqual(sorted(self.by_id), [1, 2, 3])
        task = self.s["task"]
        self.assertEqual(task["worked"], 3)
        self.assertEqual(task["by_state"], {"not_contacted": 1, "contacted_no_reply": 1, "replied_not_booked": 1})
        self.assertEqual(sum(task["by_state"].values()), task["worked"])
        self.assertEqual((task["can_text"], task["cannot_text"]), (2, 1))

    def test_every_record_carries_origin_real(self):
        self.assertEqual(self.s["funnel"]["origin"], "real")
        self.assertEqual(self.s["task"]["origin"], "real")
        for l in self.s["leads"]:
            self.assertEqual(l["origin"], "real")
            self.assertEqual(l["state_origin"], "real")
            self.assertTrue(all(e["origin"] == "real" for e in l["events"]))

    def test_no_last_name_phone_or_email(self):
        text = json.dumps(self.s)
        for secret in ("Secretlast", "Hiddenlast", "555-0100", "a@b.com", "@"):
            self.assertNotIn(secret, text)
        self.assertEqual(self.by_id[1]["first_name"], "Ada")
        self.assertEqual(self.by_id[3]["first_name"], "Lead 3")      # no name on file
        self.assertIn("[phone]", text)
        self.assertIn("[email]", text)

    def test_pets_active_only(self):
        self.assertEqual(self.by_id[1]["pets"], [{"name": "Rex", "breed": "Poodle"}])
        self.assertEqual(self.by_id[2]["pets"], [{"name": "Mo", "breed": ""}])
        self.assertEqual(self.by_id[3]["pets"], [])

    def test_events_in_time_order_with_kinds(self):
        kinds = [e["kind"] for e in self.by_id[1]["events"]]
        self.assertEqual(kinds, ["created", "auto_text", "staff_text", "inbound"])
        self.assertEqual([e["kind"] for e in self.by_id[2]["events"]], ["created"])

    def test_clock_counts_minutes_from_monday_shop_time(self):
        self.assertEqual(self.s["clock"], {"week_start_local": "2026-12-21", "now_min": 1440 + 11 * 60 + 42})
        self.assertEqual(self.s["as_of"]["local"], "2026-12-22 11:42")
        self.assertEqual(self.by_id[2]["created_min"], 8 * 60)                      # Monday 08:00
        self.assertEqual(self.by_id[1]["events"][-1]["at_min"], 9 * 60 + 30)        # Monday 09:30
        self.assertEqual(self.by_id[1]["created_min"], -2 * 1440 + 15 * 60)         # Saturday 15:00

    def test_labels(self):
        self.assertEqual(self.by_id[2]["consent_label"], "Cannot be texted")
        self.assertEqual(self.by_id[2]["abandon_label"], "choosing a time")
        self.assertEqual(self.by_id[1]["state_label"], "Replied, not booked")

    def test_version_changes_with_the_data(self):
        again = state.build_state(SHOP, monitor(LEADS), snapshot())
        self.assertEqual(self.s["version"], again["version"])
        other = state.build_state(SHOP, monitor(LEADS[:2]), snapshot())
        self.assertNotEqual(self.s["version"], other["version"])


class PlanInState(unittest.TestCase):
    """Piece 3a: the planned step, the queued message and the approval queue reach state.json."""

    def setUp(self):
        import yaml
        from core import content, ledger, planner
        from core.shop import ROOT
        real = ROOT / "shops" / "liberty-dog-spa"
        self.content = content.parse(*(yaml.safe_load((real / f).read_text()) for f in
                                       ("playbooks/new-lead.yaml", "rules.yaml", "playbooks/new-lead-templates.yaml")))
        more = {"in_task": True, "record_type": "LEAD", "same_phone_as_client": False, "opt_out": None,
                "first_staff_text_at": None, "last_inbound_at": None}
        self.leads = [
            lead(1, "replied_not_booked", "2026-12-19 15:00", **{**more, "created_at": ts("2026-12-19 15:00"), "last_inbound_at": ts("2026-12-19 16:00")}),
            lead(2, "not_contacted", "2026-12-21 08:00", consent="none", **{**more, "created_at": ts("2026-12-21 08:00")}),
            lead(3, "contacted_no_reply", "2026-12-20 12:00", **{**more, "created_at": ts("2026-12-20 12:00"), "first_staff_text_at": ts("2026-12-20 13:00")}),
            lead(4, "opted_out", "2026-12-20 12:00", worked=False, consent="none", **{**more, "created_at": ts("2026-12-20 12:00"), "opt_out": "stop_word"}),
        ]
        self.mon = monitor(self.leads)
        self.led = ledger.Ledger()
        self.led.add_event(3, "declined", "simulated", at=ts("2026-12-22 10:00"))
        planner.apply(self.led, planner.evaluate(self.mon, self.led, self.content, TZ), self.content)
        plan = planner.evaluate(self.mon, self.led, self.content, TZ)
        self.s = state.build_state(SHOP, self.mon, snapshot(), plan=plan, content=self.content)
        self.by_id = {l["customer_id"]: l for l in self.s["leads"]}

    def test_a_due_lead_has_a_draft_in_the_queue(self):
        plan = self.by_id[1]["plan"]
        self.assertEqual((plan["status"], plan["step"], plan["message"]["status"], plan["message"]["origin"]),
                         ("queued", "quiet_nudge", "draft", "simulated"))
        self.assertIn("Hi Ada,", plan["message"]["text"])
        self.assertIn("Rex", plan["message"]["text"])
        self.assertNotIn("{", plan["message"]["text"])
        self.assertEqual([(q["lead_id"], q["step"], q["consent_tier"]) for q in self.s["queue"]], [("c1", "quiet_nudge", "explicit")])

    def test_a_lead_without_consent_has_no_message_and_says_why(self):
        plan = self.by_id[2]["plan"]
        self.assertEqual((plan["status"], plan["message"]), ("blocked", None))
        self.assertEqual([b["guardrail"] for b in plan["blocked"]], ["consent"])
        self.assertTrue(plan["blocked"][0]["label"])
        self.assertEqual(self.s["guardrails"]["by_guardrail"], {"consent": 1, "opt_out": 1})

    def test_closed_leads_are_listed_with_their_state(self):
        self.assertEqual(self.by_id[4]["state"], "opted_out")
        self.assertEqual(self.by_id[4]["opt_out"], {"origin": "real", "source": "stop_word"})
        self.assertEqual(self.s["task"]["closed_by_state"], {"declined": 0, "opted_out": 1, "handed_off": 0})

    def test_a_simulated_outcome_never_changes_a_real_count(self):
        three = self.by_id[3]
        self.assertEqual((three["state"], three["state_origin"]), ("contacted_no_reply", "real"))
        self.assertEqual((three["shown_state"], three["shown_state_origin"]), ("declined", "simulated"))
        self.assertEqual(three["plan"]["status"], "ended")
        task = self.s["task"]
        self.assertEqual(task["by_state"], {"not_contacted": 1, "contacted_no_reply": 1, "replied_not_booked": 1})
        self.assertEqual((task["worked"], task["in_task"], task["origin"]), (3, 4, "real"))
        self.assertEqual(self.s["simulated"]["state_changes"], {"declined": 1})
        self.assertEqual(self.s["funnel"]["origin"], "real")

    def test_without_a_plan_the_state_still_builds(self):
        bare = state.build_state(SHOP, self.mon, snapshot())
        self.assertEqual((bare["queue"], bare["leads"][0]["plan"]), ([], None))


class Mask(unittest.TestCase):
    def test_masks_phones_and_emails_keeps_the_rest(self):
        self.assertEqual(state.mask("Call 847-555-0100 or +1 (847) 555 0100, see you at 9:30 on 12/24"),
                         "Call [phone] or [phone], see you at 9:30 on 12/24")
        self.assertEqual(state.mask("write to jo.d+x@mail.example.com"), "write to [email]")
        self.assertEqual(state.mask(None), "")
        self.assertEqual(state.mask("$120 for 2 dogs"), "$120 for 2 dogs")


class Server(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state_file = Path(self.tmp.name) / "state.json"
        self.state_file.write_text('{"n": 1}')
        patcher = mock.patch.object(serve, "state_path", lambda shop: self.state_file)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server = serve.make_server(SHOP, port=0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def get(self, path, headers=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as err:
            return err.code, b"", err.headers

    def test_bound_to_loopback_only(self):
        self.assertEqual(serve.HOST, "127.0.0.1")
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_state_is_read_from_disk_with_an_etag(self):
        status, body, headers = self.get("/api/state")
        self.assertEqual((status, json.loads(body)), (200, {"n": 1}))
        etag = headers["ETag"]
        self.assertEqual(self.get("/api/state", {"If-None-Match": etag})[0], 304)
        self.state_file.write_text('{"n": 22}')
        status, body, _ = self.get("/api/state", {"If-None-Match": etag})
        self.assertEqual((status, json.loads(body)), (200, {"n": 22}))

    def test_serves_the_page_and_nothing_else(self):
        self.assertEqual(self.get("/index.html")[0], 200)
        self.assertEqual(self.get("/live-agent-notes.md")[0], 404)
        self.assertEqual(self.get("/api/other")[0], 404)
        self.assertEqual(self.get("/../data/liberty-dog-spa/leads.json")[0], 404)

    def test_other_host_names_and_writes_are_refused(self):
        self.assertEqual(self.get("/api/state", {"Host": "evil.example"})[0], 403)
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/state", data=b"{}", method="POST")
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(ctx.exception.code, 415)      # a write that is not JSON; the write endpoints are in test_approval.py


if __name__ == "__main__":
    unittest.main()
