"""The settings a proposal may change (the user's decision, 2026-12-22), and nothing else.

A fixed allow-list, in code. A proposal from the Ask panel names one setting from `SETTINGS`, a target
when the setting has one (a step, a priority rule, a tag) and a new value; `check` validates the three
and refuses everything else. The model cannot add a setting: a name that is not a key of `SETTINGS`
is refused here, and no other code path writes a shop file for a proposal.

Two groups:
  A  applied as soon as the user accepts the proposal
  B  applied after the user accepts and then confirms once more, on a screen that shows the old value,
     the new value and how many leads it touches

Never through a proposal (`LOCKED`): consent and opt-out, the sending hours and every other guardrail
of core/guardrails.py, the fixed skip list, the tag rules `hand_off` and `confirm_stop` (angry and
complaint go to the user; a tag alone never suppresses), `quote_price`, what goes to the model
(`use_message_text`, shop.yaml whole), the API key. None of them is a key of `SETTINGS`, `edit`
refuses any change outside the one named value (`_only_this_changed`), and shop.yaml is never opened
for writing.

This module only reads. It works out an `Edit`: the file, the old text of the one value and the new
text. core/changes.py is the only caller that writes it, after the user's click.
"""
import copy
import json
import re
from dataclasses import dataclass

import yaml

from core import catalog as shop_catalog, content as shop_content, guardrails, leads, outgoing, slots
from core.shop import Shop

GROUP_A, GROUP_B = "A", "B"
MAX_TEMPLATE = 600
MAX_WAIT_MINUTES = 365 * 1440
SLOT_STEPS = (5, 10, 15, 20, 30, 45, 60, 90, 120)
PRIORITY_DAYS = ("lead_age_days", "wrote_within_days", "tag_within_days")
WITHIN_BAND = "within_band"
STEP_KINDS_OPEN = ("nudge", "check_in")             # a first contact stays a first contact
TAG_RULES_OPEN = ("none", "no_nudge", "prefer_slots")
TAG_RULES_LOCKED = ("hand_off", "confirm_stop", "quote_price")
FILES = {"rules": "rules.yaml", "playbook": "playbooks/new-lead.yaml",
         "templates": "playbooks/new-lead-templates.yaml", "tags": "tags.yaml"}

# setting -> (group, file, label, whether it takes a target)
SETTINGS = {
    "lead_window_days": (GROUP_A, "rules", "Lead window", False),
    "wait_after_shop_contact_days": (GROUP_A, "rules", "Wait after the shop's last contact", False),
    "step_wait": (GROUP_A, "playbook", "Wait before a step", True),
    "step_channel": (GROUP_A, "playbook", "Channel of a step", True),
    "priority_days": (GROUP_A, "rules", "Priority: day limit", True),
    "priority_tags": (GROUP_A, "rules", "Priority: tags that count", True),
    "slot_step_minutes": (GROUP_A, "rules", "Slot interval", False),
    "list_service": (GROUP_A, "rules", "Default service", False),
    "step_kind": (GROUP_B, "playbook", "Kind of a step", True),
    "tag_rule": (GROUP_B, "tags", "Rule of a tag", True),
    "template_text": (GROUP_B, "templates", "Placeholder text of a step", True),
}

LOCKED = ("That cannot be changed from here. It is fixed in code: the consent and opt-out checks, the sending hours "
          "and every other guardrail, angry customers and complaints going to you, unhappy replies being held, a tag "
          "alone never suppressing a lead, what goes to the model, no real sending, nothing written to MoeGo, and the API key.")
CAN_CHANGE = ("What can be changed from this panel: the lead window, the wait after the shop's last contact, the wait "
              "before a step, a step's channel, the priority day limits and tags, the slot interval, the default service; "
              "and, with a second confirmation, whether a step is a nudge or a check-in, a tag's rule (no nudge, prefer "
              "times) and a step's placeholder text.")


class Bad(Exception):
    """A setting, target or value that is refused. The message is for the user."""


@dataclass(frozen=True)
class Edit:
    setting: str
    target: str
    group: str
    path: object            # the one file that would change
    text: str               # that file as it stands
    start: int              # the span of the one value in it
    end: int
    new_text: str           # what replaces the span
    old_value: object
    new_value: object

    @property
    def old_text(self):
        return self.text[self.start:self.end]

    @property
    def result(self):
        return self.text[:self.start] + self.new_text + self.text[self.end:]


# ── reading the shop's files ──
def path_of(shop: Shop, file_key):
    return shop.folder / FILES[file_key]


def read(shop: Shop) -> dict:
    """{file key: (text, parsed)} for the files a setting lives in. A missing tag list is an empty one."""
    out = {}
    for key in FILES:
        p = path_of(shop, key)
        if not p.is_file():
            if key == "tags":
                out[key] = ("", {})
                continue
            raise Bad(f"The shop has no {FILES[key]}.")
        text = p.read_text()
        try:
            out[key] = (text, yaml.safe_load(text) or {})
        except yaml.YAMLError:
            raise Bad(f"{FILES[key]} cannot be read as it stands; fix it by hand first.")
    return out


def _steps(docs):
    return {s["id"]: s for s in docs["playbook"][1].get("steps") or [] if isinstance(s, dict) and s.get("id")}


def _priority_rules(docs):
    section = docs["rules"][1].get("priority") or {}
    return {r["id"]: r for band in ("high", "medium") for r in section.get(band) or [] if isinstance(r, dict) and r.get("id")}


def _tags(docs):
    return {t["key"]: t for t in docs["tags"][1].get("tags") or [] if isinstance(t, dict) and t.get("key")}


def _wait_of(step) -> dict:
    wait = step.get("wait") or {}
    unit = next((u for u in ("days", "hours", "minutes") if wait.get(u)), "minutes")
    return {unit: int(wait.get(unit, 0))} if len([u for u in wait if wait[u]]) <= 1 else {
        "minutes": int(wait.get("minutes", 0) + wait.get("hours", 0) * 60 + wait.get("days", 0) * 1440)}


def value_of(docs, setting, target=""):
    """The value a setting has now, in the form `check` returns a new one. Raises Bad for an unknown target."""
    rules = docs["rules"][1]
    if setting == "lead_window_days":
        return leads.follow_up_rules(rules)["window_days"]
    if setting == "wait_after_shop_contact_days":
        return leads.follow_up_rules(rules)["wait_after_shop_contact_days"]
    if setting == "slot_step_minutes":
        return (rules.get("booking") or {}).get("slot_step_minutes")
    if setting == "list_service":
        return (rules.get("booking") or {}).get("list_service")
    if setting in ("step_wait", "step_channel", "step_kind"):
        step = _steps(docs).get(target)
        if step is None:
            raise Bad(f"The playbook has no step \"{target}\". Its steps: {', '.join(_steps(docs))}.")
        if setting == "step_wait":
            return _wait_of(step)
        if setting == "step_channel":
            return step.get("channel")
        return step.get("kind") or ("first_contact" if step.get("first_contact") else "nudge")
    if setting == "priority_days":
        rid, _, cond = target.partition(".")
        rule = _priority_rules(docs).get(rid)
        if rule is None or cond not in PRIORITY_DAYS or cond not in rule:
            known = [f"{r}.{c}" for r, raw in _priority_rules(docs).items() for c in PRIORITY_DAYS if c in raw]
            raise Bad(f"There is no priority day limit \"{target}\". The limits: {', '.join(known)}.")
        return rule[cond]
    if setting == "priority_tags":
        if target == WITHIN_BAND:
            return list(((rules.get("priority") or {}).get(WITHIN_BAND) or {}).get("value_tags") or [])
        rule = _priority_rules(docs).get(target)
        if rule is None or "tags" not in rule:
            known = [r for r, raw in _priority_rules(docs).items() if "tags" in raw] + [WITHIN_BAND]
            raise Bad(f"No priority rule \"{target}\" counts tags. Those that do: {', '.join(known)}.")
        return list(rule["tags"])
    if setting == "tag_rule":
        tag = _tags(docs).get(target)
        if tag is None:
            raise Bad(f"The tag list has no tag \"{target}\".")
        return tag.get("rule") or "none"
    if setting == "template_text":
        if target not in _steps(docs):
            raise Bad(f"The playbook has no step \"{target}\". Its steps: {', '.join(_steps(docs))}.")
        return " ".join(str((docs["templates"][1].get("templates") or {}).get(target) or "").split())
    raise Bad("That is not a setting that can be changed from here.")


# ── a new value, checked ──
def _whole(raw, low, high, what):
    try:
        n = int(str(raw).strip().split()[0]) if not isinstance(raw, bool) else None
    except (ValueError, IndexError):
        n = None
    if n is None or isinstance(raw, float) and raw != n or not low <= n <= high:
        raise Bad(f"{what} must be a whole number from {low} to {high}.")
    return n


def _wait(raw) -> dict:
    if isinstance(raw, dict) and len(raw) == 1:
        raw = " ".join(str(x) for pair in ((v, k) for k, v in raw.items()) for x in pair)
    m = re.fullmatch(r"\s*(\d{1,6})\s*(minute|min|hour|hr|day)s?\s*", str(raw).lower())
    if not m:
        raise Bad("A wait is written as a number of minutes, hours or days, for example \"5 days\".")
    unit = {"minute": "minutes", "min": "minutes", "hour": "hours", "hr": "hours", "day": "days"}[m.group(2)]
    n = int(m.group(1))
    if n * {"minutes": 1, "hours": 60, "days": 1440}[unit] > MAX_WAIT_MINUTES:
        raise Bad("A wait can be at most 365 days.")
    return {unit: n}


def _keys(raw) -> list:
    items = raw if isinstance(raw, (list, tuple)) else re.split(r"[,\s]+", str(raw).strip().strip("[]"))
    out = [str(x).strip() for x in items if str(x).strip()]
    return list(dict.fromkeys(out))


def _template(raw) -> str:
    text = " ".join(str(raw).split()) if isinstance(raw, str) else ""
    if not text or len(text) > MAX_TEMPLATE:
        raise Bad(f"A step's text must have 1 to {MAX_TEMPLATE} characters.")
    if any(ord(ch) < 32 for ch in text):
        raise Bad("The text holds a control character.")
    unknown = sorted(set(re.findall(r"\{([^{}]*)\}", text)) - set(shop_content.PLACEHOLDERS))
    if unknown or text.count("{") != text.count("}") or len(re.findall(r"\{[^{}]*\}", text)) != text.count("{"):
        raise Bad("The text may hold only these placeholders: " + ", ".join("{" + p + "}" for p in shop_content.PLACEHOLDERS) + ".")
    if outgoing._EMAIL.search(text) or outgoing._PHONE.search(text):
        raise Bad("The text holds a phone number or an email address. Use {booking_link} and the shop's own placeholders.")
    if guardrails.check_timed_quote(text):
        raise Bad("A timed message's placeholder text cannot state a price or a discount.")
    return text


def parse_value(shop: Shop, docs, setting, target, raw):
    """The model's (or the ledger's) value as the setting's own type, inside its limits. Raises Bad."""
    if setting == "lead_window_days":
        return _whole(raw, *leads.WINDOW_LIMITS, "The lead window")
    if setting == "wait_after_shop_contact_days":
        return _whole(raw, *leads.WAIT_LIMITS, "The wait after the shop's last contact")
    if setting == "slot_step_minutes":
        n = _whole(raw, 5, 240, "The slot interval")
        if n not in SLOT_STEPS:
            raise Bad("The slot interval is one of " + ", ".join(str(s) for s in SLOT_STEPS[:-1]) + f" or {SLOT_STEPS[-1]} minutes.")
        return n
    if setting == "list_service":
        key = str(raw).strip()
        try:
            cat = shop_catalog.read(shop)
        except ValueError as err:
            raise Bad(str(err))
        if cat.service(key) is None:
            raise Bad(f"\"{key}\" is not a service key of the shop's catalog.")
        return key
    if setting == "step_wait":
        return _wait(raw)
    if setting == "step_channel":
        value = str(raw).strip().lower()
        if value not in guardrails.CHANNELS:
            raise Bad("A step's channel is call, text or email.")
        return value
    if setting == "step_kind":
        value = str(raw).strip().lower()
        if value_of(docs, setting, target) not in STEP_KINDS_OPEN or value not in STEP_KINDS_OPEN:
            raise Bad("Only a later step can be changed, between nudge and check_in. A first contact stays a first contact.")
        return value
    if setting == "priority_days":
        return _whole(raw, 1, 365, "A priority day limit")
    if setting == "priority_tags":
        keys = _keys(raw)
        unknown = [k for k in keys if k not in _tags(docs)]
        if not keys or len(keys) > 12 or unknown:
            raise Bad("Name 1 to 12 tags by their key on the shop's tag list" + (f"; not on the list: {', '.join(unknown)}." if unknown else "."))
        return keys
    if setting == "tag_rule":
        value = str(raw).strip().lower() or "none"
        now = value_of(docs, setting, target)
        if now in TAG_RULES_LOCKED or value in TAG_RULES_LOCKED:
            raise Bad(LOCKED)
        if value not in TAG_RULES_OPEN:
            raise Bad("A tag's rule can be set to none, no_nudge or prefer_slots from here.")
        if value == "prefer_slots" and _tags(docs)[target].get("needs") != "times":
            raise Bad("prefer_slots only works for a tag that records days and times.")
        return value
    if setting == "template_text":
        return _template(raw)
    raise Bad("That is not a setting that can be changed from here.")


# ── where the one value stands in its file ──
_VALUE = r"(\[[^\]\n]*\]|\{[^}\n]*\}|\"[^\"\n]*\"|'[^'\n]*'|[^\s#]+)"


def _lines(text):
    """[(offset, line with its newline)]"""
    out, at = [], 0
    for line in text.splitlines(keepends=True):
        out.append((at, line))
        at += len(line)
    return out


def _indent(line):
    return len(line) - len(line.lstrip(" "))


def _is_content(line):
    return bool(line.strip()) and not line.lstrip().startswith("#")


def _block(lines, first, own_indent):
    """The index after the last line of the block that starts at `first`: every following line that is
    indented deeper, with the blank and comment lines between them (not the ones after the last)."""
    end = first + 1
    for i in range(first + 1, len(lines)):
        line = lines[i][1]
        if _is_content(line):
            if _indent(line) <= own_indent:
                break
            end = i + 1
    return end


def _find_key(lines, lo, hi, key, indent=None, dash=False):
    """The index of the line `key:` (or `- key:`) between lo and hi, at this indent when given."""
    head = re.compile(rf"^( *)(- )?{re.escape(key)}:(\s|$)")
    for i in range(lo, hi):
        m = head.match(lines[i][1])
        if m and bool(m.group(2)) == dash and (indent is None or len(m.group(1)) == indent):
            return i
    return None


def _value_span(lines, i, key):
    """(start, end) of the value on line i, which reads `key: value   # comment`."""
    at, line = lines[i]
    m = re.match(rf"^( *(?:- )?{re.escape(key)}:[ \t]*){_VALUE}[ \t]*(?:#.*)?\r?\n?$", line)
    if not m:
        raise Bad("The shop's file is not laid out as expected for this setting; change it by hand.")
    return at + m.start(2), at + m.end(2)


def _section(lines, name):
    i = _find_key(lines, 0, len(lines), name, indent=0)
    if i is None:
        raise Bad(f"The shop's file has no `{name}` section.")
    return i, _block(lines, i, 0)


def _item(lines, lo, hi, key, ident):
    """(first, end) of the list item whose first line is `- key: ident`, between lo and hi."""
    head = re.compile(rf"^( *)- {re.escape(key)}:[ \t]*['\"]?{re.escape(ident)}['\"]?[ \t]*(#.*)?\r?\n?$")
    for i in range(lo, hi):
        m = head.match(lines[i][1])
        if m:
            return i, _block(lines, i, len(m.group(1)))
    raise Bad("The shop's file is not laid out as expected for this setting; change it by hand.")


def _flow(value) -> str:
    """A value as it is written in the file, on one line."""
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k}: {v}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(value) + "]"
    return str(value)


def _span(docs, setting, target, value):
    """(file key, start, end, new text) for one setting: the span of its value in the file's text."""
    file_key = SETTINGS[setting][1]
    text = docs[file_key][0]
    lines = _lines(text)

    def scalar(lo, hi, key, indent=None):
        i = _find_key(lines, lo, hi, key, indent)
        if i is None:
            raise Bad("The shop's file has no line for this setting; change it by hand.")
        return _value_span(lines, i, key) + (_flow(value),)

    if setting in ("lead_window_days", "wait_after_shop_contact_days"):
        lo, hi = _section(lines, "lead_follow_up")
        return (file_key,) + scalar(lo + 1, hi, "window_days" if setting == "lead_window_days" else setting)
    if setting in ("slot_step_minutes", "list_service"):
        lo, hi = _section(lines, "booking")
        return (file_key,) + scalar(lo + 1, hi, setting)
    if setting in ("step_wait", "step_channel", "step_kind"):
        lo, hi = _section(lines, "steps")
        first, end = _item(lines, lo + 1, hi, "id", target)
        return (file_key,) + scalar(first + 1, end, {"step_wait": "wait", "step_channel": "channel", "step_kind": "kind"}[setting])
    if setting == "priority_days":
        lo, hi = _section(lines, "priority")
        rid, _, cond = target.partition(".")
        first, end = _item(lines, lo + 1, hi, "id", rid)
        return (file_key,) + scalar(first + 1, end, cond)
    if setting == "priority_tags":
        lo, hi = _section(lines, "priority")
        if target == WITHIN_BAND:
            i = _find_key(lines, lo + 1, hi, WITHIN_BAND)
            if i is None:
                raise Bad("The shop's file has no line for this setting; change it by hand.")
            return (file_key,) + scalar(i + 1, _block(lines, i, _indent(lines[i][1])), "value_tags")
        first, end = _item(lines, lo + 1, hi, "id", target)
        return (file_key,) + scalar(first + 1, end, "tags")
    if setting == "tag_rule":
        lo = _find_key(lines, 0, len(lines), "tags", indent=0)
        if lo is None:
            raise Bad("The shop has no tag list.")
        # The tag list is written with its items at the section's own indent, so the section ends at the
        # next top-level line that is not a list item.
        hi = next((i for i in range(lo + 1, len(lines)) if _is_content(lines[i][1]) and _indent(lines[i][1]) == 0
                   and not lines[i][1].startswith("-")), len(lines))
        first, end = _item(lines, lo + 1, hi, "key", target)
        pad = " " * (_indent(lines[first][1]) + 2)
        new = "" if value == "none" else f"{pad}rule: {value}\n"
        i = _find_key(lines, first + 1, end, "rule")
        if i is None:                                          # no line yet: the new one goes after the tag's last line
            at = lines[end][0] if end < len(lines) else len(text)
            if at == len(text) and text and not text.endswith("\n"):
                new = "\n" + new.rstrip("\n") if new else ""
            return file_key, at, at, new
        return file_key, lines[i][0], lines[i][0] + len(lines[i][1]), new
    if setting == "template_text":
        lo, hi = _section(lines, "templates")
        i = _find_key(lines, lo + 1, hi, target)
        if i is None:
            raise Bad("The shop's file has no text for this step; change it by hand.")
        end = _block(lines, i, _indent(lines[i][1]))
        stop = lines[end][0] if end < len(lines) else len(text)
        return file_key, lines[i][0], stop, f"{' ' * _indent(lines[i][1])}{target}: {json.dumps(value, ensure_ascii=False)}\n"
    raise Bad("That is not a setting that can be changed from here.")


# ── the checks on the file that would result ──
def _without(doc, setting, target):
    """The parsed file with the one value taken out: what must be the same before and after."""
    doc = copy.deepcopy(doc)
    try:
        if setting in ("lead_window_days", "wait_after_shop_contact_days"):
            doc["lead_follow_up"].pop("window_days" if setting == "lead_window_days" else setting, None)
        elif setting in ("slot_step_minutes", "list_service"):
            doc["booking"].pop(setting, None)
        elif setting in ("step_wait", "step_channel", "step_kind"):
            step = next(s for s in doc["steps"] if s.get("id") == target)
            step.pop({"step_wait": "wait", "step_channel": "channel", "step_kind": "kind"}[setting], None)
        elif setting == "priority_days":
            rid, _, cond = target.partition(".")
            next(r for band in ("high", "medium") for r in doc["priority"].get(band) or [] if r.get("id") == rid).pop(cond, None)
        elif setting == "priority_tags":
            if target == WITHIN_BAND:
                doc["priority"][WITHIN_BAND].pop("value_tags", None)
            else:
                next(r for band in ("high", "medium") for r in doc["priority"].get(band) or [] if r.get("id") == target).pop("tags", None)
        elif setting == "tag_rule":
            next(t for t in doc["tags"] if t.get("key") == target).pop("rule", None)
        elif setting == "template_text":
            doc["templates"].pop(target, None)
    except (KeyError, StopIteration, AttributeError, TypeError):
        raise Bad("The shop's file is not laid out as expected for this setting; change it by hand.")
    return doc


def _usable(shop: Shop, docs):
    """The loaders' own checks on the files as they would stand. Raises Bad with the loader's reason."""
    try:
        rules = docs["rules"][1]
        shop_content.parse(docs["playbook"][1], rules, docs["templates"][1])
        step = slots.booking_rules(rules)
        if shop_catalog.read(shop).service(step["list_service"]) is None:
            raise ValueError("booking.list_service is not in the catalog")
    except (ValueError, KeyError, TypeError) as err:
        raise Bad(f"The change would leave the shop's files unusable: {err}")


def edit(shop: Shop, setting, target, raw_value, docs=None) -> Edit:
    """The one edit a proposal stands for, checked and not written. Raises Bad with the reason.

    Refused: a setting that is not on the list; a target the files do not have; a value of the wrong
    type or outside its limits; a change after which the file differs anywhere but in that one value;
    a result the shop's own loaders would not accept."""
    if setting not in SETTINGS:
        raise Bad("That is not a setting that can be changed from here.")
    group, file_key, _, takes_target = SETTINGS[setting]
    target = str(target or "").strip() if takes_target else ""
    if takes_target and not target:
        raise Bad("This setting needs a target: which step, priority rule or tag.")
    docs = docs or read(shop)
    old = value_of(docs, setting, target)
    new = parse_value(shop, docs, setting, target, raw_value)
    if new == old:
        raise Bad(f"It is already set to {show(setting, old)}.")
    return _build(shop, docs, setting, target, old, new)


def restore(shop: Shop, setting, target, old_value, old_text, new_text) -> Edit:
    """The edit that undoes an applied change: the value goes back to `old_value`. Raises Bad when the
    setting no longer stands at the value that change gave it (someone changed it since). Where the
    file still holds exactly the text the change wrote, the text from before is put back as it was,
    comments included; the same checks as `edit` run on the result."""
    if setting not in SETTINGS:
        raise Bad("That is not a setting that can be changed from here.")
    docs = read(shop)
    now = value_of(docs, setting, target)
    file_key, start, end, written = _span(docs, setting, target, old_value)
    if docs[file_key][0][start:end] != new_text and now == old_value:
        raise Bad("This setting already stands at the value from before the change.")
    if setting == "tag_rule" and (now in TAG_RULES_LOCKED or old_value in TAG_RULES_LOCKED):
        raise Bad(LOCKED)
    return _build(shop, docs, setting, target, now, old_value, old_text if docs[file_key][0][start:end] == new_text else written)


def _build(shop: Shop, docs, setting, target, old, new, new_text=None) -> Edit:
    group, file_key = SETTINGS[setting][0], SETTINGS[setting][1]
    _, start, end, written = _span(docs, setting, target, new)
    new_text = written if new_text is None else new_text
    text = docs[file_key][0]
    out = Edit(setting, target, group, path_of(shop, file_key), text, start, end, new_text, old, new)
    try:
        after = yaml.safe_load(out.result) or {}
    except yaml.YAMLError:
        raise Bad("The change would leave the shop's file unreadable.")
    then = {**docs, file_key: (out.result, after)}
    try:
        landed = value_of(then, setting, target)
    except Bad:
        landed = None
    if landed != new or _without(after, setting, target) != _without(docs[file_key][1], setting, target):
        raise Bad("The change did not land on that one value; change it by hand.")
    _usable(shop, then)
    return out


# ── words ──
def show(setting, value) -> str:
    """A value as the page and the ledger show it."""
    if setting in ("lead_window_days", "wait_after_shop_contact_days", "priority_days"):
        return f"{value} day" + ("" if value == 1 else "s")
    if setting == "slot_step_minutes":
        return f"{value} minutes"
    if setting == "step_wait":
        (unit, n), = value.items()
        return f"{n} {unit[:-1] if n == 1 else unit}"
    if setting == "priority_tags":
        return ", ".join(value) or "none"
    return str(value)


def title(docs, setting, target="") -> str:
    """The setting in words, with its target's label: "Wait before a step: Day 7 text"."""
    label = SETTINGS[setting][2]
    if not target:
        return label
    if setting in ("step_wait", "step_channel", "step_kind", "template_text"):
        name = (_steps(docs).get(target) or {}).get("label") or target
    elif setting == "tag_rule":
        name = (_tags(docs).get(target) or {}).get("label") or target
    else:
        name = target
    return f"{label}: {name}"


def summary(docs, setting, target, old, new) -> str:
    if setting == "template_text":
        return f"{title(docs, setting, target)}: new wording"
    return f"{title(docs, setting, target)}: {show(setting, old)} → {show(setting, new)}"


def describe(shop: Shop) -> str:
    """The list for the Ask call: every setting with its value now and the form of a new one. Read only."""
    try:
        docs = read(shop)
    except Bad as err:
        return f"No setting can be changed from here now: {err}"
    steps, tags, rules = _steps(docs), _tags(docs), _priority_rules(docs)
    now = lambda s, t="": show(s, value_of(docs, s, t))
    later = [k for k in steps if value_of(docs, "step_kind", k) in STEP_KINDS_OPEN]
    day_targets = [f"{r}.{c}" for r, raw in rules.items() for c in PRIORITY_DAYS if c in raw]
    tag_targets = [r for r, raw in rules.items() if "tags" in raw] + [WITHIN_BAND]
    open_tags = [k for k, t in tags.items() if (t.get("rule") or "none") not in TAG_RULES_LOCKED]
    lines = [
        "The only settings a proposal can change. Name one in `setting`, its `target` when it has one, and the new `value` "
        "in the form shown. Anything else cannot be changed from this panel.",
        "",
        "Applied as soon as the owner accepts:",
        f"- lead_window_days (no target): whole days. Now {now('lead_window_days')}. One month is 30 days, two months 60 days, "
        "three months 90 days, six months 180 days.",
        f"- wait_after_shop_contact_days (no target): whole days; none = no wait. Now {now('wait_after_shop_contact_days')}.",
        "- step_wait, target a step id: the wait before that step, written \"N minutes\", \"N hours\" or \"N days\". Now: "
        + "; ".join(f"{k} {now('step_wait', k)} after {steps[k].get('after')}" for k in steps) + ".",
        "- step_channel, target a step id: call, text or email. Now: " + "; ".join(f"{k} {now('step_channel', k)}" for k in steps) + ".",
        "- priority_days, target \"rule id.condition\": whole days. Now: " + "; ".join(f"{t} {now('priority_days', t)}" for t in day_targets) + ".",
        "- priority_tags, target a rule id or within_band: tag keys from the tag list, separated by commas. Now: "
        + "; ".join(f"{t}: {now('priority_tags', t)}" for t in tag_targets) + ".",
        f"- slot_step_minutes (no target): minutes between offered start times. Now {now('slot_step_minutes')}.",
        f"- list_service (no target): a service key of the catalog. Now {now('list_service')}.",
        "",
        "Applied after the owner accepts and then confirms on a second screen:",
        "- step_kind, target a step id: nudge or check_in (a first contact cannot change). Now: "
        + ("; ".join(f"{k} {now('step_kind', k)}" for k in later) or "no later step") + ".",
        "- tag_rule, target a tag key: none, no_nudge or prefer_slots (prefer_slots only for a tag that records times). Now: "
        + ("; ".join(f"{k} {now('tag_rule', k)}" for k in open_tags) or "no tag list") + ".",
        f"- template_text, target a step id: the placeholder text of that step, at most {MAX_TEMPLATE} characters, with only the "
        "placeholders " + ", ".join("{" + p + "}" for p in shop_content.PLACEHOLDERS) + ".",
        "",
        "Not a setting yet, so it cannot be proposed: how many steps the playbook has (adding or removing a step); who is "
        "skipped beyond the fixed skip list (for example leads who got a mass text that day).",
        "Fixed in code, never changed from here (`kind` \"locked\"): consent and opt-out checks; the sending hours, the "
        "frequency caps and every other guardrail; angry customers and complaints going to the owner; unhappy replies being "
        "held; a tag alone never suppressing a lead (the rules hand_off, confirm_stop and quote_price of a tag); what goes "
        "to the model; real sending; writing to MoeGo; the API key.",
    ]
    return "\n".join(lines)
