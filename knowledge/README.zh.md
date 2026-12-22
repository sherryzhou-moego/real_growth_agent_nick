# knowledge/：agent 知道的、不属于某一家店的知识

英文主文件：`README.md`（AI 只读英文版）。本文件是给用户看的中文对照。2026-12-22 建立。五个条目，写于 2026-12-22。

## 什么放哪里

| 文件夹 | 放什么 | 例子 |
|---|---|---|
| `knowledge/` | 对任何店都成立的知识 | 新线索跟进该怎么写、标签绝不能说什么、按品种的美容常识 |
| `shops/<shop>/` | 只对一家店成立的内容 | 它的 id、营业时间、规则、playbook、服务和价格、记忆 |
| `docs/` | 关于本项目的文档，给人和构建会话看 | 计划、数据清单、交接说明 |

如果换一家店这个事实就会变，它就属于 `shops/<shop>/`。

## 条目的规则

1. **每个条目服务于 agent 要做的一个决策。** 条目以一张表开头："谁读"列出读它的模型调用（计划第 2 节：写定时消息、对话中回复、客户模拟器、打标签、标签清单、复盘小结、Ask 面板），"服务的决策"列出决策。没有任何调用会读的知识不属于这里。
2. **每条规则都标明出处。** 用 `[plan 1.7]`、`[HB]` 这类来源标签；文件里没有依据的，标 *（判断）*。条目以"来源"（文件和章节）和日期结尾。不编造数字。
3. **重写的条目要说明改了什么。** "与来源的不同"一节列出条目在哪里偏离了来源以及原因。照抄的条目则以 `Source: docs/knowledge/<path>` 和 `Copied: <date>` 两行开头。无论哪种，这里的版本就是本项目使用的版本；不会自动与来源同步。
4. **示例仅作示意。** 为条目而写，并如此标注，只用占位符（`{shop}`、`{pet}`、`{time_1}`、`$X`）。
5. **英文和中文。** `<name>.md` 是 AI 读写的主文件；`<name>.zh.md` 是只给用户看的对照。两个一起改。
6. **没有客户数据，也没有店铺事实。** 不含 `data/` 里的姓名、电话、邮箱或消息原文。不含某一家店的价格、营业时间或规则。
7. 不收 `docs/knowledge/business/` 的任何内容（用户于 2026-12-14 暂停）。

## 条目

| 条目 | 服务的决策 | 主要来源 |
|---|---|---|
| `agent-standards.md` | 这条消息店家是否乐意发出去；店主改稿、留言或拒绝后怎么办；什么可以算作成果 | 手册（重写）、计划 |
| `new-lead-follow-up.md` | 第一次联系说什么、不说什么；后面每一步有什么不同；什么时候什么都不写并停下；消息怎样换来回复 | 营销方法调研（快速响应、预约中断、礼仪）、计划 |
| `conversation-handling.md` | 对话里下一句说什么；什么时候问、报价、给时间或预约；八种客户态度各自怎么处理；什么时候转交 | 计划（1.5、1.7、1.8）、服务调研 |
| `consent-and-opt-out.md` | 这条线索、这个渠道能不能写消息；每条短信和邮件要带什么；客户要求停止时怎么办。不是法律意见 | 计划（1.7）、去掉加拿大法律引用后的手册 |
| `grooming-basics.md` | 客户在剪毛和洗澡之间拿不定时建议什么；怎么谈打结；哪些问题不该由 agent 回答 | 品种参考表、服务调研 |

## 条目怎样到达模型

计划第 2 节里的每个模型调用应该加载哪些条目。条目整篇放进系统提示，排在店铺内容之前；两者不一致时以店铺内容为准，计划 1.7 的护栏又高于两者。

| 模型调用 | 加载 | 原因 |
|---|---|---|
| 写定时消息 | `agent-standards.md`、`new-lead-follow-up.md`、`consent-and-opt-out.md` | 行为准则、消息写什么、必须带什么 |
| 对话中回复 | `agent-standards.md`、`conversation-handling.md`、`consent-and-opt-out.md`、`grooming-basics.md` | 行为准则、通往预约的路径、退订请求、毛型提示 |
| 客户模拟器 | 不加载 | 它不能看到 agent 的规则（计划 1.8）。它的态度清单是店铺内容文件 |
| 打标签 | 不加载 | 什么是标签、什么绝不是标签写在计划 1.9；目前没有对应条目 |
| 从 200 段对话生成标签清单 | 不加载 | 同上 |
| 复盘小结 | `agent-standards.md` | "如实计数" |
| Ask 面板 | `agent-standards.md`、`new-lead-follow-up.md`、`conversation-handling.md`、`consent-and-opt-out.md` | 解释某条线索为什么收到消息、被跳过或被转交 |

五个条目合计约 6,100 个英文单词。如果某个调用的提示必须更短，给模型时去掉"示例"、"与来源的不同"和"来源"三节，保留规则。

## 撰写时发现的店铺缺口

条目把这些留给 `shops/liberty-dog-spa/`；那里目前都还没有答案。没有用猜测去填。

| 缺口 | 谁需要 | 该放哪里 |
|---|---|---|
| 店铺的语气：正式还是随意、用不用 emoji、怎么打招呼、消息一般多长 | 每条消息和回复 | `playbooks/new-lead.md` |
| 消息怎么署名：只写店名、写某个人名，还是"店里的助手" | 每条消息；回答"我是在跟真人说话吗" | `playbooks/new-lead.md` |
| 定时消息的允许时段 | `consent-and-opt-out.md`；护栏 | `rules.yaml` |
| playbook 本身（步骤、时间点、渠道） | `new-lead-follow-up.md` | `playbooks/new-lead.yaml` |
| 转交时对客户说什么：谁跟进、多快、可以打哪个电话 | `conversation-handling.md` | `rules.yaml` |
| 邮件用的店铺邮寄地址和退订行；预约链接 | 邮件那一步；只修指甲的线索 | `shop.yaml` |
| agent 能不能向客户提美容师的名字、接受指定美容师的要求 | "要指定某位美容师" | `rules.yaml` |
| 目录里没有的政策答案：疫苗、幼犬和焦虑的狗、打结费用、订金和取消、接狗时间、付款（计划待定问题 2） | 目前全部是转交 | `rules.yaml` 或一份店铺 FAQ 文件 |
| 第一次对话里的附加项；只修指甲的线索；两只或更多的狗（计划待定问题 1、3、4） | `conversation-handling.md` 听从店铺规则 | `rules.yaml` |

## 仓库根目录里的候选来源

2026-12-22 对照计划第 2 节的七个模型调用检查。

### 已为本项目重写

| 根目录文档 | 做了什么 |
|---|---|
| `docs/knowledge/product/feature-growth-agent-handbook.md` 及全文 `docs/handbook/HANDBOOK.md` | 重写为 `agent-standards.md`；其中"Respect the inbox"一条也用于 `consent-and-opt-out.md`。改动：agent 自己写消息和对话，没有 Receptionist 和 Assistant manager，只有一个 workflow，不含加拿大法律 |
| `docs/research/C-marketing-methods.md` | 部分使用：快速响应、预约中断、首次到店优惠、接待信息收集、礼仪。用于 `new-lead-follow-up.md` 和 `grooming-basics.md`。未用：留存、召回、评价、会员、加拿大法律一节 |
| `docs/data/BREEDS.md` | 部分使用：毛型分组、哪些毛型要剪毛、打结和双层毛的说明。用于 `grooming-basics.md`。未用：美容间隔、分钟数、逐品种的表格 |

### 未复制（由用户决定）

| 根目录条目 | 能服务于 | 为什么没复制 |
|---|---|---|
| `docs/knowledge/product/data-growth-agent-foundation.md`（虚构的多伦多店铺及其模拟数据） | 没有调用 | 本项目用的是真实店铺的快照 |
| `docs/knowledge/methods/workflow-ai-sessions.md`（会话如何规划和下达任务） | 没有调用 | 它是构建方法，不是 agent 做决策用的 |
