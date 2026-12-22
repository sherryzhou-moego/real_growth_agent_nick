# T3 交接：状态规则、标签的动作和规则、没有消息的 lead 的第一条消息（2026-12-22）

要改状态、投诉标记或标签规则让 agent 做什么、被扣下的回复、"Needs you" 里的"不要联系"确认、定时消息里的价格，或没有消息的 lead 的第一条消息（T3）时读这篇；开始做给 lead 排序的 T4 时也读。

依据 `docs/tag-change-plan.md` 的第 4 节（改动 B 的规则部分）、第 6 节（改动 E）、第 8 节（改动 G 的动作和规则）、第 10、11、12 节。改动 H（排序）属于 T4，没有做。

## 用户要做的事

1. 重启 `serve`（Ctrl+C，再运行 `.venv/bin/python -m runtime serve`）：这一块之前启动的服务跑的还是旧代码。`serve` 会先跑 `plan`，所以从这次启动起规则就作用在真实台账上。试运行的结果：没有等待中或已批准的草稿被撤回，2 个 lead 因"不要联系"标签未确认而被扣住。
2. 在页面 Dashboard 的 "Needs you" 里，对每条 "Asked not to contact" 点 "Confirm: do not contact" 或 "Not a stop request"。有 13 个真实 lead 带这个标签，其中还在跟进中的会出现在那里。
3. `.venv/bin/python -m runtime plan --dry-run` 会打印每条规则扣住多少 lead，以及没有消息记录的 lead 按情况的分布。`.venv/bin/python -m runtime tags` 会打印每条规则对应的 lead 数。
4. 读 `shops/liberty-dog-spa/playbooks/new-lead.md` 里的 "What the first message opens with" 一节：四种开场，都标着 DEFAULT。措辞在那里改。
5. 读本文末尾"按默认做的决定"，告诉我们哪些要改。

## 做了什么

| 部分 | 位置 | 说明 |
|---|---|---|
| lead 的处理信息 | `core/handling.py`（新）：`cares`、`care`、`model_lines`、`fits`、`price_lookup`、`timed_prices`、`first_message_case`、`first_message_lines`、`decide_stop`、`summary` | 从台账为每个 lead 读出一个字典：当前状态、投诉标记、各标签（名称、具体内容、动作、规则），以及由此得出的结果（`hand_off_tags`、`stop_pending`、`no_nudge`、`quote_price`、`prefer`） |
| 状态护栏 | `core/guardrails.py`：`hand_off_reason`、`hold_reason`、`status_blocks`、`check_reply`、`check_timed_quote`；`check_message(..., care, step_kind)` | 生气、有未结投诉或带 `hand_off` 标签：不发定时消息，不回复。不满：不催促、不回访，回复扣下。`no_nudge` 标签：不催促。`confirm_stop` 标签未确认：不发定时消息，回复扣下。护栏名 `status`；原因见 `REASON_LABELS` |
| 步骤类型 | `core/content.py`：`Step.kind`；`shops/liberty-dog-spa/playbooks/new-lead.yaml` | 每一步是 `first_contact`、`nudge` 或 `check_in`。文件里 2 步标为 `first_contact`，3 步标为 `nudge` |
| 计划 | `core/planner.py`：`evaluate`、`summarize`、`first_cases`、`run` | 每个 lead 都带着处理信息检查；没有到期步骤的 lead 也检查，所以规则开始生效时等待中的草稿会被撤回。`plan` 打印各原因扣住的 lead 数和没有消息的 lead 按情况的分布 |
| 批准 | `core/approval.py`：`price_blocks`、`apply` | 批准和编辑时再跑一遍规则和价格检查。编辑后只是价格检查不过的，拒绝保存，草稿保留 |
| 对话 | `core/conversation.py`：`care_of`、`status_hand_off`、`store`、`release_held`、`HeldRefused` | 每条回复都经过 `store`，它会再查一次规则：送达、扣下或结束。生气或投诉：用店铺固定的转交话术，不调用回复模型。即使打标签失败或没有标签表，投诉关键词扫描也会转交 |
| 被扣下的回复 | `core/ledger.py`：表 `held_replies`、`stop_reviews`，结构版本 10；方法 `held`、`hold_reply`、`decide_held`、`stop_reviews`、`add_stop_review` | 被扣下的回复保留 agent 原本要做的动作（比如预约），批准时执行。客户发来新消息时，更早的被扣回复会撤回。`reset_simulated` 会删掉这两张表里模拟和手打的行，绝不删用户对真实标签的回答 |
| "不要联系" | `core/handling.py`：`decide_stop`；`core/chat.py`：`stop`；`core/serve.py`：`POST /api/leads/<id>/confirm-stop`、`/not-a-stop` | 确认：写一行 `stop_reviews`，`Ledger.suppression()` 以来源 `confirmed` 计入；被扣回复撤回；进行中的对话以 `opted_out` 结束。不是停止请求：删掉这行标签 |
| 被扣回复的接口 | `core/chat.py`：`held`；`core/serve.py`：`/approve-reply`、`/edit-reply`、`/reject-reply` | 和所有写接口一样检查 host 和 origin。编辑和拒绝需要 `{text}`，最多 1,000 个字符 |
| 写消息 | `core/writer.py`：`user_text`、`validate`、`prepare`、`conversation_prices`；`core/tools.py`：`pick_slots(..., prefer)`、`days_since_recovery_text` | 请求里带上状态、每个标签的具体内容和动作、空闲时间（合适的排前面）、没有消息的 lead 属于哪种情况，以及规则允许时的目录价格。回答里出现的价格不是这个价格，`validate` 不通过 |
| 模拟器 | `core/simulator.py`：`_deliver`、`play` | 定时消息在记为已送达前再检查一次。被扣的回复由 `--auto-approve` 放行，否则该 lead 等待。被转交规则拦住的 lead 以 `needs_you` 结束 |
| 页面数据 | `core/state.py`：顶层 `needs_you`、`held_by_status`；每个 lead 的 `needs_you`、`has_pet` | 细节见 `web/live-agent-notes.md` |
| 页面 | `web/index.html`：`liveAskRow`、`liveNeeds`、`liveNeedsOpen`、`liveTagsHtml` | 搜索 `piece T3` |
| 店铺内容 | `shops/liberty-dog-spa/tags.yaml`（`asks_about_price` 加了 `rule: quote_price`；文件头注释）、`playbooks/new-lead.yaml`、`playbooks/new-lead.md`；`knowledge/new-lead-follow-up.md` | 四种开场都是 DEFAULT |
| 测试 | `tests/test_tag_rules.py`（新，47 个）；`tests/test_conversation.py` 和 `tests/test_tag_specifics.py` 各改了一处断言 | 354 个测试通过（之前 307 个）。每条规则都另测了替身模型给出相反答案的情况。测试里的名字和消息都是编的 |

## 每条规则在哪里执行

| 规则 | 排队时（`plan`） | 批准或编辑时 | 记为已送达时 | 回复 |
|---|---|---|---|---|
| 生气、未结投诉、`hand_off` 标签 | 拦住，等待中的草稿撤回 | 拒绝 | 撤回 | 不调用回复模型；用固定话术；对话以转交结束 |
| 不满 | 催促和回访被拦住 | 拒绝 | 撤回 | 扣下等用户批准 |
| `no_nudge` 标签 | 催促被拦住 | 拒绝 | 撤回 | 不受影响 |
| `confirm_stop` 标签未确认 | 每一步都拦住 | 拒绝 | 撤回 | 扣下，确认前不能放行 |
| 定时消息里的价格 | 在 `write` 时：`validate` | `price_blocks` | `price_blocks` | `check_quote`，和以前一样 |

## 跑了什么

- 测试：`.venv/bin/python -m unittest discover -s tests` → 354 个，OK。
- 真实台账只做试运行。`plan --dry-run`：任务里 45 个 lead；会排队 0 条；16 条等待中（2 条已批准，14 条草稿）；按状态扣住 2 个（都是未确认的停止标签）；等待中或已批准的草稿撤回 0 条；没有消息的在跟进 lead 16 个（3 个停在选时间，5 个更早就离开，1 个填了带宠物的表单，7 个只有来源）。`write --dry-run`：要写 0 条。`tags`：真实标签上每条规则的 lead 数：`confirm_stop` 13、`no_nudge` 6、`prefer_slots` 4、`quote_price` 3、`hand_off` 0。真实的 `state.sqlite` 被打开时升到了结构版本 10（加了两张空表），其他没有变。
- 真实调用在店铺的临时副本上做（按 7a 交接的方法：快照和密钥用链接而不是复制；用完已删除）。`write`：写了 5 条草稿，0 条无效；2 条给没有消息的 lead，1 条带时间偏好（合适的时间排在最前），1 条带价格（对应体型的目录"起"价）。`simulate --auto-approve`：20 个 lead：预约 6、转交 6、谢绝 2、退订 2、发了链接 1、无回复 1、needs you 1、等用户 1。
- 副本上的特殊路径：设为生气的 lead 以 `needs_you` 结束，agent 一条消息都没发。设为不满的 lead 没有收到催促，以 `no_reply` 结束。带未确认停止标签的 lead 什么都没收到，保持等待。两个会投诉的客户里，一个被标了未结投诉（不调用回复模型，用固定话术，转交），另一个被读成不满但没有投诉标记（模型自己选了转交，用了固定话术）。有一条给不满客户的回复被扣下，里面带一个预约；自动批准放行后预约完成。
- 副本上所有运行的模型调用：回复 31 次、模拟器 27 次、写消息 9 次（Opus），打标签 25 次（Haiku）；外发检查拒绝 0 个请求。总共约 0.62 美元。
- 浏览器，副本，端口 8779："Needs you" 列出 3 条停止项和 2 条状态项；"Confirm: do not contact" 和 "Not a stop request" 各让自己那一项消失并写入了记录。当时没有被扣下的回复在等，所以 Approve、Edit、Reject 按钮没有在浏览器里点；它们的接口由测试覆盖。

## 按默认做的决定

1. 第五条规则 `quote_price`，加在 "Asks about price" 上：有它定时消息才可以写价格。服务只从对话里得知；体重先看对话，没有的话，当 lead 只有一只有体重记录的宠物时用宠物记录。
2. playbook 后面三步都是 `nudge`。所以 "Not booking now" 也会拦住第 30 天的邮件，虽然它的动作句子写的是"第 30 天的邮件照发"。想放行就在 `new-lead.yaml` 里把那一步标成 `check_in`；不满的 lead 仍然收不到。
3. 对话里（模拟或手打）读出的状态，在这个对话里优先于真实状态，和 T2 一样。
4. 回复被扣下期间，模型自己选的转交不扣：lead 交给用户，用店铺固定话术。
5. 拒绝一条被扣的回复，会把 lead 交给用户，不给客户发任何东西。
6. 确认的停止是一行 `stop_reviews`，不是 lead 事件：`plan` 里这个 lead 被 `opt_out` 拦住，但它在漏斗里的状态不会变成"已退订"。
7. "Not a stop request" 会删掉这行标签。之后的消息如果又被打上同样的标签，这一项会再出现。
8. 标签规则不管标签表有没有批准都生效，也不看标签的置信度。
9. 编辑和拒绝被扣的回复，用的是浏览器自带的输入框。
10. 被扣的回复不往反馈文件里写任何东西。

## 已知限制，以及给 T4

- 打标签模型不一定会给投诉打上投诉标记（这次 2 个里 1 个）；关键词扫描也没抓到。这样的客户按不满处理：回复扣下，代码不会转交。
- 模拟运行里，被转交规则拦住的 lead 的等待草稿要到下一次 `plan` 才撤回；这期间它不能被批准或送达。
- 有一条写出的草稿把标签的备注放进了引号。知识条目说不要把备注原样引回去；没有代码检查这一点。
- 有两次写消息调用回的是给店主的问题而不是草稿（给从没回复过的 lead 写催促）。这个行为早于这一块。
- T4 给 lead 排序：`handling.cares` 已经给出每个 lead 的状态和标签；`planner.first_cases` 给出没有消息的 lead。
