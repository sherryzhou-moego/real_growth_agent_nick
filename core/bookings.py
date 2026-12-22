"""Local bookings (plan 1.5 `book_slot`, `get_bookings`; 1.7 "no double booking"; piece 4).

A booking is a row in the ledger (data/<shop>/state.sqlite) and nothing else: nothing is written
to MoeGo, nobody is told. Its origin is `simulated` (the agent booked it in a simulated
conversation, piece 7a) or `typed` (the user made it by hand, as a test or as the customer); never
`real`. The shop's real appointments are only ever read from the snapshot.

`apply` is the whole decision on an open ledger: validate, compute that staff member's free time
(core/slots.py), run the guardrails (core/guardrails.check_booking), then let the ledger take the
slot. `book` and `cancel` are the entry points for the server and the command line: the shop's
real ledger, one at a time, state.json rewritten on the way out.
"""
import json
import threading
from datetime import date
from zoneinfo import ZoneInfo

from core import catalog as shop_catalog, guardrails, ledger, slots
from core.shop import Shop

_LOCK = threading.Lock()       # one booking at a time: the server answers each request on its own thread
MAX_SOURCE = 80
_STATUS = {"not_found": 404, "no_such_lead": 404, "guardrail": 409, "slot_taken": 409, "not_booked": 409}


class Refused(Exception):
    def __init__(self, why, message, detail=None):
        super().__init__(message)
        self.why, self.message, self.detail = why, message, detail or []
        self.status = _STATUS.get(why, 400)


def apply(led: ledger.Ledger, inp: slots.Inputs, catalog, monitor: dict, tz, staff_id, day, start_min, service_key,
          customer_id=None, origin="typed", source="") -> dict:
    """Book one slot on an open ledger. Returns the booking row. Raises Refused; a guardrail block
    is recorded in `guardrail_hits` under a run named `book`."""
    if origin not in ledger.BOOKING_ORIGINS:
        raise Refused("bad_origin", "A local booking is simulated or typed, never real")
    try:
        the_day = date.fromisoformat(day)
    except (TypeError, ValueError):
        raise Refused("bad_day", "The day must be a date, YYYY-MM-DD")
    if type(staff_id) is not int or type(start_min) is not int or not 0 <= start_min < slots.DAY_MINUTES:
        raise Refused("bad_time", "The staff member or the start time is not valid")
    lead = None
    if customer_id is not None:
        lead = next((x for x in monitor["leads"] if x["customer_id"] == customer_id and x.get("in_task", x.get("worked"))), None)
        if lead is None:
            raise Refused("no_such_lead", "This is not a lead in the task")
    service = catalog.service(service_key)
    member = inp.staff.get(staff_id)
    now = slots.local_now(monitor["as_of_utc"], tz, led.clock(customer_id, None) if customer_id is not None else None)
    free = slots.free_ranges(inp, staff_id, the_day, led.bookings(statuses=["booked"]), now) if member and member["active"] else []
    end_min = start_min + (service.duration if service else 1)
    blocks = guardrails.check_booking(
        {"start_min": start_min, "end_min": end_min}, free, service=service, staff_role=member["role"] if member else None,
        roles=catalog.roles_for(service.family) if service else (), lead=lead,
        suppressed=led.suppression().get(customer_id, ()) if customer_id is not None else ())
    if blocks:
        run_id = led.start_run("book")
        for b in blocks:
            led.add_hit(run_id, customer_id or 0, None, b.guardrail, b.reason, origin=origin)
        raise Refused("guardrail", "Not booked: " + "; ".join(guardrails.label(b) for b in blocks),
                      detail=[{**b.as_dict(), "label": guardrails.label(b)} for b in blocks])
    try:
        return led.add_booking(staff_id, the_day.isoformat(), start_min, end_min, slots.epoch(the_day.isoformat(), start_min, tz),
                               service.key, origin, customer_id=customer_id, source=(source or "")[:MAX_SOURCE],
                               slot_verified=slots.backtest(inp, slots.local_now(monitor["as_of_utc"], tz).date())["passed"])
    except ledger.Refused as err:
        raise Refused(err.why, "Not booked: " + str(err))


def _inputs(shop: Shop):
    con = slots.open_snapshot(shop)
    try:
        return slots.load_inputs(con)
    finally:
        con.close()


def _answer(row) -> dict:
    return {"ok": True, "booking": {k: row[k] for k in ("id", "status", "origin", "staff_id", "day", "start_min", "end_min",
                                                         "service_key", "slot_verified")}}


def book(shop: Shop, staff_id, day, start_min, service_key, customer_id=None, origin="typed", source="") -> dict:
    """One booking on the shop's real ledger. Raises Refused."""
    from core.state import leads_path
    with _LOCK:
        monitor = json.loads(leads_path(shop).read_text())
        cat, inp = shop_catalog.load(shop), _inputs(shop)
        refused = None
        with ledger.session(shop) as led:
            try:
                row = apply(led, inp, cat, monitor, ZoneInfo(shop.timezone), staff_id, day, start_min, service_key,
                            customer_id=customer_id, origin=origin, source=source)
            except Refused as err:
                refused = err          # leave the session normally, so a recorded guardrail hit reaches state.json
        if refused:
            raise refused
    return _answer(row)


def cancel(shop: Shop, booking_id) -> dict:
    with _LOCK:
        try:
            with ledger.session(shop) as led:
                row = led.cancel_booking(booking_id)
        except ledger.Refused as err:
            raise Refused(err.why, str(err).capitalize())
    return _answer(row)
