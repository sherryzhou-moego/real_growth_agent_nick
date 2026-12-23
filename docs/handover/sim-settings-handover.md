# Sim-settings hand-over: editing the simulated customers from the page (2026-12-22)

Read this when you change how the simulator's customers are shown or edited in the page: the card "Settings · Simulated customers" on the Memory page, `core/simedit.py`, the endpoint `GET` and `POST /api/simulation/customers`, or the checks on a save to `shops/<shop>/attitudes.yaml`.

**No model is called by this piece.** Nobody is contacted, no ledger row is written, Redshift is not touched. The only file a save changes is `shops/<shop>/attitudes.yaml`. Counts only below. Chinese twin: `sim-settings-handover.zh.md` (for the user only).

## What the user does

1. Restart `serve` (Ctrl+C, then `.venv/bin/python -m runtime serve`): a server started before this piece does not have the endpoint, and the card then says so.
2. Open Memory. Under "Settings · Simulation" is the new card "Settings · Simulated customers".
3. Two numbers on top: **Simulated leads** and **Reply share** (typed as a percentage). "Save these two" saves them.
4. "Show the 22 kinds of customer" opens the list. Each kind shows its name, key, whether it replies, whether it means to book, weight, minutes to answer, whether it picks up a call, its four texts (background, what they want, their situation, how they reply), a fixed first message when it has one, and the tags and status it is meant to show.
5. "Edit" opens a form in place of that kind; "Add a kind of customer" opens an empty form at the end of the list; "Remove" asks first, then deletes.
6. After a save the card says which file was written and that it applies to the next simulation run.

A change applies to the next simulation run. Conversations already in the ledger are not rewritten: each simulated lead keeps the customer it was dealt at its first run (`conversations.persona`). To deal the customers again, press "Reset the simulation", then run `simulate`.

## What was built

| Where | What |
|---|---|
| `core/simedit.py` (new) | `view(shop)`: what the page shows. `save(shop, body)`: the one write. `clean`: the checks on one customer. `Bad`: a refusal, with the reason for the user |
| `core/simulator.py` | `attitudes_of(doc)` and `settings_of(doc)`: the loader's checks, taken out of `load_attitudes` and `load_settings` so that a text can be checked before it is written. The two `load_` functions call them and behave as before |
| `core/serve.py` | `GET /api/simulation/customers` (host check, like every GET) and `POST /api/simulation/customers` (through `_write_ok`: host, origin, JSON). `_sim_customers` only calls `simedit.save` |
| `web/index.html` | `LIVE_SIM`, `liveSimCard()`, `liveSimRow()`, `liveSimForm()`, `liveSimType()`, `liveSimDo()`, CSS classes `ls-`. Search `sim settings` (4 marked places) |
| `tests/test_sim_settings.py` (new) | 26 tests on a made-up shop in a temporary folder |

Not changed: `core/guardrails.py`, `core/outgoing.py`, `core/ledger.py`, `core/state.py`, the real `shops/liberty-dog-spa/attitudes.yaml`.

## The request

`POST /api/simulation/customers`, body exactly one of:

| Body | Does |
|---|---|
| `{"settings": {"leads": N, "reply_share": X}}` | Either value or both. `leads` a whole number 1 to 200; `reply_share` a number 0 to 1 (kept to two decimals) |
| `{"customer": {...}, "replaces": "key"}` | Saves one customer in place of the one with that key. `replaces` left out or `null` = a new customer, added at the end. All 14 fields must be sent |
| `{"remove": "key"}` | Deletes that customer |

One request does one thing, so a body stays far below the server's 16 KB limit. The answer is `{"ok": true, ...}` with the same content as the GET, or `{"ok": false, "why": "bad_customers", "error": words}` with status 400 and nothing written.

## What a save refuses

- Anything that is not one of the three bodies above; any other field (a file name, a path).
- An unknown field of a customer, or a missing one. The known fields: `key`, `label`, `reply`, `weight`, `books`, `picks_up_call`, `reply_minutes`, `quiet_after`, `first_message`, `background`, `wants`, `situation`, `how_they_reply`, `reaches` (`tags`, `status`, `complaint`).
- Wrong types and ranges: `key` 2 to 40 characters (lower-case letters, digits, `_`, starting with a letter); the name 1 to 60 characters; each of the four texts at most 600, the first message at most 300; `weight` 0 to 100; `reply_minutes` 0 to 10080; `quiet_after` 0 to 20; the yes or no fields must be true or false.
- A customer with all four texts empty; a customer who never replies and means to book.
- A word in braces other than `{groomer}` and `{pet_name}`; a control character.
- A tag that is not on the shop's tag list (`tags.yaml`), a status that is not one of the shop's statuses, more than 10 tags.
- A key another customer already has; a `replaces` or `remove` key that is not in the file.
- Removing the last customer; a 61st customer.
- Weights all zero: among the customers who reply, and among those who never do, at least one must have a weight above 0.
- **A phone number or an email address anywhere in the customers' text.** This text goes to the model as part of the simulator's request, so the save uses the patterns of the outgoing check (`outgoing.problems`). The refusal names the kind and never repeats the text. Owner names are not checked here (that needs the snapshot); `model.send` still checks them when the simulation runs.
- A customer that has a field this page does not know (an older file's `brief`, `count`, `says`): the page shows it and can remove it, but does not save over it.
- A file that cannot be read or that the simulator cannot load as it stands: fix it by hand first.
- **A new text the simulator could not load.** Before the file is replaced, the new text is parsed and read by `simulator.attitudes_of` and `simulator.settings_of`, compared with what the save asked for, and dealt once with `simulator.deck`. If any of that fails nothing is written.

## What is kept in the file, and what is lost

Only the lines of what changed are rewritten.

| Change | Kept | Lost |
|---|---|---|
| A setting | Every other line. An unchanged setting keeps its line and comment | The comment on the changed setting's own line (it spoke about the old value, for example `# DEFAULT: a guess`) |
| Edit a customer | The header, the section comments (`# ── customers who book ──`), every other customer's lines, the order | A comment inside that customer's own lines; that customer's layout (it is written again in a fixed field order; a long text is folded with `>`; a field at its default, such as `reply: true` or an empty text, is left out) |
| Add a customer | Everything; the new one goes to the end, under the last section comment | Nothing |
| Remove a customer | A section comment above it moves to the next customer | Nothing but that customer's lines |

If the file is not laid out as one `- key:` item per customer under `attitudes:` (for example after a YAML library rewrote it), the whole file is written again: the comment lines on top are kept, every other comment is lost. The file is written to `attitudes.yaml.tmp` and moved into place.

## Tests

478 tests pass (452 before). The 26 new ones: what the page is shown and that it is masked; every customer of the real file passes the check as the page would send it; a setting changes only its own line; an edit leaves every other line as written; add, rename, remove, and the file is back to its first text; a section comment survives a removal; text YAML would misread comes back as typed; a file laid out another way; the simulator deals from the saved file; each refusal above, with the file unchanged byte for byte; the module writes one file and holds no model or ledger call; the endpoint's read and write, its 400 answers, and its refusals for a wrong host, another origin, a cross-site request, a non-JSON body and a longer path. Every test checks at the end that the real `attitudes.yaml` did not change.

## Checked by hand

On a server on another port (8793) with the tests' made-up shop in a temporary folder: the card, the list of 22, an edit with text typed in the browser (kept across a redraw), a tag chip, a save; a new customer with a phone number refused and the typed form kept; the same customer saved after the number was taken out; remove with its question; a reply share of 150 refused in the page; both settings saved. No script error. The user's server on 8775 was not stopped and the real file was not written.

## Not verified

- A save against the real `shops/liberty-dog-spa/attitudes.yaml` (on purpose).
- A simulation run after an edit: no model was called, so whether the simulator plays an edited customer as written is not known.
- The page in a narrow window or on a phone.
- Two browser tabs saving at the same moment: the server takes one save at a time, but the second tab's list is stale until it reloads.
- `tests/test_sim_replies.py` reads the real file and fails when a customer names a tag that is not on the tag list, or a tag has no customer. After the user edits the real file from the page, the second can fail: that test then needs the user's decision, not a code fix.

## Left as it was

- No "Run the simulation" button: it is still `simulate` in the command line.
- The page does not show which simulated leads currently hold which customer.
- `reaches` stays a note for the user and the tests; nothing reads it during a run.
