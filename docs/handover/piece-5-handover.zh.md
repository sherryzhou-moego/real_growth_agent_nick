# 第 5 块交接：模型写定时消息（2026-12-22）

要改模型怎么写定时消息、API 密钥设置、外发检查、模型调用收到什么内容或模型日志（第 5 块）时读；开始后面任何一个要调用模型的块（6、7a、8）时也读。

依据 `docs/plan.md` 的第 0 节、1.1、1.3（第 3、4 步）、1.5、1.7（外发检查）、1.10（Settings：API 密钥）、1.11、第 2 节全部内容，以及第 4 节的第 5 行来做。这是第一个调用模型的块。**搭建过程中没有做过任何真实调用**：现在还没有密钥，所有测试都用替身代替模型。没有联系任何人，没有向 MoeGo 写任何东西，没有碰 Redshift。下面只给数量。英文原件：`piece-5-handover.md`（AI 读写的是英文原件，这份只给用户看）。

## 用户要做什么

1. 启动页面：`.venv/bin/python -m runtime serve`，打开 `http://127.0.0.1:8775/`。在这一块之前启动的 `serve` 跑的是旧代码：先停掉，再重新启动。
2. Memory 页的 "Settings"：粘贴 Anthropic API 密钥，点 "Save key"，再点 "Test"。
3. Dashboard 的 "Needs you" 顶部：点 "Write 16 drafts with the agent"；想先只看一条，就在某条草稿下点 "Write with the agent"。
4. 读草稿，然后批准、编辑、拒绝，或者点 "Ask for a rewrite"：写下评论后会马上得到一条新草稿。
5. Settings 里的 "Show what went to the model"：每次调用的日志。

自 2026-12-22 起有一种调用用另一个模型：给线索打标签（`tags --run`，第 6 块）用 `claude-haiku-5-5`（用户的决定）。写定时消息、生成标签清单和密钥的 Test 仍然用 `claude-opus-5-6`。哪种调用用哪个模型，写在 `core/model.py` 的 `CALL_MODELS` 里；`model.build(..., call="<名称>")` 据此选模型，日志里记着每次调用用的模型。默认模型是 `claude-opus-5-6`，它要求 API 账号开启 30 天数据保留（方案 1.1）。没有开启的账号会收到 API 的报错，页面原样显示。

## 命令（在 growth-agent-runtime/ 下运行）

- `.venv/bin/python -m runtime write`：模型写所有还带着占位文字的等待中草稿，并重写用户评论过的草稿。需要已保存的密钥。只打印数量。
- `.venv/bin/python -m runtime write --dry-run`：生成每个请求并跑外发检查。不调用任何东西，不写任何东西。
- `.venv/bin/python -m unittest discover -s tests`：186 个测试（之前 150 个，新增 36 个，在 `tests/test_model.py`）。

## 做了什么

| 部分 | 位置 | 说明 |
|---|---|---|
| API 密钥 | `core/apikey.py`，文件 `data/<shop>/api-key` | 以 0600 权限保存在 `data/` 下，git 忽略这个目录。`status` 只给出 `set` 和 `last4`。不读任何环境变量 |
| 外发检查 | `core/outgoing.py` | 第 3a 块留下来的那条护栏。`problems(request, names)`；`check` 抛出 `Refused`，只说发现了哪一类，从不带原文 |
| 通往模型的唯一入口 | `core/model.py` | 整个项目里只有 `send` 调用 `client.messages.create`（有测试检查）。`build` 生成请求，`test_key` 是 Test 按钮。`MODEL`、`EFFORT`、`MAX_TOKENS`、`TIMEOUT` 在文件开头 |
| 知识加载 | `core/knowledge.py` | `LOADS`：方案第 2 节的那张表，七种调用都有。`rules_part` 去掉 "Examples"、"Changed from the sources"、"Sources" 三节 |
| 读取工具 | `core/tools.py` | `get_lead_card`、`get_open_slots`、`get_shop_rules`、`get_memory`，以及给外发检查用的 `owner_names` |
| 写草稿 | `core/writer.py` | `write_one`（页面用）、`run`（命令用）、`prepare`、`validate`、`finish`、`log_view` |
| 账本 | `core/ledger.py` | 结构版本 4：新表 `lead_tokens` 和 `model_calls`，新列 `timed_messages.agent_note`。新方法 `token`、`set_model_text`、`set_note`、`log_call`、`calls`；`add_rewrite` 多了 `agent_note` 参数。旧文件在打开时自动补上 |
| 店铺内容 | `shops/liberty-dog-spa/playbooks/new-lead.md` | 新增：语气和落款，用的是方案里的默认值，每条都标了 DEFAULT。`core/content.py` 把它读成 `Content.tone` |
| 模板 | `shops/liberty-dog-spa/playbooks/new-lead-templates.yaml` | 占位文字不再提具体服务（去掉了 "a groom"）。已经排进队列的 16 条草稿保留旧文字，直到模型来写 |
| 店铺开关 | `core/shop.py` | `Shop.use_message_text`，从 `shop.yaml` 读；用户已打开，现在是 `true`（2026-12-22） |
| 服务器 | `core/serve.py` | 新增六个接口，见下 |
| 页面数据 | `core/state.py` | `leads[].plan.message.agent_note`、`can_write`（`first`、`rewrite` 或空）；顶层的 `model`（`name`、`use_message_text`、`written_by`、`to_write`） |
| 页面 | `web/index.html` | 搜 `piece 5`。细节见 `web/live-agent-notes.md` |
| 依赖 | `requirements.txt` | `anthropic>=2`（`.venv` 里装的是 2.25.0） |

## 一条草稿是怎么写出来的

`plan` 没有变：它仍然用占位模板给每个到期线索排一条草稿，所以没有密钥产品也能用。之后，对某一条草稿（`writer.write_one`）：

1. 在审批锁内：这条草稿必须是等待中、还带着模板文字的草稿，或者是等待重写的草稿。护栏按线索当前的状态再跑一遍（`planner.evaluate`）；被拦住的草稿不会去写。
2. 生成请求：知识、店铺内容、店主的反馈、线索卡片、步骤、空档；如果是重写，还有旧草稿和店主的评论。
3. `model.send`：先过外发检查，再调用一次。等待期间不占着锁。
4. 检查回答（`validate`）并写入：第一次写是原地替换文字（`written_by` 变成 `model`）；重写走 `Ledger.add_rewrite`（一条新草稿，旧的以 "rewritten" 关闭）。两种情况下草稿都等待批准，批准时护栏会再跑一遍（`approval.act`，没有改）。
5. 不管结果如何，`model_calls` 里都记一行。

模型返回 JSON（结构化输出），四个字段：`decision`（`write` 或 `ask_owner`）、`text`、`slots`、`reason`。这就是方案 1.5 里 `write_draft` 的参数。`ask_owner` 时草稿文字不变，原因以 "Ask owner: ..." 存进 `agent_note`；批量运行不会再为这条草稿问一次。

代码对回答做的检查，不过就拒绝或修正：

| 检查 | 不过时 |
|---|---|
| 花括号里只能是已知的占位符 | 拒绝 |
| 空档写成 `{time_1}` 或 `{time_2}`，对应的编号必须在发出去的列表里；最多两个。时间由代码填入，所以只可能出现真实空档 | 拒绝 |
| 不含 `$`、电话号码、邮箱地址 | 拒绝 |
| 短信和邮件带 `{opt_out_line}`；邮件带 `{shop_address}` | 缺什么代码补什么 |
| 长度：电话 600、短信 480、邮件 1,000 个字符 | 拒绝 |

被拒绝的回答不改变任何东西：草稿保留原文字，这次调用记为 `invalid`，页面显示原因。

## 一个请求里有什么（方案第 2 节，"写一条定时消息"）

| 部分 | 内容 | 来源 |
|---|---|---|
| 系统提示，第 1 段 | `agent-standards`、`new-lead-follow-up`、`consent-and-opt-out`，只取规则部分 | `knowledge/`，git 跟踪 |
| 系统提示，第 2 段 | 任务、占位符、回答格式，然后是店铺：店名、语气文件、playbook 步骤、发送时段、价格规则的"绝不"清单、退订语、是否设置了预约链接、地址 | `core/writer.py`（`TASK`）、`shops/<shop>/` |
| 用户消息 | 店主的反馈；当前时间；线索卡片；到期的步骤和晚了多久；这个线索之前的定时消息（步骤和状态）；最多 6 个带编号的空档；重写时还有旧草稿和评论 | `memory/feedback.jsonl`、快照、账本 |

线索卡片：代号、来源、创建时间（哪天、多少天前）、状态、在线预约停在哪一步、店铺发过几条短信及第一条是什么时候、客户发过几条消息及最后一条是什么时候、同意等级，以及每只宠物是否有名字、品种和体重。没有主人名字、宠物名字、电话、邮箱、消息原文、员工名字。

两段系统提示都标记了提示缓存：同一家店的每条草稿都用同样的内容（按现在的文件约 19,000 个字符）。

没有发、虽然方案的表允许发的：模拟和手打的消息（第 7a 块之前不存在）和服务目录（定时消息不提具体服务）。

## 外发检查

| 请求里有以下内容就拒绝 | 查哪里 | 怎么查 |
|---|---|---|
| 电话号码 | 整个请求 | 10 到 15 位数字加常见分隔符，和页面 `mask` 用的是同一个规则 |
| 邮箱地址 | 整个请求 | 和 `mask` 同一个规则 |
| 主人的名或姓 | 消息部分，不查系统提示 | 整词匹配，按快照里存的写法，以及该写法首字母大写的形式。名单是任务里每个线索的主人姓名 |

这里做了三个判断，下一个会话可以重新考虑：

- **系统提示不查姓名。** 它只由 git 跟踪的文件组成，这些文件不含客户数据；而它的正文在每个请求里都会撞上 Will、May 这样的短名字。
- **姓名按存储的写法匹配，不是忽略大小写。** 泄漏来自数据，所以会以存储的样子出现；拿 "will" 去匹配一个叫 Will 的线索，会让大多数请求被拒。
- **姓名字段里的占位词不算姓名。** 在现在的快照里，任务的 45 个线索中有 9 个的姓是 "lead"，这是预约系统在没填姓名时写入的。把它算进名单时，每个请求都被拒了。`tools.NOT_NAMES` 排除了 `lead`、`customer`、`client`、`unknown`。

已知局限：品种名恰好也是某个线索的姓名时（一只 Jack Russell，主人叫 Russell）会被拒绝。这时草稿保留原文字，页面说明检查发现了主人姓名。在现在的快照上 `write --dry-run` 的结果：16 条草稿，16 条可以发出，0 条被拒。

因为日期和时间会被读成电话号码（"2026-12-29 10" 是十位数字），请求里的所有日期时间都写成 "Tue Dec 29" 和 "10:00 AM"。任何新请求都要保持这个写法。

`outgoing.real_messages_allowed(shop, call)` 是真实消息原文的总开关：只有 `shop.yaml` 里 `use_message_text` 为 true、并且这个调用是方案列出的那几种（回复、打标签、标签清单）时才为真。这一块没有任何地方发送真实消息原文；第 6、7a 块必须先问这个函数。

## 日志

账本里的 `model_calls` 表：`at`、`call`、`customer_id`、`message_id`、`sent`、`outcome`、`reason`、`model`、`request`（发出去的请求原样，JSON）、`response`、`stop_reason`、token 数（`input_tokens`、`output_tokens`、`cache_read_tokens`，以及 schema 版本 6 起的 `cache_write_tokens`）。`model` 是这次调用实际用的模型，所以费用可以按模型分别加总。

| 结果 | 含义 | 是否保留请求 |
|---|---|---|
| `written` | 草稿换成了模型的文案 | 是 |
| `ask_owner` | 模型没写，改为问店主 | 是 |
| `invalid` | 回答没通过检查、被截断，或者不是预期的 JSON | 是 |
| `model_refusal` | 模型拒绝了 | 是 |
| `failed` | API 返回错误或无法连接 | 是 |
| `refused` | 被外发检查拒绝，没有离开这台电脑 | 否：里面可能有检查发现的内容 |

页面通过 `GET /api/model-log` 显示日志。`reset_simulated` 不清除日志和代号。

## 接口

和以前一样都要过同一套检查：Host、同源、写入只收 JSON、只在 127.0.0.1。

| 请求 | 请求体 | 回答 |
|---|---|---|
| `GET /api/key` | | `{set, last4, model}`。从不返回密钥 |
| `POST /api/key` | `{"key": ...}` | 200，带 `{set, last4}`；不是 API 密钥的文字返回 400 `bad_key`（管理员密钥也拒绝） |
| `POST /api/key/test` | `{}` | 一次小调用通过时 200；409 `no_key`；502 带一个短代码（`bad_key`、`no_permission`、`no_model`、`rate_limited`、`bad_request`、`api_error`、`network`） |
| `POST /api/key/remove` | `{}` | 200 |
| `POST /api/messages/<id>/write` | `{}` | 200，带 `{outcome, message_id, reason}`；未知消息 404；409 `no_key`、`not_writable`、`guardrail`、`outgoing`；502 `model_failed`、`invalid`、`model_refusal` |
| `GET /api/model-log` | | 最新的 30 次调用，以及最近一次已发出调用的系统提示 |

服务器只记录请求行，所以 POST 请求体里的密钥从不进日志。

## 检查了什么，没检查什么

检查了：186 个测试通过。在真实快照上跑 `write --dry-run`：生成 16 个请求，16 个全部通过外发检查，最大的约 21,000 个字符。在浏览器里，用另一个端口的 `serve` 和真实账本：没有密钥时，Settings 卡片如实说明，Test 和 Remove 不可点，16 条草稿都写着 Agent 无法写，"Needs you" 给出 "Add a key"；一段不是密钥的文字被拒绝并给出原因；一个格式正确的假密钥保存成功，页面显示"已设置，以某四位结尾"，输入框被清空，密钥既不在页面 HTML 里也不在 `state.json` 里，16 条草稿都出现了 "Write with the agent"，顶部出现 "Write 16 drafts with the agent"；日志显示还没有任何调用；Remove 之后一切恢复原样。没有脚本错误；控制台唯一的一条错误是那次被拒的假密钥（400），属于预期。

没检查，因为还没有密钥：真实调用、Test 按钮对 API 的实际结果、模型文案的质量、提示缓存是否命中、一条草稿要多久、没有 30 天数据保留的账号 API 会怎么回答。另外没检查：窄屏或手机宽度；第二家店；邮件步骤和"电话没接后的短信"步骤在真实数据上的表现（还没有真实线索走到那里）。

之后的状态：账本里还是那 16 条草稿，文字不变，没有操作、事件、预约、模型调用和代号。它现在是结构版本 4（加了两张空表和一个空列），并且因为启动过 `serve` 多了一次 `plan` 运行及其护栏记录。不存在密钥文件。`shops/liberty-dog-spa/memory/` 仍然是空的。检查前做的一份账本副本已经删除。我启动的服务器已停止；另一个会话留在 8775 端口的 `serve` 没有动。

## 第一次真实运行（2026-12-22，用户保存密钥之后）

`.venv/bin/python -m runtime write`，运行一次：16 条草稿，在 `claude-opus-5-6` 上调用 16 次，16 条写成，被护栏拦下 0 条，被外发检查拒绝 0 条，回答不可用 0 条。16 条都仍在等用户批准；没有发出任何东西。Token：输入 6,067，输出 3,828，从提示缓存读取 106,035，写入缓存 7,069；按标价约 0.16 美元（每百万 token：输入 4 美元、输出 20 美元、缓存读取 0.20 美元、缓存写入 5 美元）。缓存生效了：16 次调用里有 15 次从缓存读取了共用的指令。还没有人检查过：这 16 条草稿读起来怎么样。

## 留给用户决定的事

| 事项 | 现在 | 怎么改 |
|---|---|---|
| 真实消息原文是否发给模型 | **开**：这一块建好之后，用户在 2026-12-22 把 `shop.yaml` 里的 `use_message_text` 改成了 `true`。这一块无论开关如何都不会发真实消息原文；第 6、7a 块现在可以为方案列出的调用发送擦洗过的真实消息 | 改回 `false` 就全部停止 |
| 真实调用 | 没做。由用户输入密钥并点 Test | 见"用户要做什么" |
| 标了 DEFAULT 的店铺内容 | 没改，另外加了语气文件里来自方案第 3 节的默认值 | 编辑 `shops/liberty-dog-spa/playbooks/new-lead.md` |
| `claude-opus-5-6` 拒绝时是否换备用模型 | 不换：一次调用只发给 `CALL_MODELS` 指定的那一个模型（`claude-opus-5-6`，给线索打标签时是 `claude-haiku-5-5`），不会发给别的模型。被拒的草稿保留原文字 | API 的 `fallbacks` 参数，在 `core/model.py` 里 |
| 思考力度（effort） | `medium`，模型的默认值 | `core/model.py` 里的 `EFFORT`；草稿读起来平淡时试 `high` |
| 知识条目里的示例 | 不发（方案第 2 节） | `core/knowledge.py` 里的 `DROPPED_SECTIONS`，只对写作类调用放开 |

## 和方案不一样的地方

- **工具。** 方案第 5 行列了"工具"，方案 1.1 提到 SDK 的工具循环（tool runner）。这里的读取工具是代码，由代码把结果填进请求；`write_draft` 是模型的结构化回答，由代码检查：每条草稿一次调用，发给模型的内容在调用前就定好了。模型需要自己决定下一步的那些块（7a、8）可以把同样的函数通过 tool runner 暴露给模型。
- **密钥设置放在哪。** 方案 1.10 说的是 "Settings"。演示页自己的 Settings 界面属于任务，而且还是演示页的内容，所以卡片放在 Memory 页顶部。
- **草稿不会自己被重写。** `serve` 启动时仍然是模板草稿，启动时不做任何调用；要用户点按钮。评论是例外：设置了密钥时，评论会立刻触发重写。

## 给后面要调用模型的块（6、7a、8）

- 用 `model.build(system, user_text, schema)` 生成请求，用 `model.send(shop, request, names=...)` 发送。不要在别处调用 SDK。
- `names` = `tools.owner_names(con, ids)`，ids 是数据可能出现在请求里的每个线索。
- 用 `knowledge.load("<call>")` 加载知识；调用名就是 `knowledge.LOADS` 的键。
- 线索的代号是 `led.token(customer_id)`；在一本账本的生命周期内不变。
- 用 `led.log_call(...)` 记日志；只有请求确实发出时才传 `request=json.dumps(request)`。
- 往请求里放真实消息原文之前，先问 `outgoing.real_messages_allowed(shop, call)`，并且先擦洗（`memory.scrub`，带上该线索的姓名）。
- 日期和时间用文字写，像 `tools._day` 和 `tools._clock` 那样。
- 草稿里给出的空档没有被占住：等到批准时这个时间可能已经没了。第 7a 块通过 `bookings.book` 预约，它会再检查一遍。
- `core/state.message_state` 对已批准的消息仍然写着 "there is no customer simulator yet"：到第 7a 块再改。

## 文档

这一块更新了：`README.md`、`INDEX.md`（加了这份说明的一行）、`knowledge/README.md`（条目只发规则部分）、`web/live-agent-notes.md`、`CLAUDE.md`（`write` 命令、目录结构里的六个新文件、密钥文件的位置），以及前四个的中文对照。新增：这份说明、`shops/liberty-dog-spa/playbooks/new-lead.md`，以及它们的中文对照。

`CLAUDE.md` 的 "Working rules" 下还加了一行新规则（怎么新增一个模型调用），是用户确认后加的。没做完：`docs/plan.md` 没有改：第 5 行还没标成已完成，1.1 节仍然写着 `anthropic` 包尚未安装。
