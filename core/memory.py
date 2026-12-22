"""The shop's memory: what the user told the agent while approving drafts (plan 1.3 step 4, 1.11).

One file, shops/<shop>/memory/feedback.jsonl, one JSON object per line, oldest first:

    {"id": "f-1766425376-12", "at": "2026-12-22 17:42:56", "kind": "edit" | "reject" | "comment",
     "step": "day7_text", "channel": "text",
     "note": "the user's reason or comment ('' for an edit)",
     "before": "the draft the user saw", "after": "the user's text (edits only, else '')"}

The folder is tracked by git, so an entry holds no customer data: no lead id, and `scrub` puts
placeholders in place of the lead's names and masks phones and emails before anything is written.
`before` and `after` keep the message placeholders ({owner_first_name}, {pet_name}, ...).

The model calls of piece 5 load it through `load(shop)` (or `as_text(shop)` for a prompt); the
Memory page shows the same entries through state.json. Nothing here calls a model.
"""
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from core.shop import Shop

KINDS = ("edit", "reject", "comment")
FILE_NAME = "feedback.jsonl"
MAX_NOTE = 500             # characters of a reason or a comment
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<!\w)\+?\(?\d(?:[\s().-]{0,2}\d){9,14}(?!\w)")


def memory_path(shop: Shop) -> Path:
    return shop.folder / "memory" / FILE_NAME


def scrub(text, names=None) -> str:
    """Text fit for a file git tracks. names = pairs (placeholder, the lead's value), e.g.
    [("{owner_first_name}", "Ada"), ("[name]", "Lastname")]; each value is replaced by its placeholder."""
    text = " ".join((text or "").split())
    text = _PHONE.sub("[phone]", _EMAIL.sub("[email]", text))      # first, so a name inside an address goes with it
    for placeholder, value in (names or ()):
        value = (value or "").strip()
        if len(value) >= 2:
            text = re.sub(rf"(?<!\w){re.escape(value)}(?!\w)", lambda _m, p=placeholder: p, text, flags=re.IGNORECASE)
    return text


def load(shop: Shop) -> list:
    """Every entry, oldest first. A missing file is an empty memory; a broken line is skipped."""
    path = memory_path(shop)
    if not path.is_file():
        return []
    out = []
    for line in path.read_text().splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and entry.get("kind") in KINDS:
            out.append(entry)
    return out


def add(shop: Shop, kind, step, channel, note="", before="", after="", names=None, message_id=None, at=None) -> dict:
    """Append one entry and return it. Everything is scrubbed here, whatever the caller did."""
    if kind not in KINDS:
        raise ValueError(f"memory kind must be one of {KINDS}")
    when = datetime.now(timezone.utc) if at is None else datetime.fromtimestamp(at, timezone.utc)
    entry = {
        "id": f"f-{int(when.timestamp())}-{message_id if message_id is not None else 0}",
        "at": when.strftime("%Y-%m-%d %H:%M:%S"),
        "kind": kind, "step": step, "channel": channel,
        "note": scrub(note, names)[:MAX_NOTE],
        "before": scrub(before, names), "after": scrub(after, names),
    }
    path = memory_path(shop)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def remove(shop: Shop, ids) -> int:
    """Delete entries by id (used to clean up after a manual test). Returns how many were removed."""
    ids, entries = set(ids), load(shop)
    keep = [e for e in entries if e["id"] not in ids]
    path = memory_path(shop)
    if not keep:
        if path.exists():
            os.remove(path)
    elif len(keep) != len(entries):
        path.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in keep))
    return len(entries) - len(keep)


def as_text(shop: Shop, limit=40) -> str:
    """The newest entries as plain lines for a prompt (piece 5). Empty string when there are none."""
    lines = []
    for e in load(shop)[-limit:]:
        where = f"[{e['step']}, {e['channel']}]"
        if e["kind"] == "edit":
            lines.append(f"- {where} The owner edited a draft. Before: \"{e['before']}\" After: \"{e['after']}\"")
        elif e["kind"] == "reject":
            lines.append(f"- {where} The owner rejected a draft: \"{e['note']}\" The draft was: \"{e['before']}\"")
        else:
            lines.append(f"- {where} The owner asked for a rewrite: \"{e['note']}\" The draft was: \"{e['before']}\"")
    return "\n".join(lines)
