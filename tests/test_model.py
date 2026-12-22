"""Piece 5: the model writes the timed messages. The outgoing check, the API key file, the knowledge
loader, the one door to the model, the writer and the server's new endpoints.

No model is ever called: the client is a stub that records the request and returns a canned answer.
No Redshift. Nothing touches the real shop: the shop, its snapshot, ledger, memory and key file are
made up in a temporary folder (tests/test_approval.py: TempShop, Endpoints).
"""
import json
import re
import sqlite3
import stat
import unittest
import urllib.error
import urllib.request
from types import SimpleNamespace
from unittest import mock

from core import apikey, approval, knowledge, ledger, memory, model, outgoing, writer
from core.shop import ROOT, Shop
from tests import test_approval as base      # the module, not its classes: their tests must not run again here

KEY = "sk-ant-" + "t3st" * 10 + "WXYZ"      # made up; never a real key
GOOD = {"decision": "write", "text": "Hi {owner_first_name}, it's the AI assistant at {shop_name}. Would a first visit "
                                      "for {pet_name} suit you this week?", "slots": [], "reason": "Short and plain."}


def answer(obj=None, text=None, stop="end_turn"):
    body = json.dumps(obj) if obj is not None else (text or "")
    return SimpleNamespace(content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=body)],
                           stop_reason=stop, _request_id="req_test",
                           usage=SimpleNamespace(input_tokens=900, output_tokens=40, cache_read_input_tokens=800,
                                                 cache_creation_input_tokens=0))


class Stub:
    """Stands in for anthropic.Anthropic(): client.messages.create(**request)."""
    def __init__(self, *answers):
        self.answers, self.requests, self.messages = list(answers), [], self

    def create(self, **request):
        self.requests.append(request)
        return self.answers.pop(0) if self.answers else answer(GOOD)


def request_with(user="lead: L-0001\nstep due: day_7_text", system="Rules for any shop."):
    return model.build([system], user, writer.SCHEMA)


class OutgoingCheck(unittest.TestCase):
    def test_a_clean_request_with_dates_and_times_passes(self):
        user = "now: Tue Dec 22, 11:42 AM shop time\nlead: L-0007\ncreated: Mon Dec 14 (8 days ago)\n" \
               "pet 1: name on file, breed Poodle, weight on file 45 lbs\nS1: Tue Dec 29 at 10:00 AM\nS2: Tue Dec 29 at 1:30 PM"
        self.assertEqual(outgoing.problems(request_with(user), ["Ada Marie", "Secretlast"]), [])
        outgoing.check(request_with(user), ["Ada Marie", "Secretlast"])

    def test_a_phone_number_anywhere_is_refused(self):
        for phone in ("847-555-0142", "(847) 555-0142", "+1 847 555 0142", "8475550142", "847.555.0142"):
            self.assertEqual(outgoing.problems(request_with(f"call me on {phone} please")), ["phone"], phone)
            self.assertEqual(outgoing.problems(request_with(system=f"The shop's line is {phone}.")), ["phone"], phone)

    def test_an_email_address_anywhere_is_refused(self):
        self.assertEqual(outgoing.problems(request_with("write to ada@example.com")), ["email"])
        self.assertEqual(outgoing.problems(request_with(system="Contact: owner@shop.example")), ["email"])

    def test_an_owner_name_in_the_messages_is_refused(self):
        names = ["Ada Marie", "Secretlast"]
        for text in ("the owner is Ada", "Secretlast wrote back", "for Ada Marie's dog"):
            self.assertIn("owner_name", outgoing.problems(request_with(text), names), text)
        self.assertEqual(outgoing.problems(request_with("a canada goose and a secretlasting bond"), names), [])      # whole words only

    def test_the_name_is_matched_in_the_spelling_the_snapshot_stores(self):
        self.assertEqual(outgoing.problems(request_with("the dog will sit, and may bark"), ["Will", "May"]), [])
        self.assertEqual(outgoing.problems(request_with("Will wrote back"), ["Will"]), ["owner_name"])
        self.assertEqual(outgoing.problems(request_with("will wrote back"), ["will"]), ["owner_name"])

    def test_the_system_prompt_is_not_searched_for_names_but_is_for_phones_and_emails(self):
        self.assertEqual(outgoing.problems(request_with(system="A reply may come late; you will wait."), ["Will", "May"]), [])

    def test_check_raises_with_the_kinds_and_never_the_value(self):
        with self.assertRaises(outgoing.Refused) as ctx:
            outgoing.check(request_with("Ada, 847-555-0142, ada@example.com"), ["Ada"])
        self.assertEqual(sorted(ctx.exception.reasons), ["email", "owner_name", "phone"])
        for secret in ("Ada", "847", "example.com"):
            self.assertNotIn(secret, str(ctx.exception))

    def test_real_message_text_needs_the_master_switch_and_a_call_the_plan_lists(self):
        off = Shop(slug="s", name="S", company_id=1, business_id=2, timezone="America/Chicago")
        on = Shop(slug="s", name="S", company_id=1, business_id=2, timezone="America/Chicago", use_message_text=True)
        for call in knowledge.LOADS:
            self.assertFalse(outgoing.real_messages_allowed(off, call), call)
        self.assertEqual([c for c in knowledge.LOADS if outgoing.real_messages_allowed(on, c)], ["reply", "tagger", "tag_list"])

    def test_the_switch_is_read_from_the_shop_file_and_is_off_unless_it_says_true(self):
        from core.shop import load_shop
        self.assertIs(load_shop().use_message_text, True)      # turned on by the user on 2026-12-22
        self.assertFalse(Shop(slug="s", name="S", company_id=1, business_id=2, timezone="America/Chicago").use_message_text)
        self.assertFalse(outgoing.real_messages_allowed(load_shop(), "write_timed_message"))


class KeyFile(base.TempShop):
    def test_save_writes_an_owner_only_file_under_data_and_status_shows_four_characters(self):
        self.assertEqual(apikey.status(self.shop), {"set": False, "last4": ""})
        self.assertEqual(apikey.save(self.shop, f"  {KEY}\n"), {"set": True, "last4": "WXYZ"})
        path = apikey.key_path(self.shop)
        self.assertEqual(path.parent, self.shop.snapshot_path.parent)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(apikey.load(self.shop), KEY)
        self.assertNotIn(KEY, json.dumps(apikey.status(self.shop)))

    def test_text_that_is_not_a_usable_key_is_refused_and_not_repeated(self):
        for bad in ("", "hello", "sk-ant-short", "sk-ant-admin" + "a" * 40, KEY + " extra words", None, 42):
            with self.assertRaises(apikey.BadKey) as ctx:
                apikey.save(self.shop, bad)
            if isinstance(bad, str) and len(bad) > 8:
                self.assertNotIn(bad, str(ctx.exception))
        self.assertFalse(apikey.key_path(self.shop).exists())

    def test_remove_deletes_the_file(self):
        apikey.save(self.shop, KEY)
        self.assertEqual(apikey.remove(self.shop), {"set": False, "last4": ""})
        self.assertIsNone(apikey.load(self.shop))
        self.assertEqual(apikey.remove(self.shop), {"set": False, "last4": ""})

    def test_git_ignores_the_data_folder_and_no_environment_key_is_read(self):
        self.assertIn("data/*", (ROOT / ".gitignore").read_text().split())
        with mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": KEY}):
            self.assertIsNone(apikey.load(self.shop))
            with self.assertRaises(model.NoKey):
                model.make_client(self.shop)


class Knowledge(unittest.TestCase):
    def test_only_the_rules_part_of_an_entry_is_loaded(self):
        entry = "# Title\n\nRead this when x.\n\n## Rules\n\n1. A rule.\n\n## Examples (illustrative; placeholders only)\n\n" \
                "An example.\n\n## More rules\n\nKept.\n\n## Changed from the sources\n\nA change.\n\n## Sources\n\nA file.\n"
        part = knowledge.rules_part(entry)
        self.assertIn("A rule.", part)
        self.assertIn("Kept.", part)
        for gone in ("An example.", "A change.", "A file.", "## Sources"):
            self.assertNotIn(gone, part)

    def test_the_loading_table_matches_the_plan_and_the_real_entries_load(self):
        self.assertEqual(knowledge.LOADS["write_timed_message"], ("agent-standards", "new-lead-follow-up", "consent-and-opt-out"))
        self.assertEqual(knowledge.LOADS["simulator"], ())
        text = knowledge.load("write_timed_message")
        self.assertEqual(text.count("<knowledge entry="), 3)
        for heading in ("## Examples", "## Changed from the sources", "## Sources"):
            self.assertNotIn(heading, text)
        self.assertIn("## The first contact", text)
        self.assertEqual(outgoing.problems(model.build([text], "x")), [])      # the entries themselves pass the gate


class ModelDoor(base.TempShop):
    def test_the_request_names_the_model_adaptive_thinking_and_the_schema(self):
        r = request_with()
        self.assertEqual((r["model"], r["thinking"], r["output_config"]["effort"]), ("claude-opus-5-6", {"type": "adaptive"}, "medium"))
        self.assertEqual(r["output_config"]["format"], {"type": "json_schema", "schema": writer.SCHEMA})
        self.assertEqual(r["system"][0]["cache_control"], {"type": "ephemeral"})
        self.assertNotIn("temperature", r)

    def test_only_tagging_a_lead_runs_on_the_cheaper_model(self):
        self.assertEqual(model.CALL_MODELS, {"tagger": "claude-haiku-5-5"})
        for call in (None, "write_timed_message", "tag_list", "reply", "ask"):
            self.assertEqual(model.build([], "x", call=call)["model"], "claude-opus-5-6", call)
        r = model.build(["rules"], "x", writer.SCHEMA, call="tagger")
        self.assertEqual((r["model"], r["thinking"], r["output_config"]["effort"]), ("claude-haiku-5-5", {"type": "adaptive"}, "medium"))
        self.assertNotIn("temperature", r)          # Haiku 5.5 refuses sampling parameters and a thinking budget
        self.assertNotIn("budget_tokens", json.dumps(r))
        stub = Stub(answer(GOOD))
        apikey.save(self.shop, KEY)
        model.test_key(self.shop, client=stub)
        self.assertEqual(stub.requests[0]["model"], "claude-opus-5-6")

    def test_the_log_keeps_the_model_and_the_cache_tokens_of_each_call(self):
        led = ledger.Ledger()
        led.log_call("tagger", "written", True, model="claude-haiku-5-5", request="{}",
                     usage={"input_tokens": 5, "output_tokens": 2, "cache_read_input_tokens": 3, "cache_creation_input_tokens": 7})
        row = led.calls()[0]
        self.assertEqual((row["model"], row["input_tokens"], row["cache_read_tokens"], row["cache_write_tokens"]),
                         ("claude-haiku-5-5", 5, 3, 7))

    def test_a_refused_request_never_reaches_the_client(self):
        stub = Stub()
        with self.assertRaises(outgoing.Refused):
            model.send(self.shop, request_with("call 847-555-0142"), client=stub)
        with self.assertRaises(outgoing.Refused):
            model.send(self.shop, request_with("Ada wrote"), names=["Ada"], client=stub)
        self.assertEqual(stub.requests, [])

    def test_send_returns_the_last_text_block_and_the_usage(self):
        stub = Stub(answer(GOOD))
        out = model.send(self.shop, request_with(), client=stub)
        self.assertEqual(json.loads(out["text"]), GOOD)
        self.assertEqual((out["stop_reason"], out["usage"]["input_tokens"], out["usage"]["cache_read_input_tokens"]), ("end_turn", 900, 800))
        self.assertEqual(stub.requests[0], request_with())

    def test_without_a_saved_key_nothing_is_sent(self):
        with self.assertRaises(model.NoKey):
            model.send(self.shop, request_with())
        with self.assertRaises(model.NoKey):
            model.test_key(self.shop)

    def test_an_api_error_becomes_a_short_failure(self):
        import anthropic
        import httpx2
        response = httpx2.Response(401, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
        err = anthropic.AuthenticationError("invalid x-api-key", response=response, body=None)
        with self.assertRaises(model.Failed) as ctx:
            model.send(self.shop, request_with(), client=SimpleNamespace(messages=SimpleNamespace(create=mock.Mock(side_effect=err))))
        self.assertEqual(ctx.exception.code, "bad_key")

    def test_only_core_model_calls_the_api(self):
        for path in list((ROOT / "core").glob("*.py")) + list((ROOT / "runtime").glob("*.py")):
            text = path.read_text()
            if path.name != "model.py":
                self.assertNotIn("messages.create(", text, path.name)
                self.assertFalse(re.search(r"^\s*(import anthropic|from anthropic)", text, re.M), path.name)
        self.assertEqual((ROOT / "core" / "model.py").read_text().count("messages.create(**request)"), 1)


class Validate(unittest.TestCase):
    SLOTS = {"available": True, "verified": True, "slots": [{"id": "S1", "label": "Tue Dec 29 at 10:00 AM"},
                                                            {"id": "S2", "label": "Wed Dec 30 at 1:30 PM"}]}

    def check(self, text, channel="text", slots=()):
        return writer.validate({"decision": "write", "text": text, "slots": list(slots), "reason": ""}, channel, self.SLOTS)

    def test_open_times_are_filled_in_from_the_list_only(self):
        text, wrong = self.check("Hi {owner_first_name}, {time_1} or {time_2}? {opt_out_line}", slots=["S2", "S1"])
        self.assertEqual(wrong, [])
        self.assertEqual(text, "Hi {owner_first_name}, Wed Dec 30 at 1:30 PM or Tue Dec 29 at 10:00 AM? {opt_out_line}")
        self.assertTrue(self.check("See you {time_1}")[1])                         # a time with no chosen slot
        self.assertTrue(self.check("See you {time_1}", slots=["S9"])[1])           # a slot that is not in the list
        self.assertTrue(self.check("x {time_1}", slots=["S1", "S2", "S1"])[1])     # more than two

    def test_a_text_and_an_email_always_carry_what_they_must(self):
        self.assertTrue(self.check("Hi {owner_first_name}.")[0].endswith("{opt_out_line}"))
        mail = self.check("Hi {owner_first_name}.", channel="email")[0]
        self.assertIn("{shop_address}", mail)
        self.assertTrue(mail.endswith("{opt_out_line}"))
        self.assertEqual(self.check("Hi {owner_first_name}, this is {shop_name}.", channel="call")[0], "Hi {owner_first_name}, this is {shop_name}.")

    def test_what_a_timed_message_may_not_hold(self):
        for bad in ("", "Hi {customer_name}", "A groom from $65 {opt_out_line}", "Call 847-555-0142", "Write to a@b.example",
                    "long " * 200):
            self.assertEqual(self.check(bad)[0], "", bad[:20])
            self.assertTrue(self.check(bad)[1], bad[:20])


class Writing(base.Endpoints):
    """The writer end to end on the made-up shop, with the stub in place of the model."""

    def setUp(self):
        super().setUp()
        con = sqlite3.connect(self.shop.snapshot_path)
        con.execute("ALTER TABLE pets ADD COLUMN weight TEXT")
        con.execute("UPDATE pets SET weight = '45 lbs'")
        con.commit()
        con.close()

    def led(self):
        return ledger.Ledger(str(ledger.ledger_path(self.shop)))

    def calls(self):
        led = self.led()
        try:
            return led.calls()
        finally:
            led.close()

    def test_a_template_draft_gets_the_models_wording_and_still_waits(self):
        stub, mid = Stub(), self.ids["c1"]
        done = writer.write_one(self.shop, mid, client=stub)
        self.assertEqual((done["outcome"], done["message_id"]), ("written", mid))
        row, _ = self.ledger_row(mid)
        self.assertEqual((row["status"], row["written_by"], row["agent_note"]), ("draft", "model", "Short and plain."))
        self.assertIn("{owner_first_name}", row["text"])
        self.assertTrue(row["text"].endswith("{pet_name} suit you this week?"))          # a call: nothing appended
        m = self.message("c1")
        self.assertEqual((m["state"], m["written_by"], m["can_write"], m["agent_note"]), ("draft", "model", "", "Short and plain."))
        self.assertIn("Hi Owner1,", m["text"])                                            # names are filled in locally
        self.assertEqual(self.page()["model"]["written_by"], {"model": 1, "template": 4})
        with self.assertRaises(writer.Refused) as ctx:                                    # already written: not again
            writer.write_one(self.shop, mid, client=stub)
        self.assertEqual(ctx.exception.why, "not_writable")
        self.assertEqual(len(stub.requests), 1)

    def test_the_request_holds_a_token_and_no_name_and_is_logged_as_sent(self):
        stub = Stub()
        writer.write_one(self.shop, self.ids["c2"], client=stub)
        sent = json.dumps(stub.requests[0])
        for secret in ("Owner2", "Last2", "Pet2", "Owner1", "Last1", "Pet"):
            self.assertNotIn(secret, sent)
        user = stub.requests[0]["messages"][0]["content"]
        self.assertIn("lead: L-0001", user)
        self.assertIn("breed Poodle", user)
        self.assertIn("weight on file 45 lbs", user)
        self.assertIn("step due: first_call", user)
        self.assertIn("consent-and-opt-out", stub.requests[0]["system"][0]["text"])
        self.assertIn("Test Shop", stub.requests[0]["system"][1]["text"])
        self.assertEqual(outgoing.problems(stub.requests[0], ["Owner2", "Last2"]), [])
        log = self.calls()
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]["sent"], log[0]["outcome"], log[0]["call"], log[0]["input_tokens"]), (1, "written", "write_timed_message", 900))
        self.assertEqual(json.loads(log[0]["request"]), stub.requests[0])                 # exactly what went

    def test_the_owners_saved_feedback_goes_into_later_requests(self):
        status, _, _ = self.post(f"/api/messages/{self.ids['c1']}/reject", {"note": "Too pushy, do not say thanks"})
        self.assertEqual(status, 200)
        stub = Stub()
        writer.write_one(self.shop, self.ids["c2"], client=stub)
        self.assertIn("Too pushy, do not say thanks", stub.requests[0]["messages"][0]["content"])

    def test_a_comment_produces_a_new_draft_that_waits_again(self):
        old = self.ids["c3"]
        self.post(f"/api/messages/{old}/comment", {"note": "Shorter please, Owner3 hates long texts"})
        stub = Stub(answer({**GOOD, "text": "Hi {owner_first_name}, a quick hello from {shop_name}."}))
        done = writer.write_one(self.shop, old, client=stub)
        self.assertEqual(done["outcome"], "written")
        self.assertNotEqual(done["message_id"], old)
        user = stub.requests[0]["messages"][0]["content"]
        self.assertIn("This is a rewrite.", user)
        self.assertIn("Shorter please, {owner_first_name} hates long texts", user)        # the comment, scrubbed
        before, _ = self.ledger_row(old)
        after, _ = self.ledger_row(done["message_id"])
        self.assertEqual(before["status"], "rejected")
        self.assertTrue(before["reason"].startswith("rewritten:"))
        self.assertEqual((after["status"], after["rewrite_of"], after["written_by"], after["rewrite_requested"]), ("draft", old, "model", 0))
        m = self.message("c3")
        self.assertEqual((m["id"], m["state"]), (done["message_id"], "draft"))
        status, body, _ = self.post(f"/api/messages/{done['message_id']}/approve")         # approved by the user, guardrails run
        self.assertEqual((status, body["message"]["status"]), (200, "approved"))

    def test_ask_owner_leaves_the_draft_and_keeps_the_reason(self):
        mid = self.ids["c4"]
        before = self.ledger_row(mid)[0]["text"]
        done = writer.write_one(self.shop, mid, client=Stub(answer({"decision": "ask_owner", "text": "", "slots": [],
                                                                    "reason": "The lead may want a call back."})))
        row, _ = self.ledger_row(mid)
        self.assertEqual((done["outcome"], row["text"], row["written_by"], row["status"]), ("ask_owner", before, "template", "draft"))
        self.assertEqual(row["agent_note"], "Ask owner: The lead may want a call back.")
        led = self.led()
        try:
            self.assertNotIn(mid, writer.pending(led))                                    # a bulk run does not ask again
        finally:
            led.close()

    def test_an_unusable_answer_changes_nothing_and_is_logged(self):
        mid = self.ids["c5"]
        before = self.ledger_row(mid)[0]["text"]
        cases = (answer({**GOOD, "text": "A groom from $65 for {pet_name}"}), answer(text="not json"),
                 answer(GOOD, stop="max_tokens"), answer({**GOOD, "text": "Hi {first_name}"}))
        for canned in cases:
            with self.assertRaises(writer.Refused) as ctx:
                writer.write_one(self.shop, mid, client=Stub(canned))
            self.assertEqual(ctx.exception.why, "invalid")
        with self.assertRaises(writer.Refused) as ctx:
            writer.write_one(self.shop, mid, client=Stub(answer(text="", stop="refusal")))
        self.assertEqual(ctx.exception.why, "model_refusal")
        row, _ = self.ledger_row(mid)
        self.assertEqual((row["text"], row["written_by"]), (before, "template"))
        self.assertEqual([c["outcome"] for c in self.calls()], ["model_refusal"] + ["invalid"] * 4)

    def test_a_request_the_outgoing_check_refuses_is_not_sent_and_not_kept(self):
        memory.add(self.shop, "comment", "first_call", "call", note="Write it like you did for Last3", before="x")
        stub, mid = Stub(), self.ids["c1"]
        before = self.ledger_row(mid)[0]["text"]
        with self.assertRaises(writer.Refused) as ctx:
            writer.write_one(self.shop, mid, client=stub)
        self.assertEqual((ctx.exception.why, ctx.exception.detail), ("outgoing", ["owner_name"]))
        self.assertNotIn("Last3", ctx.exception.message)
        self.assertEqual(stub.requests, [])
        self.assertEqual(self.ledger_row(mid)[0]["text"], before)
        log = self.calls()[0]
        self.assertEqual((log["sent"], log["outcome"], log["reason"], log["request"]), (0, "refused", "owner_name", None))

    def test_a_draft_a_guardrail_blocks_is_not_written_for(self):
        with ledger.session(self.shop) as led:
            led.add_event(2, "opt_out", "typed", 1766400000, "asked to stop")
        stub = Stub()
        with self.assertRaises(writer.Refused) as ctx:
            writer.write_one(self.shop, self.ids["c2"], client=stub)
        self.assertEqual(ctx.exception.why, "guardrail")
        self.assertEqual(stub.requests, [])

    def test_no_key_means_no_call_and_the_draft_keeps_its_template(self):
        with self.assertRaises(writer.Refused) as ctx:
            writer.write_one(self.shop, self.ids["c1"])
        self.assertEqual((ctx.exception.why, ctx.exception.status), ("no_key", 409))
        self.assertEqual(self.message("c1")["written_by"], "template")
        self.assertEqual(self.message("c1")["can_write"], "first")
        self.assertEqual(self.calls(), [])

    # ── the endpoints ──
    def get(self, path, host=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers={"Host": host} if host else {})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as err:
            return err.code, err.read()

    def test_the_key_endpoints_save_test_and_remove_without_ever_returning_the_key(self):
        self.assertEqual(json.loads(self.get("/api/key")[1]), {"ok": True, "set": False, "last4": "", "model": "claude-opus-5-6"})
        status, body, _ = self.post("/api/key", {"key": "not a key"})
        self.assertEqual((status, body["why"]), (400, "bad_key"))
        self.assertEqual(self.post("/api/key", {"key": KEY, "extra": 1})[0], 400)
        self.assertEqual(self.post("/api/key/test")[1]["why"], "no_key")
        status, body, _ = self.post("/api/key", {"key": KEY})
        self.assertEqual((status, body), (200, {"ok": True, "set": True, "last4": "WXYZ"}))
        self.assertEqual(stat.S_IMODE(apikey.key_path(self.shop).stat().st_mode), 0o600)
        with ledger.session(self.shop) as led:                                             # force state.json to be rewritten
            led.start_run("test")
        for served in (self.get("/api/key")[1], self.get("/api/state")[1], self.get("/")[1], self.get("/api/model-log")[1]):
            self.assertNotIn(KEY.encode(), served)
        self.assertNotIn(KEY, (ledger.ledger_path(self.shop)).read_bytes().decode("latin-1"))
        self.assertEqual(self.get("/api-key")[0], 404)
        stub = Stub(answer(text="OK"))
        with mock.patch.object(model, "make_client", lambda shop: stub):
            status, body, _ = self.post("/api/key/test")
        self.assertEqual((status, body["ok"], body["last4"]), (200, True, "WXYZ"))
        self.assertEqual(len(stub.requests), 1)
        self.assertEqual(self.post("/api/key/remove")[1], {"ok": True, "set": False, "last4": ""})
        self.assertFalse(apikey.key_path(self.shop).exists())

    def test_the_key_endpoints_keep_the_host_and_origin_checks(self):
        self.assertEqual(self.get("/api/key", host="evil.example")[0], 403)
        self.assertEqual(self.post("/api/key", {"key": KEY}, headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.post("/api/key", {"key": KEY}, headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.post("/api/key", raw=b"key=" + KEY.encode(), headers={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.post(f"/api/messages/{self.ids['c1']}/write", headers={"Origin": "http://evil.example"})[0], 403)
        self.assertFalse(apikey.key_path(self.shop).exists())

    def test_the_write_endpoint_and_the_log(self):
        mid = self.ids["c1"]
        status, body, _ = self.post(f"/api/messages/{mid}/write")
        self.assertEqual((status, body["why"]), (409, "no_key"))
        self.assertEqual(self.post(f"/api/messages/{mid}/write", {"text": "x"})[0], 400)
        self.assertEqual(self.post("/api/messages/999/write")[0], 409)                      # no key is checked first
        apikey.save(self.shop, KEY)
        stub = Stub()
        with mock.patch.object(model, "make_client", lambda shop: stub):
            self.assertEqual(self.post("/api/messages/999/write")[0], 404)
            status, body, _ = self.post(f"/api/messages/{mid}/write")
        self.assertEqual((status, body["ok"], body["outcome"]), (200, True, "written"))
        self.assertEqual(self.message("c1")["written_by"], "model")
        log = json.loads(self.get("/api/model-log")[1])
        self.assertEqual((len(log["calls"]), log["calls"][0]["outcome"], log["calls"][0]["sent"], log["use_message_text"]), (1, "written", True, False))
        self.assertIn("lead: L-0001", log["calls"][0]["user"])
        self.assertIn("consent-and-opt-out", log["system"])
        self.assertNotIn("Owner1", json.dumps(log))


for _name in dir(base.Endpoints):          # Writing borrows the fixture, not the approval tests: those run in their own file
    if _name.startswith("test_") and _name not in Writing.__dict__:
        setattr(Writing, _name, None)


if __name__ == "__main__":
    unittest.main()
