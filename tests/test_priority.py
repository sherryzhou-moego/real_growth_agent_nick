"""Piece T4 (docs/tag-change-plan.md, change H): lead priority. Three bands from fixed rules, one line of
reason per lead, and proof that the band orders the work and changes nothing else.

No model, no Redshift, nothing of the real shop but its rules files (content, no customer data): the
leads, the ledger and the snapshot are made up in memory. Every name and note below is invented.
"""
import copy
import sqlite3
import unittest
from dataclasses import replace

from core import ledger, planner, priority, state
from tests import test_planner as tp
from tests import test_state as ts

DAY, HOUR = 86400, 3600
NOW = 1_800_000_000
RULES = tp.files()[1]["priority"]                      # the shop's own section, as the user edits it
CFG = priority.parse(RULES)
TAGS = {"tags": [
    {"key": "asks_about_price", "label": "Asks about price", "rule": "quote_price"},
    {"key": "limited_times", "label": "Limited times", "rule": "prefer_slots"},
    {"key": "states_services_wanted", "label": "States services wanted", "rule": ""},
    {"key": "books_multiple_dogs", "label": "Books multiple dogs", "rule": ""},
    {"key": "replies_fast", "label": "Replies fast", "rule": ""},
    {"key": "asked_not_to_contact", "label": "Asked not to contact", "rule": "confirm_stop"},
    {"key": "complained_before", "label": "Complained before", "rule": "hand_off"},
]}
CONTENT = replace(tp.CONTENT, tag_list=TAGS)
EVERYONE_HIGH = priority.parse({"high": [{"id": "all", "lead_age_days": 99999}]})


def facts(age_days, wrote=None, tags=(), pet=False, status=None):
    """A lead `age_days` old; wrote = days since the customer last wrote; tags = (key, days ago, specifics)."""
    return {"now": NOW, "created_at": NOW - int(age_days * DAY), "wrote_at": None if wrote is None else NOW - int(wrote * DAY),
            "pet_with_weight": pet, "status": status,
            "tags": [{"key": k, "label": k.replace("_", " ").capitalize(), "specifics": s, "at": None if d is None else NOW - int(d * DAY)}
                     for k, d, s in tags]}


def got(*args, cfg=CFG, **more):
    r = priority.rank(facts(*args, **more), cfg)
    return r["band"], r["rule"], r["reason"]


class Bands(unittest.TestCase):
    """One test per row of the table in change plan 9.3, each with its reason line."""

    def test_high_a_lead_at_most_one_day_old(self):
        self.assertEqual(got(5 / 24), ("high", "new_lead", "New: came in 5 hours ago"))
        self.assertEqual(got(1)[:2], ("high", "new_lead"))
        self.assertEqual(got(0.01)[2], "New: came in under an hour ago")

    def test_high_the_customer_wrote_in_the_last_three_days(self):
        self.assertEqual(got(20, wrote=1), ("high", "wrote_recently", "Wrote yesterday"))
        self.assertEqual(got(20, wrote=3)[:2], ("high", "wrote_recently"))
        self.assertEqual(got(20, wrote=0.2)[2], "Wrote 4 hours ago")

    def test_high_a_counted_tag_whose_message_is_at_most_seven_days_old(self):
        self.assertEqual(got(20, wrote=5, tags=[("limited_times", 5, "Sat, morning")]),
                         ("high", "asked_recently", "Limited times: Sat, morning (5 days ago)"))
        self.assertEqual(got(20, wrote=6, tags=[("asks_about_price", 6, "")]), ("high", "asked_recently", "Asks about price (6 days ago)"))
        self.assertEqual(got(20, wrote=7, tags=[("states_services_wanted", 7, "")])[:2], ("high", "asked_recently"))

    def test_an_older_tag_a_tag_that_is_not_counted_and_a_tag_with_no_date_do_not_make_high(self):
        self.assertEqual(got(20, wrote=8, tags=[("asks_about_price", 8, "")])[:2], ("medium", "wrote_this_month"))
        self.assertEqual(got(20, wrote=5, tags=[("replies_fast", 5, "")])[:2], ("medium", "wrote_this_month"))
        self.assertEqual(got(20, tags=[("asks_about_price", None, "")])[:2], ("low", "rest"))

    def test_medium_a_lead_at_most_seven_days_old(self):
        self.assertEqual(got(3), ("medium", "recent_lead", "Came in 3 days ago"))
        self.assertEqual(got(7)[:2], ("medium", "recent_lead"))

    def test_medium_a_pet_with_a_weight_and_at_most_thirty_days_old(self):
        self.assertEqual(got(12, pet=True), ("medium", "pet_and_weight", "Pet and weight on file, 12 days old"))
        self.assertEqual(got(31, pet=True)[:2], ("low", "rest"))

    def test_medium_the_customer_wrote_in_the_last_thirty_days(self):
        self.assertEqual(got(40, wrote=10), ("medium", "wrote_this_month", "Wrote 10 days ago"))

    def test_low_everything_else(self):
        self.assertEqual(got(20), ("low", "rest", "Came in 20 days ago, has not written"))
        self.assertEqual(got(40, wrote=35), ("low", "rest", "Last wrote 35 days ago"))

    def test_a_lead_with_no_message_gets_its_band_from_age_and_the_pet_alone(self):
        self.assertEqual([got(a, pet=p)[0] for a, p in ((0.5, False), (4, False), (20, True), (20, False))],
                         ["high", "medium", "medium", "low"])

    def test_the_first_rule_that_fits_decides(self):
        self.assertEqual(got(0.5, wrote=0.1, tags=[("asks_about_price", 0.1, "")], pet=True)[1], "new_lead")
        self.assertEqual(got(5, wrote=1, pet=True)[1], "wrote_recently")


class WithinBand(unittest.TestCase):
    def order(self, **leads):
        ranks = {name: priority.rank(f, CFG) for name, f in leads.items()}
        return sorted(ranks, key=lambda n: ranks[n]["order"])

    def test_satisfied_first_unhappy_last_then_value_then_the_newest_signal(self):
        self.assertEqual(self.order(
            unhappy=facts(2, status="unhappy"), plain_old=facts(6), plain_new=facts(3),
            two_dogs=facts(6, tags=[("books_multiple_dogs", None, "")]), satisfied=facts(6.5, status="satisfied")),
            ["satisfied", "two_dogs", "plain_new", "plain_old", "unhappy"])

    def test_status_and_value_never_move_a_lead_across_bands(self):
        best_medium = facts(6, status="satisfied", tags=[("books_multiple_dogs", None, ""), ("states_services_wanted", None, "")])
        self.assertEqual(self.order(medium=best_medium, high=facts(0.5, status="unhappy"), low=facts(20, status="satisfied")),
                         ["high", "medium", "low"])
        self.assertEqual(priority.rank(best_medium, CFG)["band"], "medium")
        self.assertEqual(priority.rank(facts(0.5, status="unhappy"), CFG)["band"], "high")


class ShopFile(unittest.TestCase):
    """The thresholds and the tags that count are content: changing the file changes the result."""

    def changed(self, edit):
        section = copy.deepcopy(RULES)
        edit(section)
        return priority.parse(section)

    def test_a_changed_day_limit_changes_the_band(self):
        self.assertEqual(got(2)[0], "medium")
        self.assertEqual(got(2, cfg=self.changed(lambda s: s["high"][0].update(lead_age_days=3)))[:2], ("high", "new_lead"))
        self.assertEqual(got(5, cfg=self.changed(lambda s: s["medium"][0].update(lead_age_days=4)))[0], "low")

    def test_a_changed_tag_list_changes_the_band(self):
        counted = self.changed(lambda s: s["high"][2].update(tags=["replies_fast"]))
        self.assertEqual(got(20, wrote=5, tags=[("replies_fast", 5, "")], cfg=counted)[:2], ("high", "asked_recently"))
        self.assertEqual(got(20, wrote=5, tags=[("asks_about_price", 5, "")], cfg=counted)[0], "medium")

    def test_a_changed_order_inside_the_band(self):
        cfg = self.changed(lambda s: s["within_band"].update(status_first=["confused"]))
        a, b = priority.rank(facts(6, status="satisfied"), cfg), priority.rank(facts(6.5, status="confused"), cfg)
        self.assertLess(b["order"], a["order"])

    def test_no_section_means_every_lead_is_low(self):
        self.assertEqual(got(0.1, wrote=0.1, pet=True, cfg=priority.parse(None))[:2], ("low", "rest"))

    def test_a_broken_section_is_refused(self):
        for bad in ({"high": [{"id": "a", "lead_age_days": 0}]}, {"high": [{"id": "a", "lead_age_days": "soon"}]},
                    {"high": [{"id": "a", "tags": ["x"]}]}, {"high": [{"id": "a", "tag_within_days": 3}]},
                    {"high": [{"id": "a"}]}, {"high": [{"lead_age_days": 1}]}, {"urgent": []},
                    {"high": [{"id": "a", "lead_age_days": 1}], "medium": [{"id": "a", "lead_age_days": 2}]},
                    {"high": [{"id": "a", "lead_age_days": 1, "score": 9}]}, {"high": [{"id": "a", "pet_with_weight": False}]},
                    {"high": [{"id": "a", "lead_age_days": 1, "backed_by": "a hunch"}]}, {"within_band": {"weights": {}}}):
            with self.assertRaises(ValueError, msg=str(bad)):
                priority.parse(bad)

    def test_the_shop_file_says_what_backs_each_rule(self):
        backed = {r["id"]: r["backed_by"] for r in priority.rules_view(CFG)}
        self.assertEqual({k for k, v in backed.items() if v == "history"}, {"new_lead", "recent_lead", "pet_and_weight", "rest"})
        self.assertEqual({k for k, v in backed.items() if v == "judgment"}, {"wrote_recently", "asked_recently", "wrote_this_month"})


def snapshot(*times):
    """A snapshot with only what priority reads: when each message was written (rowid 1, 2, ...)."""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE messages (create_time INTEGER)")
    con.executemany("INSERT INTO messages VALUES (?)", [(t,) for t in times])
    return con


AS_OF = planner._epoch(tp.AS_OF)


def new(cid, **more):
    """A lead that came in under four hours before the as-of time."""
    return tp.lead(cid, created="2026-12-22 08:00", **more)


class Leads(unittest.TestCase):
    """`evaluate`: the exclusions come first, real and conversation rows stay apart."""

    def setUp(self):
        self.led = ledger.Ledger()

    def ranks(self, *the_leads, content=CONTENT, con=None):
        mon = tp.monitor(*the_leads)
        plan = planner.evaluate(mon, self.led, content, tp.TZ)
        return priority.evaluate(mon, self.led, content, plan, con or snapshot())

    def test_angry_a_complaint_a_hand_off_tag_a_stop_tag_and_an_opt_out_are_never_ranked(self):
        self.led.set_lead_status(1, "angry", "real", evidence_message_id=1, last_message_id=1, since=100)
        self.led.set_lead_status(2, "neutral", "real", open_complaint=True, evidence_message_id=1, last_message_id=1, since=100)
        self.led.set_tags(3, [{"tag": "complained_before", "confidence": "low", "evidence_message_id": 1}])
        self.led.set_tags(4, [{"tag": "asked_not_to_contact", "confidence": "high", "evidence_message_id": 1}])
        self.led.add_event(5, "opt_out", "typed", at=AS_OF - 60)
        self.led.set_tags(6, [{"tag": "asked_not_to_contact", "confidence": "high", "evidence_message_id": 1}])
        from core import handling
        handling.decide_stop(self.led, TAGS, 6, confirm=True)
        the_leads = [tp.lead(i) for i in range(1, 9)] + [tp.lead(9, state="opted_out", opt_out="stop_word")]
        # Lead 5 opted out in a conversation: its state is closed, so it is not listed at all. Lead 6 is still
        # open and on the suppression list because the user confirmed its stop tag.
        why = {1: "status_angry", 2: "open_complaint", 3: "tag_hand_off", 4: "stop_unconfirmed", 6: "opted_out"}
        # Whatever the rules file says, a rule that makes every lead high included.
        for cfg in (CFG, EVERYONE_HIGH):
            ranks = self.ranks(*the_leads, content=replace(CONTENT, priority=cfg))
            self.assertEqual({c: e["excluded"] for c, e in ranks.items() if "excluded" in e}, why)
            for cid in why:
                self.assertNotIn("priority", ranks[cid])
                self.assertNotIn("shown", ranks[cid])
            self.assertEqual(sorted(c for c, e in ranks.items() if "priority" in e), [7, 8])
            self.assertNotIn(9, ranks)                       # closed: not ranked and not listed as held back
            self.assertNotIn(5, ranks)
            s = priority.summarize(ranks)
            self.assertEqual((s["ranked"], s["excluded"]), (2, 5))
            self.assertEqual(s["excluded_by_reason"], {"status_angry": 1, "open_complaint": 1, "tag_hand_off": 1,
                                                       "stop_unconfirmed": 1, "opted_out": 1})

    def test_a_conversation_that_turns_angry_takes_the_lead_out_of_the_ranking(self):
        self.led.set_lead_status(1, "angry", "simulated", note="conversation message 1", last_message_id=1, since=100)
        self.assertEqual(self.ranks(tp.lead(1))[1]["excluded"], "status_angry")

    def test_a_stop_tag_the_user_released_is_ranked_like_any_other_lead(self):
        from core import handling
        self.led.set_tags(1, [{"tag": "asked_not_to_contact", "confidence": "low", "evidence_message_id": 1}])
        handling.decide_stop(self.led, TAGS, 1, confirm=False)
        self.assertEqual(self.ranks(new(1))[1]["priority"]["band"], "high")

    def test_an_unhappy_customer_is_ranked_last_in_its_band_not_left_out(self):
        self.led.set_lead_status(1, "unhappy", "real", evidence_message_id=1, last_message_id=1, since=100)
        ranks = self.ranks(new(1), tp.lead(2, created="2026-12-22 07:00"))
        self.assertEqual([ranks[c]["priority"]["band"] for c in (1, 2)], ["high", "high"])
        self.assertEqual(sorted(ranks, key=lambda c: priority.sort_key(ranks, c)), [2, 1])

    def test_the_facts_come_from_the_lead_the_real_tags_and_the_snapshot_times(self):
        self.led.set_tags(1, [{"tag": "limited_times", "confidence": "high", "evidence_message_id": 2, "days": ["sat"], "part_of_day": "morning"}])
        self.led.set_tags(2, [{"tag": "asks_about_price", "confidence": "high", "evidence_message_id": 1}])
        con = snapshot(AS_OF - 20 * DAY, AS_OF - 5 * DAY)
        old = dict(created="2026-11-27 10:00")
        ranks = self.ranks(tp.lead(1, last_inbound_at=AS_OF - 5 * DAY, **old), tp.lead(2, last_inbound_at=AS_OF - 20 * DAY, **old),
                           tp.lead(3, has_pet=True, has_weight=True, **old), tp.lead(4, has_pet=True, has_weight=False, **old), con=con)
        self.assertEqual({c: (e["priority"]["band"], e["priority"]["rule"]) for c, e in ranks.items()},
                         {1: ("high", "asked_recently"), 2: ("medium", "wrote_this_month"), 3: ("medium", "pet_and_weight"), 4: ("low", "rest")})
        self.assertEqual(ranks[1]["priority"]["reason"], "Limited times: Sat, morning (5 days ago)")

    def test_the_reason_line_never_holds_a_tags_free_note_or_a_message(self):
        self.led.set_tags(1, [{"tag": "states_services_wanted", "confidence": "high", "evidence_message_id": 1, "detail": "wants a lion cut for Biscuit"}])
        ranks = self.ranks(tp.lead(1, created="2026-11-27 10:00", last_inbound_at=AS_OF - 5 * DAY), con=snapshot(AS_OF - 5 * DAY))
        self.assertEqual(ranks[1]["priority"]["reason"], "States services wanted (5 days ago)")
        for e in self.ranks(*[new(i) for i in range(2, 5)]).values():
            self.assertRegex(e["priority"]["reason"], r"^New: came in \d+ hours ago$")

    def test_a_simulated_conversation_gives_a_second_band_and_never_changes_the_real_one(self):
        old = tp.lead(1, created="2026-11-27 10:00")
        before = self.ranks(old, new(2))
        self.assertIs(before[1]["shown"], before[1]["priority"])
        self.assertEqual((before[1]["priority"]["band"], before[1]["shown_origin"]), ("low", "real"))
        self.led.say(1, "customer", "reply", "an invented line", at=AS_OF - HOUR, origin="simulated")
        after = self.ranks(old, new(2))
        self.assertEqual(after[1]["priority"], before[1]["priority"])                 # real rows only
        self.assertEqual((after[1]["shown"]["band"], after[1]["shown"]["rule"], after[1]["shown_origin"]),
                         ("high", "wrote_recently", "simulated"))
        self.assertEqual(priority.summarize(after)["by_band"], {"high": 1, "medium": 0, "low": 1})      # the real counts
        self.assertEqual(priority.summarize(after, "shown")["by_band"], {"high": 2, "medium": 0, "low": 0})
        self.assertEqual(after[2]["shown_origin"], "real")

    def test_a_typed_conversation_is_marked_typed_and_a_conversation_tag_counts_only_there(self):
        mid = self.led.say(1, "customer", "reply", "an invented line", at=AS_OF - 5 * DAY, origin="typed")
        self.led.set_tags(1, [{"tag": "asks_about_price", "confidence": "high", "note": f"conversation message {mid}"}], origin="typed")
        e = self.ranks(tp.lead(1, created="2026-11-27 10:00"))[1]
        self.assertEqual((e["priority"]["band"], e["shown"]["band"], e["shown"]["rule"], e["shown_origin"]),
                         ("low", "high", "asked_recently", "typed"))


class OrderOnly(unittest.TestCase):
    """The band orders the work. Steps, timing, drafts and guardrails are the same with any rules."""

    LEADS = [tp.lead(1, created="2026-11-27 10:00"), new(2, consent_tier="none"), tp.lead(3, created="2026-12-18 10:00"),
             new(4), tp.lead(5, state="contacted_no_reply", created="2026-12-10 10:00", first_staff_text_at=tp.at("2026-12-10 12:00")),
             tp.lead(6, state="replied_not_booked", created="2026-12-15 10:00", last_inbound_at=tp.at("2026-12-16 10:00"))]

    def plan(self, led, cfg):
        content = replace(CONTENT, priority=cfg)
        mon = tp.monitor(*self.LEADS)
        plan = planner.evaluate(mon, led, content, tp.TZ)
        return plan, priority.evaluate(mon, led, content, plan, snapshot()), content

    def test_the_decisions_are_the_same_whatever_the_rules_say(self):
        seen = []
        for cfg in (CFG, EVERYONE_HIGH, priority.parse(None)):
            plan, ranks, _ = self.plan(ledger.Ledger(), cfg)
            ordered = priority.order(plan, ranks)
            self.assertEqual(set(ordered["leads"]), set(plan["leads"]))
            for cid, d in plan["leads"].items():
                self.assertIs(ordered["leads"][cid], d)                    # not a copy: nothing in it can have changed
            seen.append(({c: (d["status"], d["step"], d["channel"], d["due_at"], d["send_at"], [b.reason for b in d["blocks"]])
                          for c, d in plan["leads"].items()}, planner.summarize(ordered)))
        self.assertEqual(seen[0], seen[1])
        self.assertEqual(seen[0], seen[2])
        self.assertEqual({r["band"] for r in [priority.rank(facts(0.5), c) for c in (CFG, priority.parse(None))]}, {"high", "low"})

    def test_a_high_lead_without_consent_still_gets_no_draft(self):
        plan, ranks, _ = self.plan(ledger.Ledger(), CFG)
        self.assertEqual(ranks[2]["priority"]["band"], "high")
        self.assertEqual((plan["leads"][2]["status"], [b.reason for b in plan["leads"][2]["blocks"]]), ("blocked", ["no_text_permission"]))

    def test_apply_queues_the_same_drafts_in_priority_order(self):
        rows = []
        for use in (False, True):
            led = ledger.Ledger()
            plan, ranks, content = self.plan(led, CFG)
            planner.apply(led, priority.order(plan, ranks) if use else plan, content)
            rows.append([(m["customer_id"], m["step"], m["channel"], m["send_at"], m["due_at"], m["status"], m["text"]) for m in led.messages()])
        self.assertEqual(sorted(rows[0]), sorted(rows[1]))                  # the same drafts
        self.assertTrue(rows[1])
        bands = [ranks[m[0]]["priority"]["order"][0] for m in rows[1]]
        self.assertEqual(bands, sorted(bands))                              # high first
        self.assertNotEqual(rows[0], rows[1])

    def test_the_drafts_to_write_are_the_same_ids_in_priority_order(self):
        led = ledger.Ledger()
        plan, ranks, content = self.plan(led, CFG)
        planner.apply(led, plan, content)
        ids = [m["id"] for m in led.messages()]
        ordered = priority.order_messages(tp.monitor(*self.LEADS), led, content, tp.TZ, snapshot(), ids)
        self.assertEqual(sorted(ordered), sorted(ids))
        owner = {m["id"]: m["customer_id"] for m in led.messages()}
        bands = [ranks[owner[i]]["priority"]["order"][0] for i in ordered]
        self.assertEqual(bands, sorted(bands))


class Page(unittest.TestCase):
    """state.json: the band and the reason on each lead, the working order, the counts and the rules."""

    def setUp(self):
        more = {"in_task": True, "record_type": "LEAD", "same_phone_as_client": False, "opt_out": None,
                "first_staff_text_at": None, "last_inbound_at": None}
        made = lambda text: {**more, "created_at": ts.ts(text)}
        self.leads = [
            ts.lead(1, "not_contacted", "2026-12-10 15:00", **made("2026-12-10 15:00")),
            ts.lead(2, "not_contacted", "2026-12-22 08:00", **made("2026-12-22 08:00")),
            ts.lead(3, "not_contacted", "2026-12-18 12:00", **made("2026-12-18 12:00")),
            ts.lead(4, "opted_out", "2026-12-20 12:00", worked=False, consent="none", **{**made("2026-12-20 12:00"), "opt_out": "stop_word"}),
            ts.lead(5, "not_contacted", "2026-12-21 12:00", **made("2026-12-21 12:00")),
        ]
        self.mon = ts.monitor(self.leads)
        self.led = ledger.Ledger()
        self.led.set_lead_status(5, "angry", "real", evidence_message_id=1, last_message_id=1, since=100)
        planner.apply(self.led, planner.evaluate(self.mon, self.led, CONTENT, ts.TZ), CONTENT)
        plan = planner.evaluate(self.mon, self.led, CONTENT, ts.TZ)
        con = ts.snapshot()
        ranks = priority.evaluate(self.mon, self.led, CONTENT, plan, con)
        self.s = state.build_state(ts.SHOP, self.mon, con, plan=plan, content=CONTENT, ranks=ranks)
        self.by_id = {l["customer_id"]: l for l in self.s["leads"]}

    def test_each_open_lead_has_its_band_reason_and_place(self):
        p = {c: l["priority"] for c, l in self.by_id.items()}
        self.assertEqual([(p[c]["band"], p[c]["position"], p[c]["origin"]) for c in (2, 3, 1)],
                         [("high", 1, "real"), ("medium", 2, "real"), ("low", 3, "real")])
        self.assertEqual(p[2]["reason"], "New: came in 3 hours ago")
        self.assertEqual((p[2]["backed_by"], p[2]["shown"]), ("history", None))

    def test_an_excluded_lead_has_no_band_and_a_closed_lead_has_nothing(self):
        p = self.by_id[5]["priority"]
        self.assertEqual((p["ranked"], p["excluded"], p["needs_you"]), (False, "status_angry", True))
        self.assertNotIn("band", p)
        self.assertIsNone(self.by_id[4]["priority"])

    def test_the_queue_follows_the_working_order(self):
        self.assertEqual([q["lead_id"] for q in self.s["queue"]], ["c2", "c3", "c1"])

    def test_the_counts_and_the_rules_with_what_backs_them(self):
        pr = self.s["priority"]
        self.assertEqual((pr["origin"], pr["ranked"], pr["excluded"], pr["by_band"]), ("real", 3, 1, {"high": 1, "medium": 1, "low": 1}))
        self.assertEqual(pr["excluded_by_reason"], {"status_angry": 1})
        self.assertEqual([(r["id"], r["backed_by"]) for r in pr["rules"]][:2], [("new_lead", "history"), ("wrote_recently", "judgment")])

    def test_without_ranks_the_state_still_builds(self):
        s = state.build_state(ts.SHOP, self.mon, ts.snapshot())
        self.assertTrue(all(l["priority"] is None for l in s["leads"]))
        self.assertEqual(s["priority"]["ranked"], 0)


if __name__ == "__main__":
    unittest.main()
