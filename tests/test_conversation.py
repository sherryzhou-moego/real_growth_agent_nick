"""Piece 7a: conversations in the command line. The price lookup, the price guardrail, each tool of the
reply call, the STOP and complaint paths, live tags, the simulator's run on a lead's own clock, and reset.

No model is ever called: the client is the stub of tests/test_model.py, and each test lists the answers
it will give, in the order the code asks (simulator, tagger, reply). No Redshift. Nothing touches the real
shop: the shop, its snapshot and its ledger are made up in a temporary folder. Every name below is invented.
"""
import contextlib
import dataclasses
import io
import json
import shutil
import sqlite3
import unittest
from unittest import mock

from core import catalog, conversation, guardrails, ledger, leads, outgoing, planner, simulator, state, tags
from runtime import cli
from tests import test_approval as base
from tests import test_model as tm
from tests import test_slots as ts
from tests.test_state import lead as page_lead, monitor as page_monitor

CATALOG = ts.CATALOG
LIST = [{"key": "asks_about_price", "label": "Asks about price", "description": "Asks what a service costs.", "threads": 2}]
PERSONA = {"attitude": "books_quickly", "label": "Books quickly", "brief": "You want an appointment.", "picks_up_call": True,
           "reply_minutes": 4, "quiet_after": 0, "says": "", "weight_lbs": 18, "knows_weight": True, "family": "groom",
           "addon": "", "breed": "Poodle", "wish": ""}


def reply(action="reply", text="Happy to help. About how much does {pet_name} weigh?", **more):
    return tm.answer({"action": action, "text": text, "weight_lbs": 0, "family": "", "service_key": "", "slot_id": "",
                      "reason": "", **more})


def customer(text="How much is a haircut?", action="reply"):
    return tm.answer({"action": action, "text": text})


def no_tags():
    return tm.answer({"tags": [], "new_tags": []})


class Prices(unittest.TestCase):
    def test_the_service_for_a_family_and_a_weight(self):
        found = catalog.get_service_prices(CATALOG, "groom", 30)
        self.assertEqual([(s["key"], s["price"], s["duration"]) for s in found["services"]], [("groom_m", 100, 120)])
        self.assertTrue(found["tier_known"] and not found["near_edge"])
        self.assertIn("full haircut", found["services"][0]["includes"])

    def test_near_a_band_edge_both_prices_are_given(self):
        found = catalog.get_service_prices(CATALOG, "groom", 24)
        self.assertEqual([s["key"] for s in found["services"]], ["groom_s", "groom_m"])
        self.assertTrue(found["near_edge"])

    def test_without_a_weight_the_range_is_given_and_no_tier(self):
        found = catalog.get_service_prices(CATALOG, "bath")
        self.assertEqual((found["tier_known"], found["price_range"]), (False, [45, 120]))

    def test_nails_are_flat_and_an_unknown_family_is_not_known(self):
        self.assertTrue(catalog.get_service_prices(CATALOG, "nails")["tier_known"])
        self.assertFalse(catalog.get_service_prices(CATALOG, "cat")["known"])

    def test_an_addon_marked_staff_or_fee_is_never_offered(self):
        names = {a["key"] for a in catalog.get_service_prices(CATALOG, "groom", 30)["addons"]}
        self.assertIn("liberty_deluxe", names)
        self.assertFalse(names & {"flea_tick", "dematting_fee", "no_show_fee", "prepay_deposit"})
        self.assertNotIn(40.0, catalog.quotable_prices(CATALOG))        # the de-matting fee's price is never quotable

    def test_the_simulator_gets_only_the_public_menu(self):
        menu = catalog.menu_text(CATALOG)
        self.assertIn("Small Liberty Groom: $80", menu)
        for hidden in ("De-Matting", "NO CALL", "offer staff", "intake"):
            self.assertNotIn(hidden, menu)
        self.assertEqual(outgoing.problems({"system": menu + catalog.agent_text(CATALOG)}), [])


class PriceGuardrail(unittest.TestCase):
    PRICES = catalog.quotable_prices(CATALOG)

    def test_a_catalog_price_passes(self):
        self.assertEqual(guardrails.check_quote("From $80 for a small groom, and $10 for the Deluxe.", self.PRICES), [])
        self.assertEqual(guardrails.check_quote("No price here, see you at 10:00 AM on Dec 29.", self.PRICES), [])

    def test_any_other_amount_is_blocked_however_it_is_written(self):
        for text in ("It is $85.", "About 85 dollars.", "From $80, so $95 with the add-ons.", "$ 79.99 today"):
            self.assertEqual([b.reason for b in guardrails.check_quote(text, self.PRICES)], ["price_not_in_catalog"], text)

    def test_a_discount_is_blocked(self):
        for text in ("You get 10% off your first visit.", "The nail trim is on the house.", "We can do it for free."):
            self.assertIn("invented_discount", [b.reason for b in guardrails.check_quote(text, self.PRICES)], text)

    def test_asking_for_a_person_is_found_by_code(self):
        self.assertTrue(guardrails.asks_for_person("Can I talk to a real person please?"))
        self.assertFalse(guardrails.asks_for_person("Can I bring my dog on Friday?"))


class Shop(base.TempShop):
    """Four made-up leads with consent and a first-call draft each, a made-up week of staff hours, and the
    real shop's catalog, rules and attitudes (content, not customer data)."""

    def setUp(self):
        super().setUp()
        for f in ("services.yaml", "attitudes.yaml"):
            shutil.copy(base.REAL / f, self.shop.folder / f)
        self.shop.snapshot_path.parent.mkdir(parents=True)
        con = sqlite3.connect(self.shop.snapshot_path)
        con.executescript("""
            CREATE TABLE _snapshot_meta (pulled_at_utc TEXT);
            INSERT INTO _snapshot_meta VALUES ('2026-12-22 17:42:56');
            CREATE TABLE customers (customer_id INTEGER, first_name TEXT, last_name TEXT);
            CREATE TABLE pets (id INTEGER, customer_id INTEGER, pet_name TEXT, breed TEXT, status INTEGER, weight TEXT);
            CREATE TABLE messages (customer_id INTEGER, type INTEGER, method INTEGER, source INTEGER,
                                   target_type INTEGER, create_time INTEGER, message_text TEXT);
        """)
        con.executemany("INSERT INTO customers VALUES (?,?,?)", [(i, f"Owner{i}", f"Secret{i}") for i in range(1, 5)])
        con.executemany("INSERT INTO pets VALUES (?,?,?,?,1,?)", [(i, i, f"Pet{i}", "Poodle", "18") for i in range(1, 5)])
        ts.add_schedule(con)
        con.close()
        fields = {"in_task": True, "record_type": "LEAD", "same_phone_as_client": False, "opt_out": None,
                  "first_staff_text_at": None, "last_inbound_at": None, "email_allowed": True}
        people = [page_lead(i, "not_contacted", "2026-12-21 10:00", **{**fields, "created_at": base.at("2026-12-21 10:00")})
                  for i in range(1, 5)]
        state.leads_path(self.shop).write_text(json.dumps(page_monitor(people)))
        patcher = mock.patch.object(leads, "monitor", lambda *a, **k: None)      # leads.json is the made-up one above
        patcher.start()
        self.addCleanup(patcher.stop)
        self.led = ledger.Ledger(str(ledger.ledger_path(self.shop)), as_of="2026-12-22 17:42:56")
        self.addCleanup(self.led.close)
        content = conversation.shop_content.load(self.shop)
        planner.apply(self.led, planner.evaluate(page_monitor(people), self.led, content, base.TZ), content)
        self.drafts = {m["customer_id"]: m["id"] for m in self.led.messages()}

    def ctx(self, *answers, tag_list=False):
        if tag_list:
            tags.save_list(self.shop, LIST, approved=True)
        self.stub = tm.Stub(*answers)
        ctx = conversation.open_ctx(self.shop, self.led, client=self.stub)
        self.addCleanup(ctx.con.close)
        return ctx

    def state_of(self, cid):
        return leads.overlay_state("not_contacted", self.led.events().get(cid, []))

    def texts(self, cid, sender="agent"):
        return [r["text"] for r in self.led.conversation(cid) if r["sender"] == sender]

    def user(self, n=0):
        return self.stub.requests[n]["messages"][0]["content"]


class Reply(Shop):
    def test_a_reply_is_delivered_and_the_state_follows_the_log(self):
        ctx = self.ctx(reply(weight_lbs=18, family="groom", service_key="groom_s"))
        self.assertEqual(conversation.customer_says(ctx, 1, "How much is a haircut for an 18 lb dog?"), "open")
        rows = self.led.conversation(1)
        self.assertEqual([(r["sender"], r["kind"], r["origin"]) for r in rows],
                         [("customer", "message", "simulated"), ("agent", "reply", "simulated")])
        self.assertEqual(self.state_of(1), "replied_not_booked")                # the Monitor reads the log
        talk = self.led.talk(1)
        self.assertEqual((talk["weight_lbs"], talk["family"], talk["service_key"], talk["status"]), (18, "groom", "groom_s", "open"))

    def test_what_the_reply_call_receives(self):
        ctx = self.ctx(reply())
        conversation.customer_says(ctx, 1, "Hi, Owner1 Secret1 here, my number is 312-555-0142")
        request = self.stub.requests[0]
        self.assertEqual(request["model"], "claude-opus-5-6")
        system = "\n".join(b["text"] for b in request["system"])
        for part in ('entry="conversation-handling"', 'entry="grooming-basics"', "groom_s: Small Liberty Groom", "vaccination rules"):
            self.assertIn(part, system)
        user = self.user()
        self.assertIn("lead: L-0001", user)
        self.assertIn("customer: Hi, {owner_first_name} [name] here, my number is [phone]", user)
        self.assertNotIn("Owner1", user)
        self.assertNotIn("Pet1", user)
        self.assertEqual(outgoing.problems(request, ctx.names), [])
        self.assertEqual(self.led.calls()[0]["call"], "reply")

    def test_a_price_that_is_not_in_the_catalog_is_never_delivered(self):
        ctx = self.ctx(reply(text="A small groom is $85."), reply(text="A small groom is from $80."))
        self.assertEqual(conversation.customer_says(ctx, 1, "price?"), "open")
        self.assertEqual(self.texts(1), ["A small groom is from $80."])
        self.assertIn("not a catalog price", self.user(1))                         # the model was told why
        hits = self.led.hits(ctx.run_id())
        self.assertEqual([(h["guardrail"], h["reason"], h["origin"]) for h in hits], [("catalog", "price_not_in_catalog", "simulated")])

    def test_when_every_try_fails_the_lead_is_handed_off_with_the_shops_line(self):
        ctx = self.ctx(*[reply(text="Today only: $1.")] * conversation.MAX_CALLS)
        self.assertEqual(conversation.customer_says(ctx, 1, "price?"), "ended")
        self.assertEqual(self.texts(1), ["I'll pass this to the team at {shop_name} and they'll get back to you."])
        self.assertEqual(self.state_of(1), "handed_off")

    def test_an_unknown_placeholder_or_a_time_that_was_not_shown_is_refused(self):
        ctx = self.ctx()
        for text in ("See you {S1}.", "Ask for {groomer_9}.", "Hi {first_name}."):
            self.assertTrue(conversation.check_text(ctx, text)[1], text)
        self.assertEqual(conversation.check_text(ctx, "Hi {owner_first_name}, {pet_name} is welcome.")[1], [])

    def test_a_typed_message_carries_its_own_origin(self):
        ctx = self.ctx(reply())
        conversation.customer_says(ctx, 2, "hello", origin="typed")
        self.assertEqual({r["origin"] for r in self.led.conversation(2)}, {"typed"})
        with self.assertRaises(ValueError):
            conversation.customer_says(ctx, 2, "hello", origin="real")


class Booking(Shop):
    def book(self, ctx, cid):
        return conversation.customer_says(ctx, cid, "18 lbs, a full haircut, the first time is fine")

    def test_look_up_slots_then_book_slot(self):
        ctx = self.ctx(reply("look_up_slots", "", weight_lbs=18, family="groom", service_key="groom_s"),
                       reply("book_slot", "Booked: {S1} with {groomer_1}, from $80.", weight_lbs=18, family="groom",
                             service_key="groom_s", slot_id="S1"))
        self.assertEqual(self.book(ctx, 1), "ended")
        self.assertIn("S1: Tue Dec 22 at 12:00 PM with {groomer_1}", self.user(1))      # the second call saw the open times
        self.assertNotIn("Gina", self.user(1))
        booking, = self.led.bookings()
        self.assertEqual((booking["customer_id"], booking["origin"], booking["service_key"], booking["staff_id"],
                          booking["end_min"] - booking["start_min"]), (1, "simulated", "groom_s", 10, 90))
        self.assertEqual(self.texts(1), ["Booked: Tue Dec 22 at 12:00 PM with {groomer_1}, from $80."])
        self.assertEqual((self.state_of(1), self.led.talk(1)["outcome"]), ("booked", "booked"))

    def test_the_same_time_cannot_be_booked_twice(self):
        two = [reply("look_up_slots", "", service_key="groom_s"), reply("book_slot", "Booked: {S1}.", service_key="groom_s", slot_id="S1")]
        ctx = self.ctx(*two, *two)
        self.book(ctx, 1)
        self.book(ctx, 2)
        first, second = self.led.bookings()
        self.assertNotEqual((first["day"], first["start_min"]), (second["day"], second["start_min"]))   # S1 was a new time

    def test_a_refused_booking_is_told_to_the_model_and_nothing_is_booked(self):
        ctx = self.ctx(reply("look_up_slots", "", service_key="groom_s"),
                       reply("book_slot", "Booked: {S1}.", service_key="groom_s", slot_id="S1"), reply(text="Sorry, that time just went."))
        with mock.patch.object(conversation.bookings, "apply", side_effect=conversation.bookings.Refused("guardrail", "Not booked")):
            self.assertEqual(self.book(ctx, 1), "open")
        self.assertEqual(self.led.bookings(), [])
        self.assertIn("the booking was refused", self.user(2))

    def test_a_service_outside_the_catalog_or_a_time_not_shown_is_not_booked(self):
        ctx = self.ctx(reply("book_slot", "Booked.", slot_id="S1", service_key="groom_s"), reply(text="One moment."))
        self.book(ctx, 1)
        self.assertEqual(self.led.bookings(), [])
        self.assertNotIn("cat_groom", conversation.schema(CATALOG)["properties"]["service_key"]["enum"])

    def test_nails_only_gets_the_booking_link_and_no_booking(self):
        ctx = self.ctx(reply("send_link", "Nail trims are booked online: {booking_link}", family="nails"))
        self.assertEqual(conversation.customer_says(ctx, 1, "just a nail trim"), "ended")
        self.assertEqual((self.led.talk(1)["outcome"], self.led.bookings()), ("link_sent", []))


class Paths(Shop):
    def test_a_stop_word_records_an_opt_out_and_nothing_more_is_written(self):
        ctx = self.ctx()
        self.assertEqual(conversation.customer_says(ctx, 1, "STOP"), "ended")
        self.assertEqual(self.stub.requests, [])                                   # code found it: no model call
        self.assertEqual(self.texts(1), [])                                        # not even a confirmation
        self.assertEqual(self.texts(1, "system"), ["opt-out recorded"])
        self.assertEqual(self.led.suppression(), {1: {"simulated"}})
        self.assertEqual(self.state_of(1), "opted_out")
        self.assertEqual(conversation.customer_says(ctx, 1, "hello again"), "ended")
        self.assertEqual(len(self.led.conversation(1)), 2)
        d = planner.evaluate(ctx.monitor, self.led, ctx.content, ctx.tz)["leads"][1]
        self.assertEqual(d["status"], "blocked")                                   # its waiting draft can no longer go out

    def test_a_request_to_stop_in_other_words_is_the_models_record_opt_out(self):
        ctx = self.ctx(reply("record_opt_out", "Sorry to see you go!", reason="asked to be taken off the list"))
        self.assertEqual(conversation.customer_says(ctx, 1, "please take me off your list"), "ended")
        self.assertEqual((self.texts(1), self.state_of(1)), ([], "opted_out"))
        self.assertEqual(self.led.talk(1)["outcome"], "opted_out")

    def test_a_complaint_is_handed_off_at_once(self):
        ctx = self.ctx(reply("hand_off", "I'm sorry about that. I'll pass this to the team and they'll get back to you.",
                             reason="Complaint: tried to book online, nobody answered."))
        self.assertEqual(conversation.customer_says(ctx, 1, "I tried to book three times and nobody answered. Terrible."), "ended")
        self.assertEqual(len(self.stub.requests), 1)
        self.assertEqual(self.state_of(1), "handed_off")
        event, = [e for e in self.led.events()[1] if e["kind"] == "hand_off"]
        self.assertEqual((event["origin"], event["reason"]), ("simulated", "Complaint: tried to book online, nobody answered."))
        self.assertEqual(len(self.texts(1)), 1)

    def test_asking_for_a_person_hands_off_without_asking_the_model(self):
        ctx = self.ctx()
        self.assertEqual(conversation.customer_says(ctx, 1, "I want to speak to a person"), "ended")
        self.assertEqual((self.stub.requests, self.state_of(1)), ([], "handed_off"))

    def test_not_interested_is_declined_and_not_a_suppression(self):
        ctx = self.ctx(reply("mark_declined", "No problem at all. Thanks for letting us know."))
        self.assertEqual(conversation.customer_says(ctx, 1, "we found another groomer, thanks"), "ended")
        self.assertEqual((self.state_of(1), self.led.suppression()), ("declined", {}))

    def test_the_eighth_customer_message_hands_off(self):
        ctx = self.ctx(*[reply()] * 7)
        for n in range(7):
            self.assertEqual(conversation.customer_says(ctx, 1, f"question {n}"), "open")
        self.assertEqual(conversation.customer_says(ctx, 1, "one more"), "ended")
        self.assertEqual((len(self.stub.requests), self.state_of(1)), (7, "handed_off"))


class LiveTags(Shop):
    def test_tags_follow_each_customer_message_and_never_replace_real_ones(self):
        ctx = self.ctx(tm.answer({"tags": [{"tag": "asks_about_price", "confidence": "high", "evidence": "M1"}], "new_tags": []}),
                       reply(), tag_list=True)
        self.led.set_tags(1, [{"tag": "replies_fast", "confidence": "high", "evidence_message_id": 3}])
        conversation.customer_says(ctx, 1, "How much is it?")
        self.assertEqual(self.stub.requests[0]["model"], "claude-haiku-5-5")       # the tagger's own model
        self.assertNotIn("system", [k for k in self.stub.requests[0] if k == "knowledge"])
        rows = self.led.tags()[1]
        self.assertEqual([(r["tag"], r["origin"]) for r in rows], [("replies_fast", "real"), ("asks_about_price", "simulated")])
        self.assertTrue(rows[1]["note"].startswith("conversation message "))
        self.assertIsNone(rows[1]["evidence_message_id"])
        self.assertIn("- replies fast (high, real)\n- Asks about price (high, simulated)", self.user(1))    # seen before the reply (piece T3: one line per tag)

    def test_without_an_approved_list_no_tagger_is_called(self):
        ctx = self.ctx(reply())
        conversation.customer_says(ctx, 1, "How much is it?")
        self.assertEqual([r["model"] for r in self.stub.requests], ["claude-opus-5-6"])
        self.assertEqual(self.led.tags(), {})


class Simulator(Shop):
    def setUp(self):
        super().setUp()
        self.wrote = []                 # drafts the run asked the model to write; the writing itself is piece 5's
        patcher = mock.patch.object(simulator, "_write", lambda ctx, mid: self.wrote.append(mid))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.write = patcher.temp_original

    def persona(self, cid, **changes):
        self.led.set_talk(cid, persona=json.dumps({**PERSONA, **changes}))

    def test_a_draft_the_run_queues_is_written_by_the_model_and_still_waits(self):
        ctx = self.ctx()                                                           # the stub answers with piece 5's good draft
        mid = self.led.add_message(1, "day_7_text", "text", "placeholder", send_at=base.at("2026-12-22 12:00"), sim=True)
        self.led.set_status(self.drafts[1], "rejected", reason="guardrail:test")   # so the new one is the waiting message
        self.write(ctx, mid)
        msg = self.led.message(mid)
        self.assertEqual((msg["written_by"], msg["status"], self.led.calls()[0]["call"]), ("model", "draft", "write_timed_message"))

    def test_the_simulated_leads_cover_every_attitude_and_service(self):
        ctx = self.ctx()
        plan = planner.evaluate(ctx.monitor, self.led, ctx.content, ctx.tz)
        self.assertEqual(simulator.pick(ctx.monitor, plan, 3), [1, 2, 3])
        people = simulator.assign(self.shop, ctx.con, CATALOG, list(range(1, 21)), ["groomer_1"])
        counts = {a["key"]: a["count"] for a in simulator.load_attitudes(self.shop)}
        self.assertEqual(sum(counts.values()), 20)
        self.assertTrue(all(n >= 2 for n in counts.values()) and len(counts) == 8)
        seen = [p["attitude"] for p in people.values()]
        self.assertEqual({k: seen.count(k) for k in counts}, counts)
        self.assertEqual({p["family"] for p in people.values()}, {"groom", "bath", "nails"})
        self.assertEqual(sum(not p["knows_weight"] for p in people.values()), 1)
        self.assertTrue(any(catalog.near_edge(CATALOG, p["weight_lbs"]) for p in people.values()))
        self.assertEqual(people, simulator.assign(self.shop, ctx.con, CATALOG, list(range(1, 21)), ["groomer_1"]))   # the same every run

    def test_the_simulator_sees_its_persona_the_menu_and_delivered_messages_only(self):
        ctx = self.ctx(customer("How much?"))
        self.persona(1)
        self.led.say(1, "agent", "timed", "Hi {owner_first_name}, this is {shop_name}.", 5, channel="call")
        self.led.say(1, "system", "system", "internal note", 6)
        self.assertEqual(simulator.customer_message(ctx, 1), "How much?")
        request = self.stub.requests[0]
        system = request["system"][0]["text"]
        self.assertIn("Small Liberty Groom: $80", system)
        for hidden in ("knowledge", "hand off", "De-Matting", "guardrail"):
            self.assertNotIn(hidden, system.lower() if hidden.islower() else system)
        user = request["messages"][0]["content"]
        self.assertIn("the shop (on the call): Hi {owner_first_name}", user)
        self.assertIn("about 18 lbs", user)
        self.assertNotIn("internal note", user)
        self.assertNotIn("L-0001", user)                                           # the persona is not the lead card
        self.assertEqual(self.led.calls()[0]["call"], "simulator")

    def test_a_draft_waits_for_the_user_and_the_clock_does_not_move(self):
        ctx = self.ctx()
        self.persona(1)
        self.assertEqual(simulator.play(ctx, 1), "waiting_for_approval")
        self.assertEqual((self.led.message(self.drafts[1])["status"], self.led.clock(1, None), self.led.conversation(1)),
                         ("draft", None, []))

    def test_auto_approve_plays_a_lead_to_a_booking(self):
        ctx = self.ctx(customer("18 lbs, a haircut please"), reply("look_up_slots", "", weight_lbs=18, family="groom", service_key="groom_s"),
                       reply("book_slot", "Booked: {S1}, from $80.", service_key="groom_s", slot_id="S1"))
        self.persona(1)
        self.assertEqual(simulator.play(ctx, 1, auto_approve=True), "booked")
        msg = self.led.message(self.drafts[1])
        self.assertEqual((msg["status"], msg["outcome"]), ("delivered", "delivered"))
        act, = self.led.actions(self.drafts[1])
        self.assertEqual((act["action"], act["actor"]), ("approve", "simulate"))    # not recorded as the user's
        rows = self.led.conversation(1)
        self.assertEqual([(r["sender"], r["kind"], r["channel"]) for r in rows],
                         [("agent", "timed", "call"), ("customer", "message", "call"), ("agent", "reply", "call")])
        self.assertEqual(rows[1]["at"] - rows[0]["at"], 4 * 60)                     # the customer's reply time, on the lead's clock
        self.assertEqual(self.led.clock(1, None), rows[1]["at"])
        self.assertEqual(self.led.clock(2, None), None)                             # one clock per lead

    def test_an_unanswered_call_is_followed_by_the_text_and_a_stop(self):
        ctx = self.ctx()
        self.persona(2, attitude="stop", picks_up_call=False, says="STOP")
        self.assertEqual(simulator.play(ctx, 2, auto_approve=True), "opted_out")
        steps = [(m["step"], m["status"], m["outcome"], m["sim"]) for m in self.led.messages(2)]
        self.assertEqual(steps, [("first_call", "delivered", "no_answer", 0), ("text_after_call", "delivered", "delivered", 1)])
        self.assertEqual(self.texts(2, "system"), ["call not answered", "opt-out recorded"])
        self.assertEqual(self.led.suppression(), {2: {"simulated"}})
        self.assertEqual(self.stub.requests, [])

    def test_a_customer_who_never_answers_ends_as_no_reply(self):
        ctx = self.ctx(customer("", "silent"), customer("", "silent"))
        self.persona(3)
        self.assertEqual(simulator.play(ctx, 3, auto_approve=True), "no_reply")
        self.assertEqual(self.state_of(3), "contacted_no_reply")

    def test_the_command_prints_counts_and_no_names(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), mock.patch.object(simulator.apikey, "load", lambda shop: None):
            code = simulator.run(self.shop, dry_run=True)
        out = buf.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("Simulated leads: 4 of 4", out)
        for name in ("Owner1", "Secret1", "Pet1"):
            self.assertNotIn(name, out)
        self.assertIn(cli._add_simulate, cli.COMMANDS)

    def test_the_whole_run_then_reset_restores_the_start(self):
        tags.save_list(self.shop, LIST, approved=True)
        self.led.set_tags(4, [{"tag": "asks_about_price", "confidence": "high", "evidence_message_id": 3}])      # from real history
        self.led.act(self.drafts[4], "approve")                                                                 # the user's own approval
        before = [(m["id"], m["status"], m["text"], m["send_at"]) for m in self.led.messages()]
        self.led.close()
        for cid, p in ((1, {}), (2, {"attitude": "stop", "picks_up_call": False, "says": "STOP"}), (3, {"attitude": "complains"})):
            led = ledger.Ledger(str(ledger.ledger_path(self.shop)))
            led.set_talk(cid, persona=json.dumps({**PERSONA, **p}))
            led.close()
        stub = tm.Stub(customer("18 lbs, haircut"), no_tags(), reply("look_up_slots", "", service_key="groom_s"),
                       reply("book_slot", "Booked: {S1}, from $80.", service_key="groom_s", slot_id="S1"),
                       customer("Nobody answered me for days. Awful."), no_tags(), reply("hand_off", "I'm sorry.", reason="Complaint."))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(simulator.run(self.shop, auto_approve=True, client=stub), 0)
        out = buf.getvalue()
        self.assertIn("booked 1, handed_off 1, opted_out 1", out)
        self.assertIn("Simulated bookings: 1", out)
        for name in ("Owner1", "Secret1", "Pet1", "Nobody answered"):
            self.assertNotIn(name, out)
        page = json.loads(state.state_path(self.shop).read_text())                 # the page data followed the run
        shown = {l["id"]: (l["state"], l["shown_state"]) for l in page["leads"]}
        self.assertEqual([shown[f"c{i}"] for i in (1, 2, 3)], [("not_contacted", "booked"), ("not_contacted", "opted_out"),
                                                              ("not_contacted", "handed_off")])
        self.assertEqual(page["task"]["by_state"]["not_contacted"], 4)             # the real counts did not move
        led = ledger.Ledger(str(ledger.ledger_path(self.shop)))
        self.addCleanup(led.close)
        self.assertEqual(len(led.bookings()), 1)
        calls = len(led.calls())
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), mock.patch.object(cli, "load_shop", lambda slug: self.shop):
            self.assertEqual(cli.main(["--shop", self.shop.slug, "simulate", "--reset"]), 0)
        self.assertEqual([(m["id"], m["status"], m["text"], m["send_at"]) for m in led.messages()], before)
        self.assertEqual([(a["action"], a["actor"]) for a in led.actions()], [("approve", "user")])
        self.assertEqual((led.bookings(), led.events(), led.talks(), led.conversation(1), led.clock(1, None)), ([], {}, [], [], None))
        self.assertEqual([(r["tag"], r["origin"]) for rows in led.tags().values() for r in rows], [("asks_about_price", "real")])
        self.assertEqual(len(led.calls()), calls)                                  # the model log stays
        self.assertTrue(tags.load_list(self.shop)["approved"])                     # and so does the tag list


if __name__ == "__main__":
    unittest.main()
