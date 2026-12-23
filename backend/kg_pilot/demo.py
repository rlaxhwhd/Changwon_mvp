"""Explicit synthetic demonstration over editorial drafts. Never a student API."""
import json
from pathlib import Path

from .compile_graph import key
from app.job_ranking import rank

HERE=Path(__file__).parent


def inputs():
    load=lambda name: json.loads((HERE/name).read_text(encoding='utf-8'))
    catalog,graph=load('department_jobs_draft.json'),load('skill_graph_draft.json')
    names={j['id']:j['name'] for j in catalog['jobs']}
    nodes={n['id']:n for n in graph['nodes']}
    rows=[dict(job_key=e['job_id'],job_name=names[e['job_id']],skill_key=e['node_id'],
               skill_name=nodes[e['node_id']]['name'],importance=1,required=e['kind']=='required',
               source_key=e['source_key'],source_reference=e['source_reference'])
          for e in graph['requirements']]
    return catalog,graph,rows


def sample():
    catalog,graph,rows=inputs()
    department=('공과대학','컴퓨터공학과')
    affinity=[m['job_id'] for d in catalog['departments'] if (d['college'],d['name'])==department
              for m in d['mappings']]
    by_name={key(n['name']):n['id'] for n in graph['nodes']}
    sample_evidence=[
        ('SQL',.95,1,'합성: SQL 실습'),('Python',.95,1,'합성: Python 프로젝트'),
        ('데이터베이스 설계',.8,.9,'합성: DB 설계 과제'),('프로젝트 관리',.8,.9,'합성: 팀 프로젝트 일정 관리'),
        ('데이터 분석',.9,.9,'합성: 분석 프로젝트'),('데이터 시각화',.85,.9,'합성: 대시보드'),
        ('통계 분석',.8,.9,'합성: 통계 과목'),('요구사항 정의',.85,.9,'합성: 서비스 요구사항'),
        ('서비스 기획',.8,.85,'합성: 기획 프로젝트'),('Git',.8,.9,'합성: 코드 버전 관리'),
    ]
    evidence=[dict(skill_key=by_name[key(label)],strength=strength,confidence=confidence,evidence_ref=ref)
              for label,strength,confidence,ref in sample_evidence if key(label) in by_name]
    return dict(review_status='draft-demo',department=department,evidence_count=len(evidence),
                recommendations=rank(rows,evidence,affinity))


if __name__ == '__main__':
    print(json.dumps(sample(),ensure_ascii=False,indent=2))
