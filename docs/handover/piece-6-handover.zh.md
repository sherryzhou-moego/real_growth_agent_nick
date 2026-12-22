# 第 6 块交接：线索标签（2026-12-22）

在以下情况阅读本文件：要改标签清单怎么生成、线索怎么打标签、账本里的标签行或线索抽屉里的标签（第 6 块）；开始第 7a 块（在对话过程中更新线索标签）时也读。

对照 `docs/plan.md` 的第 0 节、1.9、1.10（抽屉）、整个第 2 节、第 3 节和第 4 节的第 6 行搭建。**没有做过任何真实调用**：还没有保存 API 密钥，所以 `tags --propose` 和 `tags --run` 都在等密钥。所有测试都用替身代替模型。没有联系任何人，没有往 MoeGo 写任何东西，没有碰 Redshift。下面只有数量。英文原件：`piece-6-handover.md`。

## 用户要做什么

1. 在页面里保存 API 密钥（Memory 页的 "Settings"），和第 5 块一样。
2. `.venv/bin/python -m runtime tags --propose`：5 次模型调用（4 批、每批 50 个对话，再加 1 次合并）。它打印标签名和数量，并写出 `shops/liberty-dog-spa/tags.yaml`，其中 `approved: false`。
3. 编辑 `shops/liberty-dog-spa/tags.yaml`：改标签名、说明，删掉或添加标签。然后运行 `.venv/bin/python -m runtime tags --approve`。
4. `.venv/bin/python -m runtime tags --run`：当前快照是 242 次调用（有"人写的消息"的线索每条一次）；其余 339 条线索不调用，直接记为 "no signal"。`--limit N` 先做 N 次；之后再运行，会接着处理还没打标签的线索。
5. **抽查 30 条**：`.venv/bin/python -m runtime tags --review`，然后用浏览器打开 `data/liberty-dog-spa/tags-review.html`。30 条线索，每条都有它的标签、每个标签依据的消息，以及人写的消息；勾选"对"、"错"或"漏"。这个文件只在本地，里面是真实消息。同样的标签也显示在页面里每条线索抽屉的 "Lead tags" 一行。

## 命令（在 growth-agent-runtime/ 下运行）

| 命令 | 作用 |
|---|---|
| `tags` | 当前进度：清单、有标签的线索数、无信号的线索数、每个标签的线索数、等待中的提议。只有数量 |
| `tags --propose` | 从 200 个抽样对话得出标签清单。`--dry-run` 生成请求并跑外发检查，不调用、不写入。`--again` 替换一份已批准的清单 |
| `tags --approve` | 把 `tags.yaml` 里的 `approved` 设为 `true`。手动改文件效果相同 |
| `tags --run` | 给线索打标签。`--dry-run` 同上；`--limit N`；`--again` 给已有标签的线索重新打 |
| `tags --review` | 写出 `data/<shop>/tags-review.html` |
| `tags --accept KEY`、`tags --decline KEY` | 用户对"打标签时模型提出的新标签"的答复 |

在真实快照上用 `--dry-run` 检查过：200 个对话分成 4 个请求，外发检查拒绝 0 个，最大的请求约 48,000 个字符；581 条线索，339 条不调用直接记 "no signal"，242 次调用，拒绝 0 个，最大的请求约 5,000 个字符。测试：206 个通过（之前 186 个，`tests/test_tags.py` 新增 20 个）。

## 搭了什么

| 部分 | 位置 | 说明 |
|---|---|---|
| 标签模块 | `core/tags.py` | `propose`、`approve`、`run`、`review`、`status`、`decide`；`sample`、`thread`、`render`、`scrubber` 负责构造对话；`page_tags` 和 `summary` 给页面提供数据 |
| 标签清单 | `shops/<shop>/tags.yaml` | 店铺内容，由 git 跟踪：`approved`、`proposed_on`、`threads_read`，每个标签有 `key`、`label`、`description`、`threads`（一个数量）。从不引用消息原文。第一次运行 `tags --propose` 之前这个文件不存在 |
| 账本 | `core/ledger.py` | schema 版本 5：新增表 `lead_tags` 和 `tag_proposals`。方法 `tags`、`set_tags`、`add_tag_proposal`、`tag_proposals`、`decide_tag_proposal`。`reset_simulated` 会清掉 simulated 和 typed 的标签，从不清 real 的 |
| 命令 | `runtime/cli.py` | `_add_tags`，已列入 `COMMANDS` |
| 页面数据 | `core/state.py` | `leads[].tags`（`null` = 还没打标签；否则是一组 `{key, label, confidence, origin, note, evidence: {text, from, at_local}}`），以及顶层的 `tags`（数量） |
| 页面 | `web/index.html` | `liveTagsHtml`，抽屉里的 "Lead tags" 一行。搜索 `piece 6`。细节见 `web/live-agent-notes.md` |
| 线索卡 | `core/tools.py` | `card_text(card, messages_shown=True)`：请求里带了消息时，去掉 "you cannot see what it said" 这句 |
| 抽查文件 | `data/<shop>/tags-review.html` | 由 `tags --review` 写出，仅文件所有者可读，在 `data/` 下，git 忽略它 |

## 两种模型调用（方案第 2 节）

| | 标签清单（`tag_list`） | 打标签（`tagger`） |
|---|---|---|
| 什么时候 | `tags --propose` | `tags --run`，每条线索一次 |
| System | 任务、什么是标签和什么绝不是标签（方案 1.9）、回答格式 | 同左，再加上已批准的标签清单 |
| User 消息 | 50 个对话：只有清洗过的消息。没有线索信息，没有代号 | 用代号表示的线索卡（第 5 块的卡），然后是这条线索创建以来的清洗过的消息 |
| 模型 | `claude-opus-5-6`（合并那次调用也是） | `claude-haiku-5-5`，更便宜的模型：用户在 2026-12-22 的决定。由 `core/model.py` 的 `CALL_MODELS` 设定；请求的其他部分形状相同（adaptive thinking、effort 为 `medium`、结构化输出） |
| 知识条目 | 无 | 无 |
| 回答 | `tags: [{key, label, description, threads}]` | `tags: [{tag, confidence, evidence}]`、`new_tags: [...]` |
| 外发检查用的姓名 | 这 50 个对话的主人 | 这条线索的主人 |

`tags --propose` 的第 5 次调用把 4 份候选清单合并。它收到的是标签名、说明和数量，没有任何消息。

两种调用都走 `model.send`，所以都过外发检查，并且都记在 `model_calls` 里（页面的 "Show what went to the model"）。两者都先问 `outgoing.real_messages_allowed`：`shop.yaml` 里的 `use_message_text` 关着时，两个命令都不发任何东西。

对话是怎么写进请求的：

- 只显示人写的消息：客户的，以及员工手打的短信。自动消息（提醒、确认）合并成一行数量，如 "automatic messages from the shop: 3"。
- 标签清单每个对话取最新的 16 条人写的消息，打标签取 40 条；每条截到 300 个字符。
- 清洗：电话和邮箱被遮掉；主人的名字变成 `{owner_first_name}` 和 `[name]`，宠物名变成 `{pet_name}`；员工名变成 `[staff]`；外发检查会找的每个姓名都变成 `[name]`，所以按构造就能通过检查。检查仍然是最后一道防线。
- 时间写成 "day 3, 14:05"，从对话里显示的第一条消息算起。不发日期：日期会被当成电话号码，月份也可能正好是某个客户的名字。
- 每条人写的消息有一个编号 `M1`、`M2`……模型用这个编号指出标签依据的消息；代码再把它换成快照里的消息 id。

## 代码对回答做的检查

| 检查 | 不通过时 |
|---|---|
| 标签涉及敏感特征（健康、钱、家庭、族裔、宗教、政治、年龄、性别）：`tags._SENSITIVE` 里的词干，对 key、label 和 description 匹配 | 丢掉这个标签：提议的清单里、打标签时提出的新标签里，以及读取 `tags.yaml` 时（只看 key 和 label） |
| 打的标签是清单上的 key（schema 里也用 `enum` 限定） | 丢掉这个标签 |
| 把握程度是 high、medium 或 low | 丢掉这个标签 |
| 依据是请求里出现过的消息编号 | 丢掉这个标签 |
| 每条线索最多 5 个标签，提议的清单最多 25 个 | 多出来的截掉 |
| 回答是预期的 JSON，且没有被截断 | 记为 `invalid`；这条线索保持未打标签，下次运行会再试 |

没有可用的标签时，这条线索得到 `no_signal` 这一行。

## 行

`lead_tags`：`customer_id`、`tag`、`confidence`、`evidence_message_id`、`origin`、`note`、`created_at`。每个标签一行；"无信号"是 `no_signal` 这一行，附原因：`no messages`、`automatic messages only` 或 `the model found none`。

- 来自真实历史的标签，origin 是 `real`。这是所有命令里第一批写进账本的 `real` 行；它们是从真实消息得出的，不是编造的。
- `set_tags(customer_id, tags, origin)` 只替换这条线索该 origin 的标签。所以第 7a 块的实时标签（`simulated` 或 `typed`）永远不会覆盖真实标签，符合方案 1.9。
- 依据存的是消息 id。原文留在快照里，生成 `state.json` 时才读出来，只在页面里显示，从不发回给模型。
- `tag_proposals`：给某条线索的一个新标签，状态是 `proposed`，直到 `tags --accept KEY`（标签加入 `tags.yaml` 并打到那条线索上）或 `tags --decline KEY`。

## 页面

抽屉的信息块多了一行 "Lead tags"：显示 "Not tagged yet"；或 "No signal" 加原因；或每个标签一个小标签，后面写 "high confidence · real"。点一个标签会展开它依据的消息，写明谁写的、什么时候、以及 "real"。服务器会遮掉这段文字里的电话和邮箱，并把线索的姓换成 `[name]`。

在浏览器里检查过：用 `serve --no-rebuild` 开在 8777 端口，在两条任务线索上临时放了两行 origin 为 `typed` 的标签：小标签、把握程度和来源、依据那一行、"No signal" 那一行都正常显示；没有脚本错误。检查后这两行已删除。

## 检查了什么，没检查什么

检查了：206 个测试；上面两次在真实快照上的空跑；浏览器里的抽屉；没有密钥也没有清单时，`tags` 打印的数量都是零，`tags --propose` 说在等密钥，`tags --run` 说还没有清单；三者都没有调用任何东西。

没检查（因为没有密钥）：两种调用的真实调用、提议清单和标签的质量、调用的费用、5 分钟的提示缓存能否覆盖 242 次调用的一轮。抽查文件只在测试里生成过，没有用真实标签生成过。

之后的状态：账本里还是那 16 条草稿，没有操作、没有模型调用、没有代号、没有标签。它现在是 schema 版本 5（加了两张空表）。`state.json` 和 `leads.json` 被代码重写过，内容相同，只多了空的标签字段。`tags.yaml` 不存在。密钥文件不存在。`shops/liberty-dog-spa/memory/` 没有动过。8777 端口上的服务器已停掉；另一个会话在 8775 端口上的 `serve` 没有动，它还在跑旧代码。为这次检查加到 `../.claude/launch.json` 的一个启动项已经删掉。

有一处没按任务说明做：最开始的两处代码改动（`core/ledger.py`、`core/tools.py`）是用一段"精确替换并带断言"的脚本做的，不是普通编辑。结果已用 `git diff` 核对；之后的改动全部是普通编辑。

## 第一次真实运行（2026-12-22，用户保存密钥之后）

对标签清单来说，这一节取代上面的"没有做过任何真实调用"；打标签仍然没有真实运行过。

`.venv/bin/python -m runtime tags --propose`，运行一次：200 个对话，在 `claude-opus-5-6` 上调用 5 次（4 批加 1 次合并），5 次的回答都被采用，被外发检查拒绝 0 个，因敏感或不可用被丢掉的标签 0 个。25 个标签写进了 `shops/liberty-dog-spa/tags.yaml`，`approved: false`。Token：输入 65,756，输出 11,532，从提示缓存读取 2,496，写入缓存 1,644；按标价约 0.50 美元（每百万 token：输入 4 美元、输出 20 美元、缓存读取 0.20 美元、缓存写入 5 美元）。

用户改清单时应该留意两点。出现最多的两个标签描述的是客户对店铺自动消息的回应（确认提醒、给到店评分），对新线索说明不了什么。另外 25 是上限，所以有些标签只在 2、3 个对话里出现过。

没有运行 `tags --approve` 和 `tags --run`：要等用户先改好并批准清单。`tags --run` 最多会在 `claude-haiku-5-5` 上调用 242 次（提示不超过 100,000 token 时，每百万 token 输入 0.10 美元、输出 0.50 美元）；它的费用还没有实测。账本现在是 schema 版本 6（`model_calls.cache_write_tokens`）。

## 按默认做的决定

| 事项 | 现在 | 要改的话 |
|---|---|---|
| 清单放在哪 | `shops/<shop>/tags.yaml`，方案 1.11 就是这么叫的。用户用 `tags --approve` 或把 `approved` 设为 `true` 来批准 | |
| 标签清单的分批 | 4 次调用、每次 50 个对话，加 1 次合并调用，让每个请求都不大 | `core/tags.py` 里的 `BATCH`；设成 200 就是一次调用、不合并 |
| 抽样 | 固定种子，所以同一份快照每次运行都是同样的 200 个对话 | `SEED` |
| 哪些线索会调用模型 | 至少有一条人写的消息（客户或员工写的）的线索。242 条里 149 条是客户自己写过；93 条只收到过员工手打的短信 | `core/tags.py` 的 `lead_job`；如果只想给写过消息的线索调用，就在没有 `inbound` 消息时跳过 |
| 线索的对话 | 它自己的消息，从创建前 5 分钟算起，和 `core/leads.py` 的算法一致。不追踪被合并记录的消息 | `lead_job` |
| 员工名 | 清洗成 `[staff]`，所以"指定某位美容师"会表现为对 `[staff]` 的请求 | `staff_names` |
| 接受新标签 | 用命令（`tags --accept KEY`），不在页面里 | 加一个页面接口，和第 8 块的提议一起做 |
| 30 条抽查 | 一个本地文件，在浏览器里统计；答案不保存 | 如果要用抽查结果来卡住什么，就把它记进账本 |
| 标签还没被用到 | 只显示，不据此行动。第 7a 块会把它们给到回复调用 | |

## 给第 7a 块（实时标签）

- 每条客户消息之后，带上这段对话的消息再调用一次打标签，并用 `led.set_tags(cid, tags, origin=<这段对话的 origin>)` 写入。真实的行保留不动。
- `get_lead_card` 还不带标签。给回复调用加上（方案 1.5），只带标签名：依据不能发给模型。
- simulated 和 typed 的消息不是客户数据，但同样要经过 `render` 和清洗；方案允许它们进入打标签调用，不管 `use_message_text` 怎么设，所以那种调用在不带真实消息时不应该被 `_need_messages` 拦住。
- `model_calls.outcome` 没有专门给标签用的取值：被采用的回答记为 `written`。

## 文档

为这一块更新的：`README.md`、`INDEX.md`（本说明一行，`docs/feature-list.md` 一行）、`docs/plan.md`（第 4 节的第 4、5、6 行标为已搭好）、`web/live-agent-notes.md`、`CLAUDE.md`（`tags` 命令、目录结构里的 `tags.py` 和 `tags.yaml`、`data/` 下的抽查文件），以及前四个的中文版。新增：本说明和它的中文版。
