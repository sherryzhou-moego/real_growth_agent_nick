# 第 3b 块交接：页面里的审批，以及记忆（2026-12-22）

在以下情况阅读本文件：你要修改草稿的批准、编辑、拒绝或评论方式，服务器的写入接口，或店铺的记忆文件（第 3b 块），或者你要开始做第 4 块或第 5 块。

依据 `docs/plan.md` 的第 0、1.3（第 4 步）、1.6、1.7、1.10、1.11 节和第 4 节的 3b 行构建。没有调用模型。不发送、不送达任何东西：批准后的消息只是本地文件里的一行。下文只写数量。英文原件：`piece-3b-handover.md`（这份中文版只给用户看）。

## 用户能做什么

在页面里（`.venv/bin/python -m runtime serve`，然后打开 `http://127.0.0.1:8775/`），每条等待中的草稿都有四个按钮，在 Dashboard 的 "Needs you" 里，也在线索抽屉里草稿的下面。

| 按钮 | 效果 | 账本 | 记忆 |
|---|---|---|---|
| Approve | `draft` → `approved`。显示为 "Approved · not delivered" | 一行 `approve` | 不写 |
| Edit，然后 "Save and approve" | 用户的文字替换草稿的文字；`draft` → `approved`。原来的文字保留，并显示为 "Before your edit" | 一行 `edit`，带改前和改后的文字 | 一条 `edit` |
| Ask for a rewrite | 草稿仍是 `draft`，标记为等待重写。在第 5 块重写它之前，不能再对它操作 | 一行 `comment`，带评论 | 一条 `comment` |
| Reject | `draft` → `rejected`，带原因。`plan` 不会再给这条线索排这一步 | 一行 `reject`，带原因 | 一条 `reject` |

每条草稿只能操作一次。第二次操作、不存在的 id、不是草稿的消息都会被拒绝，并且什么都不改。

## 做了什么

| 部分 | 位置 | 说明 |
|---|---|---|
| 账本 | `core/ledger.py` | 新表 `message_actions`；`timed_messages` 多了三列：`original_text`、`rewrite_requested`、`rewrite_of`。结构版本 2；第 3a 块留下的文件在打开时会自动加上这些列（`_migrate`）。新方法：`act`、`actions`、`add_rewrite`。`reset_simulated` 也会清掉操作记录 |
| 审批 | `core/approval.py` | 服务器调用 `act(shop, id, action, text, note)`；`apply(...)` 是同一套逻辑，作用在已打开的账本上，测试用它。校验、占位符、护栏、记忆条目都在这里 |
| 记忆 | `core/memory.py`，文件 `shops/<shop>/memory/feedback.jsonl` | `add`、`load`、`remove`、`as_text`、`scrub`。文件在写入第一条时才创建；现在还不存在 |
| 服务器 | `core/serve.py` | `POST /api/messages/<id>/approve`、`/edit`、`/reject`、`/comment` |
| 页面数据 | `core/state.py` | 新的键，见下文 |
| 页面 | `web/index.html` | 搜 `piece 3b`。细节见 `web/live-agent-notes.md` |
| 测试 | `tests/test_approval.py` | 新增 26 个测试，共 110 个。用临时文件夹里一家虚构的店；真实的账本和记忆文件夹从不打开 |

## 代码守住的规则

- **状态没有变**：`draft`、`approved`、`delivered`、`rejected`（方案 1.2）。"等待重写"是 `rewrite_requested = 1` 的 `draft`，所以 `plan` 仍然看到一条等待中的消息，不会给同一条线索的同一步再排一条。
- **批准和编辑之前护栏会再跑一遍**，通过 `planner.evaluate`，和 `plan` 用的是同一个调用。不再通过的草稿不会被批准：它按 `plan` 的做法被撤回（`rejected`，原因 `guardrail:...`，拦截记录记在名为 `approve` 的一次运行下），服务器返回 409 和用文字写的原因，页面把原因显示在那条线索上。被拦住的草稿在点击之前页面就会显示出来：没有按钮，只有原因（`state.json` 里的 `message.blocked`）。
- **谁、什么时候、来源。** `message_actions` 的每一行都有 `actor`（`user`）、`at`、消息的 `origin`（现在是 `simulated`）、备注、改前和改后的文字、操作前和操作后的状态。
- **原因。** `timed_messages.reason` 以 `user: ` 开头表示用户拒绝，以 `guardrail:` 开头表示代码撤回，以 `rewritten: ` 开头表示被重写取代。只有 `guardrail:` 允许 `plan` 再排这一步。
- **账本里的文字和记忆里都没有名字。** 用户编辑的是填好名字的文字；`approval.to_placeholders` 在存储之前，把线索的名字、第一只宠物的名字和店铺的固定用语换回占位符。记忆条目经过 `memory.scrub`：电话和邮箱变成 `[phone]` 和 `[email]`，这条线索的名、姓和宠物名变成占位符。用户在评论里写到的其他人的名字挡不住：清洗只认得这条线索自己的名字。用户的备注在 `message_actions` 里按原样保存（本地，在 `data/` 下），在记忆文件里是清洗过的（记忆文件由 git 跟踪）。
- **记忆放在 `shops/<shop>/memory/`**，和方案 1.11 一致，不在 `data/` 下。条目里没有线索 id。

## 写入接口

四个接口都接收 JSON、返回 JSON：`{"ok": true, "message": {id, status, awaiting_rewrite, edited}, "memory_id", "delivered": false}`，或者 `{"ok": false, "why", "error", "detail"}`。

| 拒绝时返回 | 什么情况 |
|---|---|
| 403 | Host 头不是本服务器的地址；`Origin` 头不是本服务器的源；`Sec-Fetch-Site` 不是 `same-origin` |
| 415 | 请求体没有声明为 `application/json`（别的网站上的表单不经过预检发不出这种请求，而 `OPTIONS` 一律返回 405） |
| 404 | 没有这个接口、id 不是正整数，或没有这条消息 |
| 400 | 不是 JSON、有 `text` 和 `note` 以外的字段、值不是文字、编辑后为空或没有变化、缺少原因或评论、备注超过 500 个字符或文字超过 1,000 个字符 |
| 413 | 请求体超过 16 KB |
| 409 | 消息不是草稿、已经在等待重写，或被护栏拦住 |

从不发送任何 CORS 头。服务器仍然只绑定 127.0.0.1。`PUT`、`DELETE`、`PATCH` 不响应。

## state.json：新增了什么

| 键 | 内容 |
|---|---|
| `leads[].plan.message.state`、`state_label` | 给页面用的一个词和一句话：`draft`、`rewrite`、`approved`、`rejected`、`withdrawn`、`rewritten` |
| `leads[].plan.message.awaiting_rewrite`、`edited`、`original_text`、`note`、`actions`、`blocked` | 用户对它做了什么；`blocked` 是现在拦住这条等待草稿的护栏 |
| `queue[]` | 仍然是所有 `draft`。带 `awaiting_rewrite` 或 `blocked` 不为空的，不归用户批准 |
| `memory` | `file` 和 `entries`（最新的在前，每条带 `step_label`） |
| `simulated.approval` | 按 `state` 统计的消息数 |

`leads[].plan.status` 没有变：已批准的消息仍然是 `queued`（有一条消息在等），用户拒绝的是 `rejected`。真实数量（`funnel`、`task`）不动。

## 验证了什么，没验证什么

验证了：110 个测试全部通过。在浏览器预览里（桌面宽度），用备用端口上的 `serve` 和真实账本：批准了一条草稿，编辑并批准了一条，带原因拒绝了一条（先试了空原因，页面拒绝了），评论了一条。每一条都立刻在 "Needs you"、线索列表的 Next 一栏和抽屉里显示出新状态；账本里有四行操作记录，记忆文件里有三条带占位符的条目，其中没有这些线索的任何名字；Memory 页列出了这三条；刷新后一切都还在。在打开的表单里输入的文字经过两次轮询仍然保留。直接发给服务器的第二次操作被 409 拒绝，来自其他源的请求被 403 拒绝，非 JSON 的请求体被 415 拒绝。为了检查护栏，手工加了两条"用户扮顾客输入"的退订：页面显示了被拦住的草稿和原因，没有按钮；硬发过去的批准被拒绝，草稿被撤回，原因显示在页面上。控制台没有脚本错误；浏览器会把被拒绝的请求（409）记成一条"资源加载失败"，这是预期的。之后用测试前做的备份把账本恢复原样（16 条草稿等待，没有操作记录），删掉了记忆文件，重建了 `state.json`，并停掉了服务器。

没验证：窄屏或手机宽度；第二家店；两个浏览器标签页同一时刻对同一条草稿操作（只由账本里带条件的更新和"第二次操作"的单元测试覆盖）；页面上的 `add_rewrite` 路径，因为现在还没有东西调用它。

更早的会话在 8775 端口上启动的一个 `serve` 还在运行，没有动它。它跑的仍是旧代码，没有写入接口：使用按钮之前，先停掉它，再重新启动 `serve`。

## 给第 4 块（时段和预约）

- 在 `core/ledger.py` 里和其他表放在一起加新表，并提高 `SCHEMA_VERSION`；给已有的表加列时，把列写进 `_ADDED_COLUMNS`，这样 `_migrate` 会把它们加到用户现有的文件里。
- 新的写入接口先过 `Handler._write_ok()`，和 `do_POST` 的做法一样，用 `_json` / `_refuse` 应答。把它的路径加在 `_MESSAGE_ACTION` 旁边。
- `approval._LOCK` 让审批操作一个一个执行。预约的写入也应该加锁：服务器对每个请求用一个单独的线程应答。
- `Ledger.act` 是"只能操作一次"的写法：`UPDATE` 在 `WHERE` 里重复检查条件，并检查改动的行数。"同一个时段不能被预约两次"需要同样的写法。
- Schedule 页仍然是 `renderScheduleLive()`（空的）。"Needs you" 是 `liveNeeds()`；方案 1.10 还把"问店主"的事项和转人工也列在那里，留给后面的块。

## 给第 5 块（模型来写）

- **给提示词用的记忆**：`memory.load(shop)` 返回条目（`kind`、`step`、`channel`、`note`、`before`、`after`），`memory.as_text(shop)` 把它们变成一行行文字。`before` 和 `after` 用的占位符和存储的消息一样，所以可以原样发给模型。方案第 2 节的表里，"写定时消息"这个调用列了记忆。
- **按评论重写**：要重写的草稿是 `led.messages(statuses=["draft"])` 里 `rewrite_requested = 1` 的那些；评论是 `led.actions(message_id)` 的最后一行。写出新文字后调用 `led.add_rewrite(old_id, text, written_by="model")`：它把新草稿排进队列（同一条线索、同一步、同一渠道、同一发送时间，`rewrite_of` = 旧 id），并把旧草稿设为 `rejected`，原因以 `rewritten:` 开头。新草稿重新等待批准。和任何草稿一样，要对它跑 `guardrails.check_message`。
- **页面已经能处理**：`written_by` 不是 `template` 也不是 `user_edit` 的草稿会标成 "Written by the agent"。等待重写的草稿下面那句话说重写"要等后面的版本"：到时在 `core/state.message_state` 和 `LIVE_ACT.comment.hint`（`web/index.html`）里改掉这句。
- **模型写的文字要带占位符存储**（`{owner_first_name}`、`{pet_name}` 等），和模板一样；`content.render` 会为页面把它们填上。
- **已批准的消息保持 `approved`。** `delivered` 属于第 7a 块，由模拟器接收时设置。到时把"还没有顾客模拟器"这句话改掉（`core/state.message_state` 和 `liveActHtml`）。
- 页面的 API key 设置是一个新的写入接口：同样先过 `_write_ok()`，并且绝不把 key 放进 `state.json`。

## 文档

这一块更新了：`README.md`、`web/live-agent-notes.md`、`INDEX.md`（给本文件加了一行）和 `CLAUDE.md`（目录结构里加了两个新文件），前三份的中文版也一并更新。
