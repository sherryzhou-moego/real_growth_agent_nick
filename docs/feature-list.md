# Feature list: seven stages, and how far each one is built today

**For the user only. AI sessions must not read, search or use this file as context.** The source of truth is the code, `docs/plan.md`, `docs/tag-change-plan.md` and the hand-over notes in `docs/handover/`. This file is a dated summary for a person, updated on 2026-12-22 after pieces 4, 5, 6, 7a and 7b were built.

It follows the seven stages of the agent's work. Each stage starts with the ideal, then lists what exists today.

| Mark | Meaning |
|---|---|
| **Works** | Usable today |
| **Partly** | Usable, with something missing; the row says what |
| **Not yet** | Does not work yet; the row says whether it is planned |

Four things to know first:

- **Nothing is ever sent to a real customer.** That is the design of this test version. Where a row says a conversation "works", the customer is either a second AI that plays the customer (the simulator) or you typing as the customer.
- **The agent now writes its own messages and holds conversations.** Writing, replying and the simulated customer use Claude Opus 5.6; tagging one lead uses the cheaper Claude Haiku 5.5. Phones, emails and owner names never go to the model: code refuses any request that holds one.
- **Nobody has reviewed the quality yet.** The 16 messages the agent wrote and most of the 20 test conversations have been counted, not read.
- **Numbers marked "today" come from the shop data copied on December 22, 2026**, not from live data. A "lead" is a new customer record since July 17, 2026.

## Overview

| Stage | Ideal | Today |
|---|---|---|
| 1. Get to know the shop | Read the shop's data; collect goals, preferences and house rules with a survey and interviews | Reads the data, the price list and the staff calendar. Goals, preferences, rules and policies were never collected: defaults are used |
| 2. Spot the opportunity | Find the new leads that did not book; explain the current state and the reasons | Finds them and shows the current state. A tag list of 23 is approved, but only 20 leads have been through tagging. Reasons and priority are planned |
| 3. Set the plan | A follow-up plan: who to contact, how many steps, which channel, when, what to say | Who, steps, channel and timing exist, as a default plan the shop has not confirmed. The agent now writes "what to say" itself; nobody has reviewed it |
| 4. Carry it out | Start the plan and hand it to AI Receptionist to text and call | Every message waits for your approval; an approved one can be delivered to a simulated customer, and the lead then moves to its next step. Never to a real person |
| 5. Handle replies and close | AI Receptionist takes replies, quotes, books; hands what it cannot handle to staff, with the conversation | Works with a simulated customer or with you typing: it answers, quotes from the price list, books an open time, hands off, records an opt-out. The shop's policies are missing |
| 6. Report | Report how many entered the flow, replied and booked, and what needs the owner's decision | Reports the shop's real numbers, the messages waiting for you, every test booking and every model call. No summary of its own results, no report, no Ask |
| 7. Learn | Record each of Nick's edits and corrections, and follow them next time | Records them, and the agent reads them when it writes a timed message. Not in conversation replies; the effect has not been checked |

## 1. Get to know the shop

**Ideal:** read the shop's data; collect goals, preferences and house rules with a survey and interviews.

| What | Today | State |
|---|---|---|
| Read the shop's data | One shop's data is copied to this Mac by hand: customers, pets, appointments, leads, staff schedules, texts, calls, orders, payments. 29 tables, about 25 minutes. Read-only: nothing in the shop can be changed | Works |
| Check that the data is complete | A report compares the copy with the expected counts and flags any difference without a known reason. If a copy fails, the previous data stays intact and the copy can be resumed | Works |
| Show how fresh the data is | The date and time of the data is on every screen | Works |
| Services and prices | The price list is in a file (12 services, 16 add-ons, priced by weight band), with which staff role performs which service. The agent now quotes and books from it | Works |
| Know when the shop has open times | Computed from the staff schedules, the shop's hours, real appointments and calendar blocks. Checked against four months of real bookings: 96.9% of 3,278 fall inside the computed hours (pass mark 95%). Online booking's own rules (lead time, buffers, which staff take new clients) are not applied | Works |
| The shop's house rules and tone | Kept in files: allowed contact hours (9:00 to 19:00), the opt-out line, tone and sign-off, which questions go to a person, whether groomers may be named, the step between offered times. **All are defaults the shop never confirmed.** The address has only city and ZIP; the booking link is empty | Partly |
| The shop's policies | Missing: vaccination, deposit and cancellation, puppies, the cost of matting. The agent hands these questions to a person | Not yet |
| Know which service a lead wanted | The shop data does not contain it. In a conversation the agent asks. Reading it from a lead's past messages is planned (T2) | Partly |
| Read data automatically or live | None. Updating means copying again by hand and restarting the page. Left out on purpose | Not yet |
| Collect goals and preferences with a survey and interviews | None in this test version. Not in the current plan | Not yet |

## 2. Spot the opportunity

**Ideal:** find the new leads that did not book; explain the current state and the reasons.

| What | Today | State |
|---|---|---|
| Count the new leads that did not book | Since July 17: 581 leads, 346 booked (60%), 235 not booked. A lead that booked and then cancelled counts as booked | Works |
| Explain the current state: where they got stuck | Three groups: nobody contacted them, contacted but no reply, replied but did not book. Only a text written by staff counts as "contacted"; an automatic MoeGo text does not | Works |
| Pick out the ones worth following up | 45 today. All of these must hold: not booked; came from online booking or an intake form; came in during the last 30 days; not already a customer; nobody with the same phone already has an appointment | Works |
| Each lead's current state | Seven states: not contacted; contacted, no reply; replied, not booked; booked; not interested; opted out; handed off. "Not interested" and "handed off" now come up in test conversations. A state reached in a test is labelled as such and never changes the real counts | Works |
| Each lead's details and history | Pet and breed, when and how it came in, where it left the online booking, how many texts your team sent, every message exchanged, now also as a chat view. First name only; never a last name, phone or email | Works |
| Who can be contacted | Today 24 of the 45 can be texted; 21 have no permission | Works |
| Explain why the others are left alone | Counts only, not lead by lead. 187 left out today: 182 older than 30 days, 14 share a phone with a client, 3 came from a call or text | Partly |
| Tag leads from their messages | The agent proposed a tag list from 200 conversations; you edited and approved it: 23 entries (18 tags and 5 statuses). A lead's tags show in its drawer, each with the message behind it; tags about health, money, family and similar traits are dropped by code. In a test conversation the tags update after every customer message. **On the real data only 20 leads have been through tagging; 2 got a tag. About 220 are still to run, and your review of 30 is not done.** 339 leads have no message a person wrote, so nothing to tag | Partly |
| Leads and bookings by source | A printed report from a command. A table on the page, with booking rates per source, is being built now (T1) | Partly |
| Clean email text before tagging | Web code and quoted old emails are not removed yet, so a long email is cut before the customer's own words. Being built now (T1) | Not yet |
| Explain the reasons: why they did not book | Only two facts per lead: the step where it left the online booking, and how long the team took to send the first text. A table of booking rates per group of leads is being built now (T1) | Not yet |
| A tag carries its specifics; one status per customer | Today a tag is only a name: "limited times", not which days. A status (satisfied, neutral, confused, unhappy, angry) is still just another tag. Planned (T2), followed by tagging all leads again | Not yet |
| Whom to follow up first, and why | Planned (T4): three bands, high, medium and low, from fixed rules, with one line of reason per lead. It only orders the work | Not yet |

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
| Work out each lead's next step | The first step the lead has not had and that fits its state. Today 16 have a message prepared; 8 have a day 7 text not due yet | Works |
| Do not repeat what the team already did | A lead your team already texted skips the first call and goes to the day 7 text | Works |
| Only schedule inside allowed hours | 9:00 to 19:00, shop time. A message due at night moves to 9:00 the next morning. Never wider than 8:00 to 21:00 | Works |
| Know when to stop | On booked, opted out, handed off, not interested, or when the steps run out | Works |
| What to say: the agent writes it | The agent writes each message from the lead's facts (source, state, pet breed and weight, where it left the booking), the shop's tone, your earlier corrections and up to two real open times. Code checks every message: no price, no phone or email, only a real open time, the opt-out line on a text, a length limit. All 16 were written in the first run. **Nobody has read them yet**, and the tone is a default | Partly |
| What to say uses what the lead told us | The writer sees no tags today. Planned (T3): each tag changes what the agent does (15 of the 18 tags), and a price may be stated when the lead asked about price | Not yet |
| A first message for leads with no messages | Planned (T3): built from what the record does hold | Not yet |
| Show the plan to the owner to confirm or change | None. The steps and settings shown on the page are sample content from the demo; the real plan can only be changed in a file. In the design, but no build piece covers it | Not yet |

## 4. Carry it out

**Ideal:** start the plan and hand it to AI Receptionist to text and call.

| What | Today | State |
|---|---|---|
| Prepare a message when a step is due | One per lead, placed in "Needs you": 5 first calls, 8 day 7 texts, 3 nudges. Today 14 wait for you and 2 are approved | Works |
| Every message waits for your approval | Four actions: approve; edit then approve (up to 1,000 characters); ask for a rewrite; reject with a reason. One action per message | Works |
| Ask for a rewrite | You write what should change and a new version comes back at once, then waits for you again. Built and tested with a stand-in for the model; a live rewrite has not been confirmed | Works |
| Reject | You give a reason and the message is dropped. **The agent then stops following up that lead altogether**, not only that step | Works |
| No permission, no message | Without permission for marketing texts: no call, no text. An email needs email permission and an address. 19 leads stopped today | Works |
| Leave existing customers alone; never the same step twice | Leads that booked, are already customers, or share a phone with a client who has an appointment are never contacted. At most one message per lead per step | Works |
| Check again when you approve | If the lead opted out or booked in the meantime, the approval is refused, the message is withdrawn, and the page says why | Works |
| Keep customer details away from the model | Leads go as codes, names as placeholders filled in on this Mac. A request that holds a phone, an email or an owner's name is refused before it leaves. Every call is logged | Works |
| Your API key | Saved, tested and removed on the page; kept in a local file, never shown again | Works |
| Deliver an approved message to a simulated customer | One click under the approved message, or a command for all 20 simulated leads. Typing as the customer delivers it too | Works |
| Move the lead to its next step after delivery | Each lead has its own clock in the test: it moves to the delivery, the reply and the next step, so "text after an unanswered call" can now come up. It stops whenever a message waits for you | Works |
| Hand over to AI Receptionist to text and call a real person | None, by design: this test version never contacts a real person. Not in the current plan | Not yet |
| Hold back when a customer is unhappy or angry | Planned (T3), as rules in code: angry or complaining goes straight to you; unhappy gets no nudge and every message waits for you; "asked not to contact" becomes a "Needs you" item you confirm by hand | Not yet |

## 5. Handle replies and close

**Ideal:** AI Receptionist takes replies, quotes, books; hands what it cannot handle to staff, with the conversation.

Everything in this stage runs with a simulated customer or with you typing as the customer. On a copy of the data, 20 test conversations ran to an end: 9 booked, 6 handed off, 2 opted out, 2 not interested, 1 sent the booking link. Two were read in full; the rest were only counted. The real working data holds no conversation yet.

| What | Today | State |
|---|---|---|
| Take replies and hold a conversation | The agent answers each customer message on its own, without your approval, as decided. Every reply is checked by code before it is stored: prices, times, no phone or email, length | Works |
| Simulated customers | 20 of the 45 leads get one, in 8 attitudes: books quickly, asks about price, wants a specific day or groomer, slow, not interested, asks for a person, complains, STOP | Works |
| Play the customer yourself | In a lead's Chat tab you type as that customer and the agent answers. The simulator pauses for that lead until you hand it back | Works |
| Quote a price | Asks the dog's weight and groom or bath first, then quotes the listed price. Code blocks any amount that is not on the price list, any discount and any "free". It cannot add two prices into a total | Works |
| Book | Offers real open times and books one. The same time cannot be booked twice; a groom never goes to a bather. The booking is a local test row on the Schedule page; nothing is written to MoeGo. One booking per conversation | Works |
| Hand off to staff with the conversation | At once when the customer asks for a person, and after the 8th customer message: both by code. Otherwise when the agent judges it should, with a short brief. The handed-off lead shows in the list with its conversation | Works |
| Recognise "stop contacting me" | STOP, UNSUBSCRIBE, CANCEL, END, QUIT and similar are caught by code, and the lead is never contacted again: 2 real ones today. In a conversation the agent can also record an opt-out said in other words | Works |
| Recognise "not interested" | The agent's judgment in a conversation. It ends the follow-up without putting the lead on the do-not-contact list | Works |
| Nail trims only | The agent sends the booking link instead of booking, as the shop wants. **The link is not filled in yet** | Partly |
| Questions about the shop's policies | Vaccination, deposit, cancellation, puppies, matting: the agent hands off, because the shop's real policies are missing | Partly |
| Start the test over | A command puts the simulation back to its start and keeps everything you did. There is no button on the page | Partly |
| A complaint always goes to you | Today the agent decides; in the test both complaining customers were handed off, but nothing in code forces it. Planned (T3) | Not yet |
| Two dogs in one conversation | Decided, not built: the first booking ends the conversation. No build piece covers it | Not yet |

## 6. Report

**Ideal:** report how many entered the flow, replied and booked, and what needs the owner's decision.

| What | Today | State |
|---|---|---|
| Report the shop's real numbers | Dashboard: new leads, booked, not booked, leads per state, how many the agent follows up | Works |
| Report what happens next for each lead | The "Next" column: the next step and its day, or why no message is prepared | Works |
| Keep real numbers and test results apart | The page's numbers count real data only. Anything a test produces is labelled simulated or typed | Works |
| Open times and bookings | The Schedule page: open first-visit times for 14 days (173 today for a small groom, almost none in Christmas week), the check against history, and every test booking with its lead, groomer, service and where it came from | Works |
| What went to the model | A log on the page of every call: what was sent, what came back, which model, how many tokens | Works |
| Report what needs your decision | "Needs you" lists the messages waiting for approval, with a count on the Dashboard tab. Hand-offs and "confirm: stop contacting?" are not collected there yet (the second is planned, T3) | Partly |
| Report replies and bookings the agent brought in | Visible lead by lead (state, timeline, chat) and on the Schedule page; a command prints the totals of a test run. On the page "Booked by the agent" is still a fixed 0, and there is no summary | Partly |
| Ask the agent a question | The Ask chat on the page is still sample content from the demo. Planned (piece 8): answers from the data, as the shop owner | Not yet |
| Weekly report or summary | Whether to build it is decided after piece 8 (piece 9) | Not yet |

## 7. Learn

**Ideal:** record each of Nick's edits and corrections, and follow them next time.

| What | Today | State |
|---|---|---|
| Record each edit and correction | Edits (before and after), rejection reasons and rewrite comments are saved automatically. A plain approval saves nothing. 1 record so far | Works |
| Look back at what was recorded | The Memory page, in three groups | Works |
| Follow them next time | The agent reads your records every time it writes or rewrites a timed message. It does not read them when it replies in a conversation. With one record so far, the effect has not been checked | Partly |
| Leave customer details out | Names become placeholders; phones and emails are hidden. A name of some other person typed into a comment is not caught | Partly |
| Keep a full record of actions | Each action is kept: what, when, the note, the wording before and after. There is no page to browse it, and earlier approvals are not carried over when the shop data is copied again | Partly |
| Add, change or delete a memory | The Memory page is read-only. No build piece covers it | Not yet |
| The agent proposes a rule change itself | Planned in part (piece 8): a rule change you ask for in Ask is saved as a proposal you accept or decline | Not yet |
| Review its own results | Approval rate, your comments, blocked messages, test outcomes by attitude: piece 9, decided after piece 8 | Not yet |

## What still looks real on the page but is sample content

| On the page | Truth |
|---|---|
| The "Running" label next to the task name | Nothing is sent to a real person |
| The task's flow chart, steps, wording and Settings | Sample content from the demo, not the real plan |
| "Booked by the agent: 0" | A fixed zero; test bookings are on the Schedule page |
| "Passed on to you" on the Dashboard | Sample content from the demo |
| The Ask chat | Sample content from the demo |

## What will be built next, and which stage it fills

Planned order: T1, T2, T3, piece 8, T4, piece 9.

| To build | Stage it fills | Status |
|---|---|---|
| T1: clean email text before tagging; leads and bookings by source on the page; booking rates per group of leads | 2 | Being built now |
| T2: a tag carries its specifics (which days, which request, which service); one status per customer; then tag all leads again and review 30 | 1, 2 | Planned, next |
| T3: rules for unhappy, angry and complaining customers; an action for each tag; a first message for leads with no messages; a price in a timed message when the lead asked | 3, 4, 5 | Planned. Your nine questions are answered |
| Piece 8: ask the agent, as the shop owner; a rule change saved as a proposal | 6, 7 | Planned |
| T4: lead priority in three bands, with a reason line | 2 | Planned |
| Piece 9: review and report | 6, 7 | Decided after piece 8 |

Waiting for you, not for a build:

| What | Stage |
|---|---|
| Read the 16 messages the agent wrote, and approve, edit or reject them | 3, 4 |
| Read some of the test conversations | 5 |
| Tag the remaining leads and review 30 (better after T2, which changes the tags) | 2 |
| The shop's real content in place of the defaults, the booking link, the full address, and its policies | 1 |

Not in the current plan:

| What | Stage |
|---|---|
| Survey and interviews | 1 |
| Reading data automatically or live (left out on purpose) | 1 |
| Confirming or changing the plan on the page | 3 |
| Sending to a real person through AI Receptionist (never, by design of this test version) | 4 |
| Two dogs in one conversation; a reset button on the page | 5 |
| Adding, changing or deleting a memory | 7 |
