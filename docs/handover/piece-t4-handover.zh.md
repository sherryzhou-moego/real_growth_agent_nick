# T4 交接：lead 优先级（2026-12-22）

要改 lead 怎么排序时读：档位、`rules.yaml` 的 `priority:` 一节、理由那一句、哪些 lead 不参加排序、`plan` 和 `write` 的处理顺序，或页面和 Ask 面板里的档位（T4）。

依据 `docs/tag-change-plan.md` 的第 9 节（改动 H）、第 11 节和第 12 节构建。**这一块不调用任何模型。**有一个已有的调用读到的文字变多了：Ask 面板的工具 `list_open_leads` 现在返回档位和理由，它的说明里改了一句话（见下面"Ask 面板"）。没有联系任何人，没有往 MoeGo 写任何东西，没有碰 Redshift。下面只有计数。英文原件：`piece-t4-handover.md`。

## 用户要做什么

1. 重启 `serve`（Ctrl+C，然后 `.venv/bin/python -m runtime serve`）：这一块之前启动的服务跑的还是旧代码。重启之前，页面在你做一次操作后可能看不到档位，因为旧服务重写 `state.json` 时不带它。
2. 打开 Autopilot。lead 列表默认按优先级排序：先是 "Needs you" 的 lead，然后高、中、低。每条 lead 的名字下面有档位和一句理由。渠道表上方的 "Lead priority" 框里有各档数量和规则。
3. `.venv/bin/python -m runtime leads --priority` 打印每档、每条规则的 lead 数。它不写任何东西。
4. 看 `shops/liberty-dog-spa/rules.yaml` 里的 `priority:` 一节。里面每个数字和标签都标了 DEFAULT：要改就改那里。
5. 看本文末尾"按默认做的决定"，告诉我们哪些要改。

## 建了什么

| 部分 | 位置 | 说明 |
|---|---|---|
| 机制 | `core/priority.py`（新增）：`parse`、`rank`、`excluded`、`evaluate`、`order`、`order_messages`、`summarize`、`rules_view`、`print_bands` | 里面没有任何一家店的门槛或标签 key |
| 规则 | `shops/liberty-dog-spa/rules.yaml` 的 `priority:` 一节 | 高档三条规则、中档三条规则、档内顺序。全部是 DEFAULT。每条规则写明 `backed_by: history` 或 `judgment` |
| 加载 | `core/content.py`：`Content.priority` | 这一节写坏了，程序会停下并说明原因，和流程文件写坏时一样 |
| 处理顺序 | `core/planner.py`（`run`）、`core/writer.py`（`run`） | 只改顺序。`plan` 多打印一行各档数量 |
| 页面数据 | `core/state.py`：每条 lead 的 `priority`；顶层的 `priority`；`queue` 的顺序 | 细节见 `web/live-agent-notes.md` |
| 页面 | `web/index.html`：`livePriChip`、`livePriLine`、`livePriInfo`、`livePriorityHtml`、`livePriPlace`；排序项 "Priority" | 搜索 `piece T4` |
| 命令 | `runtime/cli.py`：`leads --priority`；`leads --monitor` 也会打印各档 | 只有计数 |
| Ask 面板 | `core/ask.py`：`list_open_leads`，`TASK` 里的一句话 | 见下 |
| 一个公开名字 | `core/handling.py`：`times_words` | 把标签行里的星期和时段写成文字 |
| 测试 | `tests/test_priority.py`（新增，35 个）；`tests/test_ask.py` 改了一处断言 | 418 个测试通过（之前 383 个）。里面的名字和备注都是编的 |

## 规则

第一条符合的规则决定档位，先看高档再看中档。没有规则符合的 lead 是低档。店铺文件现在写的是：

| 档位 | 规则 id | 条件 | 依据 |
|---|---|---|---|
| 高 | `new_lead` | lead 进来不超过 1 天 | 历史数据：20% |
| 高 | `wrote_recently` | 客户最近 3 天写过消息 | 用户的判断；历史数据太少 |
| 高 | `asked_recently` | 带"问价格"、"时间有限"或"说了要什么服务"标签，且标签背后的消息不超过 7 天 | 用户的判断；有待测量 |
| 中 | `recent_lead` | lead 进来不超过 7 天 | 历史数据：5% 到 11% |
| 中 | `pet_and_weight` | 档案里有带体重的宠物，且 lead 进来不超过 30 天 | 历史数据：29% 对 16% |
| 中 | `wrote_this_month` | 客户最近 30 天写过消息 | 用户的判断 |
| 低 | `rest` | 上面的规则都不符合 | 历史数据：4% 及以下 |

**只有"进来多久"的几条规则和"宠物加体重"这一条有这家店的历史数据支持。其余是用户的判断，没有测量过**（用户的第 8 个回答，改动方案第 12 节）。文件、命令、页面和 Ask 面板的工具里都写明了这一点。

文件里的一条规则由 `id`、`backed_by` 和一个或多个必须同时成立的条件组成：`lead_age_days`、`wrote_within_days`、`tags` 加 `tag_within_days`、`pet_with_weight: true`。在文件里增加、删除规则或调整顺序都不用改代码。

档内顺序（文件里的 `within_band`）：状态在 `status_first` 里的（满意）排最前，在 `status_last` 里的（不满意）排最后；然后是带 `value_tags` 里标签的 lead（多只狗、说了要什么服务）；然后最新的信号排前（lead 记录、客户最后一条消息，或计入规则的标签背后的消息）。排序键的第一部分是档位，所以这些只在档内移动 lead，不会跨档。

## 不参加排序的

先问 `priority.excluded`，再调 `rank`。它只问 `core/guardrails.py`（`check_lead`、`hand_off_reason`），再加上 `handling` 里没回答的"不要联系"标签。这些 lead 永远不会进 `rank`，所以文件里的任何规则都不能把它们排回来；有一个测试用"所有 lead 都是高档"的规则文件跑过它们。

| 情况 | lead 得到什么 |
|---|---|
| 还没关闭但已在屏蔽名单里（用户确认过的停发） | `excluded: opted_out`。不排序 |
| 带"不要联系"标签，用户还没回答 | `excluded: stop_unconfirmed`。在页面里排最前，标 "Needs you" |
| 生气、有未结投诉、带 `hand_off` 规则的标签 | `excluded: status_angry`、`open_complaint` 或 `tag_hand_off`。排最前，标 "Needs you" |
| 已关闭（发了 STOP 退订、拒绝、已转人工、已预约） | 完全没有优先级：这条 lead 不是打开状态 |
| 不满意 | 参加排序，排在本档最后。状态护栏照样拦它的催促消息 |
| 没有同意记录 | 参加排序。同意护栏照样拦它的草稿 |

## 理由那一句

由 `priority._reason` 根据命中的规则和这条 lead 自己的事实拼出来。不由模型写。里面只有时间长短、`tags.yaml` 里的标签名称和标签的固定字段（星期、时段）。绝不包含消息原文，也不包含标签的自由备注（`detail`）。

| 命中规则的依据 | 那一句 |
|---|---|
| 进来不到一天 | "New: came in 5 hours ago" |
| 进来多久 | "Came in 3 days ago" |
| 客户写过消息 | "Wrote yesterday"、"Wrote 10 days ago" |
| 标签 | "Limited times: Sat, morning (5 days ago)" |
| 宠物和体重 | "Pet and weight on file, 12 days old" |
| 没有规则命中 | "Came in 20 days ago, has not written"、"Last wrote 35 days ago" |

## 真实和模拟

lead 上的 `priority` 只用真实数据算：lead 记录、快照里的消息、真实标签、真实状态、快照的截至时间。页面、`leads --priority` 和 `plan` 里的计数都是这个。

有模拟或手打对话的 lead 另外有一个 `shown`：用对话里的数据和这条 lead 自己的时钟算出的档位，标明来源。页面先显示它和它的来源，真实档位显示在旁边。处理顺序（列表、队列、`plan`、`write`）跟着 `shown` 走，和 lead 的状态一样。对话里客户变成生气，这条 lead 就退出排序，直到对话的这个状态不再生效。

## 档位改变什么，不改变什么

它改变这些的顺序：页面里的 lead 列表（排序项 "Priority"，默认）、等待批准的草稿（`state.json` 里的 `queue`）、`plan` 处理 lead 的顺序、`write` 处理草稿的顺序。

别的都不变。`planner.evaluate` 不读它；`priority.order` 返回的是同一批决定对象，只是换了顺序。测试证明：三套不同的规则下，决定（状态、步骤、渠道、到期时间、发送时间、拦截原因）完全相同；用不用这个顺序，`apply` 排进队列的草稿相同；没有同意记录的高档 lead 照样没有草稿。

## Ask 面板

`list_open_leads` 现在按处理顺序列出 lead，每条带档位和理由，或者说明为什么不排序；最上面两行给出各档数量和规则以及每条规则的依据。`TASK` 里 "There is no priority ranking of leads yet" 那句换成了新的说明：被问"先跟进谁"时按这个顺序回答，不要自己排序，并说明哪些规则是店主的判断。发给模型的数据没有新种类：时间长短、标签名称和固定字段本来就在这个工具的文字里。没有做真实调用。

## 跑了什么

- 测试：`.venv/bin/python -m unittest discover -s tests` → 418 个，通过。
- 真实数据，只读。`leads --priority`：任务里 43 条打开的 lead；参加排序 41 条；高 2、中 25、低 14。按规则：`new_lead` 2、`wrote_recently` 0、`asked_recently` 0、`recent_lead` 12、`pet_and_weight` 10、`wrote_this_month` 3、`rest` 14。不参加排序：2 条，都是没回答的"不要联系"标签。打开的 lead 里没有生气的，也没有未结投诉。发 STOP 退订的 2 条已关闭，不列出。
- 改动前后的 `plan --dry-run`：每一行都相同（任务里 45 条 lead，会排入 0 条，16 条等待，8 条未到期，21 条被拦，按状态扣住 2 条，撤回 0 条）；多了一行各档数量。`write --dry-run`：0 条要写。`ask --tools`：45 行 lead，每行有档位或不排序的原因。
- 浏览器：在 8779 端口另起一个 `serve --no-rebuild`，读真实账本，查完已停；除了点开 lead 行，没点任何按钮。43 条的列表打开时按 "Priority" 排序：2 条 "Needs you"，然后高 2、中 25、低 14；每行显示档位和理由；"Lead priority" 框显示了各档数量和规则依据的说明；抽屉里的 "Priority" 一行在一条不排序的、一条高档、一条中档 lead 上都正常显示；没有脚本错误。预览窗格比桌面窗口窄，所以行是上下堆叠的布局。

## 做完之后的状态

- `data/liberty-dog-spa/state.json` 由代码重写了一次（`write_state`），让页面拿到新字段。账本没有写入：还是 14 条草稿和 2 条已批准的消息，操作、标签和状态都没变。`leads.json` 没有重写。
- `shops/liberty-dog-spa/rules.yaml` 增加了 `priority:` 一节。`tags.yaml` 和 `shops/liberty-dog-spa/memory/` 没有动。
- 8775 端口的 `serve` 还在运行；重启之前它跑的是旧代码。
- 为浏览器检查加到 `../.claude/launch.json` 的一条启动项已经删掉。
- 工作区里有不是这一块做的改动：`CLAUDE.md` 里的一处（一条 "Ask panel" 工作规则），以及 `docs/feature-list.md` 和它的两个中文文件。都原样留着。

## 按默认做的决定

| 事项 | 现在 | 要改的话 |
|---|---|---|
| 规则文件的形式 | 每档一个规则列表，每条有 id、条件和 `backed_by`；不只是四个数字 | `priority.parse` |
| "不超过 1 天" | 从 lead 记录到截至时间按小时算（24 小时），不按日历天。昨天上午进来的 lead 到今天中午就是中档 | `priority._fits` |
| "档案里有带体重的宠物" | 按记录现在的样子（`has_pet` 和 `has_weight`），不是建档时的样子；历史表量的是建档时 | `priority.evaluate` |
| 标签的日期 | 标签背后那条消息写的时间；背后没有消息的标签不会让 lead 进高档 | `_recent_tag` |
| 理由和标签的备注 | 只用固定字段（星期、时段）。自由备注不放进去，虽然改动方案允许：它是模型对消息的转述 | `priority._reason`、`_tag_facts` |
| 低档的措辞 | "Came in N days ago, has not written"，没用方案里的 "No reply for 40 days"：大多数低档 lead 从来没人给他们写过消息 | `priority._reason` |
| "价值"标签 | `books_multiple_dogs` 和 `states_services_wanted`，不看时间 | `within_band.value_tags` |
| 没有 `priority:` 一节 | 参加排序的 lead 全是低档；不报错 | `priority.parse` |
| 测试对话期间的顺序 | 跟着用对话数据算的档位（`shown`）；真实档位显示在旁边，计数仍是真实的 | `priority.sort_key` |
| 在屏蔽名单里但还没关闭的 lead | `opted_out`：不排序，也不标 "Needs you" | `state.page_priority` |
| "Needs you" 排最前 | 在任务的 lead 列表里，不参加排序的 lead 排最前并标 "Needs you"；Dashboard 的 "Needs you" 列表不变 | `livePriPlace` |
| 命令 | 新增参数 `leads --priority`；`leads --monitor` 在自己的表后面打印同一段 | `runtime/cli.py` |
| `write` 的顺序 | 按 lead 的档位。所以 `--limit N` 取的是最靠前的 N 条 | `priority.order_messages` |
| 超过 30 天的 lead | 不排序、不显示，和之前一样 | `core/leads.py` |
| 放弃预约的步骤 | 不用于排序，等工程确认这条记录的含义 | |

## 已知的限制

- 这份快照上没有打开的 lead 命中 `wrote_recently` 或 `asked_recently`：这两条属于用户判断的高档规则，只用编的 lead 测过。
- 关于"写过消息"的两条规则，历史数据分辨不了：只有 37 条可跟进的 lead 在预约前写过消息（改动方案 9.1）。
- lead 的档位每次运行都按截至时间重算，所以真实档位只有在拉了新快照后才会变。
- 页面是在预览窗格的宽度下检查的，不是完整的桌面宽度。

## 文档

这一块更新了：`README.md`、`INDEX.md`、`CLAUDE.md`（新参数、布局里的 `priority.py`、一条 "Priority" 工作规则）、`docs/plan.md`（1.3、1.5、1.10、第 4 节的 T4 行）、`docs/tag-change-plan.md`（T4 标为已建成）、`web/live-agent-notes.md`、`docs/handover/piece-8-handover.md`（原来指向 T4 的两行），以及除 `CLAUDE.md` 外各自的中文版。新增：本文和它的英文原件。
