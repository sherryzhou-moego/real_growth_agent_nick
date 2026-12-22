# 第 7b 块交接：页面上的对话（2026-12-22）

在以下情况阅读本文件：要改线索抽屉的 Overview 和 Chat 标签页、以客户身份打字、模拟器的暂停和交还、三个对话接口或 `state.json` 里的对话数据（第 7b 块），或者要开始第 8 块。

依据 `docs/plan.md` 第 0、1.6、1.8、1.10 节和第 4 节的 7b 行建成。没有新增或修改任何模型调用：页面通过 `conversation.customer_says` 和 `simulator.play` 用到第 7a 块的回复调用、模拟器调用和实时打标签调用。没有联系任何人，没有向 MoeGo 写入任何内容，没有碰 Redshift。下文只有数量。英文原件：`piece-7b-handover.md`。

## 用户能做什么

在页面里（`.venv/bin/python -m runtime serve`，然后打开 `http://127.0.0.1:8775/`；在这一块之前启动的 `serve` 需要重启），线索的抽屉有两个标签页。

| 标签页 | 显示什么 |
|---|---|
| Overview | 和以前一样：基本信息、标签、计划中的步骤及其草稿和四个审批按钮，以及 "In this task" 时间线。时间线现在为对话的每一行加一行，带来源，点开能看到消息：它就是对话的摘要 |
| Chat | 像聊天软件一样的完整历史：先是快照里的真实消息，然后是对话，客户在右、店铺在左，每个气泡带渠道、时间和来源。还没送达的定时消息是虚线气泡，标着 "Draft" 或 "Approved · not delivered"。下面是用户以这位客户身份打字的输入框 |

| 操作 | 效果 |
|---|---|
| 打字并发送（回车，或 "Send as <名字>"） | 消息存为 `typed`。该线索已批准的定时消息会先送达。agent 回复；随后的回复、预约、转交或退订也都是 `typed`。这条线索的模拟器暂停 |
| "Hand back to the simulator"（暂停时显示） | 暂停结束。模拟客户回答 agent 的上一条回复，对话继续，直到结束、客户不再回复，或有草稿等待审批 |
| "Continue with the simulated customer"（Chat 标签页）、"Deliver to the simulated customer"（已批准的消息下方） | 线索在自己的时钟上前进：已批准的定时消息送达模拟客户，对话开始运行。遇到等待用户审批的草稿就停下，绝不替用户批准。第一次使用时会像 `simulate` 一样选出模拟客户（20 条线索） |

对话里约上的预约会出现在 Schedule 页面，带来源标记，来源一栏写 "conversation with <线索代号>"。已结束的对话没有输入框；`simulate --reset` 可以重新开始。

## 建了什么

| 部分 | 位置 | 说明 |
|---|---|---|
| 对话的页面一侧 | `core/chat.py`（新） | `say`、`hand_back`、`advance`。每条线索同一时间只处理一个请求（`_BUSY`）；`Refused` 带 HTTP 状态码。每条消息之后都重写 `state.json`，所以请求还在运行时页面就能跟上 |
| 接口 | `core/serve.py` | `POST /api/leads/<id>/say`（`{"text"}`）、`/hand-back` 和 `/advance`（`{}`）。`<id>` 是页面上的线索 id（`c` 加数字）。与其他写接口一样经过 `_write_ok` 检查 |
| 暂停 | `core/ledger.py`、`core/simulator.py` | 新列 `conversations.paused`；schema 版本 8，旧文件打开时自动补上。`set_talk` 接受 `paused`。`play` 对暂停的线索返回 `paused` |
| 模拟器 | `core/simulator.py` | `people_of(ctx)`：已存的模拟客户，或重新选一批（从 `run` 里移出来）。`answer(ctx, cid)`：交还之后模拟客户先回答 agent 的上一条回复，然后 `play` |
| 账本 | `core/ledger.py` | `conversation_log()`：所有对话，按线索分组 |
| 页面数据 | `core/state.py` | `leads[].chat`、`leads[].talk`，以及 `simulated` 下的三个计数（见下） |
| 页面 | `web/index.html` | 搜索 `piece 7b`。细节见 `web/live-agent-notes.md` |
| 测试 | `tests/test_chat.py` | 新增 21 个，共 267 个。临时文件夹里的虚构店铺；模型是替身 |

## 代码守住的规则

- **只有一个入口。** `chat.say` 调用 `conversation.customer_says(origin="typed")`；交还和前进调用模拟器，模拟器以 `simulated` 调用它。`chat.py` 和 `serve.py` 里没有任何地方写回复。没通过价格护栏或占位符检查的回复不会被存下来（有测试）。
- **来源从不混在一起。** 打字的消息及其引起的一切都是 `typed`；模拟器的行是 `simulated`；真实历史只来自快照。对话行保留创建时的来源。所有检查中，漏斗和任务计数都没有变动。
- **打字不等于批准。** `say` 只送达用户已经批准的消息；草稿仍是草稿。
- **没有密钥。** `say`、`hand_back` 和 `advance` 在写入任何内容之前就返回 409 `no_key`。打字输入 STOP 词或明确要求找真人不需要模型，照样有效。只读取 `apikey.status(shop)["set"]`。
- **页面拿到什么。** 对话文字在本地填入主人的名字、宠物名和员工名字，然后经过 `mask()`。没有姓氏、电话或邮箱。
- **拒绝。** 400 `bad_fields`、`text_required`、`too_long`（500 个字符）；404 `not_found`（不是任务里的线索）；409 `busy`、`ended`、`no_key`、`no_simulator`、`paused`；502 `model`（密钥不能使用该模型）。

## `state.json`

| 键 | 内容 |
|---|---|
| `leads[].chat` | 该线索的对话记录：`id`、`at_min`、`at_local`、`sender`（agent、customer、system）、`kind`（timed、reply、message、system）、`channel`、`text`、`origin`、`action`、`timed_message_id` |
| `leads[].talk` | `null`，或 `status`（open、ended）、`outcome`、`outcome_label`、`paused`、`simulated`（这条线索由模拟客户扮演）、`attitude`（态度的名称，只给用户看）、`turns` |
| `simulated.conversations` | 至少有一条消息的对话，按当前状况计数 |
| `simulated.simulated_customers` | 有多少条线索有模拟客户；第一次运行或第一次点 "Continue" 之前是 0 |
| `simulated.chat_messages` | 对话记录的行数，按来源 |

## 在浏览器里检查过的（2026-12-22）

在店铺的临时副本上进行（第二个店铺文件夹，`state.sqlite` 和 `leads.json` 的副本，指向快照和密钥文件的链接），用另一个端口提供服务。副本和服务器事后已删除。

| 检查 | 结果 |
|---|---|
| 以聊天形式读一段对话 | 真实消息、打字的行、模拟的行和等待中的草稿按顺序显示，每条都带来源 |
| 以客户身份打字并收到回复 | 在一条线索上打了 2 条消息，收到 2 条回复；输入框保持焦点 |
| 聊到约上 | 第二条打字消息约上了时间：1 个预约，来源 `typed`，空档已验证，出现在 Schedule 页面，带线索和来源 |
| 把已批准的消息送达模拟客户 | 选出 20 个模拟客户；1 段对话运行到转交 |
| 暂停和交还 | 在一条有模拟客户的线索上打字后它被暂停（前进返回 409 `paused`）；点 "Hand back to the simulator" 后模拟客户作答，对话结束 |
| 真实计数 | 漏斗和任务计数前后相同 |
| 脚本错误 | 无 |

副本上的模型调用：发出 12 次，没有被拒绝的。回复 6 次、模拟器 2 次，用 `claude-opus-5-6`；实时打标签 4 次，用 `claude-haiku-5-5`。约 0.14 美元。

没有在浏览器里检查的：Chat 标签页最后两处文字改动（对话结束后隐藏草稿气泡已检查；选出模拟客户之前显示的那句话，以及服务器不发送 `chat` 时的保护，只做了语法检查）。按任务说明，没有测试手机宽度。

## 事后的状态

真实账本仍是原来的 16 条草稿，没有操作、没有对话、没有预约。它现在是 schema 版本 8：在建这一块期间，另一个会话的命令用新代码打开了它，于是加上了空的 `paused` 列。`shops/liberty-dog-spa/tags.yaml` 是用户自己做标签工作时改的，不是这一块改的。用户在 8775 端口上的 `serve` 没有被停止；它运行的仍是这一块之前的代码。

## 默认做出的决定

| 事项 | 现在 | 要改的话 |
|---|---|---|
| 回复何时出现 | 请求在这一轮结束后才返回；在此之前页面把打字的消息显示为 "sending…" | `liveChatPost`、`chat._lead` |
| 打字消息的时间 | 线索的时钟加一分钟 | `chat.say` |
| 用户打字时已批准的消息 | 先送达，并视为已接通（电话算接了） | `chat._deliver_approved` |
| 谁有模拟客户 | `simulate` 选出的那 20 条；其他线索返回 `no_simulator`，只能由用户打字 | `simulator.pick` |
| 已结束的对话 | 没有输入框；只有 `simulate --reset`（命令行）能重新打开。页面里没有重置按钮 | 加一个重置接口 |
| 交还 | 点一下：取消暂停，模拟客户作答，然后 `play` | `chat.hand_back`、`simulator.answer` |
| 客户写了之后仍在等待的草稿 | 留在列表里，直到下一次 `plan` 运行把它撤回或替换 | `planner` |

## 给第 8 块

- Ask 面板的接口放在 `core/serve.py` 里 `_chat` 旁边；保留 `_write_ok`。
- `state.json` → `leads[].chat` 和 `talk` 可用于回答“这条线索为什么收到这条消息”；给模型的必须是代号，不是这些文字（方案第 2 节）。
