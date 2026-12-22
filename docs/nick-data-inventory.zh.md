# Nick 的店：我们在 Redshift 里能看到什么

什么时候读：需要知道这家店的数据在 Redshift 的哪些表和列里、应该有多少行、哪些还没和工程师确认时读，例如在新增一条快照查询或看 `check` 结果之前。

2026-12-22 用 `tools/rsq.sh` 拉取（只读）。每个数字都来自当天跑过的查询。这里不存任何客户行。这是生产数据，不要发布。

## 账号

`account_email = 'splashhandcarwash15@gmail.com'` 在 `dim_10mins.dim_company_business_hf` 里正好匹配一行。

| 字段 | 值 |
|---|---|
| 公司 | Liberty Dog Spa，`company_id = 114938`，`account_id = 10691684` |
| 门店 | 1 家：`business_id = 115387`，伊利诺伊州 Libertyville。到店美容（不是上门），时区 America/Chicago |
| 开始用 MoeGo | 2024-01-08。套餐 3.0 Ultimate。已开 MoeGo Pay。已接 Reserve with Google |
| 2024 年以前的历史 | 从旧系统导入：预约最早到 2017-11，客户最早到 2017-10 |

查询时用 `company_id = 114938` 过滤（表里没有公司列时用 `business_id = 115387`）。

## 1. 门店基础

| 表 | 关键列 | Nick 的行数 | 日期 | 缺口和异常 |
|---|---|---|---|---|
| `dim_10mins.dim_company_business_hf` | 各种 id、时区、地址、套餐 | 1 | 2024-01-08 创建 | 无 |
| `dim_10mins.dim_company_staff_hf` | `staff_id`、`status_name`、`role_name` | 40：14 人在职（9 个美容师、3 个洗护师、1 个管理员、1 个店主），26 人已删除 | 2024-01-08 到 2026-11-14 | 人员流动大；用 `status_name = 'Active'` 过滤 |
| `dim_10mins.dim_company_service_hf` | `grooming_service_name`、`type_name`、`price`、`duration`、`status_name` | 292：12 个在用服务（$20 到 $180，20 到 180 分钟），16 个在用附加项（-$25 到 $40），253 个停用，11 个已删除 | 2024-01-08 到 2026-05-06 | 238 个停用服务是导入时留下的；有一个附加项价格为负（是折扣） |

## 2. 客户和宠物

| 表 | 关键列 | Nick 的行数 | 日期 | 缺口和异常 |
|---|---|---|---|---|
| `dim_10mins.dim_company_customer_hf` | `customer_id`、`customer_type`、`client_created_from`、`last_service_time`、通知开关、`preferred_frequency_day` | 7,695（153 个已删除）。有效的：7,124 个客户，418 个线索 | 创建时间 2017-10-30 到 2026-12-21 | 没有电话列；只有 1,457 人有邮箱；7,542 个有效行里 7,527 个的 `preferred_frequency_day` 是默认的 56 天，所以算节奏时用不上；只有 12 人填了偏好美容师 |
| `ods_10mins.ods_pg_moego_customer_db_contact_hi` | `customer_id`、`phone`、`email`、`is_self`、`state`（用 `organization_id = 114938` 过滤） | 8,975 个联系人：8,809 个有效，8,763 个有电话，1,571 个有邮箱 | 2024-01-09 到 2026-12-21 | 电话在这张表里，不在维度表里。7,124 个有效客户里 7,078 个有电话；418 个线索全部有电话 |
| `dim_10mins.dim_company_pet_hf` | `id`（宠物 id）、`customer_id`、`pet_type`、`breed`、`weight`、`birthday`、`last_visit`、`status`、`life_status` | 11,087 只宠物，7,557 个主人；其中 10,392 只是有效且在世的狗 | 2024-01-08 到 2026-12-22 | 品种 100% 有值（849 种写法，需要归一）；体重 8,292；生日只有 271；毛长 163；行为 15。`pet_id` 这一列不是宠物 id（只有 93 个不同值），要用 `id` |

过去 12 个月到过店的客户：2,141 个。也就是说，档案里约 5,000 个客户已经流失，或者是导入后从没在 MoeGo 上到过店。

## 3. 预约和到店

| 表 | 关键列 | Nick 的行数 | 日期 | 缺口和异常 |
|---|---|---|---|---|
| `dwd_10mins.dwd_fact_trans_moe_grooming_appointment_all_hi` | `appointment_id`、`customer_id`、`appointment_date`、开始和结束时间、`status_name`、`no_show_name`、`is_block_name`、`is_deprecate_name`、`is_online_booking`、`repeat_id` | 共 67,691：61,516 条真实预约，6,070 条日历 block，105 条已废弃 | 2017-11-02 到 2030-02-09 | 一定要加 `is_block_name = 'Appointment'` 和 `is_deprecate_name = 'No deprecate'`；有 5 行日期是 1970；40,982 行是 2024 年创建的（导入），所以老预约的 `utc_create_time` 不对；爽约是 `Cancelled` 加 `no_show_name = 'No_show_true'` |
| `dwd_1hour.dwd_appt_pet_slim_hi` | 每只宠物每项服务一行：`pet_id`、`appointment_id`、`service_id`、`pet_detail_staff_id`、`pet_detail_service_price`、`pet_detail_status_name` | 113,327；其中 82,018 行是已完成的正常行，覆盖 8,452 只宠物 | 2017-11-02 到 2030-02-09 | 用 `pet_detail_status_name = 'Normal'`（有 13,700 行已完成的记录是被删除或被新版本替换的）和 `appt_is_block = 2` 过滤；82,018 行里 70,940 行有员工；`order_line_item_id` 从来没有值 |

按年的状态分布（真实预约）：

| 年份 | 预约 | 完成 | 取消 | 爽约 | 客户数 |
|---|---|---|---|---|---|
| 2024 | 9,061 | 7,564 | 1,192 | 126 | 2,263 |
| 2025 | 10,335 | 8,513 | 1,356 | 235 | 2,382 |
| 2026（到 12-22） | 10,230 | 8,272 | 1,312 | 239 | 2,299 |

2024 年以前几乎没有导入取消记录（每年 60 到 170 条），所以取消率和爽约率只有 2024 年起的才可靠。

- 过去 12 个月：每月 790 到 910 条预约，完成 670 到 740，取消 80 到 135，爽约 7 到 35。约 60% 是在线预约。
- 每只宠物的到店间隔：可以算。8,463 只宠物有完成的到店；5,926 只有两次以上，4,794 只有三次以上。过去 12 个月到过店的 2,745 只宠物里，2,140 只有三次以上。间隔中位数 60 天（中间一半在 40 到 92 天）。
- 未来预约：2026-12-22 之后有 332 条有效预约，229 个客户，其中 82 条来自重复预约。2027 年 1 月只有 102 条，所以下个月大部分时间还空着。

## 4. 新线索

| 表 | 关键列 | Nick 的行数 | 日期 | 缺口和异常 |
|---|---|---|---|---|
| `dim_10mins.dim_company_customer_hf`，`customer_type = 'LEAD'` | `client_created_from`（ob、if、call、text）、`utc_create_time` | 418 个有效线索：344 个在线预约，71 个问卷，2 个电话，1 个短信 | 线索从 2026-07-17 才有 | 线索类型是 2026 年 7 月才开始的；之前的新客直接建成客户。现在每月约 60 到 90 个新线索 |
| `dws_daily.dws_customer_lead_attribution_di` | `capture_channel`、`source_group`、utm 字段 | 499 | 2026-07-07 到 2026-12-21 | `source_group`（转介绍、自然搜索、直接访问、付费）只填到 2026 年 9 月初；389 行为空 |
| `ods_10mins.ods_mysql_moe_customer_db_moe_intake_form_save_hi` | `form_id`、`is_create`、`create_time`、问卷 JSON | 106 | 2026-08-10 到 2026-12-20 | 2026 年 8 月才开始有；`customer_id` 从来没有值，所以把问卷对到客户要靠 JSON 或线索的创建时间 |
| `ods_10mins.ods_pg_moego_online_booking_db_booking_request_hf` | `customer_id`、`appointment_id`、`status`、`start_date`、`created_at` | 15,590，全部关联到预约 | 2024-05-02 到 2026-12-22 | 15,503 条状态为 3，70 条为 1（状态码含义待确认；大多数看起来是自动接受）；12 条来自 Reserve with Google |
| `ods_10mins.ods_mysql_moe_grooming_db_moe_book_online_abandon_record_hi` | `customer_id`、`lead_type`、`abandon_step`、`abandon_status`、`recovery_type`、`last_texted_time`、`appointment_id` | 30,334 | 2024-01-11 到 2026-12-22 | 26,388 条是老客户，3,946 条是新访客；1,075 条标为已挽回并带预约；29,527 行的 `is_deleted = 1`，所以不要用它过滤；表里有电话和姓名，要小心处理 |

## 5. 空档

| 表 | 关键列 | Nick 的行数 | 日期 | 缺口和异常 |
|---|---|---|---|---|
| `ods_10mins.ods_mysql_moe_business_db_moe_business_working_hour_hf` | `time_data` JSON，每个星期几从零点起的分钟数 | 1 | 2026-08-09 更新 | 营业时间 9:00 到 17:00，一周七天 |
| `mysql_prod.moe_business.moe_staff_working_hour` | `staff_id`、`schedule_type`、`first_week` 到 `forth_week` 的 JSON | 40 行，每个员工一行 | 最近更新到 2026-11-14 | 包含已删除的员工；3 个员工是轮换排班 |
| `mysql_prod.moe_business.staff_availability`、`staff_availability_time_day`、`staff_availability_slot_day`、`staff_availability_day_hour` | 每个员工：每周哪天上班、按日期的例外（`override_date`、`is_available`）、时段和容量 | 23 个员工；`time_day` 有 357 条日期例外，从 2025-07-30 到 2028-02-03，最后编辑于 2026-12-17 | 当前 | 这是较新、还在维护的排班。时段在 `day_hour` 里，用 `day_id` 关联；这个关联还没测过 |
| `mysql_prod.moe_business.moe_staff_override_date` | `staff_id`、`override_date` | 693 | 2024-01-14 到 2026-07-30 | 旧的例外表；没有未来的记录，看起来已经不用了 |
| 预约表，`is_block_name = 'Block'` | 日期、开始和结束时间 | 未来有 81 个 block，分布在 50 天 | 到 2027-08-22 | block 属于哪个员工要从宠物明细表取 |
| `mysql_prod.moe_grooming.moe_grooming_pet_detail` | 每项已订服务的 `staff_id`、`start_time`、`service_time` | 2026 年 12 月有 2,056 行 | 当前 | 全部有员工，2,027 行有开始时间，1,460 行有时长 |

空档没有现成的表，必须自己算：员工可用时间，减去已订的服务，再减去 block。需要的输入都有；排班表的关联和在线预约规则（`pg_moego_online_booking_prod`）还需要对照 Nick 预约页显示的结果测一次。

## 6. 消息

| 表 | 关键列 | Nick 的行数 | 日期 | 缺口和异常 |
|---|---|---|---|---|
| `mysql_prod.moe_message.moe_business_message_detail`（数仓里还有 `ods_10mins.ods_mysql_moe_message_db_moe_business_message_detail_hi`） | `customer_id`、`type`（1 看起来是发出，2 是收到）、`method`（1 看起来是短信，2 是邮件）、`source`、`is_successed`、`message_text`、`create_time`（秒级时间戳） | 约 247,000：约 163,000 条发出的短信，28,500 条收到的短信，55,000 封发出的邮件 | 2024-01-08 到 2026-12-22 | 代码含义是按数量推断的，需要确认，尤其是 `source`（出现过 0、1、4、5、9）：它应该能区分手动发送和自动发送；约 4,400 条发送失败 |
| `mysql_prod.moe_message.moe_business_call_detail` | `customer_id`、`duration`、`last_call_status`、`create_time` | 846 | 2024-01-13 到 2026-12-21 | 几乎都能对到客户；从列上看不出是呼入还是呼出 |
| `mysql_prod.moe_message.moe_marketing_email_detail` | `subject`、`client_filter`、收件、送达、打开和点击数 | 55 次群发，65,297 个收件人，63,358 送达，31,837 打开 | 2024-02-08 到 2026-12-16 | 只有群发级别的数字，这里没有每个客户的结果 |
| `mysql_prod.moe_message.moe_business_message_thread` | 每个客户的会话、未读、`block_time` | 4,413 个会话 | 当前 | 没有被屏蔽的 |
| `ods_10mins.ods_mysql_moe_message_db_customer_notification_configs_hf` | `customer_id`、`service_related_channels`、`marketing_campaigns_channels`、`is_consented`、`consent_scene` | 7,199；6,575 条有效 | 当前 | 5,632 人允许营销短信，5,841 人允许营销邮件；有明确同意记录的只有 1,051 人（大多来自在线预约的设置） |
| `dim_10mins.dim_company_customer_hf` 的开关 | `is_mkt_sms_notification_enabled`、`is_mkt_email_notification_enabled`、`is_block_message`、`send_auto_message` | 7,695 | 当前 | 5,867 人开着营销短信；1 个客户被屏蔽。有电话且开着营销短信的有效客户：5,676；线索：418 个里 120 个 |
| `ods_10mins.ods_mysql_moe_customer_db_moe_business_customer_hi` | `is_unsubscribed` | 6,624 人里 270 人已退订 | 当前 | 这张表没有线索的行 |
| `mysql_prod.moe_message.moe_message_optout_customer`、`ods_10mins.ods_mysql_moe_message_db_company_compliance_configs_hf` | 退订名单、公司合规设置 | 0 和 0 | 无 | 这家公司没有退订记录，也没有合规配置。发任何消息之前，先问工程团队 STOP 回复记在哪里 |

过去 12 个月的量：每月发出 4,200 到 6,400 条短信，收到 730 到 1,080 条短信，发出 830 到 3,100 封邮件。

## 7. Automation

| 表 | Nick 的行数 | 说明 |
|---|---|---|
| `pg_moego_automation_prod.public.workflow` | 0 | 有 580 家公司建了 workflow；Nick 的公司一个都没有 |
| `pg_moego_automation_prod.public.step`、`workflow_record`、`step_record` | 0、0、0 | 没有运行记录，没有步骤记录 |

Nick 从没用过 Automation。他的自动消息来自更早的提醒和自动消息功能，都落在上面的消息表里。没有 workflow 的基线可以对比。

## 8. 钱

| 表 | 关键列 | Nick 的行数 | 日期 | 缺口和异常 |
|---|---|---|---|---|
| `dwd_10mins.dwd_fact_trans_order_hi` | `order_id`、`source_type`、`source_id`（预约 id）、`customer_id`、`total_amount`、`paid_amount`、`tips_amount`、`order_status_name` | 61,958；53,747 条已付清，实收 $3.72M | 创建时间 2024-01-08 到 2026-12-22 | 每张订单都有 `source_id`。过去 12 个月 8,457 条完成的预约全部能对到订单，其中 8,388 条已付款，合计 $716,595；`payment_status` 大小写混用（`PAID`、`unpaid`）；小费几乎没有记录（总共 $67） |
| `dwd_10mins.dwd_fact_trans_payment_all_hi` | `payment_id`、`order_id`、`amount`、`payment_method`、`vendor`、`is_deposit`、`status` | 55,655 | 2018-07-26 到 2026-12-22 | 搬到 MoeGo 之后几乎所有收款都记成现金（33,300 行，$2.38M）或支票；Stripe 只用来收 $25 的在线预约定金（约 1,600 行）。所以没有刷卡数据可以核对金额 |
| `dwd_10mins.dwd_fact_trans_refund_all_hi` | 每笔收款的退款 | 73 | 2024-01-25 到 2026-12-18 | 很少 |
| `dwd_1hour.dwd_appt_pet_slim_hi` | `pet_detail_service_price` | 见第 3 部分 | | 每只宠物每项服务的价格，需要按宠物算收入时用 |

过去 12 个月，完成预约的月实收：$50,700 到 $64,700。

## 够不够支撑五步循环？

| 步骤 | 结论 | 原因 |
|---|---|---|
| 1. 监控 | 够，但有一块要自己做 | 到店、到期的宠物、新线索和放弃的预约都有，而且新鲜（10 分钟和每小时更新的表）。空档要自己算，这个算法还没测过 |
| 2. 诊断和决策 | 基本够 | 约 2,100 只活跃宠物可以用真实间隔算节奏。品种和体重有值；生日、毛发和行为几乎是空的；系统里存的偏好频率是默认值，必须忽略 |
| 3. 给每个客户写一条消息 | 够 | 宠物名、品种、上次服务、常用美容师、价格和完整的双向短信历史都有。消息 `source` 代码的含义需要确认 |
| 4. 按规则发送 | 只有读的一侧，而且同意记录有缺口 | 5,676 个客户有营销开关和电话。但有明确同意记录的只有 1,051 人，退订表是空的，公司合规配置缺失。Redshift 只读：发送要走产品里的通道，不是靠这些数据 |
| 5. 对照相似的未联系客户复盘 | 够 | 每次完成的到店都能通过 `source_id` 对到一张已付款的订单，消息历史能看出联系过谁。金额是员工手动录的现金，而且 Nick 没有 Automation 运行记录，所以没有更早的基线 |

## 要问工程团队的问题

1. 一家在 `moe_message_optout_customer` 里没有任何行的公司，短信 STOP 回复和退订记在哪里？
2. 代码含义：消息的 `type`、`method`、`source`；预约请求的 `status`；收款的 `status`。
3. 在线预约实际读的是哪几张员工排班表？`staff_availability_*_day` 的行怎么关联到 `staff_availability_day_hour`？
