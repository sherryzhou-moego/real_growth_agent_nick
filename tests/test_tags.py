"""Piece 6: lead tags. The tag list from sampled threads, the tagger, the ledger rows, the page data.

No model is ever called: the client is the stub of tests/test_model.py. No Redshift. Nothing touches
the real shop: the shop, its snapshot, ledger and tags.yaml are made up in a temporary folder
(tests/test_approval.py: Endpoints). Every name, phone and message below is invented.
"""
import dataclasses
import json
import sqlite3
import stat
import unittest
import unittest.mock

from core import apikey, ledger, outgoing, state, tags
from runtime import cli
from tests import test_approval as base
from tests import test_model as tm

T0 = base.at("2026-12-21 10:00")        # when the made-up leads were created
LIST = {"tags": [{"key": "asks_about_price", "label": "Asks about price", "description": "Asks what a service costs.", "threads": 2},
                 {"key": "replies_fast", "label": "Replies fast", "description": "Answers within the hour.", "threads": 1}]}


def says(cid, minutes, text, kind="inbound"):
    codes = {"inbound": (2, 1, 0, 1), "staff": (1, 1, 4, 1), "auto": (1, 1, 0, 501)}[kind]
    return (cid, *codes, T0 + minutes * 60, text)


class Shop(base.Endpoints):
    """Leads 1 to 5 (Owner1 Last1 with Pet1, ...). Lead 1 wrote, lead 2 only got automatic messages,
    leads 3 to 5 have no message. Customer 9 wrote too but is not a lead."""

    for _name in dir(base.Endpoints):       # the fixture only: its own tests already run in test_approval
        if _name.startswith("test_"):
            locals()[_name] = None

    def setUp(self):
        super().setUp()
        self.shop = dataclasses.replace(self.shop, use_message_text=True)
        con = sqlite3.connect(self.shop.snapshot_path)
        con.execute("ALTER TABLE pets ADD COLUMN weight TEXT")
        con.execute("INSERT INTO customers VALUES (9, 'Nora', 'Quill')")
        con.executemany("INSERT INTO messages VALUES (?,?,?,?,?,?,?)", [
            says(1, 5, "Hi, this is Owner1 Last1. How much is a groom for Pet1? Call me on 312-555-0142 or a@b.example"),
            says(1, 9, "Hi Owner1, a groom starts at sixty dollars.", "staff"),
            says(1, 12, "Your appointment is confirmed.", "auto"),
            says(1, 14, "Thanks, that works."),
            says(2, 5, "Reminder: your booking is not finished.", "auto"),
            says(9, 5, "Can Quill come in on Friday? Owner1 told me about you."),
        ])
        con.commit()
        self.rowids = {r[0]: r[1] for r in con.execute("SELECT message_text, rowid FROM messages")}
        con.close()

    def led(self):
        led = ledger.Ledger(str(ledger.ledger_path(self.shop)))
        self.addCleanup(led.close)
        return led

    def approved_list(self):
        tags.save_list(self.shop, LIST["tags"], approved=True)

    def out(self, fn, *a, **k):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = fn(*a, **k)
        return code, buf.getvalue()


class NeverATag(unittest.TestCase):
    def test_a_sensitive_tag_is_dropped_whatever_it_is_called(self):
        for raw in ({"key": "health_issue", "label": "Pet health", "description": ""},
                    {"key": "budget", "label": "Tight budget", "description": "Cannot afford the full groom."},
                    {"key": "x_group", "label": "Church group", "description": ""},
                    {"key": "big", "label": "Big family", "description": ""}):
            self.assertIsNone(tags.clean_tag(raw), raw)
        self.assertEqual(tags.clean_tag({"key": "Asks About Price!", "label": "Asks about price", "description": "x"})["key"],
                         "asks_about_price")
        self.assertIsNone(tags.clean_tag({"key": "no_signal", "label": "No signal", "description": ""}))


class TagList(Shop):
    def test_the_threads_are_sampled_from_everyone_who_wrote_and_scrubbed(self):
        con = tags._snapshot(self.shop)
        self.addCleanup(con.close)
        self.assertEqual(tags.sample(con), [1, 9])          # lead 2 only got automatic messages
        jobs = tags.list_requests(self.shop, con, batch=50)
        self.assertEqual((len(jobs), jobs[0]["threads"]), (1, 2))
        text = jobs[0]["request"]["messages"][0]["content"]
        for gone in ("Owner1", "Last1", "Pet1", "Quill", "Nora", "312", "a@b.example", "appointment is confirmed"):
            self.assertNotIn(gone, text)
        for kept in ("{owner_first_name}", "{pet_name}", "[phone]", "[email]", "customer:", "shop staff:",
                     "automatic messages from the shop: 1", "(day 1, "):
            self.assertIn(kept, text)
        self.assertEqual(outgoing.problems(jobs[0]["request"], jobs[0]["names"]), [])
        self.assertNotIn("L-0", text)                       # plan section 2: no lead facts in this call

    def test_propose_writes_names_and_counts_for_the_user_and_nothing_is_approved(self):
        merged = {"tags": [{"key": "asks_about_price", "label": "Asks about price", "description": "Asks what a service costs.",
                            "from": ["C1", "C3"]},
                           {"key": "pet_health", "label": "Pet health", "description": "Mentions an illness.", "from": ["C2"]}]}
        first = {"tags": LIST["tags"][:1] + [{"key": "money", "label": "Low income", "description": "", "threads": 1}]}
        stub = tm.Stub(tm.answer(first), tm.answer(LIST), tm.answer(merged))
        code, said = self.out(tags.propose, self.shop, client=stub, batch=1)
        self.assertEqual((code, len(stub.requests)), (0, 3))
        self.assertNotIn("customer:", stub.requests[2]["messages"][0]["content"])      # the merge call sees no message
        got = tags.load_list(self.shop)
        self.assertEqual((got["approved"], got["threads_read"]), (False, 2))
        self.assertEqual([(t["key"], t["threads"]) for t in got["tags"]], [("asks_about_price", 2)])   # 1 + 2, capped at the threads read
        written = tags.list_path(self.shop).read_text()
        for gone in ("Owner1", "Pet1", "How much", "pet_health", "Low income"):
            self.assertNotIn(gone, written + said)
        led = self.led()
        self.assertEqual([(c["call"], c["outcome"], c["sent"]) for c in led.calls()], [("tag_list", "written", 1)] * 3)
        self.assertEqual({c["model"] for c in led.calls()}, {"claude-opus-5-6"})       # the list is proposed on the main model
        self.assertEqual(led.tags(), {})                    # proposing tags nobody

    def test_no_key_or_the_switch_off_means_no_call_and_no_file(self):
        code, said = self.out(tags.propose, self.shop)
        self.assertEqual(code, 1)
        self.assertIn("No API key", said)
        off = dataclasses.replace(self.shop, use_message_text=False)
        stub = tm.Stub()
        for fn in (tags.propose, tags.run):
            code, said = self.out(fn, off, client=stub)
            self.assertEqual(code, 1)
            self.assertIn("use_message_text", said)
        self.assertEqual(stub.requests, [])
        self.assertFalse(tags.list_path(self.shop).exists())

    def test_an_approved_list_is_not_replaced_unless_asked(self):
        self.approved_list()
        stub = tm.Stub()
        self.assertEqual(self.out(tags.propose, self.shop, client=stub)[0], 1)
        self.assertEqual(stub.requests, [])
        self.assertEqual(self.out(tags.propose, self.shop, client=tm.Stub(tm.answer(LIST)), again=True)[0], 0)
        self.assertFalse(tags.load_list(self.shop)["approved"])

    def test_a_sensitive_tag_typed_into_the_file_is_not_loaded(self):
        tags.save_list(self.shop, LIST["tags"] + [{"key": "religion", "label": "Religion", "description": ""}], approved=True)
        got = tags.load_list(self.shop)
        self.assertEqual(([t["key"] for t in got["tags"]], got["dropped"]), (["asks_about_price", "replies_fast"], 1))


class Tagger(Shop):
    GOOD = {"tags": [{"tag": "asks_about_price", "confidence": "high", "evidence": "M1"},
                     {"tag": "replies_fast", "confidence": "low", "evidence": "M9"},          # a message that was not shown
                     {"tag": "made_up", "confidence": "high", "evidence": "M1"}],             # not on the list
            "new_tags": []}

    def test_the_list_must_be_approved_first(self):
        tags.save_list(self.shop, LIST["tags"], approved=False)
        stub = tm.Stub()
        code, said = self.out(tags.run, self.shop, client=stub)
        self.assertEqual((code, stub.requests), (1, []))
        self.assertIn("not approved", said)
        self.assertEqual(self.out(tags.approve, self.shop)[0], 0)
        self.assertTrue(tags.load_list(self.shop)["approved"])

    def test_leads_only_one_call_per_lead_with_messages_and_no_signal_for_the_rest(self):
        self.approved_list()
        stub = tm.Stub(tm.answer(self.GOOD))
        code, said = self.out(tags.run, self.shop, client=stub)
        self.assertEqual((code, len(stub.requests)), (0, 1))
        rows = self.led().tags()
        self.assertEqual(sorted(rows), [1, 2, 3, 4, 5])                 # customer 9 wrote, but is not a lead
        self.assertEqual([(r["tag"], r["confidence"], r["origin"], r["evidence_message_id"]) for r in rows[1]],
                         [("asks_about_price", "high", "real", min(self.rowids.values()))])
        self.assertEqual({(rows[i][0]["tag"], rows[i][0]["note"]) for i in (2, 3)},
                         {("no_signal", "automatic messages only"), ("no_signal", "no messages")})
        for name in ("Owner", "Last1", "Pet1", "How much"):
            self.assertNotIn(name, said)

    def test_the_request_holds_a_token_the_scrubbed_messages_and_the_list(self):
        self.approved_list()
        stub = tm.Stub(tm.answer(self.GOOD))
        self.out(tags.run, self.shop, client=stub)
        request = stub.requests[0]
        user, system = request["messages"][0]["content"], request["system"][0]["text"]
        self.assertIn("lead: L-0001", user)
        self.assertIn("M1 (day 1, ", user)
        self.assertIn("asks_about_price: Asks about price", system)
        self.assertIn("Never a tag", system)
        for gone in ("Owner1", "Last1", "Pet1", "312", "a@b.example", "you cannot see what it said"):
            self.assertNotIn(gone, user)
        self.assertEqual(request["output_config"]["format"]["schema"]["properties"]["tags"]["items"]["properties"]["tag"]["enum"],
                         ["asks_about_price", "replies_fast"])
        call = self.led().calls()[0]
        self.assertEqual((call["call"], call["customer_id"], call["outcome"], call["sent"]), ("tagger", 1, "written", 1))
        self.assertEqual((request["model"], call["model"]), ("claude-haiku-5-5", "claude-haiku-5-5"))

    def test_no_usable_tag_is_no_signal_and_an_unusable_answer_tags_nothing(self):
        self.approved_list()
        self.out(tags.run, self.shop, client=tm.Stub(tm.answer(text="not json")))
        led = self.led()
        self.assertNotIn(1, led.tags())
        self.assertEqual(led.calls()[0]["outcome"], "invalid")
        self.out(tags.run, self.shop, client=tm.Stub(tm.answer({"tags": [], "new_tags": []})))
        row = self.led().tags()[1][0]
        self.assertEqual((row["tag"], row["note"], row["evidence_message_id"]), ("no_signal", "the model found none", None))

    def test_a_tagged_lead_is_not_tagged_again_unless_asked(self):
        self.approved_list()
        self.out(tags.run, self.shop, client=tm.Stub(tm.answer(self.GOOD)))
        stub = tm.Stub()
        self.out(tags.run, self.shop, client=stub)
        self.assertEqual(stub.requests, [])
        self.out(tags.run, self.shop, client=stub, again=True)
        self.assertEqual(len(stub.requests), 1)

    def test_a_new_tag_applies_only_after_the_user_accepts(self):
        self.approved_list()
        new = {"tags": [], "new_tags": [{"label": "Wants weekends", "description": "Asks for Saturday or Sunday.",
                                         "confidence": "medium", "evidence": "M3"}]}
        self.out(tags.run, self.shop, client=tm.Stub(tm.answer(new)))
        led = self.led()
        self.assertEqual([r["tag"] for r in led.tags()[1]], ["no_signal"])
        self.assertEqual([(p["key"], p["status"]) for p in led.tag_proposals()], [("wants_weekends", "proposed")])
        self.assertNotIn("wants_weekends", [t["key"] for t in tags.load_list(self.shop)["tags"]])
        led.close()
        self.assertEqual(self.out(tags.decide, self.shop, "wants_weekends", True)[0], 0)
        led = self.led()
        self.assertEqual([(r["tag"], r["confidence"]) for r in led.tags()[1]], [("wants_weekends", "medium")])
        self.assertEqual(led.tag_proposals(), [])
        self.assertIn("wants_weekends", [t["key"] for t in tags.load_list(self.shop)["tags"]])

    def test_a_sensitive_new_tag_is_never_proposed(self):
        self.approved_list()
        new = {"tags": [], "new_tags": [{"label": "Dog has a medical condition", "description": "", "confidence": "high", "evidence": "M1"}]}
        self.out(tags.run, self.shop, client=tm.Stub(tm.answer(new)))
        self.assertEqual(self.led().tag_proposals(), [])

    def test_a_refused_request_is_not_sent_and_the_lead_stays_untagged(self):
        self.approved_list()
        stub = tm.Stub()
        with unittest.mock.patch.object(tags.tools, "owner_names", lambda con, ids: ["customer"]):
            with unittest.mock.patch.object(tags, "_forms_pattern", lambda names: None):
                self.out(tags.run, self.shop, client=stub)
        led = self.led()
        self.assertEqual(stub.requests, [])
        self.assertNotIn(1, led.tags())
        self.assertEqual([(c["outcome"], c["sent"], c["request"]) for c in led.calls()], [("refused", 0, None)])

    def test_the_dry_run_calls_nothing_and_writes_nothing(self):
        self.approved_list()
        code, said = self.out(tags.run, self.shop, dry_run=True)
        self.assertEqual(code, 0)
        self.assertIn("1 would be one call each", said)
        led = self.led()
        self.assertEqual((led.tags(), led.calls()), ({}, []))


class Cleaned(Shop):
    """Piece T1, change C: the text is cleaned before it is read. Lead 3's only message is a quoted old email;
    lead 4 wrote an email in web code with a quote under it. Both emails are invented."""

    def setUp(self):
        super().setUp()
        con = sqlite3.connect(self.shop.snapshot_path)
        con.executemany("INSERT INTO messages VALUES (?,?,?,?,?,?,?)", [
            says(3, 5, "On Mon, Dec 21, 2026 at 9:04 AM Made Up Spa <hello@mail.example.com> wrote: > Your visit is on Friday. > > Reply to confirm."),
            says(4, 5, "<html><head><style>p{margin:0}</style></head><body><p>Do you have <b>Saturday</b> times?</p></body></html> "
                       "On Dec 21, 2026, at 9:04 AM, Made Up Spa wrote: > the old words of the shop"),
        ])
        con.commit()
        con.close()

    def test_the_tagger_gets_the_cleaned_text_and_an_email_that_is_only_a_quote_is_no_signal(self):
        self.approved_list()
        stub = tm.Stub(tm.answer(Tagger.GOOD))
        self.out(tags.run, self.shop, client=stub)
        self.assertEqual(len(stub.requests), 2)                          # leads 1 and 4; lead 3 has nothing of its own
        user = stub.requests[1]["messages"][0]["content"]
        self.assertIn("customer: Do you have Saturday times?", user)
        for gone in ("<p>", "margin", "the old words", "wrote:"):
            self.assertNotIn(gone, user)
        rows = self.led().tags()
        self.assertEqual((rows[3][0]["tag"], rows[3][0]["note"]), ("no_signal", "no messages"))

    def test_the_dry_runs_print_what_was_cleaned(self):
        self.approved_list()
        _, said = self.out(tags.run, self.shop, dry_run=True)
        self.assertIn("2 would be one call each", said)
        self.assertIn("messages cleaned: 2   messages empty after cleaning: 1", said)
        _, said = self.out(tags.propose, self.shop, dry_run=True)
        self.assertIn("messages cleaned: 2   messages empty after cleaning: 1", said)

    def test_the_page_shows_the_cleaned_message_behind_a_tag(self):
        self.approved_list()
        self.out(tags.run, self.shop, client=tm.Stub(tm.answer(Tagger.GOOD), tm.answer(Tagger.GOOD)))
        lead = {l["id"]: l for l in self.page()["leads"]}
        self.assertEqual(lead["c4"]["tags"][0]["evidence"]["text"], "Do you have Saturday times?")


class Rows(unittest.TestCase):
    def test_tags_of_a_conversation_never_replace_the_tags_from_real_history(self):
        led = ledger.Ledger()
        led.set_tags(7, [{"tag": "replies_fast", "confidence": "high", "evidence_message_id": 3}])
        led.set_tags(7, [{"tag": "asks_about_price", "confidence": "low", "evidence_message_id": None}], origin="simulated")
        led.set_tags(7, [], origin="typed", note="x")
        self.assertEqual([(r["tag"], r["origin"]) for r in led.tags()[7]],
                         [("replies_fast", "real"), ("asks_about_price", "simulated"), ("no_signal", "typed")])
        led.reset_simulated()
        self.assertEqual([(r["tag"], r["origin"]) for r in led.tags()[7]], [("replies_fast", "real")])
        with self.assertRaises(sqlite3.IntegrityError):
            led.set_tags(7, [{"tag": "x", "confidence": "high"}], origin="imagined")


class Page(Shop):
    def test_the_drawer_data_has_the_tag_its_origin_and_the_masked_message_behind_it(self):
        self.approved_list()
        self.out(tags.run, self.shop, client=tm.Stub(tm.answer(Tagger.GOOD)))
        page = self.page()
        lead = {l["id"]: l for l in page["leads"]}
        tag = lead["c1"]["tags"][0]
        self.assertNotIn("Last1", tag["evidence"]["text"])
        self.assertEqual((tag["key"], tag["label"], tag["confidence"], tag["origin"]), ("asks_about_price", "Asks about price", "high", "real"))
        self.assertIn("How much is a groom", tag["evidence"]["text"])
        self.assertIn("[phone]", tag["evidence"]["text"])
        self.assertNotIn("312-555", json.dumps(page))
        self.assertNotIn("a@b.example", json.dumps(page))
        self.assertEqual(lead["c3"]["tags"][0]["key"], "no_signal")
        self.assertEqual((page["tags"]["leads_tagged"], page["tags"]["leads_no_signal"], page["tags"]["list_approved"]), (1, 4, True))

    def test_a_lead_nobody_tagged_yet_says_so(self):
        state.write_state(self.shop)
        self.assertTrue(all(l["tags"] is None for l in self.page()["leads"]))

    def test_the_review_file_stays_under_data_and_is_owner_only(self):
        self.approved_list()
        self.assertEqual(self.out(tags.review, self.shop)[0], 1)           # nothing tagged yet
        self.out(tags.run, self.shop, client=tm.Stub(tm.answer(Tagger.GOOD)))
        code, said = self.out(tags.review, self.shop)
        path = self.shop.snapshot_path.parent / tags.REVIEW_NAME
        self.assertEqual((code, stat.S_IMODE(path.stat().st_mode)), (0, 0o600))
        text = path.read_text()
        self.assertIn("Asks about price", text)
        for gone in ("Last1", "312-555", "a@b.example"):
            self.assertNotIn(gone, text + said)

    def test_the_command_is_listed_and_prints_counts(self):
        self.assertIn(cli._add_tags, cli.COMMANDS)
        self.approved_list()
        self.out(tags.run, self.shop, client=tm.Stub(tm.answer(Tagger.GOOD)))
        code, said = self.out(tags.status, self.shop)
        self.assertEqual(code, 0)
        self.assertIn("leads with a tag: 1", said)
        self.assertFalse(apikey.status(self.shop)["set"])
