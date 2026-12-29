import json,tempfile,unittest
from pathlib import Path
from lab.accept56 import verify
D="a"*64
def bundle():
 b={"total":{"n":2},"by":{"cpu":{"n":1},"gpu":{"n":1}}}; f={"switched":["x"],"m":{"n":2,"exact":1,"over":0},"seconds":1.0}
 v={k:{"months":1,"empires":2,"truth_arms":1,"blind_rows":1,"detail":{"n":2,"empire_months":2,"digest":D},"schemes":{"base":{"n":2}},"hash":D} for k in ("main","external","second","later","last")}
 s={"groups":{k:{"digest":D,"observed_prefix":D} for k in ("main","second","later","last")}}
 return {"balance-cpu.json":b,"balance-gpu.json":b,"fills-4-cpu.json":f,"fills-4-gpu.json":dict(f),"audit-v1.json":{"main":{"months":1,"empires":2,"detail":{"n":2,"empire_months":2}}},"audit-v2.json":v,"seal-v2.json":s,"firstsealed.json":{"digest":D}}
class Tests(unittest.TestCase):
 def check(self,d):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)
   for k,v in d.items(): (p/k).write_text(json.dumps(v),encoding="utf8")
   return verify(p)
 def test_valid(self):
  r=self.check(bundle()); self.assertTrue(r["ok"]); self.assertEqual(r["reports"],8)
 def test_empire_months_multiple_routes(self):
  d=bundle()
  d["audit-v1.json"]["main"].update(months=240,empires=11,truth_arms=3)
  d["audit-v1.json"]["main"]["detail"]["empire_months"]=7891
  d["audit-v2.json"]["main"].update(months=240,empires=11,truth_arms=3)
  d["audit-v2.json"]["main"]["detail"]["empire_months"]=7891
  r=self.check(d); self.assertEqual(r["empire_months"]["main"],7891); self.assertEqual(r["v1_empire_months"]["main"],7891)
 def test_empire_months_observation_gap_and_zero(self):
  d=bundle(); d["audit-v2.json"]["main"]["detail"]["empire_months"]=0
  self.assertEqual(self.check(d)["empire_months"]["main"],0)
 def test_empire_months_invalid_or_missing(self):
  for bad in (True,1.0,-1):
   d=bundle(); d["audit-v2.json"]["main"]["detail"]["empire_months"]=bad
   with self.assertRaisesRegex(ValueError,"invalid integer"): self.check(d)
  d=bundle(); del d["audit-v2.json"]["main"]["detail"]["empire_months"]
  with self.assertRaisesRegex(ValueError,"missing field empire_months"): self.check(d)
  d=bundle(); del d["audit-v2.json"]["main"]["truth_arms"]
  with self.assertRaisesRegex(ValueError,"missing field truth_arms"): self.check(d)
  d=bundle(); d["audit-v2.json"]["main"]["detail"]["empire_months"]=3
  with self.assertRaisesRegex(ValueError,"exceeds capacity"): self.check(d)
 def test_missing(self):
  d=bundle(); del d["balance-gpu.json"]
  with self.assertRaisesRegex(ValueError,"missing report"): self.check(d)
 def test_tampered(self):
  d=bundle(); d["balance-cpu.json"]["total"]["n"]=7
  with self.assertRaisesRegex(ValueError,"denominator"): self.check(d)
 def test_inconsistent_seal(self):
  d=bundle(); d["seal-v2.json"]["groups"]["main"]["digest"]="b"*64
  with self.assertRaisesRegex(ValueError,"digest mismatch"): self.check(d)
 def test_inconsistent_schemes(self):
  d=bundle(); d["audit-v2.json"]["main"]["schemes"]["base"]["n"]=1
  with self.assertRaisesRegex(ValueError,"scheme denominator"): self.check(d)
 def test_fill_tamper(self):
  d=bundle(); d["fills-4-gpu.json"]["m"]={"n":2,"exact":2,"over":0}
  with self.assertRaisesRegex(ValueError,"outside seconds"): self.check(d)
if __name__=="__main__": unittest.main()
