"""Actual Unomi integration evidence. No local-CDP fallback. Synthetic customer/provider."""
import argparse
import json
import subprocess
import tempfile
import time
from pathlib import Path

from orchestrator import Orchestrator
from cdp import UnomiPlatform, TENANT, event_doc

def check(ok, message):
    if not ok:
        raise RuntimeError(message)

def wait_events(platform, pid, ids):
    for _ in range(45):
        events = platform.events_for(pid, limit=100)
        if ids <= {e["_id"] for e in events}:
            return events
        time.sleep(1)
    raise RuntimeError("Unomi history did not contain the expected events")

def consent(p):
    return p["consents"]["marketing"]["any"]["val"]

def capture():
    platform = UnomiPlatform(timeout=15)
    check(platform.reachable(), "Unomi unavailable. No local fallback.")
    platform.prepare()
    with tempfile.TemporaryDirectory() as d:
        e = Orchestrator(d, platform=platform)
        sid = e.start()
        pid = e._session(sid)["profile"]
        before = platform.get_profile(pid)
        check(before and consent(before) == "n", "Initial profile or consent missing")
        usage = before[TENANT]["usage"]["storageUsedPct"]
        historical = event_doc("productUsage.storageThreshold", pid,
                               {"storageUsedPct": usage}, source="synthetic-fixture")
        platform.record_event(pid, historical)
        history = wait_events(platform, pid, {historical["_id"]})
        question = "My files are not syncing and my storage is full. Can you help me?"
        repair = e.chat(sid, "1", question)
        check(repair["stage"] == "verified" and repair["profile"]["platform"] == "unomi"
              and repair["case"]["provider_effects"] == 1, "Repair not verified")
        check(repair["commercial"]["state"] == "suppressed", "Premature offer")
        confirmed = e.chat(sid, "2", "fixed")
        check(confirmed["stage"] == "confirmed" and confirmed["commercial"]["state"] == "suppressed",
              "Confirmation or consent veto failed")
        allowed = e.chat(sid, "3", "yes offers")
        reader = UnomiPlatform(timeout=15)
        after = reader.get_profile(pid)
        check(after and consent(after) == "y", "Consent write not independently readable")
        e.chat(sid, "4", "no offers")
        revoked = reader.get_profile(pid)
        check(revoked and consent(revoked) == "n", "Revocation write not independently readable")
        check(e.chat(sid, "5", "Can you check my account?")["commercial"]["state"] == "suppressed",
              "Offer permitted after revocation")
        import hashlib
        ids = {historical["_id"]} | {hashlib.sha256((sid+":"+str(i)).encode()).hexdigest() for i in range(1,6)}
        events = wait_events(reader, pid, ids)
        # An independent read for a new contact, not a claim that a new Amazon Connect session ran.
        next_contact = reader.get_profile(pid)
        check(next_contact and consent(next_contact) == "n", "Next contact context stale")
        return {
            "status": "PASS", "platform": "Apache Unomi", "data": "synthetic",
            "profile_id": pid, "plan": before[TENANT]["entitlement"]["planName"],
            "storage_pct": usage, "prior_history_count": len(history),
            "customer": question, "repair_reply": repair["reply"],
            "repair_verified": True, "customer_confirmed": confirmed["stage"] == "confirmed",
            "before_consent": consent(before), "consent_after_opt_in": consent(after),
            "commercial_result": allowed["commercial"]["state"],
            "offer": allowed["commercial"].get("offer"),
            "consent_after_revocation": consent(revoked),
            "next_contact_consent": consent(next_contact), "next_contact_offer": "suppressed",
            "history": [{"type": x["eventType"], "timestamp": x["timestamp"],
                         "stage": x[TENANT].get("stage"), "commercial": x[TENANT].get("commercial")}
                        for x in events if x["_id"] in ids],
            "limitations": "Actual Unomi REST read/write and history. Synthetic customer and repair provider. Next contact is an independent context read; no live Amazon Connect linkage or CRM lead creation."
        }

def render_video(e, destination):
    """Create a clearly labelled evidence walkthrough from the successful run, not a UI capture."""
    from PIL import Image, ImageDraw, ImageFont
    import textwrap
    check(e["status"] == "PASS", "No video for failed evidence")
    fontpath = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    def font(size):
        return ImageFont.truetype(str(fontpath), size) if fontpath.exists() else ImageFont.load_default(size=size)
    slides = [
        ("Customer intelligence in action", "Real Apache Unomi connection",
         "Auralis reads customer context from the open-source customer data platform. The customer and repair provider are synthetic."),
        ("01 / Know the customer", f'{e["plan"]}  |  Storage {e["storage_pct"]}%',
         f'An independent REST lookup returned the profile and {e["prior_history_count"]} prior fixture event(s). No commercial consent was active.'),
        ("02 / Fix the problem first", e["customer"],
         "The local synthetic repair was independently verified and the customer confirmed it. The offer remained suppressed until consent."),
        ("03 / Respect the customer's choice", "Customer opts in to relevant recommendations",
         f'Unomi returned active consent after a fresh REST read. Auralis policy result: {e["commercial_result"].replace("_"," ")}. No sale or CRM lead was created.'),
        ("04 / Remember the next interaction", "Customer withdraws consent",
         f'A fresh lookup returned revoked consent and {len(e["history"])} persisted history events. Auralis suppressed the next recommendation.'),
        ("Verified integration", "Apache Unomi profile, consent and event history: PASS",
         "Actual REST read/write and history; synthetic repair provider. Separate from the native Amazon Connect demo. Not a live AWS–Unomi deployment.")
    ]
    with tempfile.TemporaryDirectory() as d:
        for i,(title, headline, body) in enumerate(slides):
            im=Image.new("RGB",(1280,720),"#101c2f")
            draw=ImageDraw.Draw(im)
            draw.rectangle((72,72,1208,648),fill="#182a43",outline="#334a63",width=2)
            draw.text((112,106),"AURALIS  /  CUSTOMER INTELLIGENCE",font=font(22),fill="#68e2c1")
            draw.text((112,173),title,font=font(38),fill="white")
            y=270
            for line in textwrap.wrap(headline, width=43):
                draw.text((112,y),line,font=font(37),fill="#8bd9ff"); y+=50
            y=max(y+28,395)
            for line in textwrap.wrap(body, width=73):
                draw.text((112,y),line,font=font(24),fill="#dce6f1"); y+=35
            draw.text((112,604),"ACTUAL CDP EVIDENCE  •  SYNTHETIC DATA AND REPAIR",font=font(18),fill="#a5b7cb")
            im.save(Path(d)/f"{i:02}.png")
        subprocess.run(["ffmpeg","-y","-loglevel","error","-framerate","1/7","-i",str(Path(d)/"%02d.png"),
                        "-c:v","libx264","-r","25","-pix_fmt","yuv420p","-movflags","+faststart",str(destination)],check=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",default="unomi-evidence")
    p.add_argument("--video",action="store_true")
    args=p.parse_args()
    out=Path(args.output)
    out.mkdir(parents=True,exist_ok=True)
    evidence=capture()
    (out/"unomi-evidence.json").write_text(json.dumps(evidence,indent=2)+"\n")
    if args.video:
        render_video(evidence,out/"auralis-unomi.mp4")
    print("Unomi profile, consent, and event history PASS (synthetic data)")
if __name__=="__main__":
    main()
