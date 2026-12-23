# Piece T4 hand-over: lead priority (2026-12-22)

Read this when you change how leads are ranked: the bands, the `priority:` section of `rules.yaml`, the reason line, which leads stay outside the ranking, the working order of `plan` and `write`, or the band in the page and in the Ask panel (piece T4).

Built against `docs/tag-change-plan.md` sections 9 (change H), 11 and 12. **No model is called by this piece.** One existing call reads more text: the Ask panel's tool `list_open_leads` now returns the band and the reason, and one sentence of its instructions changed (see "The Ask panel" below). Nobody is contacted, nothing is written to MoeGo, Redshift was not touched. Counts only below. Chinese twin: `piece-t4-handover.zh.md` (for the user only).

## What the user does

1. Restart `serve` (Ctrl+C, then `.venv/bin/python -m runtime serve`): a server started before this piece runs the old code. Until then the page may lose the band after an action, because the old server rewrites `state.json` without it.
2. Open Autopilot. The lead list opens sorted by priority: "Needs you" leads first, then High, Medium, Low. Each lead has its band and one line of reason under its name. The box "Lead priority" above the channel table has the counts and the rules.
3. `.venv/bin/python -m runtime leads --priority` prints leads per band and per rule. It writes nothing.
4. Read the section `priority:` in `shops/liberty-dog-spa/rules.yaml`. Every number and tag there is marked DEFAULT: change them there.
5. Read the decisions taken by default at the end of this note and say which to change.

## What was built

| Part | Where | Note |
|---|---|---|
| The mechanism | `core/priority.py` (new): `parse`, `rank`, `excluded`, `evaluate`, `order`, `order_messages`, `summarize`, `rules_view`, `print_bands` | No threshold and no tag key of a shop is in it |
| The rules | `shops/liberty-dog-spa/rules.yaml`, section `priority:` | Three rules for High, three for Medium, the order inside a band. All DEFAULT. Each rule says `backed_by: history` or `judgment` |
| Loading | `core/content.py`: `Content.priority` | A broken section stops the program with the reason, as a broken playbook does |
| The working order | `core/planner.py` (`run`), `core/writer.py` (`run`) | Order only. `plan` prints one new line with the counts per band |
| Page data | `core/state.py`: per lead `priority`; top-level `priority`; the order of `queue` | Details in `web/live-agent-notes.md` |
| Page | `web/index.html`: `livePriChip`, `livePriLine`, `livePriInfo`, `livePriorityHtml`, `livePriPlace`; the sort "Priority" | Search `piece T4` |
| Command | `runtime/cli.py`: `leads --priority`; `leads --monitor` also prints the bands | Counts only |
| Ask panel | `core/ask.py`: `list_open_leads`, one sentence of `TASK` | See below |
| A public name | `core/handling.py`: `times_words` | A tag row's days and part of the day in words |
| Tests | `tests/test_priority.py` (new, 35); one assertion changed in `tests/test_ask.py` | 418 tests pass (383 before). Every name and note in them is invented |

## The rules

The first rule that fits decides, High before Medium. A lead no rule fits is Low. As the shop's file states them now:

| Band | Rule id | Condition | Backed by |
|---|---|---|---|
| High | `new_lead` | The lead is at most 1 day old | History: 20% |
| High | `wrote_recently` | The customer wrote in the last 3 days | The user's judgment; history too thin |
| High | `asked_recently` | A tag "asks about price", "limited times" or "states services wanted" whose message is at most 7 days old | The user's judgment; to be measured |
| Medium | `recent_lead` | The lead is at most 7 days old | History: 5% to 11% |
| Medium | `pet_and_weight` | A pet with a weight is on file and the lead is at most 30 days old | History: 29% against 16% |
| Medium | `wrote_this_month` | The customer wrote in the last 30 days | The user's judgment |
| Low | `rest` | No rule above fits | History: 4% and under |

**Only the lead-age rules and the pet-and-weight rule are backed by this shop's history. The rest is the user's judgment, not measured** (the user's answer 8, change plan section 12). The file, the command, the page and the Ask panel's tool all say so.

A rule in the file is an `id`, `backed_by`, and one or more conditions that must all hold: `lead_age_days`, `wrote_within_days`, `tags` with `tag_within_days`, `pet_with_weight: true`. A rule can be added, removed or reordered in the file without touching code.

Inside a band (`within_band` in the file): a status in `status_first` (satisfied) comes first and one in `status_last` (unhappy) last; then leads carrying a tag in `value_tags` (several dogs, a named service); then the newest signal first (the lead record, the customer's last message, or the message behind a counted tag). The band is the first part of the sort key, so these never move a lead across bands.

## Outside the ranking

`priority.excluded` is asked before `rank`, and it asks `core/guardrails.py` only (`check_lead`, `hand_off_reason`) plus the unanswered stop tag of `handling`. `rank` is never called for these leads, so no rule in a file can rank them back in; a test runs them through a rules file that makes every lead High.

| Case | What the lead gets |
|---|---|
| On the suppression list while still open (a stop the user confirmed) | `excluded: opted_out`. Not ranked |
| A "do not contact" tag the user has not answered | `excluded: stop_unconfirmed`. Listed first in the page, marked "Needs you" |
| Angry, an open complaint, a tag with the rule `hand_off` | `excluded: status_angry`, `open_complaint` or `tag_hand_off`. Listed first, marked "Needs you" |
| Closed (opted out by a STOP word, declined, handed off, booked) | No priority at all: the lead is not open |
| Unhappy | Ranked, last in its band. The status guardrail still blocks its nudges |
| No consent | Ranked. The consent guardrail still blocks its draft |

## The reason line

Built by `priority._reason` from the rule that matched and the lead's own facts. No model writes it. It holds ages, a tag's label from `tags.yaml` and the tag's fixed fields (days, part of the day). It never holds message text or a tag's free note (`detail`).

| Rule matched by | Line |
|---|---|
| Age, at most a day | "New: came in 5 hours ago" |
| Age | "Came in 3 days ago" |
| The customer wrote | "Wrote yesterday", "Wrote 10 days ago" |
| A tag | "Limited times: Sat, morning (5 days ago)" |
| Pet and weight | "Pet and weight on file, 12 days old" |
| No rule | "Came in 20 days ago, has not written", "Last wrote 35 days ago" |

## Real and simulated

`priority` on a lead is computed from real rows only: the lead record, the snapshot's messages, real tags, the real status, the snapshot's as-of time. The counts in the page, in `leads --priority` and in `plan` are these.

A lead with a simulated or typed conversation also gets `shown`: the band with the conversation's rows and the lead's own clock, marked with its origin. The page shows it first with its origin and the real band beside it. The working order (the list, the queue, `plan`, `write`) follows `shown`, as a lead's state does. A conversation that turns a customer angry takes the lead out of the ranking for as long as the conversation's status stands.

## What the band changes, and what it does not

It changes the order of: the lead list in the page (the sort "Priority", the default), the drafts waiting for approval (`queue` in `state.json`), the leads `plan` goes through, the drafts `write` goes through.

It changes nothing else. `planner.evaluate` does not read it; `priority.order` returns the same decision objects in another order. Tests prove: the decisions (status, step, channel, due time, send time, blocks) are equal under three different rule sets; `apply` queues the same drafts with and without the order; a High lead without consent still gets no draft.

## The Ask panel

`list_open_leads` now lists the leads in working order and gives each one's band and reason, or why it is not ranked; two lines on top give the counts per band and the rules with what backs each. The sentence "There is no priority ranking of leads yet" in `TASK` is replaced by instructions to answer "whom to follow up first" from that order, not to rank, and to say which rules are the owner's judgment. No new kind of data goes to the model: ages, tag labels and fixed fields were already in this tool's text. No live call was made.

## What was run

- Tests: `.venv/bin/python -m unittest discover -s tests` → 418, OK.
- Real data, read-only. `leads --priority`: 43 open leads in the task; ranked 41; High 2, Medium 25, Low 14. Per rule: `new_lead` 2, `wrote_recently` 0, `asked_recently` 0, `recent_lead` 12, `pet_and_weight` 10, `wrote_this_month` 3, `rest` 14. Outside the ranking: 2, both an unanswered "do not contact" tag. No angry lead and no open complaint among the open leads. The 2 leads that opted out by a STOP word are closed and not listed.
- `plan --dry-run` before and after the change: every line equal (45 task leads, would queue 0, 16 waiting, 8 not due, 21 blocked, held by status 2, 0 withdrawn); one new line with the bands. `write --dry-run`: 0 to write. `ask --tools`: 45 lead lines, each with a band or the reason it is not ranked.
- Browser, a second `serve --no-rebuild` on port 8779 against the real ledger, stopped afterwards; nothing was clicked but lead rows. The list of 43 opened sorted "Priority": 2 "Needs you", then 2 High, 25 Medium, 14 Low; each row showed its band and reason; the box "Lead priority" showed the counts and the note on what backs the rules; the drawer's "Priority" row drew for a lead outside the ranking, a High and a Medium lead; no script error. The pane was narrower than a desktop window, so the rows were in the stacked layout.

## State afterwards

- `data/liberty-dog-spa/state.json` was rewritten once by code (`write_state`) so the page had the new fields. The ledger was not written to: same 14 drafts and 2 approved messages, same actions, tags and statuses. `leads.json` was not rewritten.
- `shops/liberty-dog-spa/rules.yaml` gained the `priority:` section. `tags.yaml` and `shops/liberty-dog-spa/memory/` were not touched.
- The `serve` on port 8775 was left running; it runs the old code until restarted.
- A launch entry added to `../.claude/launch.json` for the browser check was removed again.
- Not made by this piece, found in the working tree: an edit to `CLAUDE.md` (a working rule "Ask panel") and edits to `docs/feature-list.md` and its two Chinese files. They were left as they were.

## Decisions taken by default

| Point | Now | To change it |
|---|---|---|
| The rule file's shape | A list of rules per band, each with an id, conditions and `backed_by`; not only four numbers | `priority.parse` |
| "At most 1 day old" | Counted in hours from the lead record to the as-of time (24 hours), not in calendar days. A lead that came in yesterday morning is Medium by noon | `priority._fits` |
| "A pet with a weight is on file" | As the record stands now (`has_pet` and `has_weight`), not as it stood when the record was created, which is what the history table measured | `priority.evaluate` |
| The date of a tag | When the message behind it was written; a tag with no message behind it never makes a lead High | `_recent_tag` |
| The reason line and a tag's note | The fixed fields only (days, part of the day). The free note is left out, though the change plan allows it: it is a model's paraphrase of a message | `priority._reason`, `_tag_facts` |
| Low wording | "Came in N days ago, has not written" instead of the plan's "No reply for 40 days": most Low leads were never written to | `priority._reason` |
| "Value" tags | `books_multiple_dogs` and `states_services_wanted`, of any age | `within_band.value_tags` |
| No `priority:` section | Every ranked lead is Low; nothing fails | `priority.parse` |
| The order during a test conversation | Follows the band with the conversation's rows (`shown`); the real band is shown beside it and the counts stay real | `priority.sort_key` |
| A lead on the suppression list and still open | `opted_out`: not ranked and not marked "Needs you" | `state.page_priority` |
| "Needs you" on top | In the task's lead list, the leads outside the ranking are sorted first with a "Needs you" mark; the Dashboard's "Needs you" list is unchanged | `livePriPlace` |
| The command | A new flag `leads --priority`; `leads --monitor` prints the same block after its tables | `runtime/cli.py` |
| The order of `write` | By the lead's band. `--limit N` therefore takes the N highest | `priority.order_messages` |
| Leads older than 30 days | Not ranked and not shown, as before | `core/leads.py` |
| The abandoned-booking step | Not used for ranking, until engineering confirms what the record means | |

## Known limits

- On this snapshot no open lead matched `wrote_recently` or `asked_recently`: the two High rules that are the user's judgment are tested with invented leads only.
- The two rules about writing cannot be told apart from history: 37 followable leads wrote before booking (change plan 9.1).
- A lead's band is recomputed on every run from the as-of time, so a real band moves only when a new snapshot is pulled.
- The page was checked at the pane's width, not at a full desktop width.

## Docs

Updated for this piece: `README.md`, `INDEX.md`, `CLAUDE.md` (the flag, `priority.py` in the layout, one working rule "Priority"), `docs/plan.md` (1.3, 1.5, 1.10, the T4 row in section 4), `docs/tag-change-plan.md` (T4 marked built), `web/live-agent-notes.md`, `docs/handover/piece-8-handover.md` (the two lines that pointed at T4), and the Chinese twins of all but `CLAUDE.md`. New: this note and its twin.
