"""The page's editor for the simulator's customers: reads and saves shops/<shop>/attitudes.yaml.

`view` is what the page shows; `save` is the one write (POST /api/simulation/customers in core/serve.py).
`save` changes that one file and nothing else: no ledger row, no other shop file, no model call. A change
applies to the next simulation run; a conversation already in the ledger keeps the customer it was dealt.

One request does one thing: change the two settings, save one customer (new, or in place of an existing
one), or remove one customer. Every field is checked here (known fields only, types, ranges, lengths).
The text of a customer goes to the model as part of the simulator's request, so a save that holds a phone
number or an email address is refused with the patterns of the outgoing check (core/outgoing.py).

The file stays readable by hand. Only the lines of what changed are rewritten: the header comment, the
section comments and every other customer's lines stay as written. A changed customer's own lines are
written again in a fixed field order (a comment inside that customer's lines is lost). The new text is
loaded with the simulator's own loader before it replaces the file; a text the simulator could not use
is never written.
"""
import re
import textwrap
import threading

import yaml

from core import outgoing, simulator, tags as shop_tags
from core.shop import Shop
from core.state import mask

TEXTS = ("background", "wants", "situation", "how_they_reply")
FIELDS = ("key", "label", "reply", "weight", "books", "picks_up_call", "reply_minutes", "quiet_after",
          "first_message", *TEXTS, "reaches")
REACHES = ("tags", "status", "complaint")
MAX_KINDS = 60
MAX_LABEL = 60
MAX_TEXT = 600
MAX_FIRST = 300
MAX_WEIGHT = 100
MAX_LEADS = 200
MAX_MINUTES = 10080         # a week
MAX_QUIET = 20
MAX_TAGS = 10
PLACEHOLDERS = ("groomer", "pet_name")      # the only words a text may hold in braces
_KEY = re.compile(r"[a-z][a-z0-9_]{1,39}")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_LOCK = threading.Lock()    # one save at a time


class Bad(Exception):
    """The save is refused; nothing was written. The message is for the user."""


# ── reading ──
def _one_line(value) -> str:
    return " ".join(str(value if value is not None else "").split())


def tidy(raw: dict) -> dict:
    """One customer of the file with every field of the page and its default, as the simulator reads it."""
    reaches = raw.get("reaches") if isinstance(raw.get("reaches"), dict) else {}
    weight = simulator._weight(raw)
    return {
        "key": str(raw.get("key") or ""), "label": _one_line(raw.get("label") or raw.get("key")),
        "reply": bool(raw.get("reply", True)), "weight": int(weight) if weight == int(weight) else weight,
        "books": bool(raw.get("books", False)), "picks_up_call": bool(raw.get("picks_up_call", True)),
        "reply_minutes": _whole(raw.get("reply_minutes"), 5), "quiet_after": _whole(raw.get("quiet_after"), 0),
        "first_message": _one_line(raw.get("first_message")),
        **{k: _one_line(raw.get(k)) for k in TEXTS},
        "reaches": {"tags": [str(t) for t in reaches.get("tags") or []], "status": str(reaches.get("status") or ""),
                    "complaint": reaches.get("complaint") is True},
    }


def _whole(value, default):
    try:
        return int(value) if value is not None and not isinstance(value, bool) else default
    except (TypeError, ValueError):
        return default


def _by_hand(raw: dict) -> bool:
    """A customer with a field this editor does not know (an older file's `brief`, `count`, `says`): the page
    shows it and can remove it, but does not save it, because a save would drop that field."""
    return bool(set(raw) - set(FIELDS))


def _lists(shop: Shop):
    listed = shop_tags.load_list(shop) or {}
    return ([{"key": t["key"], "label": t.get("label") or t["key"]} for t in listed.get("tags") or []],
            [{"key": s["key"], "label": s.get("label") or s["key"]} for s in listed.get("statuses") or []])


def view(shop: Shop) -> dict:
    """What the page shows: the two settings, every customer, and the tags and statuses a customer may be
    marked to show. All of it is made-up text from the shop's file; it is masked like every text of the page."""
    doc = _load(shop)[1]
    where = f"shops/{shop.slug}/{simulator.FILE_NAME}"
    customers = []
    for raw in simulator.attitudes_of(doc, where):
        one = tidy(raw)
        for k in ("label", "first_message", *TEXTS):
            one[k] = mask(one[k])
        one["by_hand"] = _by_hand(raw)
        customers.append(one)
    tag_list, statuses = _lists(shop)
    return {"file": where, "settings": simulator.settings_of(doc, where), "customers": customers,
            "tags": tag_list, "statuses": statuses,
            "limits": {"kinds": MAX_KINDS, "label": MAX_LABEL, "text": MAX_TEXT, "first_message": MAX_FIRST,
                       "weight": MAX_WEIGHT, "leads": MAX_LEADS, "reply_minutes": MAX_MINUTES, "quiet_after": MAX_QUIET}}


def _load(shop: Shop):
    path = shop.folder / simulator.FILE_NAME
    if not path.is_file():
        raise Bad(f"shops/{shop.slug}/{simulator.FILE_NAME} is missing")
    text = path.read_text()
    try:
        doc = yaml.safe_load(text) or {}
    except yaml.YAMLError:
        raise Bad(f"shops/{shop.slug}/{simulator.FILE_NAME} cannot be read as it stands; fix it by hand first")
    if not isinstance(doc, dict):
        raise Bad(f"shops/{shop.slug}/{simulator.FILE_NAME} cannot be read as it stands; fix it by hand first")
    return text, doc


# ── checking what the page sent ──
def _text(value, name, limit, needed=False) -> str:
    if not isinstance(value, str):
        raise Bad(f"{name} must be text")
    out = _one_line(value)
    if _CONTROL.search(out):
        raise Bad(f"{name} holds a character that cannot be saved")
    if len(out) > limit:
        raise Bad(f"{name} is too long: at most {limit} characters")
    if needed and not out:
        raise Bad(f"{name} is empty")
    rest = out
    for word in PLACEHOLDERS:
        rest = rest.replace("{" + word + "}", "")
    if "{" in rest or "}" in rest:
        raise Bad(f"{name}: the only words allowed in braces are " + " and ".join("{" + w + "}" for w in PLACEHOLDERS))
    return out


def _flag(value, name) -> bool:
    if type(value) is not bool:
        raise Bad(f"{name} must be yes or no")
    return value


def _int(value, name, low, high) -> int:
    if type(value) is not int or not low <= value <= high:
        raise Bad(f"{name} must be a whole number from {low} to {high}")
    return value


def clean(raw, shop: Shop) -> dict:
    """One customer as the page sent it → the fields to write. Raises Bad with the reason."""
    if not isinstance(raw, dict):
        raise Bad("Send the customer as an object")
    unknown = sorted(set(raw) - set(FIELDS))
    if unknown:
        raise Bad(f"Unknown field(s): {', '.join(map(str, unknown))[:120]}")
    missing = [k for k in FIELDS if k not in raw]
    if missing:
        raise Bad(f"Missing field(s): {', '.join(missing)}")
    if not isinstance(raw["key"], str) or not _KEY.fullmatch(raw["key"]):
        raise Bad("The key must be 2 to 40 characters: lower-case letters, digits and _, starting with a letter")
    out = {"key": raw["key"], "label": _text(raw["label"], "The name", MAX_LABEL, needed=True),
           "reply": _flag(raw["reply"], "Replies"), "books": _flag(raw["books"], "Means to book"),
           "picks_up_call": _flag(raw["picks_up_call"], "Picks up a call"),
           "reply_minutes": _int(raw["reply_minutes"], "Minutes to reply", 0, MAX_MINUTES),
           "quiet_after": _int(raw["quiet_after"], "Goes quiet after", 0, MAX_QUIET),
           "first_message": _text(raw["first_message"], "The first message", MAX_FIRST)}
    weight = raw["weight"]
    if type(weight) not in (int, float) or weight != weight or not 0 <= weight <= MAX_WEIGHT:
        raise Bad(f"The weight must be a number from 0 to {MAX_WEIGHT}")
    out["weight"] = int(weight) if weight == int(weight) else round(float(weight), 2)
    names = {"background": "Background", "wants": "What they want", "situation": "Their situation", "how_they_reply": "How they reply"}
    for k in TEXTS:
        out[k] = _text(raw[k], names[k], MAX_TEXT)
    if not any(out[k] for k in TEXTS):
        raise Bad("Describe the customer: fill in at least one of background, what they want, their situation, how they reply")
    if out["books"] and not out["reply"]:
        raise Bad("A customer who never replies cannot mean to book")
    reaches = raw["reaches"]
    if not isinstance(reaches, dict) or set(reaches) - set(REACHES) or set(REACHES) - set(reaches):
        raise Bad("`reaches` takes tags, status and complaint")
    tag_list, statuses = _lists(shop)
    known = {t["key"] for t in tag_list}
    tags = reaches["tags"]
    if not isinstance(tags, list) or len(tags) > MAX_TAGS or any(not isinstance(t, str) for t in tags) or len(set(tags)) != len(tags):
        raise Bad(f"The tags must be a list of at most {MAX_TAGS} different tag keys")
    if set(tags) - known:
        raise Bad("A tag is not on the shop's tag list")
    if not isinstance(reaches["status"], str) or reaches["status"] not in {""} | {s["key"] for s in statuses}:
        raise Bad("The status is not one of the shop's statuses")
    out["reaches"] = {"tags": list(tags), "status": reaches["status"], "complaint": _flag(reaches["complaint"], "Complaint")}
    return out


def _settings(raw) -> dict:
    if not isinstance(raw, dict) or not raw or set(raw) - {"leads", "reply_share"}:
        raise Bad("Settings take `leads` and `reply_share`")
    out = {}
    if "leads" in raw:
        out["leads"] = _int(raw["leads"], "The number of simulated leads", 1, MAX_LEADS)
    if "reply_share" in raw:
        share = raw["reply_share"]
        if type(share) not in (int, float) or share != share or not 0 <= share <= 1:
            raise Bad("The reply share must be a number from 0 to 1")
        out["reply_share"] = round(float(share), 2)
    return out


# ── writing the text ──
def _scalar(text: str) -> str:
    """A text as one YAML value on one line: plain when YAML reads it back unchanged, else quoted."""
    out = yaml.safe_dump(text, width=10 ** 6, allow_unicode=True).strip()
    if out.endswith("\n..."):
        out = out[:-4].strip()
    try:
        if "\n" not in out and yaml.safe_load(out) == text:
            return out
    except yaml.YAMLError:
        pass
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _field(pad: str, name: str, text: str) -> str:
    """`name: text`, folded over several lines when it is long and YAML can hold it plainly."""
    if len(text) > 96 and _scalar(text) == text:
        lines = textwrap.wrap(text, 100, break_long_words=False, break_on_hyphens=False)
        folded = f"{pad}{name}: >\n" + "".join(f"{pad}  {line}\n" for line in lines)
        try:
            if _one_line(yaml.safe_load(folded)[name]) == text:
                return folded
        except (yaml.YAMLError, TypeError, KeyError):
            pass
    return f"{pad}{name}: {_scalar(text)}\n"


def _block(one: dict, indent: str) -> str:
    """One customer as the file's lines, in the file's field order."""
    pad = indent + "  "
    out = f"{indent}- key: {one['key']}\n" + f"{pad}label: {_scalar(one['label'])}\n"
    if not one["reply"]:
        out += f"{pad}reply: false\n"
    out += f"{pad}weight: {one['weight']}\n"
    if one["books"]:
        out += f"{pad}books: true\n"
    out += (f"{pad}picks_up_call: {'true' if one['picks_up_call'] else 'false'}\n"
            f"{pad}reply_minutes: {one['reply_minutes']}\n{pad}quiet_after: {one['quiet_after']}\n")
    if one["first_message"]:
        out += f"{pad}first_message: {_scalar(one['first_message'])}\n"
    for k in TEXTS:
        if one[k]:
            out += _field(pad, k, one[k])
    r = one["reaches"]
    out += (pad + "reaches: {tags: [" + ", ".join(r["tags"]) + "], status: " + (r["status"] or '""')
            + (", complaint: true" if r["complaint"] else "") + "}\n")
    return out


def _split(text: str, attitudes: list):
    """The file as (head, indent, blocks, tail): head ends with the `attitudes:` line, a block is
    [comment and blank lines before a customer, that customer's lines]. None when the file is not laid
    out as one customer per `- ` item under `attitudes:`, or a block does not read back as its customer."""
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    at = next((i for i, line in enumerate(lines) if re.fullmatch(r"attitudes:[ \t]*(#.*)?\n", line)), None)
    if at is None:
        return None
    end = next((i for i in range(at + 1, len(lines)) if re.match(r"[^\s#-]", lines[i])), len(lines))
    body = lines[at + 1:end]
    first = next((line for line in body if line.strip() and not line.lstrip().startswith("#")), "")
    found = re.match(r"([ \t]*)- ", first)
    if not found:
        return None
    indent = found.group(1)
    blocks, lead = [], []
    for line in body:
        if line.startswith(indent + "- "):
            blocks.append([lead, [line]])
            lead = []
        elif not line.strip() or (line.lstrip().startswith("#") and len(line) - len(line.lstrip()) <= len(indent)):
            lead.append(line)
        elif not blocks:
            return None
        else:
            blocks[-1][1].extend(lead + [line])
            lead = []
    if len(blocks) != len(attitudes):
        return None
    try:
        if any(yaml.safe_load("x:\n" + "".join(b[1]))["x"] != [a] for b, a in zip(blocks, attitudes)):
            return None
    except (yaml.YAMLError, TypeError, KeyError):
        return None
    return "".join(lines[:at + 1]), indent, [["".join(b[0]), "".join(b[1])] for b in blocks], "".join(lead) + "".join(lines[end:])


def _head_with(head: str, changes: dict) -> str:
    """The part above the customers with the changed settings in it. A setting's own line keeps its place;
    the comment on that line goes, because it spoke about the old value."""
    if not changes:
        return head
    section = re.search(r"(?m)^settings:[ \t]*(?:#.*)?\n((?:[ \t]+\S.*\n|[ \t]*#.*\n|[ \t]*\n)*)", head)
    if not section:
        cut = head.rindex("attitudes:")
        return head[:cut] + "settings:\n" + "".join(f"  {k}: {v:g}\n" for k, v in changes.items()) + head[cut:]
    body = section.group(1)
    for key, value in changes.items():
        body, done = re.subn(rf"(?m)^([ \t]+{key}:[ \t]*)[^\s#]+.*$", rf"\g<1>{value:g}", body, count=1)
        if not done:
            body = f"  {key}: {value:g}\n" + body
    return head[:section.start(1)] + body + head[section.end(1):]


def _rebuilt(text: str, settings: dict, attitudes: list) -> str:
    """The whole file written again: the comment lines on top are kept, every other comment is lost. Used
    only when the file is not laid out the way `_split` reads it."""
    top = []
    for line in text.splitlines(keepends=True):
        if line.strip() and not line.startswith("#"):
            break
        top.append(line if line.endswith("\n") else line + "\n")
    return ("".join(top) + f"settings:\n  leads: {settings['leads']}\n  reply_share: {settings['reply_share']:g}\n"
            + "attitudes:\n" + "".join(_block(tidy(a), "  ") for a in attitudes))


def _usable(text: str, settings: dict, attitudes: list, touched) -> bool:
    """Does this text hold exactly what the save asked for, and could the simulator run from it? The
    simulator's own loader reads it; the customers the save did not touch must read back unchanged."""
    try:
        doc = yaml.safe_load(text)
        got = simulator.attitudes_of(doc)
        if simulator.settings_of(doc) != settings or len(got) != len(attitudes):
            return False
        for i, (a, b) in enumerate(zip(got, attitudes)):
            if (tidy(a) != tidy(b)) if i == touched else (a != b):
                return False
        return len(simulator.deck(got, settings["leads"], settings["reply_share"])) == settings["leads"]
    except (SystemExit, yaml.YAMLError, TypeError, ValueError, AttributeError):
        return False


def save(shop: Shop, body) -> dict:
    """The one write. body is exactly one of
        {"settings": {"leads": N, "reply_share": X}}        either value or both
        {"customer": {...every field...}, "replaces": key}   `replaces` left out or null = a new customer
        {"remove": key}
    Returns `view(shop)` after the save. Raises Bad, with nothing written, for anything else."""
    if not isinstance(body, dict) or len(set(body) & {"settings", "customer", "remove"}) != 1 or set(body) - {"settings", "customer", "remove", "replaces"}:
        raise Bad("Send one of `settings`, `customer` (with `replaces` for an existing one) or `remove`")
    if "replaces" in body and "customer" not in body:
        raise Bad("`replaces` goes with `customer`")
    with _LOCK:
        text, doc = _load(shop)
        try:
            attitudes = list(simulator.attitudes_of(doc))
            settings = simulator.settings_of(doc)
        except SystemExit:
            raise Bad(f"shops/{shop.slug}/{simulator.FILE_NAME} is not usable as it stands; fix it by hand first")
        keys = [str(a["key"]) for a in attitudes]
        new_settings, touched, new = {}, None, list(attitudes)

        def where(key):
            if not isinstance(key, str) or key not in keys:
                raise Bad("There is no such customer in the file")
            return keys.index(key)

        if "settings" in body:
            asked = _settings(body["settings"])
            new_settings = {k: v for k, v in asked.items() if settings[k] != v}     # an unchanged value keeps its line as written
        elif "remove" in body:
            del new[where(body["remove"])]
            if not new:
                raise Bad("At least one customer must be left")
        else:
            one = clean(body["customer"], shop)
            if body.get("replaces") is None:
                if len(new) >= MAX_KINDS:
                    raise Bad(f"At most {MAX_KINDS} customers")
                touched = len(new)
                new.append(one)
            else:
                touched = where(body["replaces"])
                if _by_hand(new[touched]):
                    raise Bad("This customer has fields this page does not know; change it in the file by hand")
                new[touched] = one
            if [str(a["key"]) for a in new].count(one["key"]) != 1:
                raise Bad("Another customer already has this key")
        target = {**settings, **new_settings}
        for group, name in ((True, "who reply"), (False, "who never reply")):
            members = [a for a in new if bool(a.get("reply", True)) is group]
            if members and not any(simulator._weight(a) > 0 for a in members):
                raise Bad(f"Every customer {name} has weight 0: give at least one a weight above 0, or remove them")
        found = outgoing.problems({"messages": [tidy(a) for a in new]})
        if found:       # which kind, never the text itself
            raise Bad("Not saved: the text holds " + " and ".join(outgoing.REASONS[r] for r in found)
                      + ". This text goes to the model, so it may hold neither")

        parts = _split(text, attitudes)
        candidates = []
        if parts:
            head, indent, blocks, tail = parts
            if "remove" in body:
                at = where(body["remove"])
                gone = blocks.pop(at)
                if at < len(blocks):
                    blocks[at][0] = gone[0] + blocks[at][0]      # a section comment stays with the customers under it
            elif touched is not None and touched < len(blocks):
                blocks[touched][1] = _block(new[touched], indent)
            elif touched is not None:
                blocks.append(["", _block(new[touched], indent)])
            candidates.append(_head_with(head, new_settings) + "".join(lead + block for lead, block in blocks) + tail)
        if not any(_by_hand(a) for a in new):
            candidates.append(_rebuilt(text, target, new))
        good = next((c for c in candidates if _usable(c, target, new, touched)), None)
        if good is None:
            raise Bad("Not saved: the file could not be written so that the simulator can load it. Change it by hand")
        path = shop.folder / simulator.FILE_NAME
        tmp = path.with_suffix(".yaml.tmp")
        tmp.write_text(good)
        tmp.replace(path)
    return view(shop)
