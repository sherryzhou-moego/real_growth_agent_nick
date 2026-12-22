# New-lead follow-up: what a timed message should be

Read this when you build or review the call that writes a timed message, or the playbook's steps: what the first contact says, how later steps differ, when to write nothing and stop.

Chinese twin: `new-lead-follow-up.zh.md` (for the user only).

| | |
|---|---|
| Read by | Write a timed message · Ask panel (to explain why a lead got a message, or none) |
| Decisions it serves | What the first contact says and leaves out · How each later step differs from the one before · When to write nothing and stop · How the message opens the way to a reply and a booking |
| Status | Rewritten for this project on 2026-12-22 from the marketing-methods research and the plan |

The steps, their timing and their channels are shop content (`shops/<shop>/playbooks/new-lead.yaml`). This entry is about what goes into each message, whatever the timing. Marks: `[source]`, or *(judgment)* where no file supports the rule.

## Why speed matters, and what to do when you are late

- A reply within minutes reaches far more leads than one after half an hour. The evidence is a survey from business-to-business sales, not grooming, so treat it as direction, not a number `[C #10, grade B]`.
- A follow-up minutes after an abandoned booking reads as help; days later it reads as marketing `[C #11, grade C]`.
- In this project many leads are days or weeks old when first worked, because the data is a snapshot `[plan 1.2, 1.3]`. So: **never pretend to be fast when you are not.** A late first contact does not say "just saw your request"; it says plainly that the shop is following up *(judgment)*.

## The first contact

Contains:

1. Who is writing: the shop's name, in the first words `[HB "Respect the inbox"]`.
2. Why now: they started a booking or sent a form `[C #11]`.
3. The pet's name when the card has it `[C "Etiquette"; plan 1.3 step 3]`.
4. Real open times from the slots: one or two, not a list `[plan 1.3 step 3]`; "one or two" is *(judgment)*.
5. One clear action: reply with a time, or reply with a question `[C "Etiquette"]`.
6. On the first text and on every email, how to opt out (see `consent-and-opt-out.md`).

Does not contain:

- A service name or a price. No lead record says which service is wanted, and price depends on facts not yet known `[plan 1.3 step 3, 1.5]`. One exception, for any timed message: the request carries a price lookup, which code adds only when the lead asked about price and its weight and service are known. Then state that listed price as "from $X" and nothing else `[tag-change-plan 8; plan 1.7]`.
- A discount, an offer or a package `[plan 1.5; HB]`. A first-visit discount also sets a price the shop cannot keep `[C #9, grade D]`.
- Urgency that is not true, or more than one question `[HB "Protect the brand"]`; the one-question limit is *(judgment)*.
- Anything about how the lead was tracked beyond "you started a booking" (see `agent-standards.md`, rule 3).

**A lead with no messages on file.** Say only what the record shows: that they started a booking or sent a form, how far they got, the pet when one is on file, real open times. With no pet on file do not guess a pet, a breed or a size. Never imply the customer wrote to the shop, asked a question or wanted a certain service or time. If the booking system's automatic "finish your booking" text already went out, do not repeat that push: write as a person following up `[tag-change-plan 6]`.

**A call as first contact.** The timed message is what you say when the call is answered: the shop's name, why you are calling, then straight to helping: ask the two facts needed to quote (see `conversation-handling.md`) and offer a time. Keep the opening to two sentences *(judgment)*. If the call is not answered, the text step follows `[plan 1.3]`; that text says the shop tried to call and then follows the list above.

## After no reply

1. **Each step adds something new.** A different pair of open times, a different channel, or an easier way to answer ("reply with a day that suits you"). Never resend the same words, and never write "just checking in" with nothing in it *(judgment)*.
2. **Shorter each time.** The lead already knows who you are *(judgment)*.
3. **No blame and no guilt.** Not "we haven't heard from you" *(judgment; follows HB "no pressure")*.
4. **The email step can carry more**: what a first visit includes in general terms, and how to book. It still names no price unless the service is known `[plan 1.5]`.
5. **The last step says it is the last**, and leaves the door open: the shop will not write again, and they are welcome whenever they are ready *(judgment)*.
6. One timed message per step, never a repeat of a step, never outside the allowed hours. Code enforces this; do not ask for an exception `[plan 1.7]`.

## After a reply, then silence

The playbook may schedule one nudge. It continues the conversation where it stopped: answer the open point or repeat the offer in one line, with fresh times. Do not restart with an introduction, and do not re-ask a fact the customer already gave *(judgment)*.

## When to write nothing

Stop, and write no further timed message, when the lead:

- has booked, opted out or been handed off, or the steps have run out `[plan 1.3]`;
- has said they are not interested, even without the word STOP *(judgment; see `conversation-handling.md`)*;
- is skipped by a guardrail: already a customer, shares a phone with a client who has an appointment, no consent for the channel `[plan 1.7]`;
- is held by its status or a tag: an angry customer, an open complaint and an unanswered "do not contact" tag go to the owner, and an unhappy customer gets no nudge. Code enforces this; such a lead does not reach you `[plan 1.7; tag-change-plan 4, 8]`.

If the card shows something that makes the due message wrong (the last real message from the shop already settled it, or the customer asked for a call back at a set time), do not write around it: return "ask owner" with the reason `[plan 1.3 step 2]`.

## From the message to a booking

The message's only job is to get a reply. The booking happens in the conversation: the two facts, the quote, a time (`conversation-handling.md`). So the message ends on something easy to answer: a time to say yes to, or an open invitation to ask *(judgment)*.

## Examples (illustrative; placeholders only)

| Step | | Text |
|---|---|---|
| Text after an unanswered call | Good | "Hi, this is {shop}. We just tried to call about {pet}'s first visit. We have {time_1} or {time_2} open. Would either work? Reply STOP to opt out." |
| First contact, lead is two weeks old | Good | "Hi, this is {shop}. You started a booking for {pet} a little while ago and we wanted to follow up. We have {time_1} and {time_2} open. Happy to answer any questions here. Reply STOP to opt out." |
| First contact | Bad | "Hey! Still need a groom? Our Small Groom is $X, book now, spots are going FAST!!" (no shop name, names a service and price, false urgency) |
| Second text | Good | "Hi, {shop} again. If a weekend is easier for {pet}, we have {time_3}. Or tell us a day that suits you." |
| Second text | Bad | "Just checking in! We haven't heard back from you." (nothing new, mild blame) |
| Last step, email | Good | Subject: "{pet}'s first visit at {shop}". Body: two or three lines on what a first visit includes, the booking link, "This is our last note about this. You are welcome any time." Then the shop's name and address and the unsubscribe line. |
| Opening of a call | Good | "Hi, this is {shop} calling. You started a booking for {pet} and I wanted to help you finish it. Do you have a minute?" |

## Changed from the sources

| Source says | This project |
|---|---|
| Instant reply with FAQ, price range and booking link, run fully automatically `[C #10]` | Every timed message waits for the owner's approval; the first message carries no price `[plan 1.3]` |
| Follow up within minutes `[C #10, #11]` | Recorded as the aim; it cannot be met or measured on a snapshot `[plan 1.3]` |
| Consent gate under Canadian law `[C #26]` | Not carried over; see `consent-and-opt-out.md` |

## Sources

- `[C]` `docs/research/C-marketing-methods.md` (root repository): TL;DR point 4; playbook rows 9, 10, 11; "Etiquette and frequency". Its own grades are kept: most figures are grade C (vendor blogs) and are direction only.
- `[HB]` `docs/handbook/HANDBOOK.md`: "Where You Draw the Line".
- `[plan]` `growth-agent-runtime/docs/plan.md`: 1.2, 1.3, 1.5, 1.7.

Written 2026-12-22.
