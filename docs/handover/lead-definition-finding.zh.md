# 线索的定义（2026-12-22 由方案会话发现）

什么时候读：需要了解“线索”和“已预约”是怎么定义出来、怎么和演示页数字对上的这段经过时读；现行定义在 `growth-agent-runtime/core/leads.py` 的开头。

英文原文：`lead-definition-finding.md`（AI 只读写英文版）。

- `dim_10mins.dim_company_customer_hf` 里的 `customer_type = 'LEAD'` 只包含还没有转化的线索。线索变成客户后会变成 `CUSTOMER`。所以数据盘点里的"每月 60 到 90 个新线索"是少算的。
- 每周 `client_created_from in ('ob','if')` 的新记录，两种类型加在一起，和 Nick demo 的每周线索数一致（例如 2026-11-16 那周：32 个 LEAD + 12 个 CUSTOMER = 44；demo 写的是 44）。
- 用法：线索 = 从在线预约或 intake form 新建的记录，不管现在是什么类型；"已预约"从预约表判断。验收标准：复现 demo 在 12 月 14 日的数字（最近 8 个完整周：224 个线索，127 个已预约，97 个未预约；`demos/nick/data/facts.md`）。
- 方案（范围已收窄到只做新线索跟进）：`growth-agent-runtime/docs/plan.md`。

## 未解决："已预约"还对不上（2026-12-22，方案会话）

- demo 那 8 周（2026-10-19 到 2026-12-13，芝加哥时间，`client_created_from in ('ob','if')`，未删除）的线索：Redshift 查到 223 个，demo 是 224 个。没问题。
- 已预约：按 `customer_id` 关联 `dwd_fact_trans_moe_grooming_appointment_all_hi`，只找到 66 个有任意预约的线索（54 个有未取消的预约）。demo 写的是 127 个已预约。也就是说这种关联漏掉了大约一半的预约。原因还没找到：去查预约请求表，以及 demo 的 `08a_leads.csv` 是怎么设置 `booked` 的（`demos/nick/data/scripts/build_facts.py`）。
- 同意授权：在 `customer_notification_configs_hf` 里，加上 `deleted_at is null` 的筛选后没有任何已同意的行；不加这个筛选时，157 个没有预约的线索里有 66 个已同意。用它之前先查清 `deleted_at` 存的是什么。
- 最近 30 天（到 2026-12-22）：120 个线索；按同样（会少算）的关联，91 个没有未取消的预约；其中 39 个开了营销短信且没有被屏蔽。

后续：这个问题后来已解决（跟随合并的记录后对上了 127），见 `growth-agent-runtime/docs/plan.md` 第 3 节。
