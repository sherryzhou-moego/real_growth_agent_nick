"""The settings dialog's two real rules: the lead window and the wait after the shop's last contact.
They are two lines of the shop's rules.yaml (lead_follow_up). A copy of the rules file in a temporary
folder is changed; the real file, the snapshot, the ledger and the plan are never touched."""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import yaml

from core import content, leads, serve
from core.shop import ROOT, Shop

SHOP = Shop(slug="test-shop", name="Test Shop", company_id=1, business_id=2, timezone="America/Chicago")
REAL_RULES = ROOT / "shops" / "liberty-dog-spa" / "rules.yaml"


class TempShop(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        folder = Path(self.tmp.name) / SHOP.slug
        folder.mkdir()
        self.rules = folder / "rules.yaml"
        self.rules.write_text(REAL_RULES.read_text())
        patcher = mock.patch("core.shop.SHOPS_DIR", Path(self.tmp.name))
        patcher.start()
        self.addCleanup(patcher.stop)

    def section(self):
        return yaml.safe_load(self.rules.read_text())["lead_follow_up"]


class SaveFollowUp(TempShop):
    def test_the_shops_file_has_the_users_decision(self):
        self.assertEqual(leads.follow_up_rules(yaml.safe_load(REAL_RULES.read_text())),
                         {"window_days": 90, "wait_after_shop_contact_days": 3})

    def test_only_the_two_numbers_change_and_every_other_line_stays(self):
        before = self.rules.read_text()
        out = content.save_follow_up(SHOP, {"window_days": 30})
        self.assertEqual(out, {"window_days": 30, "wait_after_shop_contact_days": 3})
        out = content.save_follow_up(SHOP, {"wait_after_shop_contact_days": 5})
        self.assertEqual((out, self.section()), ({"window_days": 30, "wait_after_shop_contact_days": 5},) * 2)
        after = self.rules.read_text()
        changed = [(a, b) for a, b in zip(before.splitlines(), after.splitlines()) if a != b]
        self.assertEqual(changed, [("  window_days: 90", "  window_days: 30"),
                                   ("  wait_after_shop_contact_days: 3", "  wait_after_shop_contact_days: 5")])
        self.assertEqual(len(before.splitlines()), len(after.splitlines()))
        self.assertEqual(leads.shop_follow_up_rules(SHOP), out)        # the lead list reads the same file

    def test_a_bad_value_or_another_key_is_refused_and_nothing_is_written(self):
        before = self.rules.read_text()
        for bad in ({}, {"window_days": 0}, {"window_days": 366}, {"wait_after_shop_contact_days": 31},
                    {"wait_after_shop_contact_days": -1}, {"window_days": "30"}, {"window_days": 30.5}, {"window_days": True},
                    {"send_hours": 1}, {"window_days": 30, "skip": []}):
            with self.assertRaises(content.BadRule, msg=bad):
                content.save_follow_up(SHOP, bad)
        self.assertEqual(self.rules.read_text(), before)

    def test_a_file_without_the_section_is_refused(self):
        self.rules.write_text("send_hours:\n  start: '09:00'\n  end: '19:00'\n")
        with self.assertRaises(content.BadRule):
            content.save_follow_up(SHOP, {"window_days": 30})


class Endpoint(TempShop):
    def setUp(self):
        super().setUp()
        self.ran = []
        for target, fake in ((mock.patch("core.planner.run", lambda shop, **kw: self.ran.append("plan")),
                              None),
                             (mock.patch.object(serve, "write_state",
                                                lambda shop, **kw: self.ran.append("state") or {"task": {"in_task": 7}, "queue": [1, 2]}), None)):
            target.start()
            self.addCleanup(target.stop)
        self.server = serve.make_server(SHOP, port=0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def post(self, body, headers=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/rules/lead-follow-up", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", **(headers or {})}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read() or b"{}")

    def test_a_save_writes_the_file_then_runs_the_plan_and_rewrites_the_state(self):
        status, body = self.post({"window_days": 30})
        self.assertEqual((status, body), (200, {"ok": True, "lead_follow_up": {"window_days": 30, "wait_after_shop_contact_days": 3},
                                                "in_task": 7, "waiting_for_approval": 2}))
        self.assertEqual((self.section()["window_days"], self.ran), (30, ["plan", "state"]))

    def test_a_refused_save_changes_nothing_and_runs_nothing(self):
        before = self.rules.read_text()
        for bad in ({"window_days": 9999}, {"skip": []}, [], {"wait_after_shop_contact_days": "3"}):
            status, body = self.post(bad)
            self.assertEqual((status, body["ok"]), (400, False), bad)
        self.assertEqual(self.post({"window_days": 30}, {"Origin": "http://evil.example"})[0], 403)
        self.assertEqual((self.rules.read_text(), self.ran), (before, []))


if __name__ == "__main__":
    unittest.main()
