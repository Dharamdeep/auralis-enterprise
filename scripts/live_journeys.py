"""Four journeys, one returning customer: real Amazon Connect and Lex, real Unomi.
Transport and flow are shared with live_connect_unomi.py; see its limits."""
import json, sys, tempfile, uuid
from pathlib import Path
import live_connect_unomi as L
from cdp import UnomiPlatform, TENANT
from journeys import Journey, genesis_check

SCRIPTS=[
 ("Recovery and repair","repair",["Hi, my project files stopped syncing this morning and they're not showing up on my other laptop. Can you help?",
   "Yes, I can see the latest files on both laptops now. Thank you!","Yes please, I'd be happy for someone to contact me about that."]),
 ("Automation Genesis","genesis",["I can see my invoices online, but every time I download the PDF it opens as a blank page.",
   "Yes, that worked. The PDF opens properly now.","No, please don't contact me about sales for now."]),
 ("Sales opportunity","opportunity",["Our team has grown and we're running out of storage. What are my options for a bigger plan?",
   "Yes, please ask someone to get in touch with me."]),
 ("Specialist review","specialist",["I'm locked out of my account and the recovery email never arrives. I need to get back in."]),
]

class Chat(L.Contact):
    def __init__(self,instance,flow_id,journey,greeting,reader,ev):
        L.GREETING=greeting; self.j=journey
        super().__init__(instance,flow_id,None,reader,journey.pid,None,ev)
    def snapshot(self,label): return None
    def turn(self,text):
        said=sum(m["role"]=="customer" for m in self.transcript())
        L.aws("connectparticipant","send-message",connection_token=self.token,content_type="text/plain",content=text)
        a=L.poll(lambda:(lambda a:a if a.get("state")=="waiting" else None)(self.attrs()),45,"Lex and the flow")
        mine=[m for m in self.transcript() if m["role"]=="customer"]
        if len(mine)<=said: raise L.Stop("Customer message missing from the Connect transcript")
        r=self.j.respond(mine[-1]["text"])
        L.aws("connect","update-contact-attributes",instance_id=self.i,initial_contact_id=self.id,
              attributes={"reply":r["reply"],"state":"end" if r["done"] else "ready","customerPlatform":"unomi","journey":r["journey"]})
        try: L.poll(lambda:self.shows(r["reply"]),30 if r["done"] else 90,"Connect to show the reply")
        except L.Stop:
            if not (r["done"] and self.ended): raise
            self.ev["final_reply_seen"]=False  # chat closed normally, but its last message was not captured
        p=self.reader.get_profile(self.pid)
        self.ev["turns"].append({"customer":mine[-1]["text"],"lex_intent":a.get("lexIntent"),"auralis":r["reply"],"actions":r["actions"],
            "unomi_consent":p["consents"]["marketing"]["any"]["val"]})
        print("  Customer: %s\n  Auralis:  %s"%(mine[-1]["text"],r["reply"])); return r

def run(ev):
    writer,reader=UnomiPlatform(timeout=15),UnomiPlatform(timeout=15)
    if not reader.reachable(): raise L.Stop("Unomi did not answer with its usual login. Is Docker running?")
    writer.prepare(); print("  ok  Unomi is running on this computer")
    inst=[i for i in L.aws("connect","list-instances")["InstanceSummaryList"] if i["InstanceStatus"]=="ACTIVE"]
    if len(inst)!=1: raise L.Stop("Expected one active Connect instance, found %d"%len(inst))
    instance=inst[0]["Id"]; ev["instance"]=inst[0].get("InstanceAlias")
    alias=next((b["LexV2Bot"]["AliasArn"] for b in L.aws("connect","list-bots",instance_id=instance,lex_version="V2")["LexBots"]
                if not b["LexV2Bot"]["AliasArn"].endswith("TSTALIASID")),None)
    if not alias: raise L.Stop("No published Lex bot is connected to this instance")
    ev["flow_id"]=fid=L.create_flow(instance,alias,ev); customer="live-"+uuid.uuid4().hex[:12]
    found=lambda pid:{e["_id"]:e for e in reader.events_for(pid,limit=100)}
    wrote=0
    for k,(title,kind,lines) in enumerate(SCRIPTS):
        print("\n%d. %s"%(k+1,title)); c=None; j=Journey(writer,customer,uuid.uuid4().hex); greeting=j.greeting()
        e={"title":title,"greeting":greeting,"turns":[],"unomi":[]}; ev["contacts"].append(e); ev["profile_id"]=j.pid
        if k and "I can see" not in greeting: raise L.Stop("Unomi history was not used in the greeting")
        try:
            c=Chat(instance,fid,j,greeting,reader,e); L.poll(lambda:c.shows(greeting),45,"the greeting from Amazon Connect")
            print("  Auralis:  "+greeting)
            for n,text in enumerate(lines):
                r=c.turn(text)
                if r["journey"]!=kind or r["done"]!=(n==len(lines)-1): raise L.Stop("Journey took an unexpected path")
            e["transcript"]=c.transcript(); e["connect_attributes"]=c.attrs()
        finally:
            if c: c.stop()
        wrote+=j.n; L.poll(lambda:len(found(j.pid))==wrote,30,"Unomi to store the events")
        e["unomi_events_total"]=wrote; print("  ok  %d events read back from Unomi"%wrote)
    p=reader.get_profile(j.pid); t=p[TENANT]
    ev["profile"]={"name":p["person"]["name"]["firstName"],"plan":t["entitlement"]["planName"],"storage_pct":t["usage"]["storageUsedPct"],
                   "contact_permission":p["consents"]["marketing"]["any"]["val"],"open_cases":t["service"]["openCaseCount"]}
    keep=("journey","outcome","name","interest","status","reason","consent","stage","published")
    ev["events"]=sorted(({"time":x["timestamp"],"type":x["eventType"],**{q:x[TENANT][q] for q in keep if q in x[TENANT]}}
                         for x in found(j.pid).values()),key=lambda x:x["time"])
    kinds=[x["type"] for x in ev["events"]]
    if kinds.count("auralisJourney")!=4 or kinds.count("auralisOpportunity")!=3 or kinds.count("auralisGenesisCandidate")!=1 or kinds.count("auralisSpecialistRequest")!=1:
        raise L.Stop("Unomi history does not match the four journeys")
    with tempfile.TemporaryDirectory() as d: ev["genesis"]=genesis_check(d)
    if ev["genesis"]["state"]!="qualified": raise L.Stop("Genesis qualification did not pass")
    print("  ok  Genesis: %d of %d safety tests passed, not published"%(sum(ev["genesis"]["tests"].values()),len(ev["genesis"]["tests"])))
    ev["status"]="PASS"

def main():
    out=Path(sys.argv[1]); ev={"status":"FAIL","started":L.now(),"contacts":[],"scope":"Real Amazon Connect chat, real Lex and real Apache Unomi. Auralis ran on a local computer, not in Lambda. Scripted customer messages, synthetic customer, simulated repair. Lead, Genesis candidate and specialist request are records only."}
    try: run(ev)
    except Exception as e: ev["error"]=L.mask("%s: %s"%(type(e).__name__,e)); print("STOPPED: "+ev["error"])
    ev["finished"]=L.now(); out.write_text(L.mask(json.dumps(ev,indent=1))+"\n"); print("RESULT: "+ev["status"])
    return 0 if ev["status"]=="PASS" else 1
if __name__=="__main__": sys.exit(main())
