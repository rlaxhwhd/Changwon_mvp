"""Explicit, one-shot loader for disposable local *_test DBs only."""
from datetime import date
import json
from pathlib import Path
import sys

from .validate_mapping import validate


def load(conn, payload, graph=None):
    counts = validate(payload)
    with conn.transaction(), conn.cursor() as cur:
        name = cur.execute('SELECT current_database()').fetchone()[0]
        if not name.endswith('_test'):
            raise RuntimeError('Refusing non-test database')
        cur.execute('LOCK TABLE job_kg.job IN EXCLUSIVE MODE')
        if cur.execute('SELECT EXISTS (SELECT 1 FROM job_kg.job)').fetchone()[0]:
            raise RuntimeError('Use a fresh pilot database; existing data will not be overwritten')
        source = 'changwon-draft-mapping-2026-12-22'
        cur.execute('INSERT INTO job_kg.source VALUES (%s,%s,NULL,%s,%s)',
                    (source, '창원대 운영학과 목록 기반 직무 매핑 초안',
                     '편집 검토용 초안. 원문/API 적재·재배포 또는 운영 승인을 뜻하지 않음.',
                     date(2026, 12, 22)))
        for job in payload['jobs']:
            cur.execute('INSERT INTO job_kg.job(job_key,name,source_key) VALUES (%s,%s,%s)',
                        (job['id'], job['name'], source))
        if graph is not None:
            if graph.get('review_status') != 'draft':
                raise ValueError('Graph must be draft')
            graph_source = graph['source_key']
            cur.execute('INSERT INTO job_kg.source VALUES (%s,%s,NULL,%s,%s)',
                        (graph_source, '직무 요구 역량 수동 작성 초안',
                         '공식 직무 코드·개별 근거·운영 승인을 뜻하지 않음.', date(2026,12,22)))
            for node in graph['nodes']:
                cur.execute('INSERT INTO job_kg.skill(skill_key,name,category) VALUES (%s,%s,%s)',
                            (node['id'],node['name'],node['category']))
            for edge in graph['requirements']:
                if edge['status'] != 'draft' or edge['kind'] not in ('required','preferred'):
                    raise ValueError('Non-draft or invalid requirement')
                cur.execute("""INSERT INTO job_kg.job_skill
                    (job_key,skill_key,importance,required,source_key,source_reference)
                    VALUES (%s,%s,1,%s,%s,%s)""",
                    (edge['job_id'],edge['node_id'],edge['kind']=='required',
                     graph_source,edge['source_reference']))
        for dept in payload['departments']:
            college, name = dept['college'], dept['name']
            cur.execute('INSERT INTO job_kg.department_candidate(college_name,dept_name,lifecycle) VALUES (%s,%s,%s)',
                        (college, name, dept['status']))
            for entry in dept['mappings']:
                cur.execute('''INSERT INTO job_kg.department_job
                    (college_name,dept_name,job_key,rationale,source_key,source_reference)
                    VALUES (%s,%s,%s,%s,%s,%s)''',
                    (college, name, entry['job_id'], entry['rationale'], source,
                     json.dumps(entry.get('source_refs', []), ensure_ascii=False)))
    return counts


if __name__ == '__main__':
    import psycopg
    import os
    db = os.environ.get('KG_TEST_DATABASE', '')
    if not db.endswith('_test') or not db.replace('_', '').isalnum():
        raise SystemExit('Set KG_TEST_DATABASE to a local disposable *_test database')
    payload = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    with psycopg.connect(host='127.0.0.1', port=int(os.environ.get('KG_TEST_PORT', '5432')),
                         dbname=db, user=os.environ.get('KG_TEST_USER', 'postgres'),
                         password=os.environ.get('KG_TEST_PASSWORD', ''), connect_timeout=5) as conn:
        graph = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")) if len(sys.argv)>2 else None
        print(json.dumps(load(conn,payload,graph)))
