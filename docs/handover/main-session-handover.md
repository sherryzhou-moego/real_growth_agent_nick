# Main session hand-over (2026-12-22)

Read this when you take over as the main session for this project: where the build stands, how the user wants the work run, and what is still open.

Written by the main session that ran the first day. It holds only what is not already in `docs/plan.md`, the piece hand-overs or the project `CLAUDE.md`.

## Where the build stands

| Piece | State |
|---|---|
| 1, 2a, 2b, 3a, 3b | Built, checked by the main session, committed and pushed (last commit: "Piece 3b") |
| 4 Slots and bookings | Next. No model calls. Not started |
| 5 Model writes timed messages | First piece that calls a model. Blocked on the two user items below |
| 6, 7a, 7b, 8, 9 | Not started; 9 is decided after 8 |

Numbers at the last check: 110 tests pass; 45 leads in the task (16 not contacted, 22 contacted with no reply, 5 replied and not booked, 2 opted out); 16 drafts wait for approval, 8 have a next step not yet due, 19 are blocked for no text permission, 2 for a real STOP.

The user may have tried the approval buttons since then, so the ledger can hold real approvals, edits, comments and rejections, and `shops/liberty-dog-spa/memory/feedback.jsonl` can hold their feedback. Ask before resetting either.

## How the user wants the work run

- **One piece at a time.** The user decided against parallel build pieces (file conflicts, rework). A research or docs session beside one build piece is fine if the brief names the files it must not touch.
- **The main session checks, then commits and pushes.** After a child reports: re-run the tests and the piece's commands yourself, open the page if the piece changed it, then one commit per task and push to `origin main` straight away. Before each push confirm nothing under `data/` and no key is tracked. Build sessions never commit.
- **Briefs.** Tell the child to read the root `CLAUDE.md`, the project `CLAUDE.md`, then `INDEX.md`, and name the plan sections and hand-overs it needs. `README.md` is not required reading. Repeat the hard constraints, the bilingual rule and "counts only". Ask it to restore any state it changed while verifying.
- **Docs after a piece.** Progress into `README.md`, details into a new `docs/handover/` note with a "Read this when" line and an `INDEX.md` row. `CLAUDE.md` changes only when a rule, a command or a file location changed.
- **Blocked edits.** Auto mode has blocked child sessions three times, each time for one script that rewrote several files including `CLAUDE.md`. A child must not work around a block, and the main session must not approve it for the user. Ordinary single-file edits have not been blocked. If a block happens, tell the user plainly that it is a confirmation, not a decision.
- **Chinese twins.** Never open, search or count a `.zh.md` file; check only that it exists.
- **Plan changes** go through a session that edits `docs/plan.md` and its twin together. Decisions the user makes in another session reach the plan only if someone relays them: relay with the user's own words.
- **Talking to the user.** Chinese, plain, short. Say paths in full; "root" has meant two different folders.

## Open items that need the user

| Item | Needed by | Note |
|---|---|---|
| Anthropic API key, entered in the page | Piece 5 | The key never goes into chat or git |
| Whether the company allows pseudonymised real lead data to go to the Claude API, and on which account | Piece 5 | The user approved it personally on 2026-12-22; a company-level answer was recommended and is not recorded anywhere |
| `use_message_text` in `shops/liberty-dog-spa/shop.yaml` | Piece 5 | **Decided: the user turned it on (`true`) on 2026-12-22.** It is kept as a master switch (`core/outgoing.py`, `real_messages_allowed`): on, only the calls plan section 2 lists (reply, tagger, tag list) may carry real messages, scrubbed. Piece 5 sends none either way; pieces 6 and 7a are the first to use it |
| A fixed evaluation set (about 30 real leads with the expected handling, re-run after each prompt or rule change) | Before piece 5 | Proposed twice by the main session, not answered. The simulator shows behaviour but has no expected answers |
| Shop content marked `DEFAULT` (playbook steps and timing, send hours, hand-off wording, address, opt-out line, booking link, tone, sign-off, naming groomers) | 5 and 7a | Only the user or Nick can supply it |
| Shop policy answers (vaccination, deposit and cancellation, puppies, matting cost) | 7a | Until supplied, the agent hands these off |

## Loose ends that are not decisions

- `knowledge/README.md` says entries are loaded whole; plan section 2 says the rules part only. The user did not object to the plan's version: bring the README in line.
- Three guardrails are deferred because what they check does not exist yet: no double booking (piece 4), catalog price only (7a), the outgoing check before a model call (5).
- The placeholder first-contact template says "about a groom"; the plan says a timed message does not name a service. Piece 5 replaces the templates.
- Memory scrub: a name the user types in a comment, other than that lead's own, is not removed, and memory files are tracked by git.
- Data gaps: a lead's wanted service is in no record; opt-out is known only from STOP words in message history; message code meanings are inferred.
- `../tools/rsq.sh` is outside this folder; decide before handing to engineers whether it moves in.
- The preview entry `growth-agent-web` in `../.claude/launch.json` runs `serve` on port 8775; a server from an earlier session may still be running on that port with old code. Restart it before testing.
- All child sessions of the first day are idle and can be archived if the user agrees.
