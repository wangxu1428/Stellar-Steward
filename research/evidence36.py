"""Attach verified observations to a corpus audit without modifying training decisions."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from .corpus35 import dump,key
from .demos33 import date
from .public35 import cached


def attach(store, snapshot, sources, reviews):
    """Each review points to actual decoded frames. Never infer a missing game date."""
    db = Path(store)/"corpus.sqlite"
    if not db.is_file():
        raise ValueError("unknown corpus")
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("BEGIN IMMEDIATE")
        con.execute("CREATE TABLE IF NOT EXISTS frame_reviews (id TEXT PRIMARY KEY,"
                    "snapshot TEXT,game TEXT,step TEXT,record TEXT)")
        added = 0
        for review in reviews:
            game,step = review["game"],review["step"]
            row = con.execute("SELECT record FROM audit WHERE snapshot=? AND game=? AND step=?",
                              (snapshot,game,step)).fetchone()
            if not row or not review.get("facts") or not review.get("frames"):
                raise ValueError("unknown step or empty evidence")
            source = json.loads(row[0])["video"]
            proof = []
            seen = set()
            for name,ms,stamp in review["frames"]:
                if (type(ms) is not int or ms<0 or ms in seen or name not in sources):
                    raise ValueError("bad frame reference")
                if stamp is not None:
                    date(stamp)
                seen.add(ms)
                _,body,rec = next(cached(Path(sources[name]),source,[ms]))
                if body is None:
                    raise ValueError("missing frame")
                proof.append(dict(group=name,ms=ms,game_date=stamp,sha256=rec["sha256"]))
            result = dict(video=source,frames=proof,facts=review["facts"],scope="observation_only")
            rid = key([snapshot,game,step,result])
            added += con.execute("INSERT OR IGNORE INTO frame_reviews VALUES (?,?,?,?,?)",
                                 (rid,snapshot,game,step,dump(result))).rowcount
        return added
