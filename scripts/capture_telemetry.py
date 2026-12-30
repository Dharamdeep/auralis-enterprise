"""Run real collector integration against three synthetic product streams."""
import argparse
import json
from pathlib import Path
from event_proactive import EventDemo, evidence
from telemetry import TelemetryGateway, SERVICES

def capture():
    with TelemetryGateway(collector=True, port=8766) as gateway:
        with EventDemo("recovery", gateway=gateway) as sync, \
             EventDemo("recovery", gateway=gateway, service="sample-document-app") as doc, \
             EventDemo("recovery", gateway=gateway, service="sample-notification-app") as note:
            demos = (sync, doc, note)
            # Alternate applications on one gateway; no cross-stream repair.
            for demo in demos:
                demo.product.attempt()
            for demo in demos:
                assert demo.wait_idle()["repair_attempts"] == 0
            for demo in demos:
                demo.product.attempt()
            for demo in demos:
                assert demo.wait_idle()["repair_attempts"] == 0
            for demo in demos:
                demo.product.attempt()
            products = {}
            for demo in demos:
                outcome = demo.wait_idle()
                assert outcome["state"] == "resolved", outcome
                assert outcome["repair_attempts"] == 1
                assert outcome["telemetry"]["received"] == 4
                assert outcome["file_synced"] and outcome["customer_contacts"] == 0
                products[demo.product.service] = outcome
        scenarios = evidence(gateway)["scenarios"]
        assert scenarios["recovery"]["state"] == "resolved"
        assert scenarios["persists"]["state"] == "specialist"
        assert all(x["telemetry"]["received"] == 4 for x in scenarios.values())
    return {"scope":"Actual OpenTelemetry SDK -> Collector -> OTLP gateway -> Auralis queue; local synthetic products, no live customer data or emails.",
            "scenarios":scenarios, "products":products}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(capture(), indent=2) + "\n"
    if args.output:
        args.output.write_text(result)
    print("Collector integration PASS: 3 isolated product streams; recovery and escalation verified.")
