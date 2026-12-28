"""Portable sandbox vertical slice. DynamoDB is the durable store, not Lambda /tmp.
No customer PII or real provider mutations. Local tests use a CAS-compatible fake.
"""
import copy
import hashlib
import json
import os
import threading
from cdp import TENANT, UnomiPlatform, event_doc
from policy import classify, synthetic_profile, commercial_decision
from execution_contract import require_authorization, reconcile, Outcome

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

class Conflict(Exception):
    pass

class DynamoStore:
    """Conditional per-record revision writes; reads use DynamoDB strong consistency."""
    def __init__(self, client, table):
        self.client=client
        self.table=table
    def get(self,key):
        r=self.client.get_item(TableName=self.table,Key={"pk":{"S":key}},ConsistentRead=True)
        item=r.get("Item")
        return (int(item["rev"]["N"]),json.loads(item["payload"]["S"])) if item else (None,None)
    def put(self,key,rev,data):
        new=1 if rev is None else rev+1
        args={"TableName":self.table,"Item":{"pk":{"S":key},"rev":{"N":str(new)},
                "payload":{"S":json.dumps(data,sort_keys=True,separators=(",",":"))}},
              "ConditionExpression":"attribute_not_exists(pk)" if rev is None else "#r = :old"}
        if rev is not None:
            args["ExpressionAttributeNames"]={"#r":"rev"}
            args["ExpressionAttributeValues"]={":old":{"N":str(rev)}}
        try: self.client.put_item(**args)
        except Exception as exc:
            if getattr(exc,"response",{}).get("Error",{}).get("Code")=="ConditionalCheckFailedException":
                raise Conflict(key) from exc
            raise
        return new

class MemoryStore:
    """Thread-safe fake for deterministic boundary tests, not a DynamoDB emulator."""
    def __init__(self):
        self.items={}
        self.lock=threading.Lock()
    def get(self,key):
        with self.lock: return copy.deepcopy(self.items.get(key,(None,None)))
    def put(self,key,rev,data):
        with self.lock:
            if self.items.get(key,(None,None))[0]!=rev: raise Conflict(key)
            new=1 if rev is None else rev+1
            self.items[key]=(new,copy.deepcopy(data))
            return new

FAULTS={"demo lost acknowledgement":"lost_ack","demo conflicting verification":"conflict",
        "demo provider unavailable":"unavailable","demo safe retry":"no_apply"}

RETURNING={"confirmed":"Welcome back. I can see your previous repair was confirmed resolved. ",
           "handoff":"Welcome back. I can see your previous contact needed a specialist. "}

class CloudEngine:
    def __init__(self,store,allow_faults=False,after_provider=None,cdp=None):
        self.store=store
        self.cdp=cdp  # None: synthetic profile stays inside the session record
        self.allow_faults=allow_faults
        self.after_provider=after_provider or (lambda:None)
    def _session(self,sid,customer=None):
        # A stable customer key lets a later contact find the same CDP profile.
        profile=synthetic_profile("customer-"+digest(customer)[:24] if customer else sid)
        s={"session":sid,"stage":"ready","profile":profile,
           "case":None,"active":None,"requests":{},"returning":None}
        if self.cdp:
            stored=self.cdp.get_profile(profile["_id"])
            if stored:
                s["profile"]=stored
                s["returning"]=self._last_outcome(profile["_id"])
            else:
                self.cdp.upsert_profile(profile)
        return s
    def _last_outcome(self,pid):
        # Timestamps have one-second resolution; the turn number breaks ties.
        seen=[e for e in self.cdp.events_for(pid) if e["eventType"]=="auralisChatDecision"]
        last=max(seen,key=lambda e:(e["timestamp"],e[TENANT].get("turn",0)),default=None)
        return last[TENANT].get("stage") if last else None
    def _refresh(self,s):
        """The CDP is authoritative for consent; an unreadable profile stops the turn."""
        if self.cdp:
            p=self.cdp.get_profile(s["profile"]["_id"])
            if not p: raise RuntimeError("Customer profile unavailable; no decision")
            s["profile"]=p
    def _publish(self,s,rid,result):
        """Runs before the session commit. A retry can repeat it: the profile write is
        idempotent and the event keeps the same _id, so readers de-duplicate on _id."""
        if self.cdp:
            pid=s["profile"]["_id"]
            self.cdp.upsert_profile(s["profile"])
            self.cdp.record_event(pid,event_doc("auralisChatDecision",pid,
                {"case":(s["case"] or {}).get("id"),"stage":s["stage"],"turn":len(s["requests"]),
                 "commercial":result["commercial"]["state"]},channel="chat",
                eid=digest(s["session"]+":"+rid),source="amazon-connect"))
    def _event(self,c,event,detail=""):
        c["events"].append({"event":event,"detail":detail})
    def _result(self,s,reply):
        c=s["case"]
        return {"session":s["session"],"stage":s["stage"],"reply":reply,
                "case":copy.deepcopy(c),"commercial":commercial_decision(s["profile"],c),
                "next_turn":len(s["requests"]),"channel":"amazon-connect","profile":{"platform":self.cdp.key if self.cdp else "dynamodb",
                "id":s["profile"]["_id"],"name":"Synthetic Aisha"}}
    def _reserve_case(self,s,scenario):
        cid=digest("case:"+s["session"])
        c={"id":cid,"state":"inflight","attempts":1,"provider_effects":None,
           "confirmed":False,"consent":False,"commercial":"suppressed","scenario":scenario,
           "events":[],"queue":None,"owner":None}
        self._event(c,"RESERVED","Synthetic capability repair_sync; stable case ID")
        self._event(c,"DISPATCH","Provider operation key "+cid)
        s["case"]=c
        s["stage"]="running"
    def _execute(self,s):
        c=s["case"]; cid=c["id"]; mode=c["scenario"]; key="provider#"+cid
        require_authorization(identity=True,approval=True,release_valid=True,
                              paused=os.getenv("AURALIS_PAUSE_WRITES","0")=="1")
        # Separate immutable provider record acts as durable idempotency receipt.
        # On replay, existing record suppresses a duplicate provider side effect.
        rev,receipt=self.store.get(key)
        if receipt is None:
            if mode=="no_apply":
                self._event(c,"ABSENCE_VERIFIED","Synthetic provider confirms first attempt did not apply")
                c["attempts"]=2
            try:
                self.store.put(key,None,{"operation":cid,"action":"repair_sync","before":0,"current":1})
            except Conflict:
                pass
            self.after_provider()  # fault test: loss between provider commit and case commit
        if mode in ("lost_ack","conflict","unavailable"):
            self._event(c,"ACK_MISSING","Reconcile separate provider receipt; no blind retry")
        if mode=="unavailable":
            c["state"]=s["stage"]="handoff"; c["queue"]="specialist_required"
            self._event(c,"HANDOFF_REQUIRED","Provider evidence unavailable; no commercial action")
            return "I cannot verify this safely. Specialist assistance is required; no offer will be shown."
        _,receipt=self.store.get(key)
        observed=receipt["current"] if receipt else None
        if mode=="conflict" and receipt: observed+=1
        valid=bool(receipt and receipt["operation"]==cid and receipt["action"]=="repair_sync")
        outcome=reconcile(expected=1,observed=observed,receipt_valid=valid,fresh=True)
        c["provider_effects"]=receipt["current"] if receipt else None
        if outcome!=Outcome.VERIFIED:
            c["state"]=s["stage"]="handoff";c["queue"]="specialist_required"
            self._event(c,"HANDOFF_REQUIRED","Missing or conflicting evidence")
            return "Verification failed. Specialist assistance is required; no offer will be shown."
        c["state"]=s["stage"]="verified"
        self._event(c,"VERIFIED","Strongly consistent provider read-back. One synthetic effect.")
        return "Your sync repair is verified. Please check and reply 'fixed'."
    def chat(self,payload):
        sid=digest("lex:"+payload["session"]); rid=payload["request_id"]; msg=payload["message"].strip()
        if not msg or len(msg)>1000 or not rid or len(rid)>128: raise ValueError("Invalid input")
        ih=digest(msg); key="session#"+sid
        # Bounded CAS loop; same active request may recover after Lambda timeout.
        # Different request cannot overtake an unresolved one.
        for _ in range(12):
            rev,s=self.store.get(key)
            if s is None:
                try: self.store.put(key,None,self._session(sid,payload.get("customer")))
                except Conflict: pass
                continue
            self._refresh(s)
            old=s["requests"].get(rid)
            if old:
                if old!=ih: raise ValueError("Request ID payload conflict")
                return self._result(s,"Duplicate delivery ignored. Current case status shown.")
            if len(s["requests"])>=40: raise ValueError("Demo session limit reached; start another chat")
            active=s["active"]
            if active and (active["id"]!=rid or active["hash"]!=ih):
                raise ValueError("Previous request in flight; do not overtake")
            intent=classify(msg)
            if not active:
                s["active"]={"id":rid,"hash":ih}
                if s["stage"]=="ready" and intent=="sync":
                    scenario=FAULTS.get(msg.casefold(),"normal") if self.allow_faults else "normal"
                    if msg.casefold() in FAULTS and not self.allow_faults:
                        raise ValueError("Fault injection disabled")
                    self._reserve_case(s,scenario)
                try: self.store.put(key,rev,s)
                except Conflict: pass
                continue
            c=s["case"]
            if s["stage"]=="running":
                reply=self._execute(s)
            elif intent=="decline":
                s["profile"]["consents"]["marketing"]={"any":{"val":"n"}}
                if c:
                    c["consent"]=False; c["commercial"]="suppressed"
                    self._event(c,"COMMERCIAL_CONSENT","revoked")
                reply="Understood. No offers will be made."
            elif intent=="dispute" and s["stage"] in {"verified","confirmed"}:
                c["confirmed"]=False;c["consent"]=False;c["commercial"]="suppressed"
                s["profile"]["consents"]["marketing"]={"any":{"val":"n"}}
                c["state"]=s["stage"]="handoff";c["queue"]="specialist_required"
                self._event(c,"HANDOFF_REQUIRED","Customer reports the repair did not work")
                reply="I am sorry this is not resolved. Specialist assistance is required. No offers will be shown."
            elif intent=="confirm" and s["stage"]=="verified":
                c["confirmed"]=True;s["stage"]="confirmed"
                self._event(c,"CUSTOMER_CONFIRMED")
                reply="Confirmed resolved. Would you like an optional storage recommendation? Reply 'yes offers' or 'no offers'."
            elif intent=="opt_in" and s["stage"]=="confirmed":
                s["profile"]["consents"]["marketing"]={"any":{"val":"y"}}
                c["consent"]=True
                c["commercial"]="holdout" if int(digest(c["id"]),16)%10==0 else "evaluate_only"
                self._event(c,"COMMERCIAL_CONSENT","granted")
                reply="Consent recorded. Checking relevant recommendations only; no purchase is made."
            elif s["stage"]=="verified":
                reply="Please confirm whether sync works by replying 'fixed'. No offer before confirmation."
            elif s["stage"]=="confirmed":
                reply="Reply 'yes offers' or 'no offers' to manage optional recommendations."
            else:
                s["stage"]="handoff"
                reply="Specialist assistance is required. No automated change or offer."
            if not s["requests"] and s.get("returning"):
                reply=RETURNING.get(s["returning"],"Welcome back. ")+reply
            s["active"]=None
            s["requests"][rid]=ih
            result=self._result(s,reply)
            self._publish(s,rid,result)
            try:
                self.store.put(key,rev,s)
                return result
            except Conflict: continue
        raise RuntimeError("Concurrent requests; safe retry with same request ID")

_cdp=None

def unomi_from_env():
    """Connect to Unomi only when asked, and never fall back to another store silently."""
    global _cdp
    if os.getenv("CUSTOMER_PLATFORM","dynamodb")!="unomi": return None
    if _cdp is None:
        url=os.environ["UNOMI_URL"]
        if not url.startswith("https://") and os.getenv("UNOMI_PRIVATE_NETWORK")!="1":
            raise ValueError("HTTPS is mandatory unless Unomi is on a private network")
        cdp=UnomiPlatform(url,os.environ["UNOMI_USER"],os.environ["UNOMI_PASSWORD"])
        cdp.prepare()
        _cdp=cdp
    return _cdp

def aws_chat(payload):
    import boto3  # provided by the AWS Lambda Python runtime
    engine=CloudEngine(DynamoStore(boto3.client("dynamodb"),os.environ["AURALIS_TABLE"]),
                       allow_faults=os.getenv("AURALIS_DEMO_FAULTS","0")=="1",cdp=unomi_from_env())
    return engine.chat(payload)
