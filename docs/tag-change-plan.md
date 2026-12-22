# Change plan: lead tags the agent can act on

Read this when you schedule or build the changes that make lead tags usable by the agent (a note on a tag, one status per customer, email cleaning, leads with no messages, the channel table, an action per tag, lead priority), or need the reason behind one of them.

Written 2026-12-22 from the user's review of the tag list. Pieces T1, T2, T3 and T4 are built (2026-12-22): every change of this plan is in the code. Nothing here changes a hard constraint: nobody real is contacted, nothing is written to MoeGo, real and simulated rows never mix, guardrails are code, phones and emails never go to the model. Counts only; all counts are from the local snapshot (581 leads, 346 booked). Chinese twin: `tag-change-plan.zh.md` (for the user only).

## 1. Summary

The user's five points and the two earlier remarks make six changes (the note on a tag and "tags carry the specifics" are one change, A). A seventh, H, was added later the same day: lead priority. It is a new feature that uses the tags, not a change to them.

| # | Change | What the user gets | Size |
|---|---|---|---|
| A | A tag carries its specifics: which days and part of the day, which request, which service | The agent offers Saturday morning times to a "Saturday morning only" customer, instead of only knowing there is a limit | Medium |
| B | One status per customer, apart from tags, updated on each new message. Angry or complaint: straight to the user. Unhappy: no nudge, and every draft waits for the user | The two handling rules hold whatever the model writes | Large |
| C | Clean email text before tagging: no web code, no quoted old email | Tags come from what the customer wrote; long emails are no longer cut in the middle of the web code | Small |
| E | Leads with no usable messages: the first message is built from what the record does hold | An honest first message for the leads that have nothing to tag | Medium |
| F | Channel success table, computed by code | Leads and bookings per source, all leads, no model | Small |
| G | Every tag that can have an action gets one. No tag is dropped or merged for now (the user's decision, 2026-12-22) | Of the 23 entries, the 5 statuses move to B and all 18 tags stay: 15 change what the agent does, 3 stay as a description only, shown and not used | Medium |
| H | Lead priority: three bands (high, medium, low) from fixed rules, one line of reason per lead, checked against history | The user sees whom to follow up first and why, and can change the rules. Angry, complaining and "do not message" leads are handled outside the ranking | Medium, in two parts |

Recommended order, after piece 7b is committed:

| Build piece | Holds | Why together | Model calls changed |
|---|---|---|---|
| T1 (**built** 2026-12-22, see `handover/piece-t1-handover.md`) | C, F and the history table of H | All are code only, small, and touch no rule. C must be in place before the leads are tagged again. The history table is the same kind of work as F: booking rates per group | none (C only changes the text that goes in) |
| T2 (**built** 2026-12-22, see `handover/piece-t2-handover.md`) | A, B (the data half) and the new `tags.yaml` format of G | One change to the tagger's answer, one ledger change, one re-run of `tags --run` | tagger |
| T3 (**built** 2026-12-22, see `handover/piece-t3-handover.md`) | B (the rules half), G (the actions), E | Everything that makes the agent behave differently: guardrails, planner, the writer and the reply call | write a timed message, reply |
| T4 (**built** 2026-12-22, see `handover/piece-t4-handover.md`) | H (the bands, the reason line, the sorted list in the page) | Its own piece. It needs the status and the exclusions of T3 and the tag specifics of T2, and it changes no model call | none |

T1 and T2 should come before piece 8, because the Ask panel reads tags, statuses and the channel table. T3 can come before or after piece 8; the recommendation is before, since it changes the conversations the Ask panel will be asked about. T4 comes after T3 and can wait until after piece 8.

## 2. What the code confirmed or corrected

| The user's finding | Checked against | Result |
|---|---|---|
| Only the tag name and the id of the message behind it are stored | `lead_tags` in `core/ledger.py`; `read_answer` in `core/tags.py` | **True.** A row holds the tag, a confidence, the message id, the origin and a `note`. The `note` is used for two other things only: why a lead has "no signal", and which conversation message is behind a live tag. No specifics are stored |
| No email cleaning before tagging | `thread`, `render`, `scrubber` in `core/tags.py` | **True.** A message is masked (phones, emails, names) and cut to 300 characters. Web code and quoted old emails are not removed |
| How much it matters | counts on the snapshot | Among leads it is small: 3 of the 315 messages lead customers wrote contain web code, 1 has a quoted email, 3 are longer than 300 characters. In the whole shop it is not: of 447 emails customers sent, 165 contain web code and 413 are longer than 300 characters, so the cut usually falls before the customer's own words. The tag list was proposed from threads of all customers, so it was affected more than the lead tags |
| 339 of 581 leads (58%) have no usable messages | `lead_job` in `core/tags.py`; counts | **The number is right, the size of the problem is smaller.** 143 have no message at all, 196 only automatic ones. But 206 of the 339 are already booked. 133 are still open; 114 of those are older than 30 days and are not worked. Today 16 are worked, and only 5 of those 16 have consent for a text. See section E |
| Not in the user's list, found on the way | counts | Of the 242 leads that are tagged by a call, only 149 wrote something themselves. The other 93 hold only a text the staff typed. A status cannot be read from those 93 |
| A complaint goes straight to the user | `customer_says` in `core/conversation.py`; `core/guardrails.py` | **Partly.** A plain request for a person is found by code and handed off at once. A complaint is not: the model decides, with its `hand_off` action. In the piece 7a run both complaining customers were handed off, but nothing in code forces it |
| Tags are only descriptions | `tag_labels` in `core/conversation.py`; `user_text` in `core/writer.py` | **True.** The reply call sees tag labels with confidence and origin, and no instruction. The call that writes a timed message sees no tags at all. No guardrail reads a tag |
| A channel table does not exist | `build` and `_print` in `core/leads.py` | **Partly exists.** `leads --monitor` already prints leads and booked per source. Missing: rates, the finer web source, a place in the page |
| Where the tagging stands | the ledger, counts | The list in `tags.yaml` is approved and has 23 tags, 5 of them statuses the user added. 20 tagger calls have been made; 339 leads carry "no signal". The other 222 calls are still to run, so most of the re-run in section 11 is work not yet paid for |

## 3. Change A: a tag carries its specifics

**Today.** The tagger answers `{tag, confidence, evidence}` per tag (`tag_schema`, `read_answer` in `core/tags.py`). `Ledger.set_tags` stores it. The page shows the tag and, on a click, the message behind it.

**What changes.**

| Part | Change |
|---|---|
| Tag list (`shops/<shop>/tags.yaml`, content) | Each tag gets `needs`: `none`, `times` or `note`. The user sets it; the default is in the table of section G |
| Tagger answer | A tag marked `times` must come with `days` (any of Monday to Sunday) and `part_of_day` (morning, afternoon, evening, any). A tag marked `note` must come with `detail`: one short phrase, at most 80 characters, in the model's own words, for example "no shaving" |
| Checks in code (`read_answer`) | A tag that needs specifics and has none is kept, marked "specifics missing". A `detail` is dropped when it holds a digit run that looks like a phone, an `@`, a name the outgoing check looks for, or a sensitive word (`tags.sensitive`); the tag itself stays |
| Ledger (`lead_tags`) | New columns `days`, `part_of_day`, `detail`. Schema version goes up by one. `note` keeps its present two uses |
| Use (built in T3) | `times`: code puts the open slots that match first and tells the model which ones match. `note`: the phrase is shown to the model beside the tag label |
| Page | The chip reads "Limited times: Sat, morning". A click still opens the message behind it |
| Command | `tags` prints, per tag, how many leads have it with and without specifics. Counts only |

Why days and part of day are fixed fields and not free text: code can then filter slots itself. A free phrase would leave "which times fit" to the model.

**Constraints touched.** Plan 1.9 says the message behind a tag is shown in the page only and is not sent back to the model. That stays. But `detail` is a short paraphrase of a real message, written by the model, and T3 sends it to two calls. That is a change to plan section 2: see section 10.

**How it is checked.** Tests with the stand-in model: a `times` tag without days is marked missing; a `detail` with a phone, an email, a known name or a sensitive word is dropped; simulated rows never replace real rows. For the user: `tags --run --dry-run` (builds the requests, calls nothing), then after the run `tags` for the counts and `tags --review` for 30 leads with their specifics.

**Open questions.**

| Question | Recommended default |
|---|---|
| A groomer's name is masked as `[staff]` before tagging, so "asks for one groomer" cannot say which one. Should the tagger see `{groomer_1}`, `{groomer_2}` instead, as the reply call does? | Yes, but after piece 8. Until then the tag says "asks for one groomer" and the agent asks which |
| A customer says "Saturdays, but not this week". Keep only the standing preference? | Yes. Standing preference only; one-off dates stay in the conversation |

## 4. Change B: one status per customer

**Today.** The user added five status tags to `tags.yaml` (satisfied, neutral, confused, unhappy, angry), each described "pick one only". Code does not know they are special: the tagger could return two, or none, and nothing acts on them. "Complained before" is an ordinary tag.

**Proposed statuses.**

| Status | Meaning | Comes from |
|---|---|---|
| unknown | The customer has written nothing | code (no call) |
| satisfied, neutral, confused, unhappy, angry | As the user described them in `tags.yaml` | model: one required field of the tagger's answer, so exactly one value can come back |

Beside the status, one yes or no: **open complaint** (the customer raised a problem and asked the shop to deal with it: a refund, a redo, an explanation). It is kept apart from the mood because a complaint can be calm. Source: the model, in the same answer, plus a short word scan in code as a second net (refund, complaint, bad review and similar), the way STOP words are scanned today. The scan can only add a complaint, never remove one.

**Where it lives.** A new ledger table `lead_status`: customer, origin, status, open complaint, the id of the message behind it, when it was set. One row per customer and origin, replaced on each new message; the row it replaces goes to a small history table so the page can show "unhappy since ...". Because real and simulated never mix, a customer has at most one real row (from real messages) and one conversation row (simulated or typed). The status in force is the conversation row when there is one, else the real row. `simulate --reset` removes the conversation row only. The five `status_*` entries leave the tag section of `tags.yaml`; their descriptions move to a `statuses:` section of the same file, which the user still edits. A status no longer counts toward the five tags per lead.

**When it is updated.** `tags --run` sets the real status for the 149 leads whose customer wrote. In a conversation, `live_tags` already calls the tagger after every customer message; the same call now returns the status. No extra call. If that call fails, the last status stays.

**How each rule is enforced in code.**

| Rule | Where in code | What happens |
|---|---|---|
| Angry or open complaint: the agent does not reply | `conversation.customer_says`, right after the live tagger and before the reply call | Code calls `hand_off` with the reason "status angry" or "open complaint". The reply call is not made. The customer gets the shop's fixed hand-off line from `rules.yaml`, not a line the model wrote. The lead goes to the hand-off list |
| Angry or open complaint: no timed message | new `guardrails.status_blocks`, called from `check_message` (when a draft is queued and again when it is approved) and from `planner.evaluate` | No draft is queued. A draft that already waits is withdrawn with the reason shown. The lead is listed for the user as "needs you", with the status and the message behind it |
| Unhappy: no nudge, no promotion | the same guardrail, with a new field `kind` on each playbook step (`first_contact` or `nudge`) in `playbooks/new-lead.yaml` | Steps of kind `nudge` are blocked: the day 7 text, the day 30 email, the nudge after two quiet days. Promotions are already impossible: `check_quote` blocks any discount or "free" in every text |
| Unhappy: the user sees the draft first | `conversation.agent_turn` | The reply is stored as "held", not delivered. The page shows it with approve, edit and reject, like a timed message. The simulator waits for that lead until the user acts. `simulate --auto-approve` approves held replies as the actor `simulate`, never as the user |
| Any status | `guardrails.check_reply` | The status is passed in, so the rule is checked a second time just before a reply is stored |

The model is still told the status, so its wording fits. But none of the four rules depends on the model following an instruction.

**Constraints touched.** Plan 1.7 "Conversation" says a complaint hands off at once; this change makes that true in code. Plan 1.3 says replies go out without approval: a held reply for an unhappy customer is a new exception and must be written into 1.3. A real status that stops a draft does not write a real `hand_off` event: the lead's real state stays what the snapshot says, and the block is a guardrail hit, so the funnel is not changed by a model's judgment.

**How it is checked.** Tests: the answer schema allows one status only; a customer message that makes the stand-in tagger answer "angry" ends in a hand-off with zero reply calls; an unhappy lead gets no `nudge` step and its reply is held; a failed tagger call keeps the last status; reset removes conversation statuses and keeps real ones. For the user: `simulate --attitude complains --auto-approve` on a copy, then the counts line "handed off by status: N, reply calls for those: 0"; `plan --dry-run` prints "held for you by status: N".

**Open questions.**

| Question | Recommended default |
|---|---|
| Is "complaint" a sixth status, or a flag beside the status? | **Answered 2026-12-22: as recommended.** A flag, as above. The user's rule then reads: angry, or any open complaint, goes to you |
| "Confused": any rule? | No code rule. The model is told to explain plainly; if it cannot answer, the existing hand-off topics apply |
| Does an old status wear off? A customer was unhappy four months ago and wrote nothing since | **Answered 2026-12-22: as recommended.** No. It stays until a new message changes it, and the page shows its date. The user can clear it by hand in the page |
| May the user set or correct a status by hand? | Yes, in the lead drawer. It is stored with origin `typed` and wins until the next customer message |
| For an unhappy customer, do replies inside a conversation wait for approval too? | **Answered 2026-12-22: yes** ("要"). Timed messages and replies both wait for the user, as the rule table above describes |
| For an unhappy lead, is the first contact also held? | Not needed: an unhappy customer has already written, so only nudge steps can be due |
| What does a customer hear when handed off for anger? | The shop's hand-off line, unchanged. Wording is the user's, in `rules.yaml` |

## 5. Change C: clean the text before tagging

**Today.** `tags.thread` reads the message text as stored; `render` masks it and cuts it to 300 characters. Every message type goes through the same path, emails included. The same path feeds the tag list call, the tagger, and the real past messages shown to the reply call (`conversation.real_history`).

**What changes.** A new function `clean_message` in a small module (`core/textclean.py`), called in `tags.thread`, so all three users get it:

| Step | Rule |
|---|---|
| Web code | Tags removed, entities such as `&nbsp;` turned into characters, style and script blocks dropped whole |
| Quoted old email | Everything from the first quote marker on is dropped: a line "On ... wrote:", "Original Message", a block of From / Sent / To / Subject lines, lines that start with `>` |
| Signature lines | "Sent from my iPhone" and similar are dropped |
| Space | Runs of blank lines and spaces become one |
| Empty result | The message counts as not written. A lead whose only messages become empty gets "no signal" |

Cleaning comes before the mask and before the 300-character cut. The snapshot is not changed; cleaning happens when the text is read. The page shows the cleaned text as the message behind a tag.

**Constraints touched.** None. Less text goes to the model, not more. The outgoing check is unchanged.

**How it is checked.** Tests on made-up emails (web code, a quoted reply, a signature, an email that is only a quote). For the user: `tags --run --dry-run` and `tags --propose --dry-run` print two new counts, "messages cleaned" and "messages empty after cleaning".

**Open questions.**

| Question | Recommended default |
|---|---|
| Propose the tag list again after cleaning? The present list came from uncleaned threads | No. The user has already edited and approved it, and section G reshapes it by hand. Run `tags --propose --again` only if the user wants a fresh list (5 calls, about $0.50) |
| Raise the 300-character cut? | To 500, for messages customers wrote. After cleaning, few are longer |

## 6. Change E: leads with no usable messages

**What these leads really hold.** 339 leads have no message a person wrote. The first message matters only for the open ones:

| Group | Leads |
|---|---|
| No usable message | 339 (143 none at all, 196 automatic only) |
| of those, already booked | 206 |
| of those, open | 133, every one "not contacted" |
| of the open: older than 30 days (counted, not worked) | 114 |
| of the open: same phone as a client, or came by call | 10 |
| of the open: worked today | 16 |
| of the worked: consent for a text | 5 |

What the record holds, for the 133 open and the 16 worked:

| Fact | Open (133) | Worked (16) | In the lead card today |
|---|---|---|---|
| Source: online booking / intake form / call | 126 / 5 / 2 | 15 / 1 / 0 | yes |
| Step where they left the online booking | 57 | 8 | yes |
| A pet with a breed | 50 | 7 | yes |
| A weight | 45 | 6 | yes |
| MoeGo already sent its automatic "finish your booking" text | 50 | 4 | **no** |
| Where they came from on the web (search, the shop's site, an ad) | 26 | 0 | no |
| The time or groomer they had picked before leaving | 0 | 0 | no: the columns are empty for these leads |
| Intake form answers | 5 | 1 | names and breed only |

Intake forms, checked on all 106: the only fields ever filled are first name, last name, email, phone, pet name, breed and pet type. No service, no weight, no preferred time, no free text. The other session's finding holds.

So an honest first message can use: the pet's name and breed when on file; how far they got ("you started booking online"); whether a text already went out; and open times. It cannot name a service, a price for their dog, or a time they wanted. For 9 of the 16 worked leads there is no pet on file, and the only honest opening is "you started a booking with us".

**Today.** The writer already gets source, booking step, pet, breed and weight through `tools.get_lead_card`, and `knowledge/new-lead-follow-up.md` covers the first contact in general. There is no guidance per case, the card does not say an automatic text already went out, and the page labels these leads "No signal" as if nothing were known.

**What changes.**

| Part | Change |
|---|---|
| Lead card (`core/tools.py`) | One new line: "automatic booking-recovery text already sent: yes, N days ago" (from `got_recovery_text`, which `core/leads.py` already computes). So the agent does not repeat the same push |
| Shop playbook (`playbooks/new-lead.md`, content) | A short table "what the first message opens with", one row per case: left at choosing a time; left earlier in the booking; intake form with a pet; nothing but the source. The user edits it |
| Knowledge (`knowledge/new-lead-follow-up.md`) | One rule: say only what the record shows; with no pet on file do not guess one; never imply the customer wrote to the shop |
| Page | "No signal" becomes "No messages yet", followed by what is known: source, booking step, pet |
| Not added | The web source: it is known for none of the worked leads, and "you found us on a search engine" is not something a shop says |

**Constraints touched.** The new card line is a lead fact, a kind plan section 2 already allows for the writer. Consent is unchanged, and it is the real limit: 11 of the 16 worked leads cannot be texted, so no draft is written for them.

**How it is checked.** Tests: the card line appears only when the automatic text was sent. For the user: `plan --dry-run` prints the worked leads with no messages by case; then `write --dry-run` and reading the drafts of those leads in the page.

**Open questions.**

| Question | Recommended default |
|---|---|
| Work open leads older than 30 days? 114 of the 133 are outside the window | No change now. It is a playbook decision, not a tag change; raise it with the shop |
| If MoeGo's automatic text already went out, does the agent's first step still run? | Yes, but as a different message: a person-like follow-up that does not repeat the link-only push. Today only a text the staff typed counts as "first contact done" |

## 7. Change F: channel success table

**Today.** `leads --monitor` prints one line: leads and booked per source. `leads.json` holds it as `funnel.by_source`. No rate, no finer split, not in the page.

**Definitions.** All from the top of `core/leads.py`, with no new definition:

| Column | Exact meaning |
|---|---|
| Source | How the record was created: online booking, intake form, call, text |
| Leads | Non-deleted records created from that source on or after 2026-07-17, whatever their type now |
| Booked | Of those, records with at least one real appointment of any status, cancelled included; a merged record is followed |
| Booked rate | Booked / Leads. Shown as a number only when Leads is 20 or more; below that, the counts alone |
| Not booked | Leads minus Booked |
| Booked after the first hour | Of the leads with no appointment one hour after the record was created, those who booked later. This is the rate a follow-up can move; today 66 of 301, 22% (section 9.1) |
| Leads older than 30 days, and their booked rate | The same two numbers for leads created more than 30 days before the snapshot. Recent leads have had less time to book, so this is the fairer rate |
| Shop texted | Of the leads, those with at least one text the staff typed |
| Customer wrote | Of the leads, those with at least one message from the customer |

Today's values, to check the build against:

| Source | Leads | Booked | Booked rate |
|---|---|---|---|
| Online booking | 484 | 300 | 62% |
| Intake form | 94 | 46 | 49% |
| Call | 2 | 0 | not shown (under 20) |
| Text | 1 | 0 | not shown (under 20) |
| All | 581 | 346 | 60% |

A second, smaller table splits by web source (the shop's own site, search, direct, paid ad). It must carry its limit in the heading: the web source is known for 90 of the 581 leads only; the other 491 are one row, "unknown".

**Where it shows.** `leads --monitor --by-source` prints both tables. The page shows the first one on the task's overview. In piece 8 the Ask panel reads the same numbers through `get_lead_funnel`. Real rows only, as for the funnel. No model call.

**Constraints touched.** None. It reads the snapshot only.

**How it is checked.** A test on a made-up snapshot with a merged record and a cancelled appointment. For the user: `leads --monitor --by-source`; the totals must equal the funnel's 581 / 346 / 235.

**Open question.**

| Question | Recommended default |
|---|---|
| Is "booked" the right success, or "first appointment was kept"? | Keep "booked" as defined, so the table agrees with the funnel and the demo. A "kept" column can be added later |

## 8. Change G: an action for every tag

**Today.** A tag has a key, a label and a description. The reply call sees labels; the writer sees nothing.

**What changes.** Each tag in `tags.yaml` gets two more fields. `action` is one sentence for the model: what to do when a lead has this tag. It is content, the user's to edit. `rule` is optional and is one of a few fixed names that code enforces; the user picks from the list and cannot invent one. A tag may have no `action`: it is then a description only, shown in the page and given to no model call as an instruction. `tags` prints how many tags have no action, so the user can see them; `tags --approve` does not refuse them.

**Decided by the user, 2026-12-22: "这些标签都先留着" (keep all these tags for now).** The user was shown the 23 entries of `tags.yaml`. So no tag is dropped or merged in this change. All 18 tags that are not statuses stay as they are, each under its own key. Dropping or merging a tag remains something the user can do later by editing `tags.yaml`.

| `rule` | What code does |
|---|---|
| `hand_off` | The lead goes to the user; no reply and no timed message (the same path as an open complaint in B) |
| `confirm_stop` | The tag alone never puts a lead on the suppression list, whatever its confidence (the user's decision, 2026-12-22). The lead becomes an item in the page's "Needs you" area, with the tag and the message behind it, and the user confirms by hand. Confirmed: the lead joins the local suppression list as the user's action. Not a stop request: the tag is removed from that lead and the hold ends. Until the user answers, the lead's timed messages are held: no new draft is queued and a draft that already waits is withdrawn from the approval queue with the reason shown. That hold is the main session's reading, chosen as the safe default; the user did not state it |
| `no_nudge` | Playbook steps of kind `nudge` are blocked |
| `prefer_slots` | Open slots that match the tag's days and part of day are listed first and marked |

Proposal for the 23 tags now in `tags.yaml`, for the user to edit:

| Tag | Needs | Proposed action | Rule |
|---|---|---|---|
| Status: satisfied, neutral, confused, unhappy, angry (5) | | Kept, and moved from the tag section to the statuses of change B (section 4). This is the main session's reading of the user's earlier words "状态要单独处理" (handle the status separately), not something the user said about these five entries; the user can overrule it | see B |
| Complained before | | Stays a tag. A lead that has it is treated as having an open complaint (change B): straight to the user | `hand_off` |
| Asked not to contact | | Send nothing until the user has confirmed; then the lead is suppressed or released | `confirm_stop` |
| Not booking now | | No nudges. One check-in at the last step only | `no_nudge` |
| Limited times | times | Offer only times that fit; if none in 14 days, say so and offer the nearest | `prefer_slots` |
| Open to short notice | | Offer the earliest open times first, today and tomorrow included | |
| Asks about price | | Say the price in the follow-up: "from $X" when weight and service are known, else ask the weight in the same message | |
| States services wanted | note | Do not ask again which service; confirm it and go to weight or times | |
| Special requests | note | Acknowledge the request, put it in the booking note; if the catalog cannot answer it, hand off (the existing rule) | |
| Asks for one groomer | | Offer that groomer's open times first; if there are none, say so and offer the next (the existing `rules.yaml` default) | |
| Books multiple dogs | | Ask about each dog. Say early that a person at the shop confirms multi-dog visits and prices, then hand off | |
| Books by text | | Keep the conversation in text; propose times in the message | |
| Books by phone | | The hand-off brief asks the shop to call. No call is drafted without consent | |
| Prefers booking online | | Send the booking link instead of proposing times | |
| Open to phone calls | | When a question cannot be settled in text, offer a call from the shop and hand off | |
| Praises a groomer | | Offer that groomer's open times first, as for "Asks for one groomer" | |
| Replies fast | | No action. Description only: shown, not used | |
| Praises the service | | No action for a new lead. Description only: shown, not used | |
| Cancels or reschedules | | No action for a lead who has not booked yet. Description only: shown, not used | |

Result: 5 statuses and all 18 tags kept. 15 tags have an action, 4 of those with a code rule ("Complained before", "Asked not to contact", "Not booking now", "Limited times"); 3 tags are a description only.

**As built in T3 (2026-12-22), where it differs from the table above.** A fifth rule name, `quote_price`, was added and set on "Asks about price": code needs to know which tag lets a timed message state a price, and no tag key of one shop is written into code. The service is known only once a conversation has settled it (no lead record holds one), so on today's real leads no timed message states a price yet. Each playbook step has a `kind`; all three later steps are `nudge`, as section 4 says, so the `no_nudge` rule blocks the day 30 email too, although the proposed action sentence for "Not booking now" promises one check-in at the last step. A third kind, `check_in`, exists for that: set it on `day_30_email` in `playbooks/new-lead.yaml` and a `no_nudge` lead still gets that message (an unhappy customer does not). For an unhappy customer the agent's reply is held together with what it wanted to do: a booking is made only when the user approves the confirmation. Details: `handover/piece-t3-handover.md`.

**Where the actions go.** The reply call gets, per tag the lead has: label, specifics, action. The writer gets the same, which is new (section 10). Tags and actions never override a guardrail: a "prefers phone" tag does not allow a call without consent, and a price in a timed message must pass the same price check as a reply (`check_quote`, to be run on timed messages too; today it runs on replies only).

**Constraints touched.** No new way onto the suppression list is decided by a model: `confirm_stop` only holds the lead and asks the user, and the user's confirmation is what suppresses. The existing guardrail is unchanged: a real STOP word found by code (`guardrails.is_stop_message`) and the blocked flag still suppress at once, with no confirmation, and in a simulated or typed conversation the reply call's `record_opt_out` action works as today. Plan 1.3 says a timed message does not name a service; "asks about price" changes that for leads where the service is known, and 1.3 must say so.

**How it is checked.** Tests: one per rule; a lead with the "asked not to contact" tag at any confidence is not on the suppression list until the user confirms, and gets no draft meanwhile; a STOP word still suppresses at once; a tag with no action is shown and reaches no model call as an instruction; a timed message with an amount that is not a catalog price is blocked. For the user: `tags` prints leads per tag and per rule; `plan --dry-run` prints how many leads each rule held or suppressed.

**Open questions.**

| Question | Recommended default |
|---|---|
| Which tags stay | **Answered 2026-12-22: all stay** ("这些标签都先留着"). The user may still drop or merge one later in `tags.yaml` |
| The actions proposed in the table, and the three tags left with none | As in the table. The user edits the `action` lines in `tags.yaml` |
| May a tag alone suppress a lead? | **Answered 2026-12-22, differently from the recommendation: no.** It becomes a "Needs you" item and the user confirms by hand ("变成needs you手动确认"). See the `confirm_stop` rule above |
| May a timed message state a price for a lead who asked about price? | **Answered 2026-12-22: as recommended.** A catalog price only, when weight and service are known |
| "Asks about price" when weight or service is unknown | Ask the weight in the follow-up; give no number. A range across all services would read as a quote |

## 9. Change H: lead priority

The user's proposal: rank leads, but not by mood alone. Chance of booking matters most (replied recently, asked about price or a time, a new lead); value second (several dogs, more services); attitude adds a little. Two cases stay out of the ranking: angry or complaining leads go to the user first and get no nudge; leads who asked not to be messaged are left out. Fixed rules, not a score from the model; three bands; one line of reason per lead; weights set after a check against history.

**Today.** Nothing ranks leads. The page lists the worked leads by state. On this snapshot 235 leads are open, 43 are worked, and 5 of the 43 have written.

### 9.1 What history shows (code only, no model)

Method. "Booked" is the definition at the top of `core/leads.py`. The time of booking is when the lead's first appointment record was created. A signal counts only if it happened before that time, so a message sent after booking is not credited with it.

The first finding changes how every rate must be read:

| Time from lead record to first appointment | Leads |
|---|---|
| Within 10 minutes | 258 |
| 10 minutes to 1 hour | 22 |
| 1 hour to 1 day | 30 |
| 1 to 7 days | 19 |
| 7 to 30 days | 9 |
| After 30 days | 8 |
| Never | 235 |

280 of the 346 booked leads (81%) booked within the hour, most in the same visit that created the record. Follow-up had no part in those. The leads a follow-up can change are the other **301** (not booked after one hour); **66 of them booked later, 22%**. The 60% of the funnel is the wrong base for priority; 22% is the right one. All rates below are over these 301.

Two groups inside the 301 look like signals and are not:

| Group | Leads | Booked later | Why it is not a signal |
|---|---|---|---|
| Has a booking request on file | 35 | 35 (100%) | The request is the booking, waiting for the shop to accept. Not a lead to chase |
| Has an abandoned-booking step on file | 116 | 0 (0%) | Too clean to be behaviour. Most likely the abandoned-booking record is removed or re-linked once the customer books, so only the ones who never booked keep it. **To confirm with engineering before it is used either way** |
| Neither | 150 | 31 (21%) | The leads whose outcome was really open |

Signals that need no model:

| Signal | Group | Leads | Booked later | Rate | Can it be trusted |
|---|---|---|---|---|---|
| **Age of the lead**: still not booked at... (share that book in the next 30 days) | 1 hour | 240 | 47 | 20% | Yes. The strongest and cleanest signal |
| | 1 day | 215 | 24 | 11% | Yes |
| | 3 days | 200 | 17 | 8% | Yes |
| | 7 days | 184 | 9 | 5% | Yes |
| | 14 days | 164 | 6 | 4% | Yes |
| | 30 days | 132 | 3 | 2% | Yes |
| **A pet on file** when the record was created | none | 104 | 10 | 10% | Yes |
| | one | 180 | 50 | 28% | Yes |
| | two or more | 17 | 6 | 35% | No: 17 leads |
| **A weight on file** when the record was created | no | 168 | 27 | 16% | Yes |
| | yes | 133 | 39 | 29% | Yes |
| **Source** | online booking | 231 | 47 | 20% | Yes, but the gap is small |
| | intake form | 67 | 19 | 28% | Yes, but the gap is small |
| | call, text | 3 | 0 | | No: 3 leads |
| **The customer wrote** before booking | no | 264 | 59 | 22% | Yes |
| | yes | 37 | 7 | 19% | Weak: 37 leads. No lift shows |
| How many messages the customer wrote | one | 29 | 4 | 14% | No: under 30 |
| | two or more | 8 | 3 | | No: 8 leads |
| How soon after a customer message the booking came | within 3 days | 5 of the 7 | | | No: 7 bookings |
| **The staff texted** before booking | no | 194 | 50 | 26% | The numbers are sound; the reading is not, see below |
| | yes | 107 | 16 | 15% | |
| Time to the first staff text | within a day | 50 | 6 | 12% | The same caveat. Only 1 lead was texted within an hour, so "within 5 minutes" cannot be tested at all |
| | 1 to 3 days | 30 | 6 | 20% | |
| | later | 27 | 4 | 15% | No: under 30 |
| MoeGo's automatic recovery text went out | no / yes | 160 / 141 | 34 / 32 | 21% / 23% | Yes. No difference |
| Consent for texts (as recorded now) | none / explicit | 210 / 91 | 36 / 30 | 17% / 33% | Not usable: consent is often recorded at booking, so it follows the booking instead of predicting it |
| Created on a weekday or a weekend | | 205 / 96 | 46 / 20 | 22% / 21% | Yes. No difference |
| A call before booking | | 4 | 2 | | No: 4 leads |

What this says about the user's three factors:

- **"New leads first" is confirmed, and it is the main rule.** The chance drops by half after the first day and to a quarter after a week.
- **A pet and a weight on file double the rate.** This was not in the proposal. It is a sign the customer got far into the booking.
- **"Replied recently" is not confirmed and not refuted.** Only 37 followable leads wrote before booking, and they booked no more often than the silent ones. It stays in the rules as the user's judgment, marked as such.
- **Value (several dogs) cannot be checked**: 17 leads.
- **A staff text goes with a lower rate.** That does not mean texting hurts: the staff text the leads who had not booked, and the ones who book on their own never get a text. It only means this history cannot show what follow-up achieves, which is the plan's standing rule: no uplift number.

Not measurable from the snapshot at all: speed of the first contact (the shop almost never texted within an hour), and anything about a lead's messages that needs reading them.

### 9.2 Signals that need tags first

| Signal | From | How its rate would be measured |
|---|---|---|
| Asked about price | the tag, change G | Among the 301: leads with the tag whose evidence message is dated before the booking, against those without |
| Asked about a time, or limited times | the tag with its days, change A | The same |
| Said which service | the tag with its note | The same |
| Attitude | the status, change B | The same, per status, using the status as it stood before the booking |
| Several dogs wanting service | the tag | The same |

Two conditions. The tagger today reads every message since the lead was created, messages after the booking included; for this table a tag counts only when the message behind it is older than the booking, which code can check from the evidence id. And the ceiling is low: only 37 followable leads wrote anything before booking, so on this shop no tag will reach 30 leads. The table will be printed with its counts and its "too small" marks; it should not be expected to settle the weights. More data means more shops or more months, both outside this project's scope.

### 9.3 Proposed rules

Out of the ranking, decided before any band:

| Case | Where the lead goes | Enforced by |
|---|---|---|
| Opted out: a STOP word, the blocked flag, or a stop request the user confirmed | Not listed for follow-up at all | The suppression list and `guardrails.check_lead`, as today |
| The tag "asked not to contact", not yet confirmed by the user | "Needs you", with the angry and complaining leads. No draft while it waits. Confirmed: out. Released: ranked like any other lead | The `confirm_stop` rule of change G, checked before ranking |
| Status angry, or an open complaint | The top of the page, in its own list "Needs you", above every band. No nudge is drafted | `guardrails.status_blocks` of change B. The priority code never sees these leads: it is called only for leads the guardrails let through, so no rule in a file can rank them back in |
| Booked, declined, handed off, older than the work window | As today | `core/leads.py`, unchanged |

The bands. The first row that fits decides.

| Band | Rule | Backed by |
|---|---|---|
| High | The lead is at most 1 day old | History: 20% |
| High | The customer wrote in the last 3 days | The user's judgment; history too thin |
| High | A tag "asked about price", "limited times" or "said which service" whose message is at most 7 days old | The user's judgment; to be measured, 9.2 |
| Medium | The lead is at most 7 days old | History: 5% to 11% |
| Medium | A pet with a weight is on file and the lead is at most 30 days old | History: 29% against 16% |
| Medium | The customer wrote in the last 30 days | The user's judgment |
| Low | Everything else that is still worked | History: 4% and under |

Inside a band, in this order: status satisfied first, status unhappy last; then leads with several dogs or a named service; then the newest signal first. So attitude and value move a lead within its band and never across bands, which is what "adds a little" and "second" ask for and all that 17 leads can justify.

A lead who has not written, which is most new leads, is ranked by the rows that need no message: age, and pet and weight on file. Source is left out of the rules: 28% against 20% is too small a gap to act on.

**Where the rules live.** The numbers (1 day, 3 days, 7 days, 30 days) and which tags count are a `priority:` section in `shops/<shop>/rules.yaml`, content the user edits. The logic is a new module `core/priority.py`. No model call: plan section 2 does not change.

**The reason line.** Code writes it from the rule that put the lead in its band, filled with the lead's own facts: "New: came in 5 hours ago"; "Wrote yesterday"; "Asked about times: Sat, morning (2 days ago)"; "Pet and weight on file, 12 days old"; "No reply for 40 days". The specifics come from the tag's fixed fields and note (change A). No model writes it, and it never quotes a message.

**What the band changes.** The order of the list in the page and of the drafts waiting for approval, and the order in which `plan` and `write` work through leads. It does not change which steps a lead gets, their timing, or any guardrail: a High lead without consent still gets no draft.

**Real and simulated.** The band is computed from real rows. During a simulated or typed conversation a second band is computed with the conversation's rows and shown beside it, marked with its origin, as states are today.

**What shows.** `leads --signals` prints the tables of 9.1 and, once tags exist, of 9.2 (part of T1). `leads --monitor` prints leads per band. In the page: a band chip and the reason on each lead, the list sorted by band, "Needs you" on top. In piece 8 the Ask panel can answer "who should I follow up first".

**As built (T4, 2026-12-22).** The rules are in `rules.yaml` as a list of rules per band, each with an id and `backed_by`, not only as four numbers. "At most 1 day old" is counted in hours. The reason line uses a tag's fixed fields and leaves its free note out. A Low lead reads "Came in N days ago, has not written". The command is `leads --priority`; `leads --monitor` prints the same block. The Ask panel's `list_open_leads` returns the band and the reason. All of it, with the other defaults taken: `handover/piece-t4-handover.md`.

**Constraints touched.** None is loosened. The two exclusions are guardrails, checked before ranking. Nothing is sent to a model.

**How it is checked.** Tests: one per rule row; an angry lead, a suppressed lead and a lead waiting for a stop confirmation never get a band whatever `rules.yaml` says; a lead with no message gets a band from age alone; the reason line holds no message text. For the user: `leads --signals` must print 301 followable leads and 66 booked later; `leads --monitor` prints the bands; then reading the top ten in the page.

**Open questions.**

| Question | Recommended default |
|---|---|
| The thresholds and the tags that count for High | **Answered 2026-12-22: as recommended.** As in the table; the user edits `rules.yaml` |
| Should a High lead also get faster playbook steps? | **Answered 2026-12-22: as recommended.** No. The band only orders the work. Timing stays the playbook's |
| "Value": several dogs, more services. Rank across bands? | No, inside the band only, until there is data |
| Leads older than 30 days are not worked today. Rank them as Low and show them? | No change: they stay counted only. History gives them 2% |
| What is the abandoned-booking record's life: is it removed when the customer books? | Ask engineering. Until answered, "left the booking at step X" is used for wording (change E) and not for ranking |

## 10. Changes to plan section 2 (approved by the user, 2026-12-22)

**Approved.** The user answered the question "写定时消息时,可以把标签的具体内容发给模型吗?" with "可以" on 2026-12-22, as passed on by the main session. That is the approval of the third row below in the form of option 1: the writer of timed messages receives tag labels, the fixed fields and the short `detail`, with the checks of section 3 on every `detail` and with `use_message_text` as the switch. The first two rows add no new kind of data. `docs/plan.md` section 2 itself is not edited by this plan: the build session of T3 edits it and quotes this approval.

Section 2 fixes what each model call receives. Three rows change. Nothing adds phones, emails or names; every new text passes the scrub and the outgoing check.

| Call | Today | Proposed | New kind of data? |
|---|---|---|---|
| Tagger | Lead facts, messages, the tag list | The same input, cleaned first. The answer gains: specifics per tag, one status, the complaint flag | No. Less text in; more structure out |
| Reply in a conversation | "tags" = labels | Labels, plus specifics, plus each tag's action, plus the status | No. This call already receives the real past messages the specifics come from |
| **Write a timed message** | No tags; "real past messages, scrubbed: no" | Tag labels, specifics, actions, the status; the price lookup when "asks about price" applies; one new card line (automatic text already sent) | **Yes.** A tag's `detail` is a short paraphrase of a real message. Today this call receives nothing derived from real messages |

The third row was the one to decide, and the user chose option 1. The options as they were put: (1) approve it: the writer receives labels, the fixed fields (days, part of day) and the short `detail`; (2) approve labels and fixed fields only, no free `detail`: "special requests" would then tell the writer a request exists, not what it is. Recommended: option 1, with the checks of section 3 on every `detail` and with `use_message_text` in `shop.yaml` as the switch: when it is off, no `detail` is sent to any call.

Plan 1.9 also needs one sentence: "the message behind a tag is not sent back to the model" stays, and "a tag's specifics may be" is added.

## 11. Timing, re-runs and documents

All of it starts after piece 7b is committed: 7b is changing `core/ledger.py`, `core/state.py`, `core/simulator.py` and `web/index.html`, which T2 and T3 also touch. One piece at a time, each committed by the main session.

| Piece | Depends on | Touches |
|---|---|---|
| T1 (C, F, the history table of H) | 7b committed | new `core/textclean.py`; `core/tags.py` (`thread`); `core/leads.py` (`--by-source`, `--signals`); `runtime/cli.py`; `core/state.py` and the page for the channel table |
| T2 (A, B data, G format) | T1. The user's answers are in (section 12). `tags.yaml` gets its new fields in this piece | `core/tags.py`, `core/ledger.py`, `core/state.py`, the drawer in `web/index.html`, `tags.yaml` |
| T3 (B rules, G actions, E) | T2. The user approved section 10 on 2026-12-22 | `core/guardrails.py`, `core/planner.py`, `core/conversation.py`, `core/writer.py`, `core/tools.py`, `core/simulator.py`, `playbooks/new-lead.yaml` and `.md`, `knowledge/new-lead-follow-up.md`, the held reply in the page |
| T4 (H: bands, reason line, sorted list) | T3. The user took the rules of section 9.3 as proposed on 2026-12-22 | new `core/priority.py`; `rules.yaml` (a `priority:` section); `core/state.py`; `core/planner.py` and `core/writer.py` (order only); the list in `web/index.html` |
| Can wait until after piece 8 | | T4 as a whole; Groomer identity in a tag; the web-source table in the page; setting a status by hand in the page |

Re-runs after the build, with rough call counts:

| When | Command | Calls |
|---|---|---|
| After T1, only if the user wants a fresh list | `tags --propose --again` | 5, about $0.50. Not recommended |
| After T2 | `tags --run --again` | 242 on the small model (20 of them repeat calls already made). **Done 2026-12-22**: 245 calls with a first trial of 3, 0 failed, 0 refused; 65,580 input, 42,071 output, 737,856 cache-read and 3,024 cache-write tokens, about $0.04 at the list prices of `claude-haiku-5-5` |
| After T2 | `tags --review` | 0. The user reviews 30 again, now with specifics and status |
| After T3 | `plan`, then `write` | 0 for `plan`; one call per waiting draft that changes, at most 16. **Not run on the real ledger** (it holds drafts waiting for the user); `plan --dry-run` there on 2026-12-22: the rules withdraw 0 waiting drafts |
| After T2 | `leads --signals` | 0. Prints the tag rows of section 9.2 beside the code-only ones |
| After T4 | `leads --monitor` | 0. Leads per band. **Done 2026-12-22** with `leads --priority` (the same block, nothing written): 41 ranked, High 2, Medium 25, Low 14; 2 outside the ranking |
| After T3 | `simulate --reset`, then `simulate --auto-approve`, on a copy of the ledger as in piece 7a | about 110 (piece 7a's run: 111 calls, about $0.65) |

Documents the build sessions must update, each with its Chinese twin:

| Document | What |
|---|---|
| `docs/plan.md` 1.3 | Held replies for an unhappy customer; a timed message may state a price when "asks about price" applies |
| `docs/plan.md` 1.5 | `get_lead_card` returns tags with specifics and the status; `get_lead_funnel` returns the channel table; `list_open_leads` returns the band and the reason |
| `docs/plan.md` 1.7 | New guardrail "Status"; the complaint hand-off as code; the price check on timed messages; the `confirm_stop` rule (a tag never suppresses on its own; the user confirms in "Needs you") |
| `docs/plan.md` 1.9 | Specifics, statuses, actions, cleaning; what is and is not sent back to the model |
| `docs/plan.md` 2 | The three rows of section 10. The user approved them on 2026-12-22; the T3 session makes the edit and quotes the approval |
| `docs/plan.md` 1.3 and 1.10 | Step 1 (Monitor) sets a band and a reason per lead; the page sorts by band with "Needs you" on top |
| `docs/plan.md` 3 | The data note that 81% of booked leads book within the hour, and that the abandoned-booking record is unconfirmed |
| `docs/plan.md` 4 | Rows for T1, T2, T3, T4 |
| `docs/handover/` | One new note per piece |
| `README.md`, `INDEX.md`, `web/live-agent-notes.md`, `knowledge/README.md` | Progress, the new rows, the drawer and held reply, the changed loading table |
| `CLAUDE.md` | Only the new command flag, the new module in the layout, and one working rule: a status rule is enforced in `guardrails.py`, never by a prompt |

## 12. What the user must answer before the build

**All nine questions were answered by the user on 2026-12-22. T2, T3 and T4 have no open user question left.** T1 needed none. The one question for engineering, below the table, stays open and blocks nothing.

The answers came in two messages passed on by the main session. The first: "这些标签都先留着" (question 2). The second, quoted as given: "写定时消息时,可以把标签的具体内容发给模型吗? 可以；仅凭一个标签就能把线索放进禁发名单吗? 变成needs you手动确认；对'不满意'的客户,对话中的回复也要等你批准吗? 要；其他都按键以来". The last words are a typo for "其他都按建议来": everything else as recommended. The smaller questions inside sections 3 to 9 that are not in this table are read the same way: their recommended defaults stand.

| # | Needed for | Question | Answer (2026-12-22) |
|---|---|---|---|
| 1 | T2 | Is a complaint a flag beside the status, or a sixth status? | **As recommended:** a flag |
| 2 | T2 | Which tags stay, merge or go (the table in section 8) | **Answered by the user, 2026-12-22: keep all** ("这些标签都先留着"). All 18 tags stay; the 5 statuses move to change B, which is the main session's reading of "状态要单独处理" |
| 3 | T2 | Does an old status wear off? | **As recommended:** no; it shows its date and the user can clear it |
| 4 | T3 | May the writer of timed messages receive tag specifics (section 10)? | **Yes** ("可以"). This is the user's approval of the change to plan section 2: option 1 of section 10, with the checks and the `use_message_text` switch |
| 5 | T3 | May a tag alone put a lead on the suppression list? | **No, differently from the recommendation** ("变成needs you手动确认"). Whatever the confidence, the lead becomes a "Needs you" item and the user confirms by hand. A real STOP word found by code works as today. Until the user confirms, the lead's timed messages are held (the main session's reading, the safe default) |
| 6 | T3 | For an unhappy customer, do replies inside a conversation wait for approval too, or only timed messages? | **Both** ("要") |
| 7 | T3 | May a timed message state a price for a lead who asked about price? | **As recommended:** yes, a catalog price only, when weight and service are known |
| 8 | T4 | The band rules of section 9.3: the day limits and which tags make a lead High | **As recommended:** as proposed. Only the age rows and the pet-and-weight row are backed by history; the rest is the user's judgment |
| 9 | T4 | Does the band only order the work, or also change a lead's steps and timing? | **As recommended:** only the order |

One question is for engineering, not the user: whether an abandoned-booking record is removed or re-linked when the customer books (section 9.1). It blocks nothing; until answered the booking step is not used for ranking.
