# 线索时间窗和进入规则交接（2026-12-22）

在以下情况阅读本文件：要改 Agent 跟进哪些线索（线索时间窗）、线索怎么进入流程、店里最后一次联系之后的等待、`rules.yaml` 的 `lead_follow_up` 一节、它的接口 `POST /api/rules/lead-follow-up`，或设置弹窗“New lead follow-up”里两个真实控件。

**这一块不调用模型。** 不联系任何人；只改本地文件和本地记录。

## 用户的决定（2026-12-22）

1. 线索时间窗是 3 个月（90 天）。之前是 30 天。
2. 店里最近 3 天内联系过的线索，现在不发任何东西，等满 3 天。
3. 其他线索都当作普通的新线索：从流程第一步开始，一步步往后走。后面的步骤从 Agent 自己的上一步算起。
4. 护栏不变。

## 用户要做的

1. 重启 `serve`（Ctrl+C，再运行 `.venv/bin/python -m runtime serve`）。这一块之前启动的服务跑的是旧规则，也没有保存接口。**重启会按新规则运行一次计划**：见下面“这 16 条消息”和数字两节。
2. 打开 Autopilot，再点线索任务的 Settings。
3. Who 面板，“How long ago”：“Last 3 months”或“Last 30 days”。一点就保存。
4. 第一步（“Call”），“Last contact”一行：“Wait N days after the shop's last message”。输入 0 到 30 的整数，然后离开输入框。0 表示不等。
5. 每次保存只改 `shops/liberty-dog-spa/rules.yaml` 里的一行，然后重建线索列表并运行计划。弹窗会写任务里有多少条线索、有多少条消息在等你。

## 做了什么

| 内容 | 位置 |
|---|---|
| 两个值 | `shops/liberty-dog-spa/rules.yaml`，`lead_follow_up` 一节：`window_days: 90`，`wait_after_shop_contact_days: 3`。范围：1 到 365，0 到 30 |
| 定义 | `core/leads.py` 顶部：`WORK_WINDOW_DAYS` 和 `WAIT_AFTER_SHOP_CONTACT_DAYS` 是文件里没写时的默认值；`follow_up_rules` 检查取值；“Entry”一段写明规则 |
| 线索列表 | `leads.build` 从店铺文件读时间窗。跳过原因现在叫 `older_than_window`（之前是 `older_than_30_days`）。每条线索多一个字段 `last_shop_contact_at` |
| “店里联系过” | 快照里最新的一条发出去的消息（员工短信、MoeGo 自动短信、邮件）或记录上的电话。顾客发来的消息不算。通话表没有方向字段，所以每通电话都算：取谨慎的读法。Agent 自己的模拟消息不算：那些由流程自己的等待时间管 |
| 计划器 | `core/planner.py`。`next_step` 不再把店里发过的短信当作第一次联系；锚点 `first_contact` 是 Agent 自己第一条送达的消息。`shop_contact_hold` 给出等待结束的时刻；`evaluate` 把这一步的到期时间推到那时，并在决定上标记 `waits_for_shop_contact` |
| 步骤只往前走 | 已经走过后面步骤的线索，不会被拉回第一通电话。这样旧规则下已批准的消息保持原样 |
| 流程 | `shops/liberty-dog-spa/playbooks/new-lead.yaml`：`first_call` 现在也适用于 `contacted_no_reply`。其他步骤没变 |
| 已经在等的消息 | 如果店里之后联系过这条线索，等着的消息会被拦住，原因是 `shop_contact_wait`；`plan` 像撤回任何被拦的草稿一样撤回它，等待结束后这一步重新排队 |
| 状态和标签规则 | `core/guardrails.py` 没改。计划器告诉它们：给店里已经联系过的线索的第一步算作催促，所以不满意的顾客或“不要催”标签和以前拦第 7 天短信一样拦住它 |
| 渠道表 | 它的“over 30d”一列是历史数字，保持 30 天（`OLD_LEAD_DAYS`），不跟时间窗走 |
| 从页面保存 | `content.save_follow_up` 原地替换那两行数字，所以注释和其他规则都不动；新文件先解析、检查，再替换旧文件。`POST /api/rules/lead-follow-up` 调用它，然后运行计划并重写 `state.json`。`rules.yaml` 里别的内容都不能通过它改 |
| `state.json` | `task.work_window_days`、`task.wait_after_shop_contact_days`、`task.waiting_for_shop_contact` |
| 页面 | `web/live-agent-notes.md`，“Lead follow-up rules”一节 |

## 回复过但没约的线索

保留原来的分支：最后一条消息 2 天后催一次，不走第一通电话。3 天等待也适用于它。这和决定 2、3 不冲突：这类线索已经在对话里，第一次联系的电话会无视他们写过的话。

## 2026-12-22 快照上的数字（`plan --dry-run`；什么都没写）

| | 30 天时间窗，旧规则 | 90 天时间窗，新规则 |
|---|---|---|
| 任务里的线索 | 45 | 143 |
| 因为太旧被跳过的未约线索 | 182 | 76 |

这 143 条里：未联系 67，已联系没回复 56，回复了但没约 18，已退订 2。

| 下一次 `plan` 会做什么 | 线索数 |
|---|---|
| 现在排一条草稿 | 21：第一通电话 19，回复后没动静的催促 2 |
| 保留已经在等的消息（之前批准的） | 15：第 7 天短信 8，第一通电话 4，催促 3 |
| 因 3 天规则等待 | 7（都是第一通电话），另有 1 条已批准的第一通电话被撤回，之后重新排队 |
| 被护栏拦住 | 100 |

被拦住的，按护栏分（一条线索可以算在两项里）：同意 94（没有短信许可），退订 2（真实的 STOP），状态或标签规则 7（“不要联系”标签还没答复 4，“不要催”标签 3），对已在等的消息的 3 天等待 1。

## 这次改动之前批准的 16 条消息

没有删除，也没有改写。按新规则，下一次 `plan`：

- 保留 15 条原样，仍是已批准、在等：8 条第 7 天短信，4 条第一通电话，3 条催促。那 8 条有第 7 天短信的线索不会被拉回第一通电话；这条短信之后，它们的下一步是第 30 天邮件，从 Agent 的这条短信算起；
- 撤回 1 条已批准的第一通电话，因为店里最近 3 天内联系过这条线索。它被代码标为拒绝，原因是 `guardrail:shop_contact_wait`（这一行留在账本里），满 3 天后第一通电话作为新草稿重新排队。

## 设置弹窗：哪些是真的

| 控件 | 是否真实 |
|---|---|
| Who 面板，“How long ago”：Last 3 months、Last 30 days | 真实。读写 `lead_follow_up.window_days` |
| 第一步，“Last contact”：Wait N days | 真实。读写 `lead_follow_up.wait_after_shop_contact_days` |
| 左边的“Leads”卡片：名字下面那一行 | 时间窗是真实的 |
| Who 面板：“Just came in” | 已从线索任务里去掉：它背后没有真实规则 |
| Who 面板：Talked before、Dog size、Skip 列表、“On the list” | 只是展示（demo 的） |
| 第一步：When（天、小时、分钟）、New people a day、How、Offer、示例消息和它的 Edit | 只是展示 |
| 其他步骤、“+ Next step”、“Remove this step”、卡片之间显示的等待时间 | 只是展示。真实步骤在 `playbooks/new-lead.yaml` |
| “Always-on rules” | 只是展示。真实护栏是代码 |
| 弹窗里的 Ask 面板（“Which leads?”、“Last 30 days”） | 只是展示：它改的是 demo 自己的状态，不是规则 |

## 测试

452 个测试通过（之前 439）。新增：`tests/test_follow_up_rules.py`（6 个：文件原地修改、错误取值被拒绝、接口先保存再运行计划、被拒绝的保存什么都不运行），`tests/test_planner.py` 6 个，其中一个替换了旧测试（不管多旧都从第一步进入、后面的步骤从 Agent 自己的步骤算、3 天等待和它的结束、关掉这条规则、已在等的消息被撤回并重新排队、步骤只往前走），`tests/test_leads.py` 2 个（时间窗来自店铺文件、店里最后一次联系）。改动：被替换的那个计划器测试（店里的短信不再算第一次联系）、一个计划器测试里的线索、`tests/test_tag_rules.py` 里两处预期、`tests/test_leads.py` 里一处。只用临时文件夹和内存账本；没有模型，没有 Redshift，没有复制 `data/`。

## 手动检查过的

- 在真实快照上跑 `plan --dry-run`：上面的数字。没有运行不带 `--dry-run` 的 `plan`，也没有运行 `write` 和 `simulate`。
- 在我自己的服务上看页面（端口 8791，`--no-rebuild`，之后已停掉）：两个选项、“Last contact”一行和卡片那一行都能显示，没有脚本错误；点击和输入数字会发出正确的请求；0 到 30 以外的数字在页面里被拒绝。请求由浏览器里的替身应答，所以真实的 `rules.yaml` 和真实账本都没有动。

## 没有验证的

- 从页面对真实店铺做一次真实保存（那会在真实账本上运行计划）。接口有测试覆盖，测试里计划由替身代替。
- 页面显示 90 天和等待 3 天：磁盘上的 `state.json` 是用户正在运行的服务在这一块之前写的，所以页面显示 30 天、等待框是空的。重启后两处都会填上。
- 记录上的一通电话是店里打的还是顾客打的：快照分不出来。
- 对店里几周前发过短信的线索，模型写的第一通电话是什么样：没有调用模型。写作时的“第一条消息”提示只用于档案里没有任何消息的线索。
- `docs/feature-list.md` 没有更新（不在这次任务的阅读范围内）。

## 还没定的

- 对店里已经发过短信的线索，第一步的措辞可能需要在 `playbooks/new-lead.md` 里单独写一种情况。
- 143 条线索里 94 条没有短信许可，所以放宽时间窗主要增加的是 Agent 不能联系的线索。
