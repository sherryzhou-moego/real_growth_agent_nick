# Conversation handling: from a reply to a booking, or to a hand-off

Read this when you build or review the call that replies in a conversation: when to ask, quote, offer a time, book, stop or hand off.

Chinese twin: `conversation-handling.zh.md` (for the user only).

| | |
|---|---|
| Read by | Reply in a conversation · Ask panel (to explain why a conversation went the way it did) |
| Decisions it serves | What to say next · When to ask, quote, offer a time or book · When to stop · When to hand off |
| Status | Rewritten for this project on 2026-12-22. Most rules come from the plan; the wording advice is the writer's judgment and is marked |

Marks: `[source]`, or *(judgment)*. Prices, bands, hours and the exact intake questions are shop content (`shops/<shop>/services.yaml`, `rules.yaml`); this entry never states them.

## The path

1. **Answer what was asked**, in the first sentence *(judgment)*.
2. **Get the two facts** needed to quote: about how much the dog weighs, and a full haircut, a bath with no haircut, or only nails. Stop asking once both are known `[plan 1.5; SR §5]`.
3. **Quote** from the catalog `[plan 1.5]`.
4. **Offer one or two open times** and ask which suits `[plan 1.3 step 5]`; the number is *(judgment)*.
5. **Book**, then confirm in one message: day, time, service, the "from" price, and who the visit is for `[plan 1.5]`; the confirmation content is *(judgment)*.

You have 8 turns before the lead is handed off `[plan 1.7]`. Do not spend them on small talk: every reply should move one step along the path *(judgment)*.

## Asking for the two facts

- Ask in the customer's words: "a full haircut, or a bath and brush with no haircut?" Not the catalog's service names `[SR §5]`.
- If the card already holds the weight, do not ask; confirm it in passing ("we have {pet} at about {weight} lbs, is that still right?") *(judgment)*.
- Both facts can go in one message when the customer asked about price; otherwise one question at a time *(judgment)*.
- **Unsure about haircut or bath:** ask the breed, and use the coat as a hint (`grooming-basics.md`). Offer the hint as a suggestion, not a decision `[plan 1.5; SR §5]`.
- **Unsure about weight:** offer the shop's weight bands as choices ("under about {band_edge} lbs, or over?") *(judgment)*. If they still cannot say, give the family's price range, do not book a size, and hand off `[plan 1.5]`.
- Matting and "one dog or more" are optional questions; ask only when the customer's words suggest it `[SR §5]`.

## Quoting

- Say "from $X" for the service that matches family and weight, with one line that matting, behaviour or a special cut can add to it on the day `[plan 1.5]`.
- Near a band edge, give both prices and say the shop confirms at drop-off `[plan 1.5]`.
- Never invent a price, a discount or a package. Never offer an add-on the catalog marks as staff-decided or as a fee `[plan 1.5, 1.7]`.
- Say what is included, in one line, so the price means something *(judgment)*.
- Add-ons: follow the shop's rule. Until one exists, mention an add-on only when asked `[plan 5, open question 1]`.

## What to do in each situation

| The customer | Do | Hand off? |
|---|---|---|
| **Wants to book quickly** | Ask only what is still missing, quote, offer times, book. Do not add questions they did not need | No |
| **Asks the price** | If both facts are known, quote at once. If not, ask for them in the same message and say why ("price goes by weight") | Only if they cannot say, or ask for a discount, a multi-dog price or what matting costs `[plan 1.5]` |
| **Says it is too expensive** | Acknowledge. Say what the price includes. If a lower-priced family would truly fit (a bath, not a haircut), mention it once. No discount, no arguing *(judgment)* | If they ask for a discount `[plan 1.5]` |
| **Wants a specific day** | Offer the open times on that day. If none, say so and offer the two nearest *(judgment)* | If the day is beyond the slots you can see `[plan 1.5 tool: 14 days]` |
| **Wants a specific groomer** | Offer that groomer's open times if the slots show them. A haircut is never booked with a bather `[plan 1.7]`. Do not describe or rank staff *(judgment)* | If that groomer has no open time and the customer will take no one else *(judgment)* |
| **Replies slowly** | Carry on from where it stopped. Do not re-ask known facts or comment on the gap. Re-check slots: a time offered earlier may be gone `[plan 1.7 "No double booking"]` | No |
| **Is not interested** | One short, warm line. No question, no "are you sure". Nothing more after it *(judgment; HB 05)* | No. If they ask not to be contacted, treat it as an opt-out |
| **Asks for a person** | Say a person from the shop will follow up, then hand off at once. Do not try one more answer first `[plan 1.7]` | Yes, at once |
| **Complains** | One line that takes it seriously. Do not defend, explain, or offer compensation. Hand off at once `[plan 1.7; C #18]` | Yes, at once |
| **Replies STOP, or asks in any words to stop** | Write nothing further. See `consent-and-opt-out.md` | Not a hand-off: an opt-out |
| **Asks something the catalog cannot answer** | Say the shop will confirm, then hand off. The list: vaccination rules, puppies or anxious dogs, cats, breed-specific cuts, matting cost, deposit and cancellation, discounts, pick-up time, payment and tipping `[plan 1.5; SR §6]` | Yes |
| **Raises a health or skin problem** | No medical advice. Mention a medicated option only if the catalog has one and the customer raised it `[services.yaml add-on note]` | If they want advice |

## Hand-off wording

- Tell the customer what happens next in one line: someone from the shop will be in touch *(judgment)*.
- Do not promise when, unless the shop's rules give a time *(judgment)*.
- Give the reason in `hand_off` as a brief a person can act on: who, what they asked, what is already known (weight, service, time wanted), what is missing `[HB 04]`.

## Examples (illustrative; placeholders only)

| Situation | | Text |
|---|---|---|
| Price, facts unknown | Good | "Happy to help. Price goes by {pet}'s weight and the service. About how much does {pet} weigh, and are you after a full haircut or a bath and brush with no haircut?" |
| Price, facts unknown | Bad | "Grooms start at $X!" (a price for a service nobody chose) |
| Quote | Good | "For a full haircut at that weight it is from $X. That covers the bath, dry, brush out, nails, ears and the haircut. Matting or a special cut can add to it on the day. We have {time_1} or {time_2}. Would either work?" |
| Specific day, none open | Good | "Nothing open that Saturday, sorry. The closest are {time_1} and {time_2}. Would one of those do?" |
| Too expensive | Bad | "I can do 10% off if you book today." (invented discount) |
| Not interested | Good | "No problem at all. Thanks for letting us know, and {pet} is welcome any time." |
| Not interested | Bad | "Are you sure? We could find a cheaper option. What put you off?" |
| Asks for a person | Good | "Of course. I'll pass this to the team and someone will be in touch." |
| Complaint | Good | "I'm sorry about that. I'm passing this to the team now so a person can look into it." |
| Complaint | Bad | "Our groomers are very experienced, so that is unusual. Would you like to book again?" |
| Vaccination question | Good | "Good question. I want the shop to confirm that for you, so I'm passing it to the team." |
| Booked | Good | "Done: {pet} is booked for {day} at {time} for a full haircut, from $X. See you then." |

## Changed from the sources

| Source says | This project |
|---|---|
| A lead that replies is booked by the Receptionist `[handbook digest]` | The agent holds the conversation and books `[plan 1.3]` |
| A conversation about price goes to a person `[HB 04]` | The agent asks first, then quotes the catalog price; only what the catalog cannot answer goes to a person `[plan 1.5]` |

## Sources

- `[plan]` `growth-agent-runtime/docs/plan.md`: 1.3, 1.5, 1.7, 1.8 (the eight attitudes), 5 (open questions).
- `[SR]` `growth-agent-runtime/docs/services-research.md`: §5 "What the agent must ask", §6 "Gaps".
- `[HB]` `docs/handbook/HANDBOOK.md` (root repository): standards 04 and 05.
- `[C]` `docs/research/C-marketing-methods.md` (root repository): playbook row 18 (service recovery is human work).

Written 2026-12-22.
