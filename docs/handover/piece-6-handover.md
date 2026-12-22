# Piece 6 hand-over: lead tags (2026-12-22)

Read this when you change how the tag list is proposed, how leads are tagged, the tag rows in the ledger or the tags in the lead drawer (piece 6), or when you start piece 7a, which updates a lead's tags during a conversation.

Built against `docs/plan.md` sections 0, 1.9, 1.10 (the drawer), all of section 2, section 3 and row 6 of section 4. **No live call was made**: no API key is saved, so `tags --propose` and `tags --run` wait for the key. Every test uses a stand-in for the model. Nobody is contacted, nothing is written to MoeGo, Redshift was not touched. Counts only below. Chinese twin: `piece-6-handover.zh.md` (for the user only).

## What the user does

1. Save an API key in the page (Memory page, "Settings"), as in piece 5.
2. `.venv/bin/python -m runtime tags --propose`: 5 model calls (4 batches of 50 threads, 1 merge). It prints tag names with counts and writes `shops/liberty-dog-spa/tags.yaml` with `approved: false`.
3. Edit `shops/liberty-dog-spa/tags.yaml`: labels, descriptions, delete, add. Then `.venv/bin/python -m runtime tags --approve`.
4. `.venv/bin/python -m runtime tags --run`: on the current snapshot 242 calls (one per lead with messages a person wrote); the other 339 leads get "no signal" with no call. `--limit N` does a first N calls; a later run goes on with the leads not tagged yet.
5. **Review 30**: `.venv/bin/python -m runtime tags --review`, then open `data/liberty-dog-spa/tags-review.html` in a browser. 30 leads, each with its tags, the message behind each tag and the messages a person wrote; tick right, wrong or missing. The file is local only and holds real messages. The same tags show in the page, in each lead's drawer under "Lead tags".

## Commands (from growth-agent-runtime/)

| Command | Does |
|---|---|
| `tags` | Where things stand: the list, leads with a tag, leads with no signal, leads per tag, waiting proposals. Counts only |
| `tags --propose` | The tag list from 200 sampled threads. `--dry-run` builds the requests and runs the outgoing check, calls nothing, writes nothing. `--again` replaces an approved list |
| `tags --approve` | Sets `approved: true` in `tags.yaml`. Editing the file by hand does the same |
| `tags --run` | Tags the leads. `--dry-run` as above; `--limit N`; `--again` tags leads that already have tags again |
| `tags --review` | Writes `data/<shop>/tags-review.html` |
| `tags --accept KEY`, `tags --decline KEY` | The user's answer to a new tag the tagger proposed |

Checked on the real snapshot with `--dry-run`: 200 threads in 4 requests, 0 refused by the outgoing check, the largest request about 48,000 characters; 581 leads, 339 "no signal" with no call, 242 calls, 0 refused, the largest request about 5,000 characters. Tests: 206 pass (186 before, 20 new in `tests/test_tags.py`).

## What was built

| Part | Where | Note |
|---|---|---|
| Tags module | `core/tags.py` | `propose`, `approve`, `run`, `review`, `status`, `decide`; `sample`, `thread`, `render`, `scrubber` build the threads; `page_tags` and `summary` feed the page |
| Tag list | `shops/<shop>/tags.yaml` | Shop content, tracked by git: `approved`, `proposed_on`, `threads_read`, and per tag `key`, `label`, `description`, `threads` (a count). Never a quoted message. Does not exist until the first `tags --propose` |
| Ledger | `core/ledger.py` | Schema version 5: tables `lead_tags` and `tag_proposals`. Methods `tags`, `set_tags`, `add_tag_proposal`, `tag_proposals`, `decide_tag_proposal`. `reset_simulated` clears simulated and typed tags, never real ones |
| Command | `runtime/cli.py` | `_add_tags`, listed in `COMMANDS` |
| Page data | `core/state.py` | `leads[].tags` (`null` = not tagged yet; else a list of `{key, label, confidence, origin, note, evidence: {text, from, at_local}}`) and top-level `tags` (counts) |
| Page | `web/index.html` | `liveTagsHtml`, the "Lead tags" row of the drawer. Search `piece 6`. Details: `web/live-agent-notes.md` |
| Lead card | `core/tools.py` | `card_text(card, messages_shown=True)` drops "you cannot see what it said" when the request carries the messages |
| Review file | `data/<shop>/tags-review.html` | Written by `tags --review`, owner-only, under `data/`, which git ignores |

## The two model calls (plan section 2)

| | Tag list (`tag_list`) | Tagger (`tagger`) |
|---|---|---|
| When | `tags --propose` | `tags --run`, one call per lead |
| System | The task, what a tag is and is never (plan 1.9), the answer format | The same, plus the approved tag list |
| User message | 50 threads: scrubbed messages only. No lead facts, no token | The lead card as a token (piece 5's card), then the lead's scrubbed messages since it was created |
| Model | `claude-opus-5-6` (the merge call too) | `claude-haiku-5-5`, the cheaper model: the user's decision of 2026-12-22. Set by `CALL_MODELS` in `core/model.py`; the request is otherwise the same shape (adaptive thinking, effort `medium`, structured output) |
| Knowledge entries | none | none |
| Answer | `tags: [{key, label, description, threads}]` | `tags: [{tag, confidence, evidence}]`, `new_tags: [...]` |
| Names for the outgoing check | The owners of the 50 threads | The lead's owner |

The fifth `tags --propose` call merges the four candidate lists. It receives tag names, descriptions and counts, and no message.

Both go through `model.send`, so through the outgoing check, and each is logged in `model_calls` (the page's "Show what went to the model"). Both ask `outgoing.real_messages_allowed` first: with `use_message_text` off in `shop.yaml` neither command sends anything.

How a thread is written into a request:

- Only messages a person wrote are shown: the customer's, and texts the staff typed. Automatic messages (reminders, confirmations) are one count line, "automatic messages from the shop: 3".
- The newest 16 written messages per thread for the tag list, 40 for the tagger; each cut to 300 characters.
- Scrubbed: phones and emails masked; the owner's names become `{owner_first_name}` and `[name]`, the pets' names `{pet_name}`; staff names become `[staff]`; every name the outgoing check will look for becomes `[name]`, so the check passes by construction. The check stays the backstop.
- Times are "day 3, 14:05", counted from the thread's first shown message. No date is sent: a date reads as a phone number, and a month can be a customer's name.
- Each written message has an id, `M1`, `M2`, ... The tagger names the message behind a tag by that id; code turns it into the snapshot's message id.

## What code checks in an answer

| Check | On failure |
|---|---|
| A tag is about a sensitive trait (health, money, family, ethnicity, religion, politics, age, gender): word stems in `tags._SENSITIVE`, matched on key, label and description | The tag is dropped: from a proposed list, from a tagger's new tag, and from `tags.yaml` when it is read (key and label only) |
| The tagger's tag is a key on the list (also the schema's `enum`) | That tag is dropped |
| The confidence is high, medium or low | That tag is dropped |
| The evidence is the id of a message that was in the request | That tag is dropped |
| At most 5 tags per lead, at most 25 on a proposed list | The rest are cut |
| The answer is the expected JSON and was not cut off | Logged as `invalid`; the lead stays untagged and a later run tries again |

No usable tag means the lead gets the row `no_signal`.

## The rows

`lead_tags`: `customer_id`, `tag`, `confidence`, `evidence_message_id`, `origin`, `note`, `created_at`. One row per tag; "no signal" is the row `no_signal` with a note: `no messages`, `automatic messages only` or `the model found none`.

- Tags from real history have origin `real`. They are the first `real` rows any command writes to the ledger; they are derived from real messages, not invented.
- `set_tags(customer_id, tags, origin)` replaces the lead's tags of that origin only. So piece 7a's live tags (`simulated` or `typed`) never overwrite the real ones, as plan 1.9 requires.
- The evidence is a message id. The text stays in the snapshot, is read when `state.json` is built, is shown in the page only, and is never sent back to the model.
- `tag_proposals`: a new tag for one lead, `proposed` until `tags --accept KEY` (the tag joins `tags.yaml` and that lead) or `tags --decline KEY`.

## The page

The drawer's facts block has a new row, "Lead tags": "Not tagged yet"; or "No signal" with why; or one chip per tag with "high confidence · real". A click on a tag opens the message behind it, with who wrote it, when, and "real". The server masks phones and emails in that text and replaces the lead's last name with `[name]`.

Checked in the browser with `serve --no-rebuild` on port 8777 and two temporary rows of origin `typed` on two task leads: the chip, the confidence and origin, the evidence line and the "No signal" line all drew; no script error. The rows were deleted afterwards.

## Checked, and not checked

Checked: the 206 tests; the two dry runs above on the real snapshot; the drawer in the browser; with no key and no list, `tags` prints zero counts, `tags --propose` says it waits for the key, and `tags --run` says there is no list yet; none of them calls anything.

Not checked, because no key exists: a live call of either kind, the quality of the proposed list and of the tags, what the calls cost, whether 5 minutes of prompt caching covers a 242-call run. The review file was produced only in a test, never on real tags.

State afterwards: the ledger holds the same 16 drafts, no actions, no model calls, no tokens, no tags. It is now at schema version 5 (two empty tables were added). `state.json` and `leads.json` were rewritten by code, with the same content plus the empty tag fields. No `tags.yaml` exists. No key file exists. `shops/liberty-dog-spa/memory/` was not touched. The server on port 8777 was stopped; the `serve` on port 8775 from another session was left alone and still runs the older code. A launch entry added to `../.claude/launch.json` for the check was removed again.

One thing done against the brief: the first two code edits (`core/ledger.py`, `core/tools.py`) were made by one script of exact, asserted replacements instead of ordinary edits. The result was checked with `git diff`; everything after that was an ordinary edit.

## First live run (2026-12-22, after the user saved a key)

This replaces "no live call was made" above for the tag list; the tagger has still not run live.

`.venv/bin/python -m runtime tags --propose`, once: 200 threads, 5 calls on `claude-opus-5-6` (4 batches and the merge), all 5 used, 0 refused by the outgoing check, 0 tags dropped as sensitive or unusable. 25 tags were written to `shops/liberty-dog-spa/tags.yaml` with `approved: false`. Tokens: 65,756 input, 11,532 output, 2,496 read from the prompt cache, 1,644 written to it; about $0.50 at the list prices ($4 input, $20 output, $0.20 cache read, $5 cache write per million tokens).

Two things the user should look at when editing the list. The two most frequent tags describe answers to the shop's automatic messages (confirming a reminder, rating a visit), which say little about a new lead. And 25 is the cap, so some tags were seen in only 2 or 3 threads.

`tags --approve` and `tags --run` were not run: the user edits and approves the list first. `tags --run` will make up to 242 calls on `claude-haiku-5-5` ($0.10 input, $0.50 output per million tokens for prompts up to 100,000 tokens); its cost is not measured yet. The ledger is now at schema version 6 (`model_calls.cache_write_tokens`).

## Decisions taken by default

| Point | Now | To change it |
|---|---|---|
| Where the list lives | `shops/<shop>/tags.yaml`, as plan 1.11 names it. The user approves by `tags --approve` or by setting `approved: true` | |
| Batches for the tag list | 4 calls of 50 threads and 1 merge call, to keep each request small | `BATCH` in `core/tags.py`; 200 gives one call and no merge |
| The sample | Fixed seed, so the same 200 threads on every run of one snapshot | `SEED` |
| Which leads get a call | A lead with at least one message a person wrote (the customer or the staff). 149 of the 242 wrote themselves; 93 only got a typed text from the staff | `lead_job` in `core/tags.py`; to call only for leads who wrote, skip when no message is `inbound` |
| A lead's thread | Its own messages from five minutes before it was created, as `core/leads.py` counts them. A merged record's messages are not followed | `lead_job` |
| Staff names | Scrubbed to `[staff]`, so "asks for one groomer" shows as a request for `[staff]` | `staff_names` |
| Accepting a new tag | By command (`tags --accept KEY`), not in the page | A page endpoint, with the proposals of piece 8 |
| The review of 30 | A local file with a tally in the browser; the answers are not saved | Record them in the ledger if the review should gate anything |
| Nothing uses the tags yet | They are shown, not acted on. Piece 7a gives them to the reply call | |

## For piece 7a (live tags)

- After each customer message call the tagger again with the conversation's messages and write with `led.set_tags(cid, tags, origin=<the conversation's origin>)`. Real rows stay.
- `get_lead_card` does not carry tags yet. Add them there for the reply call (plan 1.5), labels only: the evidence must not go to the model.
- Simulated and typed messages are not customer data, but they pass the same `render` and scrub; the plan allows them in the tagger call whatever `use_message_text` says, so that call must not stop on `_need_messages` when it carries no real message.
- `model_calls.outcome` has no value of its own for tags: a used answer is logged as `written`.

## Docs

Updated for this piece: `README.md`, `INDEX.md` (a row for this note, and a row for `docs/feature-list.md`), `docs/plan.md` (rows 4, 5 and 6 of section 4 marked built), `web/live-agent-notes.md`, `CLAUDE.md` (the `tags` command, `tags.py` and `tags.yaml` in the layout, the review file under `data/`), and the Chinese twins of the first four. New: this note and its twin.
