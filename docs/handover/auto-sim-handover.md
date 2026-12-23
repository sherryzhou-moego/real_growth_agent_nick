# Auto-sim hand-over: approve, then the simulated conversation runs (2026-12-23)

Read this when you change what happens after the user approves a draft in the page: the background run of that lead's simulated conversation (`core/autorun.py`), the switch "Run the simulated conversation when I approve a message", the endpoint `GET` and `POST /api/simulation/auto-run`, the "in progress" line on a lead, or the refusal of a reset while a conversation runs.

The user's decision, 2026-12-23: approving a draft starts the simulated conversation by itself. **No model call was added or changed.** Nobody is contacted, nothing is written to MoeGo, Redshift was not touched. Guardrails are unchanged; `core/guardrails.py` was not edited. Counts only below. Chinese twin: `auto-sim-handover.zh.md` (for the user only).

## What the user sees

Restart `serve` first: a server started before this piece does not have the code.

| Step | What happens |
|---|---|
| Approve a draft (or "Save and approve" an edit) | The click answers at once. The guardrails run on the approval as before. If it went through and the switch is on, the server delivers the message to that lead's simulated customer and runs the lead's conversation in the background |
| While it runs | The lead shows "Simulated conversation in progress…" in "Needs you", in the drawer's Overview and in the Chat tab; the chat fills in message by message. A lead approved while another conversation runs shows "waiting its turn" |
| When it is over | The page reads the new state by itself. The conversation stopped where it always stops: booked, not interested, opted out, handed off, a reply held for you (an unhappy customer), a lead sent straight to you (angry, a complaint), the customer went quiet, or the next timed message waiting for your approval |
| The next timed message | Waits for you as a draft. Approving it starts the conversation again. Nothing is ever approved for you |

The switch is on the Memory page, card "Settings · Simulation", above the reset button: "Run the simulated conversation when I approve a message". On by default. Off = the earlier behaviour: an approved message stays "approved, not delivered" until you press "Deliver to the simulated customer".

| Case | What the page says | The draft |
|---|---|---|
| No API key | "Approved, not delivered: no API key is saved…" at once | Stays approved; the manual button works once a key is saved |
| The model cannot be used, or another error | "Approved, but the simulated conversation stopped: …" | Stays approved if nothing was delivered yet; "Deliver to the simulated customer" tries again |
| No simulated customer plays the lead | "Approved. No simulated customer plays this lead, so nothing was delivered." | Approved, nothing delivered, as before |
| You are typing as this customer (paused) | "Approved, not delivered: you are typing as this customer…" | Approved; hand the lead back to the simulator |
| A guardrail refuses the approval | The same refusal as before | Withdrawn by the guardrail; no run is started |

## What was built

| Part | Where | Note |
|---|---|---|
| The background run | `core/autorun.py` (new) | `start(shop, cid)` puts the lead in a list and returns; one worker thread takes the leads one by one and calls `chat.advance(shop, cid)`, the code behind the manual button. `view`, `forget`, `reset`, `enabled`, `set_enabled` |
| Server | `core/serve.py` | After `approval.act` answers OK for `approve` or `edit`, `autorun.start` is called and its answer is added as `run`. New: `GET` and `POST /api/simulation/auto-run`. `POST /api/simulation/reset` is wrapped in `autorun.reset`. A manual `advance` or `hand-back` that works calls `autorun.forget` |
| Approval | `core/approval.py` | `act` returns one more field, `lead_id`. Nothing else changed; it starts nothing itself |
| Writing files from threads | `core/state.py`, `core/leads.py` | `write_state` takes a lock (one writer of `state.json` at a time); `leads.json` is written to a temporary file and moved into place, so a reader on another thread never gets half a file |
| Page | `web/index.html` | Search `auto sim`. Details in `web/live-agent-notes.md` |
| Tests | `tests/test_autorun.py` | 17 new, 515 in all (498 before) |

## Rules the code keeps

- **No second conversation logic.** `autorun.py` calls `chat.advance` and nothing else from the conversation code; a test reads its source for that. Delivery, replies, bookings, guardrails and every stop are `simulator.play` and `conversation.customer_says`, unchanged.
- **Nothing is auto-approved.** `play` runs without `auto_approve`. After a run the only approval rows are the user's own (tested). `simulate --auto-approve` is still the only code that approves for the simulation.
- **Origins.** Every row a run causes is `simulated`. The real funnel and task counts did not move (tested, and checked in the browser).
- **One conversation at a time, one run per lead.** One worker thread. Two conversations at once could offer and book the same open time, so they are not run side by side. A second approval for a lead that waits or runs does not start a second run: the lead is played once more when its run is over.
- **Ledger writes** still go through `ledger.session` (inside `chat._lead`). Three quick approvals in a test end with every message delivered, a sound database file and a whole `state.json`.
- **Reset: refused, not queued.** `POST /api/simulation/reset` answers 409 `busy` ("A simulated conversation is still running. Wait until it is done, then reset.") while a lead waits or runs, automatic or started by hand; nothing is reset. During a reset no run can start. After a reset the old notes are gone.
- **The switch** is one local file, `data/<shop>/page-settings.json` (`{"run_on_approve": true}`), owner-only, never in git and not in the shop's tracked content. A missing or unreadable file means on.
- **What the page gets** from `/api/simulation/auto-run`: lead ids, a state and fixed sentences. No message text, no name. An unexpected error is reported by its type only.
- **The command line is unchanged.** `approval.act`, `simulate` and every other command do not import `autorun`.

## Endpoints

| Request | Answer |
|---|---|
| `GET /api/simulation/auto-run` | `{"ok", "on", "active", "runs": {"c<id>": {"state", "why", "message", "result", "outcome"}}}`. `state`: `queued`, `running`, `done`, `failed`, `skipped` |
| `POST /api/simulation/auto-run` with `{"on": true or false}` | Saves the switch; the same answer. 400 `bad_fields` for anything else. The same write checks as every other POST |
| `POST /api/messages/<id>/approve` and `/edit` | As before, plus `lead_id` and `run` (the lead's entry above, or `{"state": "off"}` when the switch is off) |

Runs are kept in memory only. Restarting `serve` forgets them; an approved message that was not delivered is then shown as "approved, not delivered" with the manual button.

## Checked in the browser (2026-12-23)

On the tests' made-up shop in a temporary folder, with a stand-in model that waits 1.5 seconds per call, on port 8791. That server was stopped afterwards; the user's server and the real ledger were not touched.

| Check | Result |
|---|---|
| Approve two drafts one after the other | 1 running, 1 waiting its turn; both conversations ran to an end with no other click |
| "In progress" on the lead | Shown in "Needs you" and in the open drawer; gone when the run was over, and the drawer showed the ended conversation without a reload |
| No key | The failure sentence on the lead at once; the draft stayed approved |
| The switch | Unticked: saved as off; ticked: on again. The card is on the Memory page |
| Origins | Every chat row of the checked lead is `simulated` |
| Script errors | None |

## Not verified

- **A live run with the real model and the real shop.** Nothing was approved, delivered or simulated on the real ledger. How long a real conversation takes in the background (about 3 to 6 model calls each) was not measured.
- The reset refusal and the "no simulated customer" sentence in the browser: both are tested through the endpoints only.
- Many approvals in a row on real data: they run one by one, so the last lead waits for all the others. Not timed.
- A `serve` stopped in the middle of a run: the rows written so far stay, the rest does not happen; the lead can be moved on with "Continue with the simulated customer". Not tried.
- Mobile width, by the standing brief.

## Decisions taken by default

| Point | Now | To change it |
|---|---|---|
| Conversations side by side | One at a time | `autorun._work`; first make booking safe against two conversations taking one open time |
| Reset during a run | Refused with a sentence | `autorun.reset` |
| Where the switch is stored | `data/<shop>/page-settings.json` | `autorun.FILE` |
| The manual button during a run | Hidden for that lead while it waits or runs; a manual request on another lead is still allowed, as before | `liveActHtml` |
| An edit that approves | Starts the run too | `core/serve.py`, the `approve`/`edit` branch |
| A run's note | Kept until the lead is approved again, moved on by hand, or reset; lost on a restart | `autorun._RUNS` |
