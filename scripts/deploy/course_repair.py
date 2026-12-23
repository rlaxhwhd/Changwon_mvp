"""Reviewed incremental repair of the 21 source-changed course records; no model calls."""
import hashlib
import json
from pathlib import Path
import re
import shlex
import sys
from course_data_release import digest, validate as validate_initial

TARGETS = frozenset(('GEA8800','GEA7568','GEA7570','DAA0067','MUB2223','ESA1150','MUA0018',
    'OSA0702','SEA0241','MUA0707','MUA0603','MUA0706','BMA3019','ETB1088','GEA8826',
    'MUB2149','MUB2150','MUA0709','MUA0744','MUB2151','SEB2093'))
PROVENANCE = 'qwen3.8-27b-chat:server-repair-20261223'


def validate(document):
    if not isinstance(document, dict) or set(document) != {'model','revision','rows'} or document['model'] != 'qwen3.8-27b-chat' or document['revision'] != 'course-skill-v2':
        raise RuntimeError('Invalid repair model/revision')
    rows=document['rows']
    if not isinstance(rows,list) or any(not isinstance(r,dict) or set(r) != {'curi_num','name','hash','skills','mode','goal','prior_hash','prior_goal'} for r in rows):
        raise RuntimeError('Invalid repair fields')
    validate_initial([{k:r[k] for k in ('curi_num','name','hash','skills')} | {'load':'9ef15ac7'} for r in rows])
    if {r['curi_num'] for r in rows} != TARGETS:
        raise RuntimeError('Repair must contain exactly the 21 reviewed courses')
    for r in rows:
        if not isinstance(r['goal'],str) or not isinstance(r['prior_goal'],str) or not isinstance(r['prior_hash'],str):
            raise RuntimeError('Invalid source evidence')
        if hashlib.sha256((r['name']+'\n'+r['goal']).encode()).hexdigest()!=r['hash'] or hashlib.sha256((r['name']+'\n'+r['prior_goal']).encode()).hexdigest()!=r['prior_hash']:
            raise RuntimeError('Source evidence hash mismatch')
        expected='whitespace-reuse' if r['curi_num']=='ESA1150' else 'reextracted'
        if r['mode']!=expected or (expected=='whitespace-reuse' and r['goal'].strip()!=r['prior_goal'].strip()):
            raise RuntimeError('Invalid repair extraction mode')
    return rows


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
        raise RuntimeError('Repair SHA mismatch')
    rows = validate(json.loads(payload.decode('utf-8')))
    if courses.REVISION != 'course-skill-v2':
        raise RuntimeError('Unreviewed course revision')
    before = snapshot('knowledge221-227')
    affected = {'job_kg.course_profile','job_kg.course_skill'}
    with psycopg.connect(**settings.connection_kwargs(),row_factory=dict_row,autocommit=True) as conn:
        if not conn.execute("SELECT pg_try_advisory_lock(hashtext('job_kg.course_skill')) AS ok").fetchone()['ok']:
            raise RuntimeError('Course writer active')
        with conn.transaction():
            # Stop source writers during the exact source check and atomic insertion.
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            conn.execute('LOCK TABLE job_kg.course_profile,job_kg.course_skill IN ACCESS EXCLUSIVE MODE')
            def untouched():
                return [conn.execute("SELECT count(*) n,md5(coalesce(string_agg(md5(to_jsonb(t)::text),'' ORDER BY curi_num),'')) h FROM job_kg.course_profile t WHERE NOT(curi_num=ANY(%s))",(list(TARGETS),)).fetchone(),
                        conn.execute("SELECT count(*) n,md5(coalesce(string_agg(md5(to_jsonb(t)::text),'' ORDER BY curi_num,skill_key),'')) h FROM job_kg.course_skill t WHERE NOT(curi_num=ANY(%s))",(list(TARGETS),)).fetchone()]
            preserved = untouched()
            if [r['n'] for r in preserved] != [6136,17860]:
                raise RuntimeError('Unexpected course repair baseline')
            if conn.execute('SELECT count(*) n FROM job_kg.course_profile WHERE curi_num=ANY(%s)',(list(TARGETS),)).fetchone()['n']:
                raise RuntimeError('Repair targets already exist; refusing overwrite')
            available = {r['curi_num']:r for r in conn.execute(courses.COURSES,(list(STUDENT_ENROLLED),))}
            if any(r['curi_num'] not in available or available[r['curi_num']]['curi_nm'] != r['name'] or courses.digest(available[r['curi_num']]['curi_nm'],available[r['curi_num']]['lect_goal']) != r['hash'] for r in rows):
                raise RuntimeError('Server source changed; repair not applied')
            keys = {r['skill_name']:r['skill_key'] for r in conn.execute('SELECT DISTINCT skill_name,skill_key FROM job_kg.current_requirements')}
            if any(s[0] not in keys for r in rows for s in r['skills']):
                raise RuntimeError('Unknown repair skill')
            for row in rows:
                courses.store(conn,row['curi_num'],row['name'],row['hash'],row['skills'],keys)
            profiles = sorted(tuple(r.values()) for r in conn.execute('SELECT curi_num,course_name,goal_hash,revision FROM job_kg.course_profile WHERE curi_num=ANY(%s)',(list(TARGETS),)))
            skills = sorted(tuple(r.values()) for r in conn.execute('SELECT curi_num,skill_key,level,excerpt FROM job_kg.course_skill WHERE curi_num=ANY(%s)',(list(TARGETS),)))
            expected_p = sorted((r['curi_num'],r['name'],r['hash'],courses.REVISION) for r in rows)
            expected_s = sorted((r['curi_num'],keys[s[0]],s[1],s[2]) for r in rows for s in r['skills'])
            if profiles != expected_p or skills != expected_s or untouched() != preserved:
                raise RuntimeError('Repair changed unexpected course evidence')
    after = snapshot('knowledge221-227')
    if {k:v for k,v in before.items() if k not in affected} != {k:v for k,v in after.items() if k not in affected}:
        raise RuntimeError('Business data changed during repair')
    Path(output).write_text(json.dumps({'artifactSha256':expected_sha,'profiles':len(profiles),'skills':len(skills),
        'contentSha256':digest([profiles,skills]),'baselineProfiles':6136,'baselineSkills':17860,'otherDataPreserved':True})+'\n',encoding='utf-8')


def repair_courses(server):
    from release import read,require,sha,TOOLS,write
    approval = read(server.path/'course-repair-approval.json')
    require(approval['verdict']=='ASTRA_APPROVED' and approval['commit']==server.m['commit'],'Repair approval mismatch')
    require(set(approval['targets'])==TARGETS,'Repair targets not approved')
    require(re.fullmatch('[0-9a-f]{64}',approval['artifactSha256']) is not None,'Invalid repair SHA')
    require(sha(TOOLS/'course_repair.py')==approval['workerSha256'],'Repair worker changed')
    artifact=server.path/'course-repair.json'
    require(sha(artifact)==approval['artifactSha256'],'Repair artifact changed')
    db=approval['rehearsalDatabase']
    require(db=='dc_release_4191aa480d8c3e602bdaec52_test','Unreviewed rehearsal DB')
    require(server.image('api')==server.m['base']['api'],'API changed before repair')
    for name in ('course_repair.py','course_data_release.py','migration_audit.py'):
        server.upload(TOOLS/name,'tools/'+name)
    server.upload(artifact,'course-repair.json')
    lock=server.client.get_transport().open_session()
    lock.exec_command('flock -n /var/lock/dreamcatch-sync.lock sh -c '+shlex.quote('echo LOCKED; cat >/dev/null'))
    stream=lock.makefile('rb')
    try:
        require(stream.readline().strip()==b'LOCKED','Nightly sync active')
        # Brief quiescence only while backing up/rehearsing/applying, never while generating evidence.
        server.run('docker stop dreamcatch-company-api-1')
        server.run('set -o pipefail; docker exec dreamcatch-company-db-1 pg_dump -U postgres -d dreamcatch -Fc -t job_kg.course_profile -t job_kg.course_skill > '+server.remote+'/course-repair-before.dump && chmod 600 '+server.remote+'/course-repair-before.dump')
        backup=server.run('sha256sum '+server.remote+'/course-repair-before.dump').split()[0]
        write(server.path/'course-repair-backup.json',{'sha256':backup,'tables':['job_kg.course_profile','job_kg.course_skill']})
        results=[]
        for target,name in ((db,'course-repair-rehearsal.json'),('dreamcatch','course-repair-result.json')):
            server.run('docker run --rm --user 0 --network dreamcatch-company_default --volumes-from dreamcatch-company-db-1:ro '
                '-e DC_DB_HOST=db -e DC_DB_PORT=5432 -e DC_DB_USER=postgres -e DC_DB_NAME='+target+
                ' -e DC_DB_PASSWORD_FILE=/run/secrets/postgres_password -v '+server.remote+':/audit '+server.m['base']['api']+
                ' python /audit/tools/course_repair.py /audit/course-repair.json /audit/'+name+' '+approval['artifactSha256'])
            server.sftp.get(server.remote+'/'+name,str(server.path/name))
            results.append(read(server.path/name))
        require(results[0]==results[1],'Repair differs from rehearsal')
        server.run('cd /opt/dreamcatch && docker compose -f compose.yaml -f compose.chatbot.yaml up -d --no-deps --wait --wait-timeout 300 api')
        print('Course repair backup/rehearsal/exact evidence/preservation PASS; existing API restored healthy')
    finally:
        lock.shutdown_write();stream.close();lock.close()


if __name__=='__main__':
    worker(*sys.argv[1:])
