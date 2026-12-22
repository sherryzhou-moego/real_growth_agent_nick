"""Piece T2 (docs/tag-change-plan.md): a tag carries its specifics (change A), one status per customer
with the complaint flag (change B, the data half), and the new tags.yaml format (change G, the format).

No model is ever called: the client is the stub of tests/test_model.py. No Redshift. The shop, its
snapshot, ledger and tags.yaml are made up in a temporary folder (tests/test_tags.py: Shop). Every name,
phone and message below is invented.
"""
import sqlite3
import unittest

from core import conversation, guardrails, ledger, leads, tags
from tests import test_conversation as tc
from tests import test_leads as tl
from tests import test_model as tm
from tests import test_tags as tt

LIST = [
    {"key": "limited_times", "label": "Limited times", "description": "Can only come at certain times.", "needs": "times",
     "action": "Offer only times that fit.", "rule": "prefer_slots"},
    {"key": "special_requests", "label": "Special requests", "description": "Wants the groom done a certain way.", "needs": "note",
     "action": "Put it in the booking note."},
    {"key": "replies_fast", "label": "Replies fast", "description": "Answers within the hour."},
]
KEYS = [t["key"] for t in LIST]
NEEDS = {"limited_times": "times", "special_requests": "note", "replies_fast": "none"}
IDS = {"M1": 11, "M2": 12, "M3": 13}


def tag(key, **more):
    return {"tag": key, "confidence": "high", "evidence": "M1", "days": [], "part_of_day": "", "detail": "", **more}


def answer(*found, status="neutral", evidence="M1", complaint=False):
    return {"tags": list(found), "new_tags": [], "status": status, "status_evidence": evidence, "open_complaint": complaint}


class Specifics(unittest.TestCase):
    def read(self, *found, names=()):
        stats = {}
        rows, _ = tags.read_answer(answer(*found), IDS, KEYS, NEEDS, names, stats=stats)
        return rows, stats

    def test_a_times_tag_keeps_its_days_and_part_of_the_day(self):
        rows, stats = self.read(tag("limited_times", days=["sun", "sat", "someday"], part_of_day="morning", detail="ignored"))
        self.assertEqual((rows[0]["days"], rows[0]["part_of_day"], rows[0]["detail"]), (["sat", "sun"], "morning", ""))
        self.assertFalse(tags.specifics_missing(rows[0], "times"))
        self.assertEqual((tags.specifics_text(rows[0]), stats), ("Sat, Sun, morning", {}))

    def test_a_tag_that_needs_specifics_and_has_none_is_kept_and_marked_missing(self):
        rows, stats = self.read(tag("limited_times", part_of_day="any"), tag("special_requests"))
        self.assertEqual([r["tag"] for r in rows], ["limited_times", "special_requests"])
        self.assertTrue(tags.specifics_missing(rows[0], "times") and tags.specifics_missing(rows[1], "note"))
        self.assertEqual(stats, {"specifics missing": 2})
        only_part, _ = self.read(tag("limited_times", part_of_day="evening"))          # any day, evenings: that is a specific
        self.assertFalse(tags.specifics_missing(only_part[0], "times"))

    def test_a_detail_with_a_phone_an_email_a_name_or_a_sensitive_word_is_dropped_and_the_tag_stays(self):
        for bad in ("call 312-555-0142 first", "write to a@b.example", "reach her @ home", "ask for Quill at the desk",
                    "the dog has an allergy", "cannot afford the full groom", "the owner's husband brings the dog",
                    "{owner_first_name} wants a bow", "see [phone]", "order 5550142"):
            rows, stats = self.read(tag("special_requests", detail=bad), names=["Nora Quill"])
            self.assertEqual((rows[0]["tag"], rows[0]["detail"]), ("special_requests", ""), bad)
            self.assertEqual(stats, {"detail dropped": 1, "specifics missing": 1}, bad)
        rows, stats = self.read(tag("special_requests", detail="  no   shaving, short ears " + "x" * 90))
        self.assertTrue(rows[0]["detail"].startswith("no shaving, short ears"))
        self.assertEqual((len(rows[0]["detail"]), stats), (tags.MAX_DETAIL, {}))

    def test_a_tag_that_needs_nothing_carries_nothing(self):
        rows, _ = self.read(tag("replies_fast", days=["mon"], part_of_day="morning", detail="always in a minute"))
        self.assertEqual((rows[0]["days"], rows[0]["part_of_day"], rows[0]["detail"]), ([], "", ""))

    def test_the_schema_asks_for_the_specifics_one_status_and_the_flag(self):
        schema = tags.tag_schema(KEYS)
        item = schema["properties"]["tags"]["items"]
        self.assertEqual(item["properties"]["days"]["items"]["enum"], list(tags.DAYS))
        self.assertTrue({"days", "part_of_day", "detail"} <= set(item["required"]))
        self.assertEqual(schema["properties"]["status"], {"type": "string", "enum": ["satisfied", "neutral", "confused", "unhappy", "angry"]})
        self.assertTrue({"status", "status_evidence", "open_complaint"} <= set(schema["required"]))
        system = tags.tag_system(LIST)[0]
        self.assertIn("limited_times: Limited times. Can only come at certain times. [needs times]", system)
        self.assertIn("[needs a note]", system)
        self.assertIn("- unhappy:", system)


class Status(unittest.TestCase):
    def test_the_customer_wrote_nothing_means_no_status_whatever_the_model_says(self):
        self.assertIsNone(tags.read_status(answer(status="angry", complaint=True), [], []))
        self.assertIsNone(tags.read_status({"tags": [], "new_tags": []}, ["M1"], ["hello"]))       # an answer without a status
        self.assertIsNone(tags.read_status(answer(status="furious"), ["M1"], ["hello"]))

    def test_the_evidence_is_a_message_of_the_customer(self):
        got = tags.read_status(answer(status="unhappy", evidence="M2"), ["M1", "M3"], ["a", "b"])     # M2 is the shop's
        self.assertEqual((got["status"], got["evidence"], got["last"]), ("unhappy", "M3", "M3"))
        self.assertEqual(tags.read_status(answer(evidence="M1"), ["M1", "M3"], ["a", "b"])["evidence"], "M1")

    def test_a_complaint_word_adds_the_flag_and_never_removes_one(self):
        calm = tags.read_status(answer(status="neutral"), ["M1"], ["I would like a refund for the last visit, thank you."])
        self.assertEqual((calm["status"], calm["open_complaint"], calm["complaint_source"]), ("neutral", True, "words"))
        said = tags.read_status(answer(complaint=True), ["M1"], ["The cut was uneven, please fix it."])
        self.assertEqual((said["open_complaint"], said["complaint_source"]), (True, "model"))
        none = tags.read_status(answer(), ["M1"], ["Do you have Saturday times?"])
        self.assertEqual((none["open_complaint"], none["complaint_source"]), (False, ""))
        for text in ("I want my money back", "this is unacceptable", "I will leave a bad review", "I am filing a complaint"):
            self.assertTrue(guardrails.mentions_complaint(text), text)
        for text in ("", None, "Can I review the price list?", "See you Saturday"):
            self.assertFalse(guardrails.mentions_complaint(text), text)


class Rows(unittest.TestCase):
    def test_specifics_are_stored_and_a_conversation_never_replaces_the_real_ones(self):
        led = ledger.Ledger()
        led.set_tags(7, [{"tag": "limited_times", "confidence": "high", "evidence_message_id": 3, "days": ["sat"], "part_of_day": "morning"}])
        led.set_tags(7, [{"tag": "limited_times", "confidence": "low", "days": ["mon"], "detail": "x"}], origin="simulated")
        rows = led.tags()[7]
        self.assertEqual([(r["origin"], r["days"], r["part_of_day"], r["detail"]) for r in rows],
                         [("real", "sat", "morning", ""), ("simulated", "mon", "", "x")])
        led.reset_simulated()
        self.assertEqual([(r["origin"], r["days"]) for r in led.tags()[7]], [("real", "sat")])

    def test_an_older_ledger_file_gets_the_new_columns_and_tables(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = folder + "/state.sqlite"
            con = sqlite3.connect(path)
            con.execute("CREATE TABLE lead_tags (id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL, tag TEXT NOT NULL, "
                        "confidence TEXT NOT NULL DEFAULT '', evidence_message_id INTEGER, origin TEXT NOT NULL, "
                        "note TEXT NOT NULL DEFAULT '', created_at INTEGER NOT NULL)")
            con.execute("INSERT INTO lead_tags (customer_id, tag, origin, created_at) VALUES (7, 'replies_fast', 'real', 1)")
            con.commit()
            con.close()
            led = ledger.Ledger(path)
            self.addCleanup(led.close)
            self.assertEqual([(r["tag"], r["days"], r["detail"]) for r in led.tags()[7]], [("replies_fast", "", "")])
            self.assertEqual(led.statuses(), {})
            self.assertEqual(led.con.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()[0], ledger.SCHEMA_VERSION)

    def test_one_real_status_and_one_conversation_status_and_the_conversation_one_is_in_force(self):
        led = ledger.Ledger()
        self.assertIsNone(led.lead_status(7))                                    # no row = unknown
        led.set_lead_status(7, "neutral", "real", evidence_message_id=3, last_message_id=3, since=100)
        led.set_lead_status(7, "unhappy", "simulated", open_complaint=True, note="conversation message 5", last_message_id=5, since=200,
                            complaint_source="model")
        led.set_lead_status(7, "unhappy", "typed", open_complaint=True, note="conversation message 6", last_message_id=6, since=300)
        rows = led.statuses()[7]
        self.assertEqual([(r["origin"], r["status"]) for r in rows], [("real", "neutral"), ("typed", "unhappy")])   # simulated and typed are one side
        now = led.lead_status(7)
        self.assertEqual((now["status"], now["origin"], now["open_complaint"], now["since"]), ("unhappy", "typed", 1, 200))   # unhappy since message 5
        self.assertEqual([(h["origin"], h["status"]) for h in led.status_history(7)], [("simulated", "unhappy")])
        led.reset_simulated()
        self.assertEqual([(r["origin"], r["status"]) for r in led.statuses()[7]], [("real", "neutral")])
        self.assertEqual(led.status_history(7), [])
        with self.assertRaises(ValueError):
            led.set_lead_status(7, "furious")
        with self.assertRaises(sqlite3.IntegrityError):
            led.set_lead_status(7, "angry", "imagined")

    def test_a_status_the_user_cleared_comes_back_only_with_a_newer_message(self):
        led = ledger.Ledger()
        led.set_lead_status(7, "angry", "real", open_complaint=True, evidence_message_id=3, last_message_id=3, since=100)
        self.assertEqual(led.clear_lead_status(7, at=500), 1)
        self.assertEqual(led.clear_lead_status(7), 0)
        self.assertEqual(led.lead_status(7)["cleared_at"], 500)
        self.assertFalse(led.set_lead_status(7, "angry", "real", open_complaint=True, evidence_message_id=3, last_message_id=3, since=100))
        self.assertEqual(led.lead_status(7)["cleared_at"], 500)                 # the same messages: it stays cleared
        self.assertTrue(led.set_lead_status(7, "unhappy", "real", evidence_message_id=4, last_message_id=4, since=900))
        now = led.lead_status(7)
        self.assertEqual((now["status"], now["cleared_at"], now["open_complaint"]), ("unhappy", None, 0))
        led.reset_simulated()                                                   # a real status is never removed by a reset
        self.assertEqual(led.lead_status(7)["status"], "unhappy")


class Run(tt.Shop):
    """Lead 1 wrote twice (M1, M3) and the staff once (M2). Lead 3 only got a text the staff typed."""

    def setUp(self):
        super().setUp()
        con = sqlite3.connect(self.shop.snapshot_path)
        con.execute("INSERT INTO messages VALUES (?,?,?,?,?,?,?)", tt.says(3, 5, "Hi, still looking for a groom?", "staff"))
        con.commit()
        self.since = {r[0]: r[1] for r in con.execute("SELECT rowid, create_time FROM messages")}
        con.close()
        tags.save_list(self.shop, LIST, approved=True)

    def run_with(self, *answers, **more):
        stub = tm.Stub(*[tm.answer(a) if isinstance(a, dict) else a for a in answers])
        code, said = self.out(tags.run, self.shop, client=stub, **more)
        return stub, said

    def test_the_run_stores_specifics_and_one_status_and_a_lead_who_wrote_nothing_stays_unknown(self):
        one = answer(tag("limited_times", days=["sat"], part_of_day="morning"), tag("special_requests", detail="ask for Owner1 Last1"),
                     status="unhappy", evidence="M3")
        stub, said = self.run_with(one, answer(status="angry", complaint=True))
        self.assertEqual(len(stub.requests), 2)                                  # leads 1 and 3
        led = self.led()
        rows = led.tags()[1]
        self.assertEqual([(r["tag"], r["days"], r["part_of_day"], r["detail"]) for r in rows],
                         [("limited_times", "sat", "morning", ""), ("special_requests", "", "", "")])      # a name: the detail is dropped
        mood = led.lead_status(1)
        last = self.rowids["Thanks, that works."]
        self.assertEqual((mood["status"], mood["origin"], mood["open_complaint"], mood["evidence_message_id"], mood["last_message_id"],
                          mood["since"]), ("unhappy", "real", 0, last, last, self.since[last]))
        self.assertIsNone(led.lead_status(3))                                    # only the staff wrote: unknown, no row
        self.assertEqual(sorted(led.statuses()), [1])
        self.assertIn("a detail dropped by the checks 1", said)
        self.assertIn("status set 1", said)
        for gone in ("Owner1", "Last1", "Thanks, that works"):
            self.assertNotIn(gone, said)

    def test_a_failed_call_keeps_the_last_status_and_a_run_again_replaces_it(self):
        self.run_with(answer(status="unhappy"), answer())
        self.run_with(tm.answer(text="not json"), tm.answer(text="not json"), again=True)
        led = self.led()
        self.assertEqual(led.lead_status(1)["status"], "unhappy")
        led.close()
        self.run_with(answer(status="satisfied"), answer(), again=True)
        led = self.led()
        self.assertEqual(led.lead_status(1)["status"], "satisfied")
        self.assertEqual([h["status"] for h in led.status_history(1)], ["unhappy"])

    def test_the_page_shows_specifics_the_status_its_date_and_the_flag_and_the_user_can_clear_it(self):
        self.run_with(answer(tag("limited_times", days=["sat", "sun"], part_of_day="morning"), tag("special_requests", detail="no shaving"),
                             tag("replies_fast"), status="angry", evidence="M1", complaint=True), answer())
        lead = {l["id"]: l for l in self.page()["leads"]}
        got = {t["key"]: t for t in lead["c1"]["tags"]}
        self.assertEqual((got["limited_times"]["specifics"], got["limited_times"]["days"], got["limited_times"]["specifics_missing"]),
                         ("Sat, Sun, morning", ["sat", "sun"], False))
        self.assertEqual((got["special_requests"]["specifics"], got["replies_fast"]["specifics"], got["replies_fast"]["needs"]),
                         ("no shaving", "", "none"))
        mood = lead["c1"]["status"]
        self.assertEqual((mood["key"], mood["label"], mood["origin"], mood["open_complaint"], mood["complaint_source"], mood["cleared"]),
                         ("angry", "Status: angry", "real", True, "model", False))
        self.assertRegex(mood["since_local"], r"^2026-12-21$")
        self.assertIn("[phone]", mood["evidence"]["text"])
        self.assertNotIn("Last1", mood["evidence"]["text"])
        self.assertIsNone(lead["c3"]["status"])                                  # unknown
        self.assertIsNone(lead["c2"]["status"])
        page = self.page()["tags"]
        self.assertEqual((page["statuses"]["angry"], page["open_complaints"], page["specifics"]["limited_times"]), (1, 1, {"with": 1, "missing": 0}))

        status, body, _ = self.post("/api/leads/c1/clear-status")
        self.assertEqual((status, body), (200, {"ok": True, "cleared": 1}))
        self.assertEqual(self.post("/api/leads/c1/clear-status", {"x": 1})[0], 400)
        mood = {l["id"]: l for l in self.page()["leads"]}["c1"]["status"]
        self.assertEqual((mood["cleared"], mood["key"]), (True, "angry"))
        _, said = self.run_with(answer(status="angry", complaint=True), answer(), again=True)      # the same messages again
        self.assertIn("status kept as you cleared it 1", said)
        self.assertTrue({l["id"]: l for l in self.page()["leads"]}["c1"]["status"]["cleared"])

    def test_the_command_prints_counts_per_tag_and_per_status_and_the_review_file_shows_them(self):
        self.run_with(answer(tag("limited_times"), tag("special_requests", detail="no shaving"), status="confused"), answer())
        code, said = self.out(tags.status, self.shop)
        self.assertIn("needs times: 0 with specifics, 1 without", said)
        self.assertIn("needs note: 1 with specifics, 0 without", said)
        self.assertIn("rule prefer_slots", said)
        self.assertIn("tags with no action: 1 of 3", said)
        self.assertIn("confused 1, unhappy 0, angry 0, unknown 4", said)
        self.assertIn("open complaint: 0", said)
        self.assertEqual(self.out(tags.review, self.shop)[0], 0)
        text = (self.shop.snapshot_path.parent / tags.REVIEW_NAME).read_text()
        for kept in ("<i>no shaving</i>", "specifics missing", "Status: confused", "no open complaint"):
            self.assertIn(kept, text)
        for gone in ("Last1", "312-555", "a@b.example"):
            self.assertNotIn(gone, text + said)

    def test_the_dry_run_says_how_many_leads_can_have_a_status(self):
        _, said = self.out(tags.run, self.shop, dry_run=True)
        self.assertIn("2 would be one call each", said)
        self.assertIn("a status can be read: 1", said)
        self.assertEqual(self.led().statuses(), {})


class File(tt.Shop):
    def test_the_file_keeps_needs_action_rule_and_the_statuses(self):
        tags.save_list(self.shop, LIST + [{"key": "odd", "label": "Odd", "description": "", "needs": "everything", "rule": "delete_lead"}],
                       approved=True, statuses=[{"key": "unhappy", "label": "Not pleased", "description": "Says so quietly."},
                                                {"key": "furious", "label": "Furious", "description": "Not a status."}])
        got = tags.load_list(self.shop)
        by = {t["key"]: t for t in got["tags"]}
        self.assertEqual((by["limited_times"]["needs"], by["limited_times"]["rule"], by["limited_times"]["action"]),
                         ("times", "prefer_slots", "Offer only times that fit."))
        self.assertEqual((by["replies_fast"]["needs"], by["replies_fast"]["rule"], by["replies_fast"]["action"]), ("none", "", ""))
        self.assertEqual((by["odd"]["needs"], by["odd"]["rule"]), ("none", ""))          # a name code does not know is ignored
        self.assertEqual([s["key"] for s in got["statuses"]], list(tags.STATUSES))       # always the five, in order
        self.assertEqual({s["key"]: s["label"] for s in got["statuses"]}["unhappy"], "Not pleased")
        self.assertEqual({s["key"]: s["label"] for s in got["statuses"]}["angry"], "Status: angry")      # the default
        self.out(tags.approve, self.shop)                                                 # a command rewrites the file
        again = tags.load_list(self.shop)
        self.assertEqual(again["tags"], got["tags"])
        self.assertEqual(again["statuses"], got["statuses"])
        self.assertNotIn("status_", tags.list_path(self.shop).read_text().split("statuses:")[1])

    def test_the_shops_own_list_has_eighteen_tags_five_statuses_and_stays_approved(self):
        from tests import test_approval as base
        import yaml
        data = yaml.safe_load((base.REAL / tags.FILE_NAME).read_text())
        self.assertTrue(data["approved"])
        self.assertEqual(([s["key"] for s in data["statuses"]], len(data["tags"])), (list(tags.STATUSES), 18))
        self.assertFalse([t["key"] for t in data["tags"] if t["key"].startswith("status_")])
        self.assertTrue(all(t.get("needs") in tags.NEEDS and t.get("rule", "prefer_slots") in tags.RULES for t in data["tags"]))
        self.assertEqual((sum(bool(t.get("action")) for t in data["tags"]), sum(bool(t.get("rule")) for t in data["tags"])), (15, 5))      # piece T3 added quote_price on "asks about price"


class Live(tc.Shop):
    def test_a_conversation_sets_its_own_status_and_never_the_real_one(self):
        said = {"tags": [], "new_tags": [], "status": "angry", "status_evidence": "M9", "open_complaint": True}
        ctx = self.ctx(tm.answer(said), tc.reply(), tm.answer(text="not json"), tc.reply(), tag_list=True)
        self.led.set_lead_status(1, "satisfied", "real", evidence_message_id=3, last_message_id=3, since=50)
        conversation.customer_says(ctx, 1, "Nobody answered me for days.")
        rows = self.led.statuses()[1]
        self.assertEqual([(r["origin"], r["status"], r["open_complaint"]) for r in rows], [("real", "satisfied", 0), ("simulated", "angry", 1)])
        self.assertTrue(rows[1]["note"].startswith("conversation message "))
        self.assertIsNone(rows[1]["evidence_message_id"])
        self.assertEqual(self.led.lead_status(1)["status"], "angry")             # the conversation's status is in force
        self.assertIn("- angry:", self.stub.requests[0]["system"][0]["text"])
        conversation.customer_says(ctx, 1, "Hello?")                             # the tagger's answer is unusable
        self.assertEqual(self.led.lead_status(1)["status"], "angry")             # the last status stays
        self.led.reset_simulated()
        self.assertEqual([(r["origin"], r["status"]) for r in self.led.statuses()[1]], [("real", "satisfied")])


class History(tl.History):
    for _name in dir(tl.History):           # the fixture only: its own tests already run in test_leads
        if _name.startswith("test_"):
            locals()[_name] = None

    def test_a_tag_and_a_status_count_only_when_the_message_behind_them_is_older_than_the_booking(self):
        early, late = tl.ts("2026-12-02 09:00"), tl.ts("2026-12-04 09:00")          # lead 2 booked on 2026-12-03
        tagged = {"labels": {"asks_about_price": "Asks about price", "limited_times": "Limited times"}, "statuses": list(tags.STATUSES),
                  "leads": {2: {"tags": {"limited_times": early, "asks_about_price": late}, "status": ("unhappy", late)},
                            4: {"tags": {"asks_about_price": tl.ts("2026-12-01 13:05")}, "status": ("neutral", tl.ts("2026-12-01 13:05"))}}}
        s = leads.signals(self.data, tagged)
        by_tag, by_mood = ({r["group"]: (r["leads"], r["booked"]) for r in g["rows"]} for g in s["tag_signals"])
        self.assertEqual(by_tag, {"Asks about price": (1, 0), "Limited times": (1, 1)})
        self.assertEqual((by_mood["neutral"], by_mood["unknown"], "unhappy" in by_mood), ((1, 0), (s["base"]["leads"] - 1, s["base"]["booked"]), False))
        self.assertEqual(s["needs_tags"], [])
        self.assertEqual(leads.signals(self.data)["tag_signals"], [])


if __name__ == "__main__":
    unittest.main()
