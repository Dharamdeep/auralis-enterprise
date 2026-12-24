"""Opt-in actual Unomi smoke test; exits nonzero rather than falling back."""
import tempfile
from orchestrator import Orchestrator
from cdp import UnomiPlatform

def main():
    platform=UnomiPlatform()
    if not platform.reachable(): raise SystemExit("UNOMI NOT REACHABLE: start local Docker Compose first")
    platform.prepare()
    with tempfile.TemporaryDirectory() as d:
        e=Orchestrator(d,platform=platform)
        s=e.start()
        r=e.chat(s,"1","sync broken")
        assert r["stage"]=="verified" and r["profile"]["platform"]=="unomi"
        p=e._session(s)["profile"]
        assert platform.get_profile(p) is not None
        events=platform.events_for(p)
        assert any(v["eventType"]=="auralisChatDecision" for v in events)
        print("Unomi profile + event smoke PASS (synthetic data)")
if __name__=="__main__":main()
