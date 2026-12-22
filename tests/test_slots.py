"""Piece 4: open slots, the backtest, local bookings and the "no double booking" guardrail.

No Redshift, no model. The schedule is a made-up one: either plain data, or a made-up snapshot
file in a temporary folder. The real ledger and the real snapshot are never opened.

The made-up week (shop time America/Chicago; the as-of time is Tuesday 2026-12-22 11:42):
  shop hours   09:00 to 17:00 every day
  staff 10     Groomer. Monday to Friday 08:00 to 17:00; 2026-12-24 is an override: unavailable
  staff 11     Bather, on a two-week rotation: Wednesday 09:00 to 13:00 in week 1 (the as-of week),
               Wednesday 13:00 to 17:00 in week 2
  staff 12     Groomer, deleted
  Wed Dec 23   staff 10 has a real appointment 10:00 to 11:30, a cancelled one 13:00 to 14:30 and
               a calendar block 15:00 to 17:00
"""
import json
import shutil
import sqlite3
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date, datetime
from unittest import mock

from core import bookings, catalog, guardrails, ledger, leads, planner, serve, slots, state
from core.guardrails import Block
from tests.test_approval import REAL, TempShop
from tests.test_planner import AS_OF, CONTENT, TZ, at, lead, monitor

NOW = datetime(2026, 12, 22, 11, 42)
WED, THU, NEXT_WED = date(2026, 12, 23), date(2026, 12, 24), date(2026, 12, 30)
CATALOG = catalog.read(type("S", (), {"folder": REAL})())          # the real shop's catalog: content, not customer data
RULES = {"booking": {"slot_step_minutes": 30, "list_service": "groom_s"}}

SCHEDULE_SQL = """
CREATE TABLE business_hours (id INTEGER, business_id INTEGER, time_data TEXT, create_time TEXT, update_time TEXT);
CREATE TABLE staff (staff_id INTEGER, first_name TEXT, last_name TEXT, status_name TEXT, role_name TEXT);
CREATE TABLE staff_availability (staff_id INTEGER, time_schedule_type INTEGER, time_start_sunday TEXT);
CREATE TABLE staff_availability_time_day (id INTEGER, staff_id INTEGER, override_date TEXT, is_available INTEGER,
                                          schedule_type INTEGER, day_of_week INTEGER);
CREATE TABLE staff_availability_day_hour (id INTEGER, day_type INTEGER, day_id INTEGER, start_time INTEGER, end_time INTEGER);
CREATE TABLE appointments (appointment_id INTEGER, status_name TEXT, is_block_name TEXT, is_deprecate_name TEXT);
CREATE TABLE booked_services (id INTEGER, appointment_id INTEGER, staff_id INTEGER, service_type INTEGER, service_time INTEGER,
                              start_time INTEGER, end_time INTEGER, status INTEGER, start_date TEXT);
"""


def add_schedule(con):
    """The made-up week above, into a snapshot file."""
    con.executescript(SCHEDULE_SQL)
    hours = {d: [{"startTime": 540, "endTime": 1020}] for d in slots.WEEKDAYS}
    con.execute("INSERT INTO business_hours VALUES (1, 2, ?, '2026-01-01', '2026-01-01')", (json.dumps(hours),))
    con.executemany("INSERT INTO staff VALUES (?,?,?,?,?)", [
        (10, "Gina", "Lastname", "Active", "Groomer"), (11, "Bo", "Lastname", "Active", "Bather"),
        (12, "Old", "Lastname", "Delete", "Groomer")])
    con.executemany("INSERT INTO staff_availability VALUES (?,?,?)", [
        (10, 1, "2024-01-07"), (11, 2, "2026-12-20"), (12, 1, "2024-01-07")])
    day_id = 100
    for dow in range(1, 8):                     # staff 10 and 12: Monday to Friday 08:00 to 17:00
        for staff in (10, 12):
            day_id += 1
            con.execute("INSERT INTO staff_availability_time_day VALUES (?,?,?,?,1,?)", (day_id, staff, "", int(dow <= 5), dow))
            con.execute("INSERT INTO staff_availability_day_hour VALUES (?,1,?,480,1020)", (day_id, day_id))
            con.execute("INSERT INTO staff_availability_day_hour VALUES (?,2,?,0,1440)", (day_id + 5000, day_id))   # another table's row: ignored
    con.execute("INSERT INTO staff_availability_time_day VALUES (300, 10, '2026-12-24', 0, 0, 4)")                 # override: off
    for week, (start, end) in ((1, (540, 780)), (2, (780, 1020))):                                               # staff 11: Wednesdays
        con.execute("INSERT INTO staff_availability_time_day VALUES (?, 11, '', 1, ?, 3)", (400 + week, week))
        con.execute("INSERT INTO staff_availability_day_hour VALUES (?,1,?,?,?)", (400 + week, 400 + week, start, end))
    con.executemany("INSERT INTO appointments VALUES (?,?,?,?)", [
        (1, "Unconfirmed", "Appointment", "No deprecate"), (2, "Cancelled", "Appointment", "No deprecate"),
        (3, "Unconfirmed", "Block", "No deprecate"), (4, "Finished", "Appointment", "No deprecate"),
        (5, "Finished", "Appointment", "No deprecate"), (6, "Finished", "Appointment", "No deprecate")])
    con.executemany("INSERT INTO booked_services VALUES (?,?,?,?,?,?,?,1,?)", [
        (1, 1, 10, 1, 90, 600, 690, "2026-12-23"),          # real, holds 10:00 to 11:30
        (2, 1, 10, 2, 0, 600, 600, "2026-12-23"),           # its add-on: zero minutes, holds nothing
        (3, 2, 10, 1, 90, 780, 870, "2026-12-23"),          # cancelled: frees its time
        (4, 3, 10, 0, 120, 900, 1020, "2026-12-23"),        # a calendar block
        (5, 4, 10, 1, 90, 540, 630, "2026-12-14"),          # past, inside the availability (Monday)
        (6, 5, 10, 1, 90, 600, 690, "2026-12-15"),          # past, inside
        (7, 6, 10, 1, 90, 600, 690, "2026-12-19"),          # past, on a Saturday: staff 10 is off
    ])
    con.commit()


def inputs():
    con = sqlite3.connect(":memory:")
    add_schedule(con)
    return slots.load_inputs(con)


def starts(found, staff_id, day):
    return [s["start_min"] for s in found if s["staff_id"] == staff_id and s["day"] == day.isoformat()]


class Intervals(unittest.TestCase):
    def test_merge_intersect_subtract_fits(self):
        self.assertEqual(slots.merge([(60, 120), (100, 180), (300, 300), (200, 240)]), [(60, 180), (200, 240)])
        self.assertEqual(slots.intersect([(480, 1020)], [(540, 720), (780, 1100)]), [(540, 720), (780, 1020)])
        self.assertEqual(slots.subtract([(540, 1020)], [(600, 690), (900, 1020)]), [(540, 600), (690, 900)])
        self.assertEqual(slots.subtract([(540, 600)], [(500, 700)]), [])
        self.assertTrue(slots.fits([(690, 900)], 810, 900))
        self.assertFalse(slots.fits([(690, 900)], 840, 930))
        self.assertFalse(slots.fits([(540, 600), (600, 700)], 580, 620))      # not across two stretches


class Availability(unittest.TestCase):
    def setUp(self):
        self.inp = inputs()

    def test_weekly_hours_use_iso_weekdays_and_only_time_day_rows(self):
        self.assertEqual(slots.staff_hours(self.inp, 10, WED), ([(480, 1020)], "weekly"))
        self.assertEqual(slots.staff_hours(self.inp, 10, date(2026, 12, 26)), ([], "unavailable"))     # Saturday
        self.assertEqual(slots.staff_hours(self.inp, 10, date(2026, 12, 28)), ([(480, 1020)], "weekly"))   # Monday

    def test_an_override_date_replaces_the_weekly_row(self):
        self.assertEqual(slots.staff_hours(self.inp, 10, THU), ([], "unavailable"))
        self.assertEqual(slots.staff_hours(self.inp, 10, date(2026, 12, 31))[1], "weekly")             # the Thursday after

    def test_a_two_week_rotation_alternates_from_its_anchor_sunday(self):
        self.assertEqual(slots.staff_hours(self.inp, 11, WED)[0], [(540, 780)])
        self.assertEqual(slots.staff_hours(self.inp, 11, NEXT_WED)[0], [(780, 1020)])
        self.assertEqual(slots.staff_hours(self.inp, 11, date(2027, 1, 6))[0], [(540, 780)])
        self.assertEqual(slots.staff_hours(self.inp, 11, THU), ([], "no_schedule"))

    def test_staff_without_a_schedule_have_no_hours(self):
        self.assertEqual(slots.staff_hours(self.inp, 99, WED), ([], "no_schedule"))


class OpenSlots(unittest.TestCase):
    def setUp(self):
        self.inp = inputs()

    def test_free_time_is_availability_in_shop_hours_minus_booked_and_blocks_but_not_cancelled(self):
        # 08:00 to 17:00, cut to the shop's 09:00; minus 10:00-11:30 and the block 15:00-17:00.
        # The cancelled appointment (13:00-14:30) frees its time; the zero-minute add-on holds none.
        self.assertEqual(slots.free_ranges(self.inp, 10, WED), [(540, 600), (690, 900)])

    def test_open_starts_are_on_the_grid_and_the_whole_service_fits(self):
        found = slots.open_slots(self.inp, [10], NOW, duration=90, step=30)
        self.assertEqual(starts(found, 10, WED), [690, 720, 750, 780, 810])
        self.assertEqual(starts(found, 10, THU), [])                                   # the override
        found = slots.open_slots(self.inp, [10], NOW, duration=60, step=30)
        self.assertEqual(starts(found, 10, WED), [540, 690, 720, 750, 780, 810, 840])   # 09:00 fits a 60-minute service

    def test_nothing_before_the_clock_and_nothing_past_the_window(self):
        found = slots.open_slots(self.inp, [10], NOW, duration=90, step=30)
        self.assertEqual(starts(found, 10, NOW.date()), [720, 750, 780, 810, 840, 870, 900, 930])   # now is 11:42
        self.assertEqual({s["day"] for s in found} - {d.isoformat() for d in
                                                      [date(2026, 12, 22 + i) for i in range(10)] + [date(2027, 1, i) for i in range(1, 6)]}, set())
        short = slots.open_slots(self.inp, [10], NOW, duration=90, step=30, days=1)
        # The window ends Wednesday 11:42: only 09:00 to 10:00 is free before it, too short for 90 minutes, enough for 60.
        self.assertEqual({s["day"] for s in short}, {"2026-12-22"})
        self.assertEqual(starts(slots.open_slots(self.inp, [10], NOW, duration=60, step=30, days=1), 10, WED), [540])
        self.assertEqual(slots.free_ranges(self.inp, 10, date(2027, 1, 6), now=NOW), [])       # 15 days ahead
        self.assertEqual(slots.free_ranges(self.inp, 10, date(2026, 12, 21), now=NOW), [])     # yesterday

    def test_a_local_booking_takes_its_time_out(self):
        taken = [{"staff_id": 10, "day": "2026-12-23", "start_min": 720, "end_min": 810}]
        found = slots.open_slots(self.inp, [10], NOW, duration=90, step=30, taken=taken)
        self.assertEqual(starts(found, 10, WED), [810])
        other = [{"staff_id": 11, "day": "2026-12-23", "start_min": 720, "end_min": 810}]       # someone else's booking
        self.assertEqual(starts(slots.open_slots(self.inp, [10], NOW, 90, 30, taken=other), 10, WED), [690, 720, 750, 780, 810])

    def test_only_active_staff_whose_role_performs_the_service_are_listed(self):
        self.assertEqual(slots.bookable_staff(self.inp, CATALOG.roles_for("groom")), [10])           # 12 is deleted, 11 a bather
        self.assertEqual(set(slots.bookable_staff(self.inp, CATALOG.roles_for("bath"))), {10, 11})
        self.assertNotIn("Bather", CATALOG.roles_for("groom"))

    def test_view_counts_by_day_and_names_the_listed_service(self):
        v = slots.view(self.inp, CATALOG, RULES, NOW)
        self.assertEqual((v["service"]["key"], v["service"]["duration"], v["step"], len(v["days"])), ("groom_s", 90, 30, 15))
        wed = next(d for d in v["days"] if d["day"] == "2026-12-23")
        self.assertEqual((wed["open"], wed["staff"], wed["real_services"]), (5, [{"staff_id": 10, "starts": [690, 720, 750, 780, 810]}], 1))
        self.assertEqual(v["open"], sum(d["open"] for d in v["days"]))
        with self.assertRaises(ValueError):
            slots.view(self.inp, CATALOG, RULES, NOW, service_key="no_such_service")
        with self.assertRaises(ValueError):
            slots.booking_rules({"booking": {"list_service": "groom_s"}})                # the step is shop content: no default in code


class Backtest(unittest.TestCase):
    def test_counts_real_services_that_start_inside_the_computed_availability(self):
        t = slots.backtest(inputs(), NOW.date())
        # Three past services: two inside, one on a day the staff member is off. Future ones are not checked.
        self.assertEqual((t["checked"], t["inside"], t["misses"]["unavailable"], t["passed"]), (3, 2, 1, False))
        self.assertAlmostEqual(t["rate"], 0.6667, places=3)

    def test_passes_at_the_mark_and_fails_with_nothing_to_check(self):
        inp = inputs()
        inp.services = [(10, "2026-12-14", 540)] * 19 + [(10, "2026-12-19", 600)]
        t = slots.backtest(inp, NOW.date())
        self.assertEqual((t["checked"], t["inside"], t["rate"], t["passed"]), (20, 19, 0.95, True))
        inp.services = []
        self.assertFalse(slots.backtest(inp, NOW.date())["passed"])

    def test_a_start_before_the_shop_opens_counts_for_the_join_but_not_for_shop_hours(self):
        inp = inputs()
        inp.services = [(10, "2026-12-14", 480)]
        t = slots.backtest(inp, NOW.date())
        self.assertEqual((t["inside"], t["rate_in_shop_hours"]), (1, 0.0))


class DoubleBookingGuardrail(unittest.TestCase):
    """guardrails.check_booking, both ways: allowed and blocked."""
    free = [(540, 600), (690, 900)]
    groom = CATALOG.service("groom_s")

    def check(self, start, end, **more):
        args = {"service": self.groom, "staff_role": "Groomer", "roles": CATALOG.roles_for("groom")}
        args.update(more)
        return guardrails.check_booking({"start_min": start, "end_min": end}, self.free, **args)

    def test_a_booking_that_fits_an_open_slot_is_allowed(self):
        self.assertEqual(self.check(690, 780), [])
        self.assertEqual(self.check(810, 900), [])

    def test_a_booking_that_does_not_fit_an_open_slot_is_blocked(self):
        for start, end in ((600, 690), (660, 750), (840, 930), (540, 630), (700, 700)):
            self.assertEqual(self.check(start, end), [Block("double_booking", "slot_not_open")], (start, end))
        self.assertEqual(guardrails.check_booking({"start_min": 690, "end_min": 780}, [], service=self.groom, staff_role="Groomer",
                                                  roles=("Groomer",)), [Block("double_booking", "slot_not_open")])

    def test_the_service_must_be_in_the_catalog_and_a_groom_never_goes_to_a_bather(self):
        self.assertEqual(self.check(690, 780, service=None), [Block("catalog", "unknown_service")])
        self.assertEqual(self.check(690, 780, staff_role="Bather"), [Block("catalog", "staff_cannot_perform")])
        bath = CATALOG.service("bath_s")
        self.assertEqual(self.check(690, 750, service=bath, staff_role="Bather", roles=CATALOG.roles_for("bath")), [])

    def test_an_opted_out_lead_gets_no_booking(self):
        self.assertEqual(self.check(690, 780, lead=lead(1), suppressed=()), [])
        self.assertEqual(self.check(690, 780, lead=lead(1), suppressed=("typed",)), [Block("opt_out", "typed_opt_out")])
        self.assertEqual(self.check(690, 780, lead=lead(1, opt_out="stop_word")), [Block("opt_out", "real_stop_word")])

    def test_every_reason_has_words(self):
        for reason in ("slot_not_open", "unknown_service", "staff_cannot_perform"):
            self.assertNotEqual(guardrails.label(Block("x", reason)), reason)


class LedgerBookings(unittest.TestCase):
    def setUp(self):
        self.led = ledger.Ledger()

    def add(self, start=690, end=780, staff=10, day="2026-12-23", **more):
        args = {"start_at": 1, "service_key": "groom_s", "origin": "typed"}
        args.update(more)
        return self.led.add_booking(staff, day, start, end, **args)

    def test_the_same_slot_cannot_be_booked_twice(self):
        first = self.add()
        self.assertEqual((first["status"], first["origin"], first["customer_id"]), ("booked", "typed", None))
        for start, end in ((690, 780), (720, 810), (600, 700), (700, 760)):
            with self.assertRaises(ledger.Refused) as ctx:
                self.add(start, end)
            self.assertEqual(ctx.exception.why, "slot_taken")
        self.assertEqual(len(self.led.bookings()), 1)

    def test_another_time_another_day_or_another_staff_member_is_free(self):
        self.add()
        self.add(780, 870)                       # right after
        self.add(600, 690)                       # right before
        self.add(day="2026-12-28")
        self.add(staff=11)
        self.assertEqual(len(self.led.bookings(statuses=["booked"])), 5)

    def test_a_booking_is_never_real(self):
        with self.assertRaises(ledger.Refused) as ctx:
            self.add(origin="real")
        self.assertEqual(ctx.exception.why, "bad_origin")
        with self.assertRaises(sqlite3.IntegrityError):
            self.led.con.execute("INSERT INTO bookings (staff_id, service_key, day, start_min, end_min, start_at, origin, created_at) "
                                 "VALUES (10, 'groom_s', '2026-12-23', 0, 60, 1, 'real', 1)")

    def test_cancelling_frees_the_slot_and_cannot_be_done_twice(self):
        row = self.add()
        self.assertEqual(self.led.cancel_booking(row["id"])["status"], "cancelled")
        with self.assertRaises(ledger.Refused) as ctx:
            self.led.cancel_booking(row["id"])
        self.assertEqual(ctx.exception.why, "not_booked")
        with self.assertRaises(ledger.Refused):
            self.led.cancel_booking(999)
        self.assertEqual(self.add()["status"], "booked")          # the time can be booked again

    def test_a_booking_for_a_lead_writes_its_event_and_cancelling_removes_it(self):
        row = self.add(customer_id=7, origin="simulated")
        events = self.led.events()[7]
        self.assertEqual([(e["kind"], e["origin"]) for e in events], [("booking", "simulated")])
        self.assertEqual(leads.overlay_state("replied_not_booked", events), "booked")
        self.led.cancel_booking(row["id"])
        self.assertEqual(self.led.events(), {})
        self.assertEqual(self.add()["event_id"], None)            # no lead, no event

    def test_reset_clears_the_bookings(self):
        self.add(customer_id=7)
        self.led.reset_simulated()
        self.assertEqual((self.led.bookings(), self.led.events()), ([], {}))


class Apply(unittest.TestCase):
    """core.bookings.apply on an in-memory ledger: validation, the guardrails, then the slot is taken."""

    def setUp(self):
        self.inp, self.led = inputs(), ledger.Ledger()
        self.mon = monitor(lead(1), lead(2))

    def book(self, start=690, service="groom_s", staff=10, day="2026-12-23", **more):
        return bookings.apply(self.led, self.inp, CATALOG, self.mon, TZ, staff, day, start, service, **more)

    def test_a_booking_takes_the_slot_and_the_same_slot_is_refused_next_time(self):
        row = self.book(customer_id=1, source="test")
        self.assertEqual((row["start_min"], row["end_min"], row["origin"], row["start_at"], row["slot_verified"]),
                         (690, 780, "typed", at("2026-12-23 11:30"), 0))             # length from the catalog; backtest not passed here
        for start in (690, 720, 660):
            with self.assertRaises(bookings.Refused) as ctx:
                self.book(start, customer_id=2)
            self.assertEqual((ctx.exception.why, ctx.exception.status, [d["guardrail"] for d in ctx.exception.detail]),
                             ("guardrail", 409, ["double_booking"]))
        self.assertEqual(len(self.led.bookings()), 1)
        self.assertEqual(self.book(780, customer_id=2)["status"], "booked")          # the next free time is fine
        hits = self.led.hits(self.led.last_run("book")["id"])
        self.assertEqual({(h["guardrail"], h["reason"]) for h in hits}, {("double_booking", "slot_not_open")})

    def test_times_held_by_real_appointments_blocks_and_closed_hours_are_refused(self):
        for start, day in ((600, "2026-12-23"), (900, "2026-12-23"), (480, "2026-12-23"), (690, "2026-12-24"), (690, "2026-12-26"),
                           (690, "2026-12-21"), (690, "2027-01-08")):
            with self.assertRaises(bookings.Refused, msg=(start, day)) as ctx:
                self.book(start, day=day)
            self.assertEqual(ctx.exception.why, "guardrail")
        self.assertEqual(self.book(780)["status"], "booked")                         # the cancelled appointment's time is free

    def test_catalog_checks(self):
        with self.assertRaises(bookings.Refused) as ctx:
            self.book(service="made_up")
        self.assertIn("catalog", [d["guardrail"] for d in ctx.exception.detail])
        with self.assertRaises(bookings.Refused) as ctx:
            self.book(start=540, staff=11)                                           # a groom with the bather
        self.assertEqual([d["reason"] for d in ctx.exception.detail], ["staff_cannot_perform"])
        self.assertEqual(self.book(start=540, staff=11, service="bath_s")["end_min"], 600)
        with self.assertRaises(bookings.Refused):
            self.book(staff=12)                                                      # deleted staff

    def test_bad_input_and_unknown_leads_are_refused_before_anything_is_written(self):
        for more, why in (({"day": "tomorrow"}, "bad_day"), ({"start": "690"}, "bad_time"), ({"start": 1500}, "bad_time"),
                          ({"customer_id": 99}, "no_such_lead"), ({"origin": "real"}, "bad_origin")):
            with self.assertRaises(bookings.Refused) as ctx:
                self.book(**more)
            self.assertEqual(ctx.exception.why, why)
        self.assertEqual((self.led.bookings(), self.led.dirty), ([], False))

    def test_an_opted_out_lead_is_not_booked(self):
        self.led.add_event(1, "opt_out", "typed", at=5)
        with self.assertRaises(bookings.Refused) as ctx:
            self.book(customer_id=1)
        self.assertEqual([d["guardrail"] for d in ctx.exception.detail], ["opt_out"])

    def test_a_booked_lead_shows_as_booked_and_its_draft_is_withdrawn_by_the_plan(self):
        planner.apply(self.led, planner.evaluate(self.mon, self.led, CONTENT, TZ), CONTENT)
        self.book(customer_id=1)
        plan = planner.evaluate(self.mon, self.led, CONTENT, TZ)
        self.assertEqual((plan["leads"][1]["state"], plan["leads"][1]["state_origin"], plan["leads"][1]["real_state"]),
                         ("booked", "typed", "not_contacted"))
        self.assertIn(Block("step", "playbook_ended_booked"), plan["leads"][1]["blocks"])
        self.assertEqual(plan["leads"][2]["status"], "queued")


class PageAndServer(TempShop):
    """End to end on a made-up shop: the command's view, state.json, and the two booking endpoints."""

    def setUp(self):
        super().setUp()
        from tests.test_state import lead as page_lead, monitor as page_monitor
        shutil.copy(REAL / "services.yaml", self.shop.folder / "services.yaml")
        self.shop.snapshot_path.parent.mkdir(parents=True)
        con = sqlite3.connect(self.shop.snapshot_path)
        con.executescript("""
            CREATE TABLE _snapshot_meta (pulled_at_utc TEXT);
            INSERT INTO _snapshot_meta VALUES ('2026-12-22 17:42:56');
            CREATE TABLE customers (customer_id INTEGER, first_name TEXT, last_name TEXT);
            CREATE TABLE pets (id INTEGER, customer_id INTEGER, pet_name TEXT, breed TEXT, status INTEGER);
            CREATE TABLE messages (customer_id INTEGER, type INTEGER, method INTEGER, source INTEGER,
                                   target_type INTEGER, create_time INTEGER, message_text TEXT);
            INSERT INTO customers VALUES (1, 'Ada', 'Secretlast'), (2, 'Ben', 'Hiddenlast');
            INSERT INTO pets VALUES (1, 1, 'Rex', 'Poodle', 1), (2, 2, 'Milo', 'Beagle', 1);
        """)
        add_schedule(con)
        con.close()
        fields = {"in_task": True, "record_type": "LEAD", "same_phone_as_client": False, "opt_out": None,
                  "first_staff_text_at": None, "last_inbound_at": None, "email_allowed": True}
        people = [page_lead(i, "not_contacted", "2026-12-21 10:00", **{**fields, "created_at": at("2026-12-21 10:00")}) for i in (1, 2)]
        state.leads_path(self.shop).write_text(json.dumps(page_monitor(people)))
        patcher = mock.patch.object(leads, "monitor", lambda *a, **k: None)      # leads.json is the made-up one above
        patcher.start()
        self.addCleanup(patcher.stop)
        state.write_state(self.shop)
        self.server = serve.make_server(self.shop, port=0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def page(self):
        return json.loads(state.state_path(self.shop).read_text())

    def post(self, path, body=None, headers=None):
        head = {"Content-Type": "application/json"}
        head.update(headers or {})
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=json.dumps(body or {}).encode(), method="POST",
                                     headers=head)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as err:
            raw = err.read()
            return err.code, (json.loads(raw) if raw.startswith(b"{") else {})

    BODY = {"staff_id": 10, "day": "2026-12-23", "start_min": 690, "service_key": "groom_s"}

    def test_state_json_has_the_open_slots_and_the_backtest(self):
        sc = self.page()["schedule"]
        self.assertEqual((sc["available"], sc["service"]["key"], sc["verified"], sc["bookings"], sc["booked"]), (True, "groom_s", False, [], 0))
        wed = next(d for d in sc["days"] if d["day"] == "2026-12-23")
        self.assertEqual(wed["staff"], [{"staff_id": 10, "starts": [690, 720, 750, 780, 810]}])
        self.assertEqual(sc["staff"], [{"staff_id": 10, "first_name": "Gina", "role": "Groomer"}])
        self.assertNotIn("staff_names", sc)
        self.assertEqual((sc["backtest"]["checked"], sc["backtest"]["inside"]), (3, 2))

    def test_a_test_booking_shows_on_the_schedule_and_takes_its_slot(self):
        status, body = self.post("/api/bookings", {**self.BODY, "lead_id": "c1"})
        self.assertEqual((status, body["ok"], body["booking"]["origin"], body["booking"]["status"]), (200, True, "typed", "booked"))
        page = self.page()
        row = page["schedule"]["bookings"][0]
        self.assertEqual((row["day"], row["start"], row["end"], row["staff_first_name"], row["staff_role"], row["pet"], row["first_name"],
                          row["lead_id"], row["service_name"], row["origin"], row["status"], row["slot_verified"]),
                         ("2026-12-23", "11:30", "13:00", "Gina", "Groomer", "Rex", "Ada", "c1", "Small Liberty Groom", "typed", "booked", False))
        self.assertIn("test booking", row["source"])
        wed = next(d for d in page["schedule"]["days"] if d["day"] == "2026-12-23")
        self.assertEqual(wed["staff"], [{"staff_id": 10, "starts": [780, 810]}])      # 11:30 to 13:00 is gone
        booked = next(l for l in page["leads"] if l["id"] == "c1")
        self.assertEqual((booked["state"], booked["shown_state"], booked["shown_state_origin"]), ("not_contacted", "booked", "typed"))
        self.assertEqual((page["task"]["by_state"]["not_contacted"], page["simulated"]["bookings"]), (2, {"typed": 1}))   # real counts do not move
        text = state.state_path(self.shop).read_text()
        self.assertNotIn("Secretlast", text)
        self.assertNotIn("Lastname", text)

    def test_the_same_slot_cannot_be_booked_twice(self):
        self.assertEqual(self.post("/api/bookings", self.BODY)[0], 200)
        status, body = self.post("/api/bookings", {**self.BODY, "lead_id": "c2"})
        self.assertEqual((status, body["ok"], body["why"], [d["guardrail"] for d in body["detail"]]), (409, False, "guardrail", ["double_booking"]))
        status, body = self.post("/api/bookings", {**self.BODY, "start_min": 720})          # overlaps
        self.assertEqual(status, 409)
        self.assertEqual(len(self.page()["schedule"]["bookings"]), 1)

    def test_two_requests_at_once_get_one_booking(self):
        results = []
        threads = [threading.Thread(target=lambda: results.append(self.post("/api/bookings", self.BODY)[0])) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(results), [200, 409, 409, 409])
        self.assertEqual(self.page()["schedule"]["booked"], 1)

    def test_cancel_frees_the_slot(self):
        booking_id = self.post("/api/bookings", {**self.BODY, "lead_id": "c1"})[1]["booking"]["id"]
        status, body = self.post(f"/api/bookings/{booking_id}/cancel")
        self.assertEqual((status, body["booking"]["status"]), (200, "cancelled"))
        page = self.page()
        self.assertEqual((page["schedule"]["booked"], page["schedule"]["bookings"][0]["status"]), (0, "cancelled"))
        self.assertEqual(next(l for l in page["leads"] if l["id"] == "c1")["shown_state"], "not_contacted")
        self.assertEqual(self.post(f"/api/bookings/{booking_id}/cancel")[0], 409)
        self.assertEqual(self.post("/api/bookings/999/cancel")[0], 404)
        self.assertEqual(self.post("/api/bookings", self.BODY)[0], 200)

    def test_bad_requests_are_refused_and_change_nothing(self):
        for body in ({}, {**self.BODY, "staff_id": "10"}, {**self.BODY, "origin": "real"}, {**self.BODY, "lead_id": "1"},
                     {**self.BODY, "start_min": 690.5}, {**self.BODY, "day": "soon"}):
            self.assertEqual(self.post("/api/bookings", body)[0], 400, body)
        self.assertEqual(self.post("/api/bookings", {**self.BODY, "lead_id": "c99"})[0], 404)
        self.assertEqual(self.post("/api/bookings", {**self.BODY, "service_key": "made_up"})[0], 409)
        self.assertEqual(self.post("/api/bookings", self.BODY, headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.post("/api/bookings", self.BODY, headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.post("/api/bookings", self.BODY, headers={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.post("/api/bookings/1/cancel", {"x": 1})[0], 400)
        self.assertEqual(self.page()["schedule"]["bookings"], [])

    def test_the_command_lists_open_times_and_prints_the_backtest_without_writing(self):
        import contextlib
        import io
        out = io.StringIO()
        before = state.state_path(self.shop).read_text()
        with contextlib.redirect_stdout(out):
            self.assertEqual(slots.run(self.shop, days=14), 0)
        text = out.getvalue()
        self.assertIn("Wed Dec 23: 5 open", text)
        self.assertIn("11:30 12:00 12:30 13:00 13:30", text)
        self.assertIn("Backtest: of 3 real booked services", text)
        self.assertIn("SLOT UNVERIFIED", text)
        self.assertNotIn("Lastname", text)
        self.assertEqual(state.state_path(self.shop).read_text(), before)
        with self.assertRaises(SystemExit):
            slots.run(self.shop, days=15)

    def test_a_shop_without_schedule_tables_still_gets_a_page(self):
        con = sqlite3.connect(self.shop.snapshot_path)
        con.execute("DROP TABLE staff_availability")
        con.commit()
        con.close()
        sc = state.write_state(self.shop)["schedule"]
        self.assertEqual((sc["available"], sc["bookings"]), (False, []))
        self.assertIn("staff_availability", sc["why"])


class OldLedgerFile(TempShop):
    def test_a_ledger_from_piece_3b_gets_the_bookings_table_and_keeps_its_rows(self):
        self.shop.snapshot_path.parent.mkdir(parents=True)
        path = ledger.ledger_path(self.shop)
        con = sqlite3.connect(path)
        con.executescript("""
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
            INSERT INTO meta VALUES ('schema_version', '2'), ('snapshot_as_of', '2026-12-22 17:42:56');
            CREATE TABLE lead_events (id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL, kind TEXT NOT NULL, origin TEXT NOT NULL,
                                      at INTEGER NOT NULL, reason TEXT NOT NULL DEFAULT '');
            INSERT INTO lead_events (customer_id, kind, origin, at) VALUES (5, 'declined', 'typed', 1);
        """)
        con.close()
        led = ledger.open_ledger(self.shop, AS_OF)
        self.addCleanup(led.close)
        self.assertEqual(led.bookings(), [])
        self.assertEqual(led.add_booking(10, "2026-12-23", 690, 780, start_at=1, service_key="groom_s", origin="typed")["id"], 1)
        self.assertEqual([e["kind"] for e in led.events()[5]], ["declined"])
        self.assertEqual(led.con.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()[0], ledger.SCHEMA_VERSION)


if __name__ == "__main__":
    unittest.main()
