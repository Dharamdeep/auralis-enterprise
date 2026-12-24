"""Build a reproducible, dependency-light Lambda ZIP; no AWS credentials needed."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import argparse, hashlib

ROOT=Path(__file__).resolve().parents[1]
FILES={"lex_handler.py":"aws/lex_handler.py",
       **{p:"backend/"+p for p in ("cloud_runtime.py","policy.py","execution_contract.py","cdp.py","brand.py","demo_profiles.py","frontier_engine.py","catalogue.py")},
       "brand/default.json":"brand/default.json","licenses/auralis.txt":"licenses/auralis.txt","licenses/cx-growth.txt":"licenses/cx-growth.txt"}

def build(output):
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    with ZipFile(output,"w") as z:
        for name,src in sorted(FILES.items()):
            i=ZipInfo(name,(2026,1,1,0,0,0));i.compress_type=ZIP_DEFLATED
            z.writestr(i,(ROOT/src).read_bytes())
    return hashlib.sha256(output.read_bytes()).hexdigest()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--output",default="dist/auralis-lex.zip");a=p.parse_args()
    print(a.output,build(a.output))
