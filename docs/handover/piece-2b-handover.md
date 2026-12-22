# Piece 2b hand-over: local server and real data in the page (2026-12-22)

Read this when you change the local server, `state.json` or how the page shows real leads (piece 2b), or when you start piece 3a.

Built against `growth-agent-runtime/docs/plan.md` sections 0, 1.4, 1.6, 1.10, 1.11 and row 2b of section 4. Counts only below. Chinese twin: `piece-2b-handover.zh.md` (for the user only).

## Commands (from growth-agent-runtime/)

- `.venv/bin/python -m runtime serve`: rebuilds `leads.json` and `state.json` from the snapshot, then serves the page at `http://127.0.0.1:8775/`. Ctrl+C stops it. `--port N` picks another port; `--no-rebuild` serves the `state.json` already there.
- `.venv/bin/python -m unittest discover -s tests`: 32 tests (19 from piece 1, 13 new).
- Preview from Claude Code: the `growth-agent-web` entry in `.claude/launch.json` at the repository root now runs `serve` on port 8775.

## What was built

| Part | Where | Note |
|---|---|---|
| State builder | `growth-agent-runtime/core/state.py` | `build_state(shop, monitor, con)` is pure: the `leads.json` dict plus a read-only snapshot connection in, the state dict out. `write_state(shop)` refreshes `leads.json`, builds, and writes `data/<shop>/state.json` with owner-only permissions, swapped in whole |
| Server | `growth-agent-runtime/core/serve.py` | Standard library only, no new dependency. Bound to 127.0.0.1 (a constant, not an option). GET only. Requests with another Host name get 403. Serves page files from `web/` (not the notes) and `GET /api/state`, read from disk on each request, with an ETag |
| Command | `growth-agent-runtime/runtime/cli.py` | `_add_serve` |
| Page | `growth-agent-runtime/web/index.html` | Search `piece 2b` (8 marked places) and `view.data.live` / `p.live`. Details: `growth-agent-runtime/web/live-agent-notes.md` |
| Tests | `growth-agent-runtime/tests/test_state.py` | Made-up snapshot in memory; the server tests use a temporary file and a free port. No Redshift, no model |

## state.json

| Key | Holds |
|---|---|
| `as_of` | `utc`, `local`, `label`, `timezone`. The oldest pull time in the snapshot |
| `clock` | `week_start_local` (the Monday of the as-of week) and `now_min`: minutes from that Monday 00:00, shop time. The page's own time scale |
| `funnel` | Real rows only: leads since 2026-07-17, booked, not booked, rate, by state, by source, and the not-booked leads by state. `origin: real` |
| `task` | The new-lead task: leads worked on, by state, can and cannot be texted, consent tiers, skipped. `origin: real` |
| `leads` | One entry per lead the agent works on: `id` (`c<customer_id>`), `origin`, first name, pets (name, breed), source, created time, age, state and `state_origin`, consent tier and label, email allowed, the team's texts, the step where an online booking was left, and `events` |
| `leads[].events` | `created`, `staff_text`, `auto_text` (a MoeGo automation), `inbound`; each with `at_min`, `at_local`, `channel`, `text`, `origin` |
| `version` | A hash of the content |

## Results on the snapshot of 2026-12-22 17:42 UTC

- The page and `leads --monitor` agree: 45 leads worked on (16 not contacted, 22 contacted with no reply, 7 replied and not booked); 24 can be texted, 21 cannot. Funnel: 581 leads, 346 booked, 235 not booked.
- Events in `state.json`: 45 created, 29 staff texts, 60 automatic texts, 7 inbound. 42 of the 45 drawers show at least one message. 10 leads have no pet on file.
- 22 phone numbers inside message text were masked; no email address and no run of 10 or more digits is left in any text.

## Decisions made here

- **Personal data in the page.** The plan does not say, so the brief's rule applies: owner first name and pet name (plus breed) only. No last name, phone or email is selected. Message text is shown, because plan 1.10 puts each message in the drawer; phones and emails inside it are masked by `mask()`.
- **All worked leads are on the In progress tab**, each with its real state as the pill. The demo's "Up next" tab is not used, because nothing is planned for a lead until piece 3a.
- **The page's clock does not move.** The lead data set has no script, so the demo's time engine is kept but idle; `state.sim.now` is set from `clock.now_min`.
- **Left out:** the Dashboard's "Plans with an end date" (invented results about hidden tasks).
- **Still demo content:** Memory, the Ask chat, the task's flow chart, steps, wording and Settings (its Skip lists name made-up clients), and "Passed on to you" on the Dashboard (real shop figures from December 14, not from the snapshot). The status pill next to the task name still says "Running", though nothing is sent.

## Checked, and not checked

Checked in the browser preview at desktop width: `serve` starts and listens on 127.0.0.1 only; the page opens ready; the Dashboard strip and card, the task's numbers, the 45 rows and their pills match `leads --monitor`; clicking a number filters the list; every one of the 45 drawers opens with its facts and shows no phone or email; the as-of date is on every screen; a hand edit of `state.json` reached the page in about 3 seconds with no reload and with a drawer left open; the notes file is not served; POST is refused; no console errors from the page. The server was stopped afterwards.

Not checked: narrow or phone widths (out of scope); Memory, the Ask chat and the Settings panel beyond confirming that they still open from 2a; a second shop; the page while a `snapshot` pull is running.

## For piece 3a

- Add the ledger's output to `build_state`: a lead's planned step and queued message belong on the lead entry, and the approval queue as a new top-level key. In the page, `livePeople()` turns a lead into a person: give it `next: { t, what }` for the planned step and more `hist` entries for agent messages. The drawer's "Planned" line and the list's Next column already draw them.
- Keep every new row's `origin`. The funnel and the task counts must stay real-only (plan 1.6): put simulated outcomes in their own block.
- Call `write_state(shop)` after anything changes the ledger; the running page picks it up at the next poll. `serve` rebuilds on start only.
- The six lead states come from `core/leads.py`; `STATE_LABELS` in `core/state.py` has their page labels. `liveNums()` in the page lists only the three open states: add opted out and handed off there when the ledger can produce them.
- Consent in `state.json` is the tier from piece 1 (24 explicit, 21 none, no flag-only case). Piece 3a still owes the plan's confirmation of these counts before the guardrail relies on them.
- New endpoints (approve, edit, comment, reject) go in `core/serve.py`. The handler answers GET only today; a write endpoint needs the same Host check and must stay on 127.0.0.1.
- "Service asked for" is still not in the snapshot (piece 1's note), so the drawer has no such row.

## Docs

Updated for this piece: `growth-agent-runtime/README.md` and `growth-agent-runtime/web/live-agent-notes.md`, with their Chinese twins, and `growth-agent-runtime/CLAUDE.md` (commands, layout, and a new section "The page and its data").
