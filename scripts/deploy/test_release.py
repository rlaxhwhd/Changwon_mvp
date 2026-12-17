"""Offline safety tests: no SSH, Docker mutations or database access."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import release


class ReleaseSafety(unittest.TestCase):
    def test_runtime_identity_across_docker_image_stores(self):
        old = {'Id': 'config-digest', 'Config': {'User': '10001'}, 'RootFS': {'Layers': ['a']}}
        desktop = {**old, 'Id': 'manifest-digest'}
        self.assertEqual(release.image_runtime_hash(old), release.image_runtime_hash(desktop))
        desktop['RootFS'] = {'Layers': ['different']}
        self.assertNotEqual(release.image_runtime_hash(old), release.image_runtime_hash(desktop))

    def test_path_and_tag_injection(self):
        for name in ('../outside-20261217', 'x;shutdown-20261217', 'x-20261217/../../x', 'latest'):
            with self.assertRaises(RuntimeError):
                release.bundle(name)

    def test_pending_migrations_or_source_drift_block_activation(self):
        manifest = {'migrations': {'001.sql': 'hash'}, 'apiFiles': {'main.py': 'hash'}}
        actual = {'applied': {}, 'migration_files': manifest['migrations'], 'app': manifest['apiFiles']}
        with self.assertRaisesRegex(RuntimeError, 'Pending'):
            release.check_source(actual, manifest)
        actual['applied'] = manifest['migrations']
        actual['app'] = {'main.py': 'other'}
        with self.assertRaisesRegex(RuntimeError, 'API source'):
            release.check_source(actual, manifest)
        release.check_source(actual, manifest, api=False)

    def test_prepare_freezes_commit_excluding_dirty_and_untracked_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for folder in ('backend/app', 'backend/migrations'):
                (root / folder).mkdir(parents=True)
            (root / 'backend/app/main.py').write_text('original')
            (root / 'backend/migrations/001.sql').write_text('-- fixture')
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            def git(*args):
                subprocess.run(['git', '-C', str(root), *args], check=True, capture_output=True)
            git('add', '.')
            git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-qm', 'fixture')
            (root / 'backend/app/main.py').write_text('dirty')
            (root / 'secret.txt').write_text('untracked fixture')
            args = argparse.Namespace(name='fixture-20261217', ref='HEAD', components='web',
                api_base='dreamcatch-api:base', web_base='dreamcatch-web:base')
            path = root / '_workspace/deploy-fixture-20261217'
            with patch.object(release, 'ROOT', root):
                # command's cwd default is captured; route only Git calls to this fixture.
                original = release.command
                with patch.object(release, 'command', side_effect=lambda a, **k: original(a, cwd=root, **k)):
                    release.prepare(args, path)
            self.assertEqual((path / 'source/backend/app/main.py').read_text(), 'original')
            self.assertFalse((path / 'source/secret.txt').exists())
            manifest = release.read(path / 'release.json')
            (path / 'source/backend/app/main.py').write_text('tampered')
            with patch.object(release, 'command') as docker:
                with self.assertRaisesRegex(RuntimeError, 'Frozen source'):
                    release.build(path, manifest)
                docker.assert_not_called()

    def test_bundle_lock_excludes_concurrent_stage(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            with release.lock_bundle(path):
                with self.assertRaises(FileExistsError):
                    with release.lock_bundle(path):
                        self.fail('second stage acquired lock')
            self.assertFalse((path / '.release.lock').exists())

    def test_concurrent_compose_change_stops_before_write(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            snapshot = {'app': {'a.py': 'h'}, 'applied': {}, 'migration_files': {}, 'schema_hash': 's'}
            release.write(path / 'local-structure.json', snapshot)
            server = object.__new__(release.Server)
            server.path, server.remote = path, '/opt/dreamcatch/ai/fixture-20261217'
            server.m = {'apiFiles': snapshot['app'], 'migrations': {}, 'components': ['web']}
            server.audit = lambda *a, **k: snapshot
            server.text = lambda p: 'changed' if p == '/opt/dreamcatch/compose.yaml' else 'before'
            with patch.object(server, 'run') as run:
                with self.assertRaisesRegex(RuntimeError, 'Concurrent compose'):
                    server.deploy()
                run.assert_not_called()

    def test_rag_verification_rejects_wrong_index_or_source(self):
        with tempfile.TemporaryDirectory() as directory:
            server = object.__new__(release.Server)
            server.path = Path(directory)
            server.m = {'ragFiles': {'service.py': 's'}, 'corpusVersion': 'v', 'documentCount': 60}
            result = {'files': {'service.py': 's'}, 'health': {'ready': True, 'version': 'v', 'documents': 60}, 'points': 61}
            server.run = lambda _: json.dumps(result)
            server.verify_rag()
            result['health']['version'] = 'old'
            with self.assertRaisesRegex(RuntimeError, 'version'):
                server.verify_rag()
            result['health']['version'] = 'v'
            result['health']['ready'] = False
            with self.assertRaisesRegex(RuntimeError, 'not ready'):
                server.verify_rag()
            result['files']['service.py'] = 'tampered'
            with self.assertRaisesRegex(RuntimeError, 'source mismatch'):
                server.verify_rag()

    def test_changed_rag_dependencies_block_build(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / 'source').mkdir()
            manifest = {'stages': [], 'name': 'fixture-20261217', 'components': ['rag'],
                        'sourceHash': release.tree_hash(path / 'source'),
                        'base': {'rag': 'dreamcatch-rag:base'}, 'ragFiles': {'requirements.txt': 'expected'}}
            with patch.object(release, 'command', return_value='different') as docker:
                with self.assertRaisesRegex(RuntimeError, 'dependencies changed'):
                    release.build(path, manifest)
                self.assertEqual(docker.call_count, 1)  # Read-only runtime inspection; no build/save.


if __name__ == '__main__':
    unittest.main()
