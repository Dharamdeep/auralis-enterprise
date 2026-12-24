"""One bounded orchestration path; real local database operations, synthetic provider."""
import hashlib
import json
import os
import threading
import uuid
from pathlib import Path
from assurance import Lab
from cdp import LocalPlatform, UnomiPlatform, event_doc, TENANT
from policy import synthetic_profile, classify, commercial_decision
from genesis_gate import GenesisGate, candidate_for

FAULTS = {"normal", "lost_ack", "conflict", "unavailable", "no_apply", "crash"}
class Orchestrator:
    def __init__(self, directory, platform=None):
        self.root = Path(directory)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lab = Lab(self.root)
        self.genesis = GenesisGate(self.lab)
        self.db = self.root / "chat.sqlite"
        self.lock = threading.RLock()
        mode = os.getenv("CUSTOMER_PLATFORM", "local")
        if platform is not None:
            self.cdp = platform
        elif mode == "unomi":
            self.cdp = UnomiPlatform()
            if not self.cdp.reachable():
                raise RuntimeError("Requested Unomi is unavailable; refusing silent fallback")
            self.cdp.prepare()
        elif mode == "local":
            self.cdp = LocalPlatform(self.root / "profiles.sqlite")
        else:
            raise ValueError("Unknown CUSTOMER_PLATFORM")
        with Lab.tx(self.db) as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, profile TEXT NOT NULL, scenario TEXT NOT NULL,
                 cid TEXT, stage TEXT NOT NULL, channel TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS requests(session TEXT, id TEXT, input_hash TEXT, response TEXT,
                 PRIMARY KEY(session,id));
            """)
    def start(self, scenario="normal", channel="browser", session_id=None):
        if scenario not in FAULTS or channel not in {"browser","amazon-connect"}:
            raise ValueError("Unsupported scenario or channel")
        sid = session_id or uuid.uuid4().hex
        with self.lock, Lab.tx(self.db) as db:
            existing = db.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
            if existing:
                if existing["channel"] != channel:
                    raise ValueError("Session channel mismatch")
                return sid
            p = synthetic_profile(sid)
            pid = p["_id"]
            self.cdp.upsert_profile(p)
            db.execute("INSERT INTO sessions VALUES(?,?,?,NULL,'ready',?)", (sid,pid,scenario,channel))
        return sid
    def _session(self, sid):
        with Lab.tx(self.db) as db:
            row = db.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
            if row is None:
                raise ValueError("Unknown session")
            return dict(row)
    def _set(self, sid, stage, cid=None):
        with Lab.tx(self.db) as db:
            db.execute("UPDATE sessions SET stage=?,cid=COALESCE(?,cid) WHERE id=?",(stage,cid,sid))
    def _profile(self, s):
        p = self.cdp.get_profile(s["profile"])
        if not p:
            raise RuntimeError("Customer profile unavailable; no decision")
        return p
    def _result(self,s,reply):
        p=self._profile(s)
        case=self.lab.snapshot(s["cid"]) if s["cid"] else None
        return {"session":s["id"],"reply":reply,"stage":s["stage"],"channel":s["channel"],
                "profile":{"name":"Aisha · synthetic","plan":p[TENANT]["entitlement"]["planName"],
                           "storage_pct":p[TENANT]["usage"]["storageUsedPct"],"platform":self.cdp.key},
                "case": {k:case[k] for k in ("id","state","attempts","confirmed","provider_effects","events","queue","owner")} if case else None,
                "commercial":commercial_decision(p,case)}
    def chat(self,sid,request_id,message):
        message=message.strip()
        if not message or len(message)>1000 or not request_id or len(request_id)>128:
            raise ValueError("Invalid message or request ID")
        digest=hashlib.sha256(message.encode()).hexdigest()
        with self.lock:
            s=self._session(sid)
            with Lab.tx(self.db) as db:
                old=db.execute("SELECT * FROM requests WHERE session=? AND id=?",(sid,request_id)).fetchone()
            if old:
                if old["input_hash"]!=digest: raise ValueError("Request ID reused with different content")
                # Recompute present policy state; never replay stale consent or an old offer.
                return self._result(s,"Duplicate delivery ignored. Current case status shown.")
            p=self._profile(s)
            intent=classify(message)
            if intent=="decline":
                p["consents"]["marketing"]={"any":{"val":"n"}}
                self.cdp.upsert_profile(p)
                if s["cid"]: self.lab.consent(s["cid"],False)
                reply="Understood. No offers will be made."
            elif intent=="dispute" and s["stage"] in {"verified","confirmed"}:
                p["consents"]["marketing"]={"any":{"val":"n"}}
                self.cdp.upsert_profile(p)
                self.lab.dispute(s["cid"])
                self._set(sid,"handoff")
                reply="I am sorry this is not resolved. Specialist assistance is required. No offers will be shown."
            elif intent=="opt_in" and s["stage"]=="confirmed":
                p["consents"]["marketing"]={"any":{"val":"y"}}
                self.cdp.upsert_profile(p)
                self.lab.consent(s["cid"],True)
                reply="Consent recorded. I will check whether a relevant recommendation is permitted. No purchase is made."
            elif intent=="confirm" and s["stage"]=="verified":
                self.lab.confirm(s["cid"])
                self._set(sid,"confirmed")
                reply="Thank you. Your issue is confirmed resolved. Would you like to see an optional storage recommendation? Reply 'yes offers' or 'no offers'."
            elif s["stage"] in {"ready","running"} and (s["stage"]=="running" or intent=="sync"):
                # One allowlisted repair, stable case ID persisted before dispatch.
                if not s["cid"]:
                    cid=self.lab.create(s["scenario"])
                    self._set(sid,"running",cid)
                else: cid=s["cid"]
                state=self.lab.snapshot(cid)["state"]
                if state=="reserved": self.lab.dispatch(cid)
                state=self.lab.snapshot(cid)["state"]
                if state in {"unknown","inflight"}: self.lab.reconcile(cid)
                state=self.lab.snapshot(cid)["state"]
                if state=="not_applied": self.lab.dispatch(cid)
                state=self.lab.snapshot(cid)["state"]
                self._set(sid,state)
                reply=("The sync repair is verified independently. Please check your sync and reply 'fixed' if it works."
                       if state=="verified" else "I cannot verify the repair safely. A specialist handoff is queued in this local prototype; no offers will be shown.")
            elif s["stage"]=="ready":
                self._set(sid,"handoff")
                reply="This request is outside the approved repair library. Specialist handoff required; no automated change or offer."
            elif s["stage"]=="handoff":
                reply="Specialist assistance is required. No further automated changes or offers."
            elif s["stage"]=="verified":
                reply="Please confirm whether sync works by replying 'fixed'. No offers before confirmation."
            else:
                reply="Your repair is confirmed. Reply 'yes offers' or 'no offers' to manage optional recommendations."
            s=self._session(sid)
            result=self._result(s,reply)
            e=event_doc("auralisChatDecision",s["profile"],{"case":s["cid"],"stage":s["stage"],
                         "commercial":result["commercial"]["state"]},channel="chat",
                         eid=hashlib.sha256((sid+":"+request_id).encode()).hexdigest(),source="auralis-enterprise")
            self.cdp.record_event(s["profile"],e)
            with Lab.tx(self.db) as db:
                db.execute("INSERT INTO requests VALUES(?,?,?,?)",(sid,request_id,digest,json.dumps(result)))
            return result
    def qualify(self):
        with self.lock, Lab.tx(self.db) as db:
            ids=[r[0] for r in db.execute("SELECT cid FROM sessions WHERE stage='confirmed' AND cid IS NOT NULL ORDER BY rowid LIMIT 2")]
        return self.genesis.qualify(candidate_for(ids))
