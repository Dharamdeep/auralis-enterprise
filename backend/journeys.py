"""Four customer journeys over one CDP profile: repair, Genesis, opportunity, specialist.

Rule-based, not an LLM. The repair runs through CloudEngine against a synthetic provider.
A Genesis candidate, an opportunity and a specialist request are records in the CDP for
people to review; nothing is published, sold, dispatched or sent.
"""
import re
from cdp import TENANT, event_doc
from cloud_runtime import CloudEngine, MemoryStore, digest
from demo_profiles import CONTEXTS
from frontier_engine import decide
from policy import PROFILE, classify

OUTCOME="auralisJourney"
MEMORY={"repair":"we resolved your file sync issue last time","genesis":"we solved your invoice download issue last time",
        "opportunity":"you're interested in more storage","specialist":"your account access request is waiting for a specialist"}

def topic(text):
    t=text.casefold()
    if re.search(r"\block(ed)? out\b|\b(can't|cannot) (sign|log) in\b",t): return "specialist"
    if "invoice" in t: return "genesis"
    if classify(text)=="sync": return "repair"
    if re.search(r"\b(storage|bigger plan|larger plan)\b",t): return "opportunity"
    return "specialist"

def agrees(text):
    """Anything unclear counts as no: consent and confirmation must be explicit."""
    t=text.casefold()
    return bool(re.search(r"\byes\b",t)) and not re.search(r"\b(no|not|don't|never)\b",t)

class Journey:
    def __init__(self,cdp,customer,session):
        self.cdp,self.customer,self.session=cdp,customer,session
        self.engine=CloudEngine(MemoryStore(),cdp=cdp)
        self.pid="demo-customer-"+digest(customer)[:24]; self.name=None; self.step=0; self.n=0
    def _profile(self):
        p=self.cdp.get_profile(self.pid)
        if not p: raise RuntimeError("Customer profile unavailable; no decision")
        return p
    def _engine(self,command):
        self.n+=1
        return self.engine.chat({"session":self.session,"request_id":"%s-%d"%(self.session,self.n),"message":command,"customer":self.customer})
    def _record(self,kind,**data):
        self.n+=1
        self.cdp.record_event(self.pid,event_doc(kind,self.pid,data,channel="chat",
            eid=digest("%s:%s:%d"%(self.session,kind,self.n)),source="amazon-connect"))
    def _consent(self,yes):
        p=self._profile(); p["consents"]["marketing"]={"any":{"val":"y" if yes else "n"}}; self.cdp.upsert_profile(p)
    def _target(self):
        offer=decide(self._profile(),dict(CONTEXTS[PROFILE],channel="chat",auth="VERIFIED")).get("offer") or {}
        return ((offer.get("offer") or {}).get("to") or [{}])[0].get("product")
    def greeting(self):
        """Read before the chat starts, so Connect opens with what the CDP remembers."""
        p=self.cdp.get_profile(self.pid)
        if not p: return "Hi there! How can I help you today?"
        past=[e for e in self.cdp.events_for(self.pid,limit=100) if e["eventType"]==OUTCOME]
        last=max(past,key=lambda e:(e["timestamp"],e[TENANT]["order"]),default=None)
        name=p["person"]["name"]["firstName"]
        return "Welcome back, %s.%s How can I help you today?"%(name," I can see "+MEMORY[last[TENANT]["journey"]]+"." if last else "")
    def _finish(self,**data):
        order=sum(e["eventType"]==OUTCOME for e in self.cdp.events_for(self.pid,limit=100))+1
        self._record(OUTCOME,journey=self.name,order=order,**data)
    def respond(self,text):
        if self.name is None: self.name=topic(text)
        self.step+=1
        reply,done,actions=getattr(self,"_"+self.name)(text)
        return {"reply":reply,"done":done,"actions":actions,"journey":self.name}
    def _handoff(self,reason):
        self._record("auralisSpecialistRequest",reason=reason,status="recorded_for_review")
        self._finish(outcome="specialist_required")
        return ("I'm sorry this isn't resolved. I've recorded it for a specialist to review, along with what we've tried so far.",
                True,["Specialist request recorded"])
    # 1. Recovery and repair, ending in an opportunity
    def _repair(self,text):
        if self.step==1:
            r=self._engine("sync broken")
            if r["stage"]!="verified": self.name="specialist"; return self._handoff("sync_not_verified")
            p=self._profile()
            return ("I'm sorry about that, %s. I've looked at your account and found a stalled sync job on your %s plan. I've restarted it and checked that it completed. Could you look on your other laptop and tell me if your files are there?"
                    %(p["person"]["name"]["firstName"],p[TENANT]["entitlement"]["planName"]),False,
                    ["Profile and plan read","Repair run once","Result checked separately"])
        if self.step==2:
            if not agrees(text): self._engine("not fixed"); self.name="specialist"; return self._handoff("customer_reports_not_fixed")
            self._engine("fixed"); pct=self._profile()[TENANT]["usage"]["storageUsedPct"]
            return ("That's great to hear. I also noticed your storage is %d%% full, which can stop new files from syncing. Would you like a specialist to contact you about a larger plan?"%pct,
                    False,["Customer confirmed the fix","Storage need found","Asked before any offer"])
        return self._permission(text,engine=True)
    def _permission(self,text,engine=False):
        yes=agrees(text)
        if engine: self._engine("yes offers" if yes else "no offers")
        else: self._consent(yes)
        if yes:
            target=self._target() or "a larger storage plan"
            self._record("auralisOpportunity",interest=target,status="open_for_review",consent="y")
            self._finish(outcome="opportunity_recorded")
            return ("Thank you. I've recorded your interest in %s and your permission for a specialist to contact you. Nothing has been purchased. Have a lovely day!"%target,
                    True,["Permission saved","Opportunity lead recorded: "+target])
        self._finish(outcome="resolved_no_contact")
        return ("No problem at all. I've noted that you don't want to be contacted about this. Have a lovely day!",True,["No contact preference saved"])
    # 2. New problem, guided fix, Genesis candidate
    def _genesis(self,text):
        if self.step==1:
            self._profile()
            return ("Thanks for explaining. This is new to me, so I don't have an approved automatic fix yet, but we can solve it together. Please open the invoice in a private browser window, allow PDF downloads for this site, and download it again. Did that work?",
                    False,["No approved playbook found","Guided steps given"])
        if self.step==2:
            if not agrees(text): self.name="specialist"; return self._handoff("guided_steps_failed")
            self._record("auralisGenesisCandidate",name="invoice_pdf_download",status="needs_review",confirmed_cases=1,
                         steps=["open_private_window","allow_pdf_downloads","download_again"],published=False)
            return ("I'm glad that worked. I've saved these steps as a candidate for a new automated fix, and our team will review it before it's ever used. Before you go, are you still happy for us to contact you about storage?",
                    False,["Customer confirmed the steps","Genesis candidate created","Human review required"])
        yes=agrees(text); self._consent(yes)
        if not yes: self._record("auralisOpportunity",status="withdrawn",consent="n")
        self._finish(outcome="resolved_guided")
        if yes: return ("Thank you, I've kept your permission in place. Have a lovely day!",True,["Permission kept"])
        return ("Of course. I've withdrawn your permission, so our sales team won't contact you. Have a lovely day!",True,
                ["Permission withdrawn","Opportunity lead closed"])
    # 3. Customer-led opportunity
    def _opportunity(self,text):
        if self.step>1: return self._permission(text)
        p=self._profile(); t=p[TENANT]; target=self._target()
        before="You asked us earlier not to contact you, so I want to check first: may" if p["consents"]["marketing"]["any"]["val"]!="y" else "May"
        return ("Congratulations on the growing team! You're using %d%% of your %dGB today, so %s could be a better fit. %s a specialist contact you to talk it through?"
                %(t["usage"]["storageUsedPct"],t["usage"]["storageQuotaGb"],target or "a larger plan",before),False,
                ["Buying intent recognised","Usage read","Earlier 'no contact' choice respected"])
    # 4. Human judgement
    def _specialist(self,text):
        p=self._profile(); p[TENANT]["service"]["openCaseCount"]=1; self.cdp.upsert_profile(p)
        self._record("auralisSpecialistRequest",reason="account_access",status="recorded_for_review")
        self._finish(outcome="specialist_required")
        return ("I'm sorry, that must be frustrating. To keep your account safe, I can't change access without checking your identity, so this needs a person. I've recorded it for a specialist to review, together with your history, so you won't have to explain it all again. Nothing on your account has been changed.",
                True,["Identity check needed","No account change made","Specialist request recorded","Offers paused"])

def genesis_check(directory):
    """Run the real qualification suite on the repair playbook, from two confirmed local cases."""
    from cdp import LocalPlatform
    from orchestrator import Orchestrator
    from pathlib import Path
    o=Orchestrator(directory,platform=LocalPlatform(Path(directory)/"p.sqlite"))
    for _ in range(2):
        s=o.start(); o.chat(s,"1","sync broken"); o.chat(s,"2","fixed")
    q=o.qualify()
    return {"playbook":q["manifest"]["name"],"tests":q["tests"],"state":q["state"],"published":q["published"]}
