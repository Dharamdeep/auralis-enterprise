"""Lex V2 dialog hook adapter; no business writes or credentials in Lex.
External HTTPS API must be reachable from Lambda. Cloud deployment not validated.
"""
import hashlib
import json
import os
import urllib.request
from urllib.parse import urlparse

def remote(payload):
    url=os.environ["AURALIS_API_URL"].rstrip("/")+"/api/connect"
    if urlparse(url).scheme!="https":
        raise ValueError("HTTPS is mandatory")
    req=urllib.request.Request(url,data=json.dumps(payload).encode(),
        headers={"Content-Type":"application/json","Authorization":"Bearer "+os.environ["AURALIS_CONNECT_TOKEN"]},method="POST")
    with urllib.request.urlopen(req,timeout=6) as response:
        return json.load(response)

def handle(event, call=remote):
    sid=event["sessionId"]
    msg=event.get("inputTranscript","").strip()
    session=event["sessionState"]
    intent=session["intent"]
    attrs=dict(session.get("sessionAttributes") or {})
    # Lex originatingRequestId is the stable request key when supplied.
    rid=session.get("originatingRequestId") or event.get("requestAttributes",{}).get("auralisRequestId")
    if not rid or not msg:
        reply="A reliable request identifier or customer message was missing. Specialist assistance required."
        stage="handoff"
    else:
        try:
            result=call({"session":sid,"request_id":hashlib.sha256(rid.encode()).hexdigest(),"message":msg})
            reply=result["reply"]
            stage=result["stage"]
            attrs["auralisCaseId"]=(result.get("case") or {}).get("id","")
            if result["commercial"]["state"]=="recommendation":
                offer=result["commercial"].get("offer") or {}
                name=offer.get("name") or offer.get("title")
                if name: reply+=" Optional recommendation: "+name+". No purchase made."
        except Exception:
            reply="I could not safely complete this request. Specialist assistance required."
            stage="handoff"
    attrs["auralisStage"]=stage
    close=stage=="handoff"
    intent={**intent,"state":"Failed" if close else "InProgress"}
    return {"sessionState":{"sessionAttributes":attrs,"dialogAction":{"type":"Close" if close else "ElicitIntent"},
                            "intent":intent},"messages":[{"contentType":"PlainText","content":reply}]}

def lambda_handler(event, context):
    return handle(event)
