# Piece 1 hand-over: data layer and lead monitor (2026-12-22)

Read this when you work on the snapshot, `check` or the lead monitor (piece 1), or need the data traps piece 1 found: consent columns, message codes, tables not to rely on.

Built against the plan as it stood at about 13:00 on 2026-12-22 (9 pieces, new-lead scope, hand-run pull, sections 1.7 to 1.9 present). Code: `growth-agent-runtime/`. Counts only below.

## Commands (from growth-agent-runtime/)
- `.venv/bin/python -m runtime snapshot` (hand-run pull, about 25 min; `--resume`, `--only a,b`, `--list`)
- `.venv/bin/python -m runtime check`
- `.venv/bin/python -m runtime leads --monitor` (`--all`, `--quiet`); writes `data/liberty-dog-spa/leads.json`
- `.venv/bin/python -m unittest discover -s tests` (19 tests)

## Results on the snapshot pulled 2026-12-22 17:43 to 18:10 UTC
- check: 14 MATCH, 10 DRIFT, 1 EXPLAINED (message_threads: source repeats 47 ids), 0 DIFFERENT.
- Demo reconciliation, leads created 2026-10-19 to 2026-12-13 (Chicago time): 224 leads, 127 booked, 97 not booked. Same as the demo.
  How: lead = non-deleted record with client_created_from in (ob, if, call, text), any current type; booked = any appointment row for that customer_id with is_block_name = 'Appointment' and is_deprecate_name = 'No deprecate', any status (cancelled counts, as in the demo). A plain join on customer_id works; no merge through convert_to_customer_id was needed.
- Funnel since 2026-07-17: 581 leads, 346 booked (60%), 235 not booked; 10 deleted left out.
- Not booked, by state: not contacted 133, contacted no reply 72, replied not booked 30.
- Worked on (last 30 days, ob or if, not skipped): 45 (16 / 22 / 7). Of these, 24 can be texted (all "explicit"), 21 cannot.
- Messages: 245,338 rows, every customer, both directions, with text, 2024-01 to pull time. 438 of 581 leads have at least one message since they were created; 149 wrote something. 3,228 customers have at least one inbound message, so a 200-thread sample is available.

## For the next pieces
- Read only `data/liberty-dog-spa/snapshot.sqlite` and `leads.json`. `_snapshot_meta` has per-table counts, date range, pulled-at time and a filter note.
- `leads.json`: funnel (by week, by source, by state), open-lead summaries, one entry per lead (booked too) keyed by customer_id. No names, phones or emails: join `customers`, `contacts`, `pets` locally when the page needs them.
- States: `classify(events)` in `core/leads.py`; six states exist; the conversation log plugs in through `build(shop, extra_events=...)`.
- snapshot.sqlite is replaced whole on every pull: keep ledger, conversation log and simulated bookings in other files.
- NULL and empty string are both NULL (rsq.sh cannot tell them apart).
- Consent: `notification_configs.marketing_campaigns_channels` is a JSON list of COMPLIANCE_CHANNEL_SMS / COMPLIANCE_CHANNEL_EMAIL. Among open leads there is no "flag only" case: every lead with the SMS channel also has is_consented = 1. `deleted_at` is 0 on 625 rows and NULL on 6,575; its meaning is unknown, so no row is filtered on it.
- `business_customers` (source of is_unsubscribed) was last updated 2025-12-02 and has no lead rows: do not rely on it for leads.
- Message codes used (inferred): inbound type 2; staff-written text type 1, method 1, source 4, target_type 1; automatic booking-recovery text target_type 152.
- "Service asked for" is not in the snapshot: the abandoned-booking table has the step where the lead left, not the service. The demo export had it from another source; a later piece must find it.
- staff_availability_day_hour has no company column; rows are pulled when day_id matches this company's time_day or slot_day ids (flags in_time_day / in_slot_day). day_type is still unconfirmed.
- `growth-agent-runtime/CLAUDE.md` was brought in line with the settled plan after the user approved it (2026-12-22).
