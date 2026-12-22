# knowledge/: what the agent knows that is not about one shop

Read this when you add or change a knowledge entry, or need to know which entries each model call loads.

Chinese twin: `README.zh.md` (for the user only). Set up 2026-12-22. Five entries, written 2026-12-22.

## What goes where

| Folder | Holds | Examples |
|---|---|---|
| `knowledge/` | Knowledge that is true for any shop | How a new-lead follow-up should read, what a tag may never say, grooming facts by breed |
| `shops/<shop>/` | Anything true for one shop only | Its ids, hours, rules, playbook, services and prices, memory |
| `docs/` | Documents about this project, for people and for build sessions | The plan, the data inventory, hand-over notes |

If a fact would change when the shop changes, it belongs in `shops/<shop>/`.

## Rules for an entry

1. **Each entry serves a decision the agent makes.** The entry opens with a table: "Read by" names the model calls that read it (plan section 2: write a timed message, reply in a conversation, customer simulator, tagger, tag list, review write-up, Ask panel), "Decisions it serves" names the decisions. Knowledge no call reads does not belong here.
2. **Every rule shows where it comes from.** A source tag such as `[plan 1.7]` or `[HB]`, or the mark *(judgment)* when no file supports it. The entry ends with "Sources" (file and section) and the date. No invented numbers.
3. **A rewritten entry says what it changed.** A section "Changed from the sources" lists where the entry departs from its source and why. A copied entry opens instead with `Source: docs/knowledge/<path>` and `Copied: <date>`. Either way the version here is the one this project uses; it is not kept in sync with the source on its own.
4. **Examples are illustrative.** Written for the entry, labelled as such, with placeholders only (`{shop}`, `{pet}`, `{time_1}`, `$X`).
5. **English and Chinese.** `<name>.md` is the master that AI reads and writes; `<name>.zh.md` mirrors it for the user only. Change both together.
6. **No customer data and no shop facts.** No names, phones, emails or message text from `data/`. No prices, hours or rules of one shop.
7. Nothing from `docs/knowledge/business/` (paused by the user, 2026-12-14).

## Entries

| Entry | Decisions it serves | Main sources |
|---|---|---|
| `agent-standards.md` | Whether a message is one the shop would be glad to have sent; what to do with the owner's edit, comment or rejection; what may be claimed as a result | The handbook (rewritten), the plan |
| `new-lead-follow-up.md` | What the first contact says and leaves out; how each later step differs; when to write nothing and stop; how the message leads to a reply | Marketing-methods research (speed to lead, abandoned bookings, etiquette), the plan |
| `conversation-handling.md` | What to say next in a conversation; when to ask, quote, offer a time or book; what to do with each of the eight customer attitudes; when to hand off | The plan (1.5, 1.7, 1.8), the services research |
| `consent-and-opt-out.md` | Whether a message may be written for this lead and channel; what every text and email carries; what to do when a customer asks to stop. Not legal advice | The plan (1.7), the handbook without its Canadian law references |
| `grooming-basics.md` | What to suggest when a customer is unsure between a haircut and a bath; how to talk about matting; which questions are not the agent's | The breed reference table, the services research |

## How entries reach the model

Which entries each model call in plan section 2 loads. Only the rules part of an entry is sent, not the whole entry: code drops the sections "Examples", "Changed from the sources" and "Sources" before sending (plan section 2). The loaded part sits first in the system prompt, unchanged between calls, before the shop content; shop content wins where the two differ, and the guardrails in plan 1.7 win over both. The table below is copied in code as `LOADS` in `core/knowledge.py`: change both together.

| Model call | Load | Why |
|---|---|---|
| Write a timed message | `agent-standards.md`, `new-lead-follow-up.md`, `consent-and-opt-out.md` | Conduct, what the message contains, what it must carry |
| Reply in a conversation | `agent-standards.md`, `conversation-handling.md`, `consent-and-opt-out.md`, `grooming-basics.md` | Conduct, the path to a booking, opt-out requests, coat hints |
| Customer simulator | none | It must not see the agent's rules (plan 1.8). Its attitudes are a shop content file |
| Tagger | none | What a tag is and is never is in plan 1.9; no entry exists for it yet |
| Tag list from 200 threads | none | Same |
| Review write-up | `agent-standards.md` | "Counting honestly" |
| Ask panel | `agent-standards.md`, `new-lead-follow-up.md`, `conversation-handling.md`, `consent-and-opt-out.md` | To explain why a lead got a message, was skipped, or was handed off |

The five entries together are about 6,100 words whole. The last two dropped sections are provenance for people, not instructions, and the examples would pull the wording toward a generic voice when the shop's own tone belongs in its playbook. If drafts come out flat, add the examples back for the two writing calls only (plan section 2). So that code can drop them, keep these three sections under exactly these `## ` headings, each starting with those words, and put nothing the model needs inside them.

## Shop-specific gaps found while writing

The entries leave these to `shops/liberty-dog-spa/`; nothing there answers them yet. They were not filled with guesses.

| Gap | Needed by | Where it belongs |
|---|---|---|
| The shop's tone: formal or casual, emoji or not, how it greets, typical message length | Every message and reply | `playbooks/new-lead.md` |
| How messages are signed: the shop's name only, a named person, or "the shop's assistant" | Every message; the answer to "am I talking to a person?" | `playbooks/new-lead.md` |
| Allowed hours for timed messages | `consent-and-opt-out.md`; the guardrail | `rules.yaml` |
| The playbook itself (steps, timing, channels) | `new-lead-follow-up.md` | `playbooks/new-lead.yaml` |
| What to tell a customer at hand-off: who follows up, how fast, a number to call | `conversation-handling.md` | `rules.yaml` |
| The shop's postal address and an unsubscribe line for emails; the booking link | Email step; nails-only leads | `shop.yaml` |
| May the agent name groomers to customers and honour a request for one | "Wants a specific groomer" | `rules.yaml` |
| The policy answers the catalog lacks: vaccination, puppies and anxious dogs, matting cost, deposit and cancellation, pick-up time, payment (plan open question 2) | Today every one is a hand-off | `rules.yaml` or a shop FAQ file |
| Add-ons in a first conversation; nails-only leads; two or more dogs (plan open questions 1, 3, 4) | `conversation-handling.md` defers to the shop's rule | `rules.yaml` |

## Candidates in the root repository

Checked on 2026-12-22 against the seven model calls in plan section 2.

### Rewritten for this project

| Root doc | What was done |
|---|---|
| `docs/knowledge/product/feature-growth-agent-handbook.md` and the full text `docs/handbook/HANDBOOK.md` | Rewritten as `agent-standards.md`; its "Respect the inbox" line also feeds `consent-and-opt-out.md`. Changed: the agent writes and converses itself, there is no Receptionist or Assistant manager, one workflow only, no Canadian law |
| `docs/research/C-marketing-methods.md` | Used in part: speed to lead, abandoned bookings, first-visit offers, intake, etiquette. In `new-lead-follow-up.md` and `grooming-basics.md`. Not used: retention, win-back, reviews, memberships, the section on Canadian law |
| `docs/data/BREEDS.md` | Used in part: coat groups, which coats get a haircut, matting and double-coat notes. In `grooming-basics.md`. Not used: grooming intervals, minutes, the breed-by-breed table |

### Not copied (the user decides)

| Root entry | Would serve | Why it was not copied |
|---|---|---|
| `docs/knowledge/product/data-growth-agent-foundation.md` (the fictional Toronto shop and its mock data) | No call | This project runs on a real shop's snapshot |
| `docs/knowledge/methods/workflow-ai-sessions.md` (how sessions are planned and briefed) | No call | It is a method for building, not something the agent decides with |
