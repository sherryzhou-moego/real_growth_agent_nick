"""The ledger, the shop content loader and the planner (plan 1.3, 1.6, 1.7), on made-up leads.
No snapshot, no Redshift, no model; the ledger is in memory."""
import sqlite3
import tempfile
import unittest
import unittest.mock
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from core import content, ledger, leads, planner
from core.shop import ROOT, Shop

TZ = ZoneInfo("America/Chicago")
SHOP = Shop(slug="test-shop", name="Test Shop", company_id=1, business_id=2, timezone="America/Chicago", address="Town, ST 00000")
REAL = ROOT / "shops" / "liberty-dog-spa"


def at(text):
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=TZ).timestamp())


def files():
    return (yaml.safe_load((REAL / "playbooks" / "new-lead.yaml").read_text()), yaml.safe_load((REAL / "rules.yaml").read_text()),
            yaml.safe_load((REAL / "playbooks" / "new-lead-templates.yaml").read_text()))


CONTENT = content.parse(*files())
AS_OF = "2026-12-22 17:42:56"      # Tuesday 11:42 in Chicago


def lead(cid, state="not_contacted", created="2026-12-21 10:00", **more):
    base = {"customer_id": cid, "state": state, "booked": state == "booked", "record_type": "LEAD", "in_task": True,
            "worked": True, "same_phone_as_client": False, "opt_out": None, "consent_tier": "explicit",
            "email_allowed": True, "created_at": at(created), "first_staff_text_at": None, "last_inbound_at": None}
    base.update(more)
    return base


def monitor(*the_leads, as_of=AS_OF):
    return {"as_of_utc": as_of, "leads": list(the_leads)}


def decide(*the_leads, led=None, as_of=AS_OF):
    return planner.evaluate(monitor(*the_leads, as_of=as_of), led or ledger.Ledger(), CONTENT, TZ)["leads"]


class ShopContent(unittest.TestCase):
    def test_the_shop_files_load_with_the_plan_defaults(self):
        self.assertEqual(CONTENT.step_ids, ("first_call", "text_after_call", "day_7_text", "day_30_email", "quiet_nudge"))
        self.assertEqual([s.channel for s in CONTENT.steps], ["call", "text", "text", "email", "text"])
        self.assertEqual((CONTENT.hours[0].hour, CONTENT.hours[1].hour), (9, 19))
        self.assertEqual(CONTENT.step("day_7_text").wait_minutes, 7 * 1440)
        self.assertEqual(set(CONTENT.templates), set(CONTENT.step_ids))

    def test_rules_cannot_drop_a_fixed_skip_rule_or_widen_the_hours(self):
        playbook, rules, templates = files()
        with self.assertRaises(ValueError):
            content.parse(playbook, {**rules, "skip": ["booked"]}, templates)
        with self.assertRaises(ValueError):
            content.parse(playbook, {**rules, "send_hours": {"start": "00:00", "end": "23:59"}}, templates)

    def test_a_broken_playbook_is_refused(self):
        playbook, rules, templates = files()
        bad_channel = {"steps": [{**playbook["steps"][0], "channel": "sms_blast"}]}
        missing_template = {"templates": {"first_call": "hi"}}
        for args in ((bad_channel, rules, templates), ({"steps": []}, rules, templates), (playbook, rules, missing_template)):
            with self.assertRaises(ValueError):
                content.parse(*args)

    def test_render_fills_placeholders_locally(self):
        text = content.render(CONTENT.templates["day_30_email"], SHOP, "Ada", "")
        self.assertIn("Hi Ada,", text)
        self.assertIn("your dog", text)
        self.assertIn("[Booking link]", text)
        self.assertIn("Town, ST 00000", text)
        self.assertIn("Reply STOP to opt out.", text)
        self.assertNotIn("{", text)
        self.assertIn("https://x.test/book", content.render("{booking_link}", replace(SHOP, booking_link="https://x.test/book")))


class Ledger(unittest.TestCase):
    def test_every_row_needs_a_known_origin_and_status(self):
        led = ledger.Ledger()
        with self.assertRaises(sqlite3.IntegrityError):
            led.add_message(1, "first_call", "call", "hi", send_at=1, origin="imported")
        with self.assertRaises(sqlite3.IntegrityError):
            led.add_message(1, "first_call", "call", "hi", send_at=1, status="sent")
        with self.assertRaises(sqlite3.IntegrityError):
            led.add_event(1, "opt_out", "unknown", at=1)
        with self.assertRaises(sqlite3.IntegrityError):
            led.add_event(1, "moved_away", "simulated", at=1)
        mid = led.add_message(1, "first_call", "call", "hi", send_at=1)
        self.assertEqual((led.message(mid)["origin"], led.message(mid)["status"]), ("simulated", "draft"))

    def test_events_give_all_seven_states(self):
        led = ledger.Ledger()
        led.add_event(1, "declined", "simulated", at=5)
        led.add_event(2, "opt_out", "typed", at=5)
        led.add_event(3, "hand_off", "simulated", at=5)
        led.add_event(4, "booking", "simulated", at=5)
        mid = led.add_message(5, "first_call", "call", "hi", send_at=9)
        led.set_status(mid, "delivered", outcome="no_answer")
        ev = led.events()
        states = {cid: leads.overlay_state("not_contacted", ev.get(cid, [])) for cid in range(1, 7)}
        self.assertEqual(states, {1: "declined", 2: "opted_out", 3: "handed_off", 4: "booked",
                                  5: "contacted_no_reply", 6: "not_contacted"})
        self.assertEqual(leads.overlay_state("replied_not_booked", []), "replied_not_booked")
        self.assertEqual(set(states.values()) | {"replied_not_booked"}, set(leads.STATES))
        # the real state is computed from real rows only: none of these is real
        self.assertEqual(led.events(origins=("real",)), {})
        self.assertEqual(led.suppression(), {2: {"typed"}})

    def test_declined_is_not_suppressed(self):
        led = ledger.Ledger()
        led.add_event(1, "declined", "simulated", at=5)
        self.assertEqual(led.suppression(), {})

    def test_reset_clears_simulated_and_typed_rows_only(self):
        led = ledger.Ledger()
        led.add_event(1, "opt_out", "real", at=1)
        led.add_event(2, "opt_out", "simulated", at=1)
        led.add_event(3, "opt_out", "typed", at=1)
        led.add_message(2, "first_call", "call", "hi", send_at=1)                 # queued by `plan`: it stays
        led.add_message(2, "day_7_text", "text", "hi", send_at=1, sim=True)       # queued by a simulation run: it goes
        led.reset_simulated()
        self.assertEqual(led.suppression(), {1: {"real"}})
        self.assertEqual([(m["step"], m["status"]) for m in led.messages()], [("first_call", "draft")])

    def test_a_new_snapshot_archives_the_old_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            shop = replace(SHOP, slug="x")
            path = Path(tmp) / "state.sqlite"
            with unittest.mock.patch.object(ledger, "ledger_path", lambda s: path):
                led = ledger.open_ledger(shop, "2026-12-22 17:42:56")
                led.add_message(1, "first_call", "call", "hi", send_at=1)
                led.close()
                same = ledger.open_ledger(shop, "2026-12-22 17:42:56")
                self.assertEqual(len(same.messages()), 1)
                same.close()
                fresh = ledger.open_ledger(shop, "2026-12-29 09:00:00")
                self.assertEqual(fresh.messages(), [])
                fresh.close()
                self.assertTrue((Path(tmp) / "state-20261222174256.sqlite").exists())
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)


class NextStep(unittest.TestCase):
    def test_a_new_lead_is_due_the_first_call(self):
        d = decide(lead(1))[1]
        self.assertEqual((d["status"], d["step"], d["channel"]), ("due", "first_call", "call"))
        self.assertEqual(d["send_at"], at("2026-12-22 11:42") + 56)      # the as-of time, inside the hours

    def test_a_lead_the_shop_texted_before_starts_at_the_first_step_whatever_its_age(self):
        for created, texted in (("2026-12-10 10:00", "2026-12-10 11:00"), ("2026-10-01 10:00", "2026-10-02 10:00")):
            d = decide(lead(1, "contacted_no_reply", created=created, first_staff_text_at=at(texted), last_shop_contact_at=at(texted)))[1]
            self.assertEqual((d["status"], d["step"], d["waits_for_shop_contact"]), ("due", "first_call", False))

    def test_later_steps_count_from_the_agents_own_step_not_from_the_shops_old_text(self):
        led = ledger.Ledger()
        the_lead = lead(1, "contacted_no_reply", created="2026-10-01 10:00", first_staff_text_at=at("2026-10-02 10:00"),
                        last_shop_contact_at=at("2026-10-02 10:00"))
        for step, channel in (("first_call", "call"), ("text_after_call", "text")):
            mid = led.add_message(1, step, channel, "hi", send_at=at("2026-12-22 11:45"))
            led.set_status(mid, "delivered", outcome="no_answer" if step == "first_call" else None)
        d = decide(the_lead, led=led)[1]
        self.assertEqual((d["status"], d["step"], d["due_at"]), ("scheduled", "day_7_text", at("2026-12-29 11:45")))

    def test_steps_only_move_forward(self):
        led = ledger.Ledger()
        mid = led.add_message(1, "day_7_text", "text", "hi", send_at=at("2026-12-22 11:45"))      # approved under the earlier rule
        led.set_status(mid, "delivered")
        d = decide(lead(1, "contacted_no_reply", created="2026-12-01 10:00"), led=led)[1]
        self.assertEqual((d["status"], d["step"], d["due_at"]), ("scheduled", "day_30_email", at("2027-01-21 11:45")))

    def test_a_lead_the_shop_contacted_in_the_last_three_days_waits(self):
        recent = lead(1, "contacted_no_reply", created="2026-12-01 10:00", last_shop_contact_at=at("2026-12-21 10:00"))
        d = decide(recent)[1]
        self.assertEqual((d["status"], d["step"], d["due_at"], d["waits_for_shop_contact"]),
                         ("scheduled", "first_call", at("2026-12-24 10:00"), True))
        self.assertEqual(planner.summarize({"leads": {1: d}})["waiting_for_shop_contact"], 1)
        led = ledger.Ledger()
        led.set_clock(1, at("2026-12-24 10:01"))                       # three days have passed on this lead's clock
        d = decide(recent, led=led)[1]
        self.assertEqual((d["status"], d["step"], d["waits_for_shop_contact"]), ("due", "first_call", False))
        nudge = decide(lead(2, "replied_not_booked", last_inbound_at=at("2026-12-10 09:00"), last_shop_contact_at=at("2026-12-21 10:00")))[2]
        self.assertEqual((nudge["status"], nudge["step"], nudge["due_at"]), ("scheduled", "quiet_nudge", at("2026-12-24 10:00")))

    def test_the_wait_is_the_shops_rule_and_zero_switches_it_off(self):
        playbook, rules, templates = files()
        rules["lead_follow_up"] = {"window_days": 30, "wait_after_shop_contact_days": 0}
        off = content.parse(playbook, rules, templates)
        self.assertEqual(off.follow_up, {"window_days": 30, "wait_after_shop_contact_days": 0})
        recent = lead(1, "contacted_no_reply", last_shop_contact_at=at("2026-12-22 10:00"))
        self.assertEqual(planner.evaluate(monitor(recent), ledger.Ledger(), off, TZ)["leads"][1]["status"], "due")
        self.assertEqual(CONTENT.follow_up, {"window_days": 90, "wait_after_shop_contact_days": 3})
        for bad in ({"window_days": 0}, {"window_days": 400}, {"wait_after_shop_contact_days": -1}, {"wait_after_shop_contact_days": "3"}):
            rules["lead_follow_up"] = bad
            with self.assertRaises(ValueError):
                content.parse(playbook, rules, templates)

    def test_a_waiting_message_is_withdrawn_when_the_shop_contacted_the_lead_since_and_queued_again_later(self):
        led = ledger.Ledger()
        planner.apply(led, planner.evaluate(monitor(lead(1)), led, CONTENT, TZ), CONTENT)
        mid = led.messages()[0]["id"]
        led.set_status(mid, "approved")
        since = lead(1, last_shop_contact_at=at("2026-12-22 09:00"))
        plan = planner.evaluate(monitor(since), led, CONTENT, TZ)
        self.assertEqual([b.reason for b in plan["leads"][1]["blocks"]], ["shop_contact_wait"])
        self.assertEqual(planner.apply(led, plan, CONTENT)["withdrawn"], 1)
        self.assertEqual(led.message(mid)["reason"], "guardrail:shop_contact_wait")
        d = planner.evaluate(monitor(since), led, CONTENT, TZ)["leads"][1]
        self.assertEqual((d["status"], d["step"], d["waits_for_shop_contact"]), ("scheduled", "first_call", True))

    def test_replied_then_quiet_gets_one_nudge_after_two_days(self):
        quiet = decide(lead(1, "replied_not_booked", last_inbound_at=at("2026-12-19 09:00")))[1]
        self.assertEqual((quiet["status"], quiet["step"], quiet["channel"]), ("due", "quiet_nudge", "text"))
        fresh = decide(lead(1, "replied_not_booked", last_inbound_at=at("2026-12-22 09:00")))[1]
        self.assertEqual((fresh["status"], fresh["step"]), ("scheduled", "quiet_nudge"))

    def test_a_message_due_after_hours_is_planned_for_the_next_morning(self):
        d = decide(lead(1, created="2026-12-22 21:00"), as_of="2026-12-23 03:30:00")[1]       # 21:30 in Chicago
        self.assertEqual((d["status"], d["send_at"]), ("due", at("2026-12-23 09:00")))

    def test_the_text_follows_an_unanswered_call_then_day_7_then_day_30(self):
        led = ledger.Ledger()
        the_lead = lead(1, created="2026-11-01 10:00")
        call = led.add_message(1, "first_call", "call", "hi", send_at=at("2026-11-01 10:05"))
        led.set_status(call, "delivered", outcome="no_answer")
        d = decide(the_lead, led=led)[1]
        self.assertEqual((d["state"], d["state_origin"], d["step"], d["status"]), ("contacted_no_reply", "simulated", "text_after_call", "due"))
        text = led.add_message(1, "text_after_call", "text", "hi", send_at=at("2026-11-01 10:06"))
        led.set_status(text, "delivered")
        self.assertEqual(decide(the_lead, led=led)[1]["step"], "day_7_text")
        day7 = led.add_message(1, "day_7_text", "text", "hi", send_at=at("2026-11-08 10:05"))
        led.set_status(day7, "delivered")
        d = decide(the_lead, led=led)[1]
        self.assertEqual((d["step"], d["channel"], d["status"]), ("day_30_email", "email", "due"))
        day30 = led.add_message(1, "day_30_email", "email", "hi", send_at=at("2026-12-01 10:05"))
        led.set_status(day30, "delivered")
        self.assertEqual(decide(the_lead, led=led)[1]["status"], "finished")

    def test_each_lead_has_its_own_clock(self):
        led = ledger.Ledger()
        the_lead = lead(1, "replied_not_booked", last_inbound_at=at("2026-12-22 09:00"))
        self.assertEqual(decide(the_lead, led=led)[1]["status"], "scheduled")
        led.set_clock(1, at("2026-12-27 12:00"))
        self.assertEqual(decide(the_lead, lead(2, "replied_not_booked", last_inbound_at=at("2026-12-22 09:00")), led=led)[1]["status"], "due")
        self.assertEqual(decide(the_lead, lead(2, "replied_not_booked", last_inbound_at=at("2026-12-22 09:00")), led=led)[2]["status"], "scheduled")


class Blocked(unittest.TestCase):
    def test_no_consent_means_no_draft(self):
        led = ledger.Ledger()
        plan = planner.evaluate(monitor(lead(1, consent_tier="none"), lead(2)), led, CONTENT, TZ)
        done = planner.apply(led, plan, CONTENT)
        self.assertEqual(done["queued"], {"first_call": 1})
        self.assertEqual([m["customer_id"] for m in led.messages()], [2])
        hits = led.hits(done["run_id"])
        self.assertEqual([(h["customer_id"], h["guardrail"], h["reason"]) for h in hits], [(1, "consent", "no_text_permission")])

    def test_each_blocked_lead_gets_no_message(self):
        blocked = [lead(1, consent_tier="none"), lead(2, opt_out="stop_word", state="opted_out"),
                   lead(3, same_phone_as_client=True), lead(4, record_type="CUSTOMER"), lead(5, state="booked")]
        led = ledger.Ledger()
        led.add_event(6, "opt_out", "simulated", at=1)
        led.add_event(7, "declined", "simulated", at=1)
        led.add_event(8, "hand_off", "typed", at=1)
        plan = planner.evaluate(monitor(*blocked, lead(6), lead(7), lead(8)), led, CONTENT, TZ)
        planner.apply(led, plan, CONTENT)
        self.assertEqual(led.messages(), [])
        status = {cid: d["status"] for cid, d in plan["leads"].items()}
        self.assertEqual(status, {1: "blocked", 2: "blocked", 3: "blocked", 4: "blocked", 5: "blocked", 6: "blocked",
                                  7: "ended", 8: "ended"})
        s = planner.summarize(plan)
        self.assertEqual(s["blocked_by_guardrail"], {"consent": 1, "opt_out": 2, "skip": 3})
        self.assertEqual(plan["leads"][7]["state"], "declined")
        self.assertEqual(plan["leads"][8]["state_origin"], "typed")

    def test_running_twice_queues_once(self):
        led = ledger.Ledger()
        m = monitor(lead(1), lead(2, "replied_not_booked", last_inbound_at=at("2026-12-01 09:00")))
        first = planner.apply(led, planner.evaluate(m, led, CONTENT, TZ), CONTENT)
        again = planner.evaluate(m, led, CONTENT, TZ)
        second = planner.apply(led, again, CONTENT)
        self.assertEqual((sum(first["queued"].values()), second["queued"]), (2, {}))
        self.assertEqual({d["status"] for d in again["leads"].values()}, {"queued"})
        self.assertEqual({(m["status"], m["origin"], m["written_by"]) for m in led.messages()}, {("draft", "simulated", "template")})
        self.assertTrue(all("{owner_first_name}" in m["text"] for m in led.messages()))      # no name is stored

    def test_a_waiting_draft_is_checked_again_and_withdrawn_after_an_opt_out(self):
        led = ledger.Ledger()
        m = monitor(lead(1))
        planner.apply(led, planner.evaluate(m, led, CONTENT, TZ), CONTENT)
        led.add_event(1, "opt_out", "typed", at=at("2026-12-22 12:00"))
        plan = planner.evaluate(m, led, CONTENT, TZ)
        self.assertEqual(plan["leads"][1]["status"], "blocked")
        self.assertIn("opt_out", {b.guardrail for b in plan["leads"][1]["blocks"]})
        done = planner.apply(led, plan, CONTENT)
        self.assertEqual(done["withdrawn"], 1)
        self.assertEqual([m["status"] for m in led.messages()], ["rejected"])
        self.assertTrue(led.messages()[0]["reason"].startswith("guardrail:"))
        after = planner.evaluate(m, led, CONTENT, TZ)
        self.assertEqual(planner.apply(led, after, CONTENT)["queued"], {})          # and nothing new is written for that lead

    def test_a_draft_the_user_rejected_is_not_queued_again(self):
        led = ledger.Ledger()
        m = monitor(lead(1))
        planner.apply(led, planner.evaluate(m, led, CONTENT, TZ), CONTENT)
        led.set_status(led.messages()[0]["id"], "rejected", reason="too pushy")
        plan = planner.evaluate(m, led, CONTENT, TZ)
        self.assertEqual(plan["leads"][1]["status"], "rejected")
        self.assertEqual(planner.apply(led, plan, CONTENT)["queued"], {})

    def test_a_draft_for_a_lead_that_left_the_list_is_withdrawn(self):
        led = ledger.Ledger()
        planner.apply(led, planner.evaluate(monitor(lead(1)), led, CONTENT, TZ), CONTENT)
        plan = planner.evaluate(monitor(), led, CONTENT, TZ)            # the record is gone (deleted)
        self.assertEqual([(b.guardrail, b.reason) for b in plan["leads"][1]["blocks"]], [("skip", "deleted")])
        planner.apply(led, plan, CONTENT)
        self.assertEqual(led.messages()[0]["status"], "rejected")


if __name__ == "__main__":
    unittest.main()
