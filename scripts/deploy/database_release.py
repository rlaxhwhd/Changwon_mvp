"""Reviewed migration and nightly-worker operations for shared release.py."""
import json
import hashlib
import shlex
from pathlib import Path


def schema_delta(before, after):
    """Exact added/removed catalog rows; restore-only changes cancel within a pair."""
    from release import require
    for snapshot in (before, after):
        groups = snapshot['schema_definitions']
        require(isinstance(groups, list) and len(groups) == 8 and
            all(isinstance(group, list) and all(isinstance(row, list) for row in group) for group in groups), 'Invalid catalog audit groups')
    def rows(group):
        return {json.dumps(row, ensure_ascii=False, sort_keys=True) for row in group}
    return [{'removed': sorted(rows(a) - rows(b)), 'added': sorted(rows(b) - rows(a))}
            for a, b in zip(before['schema_definitions'], after['schema_definitions'], strict=True)]


def approved_plan(server):
    from release import read, require, sha
    plan = read(server.path / 'database-approval.json')
    require(plan['verdict'] == 'ASTRA_APPROVED' and plan['commit'] == server.m['commit'], 'DB approval mismatch')
    require(plan['migrations'] == {k: v for k, v in server.m['migrations'].items() if k not in plan['baseline']}, 'Unreviewed SQL')
    require(plan['migrations'] and set(plan['baseline']) <= set(server.m['migrations']), 'Invalid migration baseline')
    require(all(server.m['migrations'][k] == v for k, v in plan['baseline'].items()), 'Applied SQL changed')
    require(plan['auditSha256'] == sha(Path(__file__).with_name('migration_audit.py')), 'Data audit changed after approval')
    return plan


def migration_source(snapshot, server):
    from release import require
    plan = approved_plan(server)
    require(snapshot['applied'] == plan['baseline'] and snapshot['migration_files'] == plan['baseline'], 'Baseline ledger mismatch')


def data_contract(plan):
    """Only exact, separately reviewed SQL batches may invoke a data contract."""
    from release import require
    versions = {int(name.split('_', 1)[0]) for name in plan['migrations']}
    if versions == {211, 212, 213, 214}:
        return ('legacy211-214', {'dc.menu', 'dc.menu_auth', 'dc.metadata_revision', 'dc.schema_migration'},
                {'dc.access_log', 'dc.work_access_log', 'dc.admin_ip_allow'})
    if versions == {215, 216, 217}:
        return ('portal215-217', {'dc.schema_migration'},
                {'dc.main_banner', 'dc.portal_post', 'dc.portal_content_event'})
    if versions == {221, 222, 223, 224, 225, 226, 227}:
        return ('knowledge221-227', {'dc.schema_migration'},
                {'job_kg.' + table for table in ('source', 'job', 'job_alias', 'skill',
                  'department_candidate', 'department_job', 'job_skill', 'course_profile', 'course_skill', 'skill_cover')})
    if versions == set(range(228,237)):
        return ('staff228-236', {'dc.schema_migration','dc.auth_role','dc.auth_user','dc.metadata_revision','dc.person','dc.staff',
            'dc.department_staff_assignment','dc.org_assignment','dc.advisor_assignment','dc.notification','dc.fixture_student_scope',
            'dc.counsel_schedule','dc.counsel_schedule_slot'},
            {'dc.counsel_survey','dc.counsel_survey_participant','dc.counsel_survey_response','dc.counsel_survey_answer'})
    require(versions == {218, 219, 220}, 'Unreviewed migration data contract')
    return ('qualification218-220', {'dc.schema_migration', 'dc.menu', 'dc.menu_auth', 'dc.auth_role', 'dc.metadata_revision'},
            {'dc.qualification', 'dc.qualification_source', 'dc.qualification_request', 'dc.qualification_event'})


# Reviewed catalog seeds: (new tables allowed to hold rows, exact row-count delta of changed tables,
# queries that must each return 0). Every other new table must stay empty.
LANGUAGE_SEED = "SELECT code,label,is_active FROM dc.code_item WHERE group_code='GROWTH_LANGUAGE_OPTION'"
LANGUAGE_ROWS = "SELECT id,label,active FROM dc.qualification WHERE source_row IS NULL AND kind='LANGUAGE'"
SEEDS = {'qualification218-220': ({'dc.qualification', 'dc.qualification_source'},
    {'dc.menu': 1, 'dc.menu_auth': 1, 'dc.auth_role': 0}, [
    'SELECT count(*)-167 FROM dc.qualification_source',
    'SELECT count(*)-220 FROM dc.qualification WHERE source_row IS NOT NULL',
    "SELECT count(*) FROM dc.qualification WHERE source_row IS NULL AND kind<>'LANGUAGE'",
    f'SELECT count(*) FROM (({LANGUAGE_ROWS} EXCEPT {LANGUAGE_SEED}) UNION ALL ({LANGUAGE_SEED} EXCEPT {LANGUAGE_ROWS})) d',
    "SELECT 1-count(*) FROM dc.menu WHERE menu_code='system.qualifications' AND route='/system/qualifications'",
    "SELECT 1-count(*) FROM dc.menu_auth WHERE menu_code='system.qualifications' AND role_code='AUTH0006'"])}


# SQL224/226/227 contain only draft catalog seeds. Courses are a separate reviewed load.
KG_COUNTS = {'source': 4, 'job': 285, 'skill': 962, 'department_candidate': 271,
             'department_job': 2032, 'job_skill': 1710, 'skill_cover': 617}
SEEDS['knowledge221-227'] = ({'job_kg.' + table for table in KG_COUNTS}, {},
    ['SELECT count(*)-' + str(count) + ' FROM job_kg.' + table for table, count in KG_COUNTS.items()] +
    ["SELECT count(*) FROM job_kg." + table + " WHERE state<>'draft'"
     for table in ('job', 'department_job', 'job_skill', 'skill_cover')])


def migrate(server):
    from release import require, read, write, TOOLS, check_source
    plan = approved_plan(server)
    profile, allowed, new_tables = data_contract(plan)
    if profile == 'legacy211-214':
        require('sync-deploy' in server.m['stages'], 'Redacting nightly worker must be installed before migration')
    remote = server.remote
    server.upload(TOOLS / 'migration_audit.py', 'tools/migration_audit.py')
    candidate = 'dreamcatch-api:' + server.m['name']
    base = server.m['base']['api']
    def run_image(image, db, cmd):
        return server.run('docker run --rm --user 0 --network dreamcatch-company_default '
            '--volumes-from dreamcatch-company-db-1:ro -e DC_DB_HOST=db -e DC_DB_PORT=5432 '
            '-e DC_DB_USER=postgres -e DC_DB_NAME=' + db +
            ' -e DC_DB_PASSWORD_FILE=/run/secrets/postgres_password -v ' + remote + ':/audit ' + image + ' ' + cmd)
    def sql(db, query):
        return server.run('docker exec dreamcatch-company-db-1 psql -X -U postgres -d ' + db + ' -v ON_ERROR_STOP=1 -Atc ' + shlex.quote(query))
    intent_path = ' /audit/staff-intent.json' if profile == 'staff228-236' else ''
    def fingerprint(image, db, filename):
        run_image(image, db, 'python /audit/tools/migration_audit.py /audit/' + filename + ' ' + profile + intent_path)
        server.sftp.get(remote + '/' + filename, str(server.path / filename))
        return read(server.path / filename)
    migration_source(server.audit('db-precheck.json'), server)
    # Keep the same lock used by cron held across backup, rehearsal and production writes.
    lock = server.client.get_transport().open_session()
    lock.exec_command('flock -n /var/lock/dreamcatch-sync.lock sh -c ' + shlex.quote('echo LOCKED; cat >/dev/null'))
    stream = lock.makefile('rb')
    require(stream.readline().strip() == b'LOCKED', 'Nightly sync is active; no migration started')
    try:
        require(server.image('api') == base, 'API changed before migration')
        server.run('docker stop dreamcatch-company-api-1')
        # Failure leaves the old API stopped: never reopen traffic against partially reviewed state.
        before = server.audit('db-before.json')
        migration_source(before, server)
        server.run('set -o pipefail; docker exec dreamcatch-company-db-1 pg_dump -U postgres -d dreamcatch -Fc > ' + remote + '/before.dump && chmod 600 ' + remote + '/before.dump')
        backup_sha = server.run('sha256sum ' + remote + '/before.dump').split()[0]
        db = 'dc_release_' + hashlib.sha256(server.m['name'].encode()).hexdigest()[:24] + '_test'
        sql('postgres', 'CREATE DATABASE ' + db)
        server.run('docker exec -i dreamcatch-company-db-1 pg_restore -U postgres -d ' + db + ' --exit-on-error < ' + remote + '/before.dump')
        intent = None
        if profile == 'staff228-236':
            run_image(base, 'dreamcatch', 'python /audit/tools/migration_audit.py /audit/staff-intent.json staff-intent')
            server.sftp.get(remote + '/staff-intent.json', str(server.path / 'staff-intent.json'))
            intent = read(server.path / 'staff-intent.json')
        original = fingerprint(base, 'dreamcatch', 'data-before.json')
        require(fingerprint(base, db, 'data-restored.json') == original, 'Backup restore mismatch')
        run_image(base, db, 'python /audit/tools/audit.py /audit/rehearsal-before.json')
        server.sftp.get(remote + '/rehearsal-before.json', str(server.path / 'rehearsal-before.json'))
        run_image(candidate, db, 'python -m app.migrate')
        expected = fingerprint(candidate, db, 'data-expected.json')
        run_image(candidate, db, 'python -m app.migrate')
        require(fingerprint(candidate, db, 'data-replay.json') == expected, 'Migration replay changed data')
        require(all(expected[k] == v for k, v in original.items() if k not in allowed), 'Unexpected business data mutation in rehearsal')
        require(set(expected) - set(original) == new_tables and set(original) <= set(expected), 'Unexpected table delta')
        if intent:
            require(all(expected[k] == v for k,v in intent['expected'].items()), 'Migration differs from independently projected staff transformations')
        seeded, deltas, seed_checks = SEEDS.get(profile, (set(), {}, []))
        if profile == 'staff228-236':
            from staff_seed_checks import checks
            seed_checks = checks(server.path / 'source')
        require(all(expected[k]['count'] == 0 for k in set(expected) - set(original) - seeded), 'New tables unexpectedly contain data')
        require(all(expected[k]['count'] - original[k]['count'] == d for k, d in deltas.items()), 'Unexpected catalog row delta')
        for query in seed_checks:
            require(sql(db, query).strip() == '0', 'Seed contract rehearsal failed')
        null_checks = []
        if profile == 'legacy211-214':
            null_checks = ['SELECT count(*) FROM dc.auth_user_event WHERE ip IS NOT NULL']
            for table, fields in [('dc_v_usr_inf',['post','addr1']), ('local_usr_inf',['post','addr1']),
                                  ('v_usr_inf',['post','addr1','addr2']), ('v_usr_inf_dup_inf',['post','addr1','addr2'])]:
                null_checks.append('SELECT count(*) FROM academic.' + table + ' WHERE ' + ' OR '.join(f + ' IS NOT NULL' for f in fields))
        for query in null_checks:
            require(sql(db, query).strip() == '0', 'Address redaction rehearsal failed')
        run_image(candidate, db, 'python /audit/tools/audit.py /audit/rehearsal-structure.json')
        server.sftp.get(remote + '/rehearsal-structure.json', str(server.path / 'rehearsal-structure.json'))
        rehearsal = read(server.path / 'rehearsal-structure.json')
        check_source(rehearsal, server.m)
        expected_delta = schema_delta(before, read(server.path / 'local-structure.json'))
        actual_delta = schema_delta(read(server.path / 'rehearsal-before.json'), rehearsal)
        require(actual_delta == expected_delta, 'Rehearsed migration schema delta differs from local; production untouched')
        write(server.path / 'migration-schema-delta.json', actual_delta)
        # Confirm source has not changed while rehearsing; no lost concurrent writes.
        require(fingerprint(base, 'dreamcatch', 'data-quiescent.json') == original, 'Concurrent DB writes detected')
        fresh = server.audit('db-quiescent.json')
        migration_source(fresh, server)
        require(fresh['schema_hash'] == before['schema_hash'], 'Concurrent production schema change')
        run_image(candidate, 'dreamcatch', 'python -m app.migrate')
        require(fingerprint(candidate, 'dreamcatch', 'data-after.json') == expected, 'Production differs from rehearsed data')
        for query in null_checks:
            require(sql('dreamcatch', query).strip() == '0', 'Production address redaction failed')
        for query in seed_checks:
            require(sql('dreamcatch', query).strip() == '0', 'Production seed contract failed')
        after = server.audit('db-after.json', candidate=True)
        require(after['schema_hash'] == read(server.path / 'local-structure.json')['schema_hash'], 'Migrated local/server schema mismatch')
        write(server.path / 'database-result.json', {'backupSha256': backup_sha, 'rehearsalDatabase': db,
            'migrations': plan['migrations'], 'dataContract':profile, 'restored': True, 'replay': True, 'dataPreserved': True})
        print('DB backup/restore/replay/data-preservation PASS; API remains stopped until deploy')
    finally:
        lock.shutdown_write()
        stream.close()
        lock.close()


def sync_deploy(server):
    from release import require, write
    path = '/opt/dreamcatch/sync/sync.env'
    old = server.text(server.remote + '/sync.before')
    require(server.text(path) == old, 'Concurrent sync configuration change')
    lines = old.splitlines(keepends=True)
    matches = [i for i, line in enumerate(lines) if line.startswith('SYNC_IMAGE=')]
    require(len(matches) == 1, 'Ambiguous SYNC_IMAGE')
    image = 'dreamcatch-sync:' + server.m['name']
    for relative, expected in server.m['syncFiles'].items():
        actual = server.run('docker run --rm --entrypoint sha256sum ' + image + ' /app/backend/' + relative).split()[0]
        require(actual == expected, 'Sync source mismatch: ' + relative)
    lines[matches[0]] = 'SYNC_IMAGE=' + image + '\n'
    with server.sftp.open(path + '.release-tmp', 'w') as f:
        f.write(''.join(lines))
    server.run('chmod --reference=' + path + ' ' + path + '.release-tmp && mv ' + path + '.release-tmp ' + path)
    write(server.path / 'sync-result.json', {'image': image, 'files': server.m['syncFiles']})
    print('Nightly worker updated; schedule, credentials and fixture registry preserved')
