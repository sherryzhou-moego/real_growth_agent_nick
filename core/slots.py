"""Open slots (plan 1.5 `get_open_slots`, 1.7 "no double booking", section 3 "Open slots are not stored").

Open slots are computed, from the local snapshot only (no Redshift, no model):

    staff availability  (staff_availability, staff_availability_time_day, staff_availability_day_hour)
  ∩ the shop's hours    (business_hours)
  − booked services     (booked_services of appointments that are not cancelled; a cancelled real
                         appointment frees its time)
  − calendar blocks     (the same table: rows of a "Block" appointment)
  − local bookings      (the ledger's `bookings`, status booked: simulated or typed, never real)

How the three availability tables join was unconfirmed (plan section 3). What this module assumes,
and what the backtest checks against the shop's real booked services:

  - `staff_availability_day_hour.day_type = 1` rows belong to `staff_availability_time_day`
    (joined on day_id = id); day_type 2 rows belong to `staff_availability_slot_day` and are not used;
  - a time_day row with `override_date` replaces the weekly row of that staff for that date;
  - without an override, the weekly row is (staff, week, day_of_week): day_of_week 1 = Monday ...
    7 = Sunday; week = 1 + (whole weeks since `time_start_sunday`) mod `time_schedule_type`.

Backtest (`backtest`): the share of real booked services of the last 120 days that start inside the
staff availability computed this way. Pass mark 95% (PASS_MARK). If it fails, slots and bookings
still work and every one of them is shown as "slot unverified".

Nothing here is the shop's content: hours come from the snapshot, a service's length and who may
perform it from services.yaml (core/catalog.py), the step between offered times from rules.yaml.
"""
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

PASS_MARK = 0.95
MAX_DAYS = 14                # plan 1.5: open times up to 14 days ahead of the lead's clock
DAY_TYPE_TIME = 1            # day_hour rows of staff_availability_time_day (confirmed by the backtest)
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
DAY_MINUTES = 1440
# Real appointments and blocks that hold their time: not deprecated, not cancelled.
_HOLDS = "a.is_deprecate_name = 'No deprecate' AND a.status_name <> 'Cancelled'"


@dataclass
class Inputs:
    """Everything slot computing reads from the snapshot, as plain data."""
    shop_hours: dict = field(default_factory=dict)     # weekday 0 = Monday -> [(start, end)] minutes
    staff: dict = field(default_factory=dict)          # staff_id -> {"first_name", "role", "active"}
    rotation: dict = field(default_factory=dict)       # staff_id -> (weeks in the rotation, anchor Sunday)
    weekly: dict = field(default_factory=dict)         # (staff_id, week, day_of_week) -> (available, [(start, end)])
    overrides: dict = field(default_factory=dict)      # (staff_id, "YYYY-MM-DD") -> (available, [(start, end)])
    busy: dict = field(default_factory=dict)           # (staff_id, "YYYY-MM-DD") -> [(start, end)] real services and blocks
    services: list = field(default_factory=list)       # (staff_id, "YYYY-MM-DD", start) real services, for the backtest


def booking_rules(rules: dict) -> dict:
    """The `booking` block of rules.yaml, checked. Raises ValueError with the reason."""
    b = (rules or {}).get("booking") or {}
    step = b.get("slot_step_minutes")
    if type(step) is not int or not 5 <= step <= 240:
        raise ValueError("rules.yaml: booking.slot_step_minutes must be a number of minutes from 5 to 240")
    if not b.get("list_service"):
        raise ValueError("rules.yaml: booking.list_service must name a service key of services.yaml")
    return {"step": step, "list_service": b["list_service"]}


# ── intervals: lists of (start, end) minutes of one day ──
def merge(ranges) -> list:
    out = []
    for s, e in sorted(r for r in ranges if r[1] > r[0]):
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


def intersect(a, b) -> list:
    return merge((max(s1, s2), min(e1, e2)) for s1, e1 in a for s2, e2 in b)


def subtract(a, b) -> list:
    out = merge(a)
    for bs, be in merge(b):
        out = [piece for s, e in out for piece in ((s, min(e, bs)), (max(s, be), e)) if piece[1] > piece[0]]
    return out


def fits(ranges, start, end) -> bool:
    return end > start and any(s <= start and end <= e for s, e in ranges)


# ── reading the snapshot ──
def load_inputs(con: sqlite3.Connection) -> Inputs:
    con.row_factory = sqlite3.Row
    inp = Inputs()
    row = con.execute("SELECT time_data FROM business_hours ORDER BY update_time DESC LIMIT 1").fetchone()
    hours = json.loads(row["time_data"]) if row else {}
    inp.shop_hours = {i: merge((h["startTime"], h["endTime"]) for h in hours.get(name) or []) for i, name in enumerate(WEEKDAYS)}
    for r in con.execute("SELECT staff_id, first_name, role_name, status_name FROM staff"):
        inp.staff[r["staff_id"]] = {"first_name": (r["first_name"] or "").strip().split(" ")[0], "role": r["role_name"] or "",
                                    "active": r["status_name"] == "Active"}
    for r in con.execute("SELECT staff_id, time_schedule_type, time_start_sunday FROM staff_availability"):
        inp.rotation[r["staff_id"]] = (max(1, r["time_schedule_type"] or 1), date.fromisoformat(r["time_start_sunday"][:10]))
    ranges = {}
    for r in con.execute("SELECT day_id, start_time, end_time FROM staff_availability_day_hour WHERE day_type = ?", (DAY_TYPE_TIME,)):
        ranges.setdefault(r["day_id"], []).append((r["start_time"], r["end_time"]))
    for r in con.execute("SELECT id, staff_id, override_date, is_available, schedule_type, day_of_week FROM staff_availability_time_day"):
        value = (bool(r["is_available"]), merge(ranges.get(r["id"], [])))
        if r["override_date"]:
            inp.overrides[(r["staff_id"], r["override_date"][:10])] = value
        else:
            inp.weekly[(r["staff_id"], r["schedule_type"], r["day_of_week"])] = value
    for r in con.execute(f"""SELECT b.staff_id, substr(b.start_date, 1, 10) AS day, b.start_time, b.end_time, b.service_time,
                                    b.service_type, a.is_block_name
                             FROM booked_services b JOIN appointments a USING (appointment_id)
                             WHERE b.status = 1 AND {_HOLDS}"""):
        end = r["end_time"] if r["end_time"] > r["start_time"] else r["start_time"] + (r["service_time"] or 0)
        if end > r["start_time"]:                      # an add-on of zero minutes holds no time
            inp.busy.setdefault((r["staff_id"], r["day"]), []).append((r["start_time"], min(end, DAY_MINUTES)))
        if r["service_type"] == 1 and r["is_block_name"] == "Appointment":
            inp.services.append((r["staff_id"], r["day"], r["start_time"]))
    return inp


def open_snapshot(shop) -> sqlite3.Connection:
    if not shop.snapshot_path.exists():
        raise SystemExit("No snapshot yet. Run: python -m runtime snapshot")
    return sqlite3.connect(f"file:{shop.snapshot_path}?mode=ro", uri=True)


# ── availability ──
def staff_hours(inp: Inputs, staff_id, day: date) -> tuple:
    """(ranges, why) for one staff member on one date. why: override, weekly, unavailable, no_schedule."""
    found = inp.overrides.get((staff_id, day.isoformat()))
    how = "override"
    if found is None:
        rot = inp.rotation.get(staff_id)
        if rot is None:
            return [], "no_schedule"
        weeks, anchor = rot
        sunday = day - timedelta(days=day.isoweekday() % 7)
        found = inp.weekly.get((staff_id, (sunday - anchor).days // 7 % weeks + 1, day.isoweekday()))
        how = "weekly"
        if found is None:
            return [], "no_schedule"
    available, ranges = found
    return (ranges, how) if available else ([], "unavailable")


def free_ranges(inp: Inputs, staff_id, day: date, taken=(), now: datetime = None, days=MAX_DAYS) -> list:
    """What is still free for one staff member on one date: availability ∩ shop hours − busy − taken.

    taken: the ledger's live bookings as dicts with staff_id, day, start_min, end_min.
    now:   the clock (shop time, naive). Time before it is not free, nor any day more than `days` ahead.
    """
    if now is not None and not (now.date() <= day and datetime.combine(day, datetime.min.time()) < now + timedelta(days=days)):
        return []
    hours, _ = staff_hours(inp, staff_id, day)
    free = intersect(hours, inp.shop_hours.get(day.weekday(), []))
    free = subtract(free, inp.busy.get((staff_id, day.isoformat()), []))
    free = subtract(free, [(t["start_min"], t["end_min"]) for t in taken if t["staff_id"] == staff_id and t["day"] == day.isoformat()])
    if now is not None:
        if day == now.date():
            free = subtract(free, [(0, now.hour * 60 + now.minute + 1)])
        last = now + timedelta(days=days)
        if day == last.date():
            free = subtract(free, [(last.hour * 60 + last.minute, DAY_MINUTES)])
    return free


def bookable_staff(inp: Inputs, roles) -> list:
    """Active staff with a schedule whose role may perform the service, by first name."""
    ids = [sid for sid, s in inp.staff.items() if s["active"] and s["role"] in roles and sid in inp.rotation]
    return sorted(ids, key=lambda sid: (inp.staff[sid]["role"], inp.staff[sid]["first_name"], sid))


def open_slots(inp: Inputs, staff_ids, now: datetime, duration: int, step: int, days=MAX_DAYS, taken=()) -> list:
    """Every open start time: [{"day", "staff_id", "start_min", "end_min"}], by day, staff and time.

    A start is on the step grid (minutes from midnight), after `now`, at most `days` days ahead, and
    the whole service fits in one free stretch of that staff member.
    """
    days = max(1, min(int(days), MAX_DAYS))
    out = []
    for offset in range(days + 1):
        day = now.date() + timedelta(days=offset)
        for sid in staff_ids:
            for s, e in free_ranges(inp, sid, day, taken, now, days):
                start = -(-s // step) * step
                while start + duration <= e:
                    out.append({"day": day.isoformat(), "staff_id": sid, "start_min": start, "end_min": start + duration})
                    start += step
    return out


# ── backtest ──
def backtest(inp: Inputs, as_of: date, days=120) -> dict:
    """Do the shop's real booked services start inside the availability computed here?

    Checked: main services (not add-ons, not blocks) of appointments that are not cancelled, on the
    `days` days before the as-of date. `rate` is against staff availability alone: that join is what
    was unconfirmed. `rate_in_shop_hours` also asks for the shop's posted hours, for information.
    """
    first = (as_of - timedelta(days=days)).isoformat()
    checked = inside = in_shop = 0
    misses = {"unavailable": 0, "outside_hours": 0, "no_schedule": 0}
    for staff_id, day, start in inp.services:
        if not first <= day < as_of.isoformat():
            continue
        checked += 1
        d = date.fromisoformat(day)
        hours, why = staff_hours(inp, staff_id, d)
        if fits(hours, start, start + 1):
            inside += 1
            in_shop += fits(inp.shop_hours.get(d.weekday(), []), start, start + 1)
        else:
            misses[why if why in ("unavailable", "no_schedule") else "outside_hours"] += 1
    rate = inside / checked if checked else 0.0
    return {"checked": checked, "inside": inside, "rate": round(rate, 4), "pass_mark": PASS_MARK,
            "passed": checked > 0 and rate >= PASS_MARK, "misses": misses, "from": first, "to": as_of.isoformat(),
            "rate_in_shop_hours": round(in_shop / checked, 4) if checked else 0.0}


# ── helpers for callers ──
def local_now(as_of_utc: str, tz: ZoneInfo, clock: int = None) -> datetime:
    """The clock in shop time, naive: a lead's own clock when it has one, else the snapshot's as-of time."""
    if clock is not None:
        return datetime.fromtimestamp(clock, tz).replace(tzinfo=None)
    return datetime.strptime(as_of_utc, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).astimezone(tz).replace(tzinfo=None)


def epoch(day: str, minute: int, tz: ZoneInfo) -> int:
    return int((datetime.fromisoformat(day).replace(tzinfo=tz) + timedelta(minutes=minute)).timestamp())


def hhmm(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def view(inp: Inputs, catalog, rules: dict, now: datetime, taken=(), days=MAX_DAYS, service_key=None) -> dict:
    """Open slots and the backtest as plain data, for the command and for state.json."""
    br = booking_rules(rules)
    service = catalog.service(service_key or br["list_service"])
    if service is None:
        raise ValueError(f"no service {service_key or br['list_service']!r} in services.yaml")
    staff_ids = bookable_staff(inp, catalog.roles_for(service.family))
    slots = open_slots(inp, staff_ids, now, service.duration, br["step"], days, taken)
    test = backtest(inp, now.date())
    by_day, real = {}, {}
    for s in slots:
        by_day.setdefault(s["day"], {}).setdefault(s["staff_id"], []).append(s["start_min"])
    for _, day, _ in inp.services:
        real[day] = real.get(day, 0) + 1
    days = max(1, min(int(days), MAX_DAYS))
    return {
        "service": {"key": service.key, "name": service.name, "family": service.family, "duration": service.duration},
        "services": [{"key": s.key, "name": s.name, "family": s.family, "duration": s.duration} for s in catalog.services.values()],
        "step": br["step"], "days_ahead": days, "verified": test["passed"], "backtest": test,
        "from_local": now.strftime("%Y-%m-%d %H:%M"), "to_local": (now + timedelta(days=days)).strftime("%Y-%m-%d %H:%M"),
        "staff": [{"staff_id": sid, "first_name": inp.staff[sid]["first_name"], "role": inp.staff[sid]["role"]} for sid in staff_ids],
        "open": len(slots),
        "days": [{"day": (now.date() + timedelta(days=i)).isoformat(),
                  "label": (now.date() + timedelta(days=i)).strftime("%a %b ") + str((now.date() + timedelta(days=i)).day),
                  "open": sum(len(v) for v in by_day.get((now.date() + timedelta(days=i)).isoformat(), {}).values()),
                  # the shop's real booked services that day (not cancelled), as a count: origin real
                  "real_services": real.get((now.date() + timedelta(days=i)).isoformat(), 0),
                  "staff": [{"staff_id": sid, "starts": starts}
                            for sid, starts in by_day.get((now.date() + timedelta(days=i)).isoformat(), {}).items()]}
                 for i in range(days + 1)],
    }


def page_view(shop, con: sqlite3.Connection, as_of_utc: str, taken=()) -> dict:
    """`view` for state.json. A shop without the schedule tables, a catalog or the booking rules
    gets {"available": False, "why": ...} instead of an error: the rest of the page still works."""
    from core import catalog as shop_catalog, content as shop_content
    try:
        inp = load_inputs(con)
        v = view(inp, shop_catalog.read(shop), shop_content.load(shop).rules,
                 local_now(as_of_utc, ZoneInfo(shop.timezone)), taken)
    except (ValueError, sqlite3.OperationalError) as err:
        return {"available": False, "why": str(err)}
    # every staff member by id, so a booking with someone outside the listed service still gets a name
    names = {str(sid): {"first_name": s["first_name"], "role": s["role"]} for sid, s in inp.staff.items()}
    return {"available": True, **v, "staff_names": names}


def run(shop, days=MAX_DAYS, service_key=None):
    """`python -m runtime slots`: list the open times and print the backtest. Reads only; writes nothing."""
    from core import catalog as shop_catalog, content as shop_content, ledger, leads
    if not 1 <= days <= MAX_DAYS:
        raise SystemExit(f"--days must be from 1 to {MAX_DAYS}")
    cat, rules = shop_catalog.load(shop), shop_content.load(shop).rules
    as_of = leads.snapshot_as_of(shop)
    now = local_now(as_of, ZoneInfo(shop.timezone))
    con = open_snapshot(shop)
    try:
        inp = load_inputs(con)
    finally:
        con.close()
    led = ledger.open_ledger(shop, as_of)
    try:
        taken = led.bookings(statuses=["booked"])
    finally:
        led.close()
    try:
        v = view(inp, cat, rules, now, taken, days, service_key)
    except ValueError as err:
        raise SystemExit(str(err))
    names = {s["staff_id"]: f"{s['role']} {s['first_name']} (staff {s['staff_id']})" for s in v["staff"]}
    flag = "verified" if v["verified"] else "SLOT UNVERIFIED"
    print(f"Open first-visit times for {v['service']['name']} ({v['service']['duration']} min), from {v['from_local']} to "
          f"{v['to_local']} shop time, a start every {v['step']} min. Computed from the local snapshot; {flag}.")
    print(f"{v['open']} open start times with {len(v['staff'])} staff who perform this service; "
          f"{len(taken)} local booking(s) taken out.\n")
    for d in v["days"]:
        print(f"{d['label']}: {d['open']} open")
        for st in d["staff"]:
            print(f"    {names[st['staff_id']]}: {' '.join(hhmm(m) for m in st['starts'])}")
    t = v["backtest"]
    print(f"\nBacktest: of {t['checked']:,} real booked services from {t['from']} to {t['to']} (not cancelled), {t['inside']:,} start "
          f"inside the staff availability computed here: {t['rate']:.1%}. Pass mark {t['pass_mark']:.0%}: "
          f"{'PASS, slots are verified' if t['passed'] else 'FAIL, every slot and booking is shown as slot unverified'}.")
    print(f"  Misses: staff marked unavailable that day {t['misses']['unavailable']}, outside their hours "
          f"{t['misses']['outside_hours']}, no schedule row {t['misses']['no_schedule']}.")
    print(f"  For information: {t['rate_in_shop_hours']:.1%} also start inside the shop's posted hours. Open times are offered "
          f"inside those hours only.")
    return 0
