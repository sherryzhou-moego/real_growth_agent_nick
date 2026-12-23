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

## What exists now (pieces 1, 2a, 2b, 3a, 3b, 4, 5, 6, 7a, 7b, T1, T2, T3, T4 and 8 of the plan)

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
| Memory (3b) | `shops/liberty-dog-spa/memory/feedback.jsonl`: the user's edits, rejection reasons and comments, one per line, with placeholders in place of names and no phone or email. The model is given it every time it writes a draft; the Memory page shows it |
| API key (5) | You paste an Anthropic API key in the page (Memory, "Settings"). It is kept in one file, `data/liberty-dog-spa/api-key`, readable only by you, never in git, never in the page or `state.json`. The page shows only that a key is set and its last four characters |
| The model writes (5) | `core/writer.py`: one call to the Claude API per draft (model `claude-opus-5-6`). It replaces the placeholder wording of a waiting draft, or writes a new draft when you asked for a rewrite. **Every draft still waits for your approval.** With no key, drafts keep the placeholder wording and the page says so |
| What goes to the model (5) | Fixed by the table in plan section 2. Each lead is a token (`L-0007`); the owner's and the pet's names are placeholders filled in on your machine; no phone, no email, no real message text. The knowledge entries (rules part only), the shop's content, your saved feedback, a few real open times |
| Outgoing check (5) | `core/outgoing.py`, a guardrail in code: every request is searched before it leaves, and one that holds a phone number, an email address or an owner's name is refused and not sent |
| Model log (5) | Every call, and every refused request, is a row in the ledger (`model_calls`): exactly what was sent and what came back. The page shows it under Settings |
| `write` (5) | The same as the page's "Write with the agent" for every waiting draft, from the command line. `write --dry-run` builds each request and runs the outgoing check without calling anything |
| `tags` (6) | Lead tags, in two steps. `tags --propose`: the model reads 200 message threads, sampled from every customer who wrote something, and writes a tag list to `shops/liberty-dog-spa/tags.yaml` (names, descriptions and counts, never a quoted message) for you to edit and approve (`tags --approve`). `tags --run`: the model tags every lead in the snapshot, and only leads, one call per lead that has messages a person wrote; the other leads get "no signal" with no call. Each tag keeps a confidence and the message behind it. `tags --review` writes 30 tagged leads to a local file for you to check. Messages go to the model scrubbed: no phone, no email, no name. A tag is never about health, money, family, ethnicity or religion: code drops such a tag. Both steps wait for the API key; `--dry-run` shows what would be sent without calling anything |
| `simulate` (7a) | Conversations, in the command line. A second agent plays the customer for the task's leads the agent may contact (24 on the current data); who these customers are is in the row "Simulated customers" below, and every service family is covered. Each lead runs on its own clock: the timed message that is due is approved, delivered, and the customer answers; the agent asks the dog's weight and the service, quotes the catalog price, offers open times and books, or hands off, records an opt-out, or notes "not interested". Lead states, bookings and tags follow every message. `--auto-approve` approves each waiting timed message for the simulation so a run finishes on its own; without it a lead stops at its draft and waits for you. `--reset` puts the simulation back to its start and removes nothing you did. Nobody is contacted: every message is a row in the ledger |
| Conversations in the page (7b) | A lead's drawer has two tabs. **Overview** is as before, and its timeline now sums up the conversation, one line per message. **Chat** shows the whole history as chat bubbles, each with its channel, time and origin (real, simulated or typed), and a box where you type as that customer: the agent answers, and can book a time that then shows on the Schedule page. Typing pauses the simulated customer for that lead until you hand it back. An approved message can be delivered to the simulated customer from the page. Nobody is contacted |
| Text cleaning (T1) | `core/textclean.py`: before a message is read for tags, code removes web code, a quoted old email and signature lines such as "Sent from my iPhone". What is left is what the customer wrote; a message with nothing left counts as not written. The tag list, the tagger and the real past messages shown to the reply call all read the cleaned text, and the page shows it as the message behind a tag. On the current snapshot 407 of the 447 emails customers sent are changed by it, and the emails longer than 300 characters drop from 413 to 16. The snapshot itself is not changed |
| Channel table (T1) | `leads --monitor --by-source`: leads, booked, booked rate and not booked per source (online booking, intake form, call, text), then the leads that had not booked after one hour and how many booked later, the same for leads older than 30 days, and how many the shop texted and how many wrote. A second table splits by web source, known for 90 of the 581 leads only. A rate is shown only for 20 leads or more. Computed by code from the snapshot, real rows only, no model. The page shows the first table under the task's numbers |
| History table (T1) | `leads --signals`: booking rates per signal, over the leads that had not booked one hour after they came in (301 of 581; 66 booked later, 22%). Signals: the lead's age, a pet or a weight on file, the source, whether the customer wrote, whether the staff texted, and a few more. A signal counts only if it happened before the booking; a group under 30 leads is marked "small". Code only, counts and rates only. Since piece T2 it also prints one row per tag and per status, counted only when the message behind it is older than the booking; those rows come from the tagger and every group is small |
| Tag specifics (T2) | A tag can carry what exactly it is about. In `shops/liberty-dog-spa/tags.yaml` each tag has `needs`: `times` (the tagger adds days of the week and a part of the day, for example "Sat, morning"), `note` (one short phrase in the model's words, for example "no shaving") or `none`. Code drops a phrase that holds a phone, an email, a name, a placeholder or a sensitive word; the tag stays, shown as "specifics missing". After the run of 2026-12-22: 67 of the 581 leads carry a tag, 97 tags in all, 9 of them with specifics ("Limited times" on 4 leads, "States services wanted" on 5), none missing, no phrase dropped |
| Customer status (T2) | One status per customer, apart from the tags: satisfied, neutral, confused, unhappy or angry, read by the tagger in the same call, or unknown when the customer wrote nothing. Beside it a yes or no, open complaint, which a word scan in code can add (refund, complaint, bad review and the like) but never remove. A status does not wear off: it shows the date of the message behind it and you can clear it in the lead drawer; the next message from the customer sets it again. Real history and a test conversation each keep their own row, and a conversation never overwrites the real one. After the run of 2026-12-22: satisfied 15, neutral 131, confused 2, unhappy 1, angry 0, unknown 432; open complaints 0. Nothing acts on the status yet: the rules are piece T3 |
| Tag list format (T2) | `tags.yaml` now has a `statuses` section (the five keys are fixed by code; the wording is yours) and, per tag, `needs`, `action` (one sentence telling the agent what to do; 15 of the 18 tags have one, 3 are a description only) and `rule` (4 tags: `hand_off`, `confirm_stop`, `no_nudge`, `prefer_slots`). Actions and rules are written down and counted by `tags`, and used from piece T3 on |
| Status rules (T3) | What a status makes the agent do, enforced in code (`core/guardrails.py`), whatever the model writes. **Angry, or an open complaint**: the lead goes straight to you; the agent does not reply (the customer gets the shop's fixed hand-off line) and no timed message is drafted. **Unhappy**: no nudge is drafted, and every reply the agent writes is held for your approval instead of going out. The rules run when a message is queued, when you approve it, when it is about to be delivered, and just before a reply is stored |
| Tag actions and rules (T3) | Each tag's `action` in `tags.yaml` is given to the agent as an instruction, in replies and in timed messages, with the tag's specifics. Five tags also have a `rule` that code enforces: "Complained before" goes to you, "Not booking now" gets no nudge, "Limited times" puts the open times that fit first, "Asks about price" lets a timed message state the catalog price once weight and service are known, and "Asked not to contact" is below. The 3 tags with no action are shown and not used |
| "Do not contact" tags (T3) | A tag alone never puts a lead on the suppression list. A lead tagged "Asked not to contact" becomes an item in the page's "Needs you": you press "Confirm: do not contact" (the lead joins the local suppression list) or "Not a stop request" (the tag is removed). Until you answer, nothing is drafted for that lead. A real STOP word still suppresses at once, as before |
| First message with no messages (T3) | For a lead who wrote nothing and was not written to, the request names what the record holds (left the booking at choosing a time, left it earlier, an intake form with a pet, or only the source) and whether the booking system's automatic text already went out. The message says only that. The openings per case are a table in `playbooks/new-lead.md`, marked DEFAULT. The drawer says "No messages yet" and what is known, instead of "No signal" |
| Lead priority (T4) | Every open lead gets a band, High, Medium or Low, and one line of reason ("New: came in 5 hours ago", "Pet and weight on file, 12 days old"). Fixed rules set it; no model gives a score, and the reason is built by code, never from message text. The rules (the day limits, which tags count, the order inside a band) are the section `priority:` of `shops/liberty-dog-spa/rules.yaml`, all marked DEFAULT: change them there. **Only the lead-age rules and the pet-and-weight rule are backed by the shop's history; the others are your judgment, not measured.** The band only orders the work: the lead list in the page, the drafts waiting for you, and the order `plan` and `write` go through leads. It changes no step, timing, draft or guardrail: a High lead without consent still gets no draft. Outside the ranking, decided by the guardrails before any rule is read: leads who opted out, a "do not contact" tag you have not answered, an angry customer, an open complaint. Attitude and value (several dogs, a named service) move a lead inside its band only. On the current snapshot: 41 ranked (High 2, Medium 25, Low 14), 2 outside the ranking. Details: `docs/handover/piece-t4-handover.md` |
| Price guardrail (7a) | Every reply is checked by code before it is stored as delivered: an amount that is not a catalog price, or a promised discount, is never delivered. The agent is told why and asked again; after four tries the lead is handed to a person |
| `slots` (4) | Computes the open first-visit times of the next 14 days from the snapshot: staff availability inside the shop's hours, minus booked services and calendar blocks that are not cancelled, minus the local bookings. Prints them by day and staff, then the backtest: how many real booked services start inside the computed availability (pass mark 95%; on the current snapshot 96.9%, so slots are "verified"). It writes nothing |
| Bookings (4) | A booking is a row in the ledger, marked `simulated` or `typed`, never `real`, and nothing is written to MoeGo. **The same slot cannot be booked twice**: a guardrail checks every booking against the computed open slots and the ledger refuses an overlap. A booking is a test made by hand (the Schedule page, or `slots --book`) or one the agent made in a simulated conversation (`simulate`) |
| `serve` | The local server for the page, on 127.0.0.1 only. It rebuilds `leads.json`, runs `plan`, writes `data/liberty-dog-spa/state.json`, then serves `web/` and the page's data. Its only write requests are the four approval actions, the two booking actions (book a test, cancel), saving, testing or removing the API key, and "write this draft", accepted from its own page only. It sends nothing to a customer |
| Page | `web/index.html`: the local page, copied from the Nick demo `01-main`. Local only, never published. It shows the real leads the agent works on, their states and counts, and the date the data is from. What was changed: `web/live-agent-notes.md` |
| Ask panel (8) | The chat on the right of the page ("Ask"), and `ask "question"` in the command line: you ask as the shop's owner, the agent answers from the data. Code runs 12 read tools first (the list of settings a proposal may change, the funnel and the channel table, the history table, the task's leads as tokens, drafts, "Needs you", open times, local bookings, tags and statuses, memory, simulated results, proposals; plus the card of a lead you name), one model call words the answer, and code checks it: a figure that is in no tool result is not shown. Names you type are replaced by lead tokens before anything leaves; the page puts first names back. It cannot act: it approves, sends, books and changes nothing. A change you ask for is saved as a proposal with Accept and Decline; what accepting does is in the next row. Anything outside the new-lead follow-up gets "I can't help with that here". Details: `docs/handover/piece-8-handover.md` |
| Applied proposals (apply-proposals) | Accepting a proposal now really changes the shop's rules, for a fixed list of 11 settings (`core/settings.py`). Applied as soon as you accept: the lead window, the wait after the shop's last contact, the wait before a step, a step's channel, the priority day limits and the tags that count, the slot interval, the default service. Applied after a second screen that shows the old value, the new value and how many leads it touches: whether a later step is a nudge or a check-in, a tag's rule (none, no nudge, prefer times), a step's placeholder text. The Ask call only names a setting and a value; code checks both, and separate code (`core/changes.py`) writes that one value into the shop's file after your click, then rebuilds the lead list and the plan. Every applied change is a row in the ledger and has an Undo in the Ask panel. Never through a proposal: consent and opt-out, the sending hours and every other guardrail, the tag rules that send a lead to you or hold it, what goes to the model, the API key; asking for one gets a fixed sentence. Not settings yet, so not proposable: the number of steps, and who is skipped beyond the fixed list. Proposals stored before this, and "remember this" notes, are recorded only. Details: `docs/handover/apply-proposals-handover.md` |
| Reset button | "Reset the simulation" on the Memory page, in the card "Settings · Simulation". It does what `simulate --reset` does, with the same code, after you confirm; it then shows counts of what was removed. No model call. Refused while a simulated conversation is running |
| Approve, then the conversation runs (auto-sim) | Approving a draft in the page now also delivers it to that lead's simulated customer and runs the lead's conversation in the background, with no second click. The lead shows "Simulated conversation in progress…" and the page updates when it is over. It stops where a conversation always stops: an ending, something that needs you, or the next timed message, which waits for your approval as before. Conversations run one at a time. A switch on the Memory page (card "Settings · Simulation", on by default, saved in `data/<shop>/page-settings.json` on this computer) turns it off. If it fails (no key, a model error) the lead says why and the draft stays approved. The command line is unchanged |
| Simulated customers (sim-replies) | Who the simulator plays is one file you can edit: `shops/liberty-dog-spa/attitudes.yaml`. It holds 22 customers, each as plain fields: background, what they want, their situation, how they reply, a weight, whether they answer at all, whether they mean to book, and which tags and status they are meant to show (`reaches`). 9 mean to book (only free Saturday mornings, asks the price, wants a named groomer, dog afraid of the dryer, wants it today or tomorrow, heard good things, cancelled before, unsure which service, slow and text only); 7 answer and do not book (wants to see the shop first, comparing shops, after payday, not now, two dogs, will book on the website, would rather talk on the phone); 5 need care (asks not to be contacted, replies STOP, unhappy, angry, complains); 1 never answers. Together they are meant to show all 18 tags, all 5 statuses and the complaint flag. `settings.reply_share` (0.9, a `DEFAULT` guess) is the share of simulated leads that answer; `settings.leads` (24, a `DEFAULT` guess) is how many leads get a customer. On the current data: 24 leads, 22 answer, 2 never do, 10 mean to book. In the page, "Booked by the agent" on the lead task now counts the leads a simulated or typed conversation booked, marked with the origin and "not a real booking"; the real numbers beside it do not move. Details: `docs/handover/sim-replies-handover.md` |
| Lead window and entry rule (window-3mo) | The agent works leads created in the last 90 days (it was 30). Every worked lead starts at the playbook's first step, whatever its age, and later steps count from the agent's own earlier step; a lead the shop wrote to or called in the last 3 days waits until 3 days have passed. The two numbers are `lead_follow_up` in `shops/liberty-dog-spa/rules.yaml`, and the settings dialog of the task (Autopilot, Settings) reads and saves them: "How long ago" in the Who pane and "Last contact" in the first step. The rest of that dialog is still the demo's and changes nothing real. Details: `docs/handover/window-3mo-handover.md` |
| Editing the simulated customers (sim-settings) | The card "Settings · Simulated customers" on the Memory page shows what the simulation plays and lets you change it: the two numbers (simulated leads, reply share) and every kind of customer with its name, background, what they want, their situation, how they reply, weight, whether they reply, whether they mean to book, and the tags and status they are meant to show. You can edit a kind, add one and remove one. A save writes `shops/liberty-dog-spa/attitudes.yaml` and nothing else; every field is checked, a text with a phone number or an email address is refused, and a file the simulator could not load is never written. A change applies to the next simulation run; conversations already recorded are not rewritten (reset the simulation to deal the customers again). No model call. Details: `docs/handover/sim-settings-handover.md` |
| Tests | 515 tests (17 of them for approve-then-conversation: the run after an approval, nothing approved by it, the switch, each failure, one conversation at a time, a reset refused during a run; 19 of them for applying a proposal: every listed setting, every refusal, nothing of the fixed items can change, accept, confirm, undo, the endpoints; 26 of them for the page's editor of the simulated customers: what is shown, each kind of save, what stays in the file, every refusal, the endpoint; 14 of them for the lead window and the entry rule; 16 of them for the simulated customers: the file's fields, every tag and status reached, the reply share, a customer who never answers, a customer who books all the way and what the page data then shows; 5 of them for the reset button; 35 of them for piece T4: each rule of each band with its reason line, the order inside a band, a changed rules file, the leads outside the ranking under a rules file that makes every lead High, real and conversation rows kept apart, and proof that the band changes no decision of `plan`; 29 of them for piece 8: each Ask tool, what the Ask call receives, the outgoing check on it, a figure no tool returned, a question the data cannot answer, a stand-in model that tries to act, a proposal stored and not applied, the endpoints; 47 of them for piece T3: each status and tag rule, also when the stand-in model answers the opposite, held replies, the "Needs you" confirmation, the price in a timed message, the first message for a lead with no messages, the outgoing check on the new inputs; 21 of them for piece T2: a tag's specifics and the checks on a phrase, the status and the complaint scan, the ledger rows and clearing, the new `tags.yaml` format, the drawer's data; 19 of them for piece T1: text cleaning on made-up emails, the channel table, the history table; 21 of them for the page's conversations: typing as a customer, pause and hand-back, the three endpoints): the SELECT-only rule, the company scope, the lead definitions, the page's data (`state.json`), the local server, every guardrail (allowed and blocked), the ledger, the plan, every approval action and endpoint with its refusals, open slots, the backtest, bookings and the double-booking guardrail, the outgoing check, the API key file and the model's writing with a stand-in for the model, the tag list, the tagger and the tags in the page's data, and the conversations: the price lookup, the price guardrail, each of the agent's actions, the STOP and complaint paths, live tags, the simulator's run and `--reset` |

A model is called only when you saved a key and ask for a draft, press Test, run `tags --propose`, `tags --run` or `simulate`, use a lead's Chat tab or "Deliver to the simulated customer" in the page, approve a draft in the page while the switch "Run the simulated conversation when I approve a message" is on, or ask a question in the Ask panel (or with `ask`); the tests never call one. Nothing pulls from Redshift on its own: to see newer data, run `snapshot` again by hand.

## How to run

From this folder:

```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # first time only
.venv/bin/python -m runtime snapshot
.venv/bin/python -m runtime check
.venv/bin/python -m runtime leads --monitor
.venv/bin/python -m runtime plan
.venv/bin/python -m runtime write --dry-run
.venv/bin/python -m runtime tags
.venv/bin/python -m runtime slots --days 14
.venv/bin/python -m runtime simulate --dry-run
.venv/bin/python -m runtime ask --dry-run
.venv/bin/python -m runtime serve
.venv/bin/python -m unittest discover -s tests
```

- `simulate` plays the simulated customers and needs the API key. `simulate --dry-run` only shows who would be simulated, as counts. `simulate --auto-approve` runs every simulated lead to an end; `--limit 2` plays two leads, `--attitude complains` only the leads with that attitude. `simulate --reset` puts the simulation back to its start. See "Conversations" below.
- `ask "How many leads booked?"` asks the agent as the shop's owner and prints the answer with leads as tokens, never names; it needs the API key and costs about 5 US cents a question. `ask --tools` prints what the read tools return (counts and tokens) and calls nothing. `ask --dry-run` builds the request and runs the outgoing check, calls nothing and writes nothing.
- `snapshot` takes about 25 minutes. It builds a new file and swaps it in only when every table succeeded, so a failed run keeps the previous snapshot. After a failure, `snapshot --resume` pulls only the tables that are still missing.
- `snapshot --only customers,pets` refreshes some tables. `snapshot --list` shows the table names.
- If it fails with an SSO or token error, run `aws sso login --profile moego` and try again.
- `leads --monitor --all` lists every lead that has not booked, not only the ones the agent works on. Leads are shown by id only.
- `leads --monitor --by-source` prints the channel table instead: leads, bookings and rates per source, then per web source. `leads --signals` prints the history table: booking rates per signal. Both read the snapshot only and print counts and rates, never a lead.
- `leads --priority` prints the open leads per priority band and per matched rule, and how many are outside the ranking and why. Counts only; it writes nothing. `leads --monitor` prints the same block after its tables.
- `plan --dry-run` shows what `plan` would queue and writes nothing. Running `plan` twice queues nothing new. A draft is queued with a fixed placeholder wording (`shops/liberty-dog-spa/playbooks/new-lead-templates.yaml`); the model then writes its own in its place.
- `write` has the model write every waiting draft that still has the placeholder wording, and rewrite the ones you commented on. It needs the API key saved in the page and prints counts only. `write --dry-run` calls nothing and writes nothing: it builds each request and says how many would be sent and how many the outgoing check would refuse. `write --limit 3` stops after three drafts.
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
| Memory, "Settings": the API key (set or not, last four characters), the model, whether real message text may go to the model, and the log of what went to the model | The key file, the ledger |
| Schedule: the bookings made in this test (day, time, groomer, pet, lead, service, where it came from, origin), then the open first-visit times by day and groomer, with the backtest result | The ledger and the snapshot |

A test booking on the Schedule page: click an open time, choose a lead or "no lead", then "Book as a test". The booking appears in the table marked "typed", and that time is no longer offered. "Cancel" frees it again. A test booking for a lead shows that lead as booked (typed) and ends its follow-up, so a waiting draft of that lead is withdrawn; the real numbers do not change. The shop's real appointments are never listed, only counted per day.

Letting the agent write (piece 5):

1. Open Memory. Under "Settings", paste your Anthropic API key and press "Save key", then "Test". The test makes one small call and says whether the key works with the model.
2. Open the Dashboard. On top of "Needs you", press "Write N drafts with the agent", or press "Write with the agent" under one draft. Each draft takes a few seconds. The new wording appears in the draft, marked "Written by the agent", with the agent's one-line note. It still waits for you.
3. "Ask for a rewrite" on a draft: write what should change. The agent writes a new draft at once, and that one waits for your approval again. Your comment is kept in Memory and given to the agent for every later draft.
4. "Show what went to the model" under Settings lists every call: the request and the answer.

If the agent cannot write a draft (no key, the API refused, the outgoing check found a phone, an email or a name), the draft keeps its wording and the reason is shown on it.

Lead tags (piece 6), from `growth-agent-runtime/`, after a key is saved:

1. `.venv/bin/python -m runtime tags --propose`: five model calls. It prints the proposed tags with counts and writes `shops/liberty-dog-spa/tags.yaml`.
2. Open that file. Change a label or a description, delete a tag, add one. Then `.venv/bin/python -m runtime tags --approve`.
3. `.venv/bin/python -m runtime tags --run`: one call per lead with messages (242 on the current snapshot; the other 339 leads get "no signal" with no call). `--limit 20` tags a first 20; run it again later and it goes on where it stopped.
4. `.venv/bin/python -m runtime tags --review`, then open `data/liberty-dog-spa/tags-review.html` in a browser: 30 leads, each with its tags, the message behind each tag and the messages a person wrote. Tick right, wrong or missing for each. Do this before the tags are relied on.
5. In the page, a lead's drawer shows "Lead tags": each tag with its confidence and origin; click one to see the message behind it. A lead that was not tagged yet says so.
6. Since piece T2 (restart `serve` if it was started before): a tag shows its specifics on the chip ("Limited times: Sat, morning"), and above the tags a row "Status" shows the customer's status, the date it holds since, and "Open complaint" when that flag is set. Click it for the message behind it and the button "Clear status". The review file of step 4 shows the specifics and the status too. `tags` alone prints leads per status and, per tag, how many have their specifics.

7. Since piece T3 (restart `serve`): the Dashboard's "Needs you" also lists "do not contact" tags to confirm, leads that go straight to you by status, and replies held for you. `plan --dry-run` prints how many leads each rule holds; `tags` prints leads per rule.
8. Since piece T4 (restart `serve`): on Autopilot the lead list opens sorted by priority, "Needs you" leads first, then High, Medium, Low; each lead shows its band and one line of reason under its name, and its drawer has a "Priority" row. The box "Lead priority" above the channel table has the counts and the rules with what backs each. Pick another order with "Sort".

`.venv/bin/python -m runtime tags` with no option prints where things stand, counts only. If the tagger proposes a tag that is not on the list, it is listed there and applies only after `tags --accept KEY`.

Conversations (piece 7a), from `growth-agent-runtime/`, after a key is saved:

1. `.venv/bin/python -m runtime simulate --dry-run`: which leads get a simulated customer (24 on the current data), how many answer and how many never do, by attitude, service wanted, starting state and source. Nothing is called.
2. `.venv/bin/python -m runtime simulate`: each simulated lead goes as far as its next timed message. A draft you have not approved stops the lead there ("waiting for your approval"); approve it in the page and run the command again. A message you approved is delivered to the simulated customer and the conversation runs.
3. `.venv/bin/python -m runtime simulate --auto-approve`: the same, but every waiting timed message of a simulated lead is approved for the simulation, so all of them run to an end unattended. **This uses up your waiting drafts for those leads** until you reset: they show as delivered, and the approval is recorded as the simulation's, not yours.
4. It prints counts only: how each conversation ended, the lead states before and after with the simulation laid over the real ones, simulated bookings, tag rows, and the model calls with their tokens. The real funnel and task counts never move. Simulated bookings show on the Schedule page.
5. `.venv/bin/python -m runtime simulate --reset`: conversations, simulated bookings, opt-outs, hand-offs, tags and clocks go, and each timed message goes back to where you left it (a draft, or approved if you approved it). Your own approvals, edits, comments and rejections, the feedback file, real tags, the tag list and the model log stay.

Live tags need the approved tag list (`tags --approve`); without it the conversations run and no tag is written.

Conversations in the page (piece 7b), after a key is saved. Restart `serve` if it was started before this piece:

1. Open a lead in Autopilot, New lead follow-up. The drawer has two tabs, Overview and Chat.
2. Chat: read the whole history as bubbles. Each one says who wrote it, the channel, the time and the origin: `real` (from the shop's history), `simulated` (the agent or the simulated customer) or `typed` (you).
3. Type as the customer in the box and press Enter. The agent answers in a few seconds. Ask for a time and accept one: the booking shows on the Schedule page, marked `typed`.
4. If a simulated customer plays that lead, typing pauses it. "Hand back to the simulator" lets it answer again.
5. Approve a draft on the Overview tab or in "Needs you": the message reaches the simulated customer by itself and the conversation runs in the background until it ends, needs you, or the next draft waits for you. The lead shows "Simulated conversation in progress…" meanwhile; several approvals run one after the other. The first time, this picks the simulated customers. Each conversation makes about 3 to 6 model calls. To deliver by hand instead, untick "Run the simulated conversation when I approve a message" on the Memory page (card "Settings · Simulation"); then press "Deliver to the simulated customer" after approving. That button also stays as the retry when a run failed.
6. A conversation that has ended has no box. "Reset the simulation" on the Memory page (card "Settings · Simulation"), or `.venv/bin/python -m runtime simulate --reset`, starts again.

Real counts never move: typed and simulated results are shown with their origin and kept out of the funnel.

Approving a draft:

| Button | What happens |
|---|---|
| Approve | The draft becomes "Approved · not delivered". Nothing is sent |
| Edit | Change the wording, then "Save and approve". The first wording is kept and shown as "Before your edit" |
| Ask for a rewrite | Write what should change. With an API key set, the agent writes a new draft at once and it waits for your approval again. With no key the draft waits for a rewrite until you add one and press "Write the rewrite now" |
| Reject | Give a reason. That step is dropped for that lead and `plan` does not queue it again |

One action per draft: a second one is refused. If a guardrail blocks the lead by the time you approve (say it opted out), the approval is refused, the draft is withdrawn and the page says why.

- The page shows the owner's first name, the pet's name and breed, and message text. It never shows a last name, a phone or an email; phone numbers and email addresses inside a message are replaced with `[phone]` and `[email]`.
- The page asks the server for changes every 3 seconds, so a new `state.json` shows up without a reload. It shows newer shop data only after a new hand-run `snapshot` and a restart of `serve`.
- Leads, their messages and every count are marked `real`. The agent's drafts are marked `simulated` and are kept out of the real counts. Nothing has been sent, approved drafts included.
- The Ask button on the top right opens the Ask panel (piece 8; restart `serve` if it was started before). Click a topic or type a question; a change you ask for appears under the chat as a proposal with Accept and Decline. Accept changes the setting it names in the shop's file (some settings show a confirmation screen first); "Applied changes" under the chat lists what was changed, each with Undo. The chat is kept in the page only: a reload empties it, the proposals and the applied changes stay.
- Still the demo's own content: the task's steps and Settings, and "Passed on to you" on the Dashboard.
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
| Worked on | Not booked, from online booking or an intake form, created inside the lead window (90 days, "the last 3 months": `lead_follow_up.window_days` in the shop's `rules.yaml`), still a lead record, and no other record with the same phone has an appointment |
| How a lead enters | Every worked lead starts at the first step of the playbook, whatever its age. A lead the shop wrote to or called in the last 3 days (`lead_follow_up.wait_after_shop_contact_days`) waits until 3 days have passed. Both numbers can be changed in the page: Autopilot, Settings, "How long ago" and "Last contact" |
| Consent | "explicit" (marketing texts allowed and consent recorded), "flag only" (allowed, no consent record) or "none" (cannot be texted). Without permission no call, text or email is drafted |

## Reading the `check` output

| Verdict | Meaning |
|---|---|
| MATCH | Same number as the inventory |
| DRIFT | Within 1% (at least 3 rows): normal daily movement |
| EXPLAINED | Outside that, with a known reason printed below the table |
| DIFFERENT | Outside that with no known reason: look into it |
