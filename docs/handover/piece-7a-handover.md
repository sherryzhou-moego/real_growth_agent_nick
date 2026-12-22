# Piece 7a hand-over: conversations in the command line (2026-12-22)

Read this when you change the customer simulator, the reply call and its actions, the price guardrail, live tags, a lead's clock or `simulate --reset` (piece 7a), or when you start piece 7b, which shows the conversations in the page.

Built against `docs/plan.md` sections 0, 1.3 (step 5), 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, all of section 2, section 3 and row 7a of section 4. Nobody is contacted, nothing is written to MoeGo, Redshift was not touched. Counts only below. Chinese twin: `piece-7a-handover.zh.md` (for the user only).

## Commands (from growth-agent-runtime/)

| Command | Does |
|---|---|
| `simulate --dry-run` | Which 20 leads get a simulated customer, by attitude, service wanted, starting state and source. Calls nothing, writes nothing |
| `simulate` | Plays each simulated lead as far as it can go. A draft the user has not approved stops that lead ("waiting for your approval"); run it again after approving |
| `simulate --auto-approve` | The same, and every waiting timed message of a simulated lead is approved for the simulation (actor `simulate`, not the user), so all run to an end |
| `simulate --limit N`, `--attitude KEY` | At most N leads this run; only the leads with that attitude |
| `simulate --reset` | The simulation back to its start. See "Reset" |

Tests: 246 pass (208 before, 38 new in `tests/test_conversation.py`; three older tests were changed, see "Reset").

## What was built

| Part | Where | Note |
|---|---|---|
| Price lookup | `core/catalog.py` | `get_service_prices(catalog, family, weight_lbs)`: the service for the weight band, two services near a band edge, the family's range with no weight. `quotable_prices`, `agent_text` (the whole catalog for the reply call), `menu_text` (the public part for the simulator) |
| Price guardrail | `core/guardrails.py` | `check_quote`: every amount in a reply must be a listed price of a service or of an add-on marked `customer`; a discount or "free" is blocked. `asks_for_person`: a plain request for a person, found by code |
| Conversation log | `core/ledger.py` | Schema version 7. Tables `conversation_messages` and `conversations`; columns `timed_messages.sim` and `planned_send_at`. Methods `say`, `conversation`, `turns`, `last_inbound`, `talk`, `talks`, `set_talk`, `deliver`. `events()` now also gives one `inbound` event per customer message of the log |
| Agent side | `core/conversation.py` | `customer_says` is the one entry point for an incoming message, simulated or typed. `agent_turn` is the reply call; `hand_off`, `record_opt_out`, `book_slot`, `live_tags`, `check_text` |
| Simulator | `core/simulator.py` | `pick`, `assign` and `persona` (who is simulated and as what), `customer_message` (the simulator call), `play` (one lead on its clock), `run`, `reset` |
| Attitudes | `shops/liberty-dog-spa/attitudes.yaml` | The 8 attitudes, how many leads each (20 in all), what the simulator is told. Content, not code |
| Planner | `core/planner.py` | The "replied, then quiet" step now also follows a customer message of the log |
| Command | `runtime/cli.py` | `_add_simulate`, listed in `COMMANDS` |
| Shop content | `shops/liberty-dog-spa/services.yaml` | One new line, `quoting.borderline_lbs: 3`: the number behind the existing sentence "within about 3 lbs" |

## One incoming message (`conversation.customer_says`)

1. The message is logged with its origin (`simulated` or `typed`; `real` is refused).
2. Code, before any model call: a STOP word (`guardrails.is_stop_message`) records an opt-out, writes the system line "opt-out recorded" and nothing else. A plain request for a person hands off at once. An opted-out lead gets nothing.
3. Live tags: one tagger call (`claude-haiku-5-5`) on the conversation; the lead's tags of that origin are replaced, real tags stay. The reply call sees the labels.
4. At the 8th customer message the lead is handed off.
5. The reply call (`claude-opus-5-6`, call name `reply`) answers with one action. Up to 4 calls for one message, look-ups and retries included.

| Action | What code does |
|---|---|
| `reply` | The text is checked, then stored as delivered |
| `look_up_slots` | Plan 1.5 `get_open_slots` for one service on the lead's clock; the model is called again with up to 16 times |
| `book_slot` | `bookings.apply`: the booking guardrails run (no double booking, catalog only, no opt-out). Refused: the model is told and the times are looked up again. Booked: the confirmation is delivered and the conversation ends |
| `hand_off` | A `hand_off` event with the model's brief; the customer gets the model's one line if it passed the checks, else the shop's line from `rules.yaml` |
| `record_opt_out` | An `opt_out` event; nothing is delivered |
| `mark_declined` | One line, then a `declined` event. Not a suppression |
| `send_link` | Nails only (plan section 5): the booking link, and the conversation ends as `link_sent` |

Every text is checked before it is stored (`check_text`): known placeholders only, a time only as the id of a time that was shown (code writes the time), the price guardrail, no phone or email, at most 700 characters. A failed text is not delivered, the hit is recorded under a run named `conversation`, the model is told why. After 4 calls with nothing usable, or when a call fails, the lead is handed off with the shop's line.

## What the calls receive (plan section 2)

| | Reply | Simulator |
|---|---|---|
| System | The four knowledge entries (rules part), then the task, the shop's tone, hand-off rule and topics, and the whole catalog. Cached | The task and the public menu. No knowledge entry, no rule |
| User message | The time; the lead card as a token; tag labels; what the conversation settled (weight, family, service); real past messages, scrubbed, only while `use_message_text` is on; the price lookup; open times; the conversation; the turn count | The persona and the messages delivered to it. No token, no system line |
| Names | Owner and pet names are placeholders; staff are `{groomer_N}`; times are in words | The same |

All three calls (reply, simulator, live tagger) go through `model.send`, so through the outgoing check, and are logged in `model_calls`. `CALL_MODELS` was not changed: `reply` and `simulator` run on `claude-opus-5-6`, the tagger on `claude-haiku-5-5`.

## The simulated leads

- `pick`: task leads with a step waiting, due or scheduled and no guardrail in the way, taken in turn from each starting state and source. On the current snapshot: 20 of the 24 leads with consent; 12 contacted with no reply, 5 not contacted, 3 replied; 10 from online booking, 10 from intake forms.
- `assign`: fixed seed, so the same leads and personas on every run of one snapshot. Attitudes: 3 each of books quickly, asks about price, wants a specific day or groomer, slow; 2 each of not interested, asks for a person, complains, STOP.
- The persona holds what only the customer knows: weight (the pet record, else drawn from the first-visit mix) and the family wanted (drawn from what that coat group or weight really books). `cover` then forces one groom, one bath, one nails-only, one dog near a band edge and one owner who does not know the weight.
- The personas are stored in `conversations.persona` at the first run and reused. Only the simulator call reads them.

## The clock (plan 1.4)

One per lead (`lead_clock`). `play` moves it: to a scheduled step's due time, to a message's delivery time, and by the customer's reply time (`reply_minutes` of the attitude). It never moves while a draft waits. A draft that `play` queues on that clock is marked `sim` and is written by the model as `write` does.

## Reset (`Ledger.reset_simulated`)

Goes: every conversation, conversation message, booking, lead event, guardrail hit, tag and tag proposal of origin simulated or typed; every clock; every action that is not the user's; every timed message a simulation run queued, unless the user acted on it.

Stays: the user's actions on drafts, the timed messages `plan` queued with their wording, real tags, the tag list, the feedback file, the model log, lead tokens. A message the simulation approved or delivered goes back to `draft`, or to the status after the user's own last action, with its planned send time.

This is narrower than before: until this piece `reset_simulated` deleted every timed message and every action, the user's included. Three tests that expected that were changed (`tests/test_approval.py`, `tests/test_planner.py`).

## Live run (2026-12-22)

Made on a temporary copy, not on the real ledger: a second shop folder with a copy of `state.sqlite` and `leads.json` under `data/`, links to the snapshot and the key file, and the copied `tags.yaml` set to approved so live tags could run. Reason: `--auto-approve` uses up the 16 drafts that wait for the user. The copy was deleted afterwards.

| | Count |
|---|---|
| Conversations run to an end | 20 of 20 (two single runs first, then one run of the other 18) |
| How they ended | booked 9, handed off 6, opted out 2, declined 2, booking link sent 1 |
| By attitude | books quickly: 2 booked, 1 link sent. Asks about price: 2 booked, 1 handed off. Specific day or groomer: 2 booked, 1 handed off. Slow: 3 booked. Not interested: 2 declined. Asks for a person: 2 handed off (found by code). Complains: 2 handed off. STOP: 2 opted out |
| Simulated bookings | 9 (7 small groom, 1 medium bath, 1 large bath) |
| Log rows | 97: agent 55, customer 34 (one of them the STOP word, written by code with no call), system 8 |
| Timed messages delivered | 23; 7 of them queued by the run on a lead's clock |
| Tag rows | 28 on 17 leads, all origin simulated |
| Guardrail hits in conversations | 0 price hits; 2 hand-offs by the ask-for-a-person scan |
| Rows of another origin written | 0 |

Model calls, from the copy's log: 111 sent, none refused by the outgoing check, none unusable.

| Call | Model | Calls | Input | Output | Cache read | Cache write |
|---|---|---|---|---|---|---|
| reply | `claude-opus-5-6` | 40 | 33,638 | 8,079 | 474,045 | 12,155 |
| simulator | `claude-opus-5-6` | 33 | 12,964 | 1,511 | 44,160 | 1,380 |
| write a timed message | `claude-opus-5-6` | 7 | 2,635 | 1,825 | 42,414 | 7,069 |
| tagger | `claude-haiku-5-5` | 31 | 13,346 | 9,921 | 74,790 | 2,493 |

Cost: about $0.65. Opus 5.6 at $4 input, $20 output, $0.20 cache read, $5 cache write per million tokens (the pricing page, read 2026-12-22): about $0.64. The Haiku calls add about one cent at the rates in the piece 6 note, which were not read again.

`simulate --reset` on the copy: 20 conversations, 97 messages, 9 bookings and 19 lead events went; the timed messages went from 23 back to 16 and matched the real ledger's row for row (id, status, step, send time, text); the model log stayed.

## State afterwards

The real ledger holds the same 16 drafts with the same text, no actions, no conversations, no bookings, no tags, and the same 21 model calls. It is now at schema version 7 (two empty tables and two empty columns were added when `simulate --dry-run` opened it). The live run's 111 calls are not in its log: they were in the copy. `shops/liberty-dog-spa/tags.yaml` and `shop.yaml` were not touched. No server was started.

## Not checked

- A run on the real ledger. The user or the main session decides when: `simulate --auto-approve` there uses the 16 waiting drafts until `--reset`.
- Live tags with the user's own approved list (the list is still `approved: false`; the copy used the proposed 25).
- `simulate` without `--auto-approve` on real data, and a message typed by the user (`origin` typed): unit tests only.
- The price guardrail on a live answer: no live reply stated a wrong amount. Tests cover it.
- How the 20 conversations read. Two were read in full; the rest were checked by counts.

## Decisions taken by default

| Point | Now | To change it |
|---|---|---|
| Tools | The reply call returns one action as structured output and code carries it out; a look-up is a second call. The SDK's tool runner is not used, as in piece 5 | `agent_turn` |
| A price | Only an exact listed price passes. A total of two prices is blocked, so the agent is told not to add up | `check_quote` |
| Hand-off wording | The model's one line when it passes the checks, else `hand_off.customer_line` | `conversation.hand_off` |
| "Not interested" | The model's action `mark_declined`; code does not detect it | |
| Nails only | `send_link` ends the conversation as `link_sent`. The lead's state stays "replied, not booked", because there is no eighth state; a later `plan` could still queue its nudge | A state or an event for "handled" |
| Which lead gets which attitude | A seeded shuffle. The plan lets real tags decide; no lead has real tags yet | `assign` |
| A customer who goes quiet | One more step of the playbook is delivered; silent again, the conversation ends as `went_quiet` or `no_reply` | `play` |
| Evidence of a live tag | `lead_tags.note` holds "conversation message <id>"; `evidence_message_id` stays empty, because it points into the snapshot | `page_tags` in 7b |
| Two dogs, add-ons | Left to the model inside the rules it is given; two bookings in one conversation are not built: the first booking ends it | `agent_turn` |

## Against the brief

- Two early edits were not ordinary file edits: `core/catalog.py` was rewritten whole from the shell, and three insertions into `core/guardrails.py` were made by a script of exact, asserted replacements. Both were checked with `git diff`. Everything after was an ordinary edit.
- `CLAUDE.md` has one new line under "Working rules" (every incoming message goes through `conversation.customer_says`; a reply is stored only after the checks pass; `reset_simulated` must never remove what the user did). The permission system blocked it at first; it was added after the user confirmed it. The other `CLAUDE.md` edits are the command and four layout lines.

## For piece 7b

- The user typing as a customer: `conversation.open_ctx(shop, led)` then `customer_says(ctx, cid, text, origin="typed")`, inside `ledger.session(shop)`. Close `ctx.con`. The simulator must pause for that lead: `play` does not check for typed rows yet.
- The Chat tab's data is `led.conversation(cid)`: sender, kind, channel, text with placeholders (`content.render` fills them; `{groomer_N}` needs the staff first name from `conversation.groomer_names`), origin, action. `state.json` does not carry it yet.
- `leads[].shown_state` already follows the log. `core/state.message_state` now has a `delivered` label.
- The page still says "there is no customer simulator yet" under the approve button (`web/index.html`, search that sentence).
- "Advance a lead's clock" in the page is `simulator.play` for one lead.
