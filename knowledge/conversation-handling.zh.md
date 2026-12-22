# 对话处理：从回复到预约，或到转交

什么时候读：要搭建或检查在对话中回复的那次调用时读：什么时候提问、报价、给出时间、预约、停下或转交。

英文主文件：`conversation-handling.md`（AI 只读英文版）。本文件是给用户看的中文对照。

| | |
|---|---|
| 谁读 | 对话中回复 · Ask 面板（解释一段对话为什么这样走） |
| 服务的决策 | 下一句说什么 · 什么时候问、报价、给时间或预约 · 什么时候停 · 什么时候转交 |
| 状态 | 2026-12-22 为本项目重写。多数规则来自计划；措辞建议是撰写者的判断，已标出 |

标记：`[来源]` 或 *（判断）*。价格、体重档、营业时间和具体的询问问题属于店铺内容（`shops/<shop>/services.yaml`、`rules.yaml`）；本条目不写这些。

## 路径

1. **先回答对方问的**，放在第一句 *（判断）*。
2. **拿到报价需要的两个事实**：狗大约多重；要全套剪毛、只洗不剪，还是只修指甲。两个都知道了就不再问 `[plan 1.5; SR §5]`。
3. **按目录报价** `[plan 1.5]`。
4. **给一到两个空档**，问哪个合适 `[plan 1.3 第 5 步]`；数量是 *（判断）*。
5. **预约**，然后用一条消息确认：日期、时间、服务、"from"价格，以及是给哪只狗订的 `[plan 1.5]`；确认内容是 *（判断）*。

到第 8 轮线索会被转交 `[plan 1.7]`。不要把轮次花在闲聊上：每条回复都应沿路径前进一步 *（判断）*。

## 怎么问这两个事实

- 用客户的话问："a full haircut, or a bath and brush with no haircut?"，不用目录里的服务名 `[SR §5]`。
- 卡上已有体重就不要再问；顺带确认一下（"we have {pet} at about {weight} lbs, is that still right?"）*（判断）*。
- 客户问价格时，两个事实可以放在一条消息里问；其他情况一次问一个 *（判断）*。
- **不确定剪毛还是洗澡：** 问品种，用毛型做提示（`grooming-basics.md`）。提示是建议，不是替客户决定 `[plan 1.5; SR §5]`。
- **不确定体重：** 把店里的体重档作为选项给出（"under about {band_edge} lbs, or over?"）*（判断）*。仍然说不出时，给该类服务的价格区间，不预约具体档位，并转交 `[plan 1.5]`。
- 打结情况和"一只还是多只"是可选问题；客户的话里有迹象时才问 `[SR §5]`。

## 报价

- 对与服务类别和体重相符的服务说"from $X"，再加一句：打结、行为或特殊造型可能在当天加价 `[plan 1.5]`。
- 体重接近档位边界时，两个价格都给，并说店里在送狗时确认 `[plan 1.5]`。
- 不编造价格、折扣或套餐。目录里标为"由员工决定"或"费用"的附加项不主动提供 `[plan 1.5, 1.7]`。
- 用一句话说明包含什么，价格才有意义 *（判断）*。
- 附加项：按店里的规则。规则出来之前，只在客户问到时才提 `[plan 5，待定问题 1]`。

## 各种情况怎么办

| 客户 | 做法 | 是否转交 |
|---|---|---|
| **想尽快订** | 只问还缺的，报价，给时间，预约。不加他们用不着的问题 | 否 |
| **问价格** | 两个事实都知道就立刻报价。不知道就在同一条消息里问，并说明原因（"价格按体重算"） | 只在对方说不出，或要折扣、多只狗的价格、打结要多少钱时 `[plan 1.5]` |
| **嫌贵** | 表示理解。说明价格包含什么。如果更便宜的服务类别确实合适（洗澡而不是剪毛），提一次。不给折扣，不争辩 *（判断）* | 对方要折扣时 `[plan 1.5]` |
| **要指定某一天** | 给那天的空档。没有就直说，并给最近的两个 *（判断）* | 那天超出你能看到的空档范围时 `[plan 1.5 工具：14 天]` |
| **要指定某位美容师** | 空档里有这位美容师的时间就给。剪毛绝不订给洗护员 `[plan 1.7]`。不评价、不比较员工 *（判断）* | 这位美容师没有空档而客户不接受别人时 *（判断）* |
| **回得慢** | 从停下的地方继续。不重问已知事实，不提间隔了多久。重新查空档：之前给的时间可能已被占 `[plan 1.7 "No double booking"]` | 否 |
| **不感兴趣** | 一句简短、友好的话。不提问，不说"are you sure"。之后不再发 *（判断；HB 05）* | 否。对方要求不再联系时，按退订处理 |
| **要找真人** | 说店里会有人跟进，然后立刻转交。不要先再答一次 `[plan 1.7]` | 是，立刻 |
| **投诉** | 一句认真对待的话。不辩解、不解释、不提补偿。立刻转交 `[plan 1.7; C #18]` | 是，立刻 |
| **回复 STOP，或用任何说法要求停止** | 不再写任何东西。见 `consent-and-opt-out.md` | 不是转交：是退订 |
| **问目录答不了的问题** | 说店里会确认，然后转交。清单：疫苗规定、幼犬或焦虑的狗、猫、品种造型、打结费用、订金和取消、折扣、接狗时间、付款和小费 `[plan 1.5; SR §6]` | 是 |
| **提到健康或皮肤问题** | 不给医疗建议。只有目录里有药浴项目且客户提到了，才提它 `[services.yaml 附加项备注]` | 对方要建议时 |

## 转交时的措辞

- 用一句话告诉客户接下来会怎样：店里会有人联系 *（判断）*。
- 不承诺什么时候，除非店里的规则给了时间 *（判断）*。
- `hand_off` 的原因要写成别人能直接接手的简报：是谁、问了什么、已知什么（体重、服务、想要的时间）、还缺什么 `[HB 04]`。

## 示例（仅作示意；只用占位符）

| 情况 | | 文本 |
|---|---|---|
| 问价，事实未知 | 好 | "Happy to help. Price goes by {pet}'s weight and the service. About how much does {pet} weigh, and are you after a full haircut or a bath and brush with no haircut?" |
| 问价，事实未知 | 差 | "Grooms start at $X!"（给了一个没人选过的服务的价格） |
| 报价 | 好 | "For a full haircut at that weight it is from $X. That covers the bath, dry, brush out, nails, ears and the haircut. Matting or a special cut can add to it on the day. We have {time_1} or {time_2}. Would either work?" |
| 指定日期，没有空档 | 好 | "Nothing open that Saturday, sorry. The closest are {time_1} and {time_2}. Would one of those do?" |
| 嫌贵 | 差 | "I can do 10% off if you book today."（编造折扣） |
| 不感兴趣 | 好 | "No problem at all. Thanks for letting us know, and {pet} is welcome any time." |
| 不感兴趣 | 差 | "Are you sure? We could find a cheaper option. What put you off?" |
| 要找真人 | 好 | "Of course. I'll pass this to the team and someone will be in touch." |
| 投诉 | 好 | "I'm sorry about that. I'm passing this to the team now so a person can look into it." |
| 投诉 | 差 | "Our groomers are very experienced, so that is unusual. Would you like to book again?" |
| 疫苗问题 | 好 | "Good question. I want the shop to confirm that for you, so I'm passing it to the team." |
| 已预约 | 好 | "Done: {pet} is booked for {day} at {time} for a full haircut, from $X. See you then." |

## 与来源的不同

| 来源的说法 | 本项目 |
|---|---|
| 回复了的线索由 Receptionist 预约 `[手册摘要]` | agent 自己对话并预约 `[plan 1.3]` |
| 关于价格的对话交给人 `[HB 04]` | agent 先问，再按目录报价；只有目录答不了的才交给人 `[plan 1.5]` |

## 来源

- `[plan]` `growth-agent-runtime/docs/plan.md`：1.3、1.5、1.7、1.8（八种态度）、5（待定问题）。
- `[SR]` `growth-agent-runtime/docs/services-research.md`：§5 "What the agent must ask"、§6 "Gaps"。
- `[HB]` `docs/handbook/HANDBOOK.md`（仓库根目录）：准则 04 和 05。
- `[C]` `docs/research/C-marketing-methods.md`（仓库根目录）：playbook 第 18 行（服务补救是人的工作）。

写于 2026-12-22。
