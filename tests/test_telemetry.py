import json
import unittest
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import ExportLogsServiceRequest

from cdp import event_doc
from event_proactive import EventDemo
from telemetry import TelemetryGateway


class TelemetryTests(unittest.TestCase):
    def test_real_otlp_duplicate_does_not_start_repair(self):
        with EventDemo("recovery") as demo:
            demo.product.attempt()
            demo.wait_idle()
            event = event_doc("product.sync.failed", demo.pid,
                {"result":"failed", "phase":"before", "attempt":1, "detail":"Sync is stuck"},
                eid=f"{demo.pid}-1")
            demo.telemetry.publish(event)
            result = demo.wait_idle()
            self.assertEqual(result["telemetry"]["received"], 2)
            self.assertEqual(result["duplicates"], 1)
            self.assertEqual(result["repair_attempts"], 0)
            demo.product.attempt()
            demo.product.attempt()
            self.assertEqual(demo.wait_idle()["repair_attempts"], 1)

    def test_gateway_rejects_unauthenticated_and_unknown_stream(self):
        with TelemetryGateway() as gateway:
            payload=ExportLogsServiceRequest()
            resource=payload.resource_logs.add()
            a=resource.resource.attributes.add()
            a.key="service.name"; a.value.string_value="unknown-service"
            for token, expected in [("wrong",403),(gateway.token,400)]:
                req=Request(gateway.ingress,data=payload.SerializeToString(),
                    headers={"Content-Type":"application/x-protobuf","X-Auralis-Telemetry-Key":token})
                with self.assertRaises(HTTPError) as context:
                    urlopen(req, timeout=2)
                self.assertEqual(context.exception.code,expected)

    def test_three_apps_shared_gateway(self):
        with TelemetryGateway() as gateway:
            with EventDemo("recovery",gateway=gateway) as a, \
                 EventDemo("recovery",gateway=gateway,service="sample-document-app") as b, \
                 EventDemo("persists",gateway=gateway,service="sample-notification-app") as c:
                for demo in (a,b,c):
                    demo.product.attempt()
                    self.assertEqual(demo.wait_idle()["repair_attempts"],0)
                for demo in (a,b,c):
                    demo.product.attempt()
                    demo.product.attempt()
                outcomes=[d.wait_idle() for d in (a,b,c)]
                self.assertEqual([r["state"] for r in outcomes],["resolved","resolved","specialist"])
                self.assertEqual([r["telemetry"]["received"] for r in outcomes],[4,4,4])
                self.assertEqual([r["repair_attempts"] for r in outcomes],[1,1,1])

    def test_export_without_gateway_receipt_fails_closed(self):
        with EventDemo("recovery") as demo:
            demo.gateway.unregister(demo.pid)
            demo.start()
            outcome=demo.wait_idle()
            self.assertEqual(outcome["state"],"error")
            self.assertEqual(outcome["repair_attempts"],0)
            self.assertEqual(outcome["notification"],"Not prepared")

    def test_public_collector_evidence_covers_both_outcomes(self):
        proof=json.loads((Path(__file__).resolve().parents[1]/"docs/telemetry-evidence.json").read_text())
        self.assertEqual(set(proof["products"]),{"sample-cloud-app","sample-document-app","sample-notification-app"})
        for r in proof["products"].values():
            self.assertEqual(r["telemetry"]["route"],"OpenTelemetry Collector")
            self.assertEqual(r["telemetry"]["received"],4)
            self.assertEqual(r["state"],"resolved")
            self.assertEqual(r["repair_attempts"],1)
        self.assertEqual(proof["scenarios"]["persists"]["state"],"specialist")
