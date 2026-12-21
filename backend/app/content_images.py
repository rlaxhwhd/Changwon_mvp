"""공고 이미지(비교과 썸네일·본문, 채용공고 본문) — base64 대신 파일로 둔다(215).

예전에는 이미지를 data URL 로 HTML·컬럼 안에 통째로 넣었다. 비교과 목록 응답 하나가 800KB 를 넘었다.
이제 바이트는 업로드 파일과 같은 볼륨(files.location)에, 메타는 dc.file_object 에 두고
본문·썸네일에는 /api/v1/images/{id} 주소만 남긴다.

주소는 인증 없이 열린다. 본문 HTML 의 <img> 는 교직원 인증 헤더(X-DC-Identity)를 붙일 수 없기 때문이다.
대신 id 가 서버가 만든 128비트 난수라 주소를 아는 사람만 본다(공고에 붙는 포스터라 민감 정보가 아니다).
열리는 것은 이 두 슬롯의 이미지뿐이다 — 이력서·첨부는 슬롯 조건에서 걸러진다(Astra 215).
바이트는 업로드 때 Pillow 로 다시 그린 것이라 스크립트가 남지 않는다.

⚠ 이제 볼륨이 공고 내용의 일부다. DB 만 복구하고 볼륨을 빠뜨리면 이미지가 깨진다.

실행: python -m app.content_images backfill   # 남은 data URL 을 파일로(여러 번 돌려도 된다)
      python -m app.content_images sweep      # 어디서도 안 쓰는 이미지 논리삭제
"""
import base64
import re
import sys

from fastapi import APIRouter, Depends, HTTPException, Response

from . import files
from .db import connection

router = APIRouter()
PREFIX = '/api/v1/images/'
SLOTS = ('PROGRAM_IMAGE', 'JOB_IMAGE')
DATA_URL = re.compile(r'data:image/(png|jpeg|gif|webp);base64,([A-Za-z0-9+/=\s]+)', re.I)
REFERENCE = re.compile(re.escape(PREFIX) + r'([0-9a-f]{32})')
# 본문 하나에 새로 옮길 수 있는 이미지 수 — 장당 한도만으로는 여러 장을 밀어 넣는 요청을 막지 못한다.
MAX_IMAGES = 30


@router.get('/images/{file_id}')
def image(file_id: str, conn=Depends(connection, scope='function')):
    if not re.fullmatch(r'[0-9a-f]{32}', file_id):
        raise HTTPException(404, '이미지를 찾을 수 없습니다.')
    # 슬롯 조건이 이 엔드포인트의 권한 검사다 — 빼면 id 만으로 이력서·서류가 열린다.
    row = conn.execute("SELECT * FROM dc.file_object WHERE id=%s AND state='READY' AND slot=ANY(%s)",
                       (file_id, list(SLOTS))).fetchone()
    path = files.location(file_id) if row and row['content_type'].startswith('image/') else None
    if not path or not path.is_file():
        raise HTTPException(404, '이미지를 찾을 수 없습니다.')
    # 같은 id 의 바이트는 바뀌지 않는다 → 오래 캐시해도 된다.
    return Response(path.read_bytes(), media_type=row['content_type'],
                    headers={'Cache-Control': 'public, max-age=31536000, immutable',
                             'X-Content-Type-Options': 'nosniff', 'Content-Disposition': 'inline',
                             'Content-Security-Policy': "default-src 'none'; sandbox"})


def externalize(conn, user, text, slot: str):
    """남아 있는 data URL 이미지를 파일로 옮기고 주소로 바꾼다(옛 화면이 보낸 값·옛 행).
    clean_html·safe_image_url 로 검증한 뒤에 부른다. 같은 이미지는 한 번만 저장한다."""
    if not text or 'data:image/' not in text:
        return text
    found = {m[0] for m in DATA_URL.finditer(text)}
    if len(found) > MAX_IMAGES:
        raise HTTPException(422, f'본문 이미지는 {MAX_IMAGES}장까지 넣을 수 있습니다.')
    saved = {}

    def replace(match):
        value = match[0]
        if value not in saved:
            row = files.store(conn, user, slot, 'image.' + match[1].lower(),
                              base64.b64decode(re.sub(r'\s', '', match[2]), validate=True))
            saved[value] = PREFIX + row['id']
        return saved[value]
    return DATA_URL.sub(replace, text)


def claim(conn, user, owner_kind: str, owner_id: str, slot: str, texts):
    """저장 트랜잭션에서 부른다. 본문·썸네일이 가리키는 **내가 올린 미귀속** 이미지만 이 공고에 붙인다.
    다른 공고 것(복사)·남이 올린 것은 실패시키지 않고 그대로 둔다 — 주소는 그대로 열린다.
    저장 중에는 지우지 않는다: 동시에 다른 공고가 같은 주소를 쓰기 시작하면 판정이 엇갈린다(sweep 이 맡는다)."""
    refs = sorted({ref for text in texts if text for ref in REFERENCE.findall(text)})
    if refs:
        conn.execute('''UPDATE dc.file_object SET owner_id=%s WHERE id=ANY(%s) AND state='READY'
          AND slot=%s AND owner_kind=%s AND owner_id IS NULL AND uploaded_by=%s''',
                     (owner_id, refs, slot, owner_kind, user['intg_uid']))


def sweep():
    """어느 공고도 가리키지 않는 이미지를 논리삭제한다. 막 올리고 아직 저장 전인 것은 하루 동안 남긴다.
    바이트 정리는 다른 업로드 파일과 같은 별도 절차가 맡는다."""
    from .db import pool
    pool.open()
    with pool.connection() as conn:
        rows = conn.execute('''UPDATE dc.file_object f SET state='DELETED',deleted_at=now()
          WHERE f.state='READY' AND f.slot=ANY(%s) AND f.uploaded_at < now() - interval '1 day'
            AND NOT EXISTS (SELECT 1 FROM dc.program p WHERE p.image LIKE '%%' || f.id || '%%' OR p.detail LIKE '%%' || f.id || '%%')
            AND NOT EXISTS (SELECT 1 FROM dc.job_posting j WHERE j.content_html LIKE '%%' || f.id || '%%')
          RETURNING f.id''', (list(SLOTS),)).fetchall()
        # UPDATE rechecks owner_id after a concurrent claim releases the row lock.
        rows.extend(conn.execute('''UPDATE dc.file_object SET state='DELETED',deleted_at=now()
          WHERE state='READY' AND slot='POPUP_IMAGE' AND owner_kind='MAIN_POPUP'
            AND owner_id IS NULL AND uploaded_at < now() - interval '1 day'
          RETURNING id''').fetchall())
    print(f'swept: {len(rows)} images')


def backfill():
    """이미 저장된 data URL 을 파일로 옮긴다. 여러 번 돌려도 된다(남은 data URL 만 바꾼다).
    버전·이력은 올리지 않는다 — 내용이 아니라 저장 방식만 바뀐다. 이력·멱등 테이블의 옛 스냅샷은 그대로 둔다.
    행을 FOR UPDATE 로 잡은 채 바꿔서 동시에 저장한 내용을 덮지 않는다."""
    from .db import pool
    pool.open()
    moved = 0
    targets = (('dc.program', 'PROGRAM', 'PROGRAM_IMAGE', ('image', 'detail')),
               ('dc.job_posting', 'JOB_POSTING', 'JOB_IMAGE', ('content_html',)))
    for table, owner_kind, slot, columns in targets:
        where = ' OR '.join(f"{c} LIKE '%%data:image/%%'" for c in columns)
        with pool.connection() as conn:
            ids = [r['id'] for r in conn.execute(f'SELECT id FROM {table} WHERE {where} ORDER BY id').fetchall()]
        for owner_id in ids:
            with pool.connection() as conn:   # 행마다 한 트랜잭션 — 하나가 실패해도 앞의 것은 남는다.
                row = conn.execute(f'''SELECT t.id,{",".join("t." + c for c in columns)},
                  (SELECT p.intg_uid FROM dc.person p WHERE p.intg_uid IN (t.updated_by,t.created_by)
                   ORDER BY p.intg_uid=t.updated_by DESC LIMIT 1) AS uploader
                  FROM {table} t WHERE t.id=%s FOR UPDATE OF t''', (owner_id,)).fetchone()
                if not row['uploader']:
                    print(f'{table} {owner_id}: skipped (작성자가 dc.person 에 없음)')
                    continue
                user = {'intg_uid': row['uploader']}
                values = [externalize(conn, user, row[c], slot) for c in columns]
                conn.execute(f'UPDATE {table} SET {",".join(c + "=%s" for c in columns)} WHERE id=%s', (*values, owner_id))
                claim(conn, user, owner_kind, owner_id, slot, values)
                moved += 1
                print(f'{table} {owner_id}: {sum(len(row[c] or "") for c in columns)} -> {sum(len(v or "") for v in values)} chars')
    print(f'done: {moved} rows')


if __name__ == '__main__':
    command = sys.argv[1] if len(sys.argv) > 1 else ''
    if command not in ('backfill', 'sweep'):
        sys.exit('usage: python -m app.content_images backfill|sweep')
    backfill() if command == 'backfill' else sweep()
