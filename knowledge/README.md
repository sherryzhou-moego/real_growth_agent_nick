# knowledge/: what the agent knows that is not about one shop

Chinese twin: `README.zh.md` (for the user only). Set up 2026-12-22. No entries yet.

## What goes where

| Folder | Holds | Examples |
|---|---|---|
| `knowledge/` | Knowledge that is true for any shop | How a new-lead follow-up should read, what a tag may never say, grooming facts by breed |
| `shops/<shop>/` | Anything true for one shop only | Its ids, hours, rules, playbook, services and prices, memory |
| `docs/` | Documents about this project, for people and for build sessions | The plan, the data inventory, hand-over notes |

If a fact would change when the shop changes, it belongs in `shops/<shop>/`.

## Rules for an entry

1. **Each entry serves a decision the agent makes.** The entry's first lines name the model call that reads it (plan section 2: write a timed message, reply in a conversation, customer simulator, tagger, tag list, review write-up, Ask panel) and the decision it informs. Knowledge no call reads does not belong here.
2. **A copied entry records where it came from.** An entry copied from the root `docs/knowledge/` opens with two lines: `Source: docs/knowledge/<path>` and `Copied: <date>`. The copy here is the one this project uses; it is not kept in sync with the source on its own.
3. **English and Chinese.** `<name>.md` is the master that AI reads and writes; `<name>.zh.md` mirrors it for the user only. Change both together.
4. **No customer data.** No names, phones, emails or message text from `data/`.
5. Nothing from `docs/knowledge/business/` (paused by the user, 2026-12-14).

## Entries

None yet.

## Candidates, not copied (the user decides)

Checked on 2026-12-22 against the seven model calls in plan section 2. The root `docs/knowledge/` has three entries. None was copied: none is needed as it stands for the new-lead workflow.

| Root entry | Would serve | Why it was not copied |
|---|---|---|
| `docs/knowledge/product/feature-growth-agent-handbook.md` (the handbook in brief: role, six standards, boundaries) | Write a timed message, reply in a conversation, Ask panel: tone, consent, no undisciplined discounts, the owner has the final word | The closest fit, but it conflicts with this project. It says the agent sends no messages and hands leads that reply to the Receptionist; here the agent writes the messages and holds the conversation. It also names Canadian consent law, and the development shop is in the US. It needs a rewrite for this project, not a copy |
| `docs/knowledge/product/data-growth-agent-foundation.md` (the fictional Toronto shop and its mock data) | No call | This project runs on a real shop's snapshot |
| `docs/knowledge/methods/workflow-ai-sessions.md` (how sessions are planned and briefed) | No call | It is a method for building, not something the agent decides with |

Other root docs that are not knowledge base entries, also not copied:

| Root doc | Would serve | Note |
|---|---|---|
| `docs/handbook/HANDBOOK.md` (the full handbook) | The same three calls as the brief above | Same conflict about who sends and who books |
| `docs/research/C-marketing-methods.md` (marketing methods; the parts on speed to lead and lead conversion) | Write a timed message | Evidence for the playbook's timing. The playbook itself is shop content (`shops/<shop>/playbooks/`) |
| `docs/data/BREEDS.md` (breeds with size, coat, grooming minutes) | Reply in a conversation, customer simulator | Only if the agent should reason about a breed. The shop's own services and prices are already in `shops/liberty-dog-spa/services.yaml` |
