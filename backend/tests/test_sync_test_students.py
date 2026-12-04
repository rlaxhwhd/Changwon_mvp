"""Synthetic identities survive real staging/publication with fake upstreams only."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import psycopg
from psycopg import sql
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from sync_test_students import TABLES as FIXTURE_TABLES, Registry, fingerprint, load_registry, source_count
from test_academic_sync import (ALL_BUT_LECT, FakeDcSource, base_rows, dc, make_row, migrated)
from test_eco_competency_sync import (FakeVendor, TITLES, application, dataset, pg, publish, sync)

UID = '29998888'
REGISTRY = Registry((UID,), 'test-registry-hash')


@pytest.mark.parametrize('data', [{}, {'ids':[]}, {'ids':[UID,UID]}, {'ids':['bad']},
                                  {'ids':[UID],'other':1}, {'ids':[12345678]}])
def test_registry_invalid_is_not_silently_disabled(tmp_path, data):
    path = tmp_path / 'registry.json'
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_registry(path)


def test_registry_optional_and_missing_file(tmp_path):
    assert load_registry(None) is None
    with pytest.raises(FileNotFoundError):
        load_registry(tmp_path / 'missing.json')
    path = tmp_path / 'registry.json'
    path.write_text(json.dumps({'ids':[UID], 'tables':{'.'.join(t):{'rows':1,'md5':'0'*32} for t in FIXTURE_TABLES}}))
    assert load_registry(path).ids == (UID,)


def test_academic_daily_weekly_noop_collision_and_rollback(migrated):
    args = SimpleNamespace(query_timeout=1, long_query_timeout=1, fetch_size=10, plan='weekly')
    def run(rows=None, hook=None):
        with psycopg.connect(autocommit=True, **migrated) as conn:
            return dc.sync_dc_views(FakeDcSource(rows or base_rows(), present=ALL_BUT_LECT), conn,
                                    args, log=lambda *_: None, on_publish=hook)
    run()
    with psycopg.connect(**migrated) as conn:
        conn.execute("""INSERT INTO academic.dc_v_usr_inf(intg_uid,user_ty_cd,usr_nm,enter_dt,hofc_sta_cd)
          VALUES(%s,'0001','Synthetic fixture','20190301','0001')""", (UID,))
        for table in ('dc_v_stu_sugang_inf','dc_v_stu_cap_inf','dc_v_usr_major_inf'):
            conn.execute(sql.SQL('INSERT INTO academic.{} (intg_uid) VALUES(%s)').format(sql.Identifier(table)), (UID,))
    args.test_student_registry = REGISTRY
    for plan in ('daily','weekly','weekly'):
        args.plan = plan
        result = run()
        assert result['views']['INTRANET.DC_V_USR_INF']['testFixture']['rows'] == 1
        assert result['views']['INTRANET.DC_V_USR_INF']['inserted'] == 0
        assert result['views']['INTRANET.DC_V_USR_INF']['deleted'] == 0
        with psycopg.connect(**migrated) as conn:
            for table in ('dc_v_usr_inf','dc_v_stu_sugang_inf','dc_v_stu_cap_inf','dc_v_usr_major_inf'):
                assert conn.execute(sql.SQL('SELECT count(*) FROM academic.{} WHERE intg_uid=%s').format(
                    sql.Identifier(table)), (UID,)).fetchone()[0] == 1
            assert source_count(conn, ('academic','dc_v_usr_inf'), REGISTRY) == 2
    source = base_rows()
    source['DC_V_USR_INF'].append(make_row('DC_V_USR_INF', intg_uid=UID, user_ty_cd='0001',
                                         enter_dt='20100101', hofc_sta_cd='0005', usr_nm='Source collision'))
    with pytest.raises(ValueError, match='TEST_STUDENT_SOURCE_COLLISION'):
        run(source)
    dropped = base_rows()
    dropped['DC_V_USR_INF'] = dropped['DC_V_USR_INF'][:1]
    with pytest.raises(RuntimeError, match='20%'):
        run(dropped)
    def fail(*_):
        raise ValueError('injected publication failure')
    with pytest.raises(ValueError, match='injected'):
        run(hook=fail)
    run()


def test_vendor_fixture_app_and_points_survive_noop_and_rollback(pg):
    programs, apps = dataset(1)
    publish(pg, programs, apps)
    pg.execute("INSERT INTO academic.dc_v_usr_inf(intg_uid,user_ty_cd,usr_nm) VALUES(%s,'0001','Synthetic fixture')", (UID,))
    cols = sync.COPY_COLUMNS[sync.APPLICATION]
    fixture = application(-987654, UID)
    pg.execute(sql.SQL('INSERT INTO eco.vw_eco_roadmap_application ({}) VALUES({})').format(
        sql.SQL(',').join(map(sql.Identifier, cols)), sql.SQL(',').join(sql.Placeholder()*len(cols))), fixture)
    pg.execute("INSERT INTO eco.roadmap_application_skill_point VALUES(-987654,1,%s,1,0,2.50)", (UID,))
    args = SimpleNamespace(publish=True, test_student_registry=REGISTRY)
    def run(hook=None, source_apps=None, source_programs=None):
        return sync.run(args, FakeVendor(programs if source_programs is None else source_programs,
                        apps if source_apps is None else source_apps), pg, TITLES,
                        out=lambda *_: None, on_publish=hook)
    try:
        for _ in range(2):
            result = run()
            assert result['testFixtures'][sync.APPLICATION]['rows'] == 1
            assert result['views'][sync.APPLICATION]['deleted'] == 0
            assert pg.execute("SELECT point::text FROM eco.roadmap_application_skill_point WHERE application_id=-987654").fetchone()[0] == '2.50'
        with pytest.raises(ValueError, match='TEST_STUDENT_SOURCE_COLLISION'):
            run(source_apps=apps + [application(999999, UID)])
        with pytest.raises(ValueError, match='TEST_STUDENT_APPLICATION_KEY_COLLISION'):
            run(source_apps=apps + [application(-987654, 'different-source-student')])
        with pytest.raises(ValueError, match='TEST_STUDENT_PROGRAM_REFERENCE_MISSING'):
            run(source_programs=[p for p in programs if not (p[0] == 1 and p[2] == 1)])
        def fail(*_):
            raise ValueError('injected publication failure')
        with pytest.raises(ValueError, match='injected'):
            run(hook=fail)
        run()
        # A pre-existing historical orphan is retained, while a newly disappearing
        # previously known program was rejected above.
        pg.execute('UPDATE eco.vw_eco_roadmap_application SET program_id=99999999 WHERE application_id=-987654')
        run()
        snapshots = tuple(('.'.join(t), *fingerprint(pg, t, [UID])) for t in FIXTURE_TABLES)
        args.test_student_registry = Registry((UID,), 'baseline-hash', snapshots)
        pg.execute('DELETE FROM eco.roadmap_application_skill_point WHERE application_id=-987654')
        with pytest.raises(ValueError, match='TEST_STUDENT_SNAPSHOT_MISMATCH'):
            run()
    finally:
        pg.execute('DELETE FROM academic.dc_v_usr_inf WHERE intg_uid=%s', (UID,))
