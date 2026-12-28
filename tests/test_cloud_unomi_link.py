"""Cloud runtime + CDP contract. LocalPlatform stands in for Unomi here; the real
Unomi run is scripts/e2e_connect_unomi.py."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import cloud_runtime
from cdp import LocalPlatform
from cloud_runtime import CloudEngine, MemoryStore

class LinkTests(unittest.TestCase):
    def setUp(self):
        self.d=tempfile.TemporaryDirectory(); self.addCleanup(self.d.cleanup)
        self.cdp=LocalPlatform(Path(self.d.name)/"p.sqlite")
        self.store=MemoryStore()
        self.e=CloudEngine(self.store,cdp=self.cdp)
    def chat(self,sid,rid,msg,customer="aisha"):
        return self.e.chat({"session":sid,"request_id":rid,"message":msg,"customer":customer})
    def consent(self,pid):
        return self.cdp.get_profile(pid)["consents"]["marketing"]["any"]["val"]
    def test_second_contact_remembers(self):
        first=self.chat("a","1","sync broken"); pid=first["profile"]["id"]
        self.assertNotIn("Welcome back",first["reply"])
        self.chat("a","2","fixed"); self.chat("a","3","yes offers")
        self.assertEqual(self.consent(pid),"y")
        self.chat("a","4","no offers")
        self.assertEqual(self.consent(pid),"n")
        again=self.chat("b","1","sync broken")
        self.assertEqual(again["profile"]["id"],pid)
        self.assertIn("confirmed resolved",again["reply"])
        self.assertEqual(again["commercial"]["state"],"suppressed")
        self.assertNotIn("Welcome back",self.chat("c","1","sync broken","other")["reply"])
    def test_same_second_events_use_latest_turn(self):
        import cdp
        with patch.object(cdp,"iso",return_value="2026-01-01T00:00:00Z"):
            self.chat("a","1","sync broken"); self.chat("a","2","fixed"); self.chat("a","3","not fixed")
            self.assertIn("needed a specialist",self.chat("b","1","sync broken")["reply"])
    def test_lex_reply_names_offer(self):
        from lex_handler import handle
        attrs={}; sid=0
        for sid in range(5):  # one in ten cases is a measurement holdout
            attrs={}
            for text in ("sync broken","fixed","yes offers"):
                out=handle({"sessionId":str(sid),"inputTranscript":text,"sessionState":{"originatingRequestId":"o",
                    "sessionAttributes":attrs,"intent":{"name":"Support"}}},self.e.chat)
                attrs=out["sessionState"]["sessionAttributes"]
            if "Optional recommendation: Photography 1TB" in out["messages"][0]["content"]: return
        self.fail("no reply named the offer")
    def test_external_revocation_wins(self):
        pid=self.chat("a","1","sync broken")["profile"]["id"]
        self.chat("a","2","fixed"); self.chat("a","3","yes offers")
        p=self.cdp.get_profile(pid); p["consents"]["marketing"]={"any":{"val":"n"}}; self.cdp.upsert_profile(p)
        self.assertEqual(self.chat("a","4","hello")["commercial"]["state"],"suppressed")
    def test_unreadable_profile_blocks_repair(self):
        with patch.object(self.cdp,"get_profile",side_effect=OSError("down")):
            with self.assertRaises(OSError): self.chat("a","1","sync broken")
        self.assertFalse(any(k.startswith("provider#") for k in self.store.items))
        self.assertEqual(self.chat("a","1","sync broken")["stage"],"verified")
    def test_env_is_strict(self):
        base={"CUSTOMER_PLATFORM":"unomi","UNOMI_USER":"u","UNOMI_PASSWORD":"p"}
        with patch.object(cloud_runtime,"_cdp",None):
            with patch.dict(os.environ,{**base,"UNOMI_URL":"http://example.test"}):
                with self.assertRaises(ValueError): cloud_runtime.unomi_from_env()
            with patch.dict(os.environ,{"CUSTOMER_PLATFORM":"dynamodb"}):
                self.assertIsNone(cloud_runtime.unomi_from_env())
if __name__=="__main__":unittest.main()
