# 重置按钮交接（2026-12-22）

要改页面上怎么重置模拟时读：“Reset the simulation”按钮、它的接口 `POST /api/simulation/reset`，或重置后报告的数量。

**这一块不调用任何模型。** 不联系任何人；只改本地的行。

## 用户怎么用

1. 重启 `serve`（Ctrl+C，然后 `.venv/bin/python -m runtime serve`）：这一块之前启动的服务没有这个接口，按钮会显示“The server did not answer”。
2. 打开 Memory。API key 卡片下面是“Settings · Simulation”卡片，里面有“Reset the simulation”按钮。
3. 点它。卡片先问一句，说明清掉什么（模拟的和你手打的对话、测试预约，以及由它们产生的标签、状态和事件）、保留什么（你对草稿的批准、修改、拒绝和评论、来自真实历史的标签、标签清单、你的反馈、模型日志）。点“Yes, reset”执行；点“Cancel”什么都不做。
4. 卡片随后显示数量：清掉的对话、消息、预约和标签，以及保留了多少条你自己对草稿的操作。页面会重新读取数据。

## 做了什么

| 位置 | 内容 |
|---|---|
| `core/simulator.py` | `reset_counts(shop)`：打开 `ledger.session(shop)`，数 `RESET_TABLES` 各表的行数，调用 `Ledger.reset_simulated`，再数一次。返回 `before`、`after`、`removed`、`kept_user_actions`、`statuses`。`reset(shop)`（命令 `simulate --reset`）现在调用它再打印。命令的输出多了一行 `lead_tags` |
| `core/serve.py` | `POST /api/simulation/reset`，请求体 `{}`。和每个写接口一样先过 `_write_ok`（host、origin、JSON），然后调用 `simulator.reset_counts`，返回 `{"ok", "removed", "kept_user_actions"}`：只有数量 |
| `web/index.html` | `LIVE_RESET`、`liveResetCard()`、`liveReset(what)`，一行点击处理（`data-lrdo`）。标记为 `reset button` |
| `tests/test_reset.py` | 5 个测试，用临时文件夹里的虚构店铺 |

重置只有一套。`Ledger.reset_simulated` 没有改，仍由它决定清什么、留什么；接口里没有自己的删除语句（有一个测试读服务端源码来检查这一点）。

## 测试

423 个测试通过（之前 418 个）。新增的 5 个：接口清掉一段手打的对话和一个模拟标签，保留用户的修改及其文字、来自真实历史的标签、计划好的草稿和模型日志，并且不调用模型；返回里只有整数；第二次重置什么都不清；错误的 host、别的 origin、跨站请求、非 JSON 请求体、带字段的请求体和更长的路径都被拒绝，且什么都没重置；接口和命令走同一个函数。

## 手动检查过的

在另一个端口上启动的服务，用测试里的虚构店铺、放在临时文件夹：按钮、确认、“Yes, reset”、数量那一行，以及重置后 Memory 页面上仍列着用户的修改。真实账本没有动。

## 没有验证的

- 对 `data/` 里的真实账本点这个按钮（故意不做）。
- 另一个标签页或 `simulate` 里的对话请求还在跑的时候点重置。
- “Cancel”没有手动点过；它只是在页面里关掉那句提问。
