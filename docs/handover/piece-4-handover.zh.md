# 第 4 块交接：空档和预约（2026-12-22）

在以下情况阅读本文件：要改空档的算法、回测、本地预约、"不能重复预约"护栏或 Schedule 页（第 4 块），或者要开始第 7a 块（在对话里预约）。

依据 `docs/plan.md` 的第 0、1.4、1.5、1.6、1.7、1.10 节、第 3 节（"空档没有存储"）和第 4 节的第 4 行来做。不调用模型。没有碰 Redshift：全部读本地快照。不往 MoeGo 写任何东西，也不联系任何人：一条预约只是本地文件里的一行。下面只给数量。英文原件：`piece-4-handover.md`。

## 命令（在 growth-agent-runtime/ 下运行）

- `.venv/bin/python -m runtime slots --days 14`：按天和员工列出首次到店的空档，然后打印回测。只读，什么都不写。`--days` 取 1 到 14。
- `.venv/bin/python -m runtime slots --service bath_s`：换成 `services.yaml` 里的另一个服务。
- `.venv/bin/python -m runtime slots --book STAFF_ID@2026-12-29T13:00 [--lead CUSTOMER_ID] [--service KEY]`：把一个空档订成本地测试预约，origin 是 `typed`。
- `.venv/bin/python -m runtime slots --cancel BOOKING_ID`：取消一条本地预约。
- `.venv/bin/python -m unittest discover -s tests`：150 个测试（之前 110 个，新增 40 个，在 `tests/test_slots.py`）。

## 做了什么

| 部分 | 位置 | 说明 |
|---|---|---|
| 空档和回测 | `core/slots.py` | `load_inputs` 把快照读成普通数据；`staff_hours`、`free_ranges`、`open_slots`、`backtest`、`view` 是在这份数据上的纯函数。`run` 是命令，`page_view` 给 `state.json` 供数 |
| 服务目录 | `core/catalog.py` | 读 `shops/<shop>/services.yaml`：每个服务的时长，以及从 `staff_rules` 得出哪种岗位做哪类服务。第 7a 块在这里加查价 |
| 护栏 | `core/guardrails.py` 的 `check_booking` | `double_booking`，以及 `catalog` 里和预约有关的那一半，见下 |
| 账本 | `core/ledger.py` | 新表 `bookings`；`add_booking`、`cancel_booking`、`bookings`、`booking`。结构版本 3；旧文件打开时会自动加上这张表。`reset_simulated` 也会清掉预约 |
| 预约 | `core/bookings.py` | `apply` 在已打开的账本上做完整判断（校验、空闲时间、护栏、占住时段）；`book` 和 `cancel` 给服务器和命令用，共用一把锁 |
| 店铺规则 | `shops/liberty-dog-spa/rules.yaml` 的 `booking` 段 | `slot_step_minutes: 30` 和 `list_service: groom_s`，都标了 DEFAULT |
| 服务器 | `core/serve.py` | `POST /api/bookings`、`POST /api/bookings/<id>/cancel` |
| 页面数据 | `core/state.py` 的 `schedule_state` | 新键 `schedule`，见下 |
| 页面 | `web/index.html` | 搜 `piece 4`。细节见 `web/live-agent-notes.md` |
| 测试 | `tests/test_slots.py` | 一个虚构的星期，既有普通数据形式，也有临时文件夹里的虚构快照 |

## 空档怎么算

```
  员工可用时间     staff_availability、staff_availability_time_day、staff_availability_day_hour
∩ 店铺营业时间     business_hours
− 已订服务         booked_services 里属于没有取消、没有作废的预约的行
− 日历 block       同一张表：属于 "Block" 预约的行
− 本地预约         账本里 status 为 booked 的预约
```

一个开始时间要满足这些才会被提供：落在步长格子上（从零点起每 30 分钟）、晚于时钟、最多 14 天以后、整个服务能放进某一位员工的一段连续空闲里。只列出在职、且岗位能做这个服务的员工。时钟是快照的截至时间；代码推进过某条线索的时钟之后，用那条线索自己的时钟（方案 1.4）。

方案里说"未确认"的那个关联（`day_type`），数据已经给出答案：

| 问题 | 答案 | 依据 |
|---|---|---|
| 哪些 `day_hour` 行属于 `time_day`？ | `day_type = 1`，用 `day_id = id` 关联。`day_type = 2` 的行属于 `slot_day` | 行的创建时间和各自的父表对得上；回测 |
| 拉下来的另一半 `day_hour` 行 | 不是这家公司的。拉取时拿 `day_id` 同时去对两张表，所以 3,078 行里大约一半是别的公司的行，只是 id 碰巧相同。`core/slots.py` 只读 `day_type = 1` 且 `day_id` 是本公司 `time_day` id 的行 | 实际用到 857 行 |
| `day_of_week` | 1 = 周一 … 7 = 周日 | 另外两种编号方式回测只有 67.6% 和 85.0% |
| 轮班 | 第几周 = 1 +（从 `time_start_sunday` 起的整周数）对 `time_schedule_type` 取余 | 有一位员工是两周轮班 |
| 店铺按时间订还是按固定时段订？ | 按时间。`slot_day` 那几张表没有用 | 用 `slot_day` 的时间范围回测是 81.2%，用固定时段开始时间是 15.0% |
| 哪些已订行占用时间 | `booked_services.status = 1`。凡是有 status 2 或 3 行的预约，也都有 status 1 的行，所以 2 和 3 是旧版本 | 核对了 749 个预约 |

## 回测（快照时间 2026-12-22 17:42 UTC）

| | 数量 |
|---|---|
| 真实的已订主服务，2026-08-24 到 2026-12-21，未取消 | 3,278 |
| 开始时间落在算出的员工可用时间内 | 3,176，**96.9%**。及格线 95%：通过，所以空档和预约都标 "verified" |
| 没对上的 | 65 条在员工被标为不可用的日子，37 条在其工作时间之外，0 条没有排班行 |
| 同时也在店铺公布的营业时间（9:00 到 17:00）内 | 92.8%。仅供参考 |

**这里做了一个决定。** 方案要求空档"在营业时间内"，又要求回测"算出的可用时间"。这两件事对不上：有些日子员工 9:00 之前就开始做了，所以把营业时间也算进去，比例是 92.8%，会不及格。因此及格线只对员工可用时间来量，这正是之前未确认的那个关联。提供给顾客的空档仍然只在店铺公布的营业时间内，对首次到店来说这是更稳妥的一边。如果店铺确实接 9:00 之前的首次到店，去掉 `free_ranges` 里和 `shop_hours` 的 `intersect` 即可。

## 同一份快照上的 `slots --days 14`

默认服务：Small Liberty Groom，90 分钟，9 位员工能做。从 12 月 22 日周二 11:42（店铺时间）起的 14 天里，共 173 个可开始时间。

| 日期 | 可开始时间数 |
|---|---|
| 12 月 22 日到 28 日（圣诞前后一周） | 一共 1 个，在 12 月 26 日周六 |
| 12 月 29、30、31 日 | 12、14、34 |
| 1 月 1 日 | 0 |
| 1 月 2、3、4 日 | 34、31、44 |
| 1 月 5 日（到 11:42 为止） | 3 |

60 分钟的洗澡服务，前 3 天：1 个可开始时间，12 位员工能做。

## 护栏

| 护栏 | 拦什么 | 位置 |
|---|---|---|
| `double_booking` | 放不进该员工某段空闲的预约：时间被没有取消的真实预约、block 或本地预约占了；在工作时间之外；早于时钟或超过 14 天。取消了的真实预约会把时间放出来 | `guardrails.check_booking`，由 `bookings.apply` 调用 |
| 同上，最后一道 | 同一位员工两条有效的本地预约时间重叠。检查写在 `INSERT` 语句里，所以两个请求同时到也不可能都订到 | `Ledger.add_booking` |
| `catalog` 里和预约有关的一半 | `services.yaml` 里没有的服务 key；岗位不做该服务的员工（美容不会订给洗澡工；指甲归洗澡工）。已删除的员工订不了 | `guardrails.check_booking` |
| `opt_out` | 给已退订的线索订预约 | `guardrails.check_booking` |

每次拦截都记在 `guardrail_hits` 里，所属的 run 名叫 `book`。"只按目录"里关于价格的那一半（报的价等于目录价）仍归第 7a 块；外发检查归第 5 块。

## 账本的 `bookings` 表

`id`、`customer_id`（没有线索的测试为空）、`staff_id`、`service_key`、`day`、`start_min`、`end_min`（从零点起的分钟数，店铺时间）、`start_at`（epoch）、`status`（`booked`、`cancelled`）、`origin`、`source`、`slot_verified`、`event_id`、`created_at`、`cancelled_at`。

- **origin 只能是 `simulated` 或 `typed`。数据库拒绝 `real`。** 店铺的真实预约从快照读，从不复制到这里。
- 给线索订的预约还会在 `lead_events` 里写一行 `booking`，origin 相同，所以这条线索在模拟里显示为已预约，跟进结束（`plan` 会撤回它等待中的草稿）。取消时这行事件也删掉。真实数字从不变动。
- `slot_verified` 是预约当时的回测结果。
- `source` 说明预约从哪来。现在是 "test booking, made by you in the page" 或 "test booking, command line"。第 7a 块在这里写对话。

## 写入接口

两个接口都和审批接口一样先过 `Handler._write_ok()`：Host 检查、同源、只收 JSON、只在 127.0.0.1。

| 请求 | 请求体 | 回答 |
|---|---|---|
| `POST /api/bookings` | `{"staff_id", "day", "start_min", "service_key"}`，`"lead_id"` 可选（`"c<customer id>"`） | 200 并带回预约；字段缺失或类型不对是 400（带 `origin` 字段会被拒：服务器永远写 `typed`）；线索不在任务里是 404；被护栏拦住是 409，原因在 `detail` 里 |
| `POST /api/bookings/<id>/cancel` | `{}` | 200；id 不存在是 404；已经取消是 409 |

## state.json 新增了什么

| 键 | 内容 |
|---|---|
| `schedule.available` | 快照缺排班表，或店铺没有服务目录或预约规则时为 False，并带 `why`。页面其余部分照常工作 |
| `schedule.service`、`services`、`step`、`days_ahead`、`from_local`、`to_local` | 列的是什么：所用的服务、目录里的全部服务、步长、时间窗口 |
| `schedule.verified`、`schedule.backtest` | 回测：`checked`、`inside`、`rate`、`pass_mark`、`passed`、`misses`、`rate_in_shop_hours` |
| `schedule.staff` | 能做所列服务的员工：id、名、岗位 |
| `schedule.days[]` | 15 项（今天加 14 天）：`day`、`label`、`open`、`real_services`（店铺当天真实已订服务的数量），以及 `staff[]`，每人带 `starts`（分钟） |
| `schedule.bookings[]` | 每一条本地预约，包括已取消的：日期、时间、员工的名和岗位、宠物、线索（`lead_id`、名）、服务、`source`、`origin`、`status`、`slot_verified` |
| `schedule.booked`、`simulated.bookings` | 有效的有几条；有效预约按 origin 计数 |

员工显示名（店铺规则允许），从不显示姓。预约不会改变 `funnel` 和 `task`。

## 检查了什么，没检查什么

检查了：150 个测试通过。在真实快照上跑了 `slots --days 14`。在浏览器里，用备用端口启动 `serve`、用真实账本：Schedule 页显示 173 个空档和回测；选了一个空档，给一条没有等待草稿的线索订成测试预约；预约出现在表里，带日期、时间、美容师、宠物、线索、服务、来源，origin 是 "typed"；空档变成 172 个，那个时间不再提供；这条线索显示为已预约（typed），真实数字仍是 43 条开放、任务里 45 条；又对那个时间发了三个请求（完全相同的、时间重叠的、换一个服务的），都被 409 和 `double_booking` 拒绝；Cancel 把时间放了出来，线索回到原来的状态；没有脚本错误。在命令行里：`--book` 订了一条，对同一时间再 `--book` 被拒，`--cancel` 放了出来。

事后的状态：两条测试预约，以及被拒的尝试留下的行（4 个名叫 `book` 的 run、4 条护栏记录）都已从账本删掉；账本里还是 16 条草稿，没有操作记录、没有线索事件、没有预约，和之前一样。账本文件现在是结构版本 3（加了一张空的 `bookings` 表）。启动 `serve` 会像每次启动一样多出几行 `plan` 的 run。我启动的服务器已停掉。另一个会话在 8775 端口上的 `serve` 没有动。

没检查：窄屏或手机宽度；第二家店；重新拉快照；在页面里给一条有等待草稿的线索订预约（只有单元测试：之后 `plan` 会用 "Booked: the follow-up is over" 拦住那条草稿）。

## 默认值和未定的点

| 点 | 现在 | 谁决定 |
|---|---|---|
| 相邻空档的间隔 | 30 分钟（`rules.yaml` 的 `booking.slot_step_minutes`，DEFAULT） | 店铺 |
| 没指定服务时用哪个 | `groom_s`（`rules.yaml` 的 `booking.list_service`，DEFAULT）：首次到店订得最多的服务 | 店铺；到对话里说出服务为止（第 7a 块） |
| 首次到店只在公布的营业时间内 | 是 | 店铺 |
| 每位员工同一时间只做一只狗 | 是：任何已订服务都占住它的全部时间。店铺自己的日历有时会让同一位员工的服务重叠（`work_mode`），所以真实日历上的空余可能比这里多 | 店铺；`work_mode` 的含义问工程 |
| 在线预约自己的规则（提前量、间隔、哪些员工接新客） | 没有套用：这些表不在快照里。方案第 5 节把"在线预约读哪些排班表"列为问工程的问题 | 工程 |
| 指甲 | 按 `services.yaml` 的 `staff_rules` 归洗澡工（美容师很少做）。店铺要求剪指甲在线预约，所以 agent 会改发链接（方案第 5 节） | 已经定了 |

## 给第 7a 块（`book_slot`、`get_open_slots`、`get_bookings`）

- **某条线索的空档**：`slots.view(inp, catalog, rules, now, taken, service_key=...)`，其中 `now = slots.local_now(as_of, tz, led.clock(customer_id, None))`，`taken = led.bookings(statuses=["booked"])`。`verified` 就是方案 1.5 里的 "verified / unverified" 标记。
- **预约**：`bookings.book(shop, staff_id, day, start_min, service_key, customer_id=..., origin="simulated", source=<对话>)`。被护栏拦住时抛 `bookings.Refused`，带 `detail`；这时换一个时间提供。时长来自目录，从不来自模型。
- **两只狗前后相连**（方案第 5 节）是两次调用；第二次被拒，就用 `bookings.cancel` 取消第一次。
- **`get_bookings`** 就是 `led.bookings()`。
- **"只按目录"的价格那一半**放进 `guardrails.py`，挨着 `check_booking`；查价放进 `core/catalog.py`。
- Schedule 页已经会显示任何预约及其 origin 和来源，所以对话里订的预约不需要改页面。

## 文档

这一块更新了：`README.md`、`web/live-agent-notes.md`、`INDEX.md`（加了本文件的一行）和 `CLAUDE.md`（`slots` 命令和目录结构里的三个新文件），前三个的中文版也一并更新。
