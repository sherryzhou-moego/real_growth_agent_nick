# Sim-settings 交接：在页面里编辑模拟顾客（2026-12-22）

在以下情况阅读本文件：要改模拟器的顾客在页面里怎么显示或编辑：Memory 页面上的卡片“Settings · Simulated customers”、`core/simedit.py`、接口 `GET` 和 `POST /api/simulation/customers`，或保存到 `shops/<shop>/attitudes.yaml` 时的检查。

**这一块不调用模型。** 不联系任何人，不写账本行，不碰 Redshift。一次保存只改一个文件：`shops/<shop>/attitudes.yaml`。下面只有数量。英文原文：`sim-settings-handover.md`。

## 用户怎么用

1. 重启 `serve`（Ctrl+C，再运行 `.venv/bin/python -m runtime serve`）：这一块之前启动的服务没有这个接口，卡片会提示。
2. 打开 Memory。在“Settings · Simulation”下面是新卡片“Settings · Simulated customers”。
3. 顶部两个数字：**Simulated leads**（模拟多少条线索）和 **Reply share**（回复比例，按百分比填）。点“Save these two”保存。
4. 点“Show the 22 kinds of customer”展开列表。每种顾客显示：名称、key、是否回复、是否打算预约、权重、几分钟后回复、是否接电话、四段文字（背景、想要什么、处境、怎么回复）、固定的第一条消息（如果有），以及它要体现的标签和状态。
5. “Edit”在原位打开表单；“Add a kind of customer”在列表末尾打开空表单；“Remove”先问一句再删除。
6. 保存后卡片会说明写入了哪个文件，并说明下次模拟运行才生效。

改动在下一次模拟运行时生效。账本里已有的对话不会被改写：每条模拟线索保留它第一次运行时分到的顾客（`conversations.persona`）。要重新分配顾客，先点“Reset the simulation”，再运行 `simulate`。

## 做了什么

| 位置 | 内容 |
|---|---|
| `core/simedit.py`（新） | `view(shop)`：页面显示的内容。`save(shop, body)`：唯一的写入。`clean`：对一种顾客的检查。`Bad`：拒绝，附带给用户看的原因 |
| `core/simulator.py` | `attitudes_of(doc)` 和 `settings_of(doc)`：从 `load_attitudes` 和 `load_settings` 里拆出来的加载检查，这样可以在写入前检查一段文本。两个 `load_` 函数调用它们，行为不变 |
| `core/serve.py` | `GET /api/simulation/customers`（和所有 GET 一样检查 host）和 `POST /api/simulation/customers`（经过 `_write_ok`：host、origin、JSON）。`_sim_customers` 只调用 `simedit.save` |
| `web/index.html` | `LIVE_SIM`、`liveSimCard()`、`liveSimRow()`、`liveSimForm()`、`liveSimType()`、`liveSimDo()`，CSS 类以 `ls-` 开头。搜索 `sim settings`（4 处标记） |
| `tests/test_sim_settings.py`（新） | 26 个测试，用临时文件夹里的虚构店铺 |

没有改：`core/guardrails.py`、`core/outgoing.py`、`core/ledger.py`、`core/state.py`、真实的 `shops/liberty-dog-spa/attitudes.yaml`。

## 请求

`POST /api/simulation/customers`，请求体只能是下面三种之一：

| 请求体 | 作用 |
|---|---|
| `{"settings": {"leads": N, "reply_share": X}}` | 两个值填一个或都填。`leads` 是 1 到 200 的整数；`reply_share` 是 0 到 1 的数（保留两位小数） |
| `{"customer": {...}, "replaces": "key"}` | 保存一种顾客，替换该 key 的那一种。不带 `replaces` 或为 `null` = 新顾客，加在末尾。14 个字段都要发 |
| `{"remove": "key"}` | 删除那种顾客 |

一次请求只做一件事，所以请求体远小于服务的 16 KB 上限。回答是 `{"ok": true, ...}`，内容和 GET 相同；或者 `{"ok": false, "why": "bad_customers", "error": 原因}`，状态码 400，什么都不写。

## 保存时会拒绝什么

- 不是上面三种请求体之一的任何内容；任何别的字段（文件名、路径）。
- 顾客里有不认识的字段，或缺字段。认识的字段：`key`、`label`、`reply`、`weight`、`books`、`picks_up_call`、`reply_minutes`、`quiet_after`、`first_message`、`background`、`wants`、`situation`、`how_they_reply`、`reaches`（`tags`、`status`、`complaint`）。
- 类型或范围不对：`key` 2 到 40 个字符（小写字母、数字、`_`，以字母开头）；名称 1 到 60 个字符；四段文字每段最多 600，第一条消息最多 300；`weight` 0 到 100；`reply_minutes` 0 到 10080；`quiet_after` 0 到 20；是否类字段必须是 true 或 false。
- 四段文字全空的顾客；从不回复却打算预约的顾客。
- 花括号里出现 `{groomer}` 和 `{pet_name}` 以外的词；控制字符。
- 不在店铺标签列表（`tags.yaml`）里的标签，不是店铺状态之一的状态，超过 10 个标签。
- key 和别的顾客重复；`replaces` 或 `remove` 的 key 文件里没有。
- 删除最后一种顾客；第 61 种顾客。
- 权重全为 0：会回复的顾客里、从不回复的顾客里，各自至少要有一种权重大于 0。
- **顾客文字里任何位置出现电话号码或邮箱地址。** 这些文字会作为模拟器请求的一部分发给模型，所以保存时用的是发出检查的同一套规则（`outgoing.problems`）。拒绝时只说是哪一类，不重复原文。这里不检查主人姓名（那需要快照）；模拟运行时 `model.send` 仍然会检查。
- 带有本页面不认识的字段的顾客（旧文件的 `brief`、`count`、`says`）：页面会显示它，也能删除它，但不会覆盖保存。
- 文件本身读不出来，或者模拟器现在就加载不了：先手动修好。
- **模拟器加载不了的新文本。** 替换文件之前，新文本会被解析，由 `simulator.attitudes_of` 和 `simulator.settings_of` 读一遍，和这次保存要求的内容对比，并用 `simulator.deck` 发一次牌。任何一步失败都不写入。

## 文件里保留了什么，丢了什么

只重写发生变化的那几行。

| 改动 | 保留 | 丢失 |
|---|---|---|
| 一个设置 | 其他每一行。没变的设置保留原行和注释 | 被改的那一行上的注释（它说的是旧值，比如 `# DEFAULT: a guess`） |
| 编辑一种顾客 | 文件头、分组注释（`# ── customers who book ──`）、其他每种顾客的行、顺序 | 这种顾客自己那几行里的注释；这种顾客的排版（按固定字段顺序重写；长文字用 `>` 折行；取默认值的字段，比如 `reply: true` 或空文字，不写出来） |
| 新增一种顾客 | 全部；新顾客加在末尾，落在最后一个分组注释下面 | 无 |
| 删除一种顾客 | 它上方的分组注释移到下一种顾客上方 | 只有这种顾客自己的行 |

如果文件不是“`attitudes:` 下面每种顾客一个 `- key:` 条目”的排版（比如被 YAML 库重写过），就整份重写：顶部的注释行保留，其他注释都丢失。文件先写到 `attitudes.yaml.tmp` 再移动到位。

## 测试

478 个测试通过（之前 452 个）。新增 26 个：页面拿到什么、是否做了遮蔽；真实文件里的每种顾客按页面发送的形式都能通过检查；改一个设置只改它自己那一行；编辑一种顾客后其他每一行不变；新增、改名、删除后文件回到最初的文本；删除后分组注释还在；YAML 容易读错的文字原样读回；另一种排版的文件；模拟器按保存后的文件发牌；上面每一种拒绝，且文件逐字节不变；这个模块只写一个文件、没有模型和账本调用；接口的读和写、400 回答，以及 host 不对、别的 origin、跨站请求、非 JSON 请求体、更长路径时的拒绝。每个测试结束时都检查真实的 `attitudes.yaml` 没有变。

## 手动检查过

在另一个端口（8793）上的服务，用测试的虚构店铺、临时文件夹：卡片、22 种顾客的列表、在浏览器里输入文字的一次编辑（重绘后文字还在）、点一个标签、保存；带电话号码的新顾客被拒绝且表单内容保留；去掉号码后保存成功；删除及其确认；页面里拒绝 150 的回复比例；两个设置保存成功。没有脚本错误。用户在 8775 上的服务没有停，真实文件没有被写。

## 没有验证

- 对真实的 `shops/liberty-dog-spa/attitudes.yaml` 保存（有意不做）。
- 编辑后跑一次模拟：没有调用模型，所以模拟器是否按改后的文字扮演顾客，不知道。
- 窄窗口或手机上的页面。
- 两个浏览器标签页同时保存：服务一次只处理一个保存，但第二个标签页的列表在刷新前是旧的。
- `tests/test_sim_replies.py` 读真实文件：某种顾客写了标签列表里没有的标签，或某个标签没有顾客体现，它就失败。用户从页面编辑真实文件之后，第二种情况可能出现：那时需要用户决定，而不是改代码。

## 保持原样

- 没有“Run the simulation”按钮：仍然是命令行里的 `simulate`。
- 页面不显示哪条模拟线索现在拿着哪种顾客。
- `reaches` 仍然只是给用户和测试看的备注；运行时没有代码读它。
