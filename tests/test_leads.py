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


class LeadStates(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        path = Path(self.dir.name) / "snapshot.sqlite"
        con = sqlite3.connect(path)
        con.executescript("""
            CREATE TABLE _snapshot_meta (table_name TEXT, pulled_at_utc TEXT);
            INSERT INTO _snapshot_meta VALUES ('customers', '2026-12-20 12:00:00');
            CREATE TABLE customers (customer_id INTEGER, customer_type TEXT, client_created_from TEXT,
                utc_create_time TEXT, is_deleted INTEGER, convert_to_customer_id INTEGER, is_block_message INTEGER);
            CREATE TABLE appointments (customer_id INTEGER, appointment_date TEXT, is_block_name TEXT, is_deprecate_name TEXT);
            CREATE TABLE contacts (customer_id INTEGER, phone TEXT, email TEXT, deleted_time TEXT);
            CREATE TABLE notification_configs (customer_id INTEGER, marketing_campaigns_channels TEXT, is_consented INTEGER, deleted_at INTEGER);
            CREATE TABLE pets (customer_id INTEGER, breed TEXT, weight TEXT, status INTEGER);
            CREATE TABLE abandoned_bookings (customer_id INTEGER, abandon_step TEXT, create_time TEXT);
            CREATE TABLE messages (customer_id INTEGER, type INTEGER, method INTEGER, source INTEGER, target_type INTEGER, create_time INTEGER, message_text TEXT);
            CREATE TABLE intake_forms (create_time INTEGER);
        """)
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
        con.executemany("INSERT INTO appointments VALUES (?,?,?,?)", [
            (4, "2026-12-20 00:00:00", "Appointment", "No deprecate"),
            (10, "2025-01-01 00:00:00", "Appointment", "No deprecate"),
            (1, "2026-12-21 00:00:00", "Block", "No deprecate"),   # a calendar block is not a booking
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
        self.assertEqual(self.by_id[6]["skip"], ["older_than_30_days"])
        self.assertEqual(self.by_id[7]["skip"], ["source_not_worked"])
        self.assertEqual(self.by_id[8]["skip"], ["same_phone_as_client"])
        self.assertEqual(sorted(i for i, x in self.by_id.items() if x["worked"]), [1, 2, 3])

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


if __name__ == "__main__":
    unittest.main()
