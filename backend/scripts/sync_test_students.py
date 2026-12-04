"""Explicit operator-owned test identities retained inside source publication stages.

No identities or student values are shipped in code. An absent option preserves the
normal source-copy contract; an explicitly configured invalid registry fails closed.
"""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re

from psycopg import sql


@dataclass(frozen=True)
class Registry:
    ids: tuple[str, ...]
    sha256: str
    snapshots: tuple[tuple[str, int, str], ...] = ()


TABLES = {
    ('academic', 'dc_v_usr_inf'): 'intg_uid',
    ('academic', 'dc_v_stu_sugang_inf'): 'intg_uid',
    ('academic', 'dc_v_stu_cap_inf'): 'intg_uid',
    ('academic', 'dc_v_usr_major_inf'): 'intg_uid',
    ('eco', 'vw_eco_roadmap_application'): 'student_id',
    ('eco', 'roadmap_application_skill_point'): 'student_id',
}


def load_registry(path):
    if path is None:
        return None
    raw = Path(path).read_bytes()
    data = json.loads(raw)
    if (not isinstance(data, dict) or set(data) != {'ids', 'tables'} or not isinstance(data['ids'], list)
            or not 1 <= len(data['ids']) <= 100
            or any(not isinstance(v, str) or not re.fullmatch(r'\d{8}', v) for v in data['ids'])
            or len(set(data['ids'])) != len(data['ids'])):
        raise ValueError('INVALID_TEST_STUDENT_REGISTRY')
    expected = data['tables']
    if not isinstance(expected, dict) or set(expected) != {'.'.join(t) for t in TABLES}:
        raise ValueError('INVALID_TEST_STUDENT_SNAPSHOTS')
    for item in expected.values():
        if (not isinstance(item, dict) or set(item) != {'rows', 'md5'} or type(item['rows']) is not int
                or item['rows'] < len(data['ids']) or not isinstance(item['md5'], str)
                or not re.fullmatch(r'[0-9a-f]{32}', item['md5'])):
            raise ValueError('INVALID_TEST_STUDENT_SNAPSHOTS')
    return Registry(tuple(sorted(data['ids'])), hashlib.sha256(raw).hexdigest(),
                    tuple((name, item['rows'], item['md5']) for name, item in sorted(expected.items())))


def fingerprint(conn, table, ids):
    return conn.execute(sql.SQL("""SELECT count(*),md5(coalesce(string_agg(h,'' ORDER BY h),''))
      FROM (SELECT md5(to_jsonb(d)::text) h FROM {} d WHERE {}=ANY(%s)) q""").format(
        sql.Identifier(*table), sql.Identifier(TABLES[table])), (ids,)).fetchone()


def validate_current(conn, registry):
    if registry is None:
        return
    ids = list(registry.ids)
    for name, count, digest in registry.snapshots:
        if tuple(fingerprint(conn, tuple(name.split('.')), ids)) != (count, digest):
            raise ValueError('TEST_STUDENT_SNAPSHOT_MISMATCH')
    if conn.execute('''SELECT count(*) FROM academic.dc_v_usr_inf WHERE intg_uid=ANY(%s)
      AND user_ty_cd='0001' AND num_nonnulls(emp_no,tel,hp,post,addr1,email,photo,age)=0''',
                    (ids,)).fetchone()[0] != len(ids):
        raise ValueError('TEST_STUDENT_IDENTITY_INVALID')
    if conn.execute('''SELECT count(*) FROM (SELECT intg_uid FROM academic.dc_v_usr_inf
      WHERE intg_uid=ANY(%s) GROUP BY intg_uid HAVING count(*)<>1) q''', (ids,)).fetchone()[0]:
        raise ValueError('TEST_STUDENT_IDENTITY_DUPLICATE')
    if conn.execute('''SELECT count(*) FROM eco.vw_eco_roadmap_application
      WHERE student_id=ANY(%s) AND application_id>=0''', (ids,)).fetchone()[0]:
        raise ValueError('TEST_STUDENT_APPLICATION_ID_INVALID')
    if conn.execute('''SELECT count(*) FROM eco.roadmap_application_skill_point p
      WHERE p.student_id=ANY(%s) AND NOT EXISTS (SELECT 1 FROM eco.vw_eco_roadmap_application a
      WHERE a.application_id=p.application_id AND a.student_id=p.student_id)''', (ids,)).fetchone()[0]:
        raise ValueError('TEST_STUDENT_POINT_ORPHAN')


def source_absent(conn, stage, table, registry):
    if registry is None or table not in TABLES:
        return
    key = TABLES[table]
    if conn.execute(sql.SQL('SELECT count(*) FROM {} WHERE {}=ANY(%s)').format(
            stage, sql.Identifier(key)), (list(registry.ids),)).fetchone()[0]:
        raise ValueError('TEST_STUDENT_SOURCE_COLLISION')


def source_count(conn, table, registry):
    dest = sql.Identifier(*table)
    if registry is None or table not in TABLES:
        return conn.execute(sql.SQL('SELECT count(*) FROM {}').format(dest)).fetchone()[0]
    key = sql.Identifier(TABLES[table])
    return conn.execute(sql.SQL('SELECT count(*) FROM {} WHERE ({} IS NULL OR {}<>ALL(%s))').format(
        dest, key, key), (list(registry.ids),)).fetchone()[0]


def merge(conn, stage, table, registry):
    if registry is None or table not in TABLES:
        return {'rows': 0}
    source_absent(conn, stage, table, registry)
    dest, key = sql.Identifier(*table), sql.Identifier(TABLES[table])
    ids = list(registry.ids)
    if table[0] == 'eco':
        if conn.execute(sql.SQL('''SELECT count(*) FROM {} s JOIN {} d USING(application_id)
          WHERE d.student_id=ANY(%s)''').format(stage, dest), (ids,)).fetchone()[0]:
            raise ValueError('TEST_STUDENT_APPLICATION_KEY_COLLISION')
    count, digest = fingerprint(conn, table, ids)
    inserted = conn.execute(sql.SQL('INSERT INTO {} SELECT d.* FROM {} d WHERE {}=ANY(%s)').format(
        stage, dest, key), (ids,)).rowcount
    if inserted != count:
        raise ValueError('TEST_STUDENT_STAGE_COUNT')
    return {'rows': count, 'md5': digest, 'registrySha256': registry.sha256}
