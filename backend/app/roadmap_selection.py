"""0035 — 로드맵 칸 선택 창의 후보 API(work-order rev2 §6).

편집(상담사)과 변경 요청(학생)이 같은 창을 쓴다. 후보는 생성과 같은 함수(roadmap_candidates)를
exclude_plan=True 로 부른 결과 — 학생 조건에 맞고 지금 계획에 없는 것만(Q11 a). 검색·페이지는 서버가 한다.
칸에 넣는 일은 이 API 가 하지 않는다: PATCH …/roadmap 의 addItem·replaceItem 이 후보를 다시 확인한 뒤
link_values 로만 연결 값을 만든다(조건 2).
"""
from fastapi import APIRouter, Depends, Query

from .auth import principal
from .db import connection
from .gates import program_gate
from .roadmap import CANDIDATE_SOURCES, as_of, fail, lock_plan, require_plan_staff, resolve_student
from .roadmap_candidates import student_context

router = APIRouter()


def candidate_dto(candidate):
    """{kind, ref, title, meta, rank} + 화면이 바로 쓰는 표시값(예정·강의 상태·학기). 학생 성적 값은 없다."""
    meta = candidate['meta']
    out = {'kind': candidate['kind'], 'ref': str(candidate['ref']), 'title': candidate['title'],
           'meta': meta, 'rank': candidate['rank']}
    if candidate['kind'] == 'PROGRAM':
        out['upcoming'] = meta.get('upcoming', False)
    elif candidate['kind'] == 'COURSE':
        out.update(courseState=meta.get('courseState'), term=meta.get('term'))
    return out


@router.get('/students/{identity}/roadmap/candidates')
def roadmap_candidates(identity: str, kind: str = Query(pattern='^(PROGRAM|COURSE|ECO_PROGRAM)$'),
                       q: str = Query('', max_length=100), page: int = Query(1, ge=1),
                       pageSize: int = Query(20, ge=1, le=50),
                       college: str = Query('', max_length=20), dept: str = Query('', max_length=20),
                       user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    # 교직원 = 로드맵 메뉴 + 담당 학생 범위(resolve_student), 학생 = 본인 + 확정 계획 + 연간 게이트(요청 생성과 같은 조건).
    student = resolve_student(conn, user, identity)
    uid = student['intg_uid']
    if user['kind'] == 'STUDENT':
        row = lock_plan(conn, uid, lock=False)
        if not row or not row['confirmed']:
            fail(409, 'INVALID_TRANSITION', '확정된 로드맵이 있어야 변경을 요청할 수 있습니다.')
        if not program_gate(conn, uid)['eligible']:
            fail(403, 'ANNUAL_CARE7_REQUIRED', '올해 CARE 7+ 과정을 완료한 뒤 변경을 요청해 주세요.')
    else:
        require_plan_staff(conn, user)
    items = CANDIDATE_SOURCES[kind](conn, student_context(conn, uid), as_of(conn), exclude_plan=True, wide=True)
    needle = q.strip().lower()
    if needle:
        items = [c for c in items if needle in (c['title'] or '').lower()]
    facets = None
    if kind == 'COURSE':
        # 강의만 개설 단과대학·학과로 거른다. 선택지는 검색 결과에 실제로 있는 값만(학과는 고른 단과대학 안).
        facets = course_facets(items, college)  # 대학 선택과 무관하게 전체 쌍을 준다
        if college:
            items = [c for c in items if c['meta'].get('collegeCode') == college]
        if dept:
            items = [c for c in items if c['meta'].get('deptCode') == dept]
    start = (page - 1) * pageSize
    out = {'items': [candidate_dto(c) for c in items[start:start + pageSize]], 'totalCount': len(items),
           'page': page, 'pageSize': pageSize}
    if facets is not None:
        out['facets'] = facets
    return out


def course_facets(items, college):
    """검색 결과에 있는 (단대, 학과) 쌍 — 공용 CollegeDeptFilter 선택지 형식. 대학별 좁히기는 화면이 한다."""
    seen = {}
    for c in items:
        meta = c['meta']
        if meta.get('collegeCode') and meta.get('deptCode'):
            seen.setdefault((meta['collegeCode'], meta['deptCode']), {
                'collegeCode': meta['collegeCode'], 'collegeName': meta.get('collegeName') or meta['collegeCode'],
                'deptCode': meta['deptCode'], 'deptName': meta.get('deptName') or meta['deptCode']})
    return {'depts': list(seen.values())}
