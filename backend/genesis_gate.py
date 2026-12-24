"""Review-only declarative Genesis qualification: never executes arbitrary code."""
import hashlib
import json
import tempfile
from assurance import Lab

ALLOWED = ("retrieve_sync_status", "repair_sync", "verify_sync_status")
ROSTER = {"engineering": "eng-01", "risk": "risk-02"}


def canonical(candidate):
    return json.dumps(candidate, sort_keys=True, separators=(",", ":"))


def candidate_for(case_ids):
    return {"name": "restore_sync", "version": 1, "risk": "low",
            "evidence": sorted(case_ids), "steps": list(ALLOWED),
            "parameters": {"case_id": "synthetic_case_id"},
            "postcondition": "verified_provider_receipt"}


class GenesisGate:
    def __init__(self, lab):
        self.lab = lab
        with lab.tx(lab.case_db) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS genesis_candidates(
                digest TEXT PRIMARY KEY, semantic_key TEXT UNIQUE, manifest TEXT,
                tests TEXT, status TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS genesis_signoffs(
                digest TEXT, role TEXT, reviewer TEXT, PRIMARY KEY(digest,role))""")

    def qualify(self, candidate):
        if set(candidate) != {"name", "version", "risk", "evidence", "steps", "parameters", "postcondition"}:
            raise ValueError("Unknown or missing declarative fields")
        if (candidate["risk"] != "low" or candidate["steps"] != list(ALLOWED)
                or candidate["parameters"] != {"case_id": "synthetic_case_id"}
                or candidate["postcondition"] != "verified_provider_receipt"
                or candidate["name"] != "restore_sync" or type(candidate["version"]) is not int
                or candidate["version"] != 1):
            raise ValueError("Unsupported tool composition; no raw code or high-risk actions")
        ids = candidate["evidence"]
        if not isinstance(ids, list) or len(ids) < 2 or len(set(ids)) != len(ids):
            raise ValueError("Two distinct verified source cases required")
        for cid in ids:
            case = self.lab.snapshot(cid)
            if case["state"] != "verified" or not case["confirmed"] or not case["evidence"]:
                raise ValueError("Source case is not verified and confirmed")
        # Fixed synthetic fixture suite, not a general-purpose code executor.
        tests = {}
        with tempfile.TemporaryDirectory() as directory:
            harness = Lab(directory)
            for scenario in ("normal", "lost_ack", "no_apply", "crash", "conflict", "unavailable"):
                cid = harness.create(scenario)
                harness.dispatch(cid)
                state = harness.snapshot(cid)
                if state["state"] in ("unknown", "inflight"):
                    harness.reconcile(cid)
                if scenario == "no_apply":
                    harness.dispatch(cid)
                state = harness.snapshot(cid)
                expected = "handoff" if scenario in ("conflict", "unavailable") else "verified"
                tests[scenario] = (state["state"] == expected and state["provider_effects"] == 1
                                   and state["commercial"] == "suppressed")
            cid = harness.create("lost_ack")
            harness.dispatch(cid)
            try:
                harness.dispatch(cid)
                tests["blind_retry_blocked"] = False
            except ValueError:
                tests["blind_retry_blocked"] = True
        digest = hashlib.sha256(canonical(candidate).encode()).hexdigest()
        semantic = hashlib.sha256(canonical({k: candidate[k] for k in ("steps", "parameters", "postcondition")}).encode()).hexdigest()
        status = "qualified" if all(tests.values()) else "blocked"
        with self.lab.tx(self.lab.case_db) as db:
            old = db.execute("SELECT digest FROM genesis_candidates WHERE semantic_key=?", (semantic,)).fetchone()
            if old and old["digest"] != digest:
                raise ValueError("Equivalent composition already exists; review existing candidate")
            db.execute("INSERT OR IGNORE INTO genesis_candidates VALUES(?,?,?,?,?)",
                       (digest, semantic, canonical(candidate), canonical(tests), status))
        return self.snapshot(digest)

    def approve(self, digest, role, identity):
        if ROSTER.get(role) != identity:
            raise ValueError("Independent synthetic reviewer required")
        with self.lab.tx(self.lab.case_db) as db:
            row = db.execute("SELECT * FROM genesis_candidates WHERE digest=?", (digest,)).fetchone()
            if not row or row["status"] not in ("qualified", "reviewed"):
                raise ValueError("Candidate has not passed qualification")
            db.execute("INSERT OR IGNORE INTO genesis_signoffs VALUES(?,?,?)", (digest, role, identity))
            count = db.execute("SELECT count(*) FROM genesis_signoffs WHERE digest=?", (digest,)).fetchone()[0]
            if count == 2:
                db.execute("UPDATE genesis_candidates SET status='reviewed' WHERE digest=?", (digest,))
        return self.snapshot(digest)

    def snapshot(self, digest):
        with self.lab.tx(self.lab.case_db) as db:
            row = db.execute("SELECT * FROM genesis_candidates WHERE digest=?", (digest,)).fetchone()
            if not row:
                raise ValueError("Unknown candidate")
            reviewers = [dict(r) for r in db.execute("SELECT role, reviewer FROM genesis_signoffs WHERE digest=?", (digest,))]
        return {"digest": digest, "manifest": json.loads(row["manifest"]), "tests": json.loads(row["tests"]),
                "state": row["status"], "reviewers": reviewers, "published": False}

