"""Offline checks for read-only migration-236 catalog validation."""
from pathlib import Path
import tempfile
import unittest

from staff_seed_checks import checks


class StaffSeedChecks(unittest.TestCase):
    def test_frozen_migration_seeds_have_full_row_bidirectional_checks(self):
        queries = checks(Path(__file__).resolve().parents[2])
        self.assertEqual(len(queries), 4)
        for query in queries:
            self.assertTrue(query.startswith('WITH expected AS (SELECT '))
            self.assertEqual(query.count('EXCEPT ALL'), 2)
            self.assertNotIn('INSERT INTO', query)
        self.assertIn('e.payload::jsonb', queries[1])
        self.assertIn("-'updated_at'", queries[1])
        self.assertIn('예약 만족도', queries[1])
        self.assertIn('자유롭게 작성해주세요.', queries[1])
        self.assertIn('"version":1', queries[2])
        self.assertIn('adm-counsel.satisfaction', queries[3])

    def test_other_seed_statement_shape_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root)
            path = source / 'backend/migrations/236_counsel_survey.sql'
            path.parent.mkdir(parents=True)
            path.write_text("INSERT INTO dc.menu(menu_code) VALUES ('unexpected');", encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Unreviewed'):
                checks(source)


if __name__ == '__main__':
    unittest.main()
