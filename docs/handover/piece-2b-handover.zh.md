# 第 2b 块交接：本地服务器和页面里的真实数据（2026-12-22）

什么时候读：要改本地服务器、`state.json` 或页面展示真实线索的方式（第 2b 块）时读，或开始第 3a 块时读。

英文原文：`piece-2b-handover.md`（AI 只读写英文版）。

按 `growth-agent-runtime/docs/plan.md` 的第 0、1.4、1.6、1.10、1.11 节和第 4 节的 2b 行搭建。下面只有计数。

## 命令（在 growth-agent-runtime/ 下运行）

- `.venv/bin/python -m runtime serve`：从快照重新生成 `leads.json` 和 `state.json`，然后在 `http://127.0.0.1:8775/` 提供页面。按 Ctrl+C 停止。`--port N` 换端口；`--no-rebuild` 直接用已有的 `state.json`。
- `.venv/bin/python -m unittest discover -s tests`：32 个测试（第 1 块 19 个，新增 13 个）。
- 在 Claude Code 里预览：仓库根目录 `.claude/launch.json` 里的 `growth-agent-web` 现在运行的就是 `serve`，端口 8775。

## 做了什么

| 部分 | 位置 | 说明 |
|---|---|---|
| 状态生成器 | `growth-agent-runtime/core/state.py` | `build_state(shop, monitor, con)` 是纯函数：输入 `leads.json` 的内容和一个只读的快照连接，输出状态数据。`write_state(shop)` 刷新 `leads.json`，生成状态，写到 `data/<shop>/state.json`（只有本人可读写），整个文件一次替换 |
| 服务器 | `growth-agent-runtime/core/serve.py` | 只用标准库，没有新增依赖。绑定 127.0.0.1（写死的常量，不是选项）。只接受 GET。Host 名不对的请求返回 403。提供 `web/` 里的页面文件（不含说明文档）和 `GET /api/state`；后者每次请求都从磁盘读，带 ETag |
| 命令 | `growth-agent-runtime/runtime/cli.py` | `_add_serve` |
| 页面 | `growth-agent-runtime/web/index.html` | 搜 `piece 2b`（8 处有标记），以及 `view.data.live` / `p.live`。细节见 `growth-agent-runtime/web/live-agent-notes.md` |
| 测试 | `growth-agent-runtime/tests/test_state.py` | 用内存里的假快照；服务器测试用临时文件和空闲端口。不碰 Redshift，不调模型 |

## state.json

| 键 | 内容 |
|---|---|
| `as_of` | `utc`、`local`、`label`、`timezone`。快照里最早的一次拉取时间 |
| `clock` | `week_start_local`（数据日期所在那一周的周一）和 `now_min`：从那个周一 00:00 起算的分钟数，店铺时间。这是页面自己的时间刻度 |
| `funnel` | 只含真实数据：2026-07-17 以来的线索数、已预约、未预约、比例、按状态、按来源，以及未预约线索按状态的分布。`origin: real` |
| `task` | 新线索任务：Agent 处理的线索数、按状态、能发短信和不能发短信的数量、同意等级、跳过的数量。`origin: real` |
| `leads` | Agent 处理的每条线索一项：`id`（`c<customer_id>`）、`origin`、名字（不含姓）、宠物（名字、品种）、来源、创建时间、天数、状态和 `state_origin`、同意等级和说明、能否发邮件、团队发过的短信数、在线预约停在哪一步，以及 `events` |
| `leads[].events` | `created`、`staff_text`、`auto_text`（MoeGo 自动发的）、`inbound`；每条有 `at_min`、`at_local`、`channel`、`text`、`origin` |
| `version` | 内容的哈希值 |

## 在 2026-12-22 17:42 UTC 的快照上的结果

- 页面和 `leads --monitor` 一致：Agent 处理 45 条线索（16 条未联系，22 条已联系未回复，7 条已回复未预约）；24 条能发短信，21 条不能。漏斗：581 条线索，346 条已预约，235 条未预约。
- `state.json` 里的事件：45 条创建，29 条员工短信，60 条自动短信，7 条客户来信。45 个抽屉里有 42 个至少显示一条消息。10 条线索没有宠物记录。
- 消息正文里有 22 个电话号码被遮盖；任何正文里都没有邮箱地址，也没有 10 位以上的连续数字。

## 这一块做的决定

- **页面上的个人信息。** 方案没有写，所以按任务说明的规则：只显示主人的名字（不含姓）和宠物名（加品种）。姓、电话、邮箱根本不读取。消息正文会显示，因为方案 1.10 要求抽屉里能展开每条消息；正文里的电话和邮箱由 `mask()` 遮盖。
- **所有处理中的线索都在 In progress 标签下**，每条用真实状态做标签。演示版的 “Up next” 标签没有用，因为在第 3a 块之前线索没有任何计划中的动作。
- **页面的时钟不走。** 线索数据没有脚本，所以演示版的时间引擎保留但不动；`state.sim.now` 取自 `clock.now_min`。
- **去掉了：** Dashboard 的 “Plans with an end date”（讲的是已隐藏的任务，结果是编的）。
- **仍是演示内容：** Memory、Ask 聊天、任务的流程图、步骤、话术和 Settings（它的 Skip 列表里是编的客户名），以及 Dashboard 的 “Passed on to you”（12 月 14 日的真实店铺数字，不是来自快照）。任务名旁边的状态标签仍写着 “Running”，但其实什么都没发。

## 检查过的，和没检查的

在浏览器预览里按桌面宽度检查过：`serve` 能启动，只监听 127.0.0.1；页面打开就是就绪状态；Dashboard 的数字条和卡片、任务顶部的数字、45 行及其状态标签都和 `leads --monitor` 一致；点数字能筛选列表；45 个抽屉每个都能打开、有资料、没有电话和邮箱；每个页面都能看到数据日期；手动改 `state.json` 后约 3 秒页面就变了，没有刷新，打开着的抽屉也没关；说明文档不会被服务器提供；POST 被拒绝；页面没有控制台报错。检查完已停掉服务器。

没检查：窄屏和手机宽度（不在范围内）；Memory、Ask 聊天和 Settings 面板只确认了还和 2a 一样能打开；第二家店；`snapshot` 拉取进行中时的页面。

## 给第 3a 块

- 把台账的输出加进 `build_state`：线索的计划步骤和排队中的消息放在线索条目上，审批队列作为一个新的顶层键。页面里 `livePeople()` 把线索变成列表里的人：计划步骤给它 `next: { t, what }`，Agent 的消息加到 `hist`。抽屉里的 “Planned” 行和列表的 Next 列已经会画。
- 每条新记录都要带 `origin`。漏斗和任务计数必须只算真实数据（方案 1.6）：模拟结果单独放一块。
- 台账有变化后调用 `write_state(shop)`；开着的页面下一次轮询就能看到。`serve` 只在启动时重新生成。
- 六种线索状态来自 `core/leads.py`；它们在页面上的名称在 `core/state.py` 的 `STATE_LABELS`。页面的 `liveNums()` 只列了三种未完成状态：等台账能产生“已退订”和“已转人工”时，在那里加上。
- `state.json` 里的同意信息是第 1 块的等级（24 条 explicit，21 条 none，没有 flag-only）。方案要求在护栏依赖这些数之前先确认，这件事仍归第 3a 块。
- 新接口（批准、修改、评论、拒绝）加在 `core/serve.py`。现在只接受 GET；写接口要做同样的 Host 检查，并且只能在 127.0.0.1 上。
- “想要的服务”仍然不在快照里（见第 1 块的说明），所以抽屉里没有这一行。

## 文档

这一块已更新：`growth-agent-runtime/README.md` 和 `growth-agent-runtime/web/live-agent-notes.md`，以及它们的中文版；还有 `growth-agent-runtime/CLAUDE.md`（命令、目录说明，以及新增的 “The page and its data” 一节）。
