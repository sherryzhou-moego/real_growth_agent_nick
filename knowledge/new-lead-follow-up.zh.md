# 新线索跟进：定时消息该是什么样

什么时候读：要搭建或检查写定时消息的那次调用，或 playbook 的各个步骤时读：第一次联系说什么、后面每一步有什么不同、什么时候什么都不写并停下。

英文主文件：`new-lead-follow-up.md`（AI 只读英文版）。本文件是给用户看的中文对照。

| | |
|---|---|
| 谁读 | 写定时消息 · Ask 面板（解释某条线索为什么收到或没收到消息） |
| 服务的决策 | 第一次联系说什么、不说什么 · 后面每一步和前一步有什么不同 · 什么时候什么都不写并停下 · 消息怎样为回复和预约铺路 |
| 状态 | 2026-12-22 依据营销方法调研和计划为本项目重写 |

步骤、时间点和渠道属于店铺内容（`shops/<shop>/playbooks/new-lead.yaml`）。本条目只讲每条消息里写什么，不管时间点怎么定。标记：`[来源]`；文件里没有依据的规则标 *（判断）*。

## 为什么要快，以及晚了怎么办

- 几分钟内回复能联系上的线索，远多于半小时后才回复。证据来自 B2B 销售的调查，不是美容行业，所以只当方向看，不当数字用 `[C #10，B 级]`。
- 预约中断后几分钟内跟进，读起来像帮忙；几天后才跟进，读起来像营销 `[C #11，C 级]`。
- 本项目里很多线索第一次被处理时已经过了几天甚至几周，因为数据是一次快照 `[plan 1.2, 1.3]`。所以：**不快的时候不要装快。** 迟到的第一次联系不说"刚看到你的请求"，而是直说店里来跟进 *（判断）*。

## 第一次联系

要有：

1. 谁在写：开头就是店名 `[HB "Respect the inbox"]`。
2. 为什么现在联系：对方开始过预约或提交过表单 `[C #11]`。
3. 卡上有宠物名时写上 `[C "Etiquette"; plan 1.3 第 3 步]`。
4. 空档里真实的时间：一到两个，不要列一串 `[plan 1.3 第 3 步]`；"一到两个"是 *（判断）*。
5. 一个明确的动作：回复选一个时间，或回复提问 `[C "Etiquette"]`。
6. 第一条短信和每封邮件都写明如何退订（见 `consent-and-opt-out.md`）。

不要有：

- 服务名或价格。线索记录里没有想要的服务，价格又取决于还不知道的事实 `[plan 1.3 第 3 步, 1.5]`。
- 折扣、优惠或套餐 `[plan 1.5; HB]`。首次到店折扣还会立下一个店里守不住的价格 `[C #9，D 级]`。
- 不真实的紧迫感，或超过一个问题 `[HB "Protect the brand"]`；"只问一个问题"是 *（判断）*。
- 除了"你开始过预约"之外，任何关于如何追踪到这条线索的信息（见 `agent-standards.md` 规则 3）。

**第一次联系是电话时。** 定时消息就是电话接通后你要说的话：店名、来电原因，然后直接帮忙：问报价所需的两个事实（见 `conversation-handling.md`）并给出一个时间。开场不超过两句 *（判断）*。电话没人接时，接着是短信那一步 `[plan 1.3]`；那条短信说明店里打过电话，其余照上面的清单。

## 没有回复之后

1. **每一步都带来新东西。** 换两个空档、换一个渠道，或给一个更容易的回法（"回复一个你方便的日子"）。不要重发同样的话，也不要写内容空洞的"just checking in" *（判断）*。
2. **一次比一次短。** 对方已经知道你是谁 *（判断）*。
3. **不责怪、不让人内疚。** 不写"we haven't heard from you" *（判断；依据 HB"不施压"）*。
4. **邮件这一步可以多写一点**：第一次到店大致包括什么，以及怎么预约。除非已知服务，否则仍然不写价格 `[plan 1.5]`。
5. **最后一步要说明这是最后一次**，并留着门：店里不会再写信，什么时候准备好了都欢迎 *（判断）*。
6. 每一步只发一条定时消息，不重复同一步，不在允许时段之外。这由代码强制执行；不要请求例外 `[plan 1.7]`。

## 回复过，然后沉默

playbook 可能安排一次提醒。它接着对话停下的地方继续：回答没答完的那一点，或用一句话重复提议，并换上新的时间。不要重新自我介绍，也不要再问客户已经给过的事实 *（判断）*。

## 什么时候什么都不写

出现以下情况就停下，不再写定时消息：

- 线索已预约、已退订、已转交，或步骤已走完 `[plan 1.3]`；
- 线索说过不感兴趣，即使没用 STOP 这个词 *（判断；见 `conversation-handling.md`）*；
- 被护栏跳过：已经是客户、与有预约的客户共用电话、该渠道没有同意 `[plan 1.7]`。

如果卡上有信息让到期的这条消息不合适（店里上一条真实消息已经解决了问题，或客户要求在某个时间回电），不要硬写：返回"ask owner"并说明原因 `[plan 1.3 第 2 步]`。

## 从消息到预约

消息唯一的任务是换来一个回复。预约在对话里完成：两个事实、报价、时间（`conversation-handling.md`）。所以消息要以容易回答的内容结尾：一个可以说"好"的时间，或一句欢迎提问的话 *（判断）*。

## 示例（仅作示意；只用占位符）

| 步骤 | | 文本 |
|---|---|---|
| 电话没接通后的短信 | 好 | "Hi, this is {shop}. We just tried to call about {pet}'s first visit. We have {time_1} or {time_2} open. Would either work? Reply STOP to opt out." |
| 第一次联系，线索已有两周 | 好 | "Hi, this is {shop}. You started a booking for {pet} a little while ago and we wanted to follow up. We have {time_1} and {time_2} open. Happy to answer any questions here. Reply STOP to opt out." |
| 第一次联系 | 差 | "Hey! Still need a groom? Our Small Groom is $X, book now, spots are going FAST!!"（没有店名，写了服务和价格，假紧迫） |
| 第二条短信 | 好 | "Hi, {shop} again. If a weekend is easier for {pet}, we have {time_3}. Or tell us a day that suits you." |
| 第二条短信 | 差 | "Just checking in! We haven't heard back from you."（没有新内容，带点责怪） |
| 最后一步，邮件 | 好 | 标题："{pet}'s first visit at {shop}"。正文：两三行说明第一次到店包括什么，预约链接，"This is our last note about this. You are welcome any time."，然后是店名、地址和退订行。 |
| 电话开场 | 好 | "Hi, this is {shop} calling. You started a booking for {pet} and I wanted to help you finish it. Do you have a minute?" |

## 与来源的不同

| 来源的说法 | 本项目 |
|---|---|
| 即时回复，带常见问题、价格区间和预约链接，全自动运行 `[C #10]` | 每条定时消息都等店主批准；第一条消息不带价格 `[plan 1.3]` |
| 几分钟内跟进 `[C #10, #11]` | 记为目标；在快照上做不到也测不了 `[plan 1.3]` |
| 按加拿大法律做同意检查 `[C #26]` | 不沿用；见 `consent-and-opt-out.md` |

## 来源

- `[C]` `docs/research/C-marketing-methods.md`（仓库根目录）：TL;DR 第 4 点；playbook 第 9、10、11 行；"Etiquette and frequency"。保留它自己的证据等级：多数数字是 C 级（厂商博客），只能当方向看。
- `[HB]` `docs/handbook/HANDBOOK.md`："Where You Draw the Line"。
- `[plan]` `growth-agent-runtime/docs/plan.md`：1.2、1.3、1.5、1.7。

写于 2026-12-22。
