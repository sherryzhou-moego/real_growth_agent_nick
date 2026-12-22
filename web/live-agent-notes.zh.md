# web/：本地页面，以及和 01-main 的差别

英文原文：`live-agent-notes.md`（AI 只读写英文版）。方案：`../docs/plan.md`。

这个页面在 2026 年 12 月 22 日从 Nick 的 demo `../../demos/nick/versions/01-main/index.html` 复制而来，先放在 `demos/nick/versions/03-live-agent/`，当天移到这里。代码里的改动仍标着 `03-live-agent`。

只在本地。这个文件夹永不发布：之后会放真实线索数据。`01-main` 是线上页面，不能改。复制来的 `data-map.md` 和 `page-data-points.md` 没有带过来：它们描述的是 demo 数据，仍在 `01-main` 里。

## 第 2a 块（2026 年 12 月 22 日）：页面外壳

全部是隐藏，没有删除。在 `index.html` 里搜 `03-live-agent` 可以找到每一处改动（9 处）。

| 什么 | 怎么做的 | 怎么恢复 |
|---|---|---|
| 另外四个任务的卡片和标签（review、rebook、recurring、winback），以及两个建议任务的标签 | `LIVE_TASKS = ['lead']` 和 `shownDaily()`，用在 `renderDashboard`、`renderApList` 和 `dashSummary`。这些任务仍在 `DAILY` 和 `state.tasks` 里，只是从不打开，因为页面很多地方按名字读它们 | 把任务 id 加进 `LIVE_TASKS` |
| 页面：Reports、Growth Insight、Business numbers、Clients、What it can do | `LIVE_HIDDEN_NAV`（`goTo()` 拒绝打开，改回 Dashboard），加上 `<style>` 末尾的一条 CSS，隐藏它们的 `data-nav` 按钮和 `data-goto` 链接 | 从 `LIVE_HIDDEN_NAV` 和那条 CSS 里去掉名字 |
| Welcome、Scan、Findings | 脚本末尾的 `liveStart()` 替换了启动代码：phase 为 `ready`，线索任务从第 0 周起打开，`setupDone` 为 true。`?step=` 被忽略；`?view=` 仍可打开没隐藏的页面 | 启动时重新调用 `jumpToStep()` |
| 步骤条的圆点和文字、“+ New Autopilot” | 同一条 CSS。Speed up 保留 | 去掉对应选择器 |
| Dashboard 上“还有 N 个任务待打开”这一格 | 只数 `shownDaily()`，数量为 0 时不显示 | 无 |
| Schedule 的全年分析 | `PLUS_PAGES.schedule` 指向 `renderScheduleLive()`（标签保留，显示空状态）。`renderSchedule()` 没动。第 4 块在这里放预约状态页 | 把 `schedule` 指回 `renderSchedule` |

“What it can do” 不在方案的隐藏清单里。隐藏它是因为上面每一行都会跳到某个 demo 步骤，那一步会打开全部五个任务并进入被隐藏的页面。

仍是 demo 自带的故事，留给后面的块替换：Memory、Ask 聊天、Dashboard 的 “Plans with an end date” 和 “Passed on to you”、任务的步骤和设置。

## 页面从哪里读线索数据（给第 2b 块）

全部是 `index.html` 里的内联 JavaScript，没有任何请求。

| 内容 | 搜这个名字 | 说明 |
|---|---|---|
| 线索和各自的历史 | `TASK_DATA.lead` | 两套：`fresh`（现在用的，任务的 `ran` 为 false）和 `running`（第 1 周）。每套有 `people`（一开始列出的人）和 `events`（时钟播放的事件）。人由它上方的 `client(...)` 生成 |
| 显示哪一套 | `apView(f)` | 返回 `{ key: 'ap:lead:fresh', flow, data, opts, status }`。换成真实数据只需改这一处 |
| 任务本身：步骤、设置、话术 | `FLOWS` 里 `id: 'lead'` 的那项 | 卡片就是步骤；`STEP_SETS.lead` 给设置分组 |
| 店铺数字 | `N` 和 `K`（`N.leads`、`K.leadsBooked`、`N.avgVisit`、`N.leadsFirstText`） | Dashboard 的格子和 Findings 在用 |
| 时钟 | `T_FRESH`、`makeSim`、`syncSim`、`simApply`、`nextEventAt`、`skipTo` | 每 `SIM_NORMAL` 秒一个事件；步骤条里有 Speed up。`state.sim.now` 是共用时钟，`state.sims` 是每个任务的进度 |
| 列表和抽屉 | `taskParts(view)`、`renderTaskDrawer(view, who)`；行是 `button.pp-row[data-person][data-task]`；打开的抽屉是 `state.drawer = { key, who }` | `taskViewByKey` 找不到对应 view 时抽屉会自己关闭 |
| Dashboard | `renderDashCard`、`dashSummary`、`renderNeeds`（清单 `NEEDS`）、`dashExtra` | |

页面通过 `render()` 从 `state` 局部重绘（`patch`、`setHtml`），所以轮询可以替换数据后调用 `render()`，不会丢滚动位置，也不会关掉打开的抽屉。

## 预览

在 `python -m runtime serve` 做出来之前（第 2b 块）：用 `../../.claude/launch.json` 里的 `growth-agent-web`（端口 8775），然后打开 `/index.html`。
