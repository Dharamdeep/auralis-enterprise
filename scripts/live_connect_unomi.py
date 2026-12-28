"""Live run: Amazon Connect chat + Lex <-> this computer <-> Apache Unomi.

For workshop accounts where Lambda and servers are not available. The published flow
passes each customer message through Lex, then waits; this process reads the message from
the Connect transcript, decides using Unomi, and returns the reply as a contact attribute.
Customer messages are scripted, the customer is synthetic and the repair provider is
simulated. Uses the AWS CLI and the credentials already in the terminal. Creates one new
contact flow and two chat contacts; changes no existing flow.
"""
import json, re, subprocess, sys, time, uuid
from datetime import datetime, timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from cdp import UnomiPlatform, TENANT
from cloud_runtime import CloudEngine, MemoryStore, digest

SCRIPT_1=["My files are not syncing","fixed","yes offers","no offers"]
SCRIPT_2=["My files are not syncing","fixed"]
GREETING="Hello, this is Auralis support. How can I help?"
mask=lambda s: re.sub(r"[A-Za-z0-9_+/=]{60,}","MASKED",re.sub(r"\b\d{12}\b","ACCOUNT",str(s)))
now=lambda: datetime.now(timezone.utc).isoformat(timespec="milliseconds")

class Stop(Exception): pass

def aws(service,op,**kw):
    cmd=["aws",service,op,"--region","us-east-1","--output","json","--cli-connect-timeout","10","--cli-read-timeout","25"]
    for k,v in kw.items():
        cmd.append("--"+k.replace("_","-"))
        if v is not True: cmd.append(v if isinstance(v,str) else json.dumps(v))
    r=subprocess.run(cmd,capture_output=True,text=True)
    if r.returncode: raise Stop("%s %s: %s"%(service,op,mask(r.stderr.strip())[:900]))
    return json.loads(r.stdout) if r.stdout.strip() else {}

def flow(alias,wait):
    to=lambda n,errors=(),conditions=None: {"NextAction":n,"Errors":[{"NextAction":x,"ErrorType":e} for e,x in errors],
        "Conditions":[{"NextAction":x,"Condition":{"Operator":"Equals","Operands":[o]}} for o,x in (conditions or [])]}
    act=lambda i,t,p,tr: {"Identifier":i,"Type":t,"Parameters":p,"Transitions":tr}
    return {"Version":"2019-10-30","StartAction":"ask","Metadata":{},"Actions":[
        act("ask","ConnectParticipantWithLexBot",{"Text":"$.Attributes.reply","LexV2Bot":{"AliasArn":alias}},
            to("record",[("NoMatchingCondition","record"),("NoMatchingError","sorry")])),
        act("record","UpdateContactAttributes",{"Attributes":{"state":"waiting","lexIntent":"$.Lex.IntentName"},"TargetContact":"Current"},
            to("wait",[("NoMatchingError","sorry")])),
        act("wait","Wait",{"TimeoutSeconds":str(wait)},to("check",[("NoMatchingError","sorry")],[("WaitCompleted","check")])),
        act("check","Compare",{"ComparisonValue":"$.Attributes.state"},
            to("wait",[("NoMatchingCondition","wait")],[("ready","ask"),("end","last")])),
        act("last","MessageParticipant",{"Text":"$.Attributes.reply"},to("bye",[("NoMatchingError","bye")])),
        act("sorry","MessageParticipant",{"Text":"A specialist is needed. No changes were made."},to("bye",[("NoMatchingError","bye")])),
        act("bye","DisconnectParticipant",{},{})]}

def create_flow(instance,alias):
    error=None
    for wait in (2,5,10,60):
        try:
            r=aws("connect","create-contact-flow",instance_id=instance,name="AuralisUnomiLive-"+uuid.uuid4().hex[:6],
                  type="CONTACT_FLOW",content=json.dumps(flow(alias,wait)))
            print("  ok  Amazon Connect accepted the new flow (wait %ss)"%wait); return r["ContactFlowId"]
        except Stop as e:
            error=e
            if "InvalidContactFlow" not in str(e): break
    raise error

def poll(fn,seconds,what):
    end=time.time()+seconds
    while time.time()<end:
        v=fn()
        if v: return v
        time.sleep(1)
    raise Stop("Timed out waiting for "+what)

class Contact:
    def __init__(self,instance,flow_id,engine,reader,pid,customer,evidence):
        self.i,self.engine,self.reader,self.pid,self.customer=instance,engine,reader,pid,customer
        self.ev=evidence; self.n=0
        c=aws("connect","start-chat-contact",instance_id=instance,contact_flow_id=flow_id,
              participant_details={"DisplayName":"Aisha (synthetic)"},attributes={"reply":GREETING,"state":"ready"})
        self.id=c["ContactId"]; self.ev["contact_id"]=self.id
        p=aws("connectparticipant","create-participant-connection",type=["WEBSOCKET","CONNECTION_CREDENTIALS"],
              participant_token=c["ParticipantToken"])
        self.token=p["ConnectionCredentials"]["ConnectionToken"]
    def transcript(self):
        r=aws("connectparticipant","get-transcript",connection_token=self.token,max_results="100",
              scan_direction="BACKWARD",sort_order="ASCENDING")
        return [{"role":"customer" if t.get("ParticipantRole")=="CUSTOMER" else "auralis","text":t.get("Content",""),
                 "time":t["AbsoluteTime"]} for t in r.get("Transcript",[]) if t.get("Type")=="MESSAGE"]
    def attrs(self): return aws("connect","get-contact-attributes",instance_id=self.i,initial_contact_id=self.id)["Attributes"]
    def shows(self,text): return any(m["role"]=="auralis" and m["text"].strip()==text.strip() for m in self.transcript())
    def snapshot(self,label):
        p=self.reader.get_profile(self.pid)
        self.ev["unomi"].append({"after":label,"time":now(),"consent":p["consents"]["marketing"]["any"]["val"] if p else None,
                                 "events":len(events(self.reader,self.pid)) if p else 0})
    def turn(self,text,last):
        said=sum(m["role"]=="customer" for m in self.transcript())
        aws("connectparticipant","send-message",connection_token=self.token,content_type="text/plain",content=text)
        a=poll(lambda:(lambda a:a if a.get("state")=="waiting" else None)(self.attrs()),45,"Lex and the flow to handle '%s'"%text)
        mine=[m for m in self.transcript() if m["role"]=="customer"]
        if len(mine)<=said: raise Stop("Customer message missing from the Connect transcript")
        heard=mine[-1]["text"]  # what Connect recorded, not the local variable
        self.n+=1
        r=self.engine.chat({"session":self.id,"request_id":digest("%s:%d"%(self.id,self.n)),"message":heard,"customer":self.customer})
        reply=r["reply"]; offer=(r["commercial"].get("offer") or {}).get("offer",{}).get("to",[{}])[0].get("product")
        if r["commercial"]["state"]=="recommendation" and offer: reply+=" Optional recommendation: "+offer+". No purchase made."
        aws("connect","update-contact-attributes",instance_id=self.i,initial_contact_id=self.id,
            attributes={"reply":reply,"state":"end" if last else "ready","customerPlatform":"unomi","outcome":r["stage"]})
        poll(lambda:self.shows(reply),90,"Connect to show the reply")
        self.ev["turns"].append({"customer":heard,"lex_intent":a.get("lexIntent"),"auralis":reply,"stage":r["stage"],
                                 "commercial":r["commercial"]["state"]})
        self.snapshot(heard); print("  customer: %s   [Lex: %s]\n  auralis:  %s"%(heard,a.get("lexIntent"),reply))
        return reply,r
    def stop(self):
        try: aws("connect","stop-contact",instance_id=self.i,contact_id=self.id)
        except Stop: pass  # already ended by the flow

def events(cdp,pid): return {e["_id"]:e for e in cdp.events_for(pid,limit=100) if e["eventType"]=="auralisChatDecision"}

def run(ev):
    writer,reader=UnomiPlatform(timeout=15),UnomiPlatform(timeout=15)
    if not reader.reachable(): raise Stop("Unomi did not answer with its usual login. Is Docker running?")
    writer.prepare(); print("  ok  Unomi is running on this computer")
    inst=[i for i in aws("connect","list-instances")["InstanceSummaryList"] if i["InstanceStatus"]=="ACTIVE"]
    if len(inst)!=1: raise Stop("Expected one active Connect instance, found %d"%len(inst))
    instance=inst[0]["Id"]; ev["instance"]=inst[0].get("InstanceAlias")
    bots=[b["LexV2Bot"]["AliasArn"] for b in aws("connect","list-bots",instance_id=instance,lex_version="V2")["LexBots"]]
    alias=next((b for b in bots if not b.endswith("TSTALIASID")),None)
    if not alias: raise Stop("No published Lex bot is connected to this instance")
    fid=create_flow(instance,alias); customer="live-"+uuid.uuid4().hex[:12]; pid="demo-customer-"+digest(customer)[:24]
    ev.update(flow_id=fid,profile_id=pid)
    if reader.get_profile(pid) is not None: raise Stop("Customer was expected to be new")
    engine=CloudEngine(MemoryStore(),cdp=writer)
    for k,(name,script) in enumerate([("Contact 1",SCRIPT_1),("Contact 2, same customer, new chat",SCRIPT_2)]):
        print(name); c_ev={"name":name,"turns":[],"unomi":[]}; ev["contacts"].append(c_ev); c=None
        try:
            c=Contact(instance,fid,engine,reader,pid,customer,c_ev)
            poll(lambda:c.shows(GREETING),45,"the greeting from Amazon Connect")
            for j,text in enumerate(script):
                reply,r=c.turn(text,j==len(script)-1)
                if j==0 and r["stage"]!="verified": raise Stop("Repair was not verified")
                if k and j==0 and "Welcome back" not in reply: raise Stop("Second contact did not use Unomi history")
            c_ev["transcript"]=c.transcript(); c_ev["connect_attributes"]=c.attrs()
        finally:
            if c:
                c_ev.setdefault("transcript",c.transcript()); c.stop()
        want=len(SCRIPT_1)+(len(SCRIPT_2) if k else 0)
        poll(lambda:len(events(reader,pid))==want,30,"Unomi to store %d events"%want)
        print("  ok  %d events read back from Unomi"%want)
    if reader.get_profile(pid)["consents"]["marketing"]["any"]["val"]!="n": raise Stop("Withdrawn consent was not kept")
    ev["events"]=sorted(({"time":e["timestamp"],"turn":e[TENANT]["turn"],"stage":e[TENANT]["stage"],
                          "commercial":e[TENANT]["commercial"]} for e in events(reader,pid).values()),key=lambda e:(e["time"],e["turn"]))
    ev["status"]="PASS"

def main():
    out=Path(sys.argv[1] if len(sys.argv)>1 else "live-evidence.json")
    ev={"status":"FAIL","started":now(),"contacts":[],"scope":"Real Amazon Connect chat, real Lex and real Apache Unomi. Decision engine ran on a local computer, not in Lambda. Scripted customer messages, synthetic customer, simulated repair."}
    try: run(ev)
    except Exception as e: ev["error"]=mask("%s: %s"%(type(e).__name__,e)); print("STOPPED: "+ev["error"])
    ev["finished"]=now(); out.write_text(mask(json.dumps(ev,indent=1))+"\n")
    print("RESULT: "+ev["status"]); return 0 if ev["status"]=="PASS" else 1
if __name__=="__main__": sys.exit(main())
