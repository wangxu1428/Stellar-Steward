"""Offline pipeline: CSV/JSON reconciliation, frame extraction, reviewed SFT corpus."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory

from . import demos33, intake34
from .frames35 import cuts, digest, media_file, timestamp, video_id


def dump(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, allow_nan=False)


def key(x):
    return sha256(dump(x).encode()).hexdigest()


def read(path):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("duplicate JSON key")
        return obj
    return json.loads(path.read_text("utf-8-sig"), object_pairs_hook=unique)


def ident(x):
    if (not isinstance(x, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", x)
            or re.fullmatch(r"(?i)con|prn|aux|nul|com[0-9]|lpt[0-9]", x)):
        raise ValueError("unsafe or missing identifier")
    return x


def leaked(x):
    if isinstance(x, list):
        return any(map(leaked, x))
    if isinstance(x, dict):
        for k, v in x.items():
            if k.strip().lower() in {"chosen", "label", "answer", "after", "outcome", "result",
                                     "outcome_date", "outcome_locator", "inference", "action_params"} or leaked(v):
                return True
    return False


def csv_rows(path, fields):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        names = reader.fieldnames or []
        if len(names) != len(set(names)) or not set(fields) <= set(names):
            raise ValueError("missing or duplicated columns")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("wrong number of columns")
            yield row


def reconcile(inbox, prior=None):
    # Labels and frame paths never come from the CSV.
    frames = {}
    for row in csv_rows(inbox/"frames.csv", ["game_id", "step_id", "lineage_id",
                                            "source_url", "locator", "outcome_locator"]):
        idx = ident(row["game_id"]), ident(row["step_id"])
        if idx in frames:
            raise ValueError("duplicate CSV row " + str(idx))
        frames[idx] = row

    families, videos, games, items = {}, {}, {}, {}
    def register(g):
        game, family = ident(g["game_id"]), ident(g["lineage_id"])
        if game.lower() in families:
            raise ValueError("duplicate game ID")
        families[game.lower()] = family
        if g["source_kind"] == "video":
            source = video_id(g["source_url"])
            if videos.setdefault(source, family) != family:
                raise ValueError("one video crosses lineages")
            return source

    if prior:
        for p in sorted(prior.rglob("game.json")):
            register(read(p))
    for p in sorted(inbox.rglob("game.json")):
        if not p.resolve().is_relative_to(inbox.resolve()):
            raise ValueError("input outside batch")
        g = read(p)
        source = register(g)
        if not source or g.get("schema_version") != 2 or not g["steps"]:
            raise ValueError("expected v2 video game with steps")
        game = g["game_id"]
        games[game] = g
        seen = set()
        last = -1
        for s in g["steps"]:
            step = ident(s["step_id"])
            if step.lower() in seen:
                raise ValueError("duplicate step ID")
            seen.add(step.lower())
            idx = game, step
            # The evidence bundle contains only locally generated files.
            for field in ("before_frame", "after_frame", "before_save", "after_save"):
                if s.get(field) is not None:
                    raise ValueError("expected text-only v34 input, keep original evidence separate")
            r = frames.pop(idx, None)
            item = items[idx] = dict(video=source, flags=[], frames={})
            flags = item["flags"]
            if not r:
                flags.append("missing_csv_row")
                continue
            if r["lineage_id"] != g["lineage_id"] or video_id(r["source_url"]) != source:
                flags.append("csv_source_mismatch")
            if r.get("source_record"):
                item["source_record"] = ident(r["source_record"])
            try:
                before, after = (timestamp(s.get(k)) for k in ("locator", "outcome_locator"))
                if (before, after) != (timestamp(r["locator"]), timestamp(r["outcome_locator"])):
                    flags.append("csv_time_mismatch")
                if before >= after or before < last:
                    flags.append("video_order")
                last = max(before, last)
                if not flags:
                    item["times"] = dict(before=before, after=after)
            except ValueError:
                flags.append("bad_timestamp")
    if not items:
        raise ValueError("no steps")
    if frames:
        raise ValueError("unmatched CSV rows " + str(sorted(frames)))
    for (gid, _), item in items.items():
        g = games[gid]
        for parent in [g.get("parent_game_id"), item.get("source_record")]:
            if parent:
                family = families.get(ident(parent).lower())
                if family != g["lineage_id"] or parent.lower() == gid.lower():
                    item["flags"].append("unknown_or_wrong_lineage")
                    item.pop("times", None)
                    break
    return games, items


def extract(out, media, items):
    groups = defaultdict(lambda: defaultdict(list))
    for (gid, sid), item in items.items():
        for side, ms in item.get("times", {}).items():
            groups[item["video"]][ms].append((gid, sid, side))
    sources = {}
    for video, targets in groups.items():
        index = media/(video+".frames")/"index.json"
        if index.is_file():
            from .public35 import cached
            movie = index
            stream = cached(media, video, targets)
            source_kind = "frame_index"
        else:
            try:
                movie = media_file(media, video)
            except ValueError as e:
                for t in targets.values():
                    for gid, sid, _ in t:
                        items[gid, sid]["flags"].append(str(e))
                continue
            stream = cuts(movie, targets)
            source_kind = "video_file"
        start = movie.stat()
        sources[video] = digest(movie)
        for ms, body, info in stream:
            for gid, sid, side in targets[ms]:
                item = items[gid, sid]
                item["source_hash_kind"] = source_kind
                if body is None:
                    item["flags"].append(side + "_" + info["error"])
                    continue
                name = f"frames/{sid}-{side}.png"
                target = out/gid/name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(body)
                item["frames"][side] = dict(info, path=name)
        if movie.stat().st_mtime_ns != start.st_mtime_ns or movie.stat().st_size != start.st_size:
            raise ValueError("source changed while decoding")
    return sources


def evaluate(inbox, media, stage, prior):
    games, items = reconcile(inbox, prior)
    sources = extract(stage, media, items)
    occurrences = Counter((v["video"], v["times"]["before"]) for v in items.values() if "times" in v)
    for gid, g in games.items():
        folder = stage/gid
        folder.mkdir(exist_ok=True)
        for s in g["steps"]:
            item = items[gid, s["step_id"]]
            pics = item["frames"]
            for side, info in pics.items():
                s[side + "_frame"] = info["path"]
            if len(pics) == 2 and pics["before"]["sha256"] == pics["after"]["sha256"]:
                item["flags"].append("identical_frames")
            if "times" in item and occurrences[item["video"], item["times"]["before"]] > 1:
                item["flags"].append("duplicate_instant")
        (folder/"game.json").write_text(dump(g), encoding="utf8")
    checked = intake34.inspect(stage)
    for rec in checked["records"]:
        gid = rec["id"]
        g = games[gid]
        for s, check in zip(g["steps"], rec["steps"], strict=True):
            sid = s["step_id"]
            item = items[gid, sid]
            item["flags"] = sorted(set(item["flags"] + check["flags"]))
            item.update(game_id=gid, step_id=sid, lineage=g["lineage_id"], split=rec["split"],
                        source_sha256=sources.get(item["video"]), version=g["version"])
            if item["flags"]:
                continue
            if leaked(s["observed"]):
                item["flags"].append("nested_label")
                continue
            demos, _ = demos33.intake([dict(g, steps=[s])])
            if not demos:
                item["flags"].append("incomplete_demo")
                continue
            x = demos[0]["inputs"]
            if len({c.strip().casefold() for c in x["options"]}) < len(x["options"]):
                item["flags"].append("equivalent_choices")
                continue
            item["review_id"] = key([item, g.get("settings"), g.get("empire"), s])
            item["example"] = dict(inputs=x, label=s["chosen"])
    return games, list(items.values())

def approvals(path, candidates):
    if not path:
        return set()
    approved, seen = set(), set()
    for r in csv_rows(path, ["review_id", "decision"]):
        rid = r["review_id"]
        if rid in seen or rid not in candidates:
            raise ValueError("stale or duplicate review")
        seen.add(rid)
        if r["decision"] == "approve":
            approved.add(rid)
        elif r["decision"] not in ("", "reject"):
            raise ValueError("unknown review decision")
    return approved


def report(stage, games, rows):
    with (stage/"review.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["review_id", "decision", "game_id", "step_id", "split"])
        for r in rows:
            if "review_id" in r:
                w.writerow([r["review_id"], "", r["game_id"], r["step_id"], r["split"]])
    notes = ['<!doctype html><meta charset=utf-8><title>对局证据复核</title>',
             '<style>body{font:16px system-ui;margin:3%;background:#10202a;color:#eee}'
             'article{border-top:1px solid #699;margin:24px 0}img{max-width:49%}'
             'pre{white-space:pre-wrap;overflow-wrap:anywhere}small{color:#ace}</style>',
             '<h1>对局证据复核</h1><p>按游戏日期、候选菜单、实际选择与结算逐项核对。'
             '确认前态无答案或未来信息，再在独立复核表中写 approve。图片可点击查看原尺寸。</p>']
    for r in rows:
        gid = r["game_id"]
        sid = r["step_id"]
        s = next(s for s in games[gid]["steps"] if s["step_id"] == sid)
        notes.append(f'<article><h2>{gid} · {sid} · {r["split"]}</h2>')
        notes.append('<small>' + escape(str(r.get("review_id") or r["flags"])) + '</small><br>')
        for side in ["before", "after"]:
            if side in r["frames"]:
                link = gid + "/" + r["frames"][side]["path"]
                notes.append(f'<a href="{link}"><img src="{link}" loading="lazy" alt="{side}"></a>')
        notes.append("<pre>" + escape(json.dumps(s, ensure_ascii=False, indent=2)) + "</pre></article>")
    (stage/"review.html").write_text("\n".join(notes), encoding="utf8")
    (stage/"manifest.json").write_text(dump(rows), encoding="utf8")


def commit(store, rows, approved, snapshot):
    # One store per cumulative inbox. The current view never carries stale labels forward.
    db = sqlite3.connect(store/"corpus.sqlite")
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS audit (snapshot TEXT, game TEXT, step TEXT, "
                       "state TEXT, record TEXT, PRIMARY KEY(snapshot,game,step))")
            db.execute("CREATE TABLE IF NOT EXISTS examples (review_id TEXT PRIMARY KEY, "
                       "split TEXT, version TEXT, video TEXT, ms INTEGER, example TEXT, "
                       "UNIQUE(video,ms))")
            db.execute("CREATE TABLE IF NOT EXISTS sources (alias TEXT PRIMARY KEY, family TEXT)")
            db.execute("DELETE FROM examples")
            for r in rows:
                for alias in ("video:"+r["video"], "game:"+r["game_id"].lower(),
                              "media:"+r["source_sha256"] if r["source_sha256"] else None):
                    if not alias:
                        continue
                    db.execute("INSERT OR IGNORE INTO sources VALUES (?,?)", (alias, r["lineage"]))
                    if db.execute("SELECT family FROM sources WHERE alias=?", (alias,)).fetchone()[0] != r["lineage"]:
                        raise ValueError("source changed lineage")
                state = "blocked" if r["flags"] else "pending"
                if r.get("review_id") in approved:
                    state = "approved"
                    db.execute("INSERT INTO examples VALUES (?,?,?,?,?,?)",
                               (r["review_id"], r["split"], r["version"], r["video"],
                                r["times"]["before"], dump(r["example"])))
                db.execute("INSERT OR IGNORE INTO audit VALUES (?,?,?,?,?)",
                           (snapshot, r["game_id"], r["step_id"], state, dump(r)))
    finally:
        db.close()


def build(inbox, media, store, prior=None, review=None):
    inbox, media, store = (Path(p).resolve() for p in (inbox, media, store))
    if any(a.is_relative_to(b) for a in [inbox, media, store] for b in [inbox, media, store] if a != b) or len({inbox, media, store}) != 3:
        raise ValueError("use separate inbox, media and store directories")
    if review and Path(review).resolve().is_relative_to(inbox):
        raise ValueError("reviews must come from outside the submission")
    store.mkdir(parents=True, exist_ok=True)
    media.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="stage-", dir=store) as temp:
        stage = Path(temp)/"evidence"
        stage.mkdir()
        games, rows = evaluate(inbox, media, stage, prior)
        candidates = {r["review_id"] for r in rows if "review_id" in r}
        approved = approvals(review, candidates)
        report(stage, games, rows)
        for split in ("train", "dev", "blind"):
            examples = [dump(r["example"]) + "\n" for r in rows
                        if r["split"] == split and r.get("review_id") in approved]
            (stage/(split+".jsonl")).write_text("".join(examples), encoding="utf8")
        checksums = {p.relative_to(stage).as_posix(): digest(p)
                     for p in sorted(stage.rglob("*")) if p.is_file()}
        snapshot = key(checksums)
        final = store/snapshot
        if final.exists():
            if any(digest(final/p) != h for p, h in checksums.items()):
                raise ValueError("stored snapshot changed")
        else:
            stage.rename(final)
        commit(store, rows, approved, snapshot)
        summary = dict(snapshot=snapshot, games=len(games), steps=len(rows),
                       videos=len({r["video"] for r in rows}),
                       time_pairs=sum("times" in r for r in rows),
                       frames=sum(len(r["frames"]) for r in rows),
                       candidates=len(candidates), approved=len(approved),
                       splits=dict(Counter(r["split"] for r in rows if r.get("review_id") in approved)),
                       flags=dict(Counter(f for r in rows for f in r["flags"])))
        return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("inbox", "media", "store", "prior", "review"):
        parser.add_argument("--"+name, type=Path, required=name in ("inbox", "media", "store"))
    result = build(**vars(parser.parse_args()))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
