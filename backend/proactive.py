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
    "recovery": {"title": "Sync works after repair", "signals": ["failed", "failed", "failed"], "fault": "normal", "check": "ok"},
    "persists": {"title": "Sync still fails after repair", "signals": ["failed", "failed", "failed"], "fault": "normal", "check": "failed"},
    "uncertain": {"title": "Repair cannot be verified", "signals": ["failed", "failed", "failed"], "fault": "unavailable"},
    "duplicate": {"title": "Same alert delivered again", "signals": ["failed", "failed", "failed"], "fault": "lost_ack", "check": "ok", "duplicate": True},
    "healthy": {"title": "Occasional error", "signals": ["failed", "ok", "failed"], "fault": "normal"},
}

def run_scenario(name, use_unomi=False):
    if name not in SCENARIOS:
        raise ValueError("Unknown proactive scenario")
    spec = SCENARIOS[name]
    steps, streak, cid, duplicates = [], 0, None, 0
    history, seen = [], set()
    check = None
    def step(title, detail, state="neutral"):
        steps.append(dict(title=title, detail=detail, state=state))
    with TemporaryDirectory(prefix="auralis-proactive-") as directory:
        lab = Lab(directory)
        platform = UnomiPlatform() if use_unomi else LocalPlatform(Path(directory) / "history.sqlite")
        pid = "proactive-demo-" + (uuid.uuid4().hex if use_unomi else name)
        profile = profile_doc(pid, "Alex", "Demo", "alex@example.invalid", marketing_consent=False)
        platform.upsert_profile(profile)
        if not platform.get_profile(pid):
            raise RuntimeError("Sample customer profile could not be retrieved")

        def consume(i, signal, phase="before"):
            nonlocal history, duplicates
            eid = f"{pid}-{i}"
            if eid in seen:
                duplicates += 1
                step("Repeated delivery ignored", "Same event ID; no new failure or repair.")
                return False
            event = event_doc("product.sync." + signal, pid, {"result": signal, "phase": phase},
                              timestamp=f"2026-12-30T09:{(i-1)*5:02d}:00Z",
                              eid=eid, source="synthetic-product")
            platform.record_event(pid, event)
            seen.add(eid)
            deadline = time.monotonic() + 8
            while True:
                recent = platform.events_for(pid)
                if {e["_id"] for e in recent} == seen:
                    break
                if time.monotonic() >= deadline:
                    raise RuntimeError("Customer event history could not be verified")
                time.sleep(.25)
            history = [{"time": e["timestamp"][11:16], "result": e[TENANT]["result"],
                        "phase": e[TENANT]["phase"]} for e in reversed(recent)]
            return True

        for i, signal in enumerate(spec["signals"], 1):
            consume(i, signal)
            streak = 0
            for entry in reversed(history):
                if entry["result"] != "failed":
                    break
                streak += 1
            step(f"Sync at {history[-1]['time']}", "Sync failed." if signal == "failed" else "Sync worked.",
                 "attention" if signal == "failed" else "success")
            if streak < 3 or cid is not None:
                continue
            step("Problem detected", "Three failures in a row, without a support request.", "attention")
            cid = lab.create(spec["fault"])
            lab.dispatch(cid)
            step("Known fix attempted", "Auralis runs an approved repair in the sample backend.")
            if lab.snapshot(cid)["state"] in {"unknown", "inflight"}:
                step("Repair response missing", "Check the provider record before retrying.", "attention")
                lab.reconcile(cid)
            if lab.snapshot(cid)["state"] == "verified":
                step("Backend repair verified", "Independent provider record confirms the repair ran.", "success")
            else:
                step("Specialist review needed", "Could not confirm the backend repair.", "attention")

        if cid is not None and spec.get("duplicate"):
            consume(len(spec["signals"]), spec["signals"][-1])
        if cid is not None and lab.snapshot(cid)["state"] == "verified" and "check" in spec:
            # A new product signal, not a repeat of the original alert, is required.
            # This is synthetic product telemetry; the backend counter alone is not proof.
            consume(len(spec["signals"])+1, spec["check"], "after")
            check = history[-1]["result"]
            lab.product_check(cid, check == "ok")
            if check == "ok":
                step("New sync succeeds", "Sample product activity confirms the issue has cleared.", "success")
                step("Customer message prepared", "We noticed a sync problem and the latest check worked.", "success")
            else:
                step("New sync still fails", "The repair ran, but the customer's issue remains.", "attention")
                step("Specialist review queued", "No other approved fix in this demo; share the history and attempted repair.", "attention")
        record = lab.snapshot(cid) if cid else None
        if not record:
            step("Keep monitoring", "No repeated ongoing problem.")
        verified = bool(record and record["state"] == "verified" and check == "ok")
        return {
            "scenario": name, "title": spec["title"], "steps": steps,
            "history": history,
            "history_source": "Apache Unomi (local instance)" if use_unomi else "Local customer history store (SQLite)",
            "customer": "Alex", "consecutive_failures": streak,
            "customer_contacts": 0, "repair_attempts": record["attempts"] if record else 0,
            "provider_effects": record["provider_effects"] if record else 0,
            "duplicates_suppressed": duplicates,
            "product_check": check,
            "outcome": "Verified repair" if verified else "Specialist review" if record else "Monitoring only",
            "verification": "New product check passed" if verified else "New product check failed" if check == "failed" else "Unavailable" if record else "Not required",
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
