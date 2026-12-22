# Nick's shop: what we can see in Redshift

Read this when you need to know which Redshift tables and columns hold the shop's data, how many rows to expect, or what is still unconfirmed with engineering, for example before you add a snapshot query or read a `check` result.

Pulled 2026-12-22 with `tools/rsq.sh` (read-only). Every number comes from a query run that day. No customer rows are stored here. Production data: do not publish.

## The account

`account_email = 'splashhandcarwash15@gmail.com'` matches exactly one row in `dim_10mins.dim_company_business_hf`.

| Field | Value |
|---|---|
| Company | Liberty Dog Spa, `company_id = 114938`, `account_id = 10691684` |
| Businesses | 1: `business_id = 115387`, Libertyville, Illinois. Salon (not mobile), timezone America/Chicago |
| On MoeGo since | 2024-01-08. Plan 3.0 Ultimate. MoeGo Pay on. Reserve with Google connected |
| History before 2024 | Imported from the previous system: appointments back to 2017-11, customers back to 2017-10 |

Filter by `company_id = 114938` (or `business_id = 115387` where a table has no company column).

## 1. Shop basics

| Table | Key columns | Rows for Nick | Dates | Gaps and oddities |
|---|---|---|---|---|
| `dim_10mins.dim_company_business_hf` | ids, timezone, address, plan | 1 | created 2024-01-08 | none |
| `dim_10mins.dim_company_staff_hf` | `staff_id`, `status_name`, `role_name` | 40: 14 active (9 groomers, 3 bathers, 1 admin, 1 owner), 26 deleted | 2024-01-08 to 2026-11-14 | high turnover; filter on `status_name = 'Active'` |
| `dim_10mins.dim_company_service_hf` | `grooming_service_name`, `type_name`, `price`, `duration`, `status_name` | 292: 12 active services ($20 to $180, 20 to 180 min), 16 active add-ons (-$25 to $40), 253 inactive, 11 deleted | 2024-01-08 to 2026-05-06 | 238 inactive services are import leftovers; one add-on has a negative price (a discount) |

## 2. Customers and pets

| Table | Key columns | Rows for Nick | Dates | Gaps and oddities |
|---|---|---|---|---|
| `dim_10mins.dim_company_customer_hf` | `customer_id`, `customer_type`, `client_created_from`, `last_service_time`, notification flags, `preferred_frequency_day` | 7,695 (153 deleted). Live: 7,124 customers, 418 leads | created 2017-10-30 to 2026-12-21 | no phone column; email on only 1,457; `preferred_frequency_day` is the default 56 days for 7,527 of 7,542 live rows, so it is useless for cadence; preferred groomer on 12 |
| `ods_10mins.ods_pg_moego_customer_db_contact_hi` | `customer_id`, `phone`, `email`, `is_self`, `state` (filter `organization_id = 114938`) | 8,975 contacts: 8,809 active, 8,763 with a phone, 1,571 with an email | 2024-01-09 to 2026-12-21 | phones live here, not in the dim table. Of live customers 7,078 of 7,124 have a phone; all 418 leads do |
| `dim_10mins.dim_company_pet_hf` | `id` (the pet id), `customer_id`, `pet_type`, `breed`, `weight`, `birthday`, `last_visit`, `status`, `life_status` | 11,087 pets, 7,557 owners; 10,392 are active living dogs | 2024-01-08 to 2026-12-22 | breed 100% filled (849 spellings, needs normalising); weight 8,292; birthday only 271; hair length 163; behaviour 15. The column `pet_id` is not the pet id (93 distinct values); use `id` |

Visited in the last 12 months: 2,141 customers. So about 5,000 customers on file are lapsed or imported and never seen on MoeGo.

## 3. Appointments and visits

| Table | Key columns | Rows for Nick | Dates | Gaps and oddities |
|---|---|---|---|---|
| `dwd_10mins.dwd_fact_trans_moe_grooming_appointment_all_hi` | `appointment_id`, `customer_id`, `appointment_date`, start and end time, `status_name`, `no_show_name`, `is_block_name`, `is_deprecate_name`, `is_online_booking`, `repeat_id` | 67,691 total: 61,516 real appointments, 6,070 calendar blocks, 105 deprecated | 2017-11-02 to 2030-02-09 | always filter `is_block_name = 'Appointment'` and `is_deprecate_name = 'No deprecate'`; 5 rows dated 1970; 40,982 rows were created in 2024 (the import), so `utc_create_time` is wrong for older visits; no-show is `Cancelled` plus `no_show_name = 'No_show_true'` |
| `dwd_1hour.dwd_appt_pet_slim_hi` | one row per pet per service: `pet_id`, `appointment_id`, `service_id`, `pet_detail_staff_id`, `pet_detail_service_price`, `pet_detail_status_name` | 113,327; 82,018 are finished, normal rows covering 8,452 pets | 2017-11-02 to 2030-02-09 | filter `pet_detail_status_name = 'Normal'` (13,700 finished rows are deleted or superseded versions) and `appt_is_block = 2`; staff filled on 70,940 of 82,018; `order_line_item_id` is never filled |

Status mix by year (real appointments):

| Year | Appointments | Finished | Cancelled | No-show | Customers |
|---|---|---|---|---|---|
| 2024 | 9,061 | 7,564 | 1,192 | 126 | 2,263 |
| 2025 | 10,335 | 8,513 | 1,356 | 235 | 2,382 |
| 2026 (to 12-22) | 10,230 | 8,272 | 1,312 | 239 | 2,299 |

Before 2024 almost no cancellations were imported (60 to 170 a year), so cancel and no-show rates are only reliable from 2024.

- Last 12 months: 790 to 910 appointments a month, 670 to 740 finished, 80 to 135 cancelled, 7 to 35 no-shows. About 60% are booked online.
- Per-pet intervals: feasible. 8,463 pets have a finished visit; 5,926 have two or more, 4,794 three or more. Of the 2,745 pets seen in the last 12 months, 2,140 have three or more visits. Median gap is 60 days (middle half: 40 to 92 days).
- Future bookings: 332 live appointments after 2026-12-22 for 229 customers, 82 from repeat series. Only 102 fall in January 2027, so most of next month is still open.

## 4. New leads

| Table | Key columns | Rows for Nick | Dates | Gaps and oddities |
|---|---|---|---|---|
| `dim_10mins.dim_company_customer_hf` with `customer_type = 'LEAD'` | `client_created_from` (ob, if, call, text), `utc_create_time` | 418 live leads: 344 online booking, 71 intake form, 2 call, 1 text | leads exist only from 2026-07-17 | the lead type started in July 2026; earlier new clients were created directly as customers. Now about 60 to 90 new leads a month |
| `dws_daily.dws_customer_lead_attribution_di` | `capture_channel`, `source_group`, utm fields | 499 | 2026-07-07 to 2026-12-21 | `source_group` (referral, organic, direct, paid) is filled only until early September 2026; empty for 389 rows |
| `ods_10mins.ods_mysql_moe_customer_db_moe_intake_form_save_hi` | `form_id`, `is_create`, `create_time`, form JSON | 106 | 2026-08-10 to 2026-12-20 | only starts August 2026; `customer_id` is never filled, so linking a form to a customer needs the JSON or the lead's create time |
| `ods_10mins.ods_pg_moego_online_booking_db_booking_request_hf` | `customer_id`, `appointment_id`, `status`, `start_date`, `created_at` | 15,590, all linked to an appointment | 2024-05-02 to 2026-12-22 | 15,503 have status 3 and 70 status 1 (code meanings to confirm; most look auto-accepted); 12 via Reserve with Google |
| `ods_10mins.ods_mysql_moe_grooming_db_moe_book_online_abandon_record_hi` | `customer_id`, `lead_type`, `abandon_step`, `abandon_status`, `recovery_type`, `last_texted_time`, `appointment_id` | 30,334 | 2024-01-11 to 2026-12-22 | 26,388 are existing clients, 3,946 new visitors; 1,075 marked recovered with an appointment; 29,527 rows have `is_deleted = 1`, so do not filter on it; contains phone and name, handle with care |

## 5. Open capacity

| Table | Key columns | Rows for Nick | Dates | Gaps and oddities |
|---|---|---|---|---|
| `ods_10mins.ods_mysql_moe_business_db_moe_business_working_hour_hf` | `time_data` JSON, minutes from midnight per weekday | 1 | updated 2026-08-09 | shop hours 9:00 to 17:00, seven days |
| `mysql_prod.moe_business.moe_staff_working_hour` | `staff_id`, `schedule_type`, `first_week` to `forth_week` JSON | 40 rows, one per staff | updated up to 2026-11-14 | includes deleted staff; 3 staff are on a rotating schedule |
| `mysql_prod.moe_business.staff_availability`, `staff_availability_time_day`, `staff_availability_slot_day`, `staff_availability_day_hour` | per staff: weekday availability, date overrides (`override_date`, `is_available`), hours and capacity | 23 staff; `time_day` has 357 date overrides from 2025-07-30 to 2028-02-03, last edited 2026-12-17 | current | this is the newer, maintained schedule. Hours sit in `day_hour`, joined by `day_id`; that join is not tested yet |
| `mysql_prod.moe_business.moe_staff_override_date` | `staff_id`, `override_date` | 693 | 2024-01-14 to 2026-07-30 | older override table; nothing in the future, so it looks retired |
| Appointment table, `is_block_name = 'Block'` | date, start and end time | 81 future blocks on 50 days | to 2027-08-22 | staff for a block comes from the pet slim table |
| `mysql_prod.moe_grooming.moe_grooming_pet_detail` | `staff_id`, `start_time`, `service_time` per booked service | 2,056 rows for December 2026 | current | staff on all rows, start time on 2,027, duration on 1,460 |

Open slots are not stored anywhere. They must be computed: staff availability, minus booked services, minus blocks. The inputs are all there; the availability join and the online booking rules (`pg_moego_online_booking_prod`) still need a test against what Nick's booking page shows.

## 6. Messages

| Table | Key columns | Rows for Nick | Dates | Gaps and oddities |
|---|---|---|---|---|
| `mysql_prod.moe_message.moe_business_message_detail` (also `ods_10mins.ods_mysql_moe_message_db_moe_business_message_detail_hi`) | `customer_id`, `type` (1 looks outbound, 2 inbound), `method` (1 looks SMS, 2 email), `source`, `is_successed`, `message_text`, `create_time` (epoch seconds) | about 247,000: about 163,000 SMS out, 28,500 SMS in, 55,000 email out | 2024-01-08 to 2026-12-22 | code meanings are inferred from volumes and need confirming, `source` above all (0, 1, 4, 5, 9 seen): it should tell manual from automatic sends; about 4,400 failed sends |
| `mysql_prod.moe_message.moe_business_call_detail` | `customer_id`, `duration`, `last_call_status`, `create_time` | 846 | 2024-01-13 to 2026-12-21 | almost all matched to a customer; direction not clear from the columns |
| `mysql_prod.moe_message.moe_marketing_email_detail` | `subject`, `client_filter`, recipient, delivered, opened and clicked counts | 55 campaigns, 65,297 recipients, 63,358 delivered, 31,837 opened | 2024-02-08 to 2026-12-16 | campaign level only, no per-customer result here |
| `mysql_prod.moe_message.moe_business_message_thread` | per-customer thread, unread, `block_time` | 4,413 threads | current | none blocked |
| `ods_10mins.ods_mysql_moe_message_db_customer_notification_configs_hf` | `customer_id`, `service_related_channels`, `marketing_campaigns_channels`, `is_consented`, `consent_scene` | 7,199; 6,575 live | current | marketing SMS allowed for 5,632, marketing email for 5,841; explicit consent recorded for only 1,051 (mostly from the online booking setting) |
| `dim_10mins.dim_company_customer_hf` flags | `is_mkt_sms_notification_enabled`, `is_mkt_email_notification_enabled`, `is_block_message`, `send_auto_message` | 7,695 | current | marketing SMS on for 5,867; 1 customer blocked. Live customers with a phone and marketing SMS on: 5,676; leads: 120 of 418 |
| `ods_10mins.ods_mysql_moe_customer_db_moe_business_customer_hi` | `is_unsubscribed` | 270 unsubscribed of 6,624 | current | this table has no lead rows |
| `mysql_prod.moe_message.moe_message_optout_customer`, `ods_10mins.ods_mysql_moe_message_db_company_compliance_configs_hf` | opt-out list, company compliance settings | 0 and 0 | none | no opt-out rows and no compliance config for this company. Ask engineering where STOP replies are recorded before sending anything |

Volume in the last 12 months: 4,200 to 6,400 SMS out, 730 to 1,080 SMS in and 830 to 3,100 emails out per month.

## 7. Automation

| Table | Rows for Nick | Notes |
|---|---|---|
| `pg_moego_automation_prod.public.workflow` | 0 | 580 companies have workflows; Nick's has none |
| `pg_moego_automation_prod.public.step`, `workflow_record`, `step_record` | 0, 0, 0 | no runs, no step records |

Nick has never used Automation. His automatic messages come from the older reminder and auto-message features, which land in the message table above. There is no workflow baseline to compare with.

## 8. Money

| Table | Key columns | Rows for Nick | Dates | Gaps and oddities |
|---|---|---|---|---|
| `dwd_10mins.dwd_fact_trans_order_hi` | `order_id`, `source_type`, `source_id` (the appointment id), `customer_id`, `total_amount`, `paid_amount`, `tips_amount`, `order_status_name` | 61,958; 53,747 fully paid, $3.72M paid | created 2024-01-08 to 2026-12-22 | every order has `source_id`. All 8,457 finished appointments of the last 12 months join to an order, 8,388 of them paid, $716,595 in total; `payment_status` is mixed case (`PAID`, `unpaid`); tips are almost never recorded ($67 in total) |
| `dwd_10mins.dwd_fact_trans_payment_all_hi` | `payment_id`, `order_id`, `amount`, `payment_method`, `vendor`, `is_deposit`, `status` | 55,655 | 2018-07-26 to 2026-12-22 | since the move to MoeGo nearly all payments are entered as Cash (33,300 rows, $2.38M) or Check; Stripe is used only for $25 online booking deposits (about 1,600 rows). So there is no card data to check the amounts against |
| `dwd_10mins.dwd_fact_trans_refund_all_hi` | refund per payment | 73 | 2024-01-25 to 2026-12-18 | few |
| `dwd_1hour.dwd_appt_pet_slim_hi` | `pet_detail_service_price` | see area 3 | | price per pet per service, if revenue is needed per pet |

Monthly paid revenue on finished appointments, last 12 months: $50,700 to $64,700.

## Is it enough for the five loop steps?

| Step | Verdict | Why |
|---|---|---|
| 1. Monitor | Yes, with one piece to build | Visits, pets due, new leads and abandoned bookings are all there and fresh (10-minute and hourly tables). Open slots must be computed, and that calculation is untested |
| 2. Diagnose and decide | Mostly | Per-pet cadence works from real intervals for about 2,100 active pets. Breed and weight are filled; birthday, coat and behaviour are nearly empty; the stored preferred frequency is a default and must be ignored |
| 3. Write one message per customer | Yes | Pet name, breed, last service, usual groomer, price and the full two-way SMS history are available. The meaning of the message `source` codes needs confirming |
| 4. Send under rules | Read side only, with a consent gap | Marketing flags and phones exist for 5,676 customers. But explicit consent is recorded for only 1,051, the opt-out table is empty, and the company compliance config is missing. Redshift is read-only: sending needs a product channel, not this data |
| 5. Review against similar uncontacted customers | Yes | Every finished visit joins to a paid order through `source_id`, and message history tells who was contacted. Amounts are staff-entered cash, and Nick has no Automation runs, so there is no earlier baseline |

## Open questions for engineering

1. Where are SMS STOP replies and opt-outs stored for a company with no rows in `moe_message_optout_customer`?
2. Code meanings: message `type`, `method`, `source`; booking request `status`; payment `status`.
3. Which staff schedule tables does online booking really read, and how do `staff_availability_*_day` rows join to `staff_availability_day_hour`?
