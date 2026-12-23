# 文档索引

什么时候读：需要找出哪份文档能回答某个问题时读，或在本项目里新增、移动、删除文档时读。

英文主文件：`INDEX.md`（AI 只读写英文版）。本文件是给用户看的中文对照。

这里列出每一份英文文档和它的“什么时候读”一句话。这句话和文档标题下面的那一行相同：两处要一起改。每份文档在同一路径下有一个以 `.zh.md` 结尾的中文对照，只给用户看（AI 不读）；`CLAUDE.md` 没有中文对照。路径从本文件夹开始。

新增文档时：在标题下写一句 “Read this when ...”，写好它的 `.zh.md` 对照，并在这里和 `INDEX.md` 各加一行。

| 文档 | 什么时候读 |
|---|---|
| **项目根目录** | |
| `CLAUDE.md` | 每个会话都会加载，所以没有开头句：硬性约束、命令、文件夹结构和写代码的规则。 |
| `README.md` | 第一次打开这个项目时读，或需要知道目前建好了什么、怎么运行、每条命令和页面展示什么时读。 |
| `INDEX.md` | 需要找出哪份文档能回答某个问题时读，或在本项目里新增、移动、删除文档时读。 |
| **`docs/`：关于项目的文档** | |
| `docs/plan.md` | 开始任何一个搭建块，或需要查一项设计决定（范围、硬性约束、护栏、每次模型调用收到什么、搭建顺序、未决问题）时读；它与这里其他文档不一致时，以它为准。 |
| `docs/plan-review.md` | 想知道计划为什么在 2026-12-22 重写，或某个对计划的异议是否已经有人提过时读；它评审的是计划的旧版本，不要照它来搭建。 |
| `docs/services-research.md` | 需要 Liberty Dog Spa 的服务、价格和新客户首次预约内容背后的依据时读，或在修改 `growth-agent-runtime/shops/liberty-dog-spa/services.yaml` 之前读。 |
| `docs/nick-data-inventory.md` | 需要知道这家店的数据在 Redshift 的哪些表和列里、应该有多少行、哪些还没和工程师确认时读，例如在新增一条快照查询或看 `check` 结果之前。 |
| `docs/feature-list.md` | 只给用户看。AI 会话不得读取：它不是任何任务的上下文，它的中文页面 `docs/feature-list.zh.html` 也一样。 |
| `docs/tag-change-plan.md` | 当你要排期或实施让 lead 标签能被 agent 用上的改动（标签备注、每个客户一个状态、邮件清理、没有消息的 lead、渠道表、每个标签对应的动作、lead 优先级），或想知道其中某项改动的原因时，读这份文档。 |
| **`docs/handover/`：搭建会话留下的交接说明** | |
| `docs/handover/main-session-handover.md` | 在以下情况阅读本文件：你接手做这个项目的主会话时。这里写了搭建进行到哪、用户希望怎么安排工作、还有哪些事没定。 |
| `docs/handover/piece-1-handover.md` | 要改快照、`check` 或线索监控（第 1 块）时读，或需要第 1 块发现的数据陷阱时读：同意相关的列、消息代码、不能依赖的表。 |
| `docs/handover/piece-2b-handover.md` | 要改本地服务器、`state.json` 或页面展示真实线索的方式（第 2b 块）时读，或开始第 3a 块时读。 |
| `docs/handover/piece-3a-handover.md` | 在以下情况阅读本文件：你要修改流程或规矩文件、台账、某条护栏或 plan 命令（第 3a 块）时，或开始做第 3b 块时。 |
| `docs/handover/piece-3b-handover.md` | 在以下情况阅读本文件：你要修改草稿的批准、编辑、拒绝或评论方式，服务器的写入接口，或店铺的记忆文件（第 3b 块），或者你要开始做第 4 块或第 5 块。 |
| `docs/handover/piece-4-handover.md` | 在以下情况阅读本文件：要改空档的算法、回测、本地预约、"不能重复预约"护栏或 Schedule 页（第 4 块），或者要开始第 7a 块（在对话里预约）。 |
| `docs/handover/piece-5-handover.md` | 要改模型怎么写定时消息、API 密钥设置、外发检查、模型调用收到什么内容或模型日志（第 5 块）时读；开始后面任何一个要调用模型的块（6、7a、8）时也读。 |
| `docs/handover/piece-6-handover.md` | 要改标签清单怎么生成、线索怎么打标签、账本里的标签行或线索抽屉里的标签（第 6 块）时读；开始第 7a 块（在对话过程中更新线索标签）时也读。 |
| `docs/handover/piece-7a-handover.md` | 要改顾客模拟器、回复调用和它的动作、价格护栏、实时标签、线索的时钟或 `simulate --reset`（第 7a 块），或者要开始第 7b 块（在页面里显示对话）时，读这份。 |
| `docs/handover/piece-7b-handover.md` | 在以下情况阅读本文件：要改线索抽屉的 Overview 和 Chat 标签页、以客户身份打字、模拟器的暂停和交还、三个对话接口或 `state.json` 里的对话数据（第 7b 块），或者要开始第 8 块。 |
| `docs/handover/piece-t1-handover.md` | 在以下情况阅读本文件：要改打标签前的消息文本清洗、渠道表（`leads --monitor --by-source`）或历史表（`leads --signals`）（T1）时；或者要开始 T2（重新给线索打标签）或 T4（按历史表定优先级规则）时。 |
| `docs/handover/piece-t2-handover.md` | 在以下情况阅读本文件：要改标签的具体内容、客户状态和投诉标记、`tags.yaml` 的 `statuses`、`needs`、`action`、`rule` 字段，或线索抽屉里的状态一行（T2）时；或者要开始 T3（让 agent 按标签和状态行动）时。 |
| `docs/handover/piece-t3-handover.md` | 要改状态、投诉标记或标签规则让 agent 做什么、被扣下的回复、"Needs you" 里的"不要联系"确认、定时消息里的价格，或没有消息的 lead 的第一条消息（T3）时读这篇；开始做给 lead 排序的 T4 时也读。 |
| `docs/handover/piece-t4-handover.md` | 要改 lead 怎么排序时读：档位、`rules.yaml` 的 `priority:` 一节、理由那一句、哪些 lead 不参加排序、`plan` 和 `write` 的处理顺序，或页面和 Ask 面板里的档位（T4）。 |
| `docs/handover/piece-8-handover.md` | 要改 Ask 面板时读：它的读取工具、Ask 调用收到的内容、对答案里数字的检查、提案以及接受提案后的效果、三个 Ask 接口或页面里的聊天（第 8 块）；或者要开始第 T4 块（线索优先级）或第 9 块（回顾和报告）时读。 |
| `docs/handover/reset-button-handover.md` | 要改页面上怎么重置模拟时读：“Reset the simulation”按钮、它的接口 `POST /api/simulation/reset`，或重置后报告的数量。 |
| `docs/handover/window-3mo-handover.md` | 在以下情况阅读本文件：要改 Agent 跟进哪些线索（线索时间窗）、线索怎么进入流程、店里最后一次联系之后的等待、`rules.yaml` 的 `lead_follow_up` 一节、它的接口 `POST /api/rules/lead-follow-up`，或设置弹窗“New lead follow-up”里两个真实控件。 |
| `docs/handover/sim-replies-handover.md` | 在以下情况阅读本文件：要改顾客模拟器扮演谁（`shops/liberty-dog-spa/attitudes.yaml` 里的顾客和它们的字段、回复比例、顾客怎么分给线索、从不回复的顾客），或要改页面上的“Booked by the agent”数字；或者要做编辑这些顾客的页面。 |
| `docs/handover/sim-settings-handover.md` | 在以下情况阅读本文件：要改模拟器的顾客在页面里怎么显示或编辑：Memory 页面上的卡片“Settings · Simulated customers”、`core/simedit.py`、接口 `GET` 和 `POST /api/simulation/customers`，或保存到 `shops/<shop>/attitudes.yaml` 时的检查。 |
| `docs/handover/auto-sim-handover.md` | 在以下情况阅读本文件：要改用户在页面里批准草稿之后发生什么：该线索模拟对话的后台运行（`core/autorun.py`）、开关“Run the simulated conversation when I approve a message”、接口 `GET` 和 `POST /api/simulation/auto-run`、线索上的“进行中”提示，或对话运行时拒绝重置。 |
| `docs/handover/apply-proposals-handover.md` | 在以下情况阅读本文件：要改接受一条提案之后发生什么：提案可以改的固定设置清单（`core/settings.py`）、写入和撤销（`core/changes.py`）、第二个确认页、接口 `POST /api/proposals/<id>/accept`、`/confirm`、`/decline` 和 `POST /api/changes/<id>/undo`、账本里的 `rule_changes` 表，或 Ask 面板里的 “Applied changes” 列表。 |
| `docs/handover/lead-definition-finding.md` | 需要了解“线索”和“已预约”是怎么定义出来、怎么和演示页数字对上的这段经过时读；现行定义在 `growth-agent-runtime/core/leads.py` 的开头。 |
| `docs/handover/services-research-handover.md` | 只需要服务调研的简短版（行过滤条件、陷阱、关键数量），不想打开完整的 `growth-agent-runtime/docs/services-research.md` 时读。 |
| **`knowledge/`：agent 知道的、不属于某一家店的知识** | |
| `knowledge/README.md` | 要新增或修改一个知识条目，或需要知道每次模型调用加载哪些条目时读。 |
| `knowledge/agent-standards.md` | 要搭建或检查任何一个替店铺写内容的模型调用（定时消息、回复、复盘总结、Ask 面板），需要行为准则时读：什么算好消息、怎么对待店主的修改、哪些成果可以声称。 |
| `knowledge/new-lead-follow-up.md` | 要搭建或检查写定时消息的那次调用，或 playbook 的各个步骤时读：第一次联系说什么、后面每一步有什么不同、什么时候什么都不写并停下。 |
| `knowledge/conversation-handling.md` | 要搭建或检查在对话中回复的那次调用时读：什么时候提问、报价、给出时间、预约、停下或转交。 |
| `knowledge/consent-and-opt-out.md` | 需要判断某条线索能否在某个渠道收到消息、每条短信和邮件必须带什么、客户要求停止时怎么办时读。 |
| `knowledge/grooming-basics.md` | 回复调用需要美容知识时读：某种毛发该剪毛还是洗澡、怎么谈打结、哪些问题不该由 agent 回答。 |
| **`shops/liberty-dog-spa/`：店铺内容** | |
| `shops/liberty-dog-spa/playbooks/new-lead.md` | 要改 Agent 给这家店写的消息的语气时读；想知道哪些措辞默认值店铺还没确认时也读。写定时消息的模型拿到的是这个文件的全文。 |
| **`web/`：本地页面** | |
| `web/live-agent-notes.md` | 准备修改 `web/index.html` 时读：它和演示页 `01-main` 有什么不同、页面从哪里读线索数据、怎么预览。第 2a 块的交接说明就是这份文件。 |

每次模型调用加载哪些知识条目，见 `knowledge/README.md` 里的“条目怎样到达模型”一表；这里不重复。
