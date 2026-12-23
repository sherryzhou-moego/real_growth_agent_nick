"""Simulated customers who reply (sim-replies): the customers of attitudes.yaml as plain fields, the reply
share, the customer who never answers, a customer who books all the way, and what the page data shows.

No model is ever called: the client is the stub of tests/test_model.py. No Redshift. Nothing touches the
real shop's data: the shop, its snapshot and its ledger are made up in a temporary folder, and only the
real shop's content files (attitudes.yaml, tags.yaml, services.yaml: no customer data) are read. Every
name below is invented.
"""
import contextlib
import io
import json
import unittest
from unittest import mock

import yaml

from core import ledger, planner, simulator, state, tags
from tests import test_approval as base
from tests import test_conversation as tc
from tests import test_model as tm

REAL_FILE = yaml.safe_load((base.REAL / "attitudes.yaml").read_text())
REAL_TAGS = yaml.safe_load((base.REAL / "tags.yaml").read_text())
KINDS = REAL_FILE["attitudes"]


def kind(key, weight=1, reply=True, **more):
    return {"key": key, "weight": weight, "reply": reply, "background": "Invented.", "how_they_reply": "Briefly.", **more}


class TheFile(unittest.TestCase):
    """shops/liberty-dog-spa/attitudes.yaml: content the user edits, so its shape is checked here."""

    def test_every_customer_is_described_in_plain_fields(self):
        keys = [a["key"] for a in KINDS]
        self.assertEqual(len(keys), len(set(keys)))
        for a in KINDS:
            for field in ("label", "background", "wants", "situation", "how_they_reply", "weight", "reply_minutes"):
                self.assertIn(field, a, a["key"])
            self.assertNotIn("brief", a)
            self.assertIn(a["background"].split()[0], simulator.brief_of(a))
            self.assertIn("How you reply: ", simulator.brief_of(a))

    def test_every_tag_and_status_is_reached_by_a_customer(self):
        reach = [a.get("reaches") or {} for a in KINDS if a.get("reply", True)]
        listed = {t["key"] for t in REAL_TAGS["tags"]}
        named = {t for r in reach for t in r.get("tags") or []}
        self.assertEqual(named - listed, set())                                    # no tag the list does not have
        self.assertEqual(listed - named, set())                                    # and every tag of the list
        self.assertEqual({r.get("status") for r in reach if r.get("status")}, {s["key"] for s in REAL_TAGS["statuses"]})
        self.assertTrue(any(r.get("complaint") for r in reach))

    def test_some_customers_book_and_some_never_answer(self):
        self.assertGreaterEqual(sum(1 for a in KINDS if a.get("books")), 5)
        self.assertGreaterEqual(sum(1 for a in KINDS if not a.get("reply", True)), 1)
        self.assertTrue(all(a.get("reply", True) for a in KINDS if a.get("books")))

    def test_the_settings_are_in_the_file(self):
        settings = REAL_FILE["settings"]
        self.assertTrue(0.5 < settings["reply_share"] < 1)                         # most answer, some never do
        self.assertGreaterEqual(settings["leads"], 20)

    def test_the_file_holds_no_phone_and_no_email(self):
        text = (base.REAL / "attitudes.yaml").read_text()
        self.assertIsNone(state._EMAIL.search(text))
        self.assertIsNone(state._PHONE.search(text))


class TheMix(unittest.TestCase):
    def test_the_reply_share_decides_how_many_answer(self):
        kinds = [kind("a", 3), kind("b", 1), kind("quiet", reply=False)]
        for share, quiet in ((1.0, 0), (0.9, 1), (0.5, 5), (0.0, 10)):
            cards = simulator.deck(kinds, 10, share)
            self.assertEqual((len(cards), sum(not c["reply"] for c in cards)), (10, quiet), share)

    def test_each_kind_once_before_any_twice_then_by_weight(self):
        kinds = [kind("a", 3), kind("b", 1), kind("c", 2)]
        self.assertEqual([c["key"] for c in simulator.spread(kinds, 2)], ["a", "c"])       # too few leads: the heaviest
        self.assertEqual([c["key"] for c in simulator.spread(kinds, 3)], ["a", "b", "c"])
        got = [c["key"] for c in simulator.spread(kinds, 9)]
        self.assertEqual({k: got.count(k) for k in "abc"}, {"a": 4, "b": 2, "c": 3})
        self.assertEqual(got, [c["key"] for c in simulator.spread(kinds, 9)])              # no chance in it

    def test_a_file_without_a_silent_customer_or_without_settings_lets_everybody_answer(self):
        self.assertTrue(all(c["reply"] for c in simulator.deck([kind("a"), kind("b")], 6, 0.5)))
        self.assertTrue(all(not c["reply"] for c in simulator.deck([kind("quiet", reply=False)], 3, 0.9)))
        self.assertEqual(len(simulator.deck([kind("a", weight=0)], 3, 1.0)), 0)            # weight 0 = switched off

    def test_the_real_file_on_its_own_lead_count(self):
        n, share = REAL_FILE["settings"]["leads"], REAL_FILE["settings"]["reply_share"]
        cards = simulator.deck(KINDS, n, share)
        quiet = sum(1 for c in cards if not c.get("reply", True))
        self.assertEqual(len(cards), n)
        self.assertTrue(1 <= quiet < n / 4)                                        # some never answer; most do
        answering = {a["key"] for a in KINDS if a.get("reply", True)}
        self.assertEqual({c["key"] for c in cards if c.get("reply", True)}, answering)     # every kind is played
        self.assertGreaterEqual(sum(1 for c in cards if c.get("books")), 5)


class Customers(tc.Shop):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(simulator, "_write", lambda ctx, mid: None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def persona(self, cid, **changes):
        self.led.set_talk(cid, persona=json.dumps({**tc.PERSONA, **changes}))

    def use(self, *kinds, **settings):
        (self.shop.folder / "attitudes.yaml").write_text(yaml.safe_dump({"settings": settings, "attitudes": list(kinds)}))

    def test_the_groomer_is_a_placeholder_and_nothing_about_a_kind_is_in_code(self):
        self.use(kind("fan", wants="A visit with {groomer}.", books=True, first_message="Hello"), leads=4, reply_share=1)
        ctx = self.ctx()
        people = simulator.assign(self.shop, ctx.con, tc.CATALOG, [1, 2], ["groomer_2", "groomer_5"])
        self.assertEqual(sorted("{groomer_2}" in p["brief"] for p in people.values()), [False, True])
        self.assertTrue(all("{groomer}" not in p["brief"] and p["books"] and p["says"] == "Hello" for p in people.values()))
        self.assertTrue(all("in braces" in p["wish"] for p in people.values()))
        none = simulator.assign(self.shop, ctx.con, tc.CATALOG, [1], [])
        self.assertIn("one particular groomer", none[1]["brief"])

    def test_an_older_file_with_brief_and_count_still_loads(self):
        self.use({"key": "old", "count": 2, "brief": "You want an appointment.", "says": ["Hi", ""]})
        ctx = self.ctx()
        people = simulator.assign(self.shop, ctx.con, tc.CATALOG, [1, 2], [])
        self.assertEqual(sorted(p["says"] for p in people.values()), ["", "Hi"])
        self.assertEqual(simulator.load_settings(self.shop), {"leads": simulator.LEADS, "reply_share": 1.0})

    def test_a_customer_who_never_answers_calls_no_model_and_ends_as_no_reply(self):
        ctx = self.ctx()                                                           # the stub has no answer to give
        self.persona(3, attitude="never_replies", replies=False, picks_up_call=False)
        self.assertEqual(simulator.play(ctx, 3, auto_approve=True), "no_reply")
        self.assertEqual(self.stub.requests, [])
        self.assertEqual(self.state_of(3), "contacted_no_reply")
        self.assertEqual(self.led.turns(3), 0)
        self.assertEqual({r["origin"] for r in self.led.conversation(3)}, {"simulated"})

    def test_the_dry_run_says_who_answers_and_what_is_meant_to_show(self):
        self.use(kind("a", books=True, reaches={"tags": ["asks_about_price", "not_on_the_list"], "status": "neutral"}),
                 kind("quiet", reply=False), leads=4, reply_share=0.75)
        tags.save_list(self.shop, tc.LIST, approved=True)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), mock.patch.object(simulator.apikey, "load", lambda shop: None):
            self.assertEqual(simulator.run(self.shop, dry_run=True), 0)
        out = buf.getvalue()
        self.assertIn("customers who answer: 3; who never answer: 1", out)
        self.assertIn("who mean to book: 3", out)
        self.assertIn("meant to show: 1 of the 1 tags in the tag list, 1 statuses; 1 named tags are not in the tag list", out)
        self.assertIn("nothing was written", out)
        self.assertEqual(self.led.talks(), [])
        for name in ("Owner1", "Secret1", "Pet1"):
            self.assertNotIn(name, out)

    def test_the_lead_count_comes_from_the_file(self):
        self.use(kind("a"), leads=2, reply_share=1)
        people, new = simulator.people_of(self.ctx())
        self.assertEqual((len(people), new), (2, True))

    def test_a_customer_books_all_the_way_and_the_page_data_shows_it_as_simulated(self):
        """Lead, reply, the agent looks up times, the customer picks one, booked: the conversation, the
        local booking and the shown state are all `simulated`; the real counts beside them do not move."""
        tags.save_list(self.shop, tc.LIST, approved=True)                          # so the live tagger is asked, as in a real run
        self.led.close()
        led = ledger.Ledger(str(ledger.ledger_path(self.shop)))
        led.set_talk(1, persona=json.dumps({**tc.PERSONA, "attitude": "saturday_mornings", "label": "Only free Saturday mornings", "books": True}))
        led.set_talk(2, persona=json.dumps({**tc.PERSONA, "attitude": "never_replies", "label": "Never replies", "replies": False,
                                            "picks_up_call": False}))
        led.close()
        before = json.loads(state.leads_path(self.shop).read_text())
        stub = tm.Stub(tc.customer("18 lbs, a haircut. Only Saturday mornings work."), tc.no_tags(),
                       tc.reply("look_up_slots", "", service_key="groom_s"),
                       tc.reply("reply", "From $80. I have {S1}. Does that work?", service_key="groom_s"),
                       tc.customer("Yes, that one please."), tc.no_tags(),
                       tc.reply("book_slot", "Booked: {S1}, from $80.", service_key="groom_s", slot_id="S1"))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(simulator.run(self.shop, auto_approve=True, client=stub), 0)
        out = buf.getvalue()
        self.assertIn("booked 1, no_reply 1", out)
        self.assertIn("Simulated bookings: 1", out)
        page = json.loads(state.state_path(self.shop).read_text())
        lead = {l["id"]: l for l in page["leads"]}
        one, two = lead["c1"], lead["c2"]
        self.assertEqual((one["state"], one["shown_state"], one["shown_state_origin"]), ("not_contacted", "booked", "simulated"))
        self.assertEqual((one["talk"]["outcome"], one["talk"]["attitude"]), ("booked", "Only free Saturday mornings"))
        self.assertEqual([c["sender"] for c in one["chat"]].count("customer"), 2)
        self.assertEqual({c["origin"] for c in one["chat"]}, {"simulated"})
        self.assertEqual((two["shown_state"], two["talk"]["outcome"]), ("contacted_no_reply", "no_reply"))
        self.assertEqual(page["simulated"]["bookings"], {"simulated": 1})
        self.assertEqual(page["simulated"]["state_changes"].get("booked"), 1)
        self.assertEqual([(b["origin"], b["lead_id"], b["status"]) for b in page["schedule"]["bookings"]], [("simulated", "c1", "booked")])
        # the real side: the same leads.json, the same task counts, the same funnel
        self.assertEqual(json.loads(state.leads_path(self.shop).read_text()), before)
        self.assertEqual(page["task"]["by_state"]["not_contacted"], 4)
        self.assertEqual(page["task"]["closed_by_state"].get("booked", 0), 0)
        self.assertEqual(page["funnel"]["booked"], before["funnel"]["booked"])


class ThePage(unittest.TestCase):
    """web/index.html is not run here; this only keeps the booked number tied to the shown state and its origin."""

    def test_the_booked_number_counts_simulated_bookings_and_says_so(self):
        page = (base.ROOT / "web" / "index.html").read_text()
        self.assertIn("function liveBooked()", page)
        self.assertIn("l.shown_state === 'booked' && l.shown_state_origin !== 'real'", page)
        self.assertIn("not a real booking", page)
        self.assertNotIn("['won', 'Booked by the agent', 0,", page)


if __name__ == "__main__":
    unittest.main()
