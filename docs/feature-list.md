# Growth Agent product list

New lead follow-up, in seven stages. Each feature has its goal, reason, effect today and supporting capabilities. **Part of the content is demo only, used for debugging**: the features marked "demo only" and the four notes below describe how the test version works, not the product.

**For the user only. AI sessions must not read, search or use this file as context.** The source of truth is the code, `docs/plan.md`, `docs/tag-change-plan.md` and the hand-over notes in `docs/handover/`. This file is a dated summary for a person, updated on 2026-12-22 after pieces 4 to 8 and T1 to T4 were built.

It follows the seven stages of the agent's work. Each stage starts with the ideal. Each feature then has four parts:

- **Goal**: what the shop owner gets.
- **Why**: why it matters.
- **Effect today**: what it really achieves now, with numbers.
- **Capabilities it needs**: what must exist underneath, each marked *has*, *partly* or *missing*.

| Mark on a feature | Meaning |
|---|---|
| **Works** | Usable today |
| **Partly** | Usable, with something missing; the capabilities say what |
| **Not yet** | Does not work yet |

Demo only, used for debugging: four things about the test version behind this list.

- **Nothing is ever sent to a real customer.** That is the design of this test version. Where a conversation "works", the customer is either a second AI that plays the customer (the simulator) or you typing as the customer.
- **The agent writes its own messages and holds conversations.** Writing, replying and the simulated customer use Claude Opus 5.6; tagging one lead uses the cheaper Claude Haiku 5.5. Phones, emails and owner names never go to the model.
- **Nobody has reviewed the quality yet.** The 16 messages the agent wrote, most of the 20 test conversations and the tags have been counted, not read.
- **"New in T3" means built today**: tested, and tried on a copy of the data, but you have not used it on the real data yet. Numbers marked "today" come from the shop data copied on December 22, 2026. A "lead" is a new customer record since July 17, 2026.

## Overview

| Stage | Ideal | Features | Today in one line |
|---|---|---|---|
| 1. Get to know the shop | Read the shop's data; collect goals, preferences and house rules with a survey and interviews | 2 work, 3 partly, 2 not yet | Knows the data, prices and open times. The shop's own rules, tone and policies are defaults or missing. Knows nothing about the industry or the local market |
| 2. Spot the opportunity | Find the new leads that did not book; explain the current state and the reasons | 2 work, 4 partly | Finds them, reads what they said into tags and a status, and orders them in three bands. Cannot yet say why they did not book, and has no strategy for older leads |
| 3. Set the plan | A follow-up plan: who to contact, how many steps, which channel, when, what to say | 3 partly | A default plan the shop has not confirmed; the agent writes each message, unreviewed |
| 4. Carry it out | Start the plan and hand it to AI Receptionist to text and call | 4 work, 1 partly | Every message waits for you, the protections are code, delivery is to a simulated customer only |
| 5. Handle replies and close | AI Receptionist takes replies, quotes, books; hands what it cannot handle to staff, with the conversation | 4 work, 2 partly | Answers, quotes, books and hands off, with a simulated customer or you typing |
| 6. Report | Report how many entered the flow, replied and booked, and what needs the owner's decision | 3 work, 2 partly | Real shop numbers, what waits for you, and an Ask panel that answers from the data. No summary of its own results, no report |
| 7. Learn | Record each of Nick's edits and corrections, and follow them next time | 1 works, 2 partly | Records them and reads them when writing a timed message. A change you ask for is saved as a proposal, but accepting it changes nothing yet |

35 features: 16 work, 17 partly, 2 not yet.

## 1. Get to know the shop

**Ideal:** read the shop's data; collect goals, preferences and house rules with a survey and interviews.

### 1.1 Know the shop's data · Works

- **Goal:** every judgment the agent makes rests on this shop's real customers, appointments and messages.
- **Why:** without the data the agent can only give general advice. Read-only access is what makes it safe to try on a real shop.
- **Effect today:** one copy of the shop from December 22: 29 tables, checked against the expected counts, with its date on every screen.
- **Capabilities it needs:**
  - Read-only copy of one shop's data, by hand, about 25 minutes: *has*
  - A completeness report, and a copy that can resume after a failure: *has*
  - The date of the data shown everywhere: *has*
  - Automatic or live reading: *missing*, left out on purpose

### 1.2 Know the services, prices and open times · Works

- **Goal:** the agent can answer "how much" and "when can you take us" correctly.
- **Why:** a wrong price or a time that is not free does more harm than no answer; these two questions decide most first bookings.
- **Effect today:** 12 services and 16 add-ons priced by weight band; 173 open first-visit times in the next 14 days for a small groom, almost none in Christmas week.
- **Capabilities it needs:**
  - The price list as a file, with which staff role performs which service: *has*
  - Open times computed from staff schedules, shop hours, real appointments and calendar blocks: *has*
  - A check against history: 96.9% of 3,278 real bookings fall inside the computed hours (pass mark 95%): *has*
  - Online booking's own rules (lead time, buffers, which staff take new clients): *missing*, needs engineering

### 1.3 Know the shop's rules, tone and policies · Partly

- **Goal:** the agent speaks and acts the way this shop would.
- **Why:** shops differ, and an owner only lets an agent talk to customers when it follows the house rules.
- **Effect today:** the rules exist as files and the agent follows them, but every value is a default. Policy questions (vaccination, deposit and cancellation, puppies, matting) are handed to a person because the answers are missing.
- **Capabilities it needs:**
  - Rules as files: contact hours, opt-out line, tone and sign-off, hand-off topics, naming groomers: *has*
  - The shop's confirmed values in those files: *missing*; the booking link is empty and the address has only city and ZIP
  - The shop's policies: *missing*
  - A survey and interviews to collect goals and preferences: *missing*, not in the current plan

### 1.4 Know what each lead wants · Partly

- **Goal:** know the service and the times a lead is after before writing to it.
- **Why:** a message that names the right service and a fitting time gets answered; a general one does not.
- **Effect today:** the shop data does not hold it. In a conversation the agent asks. From past messages, 5 leads now carry the service they named and 4 the days or part of the day they can come.
- **Capabilities it needs:**
  - Asking weight and service in a conversation: *has*
  - Reading service and times out of past messages (tag specifics): *has*, on few leads because few wrote
  - Using where a lead left the online booking: *partly*; the meaning of that record is unconfirmed by engineering

The next three features look beyond this one shop. None of them is in the current plan.

### 1.5 Know the pet industry's numbers · Not yet

- **Goal:** the agent can tell the owner whether the shop's numbers are good or bad: how its booking rate, reply time and prices compare with the industry.
- **Why:** "60% of new leads booked" means nothing on its own; a benchmark turns a number into a judgment and into a target.
- **Effect today:** none. The agent knows this shop's numbers and no number from outside it.
- **Capabilities it needs:**
  - Industry benchmarks from a trusted source (lead-to-booking rate, reply time, rebooking interval, price ranges): *missing*
  - Anonymous comparison across many MoeGo shops: *missing*; this project reads one shop only, by design
  - A way to keep the numbers dated and updated: *missing*

### 1.6 Know the local market · Not yet

- **Goal:** the agent knows what a customer's other choices are nearby: other groomers, their prices and how soon they can take a dog.
- **Why:** a lead compares the shop with the one down the road; price and waiting time are judged against the neighbourhood, not the country.
- **Effect today:** none. The agent only knows the shop's city and ZIP code.
- **Capabilities it needs:**
  - Nearby groomers, their services and prices: *missing*
  - Local demand: households with pets, seasons, busy weeks: *missing*; the shop's own calendar shows its busy weeks only
  - The shop's full address: *missing*
  - A way to look things up outside this Mac: *missing*; the agent has no web access

### 1.7 Know what pet businesses struggle with, and what the best ones do · Partly

- **Goal:** the agent brings what works elsewhere: the usual problems of a grooming shop and how good shops solve them.
- **Why:** an owner wants advice from someone who has seen many shops, not only a mirror of their own data.
- **Effect today:** five knowledge entries that hold for any shop, read by the agent when it writes and replies: how a good message reads, how a new-lead follow-up works (answer fast, pick up abandoned bookings), how to run a conversation, consent and opt-out, grooming basics by breed. They are methods, not cases: no list of common problems, no example shops.
- **Capabilities it needs:**
  - General knowledge entries loaded into the model calls: *has*, five entries
  - Each rule marked with its source: *has*
  - The common struggles of pet businesses, with evidence: *missing*
  - Examples of shops that do it well: *missing*
  - The wider business knowledge base: *missing*; paused by your decision of 2026-12-14

## 2. Spot the opportunity

**Ideal:** find the new leads that did not book; explain the current state and the reasons.

### 2.1 Size the missed business · Works

- **Goal:** the owner sees how many new leads never booked and where they got stuck.
- **Why:** it is the reason the task exists, and the baseline any result is measured against.
- **Effect today:** 581 leads since July 17, 346 booked (60%), 235 not booked, split into never contacted, contacted with no reply, and replied but not booked. A table by source is on the page.
- **Capabilities it needs:**
  - One definition of a lead and of "booked" (a cancelled booking counts): *has*
  - Telling a text staff wrote from an automatic one: *has*; the message codes are inferred, not confirmed by engineering
  - Leads and booking rate by source: *has*

### 2.2 Decide who is followed up, and how · Partly

- **Goal:** every lead that has not booked is treated as a prospect; the agent decides who is worked first and with which approach.
- **Why:** however old a lead is, it is still a potential customer. Age changes its priority and the strategy that fits it, not whether it counts. Existing customers are left out because they belong to another task.
- **Effect today:** only the newest leads are worked: 45 from the last 30 days, of which 24 can be texted and 21 have no permission. The 182 leads older than 30 days get nothing, because no strategy exists for them yet. 14 more share a phone with a client and 3 came by call or text.
- **Capabilities it needs:**
  - Selection rules in code: source, not a customer, no same-phone client with an appointment: *has*
  - Contact permission per lead: *has*
  - Counts of why leads are not worked: *has*; lead by lead: *missing*
  - A strategy for leads older than 30 days, with its own priority, steps and wording: *missing*; today the code leaves them out, and no build piece covers it

### 2.3 Understand one lead at a glance · Works

- **Goal:** open a lead and see who it is, what happened and where it stands.
- **Why:** leads move forward on their own, but the owner can look in and take over at any time, so the whole context has to be in one place.
- **Effect today:** pet and breed, source, where it left the online booking, the team's texts, every message as a chat, and one of seven states. First name only.
- **Capabilities it needs:**
  - Lead details and full message history: *has*
  - Seven states, with a state reached in a test labelled as a test: *has*
  - Privacy: never a last name, phone or email on the page: *has*
  - The owner takes over a lead and answers the customer in the page: *missing*; today a handed-off lead only shows a note asking the owner to take over
  - Leads moving forward without the owner: *partly*; replies in a conversation go out on their own, but every timed message still waits for approval (feature 4.1)

The seven states. A lead has exactly one at any time:

| State | Meaning | What happens next |
|---|---|---|
| Not contacted | Nobody at the shop has written to the lead since it came in | Step one: the first call |
| Contacted, no reply | Staff wrote a text; the customer never answered | The day 7 text, then the day 30 email |
| Replied, not booked | The customer answered but has not booked | A nudge after 2 quiet days |
| Booked | At least one appointment; a cancelled one counts | The follow-up ends |
| Not interested | The customer said they do not need it now | The follow-up ends; not put on the do-not-contact list |
| Opted out | The customer replied STOP or a similar word, or clearly asked not to be contacted | Never contacted again |
| Handed off | Passed to staff: the customer asked for a person, complained, or asked something the agent cannot answer | The agent stops replying and waits for staff |

- The first three mean the lead is still being followed up; the other four stop the follow-up.
- They are checked in a fixed order: booked first, then opted out, handed off, not interested, and only then the first three. A lead that replied and also booked is "booked".
- "Contacted" counts only a text a staff member wrote; an automatic MoeGo reminder or confirmation does not.
- Today, among the 45 leads being worked: 16 not contacted, 22 contacted with no reply, 5 replied and not booked, 2 opted out. "Not interested" and "handed off" have come up in test conversations only.

### 2.4 Read what leads said: tags and a status · Partly

- **Goal:** turn each lead's messages into signals the agent can act on: what they want, their limits, their mood.
- **Why:** reading every thread is the slowest part of follow-up by hand, and the same message to everyone ignores what the customer already told the shop.
- **Effect today:** a list of 18 tags and 5 statuses that you approved. 67 leads carry a tag, 9 tags carry specifics, 149 leads have a status (15 satisfied, 131 neutral, 2 confused, 1 unhappy). 432 leads are unknown: 339 have no message a person wrote, 93 only a text from staff. Your review of 30 is not done, so accuracy is unknown.
- **Capabilities it needs:**
  - A tag list proposed from 200 conversations, edited and approved by you: *has*
  - Tagging each lead, with the message behind each tag: *has*
  - Specifics on a tag (which days, which service, which request): *has*
  - One status per customer and an open-complaint flag: *has*
  - Email text cleaned first (web code, quoted old email): *has*
  - Tags about health, money, family and similar traits dropped by code: *has*
  - Tags and status updated after each message in a conversation: *has*
  - A person's check of accuracy (review of 30): *missing*, waits for you

### 2.5 Explain why leads did not book · Partly

- **Goal:** the owner learns which kinds of leads book later and which do not, and the agent keeps learning from each new result and turns what it learns into suggestions: what the shop should change, and what the agent itself should do differently.
- **Why:** it tells the shop what to fix and tells the agent whom to spend effort on. The reasons are not found once: they shift with the season, the prices and the team, so an explanation that is never updated goes stale, and a reason with no suggestion attached leaves the owner with nothing to act on.
- **Effect today:** a table from a command: of 301 leads with no appointment after the first hour, 66 booked later (22%), split by age, source, tag and status. Every tag group is under 30 leads, so it supports no conclusion yet. The table is computed once from history; the agent does not learn from new results and gives no suggestion.
- **Capabilities it needs:**
  - Booking rates per group of leads, from history: *has*, command line only
  - The same table on the page: *partly*; not as a table, but the Ask panel reads it and answers "what do past leads show?"
  - Enough tagged leads to trust a rate: *missing*
  - A written explanation or conclusion: *partly*; only when you ask in the Ask panel, and only what the table supports
  - Learning that continues: the reasons are worked out again as new leads, replies and bookings come in: *missing*; today the data is one copy made by hand
  - Suggestions to the owner from what it learned (for example "answer online-booking leads within the hour"): *missing*; piece 9, review and report, is the nearest plan and is not decided yet
  - Suggestions it applies to its own plan, as proposals the owner accepts: *missing*

### 2.6 Know whom to follow up first · Partly

- **Goal:** the list is ordered, with a reason on each lead.
- **Why:** the owner's time is the limit; the best leads should not wait behind weak ones. Priority matters even more later, for filling openings: when a few open times must go to the right customers, the agent has to know whom to offer them to first.
- **Effect today:** new in T4; you have not used it yet. The 43 open leads are sorted into three bands: 2 High, 25 Medium, 14 Low, each with one line of reason ("New: came in 5 hours ago", "Pet and weight on file, 12 days old"). 2 more are outside the ranking and listed first as "Needs you", because their "do not contact" tag waits for your answer. The band only changes the order of the list, of the messages waiting for you and of the agent's own work; it changes no step, timing or wording. Leads older than 30 days are still not ranked.
- **Capabilities it needs:**
  - Three bands from fixed rules, no model involved: *has*, new in T4
  - A reason line per lead, built from the lead's own facts: *has*
  - A list on the page sorted by band, with "Needs you" on top: *has*
  - Band rules the owner can change: *partly*; they are in the shop's rules file, not on the page, and every value is a default
  - Rules backed by evidence: *partly*; the rules on lead age and on pet and weight come from this shop's history, the other four are our judgment and not measured. On today's data no lead matched the two judgment rules for High
  - Angry, complaining and "do not contact" leads kept outside the ranking, whatever the rules say: *has*
  - Asking "whom should I follow up first?" in the Ask panel: *has* in code; not tried with a live question
  - Leads older than 30 days in the ranking: *missing*
  - A different strategy per band and per age of lead, not only an order: *missing*, not in the current plan
  - The same priority used to fill openings (who is offered an open time first): *missing*; filling openings is another task, outside this test version

## 3. Set the plan

**Ideal:** a follow-up plan: who to contact, how many steps, which channel, when, what to say.

The plan in use (from the Nick demo; **not confirmed by the shop**):

| Step | Channel | Who | When |
|---|---|---|---|
| First call | Call | A lead nobody has contacted | 5 minutes after it comes in |
| Text after an unanswered call | Text | A lead that did not pick up | Right after the call |
| Day 7 text | Text | Contacted, never replied | 7 days after the first contact |
| Day 30 email | Email | Contacted, never replied | 30 days after the first contact |
| Nudge | Text | Replied, then went quiet | 2 days after its last message |

### 3.1 A follow-up plan: steps, channel, timing · Partly

- **Goal:** every lead gets the right next step at the right time, without anyone tracking it.
- **Why:** follow-up fails mostly because nobody remembers day 7; a fixed plan makes it happen every time.
- **Effect today:** each lead's next step is worked out: 16 have a message prepared, 8 have a day 7 text not due yet. The plan itself is a default from the demo.
- **Capabilities it needs:**
  - The plan as a file: *has*
  - The next step per lead from its state and history, skipping what the team already did: *has*
  - Scheduling only inside allowed hours (9:00 to 19:00, never wider than 8:00 to 21:00): *has*
  - Stopping on booked, opted out, handed off, not interested: *has*
  - The shop's confirmation of the plan: *missing*
  - Seeing and changing the plan on the page: *missing*; what the page shows is sample content from the demo. In the Ask panel you can ask for a change and it is saved as a proposal, but accepting it changes no file

### 3.2 The agent writes each message · Partly

- **Goal:** each message is written for that lead, not a template.
- **Why:** a template reads like a mass text and gets ignored; a real open time gives the customer something to say yes to.
- **Effect today:** all 16 waiting messages were written by the agent. Nobody has read them yet.
- **Capabilities it needs:**
  - A model that writes from the lead's facts (source, state, breed and weight, where it left the booking): *has*
  - Up to two real open times in the message: *has*
  - The shop's tone: *partly*, a default
  - Code checks on every message: no phone or email, only a real open time, the opt-out line, a length limit: *has*
  - A person's review of the wording: *missing*, waits for you

### 3.3 Messages use what the lead already told the shop · Partly

- **Goal:** a "Saturday mornings only" customer is offered Saturday morning; a lead who asked the price gets the price.
- **Why:** this is where tags pay off; without it they are labels nobody uses.
- **Effect today:** new in T3; you have not used it yet. 15 of the 18 tags now change what the agent does. On the real data: 4 leads get times that fit their limits, 3 may be quoted a price, 6 get no nudge. 16 leads with no message on file get a first message built from what their record holds.
- **Capabilities it needs:**
  - An action for each tag, and code rules for five of them: *has*, new in T3
  - A list price in a timed message when weight and service are known: *has*, new in T3
  - A first message for leads with no messages: *has*, new in T3
  - Proof that these messages do better: *missing*

## 4. Carry it out

**Ideal:** start the plan and hand it to AI Receptionist to text and call.

### 4.1 Every message goes past you first (demo only) · Works

Demo only: approving every timed message is how the test version works. In the product, leads move forward on their own and the owner can look in and take over at any time.

- **Goal:** nothing reaches a customer that the owner has not seen.
- **Why:** it is the condition for trusting a new agent, and each correction teaches it.
- **Effect today:** 14 messages wait for you and 2 are approved. Four actions: approve, edit, ask for a rewrite, reject.
- **Capabilities it needs:**
  - A "Needs you" list with one prepared message per due lead: *has*
  - Approve, edit (up to 1,000 characters), reject with a reason: *has*. A rejection stops the whole follow-up of that lead
  - A rewrite that comes back at once: *has*; not yet confirmed with a live call
  - A second check when you approve: an opt-out or a booking in the meantime withdraws the message: *has*

### 4.2 Never contact someone who should not be contacted (controlled by AI Receptionist) · Works

Controlled by AI Receptionist: in the product this check belongs to AI Receptionist, which does the sending. In the test version the agent's own code rules do it.

- **Goal:** no message to anyone without permission, who opted out, or who is already a customer.
- **Why:** this is the legal and reputational risk of any outreach; one wrong text costs more than many missed ones.
- **Effect today:** 19 leads stopped for no permission, 2 for a real STOP reply. At most one message per lead per step.
- **Capabilities it needs:**
  - Permission check per channel: *has*
  - STOP words found by code, in history and in conversations: *has*
  - Existing customers and same-phone clients left out: *has*
  - Rules as code that neither a rules file nor the model can switch off: *has*

### 4.3 Hold back when a customer is unhappy or said "do not contact" (controlled by AI Receptionist) · Works

Controlled by AI Receptionist: in the product this check belongs to AI Receptionist, which talks to the customer. In the test version the agent's own code rules do it.

- **Goal:** an angry or complaining customer goes straight to the owner; an unhappy one gets no nudge; "do not contact" in the customer's own words is respected.
- **Why:** a cheerful automatic text to an upset customer is the worst thing an agent can do.
- **Effect today:** new in T3; you have not used it yet. 13 leads whose messages asked not to be contacted wait for your yes or no in "Needs you"; the 2 of them in the task are held until you answer.
- **Capabilities it needs:**
  - A status rule in code: *has*, new in T3
  - "Do not contact" from a tag confirmed by you by hand, never automatic: *has*, new in T3
  - For an unhappy customer, replies in a conversation wait for you too: *has*, new in T3
  - A complaint handed off by code, not by the model's judgment: *has*, new in T3

### 4.4 Keep customer details away from the model (demo only) · Works

Demo only: this is how the test version handles data on this Mac, not a feature of the product.

- **Goal:** the shop can use an AI model without handing over its customer list.
- **Why:** the data is the shop's customers'; this is what allowed real lead data to be used at all.
- **Effect today:** every request so far passed the check; none was refused in the runs.
- **Capabilities it needs:**
  - Leads as codes, names as placeholders filled in on this Mac: *has*
  - A check that refuses a request holding a phone, an email or an owner's name: *has*
  - A log of every call on the page: *has*
  - Your API key kept in a local file, never shown again: *has*

### 4.5 Deliver, and move the lead on (demo only) · Partly

Demo only: delivery to a simulated customer and a clock per lead are how the test version stands in for real sending. In the product, AI Receptionist sends and real time moves the lead on.

- **Goal:** an approved message goes out and the lead moves to its next step.
- **Why:** a plan only works if step two follows step one.
- **Effect today:** delivery to a simulated customer works, and each lead moves on its own clock. Nothing goes to a real person, by design.
- **Capabilities it needs:**
  - Delivery to a simulated customer, by one click or one command: *has*
  - A clock per lead that moves to the delivery, the reply and the next step: *has*
  - Handing over to AI Receptionist to text and call a real person: *missing*, never in this test version

## 5. Handle replies and close

**Ideal:** AI Receptionist takes replies, quotes, books; hands what it cannot handle to staff, with the conversation.

Everything here runs with a simulated customer or with you typing. On a copy of the data, 20 test conversations ran to an end: 9 booked, 6 handed off, 2 opted out, 2 not interested, 1 sent the booking link. Two were read in full.

### 5.1 Answer replies in a conversation · Works

- **Goal:** when a customer answers, the agent replies at once and keeps the conversation going.
- **Why:** leads book when the answer comes fast; this is the part staff cannot do after hours.
- **Effect today:** the agent answers each customer message on its own, without your approval, as decided.
- **Capabilities it needs:**
  - A model that replies, with the lead's facts, tags and the conversation: *has*
  - Code checks before a reply is stored: prices, times, no phone or email, length: *has*
  - 20 simulated customers in 8 attitudes to test against: *has*
  - You typing as the customer in the Chat tab: *has*
  - A person's review of the conversations: *partly*, 2 of 20 read

### 5.2 Quote a price (ask Nick) · Works

Ask Nick: whether and how the agent should quote (ask weight and service first, quote the list price, never a discount) is our own choice so far. Nick has not been asked.

- **Goal:** a customer who asks the price gets the right one.
- **Why:** price is the most common first question, and a wrong quote becomes a dispute at the counter.
- **Effect today:** the agent asks weight and groom or bath, then quotes the listed price. No wrong amount appeared in the test.
- **Capabilities it needs:**
  - Asking weight and service first: *has*
  - Price lookup by weight band: *has*
  - A code rule that blocks any amount not on the list, any discount, any "free": *has*
  - Adding two prices into a total: *missing*

### 5.3 Book the visit · Works

- **Goal:** the conversation ends in a booked time.
- **Why:** a booking is the result the whole task is measured by.
- **Effect today:** 9 of 20 test conversations booked. Each booking shows on the Schedule page with its lead, groomer and service.
- **Capabilities it needs:**
  - Real open times offered: *has*
  - No double booking; a groom never goes to a bather: *has*
  - A Schedule page that lists every test booking: *has*
  - Writing the booking into MoeGo: *missing*, never in this test version
  - Two dogs in one conversation: *missing*, no build piece covers it

### 5.4 Hand off what it cannot handle (taken over by AI Receptionist) · Partly

Taken over by AI Receptionist: in the product AI Receptionist takes this on, deciding when to hand a conversation to staff and passing it along. The result must come back to Growth Agent and be synced into the client info. In the test version the agent's own rules do it.

- **Goal:** anything the agent should not answer reaches a person, with the conversation.
- **Why:** an agent that guesses on a complaint or a policy does damage; a clean hand-off keeps the customer.
- **Effect today:** 6 of 20 test conversations were handed off. Policy questions always are, because the shop's policies are missing.
- **Capabilities it needs:**
  - At once when the customer asks for a person, and after the 8th customer message, by code: *has*
  - A short brief for the staff member: *has*
  - A complaint handed off by code: *partly*, new in T3; in the test run one of two complaints was caught by code, the other was treated as unhappy and the agent chose to hand off
  - The shop's policies, so fewer questions need a person: *missing*
  - The result returned by AI Receptionist to Growth Agent and synced into the client info (handed off, to whom, why): *missing*; the test version has no AI Receptionist and writes nothing to MoeGo

### 5.5 Respect "stop" and "not interested" (taken over by AI Receptionist) · Works

Taken over by AI Receptionist: in the product AI Receptionist takes this on, recognising "stop" and "not interested" in the conversation and acting on it. The result must come back to Growth Agent and be synced into the client info. In the test version the agent's own rules do it.

- **Goal:** a customer who says no is left alone, and the two kinds of no are told apart.
- **Why:** "stop" is permanent and a legal matter; "not now" only ends this follow-up.
- **Effect today:** 2 real STOP replies are on the do-not-contact list. In the test, 2 opted out and 2 were marked not interested.
- **Capabilities it needs:**
  - STOP words found by code: *has*
  - An opt-out said in other words, recorded by the agent in a conversation: *has*
  - "Not interested" ends the follow-up without a do-not-contact entry: *has*
  - Nail trims only: the booking link is sent instead: *partly*, the link is not filled in
  - The result returned by AI Receptionist to Growth Agent and synced into the client info (opted out, not interested): *missing*; the test version has no AI Receptionist and writes nothing to MoeGo

### 5.6 Run simulations (demo only) · Partly

Demo only: running conversations against simulated customers is how the test version stands in for real customers. It is not a feature of the product.

- **Goal:** the owner can run a round against simulated customers, correct the agent and run another, and each new round starts with the memory of the rounds before.
- **Why:** nobody trusts an agent after one run. A simulation that forgets every correction teaches nothing; the point of running round after round is to see whether what was remembered changed what the agent does.
- **Effect today:** one command puts the simulation back to its start and keeps everything you did, the memory included: your edits, rejection reasons and rewrite comments stay, so the next round's timed messages are written with them. Replies in a conversation do not read the memory yet.
- **Capabilities it needs:**
  - A reset that never removes your own actions: *has*
  - Memory kept across resets (your corrections, the tag list, real tags, the log of model calls): *has*
  - Memory used in the next round: *partly*; in timed messages yes, in conversation replies no (feature 7.2)
  - Seeing what changed between two rounds because of the memory: *missing*
  - A reset button on the page: *missing*

## 6. Report

**Ideal:** report how many entered the flow, replied and booked, and what needs the owner's decision.

### 6.1 See the shop's real picture · Works

- **Goal:** one screen with the real numbers and what happens next for each lead.
- **Why:** the owner decides from facts, and must never mistake a test result for a real one.
- **Effect today:** the Dashboard shows new leads, booked, not booked and leads per state; each lead has its next step and day.
- **Capabilities it needs:**
  - Real counts from the data copy: *has*
  - A "Next" column per lead: *has*
  - Real and test results kept apart, every test row labelled: *has*

### 6.2 Know what waits for your decision · Partly

- **Goal:** one list of everything only the owner can decide.
- **Why:** the agent is only as fast as the owner's answers; scattered questions get missed.
- **Effect today:** "Needs you" lists the 14 messages to approve. The 13 "stop contacting?" confirmations are new in T3 and wait for your answer.
- **Capabilities it needs:**
  - Messages waiting for approval, with a count: *has*
  - "Confirm: stop contacting?" items: *has*, new in T3
  - Leads held by a status rule, and replies held for an unhappy customer, in the same list: *has*, new in T3
  - Every hand-off the agent chooses collected in the same list: not confirmed from the code
  - Asking "what waits for me?" in the Ask panel: *has*, new in piece 8

### 6.3 See what the agent brought in · Partly

- **Goal:** how many replied and booked because of the agent.
- **Why:** it is the proof of value, and the number an owner pays for.
- **Effect today:** visible lead by lead and on the Schedule page; a command prints the totals of a test run. On the page "Booked by the agent" is still a fixed 0.
- **Capabilities it needs:**
  - Results per lead (state, timeline, chat): *has*
  - Test bookings on the Schedule page: *has*
  - A summary on the page: *partly*; no summary screen, but the Ask panel answers "which bookings did the agent make?" and "how did the test conversations end?"
  - A weekly report: *missing*, decided after piece 8 (piece 9)

### 6.4 See what the agent did behind the scenes · Works

- **Goal:** the owner can check exactly what was sent to the model and what came back.
- **Why:** it makes the agent auditable, which matters most when something looks wrong.
- **Effect today:** a log on the page of every call: what was sent, the answer, the model, the tokens.
- **Capabilities it needs:**
  - A log of every model call: *has*

### 6.5 Ask the agent a question · Works

- **Goal:** the owner asks "why did this lead get this message?" or "how many booked from online booking?" and gets an answer from the data.
- **Why:** owners think in questions, not dashboards.
- **Effect today:** new in piece 8; you have not used it yet. The Ask panel on the page answers questions as the shop's owner would ask them, in about 5 seconds and about 5 US cents each. Tried on a copy of the data with 21 questions: every figure matched the commands; a question outside its topics got "I can't help with that here"; it refused to switch off a protection and to approve messages for you.
- **Capabilities it needs:**
  - An Ask panel that answers from the data: *has*, new in piece 8
  - A list of 14 topics it can answer (funnel, channels, open leads, why a lead was skipped, drafts, what waits for you, open times, bookings, tags, prices, what it learned, test conversations, rule changes): *has*
  - Every figure in an answer checked against the data before it is shown: *has*; it checks the number, not what the number is attached to
  - Names in a question replaced by lead codes before the model sees it: *has*
  - It can only read: it cannot approve, send, book or change a file: *has*
  - Remembering the earlier questions of the same chat: *missing*; each question stands alone
  - Whom to follow up first: *has* in code since T4; not tried with a live question

## 7. Learn

**Ideal:** record each of Nick's edits and corrections, and follow them next time.

### 7.1 Remember every correction · Works

- **Goal:** the owner never has to say the same thing twice.
- **Why:** corrections are the cheapest training there is, if they are kept.
- **Effect today:** edits, rejection reasons and rewrite comments are saved on their own and shown on the Memory page. 1 record so far.
- **Capabilities it needs:**
  - Saving each edit (before and after), reason and comment: *has*
  - A Memory page to look back: *has*
  - Customer details removed from what is saved: *partly*; another person's name typed in a comment is not caught
  - A full record of actions: *partly*; no page to browse it, and it is not carried over to a new data copy

### 7.2 Follow them next time · Partly

- **Goal:** the next message already reflects what the owner said.
- **Why:** remembering without changing behaviour is a diary, not learning.
- **Effect today:** the agent reads your records every time it writes or rewrites a timed message. With one record, nobody has seen the effect.
- **Capabilities it needs:**
  - Records given to the writer of timed messages: *has*
  - Records given to the reply in a conversation: *missing*
  - Proof that a correction changed later messages: *missing*

### 7.3 Manage what it learned · Partly

- **Goal:** the owner can correct the agent's memory, and the agent suggests improvements itself.
- **Why:** a wrong lesson must be removable, and the owner should not have to notice every pattern.
- **Effect today:** in the Ask panel you can ask for a rule change or tell it to remember something; it is saved as a proposal with Accept and Decline. Accepting only records your answer: no rule, plan, wording or memory changes until someone edits the shop's file by hand. The Memory page is still read-only.
- **Capabilities it needs:**
  - Add, change or delete a memory: *missing*, no build piece covers it
  - A rule change or a thing to remember saved as a proposal you accept or decline: *has*, new in piece 8
  - An accepted proposal takes effect (the rule, the plan or the memory really changes): *missing*
  - The agent proposing a change on its own, without being asked: *missing*
  - A review of its own results (approval rate, blocked messages, test outcomes): *missing*, piece 9

## What still looks real on the page but is sample content

| On the page | Truth |
|---|---|
| The "Running" label next to the task name | Nothing is sent to a real person |
| The task's flow chart, steps, wording and Settings | Sample content from the demo, not the real plan |
| "Booked by the agent: 0" | A fixed zero; test bookings are on the Schedule page |
| "Passed on to you" on the Dashboard | Sample content from the demo |

## What comes next

Everything planned so far is built. Piece 9 follows only if wanted.

| To build | Feature it fills | Status |
|---|---|---|
| T3: rules for unhappy, angry and complaining customers; an action per tag; a first message for leads with no messages; a price in a timed message | 3.3, 4.3, 5.4, 6.2 | Built today |
| Piece 8: ask the agent, as the shop owner; a rule change saved as a proposal | 6.5, 7.3 | Built today |
| T4: lead priority in three bands, with a reason line | 2.6 | Built today |
| Piece 9: review and report | 6.3, 7.3 | Not decided; piece 8 is done, so it can be decided now |

Waiting for you, not for a build:

| What | Feature |
|---|---|
| Read the 16 messages the agent wrote, and approve, edit or reject them | 3.2, 4.1 |
| Review 30 tagged leads | 2.4 |
| Answer the 13 "stop contacting?" items in "Needs you" | 4.3 |
| Read some of the test conversations | 5.1 |
| The shop's real content in place of the defaults, the booking link, the full address, and its policies | 1.3 |

Not in the current plan:

| What | Feature |
|---|---|
| A strategy for leads older than 30 days | 2.2, 2.6 |
| Survey and interviews | 1.3 |
| Industry numbers, the local market, the struggles and best examples of pet businesses | 1.5, 1.6, 1.7 |
| Reading data automatically or live (left out on purpose) | 1.1 |
| Confirming or changing the plan on the page | 3.1 |
| Sending to a real person through AI Receptionist; writing bookings into MoeGo (never, by design of this test version) | 4.5, 5.3 |
| Two dogs in one conversation; a reset button on the page | 5.3, 5.6 |
| Adding, changing or deleting a memory | 7.3 |
