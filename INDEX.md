# Index of documents

Read this when you need to find which document answers a question, or when you add, move or remove a document in this project.

Every English document is listed here with its "read this when" sentence. The sentence is the same as the line directly under the document's title: change both together. Each document has a Chinese twin at the same path ending in `.zh.md`, for the user only (AI does not read it); `CLAUDE.md` has none. Paths start at this folder.

When you add a document: open it with one "Read this when ..." sentence under the title, write its `.zh.md` twin, and add its row here and in `INDEX.zh.md`.

| Document | Read this when |
|---|---|
| **Project root** | |
| `CLAUDE.md` | Loaded by every session, so it has no opening sentence: the hard constraints, the commands, the folder layout and the rules for code. |
| `README.md` | Read this when you first open the project or need to know what is built so far, how to run it, and what each command and the page show. |
| `INDEX.md` | Read this when you need to find which document answers a question, or when you add, move or remove a document in this project. |
| **`docs/`: about the project** | |
| `docs/plan.md` | Read this when you start any build piece or need a design decision (scope, hard constraints, guardrails, what each model call receives, the build sequence, open questions); it wins over every other document here. |
| `docs/plan-review.md` | Read this when you want to know why the plan was rewritten on 2026-12-22 or whether an objection to it was already raised; it reviews an older version of the plan, so do not build from it. |
| `docs/services-research.md` | Read this when you need the evidence behind Liberty Dog Spa's services, prices and what first-time customers book, or before you change `growth-agent-runtime/shops/liberty-dog-spa/services.yaml`. |
| `docs/nick-data-inventory.md` | Read this when you need to know which Redshift tables and columns hold the shop's data, how many rows to expect, or what is still unconfirmed with engineering, for example before you add a snapshot query or read a `check` result. |
| `docs/feature-list.md` | For the user only. AI sessions must not read it: it is not context for any task, and neither is its Chinese page `docs/feature-list.zh.html`. |
| `docs/tag-change-plan.md` | Read this when you schedule or build the changes that make lead tags usable by the agent (a note on a tag, one status per customer, email cleaning, leads with no messages, the channel table, an action per tag, lead priority), or need the reason behind one of them. |
| **`docs/handover/`: notes the build sessions left** | |
| `docs/handover/main-session-handover.md` | Read this when you take over as the main session for this project: where the build stands, how the user wants the work run, and what is still open. |
| `docs/handover/piece-1-handover.md` | Read this when you work on the snapshot, `check` or the lead monitor (piece 1), or need the data traps piece 1 found: consent columns, message codes, tables not to rely on. |
| `docs/handover/piece-2b-handover.md` | Read this when you change the local server, `state.json` or how the page shows real leads (piece 2b), or when you start piece 3a. |
| `docs/handover/piece-3a-handover.md` | Read this when you change the playbook or rules files, the ledger, a guardrail or the plan command (piece 3a), or when you start piece 3b. |
| `docs/handover/piece-3b-handover.md` | Read this when you change how a draft is approved, edited, rejected or commented on, the server's write endpoints or the shop's memory file (piece 3b), or when you start piece 4 or piece 5. |
| `docs/handover/piece-4-handover.md` | Read this when you change how open slots are computed, the backtest, local bookings, the double-booking guardrail or the Schedule page (piece 4), or when you start piece 7a, which books from a conversation. |
| `docs/handover/piece-5-handover.md` | Read this when you change how the model writes a timed message, the API key setting, the outgoing check, what a model call receives or the model log (piece 5), or when you start any later piece that calls the model (6, 7a, 8). |
| `docs/handover/piece-6-handover.md` | Read this when you change how the tag list is proposed, how leads are tagged, the tag rows in the ledger or the tags in the lead drawer (piece 6), or when you start piece 7a, which updates a lead's tags during a conversation. |
| `docs/handover/piece-7a-handover.md` | Read this when you change the customer simulator, the reply call and its actions, the price guardrail, live tags, a lead's clock or `simulate --reset` (piece 7a), or when you start piece 7b, which shows the conversations in the page. |
| `docs/handover/piece-7b-handover.md` | Read this when you change the lead drawer's Overview and Chat tabs, typing as a customer, the simulator's pause and hand-back, the three conversation endpoints or the chat data in `state.json` (piece 7b), or when you start piece 8. |
| `docs/handover/piece-t1-handover.md` | Read this when you change how message text is cleaned before tagging, the channel table (`leads --monitor --by-source`) or the history table (`leads --signals`) (piece T1), or when you start piece T2, which tags the leads again, or piece T4, which sets the priority rules from the history table. |
| `docs/handover/piece-t2-handover.md` | Read this when you change a tag's specifics, the customer status and its complaint flag, the `statuses`, `needs`, `action` or `rule` fields of `tags.yaml`, or the status row of the lead drawer (piece T2), or when you start piece T3, which makes the agent act on tags and statuses. |
| `docs/handover/piece-t3-handover.md` | Read this when you change what a status, the complaint flag or a tag's rule makes the agent do, held replies, the "do not contact" confirmation in "Needs you", the price in a timed message or the first message for a lead with no messages (piece T3), or when you start piece T4, which ranks the leads. |
| `docs/handover/piece-t4-handover.md` | Read this when you change how leads are ranked: the bands, the `priority:` section of `rules.yaml`, the reason line, which leads stay outside the ranking, the working order of `plan` and `write`, or the band in the page and in the Ask panel (piece T4). |
| `docs/handover/piece-8-handover.md` | Read this when you change the Ask panel: its read tools, what the Ask call receives, the check on an answer's figures, proposals and what accepting one does, the three Ask endpoints or the chat in the page (piece 8), or when you start piece T4 (lead priority) or piece 9 (review and report). |
| `docs/handover/reset-button-handover.md` | Read this when you change how the simulation is reset from the page: the "Reset the simulation" button, its endpoint `POST /api/simulation/reset`, or the counts a reset reports. |
| `docs/handover/window-3mo-handover.md` | Read this when you change which leads the agent works on (the lead window), how a lead enters the playbook, the wait after the shop's last contact, the `lead_follow_up` section of `rules.yaml`, its endpoint `POST /api/rules/lead-follow-up`, or the two real controls of the settings dialog "New lead follow-up". |
| `docs/handover/sim-replies-handover.md` | Read this when you change who the customer simulator plays: the customers in `shops/liberty-dog-spa/attitudes.yaml` and their fields, the reply share, how customers are dealt to leads, the customer who never answers, or the "Booked by the agent" number in the page; or when you build the page that edits these customers. |
| `docs/handover/sim-settings-handover.md` | Read this when you change how the simulator's customers are shown or edited in the page: the card "Settings · Simulated customers" on the Memory page, `core/simedit.py`, the endpoint `GET` and `POST /api/simulation/customers`, or the checks on a save to `shops/<shop>/attitudes.yaml`. |
| `docs/handover/auto-sim-handover.md` | Read this when you change what happens after the user approves a draft in the page: the background run of that lead's simulated conversation (`core/autorun.py`), the switch "Run the simulated conversation when I approve a message", the endpoint `GET` and `POST /api/simulation/auto-run`, the "in progress" line on a lead, or the refusal of a reset while a conversation runs. |
| `docs/handover/apply-proposals-handover.md` | Read this when you change what accepting a proposal does: the fixed list of settings a proposal may change (`core/settings.py`), the write and its undo (`core/changes.py`), the second confirmation screen, the endpoints `POST /api/proposals/<id>/accept`, `/confirm`, `/decline` and `POST /api/changes/<id>/undo`, the ledger table `rule_changes`, or the "Applied changes" list in the Ask panel. |
| `docs/handover/lead-definition-finding.md` | Read this when you need the history of how "lead" and "booked" were defined and matched to the demo's numbers; the definitions in force are at the top of `growth-agent-runtime/core/leads.py`. |
| `docs/handover/services-research-handover.md` | Read this when you need the short version of the services research (row filters, traps, key counts) without opening the full `growth-agent-runtime/docs/services-research.md`. |
| **`knowledge/`: what the agent knows that is not about one shop** | |
| `knowledge/README.md` | Read this when you add or change a knowledge entry, or need to know which entries each model call loads. |
| `knowledge/agent-standards.md` | Read this when you build or review any model call that writes for the shop (timed message, reply, review write-up, Ask panel) and need the conduct rules: what a good message is, how to treat the owner's edits, what may be claimed as a result. |
| `knowledge/new-lead-follow-up.md` | Read this when you build or review the call that writes a timed message, or the playbook's steps: what the first contact says, how later steps differ, when to write nothing and stop. |
| `knowledge/conversation-handling.md` | Read this when you build or review the call that replies in a conversation: when to ask, quote, offer a time, book, stop or hand off. |
| `knowledge/consent-and-opt-out.md` | Read this when you need to decide whether a lead may be messaged on a channel, what every text and email must carry, or what to do when a customer asks to stop. |
| `knowledge/grooming-basics.md` | Read this when the reply call needs grooming facts: haircut or bath for a coat, how to talk about matting, which questions are not the agent's to answer. |
| **`shops/liberty-dog-spa/`: the shop's content** | |
| `shops/liberty-dog-spa/playbooks/new-lead.md` | Read this when you change how the agent's messages for this shop should sound, or need to know which wording defaults the shop has not confirmed yet. The model that writes a timed message is given this file whole. |
| **`web/`: the local page** | |
| `web/live-agent-notes.md` | Read this when you are about to change `web/index.html`: what differs from the demo's `01-main`, where the page reads its lead data, and how to preview it. Piece 2a's hand-over is this file. |

Which knowledge entries each model call loads is in the table "How entries reach the model" in `knowledge/README.md`; it is not repeated here.
