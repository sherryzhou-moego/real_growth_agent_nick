"""`plan`: which timed message each lead is due, checked by the guardrails, queued as a draft.

Step 2 of the loop (plan section 1.3) without the model: the playbook decides the step, a fixed
placeholder template is the text (the model writes real ones from piece 5), and every message is a
`draft` in the approval queue. Nothing is delivered anywhere and nothing is sent.

  evaluate(...)   pure: one decision per lead from the lead list, the ledger and the shop content.
                  Writes nothing. core/state.py calls it to draw the page.
  apply(...)      writes what `evaluate` decided: queues a draft for each lead that is due, records
                  each guardrail block, and rejects a waiting draft that a guardrail now blocks.
  run(shop)       the command: evaluate, apply, print counts, rewrite state.json.

A decision's status:
  queued     a draft (or an approved message) is waiting in the queue
  due        a step is due now and passes the guardrails; `apply` queues it
  scheduled  the next step is known but not due yet on this lead's clock
  blocked    a guardrail blocks the lead's next step, or the lead itself (an opt-out); `blocks` says which
  rejected   the user rejected the last draft; nothing new is queued until a rewrite (piece 3b, 5)
  ended      the playbook ended: booked, opted out, handed off or declined
  finished   no step of the playbook is left for this lead

Time: each lead has its own clock (plan 1.4), the as-of time until code advances it.

How a lead enters the playbook (the user's decision, 2026-12-22; defined at the top of core/leads.py):
every worked lead starts at the first step, whatever its age and whether or not the shop wrote to it
before, and later steps count from the agent's own earlier step. A lead the shop contacted in the last
N days (rules.yaml: lead_follow_up.wait_after_shop_contact_days) gets nothing until N days have passed:
its step is `scheduled` for that moment, and a message already waiting is blocked (`shop_contact_wait`).
The agent's own simulated messages are not "the shop's contact": the playbook's waits time those.
"""
from collections import Counter
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from core import guardrails, handling, ledger, leads
from core.content import Content, load
from core.shop import Shop

PENDING = ("draft", "approved")
GUARDRAIL_REJECT = "guardrail:"        # prefix of the reason when code, not the user, rejected a draft


def _epoch(text):
    return int(datetime.strptime(text[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp())


def next_step(lead, state, history, content: Content):
    """(step, due_at) for the first playbook step this lead has not had, or (None, None)."""
    delivered = [m for m in history if m["status"] == "delivered"]
    anchors = {
        "lead_created": lead.get("created_at"),
        "first_call_unanswered": min((m["send_at"] for m in delivered if m["channel"] == "call" and m["outcome"] == "no_answer"), default=None),
        "first_contact": min((m["send_at"] for m in delivered), default=None),      # the agent's own first message
        "last_customer_message": lead.get("last_inbound_at"),
    }
    # A step is used up by any message of its own, a rejected one included (a rewrite is queued on
    # purpose, not by this function), unless code rejected it for a guardrail.
    used = {m["step"] for m in history if not (m["status"] == "rejected" and (m["reason"] or "").startswith(GUARDRAIL_REJECT))}
    # Steps only move forward: a lead that already had a later step (a day-7 text approved under the
    # earlier rule, say) is not taken back to the first call.
    reached = max((i for i, step in enumerate(content.steps) if step.id in used), default=-1)
    for i, step in enumerate(content.steps):
        if i <= reached or state not in step.for_states:
            continue
        anchor = anchors[step.after]
        if anchor is not None:
            return step, int(anchor) + step.wait_minutes * 60
    return None, None


def shop_contact_hold(lead, content: Content):
    """When the wait after the shop's last real contact ends for this lead (epoch seconds), or None."""
    days = (content.follow_up or {}).get("wait_after_shop_contact_days", leads.WAIT_AFTER_SHOP_CONTACT_DAYS)
    last = lead.get("last_shop_contact_at") if lead else None
    return int(last) + days * 86400 if last and days else None


def evaluate(monitor: dict, led: ledger.Ledger, content: Content, tz) -> dict:
    """One decision per lead in the task, and per lead that still has a message waiting."""
    as_of = _epoch(monitor["as_of_utc"])
    by_id = {x["customer_id"]: x for x in monitor["leads"]}
    events, suppression = led.events(), led.suppression()
    wrote = led.last_inbound()          # piece 7a: when the customer last wrote in a conversation (simulated or typed)
    history = {}
    for m in led.messages():
        history.setdefault(m["customer_id"], []).append(m)
    cared = handling.cares(led, content.tag_list)      # piece T3: status, complaint flag and tag rules per lead
    waiting = {cid for cid, ms in history.items() if any(m["status"] in PENDING for m in ms)}
    ids = [x["customer_id"] for x in monitor["leads"] if x.get("in_task", x.get("worked"))]
    ids += sorted(waiting - set(ids))

    decisions = {}
    for cid in ids:
        lead, mine, evs = by_id.get(cid), history.get(cid, []), events.get(cid, [])
        real = lead["state"] if lead else "booked"
        state = leads.overlay_state(real, evs) if lead else real
        origin = "real" if state == real else next((e["origin"] for e in reversed(evs)), "simulated")
        now = led.clock(cid, as_of)
        d = {"customer_id": cid, "state": state, "real_state": real, "state_origin": origin, "now": now,
             "step": None, "channel": None, "due_at": None, "send_at": None, "blocks": [], "message": None,
             "consent_tier": lead.get("consent_tier") if lead else None, "care": cared.get(cid),
             "waits_for_shop_contact": False}
        hold = shop_contact_hold(lead, content)
        # The status and tag rules read a step's kind. A first step to a lead the shop already contacted is
        # a nudge to them, so "no nudge" (unhappy, a no_nudge tag) holds it as it held the day-7 text before.
        known = bool(lead and (lead.get("last_shop_contact_at") or lead.get("first_staff_text_at")))
        kind = lambda step_id: (lambda k: "nudge" if k == "first_contact" and known else k)(getattr(content.step(step_id), "kind", None))
        check = lambda msg, others: guardrails.check_message(
            lead, msg, others, content.step_ids, content.hours, tz, suppression.get(cid, ()), state,
            care=cared.get(cid), step_kind=kind(msg["step"]))
        pending = [m for m in mine if m["status"] in PENDING]
        if pending:
            msg = pending[-1]
            d.update(step=msg["step"], channel=msg["channel"], due_at=msg["due_at"], send_at=msg["send_at"], message=msg)
            d["blocks"] = check(msg, [m for m in mine if m["id"] != msg["id"]])
            if hold is not None and hold > now:      # the shop wrote or called since: this message waits (withdrawn, queued again later)
                d["blocks"] = d["blocks"] + [guardrails.Block("wait", "shop_contact_wait")]
            d["status"] = "blocked" if d["blocks"] else "queued"
        elif mine and mine[-1]["status"] == "rejected" and not (mine[-1]["reason"] or "").startswith(GUARDRAIL_REJECT):
            d.update(status="rejected", step=mine[-1]["step"], channel=mine[-1]["channel"], message=mine[-1])
        else:
            # The conversation log moves "last customer message", so the "replied, then quiet" step
            # follows a simulated reply too. The lead's real entry is not changed.
            seen = lead if lead is None or cid not in wrote else {
                **lead, "last_inbound_at": max(wrote[cid], lead.get("last_inbound_at") or 0)}
            step, due_at = next_step(seen, state, mine, content) if state in leads.OPEN_STATES else (None, None)
            if step is None:
                blocks = guardrails.check_lead(lead, suppression.get(cid, ()))
                if state in leads.OPEN_STATES:          # no step left, but the lead still goes to the user (piece T3)
                    blocks = blocks + guardrails.status_blocks(cared.get(cid))
                d.update(status="blocked" if blocks else "ended" if state in guardrails.ENDED_STATES else "finished", blocks=blocks)
            else:
                if hold is not None and hold > due_at:
                    d["waits_for_shop_contact"] = hold > now      # this rule, not the playbook's wait, holds the step now
                    due_at = hold
                local = guardrails.next_allowed(datetime.fromtimestamp(max(due_at, now), tz), content.hours)
                send_at = int(local.timestamp())
                d.update(step=step.id, channel=step.channel, due_at=due_at, send_at=send_at)
                d["blocks"] = check({"step": step.id, "channel": step.channel, "send_at": send_at}, mine)
                d["status"] = "blocked" if d["blocks"] else "due" if due_at <= now else "scheduled"
        decisions[cid] = d
    return {"as_of": as_of, "leads": decisions}


def apply(led: ledger.Ledger, plan: dict, content: Content) -> dict:
    """Write the decisions to the ledger. Returns what was done, as counts."""
    run_id = led.start_run("plan")
    queued, withdrawn = Counter(), 0
    for cid, d in plan["leads"].items():
        if d["status"] == "due":
            led.add_message(cid, d["step"], d["channel"], content.templates[d["step"]], send_at=d["send_at"],
                            due_at=d["due_at"], consent_tier=d["consent_tier"], origin="simulated", status="draft")
            queued[d["step"]] += 1
        elif d["status"] == "blocked":
            for b in d["blocks"]:
                led.add_hit(run_id, cid, d["step"], b.guardrail, b.reason)
            if d["message"] and d["message"]["status"] in PENDING:      # a waiting draft a guardrail now blocks
                led.set_status(d["message"]["id"], "rejected", reason=GUARDRAIL_REJECT + ",".join(b.reason for b in d["blocks"]))
                withdrawn += 1
    return {"run_id": run_id, "queued": dict(queued), "withdrawn": withdrawn}


def summarize(plan: dict) -> dict:
    """Counts for the command and the page. A lead blocked by two guardrails counts under each."""
    ds = list(plan["leads"].values())
    blocked = [d for d in ds if d["status"] == "blocked"]
    return {
        "leads": len(ds),
        "by_status": dict(Counter(d["status"] for d in ds)),
        "queued_by_step": dict(Counter(d["step"] for d in ds if d["status"] == "queued")),
        "due_by_step": dict(Counter(d["step"] for d in ds if d["status"] == "due")),
        "scheduled_by_step": dict(Counter(d["step"] for d in ds if d["status"] == "scheduled")),
        "blocked_leads": len(blocked),
        "waiting_for_shop_contact": sum(1 for d in ds if d.get("waits_for_shop_contact") and d["status"] == "scheduled"),
        "blocked_due_now": sum(1 for d in blocked if d["due_at"] is not None and d["due_at"] <= d["now"]),
        "blocked_by_guardrail": dict(Counter(g for d in blocked for g in {b.guardrail for b in d["blocks"]})),
        "blocked_by_reason": dict(Counter(b.reason for d in blocked for b in d["blocks"])),
        "by_state": dict(Counter(d["state"] for d in ds)),
        # Piece T3: leads each status rule holds, and how many of them had a draft waiting that it withdraws.
        "held_by_status": handling.summary(plan),
        "status_withdraws": sum(1 for d in blocked if d["message"] and d["message"]["status"] in PENDING
                                and any(b.guardrail == "status" for b in d["blocks"])),
    }


def first_cases(monitor: dict, plan: dict) -> dict:
    """Change E: the task's leads with no usable message, by what the record holds (counts only)."""
    by_id = {x["customer_id"]: x for x in monitor["leads"]}
    cases = [handling.first_message_case(by_id[cid]) for cid, d in plan["leads"].items()
             if cid in by_id and d["state"] in leads.OPEN_STATES]
    return dict(Counter(handling.FIRST_CASES[c] for c in cases if c))


def _line(counts):
    return ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "none"


def run(shop: Shop, dry_run=False, quiet=False):
    content = load(shop)
    tz = ZoneInfo(shop.timezone)
    monitor = leads.build(shop)
    from core import priority      # here, not at the top: core.priority's command calls this module
    with ledger.session(shop) as led:
        before = evaluate(monitor, led, content, tz)
        # Piece T4: the band orders the work and nothing else. The decisions are the same objects.
        before = priority.order(before, priority.for_shop(shop, monitor, led, content, before))
        done = {"queued": {}, "withdrawn": 0} if dry_run else apply(led, before, content)
        after = before if dry_run else evaluate(monitor, led, content, tz)
        bands = priority.summarize(priority.for_shop(shop, monitor, led, content, after))
        s, b = summarize(after), summarize(before)
        counts = Counter(m["status"] for m in led.messages())
    if quiet:
        return s
    k = monitor["task"]
    print(f"Plan, {shop.slug}, data as of {monitor['as_of_utc']} UTC. Nothing is sent: drafts only.")
    print(f"\nLeads in the task: {k['leads']}  ({_line(k['by_state'])}; real states)")
    print(f"Skipped when the lead list was built: {monitor['open_leads']['skipped']}  ({_line(monitor['open_leads']['skip_reasons'])})")
    if dry_run:
        print(f"\nDry run. Would queue now: {sum(b['due_by_step'].values())}  ({_line(b['due_by_step'])})")
    else:
        print(f"\nQueued by this run: {sum(done['queued'].values())}  ({_line(done['queued'])})")
        if done["withdrawn"]:
            print(f"Waiting drafts rejected because a guardrail now blocks them: {done['withdrawn']}")
    print(f"Waiting for approval now: {s['by_status'].get('queued', 0)}  ({_line(s['queued_by_step'])})")
    print(f"Next step known, not due yet: {s['by_status'].get('scheduled', 0)}  ({_line(s['scheduled_by_step'])})")
    print(f"  of these, waiting {content.follow_up['wait_after_shop_contact_days']} days after the shop's last message or call: "
          f"{s['waiting_for_shop_contact']}")
    print(f"Blocked by a guardrail: {s['blocked_leads']} leads, {s['blocked_due_now']} of them due now")
    print(f"  by guardrail: {_line(s['blocked_by_guardrail'])}")
    print(f"  by reason:    {_line(s['blocked_by_reason'])}")
    print(f"Held for you by status or a tag rule: {_line(s['held_by_status'])}")
    print(f"  waiting or approved messages these rules withdraw: {s['status_withdraws']}"
          + (" (dry run: nothing was withdrawn)" if dry_run else ""))
    cases = first_cases(monitor, after)
    print(f"Open leads in the task with no message on file: {sum(cases.values())}  ({_line(cases)})")
    rest = {x: n for x, n in s["by_status"].items() if x in ("ended", "finished", "rejected")}
    print(f"No step: {sum(rest.values())}  ({_line(rest)})")
    print(f"Worked in priority order (order only; real rows): {', '.join(f'{k} {v}' for k, v in bands['by_band'].items())}; outside the ranking {bands['excluded']}"
          f"  (details: python -m runtime leads --priority)")
    print(f"\nLedger: {ledger.ledger_path(shop)}  messages by status: {_line(counts)}")
    if not dry_run:
        print("state.json rewritten.")
    return 0
