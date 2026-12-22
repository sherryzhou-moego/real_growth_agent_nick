# Piece 5 hand-over: the model writes the timed messages (2026-12-22)

Read this when you change how the model writes a timed message, the API key setting, the outgoing check, what a model call receives or the model log (piece 5), or when you start any later piece that calls the model (6, 7a, 8).

Built against `docs/plan.md` sections 0, 1.1, 1.3 (steps 3 and 4), 1.5, 1.7 (outgoing check), 1.10 (Settings: API key), 1.11, all of section 2 and row 5 of section 4. This is the first piece with a model call. **No live call was made while building it**: no key exists yet, and every test uses a stand-in for the model. Nobody is contacted, nothing is written to MoeGo, Redshift was not touched. Counts only below. Chinese twin: `piece-5-handover.zh.md` (for the user only).

## What the user does

1. Start the page: `.venv/bin/python -m runtime serve`, open `http://127.0.0.1:8775/`. A `serve` started before this piece runs old code: stop it and start it again.
2. Memory page, "Settings": paste an Anthropic API key, press "Save key", then "Test".
3. Dashboard, on top of "Needs you": press "Write 16 drafts with the agent", or "Write with the agent" under one draft for a first single draft.
4. Read the draft, then approve, edit, reject, or "Ask for a rewrite": a comment produces a new draft at once.
5. Settings, "Show what went to the model": the log of every call.

The model is `claude-opus-5-6`, which needs 30-day data retention on the API account (plan 1.1). An account without it gets an error from the API, shown on the page as it comes. Since 2026-12-22 one call runs on another model: tagging a lead (`tags --run`, piece 6) uses `claude-haiku-5-5` (the user's decision). Writing a timed message, proposing the tag list and the key Test stay on `claude-opus-5-6`. Which call runs on which model is `CALL_MODELS` in `core/model.py`; `model.build(..., call="<name>")` picks it, and the log keeps the model of each call.

## Commands (from growth-agent-runtime/)

- `.venv/bin/python -m runtime write`: the model writes every waiting draft that still has the placeholder wording, and rewrites the ones the user commented on. Needs the saved key. Prints counts only.
- `.venv/bin/python -m runtime write --dry-run`: builds each request and runs the outgoing check. Calls nothing, writes nothing.
- `.venv/bin/python -m unittest discover -s tests`: 186 tests (150 before, 36 new in `tests/test_model.py`).

## What was built

| Part | Where | Note |
|---|---|---|
| API key | `core/apikey.py`, file `data/<shop>/api-key` | Saved with mode 0600 under `data/`, which git ignores. `status` gives only `set` and `last4`. No environment variable is read |
| Outgoing check | `core/outgoing.py` | The guardrail left over from piece 3a. `problems(request, names)`, `check` raises `Refused` with the kinds found, never the text |
| The door to the model | `core/model.py` | `send` is the only call of `client.messages.create` in the project (a test checks it). `build` makes the request, `test_key` is the Test button. `MODEL`, `EFFORT`, `MAX_TOKENS`, `TIMEOUT` are at the top |
| Knowledge loading | `core/knowledge.py` | `LOADS`: the table of plan section 2, for all seven calls. `rules_part` drops "Examples", "Changed from the sources", "Sources" |
| Read tools | `core/tools.py` | `get_lead_card`, `get_open_slots`, `get_shop_rules`, `get_memory`, and `owner_names` for the check |
| Writer | `core/writer.py` | `write_one` (the page), `run` (the command), `prepare`, `validate`, `finish`, `log_view` |
| Ledger | `core/ledger.py` | Schema version 4: tables `lead_tokens` and `model_calls`, column `timed_messages.agent_note`. Methods `token`, `set_model_text`, `set_note`, `log_call`, `calls`; `add_rewrite` takes `agent_note`. An older file gets them when it is opened |
| Shop content | `shops/liberty-dog-spa/playbooks/new-lead.md` | New: tone and sign-off, the plan's defaults, each marked DEFAULT. `core/content.py` loads it as `Content.tone` |
| Templates | `shops/liberty-dog-spa/playbooks/new-lead-templates.yaml` | The placeholder texts no longer name a service ("a groom" is gone). The 16 drafts already queued keep the older wording until the model writes them |
| Shop switch | `core/shop.py` | `Shop.use_message_text`, read from `shop.yaml`; `true` since the user turned it on (2026-12-22) |
| Server | `core/serve.py` | Six new endpoints, below |
| Page data | `core/state.py` | `leads[].plan.message.agent_note`, `can_write` (`first`, `rewrite` or empty); top-level `model` (`name`, `use_message_text`, `written_by`, `to_write`) |
| Page | `web/index.html` | Search `piece 5`. Details: `web/live-agent-notes.md` |
| Dependency | `requirements.txt` | `anthropic>=2` (2.25.0 installed in `.venv`) |

## How a draft gets written

`plan` is unchanged: it queues each due lead's draft with the placeholder template, so the product works with no key. Then, for one draft (`writer.write_one`):

1. Under the approval lock: the draft must be a waiting draft that still has the template text, or one waiting for a rewrite. The guardrails run on the lead as it is now (`planner.evaluate`); a blocked draft is not written for.
2. The request is built: knowledge, shop content, the owner's feedback, the lead card, the step, open times, and for a rewrite the old draft and the owner's comment.
3. `model.send`: the outgoing check, then one call. The lock is not held while waiting.
4. The answer is checked (`validate`) and written: a first write replaces the text in place (`written_by` becomes `model`); a rewrite goes through `Ledger.add_rewrite` (a new draft, the old one closed as "rewritten"). Either way the draft waits for approval, and approving runs the guardrails again (`approval.act`, unchanged).
5. One row in `model_calls`, whatever happened.

The model returns JSON (structured output) with four fields: `decision` (`write` or `ask_owner`), `text`, `slots`, `reason`. These are the arguments of plan 1.5's `write_draft`. With `ask_owner` the draft keeps its text and the reason is stored in `agent_note` as "Ask owner: ..."; a bulk run does not ask again for that draft.

What code checks in the answer, and refuses or fixes:

| Check | On failure |
|---|---|
| Only known placeholders in braces | refused |
| An open time is written as `{time_1}` or `{time_2}` and its id is in the list that was sent; at most two. Code fills the time in, so only a real open time can appear | refused |
| No `$`, no phone number, no email address | refused |
| A text or an email carries `{opt_out_line}`; an email carries `{shop_address}` | code adds what is missing |
| Length: call 600, text 480, email 1,000 characters | refused |

A refused answer changes nothing: the draft keeps its wording, the call is logged as `invalid`, the page shows why.

## What a request holds (plan section 2, "Write a timed message")

| Part | Holds | Source |
|---|---|---|
| System, block 1 | `agent-standards`, `new-lead-follow-up`, `consent-and-opt-out`, rules part only | `knowledge/`, tracked by git |
| System, block 2 | The task, the placeholders, the answer format, then the shop: name, tone file, playbook steps, send hours, the price rule's "never" list, the opt-out line, whether a booking link is set, the address | `core/writer.py` (`TASK`), `shops/<shop>/` |
| User message | The owner's feedback; the time now; the lead card; the step due and how late it is; earlier timed messages of this lead (step and status); up to 6 open times with ids; for a rewrite, the old draft and the comment | `memory/feedback.jsonl`, the snapshot, the ledger |

The lead card: token, source, created (day and days ago), state, where they left the online booking, how many texts the shop sent and when the first was, how many messages the customer sent and when the last was, consent tier, and per pet whether a name is on file, breed and weight. No owner name, no pet name, no phone, no email, no message text, no staff name.

Both system blocks are marked for prompt caching: they are the same for every draft of one shop (about 19,000 characters on the current files).

Not sent, although the plan's table allows it: simulated and typed messages (none exist before piece 7a) and the service catalog (a timed message names no service).

## The outgoing check

| Refused when the request holds | Where it looks | How |
|---|---|---|
| A phone number | The whole request | 10 to 15 digits with the usual separators, the same pattern the page's `mask` uses |
| An email address | The whole request | The same pattern as `mask` |
| An owner's first or last name | The messages, not the system prompt | Whole word, in the spelling the snapshot stores, and that spelling capitalised. The names are those of every lead in the task |

Three decisions taken here, each a judgment the next session may revisit:

- **The system prompt is not searched for names.** It is built only from files git tracks, which hold no customer data, and its prose would match short names such as Will or May on every request.
- **Names are matched in the stored spelling, not in any case.** A leak comes from the data, so it arrives as stored; matching "will" against a lead named Will would refuse most requests.
- **Placeholder words in a name field are not names.** On the current snapshot 9 of the 45 task leads have the last name "lead", which the booking system writes when none was given. With it in the list every request was refused. `tools.NOT_NAMES` leaves out `lead`, `customer`, `client`, `unknown`.

Known limit: a breed that is also a lead's name (a Jack Russell and an owner called Russell) is refused. The draft then keeps its wording and the page says the check found an owner's name. On the current snapshot `write --dry-run` gives: 16 drafts, 16 would be sent, 0 refused.

Because dates and times would read as phone numbers ("2026-12-29 10" is ten digits), everything in a request is written "Tue Dec 29" and "10:00 AM". Keep that in any new request.

`outgoing.real_messages_allowed(shop, call)` is the master switch for real message text: true only when `use_message_text` is true in `shop.yaml` and the call is one the plan lists (reply, tagger, tag list). Nothing in this piece sends real message text; pieces 6 and 7a must ask this function first.

## The log

Table `model_calls` in the ledger: `at`, `call`, `customer_id`, `message_id`, `sent`, `outcome`, `reason`, `model`, `request` (the request exactly as sent, as JSON), `response`, `stop_reason`, token counts (`input_tokens`, `output_tokens`, `cache_read_tokens`, and since schema version 6 `cache_write_tokens`). `model` is the model that call ran on, so cost can be added up per model.

| Outcome | Means | Request kept |
|---|---|---|
| `written` | The draft got the model's wording | yes |
| `ask_owner` | The model asked the owner instead | yes |
| `invalid` | The answer failed a check, was cut off, or was not the expected JSON | yes |
| `model_refusal` | The model declined | yes |
| `failed` | The API answered with an error or could not be reached | yes |
| `refused` | The outgoing check refused it. It did not leave this machine | no: it may hold what the check found |

The page shows the log through `GET /api/model-log`. `reset_simulated` does not clear the log or the tokens.

## The endpoints

All go through the same checks as before: Host, same origin, JSON only for writes, 127.0.0.1 only.

| Request | Body | Answers |
|---|---|---|
| `GET /api/key` | | `{set, last4, model}`. Never the key |
| `POST /api/key` | `{"key": ...}` | 200 with `{set, last4}`; 400 `bad_key` for text that is not an API key (an admin key is refused too) |
| `POST /api/key/test` | `{}` | 200 when one small call passed; 409 `no_key`; 502 with a short code (`bad_key`, `no_permission`, `no_model`, `rate_limited`, `bad_request`, `api_error`, `network`) |
| `POST /api/key/remove` | `{}` | 200 |
| `POST /api/messages/<id>/write` | `{}` | 200 with `{outcome, message_id, reason}`; 404 unknown message; 409 `no_key`, `not_writable`, `guardrail`, `outgoing`; 502 `model_failed`, `invalid`, `model_refusal` |
| `GET /api/model-log` | | The 30 newest calls and the system prompt of the newest sent one |

The server logs request lines only, so the key in a POST body is never logged.

## Checked, and not checked

Checked: 186 tests pass. `write --dry-run` on the real snapshot: 16 requests built, all 16 pass the outgoing check, the largest is about 21,000 characters. In the browser, with `serve` on a spare port and the real ledger: with no key, the Settings card says so, Test and Remove are off, all 16 drafts say the agent cannot write, and "Needs you" offers "Add a key"; a text that is not a key was refused with its reason; a made-up key of the right shape was saved, the page showed "set, ends in" its last four characters, the field was emptied, the key was in neither the page's HTML nor `state.json`, "Write with the agent" appeared on all 16 drafts and "Write 16 drafts with the agent" on top; the log said no call had been made; Remove put everything back. No script error; the one console error is the refused bad key (400), which is expected.

Not checked, because no key exists: a live call, the Test button against the API, the quality of the model's wording, prompt-cache hits, the time one draft takes, what the API answers for an account without 30-day retention. Not checked: narrow or phone widths; a second shop; the email step and the text-after-call step on real data (no real lead reaches them).

State afterwards: the ledger holds the same 16 drafts with the same text, no actions, no events, no bookings, no model calls, no tokens. It is now at schema version 4 (two empty tables and one empty column were added) and has one more `plan` run with its guardrail hits, from starting `serve`. No key file exists. `shops/liberty-dog-spa/memory/` is still empty. A copy of the ledger made before the checks was deleted. The server I started was stopped; the `serve` on port 8775 from another session was left alone.

## First live run (2026-12-22, after the user saved a key)

`.venv/bin/python -m runtime write`, once: 16 drafts, 16 calls on `claude-opus-5-6`, 16 written, 0 blocked by a guardrail, 0 refused by the outgoing check, 0 unusable answers. All 16 still wait for the user's approval; nothing was sent. Tokens: 6,067 input, 3,828 output, 106,035 read from the prompt cache, 7,069 written to it; about $0.16 at the list prices ($4 input, $20 output, $0.20 cache read, $5 cache write per million tokens). The cache worked: 15 of the 16 calls read the shared instructions from it. Not checked by a person yet: how the 16 drafts read.

## Decisions left to the user

| Point | Now | To change it |
|---|---|---|
| Real message text to the model | **On**: the user turned `use_message_text` to `true` in `shop.yaml` on 2026-12-22, after this piece was built. Nothing in this piece sends real message text either way; pieces 6 and 7a may now send scrubbed real messages for the calls the plan lists | Set it to `false` to stop all of it |
| A live call | Not made. The user enters the key and presses Test | See "What the user does" |
| Shop content marked DEFAULT | Unchanged, plus the tone file's defaults from plan section 3 | Edit `shops/liberty-dog-spa/playbooks/new-lead.md` |
| A fallback model when `claude-opus-5-6` declines | None: a call goes to the one model `CALL_MODELS` gives it (`claude-opus-5-6`, or `claude-haiku-5-5` for tagging a lead) and to no other. A declined draft keeps its wording | The API's `fallbacks` parameter, in `core/model.py` |
| Effort | `medium`, the model's default | `EFFORT` in `core/model.py`; try `high` if drafts read flat |
| Examples in the knowledge entries | Not sent (plan section 2) | `DROPPED_SECTIONS` in `core/knowledge.py`, for the writing calls only |

## Differences from the plan

- **Tools.** Plan row 5 lists "tools" and plan 1.1 names the SDK's tool runner. Here the read tools are code that fills the request, and `write_draft` is the model's structured answer, checked by code: one call per draft, and what goes to the model is fixed before the call. The pieces where the model must choose its next step (7a, 8) can expose the same functions through the tool runner.
- **Where the key setting sits.** Plan 1.10 says "Settings". The demo's Settings screen belongs to the task and is still the demo's, so the card is on top of the Memory page.
- **The drafts are not rewritten on their own.** `serve` still starts with template drafts and makes no call at start-up; the user presses a button. A comment is the exception: it triggers the rewrite at once when a key is set.

## For the next pieces that call the model (6, 7a, 8)

- Build the request with `model.build(system, user_text, schema)` and send it with `model.send(shop, request, names=...)`. Do not call the SDK anywhere else.
- `names` = `tools.owner_names(con, ids)` for every lead whose data could be in the request.
- Load knowledge with `knowledge.load("<call>")`; the call names are the keys of `knowledge.LOADS`.
- A lead's token is `led.token(customer_id)`; it is stable for the life of a ledger.
- Log with `led.log_call(...)`; pass `request=json.dumps(request)` only when it was sent.
- Before putting real message text in a request, ask `outgoing.real_messages_allowed(shop, call)`, and scrub it (`memory.scrub` with the lead's names) first.
- Write dates and times in words, as `tools._day` and `tools._clock` do.
- The slot a draft offers is not held: by the time it is approved the time may be taken. Piece 7a books through `bookings.book`, which checks again.
- `core/state.message_state` still says "there is no customer simulator yet" for an approved message: change it in piece 7a.

## Docs

Updated for this piece: `README.md`, `INDEX.md` (a row for this note), `knowledge/README.md` (entries' rules part only), `web/live-agent-notes.md`, `CLAUDE.md` (the `write` command, six new files in the layout, the key file's place), and the Chinese twins of the first four. New: this note, `shops/liberty-dog-spa/playbooks/new-lead.md` and their twins.

`CLAUDE.md` also has one new line under "Working rules" (how to add a model call), added after the user confirmed it. Not done: `docs/plan.md` was not changed: row 5 is not yet marked built, and section 1.1 still says the `anthropic` package is not installed.
