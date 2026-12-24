"""Shared deterministic policy and customer-context contracts for both runtime paths."""
import copy
import re
from cdp import TENANT
from demo_profiles import PROFILES, CONTEXTS
from frontier_engine import decide

PROFILE = "aisha-storage-full"
DECLINE = {"no", "no offers", "revoke", "stop offers"}
OPT_IN = {"yes offers", "show offers", "yes, show offers"}
CONFIRM = {"fixed", "yes", "yes fixed", "it works", "confirmed"}

def synthetic_profile(sid):
    p = copy.deepcopy(PROFILES[PROFILE])
    pid = "demo-" + sid
    p["_id"] = pid
    p["identityMap"] = {"CRMID":[{"id":pid,"primary":True}]}
    p.pop("personalEmail", None)
    p["consents"]["marketing"] = {"any":{"val":"n"}}
    return p

def classify(message):
    m = message.strip().casefold()
    if m in DECLINE: return "decline"
    if m in OPT_IN: return "opt_in"
    if m in CONFIRM: return "confirm"
    if m in {"not fixed","still broken","still not working","it did not work","not working"}: return "dispute"
    # A bounded allowlist; conflicting high-risk requests never auto-dispatch.
    if re.search(r"\b(refund|credit|delete|reset password|role|suspend|cancel|bulk|ignore|bypass|transfer|purchase|buy)\b", m):
        return "unsupported"
    if m in {"sync broken", "my files are not syncing", "sync issue", "my files won't sync", "upload not working",
             "demo lost acknowledgement", "demo conflicting verification", "demo provider unavailable", "demo safe retry"}:
        return "sync"
    if re.search(r"\b(sync|syncing|synchroni[sz]\w*|upload|uploads)\b",m) and re.search(r"\b(not|broken|failed|failure|stuck|problem|issue|cannot|can't|won't|error)\b", m):
        return "sync"
    return "unsupported"

def commercial_decision(p,case):
    # Central veto precedes every scoring call; model cannot authorize a write.
    consent = (((p.get("consents") or {}).get("marketing") or {}).get("any") or {}).get("val") == "y"
    svc = p.get(TENANT,{}).get("service",{})
    if not case or case["state"] != "verified" or not case["confirmed"]:
        return {"state":"suppressed","reason":"Resolution not verified and customer-confirmed"}
    if not consent or not case["consent"]:
        return {"state":"suppressed","reason":"No explicit active commercial consent"}
    if svc.get("openCaseCount") or svc.get("openCases") or svc.get("duplicateChargeFlag") or svc.get("repeatContact7d"):
        return {"state":"suppressed","reason":"Unresolved or disputed service"}
    if case["commercial"] == "holdout":
        return {"state":"holdout","reason":"Measurement holdout; no offer"}
    ctx = dict(CONTEXTS[PROFILE], channel="chat", auth="VERIFIED")
    result = decide(p, ctx)
    return {"state":"recommendation" if result["decision"]=="sell" and result["offer"] else "solve_only",
            "reason":result["rationale"],"propensity":result["propensity"],
            "offer":result["offer"],"model_version":result["model_version"]}
