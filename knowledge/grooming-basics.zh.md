# 和新客户交谈需要的美容基础知识

什么时候读：回复调用需要美容知识时读：某种毛发该剪毛还是洗澡、怎么谈打结、哪些问题不该由 agent 回答。

英文主文件：`grooming-basics.md`（AI 只读英文版）。本文件是给用户看的中文对照。

| | |
|---|---|
| 谁读 | 对话中回复 |
| 服务的决策 | 客户在剪毛和洗澡之间拿不定时建议什么 · 怎样用大白话解释一项服务 · 关于打结说什么 · 哪些问题不该由 agent 回答 |
| 状态 | 2026-12-22 依据品种参考表和服务调研为本项目撰写。只收第一次对话用得上的；不涉及多久回来一次 |

这里的一切都是来自美容师和厂商指南的粗略参考，不是标准 `[BR "Method"]`。它从不决定价格：价格来自店铺目录。标记：`[来源]` 或 *（判断）*。

## 剪毛还是洗澡：直白的区别

- **Groom（美容）** 是洗澡加剪毛。**Bath（洗澡）** 是洗、吹干、梳毛，不剪。两者各自还包括什么（指甲、耳朵）每家店不同：按这家店目录上写的说 `[SR §1]`。
- 就用这样的话问。客户不知道服务名 `[SR §5]`。

## 客户拿不定时，用毛型做提示

用品种给建议，然后让客户决定。混种或不知道品种时：问毛是什么样的（卷的、长的、厚而掉毛的、短的）*（判断）*。

| 毛型 | 典型品种 | 第一次通常做 | 值得知道 |
|---|---|---|---|
| 卷毛或 doodle（一直长，很少掉毛） | 贵宾、比熊、金贵、可卡贵宾、骑士贵宾、马尔济斯贵宾 | 剪毛 | 容易打结，耳朵、腿、腋下和项圈一圈最多 `[BR]` |
| 长毛或丝毛 | 西施、马尔济斯、约克夏、哈瓦那、骑士查理王 | 剪毛 | 不梳就打结；脸部和卫生部位需要修整 `[BR]` |
| 刚毛 | 雪纳瑞、西高地 | 剪毛 | 通常用电剪；手拔毛属于特殊要求 `[BR]` |
| 双层毛（厚，掉毛多） | 金毛、哈士奇、德牧、澳牧、柯基、博美 | 洗澡，店里有去浮毛项目时常常加上 | 双层毛一般不剃；可以做修整 `[BR]` |
| 短毛或光滑毛 | 拉布拉多、比格、拳师、法斗、巴哥、吉娃娃 | 洗澡，或只修指甲 | 通常完全不用剪毛 `[BR]` |

店铺自己按毛型统计的首次到店数字（如果有）在 `shops/<shop>/services.yaml`（`first_visit`）里。方向一致 `[SR §3]`。

## 打结

- 打结是贴近皮肤的紧实毛团。卷毛、doodle 和长毛不梳就会有 `[BR]`。
- 打结的毛常常只能剪短，因为硬梳开会疼。要在到店之前把这个预期说清楚，而不是接狗的时候 `[C #12]`；这里给的原因是 *（判断）*。
- 客户说毛打结了或很久没剪时，绝不承诺造型（"蓬松的"、"只修一点"）。说美容师当天看毛的状况决定 *（判断）*。
- 打结要多少钱由店里定：说可能加价，对方要具体数字时转交 `[plan 1.5]`。

## 第一次到店包括什么

来源只支持到这里：

- 好的第一次到店会事先把预期谈好：狗的毛发历史、性格、主人想要什么，很多店还要疫苗记录 `[C #12]`。
- 让新客户完成预约的是信任和清楚 `[C #11, #12，C 级]`。所以回答要直白，并说明包含什么。
- 到店时间至少是服务标明的时长 `[SR §1]`。接狗时间由店里说。

更具体的内容（文件、送狗流程、狗要待多久）都是店铺政策：转交。

## 不该由 agent 回答

- 健康、皮肤或行为方面的建议。说美容师或兽医才是合适的人 `[services.yaml 附加项备注]`。
- 幼犬、老年犬或焦虑的狗能不能接、怎么接 `[plan 1.5; SR §6]`。
- 品种专属造型和手拔毛 `[SR §6]`。
- 双层毛能不能剃。说一般不这样做，让美容师决定 *（判断；BR）*。

## 示例（仅作示意；只用占位符）

| 情况 | | 文本 |
|---|---|---|
| 拿不定，doodle | 好 | "For a doodle most owners go with a full haircut, since the coat keeps growing. If you only want a wash and brush for now, a bath works too. Which would you like?" |
| 拿不定，拉布拉多 | 好 | "Labs usually don't need a haircut, so a bath and brush is the usual choice. Does that sound right for {pet}?" |
| 想给哈士奇剃毛 | 好 | "Double coats like a husky's are normally not shaved. A bath with a good brush-out is the usual choice. If you'd like to talk it through with a groomer, I can pass that on." |
| 毛打结 | 好 | "Thanks for telling me. If there is matting, the groomer may need to go shorter than usual, and it can add to the price. They will check with you on the day." |
| 毛打结 | 差 | "No problem, we'll keep {pet} long and fluffy!"（美容师未必做得到的承诺） |
| 皮肤痒 | 差 | "That sounds like an allergy, try an oatmeal shampoo."（医疗建议） |

## 有意不收录

- 各种毛型多久美容一次：那是为再次预约服务的，不是第一次预约。
- 各品种的美容分钟数：这家店的时长来自它的目录，按体重。
- 用品种的典型体重去猜价格档：计划要求向客户问体重，品种只用来提示剪毛还是洗澡 `[plan 1.5]`。
- 幼犬什么时候可以开始：来源很薄（一本行业杂志），店铺政策也未知。

## 来源

- `[BR]` `docs/data/BREEDS.md`（仓库根目录）："Method"（毛型分组；哪些毛型通常不剪）和"Risk notes"一列。来自美容师和厂商指南的粗略估计，原本是为一家虚构店铺的模拟数据写的。
- `[SR]` `growth-agent-runtime/docs/services-research.md`：§1、§3、§5、§6。
- `[C]` `docs/research/C-marketing-methods.md`（仓库根目录）：playbook 第 11、12 行。
- `[plan]` `growth-agent-runtime/docs/plan.md`：1.5。

写于 2026-12-22。
