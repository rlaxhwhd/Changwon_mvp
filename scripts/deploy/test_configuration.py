"""Offline checks for the narrowly scoped secret wiring transformation."""
import unittest
from configuration_release import job_reco_compose


class ConfigurationTests(unittest.TestCase):
    def test_preserves_existing_wiring_and_rejects_repeated_or_ambiguous_setup(self):
        old = ('services:\n  api:\n    environment:\n'
               '      DC_WORK24_JOB_KEY_FILE: /run/secrets/work24_job_key\n'
               '    secrets: [api_db_password, work24_job_key]\n'
               'secrets:\n  work24_job_key:\n    file: ./secrets/work24_job_key\n')
        new = job_reco_compose(old)
        self.assertIn('DC_JOB_RECO_KEY_FILE: /run/secrets/job_reco_key', new)
        self.assertIn('secrets: [api_db_password, work24_job_key, job_reco_key]', new)
        self.assertEqual(new.replace('\n      DC_JOB_RECO_KEY_FILE: /run/secrets/job_reco_key', '')
                         .replace(', job_reco_key]', ']')
                         .replace('  job_reco_key:\n    file: ./secrets/job_reco_key\n', ''), old)
        with self.assertRaises(RuntimeError):
            job_reco_compose(new)
        with self.assertRaises(RuntimeError):
            job_reco_compose(old.replace('    secrets: [', '    secrets:\n      - '))
