"""Tests for applying an accepted proposal: the fixed list of settings (core/settings.py), the write and its
undo (core/changes.py), and the endpoints. A made-up shop in a temporary folder with copies of the real
shop's content files (rules, playbook, templates, tag list, catalog: content, not customer data); no model,
no Redshift. The real shop's files are never written: every test checks that at its end.

    .venv/bin/python -m unittest tests.test_apply_proposals
"""
import hashlib
import json
import shutil
import threading
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import yaml

from core import ask, changes, guardrails, ledger, outgoing, serve, settings, state
from tests import test_conversation as tc

REAL = tc.base.REAL
TEXT = "Hi {owner_first_name}, still thinking about a visit for {pet_name}? {booking_link} {opt_out_line}"
# One change per listed setting: (setting, target, value as the model writes it, the value as stored, the lines that change)
GROUP_A = [
    ("lead_window_days", "", "45", 45, 1),
    ("wait_after_shop_contact_days", "", "5 days", 5, 1),
    ("step_wait", "day_7_text", "5 days", {"days": 5}, 1),
    ("step_channel", "day_30_email", "text", "text", 1),
    ("priority_days", "new_lead.lead_age_days", "2", 2, 1),
    ("priority_tags", "asked_recently", "asks_about_price, limited_times", ["asks_about_price", "limited_times"], 1),
    ("priority_tags", "within_band", "books_multiple_dogs", ["books_multiple_dogs"], 1),
    ("slot_step_minutes", "", "60", 60, 1),
    ("list_service", "", "groom_m", "groom_m", 1),
]
GROUP_B = [
    ("step_kind", "day_30_email", "check_in", "check_in"),
    ("tag_rule", "not_booking_now", "none", "none"),
    ("tag_rule", "replies_fast", "no_nudge", "no_nudge"),
    ("template_text", "day_7_text", TEXT, TEXT),
]
# Group C: nothing here is a setting, whatever name a model gives it.
LOCKED_NAMES = ("send_hours", "skip", "consent", "opt_out", "hand_off", "price_rule", "use_message_text", "api_key", "guardrails",
                "max_turns", "frequency_cap", "shop", "company_id", "booking_link", "confirm_stop", "quote_price", "", "none")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Base(tc.Shop):
    def setUp(self):
        super().setUp()
        shutil.copy(REAL / "tags.yaml", self.shop.folder / "tags.yaml")
        self.led.close()
        real = {p: digest(p) for p in sorted(REAL.rglob("*")) if p.is_file()}
        self.addCleanup(lambda: self.assertEqual({p: digest(p) for p in real}, real, "a test wrote a real shop file"))

    def files(self):
        return {str(p.relative_to(self.shop.folder)): p.read_text() for p in sorted(Path(self.shop.folder).rglob("*")) if p.is_file()}

    def loaded(self, name):
        return yaml.safe_load((self.shop.folder / name).read_text())

    def protected(self):
        """What no proposal may move: the guardrail parts of the rules file, the locked tag rules, and every file
        that is not one of the four a setting lives in."""
        rules, tags = self.loaded("rules.yaml"), self.loaded("tags.yaml")
        return json.dumps({
            "send_hours": rules["send_hours"], "skip": rules["skip"], "hand_off": rules["hand_off"], "price_rule": rules["price_rule"],
            "locked_tags": [(t["key"], t.get("rule")) for t in tags["tags"] if t.get("rule") in settings.TAG_RULES_LOCKED],
            "statuses": tags["statuses"],
            "other_files": {k: v for k, v in self.files().items() if k not in settings.FILES.values()},
            "code": [guardrails.SKIP_REASONS, guardrails.MAX_TURNS, str(guardrails.EARLIEST_START), str(guardrails.LATEST_END)],
        }, sort_keys=True)

    def book(self):
        return ledger.Ledger(str(ledger.ledger_path(self.shop)))

    def propose(self, setting, target, raw):
        """A stored proposal, as core/ask.py stores one: the value checked by core/settings.py, as JSON."""
        value = settings.edit(self.shop, setting, target, raw).new_value
        led = self.book()
        try:
            return led.add_proposal("rule", f"Change {setting}.", "", "Change it.", setting=setting, target=target, value=json.dumps(value))
        finally:
            led.close()

    def rows(self):
        led = self.book()
        try:
            return [(p["id"], p["status"]) for p in led.proposals()], led.changes()
        finally:
            led.close()

    def refused(self, fn, *args):
        with self.assertRaises(changes.Refused) as caught:
            fn(self.shop, *args)
        return caught.exception.why


class Settings(Base):
    def test_every_listed_setting_changes_its_one_value_and_nothing_else(self):
        for setting, target, raw, stored, n in GROUP_A + [row + (None,) for row in GROUP_B]:
            edit = settings.edit(self.shop, setting, target, raw)
            self.assertEqual((edit.new_value, edit.group), (stored, settings.SETTINGS[setting][0]), setting)
            before, after = edit.text.splitlines(), edit.result.splitlines()
            if n is not None:
                self.assertEqual(len(before), len(after), setting)
                self.assertEqual(sum(1 for a, b in zip(before, after) if a != b), n, setting)
            docs = settings.read(self.shop)
            file_key = settings.SETTINGS[setting][1]
            then = {**docs, file_key: (edit.result, yaml.safe_load(edit.result))}
            self.assertEqual(settings.value_of(then, setting, target), stored, setting)
            self.assertEqual(settings._without(then[file_key][1], setting, target), settings._without(docs[file_key][1], setting, target), setting)
            self.assertEqual(self.files()[settings.FILES[file_key]], edit.text, "edit() must not write")
        self.assertEqual(sorted({s for s, *_ in GROUP_A} | {s for s, *_ in GROUP_B}), sorted(settings.SETTINGS))      # every setting is tried

    def test_comments_on_the_changed_line_and_every_other_line_stay(self):
        edit = settings.edit(self.shop, "step_wait", "first_call", "10 minutes")
        line = next(l for l in edit.result.splitlines() if "wait: {minutes: 10}" in l)
        self.assertIn("# \"within 5 minutes\" is recorded as a rule", line)
        edit = settings.edit(self.shop, "priority_days", "recent_lead.lead_age_days", "10")
        self.assertIn("    - id: recent_lead              # history: 5% to 11%\n      lead_age_days: 10\n", edit.result)

    def test_nothing_of_group_c_is_a_setting(self):
        before = self.files()
        for name in LOCKED_NAMES:
            with self.assertRaises(settings.Bad, msg=name):
                settings.edit(self.shop, name, "", "x")
            self.assertNotIn(name, settings.SETTINGS)
        for key, value in (("complained_before", "none"), ("asked_not_to_contact", "none"), ("asks_about_price", "none"),
                           ("replies_fast", "hand_off"), ("replies_fast", "confirm_stop"), ("replies_fast", "quote_price")):
            with self.assertRaises(settings.Bad) as caught:
                settings.edit(self.shop, "tag_rule", key, value)
            self.assertEqual(str(caught.exception), settings.LOCKED, key)
        for target in ("first_call", "text_after_call"):          # a first contact stays one
            with self.assertRaises(settings.Bad):
                settings.edit(self.shop, "step_kind", target, "nudge")
        with self.assertRaises(settings.Bad):
            settings.edit(self.shop, "step_kind", "day_7_text", "first_contact")
        self.assertEqual(self.files(), before)
        self.assertNotIn("shop.yaml", settings.FILES.values())
        self.assertNotIn("services.yaml", settings.FILES.values())

    def test_a_value_of_the_wrong_type_or_outside_its_limits_is_refused(self):
        before = self.files()
        for setting, target, raw in (
                ("lead_window_days", "", "0"), ("lead_window_days", "", "366"), ("lead_window_days", "", "soon"), ("lead_window_days", "", ""),
                ("lead_window_days", "", "90"),                                   # already that value
                ("wait_after_shop_contact_days", "", "31"), ("wait_after_shop_contact_days", "", "-1"),
                ("step_wait", "day_7_text", "soon"), ("step_wait", "day_7_text", "400 days"), ("step_wait", "nope", "5 days"), ("step_wait", "", "5 days"),
                ("step_channel", "day_7_text", "pigeon"), ("step_channel", "day_7_text", "whatsapp"),
                ("priority_days", "new_lead.lead_age_days", "0"), ("priority_days", "new_lead.pet_with_weight", "3"),
                ("priority_days", "pet_and_weight.wrote_within_days", "3"), ("priority_days", "nope.lead_age_days", "3"),
                ("priority_tags", "asked_recently", "not_a_tag"), ("priority_tags", "asked_recently", ""), ("priority_tags", "new_lead", "limited_times"),
                ("slot_step_minutes", "", "25"), ("slot_step_minutes", "", "1"), ("list_service", "", "not_a_service"),
                ("tag_rule", "no_such_tag", "no_nudge"), ("tag_rule", "replies_fast", "prefer_slots"), ("tag_rule", "replies_fast", "always_text"),
                ("template_text", "day_7_text", ""), ("template_text", "day_7_text", "x" * 601), ("template_text", "nope", TEXT),
                ("template_text", "day_7_text", "Hi {owner_last_name}"), ("template_text", "day_7_text", "Hi {pet_name"),
                ("template_text", "day_7_text", "Call 312-555-0142 {opt_out_line}"), ("template_text", "day_7_text", "Write to a@b.example"),
                ("template_text", "day_7_text", "Only $20 this week"), ("template_text", "day_7_text", "Now 20% off")):
            with self.assertRaises(settings.Bad, msg=(setting, target, raw)):
                settings.edit(self.shop, setting, target, raw)
        self.assertEqual(self.files(), before)

    def test_a_change_that_would_leave_the_files_unusable_is_refused(self):
        rules = self.shop.folder / "rules.yaml"
        rules.write_text(rules.read_text().replace('start: "09:00"', 'start: "05:00"'))        # hours wider than the code allows
        with self.assertRaises(settings.Bad):
            settings.edit(self.shop, "lead_window_days", "", "45")

    def test_the_list_for_the_model_passes_the_outgoing_check_and_names_what_is_fixed(self):
        text = settings.describe(self.shop)
        self.assertIsNone(outgoing._PHONE.search(text))
        self.assertIsNone(outgoing._EMAIL.search(text))
        for name in settings.SETTINGS:
            self.assertIn(f"- {name}", text)
        self.assertIn("Fixed in code, never changed from here", text)
        self.assertNotIn("complained_before", text.split("tag_rule")[1].split("\n")[0])      # a locked tag is not offered
        for word in ("lead window", "wait before a step", "channel", "placeholder text"):
            self.assertIn(word, settings.CAN_CHANGE)

    def test_the_modules_that_read_do_not_write(self):
        for module in (settings, ask):
            source = Path(module.__file__).read_text()
            for call in ("write_text", "open(", ".replace(path", "tmp.replace", "os.replace"):
                self.assertNotIn(call, source, (module.__name__, call))
            imports = [line for line in source.splitlines() if line.lstrip().startswith(("import ", "from "))]
            self.assertFalse([line for line in imports if "changes" in line], module.__name__)      # the writer is never imported
        source = Path(changes.__file__).read_text()
        self.assertEqual(source.count("write_text"), 1)            # the one write, in _write
        for call in ("model.send", "messages.create", "shop.yaml\").write", "guardrails"):
            self.assertNotIn(call, source.split('"""', 2)[2], call)


class Apply(Base):
    def test_group_a_is_applied_on_accept_logged_and_undone_byte_for_byte(self):
        for setting, target, raw, stored, _ in GROUP_A:
            before, fixed = self.files(), self.protected()
            pid = self.propose(setting, target, raw)
            out = changes.accept(self.shop, pid)
            self.assertEqual((out["status"], out["applied"]["new"]), ("accepted", settings.show(setting, stored)), setting)
            self.assertEqual(settings.value_of(settings.read(self.shop), setting, target), stored, setting)
            after = self.files()
            self.assertEqual([k for k in before if before[k] != after[k]], [settings.FILES[settings.SETTINGS[setting][1]]], setting)
            self.assertEqual(self.protected(), fixed, setting)
            row = self.rows()[1][-1]
            self.assertEqual((row["proposal_id"], row["setting"], row["target"], json.loads(row["new_value"]), row["undone_at"], row["actor"]),
                             (pid, setting, target, stored, None, "user"))
            self.assertEqual(json.loads(row["old_value"]), settings.value_of(
                {k: (v, yaml.safe_load(v)) for k, v in ((key, before[name]) for key, name in settings.FILES.items())}, setting, target))
            self.assertTrue(row["applied_at"] > 0 and "→" in row["summary"])
            page = json.loads(state.state_path(self.shop).read_text())
            self.assertEqual((page["changes"][0]["id"], page["changes"][0]["can_undo"], page["changes"][0]["undone"]),
                             (row["id"], True, False))
            self.assertEqual(self.refused(changes.accept, pid), "not_waiting")
            done = changes.undo(self.shop, row["id"])
            self.assertTrue(done["undone"])
            self.assertEqual(self.files(), before, setting)                       # byte for byte, comments included
            self.assertEqual(self.refused(changes.undo, row["id"]), "already_undone")
            self.assertEqual(json.loads(state.state_path(self.shop).read_text())["changes"][0]["undone"], True)
        self.assertEqual([status for _, status in self.rows()[0]], ["accepted"] * len(GROUP_A))      # an undo keeps the record

    def test_group_b_writes_nothing_until_the_second_screen_is_confirmed(self):
        for setting, target, raw, stored in GROUP_B:
            before, fixed = self.files(), self.protected()
            pid = self.propose(setting, target, raw)
            out = changes.accept(self.shop, pid)
            self.assertEqual((out["status"], out["needs_confirm"], out["preview"]["group"]), ("proposed", True, "B"), setting)
            self.assertEqual(out["preview"]["new"], settings.show(setting, stored))
            self.assertTrue(out["preview"]["old"] and out["preview"]["title"] and out["preview"]["file"])
            self.assertTrue(all(isinstance(t["count"], int) and t["label"] for t in out["preview"]["touches"]))
            self.assertTrue(out["preview"]["touches"], setting)
            self.assertEqual(self.files(), before, setting)
            self.assertNotIn(pid, [c["proposal_id"] for c in self.rows()[1]])
            self.assertEqual(self.refused(changes.confirm, pid, "not-what-was-shown"), "stale")
            self.assertEqual(self.files(), before)
            done = changes.confirm(self.shop, pid, out["preview"]["seen"])
            self.assertEqual(done["status"], "accepted")
            self.assertEqual(settings.value_of(settings.read(self.shop), setting, target), stored, setting)
            self.assertEqual(self.protected(), fixed, setting)
            changes.undo(self.shop, done["applied"]["change_id"])
            self.assertEqual(self.files(), before, setting)

    def test_the_second_screen_counts_the_leads_it_touches(self):
        pid = self.propose("template_text", "first_call", TEXT)           # the four leads each have a first-call draft waiting
        touches = {t["label"]: t["count"] for t in changes.accept(self.shop, pid)["preview"]["touches"]}
        self.assertEqual(sorted(touches.values()), [0, 4])
        self.assertIn("Drafts of this step already waiting (they keep their wording)", touches)
        led = self.book()
        led.set_tags(1, [{"tag": "not_booking_now", "confidence": "high", "evidence_message_id": None}], origin="real")
        led.set_tags(2, [{"tag": "not_booking_now", "confidence": "high", "evidence_message_id": None}], origin="simulated")
        led.close()
        pid = self.propose("tag_rule", "not_booking_now", "none")
        touches = changes.accept(self.shop, pid)["preview"]["touches"]
        self.assertEqual(touches[0], {"label": "Leads that carry this tag (real rows)", "count": 1})
        self.assertEqual(len(touches), 2)

    def test_the_file_changed_between_the_screen_and_the_confirmation(self):
        pid = self.propose("step_kind", "day_30_email", "check_in")
        seen = changes.accept(self.shop, pid)["preview"]["seen"]
        book = self.shop.folder / "playbooks" / "new-lead.yaml"
        book.write_text(book.read_text().replace("wait: {days: 30}\n    kind: nudge", "wait: {days: 30}\n    kind: check_in"))
        self.assertEqual(self.refused(changes.confirm, pid, seen), "cannot_apply")       # it already stands at that value
        self.assertEqual(self.rows()[0], [(pid, "proposed")])
        self.assertEqual(changes.decline(self.shop, pid)["status"], "declined")

    def test_an_undo_is_refused_once_the_setting_was_changed_again(self):
        first = changes.accept(self.shop, self.propose("lead_window_days", "", "45"))["applied"]["change_id"]
        second = changes.accept(self.shop, self.propose("lead_window_days", "", "30"))["applied"]["change_id"]
        page = json.loads(state.state_path(self.shop).read_text())
        self.assertEqual([(c["id"], c["can_undo"]) for c in page["changes"]], [(second, True), (first, False)])
        self.assertEqual(self.refused(changes.undo, first), "changed_since")
        self.assertEqual(self.loaded("rules.yaml")["lead_follow_up"]["window_days"], 30)
        changes.undo(self.shop, second)
        changes.undo(self.shop, first)
        self.assertEqual(self.loaded("rules.yaml")["lead_follow_up"]["window_days"], 90)
        self.assertEqual(self.refused(changes.undo, 99), "not_found")

    def test_an_undo_after_a_hand_edit_of_the_layout_still_restores_the_value(self):
        change = changes.accept(self.shop, self.propose("step_wait", "day_7_text", "5 days"))["applied"]["change_id"]
        book = self.shop.folder / "playbooks" / "new-lead.yaml"
        book.write_text(book.read_text().replace("wait: {days: 5}", "wait: { days: 5 }"))
        changes.undo(self.shop, change)
        self.assertEqual(next(s for s in self.loaded("playbooks/new-lead.yaml")["steps"] if s["id"] == "day_7_text")["wait"], {"days": 7})

    def test_a_proposal_from_before_or_a_note_is_recorded_and_applies_nothing(self):
        led = self.book()
        old = led.add_proposal("rule", "Change it to up to 3 months.", "", "change it to up to 3 months")       # free text, as before
        note = led.add_proposal("memory", "The owner prefers short texts.")
        led.close()
        before = self.files()
        for pid in (old, note):
            out = changes.accept(self.shop, pid)
            self.assertEqual((out["status"], out["applied"], out["note"]), ("accepted", None, changes.RECORD_ONLY))
        self.assertEqual((self.files(), self.rows()[1]), (before, []))
        page = json.loads(state.state_path(self.shop).read_text())
        self.assertEqual([(p["applies"], p["status"]) for p in page["proposals"]], [(False, "accepted")] * 2)
        self.assertEqual(self.refused(changes.confirm, note, "x"), "not_waiting")
        self.assertEqual(self.refused(changes.accept, 99), "not_found")

    def test_a_stored_value_is_checked_again_when_it_is_accepted(self):
        led = self.book()
        ids = [led.add_proposal("rule", "x", setting=s, target=t, value=v) for s, t, v in (
            ("send_hours", "", '"00:00"'), ("lead_window_days", "", "9999"), ("tag_rule", "replies_fast", '"hand_off"'),
            ("tag_rule", "complained_before", '"none"'), ("lead_window_days", "", "not json"), ("step_kind", "first_call", '"nudge"'))]
        led.close()
        before, fixed = self.files(), self.protected()
        for pid in ids:
            self.assertEqual(self.refused(changes.accept, pid), "cannot_apply")
            self.assertEqual(self.refused(changes.confirm, pid, "x"), "cannot_apply")
        self.assertEqual((self.files(), self.protected(), self.rows()[1]), (before, fixed, []))
        self.assertEqual({status for _, status in self.rows()[0]}, {"proposed"})

    def test_only_the_four_listed_files_can_be_written(self):
        edit = settings.edit(self.shop, "lead_window_days", "", "45")
        for name in ("shop.yaml", "services.yaml", "attitudes.yaml", "memory/feedback.jsonl", "../other/rules.yaml"):
            moved = settings.Edit(**{**edit.__dict__, "path": self.shop.folder / name})
            with self.assertRaises(changes.Refused):
                changes._write(self.shop, moved)
        self.assertFalse((self.shop.folder / "shop.yaml").exists())


class Endpoints(Base):
    def setUp(self):
        super().setUp()
        self.ran = []
        patcher = mock.patch("core.planner.run", lambda shop, **kw: self.ran.append("plan"))       # the made-up snapshot has no lead tables
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server = serve.make_server(self.shop, port=0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def send(self, path, body=None, headers=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=json.dumps({} if body is None else body).encode(),
                                     method="POST", headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as err:
            data = err.read()
            err.close()
            return err.code, (json.loads(data) if data.startswith(b"{") else {})

    def test_accept_applies_group_a_rebuilds_and_undo_puts_it_back(self):
        before = self.files()
        pid = self.propose("lead_window_days", "", "45")
        status, body = self.send(f"/api/proposals/{pid}/accept")
        self.assertEqual((status, body["status"], body["applied"]["summary"]), (200, "accepted", "Lead window: 90 days → 45 days"))
        self.assertEqual((body["in_task"], self.ran), (4, ["plan"]))
        self.assertEqual(self.loaded("rules.yaml")["lead_follow_up"]["window_days"], 45)
        status, body = self.send(f"/api/changes/{body['applied']['change_id']}/undo")
        self.assertEqual((status, body["undone"], self.ran), (200, True, ["plan", "plan"]))
        self.assertEqual(self.files(), before)
        self.assertEqual(self.send("/api/changes/1/undo")[0], 409)
        self.assertEqual(self.send("/api/changes/9/undo")[0], 404)
        self.assertEqual(self.send("/api/changes/1/undo", {"x": 1})[0], 400)

    def test_group_b_needs_the_second_request(self):
        before = self.files()
        pid = self.propose("template_text", "day_7_text", TEXT)
        status, body = self.send(f"/api/proposals/{pid}/accept")
        self.assertEqual((status, body["needs_confirm"], self.files(), self.ran), (200, True, before, []))
        self.assertEqual(self.send(f"/api/proposals/{pid}/confirm")[0], 400)                    # no `seen`
        self.assertEqual(self.send(f"/api/proposals/{pid}/confirm", {"seen": 5})[0], 400)
        self.assertEqual(self.send(f"/api/proposals/{pid}/confirm", {"seen": "other"})[0], 409)
        self.assertEqual(self.files(), before)
        status, done = self.send(f"/api/proposals/{pid}/confirm", {"seen": body["preview"]["seen"]})
        self.assertEqual((status, done["status"], self.ran), (200, "accepted", ["plan"]))
        self.assertEqual(self.loaded("playbooks/new-lead-templates.yaml")["templates"]["day_7_text"], TEXT)

    def test_the_write_checks_hold(self):
        before = self.files()
        pid = self.propose("lead_window_days", "", "45")
        for path in (f"/api/proposals/{pid}/accept", f"/api/proposals/{pid}/confirm", "/api/changes/1/undo"):
            self.assertEqual(self.send(path, headers={"Host": "evil.example"})[0], 403)
            self.assertEqual(self.send(path, headers={"Origin": "http://evil.example"})[0], 403)
            self.assertEqual(self.send(path, headers={"Sec-Fetch-Site": "cross-site"})[0], 403)
            self.assertEqual(self.send(path, headers={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.send(f"/api/proposals/{pid}/apply")[0], 404)
        self.assertEqual((self.files(), self.ran), (before, []))


if __name__ == "__main__":
    import unittest
    unittest.main()
