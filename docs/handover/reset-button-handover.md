# Reset button hand-over (2026-12-22)

Read this when you change how the simulation is reset from the page: the "Reset the simulation" button, its endpoint `POST /api/simulation/reset`, or the counts a reset reports.

**No model is called by this piece.** Nobody is contacted; only local rows change.

## What the user does

1. Restart `serve` (Ctrl+C, then `.venv/bin/python -m runtime serve`): a server started before this piece does not have the endpoint, and the button then says "The server did not answer".
2. Open Memory. Under the API key card is the card "Settings · Simulation" with the button "Reset the simulation".
3. Press it. The card asks first and says what is removed (simulated and typed conversations, test bookings, and the tags, statuses and events that came from them) and what is kept (your approvals, edits, rejections and comments on drafts, tags from real history, the tag list, your feedback, the model log). "Yes, reset" runs it; "Cancel" does nothing.
4. The card then shows counts: conversations, messages, bookings and tags removed, and how many of your own actions on drafts were kept. The page reloads its data.

## What was built

| Where | What |
|---|---|
| `core/simulator.py` | `reset_counts(shop)`: opens `ledger.session(shop)`, counts the rows of `RESET_TABLES`, calls `Ledger.reset_simulated`, counts again. Returns `before`, `after`, `removed`, `kept_user_actions`, `statuses`. `reset(shop)` (the command `simulate --reset`) now calls it and prints. The command's output has one more line, `lead_tags` |
| `core/serve.py` | `POST /api/simulation/reset`, body `{}`. It passes `_write_ok` like every write (host, origin, JSON), then calls `simulator.reset_counts` and answers `{"ok", "removed", "kept_user_actions"}`: counts only |
| `web/index.html` | `LIVE_RESET`, `liveResetCard()`, `liveReset(what)`, one click line (`data-lrdo`). Marked `reset button` |
| `tests/test_reset.py` | 5 tests on a made-up shop in a temporary folder |

There is one reset. `Ledger.reset_simulated` is unchanged and still decides what goes and what stays; the endpoint holds no delete of its own (a test reads the server's source for that).

## Tests

423 tests pass (418 before). The 5 new ones: the endpoint removes a typed conversation and a simulated tag and keeps the user's edit with its wording, the tag from real history, the planned drafts and the model log, and reaches no model; the answer holds integers only; a second reset removes nothing; a wrong host, another origin, a cross-site request, a non-JSON body, a body with fields and a longer path are refused and nothing is reset; the endpoint and the command go through the same function.

## Checked by hand

On a server started on another port with the tests' made-up shop in a temporary folder: the button, the confirmation, "Yes, reset", the counts line, and the user's edit still listed on the Memory page afterwards. The real ledger was not touched.

## Not verified

- The button against the real ledger in `data/` (on purpose).
- A reset pressed while a conversation request is still running in another tab or in `simulate`.
- "Cancel" was not clicked by hand; it only closes the question in the page.
