"""The one door to the model (plan 1.1, section 2; piece 5).

`send` is the only place in this project that calls the Claude API. Every request goes through
the outgoing check first (core/outgoing.py): a request with a phone, an email or an owner's name
is refused and never leaves. Nothing else may call `client.messages.create` (a test checks it).

Claude API (Messages API) through the official `anthropic` SDK. Model `claude-opus-5-6`, adaptive
thinking, structured outputs. That model needs 30-day data retention on the API account (plan 1.1);
an account without it gets a 400, shown to the user as it comes.
No server-side fallback to another model is configured: the plan names one model, and lead data
should not reach a second one without the user deciding so. A refusal or an error leaves the draft
as it was.

The key comes from core/apikey.py (the file the user saved from the page) and from nowhere else.
"""
from core import apikey, outgoing
from core.shop import Shop

MODEL = "claude-opus-5-6"   # every call, unless CALL_MODELS names another for it
# A call of plan section 2 that runs on its own model (the user's decision, 2026-12-22): tagging one
# lead is a small, repeated classification, so it runs on Claude Haiku 5.5. Checked against the Claude
# docs on 2026-12-22: `claude-haiku-5-5` takes the same request as Opus 5.6 here (adaptive thinking,
# `output_config.effort`, structured outputs, cache_control, up to 128K output tokens); a refusal has
# no server-side fallback, and a draft or a lead is then simply left as it was.
CALL_MODELS = {"tagger": "claude-haiku-5-5"}
EFFORT = "medium"
MAX_TOKENS = 16000          # room for thinking and the JSON; a draft itself is a few dozen tokens
TIMEOUT = 120.0             # seconds; a page request waits for it
NO_KEY = "No API key is set. Add one in Settings."


class NoKey(Exception):
    def __init__(self):
        super().__init__(NO_KEY)


class Failed(Exception):
    """The call was made (or tried) and gave nothing usable. code = a short word, message = for the user."""
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def make_client(shop: Shop):
    key = apikey.load(shop)
    if key is None:
        raise NoKey()
    import anthropic
    return anthropic.Anthropic(api_key=key, timeout=TIMEOUT, max_retries=1)


def model_for(call=None) -> str:
    """The model a call of plan section 2 runs on: its own if CALL_MODELS names one, else MODEL."""
    return CALL_MODELS.get(call, MODEL)


def build(system: list, user_text: str, schema: dict = None, max_tokens=MAX_TOKENS, effort=EFFORT, call=None) -> dict:
    """The request, exactly as it is sent and logged. system = a list of texts, most stable first;
    each becomes a cached block (prompt caching: the prefix is the same for every call of one kind).
    call = the call's name in plan section 2 (e.g. "tagger"); it picks the model. The model is part of
    the request, so the log (`model_calls.model`) records it per call."""
    request = {
        "model": model_for(call),
        "max_tokens": max_tokens,
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": effort},
        "messages": [{"role": "user", "content": user_text}],
    }
    if system:
        request["system"] = [{"type": "text", "text": t, "cache_control": {"type": "ephemeral"}} for t in system if t]
    if schema is not None:
        request["output_config"]["format"] = {"type": "json_schema", "schema": schema}
    return request


def _failure(err, name=MODEL):
    try:
        import anthropic
    except ImportError:
        return None
    said = getattr(err, "message", "") or ""
    table = (
        (anthropic.AuthenticationError, "bad_key", "The API key was not accepted. Check it in Settings."),
        (anthropic.PermissionDeniedError, "no_permission", "This API key may not use the model. " + said),
        (anthropic.NotFoundError, "no_model", f"The model {name} was not found for this key."),
        (anthropic.RateLimitError, "rate_limited", "The API is rate limiting this key. Try again in a minute."),
        (anthropic.BadRequestError, "bad_request", "The API refused the request: " + said),
        (anthropic.APIStatusError, "api_error", "The API answered with an error: " + said),
        (anthropic.APIConnectionError, "network", "The API could not be reached. Check the network."),
    )
    for kind, code, words in table:
        if isinstance(err, kind):
            return Failed(code, words.strip()[:300])
    return None


def send(shop: Shop, request: dict, names=(), client=None) -> dict:
    """Check the request, send it, return {"text", "stop_reason", "usage", "request_id"}.

    names: owner names from the snapshot, for the outgoing check. Raises outgoing.Refused (nothing
    was sent), NoKey (nothing was sent) or Failed. `client` is for tests: they never call a model.
    """
    outgoing.check(request, names)
    if client is None:
        client = make_client(shop)
    try:
        response = client.messages.create(**request)
    except Exception as err:
        failure = _failure(err, request.get("model") or MODEL)
        if failure is None:
            raise
        raise failure from None
    text = next((b.text for b in reversed(response.content) if getattr(b, "type", "") == "text"), "")
    u = response.usage
    usage = {k: getattr(u, k, None) or 0 for k in
             ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")}
    return {"text": text, "stop_reason": response.stop_reason, "usage": usage,
            "request_id": getattr(response, "_request_id", None)}


def test_key(shop: Shop, client=None) -> dict:
    """One small call, to show the saved key works with this model (plan 1.10, the "test" button)."""
    request = build([], "Reply with the single word OK.", max_tokens=512, effort="low")
    result = send(shop, request, client=client)
    return {"ok": True, "model": MODEL, "stop_reason": result["stop_reason"]}
