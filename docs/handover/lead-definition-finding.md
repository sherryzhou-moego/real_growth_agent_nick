# Lead definition (found 2026-12-22 by the plan session)

Read this when you need the history of how "lead" and "booked" were defined and matched to the demo's numbers; the definitions in force are at the top of `growth-agent-runtime/core/leads.py`.

- `customer_type = 'LEAD'` in `dim_10mins.dim_company_customer_hf` holds only leads who have NOT converted. A lead who becomes a client turns into `CUSTOMER`. So the inventory's "60 to 90 new leads a month" undercounts.
- New records per week with `client_created_from in ('ob','if')`, both types together, match the Nick demo's leads-by-week (e.g. week of 2026-11-16: 32 LEAD + 12 CUSTOMER = 44; demo says 44).
- Use: lead = new record created from online booking or intake form, any current type; "booked" from the appointment table. Acceptance test: reproduce the demo's Dec 14 numbers (last 8 full weeks: 224 leads, 127 booked, 97 not booked; `demos/nick/data/facts.md`).
- Plan (rescoped to new-lead follow-up only): `growth-agent-runtime/docs/plan.md`.

## Open: "booked" does not reconcile yet (2026-12-22, plan session)

- Leads in the demo's 8 weeks (2026-10-19 to 2026-12-13, Chicago time, `client_created_from in ('ob','if')`, not deleted): 223 from Redshift vs 224 in the demo. Good.
- Booked: joining to `dwd_fact_trans_moe_grooming_appointment_all_hi` on `customer_id` finds only 66 leads with any appointment (54 with a non-cancelled one). The demo says 127 booked. So about half of the bookings are missed by this join. Not yet explained: check the booking request table and how the demo's `08a_leads.csv` set `booked` (`demos/nick/data/scripts/build_facts.py`).
- Consent: in `customer_notification_configs_hf`, filtering `deleted_at is null` returned no consented rows; without that filter 66 of the 157 no-appointment leads are consented. Check what `deleted_at` holds before using it.
- Last 30 days (to 2026-12-22): 120 leads; 91 with no non-cancelled appointment by the same (undercounting) join; 39 of those have marketing SMS on and are not blocked.

Follow-up: this was resolved later (following merged records gives 127); see `growth-agent-runtime/docs/plan.md` section 3.
