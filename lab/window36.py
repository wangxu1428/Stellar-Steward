"""Isolated Stellaris 4.6.2 lab. Compare equal job capacity in opposite orders."""
import argparse
import json
import math
from pathlib import Path
import re

from . import program, runner
from .deficit29 import event, launch

ROLES = {"F": "foundry", "L": "physicist"}
METRICS = ("alloys", "physics_research", "society_research", "engineering_research",
           "minerals", "consumer_goods")


def compile_events():
    values = {}
    loc = []
    def value(name, trigger, arg):
        values[name] = ("base = 0 complex_trigger_modifier = { trigger = " + trigger +
                        " parameters = { " + arg + " } mode = add }")
        loc.append("defined_text = { name = GetSswin"+name+" value = value:sswin_"+name+" }")
        return "[This.GetSswin"+name+"]"
    income = [value(r, "resource_income_compare", "resource = "+r) for r in METRICS]
    jobs = [value(job, "num_assigned_jobs", "job = "+job) for job in (*ROLES.values(),"civilian")]
    observed = 'log = "SS36|[GetDate]|net|'+"|".join(income)+'"\n'
    observed += ('every_owned_colony = { limit = { is_capital = yes } '
                 'log = "SS36|[GetDate]|staff|'+"|".join(jobs)+'" }')
    events = ["namespace = ssprobe",event(1, observed)]
    mods = []
    for number, (role, job) in enumerate(ROLES.items(), 2):
        mods.append(f"sswin_{job} = {{ job_{job}_add = 100 }}")
        events.append(event(number, f'''every_owned_colony = {{
          limit = {{ is_capital = yes owner = {{ is_regular_empire = yes }} }}
          add_modifier = {{ modifier = sswin_{job} days = -1 }}
          check_planet_employment = yes
          log = "SS36|[GetDate]|open|{role}"
        }}'''))
    return {"common/static_modifiers/sswin.txt": "\n".join(mods),
            "localisation/english/sswin_l_english.yml":
                '\ufeffl_english:\n sswin_foundry:0 "Lab foundry capacity"\n sswin_physicist:0 "Lab science capacity"\n',
            "common/script_values/sswin.txt": "\n".join("sswin_"+k+" = { "+v+" }" for k,v in values.items()),
            "common/scripted_loc/sswin.txt": "\n".join(loc),
            "events/ssprobe.txt": "\n".join(events)}


def run(node, key, tag, order, gap=22, months=42):
    if (not re.fullmatch("win36[a-z0-9]{1,24}", tag) or not re.fullmatch("[0-9a-f]{64}",key)
            or order not in ("FL","LF","control","FF","LL")
            or not (1 <= gap < months-13 <= 180)):
        raise ValueError("Bad window experiment")
    node, game, exe, build = runner.installed(node.resolve())
    with runner._exclusive(node):
        runner._ensure_idle()
        seed = runner.local(node/"seeds"/(key+".sav"))
        profile = node/"profiles"/tag
        if profile.exists() or runner.digest(seed) != key:
            raise ValueError("Use fresh profile and unchanged lab seed")
        params = dict(baseline=key, months=months, replicate=0, controller="passive", random="saved")
        plan = program.prepare(profile, seed, tag, "steady", params, game=game)
        for name, body in compile_events().items():
            target = profile/"mod/stellar_steward_observer"/name
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open("x", encoding="utf8") as f:
                f.write(body)
        cmds = profile/"commands_at_date.txt"
        lines = cmds.read_text("utf8").splitlines()
        for i in range(months):
            if order != "control" and i in (12,12+gap):
                role = order[int(i > 12)]
                lines.append(f'{program.date(i*30+3)} = "event ssprobe.{"FL".index(role)+2}"')
            lines.append(f'{program.date(i*30+6)} = "event ssprobe.1"')
        cmds.write_text("\n".join(sorted(lines,key=lambda line:line[:10]))+"\n","utf8")
        runner.write(profile/"window36.json",dict(order=order,gap=gap,months=months,seed=key))
        launch(node,game,exe,build,profile,plan,order,key,seed)


def read_run(profile):
    spec = json.loads((profile/"window36.json").read_bytes())
    run = json.loads((profile/"probe29.json").read_bytes())
    if (run["source"],run["branch"]) != (spec["seed"],spec["order"]):
        raise ValueError("source mismatch")
    spec["build"] = run["build"]
    rows = {"net":{}, "staff":{}, "stock":{}}
    opened = []
    stock_tick = None
    log = profile/"logs/game.log"
    for line in log.read_text("utf8",errors="replace").splitlines():
        if "SS36|" in line:
            date,name,*fields = line.split("SS36|",1)[1].split("|")
            if name == "open":
                opened.append((date,fields[0]))
                continue
            day = program.day(date)
            i = day//30
            if day%30 != 6 or len(fields) != {"staff":3,"net":len(METRICS)}[name]:
                raise ValueError("unexpected measurement")
        elif f"SSTOBS|1|{profile.name}|pulse|BEGIN|" in line:
            date = line.split("|BEGIN|")[1]
            if stock_tick is not None or date != program.date((len(rows["stock"])+1)*30):
                raise ValueError("unexpected settlement date")
            stock_tick = len(rows["stock"])
            continue
        elif f"SSTOBS|1|{profile.name}|pulse|R|alloys|" in line:
            if stock_tick is None:
                raise ValueError("missing settlement date")
            i = stock_tick
            stock_tick = None
            name = "stock"
            fields = [line.split("|pulse|R|alloys|")[1].split("|")[0]]
        else:
            continue
        if i in rows[name] or not all(math.isfinite(float(z)) for z in fields):
            raise ValueError("duplicated or nonfinite observation")
        rows[name][i] = list(map(float,fields))
    months = spec["months"]
    if stock_tick is not None or any(set(r) != set(range(months)) for r in rows.values()):
        raise ValueError("incomplete monthly record")
    expected = [] if spec["order"]=="control" else [
        (program.date(30*(12+j*spec["gap"])+3),role) for j,role in enumerate(spec["order"])]
    if opened != expected:
        raise ValueError("missing or unexpected intervention")
    return dict(spec=spec,log_sha=runner.digest(log),**rows)


def compare(first, second):
    a,b = read_run(first),read_run(second)
    if a["spec"]["order"]!="FL" or b["spec"]["order"] not in ("LF","control"):
        raise ValueError("order")
    if dict(a["spec"],order=b["spec"]["order"]) != b["spec"]:
        raise ValueError("unmatched builds or baseline")
    gap = a["spec"]["gap"]
    n = a["spec"]["months"]
    def diff(i):
        return [x-y for x,y in zip(a["net"][i], b["net"][i],strict=True)]
    base = [sum(c)/12 for c in zip(*(diff(i) for i in range(12)))]
    def total(left,right):
        return [round(sum(c)-(right-left)*z,4) for c,z in
                zip(zip(*(diff(i) for i in range(left,right))),base)]
    def jobs(i):
        return [a["staff"][i][:2],b["staff"][i][:2]]
    return dict(sha=[a["log_sha"],b["log_sha"]],spec=a["spec"],
                other=b["spec"]["order"],net_pre=base,
                employment={str(k):jobs(k) for k in (11,12,12+gap,n-1)},
                net_during=total(13,13+gap),net_total=total(0,n),
                alloy_stock_delta=a["stock"][n-1][0]-b["stock"][n-1][0],
                initial_stock_delta=a["stock"][11][0]-b["stock"][11][0])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("node", type=Path)
    p.add_argument("key")
    p.add_argument("tag")
    p.add_argument("order")
    p.add_argument("--gap",type=int,default=22)
    p.add_argument("--months",type=int,default=42)
    run(**vars(p.parse_args()))
