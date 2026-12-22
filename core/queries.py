"""Every query the snapshot runs, in one place.

Rules for a query:
- It filters on `{company_id}` or `{business_id}`. The wrapper fills them from the shop config.
- `key` is a unique integer column of the result; paging and the uniqueness check use it.
- Columns are listed by name. Columns we do not need (avatars, addresses, card ids) are left out.
- `ints` / `reals` name the columns stored as numbers; everything else is stored as text.
- `date_col` + `date_kind` (ts | date | epoch_s) give the date range recorded per table.

Source facts and oddities per table: docs/nick-data-inventory.md.
"""
from dataclasses import dataclass

DBT = "dbt_dw"


@dataclass(frozen=True)
class Query:
    name: str
    group: str
    sql: str
    key: str
    ints: str = ""
    reals: str = ""
    date_col: str | None = None
    date_kind: str = "ts"
    page_size: int = 50000
    note: str = ""


QUERIES = [
    # ---- 1. shop basics -------------------------------------------------------------------
    Query("business", "shop", """
        SELECT business_id, business_name, company_id, company_name, account_id, country, currency_code,
               company_timezone_name, business_timezone_name, business_address_city, business_address_state,
               business_address_zipcode, company_plan_type, business_is_moego_pay, business_google_reserve,
               company_create_time, business_create_time
        FROM dim_10mins.dim_company_business_hf WHERE company_id = {company_id}""",
          key="business_id", ints="business_id company_id account_id business_is_moego_pay",
          date_col="business_create_time"),
    Query("business_hours", "shop", """
        SELECT id, business_id, time_data, create_time, update_time
        FROM ods_10mins.ods_mysql_moe_business_db_moe_business_working_hour_hf WHERE company_id = {company_id}""",
          key="id", ints="id business_id", date_col="update_time",
          note="time_data is JSON: minutes from midnight per weekday"),
    Query("staff", "shop", """
        SELECT staff_id, first_name, last_name, status, status_name, role_id, role_name, employee_category,
               business_id, is_working_all_locations, staff_created_at_utc
        FROM dim_10mins.dim_company_staff_hf WHERE company_id = {company_id}""",
          key="staff_id", ints="staff_id status role_id is_working_all_locations", date_col="staff_created_at_utc",
          note="filter status_name = 'Active'"),
    Query("services", "shop", """
        SELECT grooming_service_id, grooming_service_name, description, type, type_name, service_item_type,
               service_item_type_name, price, duration, status, status_name, create_time, update_time
        FROM dim_10mins.dim_company_service_hf WHERE company_id = {company_id}""",
          key="grooming_service_id", ints="grooming_service_id type service_item_type duration status",
          reals="price", date_col="create_time"),

    # ---- 2. customers, contact flags, pets -----------------------------------------------------
    Query("customers", "customers", """
        SELECT customer_id, first_name, last_name, is_deleted, is_active, is_block_message, is_block_online_booking,
               send_auto_email, send_auto_message, preferred_groomer_id, preferred_frequency_day,
               preferred_frequency_type, last_service_time, source, preferred_day, preferred_time,
               utc_create_time, utc_update_time, status, client_created_from, referral_source, business_id,
               city, state, zipcode, profile_email, is_service_email_notification_enabled,
               is_service_sms_notification_enabled, is_service_call_notification_enabled,
               is_mkt_email_notification_enabled, is_mkt_sms_notification_enabled, customer_type,
               convert_to_customer_id, resolved_customer_id
        FROM dim_10mins.dim_company_customer_hf WHERE company_id = {company_id}""",
          key="customer_id",
          ints="customer_id is_deleted is_active is_block_message is_block_online_booking send_auto_email "
               "send_auto_message preferred_groomer_id preferred_frequency_day business_id "
               "is_service_email_notification_enabled is_service_sms_notification_enabled "
               "is_service_call_notification_enabled is_mkt_email_notification_enabled "
               "is_mkt_sms_notification_enabled convert_to_customer_id resolved_customer_id",
          date_col="utc_create_time",
          note="no phone here (see contacts); preferred_frequency_day is a default, ignore it"),
    Query("contacts", "customers", """
        SELECT id, customer_id, given_name, family_name, email, phone, state, title,
               CASE WHEN is_self THEN 1 ELSE 0 END AS is_self, deleted_time, created_time, updated_time
        FROM ods_10mins.ods_pg_moego_customer_db_contact_hi WHERE organization_id = {company_id}""",
          key="id", ints="id customer_id is_self", date_col="created_time",
          note="phones live here"),
    Query("notification_configs", "customers", """
        SELECT CAST(id AS bigint) AS id, CAST(customer_id AS bigint) AS customer_id, service_related_channels,
               marketing_campaigns_channels, branded_app_enabled, created_at, updated_at, deleted_at,
               is_agreed_marketing_policy, is_consented, consent_scene, CAST(consenter_id AS bigint) AS consenter_id
        FROM ods_10mins.ods_mysql_moe_message_db_customer_notification_configs_hf WHERE company_id = {company_id}""",
          key="id", ints="id customer_id branded_app_enabled created_at updated_at deleted_at "
                         "is_agreed_marketing_policy is_consented consenter_id",
          date_col="updated_at", date_kind="epoch_s",
          note="is_consented = explicit consent tier"),
    Query("business_customers", "customers", """
        SELECT id AS customer_id, is_unsubscribed, is_block_message, is_block_online_booking, inactive, status,
               type, life_cycle, action_state, is_recurring, send_auto_email, send_auto_message,
               create_time, update_time
        FROM ods_10mins.ods_mysql_moe_customer_db_moe_business_customer_hi WHERE company_id = {company_id}""",
          key="customer_id", ints="customer_id is_unsubscribed is_block_message is_block_online_booking inactive "
                                  "status is_recurring send_auto_email send_auto_message create_time update_time",
          date_col="update_time", date_kind="epoch_s",
          note="source of is_unsubscribed; has no lead rows"),
    Query("pets", "customers", """
        SELECT id, customer_id, pet_name, pet_type_id, pet_type, breed, breed_mix, birthday, gender, hair_length,
               behavior, weight, fixed, status, life_status, last_visit, last_service_ids, last_addons_ids,
               health_issues, evaluation_status, utc_create_time, utc_update_time
        FROM dim_10mins.dim_company_pet_hf WHERE company_id = {company_id}""",
          key="id", ints="id customer_id pet_type_id breed_mix gender status life_status evaluation_status",
          date_col="utc_create_time",
          note="id is the pet id (the source column pet_id is not, and is not pulled)"),

    # ---- 3. appointments ---------------------------------------------------------------------
    Query("appointments", "appointments", """
        SELECT appointment_id, business_id, customer_id, appointment_date, appointment_end_date,
               appointment_start_time, appointment_end_time, is_waiting_list, utc_confirmed_time,
               utc_check_in_time, utc_check_out_time, utc_canceled_time, status, status_name, is_block,
               is_block_name, book_online_status, book_online_status_name, repeat_id, is_paid, is_paid_name,
               no_show, no_show_name, created_by_id, is_deprecate, is_deprecate_name, utc_create_time,
               utc_update_time, source, service_type_include, is_online_booking, no_show_by, utc_delete_time
        FROM dwd_10mins.dwd_fact_trans_moe_grooming_appointment_all_hi WHERE company_id = {company_id}""",
          key="appointment_id",
          ints="appointment_id business_id customer_id appointment_start_time appointment_end_time is_waiting_list "
               "status is_block book_online_status repeat_id is_paid no_show created_by_id is_deprecate source "
               "service_type_include is_online_booking no_show_by",
          date_col="appointment_date",
          note="real appointments: is_block_name = 'Appointment' and is_deprecate_name = 'No deprecate'"),
    Query("appointment_pet_services", "appointments", """
        SELECT pet_detail_id, appointment_id, pet_id, customer_id, appointment_date, appointment_end_date,
               appt_status, appt_status_name, appt_is_block, appt_book_online_status, appt_is_deprecate,
               appt_is_waiting_list, appt_no_show, appt_source, appt_utc_create_time, appt_utc_check_out_time,
               pet_detail_status, pet_detail_status_name, service_id, service_item_type, service_item_type_name,
               pet_detail_staff_id, pet_detail_service_price, pet_detail_total_price, pet_detail_quantity
        FROM dwd_1hour.dwd_appt_pet_slim_hi WHERE company_id = {company_id}""",
          key="pet_detail_id",
          ints="pet_detail_id appointment_id pet_id customer_id appt_status appt_is_block appt_book_online_status "
               "appt_is_deprecate appt_is_waiting_list appt_no_show appt_source pet_detail_status service_id "
               "service_item_type pet_detail_staff_id pet_detail_quantity",
          reals="pet_detail_service_price pet_detail_total_price", date_col="appointment_date",
          note="one row per pet per service; filter pet_detail_status_name = 'Normal' and appt_is_block = 2"),

    # ---- 4. leads and abandoned online bookings ---------------------------------------------------
    Query("lead_attribution", "leads", """
        SELECT customer_id, business_id, customer_type, utc_create_time, is_lead_enabled_company, capture_channel,
               referral_source, source_group, source_detail, dashboard_channel, utm_source, utm_medium,
               utm_campaign, attribution_method
        FROM dws_daily.dws_customer_lead_attribution_di WHERE company_id = {company_id}""",
          key="customer_id", ints="customer_id business_id is_lead_enabled_company", date_col="utc_create_time"),
    Query("intake_forms", "leads", """
        SELECT id, form_id, customer_id, customer_data, pet_datas, is_read, is_delete, is_create,
               create_time, update_time
        FROM ods_10mins.ods_mysql_moe_customer_db_moe_intake_form_save_hi WHERE company_id = {company_id}""",
          key="id", ints="id form_id customer_id is_read is_delete is_create create_time update_time",
          date_col="create_time", date_kind="epoch_s", page_size=5000,
          note="customer_id is never filled; link by customer_data JSON or create time"),
    Query("booking_requests", "leads", """
        SELECT id, business_id, customer_id, appointment_id, start_date, start_time, end_date, end_time, status,
               is_prepaid, source_platform, service_type_include, payment_status, source, source_id,
               created_at, updated_at, deleted_at
        FROM ods_10mins.ods_pg_moego_online_booking_db_booking_request_hf WHERE company_id = {company_id}""",
          key="id", ints="id business_id customer_id appointment_id start_time end_time status "
                         "service_type_include payment_status source source_id",
          date_col="created_at", note="status code meanings are not confirmed"),
    Query("abandoned_bookings", "leads", """
        SELECT id, business_id, booking_flow_id, customer_id, phone_number, first_name, last_name, email, referer,
               preferred_groomer_id, abandon_step, abandon_time, abandon_status, last_texted_time,
               last_emailed_time, recovery_type, recovery_time, staff_id, appointment_id, lead_type,
               appointment_date, appointment_start_time, is_deleted, delete_type, create_time, update_time
        FROM ods_10mins.ods_mysql_moe_grooming_db_moe_book_online_abandon_record_hi
        WHERE company_id = {company_id}""",
          key="id", ints="id business_id customer_id preferred_groomer_id abandon_time last_texted_time "
                         "last_emailed_time recovery_type recovery_time staff_id appointment_id "
                         "appointment_start_time is_deleted delete_type",
          date_col="create_time", note="do not filter on is_deleted (set on almost every row)"),

    # ---- 5. schedule tables, for slot computing (piece 4) ------------------------------------------
    Query("staff_working_hours_legacy", "schedule", """
        SELECT id, business_id, staff_id, schedule_type, start_date, end_date, first_week, second_week,
               third_week, forth_week, create_time, update_time
        FROM mysql_prod.moe_business.moe_staff_working_hour WHERE company_id = {company_id}""",
          key="id", ints="id business_id staff_id schedule_type", date_col="update_time",
          note="older schedule; includes deleted staff"),
    Query("staff_override_dates_legacy", "schedule", """
        SELECT id, business_id, staff_id, override_date, create_time, update_time
        FROM mysql_prod.moe_business.moe_staff_override_date WHERE company_id = {company_id}""",
          key="id", ints="id business_id staff_id", date_col="override_date", date_kind="date",
          note="looks retired: nothing in the future"),
    Query("staff_availability", "schedule", """
        SELECT id, business_id, staff_id, slot_schedule_type, slot_start_sunday, time_schedule_type,
               time_start_sunday, created_at, updated_at
        FROM mysql_prod.moe_business.staff_availability WHERE company_id = {company_id}""",
          key="id", ints="id business_id staff_id slot_schedule_type time_schedule_type", date_col="updated_at"),
    Query("staff_availability_time_day", "schedule", """
        SELECT id, business_id, staff_id, override_date, is_available, schedule_type, day_of_week, note,
               limit_ids, created_at, updated_at
        FROM mysql_prod.moe_business.staff_availability_time_day WHERE company_id = {company_id}""",
          key="id", ints="id business_id staff_id is_available schedule_type day_of_week",
          date_col="override_date", date_kind="date"),
    Query("staff_availability_slot_day", "schedule", """
        SELECT id, business_id, staff_id, override_date, is_available, schedule_type, day_of_week, start_time,
               end_time, capacity, point, note, limit_ids, point_limit_ids, created_at, updated_at
        FROM mysql_prod.moe_business.staff_availability_slot_day WHERE company_id = {company_id}""",
          key="id", ints="id business_id staff_id is_available schedule_type day_of_week start_time end_time "
                         "capacity point",
          date_col="override_date", date_kind="date"),
    Query("staff_availability_day_hour", "schedule", """
        SELECT h.id, h.day_type, h.day_id, h.start_time, h.end_time, h.capacity, h.point, h.note,
               CASE WHEN t.id IS NOT NULL THEN 1 ELSE 0 END AS in_time_day,
               CASE WHEN s.id IS NOT NULL THEN 1 ELSE 0 END AS in_slot_day, h.created_at, h.updated_at
        FROM mysql_prod.moe_business.staff_availability_day_hour h
        LEFT JOIN (SELECT id FROM mysql_prod.moe_business.staff_availability_time_day
                   WHERE company_id = {company_id}) t ON t.id = h.day_id
        LEFT JOIN (SELECT id FROM mysql_prod.moe_business.staff_availability_slot_day
                   WHERE company_id = {company_id}) s ON s.id = h.day_id
        WHERE t.id IS NOT NULL OR s.id IS NOT NULL""",
          key="id", ints="id day_type day_id start_time end_time capacity point in_time_day in_slot_day",
          date_col="updated_at",
          note="the source has no company column: a row is pulled when day_id matches one of this company's "
               "time_day or slot_day ids. Which table a row belongs to depends on day_type (unconfirmed), so "
               "some rows may belong to another company; in_time_day / in_slot_day say which ids matched"),
    Query("booked_services", "schedule", """
        SELECT d.id, d.grooming_id AS appointment_id, d.pet_id, d.staff_id, d.service_id, d.service_type,
               d.service_item_type, d.service_time, d.service_price, d.start_time, d.end_time, d.status,
               d.start_date, d.end_date, d.work_mode, d.update_time, a.appointment_date
        FROM ods_10mins.ods_mysql_moe_grooming_db_moe_grooming_pet_detail_hi d
        JOIN dwd_10mins.dwd_fact_trans_moe_grooming_appointment_all_hi a ON a.appointment_id = d.grooming_id
        WHERE a.company_id = {company_id} AND a.appointment_date >= dateadd(day, -120, current_date)""",
          key="id", ints="id appointment_id pet_id staff_id service_id service_type service_item_type service_time "
                         "start_time end_time status work_mode update_time",
          reals="service_price", date_col="appointment_date",
          note="start time and duration per booked service; last 120 days and all future only"),

    # ---- 6. message history ------------------------------------------------------------------
    Query("messages", "messages", """
        SELECT id, customer_id, staff_id, target_type, target_id, type, method, source, message_type, status,
               is_successed, error_code, num_segments, unconfirm_apptid, create_time, delete_time, message_text
        FROM ods_10mins.ods_mysql_moe_message_db_moe_business_message_detail_hi WHERE company_id = {company_id}""",
          key="id", ints="id customer_id staff_id target_type target_id type method source message_type status "
                         "is_successed error_code num_segments unconfirm_apptid create_time delete_time",
          date_col="create_time", date_kind="epoch_s", page_size=25000,
          note="inferred, not confirmed: type 1 outbound / 2 inbound, method 1 SMS / 2 email"),
    Query("calls", "messages", """
        SELECT id, customer_id, business_id, duration, call_duration, call_handle_type, status, last_call_status,
               CAST(create_time AS bigint) AS create_time, is_deleted
        FROM mysql_prod.moe_message.moe_business_call_detail WHERE company_id = {company_id}""",
          key="id", ints="id customer_id business_id duration call_duration call_handle_type status create_time "
                         "is_deleted",
          date_col="create_time", date_kind="epoch_s"),
    Query("message_threads", "messages", """
        SELECT id, business_id, staff_id, customer_id, last_message_time, unread_count, status, open_status,
               block_time, create_time, update_time, delete_time
        FROM (SELECT t.*, row_number() OVER (PARTITION BY t.id ORDER BY t.update_time DESC) AS rn
              FROM mysql_prod.moe_message.moe_business_message_thread t WHERE t.company_id = {company_id}) d
        WHERE d.rn = 1""",
          key="id", ints="id business_id staff_id customer_id last_message_time unread_count status open_status "
                         "block_time create_time update_time delete_time",
          date_col="update_time", date_kind="epoch_s",
          note="the source repeats some thread ids; the newest row per id is kept"),
    Query("marketing_emails", "messages", """
        SELECT CAST(id AS bigint) AS id, subject, client_filter, recipient_count, delivered_count, opened_count,
               clicked_count, replied_count, status, sent_at, create_time, lifecycle
        FROM mysql_prod.moe_message.moe_marketing_email_detail WHERE company_id = {company_id}""",
          key="id", ints="id recipient_count delivered_count opened_count clicked_count replied_count status "
                         "sent_at create_time lifecycle",
          date_col="create_time", date_kind="epoch_s", note="campaign level only"),

    # ---- 7. orders and payments ---------------------------------------------------------------
    Query("orders", "money", """
        SELECT order_id, business_id, order_status, order_status_name, payment_status, fulfillment_status,
               source_type, source_id, customer_id, tips_amount, tax_amount, discount_amount, extra_fee_amount,
               sub_total_amount, total_amount, paid_amount, remain_amount, refunded_amount, deposit_amount,
               order_type, order_ref_id, utc_create_time, utc_update_time, complete_time
        FROM dwd_10mins.dwd_fact_trans_order_hi WHERE company_id = {company_id}""",
          key="order_id", ints="order_id business_id order_status source_id customer_id order_ref_id",
          reals="tips_amount tax_amount discount_amount extra_fee_amount sub_total_amount total_amount paid_amount "
                "remain_amount refunded_amount deposit_amount",
          date_col="utc_create_time", note="source_id is the appointment id; payment_status is mixed case"),
    Query("payments", "money", """
        SELECT payment_id, order_id, transaction_id, business_id, customer_id, creator_type, staff_id, amount,
               currency, status, processing_fee, convenience_fee, paid_by, vendor, is_deposit, is_prepayment,
               payment_method, utc_create_time, utc_update_time
        FROM dwd_10mins.dwd_fact_trans_payment_all_hi WHERE company_id = {company_id}""",
          key="payment_id", ints="payment_id order_id transaction_id business_id customer_id staff_id status "
                                 "is_deposit is_prepayment",
          reals="amount processing_fee convenience_fee", date_col="utc_create_time"),
    Query("refunds", "money", """
        SELECT refund_id, order_id, business_id, customer_id, creator_type, staff_id, amount, status,
               origin_payment_id, refund_order_payment_id, utc_create_time, utc_update_time, utc_issue_time
        FROM dwd_10mins.dwd_fact_trans_refund_all_hi WHERE company_id = {company_id}""",
          key="refund_id", ints="refund_id order_id business_id customer_id staff_id status origin_payment_id "
                                "refund_order_payment_id",
          reals="amount", date_col="utc_create_time"),
]

BY_NAME = {q.name: q for q in QUERIES}
