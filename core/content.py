"""Shop content for the new-lead workflow: the playbook, the rules and the placeholder templates.

Everything here is read from shops/<shop>/ and checked on load. It is content, not code: another
shop swaps the files. What a file may not do is weaken a guardrail (core/guardrails.py): the fixed
skip list cannot be shortened and the send hours cannot be wider than the code's outer limit.
"""
import re
from dataclasses import dataclass, replace

import yaml

from core import guardrails, leads
from core.shop import Shop

ANCHORS = ("lead_created", "first_call_unanswered", "first_contact", "last_customer_message")
STATES = ("not_contacted", "contacted_no_reply", "replied_not_booked")
PLACEHOLDERS = ("owner_first_name", "pet_name", "shop_name", "booking_link", "opt_out_line", "shop_address")
NO_PET = "your dog"
NO_LINK = "[Booking link]"


@dataclass(frozen=True)
class Step:
    id: str
    label: str
    channel: str
    for_states: tuple
    after: str
    wait_minutes: int
    first_contact: bool = False
    kind: str = "nudge"          # piece T3: first_contact, nudge or check_in; the status guardrail reads it


@dataclass(frozen=True)
class Content:
    steps: tuple                 # the playbook, in order
    hours: tuple                 # (start, end) as times, shop time
    templates: dict              # step id -> placeholder text
    rules: dict                  # rules.yaml as written, for the pieces that read the rest of it
    tone: str = ""               # playbooks/new-lead.md: tone and wording guidance, for the model (piece 5)
    tag_list: object = None      # piece T3: tags.yaml as core.tags.load_list gives it (each tag's action and rule), or None
    priority: object = None      # piece T4: the `priority:` section of rules.yaml as core.priority.parse gives it
    follow_up: object = None     # the `lead_follow_up:` section of rules.yaml as core.leads.follow_up_rules gives it

    @property
    def step_ids(self):
        return tuple(s.id for s in self.steps)

    def step(self, step_id):
        return next((s for s in self.steps if s.id == step_id), None)


def parse(playbook: dict, rules: dict, templates: dict) -> Content:
    """Check the three files' contents and turn them into a Content. Raises ValueError with the reason."""
    steps = []
    for raw in playbook.get("steps") or []:
        wait = raw.get("wait") or {}
        unknown = set(wait) - {"minutes", "hours", "days"}
        if unknown:
            raise ValueError(f"step {raw.get('id')}: unknown wait unit {sorted(unknown)}")
        step = Step(id=raw["id"], label=raw.get("label", raw["id"]), channel=raw["channel"],
                    for_states=tuple(raw["for_states"]), after=raw["after"],
                    wait_minutes=int(wait.get("minutes", 0) + wait.get("hours", 0) * 60 + wait.get("days", 0) * 1440),
                    first_contact=bool(raw.get("first_contact", False)),
                    # A step with no `kind` is a first contact when it is marked so, else a nudge: the careful reading.
                    kind=raw.get("kind") or ("first_contact" if raw.get("first_contact") else "nudge"))
        if step.kind not in guardrails.STEP_KINDS:
            raise ValueError(f"step {step.id}: kind must be one of {guardrails.STEP_KINDS}")
        if step.channel not in guardrails.CHANNELS:
            raise ValueError(f"step {step.id}: channel must be one of {guardrails.CHANNELS}")
        if step.after not in ANCHORS:
            raise ValueError(f"step {step.id}: after must be one of {ANCHORS}")
        if not step.for_states or set(step.for_states) - set(STATES):
            raise ValueError(f"step {step.id}: for_states must be open lead states {STATES}")
        steps.append(step)
    if not steps:
        raise ValueError("the playbook has no steps")
    if len({s.id for s in steps}) != len(steps):
        raise ValueError("two playbook steps share an id")
    missing = set(guardrails.SKIP_REASONS) - set(rules.get("skip") or [])
    if missing:
        raise ValueError(f"rules.yaml cannot remove a fixed skip rule: {sorted(missing)} missing from `skip`")
    hours = guardrails.parse_hours(rules["send_hours"])
    texts = templates.get("templates") or {}
    lacking = [s.id for s in steps if not texts.get(s.id)]
    if lacking:
        raise ValueError(f"no template for step(s) {lacking}")
    from core import priority                        # here, not at the top: core.priority imports the ledger
    return Content(steps=tuple(steps), hours=hours, templates=dict(texts), rules=rules,
                   priority=priority.parse(rules.get("priority")), follow_up=leads.follow_up_rules(rules))


def load(shop: Shop) -> Content:
    folder = shop.folder
    files = {"playbook": folder / "playbooks" / "new-lead.yaml", "rules": folder / "rules.yaml",
             "templates": folder / "playbooks" / "new-lead-templates.yaml"}
    loaded = {}
    for name, path in files.items():
        if not path.is_file():
            raise SystemExit(f"Missing shop content: {path}")
        loaded[name] = yaml.safe_load(path.read_text()) or {}
    try:
        parsed = parse(loaded["playbook"], loaded["rules"], loaded["templates"])
    except (ValueError, KeyError) as err:
        raise SystemExit(f"Shop content for {shop.slug} is not usable: {err}")
    tone = folder / "playbooks" / "new-lead.md"      # optional: guidance for the model, not a rule code checks
    from core import tags as shop_tags               # here, not at the top: core.tags imports this module's users
    parsed = replace(parsed, tag_list=shop_tags.load_list(shop))
    return replace(parsed, tone=tone.read_text().strip()) if tone.is_file() else parsed


class BadRule(Exception):
    pass


def save_follow_up(shop: Shop, changes: dict) -> dict:
    """Write the page's change to `lead_follow_up` in the shop's rules.yaml and return the section as it now
    stands. Only the two numbers change: each is one line of the file, replaced in place, so the comments
    and every other rule stay as written. The new file is parsed and checked whole before it replaces the
    old one; a value outside the limits of core/leads.py raises BadRule and nothing is written."""
    path = shop.folder / "rules.yaml"
    text = path.read_text()
    if not changes or set(changes) - {"window_days", "wait_after_shop_contact_days"} or any(type(v) is not int for v in changes.values()):
        raise BadRule("Send window_days or wait_after_shop_contact_days, as whole numbers")
    try:
        leads.follow_up_rules({"lead_follow_up": changes})
    except ValueError as err:
        raise BadRule(str(err))
    section = re.search(r"(?m)^lead_follow_up:[ \t]*\n((?:[ \t]+\S.*\n|[ \t]*#.*\n|[ \t]*\n)*)", text)
    if not section:
        raise BadRule("rules.yaml has no lead_follow_up section")
    body = section.group(1)
    for key, value in changes.items():
        body, done = re.subn(rf"(?m)^([ \t]+{key}:[ \t]*)\d+", rf"\g<1>{value}", body)
        if done != 1:
            raise BadRule(f"rules.yaml has no line for lead_follow_up.{key}")
    new = text[:section.start(1)] + body + text[section.end(1):]
    try:
        loaded = yaml.safe_load(new)
        out = leads.follow_up_rules(loaded)
        guardrails.parse_hours(loaded["send_hours"])
    except (ValueError, KeyError, yaml.YAMLError) as err:
        raise BadRule(f"The change would leave rules.yaml unusable: {err}")
    if any(out[k] != v for k, v in changes.items()):
        raise BadRule("The change did not land in rules.yaml")
    tmp = path.with_suffix(".yaml.tmp")
    tmp.write_text(new)
    tmp.replace(path)
    return out


def render(text, shop: Shop, first_name="", pet_name="") -> str:
    """Fill a stored message's placeholders for showing it. Done locally; nothing is sent."""
    values = {
        "owner_first_name": first_name or "there",
        "pet_name": pet_name or NO_PET,
        "shop_name": shop.name,
        "booking_link": shop.booking_link or NO_LINK,
        "opt_out_line": shop.opt_out_line,
        "shop_address": shop.address,
    }
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return " ".join(text.split())
