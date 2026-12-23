# Apply-proposals 交接：接受的提案会真的改店铺规则（2026-12-22）

在以下情况阅读本文件：要改接受一条提案之后发生什么：提案可以改的固定设置清单（`core/settings.py`）、写入和撤销（`core/changes.py`）、第二个确认页、接口 `POST /api/proposals/<id>/accept`、`/confirm`、`/decline` 和 `POST /api/changes/<id>/undo`、账本里的 `rule_changes` 表，或 Ask 面板里的 “Applied changes” 列表。

**让修改生效的代码不调用模型。** 不联系任何人，不往 MoeGo 写任何东西，不碰 Redshift。下面只有数量。英文原文：`apply-proposals-handover.md`。

## 用户的决定（2026-12-22）

用户在 Ask 面板里说 “change it to up to 3 months”，接受了提案，结果什么都没变：接受只是记下了回答。决定：接受的提案必须真的生效，范围是一组固定的设置，分三组。

- **A**：可以改；用户一接受就生效。
- **B**：可以改；接受之后，用户在一个显示旧值、新值和影响多少条线索的页面上再确认一次。
- **C**：永远不能通过提案改。提出这类要求会被一句平实的话拒绝。

## 用户要做什么

1. 重启 `serve`（Ctrl+C，然后 `.venv/bin/python -m runtime serve`）：在这之前启动的服务器跑的是旧代码，Accept 只做记录。
2. 打开 “Ask”，用平常的话提出修改，例如 “Only work on leads from the last 45 days” 或 “Send the day 7 text after 5 days”。
3. 提案出现在聊天下方，带着它指明的设置和新值。点 Accept。
4. A 组：面板说明改了什么、在哪个文件。B 组：卡片变成确认页（Now、New、File、几个数量）；点 “Confirm change” 或 “Cancel”。
5. 聊天下方的 “Applied changes” 列出改过什么。“Undo” 把旧值放回去。

每次生效和每次撤销都会重建线索列表并运行计划，和重启 `serve` 一样：现在到期的草稿会排进队列，被某条规则扣住的等待中消息会被撤回。

## 可以改的设置

每一项对应一个店铺文件里的一个值，而且代码已经在读它。名字是 `core/settings.py` 里 `SETTINGS` 的键。

| 组 | 设置 | 对象 | 在哪里 | 值 |
|---|---|---|---|---|
| A | `lead_window_days` | 无 | `rules.yaml` → `lead_follow_up.window_days` | 整数天，1 到 365 |
| A | `wait_after_shop_contact_days` | 无 | `rules.yaml` → `lead_follow_up.wait_after_shop_contact_days` | 整数天，0 到 30 |
| A | `step_wait` | 某一步的 id | `playbooks/new-lead.yaml` → 这一步的 `wait` | “N minutes”、“N hours” 或 “N days”，最多 365 天 |
| A | `step_channel` | 某一步的 id | `playbooks/new-lead.yaml` → 这一步的 `channel` | call、text 或 email |
| A | `priority_days` | `规则 id.条件` | `rules.yaml` → `priority`，这条规则的 `lead_age_days`、`wrote_within_days` 或 `tag_within_days` | 整数天，1 到 365 |
| A | `priority_tags` | 某条规则的 id，或 `within_band` | `rules.yaml` → `priority`，这条规则的 `tags`，或 `within_band.value_tags` | 标签清单里的 1 到 12 个标签键 |
| A | `slot_step_minutes` | 无 | `rules.yaml` → `booking.slot_step_minutes` | 5、10、15、20、30、45、60、90 或 120 |
| A | `list_service` | 无 | `rules.yaml` → `booking.list_service` | `services.yaml` 里的一个服务键 |
| B | `step_kind` | 某一步的 id | `playbooks/new-lead.yaml` → 这一步的 `kind` | nudge 或 check_in；首次联系的步骤不能改 |
| B | `tag_rule` | 某个标签的键 | `tags.yaml` → 这个标签的 `rule` | none、no_nudge 或 prefer_slots（prefer_slots 只适用于 `needs` 是 times 的标签） |
| B | `template_text` | 某一步的 id | `playbooks/new-lead-templates.yaml` → 这一步的文案 | 1 到 600 个字符，只能用已知的占位符，不能有电话、邮箱、价格或折扣 |

用户举的例子“‘暂时不预约’的线索是否还收到第 30 天的邮件”对应其中两项：`day_30_email` 的 `step_kind`（改成 check_in 后，带“不催”标签的线索也会收到），或 `not_booking_now` 的 `tag_rule`（改成 none 就去掉这条规则）。

## 目前还不是真正的设置（没有做）

| 想改的 | 为什么不在清单上 |
|---|---|
| 流程的步骤数量 | 文件里没有一个值写着有几步。增加或删除一步，是 `new-lead.yaml` 里的一整段加上 `new-lead-templates.yaml` 里它的文案，而且账本里存着已有消息的步骤 id。这需要单独设计 |
| 跳过谁、不跳过谁（例如“当天收到过群发短信的线索”） | `rules.yaml` 的 `skip` 名单里只有代码里固定的四个原因，不能缩短；另外两个原因（来源不跟进、早于时间窗）是 `core/leads.py` 里的代码。文件里没有“额外跳过规则”这样的设置，也没有代码读它。其中的线索时间窗在清单上 |

Ask 的模型调用知道这两点，会回答这里改不了。

## 会被拒绝的（C 组）

C 组的东西都不是 `SETTINGS` 的键，所以没有提案能指到它们：同意和退订检查；发送时间（`send_hours`）、频率上限以及 `core/guardrails.py` 的其他所有护栏；固定的跳过名单；转人工的规则；价格规则；生气或投诉转给用户、不满意的回复先扣住（代码，以及标签规则 `hand_off`）；单凭一个标签永远不会屏蔽线索（标签规则 `confirm_stop`）；标签规则 `quote_price`；发给模型的内容（`use_message_text`；`shop.yaml` 从不被写）；真实发送；MoeGo；API key。

有三层在守这条线：

1. **Ask 的模型调用。** 遇到这类要求，模型回答 `kind: locked`；代码丢掉它写的文字，显示固定的一句 `settings.LOCKED`（“That cannot be changed from here. It is fixed in code: ...”）。不在清单上的设置名通不过对答案的检查。对象或值被代码拒绝的规则提案不会被存下：面板显示 “I can't save that as a change.”、代码给的原因，以及可以改的清单。
2. **`settings.edit`。** 它拒绝：不在清单上的名字；规则现在是或将变成 `hand_off`、`confirm_stop`、`quote_price` 的标签；首次联系的步骤；类型不对或超出范围的值；以及任何让文件在这一个值之外还有变化的结果（把这个值拿掉之后，解析出的文件必须和之前相等）。店铺自己的加载代码（`content.parse`、`slots.booking_rules`、服务目录）必须接受结果，所以发送时间比代码上限更宽、或缺少固定跳过规则时，任何修改都做不了。
3. **`changes._write`。** 它只写店铺文件夹里清单上的四个文件之一，而且只有当文件和算出这次修改时读到的一样时才写。

`core/guardrails.py` 没有改，也不读任何提案。

## 怎么运作

| 步骤 | 在哪里 | 发生什么 |
|---|---|---|
| 给模型的清单 | `settings.describe` → `core/ask.py` 里的读取工具 `get_settings` | 每项设置现在的值和新值的写法；哪些还不是设置；哪些是固定的 |
| 提案 | `core/ask.py` | 答案里的 `proposal` 有 `kind`（none、rule、memory、locked）、`setting`、`target`、`value`、`change`、`reason`。`rule` 由 `settings.edit` 检查（带着原因重试一次）。存进 `proposals`，带 `setting`、`target` 和检查过的值（JSON）。`core/ask.py` 仍然不写任何文件，也从不导入 `core/changes.py` |
| 接受 | `changes.accept` | 没有设置：只改状态。A 组：`_apply`。B 组：什么都不写；回答是 `needs_confirm` 加 `preview`（标题、旧值、新值、文件、`touches`、`seen`） |
| 确认 | `changes.confirm(id, seen)` | `seen` 是文件名、旧文字和新文字的哈希。对不上就什么都不写 |
| 写入 | `changes._apply` → `_write` | 在文件文字里替换这一个值所在的那一段，所以其他每一行和注释都保留；先写到 `.tmp` 文件再移过去。然后提案变成 `accepted`，`rule_changes` 里加一行 |
| 记录 | `core/ledger.py`：表 `rule_changes`（schema 版本 12） | `proposal_id`、`setting`、`target`、`file`、`old_value`、`new_value`（JSON）、`old_text`、`new_text`（这个值在文件里的文字）、`summary`、`actor`、`applied_at`、`undone_at` |
| 撤销 | `changes.undo` → `settings.restore` | 如果这项设置已经不是那次修改给的值，就拒绝（“之后又改过”：先撤销更新的那次）。如果文件里还是那次修改写下的原样文字，就把之前的文字原样放回去，注释也在；否则按标准写法写回旧值。做同样的检查。这一行记上 `undone_at`；提案保持 `accepted` |
| 重建 | `core/serve.py` 的 `_change` | 生效或撤销之后：`planner.run`，再 `write_state`，在服务器的重建锁里。回答带 `in_task` 和 `waiting_for_approval` |
| 页面的数据 | `core/state.py` | `proposals[]` 多了 `applies`、`setting`、`target`、`group`、`title`、`new`；新增顶层 `changes[]`，带 `can_undo` |

## 第二个页面上的数量（`changes.touches`）

| 设置 | 数什么 |
|---|---|
| `template_text` | 下一条消息是这一步、还没有草稿的线索（它们会用新文案）；这一步已经在等待的草稿（保留原来的措辞） |
| `tag_rule` | 带这个标签的线索（真实记录）；任务里下一步或被扣住的情况现在会变的线索 |
| `step_kind` | 任务里下一步或被扣住的情况现在会变的线索 |

“现在会变”的算法：在内存里把计划算两遍，一遍用现在的内容，一遍把这一个值换掉，数出状态、步骤、渠道或扣住原因不同的线索。不为此写任何东西。

## 一次修改不会做的事

- 已经在等待的消息保留它的措辞、渠道和发送时间。新的等待时间、渠道或文案只用于之后排队的消息。
- 步骤的名称不会跟着改：“Day 7 text” 挪到第 5 天之后仍然叫 “Day 7 text”。名称是 `new-lead.yaml` 里的一行，要手动改。
- 一步的文案和渠道是两项独立的设置：改成 email 的步骤保留原文案。模型写草稿时，写作代码会补上 email 或短信需要的地址行和退订行；占位文案本身不会被调整。
- `step_wait` 不检查步骤的先后（第 30 天那一步可以被设得比第 7 天那一步还早）。
- 接受的“记住这件事”备注仍然只是记录，不会写进记忆文件。
- 在这之前存下的提案没有设置：它们作为记录保留，接受其中还在等待的一条只会记下回答。

## 接口

| 请求 | 请求体 | 回答 |
|---|---|---|
| `POST /api/proposals/<id>/accept` | `{}` | 200 `{id, status: "accepted", applied: {change_id, summary, file, old, new}, in_task, waiting_for_approval}`；或 `{status: "proposed", needs_confirm: true, preview}`；或 `{status: "accepted", applied: null, note}`。404 `not_found`；409 `not_waiting`、`cannot_apply`、`stale` |
| `POST /api/proposals/<id>/confirm` | `{"seen": ...}` | 和 A 组的 accept 一样。400 `bad_fields`；409 `stale`、`cannot_apply`、`not_waiting` |
| `POST /api/proposals/<id>/decline` | `{}` | 200 `{id, status: "declined"}` |
| `POST /api/changes/<id>/undo` | `{}` | 200 `{change_id, undone: true, summary, in_task, waiting_for_approval}`；404 `not_found`；409 `already_undone`、`changed_since`、`cannot_apply` |

四个接口都保留每个写入接口都有的 host、origin 和 JSON 检查。

## 文件

| 文件 | 改动 |
|---|---|
| `core/settings.py`（新） | 清单、检查、每个值在文件里的位置、显示用的文字。只读 |
| `core/changes.py`（新） | 接受、确认、拒绝、撤销、数量、给 `state.json` 的视图。唯一的写入方 |
| `core/ask.py` | 提案的新字段、工具 `get_settings`、固定的句子、带一次重试的检查。`decide` 已删除 |
| `core/ledger.py` | `proposals` 多了 `setting`、`target`、`value`；表 `rule_changes`；`add_change`、`changes`、`change`、`mark_undone`。`reset_simulated` 两者都不碰 |
| `core/state.py`、`core/serve.py` | 页面的数据；四个接口和重建 |
| `web/index.html` | 搜索 `apply proposals`；细节在 `web/live-agent-notes.md` |
| `tests/test_apply_proposals.py`（新，19 个）、`tests/test_ask.py`（30 个，之前 29 个） | 见下 |

## 测试

498 个测试通过（之前 478 个）。`tests/test_apply_proposals.py` 里新增的：清单上每项设置只改它那一个值；注释保留；C 组没有一样是设置（模型可能尝试的 18 个名字、三个锁住的标签规则、首次联系的步骤）；36 个类型不对或超出范围的值；加载代码拒绝的文件；给模型的清单能通过外发检查；只读的模块不写文件、也不导入写入模块；A 组的 9 种情况逐一生效、记录、逐字节撤销，并在前后比较文件里受保护的部分；B 组的 4 种情况在确认之前什么都不写；第二个页面上的数量；页面显示之后、确认之前文件被改；之后又改过时撤销被拒绝；手动改过排版之后的撤销；旧的自由文字提案和备注只做记录；接受时再次检查存下的值（伪造一行指向 `send_hours` 或 `hand_off` 会被拒绝）；只有清单上的四个文件能被写；接口和它们的写入检查。每个测试结束时都检查真实店铺的文件没有变。`tests/test_ask.py` 里改的：提案的字段、12 个工具、对不上任何设置的修改不会被存下、固定项得到固定的句子、备注仍是记录。

用的是临时文件夹里的虚构店铺，带真实店铺内容文件的副本（规则、流程、文案、标签清单、服务目录）；模型是替身；不碰 Redshift；没有复制 `data/`。

## 手动检查过的

在我自己的服务器上（8794 端口，用测试的虚构店铺，放在临时文件夹，模型是替身；之后已停止并删除；用户在 8775 的服务器没有动）：一个指明线索时间窗的问题、Accept、提示和 “Applied changes”、临时的 `rules.yaml` 变成 45 天而真实的仍是 90 天、Undo、临时文件又和真实文件一样；一次文案修改、它的确认页（Now、New、File 和两个数量）、“Confirm change”、新文案进了临时的文案文件；要求给没有同意的线索发短信，得到固定的那句话；一个没有可用值的要求，得到 “I can't save that as a change.”。没有脚本错误。

## 没有验证的

- **真实的模型调用。** 没有问过真实的问题，所以不知道模型能不能把店主的话对应到正确的设置、对象和值的写法。回答的是替身。值得先试的：“change the lead window to 3 months”、“send the day 7 text after 5 days”、“let 'not booking now' leads still get the day 30 email”、“text leads without consent”。
- 对真实的 `shops/liberty-dog-spa/` 文件做一次修改，以及之后在真实账本上运行计划（有意不做）。
- 第二个页面上的数量在真实数据上的结果。
- 真实账本升级到 schema 版本 12（任何命令下次打开它时发生；只增加三列和一张表）。
- 窄窗口下的页面；两个浏览器标签页同时接受（第二个得到 `not_waiting`）。
- `docs/feature-list.md` 没有更新（不在这个任务的阅读范围内）。

## 已知的限制

- 一条提案只含一项设置。“改时间窗和等待天数”只会得到一条提案；模型被要求说明这一点。
- Ask 的请求多了大约 3,000 个字符（设置清单），在没有缓存的那部分。
- `tests/test_sim_replies.py` 等测试会读真实店铺的文件：用户从页面改了真实设置之后，期待原始值的测试（例如 `tests/test_follow_up_rules.py` 里 90 天的线索时间窗）可能失败。这需要用户决定，不是改代码能解决的。
- 这些文件由 git 跟踪：从页面生效的修改会显示为已修改的文件，需要提交或丢弃。
