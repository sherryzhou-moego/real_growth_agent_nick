# web/: the local page, and what differs from 01-main

Chinese twin: `live-agent-notes.zh.md` (for the user only). Plan: `../docs/plan.md`.

This page was copied from the Nick demo `../../demos/nick/versions/01-main/index.html` on December 22, 2026, first as `demos/nick/versions/03-live-agent/`, and moved here the same day. Its changes are still marked `03-live-agent` in the code.

Local only. Never publish this folder: it will hold real lead data. `01-main` is the live page and must not change. The copied `data-map.md` and `page-data-points.md` were not brought along: they describe the demo data and are still in `01-main`.

## Piece 2a (December 22, 2026): the page shell

Everything is hidden, nothing is deleted. Search `index.html` for `03-live-agent` to find every change (9 places).

| What | How | To bring it back |
|---|---|---|
| The other four task cards and tabs (review, rebook, recurring, winback), and the two suggested tasks' tabs | `LIVE_TASKS = ['lead']` and `shownDaily()`, used by `renderDashboard`, `renderApList` and `dashSummary`. The tasks stay in `DAILY` and `state.tasks`, never turned on, because the page reads them by name in many places | Add the task id to `LIVE_TASKS` |
| Pages: Reports, Growth Insight, Business numbers, Clients, What it can do | `LIVE_HIDDEN_NAV` (refused by `goTo()`, which falls back to the Dashboard) plus one CSS rule at the end of the `<style>` block that hides their `data-nav` buttons and `data-goto` links | Remove the name from `LIVE_HIDDEN_NAV` and from the CSS rule |
| Welcome, Scan, Findings | `liveStart()` at the end of the script replaces the start-up code: phase `ready`, the lead task on since week 0, `setupDone` true. `?step=` is ignored; `?view=` still opens a page that is not hidden | Call `jumpToStep()` again at start-up |
| Step dock dots and label, "+ New Autopilot" | The same CSS rule. Speed up stays | Remove the selector |
| Dashboard tile "N more tasks to turn on" | Counts `shownDaily()` only and is left out when the count is 0 | n/a |
| Schedule's year-long analysis | `PLUS_PAGES.schedule` points at `renderScheduleLive()` (tab kept, empty state). `renderSchedule()` is untouched. Piece 4 puts the booking status page here | Point `schedule` back at `renderSchedule` |

"What it can do" is not in the plan's hidden list. It is hidden because every row on it jumps to a demo step that turns all five tasks on and opens hidden pages.

Still the demo's own story, to be replaced by later pieces: Memory, the Ask chat, the Dashboard's "Plans with an end date" and "Passed on to you", the task's steps and settings.

## Where the page reads its lead data (for piece 2b)

All of it is inline JavaScript in `index.html`. Nothing is fetched.

| Thing | Name to search | Note |
|---|---|---|
| The leads and their histories | `TASK_DATA.lead` | Two sets: `fresh` (used now: the task has `ran: false`) and `running` (week 1). Each has `people` (who is listed at the start) and `events` (what the clock plays). People are built by `client(...)` just above it |
| Which set is shown | `apView(f)` | Returns `{ key: 'ap:lead:fresh', flow, data, opts, status }`. This is the one place to swap in real data |
| The task itself: steps, settings, wording | `FLOWS`, entry `id: 'lead'` | Cards are the steps; `STEP_SETS.lead` groups the settings |
| Shop numbers | `N` and `K` (`N.leads`, `K.leadsBooked`, `N.avgVisit`, `N.leadsFirstText`) | Used by the Dashboard tiles and Findings |
| The clock | `T_FRESH`, `makeSim`, `syncSim`, `simApply`, `nextEventAt`, `skipTo` | One event every `SIM_NORMAL` seconds; Speed up in the dock. `state.sim.now` is the shared clock, `state.sims` each task's progress |
| List and drawer | `taskParts(view)`, `renderTaskDrawer(view, who)`; rows are `button.pp-row[data-person][data-task]`; open drawer is `state.drawer = { key, who }` | The drawer closes itself when `taskViewByKey` no longer finds its view |
| Dashboard | `renderDashCard`, `dashSummary`, `renderNeeds` (list `NEEDS`), `dashExtra` | |

The page redraws from `state` through `render()`, part by part (`patch`, `setHtml`), so a poll can replace data and call `render()` without losing scroll or the open drawer.

## Preview

Until `python -m runtime serve` exists (piece 2b): the `growth-agent-web` entry in `../../.claude/launch.json` (port 8775), then `/index.html`.
