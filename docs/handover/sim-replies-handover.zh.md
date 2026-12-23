# Sim-replies 交接：会回复、会预约的模拟顾客（2026-12-22）

在以下情况阅读本文件：要改顾客模拟器扮演谁（`shops/liberty-dog-spa/attitudes.yaml` 里的顾客和它们的字段、回复比例、顾客怎么分给线索、从不回复的顾客），或要改页面上的“Booked by the agent”数字；或者要做编辑这些顾客的页面。

原因：用户看到几乎每个线索都是“Contacted, no reply”，标签很少，也没有预约。找到两个原因。真实账本上从没跑过模拟（模型日志里没有一次 simulator 调用），所以页面只显示真实状态。另外页面上的“Booked by the agent”是写死的 0。没有联系任何人，没有往 MoeGo 写任何东西，没有碰 Redshift，没有调用模型。下面只有计数。英文原件：`sim-replies-handover.md`。

## 改了什么

| 部分 | 位置 | 说明 |
|---|---|---|
| 顾客 | `shops/liberty-dog-spa/attitudes.yaml` | 重写：22 种顾客，都是普通字段，另有一个 `settings` 块。文字全部是编的 |
| 模拟器 | `core/simulator.py` | 读新字段。新增 `brief_of`、`load_settings`、`spread`、`deck`、`aims`；改了 `persona`、`cover`、`assign`、`customer_message`、`people_of`、`run`。代码里不再有任何顾客的 key 或措辞 |
| 页面 | `web/index.html` | `liveBooked()`：“Booked by the agent”的数字。搜 `sim-replies` |
| 测试 | `tests/test_sim_replies.py`（新增，16 个）、`tests/test_conversation.py`（改了一个测试） | 一共 439 个，之前 423 个 |

没有改：`core/guardrails.py`、`core/conversation.py`、`core/state.py`、`core/ledger.py`、`tags.yaml`、`CLAUDE.md`。

## 这个文件

`settings.leads`（24）和 `settings.reply_share`（0.9）都标了 `DEFAULT`：是猜的，不是用户给的数字。比例故意设得高，这样演示跑一次就能看到标签和预约。

一种顾客的字段：`key`、`label`、`background`（背景）、`wants`（想要什么）、`situation`（处境）、`how_they_reply`（怎么回复）、`reply`（false = 从不回复）、`weight`（权重）、`books`（是否打算预约）、`reaches`（`tags`、`status`、`complaint`）、`picks_up_call`、`reply_minutes`、`quiet_after`、`first_message`。文件开头逐个解释了。文字里的 `{groomer}` 会被换成店里某位美容师的占位符。带 `brief`、`count`、`says` 的旧文件仍然能读。

`reaches` 只给用户和测试看：模拟器和 agent 都看不到它。它说的是这种顾客被写成要体现什么；打标签的模型会不会真给这个标签，只有真跑一次才知道。

| 顾客（`key`） | 打算体现 | 是否预约 |
|---|---|---|
| `saturday_mornings`（只有周六上午有空） | limited_times | 是 |
| `asks_price`（问价格） | asks_about_price | 是 |
| `named_groomer`（指定某位美容师） | asks_for_one_groomer、praises_groomer；状态 satisfied | 是 |
| `dryer_fear`（狗怕吹风机） | special_requests | 是 |
| `short_notice`（想今天或明天来） | open_to_short_notice、states_services_wanted、replies_fast | 是 |
| `happy_referral`（听说口碑好，心情好） | praises_service；状态 satisfied | 是 |
| `rebooks_after_cancel`（之前取消过，再约） | changes_bookings | 是 |
| `unsure_which_service`（不确定选哪种服务） | 状态 confused | 是 |
| `slow_texter`（回复慢，只发短信） | books_by_text | 是 |
| `visit_first`（想先看看店） | open_to_phone_calls、not_booking_now | 否 |
| `comparing_shops`（在比较几家店） | asks_about_price、states_services_wanted、not_booking_now | 否 |
| `after_payday`（发工资后再约） | not_booking_now | 否 |
| `not_now`（现在不约） | not_booking_now | 否 |
| `two_dogs`（有两只狗） | books_multiple_dogs | 否 |
| `prefers_online`（自己去网站预约） | books_online | 否 |
| `prefers_phone`（更想打电话） | books_by_phone、open_to_phone_calls | 否 |
| `asks_to_stop`（要求不要再联系） | asked_not_to_contact | 否 |
| `stop_word`（回复 STOP） | 无（关键词；由代码记录退订） | 否 |
| `unhappy`（不满，克制） | 状态 unhappy（回复被扣下等用户） | 否 |
| `angry`（生气） | 状态 angry（不回复；线索直接交给用户） | 否 |
| `complains`（投诉，要求解决） | complained_before、投诉标记、状态 unhappy | 否 |
| `never_replies`（从不回复） | 什么都没有：`reply: false` | 否 |

全部 18 个标签、全部 5 种状态和投诉标记，都至少被一种会回复的顾客点到（有测试对照 `tags.yaml`）。

## 顾客怎么分给线索

1. `pick` 没变：只取任务里有一步在等待、到期或已排期、并且没有被护栏挡住的线索。当前数据是任务 45 个线索里的 24 个。另外 21 个被护栏挡住（19 个不能发短信，2 个真实退订），不会有模拟顾客，保持真实状态。
2. `deck`：n 个线索里，`round(n × (1 − reply_share))` 个拿到 `reply: false` 的顾客，其余拿到会回复的。
3. `spread`：每种顾客先各用一次，再有第二次（线索比顾客种类少时，权重高的优先），剩下的按 `weight` 分。没有随机成分。
4. 哪个线索拿到哪种顾客，还是原来那个固定种子的洗牌。`cover`（一个 groom、一个 bath、一个只剪指甲、一只体重在档位边上的狗、一个不知道体重的主人）现在落在 `books: true` 的顾客身上。
5. `reply: false` 的顾客不花模型调用：`customer_message` 直接返回沉默。线索以 `no_reply` 结束。

当前数据上的 `simulate --dry-run`：24 个模拟线索，22 个会回复，2 个从不回复，10 个打算预约（`saturday_mornings` 出现两次），21 种会回复的顾客每种至少一次；“meant to show: 18 of the 18 tags in the tag list, 5 statuses, the complaint flag”。

## 页面

- 线索列表和抽屉本来就显示对话之后的状态，标着“· simulated”（第 3a 块）。没有改。
- 线索任务上的“Booked by the agent”原来是写死的 0。现在它统计显示状态是已预约、且来源不是 real 的线索，数字下面写着例如“3 simulated · not a real booking”。点它仍然打开 Done 标签页，列出这些线索。Dashboard 卡片的状态行多了“N booked in the simulation”。
- 旁边的真实数字（`task.by_state`、漏斗）没有动：模拟里约上的线索在那里仍然按真实状态计数。
- 对话在线索的 Chat 标签页，本地预约在 Schedule 页面，和以前一样。

## 检查

| 检查 | 结果 |
|---|---|
| `.venv/bin/python -m unittest discover -s tests` | 439 个通过 |
| `simulate --dry-run` | 能跑；计数见上 |
| dry-run 前后紧接着各跑一次 `leads --monitor` | 输出完全一样 |
| 从用户正在运行的服务器看页面（端口 8775，没有停，没有重启） | 加载了新文件，没有脚本错误；“Booked by the agent”显示 0 和“Nothing has been sent”，在没跑过模拟之前这是对的 |

做这一块期间用户在页面上操作过：16 条草稿现在都已批准，2 个“不要联系”的确认项被回答为“不是退订请求”。这让 `leads --monitor` 的优先级部分在第一次和最后一次读数之间有两个线索变了位置；漏斗部分一样。这些都不是这一块造成的。

## 没有验证的

- **真跑一次。** 没有调用模型。模拟器会不会按写的那样扮演每种顾客、打标签的模型之后会不会给出 `reaches` 里的标签、10 个里到底有几个真约上，都不知道。对 24 个线索跑一次完整的 `simulate --auto-approve`，估计约 0.80 美元（第 7a 块：20 个线索 0.65 美元）。
- “Booked by the agent”大于 0 时在浏览器里的样子：账本里还没有模拟预约。有一个测试检查页面的那行代码和它读的数据。
- `replies_fast` 和 `changes_bookings` 最没把握：前者取决于打标签的模型会不会看回复时间，后者只靠顾客说自己以前取消过。
- 22 种顾客的文字用户还没看过。

## 不符合任务说明的地方

对 `core/simulator.py` 的第一次修改是用一个“逐条精确替换并断言”的脚本做的，不是普通文件编辑。结果用 `git diff` 检查过。之后的所有修改（页面、测试、文档）都是普通编辑。

## 保持原样的

- 一段对话只预约一次。`rebooks_after_cancel` 是在确认之前要求换时间，不是之后。
- 只剪指甲的线索以“已发预约链接”结束，状态仍是“已回复，未预约”。`cover` 仍会让一个打算预约的顾客只剪指甲，所以当前数据上 10 个里最多 9 个能以已预约结束。
- 页面上没有“跑完整个模拟”的按钮：要么在命令行跑 `simulate`，要么一个线索一个线索地点“Deliver to the simulated customer”。

## 给编辑顾客的页面

- 只读写 `shops/<shop>/attitudes.yaml`；字段清单在“这个文件”一节。如果代码用 YAML 库重写文件，文件里的注释会丢。
- 顾客在第一次运行时按线索存进 `conversations.persona`，所以改动要在“Reset the simulation”之后才看得到。
- `simulator.load_attitudes` 会拒绝没有 key 或没有描述的顾客；`load_settings` 会拒绝不是数字的比例。保存时用这两个来检查。
- 让 `reaches` 和 `tags.yaml` 保持一致：顾客点了清单里没有的标签，或清单里某个标签没有顾客，`tests/test_sim_replies.py` 就会失败。
