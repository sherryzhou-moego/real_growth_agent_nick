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

## 现在有什么（方案中的第 1、2a、2b、3a、3b、4 块）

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
| 记忆（3b） | `shops/liberty-dog-spa/memory/feedback.jsonl`：用户的编辑、拒绝原因和评论，一行一条，名字换成占位符，不含电话和邮箱。模型从第 5 块开始读它；Memory 页显示它 |
| `slots`（4） | 从快照算出未来 14 天可预约的首次到店时间：员工在店铺营业时间内的可用时间，减去没有取消的已订服务和日历 block，再减去本地预约。按天和员工列出，然后打印回测：有多少真实的已订服务，开始时间落在算出来的可用时间内（及格线 95%；当前快照是 96.9%，所以空档标为 "verified"）。它什么都不写 |
| 预约（4） | 一条预约是账本里的一行，标 `simulated` 或 `typed`，永远不是 `real`，也不往 MoeGo 写任何东西。**同一个时段不能订两次**：护栏拿每条预约去对算出来的空档，账本也拒绝时间重叠。现在的预约都是手动做的测试（Schedule 页，或 `slots --book`）；后面的块里 agent 会在对话中预约 |
| `serve` | 页面的本地服务器，只在 127.0.0.1 上。它重建 `leads.json`，跑一次 `plan`，写出 `data/liberty-dog-spa/state.json`，然后提供 `web/` 和页面数据。它接受的写入请求只有四个审批操作和两个预约操作（订一个测试、取消），而且只接受它自己的页面发来的。不发送任何东西 |
| 页面 | `web/index.html`：本地页面，复制自 Nick 的 demo `01-main`。只在本地，永不发布。它显示 agent 跟进的真实线索、它们的状态和数量，以及数据的日期。改了什么见 `web/live-agent-notes.md` |
| 测试 | 150 个测试：只允许 SELECT、公司范围、线索定义、页面数据（`state.json`）、本地服务器、每一条护栏（放行和拦截两个方向）、账本、plan、每个审批操作和接口连同它们的拒绝情况，以及空档、回测、预约和"不能重复预约"护栏 |

这几块都不调用任何模型。没有任何东西会自动从 Redshift 拉数据：想看更新的数据，就再手动运行一次 `snapshot`。

## 怎么运行

在本文件夹下：

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # 只需第一次
.venv/bin/python -m runtime snapshot
.venv/bin/python -m runtime check
.venv/bin/python -m runtime leads --monitor
.venv/bin/python -m runtime plan
.venv/bin/python -m runtime slots --days 14
.venv/bin/python -m runtime serve
.venv/bin/python -m unittest discover -s tests
```

- `snapshot` 大约要 25 分钟。它先生成一个新文件，所有表都成功后才替换旧文件，所以中途失败不会破坏上一次的快照。失败后用 `snapshot --resume` 只拉还缺的表。
- `snapshot --only customers,pets` 只刷新指定的表。`snapshot --list` 列出表名。
- 如果报 SSO 或 token 错误，先运行 `aws sso login --profile moego` 再重试。
- `leads --monitor --all` 列出所有未预约的线索，而不只是 agent 会跟进的那些。线索只显示 id。
- `plan --dry-run` 显示 `plan` 会排什么，但什么都不写。`plan` 跑两次不会多排。草稿的文案目前是固定的占位文字（`shops/liberty-dog-spa/playbooks/new-lead-templates.yaml`）；真正的文案在后面的块里由模型写。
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
| Schedule：这次测试里做的预约（日期、时间、美容师、宠物、线索、服务、来源、origin），下面是按天和美容师列出的首次到店空档，以及回测结果 | 账本和快照 |

在 Schedule 页做一个测试预约：点一个空档，选一条线索或 "no lead"，再点 "Book as a test"。预约出现在表里，标 "typed"，那个时间不再提供。点 "Cancel" 就把它放出来。给某条线索订测试预约后，这条线索显示为已预约（typed），跟进结束，所以它等待中的草稿会被撤回；真实数字不变。店铺的真实预约从不列出，只按天计数。

批准草稿：

| 按钮 | 会发生什么 |
|---|---|
| Approve | 草稿变成 "Approved · not delivered"。不发送任何东西 |
| Edit | 改文字，然后点 "Save and approve"。原来的文字会保留，并显示为 "Before your edit" |
| Ask for a rewrite | 写下要改什么。这条草稿随后等待重写，重写要用模型（第 5 块）；在那之前不能对它做别的操作 |
| Reject | 写明原因。这条线索的这一步被放弃，`plan` 不会再把它排进队列 |

每条草稿只能操作一次：第二次会被拒绝。如果你批准时护栏已经拦住这条线索（比如它退订了），批准会被拒绝，草稿被撤回，页面会说明原因。

- 页面显示主人的名字（不含姓）、宠物的名字和品种，以及消息正文。它从不显示姓、电话或邮箱；消息里的电话号码和邮箱地址会被替换成 `[phone]` 和 `[email]`。
- 页面每 3 秒向服务器问一次有没有变化，所以新的 `state.json` 不用刷新就会出现。想看到更新的店铺数据，要先手动再跑一次 `snapshot`，再重启 `serve`。
- 线索、他们的消息和所有数量都标着 `real`。agent 的草稿标着 `simulated`，不计入真实数量。没有发送过任何东西，批准过的草稿也一样。
- 仍是 demo 自己的内容：Ask 聊天、任务的步骤和 Settings，以及 Dashboard 上的 “Passed on to you”。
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
| 会跟进 | 未预约，来自在线预约或登记表，最近 30 天内创建，仍是线索记录，并且没有别的同手机号记录已有预约 |
| 同意情况 | “explicit”（允许营销短信且有同意记录）、“flag only”（允许，但没有同意记录）、“none”（不能发短信）。没有许可就不起草电话、短信或邮件 |

## 怎么看 `check` 的输出

| 结论 | 含义 |
|---|---|
| MATCH | 和清单里的数字一致 |
| DRIFT | 相差在 1% 以内（至少 3 行）：正常的每日变动 |
| EXPLAINED | 超出这个范围，但有已知原因，原因打印在表格下方 |
| DIFFERENT | 超出这个范围且没有已知原因：需要查一下 |
