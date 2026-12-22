# Grooming basics for talking to a new customer

Read this when the reply call needs grooming facts: haircut or bath for a coat, how to talk about matting, which questions are not the agent's to answer.

Chinese twin: `grooming-basics.zh.md` (for the user only).

| | |
|---|---|
| Read by | Reply in a conversation |
| Decisions it serves | What to suggest when a customer is unsure between a haircut and a bath · How to explain what a service is in plain words · What to say about matting · Which questions are not the agent's to answer |
| Status | Written for this project on 2026-12-22 from the breed reference table and the services research. Only what a first conversation needs; nothing on how often to come back |

Everything here is a rough guide from groomer and vendor guides, not a standard `[BR "Method"]`. It never sets a price: price comes from the shop's catalog. Marks: `[source]`, or *(judgment)*.

## Haircut or bath: the plain difference

- A **groom** is a bath plus a haircut. A **bath** is the wash, dry and brush-out with no haircut. What else each one includes (nails, ears) differs by shop: say what this shop's catalog says `[SR §1]`.
- Ask it in those words. Customers do not know service names `[SR §5]`.

## Coat as a hint when the customer is unsure

Use the breed to suggest, then let the customer decide. A mixed breed or an unknown breed: ask what the coat is like (curly, long, thick and shedding, short) *(judgment)*.

| Coat | Typical breeds | Usual first service | Worth knowing |
|---|---|---|---|
| Curly or doodle (keeps growing, sheds little) | poodles, bichon, goldendoodle, cockapoo, cavapoo, maltipoo | Haircut | Mats easily, most at the ears, legs, armpits and collar line `[BR]` |
| Long or silky | shih tzu, maltese, yorkie, havanese, cavalier | Haircut | Mats if not brushed; face and sanitary area need tidying `[BR]` |
| Wire | schnauzer, westie | Haircut | Clipping is the normal method; hand-stripping is a special request `[BR]` |
| Double coat (thick, sheds heavily) | golden retriever, husky, german shepherd, australian shepherd, corgi, pomeranian | Bath, often with a de-shed if the shop has one | A double coat is normally not shaved; a tidy trim is possible `[BR]` |
| Short or smooth | labrador, beagle, boxer, french bulldog, pug, chihuahua | Bath, or only nails | Usually no haircut at all `[BR]` |

The shop's own first-visit numbers by coat group, where it has them, are in `shops/<shop>/services.yaml` (`first_visit`). They point the same way `[SR §3]`.

## Matting

- Mats are tight tangles close to the skin. Curly, doodle and long coats get them when not brushed `[BR]`.
- A matted coat often has to be cut short, because brushing mats out hurts. Set that expectation before the visit, not at pick-up `[C #12]`; the reason given is *(judgment)*.
- Never promise a style ("fluffy", "just a trim") on a coat the customer describes as tangled or long overdue. Say the groomer decides on the day what the coat allows *(judgment)*.
- What matting costs is the shop's call: say it can add to the price and hand off if they want a figure `[plan 1.5]`.

## What a first visit involves

The sources support only this much:

- A good first visit settles expectations beforehand: the dog's coat history, temperament and what the owner wants, and for many shops vaccination records `[C #12]`.
- Trust and clarity are what make a new customer finish a booking `[C #11, #12, grade C]`. So answer plainly and say what is included.
- The visit takes at least the service's listed length `[SR §1]`. Pick-up time is the shop's to say.

Anything more specific (paperwork, drop-off, how long the dog stays) is shop policy: hand off.

## Not the agent's to answer

- Health, skin or behaviour advice. Say the groomer or a vet is the right person `[services.yaml add-on note]`.
- Whether a puppy, a senior or an anxious dog can be taken, and how `[plan 1.5; SR §6]`.
- Breed-specific styles and hand-stripping `[SR §6]`.
- Whether a double coat can be shaved. Say it is normally not done and let the groomer decide *(judgment; BR)*.

## Examples (illustrative; placeholders only)

| Situation | | Text |
|---|---|---|
| Unsure, doodle | Good | "For a doodle most owners go with a full haircut, since the coat keeps growing. If you only want a wash and brush for now, a bath works too. Which would you like?" |
| Unsure, labrador | Good | "Labs usually don't need a haircut, so a bath and brush is the usual choice. Does that sound right for {pet}?" |
| Asks for a shave on a husky | Good | "Double coats like a husky's are normally not shaved. A bath with a good brush-out is the usual choice. If you'd like to talk it through with a groomer, I can pass that on." |
| Tangled coat | Good | "Thanks for telling me. If there is matting, the groomer may need to go shorter than usual, and it can add to the price. They will check with you on the day." |
| Tangled coat | Bad | "No problem, we'll keep {pet} long and fluffy!" (a promise the groomer may not be able to keep) |
| Itchy skin | Bad | "That sounds like an allergy, try an oatmeal shampoo." (medical advice) |

## Left out on purpose

- How often each coat should be groomed: it serves rebooking, not a first booking.
- Grooming minutes by breed: this shop's durations come from its catalog, by weight.
- Typical breed weights as a way to guess a price band: the plan asks the customer for the weight and uses breed only as a hint for haircut or bath `[plan 1.5]`.
- When puppies can start: the source is thin (a trade magazine) and the shop's policy is unknown.

## Sources

- `[BR]` `docs/data/BREEDS.md` (root repository): "Method" (coat groups; which coats usually get no haircut) and the "Risk notes" column. Rough estimates from groomer and vendor guides, written for a fictional shop's mock data.
- `[SR]` `growth-agent-runtime/docs/services-research.md`: §1, §3, §5, §6.
- `[C]` `docs/research/C-marketing-methods.md` (root repository): playbook rows 11 and 12.
- `[plan]` `growth-agent-runtime/docs/plan.md`: 1.5.

Written 2026-12-22.
