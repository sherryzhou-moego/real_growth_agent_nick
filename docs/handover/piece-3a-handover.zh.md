# 第 3a 块交接：规则、账本和护栏（2026-12-22）

要改 playbook 或规则文件、账本、某条护栏或 plan 命令（第 3a 块）时读这份，开始做第 3b 块时也读。

依据 `growth-agent-runtime/docs/plan.md` 的第 0、1.2、1.3、1.4、1.6、1.7、1.11 节、第 3 节的"还缺的店铺内容"表和第 4 节的 3a 行。不调用模型。不发送、不投递任何东西：每条消息都只是本地文件里的一条草稿。下面只有数量。英文版（主文件）：`piece-3a-handover.md`。

## 命令（在 growth-agent-runtime/ 下运行）

- `.venv/bin/python -m runtime plan`：算出每个线索的下一个 playbook 步骤，跑护栏，给每个到期的线索排一条草稿，打印数量，重写 `state.json`。再跑一次不会多排。
- `.venv/bin/python -m runtime plan --dry-run`：同样的数量，但什么都不写。
- `.venv/bin/python -m runtime serve`：现在启动时会先跑一次 plan，所以页面总能看到队列。
- `.venv/bin/python -m unittest discover -s tests`：84 个测试（原有 32 个，新增 52 个）。

## 做了什么

| 部分 | 位置 | 说明 |
|---|---|---|
| Playbook | `growth-agent-runtime/shops/liberty-dog-spa/playbooks/new-lead.yaml` | 五步：首次电话、电话没接后的短信、第 7 天短信、第 30 天邮件、回复后沉默 2 天的提醒。沿用演示的顺序，标了 DEFAULT |
| 占位文案 | `growth-agent-runtime/shops/liberty-dog-spa/playbooks/new-lead-templates.yaml` | 每步一条固定文案。文件里写明是占位：真正的文案第 5 块由模型写 |
| 规则 | `growth-agent-runtime/shops/liberty-dog-spa/rules.yaml` | 发送时段、固定的跳过名单、报价规则的指向、转人工规则、能否提美容师名字。默认值标了 DEFAULT |
| 店铺文案字段 | `growth-agent-runtime/shops/liberty-dog-spa/shop.yaml` | `address`、`opt_out_line`、`booking_link`，都标了 DEFAULT |
| 内容加载 | `growth-agent-runtime/core/content.py` | 读取并检查这三个文件。文件不能削弱护栏：删掉固定的跳过规则，或把时段放宽到 08:00 至 21:00 以外，程序会停下 |
| 护栏 | `growth-agent-runtime/core/guardrails.py` | 纯函数，不碰数据库。`check_message` 查定时消息，`check_lead` 查线索名单，`check_reply` 查对话回复（第 7a 块才会用到） |
| 账本 | `growth-agent-runtime/core/ledger.py`，文件 `data/liberty-dog-spa/state.sqlite` | 表：`timed_messages`（审批队列）、`lead_events`（退订、转人工、不感兴趣、预约）、`guardrail_hits`、`runs`、`lead_clock`、`meta`。每行都有 `origin`；数据库只接受 `real`、`simulated`、`typed` |
| 排队逻辑 | `growth-agent-runtime/core/planner.py` | `evaluate` 做决定（纯函数，不写），`apply` 写入，`run` 是命令 |
| 线索状态 | `growth-agent-runtime/core/leads.py` | 现在有七种状态：新增"不感兴趣"（declined）。真实的 STOP 回复或屏蔽标记会让真实状态变成"已退订"。`overlay_state` 把账本事件叠加到真实状态上 |
| 页面数据 | `growth-agent-runtime/core/state.py` | 新增的键见下文 |
| 页面 | `growth-agent-runtime/web/index.html` | 搜 `piece 3a`（4 处标记）以及 `livePlanHtml`、`liveNext`、`LIVE_DONE`、`LIVE_CLOSED_NUMS` 这几个名字。细节见 `growth-agent-runtime/web/live-agent-notes.md` |
| 测试 | `growth-agent-runtime/tests/test_guardrails.py`、`test_planner.py`，以及 `test_state.py` 里新增的 | 虚构线索，账本在内存里 |

## 护栏

按方案要求跑两遍：建线索名单时（`core/leads.py` 调用 `skip_reasons` 和 STOP 扫描），以及每条排队的消息上（排草稿前跑 `check_message`，每次跑 plan 时对所有等待中的草稿再跑一遍；现在被护栏拦住的草稿会被设为 `rejected`，原因以 `guardrail:` 开头）。

| 护栏 | 拦什么 | 正反两个方向都测了 |
|---|---|---|
| `consent` | 没有营销短信许可时的电话或短信；没有邮件许可或没有地址时的邮件。首次电话按短信的规则 | 是 |
| `opt_out` | 真实来信里的 STOP 词、屏蔽标记，或账本里记下的退订（任何来源）。之后不再给这个线索写任何东西 | 是 |
| `skip` | 已预约（取消的预约也算）、已是客户、记录已删除或不存在、和有预约的客户共用电话 | 是 |
| `step` | 同一步发两次、不在 playbook 里的步骤、定时消息多于 playbook 的步数、playbook 结束之后（已预约、已退订、已转人工、不感兴趣）的任何消息 | 是 |
| `hours` | 发送时段之外的定时消息，按店铺时间。时段外到期的消息排到下一个开始时间 | 是 |
| `conversation` | `check_reply`：退订后不回复；满 8 轮转人工；任何时间都可回复 | 是，但目前没有代码调用它 |

这一块没做的，以及原因。这是本块和方案 3a 行（写的是"所有护栏"）不一致的地方：

| 方案 1.7 里的护栏 | 留给 | 原因 |
|---|---|---|
| 不重复预约 | 第 4 块 | 它要拿预约去对算出来的空档；两者都还不存在 |
| 只用目录里的价格 | 第 7a 块 | 它查报价和预约的服务；现在还没有报价和预约 |
| 发出前检查 | 第 5 块 | 它查发给模型的请求；方案第 5 行已经把它和它的测试列进去了 |

## 在 2026-12-22 17:42 UTC 的快照上的结果

`plan` 和 `leads --monitor` 的数字一致。

| | 数量 |
|---|---|
| 任务里的线索 | 45 |
| 未关闭：未联系 / 已联系未回复 / 已回复未预约 | 16 / 22 / 5 |
| 已关闭：已退订（真实的 STOP 回复） | 2 |
| 排队的草稿 | 16：首次电话 5、第 7 天短信 8、提醒 3 |
| 下一步已知、还没到期 | 8（第 7 天短信） |
| 被 `consent` 拦住（没有短信许可） | 19，其中 17 个现在已到期 |
| 被 `opt_out` 拦住 | 2 |
| 被 `skip`、`step`、`hours` 拦住 | 这 45 个里是 0。`skip` 在更早、建名单时已经起作用：14 个未预约线索和某个客户共用电话；另有 182 个超过 30 天、3 个来自电话或短信（这两类是任务范围，不是护栏） |

**和第 2b 块数字的差别。** 2b 报告的是 45 个跟进中的线索，其中 7 个"已回复未预约"。这 7 个里有 2 个回复的是 STOP 词，所以它们的真实状态现在是"已退订"：43 个未关闭加 2 个已关闭，任务里仍是 45 个。在全部线索里，"未预约且未关闭"也因为同样的原因从 235 变成 230（有 5 个未预约线索发过 STOP 词）。

**同意数量已核对。** 45 个里：24 个 explicit、21 个 none、0 个 flag only，和方案、第 2b 块说的一致。直接从 `notification_configs` 读：24 个有短信渠道且 `is_consented = 1`；没有许可的 21 个里，16 个没有设置行，4 个只允许邮件，1 个渠道列表为空。两个 STOP 线索都在这 21 个里，这说得通：他们的短信许可已经没了。所以 43 个未关闭线索是 24 / 19。

## state.json：新增了什么

| 键 | 内容 |
|---|---|
| `leads[]` | 现在是任务里的 45 个线索，包括已关闭的 |
| `leads[].state`、`state_origin` | 真实状态，和以前一样。账本永远不改它 |
| `leads[].shown_state`、`shown_state_label`、`shown_state_origin` | 叠加账本事件之后的状态。在模拟或手打的事件改变它之前，和 `state` 相同 |
| `leads[].opt_out` | `{origin: real, source: stop_word 或 blocked_flag}`，或 null |
| `leads[].plan` | `status`（queued、due、scheduled、blocked、rejected、ended、finished）、`step`、`step_label`、`channel`、`due`、`send`、`blocked`（guardrail、reason、label）、`message` |
| `leads[].plan.message` | `id`、`status`、`origin`、`step`、`channel`、`consent_tier`、`text`（占位符已填，电话和邮箱已打码）、`send`、`written_by` |
| `queue` | 所有状态为 `draft` 的消息，带线索 id、名字和宠物名：这就是审批队列 |
| `playbook` | 步骤，给页面用 |
| `guardrails` | 被拦住的线索数，按护栏和按原因 |
| `simulated` | 和真实数字分开：plan 的各状态数量、消息按状态的数量、有多少线索被模拟或手打的事件改了状态 |
| `task` | 仍然只算真实数据。`worked` 现在是未关闭的线索（43），`in_task` 是 45，新增 `closed_by_state` |

## 这一块做的决定

- **草稿文本带着占位符存**（`{owner_first_name}`、`{pet_name}` 等），所以账本里没有名字。生成 `state.json` 时由 `core/content.render` 填上。
- **计时起点。** 第 7 天和第 30 天从首次联系算起（店里第一条真实短信，或 agent 第一条已投递的消息），和演示一致。提醒从线索最后一条消息算起。已经过期的步骤算现在到期。
- **店里发过的真实短信算首次联系已完成**，这样的线索直接进入第 7 天。店里的第二、第三条真实短信不算第 7 天那一步。
- **agent 的消息都是 `simulated`。** 没有命令往账本里写 `real` 行：真实的事实每次都从快照读，所以新拉一次数据不会留下过期的真实行。
- **真实退订从快照读，不存账本。** 屏蔽名单 = 这些 + `lead_events` 里的 `opt_out` 行。
- **STOP 扫描。** 整条消息是 STOP、STOPALL、UNSUBSCRIBE、CANCEL、END、QUIT 或 OPT OUT，或消息里含 "unsubscribe"、"opt out"、"stop texting / messaging / contacting / calling / emailing"。用别的说法表达的，留给 `record_opt_out`（第 7a 块）。
- **一个账本只属于一份快照。** 新拉取改变了数据时间后，旧文件改名为 `state-<数据时间>.sqlite`，重新开一个干净的（方案 1.6）。
- **`serve` 启动时跑 plan。** 它只写本地行；`--no-rebuild` 会跳过。
- **被拒绝的草稿，`plan` 不会再排一次。** 重写要明确地排（第 3b 或第 5 块）。

## 需要用户替换的默认值

| 默认值 | 文件 | 键 |
|---|---|---|
| 整个步骤顺序和时间 | `shops/liberty-dog-spa/playbooks/new-lead.yaml` | `steps` |
| 发送时段 9:00 到 19:00 | `shops/liberty-dog-spa/rules.yaml` | `send_hours` |
| 转人工时对客户说的话 | `shops/liberty-dog-spa/rules.yaml` | `hand_off.customer_line` |
| 政策类问题一律转人工 | `shops/liberty-dog-spa/rules.yaml` | `hand_off.topics_not_in_catalog` |
| 可以提美容师的名字；有空档时满足指定美容师的要求 | `shops/liberty-dog-spa/rules.yaml` | `groomers` |
| 地址：只有城市、州和邮编。数据里没有街道 | `shops/liberty-dog-spa/shop.yaml` | `address` |
| 退订提示 "Reply STOP to opt out." | `shops/liberty-dog-spa/shop.yaml` | `opt_out_line` |
| 预约链接：空，页面显示为 "[Booking link]" | `shops/liberty-dog-spa/shop.yaml` | `booking_link` |
| 消息文案 | `shops/liberty-dog-spa/playbooks/new-lead-templates.yaml` | 第 5 块之前都是占位，不用打磨 |

在每个文件里搜 `DEFAULT`。

## 核对过的，和没核对的

核对过：84 个测试通过。在真实快照上跑了两次 `plan`（第二次没有新排）。它的数字和 `leads --monitor` 对得上。在浏览器预览里（桌面宽度，`serve` 开在另一个端口）：16 个到期的线索在列表里显示 "Planned: <步骤> · draft"，抽屉里显示草稿和它的标签；19 个没有许可的线索显示 "No message · no permission"，抽屉里有原因；8 个没到期的线索显示步骤和日期；2 个已退订的线索在 Done 标签下并带原因，点 "Opted out" 那个数字可以筛选列表；三个测试事件（不感兴趣、转人工、手打的退订）在一次轮询内出现在页面上，带着各自的来源，真实数字没有变，之后已删除；控制台没有报错。我启动的服务器已经停掉。8775 端口上还有一个更早的会话启动的 `serve`，没有动它。

没核对：窄屏或手机宽度；第二家店；新拉取快照后真实账本的归档（只有单元测试覆盖）；邮件那一步和"电话没接后的短信"那一步在真实数据上的表现，因为还没有真实线索走到那里（只有单元测试）。

## 给第 3b 块

- **队列**是 `state.json` → `queue`，以及每个线索上的 `leads[].plan.message`。消息的 `id` 就是 `timed_messages` 的行 id。
- **通过 `ledger.session(shop)` 写**：`with ledger.session(shop) as led: led.set_status(id, "approved")`。离开代码块时，只要写过东西就会重写 `state.json`，页面在下一次轮询就能看到。
- **批准时再跑一次护栏**：像 `planner.evaluate` 那样调用 `guardrails.check_message(...)`。批准后的消息保持 `approved`；`delivered` 由第 7a 块在交给模拟客户时设置。
- **状态由数据库固定**：`draft`、`approved`、`delivered`、`rejected`。`set_status` 接受 `reason`；以 `guardrail:` 开头的原因表示是代码拒绝的，拦截消失后 `plan` 可以再排这一步。其他被拒绝的草稿，`plan` 永远不会再排。
- **编辑会改 `timed_messages.text`。** 现在还没有这个方法：给 `Ledger` 加一个。尽量在存的文本里保留占位符，这样账本里不会有名字；如果用户改的文字里带了名字，可以接受（`data/` 只在本地），但要说明。把 `written_by` 改成 `template` 以外的值。
- **要求重写的评论**需要一条新草稿。没有模型（第 5 块）就没法重写，所以 3b 可以先把评论存下来，让草稿继续等着。
- **Memory**：`shops/liberty-dog-spa/memory/` 是空的。评论和拒绝原因放这里（方案 1.3 第 4 步）。
- **服务器只接受 GET。** 写入的接口加在 `core/serve.py`，用同样的 Host 检查，只在 127.0.0.1。
- **页面**：抽屉里的草稿气泡由 `livePlanHtml()` 画；四个操作放在那里，以及从 Dashboard 的 "Needs you" 进入的列表里。Dashboard 卡片已经会显示有多少草稿在等。
- **这一块没做**：页面里任务的流程图、步骤和设置仍是演示的内容；`state.json` → `playbook` 里有真实的步骤，留给替换它们的人用。

## 文档

这一块更新了：`growth-agent-runtime/README.md` 和 `growth-agent-runtime/web/live-agent-notes.md`，以及它们的中文版。

没有更新：`growth-agent-runtime/CLAUDE.md`、`growth-agent-runtime/INDEX.md` 和 `INDEX.zh.md`。把第 3a 块加进去的那次修改被会话的权限检查拒绝了，而任务说明要求不要绕过被拒绝的修改。在它们更新之前，`CLAUDE.md` 仍然写着六种状态，没有列出 `plan` 和 `core/` 下的四个新模块，还把 `state.sqlite` 说成后面的块；索引里也没有这份交接的行。要加的原文已经交给主会话。
