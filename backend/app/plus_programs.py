"""대학일자리플러스센터(/plus) 진로·취업프로그램 — 공개 목록·상세, 회원 신청·취소·내 신청(0038).
신청은 회차 단위다. 정원 초과 방지는 회차 행 FOR UPDATE 후 신청 수 비교이고, program 행은 잠그지 않는다
(관리자 저장은 program → rounds 순으로 잠그므로 순환 대기가 없다)."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from psycopg.types.json import Jsonb

from .company_members import same_site
from .db import connection
from .plus_auth import plus_member, plus_member_optional
from .plus_common import TODAY, clamp_page, file_url, iso

router = APIRouter(prefix='/plus')
PROGRAM_PAGE = 12
CATEGORIES = {'01': '자격증교육', '02': '직무교육', '03': '취업소양교육', '04': '행사', '05': '공모전'}
# 현행 관리자 화면 기준(2026-12-09 정정): 01=온라인 운영, 02=오프라인 운영.
METHODS = {'01': '온라인 운영', '02': '오프라인 운영'}
LIVE = "status<>'CANCELED'"


def status_of(today, apply_start, apply_end, applied: int, capacity: int) -> str:
    if today < apply_start:
        return 'UPCOMING'
    if today <= apply_end and applied < capacity:
        return 'OPEN'
    return 'CLOSED'


ORDER = {
    # 종료임박: 모집 중인(마감일이 오늘 이후) 회차를 마감일이 가까운 순으로, 이미 끝난 것은 뒤로.
    'close': "(rep.apply_end < t.d), (CASE WHEN rep.apply_end >= t.d THEN rep.apply_end - t.d ELSE t.d - rep.apply_end END), p.id DESC",
    'popular': 'COALESCE(pop.n,0) DESC, p.id DESC',
    'new': 'p.id DESC',
}


@router.get('/programs')
def list_programs(sort: Literal['close', 'popular', 'new'] = 'close', page: int = Query(1),
                  conn=Depends(connection, scope='function')):
    page = clamp_page(page)
    popularity = ('LEFT JOIN (SELECT r.program_id,count(*) AS n FROM dc.plus_program_round r JOIN dc.plus_program_apply a '
                  f"ON a.round_id=r.id AND a.{LIVE} GROUP BY r.program_id) pop ON pop.program_id=p.id") if sort == 'popular' else ''
    # 대표 회차 = 모집 마감이 오늘 이후인 회차 중 마감이 가장 가까운 것, 없으면 마감이 가장 늦은 것.
    # 정렬·페이지를 먼저 자른 뒤 그 12건만 신청 수를 센다(N+1 없음).
    rows = conn.execute(f'''WITH t AS (SELECT {TODAY} AS d),
      rep AS (SELECT DISTINCT ON (r.program_id) r.id AS round_id,r.program_id,r.apply_start,r.apply_end,r.run_start,r.run_end,r.capacity
        FROM dc.plus_program_round r JOIN dc.plus_program p ON p.id=r.program_id AND p.state='ACTIVE' AND p.operating
        CROSS JOIN t ORDER BY r.program_id,(r.apply_end<t.d),abs(r.apply_end-t.d),r.round_no),
      page AS (SELECT p.id,p.title,p.thumb_file_id,rep.round_id,rep.apply_start,rep.apply_end,rep.run_start,rep.run_end,rep.capacity,
          t.d AS today,count(*) OVER() AS total,row_number() OVER (ORDER BY {ORDER[sort]}) AS rn
        FROM rep JOIN dc.plus_program p ON p.id=rep.program_id CROSS JOIN t {popularity}
        ORDER BY {ORDER[sort]} LIMIT {PROGRAM_PAGE} OFFSET %s)
      SELECT page.*,(SELECT count(*) FROM dc.plus_program_apply a WHERE a.round_id=page.round_id AND a.{LIVE}) AS applied
      FROM page ORDER BY page.rn''', ((page - 1) * PROGRAM_PAGE,)).fetchall()
    if rows:
        total = rows[0]['total']
    elif page > 1:
        total = conn.execute("SELECT count(DISTINCT r.program_id) AS n FROM dc.plus_program_round r JOIN dc.plus_program p "
                             "ON p.id=r.program_id AND p.state='ACTIVE' AND p.operating").fetchone()['n']
    else:
        total = 0
    return {'total': total, 'page': page, 'size': PROGRAM_PAGE, 'rows': [{
        'id': row['id'], 'title': row['title'], 'thumbUrl': file_url(row['thumb_file_id']),
        'status': status_of(row['today'], row['apply_start'], row['apply_end'], row['applied'], row['capacity']),
        'applyStart': row['apply_start'], 'applyEnd': row['apply_end'], 'runStart': row['run_start'], 'runEnd': row['run_end'],
        'capacity': row['capacity'], 'applied': row['applied']} for row in rows]}


def round_rows(conn, program_id: int, member_id=None):
    """회차 + 신청 수 + 내 신청 상태를 한 번에(회차별 반복 쿼리 금지)."""
    return conn.execute(f'''SELECT r.*,{TODAY} AS today,
        (SELECT count(*) FROM dc.plus_program_apply a WHERE a.round_id=r.id AND a.{LIVE}) AS applied,
        (SELECT a.status FROM dc.plus_program_apply a WHERE a.round_id=r.id AND a.member_id=%s AND a.{LIVE}) AS my_status
      FROM dc.plus_program_round r WHERE r.program_id=%s ORDER BY r.round_no''', (member_id, program_id)).fetchall()


def representative(rounds):
    """대표 회차 규칙(목록과 같다)을 파이썬 쪽 회차 목록에 적용한다."""
    today = rounds[0]['today']
    return min(rounds, key=lambda r: (r['apply_end'] < today, abs((r['apply_end'] - today).days), r['round_no']))


@router.get('/programs/mine')
def my_programs(response: Response, member=Depends(plus_member, scope='function'),
                conn=Depends(connection, scope='function')):
    response.headers['Cache-Control'] = 'no-store'
    # 삭제된 프로그램도 제목은 보인다(내 신청 내역이 사라지면 안 된다).
    rows = conn.execute('''SELECT a.id AS apply_id,p.id AS program_id,p.title,r.round_no,a.status,a.created_at,r.run_start,r.run_end
      FROM dc.plus_program_apply a JOIN dc.plus_program_round r ON r.id=a.round_id JOIN dc.plus_program p ON p.id=r.program_id
      WHERE a.member_id=%s ORDER BY a.created_at DESC,a.id DESC LIMIT 200''', (member['id'],)).fetchall()
    return {'rows': [{'applyId': row['apply_id'], 'programId': row['program_id'], 'title': row['title'],
                      'roundNo': row['round_no'], 'status': row['status'], 'appliedAt': iso(row['created_at']),
                      'runStart': row['run_start'], 'runEnd': row['run_end']} for row in rows]}


def round_dto(row):
    today = row['today']
    return {'id': row['id'], 'roundNo': row['round_no'], 'applyStart': row['apply_start'], 'applyEnd': row['apply_end'],
            'runStart': row['run_start'], 'runEnd': row['run_end'], 'capacity': row['capacity'], 'applied': row['applied'],
            'canApply': row['apply_start'] <= today <= row['apply_end'] and row['applied'] < row['capacity'],
            'myStatus': row['my_status']}


@router.get('/programs/{program_id}')
def program_detail(program_id: int, response: Response, member=Depends(plus_member_optional, scope='function'),
                   conn=Depends(connection, scope='function')):
    response.headers['Cache-Control'] = 'no-store'
    program = conn.execute("SELECT * FROM dc.plus_program WHERE id=%s AND state='ACTIVE'", (program_id,)).fetchone()
    if not program or not (program['operating'] or (member and member['is_operator'])):
        raise HTTPException(404, '프로그램을 찾을 수 없습니다.')
    rounds = round_rows(conn, program_id, member['id'] if member else None)
    status = None
    if rounds:
        rep = representative(rounds)
        status = status_of(rep['today'], rep['apply_start'], rep['apply_end'], rep['applied'], rep['capacity'])
    return {'id': program['id'], 'title': program['title'], 'categoryCode': program['category_code'],
            'categoryName': CATEGORIES[program['category_code']], 'eduMethodCode': program['edu_method_code'],
            'eduMethodName': METHODS[program['edu_method_code']], 'place': program['place'], 'bodyHtml': program['body_html'],
            'thumbUrl': file_url(program['thumb_file_id']), 'status': status, 'rounds': [round_dto(r) for r in rounds]}


@router.post('/programs/rounds/{round_id}/apply', status_code=201, dependencies=[Depends(same_site)])
def apply(round_id: int, member=Depends(plus_member, scope='function'), conn=Depends(connection, scope='function')):
    # 회차 행만 잠근다. 같은 회차의 신청이 줄지어 서므로 아래 정원 비교는 경쟁 없이 일관된다.
    row = conn.execute(f'''SELECT r.*,{TODAY} AS today FROM dc.plus_program_round r
      JOIN dc.plus_program p ON p.id=r.program_id AND p.state='ACTIVE' AND p.operating WHERE r.id=%s FOR UPDATE OF r''',
      (round_id,)).fetchone()
    if not row:
        raise HTTPException(404, '신청할 수 있는 회차를 찾을 수 없습니다.')
    if not row['apply_start'] <= row['today'] <= row['apply_end']:
        raise HTTPException(409, '모집 기간이 아닙니다.')
    applied = conn.execute(f'SELECT count(*) AS n FROM dc.plus_program_apply WHERE round_id=%s AND {LIVE}', (round_id,)).fetchone()['n']
    if applied >= row['capacity']:
        raise HTTPException(409, '모집 인원이 마감되었습니다.')
    applicant = Jsonb({'name': member['name'], 'phone': member['phone'], 'affiliation': member['affiliation']})
    # 재신청은 CANCELED 행을 되살린다(UNIQUE(round_id,member_id) 때문에 새 행을 만들 수 없다).
    saved = conn.execute('''INSERT INTO dc.plus_program_apply(round_id,member_id,applicant) VALUES(%s,%s,%s)
      ON CONFLICT (round_id,member_id) DO UPDATE SET status='APPLIED',canceled_at=NULL,created_at=now(),updated_at=now(),
        applicant=EXCLUDED.applicant WHERE dc.plus_program_apply.status='CANCELED' RETURNING status''',
      (round_id, member['id'], applicant)).fetchone()
    if not saved:
        raise HTTPException(409, '이미 신청한 회차입니다.')
    return {'roundId': round_id, 'status': saved['status']}


@router.delete('/programs/rounds/{round_id}/apply', status_code=204, dependencies=[Depends(same_site)])
def cancel(round_id: int, member=Depends(plus_member, scope='function'), conn=Depends(connection, scope='function')):
    row = conn.execute(f'''SELECT a.id,a.status,r.apply_end,{TODAY} AS today FROM dc.plus_program_apply a
      JOIN dc.plus_program_round r ON r.id=a.round_id WHERE a.round_id=%s AND a.member_id=%s FOR UPDATE OF a''',
      (round_id, member['id'])).fetchone()
    if not row or row['status'] == 'CANCELED':
        raise HTTPException(404, '신청 내역을 찾을 수 없습니다.')
    if row['status'] != 'APPLIED':
        raise HTTPException(409, '수료 처리된 신청은 취소할 수 없습니다.')
    if row['today'] > row['apply_end']:
        raise HTTPException(409, '모집 기간이 끝나 취소할 수 없습니다.')
    conn.execute("UPDATE dc.plus_program_apply SET status='CANCELED',canceled_at=now(),updated_at=now() WHERE id=%s", (row['id'],))
