# Auto-sim 交接：批准后，模拟对话自己运行（2026-12-23）

在以下情况阅读本文件：要改用户在页面里批准草稿之后发生什么：该线索模拟对话的后台运行（`core/autorun.py`）、开关“Run the simulated conversation when I approve a message”、接口 `GET` 和 `POST /api/simulation/auto-run`、线索上的“进行中”提示，或对话运行时拒绝重置。

用户 2026-12-23 的决定：批准一条草稿就自动开始模拟对话。**没有新增或改动任何模型调用。**不联系任何人，不向 MoeGo 写任何东西，没有碰 Redshift。护栏没变；`core/guardrails.py` 没有改。下面只有数量。英文原文：`auto-sim-handover.md`。

## 用户看到什么

先重启 `serve`：这一块之前启动的服务器没有这段代码。

| 步骤 | 发生什么 |
|---|---|
| 批准一条草稿（或编辑后点 "Save and approve"） | 点击立刻返回。批准时护栏照常再跑一遍。如果通过了、开关也开着，服务器就把消息送给该线索的模拟顾客，并在后台运行这条线索的对话 |
| 运行期间 | 线索在 "Needs you"、抽屉的 Overview 和 Chat 标签页里显示 “Simulated conversation in progress…”；聊天一条一条地出现。别的对话正在运行时批准的线索显示 “waiting its turn”（排队中） |
| 结束时 | 页面自己读取新状态。对话停在它一贯会停的地方：已预约、不感兴趣、退订、转人工、一条回复被扣下等你（不满意的顾客）、线索直接交给你（生气、投诉）、顾客不再回复，或下一条定时消息等你批准 |
| 下一条定时消息 | 作为草稿等你。批准它，对话再次开始。任何东西都不会替你批准 |

开关在 Memory 页面的卡片 "Settings · Simulation" 里，在重置按钮上方：“Run the simulated conversation when I approve a message”。默认打开。关掉 = 以前的做法：批准的消息停在“已批准、未送达”，直到你点 "Deliver to the simulated customer"。

| 情况 | 页面说什么 | 草稿 |
|---|---|---|
| 没有 API key | 立刻显示 “Approved, not delivered: no API key is saved…” | 保持已批准；保存 key 之后手动按钮可用 |
| 模型用不了，或其他错误 | “Approved, but the simulated conversation stopped: …” | 如果还没送达，保持已批准；"Deliver to the simulated customer" 可以重试 |
| 这条线索没有模拟顾客 | “Approved. No simulated customer plays this lead, so nothing was delivered.” | 已批准，什么都没送达，和以前一样 |
| 你正在以这位顾客的身份打字（已暂停） | “Approved, not delivered: you are typing as this customer…” | 已批准；把线索交还给模拟器 |
| 护栏拒绝了这次批准 | 和以前一样的拒绝提示 | 被护栏撤回；不启动任何运行 |

## 做了什么

| 部分 | 位置 | 说明 |
|---|---|---|
| 后台运行 | `core/autorun.py`（新） | `start(shop, cid)` 把线索放进一个列表后立刻返回；一个工作线程把线索一条一条取出，调用 `chat.advance(shop, cid)`，也就是手动按钮背后的那段代码。还有 `view`、`forget`、`reset`、`enabled`、`set_enabled` |
| 服务器 | `core/serve.py` | `approval.act` 对 `approve` 或 `edit` 返回成功后，调用 `autorun.start`，把它的回答作为 `run` 加进响应。新增：`GET` 和 `POST /api/simulation/auto-run`。`POST /api/simulation/reset` 包在 `autorun.reset` 里。手动的 `advance` 或 `hand-back` 成功后调用 `autorun.forget` |
| 批准 | `core/approval.py` | `act` 多返回一个字段 `lead_id`。别的没变；它自己不启动任何东西 |
| 多线程写文件 | `core/state.py`、`core/leads.py` | `write_state` 加了一把锁（同一时间只有一个线程写 `state.json`）；`leads.json` 先写到临时文件再移过去，所以另一个线程读到的永远不是半个文件 |
| 页面 | `web/index.html` | 搜索 `auto sim`。细节在 `web/live-agent-notes.md` |
| 测试 | `tests/test_autorun.py` | 新增 17 个，共 515 个（之前 498 个） |

## 代码守住的规则

- **没有第二套对话逻辑。** `autorun.py` 只调用 `chat.advance`，不调用对话代码里的任何别的东西；有一个测试读它的源码来确认。送达、回复、预约、护栏和每一种停止，都是 `simulator.play` 和 `conversation.customer_says`，没有改动。
- **没有任何自动批准。** `play` 不带 `auto_approve` 运行。一次运行之后，批准记录只有用户自己的（有测试）。替模拟做批准的代码仍然只有 `simulate --auto-approve`。
- **来源。** 一次运行产生的每一行都是 `simulated`。真实漏斗和任务的数字没有变（有测试，也在浏览器里检查过）。
- **一次只跑一个对话，每条线索只有一个运行。** 只有一个工作线程。两个对话同时跑，可能把同一个空档提供出去并预约掉，所以不并行。一条线索在排队或运行时又被批准，不会启动第二个运行：这次运行结束后再跑它一次。
- **账本写入**仍然走 `ledger.session`（在 `chat._lead` 里）。测试里连续快速批准 3 条，结果是每条消息都已送达、数据库文件完好、`state.json` 完整。
- **重置：拒绝，不排队。** 有线索在排队或运行时（自动的或手动启动的），`POST /api/simulation/reset` 返回 409 `busy`（“A simulated conversation is still running. Wait until it is done, then reset.”）；什么都不会被重置。重置进行时不会有运行启动。重置之后旧的提示都清掉。
- **开关**是一个本地文件 `data/<shop>/page-settings.json`（`{"run_on_approve": true}`），只有所有者可读，不进 git，也不在店铺被 git 跟踪的内容里。文件不存在或读不了就当作打开。
- **页面从 `/api/simulation/auto-run` 拿到的**：线索 id、一个状态和固定的句子。没有消息文字，没有名字。意外错误只报告它的类型。
- **命令行没有变。** `approval.act`、`simulate` 和其他每个命令都不引入 `autorun`。

## 接口

| 请求 | 回答 |
|---|---|
| `GET /api/simulation/auto-run` | `{"ok", "on", "active", "runs": {"c<id>": {"state", "why", "message", "result", "outcome"}}}`。`state`：`queued`、`running`、`done`、`failed`、`skipped` |
| `POST /api/simulation/auto-run`，带 `{"on": true 或 false}` | 保存开关；回答同上。其他任何内容返回 400 `bad_fields`。写入检查和其他每个 POST 一样 |
| `POST /api/messages/<id>/approve` 和 `/edit` | 和以前一样，另加 `lead_id` 和 `run`（上面那条线索的条目；开关关着时是 `{"state": "off"}`） |

运行状态只保存在内存里。重启 `serve` 就忘了；没送达的已批准消息这时显示为“已批准、未送达”，带手动按钮。

## 在浏览器里检查过（2026-12-23）

用测试里虚构的店铺，放在临时文件夹里，模型用替身（每次调用等 1.5 秒），端口 8791。检查后这个服务器已停掉；用户的服务器和真实账本都没有碰。

| 检查 | 结果 |
|---|---|
| 连续批准两条草稿 | 1 个运行中，1 个排队；两个对话都没有再点任何东西就跑到了结束 |
| 线索上的“进行中” | 在 "Needs you" 和打开的抽屉里都显示；运行结束后消失，抽屉不用刷新就显示了结束的对话 |
| 没有 key | 失败的句子立刻显示在线索上；草稿保持已批准 |
| 开关 | 取消勾选：保存为关；勾选：又打开。卡片在 Memory 页面 |
| 来源 | 被检查线索的每一行聊天都是 `simulated` |
| 脚本错误 | 无 |

## 没有验证的

- **用真实模型和真实店铺跑一次。** 没有在真实账本上批准、送达或模拟任何东西。真实对话在后台要多久（每个对话大约 3 到 6 次模型调用）没有测过。
- 浏览器里的重置拒绝提示和“没有模拟顾客”那句话：两者都只通过接口测过。
- 在真实数据上连续批准很多条：它们一条一条地跑，所以最后一条要等前面全部跑完。没有计时。
- 运行到一半时停掉 `serve`：已经写入的行保留，剩下的不会发生；可以用 "Continue with the simulated customer" 让线索继续。没有试过。
- 手机宽度，按一贯的要求不测。

## 按默认做的决定

| 事项 | 现在 | 要改的话 |
|---|---|---|
| 多个对话并行 | 一次一个 | `autorun._work`；先让预约在两个对话抢同一个空档时也安全 |
| 运行期间重置 | 拒绝，并给出一句话 | `autorun.reset` |
| 开关存在哪里 | `data/<shop>/page-settings.json` | `autorun.FILE` |
| 运行期间的手动按钮 | 该线索排队或运行时隐藏；对另一条线索的手动请求仍然允许，和以前一样 | `liveActHtml` |
| 编辑后批准 | 同样启动运行 | `core/serve.py` 的 `approve`/`edit` 分支 |
| 一次运行的提示 | 保留到线索再次被批准、被手动推进或重置为止；重启后丢失 | `autorun._RUNS` |
