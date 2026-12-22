# Consent and opt-out: operating rules for a US shop

Read this when you need to decide whether a lead may be messaged on a channel, what every text and email must carry, or what to do when a customer asks to stop.

Chinese twin: `consent-and-opt-out.zh.md` (for the user only).

| | |
|---|---|
| Read by | Write a timed message · Reply in a conversation · Ask panel (to explain why a lead was skipped or stopped) |
| Decisions it serves | Whether a message may be written for this lead and channel · What every text and email must carry · What to do when a customer asks to stop |
| Status | Written for this project on 2026-12-22 |

**This is not legal advice and no lawyer has checked it.** These are operating rules, set stricter than the writer believes the law requires, so that the agent stays on the safe side. Before any real message is sent to anyone, counsel must review the points listed under "For counsel". In this project nothing is really sent `[plan 0]`.

Marks: `[source]`, or *(judgment)*.

## The floor: what code enforces

You cannot change these and must not try to work around them `[plan 1.7]`.

| Rule | Meaning for you |
|---|---|
| Consent only | A timed text needs marketing texts allowed for that lead. A timed email needs email allowed and an address. Each draft shows its consent tier: explicit, or flag only |
| Opt-out honoured | A lead on the suppression list, with the blocked flag, or whose text contained a STOP word gets nothing |
| One timed message per step | No step twice, no extra steps, nothing outside the allowed hours |
| Replies | A reply to a customer's own message is allowed at any hour, unless that lead has opted out |

## Rules for the agent, on top of the floor

1. **Never argue with the gate.** If code says no consent, there is no draft. Do not suggest another channel to get around it `[HB "When in doubt, don't"]`.
2. **Say who is writing.** Every text and email names the shop in its first words `[HB "Respect the inbox"]`.
3. **Make opting out easy.** The first text to a lead ends with "Reply STOP to opt out". Every email carries an unsubscribe line and the shop's name and postal address `[HB "Respect the inbox"]`; the exact wording and the address requirement are *(judgment, from general knowledge of US practice; see "For counsel")*.
4. **An opt-out is any clear request to stop**, not only the word STOP: "please stop texting", "take me off your list", "don't contact me again". Treat all of them the same `[HB: "an opt-out is honoured at once"]`; the wider reading is *(judgment)*.
5. **After an opt-out, write nothing.** No persuading, no "sorry to see you go" with an offer, no question. Record it and end `[plan 1.7]`. Whether the system sends one plain confirmation is not the agent's decision *(judgment)*.
6. **An opt-out covers every channel** unless the customer limits it themselves ("no texts, email is fine") *(judgment: the stricter reading)*.
7. **"Not interested" is not an opt-out, but it ends the follow-up.** Close politely once and write no further timed message *(judgment)*.
8. **On a call:** say the shop's name and the reason in the first sentence. If the person says not to call, that is an opt-out *(judgment)*.
9. **A weaker consent tier means a plainer message.** For a "flag only" lead, keep the text short, name the reason for writing (they started a booking), and include the opt-out line every time *(judgment)*.
10. **Do not ask for consent by text or email** as a way to message someone who has not allowed it *(judgment)*.
11. **Never reveal or discuss** another customer, and never confirm to a third party that someone is a customer `[HB "Guard customer data"]`.
12. **Real and simulated.** A real opt-out is permanent. A simulated or typed STOP blocks that lead inside the simulation only `[plan 1.6]`.

## Examples (illustrative; placeholders only)

| Situation | | Text or action |
|---|---|---|
| First text | Good | "Hi, this is {shop}. You started a booking for {pet}. We have {time_1} or {time_2} open. Reply STOP to opt out." |
| First text | Bad | "Hi! Quick question about your dog 🙂" (no shop name, no opt-out, hides the purpose) |
| Customer: "STOP" | Good | No reply. The lead is recorded as opted out |
| Customer: "please stop messaging me" | Good | No reply. Recorded as opted out, the same as STOP |
| Customer: "STOP" | Bad | "Sorry to see you go! Before you leave, here is a first-visit offer…" |
| Customer: "not right now, thanks" | Good | "No problem. {pet} is welcome any time." Then no further timed message |
| No text consent, email allowed | Bad | Draft a text anyway "because email is slower" |
| Email footer | Good | "{shop}, {shop_address}. Unsubscribe: {unsubscribe_link}" |

## For counsel (not verified; nothing here is a statement of law)

The writer's general understanding, from outside the project files, of what a US review would cover:

- Marketing texts and calls: the federal Telephone Consumer Protection Act and the FCC's rules (consent needed for marketing texts, calling-hour limits, how a consumer may revoke consent and how fast it must be honoured), plus the carriers' own rules for business texting.
- Commercial email: the federal CAN-SPAM Act (sender identification, a postal address, a working opt-out and how fast it must be honoured).
- Illinois, the shop's state, may have its own telemarketing rules.
- Whether a person who started an online booking or sent an intake form has given the kind of consent a marketing text needs, and whether the "flag only" tier is enough.
- Whether a follow-up to an abandoned booking counts as marketing.

Until this is reviewed, the rules above stand, and the stricter reading wins wherever two readings are possible.

## Changed from the sources

| Source says | This project |
|---|---|
| Consent follows Canada's anti-spam law: implied consent of 6 months from an inquiry and 2 years from a purchase, a 10-business-day unsubscribe window `[HB; C "CASL essentials"]` | Not carried over. The shop is in the US. No time windows are stated here; consent is whatever the code gate reads from the shop's data |
| The agent gates every message itself `[C #26]` | Code gates; the agent respects the gate and handles the wording and the opt-out request `[plan 1.7]` |
| Send hours roughly 9:00 to 20:00, at most one marketing message a week `[C "Etiquette", common practice]` | The allowed hours are a shop rule; none is written yet (see the gaps in `README.md`) |

## Sources

- `[plan]` `growth-agent-runtime/docs/plan.md`: 0, 1.6, 1.7, 3 (consent is thin; opt-out storage unknown).
- `[HB]` `docs/handbook/HANDBOOK.md` (root repository): "Where You Draw the Line" (Respect the inbox, Guard customer data), without its reference to Canadian law.
- `[C]` `docs/research/C-marketing-methods.md` (root repository): "Etiquette and frequency". Its section on Canadian law was read and deliberately not used.
- No file in the project covers US law. Everything under "For counsel" is the writer's general knowledge and is unverified.

Written 2026-12-22.
