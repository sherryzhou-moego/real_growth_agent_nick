"""Approve, then the simulated conversation runs by itself (the user's decision, 2026-12-23).

When the user approves a waiting draft in the page, the server calls `start`: the approved message is
delivered to that lead's simulated customer and the lead's conversation runs until it ends or stops for
the user. It is exactly the page's button "Deliver to the simulated customer", pressed by the server:

    start(shop, cid)   →  a background thread  →  chat.advance(shop, cid)  →  simulator.play

Rules kept here:
- No conversation logic of its own. The delivery, the replies, every guardrail and every stop are
  chat.advance and simulator.play. Nothing is approved here: `play` runs without auto-approve, so the next
  timed message and a held reply wait for the user as always. Every row it causes is `simulated`.
- One conversation at a time (`_work` is one thread with a list of waiting leads). Two conversations at
  once could book the same open time, and each writes state.json after every message.
- One run per lead. An approval for a lead that is waiting or running is remembered (`again`) and that
  lead is played once more when its run is over.
- A reset waits for nothing and removes nothing under a run: `reset` refuses while a lead is waiting or
  running, and holds this module's lock while it resets, so no run starts in the middle.
- The switch is the user's and is local: data/<shop>/page-settings.json, never in git. On when the file
  is missing. Off = the manual button only.
- A run's state lives in memory only (`_RUNS`): it is for the page, not a record. Counts and lead ids
  only; no text of a message, no name.
- The command line does not come through here.
"""
import json
import os
import threading
from contextlib import contextmanager

from core import chat
from core.shop import Shop

FILE = "page-settings.json"          # in data/<shop>/: local, covered by .gitignore
ACTIVE = ("queued", "running")
_LOCK = threading.RLock()
_RUNS = {}                           # (shop folder, customer id) -> {"state", "why", "message", "result", "outcome", "again"}
_WAITING = []                        # [(shop, customer id)] in the order they were approved
_WORKER = None

MESSAGES = {
    "no_key": "Approved, not delivered: no API key is saved. Add one on the Memory page, then press "
              "“Deliver to the simulated customer”.",
    "no_simulator": "Approved. No simulated customer plays this lead, so nothing was delivered.",
    "paused": "Approved, not delivered: you are typing as this customer. Hand the lead back to the simulator to go on.",
    "busy": "Approved. The agent was already working on this lead, so the conversation was not started again.",
    "not_found": "Approved. This lead is not in the task any more, so nothing was delivered.",
    "error": "Approved, but the simulated conversation stopped on an error. The message stays approved: "
             "press “Deliver to the simulated customer” to try again.",
}
SKIPPED = ("no_simulator", "paused", "busy", "not_found")      # nothing went wrong: there was nothing to run


class Busy(Exception):
    """A reset was asked for while a conversation is waiting or running."""


# ── the switch ──
def _path(shop: Shop):
    return shop.snapshot_path.parent / FILE


def enabled(shop: Shop) -> bool:
    try:
        return json.loads(_path(shop).read_text()).get("run_on_approve", True) is not False
    except (OSError, ValueError, AttributeError):
        return True


def set_enabled(shop: Shop, on: bool) -> bool:
    """Save the switch. Runs that already wait or run are not stopped."""
    path = _path(shop)
    try:
        doc = json.loads(path.read_text())
        doc = doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        doc = {}
    doc["run_on_approve"] = bool(on)
    tmp = path.with_name(f"{FILE}.{os.getpid()}.{threading.get_ident()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(doc, fh, indent=1)
    os.replace(tmp, path)
    return doc["run_on_approve"]


# ── runs ──
def _key(shop: Shop, cid):
    return (str(shop.folder), int(cid))


def _public(run) -> dict:
    return {k: run.get(k, "") for k in ("state", "why", "message", "result", "outcome")}


def view(shop: Shop) -> dict:
    """What the page reads: the switch, and how each lead's run stands. Lead ids and fixed words only."""
    with _LOCK:
        runs = {f"c{cid}": _public(run) for (folder, cid), run in _RUNS.items() if folder == str(shop.folder)}
    return {"on": enabled(shop), "runs": runs, "active": sum(1 for r in runs.values() if r["state"] in ACTIVE)}


def forget(shop: Shop, cid):
    """The user moved this lead on by hand: what the last run said about it is out of date."""
    with _LOCK:
        run = _RUNS.get(_key(shop, cid))
        if run and run["state"] not in ACTIVE:
            del _RUNS[_key(shop, cid)]


def start(shop: Shop, cid) -> dict:
    """Called by the server right after an approval went through. Returns at once."""
    global _WORKER
    if not enabled(shop):
        return {"state": "off", "why": "", "message": "", "result": "", "outcome": ""}
    with _LOCK:                                    # a reset holds this lock: the run starts after it
        key = _key(shop, cid)
        run = _RUNS.get(key)
        if run and run["state"] in ACTIVE:
            run["again"] = True                    # one run per lead; it is played once more when this one is over
            return _public(run)
        if not chat.apikey.status(shop)["set"]:    # said at once, not after the leads in front
            _RUNS[key] = {"state": "failed", "why": "no_key", "message": MESSAGES["no_key"]}
            return _public(_RUNS[key])
        _RUNS[key] = {"state": "queued"}
        _WAITING.append((shop, int(cid)))
        if _WORKER is None:
            _WORKER = threading.Thread(target=_work, name="autorun", daemon=True)
            _WORKER.start()
        return _public(_RUNS[key])


def _one(shop: Shop, cid) -> dict:
    """One lead through chat.advance. Never raises: what went wrong becomes the run's state."""
    try:
        out = chat.advance(shop, cid)
    except chat.Refused as err:
        if err.why in SKIPPED:
            return {"state": "skipped", "why": err.why, "message": MESSAGES[err.why]}
        if err.why == "no_key":
            return {"state": "failed", "why": "no_key", "message": MESSAGES["no_key"]}
        # chat's own words for a model that could not be used; they hold no lead data
        return {"state": "failed", "why": err.why, "message": "Approved, but the simulated conversation stopped: "
                f"{err.message} The message stays approved: press “Deliver to the simulated customer” to try again."}
    except BaseException as err:                   # noqa: BLE001  a thread must not die silently; the type only, no text
        return {"state": "failed", "why": "error", "message": f"{MESSAGES['error']} ({type(err).__name__})"}
    return {"state": "done", "why": "", "message": "", "result": out.get("result") or "", "outcome": out.get("outcome") or ""}


def _work():
    global _WORKER
    while True:
        with _LOCK:
            if not _WAITING:
                _WORKER = None
                return
            shop, cid = _WAITING.pop(0)
            run = _RUNS.get(_key(shop, cid))
            if run is None:
                continue
            run["state"] = "running"
        outcome = _one(shop, cid)
        with _LOCK:
            if run.pop("again", False) and outcome["state"] == "done":
                run["state"] = "queued"            # approved again meanwhile: once more, behind the others
                _WAITING.append((shop, cid))
            else:
                run.clear()
                run.update(outcome)


def wait(timeout=30.0) -> bool:
    """For tests: True when nothing waits or runs any more."""
    import time
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        with _LOCK:
            if _WORKER is None and not _WAITING:
                return True
        time.sleep(0.01)
    return False


@contextmanager
def reset(shop: Shop):
    """Around a reset from the page. Refused (Busy) while a conversation waits or runs, automatic or
    started by hand; while the reset runs no automatic run can start. Afterwards the old notes are gone."""
    with _LOCK:
        mine = [k for k in _RUNS if k[0] == str(shop.folder)]
        if any(_RUNS[k]["state"] in ACTIVE for k in mine) or chat._BUSY:
            raise Busy("A simulated conversation is still running. Wait until it is done, then reset.")
        yield
        for k in mine:
            _RUNS.pop(k, None)
