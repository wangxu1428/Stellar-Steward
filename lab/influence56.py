"""Aggregate influence claims and actions from sealed ARMS panels."""
from collections import Counter
import argparse,json
import re
from pathlib import Path
from .civic56 import snapshot,steps,receipts
from .expenses55 import block,amount
from .forensic56 import series,source,observations
from .series54 import ARMS
from .doctrine56 import serving
SCHEMA="influence56.v1"
COEFFICIENTS={"BASE50":50,"STARBASE25":25,"COLONY25":25,"DISTANCE25":25,"RIVAL_PERCENT":-20,"OFFENSIVE_WAR_PERCENT":100}
FIELDS=("arm","transition_month","country_index","new_claims","nearest_owned_distance","target_unknown","target_self","target_other","colonies_added","starbases_added","starbase_upgrades_unknown","rival_count","militarist","interstellar_dominion","first_contacts_completed","possible_first_contact_reward","same_month_influence_action")
def _completed_contacts(country):
 p=b"first_contact_completed"
 parts=(m.group(0) for m in re.finditer(rb'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|#[^\r\n]*|[{}=]|[^\s{}=#"\']+',country))
 result=set(); depth=0; previous=b""; before_previous=b""; in_flags=False
 for part in parts:
  if part.startswith((b'"',b"'",b"#")): continue
  if in_flags:
   if part==b"{": depth+=1
   elif part==b"}":
    depth-=1
    if depth==0: return result
   elif depth==1 and part.startswith(p) and part[len(p):].isdigit():
    equal=next(parts,b""); value=next(parts,b"")
    if equal==b"=" and (value==b"yes" or value.isdigit()): result.add(part[len(p):])
   continue
  if part==b"{" and depth==0 and before_previous==b"flags" and previous==b"=":
   in_flags=True; depth=1
  elif part==b"{": depth+=1
  elif part==b"}": depth=max(0,depth-1)
  before_previous,previous=previous,part
 return result
def _extra(s,ids,colony_data):
 result={}
 for cid,c,_ in serving(s,ids):
  r=block(c,b"rivals"); rivals=None if not r else len(set(map(int,r.split())))
  e=block(c,b"ethos"); mil=1 if b"ethic_fanatic_militarist" in e else 0 if b"ethic_militarist" in e else None
  p=block(c,b"ascension_perks"); inter=1 if b"ap_interstellar_dominion" in p else 0 if p else None
  contacts=_completed_contacts(c); reward=False; budget=block(c,b"budget")
  for period in (b"last_month",b"current_month"):
   inc=block(block(budget,period),b"income")
   for line in inc.splitlines():
    if b"first_contact" in line and b"influence=" in line:
     try: reward |= int(float(line.rsplit(b"=",1)[1]))>0
     except ValueError: pass
  result[cid]=(rivals,mil,inter,contacts,reward,set(colony_data[cid]["colonies"]))
 return result
def _delta(old,new,cid,px,nx,action):
 before,after=old[0][cid],new[0][cid]; fresh=sorted(after[7].keys()-before[7].keys())
 owners={}
 for other,m in old[0].items():
  for sys in m[0]: owners.setdefault(sys,set()).add(other)
 dist=[]; target=[0,0,0]
 for sys in fresh:
  d=steps(old[1],before[0],sys)
  if d>=0: dist.append(d)
  who=owners.get(sys)
  target[0 if who is None else 1 if cid in who else 2]+=1
 a,b=px[cid][3],nx[cid][3]
 return [len(fresh),min(dist) if dist else -1,*target,len(nx[cid][5]-px[cid][5]),-1,-1,
  -1 if nx[cid][0] is None else nx[cid][0],-1 if nx[cid][1] is None else nx[cid][1],
  -1 if nx[cid][2] is None else nx[cid][2],len(b-a),int(nx[cid][4] and b-a),int(action)]
def export(node,checks,out):
 rows=[]; counts=Counter()
 for arm,(artifact,tag) in enumerate(ARMS):
  ids,_,jobs=series(node,checks,artifact,tag); prev=px=None; seen={i:set() for i in ids}
  for t,job in enumerate(jobs):
   snap=snapshot((job,ids)); colony_data=observations((job,ids))[0]; extra=_extra(source(job),ids,colony_data); counts["snapshots"]+=1
   if prev is not None:
    for j,cid in enumerate(ids):
     action=receipts(prev,snap,cid,seen[cid],{},Counter())[4]>0
     val=_delta(prev,snap,cid,px,extra,action); rows.append([arm,t-1,j,*val])
     counts["transition_rows"]+=1; counts["claims"]+=val[0]
     counts["unknown_distance"]+=int(bool(val[0] and val[1]<0))
     counts["possible_first_contact_rewards"]+=val[-2]; counts["same_month_actions"]+=val[-1]
   else:
    for cid in ids: seen[cid].update(snap[0][cid][1])
   prev,px=snap,extra
 payload={"schema":SCHEMA,"fields":FIELDS,"coefficients":COEFFICIENTS,"rows":rows,"source_counts":dict(counts),
 "uncertainty":{"unknown_value":-1,"target_ownership":"unobserved owner is unknown",
 "colonies_and_starbase_upgrades":"completion and level changes unavailable from verified helpers",
 "rivals":"-1 when no recognized rivals block exists","offensive_war":"coefficient supplied; monthly state unverified",
 "first_contact_reward":"possible only with new completion flag and named positive influence receipt"}}
 (Path(out)/"influence.json").write_text(json.dumps(payload,separators=(",",":"),sort_keys=True),encoding="utf-8")
 return payload
if __name__=="__main__":
 p=argparse.ArgumentParser()
 for k in ("node","checks","out"): p.add_argument(k,type=Path)
 a=p.parse_args(); export(a.node,a.checks,a.out)
