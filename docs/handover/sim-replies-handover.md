# Sim-replies hand-over: simulated customers who reply and book (2026-12-22)

Read this when you change who the customer simulator plays: the customers in `shops/liberty-dog-spa/attitudes.yaml` and their fields, the reply share, how customers are dealt to leads, the customer who never answers, or the "Booked by the agent" number in the page; or when you build the page that edits these customers.

Why: the user saw almost every lead as "Contacted, no reply", few tags and no booking. Two causes were found. The simulation had never been run on the real ledger (no simulator call is in the model log), so the page showed real states only. And "Booked by the agent" in the page was a fixed 0. Nobody is contacted, nothing is written to MoeGo, Redshift was not touched, no model was called. Counts only below. Chinese twin: `sim-replies-handover.zh.md` (for the user only).

## What changed

| Part | Where | Note |
|---|---|---|
| The customers | `shops/liberty-dog-spa/attitudes.yaml` | Rewritten: 22 customers as plain fields, and a `settings` block. All invented text |
| Simulator | `core/simulator.py` | Reads the new fields. `brief_of`, `load_settings`, `spread`, `deck`, `aims` are new; `persona`, `cover`, `assign`, `customer_message`, `people_of`, `run` changed. No customer key or wording is left in code |
| Page | `web/index.html` | `liveBooked()`: the "Booked by the agent" number. Search `sim-replies` |
| Tests | `tests/test_sim_replies.py` (new, 16), `tests/test_conversation.py` (one test changed) | 439 in all, 423 before |

Not changed: `core/guardrails.py`, `core/conversation.py`, `core/state.py`, `core/ledger.py`, `tags.yaml`, `CLAUDE.md`.

## The file

`settings.leads` (24) and `settings.reply_share` (0.9) are both marked `DEFAULT`: guesses, not the user's numbers. The share is set high on purpose so a demo run shows tags and bookings.

Fields of one customer: `key`, `label`, `background`, `wants`, `situation`, `how_they_reply`, `reply` (false = never answers), `weight`, `books`, `reaches` (`tags`, `status`, `complaint`), `picks_up_call`, `reply_minutes`, `quiet_after`, `first_message`. The header of the file explains each. `{groomer}` in a text is replaced by one of the shop's groomers as a placeholder. An older file with `brief`, `count` and `says` still loads.

`reaches` is for the user and the tests only: neither the simulator nor the agent sees it. It says what the customer is written to show; whether the tagger gives that tag is seen only in a live run.

| Customer (`key`) | Meant to show | Books |
|---|---|---|
| `saturday_mornings` | limited_times | yes |
| `asks_price` | asks_about_price | yes |
| `named_groomer` | asks_for_one_groomer, praises_groomer; status satisfied | yes |
| `dryer_fear` | special_requests | yes |
| `short_notice` | open_to_short_notice, states_services_wanted, replies_fast | yes |
| `happy_referral` | praises_service; status satisfied | yes |
| `rebooks_after_cancel` | changes_bookings | yes |
| `unsure_which_service` | status confused | yes |
| `slow_texter` | books_by_text | yes |
| `visit_first` | open_to_phone_calls, not_booking_now | no |
| `comparing_shops` | asks_about_price, states_services_wanted, not_booking_now | no |
| `after_payday` | not_booking_now | no |
| `not_now` | not_booking_now | no |
| `two_dogs` | books_multiple_dogs | no |
| `prefers_online` | books_online | no |
| `prefers_phone` | books_by_phone, open_to_phone_calls | no |
| `asks_to_stop` | asked_not_to_contact | no |
| `stop_word` | none (the keyword; code records the opt-out) | no |
| `unhappy` | status unhappy (the reply is held for the user) | no |
| `angry` | status angry (no reply; the lead goes to the user) | no |
| `complains` | complained_before, the complaint flag, status unhappy | no |
| `never_replies` | nothing: `reply: false` | no |

All 18 tags, all 5 statuses and the complaint flag are named by at least one customer who answers (tested against `tags.yaml`).

## How customers are dealt to leads

1. `pick` is unchanged: only task leads with a step waiting, due or scheduled and no guardrail in the way. On the current data that is 24 of the 45 leads in the task. The other 21 are held by a guardrail (19 cannot be texted, 2 real opt-outs) and get no simulated customer; they keep their real state.
2. `deck`: of n leads, `round(n × (1 − reply_share))` get a customer with `reply: false`; the rest get one who answers.
3. `spread`: every customer once before any twice (the heaviest first if there are fewer leads than customers), the rest by `weight`. No chance in it.
4. Which lead gets which customer is the same seeded shuffle as before. `cover` (a groom, a bath, nails only, a dog near a band edge, an unknown weight) is now set on the customers with `books: true`.
5. A customer with `reply: false` costs no model call: `customer_message` returns silence. The lead ends as `no_reply`.

`simulate --dry-run` on the current data: 24 simulated leads, 22 answer, 2 never do, 10 mean to book (`saturday_mornings` twice), 21 kinds that answer each at least once; "meant to show: 18 of the 18 tags in the tag list, 5 statuses, the complaint flag".

## The page

- The lead list and the drawer already showed the state after a conversation, marked "· simulated" (piece 3a). Not changed.
- "Booked by the agent" on the lead task was a fixed 0. It now counts the leads whose shown state is booked and whose origin is not real, and says under the number, for example, "3 simulated · not a real booking". Clicking it still opens the Done tab with those leads. The dashboard card's status line adds "N booked in the simulation".
- The real numbers beside it (`task.by_state`, the funnel) are not touched: a lead booked in the simulation still counts in its real state there.
- The conversation is on the lead's Chat tab and the local booking on the Schedule page, as before.

## Checks

| Check | Result |
|---|---|
| `.venv/bin/python -m unittest discover -s tests` | 439 pass |
| `simulate --dry-run` | Works; counts above |
| `leads --monitor` directly before and after the dry run | Identical output |
| The page from the user's running server (port 8775, not stopped, not restarted) | Loads the new file with no script error; "Booked by the agent" shows 0 and "Nothing has been sent", which is right before any run |

While this piece was built the user worked in the page: all 16 drafts are now approved and the 2 "do not contact" items were answered "not a stop request". That moved two leads in the priority part of `leads --monitor` between the first and the last reading; the funnel part is the same. None of it came from this piece.

## Not verified

- **A live run.** No model was called. Whether the simulator plays each customer as written, whether the tagger then gives the tag in `reaches`, and how many of the 10 really book is not known. A full `simulate --auto-approve` on 24 leads is estimated at about $0.80 (piece 7a: $0.65 for 20 leads).
- The "Booked by the agent" number above 0 in a browser: there is no simulated booking in the ledger yet. A test checks the page's code line and the data it reads.
- `replies_fast` and `changes_bookings` are the weakest: the first depends on the tagger reading reply times, the second on a customer only saying they cancelled before.
- The texts of the 22 customers were not reviewed by the user.

## Against the brief

The first change to `core/simulator.py` was made by a script of exact, asserted replacements, not by ordinary file edits. The result was checked with `git diff`. Every later change (the page, the tests, the documents) was an ordinary edit.

## Left as it was

- One conversation books once. `rebooks_after_cancel` asks to move the time before confirming, not after.
- A nails-only lead ends as "booking link sent" and stays "replied, not booked". `cover` still gives one booking customer nails only, so on the current data at most 9 of the 10 can end as booked.
- There is no button in the page that runs the whole simulation: it is `simulate` in the command line, or "Deliver to the simulated customer" lead by lead.

## For the page that edits the customers

- Read and write `shops/<shop>/attitudes.yaml` only; the field list is in "The file". A comment in the file is lost if code rewrites it with a YAML library.
- The customers are stored per lead in `conversations.persona` at the first run, so an edit shows only after "Reset the simulation".
- `simulator.load_attitudes` refuses a customer with no key or no description; `load_settings` refuses a share that is not a number. Use both to check a save.
- Keep `reaches` in step with `tags.yaml`: `tests/test_sim_replies.py` fails when a customer names a tag that is not on the list, or a tag of the list has no customer.
