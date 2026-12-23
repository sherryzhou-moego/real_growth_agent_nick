"""Piece T3 (docs/tag-change-plan.md, changes B, G and E): what a status, the complaint flag and a tag's rule
make the agent do. Every rule is proved to hold in code, also when the stand-in model answers the opposite.

No model is ever called: the client is the stub of tests/test_model.py. No Redshift. Nothing touches the real
shop: the shop, its snapshot and its ledger are made up in a temporary folder. Every name below is invented.
"""
import dataclasses
import json
import sqlite3
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

from core import approval, chat, conversation, guardrails, handling, ledger, outgoing, planner, serve, simulator, state, tags, tools, writer
from tests import test_conversation as tc
from tests import test_model as tm
from tests import test_planner as tp

RULED = [
    {"key": "asks_about_price", "label": "Asks about price", "description": "Asks what a service costs.",
     "action": "Say the price when weight and service are known.", "rule": "quote_price"},
    {"key": "asked_not_to_contact", "label": "Asked not to contact", "description": "Asked to stop receiving messages.",
     "action": "Send nothing until the owner has confirmed.", "rule": "confirm_stop"},
    {"key": "complained_before", "label": "Complained before", "description": "Raised a problem before.",
     "action": "It goes straight to the owner.", "rule": "hand_off"},
    {"key": "not_booking_now", "label": "Not booking now", "description": "Put off booking.", "action": "No nudges.", "rule": "no_nudge"},
    {"key": "limited_times", "label": "Limited times", "description": "Can come on certain days only.", "needs": "times",
     "action": "Offer only times that fit.", "rule": "prefer_slots"},
    {"key": "special_requests", "label": "Special requests", "description": "Has a requirement for the groom.", "needs": "note",
     "action": "Acknowledge the request."},
    {"key": "replies_fast", "label": "Replies fast", "description": "Usually answers quickly."},
]
LIST = {"tags": [dict(t, needs=t.get("needs", "none"), action=t.get("action", ""), rule=t.get("rule", "")) for t in RULED]}
CARE = {"status": None, "open_complaint": False, "hand_off_tags": [], "stop_pending": [], "no_nudge": False}


def care(**more):
    return {**CARE, **more}


def mood(status="neutral", complaint=False, found=()):
    """A tagger answer: the tags it found, one status, the complaint flag."""
    return tm.answer({"tags": [{"tag": t, "confidence": "high", "evidence": "M1", "days": [], "part_of_day": "", "detail": ""} for t in found],
                      "new_tags": [], "status": status, "status_evidence": "M1", "open_complaint": complaint})


def reasons(blocks):
    return [b.reason for b in blocks]


class Rules(unittest.TestCase):
    """The pure functions of core/guardrails.py."""

    def test_angry_a_complaint_and_a_hand_off_tag_block_every_timed_message(self):
        for one, why in ((care(status="angry"), "status_angry"), (care(open_complaint=True), "open_complaint"),
                         (care(hand_off_tags=["complained_before"]), "tag_hand_off")):
            for kind in guardrails.STEP_KINDS:
                self.assertEqual(reasons(guardrails.status_blocks(one, kind)), [why])
            self.assertEqual(guardrails.hand_off_reason(one), why)

    def test_unhappy_blocks_a_nudge_and_a_check_in_and_never_a_first_contact(self):
        one = care(status="unhappy")
        self.assertEqual(guardrails.status_blocks(one, "first_contact"), [])
        self.assertEqual(reasons(guardrails.status_blocks(one, "nudge")), ["unhappy_no_nudge"])
        self.assertEqual(reasons(guardrails.status_blocks(one, "check_in")), ["unhappy_no_nudge"])
        self.assertEqual((guardrails.hand_off_reason(one), guardrails.hold_reason(one)), (None, "status_unhappy"))

    def test_a_no_nudge_tag_blocks_nudges_only(self):
        one = care(no_nudge=True)
        self.assertEqual(reasons(guardrails.status_blocks(one, "nudge")), ["tag_no_nudge"])
        self.assertEqual(guardrails.status_blocks(one, "check_in") + guardrails.status_blocks(one, "first_contact"), [])

    def test_an_unanswered_stop_tag_holds_every_step_and_every_reply(self):
        one = care(stop_pending=[{"tag": "asked_not_to_contact"}])
        for kind in guardrails.STEP_KINDS:
            self.assertEqual(reasons(guardrails.status_blocks(one, kind)), ["stop_unconfirmed"])
        self.assertEqual(guardrails.hold_reason(one), "stop_unconfirmed")

    def test_no_status_and_the_mild_ones_block_nothing(self):
        for one in (None, care(), care(status="satisfied"), care(status="neutral"), care(status="confused")):
            self.assertEqual(guardrails.status_blocks(one, "nudge"), [])
            self.assertEqual(guardrails.check_reply(tp.lead(1), 1, care=one), ([], None))

    def test_check_reply_hands_off_holds_or_lets_through(self):
        lead = tp.lead(1)
        self.assertEqual(guardrails.check_reply(lead, 1, care=care(status="angry"))[1], "hand_off")
        self.assertEqual(guardrails.check_reply(lead, 1, care=care(open_complaint=True, status="satisfied"))[1], "hand_off")
        self.assertEqual(guardrails.check_reply(lead, 1, care=care(status="unhappy"))[1], "hold")
        blocks, action = guardrails.check_reply(lead, 1, suppressed=("typed",), care=care(status="unhappy"))
        self.assertEqual((reasons(blocks), action), (["typed_opt_out"], None))       # an opt-out comes first: nothing is written

    def test_a_timed_message_states_a_price_only_from_the_allowed_ones(self):
        self.assertEqual(reasons(guardrails.check_timed_quote("A first visit is from $80.")), ["price_in_timed_message"])
        self.assertEqual(reasons(guardrails.check_timed_quote("About 80 dollars.")), ["price_in_timed_message"])
        self.assertEqual(guardrails.check_timed_quote("A first visit is from $80.", {80.0}), [])
        self.assertEqual(reasons(guardrails.check_timed_quote("From $85.", {80.0})), ["price_not_in_catalog"])
        self.assertEqual(reasons(guardrails.check_timed_quote("From $80, 20% off this week.", {80.0})), ["invented_discount"])
        self.assertEqual(guardrails.check_timed_quote("We have Tue Dec 22 at 10:00 AM open."), [])

    def test_a_playbook_step_has_a_kind_and_an_unknown_one_is_refused(self):
        self.assertEqual([s.kind for s in tp.CONTENT.steps], ["first_contact", "first_contact", "nudge", "nudge", "nudge"])
        playbook, rules, templates = tp.files()
        with self.assertRaises(ValueError):
            tp.content.parse({"steps": [{**playbook["steps"][2], "kind": "promotion"}]}, rules, templates)
        plain = {k: v for k, v in playbook["steps"][2].items() if k != "kind"}
        self.assertEqual(tp.content.parse({"steps": [plain]}, rules, templates).steps[0].kind, "nudge")      # no kind: the careful reading


class Care(unittest.TestCase):
    """core/handling.py: one lead's status, complaint flag and tag rules, read from the ledger."""

    def setUp(self):
        self.led = ledger.Ledger()

    def test_the_conversations_status_is_in_force_and_a_cleared_one_is_unknown(self):
        self.led.set_lead_status(1, "angry", "real", evidence_message_id=5, last_message_id=5, since=100)
        self.assertEqual(handling.care(self.led, LIST, 1)["status"], "angry")
        self.led.set_lead_status(1, "neutral", "simulated", note="conversation message 3", last_message_id=3, since=200)
        self.assertEqual((handling.care(self.led, LIST, 1)["status"], handling.care(self.led, LIST, 1)["status_origin"]), ("neutral", "simulated"))
        self.led.set_lead_status(2, "unhappy", "real", open_complaint=True, last_message_id=9, since=100)
        self.led.clear_lead_status(2)
        one = handling.care(self.led, LIST, 2)
        self.assertEqual((one["status"], one["open_complaint"], guardrails.hold_reason(one)), (None, False, None))
        self.assertEqual(handling.care(self.led, LIST, 99)["status"], None)

    def test_each_rule_is_read_from_the_tag_list(self):
        self.led.set_tags(1, [{"tag": "complained_before", "confidence": "low", "evidence_message_id": 4},
                              {"tag": "not_booking_now", "confidence": "high", "evidence_message_id": 4},
                              {"tag": "asks_about_price", "confidence": "high", "evidence_message_id": 4},
                              {"tag": "limited_times", "confidence": "high", "evidence_message_id": 4, "days": ["sat"], "part_of_day": "morning"},
                              {"tag": "replies_fast", "confidence": "high", "evidence_message_id": 4}])
        one = handling.care(self.led, LIST, 1)
        self.assertEqual((one["hand_off_tags"], one["no_nudge"], one["quote_price"]), (["complained_before"], True, True))
        self.assertEqual(one["prefer"], {"days": ["sat"], "part_of_day": "morning", "words": "Sat, morning"})
        self.assertEqual(handling.care(self.led, None, 1)["hand_off_tags"], [])        # no list: a tag row alone has no rule

    def test_a_stop_tag_waits_at_any_confidence_until_the_user_answers(self):
        self.led.set_tags(1, [{"tag": "asked_not_to_contact", "confidence": "high", "evidence_message_id": 7}])
        self.led.set_tags(2, [{"tag": "asked_not_to_contact", "confidence": "low", "evidence_message_id": 8}])
        for cid in (1, 2):
            self.assertEqual(len(handling.care(self.led, LIST, cid)["stop_pending"]), 1)
        self.assertEqual(self.led.suppression(), {})                                   # a tag alone never suppresses
        handling.decide_stop(self.led, LIST, 1, confirm=True)
        self.assertEqual((self.led.suppression(), handling.care(self.led, LIST, 1)["stop_pending"]), ({1: {"confirmed"}}, []))
        handling.decide_stop(self.led, LIST, 2, confirm=False)
        self.assertEqual([r["tag"] for r in self.led.tags()[2]], ["no_signal"])       # the tag is removed
        self.assertEqual((handling.care(self.led, LIST, 2)["stop_pending"], 2 in self.led.suppression()), ([], False))
        with self.assertRaises(handling.Refused):
            handling.decide_stop(self.led, LIST, 2, confirm=True)                      # nothing is waiting any more
        self.led.set_tags(2, [{"tag": "asked_not_to_contact", "confidence": "high", "evidence_message_id": 30}])
        self.assertEqual(len(handling.care(self.led, LIST, 2)["stop_pending"]), 1)    # a newer message behind it asks again

    def test_reset_keeps_the_users_answer_about_a_real_tag_and_removes_the_simulations(self):
        self.led.set_tags(1, [{"tag": "asked_not_to_contact", "confidence": "high", "evidence_message_id": 7}])
        self.led.set_tags(2, [{"tag": "asked_not_to_contact", "confidence": "high", "note": "conversation message 4"}], origin="simulated")
        handling.decide_stop(self.led, LIST, 1, confirm=True)
        handling.decide_stop(self.led, LIST, 2, confirm=True)
        self.led.hold_reply(3, "Hello {owner_first_name}.", "status_unhappy", at=100)
        self.led.reset_simulated()
        self.assertEqual((self.led.suppression(), self.led.held()), ({1: {"confirmed"}}, []))

    def test_what_the_model_is_told_about_status_and_tags(self):
        self.led.set_lead_status(1, "confused", "real", evidence_message_id=5, last_message_id=5, since=100)
        self.led.set_tags(1, [{"tag": "special_requests", "confidence": "high", "evidence_message_id": 4, "detail": "no shaving"},
                              {"tag": "limited_times", "confidence": "medium", "evidence_message_id": 4, "days": ["sat", "sun"]},
                              {"tag": "replies_fast", "confidence": "high", "evidence_message_id": 4}])
        one = handling.care(self.led, LIST, 1)
        on, off = "\n".join(handling.model_lines(one, True)), "\n".join(handling.model_lines(one, False))
        self.assertIn("customer status: confused (real)", on)
        self.assertIn("- Special requests (high, real); note: no shaving. Do: Acknowledge the request.", on)
        self.assertIn("- Limited times (medium, real); times: Sat, Sun. Do: Offer only times that fit.", on)
        self.assertIn("- Replies fast (high, real)\n", on + "\n")                      # no action: a description only
        self.assertNotIn("no shaving", off)                                            # the shop's switch is off: no detail
        self.assertIn("- Special requests (high, real). Do: Acknowledge the request.", off)
        self.assertEqual(handling.model_lines(None, True)[-1], "tags: none")

    def test_an_open_time_fits_the_tags_days_and_part_of_the_day(self):
        prefer = {"days": ["sat"], "part_of_day": "morning"}
        self.assertTrue(handling.fits("2026-12-26", 600, prefer))                      # a Saturday, 10:00
        self.assertFalse(handling.fits("2026-12-26", 780, prefer))                     # Saturday afternoon
        self.assertFalse(handling.fits("2026-12-22", 600, prefer))                     # a Tuesday
        self.assertTrue(handling.fits("2026-12-22", 1080, {"days": [], "part_of_day": "evening"}))
        self.assertFalse(handling.fits("2026-12-26", 600, None))
        view = {"days": [{"day": "2026-12-22", "label": "Tue Dec 22", "staff": [{"starts": [600, 780]}]},
                         {"day": "2026-12-26", "label": "Sat Dec 26", "staff": [{"starts": [660, 840]}]}]}
        picked = tools.pick_slots(view, prefer=prefer)
        self.assertEqual([(s["label"], s["fits"]) for s in picked][:2], [("Sat Dec 26 at 11:00 AM", True), ("Tue Dec 22 at 10:00 AM", False)])
        self.assertEqual([s["fits"] for s in tools.pick_slots(view)], [False] * 4)
        text = tools.slots_text({"slots": picked, "verified": True, "prefer": "Sat, morning"})
        self.assertIn("S1: Sat Dec 26 at 11:00 AM (fits the customer's times)", text)
        self.assertIn("Offer only the times marked as fitting.", text)


class Plan(unittest.TestCase):
    """The planner: a rule holds a lead when the list is built, and withdraws a draft that already waits."""

    def setUp(self):
        self.led = ledger.Ledger()
        self.content = dataclasses.replace(tp.CONTENT, tag_list=LIST)
        self.old = tp.lead(2, "contacted_no_reply", "2026-12-10 10:00", first_staff_text_at=tp.at("2026-12-10 11:00"))   # the shop texted before; the first step is due

    def decide(self, *leads):
        return planner.evaluate(tp.monitor(*leads), self.led, self.content, tp.TZ)

    def test_an_angry_lead_gets_no_draft_and_a_waiting_one_is_withdrawn(self):
        plan = self.decide(tp.lead(1))
        planner.apply(self.led, plan, self.content)
        mid = self.led.messages()[0]["id"]
        self.led.set_lead_status(1, "angry", "real", evidence_message_id=5, last_message_id=5, since=100)
        plan = self.decide(tp.lead(1))
        self.assertEqual((plan["leads"][1]["status"], reasons(plan["leads"][1]["blocks"])), ("blocked", ["status_angry"]))
        done = planner.apply(self.led, plan, self.content)
        self.assertEqual((done["withdrawn"], self.led.message(mid)["status"]), (1, "rejected"))
        self.assertEqual(self.led.message(mid)["reason"], "guardrail:status_angry")
        self.assertEqual(self.decide(tp.lead(1))["leads"][1]["status"], "blocked")     # and no new draft is queued
        self.assertEqual(planner.apply(self.led, self.decide(tp.lead(1)), self.content)["queued"], {})
        self.assertEqual(self.led.events(), {})                                        # a real status writes no hand-off event

    def test_an_open_complaint_holds_a_calm_customer_too(self):
        self.led.set_lead_status(1, "neutral", "real", open_complaint=True, evidence_message_id=5, last_message_id=5, since=100)
        self.assertEqual(reasons(self.decide(tp.lead(1))["leads"][1]["blocks"]), ["open_complaint"])

    def test_an_unhappy_lead_gets_no_nudge(self):
        self.led.set_lead_status(2, "unhappy", "real", evidence_message_id=5, last_message_id=5, since=100)
        d = self.decide(self.old)["leads"][2]
        self.assertEqual((d["step"], d["status"], reasons(d["blocks"])), ("first_call", "blocked", ["unhappy_no_nudge"]))      # the shop wrote before: the first step is a nudge to them
        self.led.set_lead_status(1, "unhappy", "real", evidence_message_id=6, last_message_id=6, since=100)
        self.assertEqual(self.decide(tp.lead(1))["leads"][1]["status"], "due")         # a first contact is not a nudge

    def test_a_no_nudge_tag_and_a_hand_off_tag(self):
        self.led.set_tags(2, [{"tag": "not_booking_now", "confidence": "medium", "evidence_message_id": 4}])
        self.assertEqual(reasons(self.decide(self.old)["leads"][2]["blocks"]), ["tag_no_nudge"])
        self.led.set_tags(1, [{"tag": "complained_before", "confidence": "low", "evidence_message_id": 4}])
        self.assertEqual(reasons(self.decide(tp.lead(1))["leads"][1]["blocks"]), ["tag_hand_off"])

    def test_a_stop_tag_holds_the_lead_until_the_user_answers_and_never_suppresses_alone(self):
        planner.apply(self.led, self.decide(tp.lead(1), tp.lead(3)), self.content)
        for cid in (1, 3):
            self.led.set_tags(cid, [{"tag": "asked_not_to_contact", "confidence": "low", "evidence_message_id": 7}])
        plan = self.decide(tp.lead(1), tp.lead(3))
        self.assertEqual(reasons(plan["leads"][1]["blocks"]), ["stop_unconfirmed"])
        self.assertEqual(planner.summarize(plan)["held_by_status"], {"stop_unconfirmed": 2})
        self.assertEqual(planner.summarize(plan)["status_withdraws"], 2)
        self.assertEqual(self.led.suppression(), {})
        planner.apply(self.led, plan, self.content)                                    # the waiting drafts are withdrawn
        self.assertEqual({m["status"] for m in self.led.messages()}, {"rejected"})
        handling.decide_stop(self.led, LIST, 1, confirm=True)
        handling.decide_stop(self.led, LIST, 3, confirm=False)
        plan = self.decide(tp.lead(1), tp.lead(3))
        self.assertEqual(reasons(plan["leads"][1]["blocks"]), ["confirmed_opt_out"])   # suppressed, as the user's action
        self.assertEqual(plan["leads"][3]["status"], "due")                            # released: the follow-up goes on

    def test_the_first_message_cases_come_from_the_record_alone(self):
        case = handling.first_message_case
        self.assertEqual(case({"abandon_step": "select_time"}), "left_at_time")
        self.assertEqual(case({"abandon_step": "select_service"}), "left_earlier")
        self.assertEqual(case({"source": "if", "has_pet": True}), "form_with_pet")
        self.assertEqual(case({"source": "ob"}), "source_only")
        self.assertIsNone(case({"abandon_step": "select_time", "inbound_messages": 1}))
        self.assertIsNone(case({"staff_texts": 2}))
        lines = "\n".join(handling.first_message_lines({"source": "ob"}, 0))
        self.assertIn("nothing on file but the source", lines)
        self.assertIn("do not guess a pet", lines)
        plan = self.decide(tp.lead(1, abandon_step="select_time"), tp.lead(3, source="ob"), tp.lead(4, inbound_messages=2))
        self.assertEqual(planner.first_cases(tp.monitor(tp.lead(1, abandon_step="select_time"), tp.lead(3, source="ob"),
                                                        tp.lead(4, inbound_messages=2)), plan),
                         {"left the online booking at choosing a time": 1, "nothing on file but the source": 1})


class Talk(tc.Shop):
    """The conversation loop, with the stub answering the opposite of what the rule wants."""

    def ctx(self, *answers):
        tags.save_list(self.shop, RULED, approved=True)
        return super().ctx(*answers)

    def held(self, cid=1):
        return self.led.held(cid, statuses=["held"])

    def test_an_angry_message_is_handed_off_and_the_reply_call_is_never_made(self):
        ctx = self.ctx(mood("angry"), tc.reply(text="Here is 20% off if you book today!"))
        self.assertEqual(conversation.customer_says(ctx, 1, "This is ridiculous, you people are useless."), "ended")
        self.assertEqual([r["model"] for r in self.stub.requests], ["claude-haiku-5-5"])       # the tagger only
        self.assertEqual(self.texts(1), ["I'll pass this to the team at {shop_name} and they'll get back to you."])   # the shop's fixed line
        self.assertEqual((self.state_of(1), self.led.talk(1)["outcome"]), ("handed_off", "handed_off"))
        event, = [e for e in self.led.events()[1] if e["kind"] == "hand_off"]
        self.assertTrue(event["reason"].startswith("Status angry"))
        self.assertIn(("status", "status_angry"), {(h["guardrail"], h["reason"]) for h in self.led.hits(ctx.run_id())})
        self.assertEqual(ctx.counts["reply:written"], 0)

    def test_a_calm_complaint_goes_to_the_user_whatever_the_tagger_says(self):
        ctx = self.ctx(mood("satisfied", complaint=False), tc.reply(text="Glad to hear it!"))
        self.assertEqual(conversation.customer_says(ctx, 1, "Thanks. I would like a refund for last time, please."), "ended")
        self.assertEqual(len(self.stub.requests), 1)                                   # found by the word scan in code
        self.assertTrue([e for e in self.led.events()[1] if e["kind"] == "hand_off"][0]["reason"].startswith("Open complaint"))
        ctx = self.ctx(mood("neutral", complaint=True), tc.reply())
        self.assertEqual(conversation.customer_says(ctx, 2, "The cut was not what I asked for. What will you do about it?"), "ended")
        self.assertEqual(len(self.stub.requests), 1)                                   # the model's own flag

    def test_the_complaint_scan_holds_with_no_tag_list_and_when_the_tagger_fails(self):
        ctx = tc.Shop.ctx(self, tc.reply())                                            # no approved list: no tagger call at all
        self.assertEqual(conversation.customer_says(ctx, 1, "I want my money back"), "ended")
        self.assertEqual(self.stub.requests, [])
        ctx = self.ctx(tm.answer(text="not json"), tc.reply())                         # the tagger's answer is unusable
        self.assertEqual(conversation.customer_says(ctx, 2, "I will leave a bad review"), "ended")
        self.assertEqual(len(self.stub.requests), 1)

    def test_a_hand_off_tag_from_real_history_stops_the_reply(self):
        self.led.set_tags(1, [{"tag": "complained_before", "confidence": "low", "evidence_message_id": 3}])
        ctx = self.ctx(mood("satisfied"), tc.reply())
        self.assertEqual(conversation.customer_says(ctx, 1, "Hi, can I book?"), "ended")
        self.assertEqual((len(self.stub.requests), self.state_of(1)), (1, "handed_off"))

    def test_an_unhappy_customers_reply_is_held_and_not_delivered(self):
        ctx = self.ctx(mood("unhappy"), tc.reply(text="Sorry about that, {owner_first_name}. Can I help find a time?"))
        self.assertEqual(conversation.customer_says(ctx, 1, "Honestly I was not impressed last time."), "held")
        self.assertEqual(self.texts(1), [])                                            # nothing reached the customer
        row, = self.held()
        self.assertEqual((row["why"], row["action"], row["origin"], row["text"]),
                         ("status_unhappy", "reply", "simulated", "Sorry about that, {owner_first_name}. Can I help find a time?"))
        self.assertEqual(self.led.talk(1)["status"], "open")
        self.assertEqual(conversation.release_held(ctx, row["id"], "approve"), "open")
        self.assertEqual(self.texts(1), ["Sorry about that, {owner_first_name}. Can I help find a time?"])
        approved = self.led.held_reply(row["id"])
        self.assertEqual((approved["status"], approved["actor"]), ("approved", "user"))
        with self.assertRaises(conversation.HeldRefused) as caught:                    # it is not waiting any more
            conversation.release_held(ctx, row["id"], "approve")
        self.assertEqual(caught.exception.why, "not_held")

    def test_an_edited_held_reply_is_checked_again_and_a_rejected_one_hands_off(self):
        ctx = self.ctx(mood("unhappy"), tc.reply(text="Sorry about that."), mood("unhappy"), tc.reply(text="Sorry again."))
        conversation.customer_says(ctx, 1, "Not happy with how that went.")
        row, = self.held()
        with mock.patch.object(approval, "lead_names", lambda shop, cid: {"first": "Owner1", "pets": ["Pet1"]}):
            with self.assertRaises(conversation.HeldRefused) as caught:                # the user's own wording fails the price guardrail
                conversation.release_held(ctx, row["id"], "edit", text="Sorry Owner1. A groom is $999 for you.")
            self.assertEqual((caught.exception.why, self.held()[0]["status"], self.texts(1)), ("guardrail", "held", []))
            self.assertEqual(conversation.release_held(ctx, row["id"], "edit", text="Sorry Owner1, that should not happen."), "open")
        done = self.led.held_reply(row["id"])
        self.assertEqual((done["text"], done["original_text"]), ("Sorry {owner_first_name}, that should not happen.", "Sorry about that."))
        self.assertEqual(self.texts(1), ["Sorry {owner_first_name}, that should not happen."])
        conversation.customer_says(ctx, 2, "I was disappointed, to be honest.")
        other, = self.held(2)
        with self.assertRaises(conversation.HeldRefused):
            conversation.release_held(ctx, other["id"], "reject")                      # a reason is needed
        self.assertEqual(conversation.release_held(ctx, other["id"], "reject", note="I will call them myself"), "ended")
        self.assertEqual((self.texts(2), self.state_of(2)), ([], "handed_off"))        # no line to the customer

    def test_a_booking_for_an_unhappy_customer_is_made_only_when_the_user_approves(self):
        ctx = self.ctx(mood("unhappy"), tc.reply("look_up_slots", "", weight_lbs=18, family="groom", service_key="groom_s"),
                       tc.reply("book_slot", "Booked: {S1}, from $80.", weight_lbs=18, family="groom", service_key="groom_s", slot_id="S1"))
        self.assertEqual(conversation.customer_says(ctx, 1, "Fine. 18 lbs, a haircut, first time you have. Last time was a letdown."), "held")
        self.assertEqual((self.led.bookings(), self.texts(1)), ([], []))
        row, = self.held()
        self.assertEqual(row["action"], "book_slot")
        self.assertEqual(conversation.release_held(ctx, row["id"], "approve"), "ended")
        self.assertEqual((len(self.led.bookings()), self.led.talk(1)["outcome"]), (1, "booked"))
        self.assertEqual(self.texts(1), ["Booked: Tue Dec 22 at 12:00 PM, from $80."])

    def test_a_newer_customer_message_withdraws_the_reply_that_still_waited(self):
        ctx = self.ctx(mood("unhappy"), tc.reply(text="First answer."), mood("angry"))
        conversation.customer_says(ctx, 1, "I am not pleased.")
        first, = self.held()
        self.assertEqual(conversation.customer_says(ctx, 1, "Are you even reading this? Unbelievable!"), "ended")
        self.assertEqual((self.led.held_reply(first["id"])["status"], self.held(), self.state_of(1)), ("withdrawn", [], "handed_off"))

    def test_a_stop_tag_holds_the_reply_and_only_the_users_answer_releases_or_suppresses(self):
        self.led.set_tags(1, [{"tag": "asked_not_to_contact", "confidence": "low", "evidence_message_id": 3}])
        ctx = self.ctx(mood("neutral"), tc.reply(text="Happy to help."))
        self.assertEqual(conversation.customer_says(ctx, 1, "Do you have a time this week?"), "held")
        row, = self.held()
        self.assertEqual((row["why"], self.led.suppression()), ("stop_unconfirmed", {}))
        with self.assertRaises(conversation.HeldRefused) as caught:
            conversation.release_held(ctx, row["id"], "approve")
        self.assertEqual(caught.exception.why, "confirm_first")
        handling.decide_stop(self.led, ctx.content.tag_list, 1, confirm=True)
        self.assertEqual((self.led.held_reply(row["id"])["status"], self.led.talk(1)["outcome"], self.texts(1)), ("withdrawn", "opted_out", []))
        self.assertEqual(self.led.suppression(), {1: {"confirmed"}})
        self.assertEqual(conversation.customer_says(ctx, 1, "hello?"), "ended")       # opted out: nothing more is written

    def test_a_stop_word_still_suppresses_at_once_with_no_confirmation(self):
        ctx = self.ctx()
        self.assertEqual(conversation.customer_says(ctx, 1, "STOP"), "ended")
        self.assertEqual((self.led.suppression(), self.stub.requests, self.led.stop_reviews()), ({1: {"simulated"}}, [], []))

    def test_the_reply_call_gets_status_tags_specifics_and_actions_and_passes_the_outgoing_check(self):
        self.led.set_tags(1, [{"tag": "special_requests", "confidence": "high", "evidence_message_id": 3, "detail": "no shaving"},
                              {"tag": "replies_fast", "confidence": "high", "evidence_message_id": 3}])
        ctx = self.ctx(mood("confused", found=["asks_about_price"]), tc.reply())
        conversation.customer_says(ctx, 1, "Sorry, I do not follow. What does it cost?")
        user = self.user(1)
        self.assertIn("customer status: confused (simulated)", user)
        self.assertIn("- Asks about price (high, simulated). Do: Say the price when weight and service are known.", user)
        self.assertIn("- Special requests (high, real). Do: Acknowledge the request.", user)       # the test shop's switch is off: no detail
        self.assertNotIn("no shaving", user)
        self.assertIn("- Replies fast (high, real)\n", user)
        self.assertEqual(outgoing.problems(self.stub.requests[1], ctx.names), [])
        on = dataclasses.replace(ctx, shop=dataclasses.replace(self.shop, use_message_text=True))
        self.assertIn("note: no shaving", conversation.user_text(on, 1))

    def test_times_that_fit_a_limited_times_tag_come_first(self):
        self.led.set_tags(1, [{"tag": "limited_times", "confidence": "high", "evidence_message_id": 3, "days": ["wed"], "part_of_day": "afternoon"}])
        ctx = self.ctx()
        shown = conversation.slot_list(ctx, 1, "groom_s")
        fitting = [s for s in shown["slots"] if s["fits"]]
        self.assertTrue(fitting and shown["slots"][:len(fitting)] == fitting)          # the matches lead the list
        self.assertTrue(all(s["label"].startswith("Wed") and s["start_min"] >= 720 for s in fitting))
        self.assertIn("(fits the customer's times)", conversation.slots_text(shown, ctx.catalog))
        self.assertEqual(shown["prefer"], "Wed, afternoon")


class Run(tc.Shop):
    """`simulate` and the delivery of a timed message."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(simulator, "_write", lambda ctx, mid: None)       # writing a draft is piece 5's
        patcher.start()
        self.addCleanup(patcher.stop)

    def persona(self, cid, **changes):
        self.led.set_talk(cid, persona=json.dumps({**tc.PERSONA, **changes}))

    def ctx(self, *answers):
        tags.save_list(self.shop, RULED, approved=True)
        return super().ctx(*answers)

    def test_the_simulator_waits_at_a_held_reply_and_auto_approve_releases_it_as_simulate(self):
        self.persona(1, says="I was not thrilled last time, but ok.")
        ctx = self.ctx(mood("unhappy"), tc.reply(text="Sorry to hear that."), tc.customer(action="silent"))
        self.led.act(self.drafts[1], "approve")
        self.assertEqual(simulator.play(ctx, 1), "waiting_for_approval")
        row, = self.led.held(1, statuses=["held"])
        self.assertEqual(simulator.play(ctx, 1), "waiting_for_approval")               # still waiting; nothing new was asked
        self.assertEqual(len(self.stub.requests), 2)
        simulator.play(ctx, 1, auto_approve=True)
        done = self.led.held_reply(row["id"])
        self.assertEqual((done["status"], done["actor"]), ("approved", "simulate"))    # never as the user
        self.assertIn("Sorry to hear that.", [r["text"] for r in self.led.conversation(1) if r["sender"] == "agent"])

    def test_an_approved_message_is_not_delivered_once_the_lead_is_angry(self):
        self.persona(1)
        ctx = self.ctx()
        self.led.act(self.drafts[1], "approve")
        self.led.set_lead_status(1, "angry", "real", evidence_message_id=5, last_message_id=5, since=100)
        self.assertEqual(simulator._deliver(ctx, 1, self.led.message(self.drafts[1]), tc.PERSONA), "")
        self.assertEqual((self.led.message(self.drafts[1])["status"], self.led.conversation(1)), ("rejected", []))
        self.assertEqual(simulator.play(ctx, 1, auto_approve=True), "needs_you")       # the simulation has nothing to play
        self.assertEqual(self.stub.requests, [])

    def test_a_price_in_an_approved_message_is_checked_again_at_delivery(self):
        self.persona(1)
        ctx = self.ctx()
        self.led.set_model_text(self.drafts[1], "Hi {owner_first_name}, a first visit is from $80.")
        self.led.act(self.drafts[1], "approve")
        self.assertEqual(simulator._deliver(ctx, 1, self.led.message(self.drafts[1]), tc.PERSONA), "")
        self.assertEqual(self.led.message(self.drafts[1])["reason"], "guardrail:price_in_timed_message")

    def test_a_simulated_stop_tag_waits_for_the_user_even_with_auto_approve(self):
        self.persona(1, says="please do not message me again about this")
        ctx = self.ctx(mood("neutral", found=["asked_not_to_contact"]), tc.reply(text="Understood."))
        self.led.act(self.drafts[1], "approve")
        self.assertEqual(simulator.play(ctx, 1, auto_approve=True), "waiting_for_you")
        self.assertEqual((self.led.suppression(), len(self.led.held(1, statuses=["held"]))), ({}, 1))


class Writer(tc.Shop):
    """The call that writes a timed message: what it receives (plan section 2) and what its answer may hold."""

    def job(self, cid=1, shop=None, **lead_changes):
        tags.save_list(self.shop, RULED, approved=True)
        shop = shop or self.shop
        monitor = json.loads(state.leads_path(self.shop).read_text())
        for x in monitor["leads"]:
            if x["customer_id"] == cid:
                x.update(lead_changes)
        content = conversation.shop_content.load(self.shop)
        con = sqlite3.connect(f"file:{self.shop.snapshot_path}?mode=ro", uri=True)
        self.addCleanup(con.close)
        return writer.prepare(shop, self.led, monitor, content, tp.TZ, self.drafts[cid], con)

    def user(self, job):
        return job["request"]["messages"][0]["content"]

    def test_a_lead_with_no_messages_gets_its_case_and_only_what_the_record_holds(self):
        user = self.user(self.job(1, source="ob", abandon_step="select_time", has_pet=True))
        self.assertIn("first message to a lead with no messages on file. The record holds: left the online booking at choosing a time.", user)
        self.assertIn("customer status: unknown (the customer has written nothing)", user)
        self.assertIn("tags: none", user)
        self.assertNotIn("automatic booking-recovery text", user)                      # it did not go out
        self.assertNotIn("do not guess a pet", user)
        bare = self.user(self.job(2, source="ob", has_pet=False))
        self.assertIn("nothing on file but the source", bare)
        self.assertIn("No pet is on file: do not guess a pet, a breed or a size.", bare)
        self.assertNotIn("price lookup", bare)

    def test_the_card_says_the_automatic_text_went_out_only_when_it_did(self):
        sent = self.user(self.job(1, got_recovery_text=True, first_recovery_text_at=tp.at("2026-12-21 10:05")))
        self.assertIn("automatic booking-recovery text already sent: yes, 1 days ago", sent)
        self.assertNotIn("automatic booking-recovery", self.user(self.job(2, got_recovery_text=False, first_recovery_text_at=None)))
        wrote = self.user(self.job(3, inbound_messages=1, last_inbound_at=tp.at("2026-12-21 11:00")))
        self.assertNotIn("first message to a lead with no messages", wrote)            # the customer wrote: not such a lead

    def test_the_writer_gets_tags_specifics_and_actions_and_the_request_passes_the_outgoing_check(self):
        self.led.set_tags(1, [{"tag": "special_requests", "confidence": "high", "evidence_message_id": 3, "detail": "no shaving"},
                              {"tag": "limited_times", "confidence": "high", "evidence_message_id": 3, "days": ["wed"], "part_of_day": "afternoon"},
                              {"tag": "replies_fast", "confidence": "medium", "evidence_message_id": 3}])
        self.led.set_lead_status(1, "satisfied", "real", evidence_message_id=3, last_message_id=3, since=100)
        job = self.job(1)
        user = self.user(job)
        self.assertIn("customer status: satisfied (real)", user)
        self.assertIn("- Limited times (high, real); times: Wed, afternoon. Do: Offer only times that fit.", user)
        self.assertIn("- Special requests (high, real). Do: Acknowledge the request.", user)
        self.assertNotIn("no shaving", user)                                           # `use_message_text` is off for this shop
        self.assertIn("- Replies fast (medium, real)\n", user)                         # shown, and no instruction
        self.assertIn("(fits the customer's times)", user)
        self.assertEqual(outgoing.problems(job["request"], job["names"]), [])
        for secret in ("Owner1", "Secret1", "Pet1"):
            self.assertNotIn(secret, json.dumps(job["request"]))
        on = self.job(1, shop=dataclasses.replace(self.shop, use_message_text=True))
        self.assertIn("note: no shaving", self.user(on))
        self.assertEqual(outgoing.problems(on["request"], on["names"]), [])

    def test_a_detail_that_holds_a_phone_never_leaves_this_machine(self):
        self.led.set_tags(1, [{"tag": "special_requests", "confidence": "high", "evidence_message_id": 3, "detail": "call 312-555-0142 first"}])
        job = self.job(1, shop=dataclasses.replace(self.shop, use_message_text=True))
        self.assertEqual(outgoing.problems(job["request"], job["names"]), ["phone"])   # the outgoing check refuses the request

    def test_a_price_may_be_written_only_with_the_tag_and_weight_and_service_known(self):
        self.assertEqual(self.job(1)["prices"], set())
        self.led.set_tags(1, [{"tag": "asks_about_price", "confidence": "high", "evidence_message_id": 3}])
        self.assertEqual(self.job(1)["prices"], set())                                 # no service known: no lead record holds one
        self.led.set_talk(1, family="groom")                                           # settled in a conversation; weight 18 is on the pet record
        job = self.job(1)
        self.assertEqual(job["prices"], {80.0})
        self.assertIn("price lookup (the lead asked about price; family groom, 18 lbs)", self.user(job))
        slots = {"slots": [], "verified": True}
        good = writer.validate({"text": "Hi {owner_first_name}, a small groom is from $80.", "slots": []}, "call", slots, job["prices"])
        self.assertEqual(good[1], [])
        for text in ("Hi, it is from $85.", "Hi, from $80 and 10% off."):
            self.assertTrue(writer.validate({"text": text, "slots": []}, "call", slots, job["prices"])[1])
        self.assertTrue(writer.validate({"text": "Hi, it is from $80.", "slots": []}, "call", slots)[1])      # no lookup: no amount at all
        self.led.set_tags(2, [{"tag": "replies_fast", "confidence": "high", "evidence_message_id": 3}])
        self.led.set_talk(2, family="groom")
        self.assertEqual(self.job(2)["prices"], set())                                 # weight and service known, but the lead did not ask

    def test_a_blocked_lead_is_not_written_for(self):
        self.led.set_lead_status(1, "angry", "real", evidence_message_id=3, last_message_id=3, since=100)
        with self.assertRaises(writer.Refused) as caught:
            self.job(1)
        self.assertEqual(caught.exception.why, "guardrail")

    def test_approving_runs_the_status_rule_and_the_price_check_again(self):
        monitor = json.loads(state.leads_path(self.shop).read_text())
        content = conversation.shop_content.load(self.shop)
        do = lambda mid, action, **more: approval.apply(self.led, monitor, content, tp.TZ, self.shop, mid, action,
                                                        names={"first": "Owner1", "pets": []}, **more)
        with self.assertRaises(approval.Refused) as caught:                            # the user's own edit states a price
            do(self.drafts[1], "edit", text="Hi Owner1, a groom is $80 for you.")
        self.assertEqual((caught.exception.why, self.led.message(self.drafts[1])["status"]), ("guardrail", "draft"))
        self.led.set_model_text(self.drafts[2], "Hi {owner_first_name}, it is from $80.")
        out = do(self.drafts[2], "approve")                                            # a stored text with a price: withdrawn
        self.assertEqual((out["ok"], self.led.message(self.drafts[2])["reason"]), (False, "guardrail:price_in_timed_message"))
        tags.save_list(self.shop, RULED, approved=True)
        content = conversation.shop_content.load(self.shop)
        self.led.set_tags(3, [{"tag": "asked_not_to_contact", "confidence": "low", "evidence_message_id": 3}])
        out = do(self.drafts[3], "approve")
        self.assertEqual((out["ok"], self.led.message(self.drafts[3])["reason"]), (False, "guardrail:stop_unconfirmed"))


class Page(tc.Shop):
    """state.json and the endpoints behind the "Needs you" items."""

    def setUp(self):
        super().setUp()
        tags.save_list(self.shop, RULED, approved=True)
        self.stub = tm.Stub()
        real_open = conversation.open_ctx
        for target, name, value in (
                (chat.apikey, "status", lambda shop: {"set": True, "last4": "test"}),
                (chat.conversation, "open_ctx", lambda shop, led, client=None, after_message=None:
                    real_open(shop, led, client=self.stub, after_message=after_message))):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.server = serve.make_server(self.shop, port=0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def page(self):
        state.write_state(self.shop, rebuild_leads=False)
        return json.loads(state.state_path(self.shop).read_text())

    def post(self, path, body=None, host=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=json.dumps(body or {}).encode(), method="POST",
                                     headers={"Content-Type": "application/json", **({"Host": host} if host else {})})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as err:
            body = err.read()
            return err.code, (json.loads(body) if body.startswith(b"{") else {})

    def test_the_page_lists_what_only_the_user_can_decide(self):
        self.led.set_tags(1, [{"tag": "asked_not_to_contact", "confidence": "low", "evidence_message_id": 3}])
        self.led.set_lead_status(2, "angry", "real", evidence_message_id=3, last_message_id=3, since=100)
        self.led.set_talk(3, origin="typed")
        self.led.hold_reply(3, "Sorry, {owner_first_name}. {pet_name} deserves better.", "status_unhappy", at=tp.at("2026-12-22 12:00"), origin="typed")
        page = self.page()
        kinds = {(n["lead_id"], n["kind"]) for n in page["needs_you"]}
        self.assertEqual(kinds, {("c1", "stop"), ("c2", "status"), ("c3", "reply")})
        reply = next(n for n in page["needs_you"] if n["kind"] == "reply")
        self.assertEqual((reply["text"], reply["origin"]), ("Sorry, Owner3. Pet3 deserves better.", "typed"))      # names filled in locally
        self.assertNotIn("Secret", json.dumps(page))                                   # no last name reaches the page
        self.assertEqual(page["held_by_status"], {"stop_unconfirmed": 1, "status_angry": 1})
        self.assertEqual([n["kind"] for n in next(l for l in page["leads"] if l["id"] == "c1")["needs_you"]], ["stop"])

    def test_confirming_a_stop_tag_suppresses_and_not_a_stop_releases(self):
        for cid in (1, 2):
            self.led.set_tags(cid, [{"tag": "asked_not_to_contact", "confidence": "high", "evidence_message_id": 3}])
        self.assertEqual(self.post("/api/leads/c1/confirm-stop")[0], 200)
        self.assertEqual(self.post("/api/leads/c2/not-a-stop")[1]["decision"], "not_a_stop")
        self.assertEqual(self.led.suppression(), {1: {"confirmed"}})
        self.assertEqual([r["actor"] for r in self.led.stop_reviews()], ["user", "user"])
        self.assertEqual(self.post("/api/leads/c2/confirm-stop")[0], 404)              # nothing is waiting any more
        self.assertEqual(self.post("/api/leads/c1/confirm-stop", {"x": 1})[0], 400)
        self.assertEqual(self.post("/api/leads/c3/confirm-stop", host="evil.example")[0], 403)     # the host check stays
        page = self.page()
        self.assertEqual(page["needs_you"], [])
        blocked = next(l for l in page["leads"] if l["id"] == "c1")["plan"]["blocked"]
        self.assertEqual([b["reason"] for b in blocked], ["confirmed_opt_out"])

    def test_a_held_reply_is_approved_edited_or_rejected_from_the_page(self):
        for cid in (1, 2, 3):
            self.led.set_talk(cid, origin="typed", paused=1)
            self.led.say(cid, "customer", "message", "Not impressed.", tp.at("2026-12-22 12:00"), origin="typed")
            self.led.set_lead_status(cid, "unhappy", "typed", note="conversation message 1", last_message_id=1, since=100)
            self.led.hold_reply(cid, "Sorry about that, {owner_first_name}.", "status_unhappy", at=tp.at("2026-12-22 12:01"), origin="typed")
        self.assertEqual(self.post("/api/leads/c1/approve-reply")[0], 200)
        self.assertEqual(self.texts(1), ["Sorry about that, {owner_first_name}."])
        self.assertEqual(self.post("/api/leads/c1/approve-reply")[0], 404)             # nothing waits any more
        code, body = self.post("/api/leads/c2/edit-reply", {"text": "Sorry Owner2. It is $999."})
        self.assertEqual((code, self.texts(2)), (409, []))                             # the price guardrail, on the user's own text
        self.assertEqual(self.post("/api/leads/c2/edit-reply", {"text": "Sorry Owner2, we will do better."})[0], 200)
        self.assertEqual(self.texts(2), ["Sorry {owner_first_name}, we will do better."])
        self.assertEqual(self.post("/api/leads/c3/reject-reply", {"text": ""})[0], 400)            # a reason is needed
        self.assertEqual(self.post("/api/leads/c3/reject-reply", {"text": "I will handle this one"})[0], 200)
        self.assertEqual((self.texts(3), self.led.talk(3)["outcome"]), ([], "handed_off"))
        self.assertEqual(self.post("/api/leads/c3/edit-reply", {})[0], 400)
        self.assertEqual(self.stub.requests, [])                                       # no model was needed for any of it


class File(unittest.TestCase):
    def test_the_shops_own_list_uses_rules_code_knows_and_keeps_all_eighteen_tags(self):
        from core.shop import load_shop
        current = tags.load_list(load_shop())
        self.assertEqual(len(current["tags"]), 18)
        rules = {t["key"]: t["rule"] for t in current["tags"] if t["rule"]}
        self.assertEqual(rules, {"complained_before": "hand_off", "asked_not_to_contact": "confirm_stop", "not_booking_now": "no_nudge",
                                 "limited_times": "prefer_slots", "asks_about_price": "quote_price"})
        self.assertEqual(sum(not t["action"] for t in current["tags"]), 3)             # shown, not used


if __name__ == "__main__":
    unittest.main()
