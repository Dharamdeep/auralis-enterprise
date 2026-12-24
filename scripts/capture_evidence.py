"""Generate public, read-only evidence directly from a fresh SQLite prototype run."""
import argparse,json,tempfile
from pathlib import Path
from orchestrator import Orchestrator

def capture():
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        e=Orchestrator(tmp)
        for mode,label in [("normal","Resolve and verify"),("lost_ack","Recover a lost acknowledgement"),("conflict","Escalate conflicting evidence")]:
            s=e.start(mode)
            turns=[]
            messages=["my files are not syncing"]
            if mode=="normal":messages+=["fixed","yes offers","no offers"]
            elif mode=="lost_ack":messages+=["fixed"]
            else:messages+=["yes offers"]
            for i,m in enumerate(messages):
                r=e.chat(s,str(i),m)
                turns.append({"customer":m,"reply":r["reply"],"stage":r["stage"],"commercial":r["commercial"]["state"]})
            c=r["case"]
            rows.append({"id":mode,"name":label,"outcome":r["stage"],"effects":c["provider_effects"],
                         "commercial":r["commercial"]["state"],"turns":turns,
                         "trace":[{"event":t["event"],"detail":t["detail"].replace(c["id"],"[case key]")} for t in c["events"]]})
        g=e.qualify()
        return {"source":"Actual executable local SQLite run · synthetic data · not AWS","scenarios":rows,
                "genesis":{"state":g["state"],"tests":g["tests"],"published":g["published"]}}
if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--output",default="docs/evidence.json")
    args=parser.parse_args(); Path(args.output).write_text(json.dumps(capture(),indent=2)+"\n")
