"""Lex-shaped events -> packaged Lambda -> DynamoDB API -> real Apache Unomi.

Two separate contacts from one synthetic customer. Proves the link behind Amazon Lex;
it does not exercise Amazon Connect or Lex themselves. Stops on the first failed check.
  LAMBDA_URL   Lambda runtime endpoint (default: local runtime interface emulator)
  UNOMI_URL    the same Unomi, read independently of the Lambda
"""
import argparse, json, os, sys, urllib.request, uuid
from pathlib import Path
from cdp import UnomiPlatform, TENANT

URL=os.getenv("LAMBDA_URL","http://127.0.0.1:9000/2015-03-31/functions/function/invocations")

def check(ok,message):
    if not ok: raise RuntimeError("FAILED: "+message)
    print("  ok  "+message)

class Contact:
    def __init__(self,customer):
        self.sid=str(uuid.uuid4()); self.attrs={"auralisCustomerId":customer}; self.log=[]
    def say(self,text,intent="Support"):
        event={"messageVersion":"1.0","invocationSource":"DialogCodeHook","inputMode":"Text",
               "sessionId":self.sid,"inputTranscript":text,
               "bot":{"id":"e2e","aliasId":"e2e","name":"AuralisSupport","localeId":"en_US"},
               "sessionState":{"originatingRequestId":self.sid,"sessionAttributes":self.attrs,
                               "intent":{"name":intent,"state":"InProgress","slots":{}}}}
        req=urllib.request.Request(URL,data=json.dumps(event).encode())
        with urllib.request.urlopen(req,timeout=40) as r: out=json.load(r)
        if "sessionState" not in out: raise RuntimeError("Lambda error: "+json.dumps(out)[:600])
        self.attrs=out["sessionState"]["sessionAttributes"]
        reply=out["messages"][0]["content"]
        self.log.append({"customer":text,"auralis":reply,"stage":self.attrs["auralisStage"]})
        print("  customer: %s\n  auralis:  %s"%(text,reply))
        return reply,self.attrs

def main():
    p=argparse.ArgumentParser(); p.add_argument("--output"); a=p.parse_args()
    from cloud_runtime import digest
    customer="e2e-"+uuid.uuid4().hex[:12]; pid="demo-customer-"+digest(customer)[:24]
    cdp=UnomiPlatform(timeout=15)
    consent=lambda: cdp.get_profile(pid)["consents"]["marketing"]["any"]["val"]
    check(cdp.reachable(),"real Unomi answers"); check(cdp.get_profile(pid) is None,"customer is new to Unomi")
    print("Contact 1"); c=Contact(customer)
    _,at=c.say("My files are not syncing")
    check(at["auralisStage"]=="verified" and at["auralisCustomerPlatform"]=="unomi","repair verified, context from Unomi")
    check(consent()=="n","Unomi profile created without marketing consent")
    c.say("fixed","ConfirmRepair"); offer,_=c.say("yes offers","AllowOffer")
    import time
    check(consent()=="y","opt-in read back from Unomi")
    c.say("no offers","DeclineOffer"); check(consent()=="n","withdrawal read back from Unomi")
    for _ in range(20):
        events=[e for e in cdp.events_for(pid) if e["eventType"]=="auralisChatDecision"]
        if len({e["_id"] for e in events})==4: break
        time.sleep(1)
    check(len({e["_id"] for e in events})==4,"four decision events stored in Unomi")
    decided=next(e[TENANT]["commercial"] for e in events if e[TENANT]["turn"]==3)
    check(decided in {"recommendation","holdout"} and (decided=="recommendation")==("Optional recommendation" in offer),
          "customer sees an offer only when one was decided (%s)"%decided)
    print("Contact 2 (new session, same customer)"); d=Contact(customer)
    reply,at=d.say("sync broken")
    check("Welcome back" in reply and "confirmed resolved" in reply,"second contact uses history from Unomi")
    check(consent()=="n" and "Optional recommendation" not in reply,"withdrawn consent still respected")
    result={"status":"PASS","data":"synthetic","profile_id":pid,"contacts":[c.log,d.log],
            "events":[{"type":e["eventType"],"timestamp":e["timestamp"],"stage":e[TENANT].get("stage"),
                       "commercial":e[TENANT].get("commercial")} for e in events],
            "scope":"Lex-shaped events into the packaged Lambda; real Unomi. Amazon Connect and Lex not exercised. Synthetic repair provider."}
    if a.output: Path(a.output).write_text(json.dumps(result,indent=2)+"\n")
    print("PASS")
if __name__=="__main__":
    try: main()
    except RuntimeError as e: sys.exit(str(e))
