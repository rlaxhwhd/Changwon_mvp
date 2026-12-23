"""Load reviewed, nonpersonal course evidence only into newly migrated empty tables."""
import hashlib
import json
import re
from pathlib import Path
import shlex
import sys


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def validate(rows):
    if not isinstance(rows, list) or not rows or any(not isinstance(r, dict) or not isinstance(r.get('curi_num'), str) for r in rows):
        raise RuntimeError('Invalid course input')
    if len({r['curi_num'] for r in rows}) != len(rows):
        raise RuntimeError('Empty or duplicate course input')
    for row in rows:
        if set(row) != {'curi_num', 'name', 'hash', 'skills', 'load'}:
            raise RuntimeError('Unexpected course fields')
        if not all(isinstance(row[k], str) and row[k] for k in ('curi_num', 'name', 'hash')) or not re.fullmatch('[0-9a-f]{64}', row['hash']) or row['load'] != '9ef15ac7':
            raise RuntimeError('Invalid course identity/hash')
        if not isinstance(row['skills'], list) or any(not isinstance(s, list) or len(s) != 3 or not isinstance(s[0], str) for s in row['skills']) or len({s[0] for s in row['skills']}) != len(row['skills']):
            raise RuntimeError('Duplicate or invalid course skills')
        for skill in row['skills']:
            if len(skill) != 3 or not isinstance(skill[0], str) or type(skill[1]) is not int or skill[1] not in (2, 3) or not isinstance(skill[2], (str, type(None))):
                raise RuntimeError('Invalid skill evidence')


def worker(artifact, output, expected_sha):
    sys.path.insert(0, '/app')
    import psycopg
    from psycopg.rows import dict_row
    from app import course_skills as courses
    from app.settings import settings
    from app.student_contact import STUDENT_ENROLLED
    from migration_audit import snapshot
    payload = Path(artifact).read_bytes()
    if hashlib.sha256(payload).hexdigest() != expected_sha:
        raise RuntimeError('Course input SHA mismatch')
    rows = [json.loads(line) for line in payload.decode('utf-8').splitlines() if line.strip()]
    validate(rows)
    if courses.REVISION != 'course-skill-v2':
        raise RuntimeError('Unreviewed extraction revision')
    before = snapshot('knowledge221-227')
    affected = {'job_kg.course_profile', 'job_kg.course_skill'}
    with psycopg.connect(**settings.connection_kwargs(), row_factory=dict_row, autocommit=True) as conn:
        if not conn.execute("SELECT pg_try_advisory_lock(hashtext('job_kg.course_skill')) AS ok").fetchone()['ok']:
            raise RuntimeError('Course writer is active')
        with conn.transaction():
            conn.execute('LOCK TABLE job_kg.course_profile,job_kg.course_skill IN ACCESS EXCLUSIVE MODE')
            if any(before[k]['count'] for k in affected) or conn.execute('SELECT count(*) n FROM job_kg.course_profile').fetchone()['n'] or conn.execute('SELECT count(*) n FROM job_kg.course_skill').fetchone()['n']:
                raise RuntimeError('Course tables must be empty; refusing overwrite')
            available = {r['curi_num']: r for r in conn.execute(courses.COURSES, (list(STUDENT_ENROLLED),)).fetchall()}
            if any(r['curi_num'] not in available or available[r['curi_num']]['curi_nm'] != r['name'] or courses.digest(available[r['curi_num']]['curi_nm'], available[r['curi_num']]['lect_goal']) != r['hash'] for r in rows):
                raise RuntimeError('Server course source differs; no course writes performed')
            keys = {r['skill_name']: r['skill_key'] for r in conn.execute('SELECT DISTINCT skill_name,skill_key FROM job_kg.current_requirements')}
            if any(s[0] not in keys for r in rows for s in r['skills']):
                raise RuntimeError('Unknown graph skill; refusing evidence loss')
            expected_profiles = sorted((r['curi_num'], r['name'], r['hash'], courses.REVISION) for r in rows)
            expected_skills = sorted((r['curi_num'], keys[s[0]], s[1], s[2]) for r in rows for s in r['skills'])
            for row in rows:
                courses.store(conn, row['curi_num'], row['name'], row['hash'], row['skills'], keys)
            profiles = sorted(tuple(r.values()) for r in conn.execute('SELECT curi_num,course_name,goal_hash,revision FROM job_kg.course_profile'))
            skills = sorted(tuple(r.values()) for r in conn.execute('SELECT curi_num,skill_key,level,excerpt FROM job_kg.course_skill'))
            if profiles != expected_profiles or skills != expected_skills:
                raise RuntimeError('Course import content mismatch')
    after = snapshot('knowledge221-227')
    if {k:v for k,v in before.items() if k not in affected} != {k:v for k,v in after.items() if k not in affected}:
        raise RuntimeError('Other business data changed during course import')
    Path(output).write_text(json.dumps({'artifactSha256':expected_sha, 'profiles':len(profiles), 'skills':len(skills),
        'contentSha256':digest([profiles, skills]), 'otherDataPreserved':True}) + '\n', encoding='utf-8')


def load_courses(server):
    from release import require, read, write, sha, TOOLS
    approval = read(server.path / 'course-approval.json')
    require(approval['verdict'] == 'ASTRA_APPROVED' and approval['commit'] == server.m['commit'], 'Course approval mismatch')
    from database_release import approved_plan, data_contract
    require(data_contract(approved_plan(server))[0] == 'knowledge221-227', 'Unreviewed course migration batch')
    require(read(server.path / 'database-result.json')['dataPreserved'] is True, 'Migration preservation proof missing')
    require(bool(re.fullmatch('[0-9a-f]{64}', approval['artifactSha256'])), 'Invalid artifact digest')
    artifact = server.path / 'course-data.jsonl'
    require(sha(artifact) == approval['artifactSha256'] and sha(TOOLS / 'course_data_release.py') == approval['workerSha256'], 'Course approval inputs changed')
    require(server.run('docker inspect dreamcatch-company-api-1 --format "{{.State.Running}}"').strip() == 'false', 'API must remain stopped after migrate')
    db = read(server.path / 'database-result.json')['rehearsalDatabase']
    require(db.startswith('dc_release_') and db.endswith('_test') and db.replace('_', '').isalnum(), 'Invalid rehearsal DB')
    server.upload(artifact, 'course-data.jsonl')
    server.upload(TOOLS / 'course_data_release.py', 'tools/course_data_release.py')
    lock = server.client.get_transport().open_session()
    lock.exec_command('flock -n /var/lock/dreamcatch-sync.lock sh -c ' + shlex.quote('echo LOCKED; cat >/dev/null'))
    stream = lock.makefile('rb')
    try:
        require(stream.readline().strip() == b'LOCKED', 'Nightly sync active')
        results = []
        for target, name in ((db, 'course-rehearsal.json'), ('dreamcatch', 'course-result.json')):
            server.run('docker run --rm --user 0 --network dreamcatch-company_default --volumes-from dreamcatch-company-db-1:ro '
                '-e DC_DB_HOST=db -e DC_DB_PORT=5432 -e DC_DB_USER=postgres -e DC_DB_NAME=' + target +
                ' -e DC_DB_PASSWORD_FILE=/run/secrets/postgres_password -v ' + server.remote + ':/audit dreamcatch-api:' + server.m['name'] +
                ' python /audit/tools/course_data_release.py /audit/course-data.jsonl /audit/' + name + ' ' + approval['artifactSha256'])
            server.sftp.get(server.remote + '/' + name, str(server.path / name))
            results.append(read(server.path / name))
        require(results[0] == results[1], 'Production course data differs from rehearsal')
        write(server.path / 'course-result.json', results[1])
        print('Course rehearsal/source hashes/exact evidence/business preservation PASS')
    finally:
        lock.shutdown_write()
        stream.close()
        lock.close()


if __name__ == '__main__':
    worker(*sys.argv[1:])
