"""Bounded synthetic assurance lab; separate durable provider and case databases."""
import hashlib
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from execution_contract import Outcome, require_authorization, reconcile, may_retry


class LostAck(Exception):
    pass


class Lab:
    SCENARIOS = {"normal", "lost_ack", "no_apply", "unavailable", "crash", "conflict"}

    def __init__(self, directory):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        self.case_db = directory / "cases.sqlite"
        self.provider_db = directory / "provider.sqlite"
        with self.tx(self.case_db) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS cases (
                  id TEXT PRIMARY KEY, scenario TEXT, state TEXT, attempts INTEGER DEFAULT 0,
                  consent INTEGER DEFAULT 0, confirmed INTEGER DEFAULT 0,
                  owner TEXT, deadline REAL, queue TEXT, evidence TEXT,
                  approval TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS events (
                  seq INTEGER PRIMARY KEY, case_id TEXT, event TEXT, detail TEXT);
                CREATE TABLE IF NOT EXISTS reviews (
                  case_id TEXT, role TEXT, reviewer TEXT, PRIMARY KEY(case_id,role));
            """)
        with self.tx(self.provider_db) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS accounts (id TEXT PRIMARY KEY, repairs INTEGER);
                CREATE TABLE IF NOT EXISTS receipts (
                  op TEXT PRIMARY KEY, account TEXT, action TEXT, before_value INTEGER,
                  after_value INTEGER);
            """)

    @staticmethod
    @contextmanager
    def tx(path):
        db = sqlite3.connect(path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def log(db, cid, event, detail=""):
        db.execute("INSERT INTO events(case_id,event,detail) VALUES(?,?,?)",
                   (cid, event, detail))

    @staticmethod
    def row(db, cid):
        row = db.execute("SELECT * FROM cases WHERE id=?", (cid,)).fetchone()
        if row is None:
            raise ValueError("Unknown case")
        return row

    def create(self, scenario):
        if scenario not in self.SCENARIOS:
            raise ValueError("Unknown scenario")
        cid = uuid.uuid4().hex
        with self.tx(self.case_db) as db:
            db.execute("INSERT INTO cases(id,scenario,state,approval) VALUES(?,?,?,?)",
                       (cid, scenario, "reserved", f"synthetic:{cid}:repair_sync"))
            self.log(db, cid, "RESERVED", "Synthetic approval bound to exact case and action")
        return cid

    def _provider(self, cid, scenario):
        # Its commit is independent of the orchestrator's case transaction.
        if scenario == "no_apply":
            raise LostAck("Request timed out before commit")
        with self.tx(self.provider_db) as db:
            existing = db.execute("SELECT * FROM receipts WHERE op=?", (cid,)).fetchone()
            if existing:
                if existing["account"] != cid or existing["action"] != "repair_sync":
                    raise ValueError("Idempotency key payload conflict")
                return dict(existing)
            db.execute("INSERT OR IGNORE INTO accounts VALUES(?,0)", (cid,))
            before = db.execute("SELECT repairs FROM accounts WHERE id=?", (cid,)).fetchone()[0]
            db.execute("UPDATE accounts SET repairs=repairs+1 WHERE id=?", (cid,))
            db.execute("INSERT INTO receipts VALUES(?,?,?,?,?)",
                       (cid, cid, "repair_sync", before, before + 1))
        if scenario in {"lost_ack", "unavailable", "crash", "conflict"}:
            raise LostAck("Provider committed; acknowledgement not received")
        return self._receipt(cid)

    def _receipt(self, cid):
        with self.tx(self.provider_db) as db:
            row = db.execute("SELECT * FROM receipts WHERE op=?", (cid,)).fetchone()
            return dict(row) if row else None

    def _current_effects(self, cid):
        with self.tx(self.provider_db) as db:
            row = db.execute("SELECT repairs FROM accounts WHERE id=?", (cid,)).fetchone()
            return row[0] if row else 0

    def dispatch(self, cid):
        with self.tx(self.case_db) as db:
            row = self.row(db, cid)
            if row["state"] not in ("reserved", "not_applied"):
                raise ValueError("Dispatch blocked: reconcile first")
            try:
                require_authorization(identity=True, approval=row["approval"] == f"synthetic:{cid}:repair_sync", release_valid=True)
            except PermissionError as exc:
                raise ValueError(str(exc)) from exc
            scenario = row["scenario"] if row["attempts"] == 0 else "normal"
            db.execute("UPDATE cases SET state='inflight', attempts=attempts+1 WHERE id=?", (cid,))
            self.log(db, cid, "DISPATCH", "Stable operation key: " + cid)
        try:
            self._provider(cid, scenario)
        except LostAck:
            # Simulated process loss: leave durable inflight state untouched.
            if scenario == "crash":
                return
            with self.tx(self.case_db) as db:
                db.execute("UPDATE cases SET state='unknown' WHERE id=? AND state='inflight'", (cid,))
                self.log(db, cid, "ACK_MISSING", "Do not retry or compensate blindly")
            return
        self.reconcile(cid)

    def _handoff(self, db, cid, reason):
        db.execute("UPDATE cases SET state='handoff',queue='specialist',deadline=?,owner=NULL WHERE id=?",
                   (time.time() + 60, cid))
        self.log(db, cid, "HANDOFF_QUEUED", reason + "; awaiting named owner")

    def reconcile(self, cid):
        with self.tx(self.case_db) as db:
            row = self.row(db, cid)
            if row["state"] not in {"inflight", "unknown"}:
                raise ValueError("No uncertain operation to reconcile")
            if row["scenario"] == "unavailable":
                self._handoff(db, cid, "Provider lookup unavailable")
                return
            receipt = self._receipt(cid)
            if row["scenario"] == "conflict" and receipt:
                receipt["after_value"] += 1  # injected inconsistent evidence
            if receipt is None:
                # The synthetic provider lookup is authoritative; production must establish this contract.
                # If another worker's request is still running, absence is not definitive.
                if row["scenario"] != "no_apply" or row["state"] != "unknown":
                    self._handoff(db, cid, "No authoritative completion evidence")
                    return
                outcome = reconcile(expected=1, observed=0, fresh=True, final_absence=True)
                if not may_retry(outcome):
                    raise RuntimeError("Unsafe retry decision")
                db.execute("UPDATE cases SET state='not_applied' WHERE id=?", (cid,))
                self.log(db, cid, "ABSENCE_VERIFIED", "Synthetic provider confirms no commit; same key may retry")
            elif (receipt["op"] == cid and receipt["account"] == cid
                  and receipt["action"] == "repair_sync"
                  and receipt["after_value"] == self._current_effects(cid)
                  and reconcile(expected=receipt["before_value"] + 1, observed=receipt["after_value"],
                                receipt_valid=True, fresh=True) == Outcome.VERIFIED):
                db.execute("UPDATE cases SET state='verified',evidence=? WHERE id=?",
                           (json.dumps(receipt), cid))
                self.log(db, cid, "VERIFIED", "Provider receipt independently reconciled")
            else:
                self._handoff(db, cid, "Conflicting receipt; no blind compensation")

    def acknowledge(self, cid, owner):
        if owner not in {"specialist-01", "oncall-02"}:
            raise ValueError("Use a synthetic roster identity")
        with self.tx(self.case_db) as db:
            row = self.row(db, cid)
            if row["state"] != "handoff" or row["owner"] or time.time() >= row["deadline"]:
                raise ValueError("Handoff cannot be acknowledged")
            expected = "specialist-01" if row["queue"] == "specialist" else "oncall-02"
            if owner != expected:
                raise ValueError("Wrong queue owner")
            db.execute("UPDATE cases SET owner=? WHERE id=?", (owner, cid))
            self.log(db, cid, "HANDOFF_ACK", owner)

    def escalate(self, cid, now=None):
        with self.tx(self.case_db) as db:
            row = self.row(db, cid)
            now = time.time() if now is None else now
            if row["state"] != "handoff" or row["owner"] or now < row["deadline"]:
                raise ValueError("No expired unowned handoff")
            db.execute("UPDATE cases SET queue='oncall',deadline=? WHERE id=?", (now+60, cid))
            self.log(db, cid, "ESCALATED", "Fallback on-call queue; still unacknowledged")

    def dispute(self, cid):
        with self.tx(self.case_db) as db:
            row=self.row(db,cid)
            if row["state"] != "verified":
                raise ValueError("No verified repair to dispute")
            db.execute("UPDATE cases SET confirmed=0,consent=0 WHERE id=?",(cid,))
            self._handoff(db,cid,"Customer reports the repair did not work")

    def product_check(self, cid, passed):
        """Record a separate sample product check after a verified provider write."""
        if type(passed) is not bool:
            raise ValueError("Expected boolean product check")
        with self.tx(self.case_db) as db:
            if self.row(db, cid)["state"] != "verified":
                raise ValueError("Provider repair must be verified first")
            self.log(db, cid, "PRODUCT_CHECK_PASSED" if passed else "PRODUCT_CHECK_FAILED")
            if not passed:
                db.execute("UPDATE cases SET confirmed=0,consent=0 WHERE id=?",(cid,))
                self._handoff(db,cid,"Fresh product check failed after verified repair; no alternate approved action")

    def confirm(self, cid):
        with self.tx(self.case_db) as db:
            if self.row(db, cid)["state"] != "verified":
                raise ValueError("No verified repair")
            db.execute("UPDATE cases SET confirmed=1 WHERE id=?", (cid,))
            self.log(db, cid, "CUSTOMER_CONFIRMED")

    def consent(self, cid, granted):
        if type(granted) is not bool:
            raise ValueError("Explicit boolean consent required")
        with self.tx(self.case_db) as db:
            self.row(db, cid)
            db.execute("UPDATE cases SET consent=? WHERE id=?", (int(granted), cid))
            self.log(db, cid, "COMMERCIAL_CONSENT", "granted" if granted else "revoked")

    def review(self, cid, role, reviewer):
        roster = {"qa": "qa-01", "risk": "risk-02"}
        if roster.get(role) != reviewer:
            raise ValueError("Separate synthetic QA and risk identities required")
        with self.tx(self.case_db) as db:
            row = self.row(db, cid)
            if row["state"] != "verified" or not row["confirmed"] or not row["evidence"]:
                raise ValueError("Evidence and confirmation required before review")
            db.execute("INSERT OR IGNORE INTO reviews VALUES(?,?,?)", (cid, role, reviewer))
            self.log(db, cid, "GENESIS_REVIEW", role + ": " + reviewer)

    def snapshot(self, cid):
        with self.tx(self.case_db) as db:
            row = dict(self.row(db, cid))
            events = [dict(r) for r in db.execute("SELECT * FROM events WHERE case_id=? ORDER BY seq", (cid,))]
            reviews = [dict(r) for r in db.execute("SELECT role,reviewer FROM reviews WHERE case_id=?", (cid,))]
        with self.tx(self.provider_db) as db:
            effects = db.execute("SELECT repairs FROM accounts WHERE id=?", (cid,)).fetchone()
        # No offer is executed. Eligibility is recomputed on demand, including revocation.
        eligible = row["state"] == "verified" and row["confirmed"] and row["consent"]
        holdout = int(hashlib.sha256(cid.encode()).hexdigest(), 16) % 10 == 0
        return {**row, "events": events, "provider_effects": effects[0] if effects else 0,
                "reviews": reviews, "commercial": "holdout" if eligible and holdout else
                "evaluate_only" if eligible else "suppressed",
                "genesis": "candidate_reviewed_not_published" if len(reviews) == 2 else "not_released"}

