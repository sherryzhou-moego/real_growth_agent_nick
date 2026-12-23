# web/：本地页面，以及和 01-main 的差别

在以下情况阅读本文件：你要修改 `web/index.html` 时。这里写了它和 demo 的 `01-main` 有什么不同、页面从哪里读线索数据、怎么预览。第 2a 块的交接记录就是本文件。

英文原文：`live-agent-notes.md`（AI 只读写英文版）。方案：`../docs/plan.md`。

这个页面在 2026 年 12 月 22 日从 Nick 的 demo `../../demos/nick/versions/01-main/index.html` 复制而来，先放在 `demos/nick/versions/03-live-agent/`，当天移到这里。代码里的改动仍标着 `03-live-agent`。

只在本地。这个文件夹永不发布：之后会放真实线索数据。`01-main` 是线上页面，不能改。复制来的 `data-map.md` 和 `page-data-points.md` 没有带过来：它们描述的是 demo 数据，仍在 `01-main` 里。

## 第 2a 块（2026 年 12 月 22 日）：页面外壳

全部是隐藏，没有删除。在 `index.html` 里搜 `03-live-agent` 可以找到第 2a、2b 块的每一处改动。

| 什么 | 怎么做的 | 怎么恢复 |
|---|---|---|
| 另外四个任务的卡片和标签（review、rebook、recurring、winback），以及两个建议任务的标签 | `LIVE_TASKS = ['lead']` 和 `shownDaily()`，用在 `renderDashboard`、`renderApList` 和 `dashSummary`。这些任务仍在 `DAILY` 和 `state.tasks` 里，只是从不打开，因为页面很多地方按名字读它们 | 把任务 id 加进 `LIVE_TASKS` |
| 页面：Reports、Growth Insight、Business numbers、Clients、What it can do | `LIVE_HIDDEN_NAV`（`goTo()` 拒绝打开，改回 Dashboard），加上 `<style>` 末尾的一条 CSS，隐藏它们的 `data-nav` 按钮和 `data-goto` 链接 | 从 `LIVE_HIDDEN_NAV` 和那条 CSS 里去掉名字 |
| Welcome、Scan、Findings | 脚本末尾的 `liveStart()` 替换了启动代码：phase 为 `ready`，线索任务从第 0 周起打开，`setupDone` 为 true。`?step=` 被忽略；`?view=` 仍可打开没隐藏的页面 | 启动时重新调用 `jumpToStep()` |
| 步骤条的圆点和文字、“+ New Autopilot” | 同一条 CSS。Speed up 保留 | 去掉对应选择器 |
| Dashboard 上“还有 N 个任务待打开”这一格 | 只数 `shownDaily()`，数量为 0 时不显示 | 无 |
| Schedule 的全年分析 | `PLUS_PAGES.schedule` 指向 `renderScheduleLive()`，从第 4 块起它画的是预约状态页（`liveSchedule`，见下）。`renderSchedule()` 没动 | 把 `schedule` 指回 `renderSchedule` |

“What it can do” 不在方案的隐藏清单里。隐藏它是因为上面每一行都会跳到某个 demo 步骤，那一步会打开全部五个任务并进入被隐藏的页面。

仍是 demo 自带的故事，留给后面的块替换：Memory、Ask 聊天、Dashboard 的 “Plans with an end date” 和 “Passed on to you”、任务的步骤和设置。

## 页面从哪里读线索数据（给第 2b 块）

全部是 `index.html` 里的内联 JavaScript，没有任何请求。

| 内容 | 搜这个名字 | 说明 |
|---|---|---|
| 线索和各自的历史 | `TASK_DATA.lead` | 两套：`fresh`（现在用的，任务的 `ran` 为 false）和 `running`（第 1 周）。每套有 `people`（一开始列出的人）和 `events`（时钟播放的事件）。人由它上方的 `client(...)` 生成 |
| 显示哪一套 | `apView(f)` | 返回 `{ key: 'ap:lead:fresh', flow, data, opts, status }`。换成真实数据只需改这一处 |
| 任务本身：步骤、设置、话术 | `FLOWS` 里 `id: 'lead'` 的那项 | 卡片就是步骤；`STEP_SETS.lead` 给设置分组 |
| 店铺数字 | `N` 和 `K`（`N.leads`、`K.leadsBooked`、`N.avgVisit`、`N.leadsFirstText`） | Dashboard 的格子和 Findings 在用 |
| 时钟 | `T_FRESH`、`makeSim`、`syncSim`、`simApply`、`nextEventAt`、`skipTo` | 每 `SIM_NORMAL` 秒一个事件；步骤条里有 Speed up。`state.sim.now` 是共用时钟，`state.sims` 是每个任务的进度 |
| 列表和抽屉 | `taskParts(view)`、`renderTaskDrawer(view, who)`；行是 `button.pp-row[data-person][data-task]`；打开的抽屉是 `state.drawer = { key, who }` | `taskViewByKey` 找不到对应 view 时抽屉会自己关闭 |
| Dashboard | `renderDashCard`、`dashSummary`、`renderNeeds`（清单 `NEEDS`）、`dashExtra` | |

页面通过 `render()` 从 `state` 局部重绘（`patch`、`setHtml`），所以轮询可以替换数据后调用 `render()`，不会丢滚动位置，也不会关掉打开的抽屉。

## 第 2b 块（2026 年 12 月 22 日）：页面里的真实数据

页面由 `python -m runtime serve` 提供（只在 127.0.0.1 上），每 3 秒读一次 `GET /api/state`。在 `index.html` 里搜 `piece 2b`（8 处有标记），以及 `view.data.live` 和 `p.live`。主要的一段代码紧跟在 `LIVE_HIDDEN_NAV` 后面。上面“页面从哪里读线索数据”一节讲的是 demo 数据：线索任务已经不再用 `TASK_DATA.lead`。

| 什么 | 怎么做的 |
|---|---|
| 线索列表 | `apView()` 给线索任务的数据是 `LIVE.data`（键 `ap:lead:real`），由 `livePeople()` 从 `state.leads` 生成。它没有脚本（`events: []`），所以 demo 的时钟不走。`TASK_DATA.lead` 里 demo 编的线索还在文件里，但不再显示 |
| 线索的状态 | 每个人带一个 `p.live`，就是 `state.json` 里这条线索的记录。`stepPill()` 显示它的状态；所有线索都在 In progress 标签下 |
| 任务顶部的数字 | `liveNums()`：按状态分的线索数，然后是 “Booked by the agent”（0）。点数字可以筛选列表（`numOf`） |
| 抽屉 | 资料来自 `p.live`（`livePeople`），然后每个真实事件一行时间线。真实消息用 `renderEntryBody` 里两种新的气泡 `rout` 和 `rin`，标着 “real”，不会标成 “Growth Agent” |
| Dashboard | `liveSummary()` 用真实漏斗替换了 “Since you turned on Autopilot” 那一条；`liveDashCard()` 替换了线索卡片 |
| 数据日期 | `liveStatus()`，每个页面 logo 旁边都有，Dashboard 数字条的标题里也有。服务器不响应时它也会说明 |
| 轮询 | `livePoll()` 带上一次的 ETag，没变化时拿到 304；`liveApply()` 换数据、设置 `state.sim.now`、调用 `render()`。打开着的抽屉不会关，除非那条线索没了 |
| 时间 | `state.sim.now = clock.now_min`，每条记录的 `t = at_min`：从数据日期那一周的周一 00:00 起算的分钟数，店铺时间。demo 的 `fmtPast` 和 `dowOf` 不用改 |
| 转义 | 来自 `state.json` 的每个字符串在变成 HTML 之前都经过 `esc()` |

去掉了 Dashboard 的 “Plans with an end date”（`dashExtra`），因为它在真实数字旁边显示编的结果。等所有任务都进了 `LIVE_TASKS`，它会自己回来。

仍是 demo 自己的内容，不是真实的：Memory、Ask 聊天、任务的流程图、步骤、话术和 Settings（它的 Skip 列表里是编的客户名）、任务名旁边的 “Running” 标签，以及 Dashboard 的 “Passed on to you”（2026 年 12 月 14 日的真实店铺数字，不是来自快照）。Dashboard 的 “Needs you” 和 “Handed to your team” 是空的，因为没有脚本在播放。

后面几块接在哪里：

- 草稿、计划中的步骤或 agent 的消息：在 `livePeople()` 里给这个人加 `next: { t, what }` 和更多 `hist` 条目。抽屉的 “Planned” 行和列表的 Next 列已经会按它们画。
- 模拟的和手动输入的记录：`state.json` 里每条线索和每个事件都有 `origin`；气泡会把它显示出来。
- Done 标签列出带 `done: OUTCOME.*` 的人。目前没有真实线索有这个值。（第 3a 块：真实线索用 `LIVE_DONE`，见下文。）

## 第 3a 块（2026 年 12 月 22 日）：计划的步骤、草稿和已关闭的线索

数据从账本经 `state.json` 来（`leads[].plan`、`queue`、`task.closed_by_state`；见 `../docs/handover/piece-3a-handover.md`）。页面仍然只读：批准、编辑、评论和拒绝在第 3b 块做。在 `index.html` 里搜 `piece 3a`（4 处标记）和下面这些名字。

| 内容 | 怎么做的 |
|---|---|
| 列表的 Next 列 | `liveNext(p, now)`：有草稿在等时显示 "Planned: <步骤> · draft"，步骤还没到期时显示 "<步骤> · <哪天>"，被护栏拦住时显示 "No message · <原因>"（短词在 `LIVE_BLOCK` 里） |
| 抽屉里的 "Planned" 那一行 | 对真实线索，`livePlanHtml(p, now)` 取代演示原来的那一行。等待中的草稿是一个气泡，标着 "Growth Agent · <渠道> · Draft · simulated · not sent"，带同意等级，并说明文案是占位。被拦住的线索显示 "No message planned" 和完整原因（`liveWhy`） |
| 人 | `livePeople()` 给每个人 `next`（这样抽屉里的 "Next:" 一行能用），已关闭的线索有 `done`，同时 `step: null` |
| 已关闭的线索 | `LIVE_DONE` 把已退订、已转人工、不感兴趣和已预约对应到 Done 标签下的结果。它不是 `OUTCOME.team`，那个会打开演示的转人工流程 |
| 状态标签 | `stepPill()` 显示 `shown_state_label`，颜色由 `LIVE_TONE` 决定，来源不是真实数据时把来源加在后面（"Opted out · typed"） |
| 顶部的数字 | `LIVE_CLOSED_NUMS`：不感兴趣、已退订、已转人工，各自只在真实数量大于 0 时显示。选中的是其中之一时，`liveApply()` 会保留它 |
| Dashboard 卡片 | 最后一行说明有多少草稿在等批准 |

数量始终是真实的：顶部的数字和 Dashboard 用的是 `task.by_state` 和 `task.closed_by_state`。被模拟或手打的事件关闭的线索会移到 Done 标签下，标签上带着来源，数字不变。

仍是演示自己的内容：任务的流程图、步骤、文案和设置。`state.json` → `playbook` 里有真实的步骤，留给替换它们的那一块用。Dashboard 上的 "Needs you" 原先是空的，第 3b 块把草稿放了进去（见下一节）。

## 第 3b 块（2026 年 12 月 22 日）：审批和 Memory

页面现在会写入，只通过四个请求：`POST /api/messages/<id>/approve`、`/edit`、`/reject`、`/comment`（`core/serve.py`、`core/approval.py`；见 `../docs/handover/piece-3b-handover.md`）。在 `index.html` 里搜 `piece 3b`（10 行有标记）和下面的名字。CSS 类名以 `la-`（操作）和 `lm-`（Memory）开头，在 `<style>` 块的末尾。

| 内容 | 做法 |
|---|---|
| 四个操作 | `liveActHtml(m)` 把它们画在等待中的草稿下面：Approve、Edit、Ask for a rewrite、Reject。抽屉（`livePlanHtml`）和 "Needs you"（`liveNeeds`）都用它。消息不再是等待中的草稿时，它画出这条消息现在的情况（`m.state_label`，以及用户写的备注） |
| 打开的表单 | `LIVE.act = { id, mode, text0, value, busy, error }`。`liveActOpen` 打开它，`input` 监听把输入的内容存在 `value` 里而不重画，`liveActSync` 在重画后把内容放回去，所以轮询不会丢掉正在输入的字 |
| 发送 | `liveActSend(id, mode)` 发送 JSON，然后立刻调用 `liveFetch()`，所以列表、抽屉和 "Needs you" 不用等下一次轮询就会变。`livePoll` 现在是 `liveFetch` 加定时器 |
| 被拒绝时 | 输入有问题时，错误留在表单里（`LIVE.act.error`）。消息本身变了（已经处理过，或被护栏撤回）时，表单关闭，`LIVE.flash = { who, text }` 把原因显示在那条线索上：在它的抽屉里、在它的 "Needs you" 行里，行已经不在时显示在 "Needs you" 顶部 |
| 消息的状态 | `state.json` 里的 `m.state`：`draft`、`rewrite`（等待重写的草稿）、`approved`、`rejected`、`withdrawn`。`liveMsgWord(m)` 是列表 Next 一栏用的短词。`m.blocked` 列出现在拦住这条等待草稿的护栏：这样的草稿只显示原因，没有按钮 |
| Dashboard 的 "Needs you" | 线索任务开着时，`liveNeeds()` 取代 `renderNeeds()`：先显示前四条等待的草稿，其余的以及不归用户批准的草稿（等待重写的、被拦住的）在 "Show all" 后面。`liveWaits(q)` 判断属于哪一类。点线索的名字打开它的抽屉（`data-lawho`）。演示的 `NEEDS` 条目不会显示 |
| Memory 页 | `liveMemory(el)` 取代演示的 Memory 内容：`state.json` → `memory` 里的条目，按评论、拒绝原因和编辑分组。只读；演示的 "Teach" 输入框不显示 |
| Dashboard 卡片 | 最后一行数出等用户批准的草稿和已批准的草稿（"approved, not delivered"） |

已批准的消息显示为 "Approved · not delivered"：第 7a 块之前没有顾客模拟器，而且任何时候都不会真的发送。

仍是演示自己的内容：Ask 聊天、任务的流程图、步骤、文案和设置，Dashboard 上的 "Passed on to you"。

## 第 4 块（2026 年 12 月 22 日）：Schedule 页

Schedule 标签现在是预约状态页。它的数据是 `state.json` → `schedule`（`core/state.py`、`core/slots.py`；见 `../docs/handover/piece-4-handover.md`）。它通过两个请求写入：`POST /api/bookings` 和 `POST /api/bookings/<id>/cancel`（`core/serve.py`、`core/bookings.py`）。在 `index.html` 里搜 `piece 4`（7 行标记）和下面这些名字。CSS 类以 `ls-` 开头，在 `<style>` 块的末尾。

| 什么 | 怎么做的 |
|---|---|
| 页面 | `liveSchedule(el)`，由 `renderScheduleLive` 调用。两张卡片：预约表，然后是首次到店的空档。`schedule.available` 为 false 时改为显示 `schedule.why` |
| 预约表 | `schedule.bookings` 每项一行：日期、时间、美容师和岗位、宠物、线索、服务、来源、origin。有效的在前，已取消的变灰并带 "cancelled" 标签。点线索的名字打开它的抽屉（`data-lawho`，和 "Needs you" 里一样）。空档没有通过验证的预约带 "slot unverified" 标签（`lsUnverified`） |
| 空档 | `schedule.days` 每天一块，每位员工一行，每个开始时间一个按钮（`data-lspick="staff:day:minute"`）。每天还写着店铺当天有多少真实预约服务，只是个数量。卡片标题处显示 "verified" 或 "slot unverified"，以及回测数字 |
| 选一个时间 | `LIVE.sched = { pick, lead, busy, note }`。点击设置 `pick`；确认条（`#lsConfirm`，吸顶）显示时间、员工、服务和一个线索下拉框（`data-lslead`；它的值由一个 `change` 监听器存在 `LIVE.sched.lead` 里，所以重画不会丢） |
| 预约和取消 | `liveBookSend()` 和 Cancel 按钮都调用 `liveBookPost(url, body)`：发 JSON，然后马上调用 `liveFetch()`。被拒绝时原因显示在预约卡片顶部（`LIVE.sched.note`）；如果是护栏拒绝了这个时间，已选的时间会被清掉 |
| 时间 | `lsT(minutes)` 把从零点起的分钟数变成 "2:30 PM"。这是店铺时间里一天之内的分钟数，不是页面时钟那种从周一算起的分钟数 |

测试预约标 "typed"。页面从不列出店铺的真实预约。所用的服务是 `schedule.service` 指的那个（`rules.yaml` 的 `booking.list_service`）：页面还没有选服务的控件。

## 第 5 块（2026 年 12 月 22 日）：模型写草稿，以及 API 密钥

页面现在可以让模型写一条草稿，并且有了 API 密钥设置。新增的请求：`GET /api/key`、`POST /api/key`、`/api/key/test`、`/api/key/remove`、`POST /api/messages/<id>/write`、`GET /api/model-log`（`core/serve.py`、`core/writer.py`、`core/apikey.py`；见 `../docs/handover/piece-5-handover.md`）。在 `index.html` 里搜 `piece 5`（11 处标记）和下面这些名字。CSS 类以 `lk-` 开头，在 `lm-empty` 旁边。

| 内容 | 做法 |
|---|---|
| 密钥 | 从不在页面里。`LIVE.key = { loaded, set, last4, model, busy, note, value, log }`：`set` 和 `last4` 来自 `GET /api/key`（`liveKeyLoad`，启动时读一次）；`value` 是正在密码框（`data-lkfield`）里输入的内容，由 `input` 监听器保存，重绘后由 `liveActSync` 放回，保存成功后清空。它不在 `state.json` 里 |
| Settings 卡片 | `liveSettings()`，由 `liveMemory` 画在 Memory 页顶部：状态、输入框、Save key、Test、Remove key（`data-lkdo`，由 `liveKeyPost` 发送）、发给模型的内容说明、`use_message_text` 开关（只读，来自 `state.json` → `model`）、日志 |
| 日志 | `liveLogToggle()` 把 `GET /api/model-log` 读进 `LIVE.key.log`：每次调用一个 `<details>`（这条草稿发了什么、回了什么），外加每次调用开头都有的那段指令，只显示一次 |
| 写一条草稿 | `liveWrite(id)` 向 `/api/messages/<id>/write` 发请求，然后调用 `liveFetch()`。`LIVE.write.id` 是正在写的那条草稿（它的按钮显示 "Writing…"，其他按钮禁用）。被拒绝时原因写进该线索的 `LIVE.flash`，和第 3b 块一样 |
| 全部写 | `liveWriteAll()` 对 `liveToWrite()` 里的每条草稿依次调用 `liveWrite`，一次一条，遇到密钥或网络问题就停。`liveWriteBar()` 是 "Needs you" 顶部那一行：按钮、进度，或者没有密钥时的 "Add a key" |
| 草稿上的按钮 | 在 `liveActHtml(m)` 里：`m.can_write === 'first'`（草稿还是占位文字）时显示 "Write with the agent"，`m.state === 'rewrite'` 时显示 "Write the rewrite now"。没有密钥时按钮换成一句说明。`m.agent_note` 显示为 "Agent's note" |
| 评论之后 | 设置了密钥时，`liveActSend` 在 "Ask for a rewrite" 成功后立刻调用 `liveWrite(id)`，所以重写不用再点一次 |

`m.can_write` 和 `m.agent_note` 来自 `state.json`（`core/state.py`）。模型写的草稿带 `written_by: "model"`，页面显示 "Written by the agent"。

仍然是演示页自己的内容：Ask 聊天、任务的流程图、步骤、文案和 Settings，以及 Dashboard 上的 "Passed on to you"。密钥设置放在 Memory 页，是因为演示页自己的 Settings 界面属于任务，而且还是演示页的内容。

## 第 6 块（2026 年 12 月 22 日）：抽屉里的线索标签

线索抽屉现在显示这条线索的标签。没有新增请求：标签随 `GET /api/state` 一起来（`core/state.py`、`core/tags.py`；见 `../docs/handover/piece-6-handover.md`）。在 `index.html` 里搜索 `piece 6`（2 处标记）和 `liveTagsHtml`。CSS 类名以 `lt-` 开头，在 `.td-info` 旁边。

| 内容 | 做法 |
|---|---|
| 数据 | `state.json` → `leads[].tags`：线索还没打标签时是 `null`；否则是一组 `{ key, label, confidence, origin, note, evidence }`，其中 `evidence` 是 `{ text, from, at_local }` 或 `null`。顶层的 `tags` 是数量，页面还没有显示 |
| 那一行 | `liveTagsHtml(l)`，在 `renderTaskDrawer` 里信息块（`dl.td-info`）的末尾调用，只用于真实线索。行名是 "Lead tags"；演示页自己的 "Tags" 行（`p.tags`，"Cannot be texted"）还在它上面 |
| 没打标签 | "Not tagged yet" |
| 无信号 | 只有 `no_signal` 这一个标签："No signal"，加它的 note（原因）和 origin |
| 一个标签 | 一个 `<details>`：小标签，然后是 "high confidence · real"。展开后显示这个标签依据的消息，写明谁写的、什么时候、以及 "real"。服务器已经遮掉文字里的电话和邮箱，并替换了线索的姓；页面再用 `esc()` 处理 |

展开的标签在页面因新数据重绘时会收起；页面只在 `state.json` 有变化时才重绘。

不在页面里的：标签清单、批准清单、接受新标签、30 条抽查。这些都是命令（`python -m runtime tags`）。

## 第 7b 块（2026 年 12 月 22 日）：抽屉里的对话

真实线索的抽屉有两个标签页：Overview 和 Chat。数据随 `GET /api/state` 一起来：`leads[].chat` 和 `leads[].talk`（`core/state.py`；见 `../docs/handover/piece-7b-handover.md`）。三个新请求：`POST /api/leads/<id>/say`、`/hand-back`、`/advance`（`core/serve.py`、`core/chat.py`）。在 `index.html` 里搜索 `piece 7b`（13 处标记）和下面的名字。CSS 类以 `lc-` 开头，在 `.lm-empty` 旁边。

| 什么 | 怎么做的 |
|---|---|
| 标签页 | `liveChatTabs(tab)`，由 `renderTaskDrawer` 画在抬头下面，只用于真实线索。当前标签页是 `state.drawer.tab`（`'chat'`，其他值都是 Overview）；点 `[data-lctab]` 会设置它 |
| Overview 的时间线 | `livePeople()` 为 `l.chat` 的每一行加一条 `hist`，由 `liveChatEntry(l, c)` 生成："<名字> wrote · typed"、"Growth Agent replied · simulated"、"Booked a time · typed"、系统行。点开后通过 `renderEntryBody` 里的两种气泡 `cout` 和 `cin` 显示消息 |
| Chat 标签页 | `liveChatHtml(p)`：先是 `l.events` 里的真实消息，然后是 `l.chat`，然后是还没送达的定时消息，画成虚线气泡（"Draft"、"Approved · not delivered"；对话结束后隐藏），最后是正在发送的消息（"sending…"）。每个气泡的抬头有谁、渠道、时间（`liveDay`）和来源。正文是 `.td-body.lc-body`，所以抽屉自己的滚动代码照常工作 |
| 输入框 | `textarea[data-lcfield]`。打的字由 `input` 监听器存在 `LIVE.chat.value` 里，重画后放回去（在 `render` 的抽屉部分和 `liveActSync` 里）；焦点保留。回车发送，Shift+回车换行（一个 `keydown` 监听器） |
| 发送 | `liveChatPost(who, what, text)` 向 `/api/leads/<who>/<what>`（`say`、`hand-back`、`advance`）发请求，然后调用 `liveFetch()`。请求运行期间 `LIVE.chat.busy = { who, what, text }`：所有对话控件都禁用，轮询会随着服务器写入显示新消息。被拒绝时原因放进 `LIVE.chat.note`，没被接受的消息放回输入框 |
| 按钮 | "Send as <名字>"（`data-lcsend`）；`talk.paused` 时显示 "Hand back to the simulator"（`data-lcdo="hand-back:<id>"`）；线索有模拟客户或还没选出任何模拟客户时显示 "Continue with the simulated customer"（`data-lcdo="advance:<id>"`）。已结束的对话没有输入框 |
| 已批准的消息下方 | `liveActHtml(m)` 加了 "Deliver to the simulated customer"（同一个 `advance` 请求）。Approve 按钮下面的提示不再说没有模拟器 |
| 滚动 | Chat 标签页在打开时和有新消息时跳到最新一条（`LIVE.chat.seen` 对比 `data-lccount`）；其他时候保持原位 |

`LIVE` 不是全局变量：在浏览器控制台里请改读 `/api/state`。在这一块之前启动的 `serve` 不发送 `chat`；这时页面显示空对话，重启服务器后恢复。

不在页面里的：选择哪些线索被模拟，以及模拟客户除态度之外的人设。重置模拟从有了重置按钮起就在页面里了（见下）。

## 重置按钮（2026 年 12 月 22 日）

"Reset the simulation"是 Memory 页面上的"Settings · Simulation"卡片，在 API key 卡片下面：`liveResetCard()`，加在 `liveSettings()` 的末尾。在 `index.html` 里搜 `reset button`（2 处标记）。新增一个请求：`POST /api/simulation/reset`，请求体 `{}`（`core/serve.py` → `simulator.reset_counts`，和 `simulate --reset` 是同一段代码；见 `../docs/handover/reset-button-handover.md`）。不调用模型。

| 内容 | 做法 |
|---|---|
| 状态 | `LIVE_RESET = { ask, busy, note }`，在 `liveResetCard` 旁边 |
| 确认 | 第一次点击（`data-lrdo="ask"`）只显示一句话，说明清掉什么、保留什么，以及"Yes, reset"（`data-lrdo="yes"`）和"Cancel"（`data-lrdo="cancel"`）。它画在卡片里，不是浏览器弹窗 |
| 发送 | `liveReset('yes')` 发出请求，关掉正在进行的草稿操作和聊天提示，调用 `liveFetch()`，然后显示返回的数量：清掉的对话、消息、预约、标签，以及保留的你自己的操作 |

## T1（2026 年 12 月 22 日）：任务上的渠道表

在 `index.html` 里搜索 `piece T1`（2 处标记）。细节见 `../docs/handover/piece-t1-handover.md`。

| 内容 | 做法 |
|---|---|
| 表格 | `liveChannelsHtml()`，在 `liveNums` 旁边。每个来源一行，外加一行“All”：线索数、已预约、预约率、未预约、第一小时之后预约的、30 天以前的、店员发过短信的、客户写过消息的。数据没给出的比率（不到 20 条线索）留空 |
| 画在哪里 | `view.data.live` 有值时，`renderNums(view)` 把它加在任务数字的下方。它属于 `nums` 这一块，所以和数字一起重画 |
| 数据 | `state.json` → `funnel.channels`（`core/state.py`，来自 `core.leads.channel_table`）。只用真实数据；只有计数和比率，不出现任何一条线索。这个字段不存在时（这一块之前写的 `state.json`）什么都不画 |
| 页面上没有的 | 网页来源表（只在 `leads.json` 的 `funnel.web_sources` 里）和 `leads --signals` 的历史表 |

线索抽屉里“标签背后的消息”现在显示清洗后的文本（`core/textclean.py`）；页面代码没有为此改动。

## T2（2026 年 12 月 22 日）：标签上的具体内容，以及状态一行

在 `index.html` 里搜 `piece T2`（2 处标记）和 `liveStatusHtml`。细节见 `../docs/handover/piece-t2-handover.md`。没有新的 CSS：这几行沿用第 6 块的 `lt-` 类。

| 内容 | 做法 |
|---|---|
| 标签上的具体内容 | `liveTagsHtml(l)`：带具体内容的标签显示为 "Limited times: Sat, morning" 或 "Special requests: no shaving"（`tag.specifics`，由服务器拼好）。需要具体内容却没有的标签，在可信度旁边显示 "specifics missing"（`tag.specifics_missing`）。点一下仍然展开标签背后的那条消息 |
| 数据：标签 | `state.json` → `leads[].tags[]` 新增 `days`（`mon` 到 `sun` 的列表）、`part_of_day`、`detail`、`needs`、`specifics`、`specifics_missing`。服务器会给 `detail` 和 `specifics` 打码；页面再用 `esc()` 处理 |
| 状态一行 | `liveStatusHtml(l)`，由 `liveTagsHtml` 画在 "Lead tags" 上面。一个状态小标签（满意绿色、中性灰色、困惑蓝灰色、不满琥珀色、生气红色），有投诉标记时再加一个红色的 "Open complaint"，后面是 "since <日期> · <来源>"。展开后：状态背后的那条消息、投诉是模型读出来的还是关键词扫描发现的，以及 "Clear status" 按钮 |
| 数据：状态 | `state.json` → `leads[].status`：`null` 表示未知（显示 "Unknown · the customer has written nothing"，或 "not tagged yet"）；否则是 `{ key, label, origin, open_complaint, complaint_source, since_local, set_local, cleared, cleared_local, evidence }`，其中 `evidence` 是 `{ text, from, at_local }` 或 `null`。名称来自 `tags.yaml`（`statuses`）；因为这一行已经叫 "Status"，页面会去掉名称开头的 "Status: " |
| 清除 | 按钮带 `data-lcdo="clear-status:<线索 id>"`，所以沿用已有的对话处理函数，发 `POST /api/leads/<id>/clear-status`，内容是 `{}`（`liveChatPost`）。只改本地的一行；不调用模型，不联系任何人。之后这一行显示 "Cleared by you on <日期> · it was <状态>"；客户发来下一条消息时会重新设置状态，用同样的消息再跑一次 `tags --run --again` 则不会 |
| 数量 | `state.json` 顶层的 `tags` 新增 `statuses`、`open_complaints`、`statuses_cleared`、`specifics`、`tags_without_action`、`tags_with_rule`。页面还没有显示 |

页面上没有的：手动设置或改正状态（第 8 块之后）、状态的历史、标签的动作和规则（T3 才用到）、编辑 `tags.yaml`。

## T3（2026 年 12 月 22 日）："Needs you" 里的确认项、被扣下的回复、没有消息的 lead

在 `web/index.html` 里搜索 `piece T3`。

| 部分 | 位置和做法 |
|---|---|
| 数据 | `state.json` → 顶层 `needs_you`（列表）和 `held_by_status`（各原因的数量）；每个 lead 的 `needs_you`（该 lead 的同样几项）和 `has_pet`。一项是 `{ kind, lead_id, reason, label, ... }`，`kind` 为 `stop`（等用户确认的"不要联系"标签）、`status`（生气、未结投诉或转交标签：lead 归用户处理）或 `reply`（agent 给不满客户写的回复，被扣下；带 `held_id` 和遮蔽后的 `text`） |
| 确认行 | `liveAskRow(n)` 画一项；`liveNeeds` 把它们列在已转交的对话上面；`liveNeedsOpen` 把它们计入 "Needs you" 的数字 |
| "不要联系" | 两个按钮："Confirm: do not contact"（`data-lcdo="confirm-stop:<lead id>"`）和 "Not a stop request"（`data-lcdo="not-a-stop:<lead id>"`）。它们通过 `liveChatPost` 以 `{}` 请求 `POST /api/leads/<id>/confirm-stop` 和 `/not-a-stop`。只写本地记录 |
| 被扣下的回复 | "Approve"（`data-lcdo="approve-reply:<lead id>"`）、"Edit"（`data-lhedit`）和 "Reject"（`data-lhreject`）。Edit 和 Reject 用 `window.prompt` 询问文本或原因（能用的最简单做法，以后可以换成正式的输入框），并把 `{ text }` 发到 `/edit-reply` 或 `/reject-reply`。服务器拒绝时（文本没过护栏，或停止标签还没确认）通过 `LIVE.flash` 显示 |
| 状态项 | 一个按钮 "Open the lead"（`data-lawho`），打开该 lead 的抽屉。状态被清除（T2 的按钮）或投诉结束后，lead 从列表里消失 |
| 没有消息 | `liveTagsHtml(l)`：双方都没有消息的 lead 显示 "No messages yet · known: ..."（来源、是否有宠物记录），而不是 "No signal" |

页面上没有的：编辑标签的动作或规则、编辑文本用的输入框、用户对停止标签的回答历史。

## T4（2026 年 12 月 22 日）：列表里的 lead 优先级

在 `web/index.html` 里搜索 `piece T4`。这些函数紧跟在 `livePeople` 后面。

| 部分 | 位置和做法 |
|---|---|
| 数据 | `state.json` → 每条 lead 的 `priority`：已关闭的 lead 是 `null`；打开但不参加排序的是 `{ ranked: false, excluded, label, needs_you }`；其余是 `{ ranked: true, band, band_label, rule, backed_by, backed_label, reason, origin: "real", position, shown }`。`position` 是这条 lead 在处理顺序里的位置。`shown` 是 `null`，或者是用模拟或手打对话的数据算出的同一组字段，带那个来源。顶层 `priority`：`ranked`、`excluded`、`by_band`、`by_rule`、`excluded_by_reason`、`rules`（每条带 `text` 和 `backed_label`）、`band_labels`、`excluded_labels`。只用真实数据。`queue` 按处理顺序排列 |
| 排序 | 新增排序项 "Priority"，在真实列表的 Sort 菜单里排第一，也是默认项（`taskUi`）。`livePriPlace(l)` 给出位置：先是不参加排序、需要用户处理的 lead，然后按 `position`，然后是其余的。其他排序项和之前一样 |
| 行 | `livePriLine(l)` 在 `renderPersonLine` 里给名字下面加一行：档位标签（高是绿色、中是琥珀色、低是灰色）和理由；不参加排序的 lead 显示 "Needs you" 和原因。有对话档位时显示那个档位和它的来源，旁边是 "(real: ...)" |
| 抽屉 | `livePriInfo(l)` 在 lead 的事实里加一行 "Priority"：档位、理由、规则的依据，以及 "It only orders the list" |
| 框 | `livePriorityHtml()`，在渠道表上方（`renderNums`）：各档数量、多少条不参加排序和原因、一句话说明哪些规则有历史数据支持、哪些是店主的判断，以及放在 `details` 元素里的规则本身 |

来自 `state.json` 的每个字符串都经过 `esc()`。理由那一句由服务器用时间长短和标签名称拼出并在那里打码；绝不包含消息原文。

页面上没有的：编辑规则（规则在 `rules.yaml` 里）、按档位筛选、Dashboard 草稿行上的档位（草稿按处理顺序排列，没有标签）。

## 第 8 块（2026 年 12 月 22 日）：Ask 面板

在 `web/index.html` 里搜索 `piece 8`（6 处标记）。右侧由 “Ask” 按钮打开的聊天，现在是真正的 Ask 面板：用户以店主身份提问，由服务器回答（`../docs/handover/piece-8-handover.md`）。演示里按脚本走的聊天（`chatAsk`、`ASKS`、规则对话、设置对话）还在文件里，但永远不会被执行到。

| 部分 | 位置和做法 |
|---|---|
| 状态 | `LIVE_OWNER = { busy, topics, intro, note }`，在 `liveKeyLoad` 旁边。消息用的是演示自己的 `state.chat.msgs`，所以聊天只保存在页面里：刷新后就清空 |
| 主题 | 启动时 `liveOwnerLoad()` 读取 `GET /api/ask/topics`，在聊天最上面放一条消息：面板能做什么，然后每个主题一个按钮（`data-lask="<key>"`），由 `liveOwnerTopics()` 画出。点一下就提问该主题的示例问题。底部的 “What can I ask?”（`data-ltopics`）会再加一次这个清单 |
| 提问 | `chatSubmit(text)` 现在只调用 `liveOwnerAsk(text)`。它加上用户的气泡，显示输入中的点，用 `{ question }` 请求 `POST /api/ask`，再加上答案。没有密钥时它会说明，并且不发请求。服务器的拒绝会作为气泡的文字显示 |
| 一个答案 | `answer`（服务器已在线索代号旁放上名字并打码；页面用 `esc()` 处理，并把换行变成 `<br>`），有提案时接着是 “Saved as proposal N”，答案涉及的每条线索一个 “Open <名字>” 按钮（`data-lawho`，最多 6 个），最后是主题 |
| 提案 | `liveOwnerFoot()` 根据 `state.json` → `proposals` 画聊天的底部：每条等待中的提案带它的文字、原因、Accept 和 Decline（`data-lprop="accept:<id>"`、`"decline:<id>"`），然后一行说明接受和拒绝了多少条。`liveOwnerDecide(id, what)` 用 `{}` 请求 `POST /api/proposals/<id>/accept` 或 `/decline` |
| 样式 | `.lo-topics`、`.lo-note`、`.lo-prop`，以及 `.chat-replies` 的最大高度 |
| 数据 | `state.json` → 顶层 `proposals`，最新的在前：`id`、`kind`（rule 或 memory）、`change`、`reason`、`question`、`status`（proposed、accepted、declined）。没有名字：服务器已清洗并打码 |

`renderChat()` 不再画演示的快捷回复和预设问题：底部是 `liveOwnerFoot()`。输入框的占位文字是 “Ask about your leads, or ask for a rule change…”。

页面里没有：刷新后的聊天历史、带文字的已回答提案清单（只显示数量）、接受前修改提案。

### 提案生效（2026 年 12 月 22 日）

在 `web/index.html` 里搜索 `apply proposals`（2 处标记：样式，以及 `LIVE_OWNER` 上方的注释）。现在接受一条提案会改店铺的文件，范围是固定清单上的设置（`../docs/handover/apply-proposals-handover.md`）。上面的 “Proposals” 和 “The data” 两行描述的是这之前的页面；变化如下：

| 部分 | 在哪里、怎么做 |
|---|---|
| 状态 | `LIVE_OWNER.confirm`：当前打开了确认页的那条 B 组提案的预览，或 `null`。只保存在页面里：刷新后确认页关闭，提案仍在等待 |
| 一条回答 | 回答下面那一行会说出设置的名字：“Saved as proposal N: <标题>, <旧值> → <新值>”（某一步的文案只显示标题） |
| 等待中的提案 | `liveOwnerFoot()`：开头显示设置的 `title`，然后是 “New value”，再用一行说明点 Accept 会怎样：立刻生效（A 组）、先确认（B 组），或只做记录（没有设置） |
| Accept | `liveOwnerDecide(id, 'accept')` 发 `POST /api/proposals/<id>/accept`。回答里有 `applied`：提示说明改了什么、在哪个文件、重建之后任务里的数量。回答里有 `needs_confirm`：`preview` 存进 `LIVE_OWNER.confirm`，这张卡片变成确认页。回答里 `applied: null`：“已记录” |
| 确认页 | 画在这条提案卡片原来的位置（`.lo-prop.confirm`）：标题、Now、New、File、`preview.touches` 里每个数量一行、“Confirm change”（`data-lprop="confirm:<id>"`，带着预览里的 `{ seen }` 发 `/confirm`）和 “Cancel”（`data-lprop="cancel:<id>"`，什么都不发） |
| 已生效的修改 | 卡片 “Applied changes”，来自 `state.json` → `changes`（最新 5 条）：摘要和 “Undo”（`data-lprop="undo:<修改的 id>"`，发 `POST /api/changes/<id>/undo`）；已撤销的显示 “Undone”，摘要加删除线；`can_undo` 为 false 时显示 “Changed again since” |
| 数据 | `proposals[]` 多了 `applies`、`setting`、`target`、`group`（A 或 B）、`title`、`new`。新增顶层 `changes[]`，最新的在前：`id`、`proposal_id`、`summary`、`file`、`setting`、`applied_at`、`undone`、`can_undo` |
| 样式 | `.lo-prop.confirm`、`.lo-diff`、`.lo-change` |

界面文字是英文。页面里没有：最新 5 条之外的已生效修改、等待中的 A 组提案的旧值（回答那一行显示过一次）、被拒绝的请求（只显示 agent 那句固定的话）。

仍是演示自己的内容：任务的流程图、步骤、文案和 Settings，以及 Dashboard 上的 "Passed on to you"。

## Sim-replies（2026 年 12 月 22 日）：“Booked by the agent”

在 `index.html` 里搜 `sim-replies`。

| 什么 | 怎么做的 |
|---|---|
| 线索任务上的数字“Booked by the agent” | `liveBooked()`，在 `liveNums` 旁边。它统计 `state.leads` 里 `shown_state` 是已预约、且 `shown_state_origin` 不是 `real` 的线索：也就是被模拟或手打对话约上的线索。数字下面：按来源的计数和“not a real booking”，为 0 时是“Nothing has been sent”。以前是写死的 0 |
| Dashboard 卡片的状态行 | 数字大于 0 时，`liveDashCard` 加上“N booked in the simulation (…)” |

旁边的真实数字（`task.by_state`、漏斗）没有变：模拟里约上的线索在那里仍然按真实状态计数。点这个数字和以前一样打开 Done 标签页并筛选“Booked”。`state.json` 没有改：页面读的是本来就有的字段。

没有在浏览器里检查：数字大于 0 的样子（账本里没有模拟预约）。为 0 时页面加载没有脚本错误。详见 `../docs/handover/sim-replies-handover.md`。

## 线索跟进规则（2026 年 12 月 22 日）：设置弹窗里两个真实控件

在 `index.html` 里搜 `lead follow-up rules`（6 处标记）。弹窗是 demo 的 `blkPanel`；其中两个控件现在读写店铺 `rules.yaml` → `lead_follow_up`。弹窗里其余部分仍是 demo 的内容，不改变任何真实规则。

| 内容 | 做法 |
|---|---|
| 线索时间窗 | Who 面板，“How long ago”。对线索任务，`whoPane` 调用 `liveWindowChips()`，不再画 demo 的选项：“Last 3 months”（90）和“Last 30 days”（30），来自 `LIVE_WINDOWS`；选中的那个是 `state.json` → `task.work_window_days`。手工在 `rules.yaml` 里写的其他数字会显示成第三个选项。线索任务不再画“Just came in”：它背后没有真实规则 |
| 店里最后一次联系之后的等待 | 第一步，“Last contact”一行：`liveWaitRow()`，在 `blkPane` 里当这一步是线索任务的第一步（`share`）时加上。一个数字框（`data-lfwait`），0 到 30，值是 `task.wait_after_shop_contact_days`；下面写现在有多少条线索因此在等（`task.waiting_for_shop_contact`） |
| 保存 | `liveRuleSave(change)` 把 `{window_days: N}` 或 `{wait_after_shop_contact_days: N}` 发到 `POST /api/rules/lead-follow-up`，然后重新读状态。选项一点就保存（点击处理里的 `data-lfrule`）；数字在 `change` 时保存，不是 0 到 30 的整数会在页面里被拒绝。`LIVE_RULE` 存“正在保存”标记和保存后显示的那一行 |
| 左边的“Leads”卡片 | `whoSay` 对线索任务显示真实的时间窗 |

Who 面板不再改 demo 自己的 `t.who.age`；弹窗里的 Ask 面板（“Which leads?”）和输入的筛选仍会改它，但它不改变任何真实规则。

在另一个端口的浏览器里检查过，保存请求由浏览器里的替身应答：两个控件都能显示、发出正确的请求并显示应答；没有脚本错误。没有检查：真实保存，以及页面显示 90 天（磁盘上的 `state.json` 比这一块旧）。详情：`../docs/handover/window-3mo-handover.md`。

## Sim settings（2026 年 12 月 22 日）：卡片“Settings · Simulated customers”

Memory 页面上的第三张卡片，在“Settings · Simulation”下面：`liveSimCard()`，加在 `liveSettings()` 末尾、`liveResetCard()` 之后。在 `index.html` 里搜索 `sim settings`（4 处标记）；CSS 类以 `ls-` 开头。它显示并编辑顾客模拟器扮演的内容：店铺的 `attitudes.yaml`。请求：`GET /api/simulation/customers` 和 `POST /api/simulation/customers`（`core/serve.py` → `core/simedit.py`；见 `../docs/handover/sim-settings-handover.md`）。不调用模型。

| 内容 | 做法 |
|---|---|
| 数据 | 不在 `state.json` 里。卡片第一次绘制时 `liveSimLoad()` 读 GET：`{ file, settings, customers, tags, statuses, limits }`。每次保存的回答内容相同，直接替换 `LIVE_SIM.data`。服务端已遮蔽文字；页面再过一遍 `esc()` |
| 状态 | `LIVE_SIM = { data, asked, failed, open, edit, set, gone, busy, note }`。`edit = { was, label0, f }` 是表单（`was` = 正在编辑的 key，新顾客为 `null`）；`set` 存正在输入的两个数字；`gone` 是删除前询问用户的那个 key |
| 输入 | 表单字段带 `data-lsf="<字段>"`，两个数字带 `data-lsset`。文档的 `input` 处理函数调用 `liveSimType(el)`，只存值不重绘；表单从 `LIVE_SIM` 绘制，所以重绘（状态轮询）不会丢掉已输入的内容 |
| 点击 | 只用一个属性 `data-lsdo`，由 `liveSimDo(what)` 处理：`open`、`add`、`edit:<key>`、`cancel`、`tag:<key>`（表单里的标签按钮）、`remove:<key>`、`remove-yes`、`remove-no`、`set`（两个数字）、`save`、`reload` |
| 保存 | `liveSimDo` 只发 `{ settings }`、`{ customer, replaces }`、`{ remove }` 三者之一。回复比例按百分比输入，按 0 到 1 发送。被拒绝时显示服务端的那句话，表单保持打开，已输入内容保留 |
| 带旧字段的顾客 | 服务端给 `by_hand: true`：这一行没有 Edit 按钮，只有 Remove |

保存后卡片不调用 `liveFetch()`：`state.json` 里没有东西变。

在浏览器里检查过，端口 8793，用测试的虚构店铺、临时文件夹：列表、编辑、新增、删除、两个设置、被拒绝的电话号码；没有脚本错误。没有检查：窄窗口，以及对真实店铺文件的保存。

## Auto sim（2026 年 12 月 23 日）：批准后，模拟对话自己运行

在 `index.html` 里搜索 `auto sim`。批准通过后，服务器把消息送给该线索的模拟顾客，并在后台运行这个对话（`core/autorun.py`；见 `../docs/handover/auto-sim-handover.md`）。页面自己不调用模型。新增一个路径：`GET /api/simulation/auto-run` → `{ on, active, runs: { 线索 id: { state, why, message, result, outcome } } }`，以及向同一路径 `POST` `{ on }` 来保存开关。

| 内容 | 做法 |
|---|---|
| 状态 | `LIVE_AUTO = { on, loaded, runs, timer, busy, note }`，在 `liveFlashHtml` 旁边。`liveAutoRun(who)`、`liveAutoActive(who)`（排队或运行中） |
| 批准或编辑之后 | `liveActSend` 把回答里的 `run` 存到回答里的 `lead_id` 下面，并启动 `liveAutoFetch` |
| 跟随一次运行 | 有运行在排队或运行时，`liveAutoFetch()` 每 `LIVE_AUTO_MS`（1.5 秒）问一次，都没有了就停。发现有运行在上次查看之后结束了，就调用 `liveFetch()`，所以列表、抽屉和 "Needs you" 显示新状态。聊天本来就通过对 `/api/state` 的普通轮询逐条出现 |
| 线索上的那一行 | `liveAutoHtml(who)`：“Simulated conversation in progress…”、“waiting its turn…”，或运行失败（`la-err`）、被跳过（`la-hint`）时服务器给的句子。运行顺利结束时什么都不显示。`liveFlashHtml(who)` 把它接在后面，所以凡是显示线索拒绝提示的地方都会显示它：抽屉的 "Planned" 行（现在下一步只是排了时间时也显示）和 "Needs you" 里该线索的那一行 |
| 行已经不在时的 "Needs you" | `liveNeeds()` 加了一个部分（`auto`）：对每条运行在排队、运行中、失败或被跳过、而自己那一行已经不在的线索，显示名字和那一行 |
| Chat 标签页 | 状态句子会说该线索进行中或排队中 |
| 手动按钮 | 该线索的运行在排队或运行中时，`liveActHtml` 隐藏 "Deliver to the simulated customer"；运行失败、被跳过或开关关着时它会回来 |
| Approve 下面的提示 | `LIVE_AUTO.on` 时说对话会自己运行，否则是以前那句 |
| 开关 | `liveResetCard()`（卡片 "Settings · Simulation"）顶部的一个复选框（`data-lauto`）。`liveAutoSet(on)` 发送并重画；保存失败时显示一句话，复选框在下次重画时恢复原样 |
| 重置 | 重置成功后 `liveReset` 清空 `LIVE_AUTO.runs`。运行期间的重置被服务器拒绝（409 `busy`）；卡片显示服务器的句子 |

服务器的句子都是固定文字，不含线索数据；和别处一样用 `esc()`。

## 预览

在 `growth-agent-runtime/` 下运行 `python -m runtime serve`，然后打开 `http://127.0.0.1:8775/`。改代码之前启动的 `serve` 仍在跑旧代码（页面是从磁盘读的，服务器不是）：要重启它。在 Claude Code 里：`../../.claude/launch.json` 的 `growth-agent-web` 运行的是同一条命令。
