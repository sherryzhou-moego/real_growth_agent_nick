# growth-agent-runtime

The user's own test version of a Growth Agent: a Python program on the user's Mac plus a local web page. Development shop: Liberty Dog Spa (`shops/liberty-dog-spa/`).

Scope: **one Autopilot, new lead follow-up.** A second agent (the customer simulator) plays the customer. Leads are tagged from their messages. The user can ask the agent questions as the shop owner (Ask panel). Out of scope: the other four Autopilots, a second shop, live or timed pulling from Redshift, any real sending.

Where to look: `INDEX.md` lists every document with when to read it; read it first and open only what the task needs. `docs/plan.md` is the plan and wins over this file where they differ. Progress (what is built) is in `README.md`, which is for people new to the project and is not required reading for a task. Details of each build piece are in `docs/handover/`.

## Hard constraints

- **Nobody real is ever contacted.** There is no SMS, email or call code in this project, and none may be added. The agent's messages go only to the customer simulator or stay as drafts. Calls, texts and emails are all simulated as written text.
- **Nothing is written to MoeGo.** Bookings, opt-outs, tags and rule changes are local rows only.
- **Redshift is read-only, and only the hand-run pull touches it.** `snapshot` is run by hand. Every other command, the page and every run read the local snapshot only: no live pulling, no timer. The pull goes through `core/db.py`, which calls `../tools/rsq.sh` and lets through one `SELECT` statement only; do not reach Redshift any other way.
- **One shop per run.** The company scope comes from `shops/<shop>/shop.yaml` and is added by code. A query without the scope placeholder, with a hard-coded id, or a caller that passes one is refused. The model cannot pass or change it.
- **What goes to the model is fixed by the table in plan section 2 and checked by code.** The user approved on 2026-12-22 sending real lead data to the Claude API, pseudonymised: leads are tokens, owner and pet names are placeholders filled in locally. Phones and emails never go; a code gate refuses any request that contains one. Read plan section 2 before writing any model call.
- **Real and simulated never mix.** Every local row carries `origin`: `real`, `simulated` or `typed`. The funnel and task counts use real rows only.
- **`data/` is real customer data**: names, phones, emails and message text. Local only, never committed (`.gitignore` covers it), never published, never copied elsewhere. `web/index.html` is tracked by git and must hold no customer data.
- **Counts only.** Do not print or paste customer names, phones or emails in command output, logs, docs, notes or reports to other sessions.
- **Guardrails are code.** Rules files and the model cannot switch them off. Every message is checked when it is queued and again when it is approved.
- Do not depend on MoeGo product code. What the product would do (sending, replies, booking) is simulated locally.

## Decisions that affect code

- **A lead** is every non-deleted record created from online booking, an intake form, a call or a text since 2026-07-17, whatever its type now.
- **Booked** = the lead has at least one real appointment, a cancelled one included; a record merged into another is followed.
- **Seven lead states**: not contacted, contacted with no reply, replied but not booked, booked, declined, opted out, handed off. "Declined" ends the playbook but is not a suppression.
- **Every timed message waits for the user's approval.** Replies inside a conversation go out on their own, except for an unhappy customer: those are held for the user. An angry customer or an open complaint gets no reply: the lead goes to the user.
- **Which leads are worked, and how a lead enters the playbook**: leads created inside the lead window (90 days); every worked lead starts at the first step, whatever its age; a lead the shop contacted in the last 3 days waits. The two numbers are `lead_follow_up` in the shop's `rules.yaml`, which the page's settings dialog saves through `POST /api/rules/lead-follow-up` (`content.save_follow_up`): that endpoint may change those two lines and nothing else.
- All of these are defined at the top of `core/leads.py`. Change them there and nowhere else.

## How to run

From this folder, with the virtual environment (`python3 -m venv .venv && .venv/bin/pip install -r requirements.txt` if it is missing):

```
.venv/bin/python -m runtime snapshot            # the hand-run pull into data/<shop>/snapshot.sqlite (about 25 minutes; --resume, --only a,b, --list)
.venv/bin/python -m runtime check               # compare the snapshot with the data inventory (counts only)
.venv/bin/python -m runtime leads --monitor     # lead funnel and open leads by state; writes data/<shop>/leads.json (--by-source: the channel table; leads --signals: booking rates per signal; leads --priority: leads per band, writes nothing)
.venv/bin/python -m runtime plan                # queue one draft per due lead and print counts; --dry-run writes nothing
.venv/bin/python -m runtime write               # the model writes the waiting drafts (needs the key saved in the page); --dry-run calls nothing
.venv/bin/python -m runtime tags                # lead tags, counts only. --propose: tag list from 200 threads; --approve; --run: tag the leads; --review: 30 to check (--dry-run calls nothing)
.venv/bin/python -m runtime slots --days 14     # open first-visit times and the backtest, from the snapshot (--service KEY; --book, --cancel: local test bookings)
.venv/bin/python -m runtime simulate            # conversations with simulated customers (needs the key). --auto-approve: run all to an end; --reset: back to the start; --dry-run, --limit N, --attitude KEY
.venv/bin/python -m runtime ask "question"      # the Ask panel in the command line (needs the key); leads as tokens. --tools: what the read tools return; --dry-run calls nothing
.venv/bin/python -m runtime serve               # the page on http://127.0.0.1:8775/ (runs plan first; --port N, --no-rebuild)
.venv/bin/python -m unittest discover -s tests  # tests; they never touch Redshift or a model (the model client is a stub)
```

`--shop <folder>` before the command picks another shop folder (default `liberty-dog-spa`). If the pull fails with an SSO or token error, ask the user to run `aws sso login --profile moego`.

## Layout

**Everything this project needs lives in this folder** (the user's decision, 2026-12-22; it will be handed to engineers). Do not add project files anywhere else in the repository. By design still outside: `../tools/rsq.sh` and the Nick demo `01-main` the page was copied from (it must not change).

```
INDEX.md      every document and when to read it
docs/         documents about this project; handover/ has one note per build piece
knowledge/    knowledge that is not about one shop; index and loading table in knowledge/README.md
runtime/      the single command line. A new command = one `_add_<name>` function in cli.py, listed in COMMANDS
core/         code
  shop.py, db.py, queries.py, snapshot.py, check.py    shop config, the Redshift door, the pull
  leads.py      lead definitions, states, funnel, the channel table and the history table (reads the snapshot only)
  content.py    loads the shop's playbook, rules and templates
  catalog.py    loads the shop's services.yaml: a service's length, who may perform it, its price (`get_service_prices`)
  guardrails.py every guardrail, the status rules included
  handling.py   a lead's status, complaint flag and tags with their rules, read from the ledger for the guardrails and the model calls; the user's answer to a "do not contact" tag
  ledger.py     state.sqlite: timed messages, the user's actions on them, events, suppression list, bookings, the conversation log, lead tags and each customer's status
  planner.py    `plan`: which lead is due which step
  priority.py   a lead's priority band and reason line from the `priority:` rules of rules.yaml; orders the work and changes nothing else; never ranks a lead the guardrails hold back
  slots.py      `slots`: open slots computed from the snapshot, and the backtest
  bookings.py   book and cancel a local booking (simulated or typed, never real); runs the guardrails
  approval.py   approve, edit, reject, comment on a waiting draft; runs the guardrails again
  memory.py     shops/<shop>/memory/feedback.jsonl: the user's edits, reasons and comments, scrubbed
  apikey.py     the user's API key: data/<shop>/api-key, owner-only; never in state.json, a log or the page
  outgoing.py   the outgoing check: refuses a model request that holds a phone, an email or an owner's name
  model.py      the only place that calls the Claude API (`send`); every request passes outgoing.py first
  knowledge.py  which knowledge entries a model call loads, rules part only
  tools.py      the read tools of plan 1.5 as code: lead card as a token, open slots, shop rules, memory
  writer.py     `write`: the model writes or rewrites a waiting draft; checks the answer; logs every call
  textclean.py  `clean_message`: web code, quoted old email and signature lines removed from a message before it is read for tags
  tags.py       `tags`: the tag list from sampled threads, tagging of leads (a tag's specifics, one status per customer and the complaint flag), the review file; drops sensitive tags and details
  conversation.py  the agent's side of a conversation: one incoming message, live tags, the reply call and its actions (reply, book, hand off, opt-out, declined), every reply checked before it is delivered
  simulator.py  `simulate`: the customer simulator, its personas, each lead's own clock, `--auto-approve`, `--reset`
  simedit.py    the page's editor of the simulator's customers: reads and saves the shop's attitudes.yaml, that file only
  chat.py       the page's side of a conversation: the user types as a customer (`typed`), hand-back to the simulator, advance one lead
  autorun.py    the page only: after an approval, runs that lead's simulated conversation in the background through chat.py; approves nothing. Its switch: data/<shop>/page-settings.json
  ask.py        `ask` and the page's Ask panel: the read tools, one model call, the check on an answer's figures, proposals. It cannot act
  settings.py   the fixed list of settings a proposal may change, the checks on a value, where each value stands in its shop file. Reads only
  changes.py    applies an accepted proposal to one value of one shop file, logs it, undoes it; the only code that writes for a proposal
  state.py      builds state.json, what the page reads
  serve.py      the local server
tests/        unit tests; the Redshift runner is stubbed
shops/<shop>/ content, not code: shop.yaml, rules.yaml, services.yaml, attitudes.yaml (the simulator's customers), tags.yaml (the statuses and the tag list, each tag with `needs`, `action`, `rule`), playbooks/, memory/
web/          the local page (index.html) and web/live-agent-notes.md
data/<shop>/  real data, local only: snapshot.sqlite, state.sqlite, leads.json, state.json, api-key (the user's key), tags-review.html
```

## Working rules

- **Snapshot**: `snapshot.sqlite` is replaced whole on each pull; put nothing else in it. To add a table, add a `Query` in `core/queries.py` and run `snapshot --only <name>`.
- **Ledger**: everything the agent writes goes to `state.sqlite`, through `ledger.session(shop)`, which rewrites `state.json` on exit. Nothing writes `state.json` directly.
- **Shop content**: values the user has not supplied yet are marked `DEFAULT` in the shop's files. Do not hard-code a shop's steps, hours or wording in `core/`.
- **Server**: `serve` binds to 127.0.0.1 only; do not make it configurable. Every endpoint, write endpoints included, keeps the host check.
- **Page**: read `web/live-agent-notes.md` before touching `web/index.html`; search it by name and read by line range, never whole. The page may show the owner's first name, pet name, breed and message text; never a last name, phone or email. Keep `mask()` on every text that goes to the page.
- **Model calls**: only `core/model.py` calls the API, and only through `send`, which runs the outgoing check. A new model call builds its request from `core/tools.py` (tokens and placeholders), loads its entries through `core/knowledge.py`, and logs with `Ledger.log_call`. Never read, print or log the API key; never make a live call in a test. Before a request carries real message text, ask `outgoing.real_messages_allowed(shop, call)` and scrub the text first; `use_message_text` in `shop.yaml` is the user's switch, do not change it.
- **Conversations**: every incoming message, simulated or typed, goes through `conversation.customer_says`; nothing else writes a reply. A reply is stored only after `guardrails.check_quote` and the placeholder checks pass. `Ledger.reset_simulated` (`simulate --reset`) must never remove what the user did: their actions on drafts, real tags, the tag list, the feedback file, the model log.
- **Simulated customers**: the page saves them through `POST /api/simulation/customers` (`simedit.save`), which may change the shop's `attitudes.yaml` and nothing else. It checks every field, refuses text that holds a phone or an email, and loads the new text with the simulator's own loader before writing. A test or a browser check never saves to a real shop's file.
- **Status and tag rules**: what a status, the complaint flag or a tag's `rule` makes the agent do is enforced in `core/guardrails.py`, never by a prompt. A tag alone never suppresses a lead: only the user's confirmation in "Needs you" does. Every reply is stored through `conversation.store`, which checks the rule again.
- **Ask panel**: `core/ask.py` only reads, logs its call and stores a proposal; it must call nothing that approves, sends, books, tags or writes a file (a test reads its source). Every figure in an answer must stand in the request; keep dates in words in a tool's text. A rule proposal names one setting from the fixed list in `core/settings.py` and a value that code checks; accepting it is applied by separate code (`core/changes.py`) after the user's click, never by the model call: one value of one shop file, logged in the ledger, with an undo. A setting of group B needs the user's second confirmation. Nothing `core/guardrails.py` enforces, `shop.yaml` or the API key may be added to that list.
- **Priority**: the band only orders the work; nothing that decides a step, a timing, a draft or a guardrail may read it. The day limits and the tags that count are the `priority:` section of the shop's `rules.yaml`, never code. `priority.rank` is called only after `priority.excluded` (the guardrails) let the lead through. The reason line is built by code and never holds message text; no model sets a band.
- **Message codes** in the snapshot are inferred, not confirmed by engineering (`MESSAGE_CODES` in `core/leads.py`).

## Docs

- Every document is bilingual: `<name>.md` is the English master, `<name>.zh.md` mirrors it for the user. Update both together. Never read a `.zh.md` file or `../docs-zh/` as context.
- Every document opens with one "Read this when ..." sentence, and `INDEX.md` has a row for it with the same sentence. Add both when you add a document.
- When a piece is done: progress goes in `README.md`, details in a new `docs/handover/` note. Change this file only if a rule, a command or a file location changed.
- The main session commits and pushes after checking each piece; build sessions do not.
