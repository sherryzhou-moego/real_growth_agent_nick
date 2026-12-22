# growth-agent-runtime

The user's own test version of a Growth Agent: a Python program on the user's Mac plus a local web page. The plan is `docs/plan.md`; it wins over this file where they differ. Data facts: `docs/nick-data-inventory.md`. Development shop: Liberty Dog Spa (`shops/liberty-dog-spa/`).

Scope: **one Autopilot, new lead follow-up.** A second agent (the customer simulator) plays the customer. Leads are tagged from their messages. The user can ask the agent questions as the shop owner (Ask panel). Out of scope: the other four Autopilots, a second shop, live or timed pulling from Redshift, any real sending.

Pieces, in the plan's numbering: 1, 2a, 2b, 3a, 3b, 4, 5, 6, 7a, 7b, 8, 9. Piece 1 (data layer and lead monitor) is built. Pieces 1 to 4 make no model calls; the first is piece 5.

## Hard constraints

- **Nobody real is ever contacted.** There is no SMS, email or call code in this project, and none may be added. The agent's messages go only to the customer simulator or stay as drafts. Calls, texts and emails are all simulated as written text.
- **Nothing is written to MoeGo.** Bookings, opt-outs, tags and rule changes are local rows only.
- **Redshift is read-only, and only the hand-run pull touches it.** `snapshot` is run by hand and writes the local snapshot. Every other command, the page and every run read the snapshot only: no live pulling, no timer, nothing refreshes on its own. The as-of date is the oldest pull time in the snapshot.
- **Redshift has one door.** The pull goes through `core/db.py`, which calls `../tools/rsq.sh` and lets through one `SELECT` statement only. Do not call `rsq.sh`, `aws` or any database client from anywhere else in this project.
- **One shop per run.** The company scope comes from `shops/<shop>/shop.yaml` and is added by code. A query without `{company_id}` / `{business_id}`, with a hard-coded id, or a caller that passes one is refused. The model cannot pass or change it.
- **What goes to the model is fixed by the table in plan section 2 and checked by code.** The user approved on 2026-12-22 sending real lead data to the Claude API, pseudonymised: leads are tokens, owner and pet names are placeholders filled in locally. Phones and emails never go; a code gate refuses any request that contains one. Read plan section 2 before writing any model call.
- **Real and simulated never mix.** Every local row carries `origin`: `real`, `simulated` or `typed`.
- **`data/` is real customer data**: names, phones, emails and message text. Local only, never committed (`.gitignore` covers it), never published, never copied elsewhere. The only way any of it leaves this machine is a model call as described above.
- **Counts only.** Do not print or paste customer names, phones or emails in command output, logs, docs, notes or reports to other sessions.
- Do not depend on MoeGo product code. What the product would do (sending, replies, booking) is simulated locally.

## Decisions that affect code

- **Booked** = the lead has at least one real appointment, a cancelled one included; a record merged into another is followed. Checked 2026-12-22: 224 leads, 127 booked, 97 not booked for 2026-10-19 to 2026-12-13, the same as the demo.
- **Every timed message waits for the user's approval** before it is delivered to the simulator.
- **A lead** is every non-deleted record created from online booking, an intake form, a call or a text since 2026-07-17, whatever its type now. `customer_type = 'LEAD'` alone misses every lead that booked.

## How to run

From this folder, with the virtual environment (`python3 -m venv .venv && .venv/bin/pip install -r requirements.txt` if it is missing):

```
.venv/bin/python -m runtime snapshot            # the hand-run pull: all tables into data/<shop>/snapshot.sqlite (about 25 minutes)
.venv/bin/python -m runtime snapshot --resume   # after a failed pull: keep the tables already pulled, pull the rest
.venv/bin/python -m runtime snapshot --only customers,pets   # refresh some tables, keep the rest
.venv/bin/python -m runtime snapshot --list     # table names
.venv/bin/python -m runtime check               # compare the snapshot with the data inventory (counts only)
.venv/bin/python -m runtime leads --monitor     # lead funnel and open leads by state; writes data/<shop>/leads.json
.venv/bin/python -m runtime leads --monitor --all   # list every lead that has not booked
.venv/bin/python -m unittest discover -s tests  # tests; they never touch Redshift or a model
```

`--shop <folder>` before the command picks another shop folder (default `liberty-dog-spa`). If the pull fails with an SSO or token error, ask the user to run `aws sso login --profile moego`.

## Layout

**Everything this project needs lives in this folder** (the user's decision, 2026-12-22; it will be handed to engineers). New documents go in `docs/`, shared knowledge in `knowledge/`, shop content in `shops/`. Do not add project files anywhere else in the repository.

```
docs/         documents about this project, each with a `.zh.md` twin
  plan.md, plan-review.md, services-research.md, nick-data-inventory.md
  handover/     notes the build sessions left for each other (piece 1, lead definition, services research). Piece 2a's note is `web/live-agent-notes.md`
knowledge/    knowledge that is not about one shop; rules and the candidate list in `knowledge/README.md`. No entries yet
runtime/      the single command line (`python -m runtime <command>`). A new command = one `_add_<name>` function in cli.py, listed in COMMANDS
core/         code
  shop.py       loads shop.yaml; the only source of the company scope
  db.py         the Redshift wrapper: SELECT-only check, scope injection, paging
  queries.py    every snapshot query, in one place
  snapshot.py   `snapshot` command
  check.py      `check` command
  leads.py      `leads --monitor`: lead definitions, states, funnel (reads the snapshot only)
tests/        unit tests; the Redshift runner is stubbed
shops/<shop>/ content, not code
  shop.yaml, rules.yaml, inventory-counts.yaml, services.yaml     exist now (rules.yaml is empty until piece 3a)
  playbooks/new-lead.yaml, playbooks/new-lead.md, attitudes.yaml, tags.yaml, memory/   later pieces
web/          the local page (`index.html`), copied from the Nick demo `01-main`; local only, never published. What was changed: `web/live-agent-notes.md`
data/<shop>/  real data, local only
  snapshot.sqlite   rebuilt whole by a pull; holds nothing else
  leads.json        written by `leads --monitor`
  state.sqlite, state.json, api-key   later pieces: ledger, conversation log, bookings, tags; what the page reads; the user's API key
```

The page is `web/` (pieces 2a and 2b), a local-only copy of the Nick demo's `01-main` (`../demos/nick/versions/01-main/`, which must not change). Read `web/live-agent-notes.md` before touching it; search `index.html` by name and read by line range, never whole.

## Working with the snapshot

- `snapshot.sqlite` is replaced whole on each pull. Put nothing else in that file: everything the agent writes goes to `state.sqlite`.
- Table `_snapshot_meta` has one row per table: row count, Redshift's count at pull time, date range, pulled-at time (UTC), and a note on how to filter it.
- `rsq.sh` prints NULL as an empty string, so NULL and empty string are both stored as NULL.
- Timestamps are text as Redshift returned them (UTC for `utc_*` columns). Columns ending in `_time` from the `ods_mysql_*` sources are epoch seconds. Appointment start and end times are minutes from midnight, shop local time.
- To add a table: add a `Query` in `core/queries.py` (explicit columns, a scope placeholder, a unique integer `key`), run `snapshot --only <name>`, and add its expected count to `inventory-counts.yaml` if the inventory has one.

## Leads

- All definitions (who is a lead, booked, the states, who is skipped, consent tiers, message codes) are at the top of `core/leads.py`. Change them there and nowhere else.
- `leads.json` is structured output for the page: funnel, counts, and one entry per lead (booked ones too) keyed by `customer_id`. It has no names, phones or emails; code that needs them joins the snapshot locally.
- States come from `classify(events)`. Six states exist: not contacted, contacted with no reply, replied but not booked, booked, opted out, handed off. Today events come from the snapshot's message history; the conversation log plugs in through `build(shop, extra_events=...)`.
- Message code meanings are inferred, not confirmed by engineering (`MESSAGE_CODES` in `core/leads.py`).

## Docs

Every document here is bilingual: `<name>.md` is the English master, `<name>.zh.md` mirrors it for the user. Update both together. Never read a `.zh.md` file or `../docs-zh/` as context. Paths written in `docs/` files start at the repository root (`growth-agent-runtime/...`) unless they name a sibling file.

Still outside this folder, by design: `../tools/rsq.sh` (the Redshift door, shared with other work) and the Nick demo `01-main` the page was copied from.
