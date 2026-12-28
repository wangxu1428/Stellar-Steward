"""Synthetic ZIP fixtures only. Tests do not locate a game or profile."""
import hashlib
import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import warnings
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from lab.saveinfo import SaveError, inspect_save


META = 'version="Corona Borealis v4.6.2"\nname="PRIVATE EMPIRE"\ndate="2200.01.01"\n'
BODY = '''player={
    { name="PRIVATE PERSON" country=123 }
}
galaxy={
    template="tiny" shape="elliptical" num_empires=3
    name="PRIVATE GALAXY" difficulty=ensign ironman=no
    technology=1.25
    design={ seed=15 ironman=yes name="}" }
}
galactic_object={0={name="PRIVATE STAR"} 18={date="invalid"}}
random_seed=-23
'''


class SaveInfoTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="saveinfo-")
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "PRIVATE PATH.sav"

    def archive(self, meta=META, body=BODY, *, entries=None, compression=ZIP_DEFLATED):
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Duplicate name:", category=UserWarning)
            with ZipFile(self.path, "w", compression=compression) as z:
                for key, value in entries if entries is not None else (("gamestate", body), ("meta", meta)):
                    z.writestr(key, value)
        return self.path

    def reject(self, **kwargs):
        with self.assertRaises(SaveError) as err:
            inspect_save(self.path, **kwargs)
        self.assertNotIn("PRIVATE", str(err.exception))

    def test_deep_quoted_event_markup(self):
        value='\x13society_research\x13 \x11Y708.0\x11!'
        path=self.archive(body=BODY+'notifications={ { effect="'+value+'\n" } }\n')
        self.assertEqual(inspect_save(path)['date'],'2200.01.01')
        for field in [value,'effect='+value,'effect="\x13minerals"','effect="\x11Y40"']:
            self.archive(body=BODY+'notifications={ { '+field+' } }\n')
            self.reject()
        self.archive(meta=META+'name="'+value+'"\n')
        self.reject()

    def test_projection_and_hash(self):
        path = self.archive()
        expected = hashlib.sha256(path.read_bytes()).hexdigest()
        info = inspect_save(path, expected_version="v4.6.2", expected_date="2200.1.1")
        self.assertEqual((info["date"], info["version"]), ("2200.01.01", "4.6.2"))
        self.assertEqual(info["sha256"], expected)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected)
        self.assertEqual(info["player_count"], 1)
        self.assertEqual(info["system_count"], 2)
        self.assertIs(info["ironman"], False)
        self.assertIsNone(info["multiplayer"])
        self.assertIsNone(info["galaxy_seed"])
        self.assertEqual(info["random_seed"], -23)
        self.assertEqual(set(info["unknown"]), {"multiplayer", "galaxy_seed"})
        self.assertEqual(info["galaxy"], {"template": "tiny", "shape": "elliptical",
                                         "difficulty": "ensign", "num_empires": 3, "technology": 1.25})
        self.assertNotIn("PRIVATE", json.dumps(info))
        self.reject(expected_version="4.6.1")
        self.reject(expected_date="2200.02.01")

    def test_modes_and_seed_not_inferred_from_names(self):
        for key in ("seed", "galaxy_seed", "random_seed"):
            path = self.archive(body=f'galaxy={{ {key}=-17 ironman=yes multiplayer=no }}\nrandom_seed=55')
            x = inspect_save(path)
            self.assertEqual(x["galaxy_seed"], -17)
            self.assertEqual(x["random_seed"], 55)
            self.assertIs(x["ironman"], True)
            self.assertIs(x["multiplayer"], False)
            self.assertIsNone(x["player_count"])
        x = inspect_save(self.archive(body="is_singleplayer=no galaxy_seed=22"))
        self.assertIs(x["multiplayer"], True)
        self.assertIsNone(x["ironman"])
        self.assertEqual(x["galaxy_seed"], 22)
        x = inspect_save(self.archive(body="is_ironman=no player={}"))
        self.assertEqual(x["player_count"], 0)
        self.assertIsNone(x["multiplayer"])

    def test_player_counts(self):
        for players in ("player={ {country=0} {country=1} }", "player={{country=0}} player={{country=0}}",
                        "players={ 0={name=x} 1={name=y} }"):
            x = inspect_save(self.archive(body=players))
            self.assertEqual(x["player_count"], 2)
            self.assertIs(x["multiplayer"], True)
            self.archive(body=players + " multiplayer=no")
            self.reject()

    def test_quoted_keys_and_incomplete_metadata(self):
        x = inspect_save(self.archive(body='"player"={{country=1} {country=2}} "galaxy"={"ironman"=yes}'))
        self.assertIs(x["ironman"], True)
        self.assertIs(x["multiplayer"], True)
        self.archive(meta='version="v4.6.2"', body=META + BODY)
        self.reject()

    def test_quoted_comments_and_nested_fields(self):
        inner = r'''# version="v9.3.5" date=bad
name="quoted \"#} ironman=yes player={ { } } \" name"
container={ # }
    galaxy={ ironman=yes seed=11 template="tiny" }
    date="1974.03.01" player={{country=1}}
}
galaxy={ mod_setting="PRIVATE" name="PRIVATE" }'''
        x = inspect_save(self.archive(meta="\ufeff" + META, body=inner, compression=ZIP_STORED))
        self.assertIsNone(x["ironman"])
        self.assertIsNone(x["player_count"])
        self.assertIsNone(x["galaxy_seed"])
        self.assertEqual(x["galaxy"], {})
        self.assertNotIn("PRIVATE", json.dumps(x))

    def test_explicit_player_records_only(self):
        for players in ("player={country=1 aux={x=1}}", 'player={{name="PRIVATE" country=1} aux={country=2}}',
                        'player={metadata={country=2} 0={country=1}}'):
            x = inspect_save(self.archive(body=players))
            self.assertEqual(x["player_count"], 1)
            self.assertIsNone(x["multiplayer"])
        for players in ("player={country=x}", "player={country=1 country=2}", "player={{name=unused}}"):
            self.archive(body=players)
            self.reject()

    def test_baseline_galaxy_requirements(self):
        body = """galaxy={
            difficulty=grand_admiral scaling=scaling_off difficulty_adjusted_ai_modifiers=no
            technology=1 traditions=1 naval_capacity_mult=1 command_limit_galaxy_mult=1
            technology_difficulty_scale=scaling_normal crises=25 crisis_type=contingency
        }
        additional_crisis_strength=1"""
        required = dict(difficulty="grand_admiral", scaling="scaling_off", crisis_type="contingency",
                        technology=1, traditions=1, naval_capacity_mult=1, command_limit_galaxy_mult=1,
                        crisis_strength_scale=25, technology_difficulty_scale="scaling_normal",
                        difficulty_adjusted_ai_modifiers=False)
        path = self.archive(body=body)
        x = inspect_save(path, expected_galaxy=required)
        self.assertEqual(x["galaxy"], required | {"crises": 25})
        self.assertEqual(x["additional_crisis_strength"], 1)
        for bad in ({"crisis_strength_scale": 10}, {"technology": True}, {"scaling": "scaling_mid"},
                    {"crisis_type": "any"}, {"difficulty_adjusted_ai_modifiers": 0}, {"missing": None}):
            self.reject(expected_galaxy=bad)

    def test_invalid_known_settings(self):
        for field in ("technology=nan", "traditions=inf", '"naval_capacity_mult"=0', "technology=-1",
                      "num_empires=-1", "difficulty_adjusted_ai_modifiers=maybe", "template=PRIVATE",
                      "crisis_type=PRIVATE", "crises=25 crisis_strength_scale=10", "crises",
                      "technology missing", "naval_capacity_mult={x=1}", "scaling=unknown"):
            self.archive(body="galaxy={" + field + "}")
            with self.subTest(field=field):
                self.reject()

    def test_multiblock_and_utf8(self):
        # A quoted field crosses the reader boundary with comments and braces.
        text = 'name="隐私\n' + "x" * (1024 * 1024) + '\n} # ironman=yes\n"\n'
        path = self.archive(body=text + BODY)
        self.assertIs(inspect_save(path)["ironman"], False)
        self.archive(body=text[:-3])
        self.reject()

    def test_calendar_and_conflicts(self):
        path = self.archive(meta=META.replace("01.01", "02.30"))
        self.assertEqual(inspect_save(path)["date"], "2200.02.30")
        for date in ("2200.00.01", "2200.13.01", "2200.01.31", "2200.01.00",
                     "0000.01.01", "2200/1/1", "2200.01.01.1"):
            self.archive(meta=META.replace("2200.01.01", date))
            self.reject()
        for body in ('date="2200.01.02"', 'version="v4.6.3"', "ironman=yes ironman=no",
                     "galaxy={ironman=unknown}", "galaxy={seed=x}", "galaxy={seed=1} galaxy_seed=2"):
            self.archive(body=body)
            self.reject()

    def test_malformed_or_binary_member(self):
        for content in (b"", b"binary", b"seed=123\x00", b"name=\xff", b"name=x\n\x07",
                        b"galaxy={ironman=no", b'galaxy={title="unfinished}', b"player={}}", b"date="):
            self.archive(body=content)
            self.reject()
        self.archive(meta="name=only")
        self.reject()

    def test_zip_members_and_limits(self):
        link = ZipInfo("gamestate")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for entries in ([("meta", META)], [("meta", META), ("meta", META)],
                        [("meta", META), ("gamestate", BODY), ("gamestate", BODY)],
                        [("meta", META), (link, BODY)],
                        [("meta", META), ("gamestate", BODY), ("../../outside", b"")]):
            self.archive(entries=entries)
            self.reject()
        for key in ("../gamestate", "/gamestate", r"..\gamestate", "gamestate/", "sub/gamestate"):
            self.archive(entries=[("meta", META), (key, BODY)])
            self.reject()
        self.archive()
        with patch("lab.saveinfo._MAX_ZIP", 100):
            self.reject()
        with patch.dict("lab.saveinfo._LIMITS", gamestate=100):
            self.reject()
        self.archive(meta=META + "\n#" + "a" * (2 * 1024 * 1024))
        self.reject()

    def test_truncated_or_corrupt_zip_and_safe_errors(self):
        self.reject()
        data = self.archive(compression=ZIP_STORED).read_bytes()
        for damaged in (data[:-1], data[:60], data + b"\x00", b"not an archive",
                        data.replace(b"PRIVATE PERSON", b"OTHERXX PERSON")):
            self.path.write_bytes(damaged)
            self.reject()
        self.assertEqual([p.name for p in self.path.parent.iterdir()], [self.path.name])


if __name__ == "__main__":
    unittest.main()
