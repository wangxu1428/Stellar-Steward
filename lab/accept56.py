from pathlib import Path
import json,argparse
N=("balance-cpu.json","balance-gpu.json","fills-4-cpu.json","fills-4-gpu.json","audit-v1.json","audit-v2.json","seal-v2.json","firstsealed.json")
W=("main","external","second","later","last"); S=("main","second","later","last")
def fail(x): raise ValueError(x)
def obj(x,p,ks):
 if not isinstance(x,dict): fail(p+": expected object")
 for k in ks:
  if k not in x: fail(p+": missing field "+k)
 return x
def integer(x,p,pos=False):
 if not isinstance(x,int) or isinstance(x,bool) or x<(1 if pos else 0): fail(p+": invalid integer")
 return x
def digest(x,p):
 if not isinstance(x,str) or len(x)!=64 or any(c not in "0123456789abcdefABCDEF" for c in x): fail(p+": invalid digest")
def counts(x,p="$"):
 n=0
 if isinstance(x,dict):
  if {"n","exact","over"}<=x.keys():
   a,b,c=[integer(x[k],p+"."+k) for k in ("n","exact","over")]
   if b+c>a: fail(p+": exact + over exceeds n")
   n+=1
  for k,v in x.items(): n+=counts(v,p+"."+k)
 elif isinstance(x,list):
  for i,v in enumerate(x): n+=counts(v,f"{p}[{i}]")
 return n
def same(a,b,ignore):
 if isinstance(a,dict) and isinstance(b,dict): return set(a)==set(b) and all(k==ignore or same(a[k],b[k],ignore) for k in a)
 if isinstance(a,list) and isinstance(b,list): return len(a)==len(b) and all(same(x,y,ignore) for x,y in zip(a,b))
 return type(a)==type(b) and a==b
def verify(directory):
 """Validate all required JSON reports using fields and cross-report relations."""
 base=Path(directory)
 if not base.is_dir(): fail("not a directory: "+str(base))
 d={}
 for name in N:
  p=base/name
  if not p.is_file(): fail("missing report: "+name)
  try: d[name]=json.loads(p.read_text(encoding="utf-8-sig"))
  except (OSError,UnicodeError,json.JSONDecodeError) as e: fail(name+": invalid JSON ("+str(e)+")")
 bc,bg=d[N[0]],d[N[1]]
 for label,x in ((N[0],bc),(N[1],bg)):
  r=obj(x,label,("total","by")); total=integer(obj(r["total"],label+".total",("n",))["n"],label+".total.n")
  if not isinstance(r["by"],dict) or not r["by"]: fail(label+".by: expected nonempty object")
  denom=sum(integer(obj(v,label+"."+k,("n",))["n"],label+"."+k+".n") for k,v in r["by"].items())
  if total!=denom: fail(label+": total denominator mismatch")
  counts(x,label)
 if bc!=bg: fail("balance CPU/GPU reports differ")
 fc,fg=d[N[2]],d[N[3]]
 for label,x in ((N[2],fc),(N[3],fg)):
  if not isinstance(obj(x,label,("switched",))["switched"],list): fail(label+".switched must be list")
  counts(x,label)
 if not same(fc,fg,"seconds"): fail("fills-4 CPU/GPU reports differ outside seconds")
 metrics=counts(fc,"fills-4-cpu")
 v1=d[N[4]]
 if not isinstance(v1,dict) or not v1: fail("audit-v1 must be nonempty object")
 em1={}; c1={}
 for k,x in v1.items():
  z=obj(x,"audit-v1."+k,("months","empires","detail")); months=integer(z["months"],k+".months",True); empires=integer(z["empires"],k+".empires",True)
  detail=obj(z["detail"],k+".detail",("n","empire_months")); em1[k]=integer(detail["empire_months"],k+".detail.empire_months")
  if "truth_arms" in z and em1[k]>months*empires*integer(z["truth_arms"],k+".truth_arms",True): fail(k+": detail.empire_months exceeds capacity")
  c1[k]=integer(detail["n"],k+".detail.n")
 v2=d[N[5]]
 if not isinstance(v2,dict) or tuple(v2)!=W: fail("audit-v2 windows/order invalid")
 em={}; cells={}
 for k in W:
  x=obj(v2[k],k,("months","empires","truth_arms","blind_rows","detail","schemes","hash"))
  months=integer(x["months"],k+".months",True); empires=integer(x["empires"],k+".empires",True); arms=integer(x["truth_arms"],k+".truth_arms",True); integer(x["blind_rows"],k+".blind_rows",True)
  z=obj(x["detail"],k+".detail",("n","digest","empire_months")); n=integer(z["n"],k+".detail.n",True); digest(z["digest"],k+".detail.digest"); digest(x["hash"],k+".hash"); cells[k]=n; em[k]=integer(z["empire_months"],k+".detail.empire_months")
  if em[k]>months*empires*arms: fail(k+": detail.empire_months exceeds capacity")
  if not isinstance(x["schemes"],dict) or not x["schemes"]: fail(k+": schemes must be nonempty object")
  for sk,sv in x["schemes"].items():
   if integer(obj(sv,k+"."+sk,("n",))["n"],sk+".n")!=n: fail(k+": scheme denominator mismatch")
 seal=obj(d[N[6]],"seal-v2",("groups",))["groups"]
 if not isinstance(seal,dict) or tuple(seal)!=S: fail("seal groups/order invalid")
 gaps=[]
 for k in S:
  x=obj(seal[k],"seal."+k,("digest","observed_prefix")); digest(x["digest"],k+".digest"); digest(x["observed_prefix"],k+".prefix")
  if x["digest"]!=v2[k]["hash"]: fail("seal-v2."+k+" digest mismatch")
  if x["observed_prefix"]!=v2[k]["detail"]["digest"]: gaps.append(k)
 if not isinstance(d[N[7]],dict) or not d[N[7]]: fail("firstsealed must be nonempty object")
 detail=v2["main"]["detail"]; stock=detail.get("stock_floor",{}); market=detail.get("market",[])
 if not isinstance(market,list): fail("main market must be list")
 common=sorted(set(c1)&set(cells))
 return {"ok":True,"reports":8,"audit_v2_windows":list(v2),"empire_months":em,"effective_inventory_cells":cells,"v1_empire_months":em1,"v1_v2_comparison":{k:{"v1_inventory_cells":c1[k],"v2_inventory_cells":cells[k]} for k in common},"fills_metric_records_checked":metrics,"market_nonzero_cells":sum(isinstance(x,(int,float)) and not isinstance(x,bool) and x!=0 for x in market),"market_time_multi_solution_rows":len(fc["switched"]),"stock_floor_error":stock.get("observed",0)-stock.get("predicted",0),"seal_prefix_differences":gaps}
def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__); p.add_argument("path",type=Path); a=p.parse_args(argv)
 try: r=verify(a.path)
 except ValueError as e: p.error(str(e))
 print(json.dumps(r,ensure_ascii=False,sort_keys=True)); return 0
if __name__=="__main__": raise SystemExit(main())
