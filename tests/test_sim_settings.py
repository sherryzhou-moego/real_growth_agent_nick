"""Tests for the page's editor of the simulator's customers: core/simedit.py and its endpoint
GET and POST /api/simulation/customers (core/serve.py). A made-up shop in a temporary folder holds a copy
of the real shop's attitudes.yaml and tags.yaml (content, not customer data). The real file is never
written; no model, no ledger, no Redshift.

    .venv/bin/python -m unittest tests.test_sim_settings
"""
import inspect
import json
import shutil
import threading
import urllib.error
import urllib.request
from pathlib import Path

import yaml

from core import serve, simedit, simulator
from tests import test_approval as base

PATH = "/api/simulation/customers"


def customer(**changes):
    one = {"key": "likes_mornings", "label": "Likes mornings", "reply": True, "weight": 2, "books": True,
           "picks_up_call": True, "reply_minutes": 7, "quiet_after": 0, "first_message": "",
           "background": "You work from home.", "wants": "A morning appointment.", "situation": "Afternoons never work.",
           "how_they_reply": "Ask for a morning time and take it when one is offered.",
           "reaches": {"tags": ["limited_times"], "status": "neutral", "complaint": False}}
    one.update(changes)
    return one


class Editor(base.TempShop):
    def setUp(self):
        super().setUp()
        for f in ("attitudes.yaml", "tags.yaml"):
            shutil.copy(base.REAL / f, self.shop.folder / f)
        self.file = self.shop.folder / "attitudes.yaml"
        self.real = (base.REAL / "attitudes.yaml").read_bytes()
        self.addCleanup(lambda: self.assertEqual((base.REAL / "attitudes.yaml").read_bytes(), self.real))

    def doc(self):
        return yaml.safe_load(self.file.read_text())

    def keys(self):
        return [a["key"] for a in self.doc()["attitudes"]]

    def refused(self, body, word=""):
        before = self.file.read_bytes()
        with self.assertRaises(simedit.Bad) as caught:
            simedit.save(self.shop, body)
        self.assertEqual(self.file.read_bytes(), before)
        self.assertFalse(self.file.with_suffix(".yaml.tmp").exists())
        if word:
            self.assertIn(word, str(caught.exception))
        return str(caught.exception)


class View(Editor):
    def test_every_customer_of_the_file_is_shown_with_every_field(self):
        seen = simedit.view(self.shop)
        raw = self.doc()
        self.assertEqual([c["key"] for c in seen["customers"]], [a["key"] for a in raw["attitudes"]])
        self.assertEqual(seen["settings"], simulator.load_settings(self.shop))
        for c in seen["customers"]:
            self.assertEqual(set(c), set(simedit.FIELDS) | {"by_hand"})
            self.assertFalse(c["by_hand"])
        self.assertEqual(len(seen["tags"]), 18)
        self.assertEqual(len(seen["statuses"]), 5)
        self.assertEqual(seen["file"], "shops/test-shop/attitudes.yaml")

    def test_every_customer_of_the_real_file_passes_the_check_as_the_page_would_send_it(self):
        for c in simedit.view(self.shop)["customers"]:
            c.pop("by_hand")
            self.assertEqual(simedit.clean(c, self.shop), c)

    def test_text_is_masked(self):
        text = self.file.read_text().replace("You work Monday to Friday", "Call 555-123-4567 or a@b.co. You work Monday to Friday")
        self.file.write_text(text)
        first = simedit.view(self.shop)["customers"][0]["background"]
        self.assertIn("[phone]", first)
        self.assertIn("[email]", first)
        self.assertNotIn("4567", first)


class Save(Editor):
    def test_a_setting_changes_its_own_line_and_nothing_else(self):
        before = self.file.read_text().splitlines()
        out = simedit.save(self.shop, {"settings": {"leads": 12, "reply_share": 0.5}})
        self.assertEqual(out["settings"], {"leads": 12, "reply_share": 0.5})
        self.assertEqual(simulator.load_settings(self.shop), {"leads": 12, "reply_share": 0.5})
        after = self.file.read_text().splitlines()
        changed = [b for a, b in zip(before, after) if a != b]
        self.assertEqual((len(before), changed), (len(after), ["  leads: 12", "  reply_share: 0.5"]))

    def test_an_unchanged_setting_keeps_its_line_and_comment(self):
        before = self.file.read_text()
        simedit.save(self.shop, {"settings": {"leads": 24, "reply_share": 0.9}})
        self.assertEqual(self.file.read_text(), before)

    def test_editing_one_customer_leaves_every_other_line_as_written(self):
        before = self.file.read_text()
        old = self.doc()["attitudes"]
        one = next(c for c in simedit.view(self.shop)["customers"] if c["key"] == "asks_price")
        one.pop("by_hand")
        one.update(weight=5, wants="A clear price: nothing else, first.", books=False)
        simedit.save(self.shop, {"customer": one, "replaces": "asks_price"})
        after, new = self.file.read_text(), self.doc()["attitudes"]
        self.assertEqual([a for a in new if a["key"] != "asks_price"], [a for a in old if a["key"] != "asks_price"])
        got = simedit.tidy(next(a for a in new if a["key"] == "asks_price"))
        self.assertEqual((got["weight"], got["wants"], got["books"]), (5, "A clear price: nothing else, first.", False))
        self.assertEqual(self.keys(), [a["key"] for a in old])
        # The header, the section comments and the other customers' lines are all still there, in order.
        head = before[:before.index("  - key: asks_price")]
        tail = before[before.index("  - key: named_groomer"):]
        self.assertTrue(after.startswith(head) and after.endswith(tail))
        self.assertEqual(before.count("# ──"), after.count("# ──"))

    def test_a_new_customer_goes_to_the_end_and_can_be_renamed_and_removed(self):
        before = self.file.read_text()
        out = simedit.save(self.shop, {"customer": customer(), "replaces": None})
        self.assertEqual(out["customers"][-1]["key"], "likes_mornings")
        self.assertTrue(self.file.read_text().startswith(before))
        self.assertEqual(len(simulator.load_attitudes(self.shop)), 23)
        simedit.save(self.shop, {"customer": customer(key="likes_early", how_they_reply="x " * 200), "replaces": "likes_mornings"})
        self.assertEqual(self.keys()[-1], "likes_early")
        self.assertEqual(simedit.view(self.shop)["customers"][-1]["how_they_reply"], ("x " * 200).strip())
        simedit.save(self.shop, {"remove": "likes_early"})
        self.assertEqual(self.file.read_text(), before)

    def test_removing_a_customer_keeps_the_section_comment_above_it(self):
        before = self.file.read_text()
        simedit.save(self.shop, {"remove": "saturday_mornings"})
        after = self.file.read_text()
        self.assertNotIn("saturday_mornings", self.keys())
        self.assertEqual(len(self.keys()), 21)
        self.assertEqual(before.count("# ──"), after.count("# ──"))
        self.assertLess(after.index("customers who book"), after.index("- key: asks_price"))

    def test_text_that_yaml_would_misread_comes_back_as_typed(self):
        for text in ("yes", "Price: about 40 # not sure", "- starts with a dash", "'quoted' and \"double\"", "ends with colon:",
                     "{groomer} was great", "a\\b", "Très bien, ça va"):
            simedit.save(self.shop, {"customer": customer(label=text[:60], wants=text), "replaces": None})
            last = simedit.view(self.shop)["customers"][-1]
            self.assertEqual((last["label"], last["wants"]), (text, text))
            simedit.save(self.shop, {"remove": "likes_mornings"})

    def test_a_file_laid_out_another_way_is_written_whole_and_still_loads(self):
        doc = self.doc()
        self.file.write_text("# my note on top\n" + yaml.safe_dump(doc, sort_keys=True))
        simedit.save(self.shop, {"customer": customer(), "replaces": None})
        self.assertTrue(self.file.read_text().startswith("# my note on top\n"))
        self.assertEqual(len(simulator.load_attitudes(self.shop)), 23)
        self.assertEqual([simedit.tidy(a) for a in self.doc()["attitudes"][:22]], [simedit.tidy(a) for a in doc["attitudes"]])

    def test_the_simulator_deals_from_the_saved_file(self):
        simedit.save(self.shop, {"customer": customer(weight=100), "replaces": None})
        simedit.save(self.shop, {"settings": {"leads": 40}})
        cards = simulator.deck(simulator.load_attitudes(self.shop), 40, simulator.load_settings(self.shop)["reply_share"])
        self.assertEqual(len(cards), 40)
        self.assertGreater(sum(a["key"] == "likes_mornings" for a in cards), 5)


class Refusals(Editor):
    def test_the_request_must_be_one_known_thing(self):
        for body in ([], "x", {}, {"file": "rules.yaml"}, {"settings": {"leads": 5}, "remove": "angry"},
                     {"remove": "angry", "replaces": "angry"}, {"customer": customer(), "path": "../rules.yaml"},
                     {"attitudes": []}):
            self.refused(body)

    def test_settings_outside_their_limits(self):
        for bad in ({}, {"leads": 0}, {"leads": 201}, {"leads": 2.5}, {"leads": "5"}, {"leads": True}, {"reply_share": 1.01},
                    {"reply_share": -0.1}, {"reply_share": "0.5"}, {"reply_share": float("nan")}, {"seed": 1}, [1]):
            self.refused({"settings": bad})

    def test_a_customers_fields(self):
        for change in ({"key": "Has Space"}, {"key": "x"}, {"key": "../etc"}, {"key": 5}, {"label": ""}, {"label": "x" * 61},
                       {"label": 3}, {"weight": -1}, {"weight": 101}, {"weight": "3"}, {"weight": True}, {"reply": "yes"},
                       {"books": 1}, {"picks_up_call": None}, {"reply_minutes": -1}, {"reply_minutes": 10081},
                       {"reply_minutes": 1.5}, {"quiet_after": 21}, {"first_message": "x" * 301}, {"wants": "x" * 601},
                       {"background": ["a"]}, {"situation": "ask {owner_first_name}"}, {"wants": "a } b"},
                       {"wants": "bell \x07"}, {"reaches": []}, {"reaches": {"tags": [], "status": ""}},
                       {"reaches": {"tags": ["not_a_tag"], "status": "", "complaint": False}},
                       {"reaches": {"tags": [], "status": "furious", "complaint": False}},
                       {"reaches": {"tags": ["limited_times"] * 2, "status": "", "complaint": False}},
                       {"reaches": {"tags": [], "status": "", "complaint": "no"}},
                       {"reaches": {"tags": [], "status": "", "complaint": False, "extra": 1}},
                       {"reply": False}, {"brief": "an old field"}, {"says": ["hi"]}):
            self.refused({"customer": customer(**change), "replaces": None})
        empty = customer(background="", wants="", situation="  ", how_they_reply="")
        self.refused({"customer": empty, "replaces": None}, "Describe")
        short = customer()
        del short["weight"]
        self.refused({"customer": short, "replaces": None}, "Missing")

    def test_a_phone_or_an_email_is_refused_and_not_repeated(self):
        said = self.refused({"customer": customer(situation="Call me on 555-123-4567."), "replaces": None}, "phone")
        self.assertNotIn("4567", said)
        said = self.refused({"customer": customer(first_message="write to someone@example.com"), "replaces": None}, "email")
        self.assertNotIn("example", said)

    def test_keys_and_the_last_customer(self):
        self.refused({"customer": customer(key="angry"), "replaces": None}, "already")
        self.refused({"customer": customer(key="angry"), "replaces": "unhappy"}, "already")
        self.refused({"customer": customer(), "replaces": "nobody"}, "no such")
        self.refused({"remove": "nobody"}, "no such")
        self.refused({"remove": 3})
        self.file.write_text(yaml.safe_dump({"attitudes": [customer()]}))
        self.refused({"remove": "likes_mornings"}, "At least one")

    def test_weights_cannot_all_be_zero(self):
        self.file.write_text(yaml.safe_dump({"attitudes": [customer(), customer(key="quiet", reply=False, books=False)]}))
        self.refused({"customer": customer(weight=0), "replaces": "likes_mornings"}, "weight 0")
        self.refused({"customer": customer(key="quiet", reply=False, books=False, weight=0), "replaces": "quiet"}, "weight 0")
        simedit.save(self.shop, {"customer": customer(key="second", weight=0), "replaces": None})      # one of two may be 0
        self.assertEqual(self.keys(), ["likes_mornings", "quiet", "second"])

    def test_too_many_customers(self):
        self.file.write_text(yaml.safe_dump({"attitudes": [customer(key=f"kind_{i}") for i in range(simedit.MAX_KINDS)]}))
        self.refused({"customer": customer(), "replaces": None}, "At most")

    def test_a_customer_with_an_older_field_is_not_saved_over_but_can_be_removed(self):
        self.file.write_text(yaml.safe_dump({"attitudes": [customer(), {"key": "old", "brief": "An older entry.", "count": 2}]}))
        self.assertEqual([c["by_hand"] for c in simedit.view(self.shop)["customers"]], [False, True])
        self.refused({"customer": customer(key="old"), "replaces": "old"}, "by hand")
        simedit.save(self.shop, {"customer": customer(weight=4), "replaces": "likes_mornings"})
        self.assertEqual(self.doc()["attitudes"][1], {"key": "old", "brief": "An older entry.", "count": 2})
        simedit.save(self.shop, {"remove": "old"})
        self.assertEqual(self.keys(), ["likes_mornings"])

    def test_a_file_the_simulator_cannot_load_is_not_saved_over(self):
        self.file.write_text("attitudes: [\n")
        self.refused({"settings": {"leads": 5}}, "by hand")
        self.file.write_text("attitudes:\n  - label: no key\n")
        self.refused({"settings": {"leads": 5}}, "by hand")
        self.file.unlink()
        with self.assertRaises(simedit.Bad):
            simedit.save(self.shop, {"settings": {"leads": 5}})

    def test_the_new_text_is_read_by_the_simulators_loader_before_it_is_written(self):
        source = inspect.getsource(simedit._usable)
        self.assertIn("simulator.attitudes_of", source)
        self.assertIn("simulator.settings_of", source)
        self.assertLess(inspect.getsource(simedit.save).index("_usable("), inspect.getsource(simedit.save).index("tmp.replace("))
        with self.subTest("a text it cannot use is refused"):
            original = simedit._block
            simedit._block = lambda one, indent: f"{indent}- label: lost the key\n"
            self.addCleanup(setattr, simedit, "_block", original)
            self.refused({"customer": customer(), "replaces": None}, "could not be written")

    def test_the_module_writes_one_file_and_calls_no_model(self):
        source = inspect.getsource(simedit)
        self.assertEqual(source.count("write_text("), 1)
        self.assertEqual(source.count(".replace(path)"), 1)
        self.assertIn("path = shop.folder / simulator.FILE_NAME", source)
        for word in ("model.send", "ledger", "rules.yaml", "import model", "open("):
            self.assertNotIn(word, source.split('"""', 2)[2])
        others = {p.name: p.read_bytes() for p in Path(self.shop.folder).rglob("*") if p.is_file() and p.name != "attitudes.yaml"}
        simedit.save(self.shop, {"customer": customer(), "replaces": None})
        simedit.save(self.shop, {"settings": {"leads": 3}})
        after = {p.name: p.read_bytes() for p in Path(self.shop.folder).rglob("*") if p.is_file() and p.name != "attitudes.yaml"}
        self.assertEqual(others, after)


class Endpoint(Editor):
    def setUp(self):
        super().setUp()
        self.server = serve.make_server(self.shop, port=0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, body=None, headers=None, path=PATH):
        head = {**({"Content-Type": "application/json"} if body is not None else {}), **(headers or {})}
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=None if body is None else json.dumps(body).encode(),
                                     method="GET" if body is None else "POST", headers=head)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as err:
            data = err.read()
            return err.code, (json.loads(data) if data.startswith(b"{") else {})

    def test_read_then_save_then_read(self):
        status, seen = self.call()
        self.assertEqual((status, seen["ok"], len(seen["customers"])), (200, True, 22))
        status, out = self.call({"customer": customer(), "replaces": None})
        self.assertEqual((status, out["ok"], len(out["customers"])), (200, True, 23))
        status, out = self.call({"settings": {"reply_share": 0.25}})
        self.assertEqual((status, out["settings"]["reply_share"]), (200, 0.25))
        status, out = self.call({"remove": "likes_mornings"})
        self.assertEqual((status, len(out["customers"])), (200, 22))
        self.assertEqual(self.call()[1]["settings"], {"leads": 24, "reply_share": 0.25})

    def test_a_bad_save_is_answered_400_and_writes_nothing(self):
        before = self.file.read_bytes()
        for body in ({"customer": customer(weight=-3), "replaces": None}, {"remove": "nobody"}, {"settings": {"leads": 0}},
                     {"file": "rules.yaml", "settings": {"leads": 3}}, []):
            status, out = self.call(body)
            self.assertEqual((status, out["ok"], out["why"]), (400, False, "bad_customers"))
        self.assertEqual(self.file.read_bytes(), before)

    def test_requests_from_elsewhere_are_refused(self):
        before = self.file.read_bytes()
        body = {"settings": {"leads": 3}}
        self.assertEqual(self.call(headers={"Host": "evil.example"})[0], 403)
        for headers in ({"Host": "evil.example"}, {"Origin": "http://evil.example"}, {"Sec-Fetch-Site": "cross-site"}):
            self.assertEqual(self.call(body, headers)[0], 403)
        self.assertEqual(self.call(body, {"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.call(body, path=PATH + "/rules.yaml")[0], 404)
        self.assertEqual(self.call(path=PATH + "/x")[0], 404)
        self.assertEqual(self.file.read_bytes(), before)

    def test_the_endpoint_only_calls_the_editor(self):
        source = inspect.getsource(serve.Handler._sim_customers)
        self.assertIn("simedit.save(self.shop, body)", source)
        for word in ("write_text", "open(", "planner", "model."):
            self.assertNotIn(word, source)
