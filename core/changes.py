"""Applying an accepted proposal to the shop's files, and undoing it (the user's decision, 2026-12-22).

The Ask panel (core/ask.py) only stores a proposal: one setting from the fixed list of core/settings.py,
a target and a new value. This module is the separate code that acts on it, and only after the user's
click in the page:

  accept(shop, id)          group A: the value is written at once. Group B: nothing is written; the answer
                            is the second screen (old value, new value, how many leads it touches)
  confirm(shop, id, seen)   group B: the user confirmed that screen; the value is written. `seen` ties the
                            click to the screen: if the file changed in between, nothing is written
  undo(shop, change_id)     the old value is put back the same way

A proposal with no setting (every proposal stored before 2026-12-22, and every "remember this" note)
is a record: accepting it changes its status and nothing else.

What a write is: one value in one of four shop files (rules.yaml, playbooks/new-lead.yaml,
playbooks/new-lead-templates.yaml, tags.yaml), replaced in place, so every other line and comment
stays. core/settings.py checks the result before anything is written: only that value differs, and the
shop's own loaders accept the files. shop.yaml, services.yaml, attitudes.yaml and the memory file are
never written here, and nothing in core/guardrails.py reads a proposal. Every write is a row in the
ledger's `rule_changes` (what, old value, new value, when, which proposal).

Nobody is contacted and no model is called. The caller (core/serve.py) rebuilds the lead list and
runs the plan afterwards, as `POST /api/rules/lead-follow-up` does.
"""
import dataclasses
import hashlib
import json
from zoneinfo import ZoneInfo

from core import content as shop_content, ledger, planner, settings
from core.shop import Shop

RECORD_ONLY = "Recorded. This proposal names no listed setting, so nothing was changed."
_STATUS = {"not_found": 404, "not_waiting": 409, "cannot_apply": 409, "needs_confirm": 409, "stale": 409,
           "already_undone": 409, "changed_since": 409}


class Refused(Exception):
    def __init__(self, why, message):
        super().__init__(message)
        self.why, self.message, self.detail = why, message, []
        self.status = _STATUS.get(why, 409)


# ── the one write ──
def _write(shop: Shop, edit: settings.Edit):
    """Replace the file with its new text. Only one of the four listed files, inside the shop's folder,
    and only if it still reads as it did when the edit was worked out."""
    allowed = {settings.path_of(shop, key) for key in settings.FILES}
    if edit.path not in allowed or edit.path.name == "shop.yaml":
        raise Refused("cannot_apply", "This file cannot be changed from here.")
    if edit.path.read_text() != edit.text:
        raise Refused("stale", "The shop's file changed in the meantime. Nothing was written; try again.")
    tmp = edit.path.with_name(edit.path.name + ".tmp")
    tmp.write_text(edit.result)
    tmp.replace(edit.path)


def _seen(edit: settings.Edit) -> str:
    """What ties a confirmation to the screen the user saw: the file, the old text and the new text."""
    return hashlib.sha256(json.dumps([edit.path.name, edit.setting, edit.target, edit.old_text, edit.new_text]).encode()).hexdigest()[:16]


def _waiting(led, proposal_id) -> dict:
    row = next((p for p in led.proposals() if p["id"] == proposal_id), None)
    if row is None:
        raise Refused("not_found", "No such proposal.")
    if row["status"] != "proposed":
        raise Refused("not_waiting", "This proposal was already answered.")
    return row


def _edit_of(shop: Shop, row) -> tuple:
    """(edit, docs) for a stored proposal. The value is checked again here: the files may have changed
    since the proposal was stored."""
    try:
        docs = settings.read(shop)
        return settings.edit(shop, row["setting"], row["target"], json.loads(row["value"]), docs), docs
    except (settings.Bad, ValueError) as err:
        raise Refused("cannot_apply", f"Not applied: {err} You can decline this proposal.")


# ── the second screen of group B: what would change, in counts ──
def _plan_key(d):
    return d["status"], d["step"], d["channel"], tuple(sorted(b.reason for b in d["blocks"]))


def touches(shop: Shop, led, edit: settings.Edit) -> list:
    """How many leads the change touches, where code can count it: [{"label", "count"}]. Counts only."""
    from core import state
    try:
        monitor = json.loads(state.leads_path(shop).read_text())
        content = shop_content.load(shop)
    except (OSError, ValueError, SystemExit):
        return []
    tz = ZoneInfo(shop.timezone)
    before = planner.evaluate(monitor, led, content, tz)["leads"]
    out = []
    if edit.setting == "template_text":
        new = sum(1 for d in before.values() if d["step"] == edit.target and d["status"] in ("due", "scheduled"))
        kept = sum(1 for d in before.values() if d["step"] == edit.target and d["message"] and d["status"] in ("queued", "blocked"))
        return [{"label": "Leads whose next message is this step and has no draft yet (they get the new text)", "count": new},
                {"label": "Drafts of this step already waiting (they keep their wording)", "count": kept}]
    if edit.setting == "tag_rule":
        carrying = sum(1 for rows in led.tags(origins=("real",)).values() if any(r["tag"] == edit.target for r in rows))
        out.append({"label": "Leads that carry this tag (real rows)", "count": carrying})
        tags = [dict(t, rule="" if edit.new_value == "none" else edit.new_value) if t["key"] == edit.target else t
                for t in (content.tag_list or {}).get("tags") or []]
        changed = dataclasses.replace(content, tag_list={**(content.tag_list or {}), "tags": tags})
    elif edit.setting == "step_kind":
        changed = dataclasses.replace(content, steps=tuple(
            dataclasses.replace(s, kind=edit.new_value) if s.id == edit.target else s for s in content.steps))
    else:
        return []
    after = planner.evaluate(monitor, led, changed, tz)["leads"]
    moved = sum(1 for cid, d in before.items() if cid in after and _plan_key(d) != _plan_key(after[cid]))
    out.append({"label": "Leads in the task whose next step or hold changes now", "count": moved})
    return out


def preview(shop: Shop, led, row, edit: settings.Edit, docs) -> dict:
    return {"id": row["id"], "setting": edit.setting, "target": edit.target, "group": edit.group,
            "title": settings.title(docs, edit.setting, edit.target),
            "old": settings.show(edit.setting, edit.old_value), "new": settings.show(edit.setting, edit.new_value),
            "file": settings.FILES[settings.SETTINGS[edit.setting][1]], "touches": touches(shop, led, edit), "seen": _seen(edit)}


# ── the user's clicks ──
def _apply(shop: Shop, led, row, edit: settings.Edit, docs) -> dict:
    text = settings.summary(docs, edit.setting, edit.target, edit.old_value, edit.new_value)
    _write(shop, edit)
    led.decide_proposal(row["id"], True)
    change_id = led.add_change(row["id"], edit.setting, edit.target, settings.FILES[settings.SETTINGS[edit.setting][1]],
                               json.dumps(edit.old_value), json.dumps(edit.new_value), edit.old_text, edit.new_text, text)
    return {"ok": True, "id": row["id"], "status": "accepted",
            "applied": {"change_id": change_id, "summary": text, "file": settings.FILES[settings.SETTINGS[edit.setting][1]],
                        "old": settings.show(edit.setting, edit.old_value), "new": settings.show(edit.setting, edit.new_value)}}


def accept(shop: Shop, proposal_id) -> dict:
    """The user pressed Accept. Group A: applied. Group B: the second screen, nothing written yet.
    A proposal with no setting: recorded only."""
    with ledger.session(shop) as led:
        row = _waiting(led, proposal_id)
        if not row["setting"]:
            led.decide_proposal(proposal_id, True)
            return {"ok": True, "id": proposal_id, "status": "accepted", "applied": None, "note": RECORD_ONLY}
        edit, docs = _edit_of(shop, row)
        if edit.group == settings.GROUP_B:
            return {"ok": True, "id": proposal_id, "status": "proposed", "needs_confirm": True,
                    "preview": preview(shop, led, row, edit, docs)}
        return _apply(shop, led, row, edit, docs)


def confirm(shop: Shop, proposal_id, seen) -> dict:
    """The user confirmed the second screen. Written only if the screen still describes the change."""
    with ledger.session(shop) as led:
        row = _waiting(led, proposal_id)
        if not row["setting"]:
            raise Refused("cannot_apply", "This proposal names no setting; there is nothing to confirm.")
        edit, docs = _edit_of(shop, row)
        if seen != _seen(edit):
            raise Refused("stale", "The shop's file changed since this screen was shown. Nothing was written; accept again to see it as it stands.")
        return _apply(shop, led, row, edit, docs)


def decline(shop: Shop, proposal_id) -> dict:
    with ledger.session(shop) as led:
        _waiting(led, proposal_id)
        led.decide_proposal(proposal_id, False)
    return {"ok": True, "id": proposal_id, "status": "declined"}


def undo(shop: Shop, change_id) -> dict:
    """One click in the page: the value from before the change is put back, the same way it was written."""
    with ledger.session(shop) as led:
        row = led.change(change_id)
        if row is None:
            raise Refused("not_found", "No such change.")
        if row["undone_at"]:
            raise Refused("already_undone", "This change was already undone.")
        old, new = json.loads(row["old_value"]), json.loads(row["new_value"])
        try:
            docs = settings.read(shop)
            if settings.value_of(docs, row["setting"], row["target"]) != new:
                raise Refused("changed_since", "This setting was changed again after this change. Undo the newer change first, "
                                               "or set the value by hand.")
            edit = settings.restore(shop, row["setting"], row["target"], old, row["old_text"], row["new_text"])
        except settings.Bad as err:
            raise Refused("cannot_apply", f"Not undone: {err}")
        _write(shop, edit)
        led.mark_undone(change_id)
        return {"ok": True, "change_id": change_id, "undone": True,
                "summary": settings.summary(docs, row["setting"], row["target"], new, old)}


# ── for state.json ──
def view(shop: Shop, rows) -> list:
    """The applied changes for the page, newest first. An undo is offered while the setting still stands
    at the value the change gave it."""
    try:
        docs = settings.read(shop)
    except settings.Bad:
        docs = None
    out = []
    for r in reversed(rows or []):
        stands = False
        if docs is not None and not r["undone_at"]:
            try:
                stands = settings.value_of(docs, r["setting"], r["target"]) == json.loads(r["new_value"])
            except (settings.Bad, ValueError):
                stands = False
        out.append({"id": r["id"], "proposal_id": r["proposal_id"], "summary": r["summary"], "file": r["file"],
                    "setting": r["setting"], "applied_at": r["applied_at"], "undone": bool(r["undone_at"]), "can_undo": stands})
    return out


def proposal_fields(shop: Shop, row, docs=None) -> dict:
    """What the page shows beside a proposal's words: the setting it names, the new value, its group."""
    if not row.get("setting") or row["setting"] not in settings.SETTINGS:
        return {"setting": "", "applies": False}
    try:
        docs = docs or settings.read(shop)
        value = json.loads(row["value"])
        return {"setting": row["setting"], "target": row["target"], "applies": True, "group": settings.SETTINGS[row["setting"]][0],
                "title": settings.title(docs, row["setting"], row["target"]), "new": settings.show(row["setting"], value)}
    except (settings.Bad, ValueError, KeyError, TypeError):
        return {"setting": row["setting"], "target": row.get("target") or "", "applies": True,
                "group": settings.SETTINGS[row["setting"]][0], "title": settings.SETTINGS[row["setting"]][2], "new": ""}
