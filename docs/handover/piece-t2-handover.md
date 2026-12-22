# Piece T2 hand-over: specifics on a tag, one status per customer, the new tags.yaml (2026-12-22)

Read this when you change a tag's specifics, the customer status and its complaint flag, the `statuses`, `needs`, `action` or `rule` fields of `tags.yaml`, or the status row of the lead drawer (piece T2), or when you start piece T3, which makes the agent act on tags and statuses.

Built against `docs/tag-change-plan.md` sections 3 (change A), 4 (change B, the data half only), 8 (change G, the file format only), 10, 11 and 12. **No rule was built: nothing acts on a tag, a specific or a status yet.** The reply call and the writer of timed messages receive what they received before. Nobody is contacted, nothing is written to MoeGo, Redshift was not touched. Counts only below. Chinese twin: `piece-t2-handover.zh.md` (for the user only).

## What the user does

1. Restart `serve` (Ctrl+C, then `.venv/bin/python -m runtime serve`): a server started before this piece runs the old code.
2. **Review 30**: open `data/liberty-dog-spa/tags-review.html` in a browser. It was written again after the run: 30 leads (24 with tags, 6 where the model found none), each with its tags, the specifics in italics, the status with its date and the complaint flag, and the message behind each. Local only; it holds real messages.
3. In the page, open a lead's drawer: the row "Status" above "Lead tags", and the specifics on a tag's chip.
4. `.venv/bin/python -m runtime tags` for the counts; `.venv/bin/python -m runtime leads --signals` for the tag rows of the history table.
5. Read `shops/liberty-dog-spa/tags.yaml`: the 15 `action` lines and the 4 `rule` lines are the proposal of change plan section 8, copied in. Edit them before piece T3 uses them.

## What was built

| Part | Where | Note |
|---|---|---|
| Specifics | `core/tags.py`: `tag_schema`, `read_answer`, `clean_detail`, `specifics_missing`, `specifics_text` | A `needs: times` tag keeps `days` and `part_of_day`; a `needs: note` tag keeps `detail`; any other tag keeps nothing, whatever the model sent |
| Status | `core/tags.py`: `read_status`; `core/guardrails.py`: `mentions_complaint` | One status and the complaint flag from the same tagger answer |
| Ledger | `core/ledger.py` | Schema version 9. `lead_tags` gained `days`, `part_of_day`, `detail` (added to an older file on open). New tables `lead_status`, `lead_status_history`. Methods `statuses`, `lead_status`, `set_lead_status`, `clear_lead_status`, `status_history`; function `status_in_force`. `reset_simulated` removes a conversation's status and never a real one |
| List file | `core/tags.py`: `load_list`, `save_list`, `clean_statuses`, `needs_of` | `statuses`, and per tag `needs`, `action`, `rule` (`NEEDS`, `RULES`) |
| Run | `core/tags.py`: `run`, `lead_job`, `summary`, `status` | `tags --run` stores specifics and the status; `tags` prints leads per status and, per tag, with and without specifics, its rule, and "no action" |
| Live tags | `core/conversation.py`: `live_tags` | The same answer sets the conversation's specifics and status, with the conversation's origin. A failed call writes nothing, so the last status stays |
| History table | `core/leads.py`: `signals(data, tagged)`; `core/tags.py`: `signal_times` | One row per tag and per status, counted only when the message behind it is older than the booking |
| Page data | `core/state.py`; `core/tags.py`: `page_tags`, `page_status` | `leads[].tags[]` with specifics; `leads[].status`; counts in top-level `tags` |
| Clear | `core/serve.py`: `POST /api/leads/<id>/clear-status`; `core/tags.py`: `clear_status` | The user's own action on a local row. Same host and origin checks as every write |
| Page | `web/index.html`: `liveTagsHtml`, `liveStatusHtml` | Search `piece T2`. Details: `web/live-agent-notes.md` |
| Review file | `core/tags.py`: `review` | Specifics and status added |
| Tests | `tests/test_tag_specifics.py` (new, 21); one assertion changed in `tests/test_leads.py` | 307 tests pass (286 before). Every name and message in them is invented |

## The tagger call (plan section 2)

What goes in did not gain a kind of data: the lead card as a token, the scrubbed and cleaned messages, the tag list (now with a mark `[needs times]` or `[needs a note]` on the tags that need specifics) and the five statuses with the shop's descriptions. Same model (`claude-haiku-5-5`), same outgoing check, same log.

What comes back:

| Field | Meaning |
|---|---|
| `tags[]`: `tag`, `confidence`, `evidence` | As before |
| `tags[]`: `days`, `part_of_day`, `detail` | Required fields of the schema; empty for a tag that needs none |
| `status` | Required, one of satisfied, neutral, confused, unhappy, angry: the schema allows exactly one |
| `status_evidence` | The id of the customer message that shows it |
| `open_complaint` | Yes or no |
| `new_tags` | As before |

`docs/plan.md` section 2 was updated for the tagger row only, with a paragraph on the answer. The reply row and the writer row are piece T3's to edit.

## What code checks

| Check | On failure |
|---|---|
| `detail`: no `@` or email, no phone, no run of seven or more digits, no name the outgoing check looks for, no placeholder (`[` `]` `{` `}`), no sensitive word (`tags._SENSITIVE`) | The `detail` is dropped. The tag stays, shown as "specifics missing" |
| `detail` longer than 80 characters | Cut to 80, after the checks ran on the whole phrase |
| `days` are `mon` to `sun`; `part_of_day` is morning, afternoon, evening or any | Anything else is left out |
| A `needs: times` tag with no day and no part of the day (or "any") | Kept, "specifics missing". A part of the day alone ("evenings") counts as a specific: no day means any day |
| The status is one of the five | No status is written; the last one stays |
| The customer wrote at least one of the shown messages | If not, no status row: the status is unknown, whatever the model answered |
| `status_evidence` is a customer message that was shown | The newest customer message is used |
| A complaint word in any shown customer message (`guardrails.mentions_complaint`: refund, money back, complaint, bad review, chargeback, unacceptable and the like) | The flag is set even when the model said no. The scan never removes a flag |

## The rows

`lead_tags`: as in piece 6, plus `days` ("sat,sun"), `part_of_day`, `detail`.

`lead_status`: `customer_id`, `origin`, `status`, `open_complaint`, `complaint_source` (model, words, both), `evidence_message_id` (a snapshot message, real rows), `note` ("conversation message <id>", conversation rows), `last_message_id` (the newest customer message read), `since` (when the message behind it was written), `set_at`, `cleared_at`. Key: customer and origin.

- No row means unknown.
- At most one real row and one conversation row per customer: `simulated` and `typed` are one side, and a new conversation status replaces either.
- `ledger.status_in_force(rows)` picks the conversation row when there is one, else the real one. It returns a cleared row too: check `cleared_at`, and treat cleared as unknown.
- A replaced row goes to `lead_status_history` with `replaced_at`.
- `since`: the date of the message behind the status. In a conversation, when the next message leaves status and flag unchanged, the earlier `since` is kept, so "unhappy since" does not move.
- Clearing marks the customer's rows; nothing is deleted. `set_lead_status` returns False and changes nothing when the row is cleared and `last_message_id` is the same: the same messages do not bring a cleared status back. A newer customer message does.

## tags.yaml: exactly what changed

Migrated by hand, with ordinary edits. `approved` stays `true`; `proposed_on` and `threads_read` are unchanged.

| Change | Detail |
|---|---|
| Header comment | Six lines added that explain `statuses`, `needs`, `action`, `rule` |
| New section `statuses:` | The five entries moved out of `tags:`. Keys changed from `status_satisfied`, ... to `satisfied`, `neutral`, `confused`, `unhappy`, `angry`. Labels and descriptions are word for word the user's, "Status, pick one only." included |
| The 18 tags | All kept, in the same order, with the same key, label, description and `threads`. Nothing dropped, merged or reworded |
| `needs` added to each tag | `times` for `limited_times`; `note` for `special_requests` and `states_services_wanted`; `none` for the other 15 |
| `action` added to 15 tags | The proposals of change plan section 8, one or two sentences each. None on `replies_fast`, `praises_service`, `changes_bookings` |
| `rule` added to 4 tags | `complained_before`: `hand_off`; `asked_not_to_contact`: `confirm_stop`; `not_booking_now`: `no_nudge`; `limited_times`: `prefer_slots` |

A command that rewrites the file (`tags --approve`, `tags --accept`) keeps all of these fields. `tags --propose --again` would replace the tags with a new list and keep the statuses; do not run it.

## The live run (2026-12-22)

| Step | Result |
|---|---|
| `tags --run --again --dry-run` | 581 leads, 339 "no signal" with no call, 242 calls, 0 refused by the outgoing check, largest request 10,381 characters, 149 calls for a lead whose customer wrote |
| `tags --run --again --limit 3` | A first trial of 3 calls, to see that the API takes the new answer format. 3 used |
| `tags --run --again` | 242 calls, all used: 0 failed, 0 invalid, 0 refused. 67 leads tagged, 175 where the model found none, 149 statuses set. 0 details dropped, 0 specifics missing, 0 new tags proposed |
| Model log, the 245 calls | `claude-haiku-5-5`: 65,580 input, 42,071 output, 737,856 cache-read, 3,024 cache-write tokens. About $0.04 at the list prices ($0.10 input, $0.50 output, $0.01 cache read, $0.125 cache write per million tokens). No call on `claude-opus-5-6` |
| `tags --review` | File written: 30 leads, 24 with tags, 6 where the model found none |

Leads by status: satisfied 15, neutral 131, confused 2, unhappy 1, angry 0, unknown 432 (339 with no usable message, 93 where only the staff wrote). Open complaints: 0, from the model or from the word scan.

Tags: 97 on 67 leads. With specifics: 9 (`limited_times` on 4 leads, each with days or a part of the day; `states_services_wanted` on 5, each with a detail). `special_requests`: 0 leads. Most frequent: `replies_fast` 17, `changes_bookings` 16, `asked_not_to_contact` 13, `books_by_text` 11, `open_to_phone_calls` 9. `complained_before`, `special_requests`, `books_online`: 0.

Tag rows replaced: before the run 360 real rows on 359 leads; after it 611 real rows on all 581 leads (514 "no signal", 97 tags).

`leads --signals` now prints 11 tag rows and 4 status rows over the 301 followable leads. Every tag group is under 30 leads. Status before booking: neutral 30 leads (7 booked, 23%), satisfied 5, confused 2, unknown 264 (59 booked, 22%). As the change plan said, this settles no weight.

## Checked, and not checked

Checked: the 307 tests; the dry run and the run above; `tags`, `leads --signals`, `tags --review` on the real ledger; in the browser (a second `serve --no-rebuild` on port 8777, stopped afterwards) the "Status" row of a real lead drew with its chip, date, origin and the Clear button, with no script error.

Not checked: the specifics chip in the browser on real data (none of the 45 leads the page lists carries a tag with specifics; the page data is covered by a test); the Clear button on the real ledger (not pressed, because it would change the user's data; the endpoint is covered by a test); a live conversation with the new answer format (no `simulate` run was made; `live_tags` is covered by a test with the stand-in model). The quality of the specifics and statuses is the user's review of 30.

## State afterwards

- Ledger (`data/liberty-dog-spa/state.sqlite`): schema version 9. Real tag rows replaced as above; 149 status rows and 1 history row (the trial of 3 set one status that the full run replaced); 245 new rows in the model log. Untouched: the 14 drafts and 2 approved messages, the user's 2 actions, tag proposals (none), lead tokens.
- `state.json`, `leads.json` and `tags-review.html` under `data/` were rewritten by code.
- `shops/liberty-dog-spa/tags.yaml` migrated as above. `shops/liberty-dog-spa/memory/feedback.jsonl` not touched.
- The `serve` on port 8775 was left running; it runs the old code until restarted.
- A launch entry added to `../.claude/launch.json` for the browser check was removed again.
- One slip, undone: before the run a copy of `state.sqlite` was made in the session's temporary folder as a safety copy, against the rule that `data/` is not copied elsewhere. It was deleted a minute later, before the run; nothing was read from it and it went nowhere else.

## Decisions taken by default

| Point | Now | To change it |
|---|---|---|
| Actions and rules in `tags.yaml` | The table of change plan section 8, copied in; read by no code until T3 | Edit the file |
| Status keys | `satisfied` and so on, without the `status_` prefix; the user's labels and descriptions kept word for word | `statuses:` in the file (the keys are fixed in `ledger.LEAD_STATUSES`) |
| Unknown | No row, not a stored value | `read_status` |
| A times tag with a part of the day and no day | Has its specifics: no day means any day | `specifics_missing` |
| A `detail` with a placeholder such as `{pet_name}` | Dropped, stricter than the plan's list: a placeholder stands for a name, a phone or an email | `clean_detail` |
| The complaint words | A short list in `guardrails._COMPLAINT` | Edit the pattern; T3 may want the shop to add words in `rules.yaml` |
| The scan reads | Every customer message shown to the tagger (up to the newest 40 written messages since the lead was created), so an old complaint counts until the user clears it | `lead_job` |
| "Complained before" | Still an ordinary tag. It is not tied to the complaint flag yet: T3 does that with its `hand_off` rule | |
| Clearing a status | Built now, as a button in the drawer, because the user decided a status can be cleared. Setting or correcting one by hand is still later (after piece 8) | `liveStatusHtml`, `clear_lead_status` |
| A cleared status | Stays cleared until a newer customer message is read; clearing covers the real and the conversation row together | `set_lead_status` |
| `since` | The date of the message behind the status, not the day the tagger ran | `run`, `live_tags` |
| History table | One row per tag on the list that at least one followable lead has, not only the four signals section 9.2 names: no tag key of one shop is written into code | `signals` in `core/leads.py` |
| Leads where only the staff wrote (93) | Still one call each, for the tags; the status the model returns is ignored | `lead_job` in `core/tags.py` |
| The cut to 300 characters, and the groomer's name masked as `[staff]` | Unchanged | |
| A trial of 3 calls before the full run | Done once, 3 extra calls | |

## For piece T3

- The status in force for a lead: `led.lead_status(cid)`. Treat `None` and a row with `cleared_at` as unknown. The complaint flag is `open_complaint` on the same row.
- A tag's action and rule: `tags.load_list(shop)["tags"]`, fields `action` and `rule`; `rule` is already limited to `tags.RULES`. A tag's specifics are on its `lead_tags` row; `tags.specifics_text(row)` gives the words.
- `conversation.tag_labels` still gives the reply call labels only. T3 adds specifics, actions and the status there and in `core/writer.py`, and edits the two rows of `docs/plan.md` section 2 with the user's approval quoted from change plan section 10. With `use_message_text` off no `detail` may be sent to any call.
- `asked_not_to_contact` is on 13 leads: with the `confirm_stop` rule each becomes a "Needs you" item.
- The status rules belong in `core/guardrails.py`; `mentions_complaint` is already there.
- The comment at the top of `tags.yaml` (written by `save_list`) says actions and rules are not used yet. Change it when they are.

## Docs

Updated for this piece: `README.md`, `INDEX.md`, `CLAUDE.md` (three layout lines: `ledger.py`, `tags.py`, `tags.yaml`), `docs/plan.md` (1.9, the tagger row and a paragraph in section 2, the T2 row in section 4), `docs/tag-change-plan.md` (T2 marked built, the cost of the re-run), `web/live-agent-notes.md`, and the Chinese twins of all but `CLAUDE.md`. New: this note and its twin. Not updated: `knowledge/README.md` (no loading table changed) and `docs/plan.md` 1.3, 1.5 and 1.7 (they describe behaviour that T3 builds).
