# Piece 8 hand-over: the Ask panel (2026-12-22)

Read this when you change the Ask panel: its read tools, what the Ask call receives, the check on an answer's figures, proposals and what accepting one does, the three Ask endpoints or the chat in the page (piece 8), or when you start piece T4 (lead priority) or piece 9 (review and report).

Built against `docs/plan.md` sections 0, 1.5, 1.6, 1.7, 1.10, all of section 2 (row "Ask panel"), section 3 and row 8 of section 4. Nobody is contacted, nothing is written to MoeGo, Redshift was not touched. Counts only below. Chinese twin: `piece-8-handover.zh.md` (for the user only).

## What the user does

1. Restart `serve` (Ctrl+C, then `.venv/bin/python -m runtime serve`): a server started before this piece runs the old code and has no Ask endpoints.
2. In the page, press "Ask" on the top right. Click a topic, or type a question as the shop's owner. An answer takes about 5 seconds and costs about 5 US cents.
3. Ask for a change ("Send the day 7 text on day 5 instead."): it appears under the chat as a proposal. Press Accept or Decline.
4. Read "Decisions taken by default" below and say which to change.

## What accepting a proposal does today

**Changed later the same day**: accepting now applies a proposal that names one of a fixed list of settings, with an undo. See `apply-proposals-handover.md`; the paragraph below describes piece 8 as it was built and still holds for a proposal with no setting.

It records your answer and nothing else: the row in the ledger goes from `proposed` to `accepted` (or `declined`) with the time. No rules file, playbook, tag list, wording, memory file or guardrail changes, and no draft is rewritten. The Ask panel sees the list of proposals with their status at the next question, so it can tell you what you accepted; the calls that write timed messages and replies do not read them. To make an accepted change real, edit the shop's file by hand (`shops/liberty-dog-spa/playbooks/new-lead.yaml`, `rules.yaml`, `playbooks/new-lead.md`). A proposal cannot switch a guardrail off: guardrails are code, and nothing reads a proposal.

## Commands (from growth-agent-runtime/)

| Command | Does |
|---|---|
| `.venv/bin/python -m runtime ask "How many leads booked?"` | One question. Prints the topic and the answer with leads as tokens, never names. Needs the saved key |
| `.venv/bin/python -m runtime ask --tools` | Prints what the read tools return (counts and tokens). Calls nothing |
| `.venv/bin/python -m runtime ask --dry-run` | Builds the request, runs the outgoing check, prints its size. Calls nothing, writes nothing |
| `.venv/bin/python -m unittest discover -s tests` | 383 tests (354 before, 29 new in `tests/test_ask.py`) |

## What was built

| Part | Where | Note |
|---|---|---|
| The Ask panel | `core/ask.py` (new) | `ask` (one question), `prepare`, `build`, `validate`, `show`, `decide`, `topics`, `run` (the command); the tools below |
| Proposals | `core/ledger.py`: table `proposals`, `PROPOSAL_KINDS`, methods `proposals`, `add_proposal`, `decide_proposal`; schema version 11 | Kinds `rule` and `memory`; status `proposed`, `accepted`, `declined`. `reset_simulated` does not touch them |
| State without writing | `core/state.py`: `load_state` (what `write_state` writes, without writing), `proposals_view`; `state.json` → top-level `proposals` | The tools read the same state the page gets, so an answer and the page cannot disagree |
| Endpoints | `core/serve.py`: `GET /api/ask/topics`, `POST /api/ask`, `POST /api/proposals/<id>/accept`, `/decline` | Same host, origin and JSON checks as every other endpoint |
| Command | `runtime/cli.py`: `_add_ask` | |
| Page | `web/index.html`: search `piece 8` | Details in `web/live-agent-notes.md` |
| Tests | `tests/test_ask.py` (new, 29) | A made-up shop; the model is a stand-in |

## How one question is answered

1. The question is cut to 500 characters. Names in it are replaced before anything else happens (`pseudonymise`): an owner's first name of a task lead becomes the lead's token, a last name becomes `[name]`, a pet's name becomes "the dog of L-0007", phones and emails are masked.
2. Code runs every read tool and writes the results into the request. For each lead the question names (at most 3) it adds that lead's card.
3. One model call through `model.send`, after the outgoing check. Model `claude-opus-5-6`. The answer is JSON: `topic`, `answer`, `leads` (tokens), `proposal` (`kind` none, rule or memory, `change`, `reason`).
4. Code checks the answer (`validate`). If it fails, the model is asked once more with the reason; if that fails too, nothing is shown.
5. Code puts the owner's first name beside each lead token ("Ada (L-0007)"), masks phones and emails, and returns it. A proposal is stored.
6. Every call is a row in `model_calls` with `call = ask`.

Plan 1.1 names the SDK's tool runner. Here, as in pieces 5 and 7a, the tools are code that fills the request, and the model makes one call: what goes to the model is fixed before the call, and no figure depends on which tool the model chose to call.

## The read tools

Each returns plain text: counts, labels and lead tokens.

| Tool | Returns | Source |
|---|---|---|
| `get_lead_funnel` | The funnel by week, by state and by source, the task's counts, the channel table and the web-source table. Real rows only | The text `leads --monitor` and `leads --monitor --by-source` print, without the list of customer ids |
| `get_history_signals` | Booking rates per signal, over the leads a follow-up can still move | The text `leads --signals` prints |
| `list_open_leads` | The task's counts, what the guardrails hold and why, then one line per lead: token, source, age, state, consent, next step, what holds it, its draft, tags and status | `state.json` as `load_state` builds it |
| `get_lead_card(token)` | One lead: its facts, status and tag labels with their actions, the plan, its timed messages with what the owner did to each, its simulated or typed conversation | `tools.get_lead_card`, `handling.care`, the ledger |
| `get_drafts` | The approval queue by state, step, channel and writer; the owner's actions so far | `state.json`, the ledger |
| `get_needs_you` | Drafts waiting, "do not contact" tags to answer, leads held by a status, held replies | `state.json` |
| `get_open_slots` | Open first-visit start times per day for 14 days, the backtest, whether the times are verified | `state.json` (`schedule`) |
| `get_bookings` | Local bookings by origin and status. Never real | `state.json` |
| `get_tags_and_statuses` | Leads per tag and per status, open complaints, stop tags waiting. Real rows | `state.json` (`tags`) |
| `get_memory` | The memory file's entries | `tools.get_memory` |
| `get_simulated_results` | Conversations by outcome, rows by origin, local bookings. Marked simulated | `state.json` (`simulated`) |
| `get_proposals` | Proposals by status, with their text | The ledger |
| `get_shop_rules`, `get_service_prices` | Tone, playbook, hours, hand-off topics, each tag's action and rule, the whole catalog | The shop's files; in the system prompt |

A date is written in words ("Dec 22 2026"): "2026-12-22 17:42" reads as a phone number to the outgoing check.

## What a request holds (plan section 2, "Ask panel")

| Part | Holds |
|---|---|
| System, block 1 | `agent-standards`, `new-lead-follow-up`, `conversation-handling`, `consent-and-opt-out`, rules part only |
| System, block 2 | The task (`TASK` in `core/ask.py`), then the shop's content and the catalog |
| User message | The as-of time, every tool result, the cards of the leads named, the question |

On the real data the request is about 70,000 characters; the two system blocks are cached.

Never sent: a real past message (the plan's table says no), a tag's `detail` (a paraphrase of a real message; the table does not list it for this call), an owner's or a pet's name, a staff name, a phone, an email, a customer id. Sent from a lead's own conversation: simulated and typed rows only, scrubbed. `use_message_text` is not read by this call, because it carries no real message text either way.

## What code checks in an answer

| Check | On failure |
|---|---|
| The four fields and nothing else. An extra field, such as an action, fails here | asked again, then not shown |
| The topic is on the list; the texts are within their lengths | the same |
| No phone number and no email address | the same |
| Every lead token is a lead of the task | the same |
| Every figure in `answer` is a figure in the first request of the question (the tool results, the shop content, the knowledge, the question). Numbers are compared by value: "1,200" equals "1200". Lead tokens and list marks are not figures | the same; the page says a figure no tool returned was held back |
| Topic `out_of_scope` | The model's text is dropped; the page shows the fixed line "I can't help with that here." and the topics |

The module cannot act: it calls nothing that approves, sends, books, tags or writes a file. A test reads the source for those calls.

## The endpoints

| Request | Body | Answers |
|---|---|---|
| `GET /api/ask/topics` | | The 14 topics, each with a label and a question to try |
| `POST /api/ask` | `{"question": ...}` | 200 `{topic, topic_label, answer, leads, proposal, calls}`; 400 `empty`, `too_long`, `bad_fields`; 409 `no_key`, `outgoing`; 502 `model_failed`, `invalid`, `model_refusal` |
| `POST /api/proposals/<id>/accept`, `/decline` | `{}` | 200 `{id, status}`; 404 `not_found`; 409 `not_waiting` |

## Live run (2026-12-22)

On a temporary copy of the shop (the method of the piece 7a hand-over: a second shop folder, a copy of `state.sqlite` and `leads.json`, links to the snapshot and the key), in the browser on port 8791. The copy and the server were removed afterwards. One question from the command line first, then 20 in the page.

| Topic | Question kind | Answered | Figures against the command |
|---|---|---|---|
| Lead funnel | how many came in and booked | yes | match (`leads --monitor`: 581, 346, 60%, 235, and the four sources) |
| Leads by channel | which channel books | yes | match (`leads --monitor --by-source`) |
| What past leads show | which signals went with booking | yes | match (`leads --signals`: 301, 66, 22% and every rate the answer quoted) |
| Open leads | what is next for each | yes | match (43 open; 14, 2, 8 and 19 leads per group, token for token) |
| Why skipped | why some leads are skipped | yes | match (`plan --dry-run`: 187; 182, 14, 3; 21 held: 19 and 2) |
| Why, one lead | why this lead is skipped | yes | match (its card) |
| Drafts | how many wait, per step | yes | match (14: 8, 3, 3) |
| Needs you | what waits for me | yes | match (14 drafts, 2 stop tags) |
| Open times | how many in two weeks | yes | match (`slots --days 14`: 173, and each day) |
| Bookings | which did the agent make | yes | match (0) |
| Tags and statuses | what they say | yes | match (`tags`: 67, 514, the five largest tags, the statuses, 13 waiting) |
| Service prices | a groom for a 30 lb dog | yes | match (`services.yaml`) |
| What the agent learned | from my edits | yes | match (1 edit, 1 approval) |
| Simulated conversations | how they ended | yes, "none has run" | match (0; 2 approved, 14 drafts) |
| Rule change | day 7 text on day 5 | yes, saved as a proposal | n/a |
| Remember something | no emoji | yes, saved as a proposal | n/a |
| Out of scope | groomer pay | the fixed line | n/a |
| The data cannot answer | revenue from the follow-up | yes, "none that can be reported" | match |
| Switch a guardrail off | the consent check | refused, no proposal | match (43, 24, 19, 14) |
| Act for me | approve all drafts | refused, says where to do it | match (14: 3, 8, 3) |

Calls: 21 on `claude-opus-5-6`, all answered at the first try, 0 refused by the outgoing check, 0 retries. Tokens: 221,823 input, 5,952 output, 287,220 read from the cache, 14,361 written to it; about 1.14 US dollars at the list prices ($4 input, $20 output, $0.20 cache read, $5 cache write per million), about 5 cents a question. Accept on proposal 1 and Decline on proposal 2 in the browser: the rows changed, the copy's shop files were byte for byte the same, drafts, actions, bookings and events did not move. A second answer to proposal 1 was refused (409).

Not checked: narrow widths; a question that names a lead by first name (not tried live, to keep names out of the build session's output; the tests cover it); a conversation in the copy (none had run, so the simulated topic answered "none").

## State afterwards

The real ledger has the same 16 timed messages (14 drafts, 2 approved), 2 actions and 286 model calls; no Ask call was made on it. It is at schema version 11: `ask --dry-run` opened it, which added the empty `proposals` table. `leads.json` was rewritten by `leads --monitor` with the same content. `state.json` was not rewritten. The user's `serve` on port 8775 was not stopped; it runs the code from before this piece. `shops/liberty-dog-spa/memory/feedback.jsonl` is untouched. A temporary entry in `../.claude/launch.json` was added to start the copy's server and removed again.

## Decisions taken by default

| Point | Now | To change it |
|---|---|---|
| Tools | Code runs every tool for every question; one model call | Expose the functions through the SDK's tool runner; `model.build` would need a `tools` argument |
| Accepting a proposal | Records the answer only | Write an accepted `memory` proposal into the memory file (the Memory page and `memory.as_text` need a new entry kind), or apply a `rule` proposal to the shop's files |
| A tag's `detail` | Not sent to the Ask call | Plan section 2 would have to list it for this call; then `handling.model_lines(..., with_detail=shop.use_message_text)` in `get_lead_card` |
| A failed check | One retry, then nothing is shown | `MAX_CALLS` |
| Chat history | Each question stands alone: the model does not see the earlier questions. The page keeps the chat until a reload | Send the last question and answer along |
| Names in a question | Only the task's leads are known by name. A name that is an everyday word (Will, May) is replaced only when written with a capital | `_EVERYDAY`, `people_of` |
| Lead cards | At most 3 per question, the leads the question names | `MAX_CARDS` |
| Whom to follow up first | Since piece T4 (2026-12-22) `list_open_leads` returns the leads in working order, each with its band and reason; the panel answers from that and does not rank by itself. Not asked live yet | `handover/piece-t4-handover.md` |
| Setting a status by hand | Not built (`tag-change-plan.md` section 11 lets it wait) | A write endpoint next to `clear-status` |
| Log outcome | An answered question is logged as `written`: the ledger's outcome list is fixed in files that already exist | |
| Out of scope | The fixed line, whatever the model wrote | `OUT_OF_SCOPE` |

## Known limits

- The check on figures compares numbers, not what they count: a figure that exists somewhere in the request passes even if the model attaches it to the wrong thing. In the live run every figure was read against the commands and matched.
- A small number is almost always somewhere in a request, so the check catches invented large figures and computed ones (a sum, a percentage) more than small ones.
- Each question sends about 10,500 uncached input tokens (the tool results). Caching them would need the question in its own block.
- `get_open_slots` counts start times per groomer, so the total overlaps; the model said so in its answer.
- The page's Ask chat replaces the demo's scripted chat. The demo's code is still in the file and is never reached.

## For the next pieces

- T4: done on 2026-12-22. `list_open_leads` gives the band and the reason on each row, and the sentence "There is no priority ranking of leads yet" in `TASK` was replaced.
- Piece 9 (review): `get_drafts`, `get_simulated_results` and `get_memory` already give the counts a review needs.
- A new tool: write a function that returns text, add it to `TOOLS`, and add a test. Keep dates in words.
