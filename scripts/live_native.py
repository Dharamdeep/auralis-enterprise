"""Answers chats opened in Amazon Connect's own Test chat page, for a screen recording.

Connect does not expose a Test chat's text to this account, so Auralis acts on the intent
Lex recognised, passed as a contact attribute. The next message is put on the clipboard.
"""
import json, os, shutil, subprocess, sys, time, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
import live_connect_unomi as L
from live_journeys import SCRIPTS
from cdp import UnomiPlatform
from journeys import Journey
TOPICS={"SyncIssue":"my files are not syncing","InvoiceExportIssue":"my invoice is blank","StorageUpgrade":"I need more storage",
        "AccountLocked":"I am locked out of my account"}
ANSWERS={"ConfirmRepair":"Yes","AllowOffer":"Yes","DeclineOffer":"No","DisputeRepair":"No"}
NAME="Auralis-Unomi-DEMO"

def flow(alias):
    f=L.flow(alias,2); f["StartAction"]="hello"
    f["Actions"]+=[{"Identifier":"hello","Type":"UpdateContactAttributes","Parameters":{"Attributes":{"state":"new","auralisDemo":"yes"},"TargetContact":"Current"},
        "Transitions":{"NextAction":"wait","Errors":[{"NextAction":"sorry","ErrorType":"NoMatchingError"}],"Conditions":[]}}]
    return json.dumps(f)

def ensure_flow(instance,alias):
    old=[f for f in L.aws("connect","list-contact-flows",instance_id=instance)["ContactFlowSummaryList"] if f.get("Name")==NAME]
    if old:
        L.aws("connect","update-contact-flow-content",instance_id=instance,contact_flow_id=old[0]["Id"],content=flow(alias)); return old[0]["Id"]
    return L.aws("connect","create-contact-flow",instance_id=instance,name=NAME,type="CONTACT_FLOW",content=flow(alias),cli_error_format="json")["ContactFlowId"]

def recent(instance,since):
    end=datetime.now(timezone.utc)+timedelta(minutes=2); fmt=lambda d:d.strftime("%Y-%m-%dT%H:%M:%SZ")
    r=L.aws("connect","search-contacts",instance_id=instance,time_range={"Type":"INITIATION_TIMESTAMP","StartTime":fmt(since),"EndTime":fmt(end)},
            search_criteria={"Channels":["CHAT"]},sort={"FieldName":"INITIATION_TIMESTAMP","Order":"DESCENDING"},max_results="20")
    return [c["Id"] for c in r.get("Contacts",[])]

def attrs(instance,cid): return L.aws("connect","get-contact-attributes",instance_id=instance,initial_contact_id=cid)["Attributes"]
def clip(text):
    if shutil.which("pbcopy"): subprocess.run(["pbcopy"],input=text.encode())
def enter(text):
    with open("/dev/tty","w") as t: t.write(text); t.flush()
    with open("/dev/tty") as t: t.readline()

def run(ev,auto=None):
    writer,reader=UnomiPlatform(timeout=15),UnomiPlatform(timeout=15)
    if not reader.reachable(): raise L.Stop("Unomi did not answer. Is Docker running?")
    writer.prepare()
    i=[x for x in L.aws("connect","list-instances")["InstanceSummaryList"] if x["InstanceStatus"]=="ACTIVE"][0]; instance=i["Id"]
    alias=next(b["LexV2Bot"]["AliasArn"] for b in L.aws("connect","list-bots",instance_id=instance,lex_version="V2")["LexBots"] if not b["LexV2Bot"]["AliasArn"].endswith("TSTALIASID"))
    fid=ensure_flow(instance,alias); print("  ok  Flow ready in Amazon Connect: "+NAME)
    # Prove that a new chat can be noticed before anyone starts recording.
    since=datetime.now(timezone.utc)-timedelta(minutes=1); probe=None
    if not auto:
        t0=time.time()
        probe=L.aws("connect","start-chat-contact",instance_id=instance,contact_flow_id=fid,participant_details={"DisplayName":"Check"})["ContactId"]
        try: L.poll(lambda:probe in recent(instance,since),60,"Amazon Connect to list a new chat")
        finally:
            try: L.aws("connect","stop-contact",instance_id=instance,contact_id=probe)
            except L.Stop: pass
        ev["notice_seconds"]=round(time.time()-t0,1); print("  ok  New chats are noticed after about %d seconds"%ev["notice_seconds"])
    url=(i.get("InstanceAccessUrl") or "https://%s.my.connect.aws"%i["InstanceAlias"]).rstrip("/")+"/test-chat"
    print("\nTest chat page: "+url)
    ui=None
    if auto:
        from connect_browser import Browser
        ids=[f["Id"] for f in L.aws("connect","list-contact-flows",instance_id=instance)["ContactFlowSummaryList"]]
        ui=Browser(os.getenv("AURALIS_TEST_URL",url),auto,fid,ids); ev["_ui"]=ui
        print("\n>>> A new Chrome window has opened. LOG IN THERE, then press ENTER here."); ui.wait_login(); print("  ok  Logged in. Starting the chats; please don't touch anything.")
    else:
        if shutil.which("open"): subprocess.run(["open",url])
        enter("\nIn that page: Test Settings > choose the flow  %s  > Apply.\nStart your screen recording, then press ENTER here. "%NAME)
    customer="native-"+uuid.uuid4().hex[:12]; seen=set(ui.contacts()) if ui else {probe}|set(recent(instance,since)); start=datetime.now(timezone.utc)-timedelta(seconds=20)
    for k,(title,kind,lines) in enumerate(SCRIPTS):
        j=Journey(writer,customer,uuid.uuid4().hex)
        L.poll(lambda:sum(x["eventType"]=="auralisJourney" for x in reader.events_for(j.pid,limit=100))==k,30,"Unomi to store the last chat")
        greeting=j.greeting()
        if k and "I can see" not in greeting: raise L.Stop("Unomi history was not used in the greeting")
        e={"title":title,"greeting":greeting,"turns":[]}; ev["contacts"].append(e)
        clip(lines[0]); print("\n%d. %s\n   >> In Amazon Connect, start a new chat."%(k+1,title) if not ui else "\n%d. %s"%(k+1,title))
        if ui: ui.open_chat()
        def find():
            for c in (ui.contacts() if ui else recent(instance,start)):
                if c not in seen:
                    try: a=attrs(instance,c)
                    except L.Stop: continue  # an ID from elsewhere on the page
                    if a.get("auralisDemo")=="yes" and a.get("state")=="new": return c
        cid=L.poll(find,90 if ui else 240,"a new chat in Amazon Connect (IDs seen on the page: %d)"%(len(ui.ids) if ui else 0)); seen.add(cid); e["contact_id"]=cid
        put=lambda reply,state:L.aws("connect","update-contact-attributes",instance_id=instance,initial_contact_id=cid,attributes={"reply":reply,"state":state,"customerPlatform":"unomi"})
        put(greeting,"ready"); print("   Auralis: %s\n   %s"%(greeting,"" if ui else ">> Press Command+V then ENTER in the chat."))
        if ui: ui.sees(greeting); ui.pause(2); ui.say(lines[0])
        n,misses,done=0,0,False
        while not done:
            def heard():
                if ui: ui.pause(0.4)  # the browser's own requests only move while it is given time
                a=attrs(instance,cid); return a if a.get("state")=="waiting" else None
            a=L.poll(heard,60 if ui else 240,"the next message to reach Lex")
            intent=a.get("lexIntent",""); text=(TOPICS if n==0 else ANSWERS).get(intent)
            if text is None or (n==0 and intent!={"repair":"SyncIssue","genesis":"InvoiceExportIssue","opportunity":"StorageUpgrade","specialist":"AccountLocked"}[kind]):
                misses+=1
                if misses>(1 if ui else 3): raise L.Stop("Lex kept returning "+intent)
                clip(lines[n]); put("Sorry, I didn't quite catch that. Could you say it another way?","ready"); print("   (Lex heard %s; trying again)"%intent)
                if ui: ui.pause(5); ui.say(lines[n])
                continue
            r=j.respond(text); done=r["done"]; n+=1
            if done and k+1<len(SCRIPTS): clip(SCRIPTS[k+1][2][0])
            elif not done and n<len(lines): clip(lines[n])
            put(r["reply"],"end" if done else "ready")
            e["turns"].append({"lex_intent":intent,"auralis":r["reply"],"actions":r["actions"],"unomi_consent":reader.get_profile(j.pid)["consents"]["marketing"]["any"]["val"]})
            print("   Lex: %s\n   Auralis: %s"%(intent,r["reply"]))
            if ui:
                e["turns"][-1]["shown_on_screen"]=bool(ui.sees(r["reply"])); ui.pause(min(7,2+len(r["reply"])/60))
                if done: ui.close_chat()
                else: ui.say(lines[n])
                continue
            print("   >> Chat finished. Close it in Amazon Connect." if done else "   >> When the reply appears: Command+V, then ENTER.")
    ev["status"]="PASS"; print("\nAll four chats done."+("" if ui else " STOP YOUR RECORDING NOW."))

def main():
    out=Path(sys.argv[1]); ev={"status":"FAIL","started":L.now(),"contacts":[],"scope":"Native Amazon Connect Test chat, real Lex, real Unomi. Auralis on a local computer. Sample customer, simulated repair."}
    auto=Path(sys.argv[2]) if len(sys.argv)>2 else None
    try: run(ev,auto)
    except (Exception,KeyboardInterrupt) as e: ev["error"]=L.mask("%s: %s"%(type(e).__name__,e)); print("STOPPED: "+ev["error"])
    ui=ev.pop("_ui",None)
    if ui:
        try:
            ev["flow_choices_routed"]=ui.routed; ev["browser_notes"]=getattr(ui,"notes",[])[-14:]; ev["ids_seen"]=len(ui.ids); ev["recording_starts_at"]=round(getattr(ui,"start",0),1); v=ui.finish(); dest=auto/("auralis-amazon-connect-%s.webm"%time.strftime("%H%M%S"))
            Path(v).rename(dest); ev["recording"]=dest.name; print("Recording saved: %s"%dest)
        except Exception as e: ev["recording_error"]=str(e)[:300]
    ev["finished"]=L.now(); out.write_text(L.mask(json.dumps(ev,indent=1))+"\n"); print("RESULT: "+ev["status"]); return ev["status"]!="PASS"
if __name__=="__main__": sys.exit(main())
