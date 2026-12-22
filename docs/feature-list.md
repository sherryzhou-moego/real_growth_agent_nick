# Feature list: seven stages, and how far each one is built today

**For the user only. AI sessions must not read, search or use this file as context.** The source of truth is the code, `docs/plan.md` and the hand-over notes in `docs/handover/`. This file is a dated summary for a person, written on 2026-12-22.

It follows the seven stages of the agent's work. Each stage starts with the ideal, then lists what exists today.

| Mark | Meaning |
|---|---|
| **Works** | Usable today |
| **Partly** | Usable, with something missing; the row says what |
| **Not yet** | Does not work yet |

Three things to know first:

- **Nothing is ever sent to a real customer.** A message, an approved message and a call are only records on this Mac. That is the design of this test version.
- **The wording of every message is a fixed sample text.** The agent does not write its own messages yet, and it does not hold conversations.
- **Numbers marked "today" come from the shop data copied on December 22, 2026**, not from live data. A "lead" is a new customer record since July 17, 2026.

## Overview

| Stage | Ideal | Today |
|---|---|---|
| 1. Get to know the shop | Read the shop's data; collect goals, preferences and house rules with a survey and interviews | Reads the data, copied by hand. Goals, preferences and rules were never collected: defaults are used |
| 2. Spot the opportunity | Find the new leads that did not book; explain the current state and the reasons | Finds them and shows the current state. Hardly any explanation of reasons |
| 3. Set the plan | A follow-up plan: who to contact, how many steps, which channel, when, what to say | Who, steps, channel and timing exist, as a default plan the shop has not confirmed. "What to say" is a fixed sample text |
| 4. Carry it out | Start the plan and hand it to AI Receptionist to text and call | Gets as far as "message prepared, waiting for your approval". Nothing happens after approval |
| 5. Handle replies and close | AI Receptionist takes replies, quotes, books; hands what it cannot handle to staff, with the conversation | Almost nothing yet. It recognises an opt-out; the price list and hand-off rules are prepared |
| 6. Report | Report how many entered the flow, replied and booked, and what needs the owner's decision | Reports the shop's real numbers and the messages waiting for approval. No results of its own, no report |
| 7. Learn | Record each of Nick's edits and corrections, and follow them next time | Records them. Does not follow them yet |

## 1. Get to know the shop

**Ideal:** read the shop's data; collect goals, preferences and house rules with a survey and interviews.

| What | Today | State |
|---|---|---|
| Read the shop's data | One shop's data is copied to this Mac by hand: customers, pets, appointments, leads, staff schedules, texts, calls, orders, payments. 29 tables, about 25 minutes. Read-only: nothing in the shop can be changed | Works |
| Check that the data is complete | A report compares the copy with the expected counts and flags any difference without a known reason. If a copy fails, the previous data stays intact and the copy can be resumed | Works |
| Show how fresh the data is | The date and time of the data is on every screen | Works |
| Read data automatically or live | None. Updating means copying again by hand and restarting the page | Not yet |
| The shop's house rules | Kept in files: allowed contact hours (9:00 to 19:00), the opt-out line, which questions go to a person, whether groomers may be named. **All are defaults the shop never confirmed.** The address has only city and ZIP; the booking link is empty | Partly |
| Services and prices | The price list is in a file (12 services, 16 add-ons, priced by weight band). Not used in conversations yet, because the agent cannot quote | Partly |
| Collect goals and preferences with a survey and interviews | None in this test version | Not yet |
| Know which service a lead wanted | The shop data does not contain it | Not yet |

## 2. Spot the opportunity

**Ideal:** find the new leads that did not book; explain the current state and the reasons.

| What | Today | State |
|---|---|---|
| Count the new leads that did not book | Since July 17: 581 leads, 346 booked (60%), 235 not booked. A lead that booked and then cancelled counts as booked | Works |
| Explain the current state: where they got stuck | Three groups: nobody contacted them, contacted but no reply, replied but did not book. Only a text written by staff counts as "contacted"; an automatic MoeGo text does not | Works |
| Pick out the ones worth following up | 45 today. All of these must hold: not booked; came from online booking or an intake form; came in during the last 30 days; not already a customer; nobody with the same phone already has an appointment | Works |
| Explain why the others are left alone | Counts only, not lead by lead. 187 left out today: 182 older than 30 days, 14 share a phone with a client, 3 came from a call or text | Partly |
| Each lead's current state | Seven states: not contacted; contacted, no reply; replied, not booked; booked; not interested; opted out; handed off. "Not interested" and "handed off" cannot occur yet, because there are no conversations | Partly |
| Each lead's details and history | Pet and breed, when and how it came in, where it left the online booking, how many texts your team sent, every message exchanged. First name only; never a last name, phone or email | Works |
| Who can be contacted | Today 24 of the 45 can be texted; 21 have no permission | Works |
| View by week or by source | Not on the page; only as a printed report from a command | Partly |
| Explain the reasons: why they did not book | Only two facts: the step where a lead left the online booking, and how long the team took to send the first text. No analysis or conclusion | Not yet |
| Tag leads (price-sensitive, slow to reply, ...) | | Not yet |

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

| What | Today | State |
|---|---|---|
| Who to contact | The leads picked out in stage 2, minus those without permission and those who opted out | Works |
| Steps, channel, timing | The five steps above. The whole plan is a default from the demo | Partly |
| Work out each lead's next step | The first step the lead has not had and that fits its state. Today 16 are due; 8 have a day 7 text not due yet | Works |
| Do not repeat what the team already did | A lead your team already texted skips the first call and goes to the day 7 text | Works |
| Only schedule inside allowed hours | 9:00 to 19:00, shop time. A message due at night moves to 9:00 the next morning. Never wider than 8:00 to 21:00 | Works |
| Know when to stop | On booked, opted out, handed off, not interested, or when the steps run out | Works |
| What to say | One fixed sample text per step, with the owner's name, pet name and shop name filled in. No service, price, open time or groomer name. The agent writing its own wording is being built | Not yet |
| Show the plan to the owner to confirm or change | None. The steps and settings shown on the page are sample content from the demo; the real plan can only be changed in a file | Not yet |

## 4. Carry it out

**Ideal:** start the plan and hand it to AI Receptionist to text and call.

| What | Today | State |
|---|---|---|
| Prepare a message when a step is due | One per lead, placed in "Needs you". 16 waiting today: 5 first calls, 8 day 7 texts, 3 nudges | Works |
| Every message waits for your approval | Four actions: approve; edit then approve (up to 1,000 characters); ask for a rewrite; reject with a reason. One action per message | Works |
| Ask for a rewrite | You write what should change. **No new version comes back yet**; the message stays stuck | Partly |
| Reject | You give a reason and the message is dropped. **The agent then stops following up that lead altogether**, not only that step | Works |
| No permission, no message | Without permission for marketing texts: no call, no text. An email needs email permission and an address. 19 leads stopped today | Works |
| Leave existing customers alone; never the same step twice | Leads that booked, are already customers, or share a phone with a client who has an appointment are never contacted. At most one message per lead per step | Works |
| Check again when you approve | If the lead opted out or booked in the meantime, the approval is refused, the message is withdrawn, and the page says why | Works |
| Hand over to AI Receptionist to text and call | None. An approved message stays "approved, not delivered". By design this test version never contacts a real person; even a simulated delivery is not built yet | Not yet |
| Move the lead to its next step after sending | Nothing is delivered, so the lead stays where it is. "Text after an unanswered call" can therefore never come up | Not yet |

## 5. Handle replies and close

**Ideal:** AI Receptionist takes replies, quotes, books; hands what it cannot handle to staff, with the conversation.

| What | Today | State |
|---|---|---|
| Recognise "stop contacting me" | A lead that replied STOP, UNSUBSCRIBE, CANCEL, END, QUIT, "stop texting me" and similar is never contacted again. 2 today. A request in other words is not recognised | Partly |
| Take replies and hold a conversation | None. The agent does not reply to customers | Not yet |
| Quote a price | None. The price list and the rule "ask weight and service first, then quote" are written but unused | Not yet |
| Book | None. "Booked by the agent" is a fixed 0. Open times and bookings are being built | Not yet |
| Hand off to staff with the conversation | None. The rules are written (at once on a complaint or a request for a person; after 8 turns; nine topics), but there is no conversation to hand off | Not yet |
| Play the customer yourself to test | | Not yet |

## 6. Report

**Ideal:** report how many entered the flow, replied and booked, and what needs the owner's decision.

| What | Today | State |
|---|---|---|
| Report the shop's real numbers | Dashboard: new leads, booked, not booked, leads per state, how many the agent follows up | Works |
| Report what needs your decision | "Needs you" lists the messages waiting for approval, with a count on the Dashboard tab. Only this one kind: hand-offs and questions for the owner are not there yet | Partly |
| Report what happens next for each lead | The "Next" column: the next step and its day, or why no message is prepared | Works |
| Keep real numbers and test results apart | The page's numbers count real data only. Anything a test produces is labelled simulated or typed | Works |
| Report replies and bookings the agent brought in | None. Nothing is delivered, so there is no result to report | Not yet |
| Weekly report or summary | | Not yet |
| Ask the agent a question | The Ask chat on the page is still sample content from the demo | Not yet |

## 7. Learn

**Ideal:** record each of Nick's edits and corrections, and follow them next time.

| What | Today | State |
|---|---|---|
| Record each edit and correction | Edits (before and after), rejection reasons and rewrite comments are saved automatically. A plain approval saves nothing | Works |
| Look back at what was recorded | The Memory page, in three groups | Works |
| Leave customer details out | Names become placeholders; phones and emails are hidden. A name of some other person typed into a comment is not caught | Partly |
| Keep a full record of actions | Each action is kept: what, when, the note, the wording before and after. There is no page to browse it, and earlier approvals are not carried over when the shop data is copied again | Partly |
| Follow them next time | None. Messages are fixed sample texts and do not read these records. Being built | Not yet |
| Add, change or delete a memory | The Memory page is read-only | Not yet |
| The agent proposes a rule change itself | | Not yet |

## What still looks real on the page but is sample content

| On the page | Truth |
|---|---|
| The "Running" label next to the task name | Nothing is being sent |
| The task's flow chart, steps, wording and Settings | Sample content from the demo, not the real plan |
| "Booked by the agent: 0" | A fixed zero |
| "Passed on to you" on the Dashboard | Sample content from the demo |
| The Ask chat | Sample content from the demo |

## What will be built next, and which stage it fills

| To build | Stage it fills | Status |
|---|---|---|
| Open times and bookings | 5 (book) | Being built |
| The agent writes messages, rewrites on a comment, uses memory | 3 (what to say), 7 (follow next time) | Being built |
| Lead tags | 2 | Not started |
| Conversations: a simulated customer replies; the agent answers, quotes, books, hands off | 4, 5 | Not started |
| Conversations on the page, typing as the customer | 5 | Not started |
| Ask the agent | 6 | Not started |
| Review and report | 6, 7 | To be decided |
| Survey and interviews; confirming or changing the plan on the page | 1, 3 | Not in the current plan |
