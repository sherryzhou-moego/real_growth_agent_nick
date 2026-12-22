# growth-agent-runtime

A self-built Growth Agent for our own testing. Scope: one Autopilot, new lead follow-up. It works on a local snapshot of one shop's real data, pulled from Redshift once, by hand. **It never contacts anyone real**: the project has no SMS, email or call code. Chinese version: `README.zh.md`.

Plan: `docs/plan.md`. Development shop: Liberty Dog Spa.

## What is in this folder

Everything the project needs is here, so the folder can be handed over as one piece.

| Folder | Holds |
|---|---|
| `docs/` | Documents about the project: the plan (`plan.md`), its review, the services research, the data inventory, and the build sessions' hand-over notes (`handover/`). Each has a Chinese twin, `.zh.md` |
| `knowledge/` | Knowledge that is not about one shop. Rules and the list of candidates: `knowledge/README.md`. Five entries |
| `shops/<shop>/` | One shop's content: ids, rules, services and prices |
| `runtime/`, `core/`, `tests/` | The command line, the code, the tests |
| `web/` | The local page. Never published |
| `data/` | Real customer data. Local only |

The only thing it uses from outside is `../tools/rsq.sh`, the read-only Redshift script, and only `snapshot` needs it.

## What exists now (pieces 1, 2a and 2b of the plan)

| Part | What it does |
|---|---|
| Shop config | `shops/liberty-dog-spa/shop.yaml` holds the shop's `company_id`, `business_id` and timezone |
| Redshift wrapper | `core/db.py`, the only path to Redshift. It lets through a single `SELECT` only, and takes the company from the shop config, never from the caller |
| `snapshot` | The hand-run pull. Writes 29 tables for the shop into `data/liberty-dog-spa/snapshot.sqlite`, with the time each table was pulled |
| `check` | Compares the snapshot's row counts with the numbers in the data inventory and explains the differences |
| `leads --monitor` | Reads the snapshot only (no network). Prints the lead funnel and the state of every lead that has not booked, and writes the same as structured data to `data/liberty-dog-spa/leads.json` for the page |
| `serve` | The local server for the page, on 127.0.0.1 only. It rebuilds `leads.json` and `data/liberty-dog-spa/state.json` from the snapshot, then serves `web/` and the page's data. Read-only: it sends nothing and writes nothing else |
| Page | `web/index.html`: the local page, copied from the Nick demo `01-main`. Local only, never published. It shows the real leads the agent works on, their states and counts, and the date the data is from. What was changed: `web/live-agent-notes.md` |
| Tests | 32 tests: the SELECT-only rule, the company scope, the lead definitions, the page's data (`state.json`) and the local server |

No model is called in these pieces. Nothing pulls from Redshift on its own: to see newer data, run `snapshot` again by hand.

## How to run

From this folder:

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # first time only
.venv/bin/python -m runtime snapshot
.venv/bin/python -m runtime check
.venv/bin/python -m runtime leads --monitor
.venv/bin/python -m runtime serve
.venv/bin/python -m unittest discover -s tests
```

- `snapshot` takes about 25 minutes. It builds a new file and swaps it in only when every table succeeded, so a failed run keeps the previous snapshot. After a failure, `snapshot --resume` pulls only the tables that are still missing.
- `snapshot --only customers,pets` refreshes some tables. `snapshot --list` shows the table names.
- If it fails with an SSO or token error, run `aws sso login --profile moego` and try again.
- `leads --monitor --all` lists every lead that has not booked, not only the ones the agent works on. Leads are shown by id only.

## The page

Start it with `.venv/bin/python -m runtime serve` and open `http://127.0.0.1:8775/`. Stop it with Ctrl+C. `--port 8780` picks another port; `--no-rebuild` serves the `state.json` that is already there.

| The page shows | From |
|---|---|
| The date and time the data is from, next to the logo on every screen | The oldest pull time in the snapshot, in shop time |
| Dashboard: all leads since 2026-07-17, how many booked, how many the agent works on | Real rows |
| Autopilot, New lead follow-up: the leads the agent works on, by state | Real rows |
| A lead's drawer: pet, when and how the lead came in, state, whether it can be texted, the messages so far | Real rows |

- The page shows the owner's first name, the pet's name and breed, and message text. It never shows a last name, a phone or an email; phone numbers and email addresses inside a message are replaced with `[phone]` and `[email]`.
- The page asks the server for changes every 3 seconds, so a new `state.json` shows up without a reload. It shows newer shop data only after a new hand-run `snapshot` and a restart of `serve`.
- Every record is marked `real`. Nothing has been sent and nothing is drafted yet: that starts with piece 3a.
- Still the demo's own content: Memory, the Ask chat, the task's steps and Settings, and "Passed on to you" on the Dashboard.

## The local data is real

`data/` holds real customer names, phones, emails and message text. Never publish it, copy it elsewhere or paste rows from it anywhere. Git ignores it.

## Who is a lead

Definitions are kept in one place, the top of `core/leads.py`.

| Term | Meaning |
|---|---|
| Lead | A record created from online booking, an intake form, a call or a text since 2026-07-17, whatever its type is now. Deleted records are left out |
| Booked | Has at least one real appointment, of any status (a cancelled one counts). A record merged into another is followed |
| State | Not contacted, contacted with no reply, replied but not booked, booked. Opted out and handed off exist for the later conversation log |
| Worked on | Not booked, from online booking or an intake form, created in the last 30 days, still a lead record, and no other record with the same phone has an appointment |
| Consent | "explicit" (marketing texts allowed and consent recorded), "flag only" (allowed, no consent record) or "none" (cannot be texted) |

## Reading the `check` output

| Verdict | Meaning |
|---|---|
| MATCH | Same number as the inventory |
| DRIFT | Within 1% (at least 3 rows): normal daily movement |
| EXPLAINED | Outside that, with a known reason printed below the table |
| DIFFERENT | Outside that with no known reason: look into it |
