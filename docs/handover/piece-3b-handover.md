# Piece 3b hand-over: approval in the page, and memory (2026-12-22)

Read this when you change how a draft is approved, edited, rejected or commented on, the server's write endpoints or the shop's memory file (piece 3b), or when you start piece 4 or piece 5.

Built against `docs/plan.md` sections 0, 1.3 (step 4), 1.6, 1.7, 1.10, 1.11 and row 3b of section 4. No model call. Nothing is sent and nothing is delivered: an approved message is a row in a local file. Counts only below. Chinese twin: `piece-3b-handover.zh.md` (for the user only).

## What the user can do

In the page (`.venv/bin/python -m runtime serve`, then `http://127.0.0.1:8775/`), every waiting draft has four buttons, in the Dashboard's "Needs you" and under the draft in the lead's drawer.

| Button | Effect | Ledger | Memory |
|---|---|---|---|
| Approve | `draft` → `approved`. Shown as "Approved · not delivered" | one `approve` row | nothing |
| Edit, then "Save and approve" | The user's text replaces the draft's; `draft` → `approved`. The first text is kept and shown as "Before your edit" | one `edit` row with the text before and after | one `edit` entry |
| Ask for a rewrite | The draft stays `draft`, marked as waiting for a rewrite. No further action on it until piece 5 rewrites it | one `comment` row with the comment | one `comment` entry |
| Reject | `draft` → `rejected`, with the reason. `plan` never queues that step for that lead again | one `reject` row with the reason | one `reject` entry |

One action per draft. A second action, an unknown id and a message that is not a draft are refused and change nothing.

## What was built

| Part | Where | Note |
|---|---|---|
| Ledger | `core/ledger.py` | New table `message_actions`; three new columns on `timed_messages`: `original_text`, `rewrite_requested`, `rewrite_of`. Schema version 2; a file from piece 3a gets the columns when it is opened (`_migrate`). New methods: `act`, `actions`, `add_rewrite`. `reset_simulated` clears the actions too |
| Approval | `core/approval.py` | `act(shop, id, action, text, note)` is what the server calls; `apply(...)` is the same on an open ledger, used by the tests. Validation, placeholders, the guardrails, the memory entry |
| Memory | `core/memory.py`, file `shops/<shop>/memory/feedback.jsonl` | `add`, `load`, `remove`, `as_text`, `scrub`. The file is created by the first entry; today it does not exist |
| Server | `core/serve.py` | `POST /api/messages/<id>/approve`, `/edit`, `/reject`, `/comment` |
| Page data | `core/state.py` | New keys, below |
| Page | `web/index.html` | Search `piece 3b`. Details: `web/live-agent-notes.md` |
| Tests | `tests/test_approval.py` | 26 new tests, 110 in all. A made-up shop in a temporary folder; the real ledger and memory folder are never opened |

## Rules the code keeps

- **Statuses did not change**: `draft`, `approved`, `delivered`, `rejected` (plan 1.2). "Waiting for a rewrite" is a `draft` with `rewrite_requested = 1`, so `plan` still sees a waiting message and queues no duplicate for that lead and step.
- **The guardrails run again before approve and edit**, through `planner.evaluate`, the same call `plan` makes. A draft that no longer passes is not approved: it is withdrawn as `plan` would do it (`rejected`, reason `guardrail:...`, hits recorded under a run named `approve`), the server answers 409 with the reasons in words, and the page shows them on that lead. The page also shows a blocked draft before any click: no buttons, and the reason (`message.blocked` in `state.json`).
- **Who, when, origin.** Each `message_actions` row has `actor` (`user`), `at`, the message's `origin` (`simulated` today), the note, the text before and after, the status before and after.
- **Reasons.** `timed_messages.reason` starts with `user: ` for the user's rejection, `guardrail:` when code withdrew it, `rewritten: ` when a rewrite replaced it. Only `guardrail:` lets `plan` queue the step again.
- **No names in the ledger text or in memory.** The user edits the text with names filled in; `approval.to_placeholders` turns the lead's first name, the first pet's name and the shop's wording back into placeholders before the text is stored. Memory entries go through `memory.scrub`: phones and emails become `[phone]` and `[email]`, the lead's first name, last name and pet names become placeholders. A name of someone else that the user types into a comment is not caught: the scrub knows only that lead's names. The user's note is stored as typed in `message_actions` (local, under `data/`), scrubbed in the memory file (tracked by git).
- **Memory is in `shops/<shop>/memory/`**, as plan 1.11 says, not under `data/`. An entry has no lead id.

## The write endpoints

All four take JSON and answer JSON: `{"ok": true, "message": {id, status, awaiting_rewrite, edited}, "memory_id", "delivered": false}` or `{"ok": false, "why", "error", "detail"}`.

| Refused with | When |
|---|---|
| 403 | The Host header is not this server's address; an `Origin` header that is not this server's origin; `Sec-Fetch-Site` other than `same-origin` |
| 415 | The body is not declared `application/json` (a form on another site cannot send that without a preflight, and `OPTIONS` is answered 405) |
| 404 | No such endpoint, an id that is not a positive number, or no such message |
| 400 | Not JSON, a field other than `text` and `note`, a value that is not text, an empty or unchanged edit, a missing reason or comment, a note over 500 characters or a text over 1,000 |
| 413 | A body over 16 KB |
| 409 | The message is not a draft, is already waiting for a rewrite, or a guardrail blocks it |

No CORS header is ever sent. The server still binds to 127.0.0.1 only. `PUT`, `DELETE` and `PATCH` are not answered.

## state.json: what is new

| Key | Holds |
|---|---|
| `leads[].plan.message.state`, `state_label` | One word and one sentence for the page: `draft`, `rewrite`, `approved`, `rejected`, `withdrawn`, `rewritten` |
| `leads[].plan.message.awaiting_rewrite`, `edited`, `original_text`, `note`, `actions`, `blocked` | What the user did with it; `blocked` is the guardrails that block a waiting draft now |
| `queue[]` | Still every `draft`. One with `awaiting_rewrite` or a non-empty `blocked` is not for the user to approve |
| `memory` | `file` and `entries` (newest first, each with `step_label`) |
| `simulated.approval` | Messages by `state` |

`leads[].plan.status` is unchanged: an approved message still gives `queued` (a message is pending), a user's rejection gives `rejected`. The real counts (`funnel`, `task`) do not move.

## Checked, and not checked

Checked: 110 tests pass. In the browser preview at desktop width, with `serve` on a spare port and the real ledger: one draft approved, one edited and approved, one rejected with a reason (an empty reason was refused in the page first), one commented on. Each showed its new state in "Needs you", in the lead list's Next column and in the drawer right away; the ledger had the four action rows and the memory file three entries with placeholders and none of those leads' names; the Memory page listed the three entries; a reload kept everything. Text typed into an open form survived two polls. A second action sent straight to the server was refused with 409, another origin with 403, a non-JSON body with 415. Two typed opt-outs were added by hand to check the guardrail: the page showed the blocked draft with its reason and no buttons, and an approval sent anyway was refused, the draft withdrawn and the reason shown. The console showed no script error; the browser logs a refused request (409) as a failed resource, which is expected. Afterwards the ledger was put back from a copy made before the test (16 drafts waiting, no action rows), the memory file removed, `state.json` rebuilt and the server stopped.

Not checked: narrow or phone widths; a second shop; two browser tabs acting on one draft at the same moment (covered by the ledger's guarded update and a unit test of the second action only); the `add_rewrite` path in the page, since nothing calls it yet.

A `serve` from an earlier session was running on port 8775 and was left alone. It still runs the old code and has no write endpoints: stop it and start `serve` again before using the buttons.

## For piece 4 (slots and bookings)

- Add tables to `core/ledger.py` beside the others and raise `SCHEMA_VERSION`; put new columns on an existing table in `_ADDED_COLUMNS` so `_migrate` adds them to the user's file.
- A new write endpoint goes through `Handler._write_ok()` first, as `do_POST` does, and answers with `_json` / `_refuse`. Add its path next to `_MESSAGE_ACTION`.
- `approval._LOCK` serialises the approval actions. A booking write should take a lock too: the server answers each request on its own thread.
- `Ledger.act` shows the pattern for "one action only": the `UPDATE` repeats the check in its `WHERE` and the row count is tested. "The same slot cannot be booked twice" needs the same.
- The Schedule page is still `renderScheduleLive()` (empty). "Needs you" is `liveNeeds()`; plan 1.10 also lists "ask owner" items and hand-offs there, for later pieces.

## For piece 5 (the model writes)

- **Memory for the prompt**: `memory.load(shop)` gives the entries (`kind`, `step`, `channel`, `note`, `before`, `after`), `memory.as_text(shop)` gives them as lines. `before` and `after` use the same placeholders as a stored message, so they can go to the model as they are. The plan's table in section 2 lists memory for the "write a timed message" call.
- **Rewrite on a comment**: the drafts to rewrite are `led.messages(statuses=["draft"])` with `rewrite_requested = 1`; the comment is the last row of `led.actions(message_id)`. Write the new text, then `led.add_rewrite(old_id, text, written_by="model")`: it queues the new draft (same lead, step, channel, send time, `rewrite_of` = the old id) and sets the old one to `rejected` with a reason starting `rewritten:`. The new draft waits for approval again. Run `guardrails.check_message` on it as for any draft.
- **The page already handles it**: a draft with `written_by` other than `template` or `user_edit` is labelled "Written by the agent". The text under a waiting-for-a-rewrite draft says the rewrite comes "from a later version": change that sentence in `core/state.message_state` and in `LIVE_ACT.comment.hint` (`web/index.html`).
- **Store model text with placeholders** (`{owner_first_name}`, `{pet_name}`, ...), as the templates do; `content.render` fills them for the page.
- **An approved message stays `approved`.** `delivered` is piece 7a's, when the simulator takes it. Change the sentence "there is no customer simulator yet" then (`core/state.message_state` and `liveActHtml`).
- The page's API key setting is a new write endpoint: same `_write_ok()` check, and never put the key in `state.json`.

## Docs

Updated for this piece: `README.md`, `web/live-agent-notes.md`, `INDEX.md` (a row for this note) and `CLAUDE.md` (two new files in the layout), with the Chinese twins of the first three.
