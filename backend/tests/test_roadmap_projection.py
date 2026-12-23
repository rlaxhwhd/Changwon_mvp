"""Long student evidence must reach both AI paths without a NameError. No DB or network."""
import copy
import json
import unittest

from app import job_advice, roadmap_generator


class LongEvidenceProjectionTests(unittest.TestCase):
    def snapshot(self):
        return {'student': {'grade': 3}, 'targetRole': '개발자', 'targetCompany': '',
                'typeContext': {}, 'counsel': {'notes': '상담 근거 ' * 1200,
                    'nested': [{'text': '추가 근거 ' * 1200, 'score': 85, 'active': True, 'missing': None}]},
                'certificates': [], 'jobInterests': [], 'diagnosisComments': [],
                'diagnoses': [], 'courses': [{'name': '이전 과목'}]}

    def test_large_notes_are_projected_without_mutating_saved_evidence(self):
        snapshot = self.snapshot()
        before = copy.deepcopy(snapshot)
        text = roadmap_generator.student_section(snapshot)
        projected = json.loads(text)
        self.assertLessEqual(len(text), roadmap_generator.STUDENT_LIMIT)
        self.assertEqual(len(projected['counsel']['notes']), 300)
        self.assertEqual(projected['counsel']['nested'][0], {
            'text': before['counsel']['nested'][0]['text'][:300], 'score': 85,
            'active': True, 'missing': None})
        self.assertEqual(projected['courseCount'], 1)
        self.assertEqual(projected['courses'], [])
        self.assertEqual(snapshot, before)

    def test_job_advice_uses_the_same_large_evidence_projection(self):
        snapshot = self.snapshot()
        content = job_advice.build_input(snapshot, [], [], '학부')
        self.assertIn(snapshot['targetRole'], content)
        self.assertNotIn(snapshot['counsel']['notes'], content)
        self.assertLess(len(content), roadmap_generator.STUDENT_LIMIT + 200)


if __name__ == '__main__':
    unittest.main()
