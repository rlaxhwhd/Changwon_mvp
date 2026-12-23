import json
from pathlib import Path
import unittest

from .scoring import recommend
from .validate_mapping import validate

HERE = Path(__file__).parent


class PilotTests(unittest.TestCase):
    def setUp(self):
        payload = json.loads((HERE / 'synthetic.json').read_text(encoding='utf-8'))
        self.rows = payload['synthetic_requirements']
        self.evidence = payload['synthetic_evidence']

    def test_rank_evidence_and_five_limit(self):
        result = recommend(self.rows, self.evidence)
        self.assertEqual(len({r['job_key'] for r in self.rows}), 12)
        self.assertEqual(len(result), 5)
        self.assertEqual(result[0]['job_name'], '데이터 분석가')
        self.assertTrue(result[0]['matched'][0]['evidence_ref'].startswith('demo:'))
        self.assertEqual(result, recommend(list(reversed(self.rows)), list(reversed(self.evidence))))

    def test_duplicates_do_not_inflate_and_missing_not_inferred(self):
        self.assertEqual(recommend(self.rows, self.evidence),
                         recommend(self.rows, self.evidence * 2))
        self.assertEqual(recommend(self.rows, []), [])
        results = recommend(self.rows, [self.evidence[0]])
        self.assertTrue(results[0]['unconfirmed_required'])

    def test_invalid_evidence(self):
        for invalid in ('nan', 'Infinity', -0.1, 0, 1.01):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                recommend(self.rows, [dict(self.evidence[0], strength=invalid)])

    def test_draft_mapping(self):
        path = HERE / 'department_jobs_draft.json'
        if not path.exists():
            self.skipTest('department mapping not delivered')
        report = validate(json.loads(path.read_text(encoding="utf-8")))
        self.assertEqual(report['active'], 80)
        self.assertEqual(report['planned'], 17)
        self.assertGreaterEqual(report['mappings'], 640)


if __name__ == '__main__':
    unittest.main()
