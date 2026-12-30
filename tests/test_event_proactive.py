import json
import unittest

from pathlib import Path

from event_proactive import EventDemo, evidence
from cdp import event_doc


class EventProactiveTests(unittest.TestCase):
    def test_product_alerts_trigger_repair_only_after_three_distinct_failures(self):
        with EventDemo("recovery") as demo:
            demo.product.attempt()
            assert demo.wait_idle()["repair_attempts"] == 0
            demo.queue.put(event_doc("product.sync.failed", demo.pid,
                {"result":"failed","phase":"before","attempt":1,"detail":"Sync is stuck"},
                eid=f"{demo.pid}-1"))
            assert demo.wait_idle()["duplicates"] == 1
            demo.product.attempt()
            assert demo.wait_idle()["repair_attempts"] == 0
            demo.product.attempt()
            result=demo.wait_idle()
            assert result["state"] == "resolved"
            assert result["repair_attempts"] == 1
            assert result["file_synced"] and demo.product.destination.read_bytes()==demo.product.source.read_bytes()
            assert result["customer_contacts"] == 0
            assert result["history"][-1]["attempt"] == 4


    def test_fresh_failed_sync_queues_specialist_without_success_message(self):
        with EventDemo("persists") as demo:
            demo.start()
            result=demo.wait_idle()
            assert result["state"] == "specialist"
            assert result["repair_attempts"] == 1
            assert result["product_check"] == "failed"
            assert not result["file_synced"]
            assert result["notification"] == "Not prepared"
            assert "HANDOFF_QUEUED" in result["audit"]


    def test_public_evidence_matches_execution(self):
        path=Path(__file__).resolve().parents[1]/"docs"/"proactive-event-evidence.json"
        assert json.loads(path.read_text()) == evidence()

    def test_local_api_starts_product_and_returns_verified_outcome(self):
        import time
        from tempfile import TemporaryDirectory
        from fastapi.testclient import TestClient
        from app import create_app
        with TemporaryDirectory() as directory, TestClient(create_app(directory)) as client:
            response=client.post("/api/product-demo/recovery/start",headers={"Origin":"http://untrusted.invalid"})
            assert response.status_code==403
            response=client.post("/api/product-demo/recovery/start")
            assert response.status_code==200
            session=response.json()["session"]
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                r=client.get(f"/api/product-demo/{session}/status").json()
                if r["state"] in {"resolved","specialist","error"}:
                    break
                time.sleep(.02)
            assert r["state"]=="resolved"
            assert r["file_synced"]
