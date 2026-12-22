# Piece T1 hand-over: text cleaning, the channel table, the history table (2026-12-22)

Read this when you change how message text is cleaned before tagging, the channel table (`leads --monitor --by-source`) or the history table (`leads --signals`) (piece T1), or when you start piece T2, which tags the leads again, or piece T4, which sets the priority rules from the history table.

Built against `docs/tag-change-plan.md` sections 5 (change C), 7 (change F), 9.1 (the history part of change H) and 11. **No model call was made and none was changed; no rule changed.** Nobody is contacted, nothing is written to MoeGo, Redshift was not touched. Counts only below. Chinese twin: `piece-t1-handover.zh.md` (for the user only).

## What the user does

1. Restart `serve` (Ctrl+C, then `.venv/bin/python -m runtime serve`): a server started before this piece runs the old code and its `state.json` has no channel table, so the page shows none until the restart.
2. `.venv/bin/python -m runtime leads --monitor --by-source`: the channel table. The same first table is in the page, on Autopilot, under the task's numbers.
3. `.venv/bin/python -m runtime leads --signals`: the history table.
4. Nothing to run for the cleaning: it applies on the next `tags --run` (piece T2 runs it with `--again`).

## Commands (from growth-agent-runtime/)

| Command | Does |
|---|---|
| `leads --monitor --by-source` | Prints the channel table and the web-source table instead of the monitor's own tables. Writes `leads.json` as `--monitor` does. `leads --by-source` alone does the same |
| `leads --signals` | Prints the history table. Writes nothing |
| `tags --run --dry-run`, `tags --propose --dry-run` | Now also print "messages cleaned" and "messages empty after cleaning" (messages a person wrote) |

## What was built

| Part | Where | Note |
|---|---|---|
| Cleaning | `core/textclean.py` | `clean_message(text)`; `was_cleaned(original, cleaned)` for the counts. No other module cleans text |
| Where it is applied | `core/tags.py`, `thread` | The one place message text is read for a request, so the tag list call, the tagger and `conversation.real_history` (the reply call's real past messages) all get it. Also `page_tags`, so the page and the review file show the cleaned message behind a tag |
| Channel table | `core/leads.py`: `channel_table`, `followable`, `_print_channels` | In `leads.json` as `funnel.channels` and `funnel.web_sources`; in `state.json` as `funnel.channels` |
| History table | `core/leads.py`: `signals`, `_print_signals`, `print_signals` | Computed from the lead rows of `build`; not stored |
| New lead fields | `core/leads.py`, `build` | `booked_at`, `web_source`, `has_booking_request`, `pets_at_creation`, `weight_at_creation`, `inbound_at`, `staff_text_at`, `first_recovery_text_at`, `call_at`. Times and counts only |
| Command | `runtime/cli.py`, `_add_leads` | Flags `--by-source` and `--signals` |
| Page | `web/index.html`: `liveChannelsHtml`, called by `renderNums` | Search `piece T1`. Details: `web/live-agent-notes.md` |
| Tests | `tests/test_textclean.py` (new, 9), `tests/test_leads.py` (class `History`, 7), `tests/test_tags.py` (class `Cleaned`, 3) | 286 tests pass (267 before). Every email and message in them is invented |

## Cleaning: the rules

In this order. Cleaning comes before the mask and before the cut to 300 characters.

| Step | Rule |
|---|---|
| Web code | Only when the text holds a known tag. `style`, `script`, `head`, `title` blocks and comments are dropped whole. Everything from a `blockquote` or a mail program's quote block (`gmail_quote` and similar) on is dropped. Line-ending tags become a line break; every other tag is removed |
| Entities | `&nbsp;`, `&amp;` and the like become characters |
| Quoted old email | Everything from the first marker on is dropped: "On <date> ... wrote:", "-----Original Message-----", "Begin forwarded message:", a run of From / Sent or Date / To or Subject, a line that starts with `>` |
| Link targets | `<https://...>`, `<mailto:...>`, `<tel:...>` written out by a mail program are removed |
| Signature | "Sent from my iPhone" and the like, "Get Outlook for iOS", and a whole line "Sent from / via / with ..." |
| Space | Runs of spaces become one, runs of blank lines one line break |
| Empty | `thread` leaves the message out. A lead whose only messages become empty gets "no signal", note `no messages` |

One finding shaped the rules: **the snapshot holds an email as one long line**, with no line breaks (0 of the 447 emails customers sent have one). So a quote marker is looked for anywhere in the text, not only at the start of a line. To keep a customer's own sentence ("On Tuesday I wrote: ...") from being cut, "On ... wrote:" counts only when a year or a clock time stands between the two words, and "On" must be followed by a weekday, a month or a digit.

Effect on the current snapshot, customer messages only:

| | Before | After |
|---|---|---|
| Emails customers sent | 447 | 447 |
| Changed by cleaning | | 407 |
| Empty after cleaning | | 2 |
| Longer than 300 characters | 413 | 16 |
| Longer than 500 characters | | 9 |
| Texts changed by cleaning (28,229 texts) | | 0 |

After cleaning no customer message holds a tag, an entity, "wrote:" or a From/Sent header; 8 still hold an address in angle brackets, which the mask replaces as before.

## Dry runs, before and after

| | Before | After |
|---|---|---|
| `tags --run --dry-run --again`: leads / "no signal" with no call / calls | 581 / 339 / 242 | 581 / 339 / 242 |
| The same without `--again` (359 leads already hold tag rows): calls | 222 | 222 |
| Refused by the outgoing check | 0 | 0 |
| Largest tagger request | 8,707 characters | 8,707 characters |
| Messages cleaned / empty, lead threads | not printed | 3 / 0 |
| `tags --propose --dry-run`: threads / requests | 200 / 4 | 200 / 4 |
| Largest tag-list request | 47,604 characters | 47,451 characters |
| Messages cleaned / empty, sampled threads | not printed | 12 / 0 |

Among leads the change is small, as the change plan said: 3 messages. The tag-list requests shrink little because each message was already cut to 300 characters; what changes is which 300 characters the model sees: the customer's words instead of the start of the web code.

## The channel table

Definitions are the ones at the top of `core/leads.py`; none is new. "Booked" here is a real appointment (`booked_at` is set), never a simulated or typed booking laid over a lead.

| Column | Meaning |
|---|---|
| leads, booked, not booked | As in the funnel |
| rate | Booked / leads, only for 20 leads or more (`MIN_RATE_LEADS`) |
| after 1h | Leads with no appointment record one hour after the lead record (`followable`), and how many of them booked later |
| over 30d | Leads created more than 30 days before the snapshot, and how many booked |
| shop texted, customer wrote | Leads with at least one text the staff typed; with at least one message from the customer |

As printed on the current snapshot (rate columns left empty under 20 leads):

| Source | Leads | Booked | Rate | Not booked | After 1h | Booked later | Rate | Over 30d | Booked | Rate | Shop texted | Customer wrote |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Online booking | 484 | 300 | 62% | 184 | 231 | 47 | 20% | 398 | 250 | 63% | 108 | 118 |
| Intake form | 94 | 46 | 49% | 48 | 67 | 19 | 28% | 59 | 25 | 42% | 53 | 30 |
| Call | 2 | 0 | | 2 | 2 | 0 | | 2 | 0 | | 0 | 0 |
| Text | 1 | 0 | | 1 | 1 | 0 | | 1 | 0 | | 0 | 1 |
| All | 581 | 346 | 60% | 235 | 301 | 66 | 22% | 460 | 275 | 60% | 161 | 149 |

The totals equal the funnel's 581 / 346 / 235 and the change plan's table.

By web source (`lead_attribution.source_group`), known for 90 of the 581 leads only: it was recorded from July to early September 2026.

| Web source | Leads | Booked | Rate | After 1h | Booked later | Rate |
|---|---|---|---|---|---|---|
| Referral (a link from another site) | 52 | 32 | 62% | 33 | 13 | 39% |
| Search | 17 | 10 | | 9 | 2 | |
| Direct | 16 | 10 | | 9 | 3 | |
| Paid ad | 5 | 2 | | 4 | 1 | |
| Unknown | 491 | 292 | 60% | 246 | 47 | 19% |

## The history table

Base: the 301 leads with no appointment one hour after the record was created; 66 booked later (22%). The time of booking is when the lead's first appointment record was created. A signal counts only if it happened before that time. A rate is printed for 20 leads or more; a group under 30 (`TRUST_LEADS`) is marked "small".

Every count equals the table in change plan 9.1, with one exception: weekday / weekend is 206 / 95 here against 205 / 96 in the plan. The code uses the shop's time zone for the day of the week; the plan's figure was most likely counted in UTC. Booked counts are the same (46 / 20).

| Signal | Group | Leads | Booked later | Rate |
|---|---|---|---|---|
| Looks like a signal, is not | a booking request on file | 35 | 35 | 100% |
| | an abandoned-booking step on file | 116 | 0 | 0% |
| | neither | 150 | 31 | 21% |
| Age: still not booked at... (share that book in the next 30 days) | 1 hour | 240 | 47 | 20% |
| | 1 day | 215 | 24 | 11% |
| | 3 days | 200 | 17 | 8% |
| | 7 days | 184 | 9 | 5% |
| | 14 days | 164 | 6 | 4% |
| | 30 days | 132 | 3 | 2% |
| A pet on file when the record was created | none / one / two or more | 104 / 180 / 17 | 10 / 50 / 6 | 10% / 28% / small |
| A weight on file when the record was created | no / yes | 168 / 133 | 27 / 39 | 16% / 29% |
| Source | online booking / intake form / call, text | 231 / 67 / 3 | 47 / 19 / 0 | 20% / 28% / small |
| The customer wrote before booking | no / yes | 264 / 37 | 59 / 7 | 22% / 19% |
| | one message / two or more | 29 / 8 | 4 / 3 | 14% (small) / small |
| The staff texted before booking | no / yes | 194 / 107 | 50 / 16 | 26% / 15% |
| | first text within a day / in 1 to 3 days / later | 50 / 30 / 27 | 6 / 6 / 4 | 12% / 20% / 15% (small) |
| The automatic recovery text went out | no / yes | 160 / 141 | 34 / 32 | 21% / 23% |
| Consent for texts, as recorded now (not usable) | none / explicit | 210 / 91 | 36 / 30 | 17% / 33% |
| Created on | a weekday / a weekend | 206 / 95 | 46 / 20 | 22% / 21% |
| A call before booking | yes | 4 | 2 | small |

Also printed: the time from lead record to first appointment (258 within 10 minutes, 22 in 10 minutes to 1 hour, 30 in 1 hour to 1 day, 19 in 1 to 7 days, 9 in 7 to 30 days, 8 after 30 days, 235 never), and that of the 7 leads that wrote and then booked, 5 booked within 3 days of their last message.

How three of the definitions were fixed, each chosen because it reproduces the plan's counts:

- "On file when the record was created" = the pet row was created within one hour of the lead record.
- The age rows use only leads old enough for the following 30 days to be inside the snapshot, so the group shrinks from 301 to 240 at one hour.
- A lead with both a booking request and an abandoned-booking step counts under the request.

In 74 of the 346 booked leads the first appointment record is older than the lead record (the appointment was made first, or on a merged record). They count as booked within 10 minutes.

## Checked, and not checked

Checked: the 286 tests; both commands on the real snapshot against the change plan's numbers; both dry runs before and after; the table in the browser (a second `serve --no-rebuild` on port 8777, stopped afterwards; no script error).

Not checked: a live tagger run on cleaned text (piece T2 does it); the cleaned emails were not read one by one, only counted, so a rare email layout may still leave quoted text or lose a line. The review of 30 after T2 is where that would show.

State afterwards: `data/liberty-dog-spa/leads.json` and `state.json` were rewritten by code with the new fields. The ledger was not written to: same drafts, actions, tag rows and model log. `tags.yaml` and `shops/liberty-dog-spa/memory/` were not touched. The `serve` on port 8775 was left running; it still runs the old code. A launch entry added to `../.claude/launch.json` for the browser check was removed again.

## Decisions taken by default

| Point | Now | To change it |
|---|---|---|
| The cut to 300 characters | Kept. The change plan's open question (raise to 500 for customer messages) is the user's; after cleaning 16 emails are longer than 300 and 9 longer than 500 | `MAX_CHARS` in `core/tags.py` |
| Propose the tag list again | Not done, as the plan recommends | `tags --propose --again` (5 calls) |
| Automatic messages | Cleaned too, but not counted in "messages cleaned" | `thread` in `core/tags.py` |
| Rate under 20 leads | Not shown, in both tables. The plan's 9.1 table shows 35% for a group of 17; the command shows the counts and "small" | `MIN_RATE_LEADS` in `core/leads.py` |
| Where the table is in the page | Under the task's numbers on Autopilot. The web-source table and the history table are in the command line only | `renderNums`, `liveChannelsHtml` |
| Web source names | `referral` is printed as "referral (a link from another site)"; the plan calls it "the shop's own site", which the data does not say | `WEB_SOURCES` in `core/leads.py` |
| `get_lead_funnel` | Not built: the Ask panel's tool comes with piece 8 and reads `funnel.channels` | |

## For the next pieces

- **T2** runs `tags --run --again` on cleaned text. The tag rows of 9.2 (price, time, service, attitude, several dogs) go into `signals` in `core/leads.py`: a tag counts only when the message behind it is older than `booked_at`, which the evidence id gives. `signals` already lists them under `needs_tags`.
- **T4** reads the weights from `signals`. The age steps are `AGE_STEPS`.
- The abandoned-booking finding (116 leads, 0 booked) is still to confirm with engineering.

## Docs

Updated for this piece: `README.md`, `INDEX.md`, `CLAUDE.md` (the two flags, `textclean.py` in the layout), `docs/plan.md` (1.9, section 3, section 4), `docs/tag-change-plan.md` (T1 marked built), `web/live-agent-notes.md`, and the Chinese twins of all but `CLAUDE.md`. New: this note and its twin. Not updated: `docs/plan.md` 1.5 (`get_lead_funnel` is piece 8's) and `knowledge/README.md` (no loading table changed).
