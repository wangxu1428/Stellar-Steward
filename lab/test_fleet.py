"""Synthetic native telemetry. No live saves, profiles or game processes."""
import re
import unittest

from lab.fleet import (MeasurementError, measurement_effect, measurement_files,
                       parse_measurement, parse_series)


def sample(date="2200.01.01", powers=("176.625",), tag="checkpoint"):
    rows = [f"BEGIN|{date}|2"]
    rows += [f"ROW|{i}|{p}" for i, p in enumerate(powers, 1)]
    rows += [f"COUNT|{len(powers)}", "COUNTRY|176.625", "NAVAL|15|50",
             "RESEARCH|23.875|0|-1.25", f"END|{date}"]
    return "\n".join(f"[12:00:01][effect_impl.cpp:928]: SST_FLEET|{tag}|{row}" for row in rows)


class FleetTests(unittest.TestCase):
    def test_opening_reference_and_units(self):
        # Synthetic values corresponding to a 176.625 military ship group.
        result = parse_measurement("\ufeff" + sample())
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["powers"], [176.625])
        self.assertEqual(result["total"], 176.625)
        self.assertEqual(result["panel_total"], 177)
        self.assertIs(result["estimated"], False)
        self.assertIs(result["panel_estimated"], True)
        self.assertEqual(result["country_power"], 176.625)
        self.assertEqual((result["naval_used"], result["naval_cap"]), (15, 50))
        self.assertEqual([result[k] for k in ("physics", "society", "engineering")], [23.875, 0, -1.25])
        self.assertEqual(result["unknown"], [])

    def test_empire_and_panel_do_not_replace_the_mobile_total(self):
        log = sample("2250.01.01", ("300000.499", "299999.500"))
        x = parse_measurement(log.replace("COUNTRY|176.625", "COUNTRY|655321.345"))
        self.assertEqual(x["country_power"], 655321.345)
        self.assertEqual(x["panel_total"], 600000)
        self.assertEqual(x["total"], 599999.999)
        self.assertLess(x["total"], 600000)
        self.assertEqual(parse_measurement(sample(powers=(600000,)))["total"], 600000)
        x = parse_measurement(sample(powers=()))
        self.assertEqual((x["count"], x["total"], x["panel_total"]), (0, 0, 0))
        self.assertEqual(x["country_power"], 176.625)

    def test_series_and_isolation(self):
        dates = ("2200.01.01", "2200.02.01", "2200.03.01")
        log = "unrelated\n" + sample(tag="inactive") + "\n"
        log += "\nnoise\n".join(sample(d, tag="run-14_1") for d in dates)
        self.assertEqual([r["date"] for r in parse_series(log, "run-14_1")], list(dates))
        self.assertEqual(parse_series(log, "run-14"), [])
        self.assertEqual(parse_measurement(log, "inactive")["date"], dates[0])
        with self.assertRaises(MeasurementError):
            parse_measurement(log, "run-14_1")
        with self.assertRaises(MeasurementError):
            parse_measurement(log, "missing")
        self.assertEqual(parse_measurement(sample("2200年2月30日"))["date"], "2200.02.30")

    def test_unknown_optional_values(self):
        text = sample().replace("COUNTRY|176.625", "COUNTRY|?").replace("NAVAL|15|50", "NAVAL|?|50")
        text = text.replace("23.875|0", "?|0")
        result = parse_measurement(text)
        self.assertEqual(result["unknown"], ["country_power", "naval_used", "physics"])
        self.assertIsNone(result["physics"])
        self.assertEqual(result["society"], 0)
        self.assertEqual(result["total"], 176.625)

    def test_engine_file_prefix_and_date(self):
        prefix = "[04:36:39][effect_impl.cpp:22746]: [2200.4.2] Log effect, file: events/sstobs_events.txt line: 29."
        data = sample("2200.04.02").replace("[12:00:01][effect_impl.cpp:928]:", prefix)
        self.assertEqual(parse_measurement(data)["date"], "2200.04.02")
        with self.assertRaises(MeasurementError):
            parse_measurement(data.replace("[2200.4.2]", "[2200.4.1]", 1))

    def test_invalid_numbers_and_unresolved_values(self):
        for bad in ("?", "[This.GetSstlfpower]", "-1", "176k", "NaN", "1e10", "176.62.5", "0,176", ""):
            with self.subTest(bad=bad), self.assertRaises(MeasurementError):
                parse_measurement(sample().replace("ROW|1|176.625", "ROW|1|" + bad))
        for before, after in [("ROW|1|176.625", "ROW|1|0"), ("15|50", "-1|50"), ("15|50", "15|?x"),
                              ("23.875", "?|875"), ("COUNTRY|176", "COUNTRY|-176")]:
            with self.assertRaises(MeasurementError):
                parse_measurement(sample().replace(before, after))

    def test_missing_duplicate_or_transposed_records(self):
        lines = sample().splitlines()
        bad = []
        for i, line in enumerate(lines):
            bad.append(lines[:i] + lines[i+1:])
            bad.append(lines[:i] + [line] + lines[i:])
        for i in range(len(lines)-1):
            bad.append(lines[:i] + [lines[i+1], lines[i]] + lines[i+2:])
        for lineset in bad:
            with self.assertRaises(MeasurementError):
                parse_series("\n".join(lineset))

    def test_dates_counts_sums_and_framing(self):
        raw = sample()
        for text in (raw + "\n" + raw, raw + "\n" + sample("2199.12.30"),
                     sample("2200.13.01"), sample("2200.01.31"), sample("[GetDate]"),
                     raw.replace("END|2200", "END|2250"), raw.replace("ROW|1|", "ROW|2|"),
                     raw.replace("COUNT|1", "COUNT|0"), raw.replace("ROW|1|176.625", "ROW|1|0|0"),
                     raw.replace("BEGIN|", "BEGIN||"), "playertext: " + raw,
                     raw.replace("NAVAL|", "EXTRA|")):
            with self.assertRaises(MeasurementError):
                parse_series(text)
        exact = parse_measurement(sample(powers=("208.96875", "0.03125")))
        self.assertEqual((exact["row_sum"], exact["total"]), (209, 209))
        with self.assertRaises(MeasurementError):
            parse_measurement(raw.replace("BEGIN|2200.01.01|2", "BEGIN|2200.01.01"))

    def test_script_and_parser_agree(self):
        effect = measurement_effect("run-14")
        self.assertEqual(effect.count("{"), effect.count("}"))
        self.assertNotIn("GetName", effect)
        self.assertNotIn("prev.trigger:fleet_power", effect)
        self.assertIn("ROW|[This.Owner.sstlf_count]|[This.GetSstlfpower]", effect)
        self.assertIn("COUNTRY|[This.GetSstlfpower]", effect)
        output = re.findall(r'log = "(.*?)"', effect)
        values = dict(count=1, power=208.96875, used=15, cap=58, physics=23.875,
                      society=0, engineering=-1.25)
        log = re.sub(r"\[This\.(?:Owner\.)?(?:sstlf_|GetSstlf)(\w+)\]", lambda m: str(values[m[1]]),
                     "\n".join(output).replace("[GetDate]", "2200.01.01"))
        reading = parse_measurement(log, "run-14")
        self.assertEqual((reading["total"], reading["panel_total"]), (208.96875, 209))
        touched = set(re.findall(r"which = (sstlf_\w+)", effect))
        cleaned = re.findall(r"clear_variable = (sstlf_\w+)", effect)
        self.assertEqual(touched, set(cleaned))
        self.assertEqual(len(cleaned), len(touched))
        values = measurement_files()
        self.assertEqual(set(values), {"common/script_values/sstlab_fleet.txt",
                                       "common/scripted_loc/sstlab_fleet.txt"})
        income = values["common/script_values/sstlab_fleet.txt"]
        loc = values["common/scripted_loc/sstlab_fleet.txt"]
        for t in ("used_naval_capacity_integer", "max_naval_capacity", "fleet_power"):
            self.assertIn("trigger:" + t, income)
        for k in ("used", "cap", "power", "physics", "society", "engineering"):
            self.assertIn("value:sstlf_" + k, loc)
            self.assertIn("[This.GetSstlf" + k + "]", effect)
        self.assertEqual(income.count("resource_income_compare"), 3)
        for k in ("physics", "society", "engineering"):
            self.assertIn("resource = " + k + "_research", income)

    def test_scope_filters(self):
        effect = measurement_effect()
        pred = effect.split("every_owned_fleet = {", 1)[1].split("limit = {", 1)[1].split("}", 1)[0]
        requirements = dict(re.findall(r"(\w+) = (\w+)", pred))
        self.assertEqual(requirements, {"is_owned_by": "prev", "has_ship_owner_type": "country",
                                        "is_alliance_fleet": "no", "is_mobile": "yes",
                                        "is_ship_class": "shipclass_military"})
        self.assertNotIn("every_controlled_fleet", effect)
        self.assertEqual(effect.count("every_owned_fleet = {"), 1)

    def test_tags_cannot_be_script(self):
        for invalid in ("", "x\n", "../", 'tag" }', "x|y", "[This.GetName]", "x" * 97, None):
            with self.assertRaises(MeasurementError):
                measurement_effect(invalid)
            with self.assertRaises(MeasurementError):
                parse_series("", invalid)


if __name__ == "__main__":
    unittest.main()
