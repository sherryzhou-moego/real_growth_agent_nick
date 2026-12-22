# Piece 7b hand-over: conversations in the page (2026-12-22)

Read this when you change the lead drawer's Overview and Chat tabs, typing as a customer, the simulator's pause and hand-back, the three conversation endpoints or the chat data in `state.json` (piece 7b), or when you start piece 8.

Built against `docs/plan.md` sections 0, 1.6, 1.8, 1.10 and row 7b of section 4. No model call was added or changed: the page reaches the reply call, the simulator call and the live tagger of piece 7a, through `conversation.customer_says` and `simulator.play`. Nobody is contacted, nothing is written to MoeGo, Redshift was not touched. Counts only below. Chinese twin: `piece-7b-handover.zh.md` (for the user only).

## What the user can do

In the page (`.venv/bin/python -m runtime serve`, then `http://127.0.0.1:8775/`; a `serve` started before this piece must be restarted), a lead's drawer has two tabs.

| Tab | Shows |
|---|---|
| Overview | As before: facts, tags, the planned step with its draft and the four approval buttons, and the "In this task" timeline. The timeline now has one line per row of the conversation, each with its origin, and opens to the message: it is the summary of the conversation |
| Chat | The whole history as a messaging app: real messages from the snapshot first, then the conversation, the customer on the right and the shop on the left, each bubble with channel, time and origin. A timed message that is not delivered yet is a dashed bubble marked "Draft" or "Approved · not delivered". Under it, the box where the user types as this customer |

| Action | Effect |
|---|---|
| Type and send (Enter, or "Send as <name>") | The message is stored as `typed`. An approved timed message of that lead is delivered first. The agent answers; its reply, a booking, a hand-off or an opt-out that follows is `typed` too. The simulator is paused for that lead |
| "Hand back to the simulator" (shown while paused) | The pause ends. The simulated customer answers the agent's last reply and the conversation runs on until it ends, the customer goes quiet, or a draft waits |
| "Continue with the simulated customer" (Chat tab), "Deliver to the simulated customer" (under an approved message) | The lead moves on its own clock: an approved timed message reaches the simulated customer and the conversation runs. It stops at a draft that waits for the user and never approves one. At the first use it picks the simulated customers (20 leads), as `simulate` does |

A booking made in a conversation shows on the Schedule page with its origin and "conversation with <lead token>" as its source. An ended conversation has no box; `simulate --reset` starts again.

## What was built

| Part | Where | Note |
|---|---|---|
| Page side of a conversation | `core/chat.py` (new) | `say`, `hand_back`, `advance`. One request at a time per lead (`_BUSY`); `Refused` carries the HTTP status. `state.json` is rewritten after every message, so the page follows while a request still runs |
| Endpoints | `core/serve.py` | `POST /api/leads/<id>/say` (`{"text"}`), `/hand-back` and `/advance` (`{}`). `<id>` is the page's lead id (`c` and the number). Same `_write_ok` checks as every other write |
| Pause | `core/ledger.py`, `core/simulator.py` | New column `conversations.paused`; schema version 8, added to an older file on open. `set_talk` accepts `paused`. `play` returns `paused` for a paused lead |
| Simulator | `core/simulator.py` | `people_of(ctx)`: the stored simulated customers, or a fresh pick (moved out of `run`). `answer(ctx, cid)`: after a hand-back the simulated customer answers the agent's last reply, then `play` |
| Ledger | `core/ledger.py` | `conversation_log()`: every conversation, by lead |
| Page data | `core/state.py` | `leads[].chat`, `leads[].talk`, three counts under `simulated` (below) |
| Page | `web/index.html` | Search `piece 7b`. Details in `web/live-agent-notes.md` |
| Tests | `tests/test_chat.py` | 21 new, 267 in all. A made-up shop in a temporary folder; the model is a stub |

## Rules the code keeps

- **One way in.** `chat.say` calls `conversation.customer_says(origin="typed")`; hand-back and advance call the simulator, which calls it with `simulated`. Nothing in `chat.py` or `serve.py` writes a reply. A reply that fails the price guardrail or a placeholder check is not stored (tested).
- **Origins never mix.** A typed message and everything it causes is `typed`; the simulator's rows are `simulated`; real history comes from the snapshot only. The conversation row keeps the origin it was created with. The funnel and the task counts did not move in any check.
- **Typing never approves.** `say` delivers a message the user already approved; a draft stays a draft.
- **No key.** `say`, `hand_back` and `advance` answer 409 `no_key` before anything is written. A typed STOP word or a plain request for a person needs no model and still works. Only `apikey.status(shop)["set"]` is read.
- **What the page gets.** Chat text has the owner's first name, the pet name and staff first names filled in locally, then goes through `mask()`. No last name, phone or email.
- **Refusals.** 400 `bad_fields`, `text_required`, `too_long` (500 characters); 404 `not_found` (not a lead of the task); 409 `busy`, `ended`, `no_key`, `no_simulator`, `paused`; 502 `model` (the key cannot use the model).

## `state.json`

| Key | Holds |
|---|---|
| `leads[].chat` | The conversation log of the lead: `id`, `at_min`, `at_local`, `sender` (agent, customer, system), `kind` (timed, reply, message, system), `channel`, `text`, `origin`, `action`, `timed_message_id` |
| `leads[].talk` | `null`, or `status` (open, ended), `outcome`, `outcome_label`, `paused`, `simulated` (a simulated customer plays this lead), `attitude` (its label, for the user only), `turns` |
| `simulated.conversations` | Conversations with at least one message, by how they stand |
| `simulated.simulated_customers` | How many leads have a simulated customer; 0 until the first run or the first "Continue" |
| `simulated.chat_messages` | Rows of the log by origin |

## Checked in the browser (2026-12-22)

On a temporary copy of the shop (a second shop folder, a copy of `state.sqlite` and `leads.json`, links to the snapshot and the key file), served on another port. The copy and the server were removed afterwards.

| Check | Result |
|---|---|
| Read a conversation as a chat | Real messages, typed and simulated rows and the waiting draft in order, each with its origin |
| Type as the customer and get a reply | 2 typed messages on one lead, 2 replies; the box kept the focus |
| Reach a booking | The second typed message booked a time: 1 booking, origin `typed`, slot verified, on the Schedule page with the lead and its source |
| Deliver an approved message to the simulated customer | 20 simulated customers picked; 1 conversation ran to a hand-off |
| Pause and hand back | A typed message on a simulated lead paused it (advance answered 409 `paused`); "Hand back to the simulator" let the simulated customer answer and the conversation ended |
| Real counts | Funnel and task counts the same before and after |
| Script errors | None |

Model calls on the copy: 12 sent, none refused. Reply 6 and simulator 2 on `claude-opus-5-6`, live tagger 4 on `claude-haiku-5-5`. About $0.14.

Not checked in the browser: the two last wording changes in the Chat tab (the draft bubble hidden once a conversation ended was checked; the sentence shown before any simulated customer is picked, and the guard for a server that sends no `chat`, were only syntax-checked). Mobile width was not tested, by the brief.

## State afterwards

The real ledger has the same 16 drafts, no action, no conversation and no booking. It is at schema version 8: another session's command opened it with the new code while this piece was being built, which added the empty `paused` column. `shops/liberty-dog-spa/tags.yaml` was changed by the user's own tag work, not by this piece. The user's `serve` on port 8775 was not stopped; it still runs the code from before this piece.

## Decisions taken by default

| Point | Now | To change it |
|---|---|---|
| Where a reply appears | The request answers when the turn is over; the page shows the typed message as "sending…" until then | `liveChatPost`, `chat._lead` |
| A typed message's time | The lead's clock plus one minute | `chat.say` |
| An approved message when the user types | Delivered first, as answered (a call counts as picked up) | `chat._deliver_approved` |
| Who has a simulated customer | The 20 that `simulate` picks; another lead answers `no_simulator` and can only be typed for | `simulator.pick` |
| An ended conversation | No box; only `simulate --reset` (command line) reopens it. There is no reset button in the page | A reset endpoint |
| Hand-back | One click: unpause, the simulated customer answers, then `play` | `chat.hand_back`, `simulator.answer` |
| A draft that still waits after the customer wrote | Stays in the list until the next `plan` run withdraws or replaces it | `planner` |

## For piece 8

- The Ask panel's endpoint goes in `core/serve.py` next to `_chat`; keep `_write_ok`.
- `state.json` → `leads[].chat` and `talk` are there for "why did this lead get this message" answers; the model must get tokens, not this text (plan section 2).
