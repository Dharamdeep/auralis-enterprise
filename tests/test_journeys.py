import tempfile, unittest
from pathlib import Path
from cdp import LocalPlatform, TENANT
from journeys import Journey, agrees, topic, genesis_check

class JourneyTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.d=d.name
        self.cdp=LocalPlatform(Path(d.name)/"p.sqlite"); self.k=0
    def new(self): self.k+=1; return Journey(self.cdp,"a","s%d"%self.k)
    def consent(self,j): return self.cdp.get_profile(j.pid)["consents"]["marketing"]["any"]["val"]
    def kinds(self,j): return [e["eventType"] for e in self.cdp.events_for(j.pid,limit=100)]
    def test_consent_must_be_clear(self):
        self.assertTrue(agrees("Yes please")); self.assertFalse(agrees("Maybe")); self.assertFalse(agrees("Yes, but don't call me"))
        self.assertEqual(topic("Tell me a joke"),"specialist")
    def test_no_lead_without_consent(self):
        j=self.new(); j.respond("my files are not syncing"); j.respond("Yes, fixed"); r=j.respond("Hmm, maybe later")
        self.assertTrue(r["done"]); self.assertEqual(self.consent(j),"n"); self.assertNotIn("auralisOpportunity",self.kinds(j))
    def test_not_fixed_goes_to_specialist(self):
        j=self.new(); j.respond("my files are not syncing"); r=j.respond("No, still broken")
        self.assertTrue(r["done"]); self.assertEqual(r["journey"],"specialist"); self.assertIn("auralisSpecialistRequest",self.kinds(j))
    def test_memory_and_withdrawal(self):
        j=self.new(); j.respond("my files are not syncing"); j.respond("Yes, fixed"); j.respond("Yes please"); self.assertEqual(self.consent(j),"y")
        j=self.new(); self.assertIn("sync issue",j.greeting()); j.respond("My invoice is blank"); j.respond("Yes, worked"); j.respond("No thanks")
        self.assertEqual(self.consent(j),"n")
        j=self.new(); self.assertIn("invoice",j.greeting()); self.assertIn("asked us earlier not to contact you",j.respond("I need more storage")["reply"])
    def test_genesis_never_publishes(self):
        g=genesis_check(tempfile.mkdtemp(dir=self.d)); self.assertEqual((g["state"],g["published"],len(g["tests"])),("qualified",False,7))
if __name__=="__main__": unittest.main()
