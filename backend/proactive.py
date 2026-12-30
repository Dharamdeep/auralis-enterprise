"""Bounded, event-triggered proactive support, using synthetic telemetry and the assurance lab."""
import argparse
import json
import time
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from assurance import Lab
from cdp import LocalPlatform, UnomiPlatform, profile_doc, event_doc, TENANT

SCENARIOS = {
    "recovery": {"title": "Fix it before the customer calls", "signals": ["failed", "failed", "failed"], "fault": "normal"},
    "uncertain": {"title": "Escalate when verification is unavailable", "signals": ["failed", "failed", "failed"], "fault": "unavailable"},
    "duplicate": {"title": "Recover safely even if the signal repeats", "signals": ["failed", "failed", "failed", "failed"], "fault": "lost_ack"},
    "healthy": {"title": "Avoid unnecessary intervention", "signals": ["failed", "ok", "failed"], "fault": "normal"},
}

def run_scenario(name, use_unomi=False):
    if name not in SCENARIOS:
        raise ValueError("Unknown proactive scenario")
    spec = SCENARIOS[name]
    steps, streak, cid, duplicates = [], 0, None, 0
    history = []
    def step(title, detail, state="neutral"):
        steps.append(dict(title=title, detail=detail, state=state))
    with TemporaryDirectory(prefix="auralis-proactive-") as directory:
        lab = Lab(directory)
        # Sample product activity is actually written and read through the same
        # customer-memory interface used by CX Growth. The default is isolated SQLite.
        platform = UnomiPlatform() if use_unomi else LocalPlatform(Path(directory) / "history.sqlite")
        pid = "proactive-demo-" + (uuid.uuid4().hex if use_unomi else name)
        profile = profile_doc(pid, "Alex", "Demo", "alex@example.invalid", marketing_consent=False)
        platform.upsert_profile(profile)
        if not platform.get_profile(pid):
            raise RuntimeError("Sample customer profile could not be retrieved")
        for i, signal in enumerate(spec["signals"], 1):
            event = event_doc("product.sync." + signal, pid, {"result": signal},
                              timestamp=f"2026-12-30T09:{(i-1)*5:02d}:00Z",
                              eid=f"{pid}-{i}", source="synthetic-product")
            platform.record_event(pid, event)
            deadline = time.monotonic() + 8
            while True:
                recent = platform.events_for(pid)
                if len(recent) == i and any(e["_id"] == event["_id"] for e in recent):
                    break
                if time.monotonic() >= deadline:
                    raise RuntimeError("Customer event history could not be verified")
                time.sleep(.25)
            history = [{"time": e["timestamp"][11:16], "result": e[TENANT]["result"]}
                       for e in reversed(recent)]
            streak = 0
            for entry in reversed(history):
                if entry["result"] != "failed":
                    break
                streak += 1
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
            "history": history,
            "history_source": "Apache Unomi (local instance)" if use_unomi else "Local customer history store (SQLite)",
            "customer": "Alex", "consecutive_failures": streak,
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
    parser.add_argument("--scenario", choices=SCENARIOS)
    parser.add_argument("--unomi", action="store_true", help="Use an explicitly configured local Apache Unomi instance")
    args = parser.parse_args()
    if args.unomi and (not args.scenario or args.output):
        parser.error("--unomi requires --scenario and prints local execution only")
    result = run_scenario(args.scenario, use_unomi=args.unomi) if args.scenario else evidence()
    data = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.write_text(data)
    else:
        print(data, end="")
