# Piece T3 hand-over: status rules, tag actions and rules, the first message for a lead with no messages (2026-12-22)

Read this when you change what a status, the complaint flag or a tag's rule makes the agent do, held replies, the "do not contact" confirmation in "Needs you", the price in a timed message or the first message for a lead with no messages (piece T3), or when you start piece T4, which ranks the leads.

Built against `docs/tag-change-plan.md` sections 4 (change B, the rules half), 6 (change E), 8 (change G, the actions and rules), 10, 11 and 12. Change H (ranking) is piece T4 and was not built.

## What the user does

1. Restart `serve` (Ctrl+C, then `.venv/bin/python -m runtime serve`): a server started before this piece runs the old code. `serve` runs `plan` first, so the rules apply to the real ledger from that start. The dry run says: 0 waiting or approved drafts are withdrawn, 2 leads are held by an unanswered "do not contact" tag.
2. In the page, Dashboard, "Needs you": answer each "Asked not to contact" item with "Confirm: do not contact" or "Not a stop request". 13 real leads carry that tag; the ones that are open leads appear there.
3. `.venv/bin/python -m runtime plan --dry-run` prints how many leads each rule holds and the leads with no message on file by case. `.venv/bin/python -m runtime tags` prints leads per rule.
4. Read `shops/liberty-dog-spa/playbooks/new-lead.md`, section "What the first message opens with": four openings, all marked DEFAULT. Change the wording there.
5. Read the decisions taken by default at the end of this note and say which to change.

## What was built

| Part | Where | Note |
|---|---|---|
| A lead's care | `core/handling.py` (new): `cares`, `care`, `model_lines`, `fits`, `price_lookup`, `timed_prices`, `first_message_case`, `first_message_lines`, `decide_stop`, `summary` | One dict per lead read from the ledger: the status in force, the complaint flag, the tags with label, specifics, action and rule, and what follows from them (`hand_off_tags`, `stop_pending`, `no_nudge`, `quote_price`, `prefer`) |
| Status guardrail | `core/guardrails.py`: `hand_off_reason`, `hold_reason`, `status_blocks`, `check_reply`, `check_timed_quote`; `check_message(..., care, step_kind)` | Angry, an open complaint or a `hand_off` tag: no timed message, no reply. Unhappy: no nudge or check-in, replies held. `no_nudge` tag: no nudge. Unanswered `confirm_stop` tag: no timed message, replies held. Guardrail name `status`; reasons in `REASON_LABELS` |
| Step kind | `core/content.py`: `Step.kind`; `shops/liberty-dog-spa/playbooks/new-lead.yaml` | `first_contact`, `nudge` or `check_in` on each step. The file marks 2 steps `first_contact` and 3 `nudge` |
| Planner | `core/planner.py`: `evaluate`, `summarize`, `first_cases`, `run` | Every lead is checked with its care; an open lead with nothing due is still checked, so a waiting draft is withdrawn when a rule starts to apply. `plan` prints the leads held per reason and the leads with no message by case |
| Approval | `core/approval.py`: `price_blocks`, `apply` | The rules and the price check run again on approve and on edit. An edit that only fails the price check is refused and the draft stays |
| Conversation | `core/conversation.py`: `care_of`, `status_hand_off`, `store`, `release_held`, `HeldRefused` | Every reply goes through `store`, which checks the rule again: delivered, held, or ended. Angry or complaint: the shop's fixed hand-off line, no reply call. A word scan for a complaint hands off even when the tagger fails or there is no tag list |
| Held replies | `core/ledger.py`: tables `held_replies`, `stop_reviews`, schema version 10; methods `held`, `hold_reply`, `decide_held`, `stop_reviews`, `add_stop_review` | A held reply keeps the action the agent intended (for example a booking); approving carries it out. A new customer message withdraws older held replies. `reset_simulated` removes simulated and typed rows of both tables, never the user's answers on real tags |
| "Do not contact" | `core/handling.py`: `decide_stop`; `core/chat.py`: `stop`; `core/serve.py`: `POST /api/leads/<id>/confirm-stop`, `/not-a-stop` | Confirm: a `stop_reviews` row, which `Ledger.suppression()` counts with origin `confirmed`; held replies withdrawn; an open conversation ends `opted_out`. Not a stop: the tag row is removed |
| Held reply endpoints | `core/chat.py`: `held`; `core/serve.py`: `/approve-reply`, `/edit-reply`, `/reject-reply` | Same host and origin checks as every write. Edit and reject need `{text}`, at most 1,000 characters |
| Writer | `core/writer.py`: `user_text`, `validate`, `prepare`, `conversation_prices`; `core/tools.py`: `pick_slots(..., prefer)`, `days_since_recovery_text` | The request carries the status, each tag with its specifics and action, the open times with the fitting ones first, the case of a lead with no messages, and the catalog price when the rule allows it. A price in the answer that is not that price fails `validate` |
| Simulator | `core/simulator.py`: `_deliver`, `play` | A timed message is checked again before it is stored as delivered. A held reply is released by `--auto-approve`, otherwise the lead waits. A lead stopped by a hand-off rule ends `needs_you` |
| Page data | `core/state.py`: top-level `needs_you`, `held_by_status`; per lead `needs_you`, `has_pet` | Details in `web/live-agent-notes.md` |
| Page | `web/index.html`: `liveAskRow`, `liveNeeds`, `liveNeedsOpen`, `liveTagsHtml` | Search `piece T3` |
| Shop content | `shops/liberty-dog-spa/tags.yaml` (`rule: quote_price` on `asks_about_price`; header comment), `playbooks/new-lead.yaml`, `playbooks/new-lead.md`; `knowledge/new-lead-follow-up.md` | The four openings are DEFAULT |
| Tests | `tests/test_tag_rules.py` (new, 47); one assertion changed in `tests/test_conversation.py` and one in `tests/test_tag_specifics.py` | 354 tests pass (307 before). Each rule is also tested with the stand-in model answering the opposite. Every name and message in them is invented |

## Where each rule is enforced

| Rule | Queued (`plan`) | Approved or edited | Stored as delivered | Reply |
|---|---|---|---|---|
| Angry, open complaint, `hand_off` tag | blocked, a waiting draft withdrawn | refused | withdrawn | no reply call; the fixed line; conversation ends handed off |
| Unhappy | nudge and check-in blocked | refused | withdrawn | held for the user |
| `no_nudge` tag | nudge blocked | refused | withdrawn | not affected |
| `confirm_stop` tag, unanswered | every step blocked | refused | withdrawn | held, and release refused until answered |
| Price in a timed message | at `write`: `validate` | `price_blocks` | `price_blocks` | `check_quote`, as before |

## What was run

- Tests: `.venv/bin/python -m unittest discover -s tests` → 354, OK.
- Real ledger, dry runs only. `plan --dry-run`: 45 task leads; would queue 0; 16 waiting (2 approved, 14 drafts); held by status 2 (both an unanswered stop tag); 0 waiting or approved drafts withdrawn; 16 open leads with no message (3 left at choosing a time, 5 left earlier, 1 intake form with a pet, 7 source only). `write --dry-run`: 0 to write. `tags`: leads per rule on real tags: `confirm_stop` 13, `no_nudge` 6, `prefer_slots` 4, `quote_price` 3, `hand_off` 0. The real `state.sqlite` moved to schema version 10 when it was opened (two empty tables added); nothing else changed in it.
- Live, on a temporary copy of the shop (the method of the piece 7a hand-over: the snapshot and the key linked, not copied; deleted afterwards). `write`: 5 drafts written, 0 invalid; 2 for leads with no messages, 1 with a time preference (the fitting time came first), 1 with a price (the catalog "from" price of the right size). `simulate --auto-approve`: 20 leads: booked 6, handed off 6, declined 2, opted out 2, link sent 1, no reply 1, needs you 1, waiting for the user 1.
- The special paths on the copy: the lead set to angry ended `needs_you` with no message from the agent. The lead set to unhappy got no nudge and ended `no_reply`. The lead with an unanswered stop tag got nothing and stayed waiting. Of the two customers who complain, one was flagged with an open complaint (no reply call, the fixed line, handed off) and one was read as unhappy without the flag (the model chose to hand off; the fixed line was used). One reply to an unhappy customer was held, with a booking; the auto-approval released it and the booking was made.
- Model calls on the copy, all runs: reply 31, simulator 27, write 9 (Opus), tagger 25 (Haiku); 0 requests refused by the outgoing check. About 0.62 US dollars in all.
- Browser, on the copy, port 8779: "Needs you" listed 3 stop items and 2 status items; "Confirm: do not contact" and "Not a stop request" each removed their item and wrote the row. No held reply was waiting at that moment, so the Approve, Edit and Reject buttons were not clicked in the browser; the tests cover their endpoints.

## Decisions taken by default

1. A fifth rule, `quote_price`, on "Asks about price": it is what lets a timed message state a price. The service is known only from a conversation; the weight from the conversation, else from the pet record when the lead has exactly one pet with a weight.
2. All three later steps of the playbook are `nudge`. So "Not booking now" also stops the day 30 email, although its action sentence says "the day 30 email still goes". Mark that step `check_in` in `new-lead.yaml` to let it through; an unhappy lead would still not get it.
3. A status read in a conversation (simulated or typed) wins over the real status for that conversation, as in T2.
4. While a reply is held, a hand-off the model chooses is not held: the lead goes to the user with the shop's fixed line.
5. Rejecting a held reply hands the lead to the user and sends the customer nothing.
6. A confirmed stop is a `stop_reviews` row, not a lead event: the lead is blocked by `opt_out` in `plan`, and its state on the funnel does not become "opted out".
7. "Not a stop request" deletes the tag row. If a later message is tagged the same way, the item comes back.
8. Tag rules apply whether or not the tag list was approved, and to tags of every confidence.
9. Edit and Reject of a held reply ask through the browser's own prompt box.
10. Held replies write nothing to the feedback file.

## Known limits, and for piece T4

- The tagger does not always set the complaint flag on a complaint (1 of 2 in the run); the word scan did not catch it either. Such a customer is treated as unhappy: replies held, not handed off by code.
- In a simulated run, a lead stopped by a hand-off rule keeps its waiting draft until the next `plan`; the draft cannot be approved or delivered meanwhile.
- One written draft put a tag's note in quotation marks. The knowledge entry says not to quote a note back; no code checks it.
- Two writer calls answered with a question for the owner instead of a draft (a nudge for a lead who never replied). That behaviour is older than this piece.
- T4 ranks leads: `handling.cares` already gives it the status and tags per lead; `planner.first_cases` gives the leads with no message.
