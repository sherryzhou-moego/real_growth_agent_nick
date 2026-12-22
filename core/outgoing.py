"""The outgoing check (plan 1.7, section 2): the last gate before any request leaves for the model.

A guardrail, so it is code: no rules file, no prompt and no model can switch it off. Every request
goes through `check` inside `core.model.send`, the only place that calls the API.

A request is refused when it contains:
  phone        anything that reads as a phone number (10 to 15 digits with the usual separators),
               anywhere in the request: system prompt, messages, schema
  email        an email address, anywhere in the request
  owner_name   an owner's first or last name from the snapshot, in the messages. Matched as a whole
               word, in the spelling the snapshot stores (and that spelling capitalised), because a
               leak comes from the data. The system prompt is not searched for names: it is built
               only from files git tracks (knowledge/ and shops/<shop>/), which hold no customer
               data, and its prose would match short names such as Will or May on every request.

What this is and is not: a backstop for phones, emails and known names only (plan section 2).
Pseudonymising is done before it, by construction: leads go as tokens, owner and pet names as
placeholders. Free text can hold personal details this check does not know.

A refusal never says what was found, only which kind: the reason goes to a log and to the page.
"""
import re

from core.memory import _EMAIL, _PHONE

REASONS = {"phone": "a phone number", "email": "an email address", "owner_name": "an owner's name"}
# Which model calls may carry real past messages, scrubbed (plan section 2, the table's third column).
CALLS_WITH_REAL_MESSAGES = ("reply", "tagger", "tag_list")


class Refused(Exception):
    """The request must not be sent. `reasons` = the kinds found, never the text itself."""
    def __init__(self, reasons):
        self.reasons = list(reasons)
        super().__init__("outgoing check refused the request: it contains " +
                         ", ".join(REASONS[r] for r in self.reasons))


def strings(value):
    """Every string inside a JSON-like value, keys included."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from strings(k)
            yield from strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from strings(v)


def _name_forms(names) -> set:
    forms = set()
    for full in names or ():
        full = " ".join((full or "").split())
        for part in [full] + full.split(" "):
            if len(part) >= 2:
                forms.update({part, part.capitalize(), part.title()})
    return forms


def problems(request: dict, names=()) -> list:
    """The kinds of thing found in the request that may not leave. [] = it may go.
    names: owner first and last names from the snapshot."""
    found = []
    everything = "\n".join(strings(request))
    if _EMAIL.search(everything):
        found.append("email")
    if _PHONE.search(_EMAIL.sub(" ", everything)):
        found.append("phone")
    messages = "\n".join(strings(request.get("messages")))
    forms = sorted(_name_forms(names), key=len, reverse=True)
    for i in range(0, len(forms), 200):          # in batches: a pattern with thousands of names is slow to build
        if re.search(r"(?<!\w)(?:" + "|".join(map(re.escape, forms[i:i + 200])) + r")(?!\w)", messages):
            found.append("owner_name")
            break
    return found


def check(request: dict, names=()):
    """Raise Refused unless the request may be sent."""
    found = problems(request, names)
    if found:
        raise Refused(found)


def real_messages_allowed(shop, call) -> bool:
    """May this call carry real past message text? Only the calls plan section 2 lists, and only while
    the shop's master switch `use_message_text` (shop.yaml) is on. Off = no real message text goes to
    the model, whatever the table allows."""
    return bool(getattr(shop, "use_message_text", False)) and call in CALLS_WITH_REAL_MESSAGES
