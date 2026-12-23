# Self-built Growth Agent: build plan

Read this when you start any build piece or need a design decision (scope, hard constraints, guardrails, what each model call receives, the build sequence, open questions); it wins over every other document here.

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
| Worked lead | An open lead created inside the lead window before the as-of date that no guardrail skips. The window is the shop's rule `lead_follow_up.window_days` in `rules.yaml`: 90 days, "the last 3 months" (the user's decision, 2026-12-22; it was 30 days before) |
| Simulated lead | One of about 20 worked leads that get a simulated customer |
| Timed message | A message the playbook schedules: the first-contact call, the text that follows an unanswered call, the day 7 text, the day 30 email, the "replied, then quiet" nudge |
| Channel | `call`, `text` or `email`. All three are simulated, and between the two agents all three are carried as written text. A call is a written exchange marked `call` |
| Reply | A message the Growth Agent writes inside a conversation, in answer to the customer |
| Message status | `draft` (waiting for the user), `approved`, `delivered` (to the simulator or shown to the user typing as the customer), `rejected` |
| Origin | `real` (from the snapshot), `simulated` (either agent), `typed` (the user as the customer) |

### 1.3 The loop

| Step | Done by | What happens |
|---|---|---|
| 1 Monitor | code | Reads two sources: the snapshot (leads, appointments, what the shop texted, replies, open slots) and the local conversation log (every message between the Growth Agent and the customer, bookings, opt-outs, hand-offs). After every new message it updates the lead's state and its next due step. Since piece T4 it also sets a priority band (high, medium, low) and one line of reason per open lead, from fixed rules in `rules.yaml`; the band only orders the work |
| 2 Decide | code, model for the judgment calls | The playbook decides which timed message a lead is due for. The model is asked only where judgment is needed: is this an "ask owner" case, a hand-off, or nothing to do |
| 3 Write | model | One timed message per lead that is due: pet name where known, real open times. It does not name a service, because no lead record says which service is wanted. One exception (piece T3; the user's answer of 2026-12-22 to "may a timed message state a price for a lead who asked about price", taken as recommended): for a lead tagged "asks about price" whose weight and service are known, the message may state that service's catalog price as "from $X". Code checks the amount (1.7). For a lead with no messages on file the request names what the record holds, and the message says only that |
| 4 Approve | the user | **Every timed message waits for the user** (decided 2026-12-22). The user can approve, edit the text, reject with a reason, or leave a comment asking for a rewrite; a rewrite comes back as a new draft and waits again. Comments and reasons are saved to memory and used for later drafts |
| 5 Converse and book | Growth Agent and customer (simulator, or the user typing) | An approved message is delivered. The customer replies. The Growth Agent's replies go out on their own, with no approval, and are reviewed afterwards as a whole conversation. It offers open times, books, or hands off. One exception (piece T3): for an unhappy customer a reply is held, not delivered, and waits for the user like a timed message. The user was asked "对'不满意'的客户,对话中的回复也要等你批准吗?" and answered "要" (2026-12-22). A reply is held the same way while a "do not contact" tag waits for the user's answer. An angry customer or an open complaint gets no reply from the agent at all: code hands the lead to the user (1.7) |
| 6 Review | code for numbers, model for the write-up | Approval rate, the user's comments, guardrail hits, simulated outcomes by attitude. Proposed memory updates. The weekly report itself is decided after the Ask panel (piece 9) |

Lead states: not contacted, contacted with no reply, replied but not booked, booked, declined, opted out, handed off. "Declined" is a lead who says they are not interested: the playbook ends, with no nudge and no day 7 or day 30 step, but the lead is not suppressed (decided 2026-12-22). Real states come from `real` rows only; the simulated state is kept beside it, not merged.

Starting playbook, from the demo: first contact is a call, then a text if the call is not answered; no reply: text on day 7, email on day 30; replied then quiet: one text 2 days later. It ends on booking, opt-out, hand-off, or when the steps run out. How a lead enters the playbook (the user's decision, 2026-12-22, which replaces "a text the shop really sent counts as the first contact done"): every worked lead starts at the first step, whatever its age and whether or not the shop wrote to it before, and later steps count from the agent's own earlier step, never from the shop's old text. Steps only move forward. One exception: a lead the shop contacted in the last 3 days gets nothing until 3 days have passed (`lead_follow_up.wait_after_shop_contact_days` in `rules.yaml`). "Contacted by the shop" is any outgoing message in the snapshot (staff text, automatic MoeGo text, email) or any call on the record (the call table has no direction, so every call counts); a message from the customer does not count, and the agent's own simulated messages do not either. A message already waiting for such a lead is withdrawn and queued again when the wait is over. A lead who wrote and did not book keeps its own branch (the nudge 2 days after their last message), also held by the 3-day wait. For the status and tag rules, the first step to a lead the shop already contacted counts as a nudge, so an unhappy customer or a "no nudge" tag holds it as before. "Within 5 minutes" is recorded as a rule; it cannot be measured on a snapshot. Calls are simulated too (decided 2026-12-22): the Growth Agent writes what it says on the call as the timed message, which waits for approval like any other; the simulator either does not pick up (the text step follows) or answers, and the call continues as a written exchange marked `call`. No audio, no dialling.

### 1.4 Time

One clock per lead, kept by the runtime, starting at the as-of date. It moves only when code advances that lead to its next due step (`simulate`, or an "advance" control in the page). It never moves while a draft waits for approval. The page keeps the demo's time engine, because the lead drawer and timeline are drawn from it; the runtime feeds it `now` and each lead's history through `state.json`. Only the demo's made-up week 0 / week 1 scenario and results are removed.

### 1.5 Tools

No free SQL. Fixed queries with typed arguments; code adds the shop scope and the masking.

| Tool | Returns or does | Who may call it |
|---|---|---|
| `get_lead_funnel()` | leads by week, booked or not, counts per state (real rows only) | run, Ask |
| `list_open_leads(state, limit)` | worked leads as tokens, in working order, with the priority band and its reason (piece T4), source, age, state, next due step | run, Ask |
| `get_lead_card(token)` | pet (breed and weight where on file), where they left the booking, whether the booking system's automatic "finish your booking" text already went out, the customer's status and the open-complaint flag, tags with their specifics and actions (piece T3), the conversation so far, and `wanted_service` once the conversation has settled it | run, conversation, Ask |
| `get_open_slots(date_range)` | open first-visit times up to 14 days ahead of the lead's clock, with a "verified / unverified" flag | run, conversation, Ask |
| `get_service_prices(family, weight_lbs)` | from `shops/<shop>/services.yaml`: the service for that family (groom, bath, nails) and weight band, its listed price, duration, what it includes and the add-ons allowed with it. With no weight: the family's price range and a flag that the tier is unknown | conversation, Ask |
| `get_bookings(date_range)` | simulated bookings | conversation, Ask |
| `get_shop_rules()`, `get_memory()` | shop content files | all |
| `write_draft(token, step, channel, text, slot, reason)` | a timed message, to the guardrail check and the approval queue | run |
| `reply(token, text)` | a reply in a conversation, after the guardrail check | conversation |
| `book_slot(token, staff, start, service_key)` | a simulated booking, if the slot is free. The service must be a key in `services.yaml`; length is that service's duration; a groom cannot be given to a bather | conversation |
| `hand_off(token, reason)` | moves the lead to the hand-off list and ends the conversation | run, conversation |
| `record_opt_out(token, reason)` | records an opt-out when the customer asks to stop in any words ("please stop texting me"), with the conversation's origin; ends the conversation and every later step | conversation |
| `propose_memory(note)`, `propose_rule(change)` | a proposal the user accepts or not. A rule proposal names one setting from a fixed list in code and a value (the user's decision, 2026-12-22); the model call writes nothing, and separate code applies the value after the user's click | all |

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
| Consent only | A timed text needs marketing texts allowed; a timed email needs email allowed and an address. The first-step call follows the same consent and the same hours as a text; no permission means no call draft (decided 2026-12-22). Each draft shows its consent tier: explicit, or flag only. On the snapshot of 2026-12-22 the 45 leads worked under the 30-day window split 24 explicit, 21 no permission, 0 flag only; with the 90-day window 143 leads are in the task and 94 of them have no permission |
| Opt-out honored | Suppression from the notification settings, the blocked flag, a code scan of inbound texts for STOP words, and `record_opt_out` for a request made in other words. After an opt-out nothing more is written for that lead, not even a confirmation; the page shows a system line "opt-out recorded" (decided 2026-12-22). A tag alone never puts a lead on the suppression list, whatever its confidence (piece T3; the user's answer of 2026-12-22 to "仅凭一个标签就能把线索放进禁发名单吗?": "变成needs you手动确认"). A lead with a "do not contact" tag (rule `confirm_stop`) becomes an item in the page's "Needs you"; the user confirms it (the lead then joins the local suppression list as the user's action) or says it is not a stop request (the tag is removed). Until the user answers, no timed message is queued for that lead, a waiting one is withdrawn, and a reply is held: that hold is the main session's reading, the safe default, not the user's words |
| One timed message per step | A lead never gets the same playbook step twice, nor more steps than the playbook has, nor a timed message outside the allowed hours |
| Skip | Leads who are booked (any appointment, cancelled included), already customers, deleted, or share a phone with a client who has an appointment |
| Conversation | Replies are not playbook steps. A reply to an incoming message is allowed at any hour unless the lead opted out. At 8 turns the lead is handed off. A complaint or "talk to a person" hands off at once: both are code (the complaint since piece T3, see "Status"). Typing as any lead is allowed and is treated as an incoming message |
| Status (piece T3) | Reads the customer's one status, the open-complaint flag and each tag's `rule` (1.9); the model is told them but no rule depends on what the model writes. **Angry, an open complaint, or a tag with the rule `hand_off`**: straight to the user. In a conversation code hands off right after the live tagger, the reply call is not made, and the customer gets the shop's fixed line from `rules.yaml`; no timed message is queued and a waiting one is withdrawn. A complaint word found by the scan in code counts even with no tag list and when the tagger call failed. **Unhappy**: no playbook step of kind `nudge` or `check_in` (each step in `playbooks/new-lead.yaml` has a `kind`), and every reply is held for the user's approval. **Rule `no_nudge`**: no step of kind `nudge`. **Rule `confirm_stop`**: see "Opt-out honored". **Rule `prefer_slots`**: open times that match the tag's days and part of the day are listed first and marked, by code. Checked when a message is queued, when it is approved, when it is about to be stored as delivered, and just before a reply is stored. A real status that stops a draft writes no hand-off event: it is a guardrail hit, so the funnel does not move on a model's judgment |
| No double booking | A simulated booking must fit a computed open slot and takes it. Open slots are computed from appointments that are not cancelled, so a cancelled real appointment frees its time; this is separate from the "booked" rule for leads |
| Catalog only | A quoted price must equal a catalog price for a named service or add-on. A booking's service must exist in the catalog. A groom is never booked with a bather. A timed message states no amount at all, except the catalog price of the one service that fits, and only for a lead tagged "asks about price" (rule `quote_price`) whose weight and service are known; checked when the model writes it, when the user approves or edits it, and before it is delivered (piece T3) |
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
| Evidence | Each tag keeps a confidence and the message behind it. The message is shown in the page only; it is not sent back to the model. A tag's specifics may be (from piece T3, see section 2) |
| Specifics (piece T2) | A tag the list marks `needs: times` comes with days of the week and a part of the day (morning, afternoon, evening, any): fixed fields, so code can filter slots. A tag marked `needs: note` comes with `detail`: one phrase of at most 80 characters in the model's own words. Code drops a `detail` that holds a phone, an email or an `@`, a run of seven or more digits, a name the outgoing check looks for, a placeholder or a sensitive word; the tag stays and is shown as "specifics missing". Standing preferences only: one-off dates stay in the conversation |
| Status (piece T2) | One status per customer, apart from the tags: satisfied, neutral, confused, unhappy or angry, read by the tagger in the same call (one required field, so exactly one value comes back), or unknown when the customer wrote nothing (code, no call). Beside it one yes or no, **open complaint**: the model's answer, plus a word scan in code (`guardrails.mentions_complaint`) that can only add a complaint. Stored in the ledger table `lead_status`, one row per customer for real history and one for a conversation (simulated or typed); the conversation's row is in force when there is one and never replaces the real one. A replaced row goes to `lead_status_history`. A status does not wear off: it shows the date of the message behind it, and the user can clear it in the page; the next customer message sets it again. Piece T2 stores and shows the status; the rules that act on it are piece T3 |
| The list file (piece T2) | `tags.yaml` holds `statuses` (the five keys are fixed by code; label and description are the shop's) and, per tag, `needs`, `action` (one sentence for the model; a tag without one is a description only) and `rule` (one of `hand_off`, `confirm_stop`, `no_nudge`, `prefer_slots`; another name is ignored). Actions and rules are read from piece T3 on, which added a fifth rule, `quote_price`, on "asks about price". All 18 tags stay (the user, 2026-12-22: "这些标签都先留着"); a tag with no action is shown in the page and given to no model call as an instruction |
| What goes back to the model (piece T3) | To the reply call and to the writer of timed messages: the status, the complaint flag, and per tag its label, the fixed fields (days, part of the day), the short `detail` and its `action`. A `detail` goes only while `use_message_text` in `shop.yaml` is on. Never the message behind a tag |
| Check | The user reviews the tags of 30 leads before they are relied on |
| Cleaning (piece T1) | Before a message is read for tags it is cleaned by code (`core/textclean.py`): web code, a quoted old email and signature lines are removed. A message that is empty afterwards counts as not written. The same cleaned text feeds the tag list call, the tagger and the real past messages of the reply call; the page shows it as the message behind a tag. Less text goes to the model, never more; the snapshot is not changed |

### 1.10 The page

The page lives in `growth-agent-runtime/web/` and began as a copy of `01-main`. It opens in its ready state (no Welcome, Scan or Findings steps) and shows only the new-lead task. A local server (`python -m runtime serve`, bound to 127.0.0.1) serves the page from `web/` and its data; the page polls every few seconds.

| Screen | In this version |
|---|---|
| Autopilot, new-lead task | Steps and counts from the playbook and the ledger. Lead list with In progress and Done, sorted by priority band with the "Needs you" leads on top; each lead shows its band and one line of reason (piece T4) |
| Lead drawer, **Overview** tab | As today: lead facts, plus tags, plus the "In this task" timeline as the summary of the conversation (one line per event, each expandable to its message) |
| Lead drawer, **Chat** tab | The whole history as a normal messaging app: bubbles on two sides, in time order, with time, channel and origin. A message box where the user types as this customer. Nothing else on this tab |
| Approval | Waiting timed messages, each with approve, edit, comment and reject. Reached from the Dashboard's "Needs you" and from the lead's drawer |
| Schedule | Replaced by a status page for bookings: day, time, groomer, pet, lead, source conversation, origin, plus open slots. The demo's year-long schedule analysis is hidden |
| Dashboard | The new-lead card and numbers from real rows (the demo's Findings step is part of the hidden start-up flow, so its lead numbers show here); "Needs you" lists drafts, "ask owner" items and hand-offs |
| Set up | New-lead steps, timing and wording; edits are saved as rule proposals |
| Memory | Memory files: the user's comments, rejection reasons, accepted patterns |
| Ask panel | The user as shop owner. Live answers with read tools and proposals only: leads, funnel, bookings, why a lead got this message or was skipped, what the agent learned, a rule change saved as a proposal. A topics list names what it can answer; anything else gets "I can't help with that here". Accepting a proposal applies it, for a fixed list of settings only (the user's decision, 2026-12-22): group A at once (lead window, wait after the shop's last contact, wait before a step, a step's channel, priority day limits and tags, slot interval, default service); group B after a second screen showing old value, new value and leads touched (a later step's kind, a tag's rule, a step's placeholder text); never consent, opt-out, sending hours or any other guardrail, the status rules, what goes to the model, real sending, MoeGo, the API key. Every applied change is logged and can be undone in the panel |
| Settings: API key | The user pastes an Anthropic API key in the page. The server saves it to a local file outside `state.json` (owner-only permissions, never committed, never published) and never sends it back to the page: after saving, the page shows only that a key is set and its last four characters. A "test" button makes one small call. Without a key, every feature that needs the model says so and points here |
| Hidden | The other four task cards, Business, Clients, Growth Insight, "What it can do" (every row on it jumps to a demo step that turns on all five tasks and opens hidden pages), Reports until piece 9 is decided |

Server endpoints: state; approve, edit, comment or reject a draft; send as customer; hand back to the simulator; advance a lead's clock; ask; accept, confirm or decline a proposal; undo an applied change; save, test or remove the API key.

### 1.11 Content and files

```
growth-agent-runtime/
  CLAUDE.md, README.md, README.zh.md
  docs/            this plan, the plan review, the services research, the data inventory, hand-over notes
  knowledge/       knowledge true for any shop; five entries: agent-standards, new-lead-follow-up, conversation-handling, consent-and-opt-out, grooming-basics. README.md says which model call loads which
  web/             the page: index.html, a local-only copy of the Nick demo
  runtime/         the single command line: snapshot, check, leads, slots, tags, simulate, serve
  core/            code
  tests/           unit tests; they never touch Redshift or the model
  shops/liberty-dog-spa/
    shop.yaml      ids, timezone, hours, channels; to add: shop address, opt-out line, booking link
    rules.yaml     send hours, who to skip, price rule, when to hand off
    playbooks/new-lead.yaml   steps, timing, channels
    playbooks/new-lead.md     tone and wording guidance
    services.yaml  the catalog: services, add-ons, prices, durations, intake questions, first-visit mix, staff rules
    attitudes.yaml, tags.yaml
    memory/        learned patterns, the user's comments, rejections
  data/liberty-dog-spa/
    snapshot.sqlite            real data; rebuilt whole by a pull; holds nothing else
    state.sqlite               ledger, conversation log, bookings, tags, proposals, run log
    leads.json, state.json     the lead monitor's output and what the page reads; rewritten by code after every change
    api-key                    the user's API key; owner-only file
```

`data/` is real customer data: local only, never committed, never published.

## 2. What each model call receives

Decided 2026-12-22: real lead data may go to the Claude API, pseudonymised. Leads are tokens (`L-0412`). Owner and pet names are placeholders filled in locally. Phones and emails never go.

| Call | Lead facts (pet, breed, source, dates) | Simulated and typed messages | Real past messages, scrubbed | Other | Knowledge entries loaded |
|---|---|---|---|---|---|
| Write a timed message | yes, and whether the automatic booking text already went out | yes | no: never the text. Since piece T3 what is derived from it: the status, the complaint flag, and per tag its label, fixed fields, short `detail` and action | open slots (the ones that fit a "limited times" tag first), rules, memory; the price lookup of one service, only when a price may be stated (1.7) | `agent-standards`, `new-lead-follow-up`, `consent-and-opt-out` |
| Reply in a conversation | yes | yes | yes | open slots, the whole catalog, rules; since piece T3 the status, the complaint flag, and per tag its label, specifics and action (before: labels only) | `agent-standards`, `conversation-handling`, `consent-and-opt-out`, `grooming-basics` |
| Customer simulator | persona only | messages delivered to it | no | its attitude; the public part of the catalog (services, prices, what they include) | none: it must not see the agent's rules |
| Tagger | yes | yes | yes, cleaned first (1.9) | the tag list with each tag's `needs`, and the five statuses with their descriptions | none: what a tag is and is never is in 1.9 and the tag list |
| Tag list from 200 threads | no | no | yes | | none |
| Review write-up | counts only | no | no | the user's comments | `agent-standards` |
| Ask panel | yes | yes | no | bookings, rules, memory | `agent-standards`, `new-lead-follow-up`, `conversation-handling`, `consent-and-opt-out` |

The tagger's answer (piece T2; `tag-change-plan.md` section 10, first row, approved by the user on 2026-12-22): the call receives no new kind of data. What comes back gained structure: per tag its specifics (days, part of the day, or a short `detail`), one status for the customer, the id of the message behind the status, and the open-complaint flag. Every `detail` is checked by code before it is stored (1.9). Until piece T3 no `detail`, status or action is sent to any call: the reply call still receives tag labels only, and the writer of timed messages no tags.

The two writing calls since piece T3 (`tag-change-plan.md` section 10, rows two and three). The user was asked "写定时消息时,可以把标签的具体内容发给模型吗?" and answered "可以" on 2026-12-22, as passed on by the main session: that is the approval of option 1, under which the writer of timed messages receives tag labels, the fixed fields and the short `detail`, with the checks of 1.9 on every `detail` and with `use_message_text` in `shop.yaml` as the switch (off: no `detail` goes to any call). A tag's `detail` is a short paraphrase of a real message, so this is a new kind of data for the writer; the reply call already received the real past messages. Still never sent to either call: the message behind a tag, a phone, an email, a name. Every request passes the outgoing check as before.

Knowledge entries live in `knowledge/` and are true for any shop; the loading table is kept in `knowledge/README.md` ("How entries reach the model") and this column copies it. Order in the system prompt: knowledge, then shop content. Shop content wins where the two differ, and the guardrails in 1.7 win over both.

How much of an entry is loaded (recommended): the rules part only. Code drops the sections "Examples", "Changed from the sources" and "Sources" before sending. The five entries are about 6,100 words whole; the last two sections are provenance for people, not instructions, and the examples would pull wording toward a generic voice when the shop's own tone belongs in its playbook. The loaded part sits at the start of the system prompt, unchanged between calls, so prompt caching applies. If drafts come out flat, add the examples back for the two writing calls only.

The service catalog is shop data, not customer data, so it can go to the model whole; the simulator gets only what a customer could read on the shop's menu.

The scrub removes phones, emails and names found in the snapshot. Free text can still hold personal details it misses; the outgoing check in 1.7 is the backstop for phones, emails and known names only.

## 3. Data notes

| Point | Handling |
|---|---|
| Lead records exist only from 2026-07-17 | The funnel and baseline start there |
| `customer_type = 'LEAD'` holds only unconverted leads | A lead is defined by how the record was created, not by its type now |
| "Booked" reconciles with the demo | Confirmed by re-runs on 2026-12-22 (snapshot as of 17:43 UTC): for leads created 2026-10-19 to 2026-12-13, `leads --monitor` prints 224 leads, 127 booked, 97 not booked, identical to the demo's December 14 figures. Whole funnel since 2026-07-17: 581 leads, 346 booked, 235 not. "Booked" means any real appointment, cancelled included, with merged records followed; a plain `customer_id` join finds only 66, so merged records matter. One caveat: the run counts appointments as of the snapshot, not cut at December 14, so the exact match is partly luck of timing |
| Consent is thin, and one consent filter returned nothing | Two tiers, shown on each draft. On the current snapshot: 24 of the 45 worked leads have explicit consent, 21 have none, none is flag only. Piece 3a confirms these counts before the guardrail is relied on |
| Opt-out storage is unknown; the unsubscribe table has no lead rows | Local suppression as in 1.7. Blocks any future real sending, not this test |
| Intake forms carry no `customer_id` | Linked to a lead by create time; unlinked forms are counted only |
| The wanted service is on no lead record; weight is missing for most open leads | Of 232 open leads, a pet is on file for 144 and a weight for 98; intake forms hold only the pet's name and breed. The service and weight are learned in the conversation (ask first, then quote) |
| Prices rose between 2026-02 and 2026-04 | Price history before 2026-05 is not a guide; the catalog is. The breed field is free text, so coat groups are a keyword guess, good for a default, not for a rule |
| Open slots are not stored | Computed: staff availability minus booked services minus blocks, inside shop hours. `staff_availability_day_hour.day_id` matches ids in two tables, so `day_type` must be confirmed. Backtest pass mark: 95% of booked services start inside computed availability. If it fails, booking still works and every slot and booking shows "slot unverified" |
| Message code meanings are inferred | Kept in one mapping file as assumptions |
| No real sending, so no uplift | Never reported as a number |
| Most booked leads book in the visit that created the record | On the current snapshot 280 of the 346 booked leads (81%) had their first appointment record within one hour of the lead record. The leads a follow-up can move are the other 301; 66 of them booked later (22%). `leads --signals` prints this and the booking rate per signal, over those 301 (piece T1). The 60% of the funnel is not the base for priority |
| The abandoned-booking record looks removed or re-linked once a customer books | Of the 301, the 116 with an abandoned-booking step on file booked 0 times. Too clean to be behaviour: to confirm with engineering before it is used either way |

### Shop content still missing

Only the user or Nick can supply these. Until then the build uses the default, marked as a default in the file, so it is easy to find and replace. The user accepted these defaults for this test on 2026-12-22.

| Content | Belongs in | First needed by | Default until supplied |
|---|---|---|---|
| The playbook: steps, timing, channels | `playbooks/new-lead.yaml` | 3a | The demo's sequence (1.3) |
| Allowed hours for timed messages and calls | `rules.yaml` | 3a | 9:00 to 19:00 shop time, as in the demo ("after 7 PM, at 9 the next morning") |
| Booking link, opt-out line, shop address | `shop.yaml` | 5 (the email step needs the address) | A `{booking_link}` placeholder shown as "Booking link", as in the demo; "Reply STOP to opt out."; the address from the snapshot's business record |
| Tone: formal or casual, emoji, greeting, length | `playbooks/new-lead.md` | 5 | Plain and friendly, no emoji, at most two short sentences plus the link, like the demo's sample text |
| Sign-off and the answer to "am I talking to a person?" | `playbooks/new-lead.md` | 5 | "the AI assistant at {shop}", as the demo signs. Asked directly, it says it is the shop's AI assistant and offers a person, which is a hand-off |
| May groomers be named, and a request for one honoured | `rules.yaml` | 5 for drafts, 7a for requests | First names may be used; a request is honoured when that groomer has an open slot, otherwise the next open slot is offered |
| What a customer is told at hand-off: who follows up, how fast, a number | `rules.yaml` | 7a | "I'll pass this to the team at {shop} and they'll get back to you." No time promised, no number given |
| Policy answers the catalog lacks (vaccination, deposit, cancellation, matting cost) | `rules.yaml` or a shop FAQ file | 7a | Hand off (decided 2026-12-22) |

## 4. Build sequence

Each piece is one child session under 400k tokens and ends in something that runs. Runtime pieces are checked from the command line; page pieces in the browser. Page pieces search `index.html` by name and read by line range. Every brief repeats section 0 and the bilingual rule.

| # | Piece | Model | Done looks like |
|---|---|---|---|
| 1 | Data layer and lead monitor. **Built**; snapshot complete and the 224 / 127 / 97 check passes (2026-12-22). Still owed: its docs brought in line with this plan | no | `leads --monitor` prints the funnel from the snapshot; the demo check matches |
| 2a | Page shell. **Built** and checked by the main session on 2026-12-22: copied from `01-main`, shows only the new-lead task, hides the screens listed in 1.10, opens in the ready state. Everything is hidden, nothing deleted. Lives in `growth-agent-runtime/web/` | no | The page opens ready with only the new-lead task and its drawer working on the demo's own data; `01-main` is unchanged |
| 2b | Server and data. **Built** and checked by the main session on 2026-12-22: `python -m runtime serve` (127.0.0.1 only, GET only, other Host names refused) writes `state.json`; the page polls it and shows the 45 worked leads with their real states, counts and the as-of date; 32 tests pass. The page shows owner first name and pet name only; message text is shown with phones and emails masked. Still owed: README, CLAUDE.md and `web/live-agent-notes` updates | no | `serve` shows today's real leads, states and counts; the as-of date is visible |
| 3a | Rules and ledger: playbook and rules files (with the defaults from section 3 and the new `shop.yaml` fields), lead states from the ledger, all guardrails, the "declined" state, suppression list, approval queue. From the 2b hand-over: add the planned step, the queued message and the approval queue to `state.json` and call `write_state` after every ledger change; keep `origin` on every row and the funnel real-only; the page lists only the three open states today, so add the others once the ledger can produce them | no | Unit tests pass for each guardrail; fixed-template timed messages are queued for the leads that are due and show as "Planned" in the page; consent counts confirmed |
| 3b | Approval in the page: approve, edit, comment, reject; comments into memory. These are the server's first write endpoints: same Host check as the read side, 127.0.0.1 only | no | A draft can be approved, edited, commented on and rejected in the page; each action lands in the ledger and memory |
| 4 | Slots and bookings. **Built** (2026-12-22): compute open slots, backtest, bookings table, the Schedule status page | no | `slots --days 14` lists open times and prints the backtest; a test booking shows on the Schedule page; the same slot cannot be booked twice |
| 5 | Model writes timed messages. **Built** (2026-12-22), with a stand-in for the model; no live call yet, it waits for the user's API key: API key setting in the page, API client, pseudonymising, outgoing check, tools, knowledge entries loaded as in section 2, rewrite on a comment | yes | The user saves a key in the page and the test call passes; each due lead gets a written draft; a comment produces a new draft; a log shows exactly what went to the model; the outgoing check has tests |
| 6 | Tags. **Built** (2026-12-22), with a stand-in for the model; `tags --propose` and `tags --run` wait for the user's API key, and the user's review of 30 comes after them: tag list from 200 threads, tagging of leads, tags in the drawer | yes | `tags --propose` writes a list for the user; `tags --run` tags leads only; the user has reviewed 30 |
| 7a | Conversations in the command line. **Built** (2026-12-22); live run made on a temporary copy of the ledger, see `handover/piece-7a-handover.md`: simulator, personas, per-lead clock, `reply`, `book_slot`, `hand_off`, `record_opt_out`, the knowledge entries for replies, the intake questions and `get_service_prices` from `services.yaml`, live tags, Monitor reading the log, `--auto-approve`, `--reset` | yes | `simulate --auto-approve` runs the 20 to an end; states, bookings and tags change after each message; a STOP and a complaint take the right path; `--reset` restores the start |
| 7b | Conversations in the page. **Built** (2026-12-22); checked in the browser on a temporary copy of the shop, see `handover/piece-7b-handover.md`: Overview and Chat tabs, bubbles with origin, the message box, simulator pause and hand-back, timeline as summary | yes | The user reads a whole conversation as a chat, types as the customer and gets a reply, reaches a booking that shows on the Schedule page |
| T1 | Tag changes, part 1 (`tag-change-plan.md`: C, F and the history table of H). **Built** (2026-12-22), see `handover/piece-t1-handover.md`: the text is cleaned before it is read for tags; `leads --monitor --by-source` prints the channel table and the page shows it on the task; `leads --signals` prints booking rates per signal | no | No model call and no rule changed. `tags --run --dry-run` and `tags --propose --dry-run` print "messages cleaned"; the channel table's totals equal the funnel's |
| T2 | Tag changes, part 2 (`tag-change-plan.md`: A, the data half of B, the file format of G). **Built** (2026-12-22), see `handover/piece-t2-handover.md`: a tag carries its specifics, each customer has one status with the open-complaint flag, `tags.yaml` has `statuses` and per tag `needs`, `action`, `rule`; the leads were tagged again once | yes (the tagger) | `tags --run --again` ran on the real ledger with 0 requests refused; `tags` prints leads per status and per tag with and without specifics; the drawer shows them; the user reviews 30 with `tags --review` |
| T3 | Tag changes, part 3 (`tag-change-plan.md`: the rules half of B, the actions of G, E). **Built** (2026-12-22), see `handover/piece-t3-handover.md`: the status guardrail, held replies, "do not contact" tags confirmed by hand in "Needs you", each tag's action and rule in use, a catalog price in a timed message, the first message for a lead with no messages | yes (write a timed message, reply) | Tests; `plan --dry-run` and `write --dry-run` on the real ledger; a live `write` and one `simulate --auto-approve` of the 20 on a temporary copy; "Needs you" in the browser on the copy |
| T4 | The rest of `tag-change-plan.md`: lead priority (H). **Built** (2026-12-22), see `handover/piece-t4-handover.md`: three bands from fixed rules in `rules.yaml` (section `priority:`), one line of reason per lead built by code, the leads the guardrails hold back kept outside the ranking, the lead list and the drafts sorted by band, `leads --priority` | no | Tests; `leads --priority` on the real data (41 ranked, 2 outside the ranking); `plan --dry-run` prints the same numbers before and after; the sorted list read in the browser |
| 8 | Ask panel for the owner. **Built** (2026-12-22), see `handover/piece-8-handover.md`: 11 read tools run by code, one model call, every figure in an answer checked against the tool results, names in a question replaced by lead tokens, proposals with Accept and Decline, `ask` in the command line. Since the same day accepting applies a proposal for a fixed list of settings, with undo (`handover/apply-proposals-handover.md`). Live run on a temporary copy: 21 questions, one per topic and six more | yes | The user asks owner questions and gets answers from the data; a rule change is saved as a proposal; each topic tried once |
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
| Add-ons: the agent answers when asked, or makes one fitting suggestion (de-shed for a heavy shedder's bath). No upselling before the first visit is booked |
| Policy questions the catalog cannot answer (vaccination, deposit and cancellation, puppies, matting cost): hand off, until the user supplies the shop's real policy |
| Nails-only leads: send the booking link and count the lead as handled, since the shop requires nail trims to be booked online |
| Two or more dogs: booked in one conversation, one service per dog, back to back with the same groomer when a slot allows; otherwise hand off |
| "Not interested" ends the follow-up: no later step is sent. The lead's state is "declined", separate from "opted out" |
| After an opt-out the agent sends nothing; the page shows a system line "opt-out recorded" |
| The first-step call follows the same consent and hours as a text; no permission means no call draft |
| The shop content defaults in section 3 are used for this test and replaced whenever the user or Nick supplies the real answer |
| "Every customer type" for the 20: 8 attitudes twice each, every starting state and both sources at least once; no invented leads |
| The agent may read a lead's real past messages (scrubbed) when replying and tagging; nowhere else |
| The Memory page stays; whether to build a weekly report is decided after the Ask panel |
| After a new pull the simulated conversations are archived and the simulation starts clean |

No open questions. The user accepted the recommendations on the four follow-up questions on 2026-12-22; they are in the list above.

For engineering, not blocking: where STOP replies are stored; the meaning of message and booking codes; which schedule tables online booking reads.
