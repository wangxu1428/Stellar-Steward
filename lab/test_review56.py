import csv
import json
from pathlib import Path
import tempfile
import unittest

from lab.review56 import HEAD, key, review


class Review56Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write_inputs(self, cases, csv_cases=None, proof_cases=None):
        report = self.root / 'report.json'
        report.write_text(json.dumps({'rows': cases}), encoding='utf-8')
        source = self.root / 'source.csv'
        csv_cases = cases if csv_cases is None else csv_cases
        with source.open('w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow((*HEAD[:4], '主账差额'))
            for x in csv_cases:
                writer.writerow((*key(x), '0'))
        proof = None
        if proof_cases is not None:
            proof = self.root / 'proof.json'
            proof.write_text(json.dumps({'cases': proof_cases}), encoding='utf-8')
        return source, report, proof

    def test_valid_report_order_is_reordered_to_csv_order(self):
        first = [0, 45, 4, 0] + [0] * 27
        second = [1, 0, 2, 1] + [0] * 27
        source, report, _ = self.write_inputs([second, first], [first, second])
        destination = self.root / 'out.csv'
        review(source, report, destination)
        with destination.open(encoding='utf-8-sig', newline='') as f:
            output = list(csv.reader(f))
        self.assertEqual(output[1][:4], list(key(first)))
        self.assertEqual(output[2][:4], list(key(second)))

    def test_key_rejects_bool_negative_and_short_cases(self):
        for case in ([True, 0, 0, 0], [0, -1, 0, 0], [0, 0, -1, 0], [0, 0, 0]):
            with self.subTest(case=case), self.assertRaises(ValueError):
                key(case)

    def test_mismatched_csv_keys_fail_without_output(self):
        first = [0, 45, 4, 0] + [0] * 27
        second = [1, 0, 2, 1] + [0] * 27
        source, report, _ = self.write_inputs([first], [second])
        destination = self.root / 'out.csv'
        with self.assertRaises(ValueError):
            review(source, report, destination)
        self.assertFalse(destination.exists())

    def test_duplicate_proof_key_fails_without_output(self):
        first = [0, 45, 4, 0] + [0] * 27
        source, report, proof = self.write_inputs([first], proof_cases=[first, first])
        destination = self.root / 'out.csv'
        with self.assertRaises(ValueError):
            review(source, report, destination, proof=proof)
        self.assertFalse(destination.exists())

    def assert_review_fails_without_output(self, source, report, proof=None):
        destination = self.root / 'out.csv'
        with self.assertRaises(ValueError):
            review(source, report, destination, proof=proof)
        self.assertFalse(destination.exists())

    def test_key_rejects_non_cases(self):
        for case in (None, {}, {'a': 1}):
            with self.subTest(case=case), self.assertRaises(ValueError):
                key(case)

    def test_missing_report_rows_fails_without_output(self):
        case = [0, 45, 4, 0] + [0] * 27
        source, report, _ = self.write_inputs([case])
        report.write_text('{}', encoding='utf-8')
        self.assert_review_fails_without_output(source, report)

    def test_non_array_report_rows_fails_without_output(self):
        case = [0, 45, 4, 0] + [0] * 27
        source, report, _ = self.write_inputs([case])
        report.write_text(json.dumps({'rows': {}}), encoding='utf-8')
        self.assert_review_fails_without_output(source, report)

    def test_short_report_case_fails_without_output(self):
        case = [0, 45, 4, 0] + [0] * 27
        source, report, _ = self.write_inputs([case])
        report.write_text(json.dumps({'rows': [[0, 45, 4, 0]]}), encoding='utf-8')
        self.assert_review_fails_without_output(source, report)

    def test_missing_csv_ledger_column_fails_without_output(self):
        case = [0, 45, 4, 0] + [0] * 27
        source, report, _ = self.write_inputs([case])
        with source.open('w', encoding='utf-8', newline='') as f:
            csv.writer(f).writerow(HEAD[:4])
        self.assert_review_fails_without_output(source, report)

    def test_empty_or_nonfinite_csv_ledger_fails_without_output(self):
        case = [0, 45, 4, 0] + [0] * 27
        for residual in ('', 'NaN', 'Infinity'):
            source, report, _ = self.write_inputs([case])
            with source.open('w', encoding='utf-8', newline='') as f:
                writer = csv.writer(f)
                writer.writerow((*HEAD[:4], '主账差额'))
                writer.writerow((*key(case), residual))
            with self.subTest(residual=residual):
                self.assert_review_fails_without_output(source, report)

    def test_missing_or_invalid_proof_cases_fails_without_output(self):
        case = [0, 45, 4, 0] + [0] * 27
        source, report, proof = self.write_inputs([case], proof_cases=[case])
        proof.write_text('{}', encoding='utf-8')
        self.assert_review_fails_without_output(source, report, proof)
        for payload in ({'cases': {}}, {'cases': [[0, 45, 4, 0]]}):
            proof.write_text(json.dumps(payload), encoding='utf-8')
            with self.subTest(payload=payload):
                self.assert_review_fails_without_output(source, report, proof)


if __name__ == '__main__':
    unittest.main()
