# Apply-proposals hand-over: an accepted proposal changes the shop's rules (2026-12-22)

Read this when you change what accepting a proposal does: the fixed list of settings a proposal may change (`core/settings.py`), the write and its undo (`core/changes.py`), the second confirmation screen, the endpoints `POST /api/proposals/<id>/accept`, `/confirm`, `/decline` and `POST /api/changes/<id>/undo`, the ledger table `rule_changes`, or the "Applied changes" list in the Ask panel.

**No model is called by the code that applies a change.** Nobody is contacted, nothing is written to MoeGo, Redshift is not touched. Counts only below. Chinese twin: `apply-proposals-handover.zh.md` (for the user only).

## The user's decision (2026-12-22)

The user asked the Ask panel "change it to up to 3 months", accepted the proposal, and nothing changed: accepting only recorded the answer. Decision: an accepted proposal must really apply, for a fixed set of settings, in three groups.

- **A**: can change; applied as soon as the user accepts.
- **B**: can change; after accepting, the user confirms once more on a screen that shows the old value, the new value and how many leads it touches.
- **C**: never through a proposal. A request for one is refused with a plain sentence.

## What the user does

1. Restart `serve` (Ctrl+C, then `.venv/bin/python -m runtime serve`): a server started before this runs the old code, where Accept only records.
2. Open "Ask" and ask for a change in plain words, for example "Only work on leads from the last 45 days" or "Send the day 7 text after 5 days".
3. The proposal appears under the chat with the setting it names and the new value. Press Accept.
4. Group A: the panel says what changed and in which file. Group B: the card becomes a confirmation screen (Now, New, File, the counts); press "Confirm change" or "Cancel".
5. "Applied changes" under the chat lists what was changed. "Undo" puts the old value back.

Each apply and each undo rebuilds the lead list and runs the plan, as a restart of `serve` does: drafts that are now due are queued, and a waiting message a rule now holds is withdrawn.

## The settings that can change

Each maps to one value in one shop file that code already reads. The names are the keys of `SETTINGS` in `core/settings.py`.

| Group | Setting | Target | Where it lives | Value |
|---|---|---|---|---|
| A | `lead_window_days` | none | `rules.yaml` → `lead_follow_up.window_days` | whole days, 1 to 365 |
| A | `wait_after_shop_contact_days` | none | `rules.yaml` → `lead_follow_up.wait_after_shop_contact_days` | whole days, 0 to 30 |
| A | `step_wait` | a step id | `playbooks/new-lead.yaml` → that step's `wait` | "N minutes", "N hours" or "N days", at most 365 days |
| A | `step_channel` | a step id | `playbooks/new-lead.yaml` → that step's `channel` | call, text or email |
| A | `priority_days` | `rule id.condition` | `rules.yaml` → `priority`, that rule's `lead_age_days`, `wrote_within_days` or `tag_within_days` | whole days, 1 to 365 |
| A | `priority_tags` | a rule id, or `within_band` | `rules.yaml` → `priority`, that rule's `tags`, or `within_band.value_tags` | 1 to 12 tag keys from the tag list |
| A | `slot_step_minutes` | none | `rules.yaml` → `booking.slot_step_minutes` | 5, 10, 15, 20, 30, 45, 60, 90 or 120 |
| A | `list_service` | none | `rules.yaml` → `booking.list_service` | a service key of `services.yaml` |
| B | `step_kind` | a step id | `playbooks/new-lead.yaml` → that step's `kind` | nudge or check_in; a first contact cannot change |
| B | `tag_rule` | a tag key | `tags.yaml` → that tag's `rule` | none, no_nudge or prefer_slots (prefer_slots only for a tag whose `needs` is times) |
| B | `template_text` | a step id | `playbooks/new-lead-templates.yaml` → that step's text | 1 to 600 characters, the known placeholders only, no phone, no email, no price or discount |

The user's example "whether 'not booking now' still gets the day-30 email" is two of these: `step_kind` of `day_30_email` (check_in lets a no-nudge tag through) or `tag_rule` of `not_booking_now` (none removes the rule).

## Not a real setting yet (not built)

| Asked for | Why it is not on the list |
|---|---|
| The number of steps of the playbook | No value in a file says how many steps there are. Adding or removing a step is a whole block of `new-lead.yaml` plus its text in `new-lead-templates.yaml`, and the ledger stores step ids of existing messages. It needs its own design |
| Who is skipped and who is not (for example "leads who got a mass text that day") | The `skip` list of `rules.yaml` holds only the four reasons fixed in code and cannot be shortened; the two other reasons (source not worked, older than the window) are code in `core/leads.py`. No file setting for an extra skip rule exists, and nothing reads one. The lead window, which is one of them, is on the list |

The Ask call is told both, and answers that they cannot be changed from here.

## What is refused (group C)

Nothing of group C is a key of `SETTINGS`, so no proposal can name it: consent and opt-out checks; the sending hours (`send_hours`), the frequency caps and every other guardrail of `core/guardrails.py`; the fixed skip list; the hand-off rules; the price rule; angry or complaint going to the user and unhappy replies being held (code, and the tag rule `hand_off`); a tag alone never suppressing a lead (the tag rule `confirm_stop`); the tag rule `quote_price`; what goes to the model (`use_message_text`; `shop.yaml` is never written); real sending; MoeGo; the API key.

Three layers hold this:

1. **The Ask call.** For such a request the model answers `kind: locked`; code drops its text and shows the fixed sentence `settings.LOCKED` ("That cannot be changed from here. It is fixed in code: ..."). A setting name that is not on the list fails the check on the answer. A rule proposal whose target or value code refuses is not stored: the panel shows "I can't save that as a change.", code's reason and the list of what can be changed.
2. **`settings.edit`.** It refuses a name that is not on the list, a tag whose rule is or would become `hand_off`, `confirm_stop` or `quote_price`, a first-contact step, a value of the wrong type or outside its limits, and any result in which the file differs anywhere but in that one value (the parsed file with the value taken out must equal the one before). The shop's own loaders (`content.parse`, `slots.booking_rules`, the catalog) must accept the result, so hours wider than the code's limit or a missing fixed skip rule stop every change.
3. **`changes._write`.** It writes one of the four listed files inside the shop's folder and nothing else, and only if the file still reads as it did when the edit was worked out.

`core/guardrails.py` was not changed and reads no proposal.

## How it works

| Step | Where | What happens |
|---|---|---|
| The list for the model | `settings.describe` → the read tool `get_settings` in `core/ask.py` | Every setting with its value now and the form of a new one; what is not a setting yet; what is fixed |
| The proposal | `core/ask.py` | The answer's `proposal` has `kind` (none, rule, memory, locked), `setting`, `target`, `value`, `change`, `reason`. For `rule`, `settings.edit` checks it (one retry with the reason). Stored in `proposals` with `setting`, `target` and the checked value as JSON. `core/ask.py` still writes no file and never imports `core/changes.py` |
| Accept | `changes.accept` | No setting: the status changes, nothing else. Group A: `_apply`. Group B: nothing is written; the answer is `needs_confirm` with `preview` (title, old, new, file, `touches`, `seen`) |
| Confirm | `changes.confirm(id, seen)` | `seen` is a hash of the file name, the old text and the new text. If it no longer matches, nothing is written |
| The write | `changes._apply` → `_write` | The span of the one value is replaced in the file's text, so every other line and comment stays; written to a `.tmp` file and moved into place. Then the proposal becomes `accepted` and a row is added to `rule_changes` |
| The log | `core/ledger.py`: table `rule_changes` (schema version 12) | `proposal_id`, `setting`, `target`, `file`, `old_value`, `new_value` (JSON), `old_text`, `new_text` (the text of the value in the file), `summary`, `actor`, `applied_at`, `undone_at` |
| Undo | `changes.undo` → `settings.restore` | Refused when the setting no longer stands at the value that change gave it ("changed again since": undo the newer change first). Where the file still holds exactly the text the change wrote, the text from before is put back as it was, comments included; otherwise the old value is written in the standard form. The same checks run. The row gets `undone_at`; the proposal stays `accepted` |
| Rebuild | `core/serve.py` `_change` | After an apply or an undo: `planner.run`, then `write_state`, under the server's rebuild lock. The answer carries `in_task` and `waiting_for_approval` |
| The page's data | `core/state.py` | `proposals[]` gained `applies`, `setting`, `target`, `group`, `title`, `new`; new top-level `changes[]` with `can_undo` |

## The second screen's counts (`changes.touches`)

| Setting | Counts |
|---|---|
| `template_text` | Leads whose next message is this step and has no draft yet (they get the new text); drafts of this step already waiting (they keep their wording) |
| `tag_rule` | Leads that carry the tag (real rows); leads in the task whose next step or hold changes now |
| `step_kind` | Leads in the task whose next step or hold changes now |

"Changes now" is the plan evaluated twice in memory, with the content as it stands and with the one value changed, and the leads whose status, step, channel or holds differ counted. Nothing is written for it.

## What a change does not do

- A message already waiting keeps its wording, its channel and its send time. A new wait, channel or text applies to messages queued from then on.
- A step's label is not changed: after "Day 7 text" is moved to 5 days it is still called "Day 7 text". The label is a line of `new-lead.yaml`, changed by hand.
- A step's text and its channel are separate settings: a step moved to email keeps its text. The writer adds the address line and the opt-out line an email or a text needs when the model writes the draft; the placeholder text itself is not adjusted.
- `step_wait` does not check the order of the steps (a day-30 step may be set earlier than a day-7 step).
- An accepted "remember this" note is still a record only; it is not written to the memory file.
- Proposals stored before this have no setting: they stay as records, and accepting one that still waits records the answer.

## Endpoints

| Request | Body | Answers |
|---|---|---|
| `POST /api/proposals/<id>/accept` | `{}` | 200 `{id, status: "accepted", applied: {change_id, summary, file, old, new}, in_task, waiting_for_approval}`; or `{status: "proposed", needs_confirm: true, preview}`; or `{status: "accepted", applied: null, note}`. 404 `not_found`; 409 `not_waiting`, `cannot_apply`, `stale` |
| `POST /api/proposals/<id>/confirm` | `{"seen": ...}` | As accept for group A. 400 `bad_fields`; 409 `stale`, `cannot_apply`, `not_waiting` |
| `POST /api/proposals/<id>/decline` | `{}` | 200 `{id, status: "declined"}` |
| `POST /api/changes/<id>/undo` | `{}` | 200 `{change_id, undone: true, summary, in_task, waiting_for_approval}`; 404 `not_found`; 409 `already_undone`, `changed_since`, `cannot_apply` |

All four keep the host, origin and JSON checks of every write endpoint.

## Files

| File | Change |
|---|---|
| `core/settings.py` (new) | The list, the checks, where each value stands in its file, the words. Reads only |
| `core/changes.py` (new) | Accept, confirm, decline, undo, the counts, the views for `state.json`. The only writer |
| `core/ask.py` | The proposal's new fields, the tool `get_settings`, the fixed sentences, the check with one retry. `decide` was removed |
| `core/ledger.py` | `proposals` gained `setting`, `target`, `value`; table `rule_changes`; `add_change`, `changes`, `change`, `mark_undone`. `reset_simulated` touches neither |
| `core/state.py`, `core/serve.py` | The page's data; the four endpoints and the rebuild |
| `web/index.html` | Search `apply proposals`; details in `web/live-agent-notes.md` |
| `tests/test_apply_proposals.py` (new, 19), `tests/test_ask.py` (30, was 29) | See below |

## Tests

498 tests pass (478 before). New in `tests/test_apply_proposals.py`: every listed setting changes its one value and nothing else; comments stay; nothing of group C is a setting, by 18 names a model might try, the three locked tag rules and the first-contact steps; 36 values of the wrong type or outside their limits; a file the loaders refuse; the list for the model passes the outgoing check; the modules that read do not write and do not import the writer; group A applied, logged and undone byte for byte for each of its 9 cases, with the protected parts of the files compared before and after; group B writes nothing until confirmed, for its 4 cases; the counts on the second screen; a file changed between the screen and the confirmation; an undo refused after a newer change; an undo after a hand edit of the layout; an old free-text proposal and a note recorded only; stored values checked again on accept (a forged row naming `send_hours` or `hand_off` is refused); only the four listed files can be written; the endpoints and their write checks. Every test checks at its end that no real shop file changed. Changed in `tests/test_ask.py`: the proposal's fields, 12 tools, a change that fits no setting is not stored, the fixed sentence for a fixed item, a note stays a record.

A made-up shop in a temporary folder with copies of the real shop's content files (rules, playbook, templates, tag list, catalog); a stub model; no Redshift; `data/` was not copied.

## Checked by hand

On my own server on port 8794 with the tests' made-up shop in a temporary folder and a stub model (stopped and removed afterwards; the user's server on 8775 was not touched): a question that names the lead window, Accept, the note and "Applied changes", the temporary `rules.yaml` at 45 days while the real one stayed at 90, Undo, the temporary file identical to the real one again; a wording change, its confirmation screen with Now, New, File and two counts, "Confirm change", the new text in the temporary templates file; a request to text without consent answered with the fixed sentence; a request with no usable value answered with "I can't save that as a change." No script error.

## Not verified

- **A live model call.** No real question was asked, so whether the model maps the owner's words to the right setting, target and value form is not known. The stub answered. Worth trying first: "change the lead window to 3 months", "send the day 7 text after 5 days", "let 'not booking now' leads still get the day 30 email", "text leads without consent".
- A change applied to the real `shops/liberty-dog-spa/` files, and the plan run on the real ledger after it (on purpose).
- The counts of the second screen on the real data.
- The real ledger's move to schema version 12 (it happens when any command next opens it; it only adds three columns and one table).
- The page in a narrow window; two browser tabs accepting at the same moment (the second gets `not_waiting`).
- `docs/feature-list.md` was not updated (out of this task's reading scope).

## Known limits

- One proposal holds one setting. "Change the window and the wait" gives one proposal; the model is told to say so.
- The Ask request grew by about 3,000 characters (the settings list), in the part that is not cached.
- `tests/test_sim_replies.py` and other tests read the real shop files: after the user changes a real setting from the page, a test that expects the shipped value (for example the lead window of 90 days in `tests/test_follow_up_rules.py`) can fail. That needs the user's decision, not a code fix.
- The files are tracked by git: a change applied from the page shows up as a modified file to commit or discard.
