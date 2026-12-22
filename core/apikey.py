"""The user's Anthropic API key: one local file, data/<shop>/api-key (plan 1.10, 1.11; piece 5).

The user pastes the key in the page's Settings. Rules kept here:
- The key is stored in that file only: owner-only permissions (0600), under data/, which git ignores.
  It is never written to state.json, the ledger, a log, the page's HTML or any other file.
- It is never sent back to the page and never printed. `status` gives only "a key is set" and its
  last four characters.
- No environment variable is read: the only key this project uses is the one the user saved.
"""
import os
import re
from pathlib import Path

from core.shop import Shop

FILE_NAME = "api-key"
# An Anthropic API key as the Console issues it. An admin key (sk-ant-admin...) manages an
# organisation and cannot call the Messages API: refused, so it is never stored here.
_KEY = re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,300}")


class BadKey(ValueError):
    """The text is not an API key this project can use. The message never repeats the text."""


def key_path(shop: Shop) -> Path:
    return shop.snapshot_path.parent / FILE_NAME


def save(shop: Shop, key) -> dict:
    key = (key or "").strip() if isinstance(key, str) else ""
    if not _KEY.fullmatch(key):
        raise BadKey("That does not look like an Anthropic API key (it starts with sk-ant-)")
    if key.startswith("sk-ant-admin"):
        raise BadKey("That is an admin key. Use a normal API key from the Console's API keys page")
    path = key_path(shop)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(FILE_NAME + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(key)
    os.chmod(tmp, 0o600)             # the mode above is ignored when the file already existed
    os.replace(tmp, path)
    return status(shop)


def load(shop: Shop):
    """The key, or None. Only core/model.py calls this."""
    try:
        key = key_path(shop).read_text().strip()
    except FileNotFoundError:
        return None
    return key or None


def remove(shop: Shop) -> dict:
    try:
        os.remove(key_path(shop))
    except FileNotFoundError:
        pass
    return status(shop)


def status(shop: Shop) -> dict:
    """What the page may know: whether a key is set, and its last four characters."""
    key = load(shop)
    return {"set": key is not None, "last4": key[-4:] if key else ""}
