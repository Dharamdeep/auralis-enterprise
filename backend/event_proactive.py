"""Local event-driven demo: sample product publishes; background consumer acts.
Only loopback demo telemetry; no production credentials or real customer data.
"""
import argparse
import json
import queue
import shutil
import html
import threading
import time
import uuid
from pathlib import Path
from datetime import datetime, timezone
from tempfile import TemporaryDirectory

from assurance import Lab
from telemetry import TelemetryGateway, ProductTelemetry, SERVICES
from cdp import LocalPlatform, UnomiPlatform, profile_doc, event_doc, TENANT


class SampleCloudApp:
    """A toy sync client with a real local-file copy and two injected faults."""
    def __init__(self, directory, scenario, publish, profile_id, service="sample-cloud-app"):
        self.service = service
        self.operation = SERVICES[service]
        self.root = Path(directory)
        self.root.mkdir()
        self.source = self.root / {"sync":"notes.txt","document":"report.txt","notification":"message.txt"}[self.operation]
        self.source.write_text("Alex's demo notes\n")
        self.destination = self.root / "output" / {"sync":"notes.txt","document":"report.html","notification":"message.json"}[self.operation]
        self.lock = self.root / "sync.lock"
        self.lock.touch()
        if scenario == "recovery":
            self.destination.parent.mkdir()
        # The persists scenario has a second fault: unavailable destination.
        self.publish = publish
        self.profile_id = profile_id
        self.attempts = 0

    def expected_output(self):
        if self.operation == "document":
            return ("<html><body><p>" + html.escape(self.source.read_text()) + "</p></body></html>").encode()
        if self.operation == "notification":
            return json.dumps({"recipient":"alex@example.invalid","message":self.source.read_text()}).encode()
        return self.source.read_bytes()

    def attempt(self, phase="before"):
        self.attempts += 1
        result, detail = "failed", "Sync is stuck" if self.operation == "sync" else f"{self.operation.title()} is blocked"
        try:
            if self.lock.exists():
                raise OSError("Stuck sync lock")
            if self.operation == "sync":
                shutil.copyfile(self.source, self.destination)
            else:
                self.destination.write_bytes(self.expected_output())
            if self.destination.read_bytes() != self.expected_output():
                raise OSError("Copied file does not match")
            result, detail = "ok", {"sync":"File copied and contents matched","document":"HTML report generated and checked","notification":"Local notification draft written and checked"}[self.operation]
        except OSError:
            detail = ("Sync is stuck" if self.operation == "sync" else f"{self.operation.title()} is blocked") if self.lock.exists() else "Storage destination unavailable"
        event = event_doc(
            "product." + self.operation + "." + result, self.profile_id,
            {"result": result, "phase": phase, "attempt": self.attempts, "detail": detail},
            timestamp=datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z"),
            eid=f"{self.profile_id}-{self.attempts}", source=self.service,
        )
        self.publish(event)
        return result

    def sync_with_retries(self):
        # Product's retry policy, not an Auralis control.
        for _ in range(3):
            if self.attempt() == "ok":
                break

    def clear_stuck_lock(self):
        self.lock.unlink(missing_ok=True)

    def synced(self):
        return self.destination.is_file() and self.destination.read_bytes() == self.expected_output()


class EventDemo:
    """One isolated demo session. A queue delivers product events to a worker."""
    def __init__(self, scenario, use_unomi=False, gateway=None, service="sample-cloud-app"):
        if scenario not in {"recovery", "persists"}:
            raise ValueError("Unknown product fault")
        self.scenario = scenario
        self.directory = TemporaryDirectory(prefix="auralis-event-")
        root = Path(self.directory.name)
        self.pid = "proactive-event-" + uuid.uuid4().hex
        self.platform = UnomiPlatform() if use_unomi else LocalPlatform(root / "history.sqlite")
        self.lab = Lab(root / "assurance")
        self.queue = queue.Queue()
        self.lock = threading.RLock()
        self.seen = set()
        self.history = []
        self.steps = []
        self.cid = None
        self.state = "ready"
        self.product_check = None
        self.duplicates = 0
        self.profile_ready = False
        self.closed = False
        self.owns_gateway = gateway is None
        self.gateway = gateway or TelemetryGateway()
        self.gateway.register(self.pid, service, self.queue.put)
        self.telemetry = ProductTelemetry(self.gateway, self.pid, service)
        self.product = SampleCloudApp(root/"product",scenario,self.telemetry.publish,self.pid,service)
        self.worker = threading.Thread(target=self._consume,name="auralis-telemetry",daemon=True)
        self.worker.start()

    def step(self, title, detail):
        self.steps.append({"title":title,"detail":detail})

    def start(self):
        # This is the product's sync action. No direct repair call here.
        with self.lock:
            if self.closed or self.state != "ready":
                raise ValueError("A fresh demo is required")
            self.state = "monitoring"
            try:
                self.product.sync_with_retries()
            except RuntimeError:
                self.state = "error"
                self.step("Telemetry unavailable", "The event could not be delivered. No successful outcome is reported.")

    def _consume(self):
        while True:
            event = self.queue.get()
            try:
                if event is None:
                    return
                with self.lock:
                    if self.state != "error":
                        self._handle(event)
            except Exception:
                with self.lock:
                    self.state = "error"
                    self.step("Unable to verify the journey", "Processing stopped; no success message is prepared.")
            finally:
                self.queue.task_done()

    def _handle(self,event):
        if event["_id"] in self.seen:
            self.duplicates += 1
            return
        if not self.profile_ready:
            profile=profile_doc(self.pid,"Alex","Demo","alex@example.invalid",marketing_consent=False)
            self.platform.upsert_profile(profile)
            if not self.platform.get_profile(self.pid):
                raise RuntimeError("Customer profile not retrieved")
            self.profile_ready=True
        self.platform.record_event(self.pid,event)
        self.seen.add(event["_id"])
        deadline=time.monotonic()+8
        while True:
            recent=self.platform.events_for(self.pid)
            if {e["_id"] for e in recent}==self.seen:
                break
            if time.monotonic()>=deadline:
                raise RuntimeError("Customer history not retrieved")
            time.sleep(.25)
        self.history=[{k:e[TENANT][k] for k in ("attempt","result","phase","detail")}
                      for e in sorted(recent,key=lambda e:e[TENANT]["attempt"])]
        latest=self.history[-1]
        if latest["phase"]=="after":
            if self.cid is None or self.state!="checking":
                raise RuntimeError("Unexpected verification event")
            self.product_check=latest["result"]
            passed=latest["result"]=="ok" and self.product.synced()
            self.lab.product_check(self.cid,passed)
            if passed:
                self.state="resolved"
                self.step("Fresh sync works" if self.product.operation == "sync" else "Fresh product check works", "The sample file was copied and its contents matched. Customer message prepared." if self.product.operation == "sync" else latest["detail"] + ". Customer message prepared.")
            else:
                self.state="specialist"
                self.step("Fresh sync still fails" if self.product.operation == "sync" else "Fresh product check still fails", "The approved fix was applied, but storage remains unavailable. Specialist review queued.")
            return

        self.step("Product telemetry received", f"{self.product.operation.title()} attempt {latest['attempt']}: {latest['detail']}.")
        streak=0
        for item in reversed(self.history):
            if item["result"]!="failed":
                break
            streak+=1
        if streak<3 or self.cid is not None:
            return
        self.state="repairing"
        self.step("Auralis detects a pattern", "Three failed product events in the customer history; no support request.")
        self.cid=self.lab.create("normal")
        self.lab.dispatch(self.cid)
        record=self.lab.snapshot(self.cid)
        if record["state"]!="verified":
            self.state="specialist"
            return
        # The toy product's approved repair is clearing its stuck lock.
        self.product.clear_stuck_lock()
        if self.product.lock.exists():
            raise RuntimeError("Product lock not cleared")
        self.step("Approved repair applied", "The provider receipt was verified and the toy application's stuck lock was cleared.")
        self.state="checking"
        # Automatic follow-up attempt publishes its own independent result.
        self.product.attempt("after")

    def snapshot(self):
        with self.lock:
            r=self.lab.snapshot(self.cid) if self.cid else None
            return {"scenario":self.scenario,"state":self.state,"steps":list(self.steps),
                    "history":list(self.history),"telemetry":{"service":self.product.service,"protocol":"OTLP/HTTP protobuf","route":self.gateway.mode,"received":self.gateway.count(self.pid)},"history_source":"Apache Unomi (local instance)" if self.platform.key=="unomi" else "Local customer history (SQLite)",
                    "product_check":self.product_check,"file_synced":self.product.synced(),
                    "repair_attempts":r["attempts"] if r else 0,"duplicates":self.duplicates,
                    "audit":[e["event"] for e in r["events"]] if r else [],
                    "notification":"Draft prepared" if self.state=="resolved" else "Not prepared",
                    "customer_contacts":0}

    def wait_idle(self):
        self.queue.join()
        return self.snapshot()

    def close(self):
        with self.lock:
            self.closed=True
        self.queue.join()
        self.queue.put(None)
        self.worker.join()
        self.telemetry.close()
        self.gateway.unregister(self.pid)
        if self.owns_gateway:
            self.gateway.close()
        self.directory.cleanup()

    def __enter__(self):
        return self

    def __exit__(self,*_):
        self.close()


def evidence(gateway=None):
    scenarios={}
    for name in ("recovery","persists"):
        with EventDemo(name, gateway=gateway) as demo:
            demo.start()
            scenarios[name]=demo.wait_idle()
    return {"scope":"Captured local OpenTelemetry-to-Auralis execution; synthetic customer and injected product faults.",
            "scenarios":scenarios}


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path)
    parser.add_argument("--scenario",choices=["recovery","persists"],default="recovery")
    parser.add_argument("--unomi",action="store_true")
    args=parser.parse_args()
    if args.unomi:
        if args.output:
            parser.error("Live local Unomi output must not replace public evidence")
        with EventDemo(args.scenario,True) as demo:
            demo.start()
            print(json.dumps(demo.wait_idle(),indent=2))
    else:
        output=json.dumps(evidence(),indent=2)+"\n"
        if args.output:
            args.output.write_text(output)
        else:
            print(output,end="")
