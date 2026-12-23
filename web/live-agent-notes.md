# web/: the local page, and what differs from 01-main

Read this when you are about to change `web/index.html`: what differs from the demo's `01-main`, where the page reads its lead data, and how to preview it. Piece 2a's hand-over is this file.

Chinese twin: `live-agent-notes.zh.md` (for the user only). Plan: `../docs/plan.md`.

This page was copied from the Nick demo `../../demos/nick/versions/01-main/index.html` on December 22, 2026, first as `demos/nick/versions/03-live-agent/`, and moved here the same day. Its changes are still marked `03-live-agent` in the code.

Local only. Never publish this folder: it will hold real lead data. `01-main` is the live page and must not change. The copied `data-map.md` and `page-data-points.md` were not brought along: they describe the demo data and are still in `01-main`.

## Piece 2a (December 22, 2026): the page shell

Everything is hidden, nothing is deleted. Search `index.html` for `03-live-agent` to find every change of pieces 2a and 2b.

| What | How | To bring it back |
|---|---|---|
| The other four task cards and tabs (review, rebook, recurring, winback), and the two suggested tasks' tabs | `LIVE_TASKS = ['lead']` and `shownDaily()`, used by `renderDashboard`, `renderApList` and `dashSummary`. The tasks stay in `DAILY` and `state.tasks`, never turned on, because the page reads them by name in many places | Add the task id to `LIVE_TASKS` |
| Pages: Reports, Growth Insight, Business numbers, Clients, What it can do | `LIVE_HIDDEN_NAV` (refused by `goTo()`, which falls back to the Dashboard) plus one CSS rule at the end of the `<style>` block that hides their `data-nav` buttons and `data-goto` links | Remove the name from `LIVE_HIDDEN_NAV` and from the CSS rule |
| Welcome, Scan, Findings | `liveStart()` at the end of the script replaces the start-up code: phase `ready`, the lead task on since week 0, `setupDone` true. `?step=` is ignored; `?view=` still opens a page that is not hidden | Call `jumpToStep()` again at start-up |
| Step dock dots and label, "+ New Autopilot" | The same CSS rule. Speed up stays | Remove the selector |
| Dashboard tile "N more tasks to turn on" | Counts `shownDaily()` only and is left out when the count is 0 | n/a |
| Schedule's year-long analysis | `PLUS_PAGES.schedule` points at `renderScheduleLive()`, which since piece 4 draws the booking status page (`liveSchedule`, below). `renderSchedule()` is untouched | Point `schedule` back at `renderSchedule` |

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

## Piece 2b (December 22, 2026): real data in the page

The page is served by `python -m runtime serve` (127.0.0.1 only) and reads `GET /api/state` every 3 seconds. Search `index.html` for `piece 2b` (8 marked places) and for `view.data.live` and `p.live`. The main block sits right after `LIVE_HIDDEN_NAV`. The section above, "Where the page reads its lead data", describes the demo data: the lead task no longer uses `TASK_DATA.lead`.

| What | How |
|---|---|
| The lead list | `apView()` gives the lead task the data set `LIVE.data` (key `ap:lead:real`), built by `livePeople()` from `state.leads`. It has no script (`events: []`), so the demo clock does not move. The demo's sample leads in `TASK_DATA.lead` are still in the file and are never shown |
| A lead's state | Each person has `p.live`, the lead's record from `state.json`. `stepPill()` shows its state; all leads sit on the In progress tab |
| The numbers on top of the task | `liveNums()`: leads by state, then "Booked by the agent" (0). Clicking a number filters the list (`numOf`) |
| The drawer | Facts from `p.live` (`livePeople`), then one timeline line per real event. Real messages use two new bubble kinds in `renderEntryBody`, `rout` and `rin`, labelled "real" and never "Growth Agent" |
| Dashboard | `liveSummary()` replaces the strip "Since you turned on Autopilot" with the real funnel; `liveDashCard()` replaces the lead card |
| The as-of date | `liveStatus()`, next to the logo on every screen, and in the Dashboard strip's heading. It also says when the server does not answer |
| Polling | `livePoll()` sends the last ETag and gets 304 while nothing changed; `liveApply()` swaps the data, sets `state.sim.now` and calls `render()`. An open drawer stays open unless its lead is gone |
| Time | `state.sim.now = clock.now_min` and each entry's `t = at_min`: minutes from Monday 00:00 of the as-of week, shop time. The demo's `fmtPast` and `dowOf` work unchanged |
| Escaping | Every string from `state.json` goes through `esc()` before it becomes HTML |

Left out because it showed invented results next to real numbers: the Dashboard's "Plans with an end date" (`dashExtra`). It comes back when every task is in `LIVE_TASKS`.

Still the demo's own content, not real: Memory, the Ask chat, the task's flow chart, steps, wording and Settings (its Skip lists name made-up clients), the "Running" pill next to the task name, and the Dashboard's "Passed on to you" (real shop figures from December 14, 2026, not from the snapshot). The Dashboard's "Needs you" and "Handed to your team" are empty because no script plays.

What the next pieces plug into:

- A draft, a planned step or an agent message: give the person `next: { t, what }` and more `hist` entries in `livePeople()`. The drawer already draws "Planned" and the list's Next column from them.
- Simulated and typed records: every lead and event in `state.json` has `origin`; the bubbles print it.
- The Done tab lists people with `done: OUTCOME.*`. No real lead has one yet. (Piece 3a: real leads use `LIVE_DONE`, below.)

## Piece 3a (December 22, 2026): planned steps, drafts and closed leads

The data comes from the ledger through `state.json` (`leads[].plan`, `queue`, `task.closed_by_state`; see `../docs/handover/piece-3a-handover.md`). The page still only reads: approve, edit, comment and reject come with piece 3b. Search `index.html` for `piece 3a` (4 marked places) and the names below.

| What | How |
|---|---|
| The list's Next column | `liveNext(p, now)`: "Planned: <step> · draft" when a draft waits, "<step> · <day>" when the step is not due yet, "No message · <why>" when a guardrail blocks it (`LIVE_BLOCK` has the short words) |
| The drawer's "Planned" line | `livePlanHtml(p, now)` replaces the demo's planned line for real leads. A waiting draft is a bubble labelled "Growth Agent · <channel> · Draft · simulated · not sent", with its consent tier and a note that the wording is a placeholder. A blocked lead gets "No message planned" and the full reason (`liveWhy`) |
| The person | `livePeople()` gives each person `next` (so the drawer's "Next:" line works), `done` for a closed lead and `step: null` with it |
| Closed leads | `LIVE_DONE` maps opted out, handed off, declined and booked to a Done-tab outcome. It is not `OUTCOME.team`, which would open the demo's hand-off flow |
| The state pill | `stepPill()` shows `shown_state_label`, coloured by `LIVE_TONE`, with the origin added when it is not real ("Opted out · typed") |
| The numbers on top | `LIVE_CLOSED_NUMS`: declined, opted out, handed off, each shown only when its real count is above 0. `liveApply()` keeps a chosen number when it is one of these |
| Dashboard card | Its last line says how many drafts wait for approval |

Counts stay real: the numbers on top and the Dashboard use `task.by_state` and `task.closed_by_state`. A lead that a simulated or typed event closed moves to the Done tab with its origin on the pill, and the numbers do not change.

Still the demo's own content: the task's flow chart, steps, wording and Settings. `state.json` → `playbook` holds the real steps for the piece that replaces them. "Needs you" on the Dashboard was empty until piece 3b put the drafts there (next section).

## Piece 3b (December 22, 2026): approval and Memory

The page now writes, through four requests only: `POST /api/messages/<id>/approve`, `/edit`, `/reject`, `/comment` (`core/serve.py`, `core/approval.py`; see `../docs/handover/piece-3b-handover.md`). Search `index.html` for `piece 3b` (10 marked lines) and the names below. CSS classes start with `la-` (actions) and `lm-` (Memory), at the end of the `<style>` block.

| What | How |
|---|---|
| The four actions | `liveActHtml(m)` draws them under a waiting draft: Approve, Edit, Ask for a rewrite, Reject. Used in the drawer (`livePlanHtml`) and in "Needs you" (`liveNeeds`). For a message that is no longer a waiting draft it draws what stands with it (`m.state_label`, and the user's note) |
| The open form | `LIVE.act = { id, mode, text0, value, busy, error }`. `liveActOpen` opens it, the `input` listener keeps what is typed in `value` without a redraw, `liveActSync` puts it back after a redraw, so a poll does not lose typing |
| Sending | `liveActSend(id, mode)` posts JSON, then calls `liveFetch()` at once, so the list, the drawer and "Needs you" change without waiting for the poll. `livePoll` is now `liveFetch` plus the timer |
| A refusal | An input error stays in the form (`LIVE.act.error`). When the message itself changed (already settled, or a guardrail withdrew it) the form closes and `LIVE.flash = { who, text }` shows the reason on that lead: in its drawer, in its "Needs you" row, or on top of "Needs you" when the row is gone |
| A message's state | `m.state` from `state.json`: `draft`, `rewrite` (a draft waiting for a rewrite), `approved`, `rejected`, `withdrawn`. `liveMsgWord(m)` is the short word for the list's Next column. `m.blocked` lists the guardrails that block a waiting draft now: such a draft shows the reason and no buttons |
| Dashboard "Needs you" | `liveNeeds()` replaces `renderNeeds()` while the lead task is live: the first four waiting drafts, "Show all" for the rest and for the drafts that are not for the user to approve (waiting for a rewrite, or blocked). `liveWaits(q)` decides which is which. The lead's name opens its drawer (`data-lawho`). The demo's `NEEDS` entries are never shown |
| Memory page | `liveMemory(el)` replaces the demo's Memory content: the entries of `state.json` → `memory`, grouped as comments, rejection reasons and edits. Read-only; the demo's "Teach" box is not shown |
| Dashboard card | Its last line counts the drafts that wait for the user and the approved ones ("approved, not delivered") |

An approved message is shown as "Approved · not delivered": there is no customer simulator before piece 7a and nothing is ever sent.

Still the demo's own content: the Ask chat, the task's flow chart, steps, wording and Settings, "Passed on to you" on the Dashboard.

## Piece 4 (December 22, 2026): the Schedule page

The Schedule tab is now the booking status page. Its data is `state.json` → `schedule` (`core/state.py`, `core/slots.py`; see `../docs/handover/piece-4-handover.md`). It writes through two requests: `POST /api/bookings` and `POST /api/bookings/<id>/cancel` (`core/serve.py`, `core/bookings.py`). Search `index.html` for `piece 4` (7 marked lines) and the names below. CSS classes start with `ls-`, at the end of the `<style>` block.

| What | How |
|---|---|
| The page | `liveSchedule(el)`, called by `renderScheduleLive`. Two cards: the bookings table, then the open first-visit times. When `schedule.available` is false it shows `schedule.why` instead |
| Bookings table | One row per `schedule.bookings` entry: day, time, groomer and role, pet, lead, service, source, origin. Live ones first, cancelled ones greyed with a "cancelled" tag. The lead's name opens its drawer (`data-lawho`, as in "Needs you"). A booking whose slot was not verified gets the tag "slot unverified" (`lsUnverified`) |
| Open times | One block per day of `schedule.days`, one line per staff member, one button per start time (`data-lspick="staff:day:minute"`). Each day also says how many real appointment services the shop has that day, as a count. The card's head shows "verified" or "slot unverified" and the backtest numbers |
| Picking a time | `LIVE.sched = { pick, lead, busy, note }`. A click sets `pick`; the confirm bar (`#lsConfirm`, sticky) shows the time, the staff member, the service and a lead select (`data-lslead`; its value is kept in `LIVE.sched.lead` by a `change` listener, so a redraw does not lose it) |
| Booking and cancelling | `liveBookSend()` and the Cancel button call `liveBookPost(url, body)`, which posts JSON, then calls `liveFetch()` at once. A refusal is shown on top of the bookings card (`LIVE.sched.note`); when a guardrail refused the time, the pick is dropped |
| Times | `lsT(minutes)` turns minutes from midnight into "2:30 PM". These are shop-time minutes of a day, not the page clock's minutes from Monday |

A test booking is marked "typed". The page never lists the shop's real appointments. The service is the one `schedule.service` names (`rules.yaml`, `booking.list_service`): the page has no service picker yet.

## Piece 5 (December 22, 2026): the model writes, and the API key

The page can now have the model write a draft, and holds the API key setting. New requests: `GET /api/key`, `POST /api/key`, `/api/key/test`, `/api/key/remove`, `POST /api/messages/<id>/write`, `GET /api/model-log` (`core/serve.py`, `core/writer.py`, `core/apikey.py`; see `../docs/handover/piece-5-handover.md`). Search `index.html` for `piece 5` (11 marked places) and the names below. CSS classes start with `lk-`, next to `lm-empty`.

| What | How |
|---|---|
| The key | Never in the page. `LIVE.key = { loaded, set, last4, model, busy, note, value, log }`: `set` and `last4` come from `GET /api/key` (`liveKeyLoad`, once at start-up); `value` is what is being typed into the password field (`data-lkfield`), kept by the `input` listener, put back after a redraw by `liveActSync`, and cleared on save. It is not in `state.json` |
| Settings card | `liveSettings()`, drawn on top of the Memory page by `liveMemory`: status, the field, Save key, Test, Remove key (`data-lkdo`, sent by `liveKeyPost`), what goes to the model, the `use_message_text` switch (read-only, from `state.json` → `model`), and the log |
| The log | `liveLogToggle()` reads `GET /api/model-log` into `LIVE.key.log`: one `<details>` per call (what went for that draft, what came back), and the instructions every call starts with, once |
| Writing one draft | `liveWrite(id)` posts to `/api/messages/<id>/write`, then calls `liveFetch()`. `LIVE.write.id` is the draft being written (its button says "Writing…", the others are off). A refusal goes to `LIVE.flash` on that lead, as in piece 3b |
| Writing all | `liveWriteAll()` calls `liveWrite` for each draft of `liveToWrite()`, one at a time, and stops on a key or network problem. `liveWriteBar()` is the line on top of "Needs you": the button, the progress, or "Add a key" when none is set |
| The buttons on a draft | In `liveActHtml(m)`: "Write with the agent" when `m.can_write === 'first'` (the draft still has the placeholder wording), "Write the rewrite now" when `m.state === 'rewrite'`. With no key the button is a sentence that says so. `m.agent_note` is shown as "Agent's note" |
| After a comment | `liveActSend` calls `liveWrite(id)` right after a successful "Ask for a rewrite" when a key is set, so the rewrite arrives without another click |

`m.can_write` and `m.agent_note` come from `state.json` (`core/state.py`). A draft written by the model has `written_by: "model"` and reads "Written by the agent".

Still the demo's own content: the Ask chat, the task's flow chart, steps, wording and Settings, "Passed on to you" on the Dashboard. The key setting sits on the Memory page because the demo's own Settings screen belongs to the task and is still the demo's.

## Piece 6 (December 22, 2026): lead tags in the drawer

The lead drawer shows the lead's tags. No new request: the tags come with `GET /api/state` (`core/state.py`, `core/tags.py`; see `../docs/handover/piece-6-handover.md`). Search `index.html` for `piece 6` (2 marked places) and `liveTagsHtml`. CSS classes start with `lt-`, next to `.td-info`.

| What | How |
|---|---|
| The data | `state.json` → `leads[].tags`: `null` when the lead has not been tagged; else a list of `{ key, label, confidence, origin, note, evidence }`, where `evidence` is `{ text, from, at_local }` or `null`. Top-level `tags` holds counts and is not shown yet |
| The row | `liveTagsHtml(l)`, called in `renderTaskDrawer` at the end of the facts block (`dl.td-info`), for real leads only. Its label is "Lead tags"; the demo's own "Tags" row (`p.tags`, "Cannot be texted") is still above it |
| Not tagged | "Not tagged yet" |
| No signal | The one tag `no_signal`: "No signal", its note (why) and its origin |
| A tag | A `<details>`: the chip, then "high confidence · real". Opened, it shows the message behind the tag with who wrote it, when, and "real". The server has masked phones and emails in the text and replaced the lead's last name; the page puts it through `esc()` |

A tag that is opened closes again when the page redraws after new data; the page redraws only when `state.json` changed.

Not in the page: the tag list, approving it, accepting a new tag, the review of 30. They are commands (`python -m runtime tags`).

## Piece 7b (December 22, 2026): conversations in the drawer

A real lead's drawer has two tabs, Overview and Chat. The data comes with `GET /api/state`: `leads[].chat` and `leads[].talk` (`core/state.py`; see `../docs/handover/piece-7b-handover.md`). Three new requests: `POST /api/leads/<id>/say`, `/hand-back`, `/advance` (`core/serve.py`, `core/chat.py`). Search `index.html` for `piece 7b` (13 marked places) and the names below. CSS classes start with `lc-`, next to `.lm-empty`.

| What | How |
|---|---|
| The tabs | `liveChatTabs(tab)`, drawn by `renderTaskDrawer` under the head for real leads only. The open tab is `state.drawer.tab` (`'chat'`, anything else is Overview); a click on `[data-lctab]` sets it |
| Overview's timeline | `livePeople()` adds one `hist` entry per row of `l.chat`, built by `liveChatEntry(l, c)`: "<name> wrote · typed", "Growth Agent replied · simulated", "Booked a time · typed", a system line. It opens to the message through two bubble kinds in `renderEntryBody`, `cout` and `cin` |
| The Chat tab | `liveChatHtml(p)`: real messages from `l.events`, then `l.chat`, then the timed message that is not delivered yet as a dashed bubble ("Draft", "Approved · not delivered"; hidden once the conversation ended), then the message being sent ("sending…"). Each bubble's head has who, channel, time (`liveDay`) and origin. The body is `.td-body.lc-body`, so the drawer's own scroll code works |
| The box | `textarea[data-lcfield]`. What is typed is kept in `LIVE.chat.value` by the `input` listener and put back after a redraw (in `render`'s drawer block and in `liveActSync`); the focus is kept. Enter sends, Shift+Enter is a new line (a `keydown` listener) |
| Sending | `liveChatPost(who, what, text)` posts to `/api/leads/<who>/<what>` (`say`, `hand-back`, `advance`), then calls `liveFetch()`. `LIVE.chat.busy = { who, what, text }` while the request runs: every chat control is off, and the poll shows new messages as the server writes them. A refusal goes to `LIVE.chat.note` and a message that was not taken goes back into the box |
| The buttons | "Send as <name>" (`data-lcsend`); "Hand back to the simulator" while `talk.paused` (`data-lcdo="hand-back:<id>"`); "Continue with the simulated customer" when a simulated customer plays the lead, or none is picked yet (`data-lcdo="advance:<id>"`). An ended conversation has no box |
| Under an approved message | `liveActHtml(m)` adds "Deliver to the simulated customer" (the same `advance` request). The hint under the Approve button no longer says there is no simulator |
| Scroll | The Chat tab jumps to its newest message when it opens and when a message arrives (`LIVE.chat.seen` against `data-lccount`); otherwise it stays where it was |

`LIVE` is not a global: from the browser console read `/api/state` instead. A `serve` started before this piece sends no `chat`; the page then shows an empty conversation until the server is restarted.

Not in the page: choosing which leads are simulated, and the simulated customer's persona beyond its attitude. Resetting the simulation is in the page since the reset button (below).

## Reset button (December 22, 2026)

"Reset the simulation" is the card "Settings · Simulation" on the Memory page, under the API key card: `liveResetCard()`, added at the end of `liveSettings()`. Search `index.html` for `reset button` (2 marked places). One new request: `POST /api/simulation/reset` with body `{}` (`core/serve.py` → `simulator.reset_counts`, the same code as `simulate --reset`; see `../docs/handover/reset-button-handover.md`). No model call.

| What | How |
|---|---|
| State | `LIVE_RESET = { ask, busy, note }`, beside `liveResetCard` |
| Confirmation | The first click (`data-lrdo="ask"`) only shows the sentence that says what is removed and what is kept, with "Yes, reset" (`data-lrdo="yes"`) and "Cancel" (`data-lrdo="cancel"`). It is drawn in the card, not a browser dialog |
| Sending | `liveReset('yes')` posts, clears an open draft action and the chat note, calls `liveFetch()`, then shows counts from the answer: conversations, messages, bookings, tags removed, and the user's own actions kept |

## Piece T1 (December 22, 2026): the channel table on the task

Search `index.html` for `piece T1` (2 marked places). Details: `../docs/handover/piece-t1-handover.md`.

| What | How |
|---|---|
| The table | `liveChannelsHtml()`, next to `liveNums`. One row per source and a row "All": leads, booked, booked rate, not booked, booked after the first hour, older than 30 days, your team texted, customer wrote. A rate that the data does not give (under 20 leads) is left empty |
| Where it is drawn | `renderNums(view)` adds it under the task's numbers when `view.data.live` is set. It is part of the `nums` part, so it is redrawn with the numbers |
| Its data | `state.json` → `funnel.channels` (`core/state.py`, from `core.leads.channel_table`). Real rows only; counts and rates, no lead is named. When the field is missing (a `state.json` written before this piece) nothing is drawn |
| Not in the page | The web-source table (`funnel.web_sources` in `leads.json` only) and the history table of `leads --signals` |

The lead drawer's "message behind a tag" now shows the cleaned text (`core/textclean.py`); the page code did not change for it.

## Piece T2 (December 22, 2026): specifics on a tag, and the status row

Search `index.html` for `piece T2` (2 marked places) and `liveStatusHtml`. Details: `../docs/handover/piece-t2-handover.md`. No new CSS: the rows reuse the `lt-` classes of piece 6.

| What | How |
|---|---|
| Specifics on a chip | `liveTagsHtml(l)`: a tag with specifics reads "Limited times: Sat, morning" or "Special requests: no shaving" (`tag.specifics`, built by the server). A tag that needs specifics and has none says "specifics missing" beside its confidence (`tag.specifics_missing`). A click still opens the message behind the tag |
| The data, tags | `state.json` → `leads[].tags[]` gained `days` (a list of `mon` to `sun`), `part_of_day`, `detail`, `needs`, `specifics`, `specifics_missing`. The server masks `detail` and `specifics`; the page puts them through `esc()` |
| The status row | `liveStatusHtml(l)`, drawn by `liveTagsHtml` above "Lead tags". A chip with the status (green satisfied, grey neutral, slate confused, amber unhappy, red angry), a red chip "Open complaint" when the flag is set, then "since <date> · <origin>". Opened: the message behind the status, whether the complaint was read by the model or found by the word scan, and the button "Clear status" |
| The data, status | `state.json` → `leads[].status`: `null` = unknown (shown as "Unknown · the customer has written nothing", or "not tagged yet"); else `{ key, label, origin, open_complaint, complaint_source, since_local, set_local, cleared, cleared_local, evidence }`, `evidence` being `{ text, from, at_local }` or `null`. The label comes from `tags.yaml` (`statuses`); the page drops a leading "Status: " because the row is already named "Status" |
| Clear | The button carries `data-lcdo="clear-status:<lead id>"`, so the existing chat handler posts `POST /api/leads/<id>/clear-status` with `{}` (`liveChatPost`). A local row only; no model, nobody contacted. Afterwards the row reads "Cleared by you on <date> · it was <status>"; the next customer message sets a status again, a re-run of `tags --run --again` on the same messages does not |
| Counts | Top-level `tags` in `state.json` gained `statuses`, `open_complaints`, `statuses_cleared`, `specifics`, `tags_without_action`, `tags_with_rule`. Not shown in the page yet |

Not in the page: setting or correcting a status by hand (after piece 8), the status history, the tags' actions and rules (piece T3 uses them), editing `tags.yaml`.

## Piece T3 (December 22, 2026): "Needs you" asks, held replies, leads with no messages

Search `piece T3` in `web/index.html`.

| Part | Where and how |
|---|---|
| The data | `state.json` → top-level `needs_you` (a list) and `held_by_status` (counts per reason); per lead `needs_you` (the same items for that lead) and `has_pet`. An item is `{ kind, lead_id, reason, label, ... }` with `kind` one of `stop` (a "do not contact" tag waiting for the user), `status` (angry, an open complaint, or a hand-off tag: the lead is the user's) and `reply` (a reply the agent wrote for an unhappy customer, held; it carries `held_id` and the masked `text`) |
| Ask rows | `liveAskRow(n)` draws one item; `liveNeeds` lists them above the conversations that were handed off; `liveNeedsOpen` counts them in the "Needs you" number |
| "Do not contact" | Two buttons: "Confirm: do not contact" (`data-lcdo="confirm-stop:<lead id>"`) and "Not a stop request" (`data-lcdo="not-a-stop:<lead id>"`). They post `POST /api/leads/<id>/confirm-stop` and `/not-a-stop` with `{}` through `liveChatPost`. Local rows only |
| Held reply | "Approve" (`data-lcdo="approve-reply:<lead id>"`), "Edit" (`data-lhedit`) and "Reject" (`data-lhreject`). Edit and Reject ask for the text or the reason with `window.prompt` (the simplest thing that works; a proper field can replace it) and post `{ text }` to `/edit-reply` or `/reject-reply`. A refusal by the server (the text fails a guardrail, or a stop tag is still unanswered) is shown through `LIVE.flash` |
| Status item | One button, "Open the lead" (`data-lawho`), which opens the lead's drawer. The lead leaves the list when the status is cleared (the T2 button) or the complaint ends |
| No messages | `liveTagsHtml(l)`: a lead with no message from either side reads "No messages yet · known: ..." (source, whether a pet is on file) instead of "No signal" |

Not in the page: editing a tag's action or rule, a field for the edit text, the history of the user's answers to stop tags.

## Piece T4 (December 22, 2026): lead priority in the list

Search `piece T4` in `web/index.html`. The functions sit right after `livePeople`.

| Part | Where and how |
|---|---|
| The data | `state.json` → per lead `priority`: `null` for a closed lead; `{ ranked: false, excluded, label, needs_you }` for an open lead outside the ranking; else `{ ranked: true, band, band_label, rule, backed_by, backed_label, reason, origin: "real", position, shown }`. `position` is the lead's place in the working order. `shown` is `null`, or the same fields computed with a simulated or typed conversation's rows, with that origin. Top-level `priority`: `ranked`, `excluded`, `by_band`, `by_rule`, `excluded_by_reason`, `rules` (each with `text` and `backed_label`), `band_labels`, `excluded_labels`. Real rows only. `queue` is in working order |
| The sort | A new sort, "Priority", first in the Sort menu of the live list and its default (`taskUi`). `livePriPlace(l)` gives the place: a lead outside the ranking that needs the user first, then `position`, then the rest. The other sorts work as before |
| The row | `livePriLine(l)` adds one line under the name in `renderPersonLine`: the band chip (High green, Medium amber, Low grey) and the reason; "Needs you" and why for a lead outside the ranking. With a conversation's band it shows that one with its origin and "(real: ...)" beside it |
| The drawer | `livePriInfo(l)` adds the row "Priority" to the lead's facts: band, reason, what backs the rule, and "It only orders the list" |
| The box | `livePriorityHtml()`, above the channel table (`renderNums`): counts per band, how many are outside the ranking and why, a sentence saying which rules are backed by history and which are the owner's judgment, and the rules themselves in a `details` element |

Every string from `state.json` goes through `esc()`. The reason line is built by the server from ages and tag labels and masked there; it never holds message text.

Not in the page: editing the rules (they are in `rules.yaml`), a filter per band, the band on the Dashboard's draft rows (the drafts are in working order, without a chip).

## Piece 8 (December 22, 2026): the Ask panel

Search `piece 8` in `web/index.html` (6 marked places). The chat on the right, opened by the "Ask" button, is now the live Ask panel: the user asks as the shop's owner and the server answers (`../docs/handover/piece-8-handover.md`). The demo's scripted chat (`chatAsk`, `ASKS`, the rule talk, the set-up conversations) is still in the file and is never reached.

| Part | Where and how |
|---|---|
| State | `LIVE_OWNER = { busy, topics, intro, note }`, next to `liveKeyLoad`. The messages are the demo's own `state.chat.msgs`, so the chat is kept in the page only: a reload empties it |
| Topics | `liveOwnerLoad()` at start-up reads `GET /api/ask/topics` and puts one message on top of the chat: what the panel does, then one button per topic (`data-lask="<key>"`), drawn by `liveOwnerTopics()`. A click asks that topic's example question. "What can I ask?" in the foot (`data-ltopics`) adds the list again |
| Asking | `chatSubmit(text)` now only calls `liveOwnerAsk(text)`. It adds the user's bubble, shows the typing dots, posts `POST /api/ask` with `{ question }`, and adds the answer. With no key it says so and posts nothing. A refusal by the server is shown as the bubble's text |
| An answer | `answer` (the server put first names beside lead tokens and masked it; the page puts it through `esc()` and turns line breaks into `<br>`), then "Saved as proposal N" when there is one, one "Open <first name>" button per lead of the answer (`data-lawho`, at most 6), and the topic |
| Proposals | `liveOwnerFoot()` draws the foot of the chat from `state.json` → `proposals`: each waiting one with its text, the reason, Accept and Decline (`data-lprop="accept:<id>"`, `"decline:<id>"`), then a line with how many were accepted and declined. `liveOwnerDecide(id, what)` posts `POST /api/proposals/<id>/accept` or `/decline` with `{}` |
| Styles | `.lo-topics`, `.lo-note`, `.lo-prop`, and a maximum height on `.chat-replies` |
| The data | `state.json` → top-level `proposals`, newest first: `id`, `kind` (rule or memory), `change`, `reason`, `question`, `status` (proposed, accepted, declined). No names: the server scrubbed and masked the text |

`renderChat()` no longer draws the demo's quick replies or preset questions: the foot is `liveOwnerFoot()`. The input's placeholder is "Ask about your leads, or ask for a rule change…".

Not in the page: the chat's history after a reload, a list of the answered proposals with their text (only their count shows), editing a proposal before accepting it.

### Apply proposals (December 22, 2026)

Search `apply proposals` in `web/index.html` (2 marked places: the styles and the comment above `LIVE_OWNER`). Accepting a proposal now changes the shop's file for a fixed list of settings (`../docs/handover/apply-proposals-handover.md`). The rows "Proposals" and "The data" above describe the page before this; what changed:

| Part | Where and how |
|---|---|
| State | `LIVE_OWNER.confirm`: the preview of the one group B proposal whose confirmation screen is open, or `null`. Kept in the page only: a reload closes the screen and the proposal still waits |
| An answer | The line under an answer names the setting: "Saved as proposal N: <title>, <old> → <new>" (a step's text shows the title only) |
| A waiting proposal | `liveOwnerFoot()`: the head shows the setting's `title`, then "New value", then one line on what Accept does: applied right away (group A), a confirmation first (group B), or recorded only (no setting) |
| Accept | `liveOwnerDecide(id, 'accept')` posts `POST /api/proposals/<id>/accept`. Answer with `applied`: the note says what changed, in which file, and the task's counts after the rebuild. Answer with `needs_confirm`: `preview` goes to `LIVE_OWNER.confirm` and the card becomes the confirmation screen. Answer with `applied: null`: "recorded" |
| The confirmation screen | Drawn in place of that proposal's card (`.lo-prop.confirm`): the title, Now, New, File, one line per count in `preview.touches`, "Confirm change" (`data-lprop="confirm:<id>"`, posts `/confirm` with `{ seen }` from the preview) and "Cancel" (`data-lprop="cancel:<id>"`, posts nothing) |
| Applied changes | The card "Applied changes" from `state.json` → `changes` (the newest 5): the summary and "Undo" (`data-lprop="undo:<change id>"`, posts `POST /api/changes/<id>/undo`); "Undone" with the summary struck through; "Changed again since" when `can_undo` is false |
| The data | `proposals[]` gained `applies`, `setting`, `target`, `group` (A or B), `title`, `new`. New top-level `changes[]`, newest first: `id`, `proposal_id`, `summary`, `file`, `setting`, `applied_at`, `undone`, `can_undo` |
| Styles | `.lo-prop.confirm`, `.lo-diff`, `.lo-change` |

Labels are English. Not in the page: applied changes beyond the newest 5, the old value of a waiting group A proposal (the answer's line shows it once), a refused request as anything but the agent's fixed sentence.

Still the demo's own content: the task's flow chart, steps, wording and Settings, "Passed on to you" on the Dashboard.

## Sim-replies (December 22, 2026): "Booked by the agent"

Search `index.html` for `sim-replies`.

| What | How |
|---|---|
| The number "Booked by the agent" on the lead task | `liveBooked()`, next to `liveNums`. It counts the leads in `state.leads` with `shown_state` booked and a `shown_state_origin` that is not `real`: leads a simulated or typed conversation booked. Under the number: the count per origin and "not a real booking", or "Nothing has been sent" at 0. It was a fixed 0 before |
| The dashboard card's status line | `liveDashCard` adds "N booked in the simulation (…)" when the number is above 0 |

The real numbers beside it (`task.by_state`, the funnel) are not changed: a lead booked in the simulation still counts in its real state there. Clicking the number opens the Done tab filtered to "Booked", as before. No change to `state.json`: the page reads keys that were already there.

Not checked in a browser: the number above 0 (no simulated booking was in the ledger). At 0 the page loads with no script error. Details: `../docs/handover/sim-replies-handover.md`.

## Lead follow-up rules (December 22, 2026): the settings dialog's two real controls

Search `index.html` for `lead follow-up rules` (6 marked places). The dialog is the demo's `blkPanel`; two of its controls now read and write the shop's `rules.yaml` → `lead_follow_up`. Everything else in the dialog is still the demo's and changes nothing real.

| What | How |
|---|---|
| The lead window | Who pane, "How long ago". `whoPane` calls `liveWindowChips()` for the lead task instead of drawing the demo's chips: "Last 3 months" (90) and "Last 30 days" (30), from `LIVE_WINDOWS`; the one that is on is `state.json` → `task.work_window_days`. Another number typed into `rules.yaml` by hand shows as a third chip. "Just came in" is not drawn for the lead task: no real rule stands behind it |
| The wait after the shop's last contact | First step, row "Last contact": `liveWaitRow()`, added in `blkPane` when the step is the lead task's first step (`share`). A number field (`data-lfwait`), 0 to 30, value `task.wait_after_shop_contact_days`; under it, how many leads wait for this now (`task.waiting_for_shop_contact`) |
| Saving | `liveRuleSave(change)` posts `{window_days: N}` or `{wait_after_shop_contact_days: N}` to `POST /api/rules/lead-follow-up`, then reads the state again. A chip saves on click (`data-lfrule` in the click handler); the number saves on `change`, and a value that is not a whole number from 0 to 30 is refused in the page. `LIVE_RULE` holds the busy flag and the line shown after a save |
| The "Leads" card on the left | `whoSay` shows the real window for the lead task |

The demo's own `t.who.age` is no longer changed from the Who pane; the dialog's Ask panel ("Which leads?") and the typed filters still change it, and it changes nothing real.

Checked in a browser on a separate port with the save request answered by a stand-in: both controls render, send the right request and show the answer; no script error. Not checked: a real save, and the page showing 90 days (the `state.json` on disk was older than this piece). Details: `../docs/handover/window-3mo-handover.md`.

## Sim settings (December 22, 2026): the card "Settings · Simulated customers"

A third card on the Memory page, under "Settings · Simulation": `liveSimCard()`, added at the end of `liveSettings()` after `liveResetCard()`. Search `index.html` for `sim settings` (4 marked places); CSS classes start with `ls-`. It shows and edits what the customer simulator plays: the shop's `attitudes.yaml`. Requests: `GET /api/simulation/customers` and `POST /api/simulation/customers` (`core/serve.py` → `core/simedit.py`; see `../docs/handover/sim-settings-handover.md`). No model call.

| What | How |
|---|---|
| The data | Not in `state.json`. `liveSimLoad()` reads the GET the first time the card is drawn: `{ file, settings, customers, tags, statuses, limits }`. Every save answers with the same content, which replaces `LIVE_SIM.data`. The server masks the texts; the page puts them through `esc()` |
| State | `LIVE_SIM = { data, asked, failed, open, edit, set, gone, busy, note }`. `edit = { was, label0, f }` is the form (`was` = the key being edited, `null` for a new one); `set` holds the two numbers while typed; `gone` is the key the user is asked about before a removal |
| Typing | Form fields carry `data-lsf="<field>"`, the two numbers `data-lsset`. The document's `input` handler calls `liveSimType(el)`, which stores the value with no redraw; the form is drawn from `LIVE_SIM`, so a redraw (the state poll) keeps what was typed |
| Clicks | One attribute, `data-lsdo`, handled by `liveSimDo(what)`: `open`, `add`, `edit:<key>`, `cancel`, `tag:<key>` (a tag chip in the form), `remove:<key>`, `remove-yes`, `remove-no`, `set` (the two numbers), `save`, `reload` |
| Saving | `liveSimDo` posts exactly one of `{ settings }`, `{ customer, replaces }`, `{ remove }`. The reply share is typed as a percentage and sent as 0 to 1. A refusal shows the server's sentence and keeps the form open with what was typed |
| A customer with older fields | `by_hand: true` from the server: the row shows no Edit button, only Remove |

The card does not call `liveFetch()` after a save: nothing in `state.json` changes.

Checked in a browser on port 8793 with the tests' made-up shop in a temporary folder: list, edit, add, remove, the two settings, a refused phone number; no script error. Not checked: a narrow window, and a save against the real shop's file.

## Auto sim (December 23, 2026): approve, then the simulated conversation runs

Search `index.html` for `auto sim`. After an approval that went through, the server delivers the message to the lead's simulated customer and runs that conversation in the background (`core/autorun.py`; see `../docs/handover/auto-sim-handover.md`). No model call of the page's own. One new path: `GET /api/simulation/auto-run` → `{ on, active, runs: { lead id: { state, why, message, result, outcome } } }`, and `POST` the same path with `{ on }` to save the switch.

| What | How |
|---|---|
| State | `LIVE_AUTO = { on, loaded, runs, timer, busy, note }`, beside `liveFlashHtml`. `liveAutoRun(who)`, `liveAutoActive(who)` (queued or running) |
| After an approve or an edit | `liveActSend` stores the answer's `run` under the answer's `lead_id` and starts `liveAutoFetch` |
| Following a run | `liveAutoFetch()` asks every `LIVE_AUTO_MS` (1.5 s) while a run is queued or running, and stops when none is. When a run ended since the last look it calls `liveFetch()`, so the list, the drawer and "Needs you" show the new state. The chat already fills in through the ordinary poll of `/api/state` |
| The line on a lead | `liveAutoHtml(who)`: "Simulated conversation in progress…", "waiting its turn…", or the server's sentence for a run that failed (`la-err`) or was skipped (`la-hint`). Nothing for a run that ended well. `liveFlashHtml(who)` appends it, so it shows wherever a lead's refusal shows: the drawer's "Planned" line (now also when the next step is only scheduled) and the lead's row in "Needs you" |
| "Needs you" when the row is gone | `liveNeeds()` adds one part (`auto`) with the first name and the line for each lead whose run is waiting, running, failed or skipped and that has no row of its own any more |
| Chat tab | The status sentence says in progress or waiting its turn for that lead |
| The manual button | `liveActHtml` hides "Deliver to the simulated customer" while that lead's run is queued or running; it is back when the run failed, was skipped, or the switch is off |
| The hint under Approve | Says the conversation runs by itself when `LIVE_AUTO.on`, else the earlier sentence |
| The switch | A checkbox (`data-lauto`) at the top of `liveResetCard()`, the card "Settings · Simulation". `liveAutoSet(on)` posts and redraws; a failed save shows a sentence and the box goes back at the next redraw |
| Reset | `liveReset` empties `LIVE_AUTO.runs` after a reset that worked. A reset during a run is refused by the server (409 `busy`); the card shows the server's sentence |

The server's sentences are fixed words with no lead data; `esc()` as everywhere.

## Preview

`python -m runtime serve` from `growth-agent-runtime/`, then `http://127.0.0.1:8775/`. A `serve` started before a code change still runs the old code (the page is read from disk, the server is not): restart it. From Claude Code: the `growth-agent-web` entry in `../../.claude/launch.json` runs the same command.
