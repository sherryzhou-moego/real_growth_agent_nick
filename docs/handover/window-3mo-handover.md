# Lead window and entry rule hand-over (2026-12-22)

Read this when you change which leads the agent works on (the lead window), how a lead enters the playbook, the wait after the shop's last contact, the `lead_follow_up` section of `rules.yaml`, its endpoint `POST /api/rules/lead-follow-up`, or the two real controls of the settings dialog "New lead follow-up".

**No model is called by this piece.** Nobody is contacted; only local files and rows change.

## The user's decision (2026-12-22)

1. The lead window is 3 months (90 days). It was 30 days.
2. A lead the shop contacted in the last 3 days gets nothing now. It waits until 3 days have passed.
3. Every other lead is a normal new lead: it starts at the first step of the playbook and moves on from there. Later steps count from the agent's own earlier step.
4. The guardrails do not change.

## What the user does

1. Restart `serve` (Ctrl+C, then `.venv/bin/python -m runtime serve`). A server started before this piece runs the old rule and has no save endpoint. **The restart runs the plan under the new rule**: see the numbers and "The 16 messages" below.
2. Open Autopilot, then Settings on the lead task.
3. Who pane, "How long ago": "Last 3 months" or "Last 30 days". A click saves at once.
4. First step ("Call"), row "Last contact": "Wait N days after the shop's last message". Type a whole number from 0 to 30 and leave the field. 0 switches the wait off.
5. Each save changes one line of `shops/liberty-dog-spa/rules.yaml`, then rebuilds the lead list and runs the plan. The dialog says how many leads are in the task and how many messages wait for you.

## What was built

| What | Where |
|---|---|
| The two values | `shops/liberty-dog-spa/rules.yaml`, section `lead_follow_up`: `window_days: 90`, `wait_after_shop_contact_days: 3`. Limits: 1 to 365 and 0 to 30 |
| Definitions | Top of `core/leads.py`: `WORK_WINDOW_DAYS` and `WAIT_AFTER_SHOP_CONTACT_DAYS` are the defaults when the file does not say; `follow_up_rules` checks the values; the "Entry" paragraph states the rule |
| The lead list | `leads.build` reads the window from the shop's file. The skip reason is now `older_than_window` (it was `older_than_30_days`). Each lead has a new field `last_shop_contact_at` |
| "Contacted by the shop" | The newest outgoing message of any kind in the snapshot (staff text, automatic MoeGo text, email) or call on the record. A message from the customer does not count. The call table has no direction column, so every call counts: the careful reading. The agent's own simulated messages do not count: the playbook's waits time those |
| The planner | `core/planner.py`. `next_step` no longer treats a text the shop sent as the first contact; the anchor `first_contact` is the agent's own first delivered message. `shop_contact_hold` gives the moment the wait ends; `evaluate` moves the step's due time to it and marks the decision `waits_for_shop_contact` |
| Steps only move forward | A lead that already had a later step is not taken back to the first call. This keeps the messages approved under the earlier rule in place |
| The playbook | `shops/liberty-dog-spa/playbooks/new-lead.yaml`: `first_call` now applies to `contacted_no_reply` too. The other steps did not change |
| A message already waiting | If the shop contacted the lead since, the waiting message is blocked with the reason `shop_contact_wait`; `plan` withdraws it the way it withdraws any blocked draft, and queues the step again when the wait is over |
| Status and tag rules | Unchanged in `core/guardrails.py`. The planner tells them that a first step to a lead the shop already contacted is a nudge, so an unhappy customer or a "no nudge" tag holds it as it held the day-7 text before |
| The channel table | Its column "over 30d" is a history figure and stays at 30 days (`OLD_LEAD_DAYS`); it does not follow the window |
| Saving from the page | `content.save_follow_up` replaces the two number lines in place, so comments and every other rule stay; the new file is parsed and checked before it replaces the old one. `POST /api/rules/lead-follow-up` calls it, then runs the plan and rewrites `state.json`. Nothing else in `rules.yaml` can be changed through it |
| `state.json` | `task.work_window_days`, `task.wait_after_shop_contact_days`, `task.waiting_for_shop_contact` |
| The page | `web/live-agent-notes.md`, section "Lead follow-up rules" |

## The lead who replied and did not book

The existing branch stays: one nudge 2 days after their last message, not the first call. The 3-day wait applies to it too. This does not conflict with decisions 2 and 3: such a lead is in a conversation, and a first-contact call would ignore what they wrote.

## Numbers on the snapshot of 2026-12-22 (`plan --dry-run`; nothing was written)

| | 30-day window, old rule | 90-day window, new rule |
|---|---|---|
| Leads in the task | 45 | 143 |
| Open leads skipped for age | 182 | 76 |

Of the 143: not contacted 67, contacted with no reply 56, replied but not booked 18, opted out 2.

| What the next `plan` does | Leads |
|---|---|
| Queues a draft now | 21: first call 19, nudge after a quiet reply 2 |
| Keeps a message that already waits (approved earlier) | 15: day-7 text 8, first call 4, nudge 3 |
| Waits for the 3-day rule | 7 (all first call), plus 1 approved first call that is withdrawn and queued again later |
| Blocked by a guardrail | 100 |

Blocked, by guardrail (a lead can count under two): consent 94 (no permission to text), opt-out 2 (a real STOP), status or tag rule 7 ("do not contact" tag not answered 4, "no nudge" tag 3), the 3-day wait on a waiting message 1.

## The 16 messages approved before this change

Nothing was deleted or rewritten. Under the new rule the next `plan`:

- keeps 15 as they are, still approved and waiting: 8 day-7 texts, 4 first calls, 3 nudges. The 8 leads with a day-7 text are not taken back to the first call; after that text their next step is the day-30 email, counted from the agent's text;
- withdraws 1 approved first call, because the shop contacted that lead in the last 3 days. It is marked rejected by code with the reason `guardrail:shop_contact_wait` (the row stays in the ledger) and the first call is queued again as a new draft when the 3 days have passed.

## Settings dialog: what is real

| Control | Real? |
|---|---|
| Who pane, "How long ago": Last 3 months, Last 30 days | Real. Reads and writes `lead_follow_up.window_days` |
| First step, "Last contact": Wait N days | Real. Reads and writes `lead_follow_up.wait_after_shop_contact_days` |
| The "Leads" card on the left: its line under the name | Real for the window |
| Who pane: "Just came in" | Removed from the lead task: no real rule stands behind it |
| Who pane: Talked before, Dog size, the Skip list, "On the list" | Display only (the demo's) |
| First step: When (days, hours, min), New people a day, How, Offer, the example message and its Edit | Display only |
| The other steps, "+ Next step", "Remove this step", the waits shown between the cards | Display only. The real steps are `playbooks/new-lead.yaml` |
| "Always-on rules" | Display only. The real guardrails are code |
| The Ask panel inside the dialog ("Which leads?", "Last 30 days") | Display only: it changes the demo's own state, not the rule |

## Tests

452 tests pass (439 before). New: `tests/test_follow_up_rules.py` (6: the file is changed in place, bad values are refused, the endpoint saves then runs the plan, a refused save runs nothing), 6 in `tests/test_planner.py`, one of which replaces an old test (entry at the first step whatever the age, later steps from the agent's own step, the 3-day wait and its end, the rule switched off, a waiting message withdrawn and queued again, steps only forward), 2 in `tests/test_leads.py` (the window from the shop's file, the shop's last contact). Changed: the replaced planner test (a shop text no longer counts as the first contact), one planner test's leads, two expectations in `tests/test_tag_rules.py` and one in `tests/test_leads.py`. Temporary folders and in-memory ledgers only; no model, no Redshift, no copy of `data/`.

## Checked by hand

- `plan --dry-run` on the real snapshot: the numbers above. `plan` without `--dry-run`, `write` and `simulate` were not run.
- The page on my own server (port 8791, `--no-rebuild`, stopped afterwards): the two chips, the "Last contact" row and the card line render with no script error; a click and a typed number send the right request; a number outside 0 to 30 is refused in the page. The request was answered by a stand-in inside the browser, so the real `rules.yaml` and the real ledger were not touched.

## Not verified

- A real save from the page against the real shop (it would have run the plan on the real ledger). The endpoint is covered by tests with the plan replaced by a stand-in.
- The page showing 90 days and the wait of 3: the `state.json` on disk was written by the user's running server before this piece, so the page showed 30 days and an empty wait field. Both fill in after the restart.
- Whether a call on the record was made by the shop or by the customer: the snapshot cannot tell.
- What the model writes for a first call to a lead the shop texted weeks ago: no model call was made. The writer's "first message" lines apply only to a lead with no messages on file.
- `docs/feature-list.md` was not updated (out of this task's reading scope).

## Still open

- The first-step wording for a lead the shop already texted may need its own case in `playbooks/new-lead.md`.
- 94 of the 143 leads have no permission to text, so the wider window mostly adds leads the agent may not contact.
