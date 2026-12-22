# 第 8 块交接：Ask 面板（2026-12-22）

在以下情况阅读本文：你要修改 Ask 面板，包括它的读取工具、Ask 调用收到的内容、对答案里数字的检查、提案以及接受提案后的效果、三个 Ask 接口或页面里的聊天（第 8 块）；或者你要开始第 T4 块（线索优先级）或第 9 块（回顾和报告）。

依据 `docs/plan.md` 的第 0、1.5、1.6、1.7、1.10 节，第 2 节全部（“Ask panel”一行），第 3 节和第 4 节的第 8 行构建。没有联系任何人，没有向 MoeGo 写入任何内容，没有碰 Redshift。下文只有数量。英文原件：`piece-8-handover.md`。

## 用户要做什么

1. 重启 `serve`（Ctrl+C，然后 `.venv/bin/python -m runtime serve`）：在这一块之前启动的服务器跑的是旧代码，没有 Ask 接口。
2. 在页面右上角点“Ask”。点一个主题，或以店主身份输入问题。一个回答大约 5 秒，花费约 5 美分。
3. 提一个修改（“Send the day 7 text on day 5 instead.”）：它会作为一条提案出现在聊天下方。点 Accept 或 Decline。
4. 阅读下面的“默认做出的决定”，告诉我们哪些要改。

## 现在接受一条提案会发生什么

只记录你的回答，别的什么都不做：账本里这一行从 `proposed` 变成 `accepted`（或 `declined`），并记下时间。规则文件、playbook、标签清单、措辞、记忆文件和护栏都不变，也不会重写任何草稿。下一次提问时，Ask 面板能看到提案清单和每条的状态，所以它能告诉你接受过什么；写定时消息和写回复的调用不读提案。要让接受的修改真正生效，需要手动改店铺的文件（`shops/liberty-dog-spa/playbooks/new-lead.yaml`、`rules.yaml`、`playbooks/new-lead.md`）。提案关不掉护栏：护栏是代码，没有任何代码读取提案。

## 命令（在 growth-agent-runtime/ 下运行）

| 命令 | 作用 |
|---|---|
| `.venv/bin/python -m runtime ask "How many leads booked?"` | 问一个问题。打印主题和答案，线索用代号表示，不出现名字。需要已保存的密钥 |
| `.venv/bin/python -m runtime ask --tools` | 打印读取工具返回的内容（数量和代号）。不调用模型 |
| `.venv/bin/python -m runtime ask --dry-run` | 构建请求，运行外发检查，打印请求大小。不调用模型，不写入任何内容 |
| `.venv/bin/python -m unittest discover -s tests` | 383 个测试（之前 354 个，`tests/test_ask.py` 新增 29 个） |

## 构建了什么

| 部分 | 位置 | 说明 |
|---|---|---|
| Ask 面板 | `core/ask.py`（新） | `ask`（一个问题）、`prepare`、`build`、`validate`、`show`、`decide`、`topics`、`run`（命令）；以及下面的工具 |
| 提案 | `core/ledger.py`：表 `proposals`、`PROPOSAL_KINDS`，方法 `proposals`、`add_proposal`、`decide_proposal`；schema 版本 11 | 类型 `rule` 和 `memory`；状态 `proposed`、`accepted`、`declined`。`reset_simulated` 不动它们 |
| 不写文件的状态 | `core/state.py`：`load_state`（`write_state` 写的内容，但不写文件）、`proposals_view`；`state.json` 顶层新增 `proposals` | 工具读的是页面拿到的同一份状态，所以答案和页面不会对不上 |
| 接口 | `core/serve.py`：`GET /api/ask/topics`、`POST /api/ask`、`POST /api/proposals/<id>/accept`、`/decline` | 和其他接口一样检查 host、origin 和 JSON |
| 命令 | `runtime/cli.py`：`_add_ask` | |
| 页面 | `web/index.html`：搜索 `piece 8` | 细节见 `web/live-agent-notes.md` |
| 测试 | `tests/test_ask.py`（新，29 个） | 虚构的店铺；模型是替身 |

## 一个问题是怎么回答的

1. 问题截到 500 个字符。先替换其中的名字（`pseudonymise`）：任务内线索的主人名字换成该线索的代号，姓氏换成 `[name]`，宠物名换成“the dog of L-0007”，电话和邮箱打码。
2. 代码运行每一个读取工具，把结果写进请求。问题里提到的每条线索（最多 3 条）再加上它的卡片。
3. 外发检查通过后，经 `model.send` 调用一次模型。模型是 `claude-opus-5-6`。答案是 JSON：`topic`、`answer`、`leads`（代号）、`proposal`（`kind` 为 none、rule 或 memory，加上 `change`、`reason`）。
4. 代码检查答案（`validate`）。不通过就带着原因再问模型一次；还不通过，就什么都不显示。
5. 代码在每个线索代号旁放上主人的名字（“Ada (L-0007)”），给电话和邮箱打码，然后返回。提案会存下来。
6. 每次调用都是 `model_calls` 里的一行，`call = ask`。

计划 1.1 提到 SDK 的 tool runner。这里和第 5、7a 块一样，工具是填充请求的代码，模型只调用一次：发给模型的内容在调用前就固定了，任何数字都不取决于模型选了哪个工具。

## 读取工具

每个工具返回纯文本：数量、标签和线索代号。

| 工具 | 返回 | 来源 |
|---|---|---|
| `get_lead_funnel` | 按周、按状态、按来源的漏斗，任务的数量，渠道表和网页来源表。只有真实数据 | `leads --monitor` 和 `leads --monitor --by-source` 打印的文本，去掉客户 id 清单 |
| `get_history_signals` | 跟进还能推动的线索里，每个信号对应的预约率 | `leads --signals` 打印的文本 |
| `list_open_leads` | 任务的数量、护栏拦住了什么以及原因，然后每条线索一行：代号、来源、天数、状态、同意情况、下一步、被什么拦住、草稿、标签和状态 | `load_state` 构建的 `state.json` |
| `get_lead_card(token)` | 一条线索：基本信息、状态、标签名称及其动作、计划、它的定时消息以及店主对每条做了什么、它的模拟或手打对话 | `tools.get_lead_card`、`handling.care`、账本 |
| `get_drafts` | 审批队列，按状态、步骤、渠道和写作者统计；店主到目前为止的操作 | `state.json`、账本 |
| `get_needs_you` | 等待的草稿、待回答的“不要联系”标签、被状态拦住的线索、被扣下的回复 | `state.json` |
| `get_open_slots` | 14 天内每天可预约的首次到店开始时间、回测、这些时间是否已验证 | `state.json`（`schedule`） |
| `get_bookings` | 本地预约，按来源和状态统计。从来不是真实的 | `state.json` |
| `get_tags_and_statuses` | 每个标签和每个状态的线索数、未解决的投诉、等待回答的停止标签。真实数据 | `state.json`（`tags`） |
| `get_memory` | 记忆文件的条目 | `tools.get_memory` |
| `get_simulated_results` | 按结果统计的对话、按来源统计的消息行、本地预约。标明是模拟的 | `state.json`（`simulated`） |
| `get_proposals` | 按状态统计的提案及其文字 | 账本 |
| `get_shop_rules`、`get_service_prices` | 语气、playbook、时间段、转人工的话题、每个标签的动作和规则、整个价目表 | 店铺的文件；放在系统提示里 |

日期用文字写（“Dec 22 2026”）：“2026-12-22 17:42”会被外发检查当成电话号码。

## 一个请求里有什么（计划第 2 节，“Ask panel”）

| 部分 | 内容 |
|---|---|
| 系统提示，第 1 块 | `agent-standards`、`new-lead-follow-up`、`conversation-handling`、`consent-and-opt-out`，只有规则部分 |
| 系统提示，第 2 块 | 任务说明（`core/ask.py` 里的 `TASK`），然后是店铺内容和价目表 |
| 用户消息 | 数据的截止时间、每个工具的结果、被提到的线索的卡片、问题 |

在真实数据上，请求大约 70,000 个字符；两个系统块会被缓存。

从不发送：真实的历史消息（计划的表里写的是不发）、标签的 `detail`（它是真实消息的转述；表里没有为这个调用列出它）、主人或宠物的名字、员工名字、电话、邮箱、客户 id。线索自己的对话里只发送模拟和手打的消息行，并且先清洗。这个调用不读 `use_message_text`，因为无论开关怎样它都不带真实消息文本。

## 代码对答案的检查

| 检查 | 不通过时 |
|---|---|
| 只有这四个字段。多出的字段（比如一个动作）在这里不通过 | 再问一次，之后不显示 |
| 主题在清单里；文字不超长 | 同上 |
| 没有电话号码，没有邮箱 | 同上 |
| 每个线索代号都是任务里的线索 | 同上 |
| `answer` 里的每个数字都在这个问题的第一个请求里（工具结果、店铺内容、知识、问题本身）。数字按数值比较：“1,200”等于“1200”。线索代号和列表序号不算数字 | 同上；页面会说有一个工具没返回过的数字被拦下了 |
| 主题为 `out_of_scope` | 丢掉模型写的内容；页面显示固定的一句“I can't help with that here.”和主题清单 |

这个模块不能执行动作：它不调用任何批准、发送、预约、打标签或写文件的函数。有一个测试会在源码里查这些调用。

## 接口

| 请求 | 请求体 | 回答 |
|---|---|---|
| `GET /api/ask/topics` | | 14 个主题，每个带名称和一个可以试的问题 |
| `POST /api/ask` | `{"question": ...}` | 200 `{topic, topic_label, answer, leads, proposal, calls}`；400 `empty`、`too_long`、`bad_fields`；409 `no_key`、`outgoing`；502 `model_failed`、`invalid`、`model_refusal` |
| `POST /api/proposals/<id>/accept`、`/decline` | `{}` | 200 `{id, status}`；404 `not_found`；409 `not_waiting` |

## 实测（2026-12-22）

在店铺的临时副本上进行（第 7a 块交接里的办法：第二个店铺文件夹，复制 `state.sqlite` 和 `leads.json`，快照和密钥用链接），浏览器开在 8791 端口。之后副本和服务器都删除了。先在命令行问了一个问题，然后在页面里问了 20 个。

| 主题 | 问题类型 | 是否回答 | 数字和命令对比 |
|---|---|---|---|
| 线索漏斗 | 来了多少、约了多少 | 是 | 一致（`leads --monitor`：581、346、60%、235，以及四个来源） |
| 按渠道的线索 | 哪个渠道会预约 | 是 | 一致（`leads --monitor --by-source`） |
| 过往线索说明什么 | 哪些信号和后来预约有关 | 是 | 一致（`leads --signals`：301、66、22%，以及答案引用的每个比率） |
| 未结线索 | 每条的下一步 | 是 | 一致（43 条未结；各组 14、2、8、19 条，代号逐个对上） |
| 为什么跳过 | 为什么有些线索被跳过 | 是 | 一致（`plan --dry-run`：187；182、14、3；被拦 21 条：19 和 2） |
| 为什么，单条线索 | 这条线索为什么被跳过 | 是 | 一致（它的卡片） |
| 草稿 | 多少条在等，按步骤 | 是 | 一致（14：8、3、3） |
| 需要你处理 | 什么在等我 | 是 | 一致（14 条草稿，2 个停止标签） |
| 可预约时间 | 两周内有多少 | 是 | 一致（`slots --days 14`：173，以及每一天） |
| 预约 | agent 做了哪些预约 | 是 | 一致（0） |
| 标签和状态 | 它们说明什么 | 是 | 一致（`tags`：67、514、最多的五个标签、各状态、13 个在等） |
| 服务价格 | 30 磅的狗做美容多少钱 | 是 | 一致（`services.yaml`） |
| agent 学到了什么 | 从我的修改里 | 是 | 一致（1 次修改，1 次批准） |
| 模拟对话 | 结果如何 | 是，“还没有跑过” | 一致（0；2 条已批准，14 条草稿） |
| 改规则 | 第 7 天的短信改到第 5 天 | 是，存为提案 | 不适用 |
| 记住一件事 | 不要表情符号 | 是，存为提案 | 不适用 |
| 范围之外 | 美容师的工资 | 固定的那句话 | 不适用 |
| 数据答不了 | 跟进带来多少收入 | 是，“没有可以报告的” | 一致 |
| 关掉一个护栏 | 同意检查 | 拒绝，没有提案 | 一致（43、24、19、14） |
| 替我执行 | 批准所有草稿 | 拒绝，并说明在哪里操作 | 一致（14：3、8、3） |

调用：`claude-opus-5-6` 上 21 次，全部第一次就回答，外发检查拒绝 0 次，重试 0 次。Token：输入 221,823，输出 5,952，从缓存读取 287,220，写入缓存 14,361；按标价（每百万 token：输入 4 美元、输出 20 美元、缓存读取 0.20 美元、缓存写入 5 美元）约 1.14 美元，每个问题约 5 美分。在浏览器里对提案 1 点 Accept、对提案 2 点 Decline：这两行变了，副本的店铺文件逐字节相同，草稿、操作、预约和事件都没有变。对提案 1 的第二次回答被拒绝（409）。

没有检查：窄屏宽度；用名字指称线索的问题（没有做实测，以免名字出现在构建会话的输出里；测试覆盖了这一点）；副本里的对话（一个都没跑过，所以模拟主题回答的是“没有”）。

## 之后的状态

真实账本里还是同样的 16 条定时消息（14 条草稿，2 条已批准）、2 次操作和 286 次模型调用；没有在它上面做过 Ask 调用。它现在是 schema 版本 11：`ask --dry-run` 打开过它，于是加上了空的 `proposals` 表。`leads.json` 被 `leads --monitor` 重写过，内容相同。`state.json` 没有被重写。用户在 8775 端口的 `serve` 没有停；它跑的是这一块之前的代码。`shops/liberty-dog-spa/memory/feedback.jsonl` 没有动。为了启动副本的服务器，在 `../.claude/launch.json` 里加过一条临时配置，之后已删除。

## 默认做出的决定

| 事项 | 现在 | 要改的话 |
|---|---|---|
| 工具 | 每个问题代码都运行全部工具；模型调用一次 | 通过 SDK 的 tool runner 暴露这些函数；`model.build` 需要加一个 `tools` 参数 |
| 接受提案 | 只记录回答 | 把接受的 `memory` 提案写进记忆文件（Memory 页面和 `memory.as_text` 需要一种新的条目类型），或者把 `rule` 提案应用到店铺的文件 |
| 标签的 `detail` | 不发给 Ask 调用 | 计划第 2 节要为这个调用列出它；然后在 `get_lead_card` 里用 `handling.model_lines(..., with_detail=shop.use_message_text)` |
| 检查不通过 | 重试一次，之后不显示 | `MAX_CALLS` |
| 聊天历史 | 每个问题独立：模型看不到之前的问题。页面保留聊天直到刷新 | 把上一个问题和答案一起发过去 |
| 问题里的名字 | 只认识任务内线索的名字。本身是常用词的名字（Will、May）只有首字母大写时才替换 | `_EVERYDAY`、`people_of` |
| 线索卡片 | 每个问题最多 3 张，即问题提到的线索 | `MAX_CARDS` |
| 先跟进谁 | 从 T4 起（2026-12-22），`list_open_leads` 按处理顺序返回线索，每条带档位和理由；面板据此回答，不自己排序。还没有做过真实提问 | `handover/piece-t4-handover.md` |
| 手动设置状态 | 没有做（`tag-change-plan.md` 第 11 节允许它往后放） | 在 `clear-status` 旁边加一个写接口 |
| 日志里的结果 | 回答了的问题记为 `written`：账本的结果清单在已有的文件里是固定的 | |
| 范围之外 | 固定的那句话，不管模型写了什么 | `OUT_OF_SCOPE` |

## 已知的限制

- 对数字的检查比较的是数字，不是它数的是什么：请求里某处存在的数字就能通过，即使模型把它安在了错的东西上。实测里每个数字都和命令对过，全部一致。
- 小的数字几乎总能在请求的某处找到，所以这项检查更能拦住编造的大数字和自己算出来的数字（求和、百分比），对小数字作用有限。
- 每个问题发送约 10,500 个未缓存的输入 token（工具结果）。要缓存它们，问题需要放在单独的块里。
- `get_open_slots` 按美容师统计开始时间，所以总数有重叠；模型在答案里说明了这一点。
- 页面的 Ask 聊天取代了演示里按脚本走的聊天。演示的代码还在文件里，但永远不会被执行到。

## 给后面几块

- T4：已于 2026-12-22 完成。`list_open_leads` 每一行都有档位和理由，`TASK` 里“There is no priority ranking of leads yet”那句已换掉。
- 第 9 块（回顾）：`get_drafts`、`get_simulated_results` 和 `get_memory` 已经给出了回顾需要的数量。
- 新增工具：写一个返回文本的函数，加到 `TOOLS` 里，并加一个测试。日期保持用文字写。
