import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import create_app
from orchestrator import Orchestrator
from assurance import Lab
from demo_profiles import PROFILES, CONTEXTS
from frontier_engine import decide
from lex_handler import handle

class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.e=Orchestrator(self.tmp.name)
    def tearDown(self):
        self.tmp.cleanup()
    def chat(self,s,m,rid):
        return self.e.chat(s,rid,m)
    def resolved(self,mode="normal"):
        s=self.e.start(mode)
        return s,self.chat(s,"my files are not syncing","1")
    def test_normal(self):
        s,r=self.resolved()
        self.assertEqual(r["stage"],"verified")
        self.assertEqual(r["case"]["provider_effects"],1)
        self.assertEqual(r["commercial"]["state"],"suppressed")
        r=self.chat(s,"fixed","2")
        self.assertEqual(r["stage"],"confirmed")
        self.assertEqual(r["commercial"]["state"],"suppressed")
        r=self.chat(s,"yes offers","3")
        self.assertIn(r["commercial"]["state"],{"recommendation","holdout"})
        r=self.chat(s,"no offers","4")
        self.assertEqual(r["commercial"]["state"],"suppressed")
        self.assertEqual(self.chat(s,"yes offers","3")["commercial"]["state"],"suppressed")
    def test_dispute(self):
        s,r=self.resolved()
        self.chat(s,"fixed","2")
        self.chat(s,"yes offers","3")
        r=self.chat(s,"not fixed","4")
        self.assertEqual(r["stage"],"handoff")
        self.assertEqual(r["commercial"]["state"],"suppressed")
    def test_requested_unomi_fails_closed(self):
        from unittest.mock import patch
        with patch.dict(os.environ,{"CUSTOMER_PLATFORM":"unomi"}),patch("orchestrator.UnomiPlatform.reachable",return_value=False):
            with self.assertRaises(RuntimeError):Orchestrator(self.tmp.name)
    def test_lost_ack(self):
        s,r=self.resolved("lost_ack")
        self.assertEqual(r["stage"],"verified")
        self.assertEqual(r["case"]["attempts"],1)
        self.assertEqual(r["case"]["provider_effects"],1)
        self.assertIn("ACK_MISSING",[x["event"] for x in r["case"]["events"]])
        self.assertEqual(self.chat(s,"my files are not syncing","1")["case"]["provider_effects"],1)
    def test_conflict_and_unavailable(self):
        for mode in ("conflict","unavailable"):
            s,r=self.resolved(mode)
            self.assertEqual(r["stage"],"handoff")
            self.assertEqual(r["commercial"]["state"],"suppressed")
            self.assertEqual(self.chat(s,"yes offers","2")["commercial"]["state"],"suppressed")
    def test_safe_retry(self):
        s,r=self.resolved("no_apply")
        self.assertEqual(r["case"]["attempts"],2)
        self.assertEqual(r["case"]["provider_effects"],1)
    def test_worker_loss(self):
        s,r=self.resolved("crash")
        self.assertEqual(r["stage"],"verified")
        self.assertEqual(r["case"]["provider_effects"],1)
    def test_unsupported(self):
        s=self.e.start()
        r=self.chat(s,"refund me","1")
        self.assertEqual(r["stage"],"handoff")
        self.assertIsNone(r["case"])
    def test_duplicate_conflict(self):
        s,r=self.resolved()
        with self.assertRaises(ValueError): self.chat(s,"refund","1")
    def test_restart(self):
        s,r=self.resolved("lost_ack")
        self.e=Orchestrator(self.tmp.name)
        r=self.chat(s,"fixed","2")
        self.assertEqual(r["stage"],"confirmed")
        self.assertEqual(r["case"]["provider_effects"],1)
    def test_profile_and_events(self):
        s,r=self.resolved()
        p=self.e._session(s)["profile"]
        self.assertEqual(len(self.e.cdp.events_for(p)),1)
        self.chat(s,"my files are not syncing","1")
        self.assertEqual(len(self.e.cdp.events_for(p)),1)
    def test_missing_consent(self):
        p=dict(PROFILES["aisha-storage-full"])
        p.pop("consents")
        self.assertEqual(decide(p,CONTEXTS["aisha-storage-full"])["decision"],"solve")
    def test_genesis(self):
        with self.assertRaises(ValueError): self.e.qualify()
        for mode in ("normal","lost_ack"):
            s,r=self.resolved(mode)
            self.chat(s,"fixed","2")
        g=self.e.qualify()
        self.assertEqual(g["state"],"qualified")
        self.assertTrue(all(g["tests"].values()))
        self.assertFalse(g["published"])
    def test_stale_receipt(self):
        cid=self.e.lab.create("lost_ack")
        self.e.lab.dispatch(cid)
        with Lab.tx(self.e.lab.provider_db) as db:
            db.execute("UPDATE accounts SET repairs=2 WHERE id=?",(cid,))
        self.e.lab.reconcile(cid)
        self.assertEqual(self.e.lab.snapshot(cid)["state"],"handoff")
    def test_http_and_lex(self):
        with TestClient(create_app(self.tmp.name)) as c:
            self.assertEqual(c.get("/").status_code,200)
            self.assertEqual(c.get("/api/status").json()["cdp"],"local")
            event={"sessionId":"test-lex","inputTranscript":"sync broken","sessionState":{"originatingRequestId":"abc","intent":{"name":"Support"}}}
            payload={"session":"test-lex","request_id":"a","message":"sync broken"}
            self.assertEqual(c.post("/api/connect",json=payload).status_code,403)
            with patch.dict(os.environ,{"AURALIS_CONNECT_TOKEN":"test-only"}):
                def bridge(p):
                    r=c.post("/api/connect",json=p,headers={"Authorization":"Bearer test-only"})
                    r.raise_for_status()
                    return r.json()
                response=handle(event,bridge)
                self.assertEqual(response["sessionState"]["sessionAttributes"]["auralisStage"],"verified")
                response=handle(event,bridge)
                self.assertIn("Duplicate",response["messages"][0]["content"])
    def test_lex_error(self):
        event={"sessionId":"x","inputTranscript":"sync broken","sessionState":{"intent":{"name":"Support"}}}
        self.assertEqual(handle(event)["sessionState"]["dialogAction"]["type"],"Close")
if __name__=="__main__": unittest.main()
