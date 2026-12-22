# Piece 3a hand-over: rules, ledger and guardrails (2026-12-22)

Read this when you change the playbook or rules files, the ledger, a guardrail or the plan command (piece 3a), or when you start piece 3b.

Built against `growth-agent-runtime/docs/plan.md` sections 0, 1.2, 1.3, 1.4, 1.6, 1.7, 1.11, the table "Shop content still missing" in section 3 and row 3a of section 4. No model call. Nothing is sent and nothing is delivered: every message is a draft in a local file. Counts only below. Chinese twin: `piece-3a-handover.zh.md` (for the user only).

## Commands (from growth-agent-runtime/)

- `.venv/bin/python -m runtime plan`: works out each lead's next playbook step, runs the guardrails, queues one draft for every lead that is due, prints counts, rewrites `state.json`. Running it again queues nothing new.
- `.venv/bin/python -m runtime plan --dry-run`: the same counts, nothing written.
- `.venv/bin/python -m runtime serve`: now runs the plan on start, so the page always shows the queue.
- `.venv/bin/python -m unittest discover -s tests`: 84 tests (32 before, 52 new).

## What was built

| Part | Where | Note |
|---|---|---|
| Playbook | `growth-agent-runtime/shops/liberty-dog-spa/playbooks/new-lead.yaml` | Five steps: first call, text after an unanswered call, day 7 text, day 30 email, nudge 2 days after a reply. The demo's sequence, marked DEFAULT |
| Placeholder wording | `growth-agent-runtime/shops/liberty-dog-spa/playbooks/new-lead-templates.yaml` | One fixed text per step. The file says they are placeholders: the model writes the real ones in piece 5 |
| Rules | `growth-agent-runtime/shops/liberty-dog-spa/rules.yaml` | Send hours, the fixed skip list, the price rule pointer, hand-off rules, groomer naming. Defaults marked DEFAULT |
| Shop wording fields | `growth-agent-runtime/shops/liberty-dog-spa/shop.yaml` | `address`, `opt_out_line`, `booking_link`, each marked DEFAULT |
| Content loader | `growth-agent-runtime/core/content.py` | Reads and checks the three files. A file cannot weaken a guardrail: dropping a fixed skip rule or widening the hours past 08:00 to 21:00 stops the program |
| Guardrails | `growth-agent-runtime/core/guardrails.py` | Pure functions, no database. `check_message` for a timed message, `check_lead` for the lead list, `check_reply` for a reply (first used by piece 7a) |
| Ledger | `growth-agent-runtime/core/ledger.py`, file `data/liberty-dog-spa/state.sqlite` | Tables: `timed_messages` (the approval queue), `lead_events` (opt-out, hand-off, declined, booking), `guardrail_hits`, `runs`, `lead_clock`, `meta`. Every row has `origin`; the database refuses any value but `real`, `simulated`, `typed` |
| Planner | `growth-agent-runtime/core/planner.py` | `evaluate` decides (pure, writes nothing), `apply` writes, `run` is the command |
| Lead states | `growth-agent-runtime/core/leads.py` | Seven states now: "declined" added. A real STOP reply or the blocked flag gives the real state "opted out". `overlay_state` lays ledger events over the real state |
| Page data | `growth-agent-runtime/core/state.py` | New keys, below |
| Page | `growth-agent-runtime/web/index.html` | Search `piece 3a` (4 marked places) and the names `livePlanHtml`, `liveNext`, `LIVE_DONE`, `LIVE_CLOSED_NUMS`. Details: `growth-agent-runtime/web/live-agent-notes.md` |
| Tests | `growth-agent-runtime/tests/test_guardrails.py`, `test_planner.py`, more in `test_state.py` | Made-up leads, ledger in memory |

## Guardrails

Run twice, as the plan asks: when the lead list is built (`core/leads.py` calls `skip_reasons` and the STOP scan) and on every queued message (`check_message` before a draft is queued, and again on every waiting draft each time the plan runs; a draft that a guardrail now blocks is set to `rejected` with a reason starting `guardrail:`).

| Guardrail | Blocks | Tested both ways |
|---|---|---|
| `consent` | A call or a text without marketing-text permission; an email without email permission or an address. The first call follows the text rule | yes |
| `opt_out` | A real STOP word in an inbound text, the blocked flag, or an opt-out recorded in the ledger (any origin). Nothing more is written for that lead | yes |
| `skip` | Booked (a cancelled appointment counts), already a customer, deleted or unknown record, same phone as a client with an appointment | yes |
| `step` | The same step twice, a step not in the playbook, more timed messages than the playbook has steps, anything after the playbook ended (booked, opted out, handed off, declined) | yes |
| `hours` | A timed message outside the send hours, shop time. A message due after hours is planned for the next start time | yes |
| `conversation` | `check_reply`: no reply after an opt-out; hand-off at 8 turns; any hour allowed | yes, but nothing calls it yet |

Not built here, and why. This is where the piece differs from row 3a of the plan, which says "all guardrails":

| Guardrail in plan 1.7 | Left to | Reason |
|---|---|---|
| No double booking | piece 4 | It checks a booking against computed open slots; neither exists yet |
| Catalog only | piece 7a | It checks a quoted price and a booked service; there are no quotes or bookings yet |
| Outgoing check | piece 5 | It checks a request to the model; the plan's row 5 already lists it with its tests |

## Results on the snapshot of 2026-12-22 17:42 UTC

`plan` and `leads --monitor` agree.

| | Count |
|---|---|
| Leads in the task | 45 |
| Open: not contacted / contacted, no reply / replied, not booked | 16 / 22 / 5 |
| Closed: opted out (real STOP reply) | 2 |
| Drafts queued | 16: first call 5, day 7 text 8, nudge 3 |
| Next step known, not due yet | 8 (day 7 text) |
| Blocked by `consent` (no permission to text) | 19, of which 17 were due now |
| Blocked by `opt_out` | 2 |
| Blocked by `skip`, `step`, `hours` | 0 among these 45. `skip` acted earlier, when the list was built: 14 open leads share a phone with a client; 182 are older than 30 days and 3 came from a call or text (those two are the task's scope, not guardrails) |

**Change from piece 2b's numbers.** 2b reported 45 worked leads with 7 "replied, not booked". Two of those 7 replied with a STOP word, so their real state is now "opted out": 43 open leads plus 2 closed, still 45 in the task. Across all leads, "not booked and open" went from 235 to 230 for the same reason (5 not-booked leads sent a STOP word).

**Consent counts confirmed.** Among the 45: 24 explicit, 21 none, 0 flag only, as the plan and piece 2b state. Read straight from `notification_configs`: 24 have the SMS channel and `is_consented = 1`; of the 21 without, 16 have no settings row, 4 allow email only and 1 has an empty channel list. Both STOP leads are among the 21, which fits: their SMS permission is gone. So the 43 open leads split 24 / 19.

## state.json: what is new

| Key | Holds |
|---|---|
| `leads[]` | Now the 45 leads in the task, closed ones included |
| `leads[].state`, `state_origin` | The real state, as before. Never changed by the ledger |
| `leads[].shown_state`, `shown_state_label`, `shown_state_origin` | The state with ledger events applied. Equal to `state` until a simulated or typed event changes it |
| `leads[].opt_out` | `{origin: real, source: stop_word or blocked_flag}` or null |
| `leads[].plan` | `status` (queued, due, scheduled, blocked, rejected, ended, finished), `step`, `step_label`, `channel`, `due`, `send`, `blocked` (guardrail, reason, label), `message` |
| `leads[].plan.message` | `id`, `status`, `origin`, `step`, `channel`, `consent_tier`, `text` (placeholders filled, phones and emails masked), `send`, `written_by` |
| `queue` | Every message with status `draft`, with its lead's id, first name and pet: the approval queue |
| `playbook` | The steps, for the page |
| `guardrails` | Blocked leads, by guardrail and by reason |
| `simulated` | Apart from the real numbers: plan statuses, messages by status, how many leads a simulated or typed event moved to another state |
| `task` | Still real only. `worked` is now the open leads (43), `in_task` is 45, `closed_by_state` is new |

## Decisions made here

- **A draft's text is stored with its placeholders** (`{owner_first_name}`, `{pet_name}`, ...), so the ledger holds no names. `core/content.render` fills them when `state.json` is built.
- **Timing anchors.** Day 7 and day 30 count from the first contact (the shop's first real text, or the agent's first delivered message), as in the demo. The nudge counts from the lead's last message. A step that is overdue is due now.
- **A real text from the shop counts as the first contact done**, so such a lead goes to day 7. A second or third real text from the shop does not count as the day 7 step.
- **The agent's messages are `simulated`.** No command writes a `real` row to the ledger: real facts are read from the snapshot each time, so a new pull cannot leave a stale real row behind.
- **Real opt-outs are read from the snapshot, not stored.** The suppression list is those plus the `opt_out` rows in `lead_events`.
- **STOP scan.** A whole message that is STOP, STOPALL, UNSUBSCRIBE, CANCEL, END, QUIT or OPT OUT, or a message containing "unsubscribe", "opt out" or "stop texting / messaging / contacting / calling / emailing". Anything in other words is left to `record_opt_out` (piece 7a).
- **A ledger belongs to one snapshot.** When a new pull changes the as-of time, the old file becomes `state-<as-of>.sqlite` and a clean one starts (plan 1.6).
- **`serve` runs the plan on start.** It writes local rows only; `--no-rebuild` skips it.
- **A rejected draft is not queued again by `plan`.** A rewrite has to be queued on purpose (piece 3b or 5).

## Defaults the user should replace

| Default | File | Key |
|---|---|---|
| The whole step sequence and its timing | `shops/liberty-dog-spa/playbooks/new-lead.yaml` | `steps` |
| Send hours 9:00 to 19:00 | `shops/liberty-dog-spa/rules.yaml` | `send_hours` |
| What the customer is told at hand-off | `shops/liberty-dog-spa/rules.yaml` | `hand_off.customer_line` |
| Policy questions are handed off | `shops/liberty-dog-spa/rules.yaml` | `hand_off.topics_not_in_catalog` |
| Groomers may be named; a request is honoured when a slot is open | `shops/liberty-dog-spa/rules.yaml` | `groomers` |
| Address: city, state and ZIP only. The street is not in the data | `shops/liberty-dog-spa/shop.yaml` | `address` |
| Opt-out line "Reply STOP to opt out." | `shops/liberty-dog-spa/shop.yaml` | `opt_out_line` |
| Booking link: empty, shown as "[Booking link]" | `shops/liberty-dog-spa/shop.yaml` | `booking_link` |
| Message wording | `shops/liberty-dog-spa/playbooks/new-lead-templates.yaml` | Placeholders until piece 5; no need to polish them |

Search each file for `DEFAULT`.

## Checked, and not checked

Checked: 84 tests pass. `plan` on the real snapshot, twice (the second run queues nothing). Its counts against `leads --monitor`. In the browser preview at desktop width, with `serve` on a spare port: the 16 due leads show "Planned: <step> · draft" in the list and the draft with its labels in the drawer; the 19 leads without permission show "No message · no permission" and the reason in the drawer; the 8 not-due leads show their step and day; the 2 opted-out leads are on the Done tab with their reason, and the "Opted out" number filters the list; three test events (declined, handed off, typed opt-out) reached the page within one poll, showed with their origin and left the real counts unchanged, and were removed afterwards; no console errors. The server I started was stopped. Another `serve` was already running on port 8775 from an earlier session and was left alone.

Not checked: narrow or phone widths; a second shop; a new snapshot pull archiving the real ledger (covered by a unit test only); the email step and the "text after an unanswered call" step on real data, because no real lead reaches them yet (unit tests only).

## For piece 3b

- **The queue** is `state.json` → `queue`, and `leads[].plan.message` on each lead. A message's `id` is the row id in `timed_messages`.
- **Write through `ledger.session(shop)`**: `with ledger.session(shop) as led: led.set_status(id, "approved")`. On leaving the block it rewrites `state.json` if anything was written, so the page sees it at the next poll.
- **Run the guardrails again on approve**: `guardrails.check_message(...)` as `planner.evaluate` calls it. An approved message stays `approved`; `delivered` is set by piece 7a, when it goes to the simulator.
- **Statuses** are fixed by the database: `draft`, `approved`, `delivered`, `rejected`. `set_status` takes a `reason`; a reason starting `guardrail:` means code rejected it, and `plan` may queue that step again once the block is gone. Any other rejected draft is never queued again by `plan`.
- **An edit changes `timed_messages.text`.** There is no method for it yet: add one to `Ledger`. Keep the placeholders in the stored text if you can, so no name lands in the ledger; if the user's edit contains a name, that is acceptable (`data/` is local) but say so. Set `written_by` to something other than `template`.
- **A comment asking for a rewrite** needs a new draft. Without the model (piece 5) there is nothing to rewrite with, so 3b can store the comment and leave the draft waiting.
- **Memory**: `shops/liberty-dog-spa/memory/` is empty. Comments and rejection reasons go there (plan 1.3 step 4).
- **The server answers GET only.** Write endpoints go in `core/serve.py` with the same Host check, 127.0.0.1 only.
- **The page**: the drawer's draft bubble is drawn by `livePlanHtml()`; put the four actions there and in a list reached from the Dashboard's "Needs you". The Dashboard card already says how many drafts wait.
- **Not done here**: the task's flow chart, steps and Settings in the page are still the demo's; `state.json` → `playbook` has the real steps for whoever replaces them.

## Docs

Updated for this piece: `growth-agent-runtime/README.md` and `growth-agent-runtime/web/live-agent-notes.md`, with their Chinese twins.

Not updated: `growth-agent-runtime/CLAUDE.md`, `growth-agent-runtime/INDEX.md` and `INDEX.zh.md`. The edit that added piece 3a to them was refused by the session's permission check, and the brief says not to work around a refused edit. Until they are updated, `CLAUDE.md` still says six states, does not list `plan` or the four new `core/` modules and calls `state.sqlite` a later piece, and the index has no row for this note. The exact text to add was handed to the main session.
