"""Lead definitions, on a tiny made-up snapshot (no real data, no Redshift)."""
import sqlite3
import tempfile
import unittest
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from core import leads


@dataclass(frozen=True)
class FakeShop:
    snapshot_path: Path
    slug: str = "test-shop"
    timezone: str = "UTC"


def ts(text):
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp())


SCHEMA = """
    CREATE TABLE _snapshot_meta (table_name TEXT, pulled_at_utc TEXT);
    INSERT INTO _snapshot_meta VALUES ('customers', '2026-12-20 12:00:00');
    CREATE TABLE customers (customer_id INTEGER, customer_type TEXT, client_created_from TEXT,
        utc_create_time TEXT, is_deleted INTEGER, convert_to_customer_id INTEGER, is_block_message INTEGER);
    CREATE TABLE appointments (customer_id INTEGER, appointment_date TEXT, is_block_name TEXT, is_deprecate_name TEXT,
        utc_create_time TEXT);
    CREATE TABLE contacts (customer_id INTEGER, phone TEXT, email TEXT, deleted_time TEXT);
    CREATE TABLE notification_configs (customer_id INTEGER, marketing_campaigns_channels TEXT, is_consented INTEGER, deleted_at INTEGER);
    CREATE TABLE pets (customer_id INTEGER, breed TEXT, weight TEXT, status INTEGER, utc_create_time TEXT);
    CREATE TABLE abandoned_bookings (customer_id INTEGER, abandon_step TEXT, create_time TEXT);
    CREATE TABLE messages (customer_id INTEGER, type INTEGER, method INTEGER, source INTEGER, target_type INTEGER, create_time INTEGER, message_text TEXT);
    CREATE TABLE intake_forms (create_time INTEGER);
    CREATE TABLE booking_requests (customer_id INTEGER);
    CREATE TABLE lead_attribution (customer_id INTEGER, source_group TEXT);
    CREATE TABLE calls (customer_id INTEGER, create_time INTEGER, is_deleted INTEGER);
"""


class LeadStates(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        path = Path(self.dir.name) / "snapshot.sqlite"
        con = sqlite3.connect(path)
        con.executescript(SCHEMA)
        c = lambda *row: con.execute("INSERT INTO customers VALUES (?,?,?,?,?,?,?)", row)
        c(1, "LEAD", "ob", "2026-12-10 10:00:00", 0, None, 0)      # never contacted
        c(2, "LEAD", "if", "2026-12-11 10:00:00", 0, None, 0)      # staff text, no reply
        c(3, "LEAD", "ob", "2026-12-12 10:00:00", 0, None, 0)      # replied
        c(4, "CUSTOMER", "ob", "2026-12-12 11:00:00", 0, None, 0)  # booked
        c(5, "LEAD", "ob", "2026-12-13 10:00:00", 1, None, 0)      # deleted
        c(6, "LEAD", "ob", "2026-09-01 10:00:00", 0, None, 0)      # older than 30 days
        c(7, "LEAD", "call", "2026-12-14 10:00:00", 0, None, 0)    # call lead: listed, not worked
        c(8, "LEAD", "ob", "2026-12-15 10:00:00", 0, None, 0)      # same phone as a client with a visit
        c(9, "CUSTOMER", "ob", "2026-06-01 10:00:00", 0, None, 0)  # before lead records: not a lead
        c(10, "CUSTOMER", None, "2020-01-01 10:00:00", 0, None, 0)  # old client, owns the shared phone
        con.executemany("INSERT INTO appointments VALUES (?,?,?,?,?)", [
            (4, "2026-12-20 00:00:00", "Appointment", "No deprecate", "2026-12-12 11:05:00"),
            (10, "2025-01-01 00:00:00", "Appointment", "No deprecate", "2024-12-20 09:00:00"),
            (1, "2026-12-21 00:00:00", "Block", "No deprecate", "2026-12-10 10:01:00"),   # a calendar block is not a booking
        ])
        con.executemany("INSERT INTO contacts VALUES (?,?,?,NULL)", [
            (8, "+1 (555) 000-0008", None), (10, "5550000008", None), (2, "5550000002", "x@example.com")])
        con.executemany("INSERT INTO notification_configs VALUES (?,?,?,0)", [
            (1, '["COMPLIANCE_CHANNEL_SMS"]', 1), (2, '["COMPLIANCE_CHANNEL_EMAIL", "COMPLIANCE_CHANNEL_SMS"]', 0),
            (3, '["COMPLIANCE_CHANNEL_EMAIL"]', 0)])
        con.executemany("INSERT INTO messages VALUES (?,?,?,?,?,?,?)", [
            (2, 1, 1, 4, 1, ts("2026-12-11 12:00"), "hello"),     # staff-written text, 2 hours after the lead
            (1, 1, 1, 0, 501, ts("2026-12-10 12:00"), "reminder"),   # automatic reminder: not a staff text
            (3, 1, 1, 4, 1, ts("2026-12-12 12:00"), "hello"),
            (3, 2, 1, 0, 1, ts("2026-12-12 13:00"), "Please stop by Friday? Is that ok"),     # the lead wrote back (not a STOP)
        ])
        con.commit()
        con.close()
        self.path = path
        self.data = leads.build(FakeShop(path))
        self.by_id = {x["customer_id"]: x for x in self.data["leads"]}

    def tearDown(self):
        self.dir.cleanup()

    def test_funnel_counts(self):
        f = self.data["funnel"]
        self.assertEqual((f["leads"], f["booked"], f["not_booked"], f["deleted_left_out"]), (7, 1, 6, 1))
        self.assertNotIn(9, self.by_id)
        self.assertEqual(self.by_id[4]["state"], "booked")
        self.assertFalse(self.by_id[4]["worked"])

    def test_states(self):
        self.assertEqual(self.by_id[1]["state"], "not_contacted")
        self.assertEqual(self.by_id[2]["state"], "contacted_no_reply")
        self.assertEqual(self.by_id[2]["hours_to_first_staff_text"], 2.0)
        self.assertEqual(self.by_id[3]["state"], "replied_not_booked")

    def test_skip_reasons(self):
        self.assertEqual(self.by_id[6]["skip"], ["older_than_window"])
        self.assertEqual(self.by_id[7]["skip"], ["source_not_worked"])
        self.assertEqual(self.by_id[8]["skip"], ["same_phone_as_client"])
        self.assertEqual(sorted(i for i, x in self.by_id.items() if x["worked"]), [1, 2, 3])

    def test_the_window_is_the_shops_rule(self):
        """No rules file: the default, 90 days. A shop folder whose rules.yaml says 5 days: only newer leads are worked."""
        self.assertEqual(self.data["definitions"]["work_window_days"], leads.WORK_WINDOW_DAYS)
        self.assertEqual(self.data["definitions"]["wait_after_shop_contact_days"], leads.WAIT_AFTER_SHOP_CONTACT_DAYS)
        folder = Path(self.dir.name) / "shop"
        folder.mkdir()
        (folder / "rules.yaml").write_text("lead_follow_up:\n  window_days: 5\n  wait_after_shop_contact_days: 1\n")

        @dataclass(frozen=True)
        class ShopWithRules(FakeShop):
            folder: Path = None
        data = leads.build(ShopWithRules(self.path, folder=folder))
        self.assertEqual(data["definitions"]["work_window_days"], 5)
        self.assertEqual(sorted(x["customer_id"] for x in data["leads"] if x["worked"]), [])
        self.assertEqual(data["open_leads"]["skip_reasons"]["older_than_window"], 5)
        (folder / "rules.yaml").write_text("lead_follow_up:\n  window_days: 0\n")
        with self.assertRaises(SystemExit):
            leads.build(ShopWithRules(self.path, folder=folder))

    def test_the_shops_last_contact_is_any_outgoing_message_or_call_never_the_customers(self):
        self.assertEqual(self.by_id[1]["last_shop_contact_at"], ts("2026-12-10 12:00"))    # an automatic text counts
        self.assertEqual(self.by_id[2]["last_shop_contact_at"], ts("2026-12-11 12:00"))
        self.assertEqual(self.by_id[3]["last_shop_contact_at"], ts("2026-12-12 12:00"))    # not the customer's later message
        self.assertIsNone(self.by_id[8]["last_shop_contact_at"])
        con = sqlite3.connect(self.path)
        con.execute("INSERT INTO calls VALUES (8, ?, 0)", (ts("2026-12-16 09:00"),))
        con.commit()
        con.close()
        again = {x["customer_id"]: x for x in leads.build(FakeShop(self.path))["leads"]}
        self.assertEqual(again[8]["last_shop_contact_at"], ts("2026-12-16 09:00"))          # a call counts

    def test_events_from_another_origin_change_the_state(self):
        data = leads.build(FakeShop(self.path), extra_events={
            1: [{"at": 1, "kind": "booking", "origin": "conversation_log"}],
            2: [{"at": 1, "kind": "opt_out", "origin": "conversation_log"}],
            3: [{"at": 1, "kind": "hand_off", "origin": "conversation_log"}]})
        by_id = {x["customer_id"]: x for x in data["leads"]}
        self.assertEqual([by_id[i]["state"] for i in (1, 2, 3)], ["booked", "opted_out", "handed_off"])
        self.assertFalse(any(by_id[i]["worked"] for i in (1, 2, 3)))
        self.assertEqual(data["funnel"]["by_state"]["opted_out"], 1)

    def test_consent_tiers(self):
        self.assertEqual(self.by_id[1]["consent_tier"], "explicit")
        self.assertEqual(self.by_id[2]["consent_tier"], "flag_only")
        self.assertEqual(self.by_id[3]["consent_tier"], "none")
        self.assertTrue(self.by_id[2]["email_allowed"])
        self.assertFalse(self.by_id[3]["email_allowed"])  # email allowed but no address

    def test_output_has_no_contact_details(self):
        import json
        text = json.dumps(self.data)
        for secret in ("555", "example.com"):
            self.assertNotIn(secret, text)


class History(unittest.TestCase):
    """Piece T1: the channel table and the history table, on a made-up snapshot. Leads 1 to 9, as of 2026-12-20 12:00."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        path = Path(self.dir.name) / "snapshot.sqlite"
        con = sqlite3.connect(path)
        con.executescript(SCHEMA)
        con.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?,?)", [
            (1, "CUSTOMER", "ob", "2026-12-01 10:00:00", 0, None, 0),   # booked 5 minutes later: in the same visit
            (2, "CUSTOMER", "ob", "2026-12-01 10:00:00", 0, None, 0),   # booked 2 days later, then cancelled: still booked
            (3, "LEAD", "ob", "2026-12-01 10:00:00", 0, 30, 0),         # merged into record 30, which booked 3 hours later
            (4, "LEAD", "ob", "2026-12-01 10:00:00", 0, None, 0),       # never booked; wrote, was texted, called
            (5, "LEAD", "if", "2026-11-01 10:00:00", 0, None, 0),       # older than 30 days, never booked
            (6, "CUSTOMER", "if", "2026-11-01 10:00:00", 0, None, 0),   # older than 30 days, booked 10 days later
            (7, "LEAD", "call", "2026-12-01 10:00:00", 0, None, 0),
            (8, "LEAD", "ob", "2026-12-01 10:00:00", 1, None, 0),       # deleted: not a lead
            (9, "LEAD", "ob", "2026-12-05 10:00:00", 0, None, 0),       # a booking request and no appointment
            (30, "CUSTOMER", None, "2026-12-01 13:00:00", 0, None, 0),  # the record lead 3 was merged into: not a lead
        ])
        con.executemany("INSERT INTO appointments VALUES (?,?,?,?,?)", [
            (1, "2026-12-08 00:00:00", "Appointment", "No deprecate", "2026-12-01 10:05:00"),
            (2, "2026-12-09 00:00:00", "Appointment", "No deprecate", "2026-12-03 10:00:00"),   # cancelled later: the row stays
            (30, "2026-12-10 00:00:00", "Appointment", "No deprecate", "2026-12-01 13:00:00"),
            (6, "2026-11-20 00:00:00", "Appointment", "No deprecate", "2026-11-11 10:00:00"),
            (4, "2026-12-10 00:00:00", "Block", "No deprecate", "2026-12-01 10:01:00"),         # a calendar block
        ])
        con.executemany("INSERT INTO pets VALUES (?,?,?,?,?)", [
            (2, "Poodle", "30", 1, "2026-12-01 10:02:00"),              # on file when the record was created
            (4, "Beagle", "22", 1, "2026-12-01 10:10:00"), (4, "Pug", None, 1, "2026-12-01 10:11:00"),
            (6, "Corgi", "25", 1, "2026-11-11 10:00:00"),               # added at the booking, 10 days later: not counted
        ])
        con.executemany("INSERT INTO messages VALUES (?,?,?,?,?,?,?)", [
            (2, 2, 1, 0, 1, ts("2026-12-02 09:00"), "Do you have a time this week?"),     # wrote before booking
            (2, 2, 1, 0, 1, ts("2026-12-04 09:00"), "See you then"),                       # wrote after booking: not a signal
            (2, 1, 1, 4, 1, ts("2026-12-04 10:00"), "Great"),                              # staff text after booking: not a signal
            (4, 1, 1, 4, 1, ts("2026-12-01 12:00"), "Hello, still looking?"),              # staff text, 2 hours after the lead
            (4, 2, 1, 0, 1, ts("2026-12-01 13:00"), "Yes"), (4, 2, 1, 0, 1, ts("2026-12-01 13:05"), "What do you charge?"),
            (4, 1, 1, 0, 152, ts("2026-12-01 10:30"), "You did not finish your booking"),  # automatic recovery text
        ])
        con.execute("INSERT INTO calls VALUES (4, ?, 0)", (ts("2026-12-02 10:00"),))
        con.execute("INSERT INTO booking_requests VALUES (9)")
        con.execute("INSERT INTO abandoned_bookings VALUES (4, 'select_time', '2026-12-01 10:20:00')")
        con.executemany("INSERT INTO lead_attribution VALUES (?,?)", [(1, "organic_search"), (2, "organic_search"), (5, "")])
        con.commit()
        con.close()
        self.data = leads.build(FakeShop(path))
        self.rows = {r["key"]: r for r in self.data["funnel"]["channels"]}

    def test_the_channel_table_follows_a_merged_record_and_counts_a_cancelled_appointment(self):
        ob, form, call, total = (self.rows[k] for k in ("ob", "if", "call", "all"))
        self.assertEqual((ob["leads"], ob["booked"], ob["not_booked"]), (5, 3, 2))       # leads 1, 2, 3, 4, 9; 8 is deleted
        self.assertEqual((form["leads"], form["booked"]), (2, 1))
        self.assertEqual((call["leads"], call["booked"]), (1, 0))
        self.assertEqual((self.rows["text"]["leads"], self.rows["ob"]["label"]), (0, "online booking"))
        f = self.data["funnel"]
        self.assertEqual((total["leads"], total["booked"], total["not_booked"]), (f["leads"], f["booked"], f["not_booked"]))
        self.assertEqual((total["leads"], total["booked"]), (8, 4))

    def test_a_rate_is_shown_only_for_twenty_leads_or_more(self):
        self.assertTrue(all(r["booked_rate"] is None for r in self.rows.values()))
        many = [{"source": "ob", "booked_at": 5 if i < 15 else None, "created_at": 0, "age_days": 1, "staff_texts": 0,
                 "inbound_messages": 0} for i in range(20)]
        row = leads.channel_table(many, lambda x: x["source"], ["ob"], leads.LEAD_SOURCES)[0]
        self.assertEqual((row["leads"], row["booked"], row["booked_rate"]), (20, 15, 0.75))
        self.assertEqual(row["after_first_hour"], {"leads": 5, "booked": 0, "rate": None})

    def test_booked_after_the_first_hour_leaves_out_who_booked_in_the_same_visit(self):
        ob = self.rows["ob"]
        self.assertEqual(ob["after_first_hour"], {"leads": 4, "booked": 2, "rate": None})          # lead 1 booked in 5 minutes
        self.assertEqual(self.rows["all"]["after_first_hour"]["leads"], 7)
        self.assertEqual(self.rows["if"]["older_than_30_days"], {"leads": 2, "booked": 1, "rate": None})
        self.assertEqual(ob["older_than_30_days"]["leads"], 0)
        self.assertEqual((ob["shop_texted"], ob["customer_wrote"]), (2, 2))

    def test_the_web_source_table_has_a_row_for_the_unknown(self):
        web = {r["key"]: r for r in self.data["funnel"]["web_sources"]}
        self.assertEqual((web["organic_search"]["leads"], web["organic_search"]["label"]), (2, "search"))
        self.assertEqual((web["unknown"]["leads"], web["all"]["leads"]), (6, 8))
        self.assertEqual([r["key"] for r in self.data["funnel"]["web_sources"]][-2:], ["unknown", "all"])

    def test_a_signal_counts_only_before_the_booking(self):
        s = leads.signals(self.data)
        self.assertEqual((s["all"]["leads"], s["base"]["leads"], s["base"]["booked"]), (8, 7, 3))
        rows = {(g["signal"], r["group"].strip()): (r["leads"], r["booked"]) for g in s["signals"] for r in g["rows"]}
        self.assertEqual(rows[("The customer wrote before booking", "yes")], (2, 1))             # lead 2 (once, before) and lead 4
        self.assertEqual(rows[("The customer wrote before booking", "one message")], (1, 1))     # lead 2's second came after
        self.assertEqual(rows[("The customer wrote before booking", "two or more")], (1, 0))
        self.assertEqual(rows[("The staff texted before booking", "yes")], (1, 0))               # lead 2's text came after booking
        self.assertEqual(rows[("The staff texted before booking", "first text within a day")], (1, 0))
        self.assertEqual(rows[("A pet on file when the record was created", "one")], (1, 1))
        self.assertEqual(rows[("A pet on file when the record was created", "two or more")], (1, 0))
        self.assertEqual(rows[("A pet on file when the record was created", "none")], (5, 2))    # lead 6's pet came with the booking
        self.assertEqual(rows[("A weight on file when the record was created", "yes")], (2, 1))
        self.assertEqual(rows[("The automatic recovery text went out", "yes")], (1, 0))
        self.assertEqual(rows[("A call before booking", "yes")], (1, 0))
        self.assertEqual(rows[("Source", "call, text")], (1, 0))
        self.assertTrue(all(r["small"] and r["rate"] is None for g in s["signals"] for r in g["rows"]))
        self.assertEqual({r["group"]: (r["leads"], r["booked"]) for r in s["not_signals"]},
                         {"has a booking request on file": (1, 0), "has an abandoned-booking step on file": (1, 0), "neither": (5, 3)})
        self.assertEqual({r["group"]: r["leads"] for r in s["time_to_booking"]}["within 10 minutes"], 1)
        self.assertEqual(s["booked_within_3_days_of_a_customer_message"], {"booked_after_writing": 1, "within_3_days": 1})

    def test_the_age_rows_use_only_leads_old_enough_to_be_followed_for_thirty_days(self):
        ages = {r["group"]: (r["leads"], r["booked"]) for r in leads.signals(self.data)["signals"][0]["rows"]}
        self.assertEqual(ages["still not booked at 1 hour"], (2, 1))      # leads 5 and 6: the others are under 30 days old
        self.assertEqual(ages["still not booked at 14 days"], (1, 0))     # lead 6 had booked by then

    def test_the_commands_print_counts_and_rates_only(self):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            leads._print_channels(self.data)
            leads._print_signals(leads.signals(self.data))
        said = buf.getvalue()
        for part in ("Channel table", "online booking", "By web source", "History table", "still not booked at 1 day", "have not been tagged"):
            self.assertIn(part, said)
        for gone in ("Do you have a time", "What do you charge", "Hello, still looking"):
            self.assertNotIn(gone, said)


if __name__ == "__main__":
    unittest.main()
