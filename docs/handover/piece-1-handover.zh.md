# 第 1 块交接：数据层和线索监控（2026-12-22）

什么时候读：要改快照、`check` 或线索监控（第 1 块）时读，或需要第 1 块发现的数据陷阱时读：同意相关的列、消息代码、不能依赖的表。

英文原文：`piece-1-handover.md`（AI 只读写英文版）。

按 2026-12-22 约 13:00 时的方案搭建（9 块，范围是新线索，手动拉取，已有 1.7 到 1.9 节）。代码：`growth-agent-runtime/`。下面只有计数。

## 命令（在 growth-agent-runtime/ 下运行）
- `.venv/bin/python -m runtime snapshot`（手动拉取，约 25 分钟；`--resume`、`--only a,b`、`--list`）
- `.venv/bin/python -m runtime check`
- `.venv/bin/python -m runtime leads --monitor`（`--all`、`--quiet`）；写出 `data/liberty-dog-spa/leads.json`
- `.venv/bin/python -m unittest discover -s tests`（19 个测试）

## 在 2026-12-22 17:43 到 18:10 UTC 拉取的快照上的结果
- check：14 个 MATCH，10 个 DRIFT，1 个 EXPLAINED（message_threads：来源里有 47 个 id 重复），0 个 DIFFERENT。
- 和 demo 对账，2026-10-19 到 2026-12-13（芝加哥时间）创建的线索：224 个线索，127 个已预约，97 个未预约。和 demo 一致。
  做法：线索 = 未删除、client_created_from 属于 (ob, if, call, text) 的记录，不管现在是什么类型；已预约 = 该 customer_id 有任意一条 is_block_name = 'Appointment' 且 is_deprecate_name = 'No deprecate' 的预约，不管状态（取消的也算，和 demo 一样）。直接按 customer_id 关联即可；不需要通过 convert_to_customer_id 跟随合并。
- 2026-07-17 以来的漏斗：581 个线索，346 个已预约（60%），235 个未预约；10 个已删除的不计入。
- 未预约的，按状态：未联系 133，已联系未回复 72，已回复未预约 30。
- 在跟进的（最近 30 天，ob 或 if，没被跳过）：45 个（16 / 22 / 7）。其中 24 个可以发短信（全部是 "explicit"），21 个不能。
- 消息：245,338 行，覆盖所有客户、收发两个方向、带正文，2024-01 到拉取时。581 个线索中有 438 个在创建后至少有一条消息；149 个写过内容。3,228 个客户至少有一条收到的消息，所以 200 个对话的样本取得到。

## 给后面几块
- 只读 `data/liberty-dog-spa/snapshot.sqlite` 和 `leads.json`。`_snapshot_meta` 里有每张表的行数、日期范围、拉取时间和一条筛选说明。
- `leads.json`：漏斗（按周、按来源、按状态）、未成交线索的摘要、每个线索一条记录（已预约的也有），以 customer_id 为键。没有姓名、电话、邮箱：页面需要时在本地关联 `customers`、`contacts`、`pets`。
- 状态：`core/leads.py` 里的 `classify(events)`；共六种状态；对话日志通过 `build(shop, extra_events=...)` 接入。
- snapshot.sqlite 每次拉取都会整个替换：台账、对话日志和模拟预约要放在别的文件里。
- NULL 和空字符串都存成 NULL（rsq.sh 分不出两者）。
- 同意授权：`notification_configs.marketing_campaigns_channels` 是一个 JSON 列表，值为 COMPLIANCE_CHANNEL_SMS / COMPLIANCE_CHANNEL_EMAIL。未成交线索里没有 "flag only" 的情况：每个开了短信渠道的线索同时 is_consented = 1。`deleted_at` 有 625 行是 0、6,575 行是 NULL；含义不明，所以没有按它筛掉任何行。
- `business_customers`（is_unsubscribed 的来源）最后更新于 2025-12-02，且没有线索的行：线索不要依赖它。
- 用到的消息代码（推断）：收到的消息 type 2；员工手写的短信 type 1、method 1、source 4、target_type 1；自动的预约挽回短信 target_type 152。
- "想要的服务"不在快照里：放弃预约的表里有线索离开时所在的步骤，没有服务。demo 的导出是从别的来源拿到的；后面的某一块要把它找出来。
- staff_availability_day_hour 没有公司列；当 day_id 能对上这家公司的 time_day 或 slot_day 的 id 时才拉取（标记 in_time_day / in_slot_day）。day_type 仍未确认。
- 用户批准方案后，`growth-agent-runtime/CLAUDE.md` 已按定稿的方案更新（2026-12-22）。
