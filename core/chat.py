"""Conversations from the page (plan 1.8 and 1.10; piece 7b). What the server calls:

    say(shop, cid, text)     the user types as this customer. The message is `typed`; the simulator pauses
                             for this lead; the agent answers through conversation.customer_says
    hand_back(shop, cid)     the lead goes back to its simulated customer, who answers the agent's last reply
    advance(shop, cid)       simulator.play for one lead: an approved timed message reaches the simulated
                             customer and the conversation runs until it ends or a draft waits

Nothing here writes a reply: every incoming message, typed or simulated, goes through
conversation.customer_says, which stores a reply only after the checks pass. Nobody is contacted:
a message is a row in the local ledger. One lead is worked on by one request at a time.
"""
import json
import threading
from contextlib import contextmanager

from core import apikey, conversation, guardrails, ledger, model, simulator
from core.shop import Shop

MAX_TEXT = 500              # characters of one typed message
_LOCK = threading.Lock()
_BUSY = set()               # leads a request is working on now
_STATUS = {"not_found": 404, "busy": 409, "ended": 409, "no_key": 409, "no_simulator": 409, "paused": 409, "model": 502,
           "not_held": 409, "confirm_first": 409, "guardrail": 409}
NO_SIMULATOR = ("This lead has no simulated customer: about 20 of the task's leads have one. "
                "You can still type as this customer yourself.")


class Refused(Exception):
    def __init__(self, why, message, detail=None):
        super().__init__(message)
        self.why, self.message, self.detail = why, message, detail or []
        self.status = _STATUS.get(why, 400)


@contextmanager
def _lead(shop: Shop, cid, client=None):
    """The conversation context for one lead of the task, alone on that lead. state.json is rewritten
    after every message, so the page follows a conversation while the request is still running."""
    from core import state
    with _LOCK:
        if cid in _BUSY:
            raise Refused("busy", "The agent is still working on this lead. Wait until it is done.")
        _BUSY.add(cid)
    try:
        with ledger.session(shop) as led:
            ctx = conversation.open_ctx(shop, led, client=client, after_message=lambda: state.write_state(shop, rebuild_leads=False))
            try:
                lead = ctx.lead(cid)
                if lead is None or not lead.get("in_task", lead.get("worked")):
                    raise Refused("not_found", "No such lead in this task")
                yield ctx
            finally:
                ctx.con.close()
    finally:
        with _LOCK:
            _BUSY.discard(cid)


def _needs_key(shop: Shop, client):
    if client is None and not apikey.status(shop)["set"]:
        raise Refused("no_key", model.NO_KEY)


def _view(led, cid, result) -> dict:
    talk = led.talk(cid) or {}
    return {"ok": True, "result": result, "status": talk.get("status", ""), "outcome": talk.get("outcome", ""),
            "paused": bool(talk.get("paused"))}


def _deliver_approved(ctx, cid):
    """A customer who writes has the approved message in hand: it is delivered first, so the reply call sees it."""
    for msg in ctx.led.messages(cid, statuses=["approved"]):
        simulator._deliver(ctx, cid, msg, {"picks_up_call": True})


def say(shop: Shop, cid, text, client=None) -> dict:
    """The user as this customer (plan 1.7: typing as any lead is allowed). Every row it causes is `typed`."""
    text = " ".join(text.split()) if isinstance(text, str) else ""
    if not text:
        raise Refused("text_required", "The message is empty")
    if len(text) > MAX_TEXT:
        raise Refused("too_long", f"The message is longer than {MAX_TEXT} characters")
    if not (guardrails.is_stop_message(text) or guardrails.asks_for_person(text)):      # those two need no model
        _needs_key(shop, client)
    stopped = None
    with _lead(shop, cid, client) as ctx:
        talk = ctx.led.talk(cid)
        if talk and talk["status"] == "ended":
            raise Refused("ended", "This conversation has ended. `python -m runtime simulate --reset` starts the simulation again.")
        ctx.led.set_talk(cid, origin="typed", paused=1)                # plan 1.8: the simulator pauses for this lead
        _deliver_approved(ctx, cid)
        result = ""
        try:
            result = conversation.customer_says(ctx, cid, text, origin="typed", at=ctx.clock(cid) + 60)
        except conversation.Stop as err:
            stopped = str(err)
        out = _view(ctx.led, cid, result)
    if stopped:
        raise Refused("model", stopped)
    return out


def _simulated(ctx, cid):
    """The lead's conversation row with its persona. The simulated customers are picked at the first use."""
    people, new = simulator.people_of(ctx)
    if new:
        for other, p in people.items():
            ctx.led.set_talk(other, origin="simulated", persona=json.dumps(p))
        ctx.told()
    talk = ctx.led.talk(cid)
    if not talk or not talk["persona"]:
        raise Refused("no_simulator", NO_SIMULATOR)
    return talk


def _run(shop: Shop, cid, client, step) -> dict:
    _needs_key(shop, client)
    stopped = None
    with _lead(shop, cid, client) as ctx:
        result = ""
        try:
            result = step(ctx)
        except conversation.Stop as err:
            stopped = str(err)
        out = _view(ctx.led, cid, result)
    if stopped:
        raise Refused("model", stopped)
    return out


def stop(shop: Shop, cid, confirm: bool) -> dict:
    """Piece T3: the user's answer to a "do not contact" tag in "Needs you". Confirmed: the lead joins the
    local suppression list as the user's action. Not a stop request: the tag is removed and the hold ends.
    A local row only; no model, nobody contacted, nothing written to MoeGo."""
    from core import approval, handling, tags as shop_tags
    with approval._LOCK:
        with ledger.session(shop) as led:
            try:
                return handling.decide_stop(led, shop_tags.load_list(shop), cid, confirm)
            except handling.Refused as err:
                raise Refused(err.why, err.message)


def held(shop: Shop, cid, decision, text=None, client=None) -> dict:
    """Piece T3: the user approves, edits or rejects the reply that waits for this lead (an unhappy
    customer). Every guardrail runs again (conversation.release_held). When the reply is delivered and a
    simulated customer plays this lead, that customer answers it, as after a hand-back."""
    stopped = None
    with _lead(shop, cid, client) as ctx:
        waiting = ctx.led.held(cid, statuses=["held"])
        if not waiting:
            raise Refused("not_found", "No reply of this lead is waiting for you")
        try:
            if decision == "reject":
                result = conversation.release_held(ctx, waiting[-1]["id"], "reject", note=text or "")
            else:
                result = conversation.release_held(ctx, waiting[-1]["id"], decision, text=text)
        except conversation.HeldRefused as err:
            raise Refused(err.why, err.message)
        talk = ctx.led.talk(cid) or {}
        if result == "open" and talk.get("persona") and not talk.get("paused") and (client is not None or apikey.status(shop)["set"]):
            try:
                result = simulator.answer(ctx, cid)
            except conversation.Stop as err:
                stopped = str(err)
        out = _view(ctx.led, cid, result)
    if stopped:
        raise Refused("model", stopped)
    return out


def hand_back(shop: Shop, cid, client=None) -> dict:
    """The user stops typing as this customer: the simulated customer takes over again and answers."""
    def step(ctx):
        _simulated(ctx, cid)
        ctx.led.set_talk(cid, paused=0)
        return simulator.answer(ctx, cid)
    return _run(shop, cid, client, step)


def advance(shop: Shop, cid, client=None) -> dict:
    """Move this lead on its own clock (plan 1.4): deliver an approved message to the simulated customer and
    let the conversation run. It stops at a draft that waits for the user; it never approves one."""
    def step(ctx):
        if _simulated(ctx, cid)["paused"]:
            raise Refused("paused", "You are typing as this customer. Hand the lead back to the simulator first.")
        return simulator.play(ctx, cid)
    return _run(shop, cid, client, step)
