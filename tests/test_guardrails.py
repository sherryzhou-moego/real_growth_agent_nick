"""Guardrails (plan 1.7). Each one is tested in both directions: allowed stays allowed, and a
message that must be blocked is blocked. No database, no files, no model."""
import unittest
from datetime import datetime, time
from zoneinfo import ZoneInfo

from core import guardrails as g

TZ = ZoneInfo("America/Chicago")
HOURS = (time(9, 0), time(19, 0))
STEPS = ("first_call", "text_after_call", "day_7_text", "day_30_email", "quiet_nudge")


def at(text):
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=TZ).timestamp())


def lead(**more):
    base = {"customer_id": 1, "state": "not_contacted", "booked": False, "record_type": "LEAD",
            "same_phone_as_client": False, "opt_out": None, "consent_tier": "explicit", "email_allowed": True}
    base.update(more)
    return base


def msg(step="first_call", channel="call", when="2026-12-22 11:00"):
    return {"step": step, "channel": channel, "send_at": at(when)}


def check(the_lead, message=None, history=(), suppressed=(), state=None):
    return g.check_message(the_lead, message or msg(), list(history), STEPS, HOURS, TZ, suppressed, state)


def names(blocks):
    return sorted({(b.guardrail, b.reason) for b in blocks})


class Allowed(unittest.TestCase):
    def test_a_clean_message_passes_every_guardrail(self):
        self.assertEqual(check(lead()), [])
        self.assertEqual(check(lead(), msg("day_7_text", "text")), [])
        self.assertEqual(check(lead(), msg("day_30_email", "email")), [])
        self.assertEqual(check(lead(consent_tier="flag_only")), [])


class Consent(unittest.TestCase):
    def test_no_text_permission_blocks_texts(self):
        self.assertEqual(names(check(lead(consent_tier="none"), msg("day_7_text", "text"))), [("consent", "no_text_permission")])

    def test_the_first_call_follows_the_same_consent_as_a_text(self):
        self.assertEqual(names(check(lead(consent_tier="none"), msg("first_call", "call"))), [("consent", "no_text_permission")])

    def test_email_needs_email_permission_and_an_address(self):
        blocked = check(lead(email_allowed=False), msg("day_30_email", "email"))
        self.assertEqual(names(blocked), [("consent", "no_email_permission_or_address")])
        # text permission does not carry over to email, nor the other way round
        self.assertEqual(check(lead(consent_tier="none", email_allowed=True), msg("day_30_email", "email")), [])

    def test_an_unknown_channel_is_blocked(self):
        self.assertEqual(names(check(lead(), msg("first_call", "fax"))), [("consent", "unknown_channel")])

    def test_a_missing_tier_counts_as_no_permission(self):
        the_lead = lead()
        del the_lead["consent_tier"]
        self.assertIn(("consent", "no_text_permission"), names(check(the_lead)))


class OptOut(unittest.TestCase):
    def test_stop_words(self):
        for text in ("STOP", "stop.", " Stop ", "Unsubscribe", "STOPALL", "quit", "Please stop texting me", "I want to opt out"):
            self.assertTrue(g.is_stop_message(text), text)
        for text in ("Can we stop by Friday?", "I had to cancel last time, is Tuesday open?", "weekend works", "", None,
                     "Don't stop, keep me posted"):
            self.assertFalse(g.is_stop_message(text), text)

    def test_a_real_stop_or_blocked_flag_blocks_everything(self):
        for source in ("stop_word", "blocked_flag"):
            for message in (msg(), msg("day_7_text", "text"), msg("day_30_email", "email")):
                blocks = check(lead(opt_out=source, state="opted_out"), message)
                self.assertIn(("opt_out", f"real_{source}"), names(blocks))

    def test_an_opt_out_in_the_ledger_blocks(self):
        for origin in ("simulated", "typed", "real"):
            self.assertIn(("opt_out", f"{origin}_opt_out"), names(check(lead(), suppressed={origin})))
        self.assertEqual(check(lead(), suppressed=()), [])

    def test_no_reply_after_an_opt_out(self):
        blocks, action = g.check_reply(lead(), turns=1, suppressed={"simulated"})
        self.assertEqual(names(blocks), [("opt_out", "simulated_opt_out")])
        self.assertIsNone(action)
        self.assertEqual(g.check_reply(lead(), turns=1), ([], None))


class Skip(unittest.TestCase):
    def test_each_skip_rule_blocks(self):
        cases = {"booked": lead(booked=True), "already_customer": lead(record_type="CUSTOMER"),
                 "deleted": lead(deleted=True), "same_phone_as_client": lead(same_phone_as_client=True)}
        self.assertEqual(sorted(cases), sorted(g.SKIP_REASONS))
        for reason, the_lead in cases.items():
            self.assertEqual(g.skip_reasons(the_lead), [reason])
            self.assertIn(("skip", reason), names(check(the_lead)))
        self.assertEqual(g.skip_reasons(lead()), [])

    def test_a_cancelled_appointment_still_counts_as_booked(self):
        # the lead list marks any appointment, cancelled included, as state "booked"
        self.assertIn(("skip", "booked"), names(check(lead(state="booked"))))

    def test_a_record_missing_from_the_lead_list_is_blocked(self):
        self.assertEqual(names(check(None)), [("skip", "deleted")])


class Steps(unittest.TestCase):
    def test_the_same_step_is_never_used_twice(self):
        for status in ("draft", "approved", "delivered"):
            blocks = check(lead(), history=[{"step": "first_call", "status": status}])
            self.assertIn(("step", "step_already_used"), names(blocks))

    def test_a_rejected_message_does_not_use_up_its_step(self):
        self.assertEqual(check(lead(), history=[{"step": "first_call", "status": "rejected"}]), [])

    def test_a_step_outside_the_playbook_is_blocked(self):
        self.assertIn(("step", "not_a_playbook_step"), names(check(lead(), msg("day_90_text", "text"))))

    def test_never_more_timed_messages_than_the_playbook_has_steps(self):
        full = [{"step": s, "status": "delivered"} for s in STEPS]
        self.assertIn(("step", "more_messages_than_steps"), names(check(lead(), msg("day_7_text", "text"), history=full)))
        self.assertEqual(check(lead(), msg("day_7_text", "text"), history=full[:1]), [])

    def test_nothing_after_the_playbook_ended(self):
        for state in ("booked", "opted_out", "handed_off", "declined"):
            self.assertIn(("step", f"playbook_ended_{state}"), names(check(lead(), state=state)))
        for state in ("not_contacted", "contacted_no_reply", "replied_not_booked"):
            self.assertEqual(check(lead(), state=state), [])

    def test_declined_ends_the_playbook_but_is_not_an_opt_out(self):
        blocks = check(lead(), state="declined")
        self.assertEqual({b.guardrail for b in blocks}, {"step"})


class Hours(unittest.TestCase):
    def test_outside_hours_is_blocked_and_inside_is_not(self):
        for when in ("2026-12-22 08:59", "2026-12-22 19:00", "2026-12-22 23:30", "2026-12-23 03:00"):
            self.assertEqual(names(check(lead(), msg(when=when))), [("hours", "outside_send_hours")], when)
        for when in ("2026-12-22 09:00", "2026-12-22 18:59"):
            self.assertEqual(check(lead(), msg(when=when)), [], when)

    def test_the_call_follows_the_same_hours_as_a_text(self):
        for channel, step in (("call", "first_call"), ("text", "day_7_text"), ("email", "day_30_email")):
            self.assertIn(("hours", "outside_send_hours"), names(check(lead(), msg(step, channel, "2026-12-22 21:15"))))

    def test_hours_are_shop_time(self):
        utc = int(datetime(2026, 12, 22, 14, 30, tzinfo=ZoneInfo("UTC")).timestamp())      # 08:30 in Chicago
        self.assertIn(("hours", "outside_send_hours"),
                      names(check(lead(), {"step": "first_call", "channel": "call", "send_at": utc})))

    def test_next_allowed_moves_a_late_message_to_the_next_morning(self):
        local = lambda text: datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
        self.assertEqual(g.next_allowed(local("2026-12-22 19:30"), HOURS), local("2026-12-23 09:00"))
        self.assertEqual(g.next_allowed(local("2026-12-22 06:10"), HOURS), local("2026-12-22 09:00"))
        self.assertEqual(g.next_allowed(local("2026-12-22 12:10"), HOURS), local("2026-12-22 12:10"))

    def test_rules_cannot_widen_the_hours_past_the_fixed_limit(self):
        self.assertEqual(g.parse_hours({"start": "09:00", "end": "19:00"}), HOURS)
        for bad in ({"start": "06:00", "end": "19:00"}, {"start": "09:00", "end": "23:00"}, {"start": "18:00", "end": "10:00"}):
            with self.assertRaises(ValueError):
                g.parse_hours(bad)


class Conversation(unittest.TestCase):
    def test_a_reply_is_allowed_at_any_hour_and_hands_off_at_eight_turns(self):
        self.assertEqual(g.check_reply(lead(), turns=7), ([], None))
        self.assertEqual(g.check_reply(lead(), turns=8), ([], "hand_off"))
        blocks, action = g.check_reply(lead(opt_out="stop_word"), turns=8)
        self.assertTrue(blocks)
        self.assertIsNone(action)


class SeveralAtOnce(unittest.TestCase):
    def test_every_broken_rule_is_reported(self):
        blocks = check(lead(consent_tier="none", same_phone_as_client=True, opt_out="stop_word"),
                       msg(when="2026-12-22 22:00"), history=[{"step": "first_call", "status": "draft"}])
        self.assertEqual({b.guardrail for b in blocks}, {"skip", "opt_out", "consent", "step", "hours"})


if __name__ == "__main__":
    unittest.main()
