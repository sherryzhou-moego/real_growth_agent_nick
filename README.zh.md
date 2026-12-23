# growth-agent-runtime

在以下情况阅读本文件：第一次打开这个项目，或需要知道目前做好了什么、怎么运行、每条命令和页面显示什么。

我们自己搭的 Growth Agent，只供自己测试。范围：只做一个 Autopilot，新线索跟进。它基于一家店真实数据的本地快照工作，快照是手动从 Redshift 拉一次得到的。**它不会联系任何真实的人**：项目里没有任何短信、邮件或电话的代码。英文版是 `README.md`（以英文版为准）。

方案：`docs/plan.md`。开发用的店：Liberty Dog Spa。

## 这个文件夹里有什么

项目需要的东西都在这里，可以整个交出去。

| 文件夹 | 放什么 |
|---|---|
| `docs/` | 关于项目的文档：方案（`plan.md`）、方案评审、服务调研、数据盘点，以及各搭建会话的交接记录（`handover/`）。每份都有中文版 `.zh.md` |
| `knowledge/` | 不属于某一家店的知识。规则和候选清单见 `knowledge/README.md`。现有五个条目 |
| `shops/<shop>/` | 一家店的内容：id、规则、playbook、服务和价格 |
| `runtime/`、`core/`、`tests/` | 命令行、代码、测试 |
| `web/` | 本地页面。永不发布 |
| `data/` | 真实客户数据。只在本地 |

它从外面用到的只有 `../tools/rsq.sh`，即只读的 Redshift 脚本，而且只有 `snapshot` 需要它。

## 现在有什么（方案中的第 1、2a、2b、3a、3b、4、5、6、7a、7b 块、T1、T2、T3、T4 和第 8 块）

| 部分 | 作用 |
|---|---|
| 店铺配置 | `shops/liberty-dog-spa/shop.yaml` 存这家店的 `company_id`、`business_id` 和时区 |
| Redshift 封装 | `core/db.py`，访问 Redshift 的唯一入口。只放行单条 `SELECT`；公司范围取自店铺配置，调用方不能传 |
| `snapshot` | 手动运行的拉取命令。把这家店的 29 张表写进 `data/liberty-dog-spa/snapshot.sqlite`，并记下每张表的拉取时间 |
| `check` | 把快照的行数和数据清单里的数字对比，并解释差异 |
| `leads --monitor` | 只读快照（不联网）。打印线索漏斗和每个未预约线索的状态，并把同样的内容以结构化数据写到 `data/liberty-dog-spa/leads.json`，供页面读取 |
| 店铺内容（3a） | `shops/liberty-dog-spa/playbooks/new-lead.yaml`（步骤、时间、渠道）、`rules.yaml`（发送时段、跳过谁、转人工规则），以及 `shop.yaml` 里的三个文案字段。店里还没确认的值都标了 `DEFAULT` |
| 护栏（3a） | `core/guardrails.py`：同意、退订、跳过、每步只发一条、发送时段。只在代码里：规则文件和模型都关不掉 |
| 账本（3a） | `data/liberty-dog-spa/state.sqlite`：审批队列、退订和其他线索事件、护栏拦下了什么。每一行都标着 `real`、`simulated` 或 `typed` |
| `plan`（3a） | 算出每个线索的下一步，跑护栏，给每个到期的线索排一条草稿。打印排了什么、每条护栏拦了什么，只给数量。**草稿只是本地文件里的一行：不发送任何东西** |
| 审批（3b） | 在页面里，等待中的草稿可以批准、编辑后批准、写明原因拒绝，或者留一条评论要求重写。每个操作在账本里是一行（谁、什么时候、备注、改前和改后的文字）。批准之前护栏会再跑一遍。**批准后的消息不会送到任何地方**：它以 `approved` 状态留在账本里，直到顾客模拟器做出来 |
| 记忆（3b） | `shops/liberty-dog-spa/memory/feedback.jsonl`：用户的编辑、拒绝原因和评论，一行一条，名字换成占位符，不含电话和邮箱。模型每次写草稿都会拿到它；Memory 页显示它 |
| API 密钥（5） | 你在页面里粘贴 Anthropic API 密钥（Memory 页的 "Settings"）。它只存在一个文件里：`data/liberty-dog-spa/api-key`，只有你能读，不进 git，不进页面，也不进 `state.json`。页面只显示"已设置"和密钥的最后四位 |
| 模型写草稿（5） | `core/writer.py`：每条草稿调用一次 Claude API（模型 `claude-opus-5-6`）。它替换等待中草稿的占位文字；你要求重写时，它写一条新草稿。**每条草稿仍然要等你批准。** 没有密钥时，草稿保留占位文字，页面会说明 |
| 发给模型的内容（5） | 由方案第 2 节的表固定。每个线索是一个代号（`L-0007`）；主人和宠物的名字是占位符，在你的电脑上才填入；不含电话、邮箱和真实消息原文。另外有知识条目（只取规则部分）、店铺内容、你保存的反馈、几个真实空档 |
| 外发检查（5） | `core/outgoing.py`，写在代码里的护栏：每个请求发出前都会被检查，含电话号码、邮箱地址或主人姓名的请求会被拒绝，不会发出 |
| 模型日志（5） | 每次调用、每个被拒的请求，都是账本里的一行（`model_calls`）：发了什么、回了什么，原样记录。页面在 Settings 下显示 |
| `write`（5） | 和页面上的 "Write with the agent" 一样，只是在命令行里对所有等待中的草稿执行。`write --dry-run` 生成每个请求并跑外发检查，但不调用任何东西 |
| `tags`（6） | 线索标签，分两步。`tags --propose`：模型读 200 个消息对话（从所有写过消息的客户里抽样），把一份标签清单写到 `shops/liberty-dog-spa/tags.yaml`（只有名称、说明和数量，从不引用消息原文），由你修改并批准（`tags --approve`）。`tags --run`：模型给快照里的每条线索打标签，而且只给线索打；有"人写的消息"的线索每条调用一次，其余线索不调用，直接记为 "no signal"。每个标签都带把握程度和它依据的那条消息。`tags --review` 把 30 条打过标签的线索写进一个本地文件，供你抽查。发给模型的消息都先清洗过：没有电话、邮箱和姓名。标签绝不涉及健康、钱、家庭、族裔或宗教：代码会丢掉这类标签。两步都要等 API 密钥；`--dry-run` 只显示会发什么，不调用任何东西 |
| `simulate`（7a） | 命令行里的对话。第二个 agent 扮演顾客，覆盖任务里 agent 可以联系的线索（当前数据是 24 个）；这些顾客是谁，见下面“模拟顾客”一行，三类服务都覆盖到。每个线索有自己的时钟：到期的定时消息被批准、送达，顾客回复；agent 先问狗的体重和要做的服务，按价目表报价，给出空闲时间并预约，或者转人工、记录退订、记下“不感兴趣”。每来一条消息，线索状态、预约和标签都跟着更新。`--auto-approve` 会替模拟批准每条等待中的定时消息，让一次运行自己跑完；不加它，线索会停在草稿处等你。`--reset` 把模拟恢复到起点，不删除你做过的任何事。不联系任何人：每条消息只是账本里的一行 |
| 页面上的对话（7b） | 线索的抽屉有两个标签页。**Overview** 和以前一样，它的时间线现在是对话的摘要，每条消息一行。**Chat** 把完整历史显示成聊天气泡，每个气泡带渠道、时间和来源（real、simulated 或 typed），还有一个输入框，你可以以这位客户的身份打字：agent 会回复，也能约上时间，预约随后出现在 Schedule 页面。打字会让这条线索的模拟客户暂停，直到你把它交还。已批准的消息可以在页面上送达模拟客户。不会联系任何人 |
| 文本清洗（T1） | `core/textclean.py`：消息在被读来打标签之前，代码先去掉网页代码、引用的旧邮件和“Sent from my iPhone”这类签名行。剩下的就是客户自己写的话；什么都不剩的消息算作没写过。标签列表、打标签和回复调用看到的真实历史消息读的都是清洗后的文本，页面上“标签背后的消息”显示的也是它。当前快照上，客户发的 447 封邮件里有 407 封被它改动，超过 300 个字符的邮件从 413 封降到 16 封。快照本身不改 |
| 渠道表（T1） | `leads --monitor --by-source`：按来源（在线预约、登记表、电话、短信）列出线索数、已预约、预约率和未预约，再列出一小时后还没预约的线索和其中后来预约的人数、30 天以前的线索的同样两个数，以及店员发过短信的和客户写过消息的线索数。第二张表按网页来源拆分，581 条线索里只有 90 条有这个信息。线索数达到 20 才显示比率。由代码从快照算出，只用真实数据，不用模型。页面在任务数字下方显示第一张表 |
| 历史表（T1） | `leads --signals`：按信号算的预约率，基数是进来一小时后还没预约的线索（581 条里的 301 条；其中 66 条后来预约了，22%）。信号有：线索的年龄、是否已有宠物或体重记录、来源、客户是否写过消息、店员是否发过短信，等等。一个信号只有发生在预约之前才算；不到 30 条线索的组标为“small”（样本小）。只用代码，只有计数和比率。从 T2 起，它还会给每个标签和每个状态各打印一行，只有当背后那条消息早于预约时才计入；这些行来自打标签的模型，而且每一组都很小 |
| 标签的具体内容（T2） | 标签可以带上它具体指什么。在 `shops/liberty-dog-spa/tags.yaml` 里，每个标签有 `needs`：`times`（打标签时加上星期几和时段，例如 "Sat, morning"）、`note`（模型用自己的话写的一句短语，例如 "no shaving"）或 `none`。短语里如果有电话、邮箱、名字、占位符或敏感词，代码会丢掉它；标签本身保留，显示为“缺具体内容”。2026-12-22 重跑之后：581 条线索里 67 条有标签，共 97 个标签，其中 9 个带具体内容（"Limited times" 4 条线索，"States services wanted" 5 条），没有缺的，也没有被丢掉的短语 |
| 客户状态（T2） | 每位客户一个状态，和标签分开：满意、中性、困惑、不满、生气，由打标签的同一次调用读出；客户什么都没写时是“未知”。状态旁边还有一个是或否：有未解决的投诉。代码里的关键词扫描（退款、投诉、差评之类）可以加上这个标记，但不能去掉。状态不会自己过期：它显示背后那条消息的日期，你可以在线索抽屉里清除；客户发来下一条消息时会重新设置。真实历史和测试对话各有自己的一行，对话永远不会覆盖真实那一行。2026-12-22 重跑之后：满意 15、中性 131、困惑 2、不满 1、生气 0、未知 432；未解决的投诉 0。现在还没有任何东西根据状态行动：规则是 T3 |
| 标签清单的格式（T2） | `tags.yaml` 现在有 `statuses` 一节（五个键由代码固定，文字由你写），每个标签还有 `needs`、`action`（告诉 agent 该怎么做的一句话；18 个标签里 15 个有，3 个只是描述）和 `rule`（4 个标签：`hand_off`、`confirm_stop`、`no_nudge`、`prefer_slots`）。动作和规则已经写进文件，`tags` 会统计它们，从 T3 开始才真正使用 |
| 状态规则（T3） | 状态让 agent 做什么，由代码执行（`core/guardrails.py`），不管模型写了什么。**生气，或有未结投诉**：lead 直接交给你；agent 不回复（客户收到店铺固定的转交话术），也不起草定时消息。**不满**：不起草催促消息，agent 写的每条回复都扣下等你批准，不直接发出。这些规则在消息排队时、你批准时、即将送达时，以及回复存入之前都会执行 |
| 标签的动作和规则（T3） | `tags.yaml` 里每个标签的 `action` 会作为指令连同标签的具体内容一起给 agent，回复和定时消息都是。其中五个标签还有由代码执行的 `rule`："Complained before" 交给你，"Not booking now" 不催促，"Limited times" 把合适的空闲时间排在前面，"Asks about price" 在体重和服务都已知时允许定时消息写目录价格，"Asked not to contact" 见下一行。没有动作的 3 个标签只显示，不使用 |
| "不要联系"标签（T3） | 单凭标签绝不会把 lead 放进屏蔽名单。带 "Asked not to contact" 标签的 lead 会成为页面 "Needs you" 里的一项：你点 "Confirm: do not contact"（lead 进入本地屏蔽名单）或 "Not a stop request"（标签被移除）。在你回答之前，不为这个 lead 起草任何消息。真正的 STOP 关键词仍然和以前一样立刻屏蔽 |
| 没有消息时的第一条消息（T3） | 对于自己没写过、也没人给他写过消息的 lead，请求里会写明记录里有什么（预约停在选时间、更早就离开、填了带宠物的表单，或只有来源），以及预约系统的自动短信是否已经发过。消息只说这些。每种情况的开场是 `playbooks/new-lead.md` 里的一张表，标着 DEFAULT。抽屉里显示 "No messages yet" 和已知信息，而不是 "No signal" |
| Lead 优先级（T4） | 每条打开的 lead 有一个档位（高、中、低）和一句理由（"New: came in 5 hours ago"、"Pet and weight on file, 12 days old"）。档位由固定规则决定；模型不打分，理由由代码拼出来，不取自消息原文。规则（天数门槛、哪些标签算数、档内顺序）在 `shops/liberty-dog-spa/rules.yaml` 的 `priority:` 一节，全部标了 DEFAULT：要改就改那里。**只有"进来多久"的几条规则和"宠物加体重"这一条有这家店的历史数据支持；其余是你的判断，没有测量过。**档位只决定先后：页面里的 lead 列表、等你批准的草稿，以及 `plan` 和 `write` 处理 lead 的顺序。它不改任何步骤、时间、草稿或护栏：没有同意记录的高档 lead 照样没有草稿。不参加排序、在读任何规则之前就由护栏决定的：已退订的 lead、你还没回答的"不要联系"标签、生气的客户、未结投诉。态度和价值（多只狗、说了要什么服务）只在档内移动 lead。当前快照上：41 条参加排序（高 2、中 25、低 14），2 条不参加。细节：`docs/handover/piece-t4-handover.md` |
| 价格护栏（7a） | 每条回复在存为“已送达”之前都由代码检查：不是价目表价格的金额，或承诺的折扣，一律不送达。代码会告诉 agent 原因并让它重写；四次都不行就转给人工 |
| `slots`（4） | 从快照算出未来 14 天可预约的首次到店时间：员工在店铺营业时间内的可用时间，减去没有取消的已订服务和日历 block，再减去本地预约。按天和员工列出，然后打印回测：有多少真实的已订服务，开始时间落在算出来的可用时间内（及格线 95%；当前快照是 96.9%，所以空档标为 "verified"）。它什么都不写 |
| 预约（4） | 一条预约是账本里的一行，标 `simulated` 或 `typed`，永远不是 `real`，也不往 MoeGo 写任何东西。**同一个时段不能订两次**：护栏拿每条预约去对算出来的空档，账本也拒绝时间重叠。现在的预约要么是手动做的测试（Schedule 页，或 `slots --book`），要么是 agent 在模拟对话里约上的（`simulate`） |
| `serve` | 页面的本地服务器，只在 127.0.0.1 上。它重建 `leads.json`，跑一次 `plan`，写出 `data/liberty-dog-spa/state.json`，然后提供 `web/` 和页面数据。它接受的写入请求只有四个审批操作、两个预约操作（订一个测试、取消）、保存/测试/移除 API 密钥，以及"写这条草稿"，而且只接受它自己的页面发来的。不向任何客户发送任何东西 |
| 页面 | `web/index.html`：本地页面，复制自 Nick 的 demo `01-main`。只在本地，永不发布。它显示 agent 跟进的真实线索、它们的状态和数量，以及数据的日期。改了什么见 `web/live-agent-notes.md` |
| Ask 面板（8） | 页面右侧的聊天（“Ask”），以及命令行里的 `ask "问题"`：你以店主身份提问，agent 根据数据回答。代码先运行 11 个读取工具（漏斗和渠道表、历史表、任务里的线索（用代号）、草稿、“Needs you”、可预约时间、本地预约、标签和状态、记忆、模拟结果、提案；再加上你点名的线索的卡片），模型调用一次来组织答案，然后代码检查：任何工具结果里都没有的数字不会显示。你输入的名字在发出前会换成线索代号；页面再把名字放回去。它不能执行动作：不批准、不发送、不预约、不改任何东西。你提出的修改会存成一条提案，带 Accept 和 Decline；接受只记录你的决定，不改任何文件。新线索跟进以外的问题会得到 “I can't help with that here”。细节：`docs/handover/piece-8-handover.md` |
| 重置按钮 | Memory 页面上"Settings · Simulation"卡片里的"Reset the simulation"。你确认后，它用同一段代码做 `simulate --reset` 做的事，然后显示清掉了多少条。不调用模型 |
| 模拟顾客（sim-replies） | 模拟器扮演谁，都在一个你可以改的文件里：`shops/liberty-dog-spa/attitudes.yaml`。里面有 22 种顾客，每种都是普通字段：背景、想要什么、处境、怎么回复、权重、是否回复、是否打算预约，以及打算体现哪些标签和状态（`reaches`）。9 种打算预约（只有周六上午有空、问价格、指定某位美容师、狗怕吹风机、想今天或明天来、听说口碑好、之前取消过、不确定选哪种服务、回复慢且只发短信）；7 种会回复但不预约（想先看看店、在比较几家店、发工资后再约、现在不约、有两只狗、自己去网站预约、更想打电话）；5 种需要小心处理（要求不要再联系、回复 STOP、不满、生气、投诉）；1 种从不回复。合起来打算体现全部 18 个标签、全部 5 种状态和投诉标记。`settings.reply_share`（0.9，标了 `DEFAULT` 的猜测值）是模拟线索里会回复的比例；`settings.leads`（24，标了 `DEFAULT` 的猜测值）是多少个线索有模拟顾客。当前数据：24 个线索，22 个会回复，2 个从不回复，10 个打算预约。页面上线索任务的“Booked by the agent”现在统计被模拟或手打对话约上的线索，标明来源和“not a real booking”；旁边的真实数字不变。详见 `docs/handover/sim-replies-handover.md` |
| 线索时间窗和进入规则（window-3mo） | Agent 跟进最近 90 天内创建的线索（之前是 30 天）。每条会跟进的线索都从流程第一步开始，不管它多久以前进来，后面的步骤从 Agent 自己的上一步算起；店里最近 3 天内发过消息或打过电话的线索，等满 3 天再说。这两个数字是 `shops/liberty-dog-spa/rules.yaml` 里的 `lead_follow_up`，任务的设置弹窗（Autopilot，Settings）读取并保存它们：Who 面板里的“How long ago”和第一步里的“Last contact”。弹窗里其余部分仍是 demo 的内容，不改变任何真实规则。详情：`docs/handover/window-3mo-handover.md` |
| 编辑模拟顾客（sim-settings） | Memory 页面上的卡片“Settings · Simulated customers”显示模拟在扮演什么，并且可以改：两个数字（模拟多少条线索、回复比例），以及每一种顾客的名称、背景、想要什么、处境、怎么回复、权重、是否回复、是否打算预约、要体现的标签和状态。可以编辑一种、新增一种、删除一种。保存只写 `shops/liberty-dog-spa/attitudes.yaml`，不写别的；每个字段都检查，文字里有电话号码或邮箱地址会被拒绝，模拟器加载不了的文件绝不会写入。改动在下一次模拟运行时生效；已记录的对话不会被改写（重置模拟后才会重新分配顾客）。不调用模型。详情：`docs/handover/sim-settings-handover.md` |
| 测试 | 478 个测试（其中 26 个针对页面上模拟顾客的编辑：显示什么、每一种保存、文件里保留什么、每一种拒绝、接口；14 个针对线索时间窗和进入规则；16 个针对模拟顾客：文件的字段、每个标签和状态都有顾客体现、回复比例、从不回复的顾客、一路约到底的顾客以及之后页面数据显示什么；其中 5 个针对重置按钮；其中 35 个针对 T4：每档每条规则和它的理由、档内顺序、改过的规则文件、在"所有 lead 都是高档"的规则文件下仍不参加排序的 lead、真实数据和对话数据分开，以及档位不改变 `plan` 任何决定的证明；29 个针对第 8 块：每个 Ask 工具、Ask 调用收到的内容、对它的外发检查、工具没返回过的数字、数据答不了的问题、想执行动作的替身模型、存下但未应用的提案、各接口；其中 47 个针对 T3：每条状态规则和标签规则（包括替身模型给出相反答案的情况）、被扣下的回复、"Needs you" 的确认、定时消息里的价格、没有消息的 lead 的第一条消息、外发检查对新输入的检查；其中 21 个针对 T2：标签的具体内容和对短语的检查、状态和投诉扫描、账本里的行和清除、`tags.yaml` 的新格式、抽屉的数据；其中 19 个针对 T1：用编造的邮件测文本清洗、渠道表、历史表；其中 21 个针对页面上的对话：以客户身份打字、暂停和交还、三个接口）：只允许 SELECT、公司范围、线索定义、页面数据（`state.json`）、本地服务器、每一条护栏（放行和拦截两个方向）、账本、plan、每个审批操作和接口连同它们的拒绝情况，空档、回测、预约和"不能重复预约"护栏，外发检查、API 密钥文件、用替身代替模型的写草稿流程，标签清单、打标签和页面数据里的标签，以及对话：价格查询、价格护栏、agent 的每个动作、STOP 和投诉的路径、实时标签、模拟器的运行和 `--reset` |

只有在你保存了密钥、并且要求写草稿、点了 Test，运行 `tags --propose`、`tags --run`、`simulate`，在页面里使用线索的 Chat 标签页或 "Deliver to the simulated customer"，或在 Ask 面板里（或用 `ask`）提问时，才会调用模型；测试从不调用模型。没有任何东西会自动从 Redshift 拉数据：想看更新的数据，就再手动运行一次 `snapshot`。

## 怎么运行

在本文件夹下：

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # 只需第一次
.venv/bin/python -m runtime snapshot
.venv/bin/python -m runtime check
.venv/bin/python -m runtime leads --monitor
.venv/bin/python -m runtime plan
.venv/bin/python -m runtime write --dry-run
.venv/bin/python -m runtime tags
.venv/bin/python -m runtime slots --days 14
.venv/bin/python -m runtime simulate --dry-run
.venv/bin/python -m runtime ask --dry-run
.venv/bin/python -m runtime serve
.venv/bin/python -m unittest discover -s tests
```

- `simulate` 让模拟顾客开始对话，需要 API 密钥。`simulate --dry-run` 只显示会模拟哪些线索（只有计数）。`simulate --auto-approve` 把每个模拟线索跑到结束；`--limit 2` 只跑两个线索，`--attitude complains` 只跑该态度的线索。`simulate --reset` 把模拟恢复到起点。见下面的“对话”。
- `ask "How many leads booked?"` 以店主身份向 agent 提问，打印答案，线索用代号表示，不出现名字；它需要 API 密钥，每个问题约 5 美分。`ask --tools` 打印读取工具返回的内容（数量和代号），不调用模型。`ask --dry-run` 构建请求并运行外发检查，不调用模型，不写入任何内容。
- `snapshot` 大约要 25 分钟。它先生成一个新文件，所有表都成功后才替换旧文件，所以中途失败不会破坏上一次的快照。失败后用 `snapshot --resume` 只拉还缺的表。
- `snapshot --only customers,pets` 只刷新指定的表。`snapshot --list` 列出表名。
- 如果报 SSO 或 token 错误，先运行 `aws sso login --profile moego` 再重试。
- `leads --monitor --all` 列出所有未预约的线索，而不只是 agent 会跟进的那些。线索只显示 id。
- `leads --monitor --by-source` 改为打印渠道表：按来源、再按网页来源列出线索数、预约数和比率。`leads --signals` 打印历史表：按信号算的预约率。两者都只读快照，只打印计数和比率，不出现任何一条线索。
- `leads --priority` 打印每个优先级档位、每条命中规则下打开的 lead 数，以及有多少条不参加排序和原因。只有计数；不写任何东西。`leads --monitor` 在自己的表后面打印同一段。
- `plan --dry-run` 显示 `plan` 会排什么，但什么都不写。`plan` 跑两次不会多排。草稿排进队列时用的是固定的占位文字（`shops/liberty-dog-spa/playbooks/new-lead-templates.yaml`）；之后由模型写出自己的文案来替换它。
- `write` 让模型写所有还带着占位文字的等待中草稿，并重写你评论过的草稿。它需要在页面里保存好的 API 密钥，只打印数量。`write --dry-run` 不调用任何东西、不写任何东西：它生成每个请求，并告诉你有多少会被发出、多少会被外发检查拒绝。`write --limit 3` 写完三条就停。
- `slots --days 14` 按 `shops/liberty-dog-spa/rules.yaml` 里指定的服务（`booking.list_service`，是默认值）列出空档；`--service bath_s` 换成 `services.yaml` 里的另一个服务。`slots --book STAFF_ID@2026-12-29T13:00` 把一个空档订成本地测试预约（加 `--lead CUSTOMER_ID` 就是给某条线索订），`slots --cancel BOOKING_ID` 取消一条。员工 id 在 `slots` 打印的列表里。

## 页面

用 `.venv/bin/python -m runtime serve` 启动，然后打开 `http://127.0.0.1:8775/`。按 Ctrl+C 停止。`--port 8780` 换端口；`--no-rebuild` 直接用已有的 `state.json`。

| 页面显示 | 来自 |
|---|---|
| 数据的日期和时间，每个页面 logo 旁边都有 | 快照里最早的一次拉取时间，按店铺时间 |
| Dashboard：2026-07-17 以来的全部线索、多少已预约、agent 跟进多少 | 真实数据 |
| Autopilot 的 New lead follow-up：agent 跟进的线索，按状态分 | 真实数据 |
| 线索抽屉：宠物、线索何时从哪来、状态、能否发短信、到目前为止的消息 | 真实数据 |
| 线索列表和抽屉里的 "Planned"：下一步，以及到期时的草稿，标着 "Draft · simulated · not sent" | 账本（`plan`） |
| 被护栏拦住的线索显示 "No message" 和原因（没有短信许可、已退订） | 护栏 |
| Done 标签和 "Opted out" 数字：没有预约就关闭的线索 | 真实的 STOP 回复来自真实数据；其他情况标 "simulated" 或 "typed" |
| Dashboard 的 "Needs you"：等你批准的草稿，每条有 Approve、Edit、Ask for a rewrite 和 Reject 四个按钮。线索抽屉里草稿下面也是这四个按钮 | 账本 |
| Memory：你的编辑、拒绝原因和评论 | 店铺的记忆文件 |
| Memory 页的 "Settings"：API 密钥（是否已设置、最后四位）、模型、真实消息原文能否发给模型、发给模型内容的日志 | 密钥文件、账本 |
| Schedule：这次测试里做的预约（日期、时间、美容师、宠物、线索、服务、来源、origin），下面是按天和美容师列出的首次到店空档，以及回测结果 | 账本和快照 |

在 Schedule 页做一个测试预约：点一个空档，选一条线索或 "no lead"，再点 "Book as a test"。预约出现在表里，标 "typed"，那个时间不再提供。点 "Cancel" 就把它放出来。给某条线索订测试预约后，这条线索显示为已预约（typed），跟进结束，所以它等待中的草稿会被撤回；真实数字不变。店铺的真实预约从不列出，只按天计数。

让 Agent 写草稿（第 5 块）：

1. 打开 Memory 页。在 "Settings" 下粘贴你的 Anthropic API 密钥，点 "Save key"，再点 "Test"。测试会做一次很小的调用，告诉你这个密钥能不能用这个模型。
2. 打开 Dashboard。在 "Needs you" 顶部点 "Write N drafts with the agent"，或者在某一条草稿下点 "Write with the agent"。每条草稿需要几秒。新文案会出现在草稿里，标着 "Written by the agent"，并附 Agent 的一句说明。它仍然等你批准。
3. 对一条草稿点 "Ask for a rewrite"：写下要改什么。Agent 会马上写一条新草稿，新草稿同样等你批准。你的评论会保存在 Memory 里，以后每次写草稿都会给到 Agent。
4. Settings 下的 "Show what went to the model" 列出每一次调用：请求和回答。

如果 Agent 写不了某条草稿（没有密钥、API 拒绝、外发检查发现了电话、邮箱或姓名），草稿保留原来的文字，原因会显示在这条草稿上。

线索标签（第 6 块），保存密钥之后，在 `growth-agent-runtime/` 下运行：

1. `.venv/bin/python -m runtime tags --propose`：5 次模型调用。它打印建议的标签和数量，并写出 `shops/liberty-dog-spa/tags.yaml`。
2. 打开这个文件。可以改标签名或说明、删掉一个标签、加一个标签。然后运行 `.venv/bin/python -m runtime tags --approve`。
3. `.venv/bin/python -m runtime tags --run`：有消息的线索每条调用一次（当前快照是 242 条；其余 339 条线索不调用，直接记为 "no signal"）。`--limit 20` 先打 20 条；以后再运行，它会从停下的地方接着做。
4. `.venv/bin/python -m runtime tags --review`，然后用浏览器打开 `data/liberty-dog-spa/tags-review.html`：30 条线索，每条都有它的标签、每个标签依据的消息，以及人写的消息。给每条勾选"对"、"错"或"漏"。在依赖这些标签之前先做这一步。
5. 页面里，线索的抽屉显示 "Lead tags"：每个标签带把握程度和来源；点一下可以看到它依据的消息。还没打过标签的线索会写明。
6. 从 T2 起（如果 `serve` 是之前启动的，先重启）：标签上直接显示具体内容（"Limited times: Sat, morning"）；标签上方多了一行 "Status"，显示客户的状态、从哪天开始，以及有投诉标记时的 "Open complaint"。点开可以看到背后的那条消息和 "Clear status" 按钮。第 4 步的抽查文件里也有具体内容和状态。单独运行 `tags` 会打印每个状态有多少线索，以及每个标签有多少条带了具体内容。

7. 从 T3 起（重启 `serve`）：Dashboard 的 "Needs you" 还会列出要你确认的"不要联系"标签、按状态直接交给你的 lead，以及为你扣下的回复。`plan --dry-run` 打印每条规则扣住多少 lead；`tags` 打印每条规则对应的 lead 数。
8. 从 T4 起（重启 `serve`）：Autopilot 里的 lead 列表默认按优先级排序，先是 "Needs you" 的 lead，然后高、中、低；每条 lead 的名字下面显示档位和一句理由，抽屉里有一行 "Priority"。渠道表上方的 "Lead priority" 框里有各档数量、规则和每条规则的依据。要换别的顺序用 "Sort"。

不带任何选项的 `.venv/bin/python -m runtime tags` 打印当前进度，只有数量。如果打标签时模型提出了清单里没有的标签，它会列在那里，只有运行 `tags --accept KEY` 之后才生效。

对话（第 7a 块），在 `growth-agent-runtime/` 下运行，需要先保存密钥：

1. `.venv/bin/python -m runtime simulate --dry-run`：哪些线索会有模拟顾客（当前数据是 24 个），多少个会回复、多少个从不回复，按态度、想要的服务、起始状态和来源计数。不调用任何模型。
2. `.venv/bin/python -m runtime simulate`：每个模拟线索走到它的下一条定时消息。你还没批准的草稿会让线索停在那里（“waiting for your approval”）；在页面里批准后再运行一次。你已批准的消息会送达给模拟顾客，对话随即开始。
3. `.venv/bin/python -m runtime simulate --auto-approve`：同上，但模拟线索的每条等待中的定时消息都会被“替模拟”批准，所有模拟线索无人值守跑到结束。**这会用掉这些线索上等你审批的草稿**，直到你 reset：它们会显示为已送达，批准记在模拟名下，不记在你名下。
4. 只打印计数：每段对话怎么结束、叠加模拟结果前后的线索状态、模拟预约、标签行数、模型调用次数和 token。真实漏斗和任务计数不会变。模拟预约会显示在 Schedule 页。
5. `.venv/bin/python -m runtime simulate --reset`：对话、模拟预约、退订、转人工、标签和时钟都清掉，每条定时消息回到你留下它时的状态（草稿，或你批准过就是已批准）。你自己的批准、修改、评论和拒绝、反馈文件、真实标签、标签清单和模型日志都保留。

实时标签需要已批准的标签清单（`tags --approve`）；没有的话对话照常进行，但不写标签。

页面上的对话（第 7b 块），需要先保存密钥。如果 `serve` 是在这一块之前启动的，请重启：

1. 在 Autopilot 的 New lead follow-up 里打开一条线索。抽屉有两个标签页：Overview 和 Chat。
2. Chat：以气泡形式读完整历史。每个气泡写着谁写的、渠道、时间和来源：`real`（店铺的真实历史）、`simulated`（agent 或模拟客户）或 `typed`（你）。
3. 在输入框里以客户身份打字，按回车。几秒后 agent 回复。问一个时间并接受：预约会出现在 Schedule 页面，标为 `typed`。
4. 如果这条线索有模拟客户，打字会让它暂停。点 "Hand back to the simulator" 让它重新作答。
5. 在 Overview 标签页批准一条草稿，然后点 "Deliver to the simulated customer"：消息送达模拟客户，对话一直运行到结束，或到下一条草稿等你审批。第一次点时会选出模拟客户。
6. 已结束的对话没有输入框。Memory 页面上的"Reset the simulation"（"Settings · Simulation"卡片），或 `.venv/bin/python -m runtime simulate --reset`，可以重新开始。

真实计数永远不变：打字和模拟的结果都带着来源显示，不计入漏斗。

批准草稿：

| 按钮 | 会发生什么 |
|---|---|
| Approve | 草稿变成 "Approved · not delivered"。不发送任何东西 |
| Edit | 改文字，然后点 "Save and approve"。原来的文字会保留，并显示为 "Before your edit" |
| Ask for a rewrite | 写下要改什么。设置了 API 密钥时，Agent 马上写一条新草稿，新草稿同样等你批准。没有密钥时，这条草稿一直等待重写，直到你加上密钥并点 "Write the rewrite now" |
| Reject | 写明原因。这条线索的这一步被放弃，`plan` 不会再把它排进队列 |

每条草稿只能操作一次：第二次会被拒绝。如果你批准时护栏已经拦住这条线索（比如它退订了），批准会被拒绝，草稿被撤回，页面会说明原因。

- 页面显示主人的名字（不含姓）、宠物的名字和品种，以及消息正文。它从不显示姓、电话或邮箱；消息里的电话号码和邮箱地址会被替换成 `[phone]` 和 `[email]`。
- 页面每 3 秒向服务器问一次有没有变化，所以新的 `state.json` 不用刷新就会出现。想看到更新的店铺数据，要先手动再跑一次 `snapshot`，再重启 `serve`。
- 线索、他们的消息和所有数量都标着 `real`。agent 的草稿标着 `simulated`，不计入真实数量。没有发送过任何东西，批准过的草稿也一样。
- 右上角的 Ask 按钮打开 Ask 面板（第 8 块；如果 `serve` 是之前启动的，先重启）。点一个主题或输入问题；你提出的修改会作为提案出现在聊天下方，带 Accept 和 Decline。聊天只保存在页面里：刷新后清空，提案会保留。
- 仍是 demo 自己的内容：任务的步骤和 Settings，以及 Dashboard 上的 “Passed on to you”。
- 改代码之前启动的 `serve` 会继续跑旧代码：先停掉，再重新启动。

## 本地数据是真实数据

`data/` 里有真实的客户姓名、电话、邮箱和消息内容。不要发布、不要复制到别处、不要把其中的行粘贴到任何地方。Git 已忽略它。

## 谁算线索

定义集中放在一个地方：`core/leads.py` 的开头。

| 术语 | 含义 |
|---|---|
| 线索 | 2026-07-17 以后通过在线预约、登记表、电话或短信创建的记录，不管它现在是什么类型。已删除的记录不算 |
| 已预约 | 至少有一个真实预约，任何状态都算（取消的也算）。被合并到别的记录的，跟到合并后的记录 |
| 状态 | 未联系、已联系未回复、已回复未预约、已预约、不感兴趣（"declined"）、已退订、已转人工。真实的 STOP 回复会得到"已退订"；其他关闭状态来自后面几块的模拟对话 |
| 会跟进 | 未预约，来自在线预约或登记表，在线索时间窗内创建（90 天，即“最近 3 个月”：店铺 `rules.yaml` 里的 `lead_follow_up.window_days`），仍是线索记录，并且没有别的同手机号记录已有预约 |
| 线索怎么进入流程 | 每条会跟进的线索都从流程第一步开始，不管它多久以前进来。店里最近 3 天内发过消息或打过电话的线索（`lead_follow_up.wait_after_shop_contact_days`）要等满 3 天。这两个数字可以在页面里改：Autopilot，Settings，“How long ago”和“Last contact” |
| 同意情况 | “explicit”（允许营销短信且有同意记录）、“flag only”（允许，但没有同意记录）、“none”（不能发短信）。没有许可就不起草电话、短信或邮件 |

## 怎么看 `check` 的输出

| 结论 | 含义 |
|---|---|
| MATCH | 和清单里的数字一致 |
| DRIFT | 相差在 1% 以内（至少 3 行）：正常的每日变动 |
| EXPLAINED | 超出这个范围，但有已知原因，原因打印在表格下方 |
| DIFFERENT | 超出这个范围且没有已知原因：需要查一下 |
