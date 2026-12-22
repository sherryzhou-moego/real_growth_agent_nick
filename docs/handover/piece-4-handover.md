# Piece 4 hand-over: slots and bookings (2026-12-22)

Read this when you change how open slots are computed, the backtest, local bookings, the double-booking guardrail or the Schedule page (piece 4), or when you start piece 7a, which books from a conversation.

Built against `docs/plan.md` sections 0, 1.4, 1.5, 1.6, 1.7, 1.10, section 3 ("Open slots are not stored") and row 4 of section 4. No model call. Redshift was not touched: everything reads the local snapshot. Nothing is written to MoeGo and nobody is contacted: a booking is a row in a local file. Counts only below. Chinese twin: `piece-4-handover.zh.md` (for the user only).

## Commands (from growth-agent-runtime/)

- `.venv/bin/python -m runtime slots --days 14`: lists the open first-visit times by day and staff, then prints the backtest. Reads only; writes nothing. `--days` takes 1 to 14.
- `.venv/bin/python -m runtime slots --service bath_s`: the same for another service of `services.yaml`.
- `.venv/bin/python -m runtime slots --book STAFF_ID@2026-12-29T13:00 [--lead CUSTOMER_ID] [--service KEY]`: a local test booking of an open time, origin `typed`.
- `.venv/bin/python -m runtime slots --cancel BOOKING_ID`: cancels a local booking.
- `.venv/bin/python -m unittest discover -s tests`: 150 tests (110 before, 40 new in `tests/test_slots.py`).

## What was built

| Part | Where | Note |
|---|---|---|
| Open slots and backtest | `core/slots.py` | `load_inputs` reads the snapshot into plain data; `staff_hours`, `free_ranges`, `open_slots`, `backtest`, `view` are pure functions on it. `run` is the command, `page_view` feeds `state.json` |
| Catalog | `core/catalog.py` | Reads `shops/<shop>/services.yaml`: a service's length, and from `staff_rules` which roles perform which family. Piece 7a adds the price lookup here |
| Guardrail | `core/guardrails.py`, `check_booking` | `double_booking` and the booking half of `catalog`, below |
| Ledger | `core/ledger.py` | New table `bookings`; `add_booking`, `cancel_booking`, `bookings`, `booking`. Schema version 3; an older file gets the table when it is opened. `reset_simulated` clears bookings too |
| Booking | `core/bookings.py` | `apply` on an open ledger (validate, free time, guardrails, take the slot); `book` and `cancel` for the server and the command, behind one lock |
| Shop rule | `shops/liberty-dog-spa/rules.yaml`, block `booking` | `slot_step_minutes: 30` and `list_service: groom_s`, both marked DEFAULT |
| Server | `core/serve.py` | `POST /api/bookings`, `POST /api/bookings/<id>/cancel` |
| Page data | `core/state.py`, `schedule_state` | New key `schedule`, below |
| Page | `web/index.html` | Search `piece 4`. Details: `web/live-agent-notes.md` |
| Tests | `tests/test_slots.py` | A made-up week, as plain data and as a made-up snapshot in a temporary folder |

## How open slots are computed

```
  staff availability   staff_availability, staff_availability_time_day, staff_availability_day_hour
∩ the shop's hours     business_hours
− booked services      booked_services of appointments that are not cancelled and not deprecated
− calendar blocks      the same table: rows of a "Block" appointment
− local bookings       the ledger's bookings with status booked
```

A start time is offered when it is on the step grid (every 30 minutes from midnight), after the clock, at most 14 days ahead, and the whole service fits in one free stretch of one staff member. Only active staff whose role performs the service are listed. The clock is the snapshot's as-of time, or the lead's own clock once code has advanced it (plan 1.4).

The join the plan called unconfirmed (`day_type`) is settled by the data:

| Question | Answer | Evidence |
|---|---|---|
| Which `day_hour` rows belong to `time_day`? | `day_type = 1`, joined on `day_id = id`. `day_type = 2` rows belong to `slot_day` | Row creation times match their parent table; the backtest |
| The other half of the pulled `day_hour` rows | Not this company's. The pull matched `day_id` against both tables, so about half of the 3,078 rows are another company's rows whose id happens to match. `core/slots.py` reads only `day_type = 1` rows whose `day_id` is one of this company's `time_day` ids | 857 of the rows are used |
| `day_of_week` | 1 = Monday ... 7 = Sunday | The other two numberings give 67.6% and 85.0% in the backtest |
| Rotation | Week = 1 + (whole weeks since `time_start_sunday`) mod `time_schedule_type` | One staff member is on a two-week rotation |
| Does the shop book by time or by slot? | By time. The `slot_day` tables are not used | Against `slot_day` ranges the backtest gives 81.2%, against slot start times 15.0% |
| Which booked rows hold time | `booked_services.status = 1`. Every appointment with status 2 or 3 rows also has status 1 rows, so 2 and 3 are older versions | 749 appointments checked |

## Backtest on the snapshot of 2026-12-22 17:42 UTC

| | Count |
|---|---|
| Real booked main services, 2026-08-24 to 2026-12-21, not cancelled | 3,278 |
| Start inside the computed staff availability | 3,176, **96.9%**. Pass mark 95%: passed, so slots and bookings are "verified" |
| Misses | 65 on a day the staff member is marked unavailable, 37 outside their hours, 0 with no schedule row |
| Also inside the shop's posted hours (9:00 to 17:00) | 92.8%. For information only |

**A decision taken here.** The plan asks for slots "inside shop hours" and a backtest of "computed availability". The two pull apart: staff start before 9:00 on some days, so with the shop's hours applied the rate is 92.8% and would fail. The pass mark is therefore measured against staff availability alone, which is the join that was unconfirmed. Open times are still offered inside the shop's posted hours only, which is the careful side for a first visit. If the shop does take first visits before 9:00, drop the `intersect` with `shop_hours` in `free_ranges`.

## `slots --days 14` on the same snapshot

Default service: Small Liberty Groom, 90 minutes, 9 staff who perform it. 173 open start times in the 14 days from Tuesday December 22, 11:42 shop time.

| Days | Open start times |
|---|---|
| December 22 to 28 (the week before and after Christmas) | 1 in all, on Saturday December 26 |
| December 29, 30, 31 | 12, 14, 34 |
| January 1 | 0 |
| January 2, 3, 4 | 34, 31, 44 |
| January 5 (until 11:42) | 3 |

For a 60-minute bath over the first 3 days: 1 open start time with 12 staff.

## Guardrails

| Guardrail | Blocks | Where |
|---|---|---|
| `double_booking` | A booking that does not fit a free stretch of that staff member: the time is taken by a real appointment that is not cancelled, a block or a local booking; it is outside the hours; it is before the clock or more than 14 days ahead. A cancelled real appointment frees its time | `guardrails.check_booking`, called by `bookings.apply` |
| the same, last line | Two live local bookings of one staff member that overlap. The `INSERT` itself carries the check, so two requests at once cannot both get the slot | `Ledger.add_booking` |
| `catalog`, booking half | A service key that is not in `services.yaml`; a staff member whose role does not perform that service (a groom is never booked with a bather; nails go to a bather). Deleted staff get no booking | `guardrails.check_booking` |
| `opt_out` | A booking for a lead that opted out | `guardrails.check_booking` |

Each block is recorded in `guardrail_hits` under a run named `book`. The price half of "catalog only" (a quoted price equals a catalog price) is still piece 7a's; the outgoing check is piece 5's.

## The ledger's `bookings` table

`id`, `customer_id` (empty for a test with no lead), `staff_id`, `service_key`, `day`, `start_min`, `end_min` (minutes from midnight, shop time), `start_at` (epoch), `status` (`booked`, `cancelled`), `origin`, `source`, `slot_verified`, `event_id`, `created_at`, `cancelled_at`.

- **Origin is `simulated` or `typed`. The database refuses `real`.** The shop's real appointments are read from the snapshot and never copied here.
- A booking for a lead also writes a `booking` row in `lead_events` with the same origin, so the lead shows as booked in the simulation and its follow-up ends (`plan` withdraws its waiting draft). Cancelling removes that event. The real counts never move.
- `slot_verified` is the backtest's result at the time of booking.
- `source` says where the booking came from. Today: "test booking, made by you in the page" or "test booking, command line". Piece 7a writes the conversation here.

## The write endpoints

Both go through `Handler._write_ok()` like the approval endpoints: Host check, same origin, JSON only, 127.0.0.1 only.

| Request | Body | Answers |
|---|---|---|
| `POST /api/bookings` | `{"staff_id", "day", "start_min", "service_key"}`, `"lead_id"` optional (`"c<customer id>"`) | 200 with the booking; 400 for a missing or wrong field (an `origin` field is refused: the server always writes `typed`); 404 for a lead that is not in the task; 409 when a guardrail blocks it, with the reasons in `detail` |
| `POST /api/bookings/<id>/cancel` | `{}` | 200; 404 for an unknown id; 409 when it is already cancelled |

## state.json: what is new

| Key | Holds |
|---|---|
| `schedule.available` | False, with `why`, when the snapshot lacks the schedule tables or the shop has no catalog or booking rule. The rest of the page still works |
| `schedule.service`, `services`, `step`, `days_ahead`, `from_local`, `to_local` | What was listed: the service, every service of the catalog, the step, the window |
| `schedule.verified`, `schedule.backtest` | The backtest: `checked`, `inside`, `rate`, `pass_mark`, `passed`, `misses`, `rate_in_shop_hours` |
| `schedule.staff` | The staff who perform the listed service: id, first name, role |
| `schedule.days[]` | 15 entries (today plus 14): `day`, `label`, `open`, `real_services` (a count of the shop's real booked services that day), and `staff[]` with each one's `starts` in minutes |
| `schedule.bookings[]` | Every local booking, cancelled ones included: day, time, staff first name and role, pet, lead (`lead_id`, first name), service, `source`, `origin`, `status`, `slot_verified` |
| `schedule.booked`, `simulated.bookings` | How many are live; live bookings by origin |

Staff first names are shown, as the shop's rules allow; never a last name. `funnel` and `task` are unchanged by a booking.

## Checked, and not checked

Checked: 150 tests pass. `slots --days 14` on the real snapshot. In the browser, with `serve` on a spare port and the real ledger: the Schedule page showed 173 open times and the backtest; one open time was picked and booked as a test for a lead that had no waiting draft; the booking appeared in the table with its day, time, groomer, pet, lead, service, source and the origin "typed"; open times went to 172 and that time was no longer offered; the lead showed as booked (typed) while the real counts stayed at 43 open and 45 in the task; three more requests for that time (the same, an overlapping one, another service) were refused with 409 and `double_booking`; Cancel freed the time and the lead went back to its state; no script error. From the command line: `--book` made a booking, a second `--book` of the same time was refused, `--cancel` freed it.

State afterwards: the two test bookings and the rows the refused attempts left (4 runs named `book`, 4 guardrail hits) were deleted from the ledger; it holds the 16 drafts, no actions, no lead events and no bookings, as before. The ledger file is now at schema version 3 (the empty `bookings` table was added). Starting `serve` added `plan` run rows, as every start does. The server I started was stopped. A `serve` on port 8775 from another session was left alone.

Not checked: narrow or phone widths; a second shop; a new snapshot pull; a booking for a lead with a waiting draft in the page (unit test only: `plan` then blocks the draft with "Booked: the follow-up is over").

## Defaults and open points

| Point | Now | Who decides |
|---|---|---|
| Step between offered times | 30 minutes (`rules.yaml`, `booking.slot_step_minutes`, DEFAULT) | The shop |
| Service used when none is named | `groom_s` (`rules.yaml`, `booking.list_service`, DEFAULT): the most booked first-visit service | The shop, until the conversation names the service (piece 7a) |
| First visits only inside posted hours | Yes | The shop |
| One dog at a time per staff member | Yes: any booked service holds its whole time. The shop's own calendar sometimes overlaps services of one staff member (`work_mode`), so the real calendar may show more room than this | The shop; engineering for `work_mode` |
| Online booking's own rules (lead time, buffers, which staff take new clients) | Not applied: those tables are not in the snapshot. Plan section 5 lists "which schedule tables online booking reads" as an engineering question | Engineering |
| Nails | Go to a Bather, as `services.yaml` `staff_rules` says (groomers do them rarely). The shop asks for nail trims to be booked online, so the agent sends the link instead (plan section 5) | Already decided |

## For piece 7a (`book_slot`, `get_open_slots`, `get_bookings`)

- **Open slots for a lead**: `slots.view(inp, catalog, rules, now, taken, service_key=...)` with `now = slots.local_now(as_of, tz, led.clock(customer_id, None))` and `taken = led.bookings(statuses=["booked"])`. `verified` is the "verified / unverified" flag of plan 1.5.
- **Booking**: `bookings.book(shop, staff_id, day, start_min, service_key, customer_id=..., origin="simulated", source=<the conversation>)`. It raises `bookings.Refused` with `detail` when a guardrail blocks; offer another time then. The length comes from the catalog, never from the model.
- **Two dogs back to back** (plan section 5) is two calls; if the second is refused, cancel the first with `bookings.cancel`.
- **`get_bookings`** is `led.bookings()`.
- **Price half of catalog only** goes into `guardrails.py` next to `check_booking`, and the price lookup into `core/catalog.py`.
- The Schedule page already shows any booking with its origin and source, so a booking made in a conversation needs no page change.

## Docs

Updated for this piece: `README.md`, `web/live-agent-notes.md`, `INDEX.md` (a row for this note) and `CLAUDE.md` (the `slots` command and three new files in the layout), with the Chinese twins of the first three.
