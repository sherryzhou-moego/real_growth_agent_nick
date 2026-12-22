# Self-built Growth Agent: build plan

Written 2026-12-22. Rewritten the same day after an independent review (`plan-review.md`); this version replaces all earlier ones. Chinese twin: `plan.zh.md` (for the user only).

| | |
|---|---|
| What it is | The user's own test version of a Growth Agent. A Python program on the user's Mac plus a local web page |
| Scope | One Autopilot: **new lead follow-up**. A second agent plays the customer. Leads are tagged from their messages. The user can ask the agent questions as the shop owner |
| Shop | Liberty Dog Spa, `company_id = 114938`, `business_id = 115387` |
| Page | `growth-agent-runtime/web/`, local only. It began as a copy of the user's demo `01-main` (first made as `demos/nick/versions/03-live-agent/`, then moved into the runtime folder at the user's request, 2026-12-22) |
| Code | `growth-agent-runtime/` (piece 1 is built) |
| Out of scope | The other four Autopilots, the Business and Clients tabs, a second shop, live or timed pulling from Redshift, any real sending |
| Later, not in this plan | A separate workflow that follows up leads and customers whose appointment was cancelled (the user's note, 2026-12-22). No build piece for it here |

## 0. Hard constraints

| Constraint | How it is enforced |
|---|---|
| Nobody real is ever contacted | The code has no SMS, email or call integration and none may be added. The Growth Agent's messages go only to the customer simulator or stay as drafts |
| Nothing is written to MoeGo | Bookings, opt-outs, tags and rule changes are local rows only |
| Redshift is read-only and the agent never connects to it | Data is pulled once, by hand, into a local snapshot (`python -m runtime snapshot`, SELECT-only wrapper). Every other command reads the snapshot only. The as-of date is the oldest pull time in the snapshot and is shown in the page |
| One shop per run | The company scope comes from `shops/<shop>/shop.yaml` and is added by code. The model cannot pass or change it |
| What goes to the model is fixed by a table and checked by code | Section 2. The user approved sending real lead data, pseudonymised, on 2026-12-22. Phones and emails never go; a code gate refuses any request that contains one |
| Real and simulated never mix | Every local row carries `origin`: `real`, `simulated` or `typed` (section 1.6) |
| The live demo is not touched | `01-main` and its public URL stay as they are. The page in `growth-agent-runtime/web/` holds real lead data and is never published |

## 1. Design

### 1.1 Surface

Claude API (Messages API) with the Python `anthropic` SDK and its tool runner, hosted locally. A code-controlled pipeline with model steps: code owns data, timing, guardrails and state; the model writes, replies, tags and answers. Model: `claude-opus-5-6`, adaptive thinking, structured outputs (it needs 30-day data retention on the API account). Not the Claude Agent SDK (it brings Bash and file tools, too much reach over customer data) and not Managed Agents (history would be stored on Anthropic's side). The API key is entered by the user in the page (decided 2026-12-22; section 1.10). The `anthropic` package is not installed yet.

### 1.2 Terms

| Term | Meaning |
|---|---|
| Lead | A customer record created from online booking or an intake form on or after 2026-07-17, whatever its type is now. Call and text leads are counted separately and not worked |
| Booked | The lead has at least one real appointment, of any status, cancelled ones included (decided 2026-12-22). Such a lead leaves the new-lead workflow. The new-lead numbers therefore include leads who booked and then cancelled |
| Worked lead | An open lead created in the 30 days before the as-of date that no guardrail skips |
| Simulated lead | One of about 20 worked leads that get a simulated customer |
| Timed message | A message the playbook schedules: the first-contact call, the text that follows an unanswered call, the day 7 text, the day 30 email, the "replied, then quiet" nudge |
| Channel | `call`, `text` or `email`. All three are simulated, and between the two agents all three are carried as written text. A call is a written exchange marked `call` |
| Reply | A message the Growth Agent writes inside a conversation, in answer to the customer |
| Message status | `draft` (waiting for the user), `approved`, `delivered` (to the simulator or shown to the user typing as the customer), `rejected` |
| Origin | `real` (from the snapshot), `simulated` (either agent), `typed` (the user as the customer) |

### 1.3 The loop

| Step | Done by | What happens |
|---|---|---|
| 1 Monitor | code | Reads two sources: the snapshot (leads, appointments, what the shop texted, replies, open slots) and the local conversation log (every message between the Growth Agent and the customer, bookings, opt-outs, hand-offs). After every new message it updates the lead's state and its next due step |
| 2 Decide | code, model for the judgment calls | The playbook decides which timed message a lead is due for. The model is asked only where judgment is needed: is this an "ask owner" case, a hand-off, or nothing to do |
| 3 Write | model | One timed message per lead that is due: pet name where known, real open times. It does not name a service, because no lead record says which service is wanted |
| 4 Approve | the user | **Every timed message waits for the user** (decided 2026-12-22). The user can approve, edit the text, reject with a reason, or leave a comment asking for a rewrite; a rewrite comes back as a new draft and waits again. Comments and reasons are saved to memory and used for later drafts |
| 5 Converse and book | Growth Agent and customer (simulator, or the user typing) | An approved message is delivered. The customer replies. The Growth Agent's replies go out on their own, with no approval, and are reviewed afterwards as a whole conversation. It offers open times, books, or hands off |
| 6 Review | code for numbers, model for the write-up | Approval rate, the user's comments, guardrail hits, simulated outcomes by attitude. Proposed memory updates. The weekly report itself is decided after the Ask panel (piece 9) |

Lead states: not contacted, contacted with no reply, replied but not booked, booked, opted out, handed off. Real states come from `real` rows only; the simulated state is kept beside it, not merged.

Starting playbook, from the demo: first contact is a call, then a text if the call is not answered; no reply: text on day 7, email on day 30; replied then quiet: one text 2 days later. It ends on booking, opt-out, hand-off, or when the steps run out. A text the shop really sent counts as the first contact done. "Within 5 minutes" is recorded as a rule; it cannot be measured on a snapshot. Calls are simulated too (decided 2026-12-22): the Growth Agent writes what it says on the call as the timed message, which waits for approval like any other; the simulator either does not pick up (the text step follows) or answers, and the call continues as a written exchange marked `call`. No audio, no dialling.

### 1.4 Time

One clock per lead, kept by the runtime, starting at the as-of date. It moves only when code advances that lead to its next due step (`simulate`, or an "advance" control in the page). It never moves while a draft waits for approval. The page keeps the demo's time engine, because the lead drawer and timeline are drawn from it; the runtime feeds it `now` and each lead's history through `state.json`. Only the demo's made-up week 0 / week 1 scenario and results are removed.

### 1.5 Tools

No free SQL. Fixed queries with typed arguments; code adds the shop scope and the masking.

| Tool | Returns or does | Who may call it |
|---|---|---|
| `get_lead_funnel()` | leads by week, booked or not, counts per state (real rows only) | run, Ask |
| `list_open_leads(state, limit)` | worked leads as tokens, with source, age, state, next due step | run, Ask |
| `get_lead_card(token)` | pet (breed and weight where on file), where they left the booking, tags, the conversation so far, and `wanted_service` once the conversation has settled it | run, conversation, Ask |
| `get_open_slots(date_range)` | open first-visit times up to 14 days ahead of the lead's clock, with a "verified / unverified" flag | run, conversation, Ask |
| `get_service_prices(family, weight_lbs)` | from `shops/<shop>/services.yaml`: the service for that family (groom, bath, nails) and weight band, its listed price, duration, what it includes and the add-ons allowed with it. With no weight: the family's price range and a flag that the tier is unknown | conversation, Ask |
| `get_bookings(date_range)` | simulated bookings | conversation, Ask |
| `get_shop_rules()`, `get_memory()` | shop content files | all |
| `write_draft(token, step, channel, text, slot, reason)` | a timed message, to the guardrail check and the approval queue | run |
| `reply(token, text)` | a reply in a conversation, after the guardrail check | conversation |
| `book_slot(token, staff, start, service_key)` | a simulated booking, if the slot is free. The service must be a key in `services.yaml`; length is that service's duration; a groom cannot be given to a bather | conversation |
| `hand_off(token, reason)` | moves the lead to the hand-off list and ends the conversation | run, conversation |
| `propose_memory(note)`, `propose_rule(change)` | a proposal the user accepts or not | all |

Price rule: ask first, then quote (decided by the user 2026-12-22; it replaces "unknown service or size means hand off", which would have ended every conversation, since no lead record holds the service or, for most leads, the weight).

| Step | Rule |
|---|---|
| Ask | The Growth Agent first asks about how much the dog weighs and whether they want a full haircut (groom), a bath with no haircut, or only nails. Breed is asked only as a hint when the customer is unsure. It stops asking once weight and family are known. The questions and their order are `intake_questions` in `services.yaml` |
| Quote | The catalog price for that family and weight band, said as "from $X", with one line that matting, behaviour or special cuts can add to it on the day. Near a band edge it gives both prices. Without a weight it gives the family's range and does not book a tier |
| Never | Invent a price, a discount or a package. Offer an add-on marked `staff` or `fee` |
| Hand off | Only when the customer cannot say, or asks something the catalog cannot answer: vaccination rules, puppies or anxious dogs, cats, breed-specific cuts, what matting costs, deposit and cancellation policy, discounts or multi-dog prices, pick-up time, payment and tipping (the gaps list in `services-research.md`) |

Catalog facts behind this (`services-research.md`): 12 active services and 16 add-ons; price depends on weight only, in five bands; 98% of rows since 2026-05 are charged at list price, so the catalog price is the real "from" price.

### 1.6 Real, simulated and typed

| Rule | Detail |
|---|---|
| Every row has an origin | Messages, bookings, opt-outs, hand-offs, tags and states carry `real`, `simulated` or `typed` |
| The funnel and the baseline use real rows only | Simulated outcomes are a separate block in the page and in any report. They are never shown as a rate against the shop's history |
| Opt-outs | A real opt-out is permanent. A simulated or typed STOP blocks that lead inside the simulation only |
| Reset | `simulate --reset` clears simulated and typed rows and nothing else, so a run can be repeated. A new hand pull of the snapshot archives the old run to a dated file and starts clean (decided 2026-12-22) |
| Labels in the page | Each bubble, booking and tag shows its origin. A waiting message shows "Draft" |

### 1.7 Guardrails (code; rules and the model cannot change them)

| Guardrail | Rule |
|---|---|
| Consent only | A timed text needs marketing texts allowed; a timed email needs email allowed and an address. Each draft shows its consent tier: explicit, or flag only |
| Opt-out honored | Suppression from the notification settings, the blocked flag and a scan of inbound texts for STOP words |
| One timed message per step | A lead never gets the same playbook step twice, nor more steps than the playbook has, nor a timed message outside the allowed hours |
| Skip | Leads who are booked (any appointment, cancelled included), already customers, deleted, or share a phone with a client who has an appointment |
| Conversation | Replies are not playbook steps. A reply to an incoming message is allowed at any hour unless the lead opted out. At 8 turns the lead is handed off. A complaint or "talk to a person" hands off at once. Typing as any lead is allowed and is treated as an incoming message |
| No double booking | A simulated booking must fit a computed open slot and takes it. Open slots are computed from appointments that are not cancelled, so a cancelled real appointment frees its time; this is separate from the "booked" rule for leads |
| Catalog only | A quoted price must equal a catalog price for a named service or add-on. A booking's service must exist in the catalog. A groom is never booked with a bather |
| Outgoing check | Every request to the model is refused if it contains a phone number, an email address or an owner name from the snapshot |

Guardrails run when the lead list is built and again on every draft and reply.

### 1.8 Customer simulator

| Point | Design |
|---|---|
| Separate agent | Its own prompt and context. It sees only the messages delivered to it and its persona, never the Growth Agent's notes, rules or memory |
| How many | About 20 simulated leads (decided 2026-12-22), picked by code before the run from the worked leads. Other worked leads get a draft only and show "no simulated customer". No invented leads (decided 2026-12-22) |
| Coverage | 8 attitudes, each at least twice: books quickly; asks about price; wants a specific day or groomer; slow to reply; not interested; asks for a person; complains; replies STOP. Within them, each starting state and both sources at least once. Service coverage as well: at least one groom, one bath, one nails-only, one dog near a weight band edge, and one owner who does not know the weight. Coverage decides the mix; a lead's real tags only decide which lead gets which attitude. The attitude list is a content file |
| Persona | The lead's facts (pet, breed, where they left the booking), pseudonymised, plus its attitude, plus two things the customer would know and the Growth Agent does not: the dog's weight and the service wanted. Code sets them: weight from the pet record, or drawn from the first-visit mix when none is on file; the wanted family from what first-time customers with that coat or weight really book; add-ons at their real rate. The persona reveals weight and wish when asked, not before |
| Runs | `python -m runtime simulate` waits at each timed message for the user's approval in the page. `--auto-approve` lets a full run finish unattended, for testing. When the user types in a lead's chat, the simulator pauses for that lead until the user hands it back |
| Limits | Results show how the agent handles conversations. They are not Nick's real conversion rate |

### 1.9 Lead tags

| Point | Design |
|---|---|
| Step 1: tag list | The model reads 200 real threads, sampled from all customers where the customer wrote something, and proposes a list. The user edits and approves it (decided 2026-12-22) |
| Step 2: tag leads only | One call per lead in the snapshot, booked or not. No other customer is tagged. A lead with no thread or only automatic messages gets "no signal"; expect many |
| What a tag is | Behaviour and preference around grooming: replies fast or slow, price questions, asks for one groomer, reschedules often, cancels late, complained before, prefers text or call, asked not to be contacted |
| What is never a tag | Health, money, family, ethnicity, religion or any other sensitive trait, even if a message mentions it |
| Live tagging | During a conversation (simulated or typed) the lead's tags are updated after every customer message. The Growth Agent sees them before its next reply. These tags carry the conversation's origin and never overwrite tags from real history |
| New tags | The tagger may propose one; it applies only after the user accepts |
| Evidence | Each tag keeps a confidence and the message behind it. The message is shown in the page only; it is not sent back to the model |
| Check | The user reviews the tags of 30 leads before they are relied on |

### 1.10 The page

The page lives in `growth-agent-runtime/web/` and began as a copy of `01-main`. It opens in its ready state (no Welcome, Scan or Findings steps) and shows only the new-lead task. A local server (`python -m runtime serve`, bound to 127.0.0.1) serves the page from `web/` and its data; the page polls every few seconds.

| Screen | In this version |
|---|---|
| Autopilot, new-lead task | Steps and counts from the playbook and the ledger. Lead list with In progress and Done |
| Lead drawer, **Overview** tab | As today: lead facts, plus tags, plus the "In this task" timeline as the summary of the conversation (one line per event, each expandable to its message) |
| Lead drawer, **Chat** tab | The whole history as a normal messaging app: bubbles on two sides, in time order, with time, channel and origin. A message box where the user types as this customer. Nothing else on this tab |
| Approval | Waiting timed messages, each with approve, edit, comment and reject. Reached from the Dashboard's "Needs you" and from the lead's drawer |
| Schedule | Replaced by a status page for bookings: day, time, groomer, pet, lead, source conversation, origin, plus open slots. The demo's year-long schedule analysis is hidden |
| Dashboard | The new-lead card and numbers from real rows (the demo's Findings step is part of the hidden start-up flow, so its lead numbers show here); "Needs you" lists drafts, "ask owner" items and hand-offs |
| Set up | New-lead steps, timing and wording; edits are saved as rule proposals |
| Memory | Memory files: the user's comments, rejection reasons, accepted patterns |
| Ask panel | The user as shop owner. Live answers with read tools and proposals only: leads, funnel, bookings, why a lead got this message or was skipped, what the agent learned, a rule change saved as a proposal. A topics list names what it can answer; anything else gets "I can't help with that here" |
| Settings: API key | The user pastes an Anthropic API key in the page. The server saves it to a local file outside `state.json` (owner-only permissions, never committed, never published) and never sends it back to the page: after saving, the page shows only that a key is set and its last four characters. A "test" button makes one small call. Without a key, every feature that needs the model says so and points here |
| Hidden | The other four task cards, Business, Clients, Growth Insight, "What it can do" (every row on it jumps to a demo step that turns on all five tasks and opens hidden pages), Reports until piece 9 is decided |

Server endpoints: state; approve, edit, comment or reject a draft; send as customer; hand back to the simulator; advance a lead's clock; ask; accept or decline a proposal; save, test or remove the API key.

### 1.11 Content and files

```
growth-agent-runtime/
  CLAUDE.md, README.md, README.zh.md
  docs/            this plan, the plan review, the services research, the data inventory, hand-over notes
  knowledge/       knowledge that is not about one shop; each entry serves a decision the agent makes
  web/             the page: index.html, a local-only copy of the Nick demo
  runtime/         the single command line: snapshot, check, leads, slots, tags, simulate, serve
  core/            code
  tests/           unit tests; they never touch Redshift or the model
  shops/liberty-dog-spa/
    shop.yaml      ids, timezone, hours, channels
    rules.yaml     send hours, who to skip, price rule, when to hand off
    playbooks/new-lead.yaml   steps, timing, channels
    playbooks/new-lead.md     tone and wording guidance
    services.yaml  the catalog: services, add-ons, prices, durations, intake questions, first-visit mix, staff rules
    attitudes.yaml, tags.yaml
    memory/        learned patterns, the user's comments, rejections
  data/liberty-dog-spa/
    snapshot.sqlite            real data; rebuilt whole by a pull; holds nothing else
    state.sqlite               ledger, conversation log, bookings, tags, proposals, run log
    state.json                 what the page reads
    api-key                    the user's API key; owner-only file
```

`data/` is real customer data: local only, never committed, never published.

## 2. What each model call receives

Decided 2026-12-22: real lead data may go to the Claude API, pseudonymised. Leads are tokens (`L-0412`). Owner and pet names are placeholders filled in locally. Phones and emails never go.

| Call | Lead facts (pet, breed, service, source, dates) | Simulated and typed messages | Real past messages, scrubbed | Other |
|---|---|---|---|---|
| Write a timed message | yes | yes | no | open slots, rules, memory |
| Reply in a conversation | yes | yes | yes | open slots, the whole catalog, rules, tags |
| Customer simulator | persona only | messages delivered to it | no | its attitude; the public part of the catalog (services, prices, what they include) |
| Tagger | yes | yes | yes | the tag list |
| Tag list from 200 threads | no | no | yes | |
| Review write-up | counts only | no | no | the user's comments |
| Ask panel | yes | yes | no | bookings, rules, memory |

The service catalog is shop data, not customer data, so it can go to the model whole; the simulator gets only what a customer could read on the shop's menu.

The scrub removes phones, emails and names found in the snapshot. Free text can still hold personal details it misses; the outgoing check in 1.7 is the backstop for phones, emails and known names only.

## 3. Data notes

| Point | Handling |
|---|---|
| Lead records exist only from 2026-07-17 | The funnel and baseline start there |
| `customer_type = 'LEAD'` holds only unconverted leads | A lead is defined by how the record was created, not by its type now |
| "Booked" reconciles with the demo | Confirmed by re-runs on 2026-12-22 (snapshot as of 17:43 UTC): for leads created 2026-10-19 to 2026-12-13, `leads --monitor` prints 224 leads, 127 booked, 97 not booked, identical to the demo's December 14 figures. Whole funnel since 2026-07-17: 581 leads, 346 booked, 235 not. "Booked" means any real appointment, cancelled included, with merged records followed; a plain `customer_id` join finds only 66, so merged records matter. One caveat: the run counts appointments as of the snapshot, not cut at December 14, so the exact match is partly luck of timing |
| Consent is thin, and one consent filter returned nothing | Two tiers, shown on each draft. Piece 3a confirms the consent counts before the guardrail is relied on |
| Opt-out storage is unknown; the unsubscribe table has no lead rows | Local suppression as in 1.7. Blocks any future real sending, not this test |
| Intake forms carry no `customer_id` | Linked to a lead by create time; unlinked forms are counted only |
| The wanted service is on no lead record; weight is missing for most open leads | Of 232 open leads, a pet is on file for 144 and a weight for 98; intake forms hold only the pet's name and breed. The service and weight are learned in the conversation (ask first, then quote) |
| Prices rose between 2026-02 and 2026-04 | Price history before 2026-05 is not a guide; the catalog is. The breed field is free text, so coat groups are a keyword guess, good for a default, not for a rule |
| Open slots are not stored | Computed: staff availability minus booked services minus blocks, inside shop hours. `staff_availability_day_hour.day_id` matches ids in two tables, so `day_type` must be confirmed. Backtest pass mark: 95% of booked services start inside computed availability. If it fails, booking still works and every slot and booking shows "slot unverified" |
| Message code meanings are inferred | Kept in one mapping file as assumptions |
| No real sending, so no uplift | Never reported as a number |

## 4. Build sequence

Each piece is one child session under 400k tokens and ends in something that runs. Runtime pieces are checked from the command line; page pieces in the browser. Page pieces search `index.html` by name and read by line range. Every brief repeats section 0 and the bilingual rule.

| # | Piece | Model | Done looks like |
|---|---|---|---|
| 1 | Data layer and lead monitor. **Built**; snapshot complete and the 224 / 127 / 97 check passes (2026-12-22). Still owed: its docs brought in line with this plan | no | `leads --monitor` prints the funnel from the snapshot; the demo check matches |
| 2a | Page shell. **Built** and checked by the main session on 2026-12-22: copied from `01-main`, shows only the new-lead task, hides the screens listed in 1.10, opens in the ready state. Everything is hidden, nothing deleted. Lives in `growth-agent-runtime/web/` | no | The page opens ready with only the new-lead task and its drawer working on the demo's own data; `01-main` is unchanged |
| 2b | Server and data: `serve`, `state.json`, polling; real leads and numbers in the page | no | `serve` shows today's real leads, states and counts; the as-of date is visible |
| 3a | Rules and ledger: playbook and rules files, lead states from the ledger, all guardrails, suppression list, approval queue | no | Unit tests pass for each guardrail; fixed-template timed messages are queued for the leads that are due; consent counts confirmed |
| 3b | Approval in the page: approve, edit, comment, reject; comments into memory | no | A draft can be approved, edited, commented on and rejected in the page; each action lands in the ledger and memory |
| 4 | Slots and bookings: compute open slots, backtest, bookings table, the Schedule status page | no | `slots --days 14` lists open times and prints the backtest; a test booking shows on the Schedule page; the same slot cannot be booked twice |
| 5 | Model writes timed messages: API key setting in the page, API client, pseudonymising, outgoing check, tools, rewrite on a comment | yes | The user saves a key in the page and the test call passes; each due lead gets a written draft; a comment produces a new draft; a log shows exactly what went to the model; the outgoing check has tests |
| 6 | Tags: tag list from 200 threads, tagging of leads, tags in the drawer | yes | `tags --propose` writes a list for the user; `tags --run` tags leads only; the user has reviewed 30 |
| 7a | Conversations in the command line: simulator, personas, per-lead clock, `reply`, `book_slot`, `hand_off`, the intake questions and `get_service_prices` from `services.yaml`, live tags, Monitor reading the log, `--auto-approve`, `--reset` | yes | `simulate --auto-approve` runs the 20 to an end; states, bookings and tags change after each message; a STOP and a complaint take the right path; `--reset` restores the start |
| 7b | Conversations in the page: Overview and Chat tabs, bubbles with origin, the message box, simulator pause and hand-back, timeline as summary | yes | The user reads a whole conversation as a chat, types as the customer and gets a reply, reaches a booking that shows on the Schedule page |
| 8 | Ask panel for the owner | yes | The user asks owner questions and gets answers from the data; a rule change is saved as a proposal; each topic tried once |
| 9 | Review and report, if wanted | yes | Decided when piece 8 is done |

Pieces 1 to 4 send nothing to any model.

## 5. Decisions and open questions

Decided by the user (2026-12-22):

| Decision |
|---|
| Nobody real is contacted; nothing is written to MoeGo |
| The page is built on the Nick demo, as a local-only version |
| Only the new-lead Autopilot |
| One hand-run snapshot; no live pulling |
| Business and Clients tabs are not built; no second shop |
| A second agent plays the customer; a Schedule page receives every booking |
| About 20 simulated customers, covering every customer type |
| Real lead data may go to the Claude API, pseudonymised |
| The tag list comes from 200 conversations; only leads are tagged; tags update live in conversations |
| The Ask panel is for the user as shop owner |
| The lead drawer has an Overview tab and a Chat tab; the user can type as the customer |
| Monitor also watches the ongoing conversations |
| Every timed message waits for the user's approval, and the user can comment on and improve it |
| Calls, texts and emails are all simulated; between the two agents everything is written text |
| The API key is entered by the user in the page and kept in a local file |
| A cancelled appointment counts as booked for the new-lead workflow; cancellations belong to a separate, later workflow |
| Price: ask first, then quote. The agent asks the dog's weight and groom or bath, then quotes the catalog price as "from $X"; it hands off only when the customer cannot say or asks something the catalog cannot answer |
| All project files live in `growth-agent-runtime/`: the plan and research in `docs/`, the page in `web/` |
| "Every customer type" for the 20: 8 attitudes twice each, every starting state and both sources at least once; no invented leads |
| The agent may read a lead's real past messages (scrubbed) when replying and tagging; nowhere else |
| The Memory page stays; whether to build a weekly report is decided after the Ask panel |
| After a new pull the simulated conversations are archived and the simulation starts clean |

Open:

| # | Question | Recommendation |
|---|---|---|
| 1 | May the Growth Agent suggest add-ons (for example Liberty Deluxe, de-shed) in the first conversation, or only answer when asked? | Only when asked, or one suggestion that fits (de-shed for a heavy shedder's bath). No upselling before the first visit is booked |
| 2 | The policy questions the catalog cannot answer (vaccination, deposit and cancellation, puppies, matting cost): hand off every time, or will the user write the shop's answers into `knowledge/` or `rules.yaml`? | Hand off for now; add an answer only when the user supplies the shop's real policy |
| 3 | A lead who wants only nails: the shop's website says nail trims must be booked online. Book it in the conversation or send the booking link? | Send the booking link and count it as handled |
| 4 | Two or more dogs (12% of appointments): book both in one conversation? | Yes, one service per dog, back to back with the same groomer when a slot allows; otherwise hand off |

For engineering, not blocking: where STOP replies are stored; the meaning of message and booking codes; which schedule tables online booking reads.
