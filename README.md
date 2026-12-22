# growth-agent-runtime

Read this when you first open the project or need to know what is built so far, how to run it, and what each command and the page show.

A self-built Growth Agent for our own testing. Scope: one Autopilot, new lead follow-up. It works on a local snapshot of one shop's real data, pulled from Redshift once, by hand. **It never contacts anyone real**: the project has no SMS, email or call code. Chinese version: `README.zh.md`.

Plan: `docs/plan.md`. Development shop: Liberty Dog Spa.

## What is in this folder

Everything the project needs is here, so the folder can be handed over as one piece.

| Folder | Holds |
|---|---|
| `docs/` | Documents about the project: the plan (`plan.md`), its review, the services research, the data inventory, and the build sessions' hand-over notes (`handover/`). Each has a Chinese twin, `.zh.md` |
| `knowledge/` | Knowledge that is not about one shop. Rules and the list of candidates: `knowledge/README.md`. Five entries |
| `shops/<shop>/` | One shop's content: ids, rules, the playbook, services and prices |
| `runtime/`, `core/`, `tests/` | The command line, the code, the tests |
| `web/` | The local page. Never published |
| `data/` | Real customer data. Local only |

The only thing it uses from outside is `../tools/rsq.sh`, the read-only Redshift script, and only `snapshot` needs it.

## What exists now (pieces 1, 2a, 2b, 3a, 3b and 4 of the plan)

| Part | What it does |
|---|---|
| Shop config | `shops/liberty-dog-spa/shop.yaml` holds the shop's `company_id`, `business_id` and timezone |
| Redshift wrapper | `core/db.py`, the only path to Redshift. It lets through a single `SELECT` only, and takes the company from the shop config, never from the caller |
| `snapshot` | The hand-run pull. Writes 29 tables for the shop into `data/liberty-dog-spa/snapshot.sqlite`, with the time each table was pulled |
| `check` | Compares the snapshot's row counts with the numbers in the data inventory and explains the differences |
| `leads --monitor` | Reads the snapshot only (no network). Prints the lead funnel and the state of every lead that has not booked, and writes the same as structured data to `data/liberty-dog-spa/leads.json` for the page |
| Shop content (3a) | `shops/liberty-dog-spa/playbooks/new-lead.yaml` (steps, timing, channels), `rules.yaml` (send hours, who is skipped, hand-off rules) and three wording fields in `shop.yaml`. Values not yet confirmed by the shop are marked `DEFAULT` |
| Guardrails (3a) | `core/guardrails.py`: consent, opt-out, skip, one message per step, send hours. Code only: no rule file and no model can switch one off |
| Ledger (3a) | `data/liberty-dog-spa/state.sqlite`: the approval queue, opt-outs and other lead events, what the guardrails blocked. Every row is marked `real`, `simulated` or `typed` |
| `plan` (3a) | Works out each lead's next step, runs the guardrails, and queues one draft for every lead that is due. Prints what was queued and what each guardrail blocked, as counts. **A draft is a row in a local file: nothing is sent** |
| Approval (3b) | In the page, a waiting draft can be approved, edited and approved, rejected with a reason, or sent back with a comment asking for a rewrite. Each action is a row in the ledger (who, when, the note, the text before and after). The guardrails run again before an approval. **An approved message is delivered nowhere**: it stays in the ledger as `approved` until the customer simulator exists |
| Memory (3b) | `shops/liberty-dog-spa/memory/feedback.jsonl`: the user's edits, rejection reasons and comments, one per line, with placeholders in place of names and no phone or email. The model reads it from piece 5; the Memory page shows it |
| `slots` (4) | Computes the open first-visit times of the next 14 days from the snapshot: staff availability inside the shop's hours, minus booked services and calendar blocks that are not cancelled, minus the local bookings. Prints them by day and staff, then the backtest: how many real booked services start inside the computed availability (pass mark 95%; on the current snapshot 96.9%, so slots are "verified"). It writes nothing |
| Bookings (4) | A booking is a row in the ledger, marked `simulated` or `typed`, never `real`, and nothing is written to MoeGo. **The same slot cannot be booked twice**: a guardrail checks every booking against the computed open slots and the ledger refuses an overlap. Today a booking is a test made by hand (the Schedule page, or `slots --book`); the agent books from a conversation in a later piece |
| `serve` | The local server for the page, on 127.0.0.1 only. It rebuilds `leads.json`, runs `plan`, writes `data/liberty-dog-spa/state.json`, then serves `web/` and the page's data. Its only write requests are the four approval actions and the two booking actions (book a test, cancel), accepted from its own page only. It sends nothing |
| Page | `web/index.html`: the local page, copied from the Nick demo `01-main`. Local only, never published. It shows the real leads the agent works on, their states and counts, and the date the data is from. What was changed: `web/live-agent-notes.md` |
| Tests | 150 tests: the SELECT-only rule, the company scope, the lead definitions, the page's data (`state.json`), the local server, every guardrail (allowed and blocked), the ledger, the plan, every approval action and endpoint with its refusals, and open slots, the backtest, bookings and the double-booking guardrail |

No model is called in these pieces. Nothing pulls from Redshift on its own: to see newer data, run `snapshot` again by hand.

## How to run

From this folder:

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # first time only
.venv/bin/python -m runtime snapshot
.venv/bin/python -m runtime check
.venv/bin/python -m runtime leads --monitor
.venv/bin/python -m runtime plan
.venv/bin/python -m runtime slots --days 14
.venv/bin/python -m runtime serve
.venv/bin/python -m unittest discover -s tests
```

- `snapshot` takes about 25 minutes. It builds a new file and swaps it in only when every table succeeded, so a failed run keeps the previous snapshot. After a failure, `snapshot --resume` pulls only the tables that are still missing.
- `snapshot --only customers,pets` refreshes some tables. `snapshot --list` shows the table names.
- If it fails with an SSO or token error, run `aws sso login --profile moego` and try again.
- `leads --monitor --all` lists every lead that has not booked, not only the ones the agent works on. Leads are shown by id only.
- `plan --dry-run` shows what `plan` would queue and writes nothing. Running `plan` twice queues nothing new. The wording of a draft is a fixed placeholder for now (`shops/liberty-dog-spa/playbooks/new-lead-templates.yaml`); the model writes the real text in a later piece.
- `slots --days 14` lists open times for the service named in `shops/liberty-dog-spa/rules.yaml` (`booking.list_service`, a default); `--service bath_s` picks another service from `services.yaml`. `slots --book STAFF_ID@2026-12-29T13:00` makes a local test booking of an open time (add `--lead CUSTOMER_ID` to make it for a lead), and `slots --cancel BOOKING_ID` cancels one. The staff ids are in the list `slots` prints.

## The page

Start it with `.venv/bin/python -m runtime serve` and open `http://127.0.0.1:8775/`. Stop it with Ctrl+C. `--port 8780` picks another port; `--no-rebuild` serves the `state.json` that is already there.

| The page shows | From |
|---|---|
| The date and time the data is from, next to the logo on every screen | The oldest pull time in the snapshot, in shop time |
| Dashboard: all leads since 2026-07-17, how many booked, how many the agent works on | Real rows |
| Autopilot, New lead follow-up: the leads the agent works on, by state | Real rows |
| A lead's drawer: pet, when and how the lead came in, state, whether it can be texted, the messages so far | Real rows |
| "Planned" in the lead list and the drawer: the next step, and its draft when the step is due, marked "Draft · simulated · not sent" | The ledger (`plan`) |
| "No message" with the reason, for a lead a guardrail blocks (no permission to text, opted out) | The guardrails |
| The Done tab and the "Opted out" number: leads closed without a booking | Real rows for a real STOP reply; marked "simulated" or "typed" otherwise |
| Dashboard, "Needs you": the drafts waiting for your approval, each with Approve, Edit, Ask for a rewrite and Reject. The same four buttons are under the draft in the lead's drawer | The ledger |
| Memory: your edits, rejection reasons and comments | The shop's memory file |
| Schedule: the bookings made in this test (day, time, groomer, pet, lead, service, where it came from, origin), then the open first-visit times by day and groomer, with the backtest result | The ledger and the snapshot |

A test booking on the Schedule page: click an open time, choose a lead or "no lead", then "Book as a test". The booking appears in the table marked "typed", and that time is no longer offered. "Cancel" frees it again. A test booking for a lead shows that lead as booked (typed) and ends its follow-up, so a waiting draft of that lead is withdrawn; the real numbers do not change. The shop's real appointments are never listed, only counted per day.

Approving a draft:

| Button | What happens |
|---|---|
| Approve | The draft becomes "Approved · not delivered". Nothing is sent |
| Edit | Change the wording, then "Save and approve". The first wording is kept and shown as "Before your edit" |
| Ask for a rewrite | Write what should change. The draft then waits for a rewrite, which needs the model (piece 5); until then nothing else can be done with that draft |
| Reject | Give a reason. That step is dropped for that lead and `plan` does not queue it again |

One action per draft: a second one is refused. If a guardrail blocks the lead by the time you approve (say it opted out), the approval is refused, the draft is withdrawn and the page says why.

- The page shows the owner's first name, the pet's name and breed, and message text. It never shows a last name, a phone or an email; phone numbers and email addresses inside a message are replaced with `[phone]` and `[email]`.
- The page asks the server for changes every 3 seconds, so a new `state.json` shows up without a reload. It shows newer shop data only after a new hand-run `snapshot` and a restart of `serve`.
- Leads, their messages and every count are marked `real`. The agent's drafts are marked `simulated` and are kept out of the real counts. Nothing has been sent, approved drafts included.
- Still the demo's own content: the Ask chat, the task's steps and Settings, and "Passed on to you" on the Dashboard.
- A `serve` that was started before a code change keeps running the old code: stop it and start it again.

## The local data is real

`data/` holds real customer names, phones, emails and message text. Never publish it, copy it elsewhere or paste rows from it anywhere. Git ignores it.

## Who is a lead

Definitions are kept in one place, the top of `core/leads.py`.

| Term | Meaning |
|---|---|
| Lead | A record created from online booking, an intake form, a call or a text since 2026-07-17, whatever its type is now. Deleted records are left out |
| Booked | Has at least one real appointment, of any status (a cancelled one counts). A record merged into another is followed |
| State | Not contacted, contacted with no reply, replied but not booked, booked, not interested ("declined"), opted out, handed off. A real STOP reply gives "opted out"; the other closed states come from the simulated conversations of later pieces |
| Worked on | Not booked, from online booking or an intake form, created in the last 30 days, still a lead record, and no other record with the same phone has an appointment |
| Consent | "explicit" (marketing texts allowed and consent recorded), "flag only" (allowed, no consent record) or "none" (cannot be texted). Without permission no call, text or email is drafted |

## Reading the `check` output

| Verdict | Meaning |
|---|---|
| MATCH | Same number as the inventory |
| DRIFT | Within 1% (at least 3 rows): normal daily movement |
| EXPLAINED | Outside that, with a known reason printed below the table |
| DIFFERENT | Outside that with no known reason: look into it |
