import json
import unittest
from pathlib import Path
from proactive import run_scenario, evidence
from fastapi.testclient import TestClient
from app import create_app
from tempfile import TemporaryDirectory

class ProactiveTests(unittest.TestCase):
    def test_verified_repair(self):
        r = run_scenario("recovery")
        self.assertEqual((r["customer_contacts"], r["repair_attempts"], r["provider_effects"]), (0,1,1))
        self.assertEqual(r["outcome"], "Verified repair")
        self.assertEqual([h["result"] for h in r["history"]], ["failed"]*3+["ok"])
        self.assertEqual(r["consecutive_failures"], 3)
        self.assertIn("SQLite", r["history_source"])
        self.assertIn("VERIFIED", r["audit"])
        self.assertIn("PRODUCT_CHECK_PASSED",r["audit"])
        self.assertEqual(r["notification"], "Prepared locally, not sent")
        self.assertEqual(r["commercial"], "suppressed")

    def test_new_failure_after_repair_is_not_duplicate(self):
        r = run_scenario("persists")
        self.assertEqual((r["repair_attempts"],r["provider_effects"],r["duplicates_suppressed"]), (1,1,0))
        self.assertEqual(r["history"][-1]["phase"], "after")
        self.assertEqual(r["product_check"],"failed")
        self.assertEqual(r["outcome"],"Specialist review")
        self.assertIn("VERIFIED", r["audit"])
        self.assertIn("PRODUCT_CHECK_FAILED",r["audit"])
        self.assertIn("HANDOFF_QUEUED",r["audit"])
        self.assertEqual(r["notification"],"Not prepared")
        self.assertEqual(r["commercial"],"suppressed")

    def test_uncertain(self):
        r = run_scenario("uncertain")
        self.assertEqual(r["outcome"], "Specialist review")
        self.assertEqual(r["repair_attempts"], 1)
        self.assertIn("HANDOFF_QUEUED", r["audit"])
        self.assertEqual(r["notification"], "Not prepared")
        self.assertEqual(r["commercial"], "suppressed")

    def test_duplicate(self):
        r = run_scenario("duplicate")
        self.assertEqual((r["repair_attempts"],r["provider_effects"],r["duplicates_suppressed"]), (1,1,1))
        self.assertIn("ACK_MISSING",r["audit"])
        self.assertIn("VERIFIED",r["audit"])

    def test_healthy(self):
        r = run_scenario("healthy")
        self.assertEqual((r["repair_attempts"],r["provider_effects"]), (0,0))
        self.assertEqual(r["outcome"],"Monitoring only")

    def test_website_evidence(self):
        self.assertEqual(json.loads((Path(__file__).parents[1]/"docs/proactive-evidence.json").read_text()),evidence())

    def test_local_api(self):
        with TemporaryDirectory() as d, TestClient(create_app(d)) as c:
            self.assertEqual(c.post("/api/proactive/recovery").json()["outcome"],"Verified repair")
            self.assertEqual(c.post("/api/proactive/invalid").status_code,400)
            self.assertEqual(c.post("/api/proactive/recovery",headers={"Origin":"https://example.invalid"}).status_code,403)
