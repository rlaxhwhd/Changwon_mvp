"""0028 T1·T2 — 마이그레이션 185·186 과 권한. 매번 새 격리 DB 를 만들고 지운다(로컬 dreamcatch·서버 무접촉).

T1: 빈 DB 001~186 적용 후 재실행 no-op. 183 데이터가 있는 DB 에 185·186 적용 → 지급 행·합산 뷰 불변,
    옛 표 없음, 새 FK convalidated=false·condeferrable·condeferred. 186 GENERATED 구간 = 생성기 출력.
T2: dc_app 은 eco 사본·academic 거부, source_sync_run SELECT 만, ack SELECT/INSERT 만. 두 표는 소유자도 수정·삭제 불가.
"""
from decimal import Decimal
import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import uuid

import psycopg
from psycopg import sql
import pytest

ROOT = Path(__file__).resolve().parents[2]
SECRET = ROOT / 'deploy/secrets/postgres_password_local'
MIGRATIONS = ROOT / 'backend/migrations'
gen_spec = importlib.util.spec_from_file_location('generate_eco_copy_ddl', ROOT / 'backend/scripts/generate_eco_copy_ddl.py')
generator = importlib.util.module_from_spec(gen_spec)
gen_spec.loader.exec_module(generator)


def owner_kwargs():
    if not SECRET.exists():
        pytest.skip('Local owner secret unavailable')
    return dict(host='127.0.0.1', port=15432, user='postgres', password=SECRET.read_text().strip())


def create_db(prefix):
    kwargs = owner_kwargs()
    name = prefix + uuid.uuid4().hex[:10] + '_test'
    with psycopg.connect(dbname='postgres', autocommit=True, **kwargs) as owner:
        owner.execute(sql.SQL('CREATE DATABASE {} OWNER dc_owner').format(sql.Identifier(name)))
    with psycopg.connect(dbname=name, autocommit=True, **kwargs) as conn:
        conn.execute('CREATE SCHEMA dc AUTHORIZATION dc_owner; GRANT USAGE ON SCHEMA dc TO dc_app')
    return dict(dbname=name, **kwargs)


def drop_db(db):
    with psycopg.connect(dbname='postgres', autocommit=True, **{k: v for k, v in db.items() if k != 'dbname'}) as owner:
        owner.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(db['dbname'])))


def run_migrate(db):
    env = {**os.environ, 'DC_DB_NAME': db['dbname'], 'DC_DB_USER': 'postgres', 'DC_DB_HOST': '127.0.0.1',
           'DC_DB_PORT': '15432', 'DC_DB_PASSWORD_FILE': str(SECRET), 'PYTHONUTF8': '1'}
    done = subprocess.run([sys.executable, '-m', 'app.migrate'], cwd=ROOT / 'backend', env=env, check=True,
                          capture_output=True, text=True, encoding='utf-8')
    return done.stdout


def migrate_before(db, first_excluded):
    """app.migrate 와 같은 방식(한 트랜잭션, 체크섬 기록)으로 first_excluded 앞 파일까지만 적용한다."""
    with psycopg.connect(**db) as conn:
        for path in sorted(MIGRATIONS.glob('*.sql')):
            if path.name >= first_excluded:
                break
            body = path.read_text(encoding='utf-8')
            conn.execute(body)
            conn.execute('INSERT INTO dc.schema_migration(version,checksum) VALUES (%s,%s)',
                         (path.name, hashlib.sha256(body.encode()).hexdigest()))


@pytest.fixture(scope='module')
def fresh():
    db = create_db('src_sync_mig_')
    try:
        first = run_migrate(db)
        assert 'Applied 185_source_sync_run.sql' in first and 'Applied 186_eco_vendor_view_copy.sql' in first
        yield db
    finally:
        drop_db(db)


def test_t1_rerun_is_noop_and_generated_block_matches(fresh):
    assert run_migrate(fresh).strip() == ''
    body = (MIGRATIONS / '186_eco_vendor_view_copy.sql').read_text(encoding='utf-8')
    block = body.split('-- BEGIN GENERATED (backend/scripts/generate_eco_copy_ddl.py)\n', 1)[1].split('-- END GENERATED', 1)[0]
    assert block == generator.generate()
    with psycopg.connect(**fresh) as conn:
        columns = conn.execute('''SELECT table_name, count(*) FROM information_schema.columns WHERE table_schema='eco'
          AND table_name LIKE 'vw_eco_%%' GROUP BY table_name ORDER BY 1''').fetchall()
        assert columns == [('vw_eco_roadmap_application', 11), ('vw_eco_roadmap_program_topic', 54)]
        # 원천 밖 컬럼·NOT NULL(키 제외)·CHECK 없음
        not_null = conn.execute('''SELECT table_name, column_name FROM information_schema.columns WHERE table_schema='eco'
          AND table_name LIKE 'vw_eco_%%' AND is_nullable='NO' ORDER BY 1,2''').fetchall()
        assert not_null == [('vw_eco_roadmap_application', 'application_id'),
                            ('vw_eco_roadmap_program_topic', 'program_id'), ('vw_eco_roadmap_program_topic', 'topic_id')]
        checks = conn.execute('''SELECT count(*) FROM pg_constraint WHERE contype='c'
          AND conrelid IN ('eco.vw_eco_roadmap_application'::regclass, 'eco.vw_eco_roadmap_program_topic'::regclass)''').fetchone()[0]
        assert checks == 0


def test_t1_upgrade_keeps_points_and_combined_view():
    db = create_db('src_sync_up_')
    try:
        migrate_before(db, '185')
        uid = 'mig186-' + uuid.uuid4().hex[:6]
        with psycopg.connect(**db) as conn:
            conn.execute('''INSERT INTO academic.dc_v_usr_inf(intg_uid,user_ty_cd,usr_nm,hofc_sta_cd)
              VALUES(%s,'0001','Mig Test','0001')''', (uid,))
            for cap, score in (('ACE1', 1), ('ACE2', 2), ('ACE3', 3), ('ACE4', 4), ('ACE5', 5)):
                conn.execute('''INSERT INTO academic.dc_v_stu_cap_inf(intg_uid,cap_div,dept_cd,cap_cd,cap_score)
                  VALUES(%s,'CORE','TEST',%s,%s)''', (uid, cap, score))
            run = conn.execute("INSERT INTO eco.sync_run(id,started_at,status,report) VALUES(%s,now(),'PUBLISHED','{}') "
                               'RETURNING id', (uuid.uuid4(),)).fetchone()[0]
            for app_id, elements in ((9101, [(1, '0.5'), (3, 2)]), (9102, [(1, '1.25')])):
                conn.execute('''INSERT INTO eco.roadmap_application(application_id,student_id,skill_scores,sync_run_id)
                  VALUES(%s,%s,'[]',%s)''', (app_id, uid, run))
                for seq, (essential, point) in enumerate(elements, 1):
                    conn.execute('''INSERT INTO eco.roadmap_application_skill_point(application_id,seq,student_id,essential,child,point)
                      VALUES(%s,%s,%s,%s,0,%s)''', (app_id, seq, uid, essential, Decimal(point)))

        def snapshot():
            with psycopg.connect(**db) as conn:
                points = conn.execute('SELECT application_id,seq,student_id,essential,point FROM '
                                      'eco.roadmap_application_skill_point ORDER BY 1,2').fetchall()
                combined = conn.execute('''SELECT competency_code,academic_score,program_score,score
                  FROM dc.student_core_competency_combined WHERE student_uid=%s ORDER BY 1''', (uid,)).fetchall()
                return points, combined

        before = snapshot()
        assert len(before[0]) == 3 and dict((r[0], r[3]) for r in before[1])['LOCAL_LEADER'] == Decimal('2.75')
        out = run_migrate(db)
        assert 'Applied 185_source_sync_run.sql' in out and 'Applied 186_eco_vendor_view_copy.sql' in out
        assert snapshot() == before
        with psycopg.connect(**db) as conn:
            assert conn.execute("SELECT to_regclass('eco.roadmap_application')").fetchone()[0] is None
            fk = conn.execute('''SELECT convalidated, condeferrable, condeferred, confrelid::regclass::text
              FROM pg_constraint WHERE conname='skill_point_application_fk' ''').fetchone()
            assert fk == (False, True, True, 'eco.vw_eco_roadmap_application')
            assert conn.execute('''SELECT count(*) FROM pg_constraint
              WHERE conrelid='eco.roadmap_application_skill_point'::regclass AND contype='f' ''').fetchone()[0] == 1
        # 새로 쓰는 지급 행은 사본에 신청서가 없으면 커밋 때 거부된다(DEFERRABLE INITIALLY DEFERRED).
        with psycopg.connect(autocommit=True, **db) as conn:
            with pytest.raises(psycopg.errors.ForeignKeyViolation):
                with conn.transaction():
                    conn.execute('''INSERT INTO eco.roadmap_application_skill_point(application_id,seq,student_id,essential,child,point)
                      VALUES(9999,1,%s,1,0,1)''', (uid,))
    finally:
        drop_db(db)


def test_t2_privileges(fresh):
    with psycopg.connect(**fresh) as conn:
        def can(table, privilege):
            return conn.execute('SELECT has_table_privilege(%s,%s,%s)', ('dc_app', table, privilege)).fetchone()[0]
        for table in ('eco.vw_eco_roadmap_program_topic', 'eco.vw_eco_roadmap_application'):
            assert not can(table, 'SELECT')
        assert not conn.execute("SELECT has_schema_privilege('dc_app','eco','USAGE')").fetchone()[0]
        assert not conn.execute("SELECT has_schema_privilege('dc_app','academic','USAGE')").fetchone()[0]
        assert can('dc.source_sync_run', 'SELECT')
        assert not any(can('dc.source_sync_run', p) for p in ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE'))
        assert can('dc.source_sync_alert_ack', 'SELECT') and can('dc.source_sync_alert_ack', 'INSERT')
        assert not any(can('dc.source_sync_alert_ack', p) for p in ('UPDATE', 'DELETE', 'TRUNCATE'))
        assert not conn.execute("SELECT has_table_privilege('public','dc.source_sync_run','SELECT')").fetchone()[0]
        run_id = uuid.uuid4()
        conn.execute('''INSERT INTO dc.source_sync_run(id,source,plan,started_at,status,failure_code)
          VALUES(%s,'ECO','daily',now(),'FAILED','SCHEMA_DRIFT')''', (run_id,))
        conn.commit()
        with conn.transaction():
            conn.execute('SET LOCAL ROLE dc_app')
            for statement in ('SELECT 1 FROM eco.vw_eco_roadmap_application',
                              'SELECT 1 FROM eco.vw_eco_roadmap_program_topic'):
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    with conn.transaction():
                        conn.execute(statement)
            assert conn.execute('SELECT count(*) FROM dc.source_sync_run').fetchone()[0] == 1
            conn.execute("INSERT INTO dc.source_sync_alert_ack(alert_key,acked_by) VALUES(%s,'admin')", (f'RUN:{run_id}',))
            for statement in ("UPDATE dc.source_sync_alert_ack SET acked_by='x'", 'DELETE FROM dc.source_sync_alert_ack',
                              "INSERT INTO dc.source_sync_run(id,source,plan,started_at,status) "
                              "VALUES(gen_random_uuid(),'ECO','daily',now(),'SUCCESS')"):
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    with conn.transaction():
                        conn.execute(statement)
        # 소유자도 이력을 고치거나 지우지 못한다(append-only 트리거).
        conn.execute("INSERT INTO dc.source_sync_alert_ack(alert_key,acked_by) VALUES('STALE:ECO:daily:NONE','admin')")
        for statement in ("UPDATE dc.source_sync_run SET status='SUCCESS'", 'DELETE FROM dc.source_sync_run',
                          "UPDATE dc.source_sync_alert_ack SET acked_by='x'", 'DELETE FROM dc.source_sync_alert_ack'):
            with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState):
                with conn.transaction():
                    conn.execute(statement)
        # 형식·조합 CHECK
        for values in (("'ECO'", "'daily'", "'SUCCESS'", "'INTERNAL'"), ("'ECO'", "'daily'", "'SKIPPED'", "'INTERNAL'"),
                       ("'ECO'", "'hourly'", "'FAILED'", "'INTERNAL'"), ("'OTHER'", "'daily'", "'FAILED'", "'INTERNAL'"),
                       ("'ECO'", "'daily'", "'FAILED'", 'NULL')):
            with pytest.raises(psycopg.errors.CheckViolation):
                with conn.transaction():
                    conn.execute(f'''INSERT INTO dc.source_sync_run(id,source,plan,started_at,status,failure_code)
                      VALUES(gen_random_uuid(),{values[0]},{values[1]},now(),{values[2]},{values[3]})''')
        for key in ('RUN:not-a-uuid', 'STALE:ECO:weekly', 'STALE:OTHER:daily:NONE', 'run:' + str(run_id)):
            with pytest.raises(psycopg.errors.CheckViolation):
                with conn.transaction():
                    conn.execute("INSERT INTO dc.source_sync_alert_ack(alert_key,acked_by) VALUES(%s,'a')", (key,))
