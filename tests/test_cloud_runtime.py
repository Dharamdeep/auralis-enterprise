import copy
import os
import threading
import unittest
from unittest.mock import patch
from cloud_runtime import CloudEngine, MemoryStore, DynamoStore, Conflict
from lex_handler import handle

class CloudTests(unittest.TestCase):
    def setUp(self):
        self.store=MemoryStore()
        self.e=CloudEngine(self.store,allow_faults=True)
    def chat(self,sid,rid,message):
        return self.e.chat({"session":sid,"request_id":rid,"message":message})
    def test_normal_and_revoke(self):
        self.assertEqual(self.chat("s","1","sync broken")["stage"],"verified")
        self.assertEqual(self.chat("s","2","fixed")["commercial"]["state"],"suppressed")
        self.assertIn(self.chat("s","3","yes offers")["commercial"]["state"],{"recommendation","holdout"})
        self.assertEqual(self.chat("s","4","no offers")["commercial"]["state"],"suppressed")
        self.assertEqual(self.chat("s","3","yes offers")["commercial"]["state"],"suppressed")
        self.assertIn(self.chat("s","5","yes offers")["commercial"]["state"],{"recommendation","holdout"})
    def test_dispute(self):
        self.chat("dispute","1","sync broken")
        self.chat("dispute","2","fixed")
        self.chat("dispute","3","yes offers")
        r=self.chat("dispute","4","not fixed")
        self.assertEqual(r["stage"],"handoff")
        self.assertEqual(r["commercial"]["state"],"suppressed")
        self.assertFalse(r["case"]["confirmed"])
    def test_faults(self):
        for idx,(m,stage) in enumerate([("demo lost acknowledgement","verified"),("demo conflicting verification","handoff"),
                                        ("demo provider unavailable","handoff"),("demo safe retry","verified")]):
            s=str(idx)
            r=self.chat(s,"1",m)
            self.assertEqual(r["stage"],stage)
            self.assertEqual(r["commercial"]["state"],"suppressed")
            if stage=="verified": self.assertEqual(r["case"]["provider_effects"],1)
            if stage=="handoff": self.assertEqual(self.chat(s,"2","yes offers")["commercial"]["state"],"suppressed")
    def test_crash_after_provider_commit(self):
        def crash(): raise RuntimeError("simulated Lambda failure")
        e=CloudEngine(self.store,after_provider=crash)
        payload={"session":"s","request_id":"1","message":"sync broken"}
        with self.assertRaises(RuntimeError): e.chat(payload)
        with self.assertRaises(ValueError): self.chat("s","2","fixed")
        result=self.e.chat(payload)
        self.assertEqual(result["stage"],"verified")
        self.assertEqual(result["case"]["provider_effects"],1)
        self.assertEqual(sum(k.startswith("provider#") for k in self.store.items),1)
    def test_concurrent_replay(self):
        results=[];errors=[]
        def go():
            try: results.append(self.chat("race","1","sync broken"))
            except Exception as ex: errors.append(ex)
        threads=[threading.Thread(target=go) for _ in range(8)]
        for t in threads:t.start()
        for t in threads:t.join()
        self.assertFalse(errors)
        self.assertEqual(len(results),8)
        self.assertTrue(all(x["case"]["provider_effects"]==1 for x in results))
    def test_conflict_and_unapproved(self):
        self.chat("s","1","sync broken")
        with self.assertRaises(ValueError):self.chat("s","1","fixed")
        self.assertEqual(self.chat("t","1","sync broken and refund me")["stage"],"handoff")
        self.assertIsNone(self.chat("t","2","yes offers")["case"])
    def test_kill_switch(self):
        with patch.dict(os.environ,{"AURALIS_PAUSE_WRITES":"1"}):
            with self.assertRaises(PermissionError):self.chat("s","1","sync broken")
        self.assertFalse(any(k.startswith("provider#") for k in self.store.items))
    def test_lex_same_origin_multiple_turns(self):
        evt={"sessionId":"s","bot":{"id":"bot","aliasId":"alias"},"inputTranscript":"sync broken",
             "sessionState":{"originatingRequestId":"conversation-id","intent":{"name":"Support"}}}
        def turn(message,event):
            event=copy.deepcopy(event)
            event["inputTranscript"]=message
            return handle(event,self.e.chat)
        first=turn("sync broken",evt)
        self.assertEqual(first["sessionState"]["sessionAttributes"]["auralisStage"],"verified")
        retry=turn("sync broken",evt)
        self.assertIn("Duplicate",retry["messages"][0]["content"])
        for text in ("fixed","yes offers","no offers","yes offers"):
            evt["sessionState"]["sessionAttributes"]=first["sessionState"]["sessionAttributes"]
            first=turn(text,evt)
            self.assertEqual(first["sessionState"]["sessionAttributes"]["auralisStage"],"confirmed")
        self.assertEqual(first["sessionState"]["sessionAttributes"]["auralisTurn"],"5")
    def test_faults_disabled(self):
        e=CloudEngine(self.store)
        with self.assertRaises(ValueError):
            e.chat({"session":"s","request_id":"1","message":"demo lost acknowledgement"})
        self.assertFalse(any(k.startswith("provider#") for k in self.store.items))
    def test_dynamo_api_shape(self):
        class Client:
            def __init__(self):self.calls=[]
            def get_item(self,**kwargs):
                self.calls.append(kwargs);return {"Item":{"rev":{"N":"1"},"payload":{"S":'{"answer":42}'}}}
            def put_item(self,**kwargs):self.calls.append(kwargs)
        client=Client(); store=DynamoStore(client,"test-table")
        self.assertEqual(store.get("s"),(1,{"answer":42}))
        self.assertTrue(client.calls[0]["ConsistentRead"])
        self.assertEqual(store.put("s",1,{"answer":43}),2)
        self.assertEqual(client.calls[-1]["ConditionExpression"],"#r = :old")
        self.assertEqual(store.put("p",None,{"effect":1}),1)
        self.assertEqual(client.calls[-1]["ConditionExpression"],"attribute_not_exists(pk)")
if __name__=="__main__":unittest.main()
