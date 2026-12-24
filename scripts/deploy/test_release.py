"""Offline safety tests: no SSH, Docker mutations or database access."""
import argparse
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import release
import database_release


class ReleaseSafety(unittest.TestCase):
    def test_migration_delta_cancels_restore_artifacts_but_rejects_unrelated_changes(self):
        live={'schema_definitions':[[['existing','explicit-owner']], [['old-column',23]]] + [[] for _ in range(6)]}
        target={'schema_definitions':[[['existing','explicit-owner'],['new','role']], [['old-column',23]]] + [[] for _ in range(6)]}
        restored={'schema_definitions':[[['existing',None]], [['old-column',22]]] + [[] for _ in range(6)]}
        migrated={'schema_definitions':[[['existing',None],['new','role']], [['old-column',22]]] + [[] for _ in range(6)]}
        self.assertEqual(database_release.schema_delta(live,target),database_release.schema_delta(restored,migrated))
        migrated['schema_definitions'][0][0]=['existing','unexpected-grant']
        self.assertNotEqual(database_release.schema_delta(live,target),database_release.schema_delta(restored,migrated))
        with self.assertRaisesRegex(RuntimeError,'Invalid catalog'):
            database_release.schema_delta({'schema_definitions':[]}, target)

    def test_db_approval_rejects_changed_baseline_and_unreviewed_sql(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            server = type('Server', (), {})()
            server.path = path
            server.m = {'commit':'frozen', 'migrations':{'210.sql':'old','211.sql':'new'}}
            plan = {'verdict':'ASTRA_APPROVED','commit':'frozen','baseline':{'210.sql':'old'},
                    'migrations':{'211.sql':'new'},'auditSha256':release.sha(release.TOOLS / 'migration_audit.py')}
            release.write(path / 'database-approval.json',plan)
            database_release.approved_plan(server)
            plan['baseline']['210.sql']='changed'
            release.write(path / 'database-approval.json',plan)
            with self.assertRaisesRegex(RuntimeError,'Applied SQL changed'):
                database_release.approved_plan(server)

    def test_migration_requires_installed_sync_before_connect_or_stop(self):
        server = type('Server', (), {'m':{'stages':[]}})()
        with patch.object(database_release,'approved_plan',return_value={'migrations':{f'{n}_fixture.sql':'x' for n in range(211,215)}}):
            with self.assertRaisesRegex(RuntimeError,'nightly worker'):
                database_release.migrate(server)

    def test_migration_data_contract_only_accepts_reviewed_exact_batches(self):
        def plan(versions):
            return {'migrations':{f'{n}_fixture.sql':'x' for n in versions}}
        profile, allowed, tables = database_release.data_contract(plan(range(215,218)))
        self.assertEqual(profile,'portal215-217')
        self.assertEqual(allowed,{'dc.schema_migration'})
        self.assertEqual(tables,{'dc.main_banner','dc.portal_post','dc.portal_content_event'})
        self.assertEqual(database_release.data_contract(plan(range(211,215)))[0],'legacy211-214')
        profile, allowed, tables = database_release.data_contract(plan(range(218,221)))
        self.assertEqual(profile,'qualification218-220')
        self.assertNotIn('dc.student_cert',allowed)
        seeded, deltas, checks = database_release.SEEDS[profile]
        self.assertLess(seeded,tables)
        self.assertEqual(tables-seeded,{'dc.qualification_request','dc.qualification_event'})
        self.assertTrue(set(deltas) <= allowed and checks)
        for versions in ([215],[216,217],[211,212,213,214,215],[215,216,217,218]):
            with self.assertRaisesRegex(RuntimeError,'Unreviewed migration data contract'):
                database_release.data_contract(plan(versions))

    def test_sync_source_mismatch_never_writes_configuration(self):
        from unittest.mock import Mock
        server=Mock()
        server.remote='/release';server.path=Path('.')
        server.m={'name':'fixture-20261218','syncFiles':{'scripts/sync_academic.py':'expected'}}
        server.text.return_value='SYNC_IMAGE=dreamcatch-sync:old\nOTHER=preserved\n'
        server.run.return_value='wrong file'
        with self.assertRaisesRegex(RuntimeError,'Sync source mismatch'):
            database_release.sync_deploy(server)
        server.sftp.open.assert_not_called()

    def test_server_retention_protects_container_and_infrastructure_images(self):
        images = [{'Id': str(n), 'Created': f'2026-12-{n:02}', 'RepoTags': [f'dreamcatch-api:release-{n}']}
                  for n in range(1, 10)]
        images += [{'Id': 'db', 'Created': '2020', 'RepoTags': ['postgres:old']}]
        result = release.server_image_plan(images, {'1'})
        self.assertEqual(result['keptBackupImages'], ['5', '6', '7', '8', '9'])
        self.assertEqual({x['id'] for x in result['remove']}, {'2', '3', '4'})

    def test_flat_archive_preserves_runtime_and_filesystem_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            rootfs = path / 'root.tar'
            with tarfile.open(rootfs, 'w'):
                pass
            config = {'Env': ['A=a$b'], 'User': '10001', 'Cmd': ['serve'],
                      'Healthcheck': {'Test': ['CMD', 'check']}, 'Entrypoint': None, 'Volumes': None}
            info = {'Architecture': 'amd64', 'Os': 'linux', 'Created': '2026-12-17T00:00:00Z', 'Config': config}
            output = path / 'flat.tar'
            digest = release.flattened_archive(rootfs, info, 'dreamcatch-api:fixture', output)
            with tarfile.open(output) as archive:
                manifest = json.load(archive.extractfile('manifest.json'))[0]
                payload = json.load(archive.extractfile(manifest['Config']))
                self.assertEqual(payload['config'], config)
                self.assertEqual(payload['rootfs']['diff_ids'], ['sha256:' + digest])
                self.assertEqual(archive.extractfile(manifest['Layers'][0]).read(), rootfs.read_bytes())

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
            (root / 'backend/scripts').mkdir(parents=True)
            (root / 'backend/scripts/release_parity.py').write_text('# audit fixture')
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


class KnowledgeMigrationTests(unittest.TestCase):
    def test_exact_knowledge_batch_and_seed_contract(self):
        from database_release import data_contract, SEEDS, KG_COUNTS
        profile, allowed, tables = data_contract({'migrations': {str(i)+'_fixture.sql': 'h' for i in range(221,228)}})
        self.assertEqual(profile, 'knowledge221-227')
        self.assertEqual(allowed, {'dc.schema_migration'})
        self.assertEqual(len(tables), 10)
        seeded, deltas, checks = SEEDS[profile]
        self.assertEqual(tables - seeded, {'job_kg.job_alias','job_kg.course_profile','job_kg.course_skill'})
        self.assertEqual(deltas, {})
        self.assertEqual(KG_COUNTS['skill_cover'], 617)
        self.assertEqual(len(checks), 11)
        with self.assertRaisesRegex(RuntimeError, 'Unreviewed'):
            data_contract({'migrations': {str(i)+'_fixture.sql': 'h' for i in range(221,229)}})

    def test_knowledge_schema_covered_by_shared_audit(self):
        import ast
        source = (release.ROOT / 'backend/scripts/release_parity.py').read_text(encoding='utf-8')
        queries = [node.value for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Constant) and isinstance(node.value, str) and ' IN (' in node.value and 'SELECT' in node.value]
        self.assertGreaterEqual(sum("'job_kg'" in q for q in queries), 9)
        self.assertFalse(any("('dc','academic','eco')" in q for q in queries))

if __name__ == '__main__':
    unittest.main()


class CourseInputTests(unittest.TestCase):
    def test_malformed_and_duplicate_evidence_rejected(self):
        from course_data_release import validate
        row = dict(curi_num='1',name='Course',hash='a'*64,load='9ef15ac7',skills=[['Skill',2,None]])
        validate([row])
        for rows in (None, [], [None], [row,row], [{**row,'skills':[[]]}], [{**row,'skills':[[{},2,None]]}], [{**row,'skills':[['Skill',True,None]]}], [{**row,'load':'wrong'}], [{**row,'hash':'x'*64}]):
            with self.assertRaises(RuntimeError):
                validate(rows)

    def test_course_activation_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            server = object.__new__(release.Server)
            server.path = Path(directory)
            (server.path / 'course-approval.json').write_text('{}')
            server.m = {'stages':[]}
            with self.assertRaisesRegex(RuntimeError,'course load'):
                server.deploy()


class AuditHelperRootTests(unittest.TestCase):
    def test_relocated_helper_keeps_container_application_root(self):
        import ast
        from types import SimpleNamespace
        source = (release.TOOLS / 'audit.py').read_text(encoding='utf-8')
        tree = ast.parse(source)
        assignments = [n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == 'rp' and t.attr == 'ROOT' for t in n.targets)]
        self.assertEqual(len(assignments), 1)
        rp = SimpleNamespace(ROOT=Path('/audit'))
        exec(compile(ast.Module(body=assignments,type_ignores=[]),'<audit-root>','exec'), {'rp':rp,'Path':Path})
        self.assertEqual(rp.ROOT, Path('/app'))
        loader = source.index('spec.loader.exec_module(rp)')
        override = source.index('rp.ROOT =')
        self.assertLess(loader, override)
        self.assertLess(override, source.index('rp.snapshot('))


class CourseRepairTests(unittest.TestCase):
    def fixture(self):
        import hashlib
        from course_repair import TARGETS
        rows=[]
        for code in sorted(TARGETS):
            prior='Goal'
            goal=' Goal ' if code=='ESA1150' else 'New goal'
            rows.append(dict(curi_num=code,name='Course',hash=hashlib.sha256(('Course\n'+goal).encode()).hexdigest(),skills=[],
                mode='whitespace-reuse' if code=='ESA1150' else 'reextracted',goal=goal,prior_goal=prior,prior_hash=hashlib.sha256(('Course\n'+prior).encode()).hexdigest()))
        return dict(model='qwen3.8-27b-chat',revision='course-skill-v2',rows=rows)

    def test_exact_repair_source_and_model(self):
        from course_repair import validate
        data=self.fixture()
        self.assertEqual(len(validate(data)),21)
        for bad in ({**data,'model':'other'}, {**data,'rows':data['rows'][:-1]}, {**data,'rows':data['rows']+[data['rows'][0]]}):
            with self.assertRaises(RuntimeError): validate(bad)
        data['rows'][0]['goal']='changed'
        with self.assertRaisesRegex(RuntimeError,'hash'): validate(data)

    def test_repair_activation_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            server=object.__new__(release.Server)
            server.path=Path(directory)
            (server.path/'course-repair-approval.json').write_text('{}')
            server.m={'stages':[]}
            with self.assertRaisesRegex(RuntimeError,'course repair'):
                server.deploy()


class StaffMigrationContractTests(unittest.TestCase):
    def test_staff_exact_batch(self):
        from database_release import data_contract
        profile, allowed, tables = data_contract({'migrations':{str(i)+'_fixture.sql':'h' for i in range(228,237)}})
        self.assertEqual(profile,'staff228-236')
        self.assertEqual(len(tables),4)
        self.assertIn('dc.department_staff_assignment',allowed)
        self.assertNotIn('dc.code_item',allowed)
        for versions in (range(228,236),range(228,238)):
            with self.assertRaisesRegex(RuntimeError,'Unreviewed'):
                data_contract({'migrations':{str(i)+'_fixture.sql':'h' for i in versions}})

    def test_staff_intent_is_required_and_compared(self):
        source=(release.TOOLS/'database_release.py').read_text(encoding='utf-8')
        self.assertIn("'expected'].items()",source)
        self.assertIn('independently projected staff transformations',source)
        self.assertIn(" /audit/staff-intent.json",source)
        audit=(release.TOOLS/'migration_audit.py').read_text(encoding='utf-8')
        self.assertIn("revision+7",audit)
        self.assertNotIn("omitted = ['snapshot']",audit)
