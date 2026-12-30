"""Bounded, event-triggered proactive support, using synthetic telemetry and the assurance lab."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from assurance import Lab

SCENARIOS = {
    "recovery": {"title": "Fix it before the customer calls", "signals": ["failed", "failed", "failed"], "fault": "normal"},
    "uncertain": {"title": "Escalate when verification is unavailable", "signals": ["failed", "failed", "failed"], "fault": "unavailable"},
    "duplicate": {"title": "Recover safely even if the signal repeats", "signals": ["failed", "failed", "failed", "failed"], "fault": "lost_ack"},
    "healthy": {"title": "Avoid unnecessary intervention", "signals": ["failed", "ok", "failed"], "fault": "normal"},
}

def run_scenario(name):
    if name not in SCENARIOS:
        raise ValueError("Unknown proactive scenario")
    spec = SCENARIOS[name]
    steps, streak, cid, duplicates = [], 0, None, 0
    def step(title, detail, state="neutral"):
        steps.append(dict(title=title, detail=detail, state=state))
    with TemporaryDirectory(prefix="auralis-proactive-") as directory:
        lab = Lab(directory)
        for i, signal in enumerate(spec["signals"], 1):
            streak = streak + 1 if signal == "failed" else 0
            step(f"Sync check {i}", "File sync failed." if signal == "failed" else "File sync succeeded.",
                 "attention" if signal == "failed" else "success")
            if streak < 3:
                continue
            if cid is not None:
                duplicates += 1
                step("Repeat signal suppressed", "The incident already has a repair operation; no second write.")
                continue
            step("Issue detected", "Three consecutive failures on the same sample account. No support chat was opened.", "attention")
            step("Policy permits a known repair", "Only the pre-approved synthetic sync repair is allowed; no arbitrary code or account change.")
            cid = lab.create(spec["fault"])
            lab.dispatch(cid)
            state = lab.snapshot(cid)["state"]
            step("Approved repair attempted", "The existing Auralis assurance engine dispatched one operation.")
            if state in {"unknown", "inflight"}:
                step("Acknowledgement missing", "Do not blindly retry. Check the provider's independent evidence.", "attention")
                lab.reconcile(cid)
            record = lab.snapshot(cid)
            if record["state"] == "verified":
                step("Repair independently verified", "The provider receipt matches the separately stored repair effect.", "success")
                step("Customer notification prepared", "Your file sync repair is complete. Please check that your files are syncing again.", "success")
            else:
                step("Specialist review required", "Provider verification is unavailable. No success message, no retry and no offer.", "attention")
        record = lab.snapshot(cid) if cid else None
        if not record:
            step("No intervention", "An isolated failure is not enough to trigger repair.")
        verified = bool(record and record["state"] == "verified")
        return {
            "scenario": name, "title": spec["title"], "steps": steps,
            "customer_contacts": 0, "repair_attempts": record["attempts"] if record else 0,
            "provider_effects": record["provider_effects"] if record else 0,
            "duplicates_suppressed": duplicates,
            "outcome": "Verified repair" if verified else "Specialist review" if record else "Monitoring only",
            "verification": "Verified by independent provider receipt" if verified else "Unavailable" if record else "Not required",
            "notification": "Prepared locally, not sent" if verified else "Not prepared",
            "commercial": record["commercial"] if record else "suppressed",
            "audit": [e["event"] for e in record["events"]] if record else [],
        }

def evidence():
    return {"scope": "Local executable demonstration; synthetic signals and provider; no messaging delivery.",
            "scenarios": {name: run_scenario(name) for name in SCENARIOS}}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    data = json.dumps(evidence(), indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.write_text(data)
    else:
        print(data, end="")
