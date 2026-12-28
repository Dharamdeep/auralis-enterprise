"""Lex V2 dialog hook adapter; no business writes or credentials in Lex.
Sandbox mode uses DynamoDB; optional HTTPS mode uses the local API via an approved bridge.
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
    # originatingRequestId can identify an entire conversation rather than a turn.
    # Returned attributes carry a monotonic turn counter through Lex.
    # A retry of the same input event retains the same counter.
    origin=session.get("originatingRequestId") or (event.get("requestAttributes") or {}).get("auralisRequestId")
    try:
        turn=int(attrs.get("auralisTurn","0"))
        if turn<0 or turn>=40: raise ValueError()
    except (ValueError,TypeError):
        origin=None; turn=0
    bot=event.get("bot") or {}
    scoped_sid=":".join([bot.get("id","test"),bot.get("aliasId","test"),sid])
    rid=f"{scoped_sid}:{turn}" if origin else None
    if not rid or not msg:
        reply="A reliable request identifier or customer message was missing. Specialist assistance required."
        stage="handoff"
    else:
        try:
            payload={"session":scoped_sid,"request_id":hashlib.sha256(rid.encode()).hexdigest(),"message":msg}
            # Set by the contact flow, never typed by the customer.
            if attrs.get("auralisCustomerId"): payload["customer"]=attrs["auralisCustomerId"]
            result=call(payload)
            reply=result["reply"]
            stage=result["stage"]
            attrs["auralisTurn"]=str(max(turn+1,result.get("next_turn",0)))
            attrs["auralisCustomerPlatform"]=(result.get("profile") or {}).get("platform","")
            attrs["auralisCaseId"]=(result.get("case") or {}).get("id","")
            if result["commercial"]["state"]=="recommendation":
                offer=result["commercial"].get("offer") or {}
                target=((offer.get("offer") or {}).get("to") or [{}])[0]
                name=offer.get("name") or offer.get("title") or target.get("product")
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
    if os.getenv("AURALIS_TABLE"):
        from cloud_runtime import aws_chat
        return handle(event,aws_chat)
    return handle(event)
