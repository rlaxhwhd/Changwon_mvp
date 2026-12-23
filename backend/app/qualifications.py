"""Private qualification submissions. Each resubmission keeps its own evidence."""
from datetime import date, datetime
from io import BytesIO
from typing import Literal
from urllib.parse import unquote
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from PIL import Image
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pypdf import PdfReader

from .administration import administrator
from .auth import principal
from .db import connection
from .files import read_body, store, claim, stream, location, extension
from .upload_security import SCRIPT

router = APIRouter(prefix='/qualifications')
db = Depends(connection, scope='function')
admin = Depends(administrator, scope='function')
identity = Depends(principal, scope='function')
Kind = Literal['CERTIFICATE', 'LANGUAGE']


def student(user=identity):
    if user['kind'] != 'STUDENT':
        raise HTTPException(403, '학생만 신청할 수 있습니다.')
    return user['intg_uid']


class Fields(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    kind: Kind
    label: str = Field(min_length=2, max_length=200)
    issuer: str = Field(default='', max_length=150)


class Submission(Fields):
    acquired: date
    expires: date | None = None
    serial: str = Field(default='', max_length=100)
    score: str = Field(default='', max_length=32)
    # 학생이 고른 파일의 원래 이름 — 저장 이름은 서버가 proof.<실제 형식> 으로 다시 붙이고,
    # 이 값은 스크립트 이름·확장자 위장 판정에만 쓴다.
    name: str = Field(default='', max_length=300)


class Catalog(Fields):
    id: str | None = None
    version: int = 0
    tier: Literal['1군','2군'] | None = None
    source_type: str = ''
    source_row: int | None = None
    grades: list[str] = Field(default_factory=list, max_length=60)
    months: int | None = Field(default=None, ge=1, le=600)
    active: bool = True


class Decision(BaseModel):
    action: Literal['APPROVED','REJECTED','REVOKED']
    reason: str = Field(default='', max_length=500)
    catalog: Catalog | None = None


def lookup(conn, kind, label):
    return conn.execute(r"""SELECT * FROM dc.qualification WHERE kind=%s AND
      lower(regexp_replace(label,'\s','','g'))=lower(regexp_replace(%s,'\s','','g'))""",
      (kind,label)).fetchone()


def save_catalog(conn, c):
    if c.kind == 'CERTIFICATE' and (not c.tier or not c.issuer):
        raise HTTPException(422,'발급기관과 등급을 지정하세요.')
    if c.id:
        source = conn.execute('''SELECT s.tier FROM dc.qualification q
          JOIN dc.qualification_source s ON s.row_no=q.source_row WHERE q.id=%s''',(c.id,)).fetchone()
        if source and c.tier != source['tier']:
            raise HTTPException(422,'원본 자격증 목록의 군 분류는 변경할 수 없습니다.')
    grades = [s.strip().upper() for s in c.grades]
    if len(set(grades)) != len(grades) or any(not g or len(g)>32 for g in grades):
        raise HTTPException(422,'중복되거나 잘못된 등급입니다.')
    args = (c.issuer,c.tier,grades,c.months,c.active)
    try:
        if c.id:
            row = conn.execute("""UPDATE dc.qualification SET issuer=%s,tier=%s,grades=%s,months=%s,
              active=%s,version=version+1 WHERE id=%s AND kind=%s AND label=%s AND version=%s RETURNING *""",
              (*args,c.id,c.kind,c.label,c.version)).fetchone()
            if not row:
                raise HTTPException(409,'목록이 변경되었습니다. 새로고침하세요.')
            return row
        return conn.execute("""INSERT INTO dc.qualification(issuer,tier,grades,months,active,id,kind,label)
          VALUES(%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",(*args,str(uuid4()),c.kind,c.label)).fetchone()
    except UniqueViolation:
        raise HTTPException(409,'이미 등록된 명칭입니다. 기존 항목을 선택하세요.')


@router.post('/admin/catalog')
def catalog_write(body: Catalog, user=admin, conn=db):
    return save_catalog(conn,body)


SELECT = """SELECT r.id,r.kind,r.label,r.issuer,r.serial,r.score,r.acquired,r.expires,r.status,
 r.reason,r.submitted,r.reviewed,r.qualification_id,q.label AS canonical,q.tier"""
CATALOG_COLUMNS = 'id,kind,label,issuer,tier,grades,months,active,version,source_type,source_row'


@router.get('')
def mine(uid=Depends(student), conn=db):
    return dict(catalog=conn.execute(f'SELECT {CATALOG_COLUMNS} FROM dc.qualification WHERE active ORDER BY label').fetchall(),
        rows=conn.execute(SELECT+""" FROM dc.qualification_request r LEFT JOIN dc.qualification q
          ON q.id=r.qualification_id WHERE r.student_uid=%s ORDER BY r.submitted DESC""",(uid,)).fetchall())


@router.get('/admin')
def queue(status: Literal['PENDING','APPROVED','REJECTED','REVOKED']='PENDING',
          page: int=1, user=admin, conn=db):
    return dict(catalog=conn.execute(f'SELECT {CATALOG_COLUMNS} FROM dc.qualification ORDER BY label').fetchall(),
        counts=conn.execute("""SELECT status,count(*) AS n,count(*) FILTER(WHERE
          (submitted AT TIME ZONE 'Asia/Seoul')::date=(now() AT TIME ZONE 'Asia/Seoul')::date) AS today
          FROM dc.qualification_request GROUP BY status""").fetchall(),
        rows=conn.execute(SELECT+""",p.name,s.student_no,s.major_label FROM dc.qualification_request r
          JOIN dc.student s ON s.intg_uid=r.student_uid JOIN dc.person p USING(intg_uid)
          LEFT JOIN dc.qualification q ON q.id=r.qualification_id WHERE r.status=%s
          ORDER BY r.submitted DESC,r.id LIMIT 25 OFFSET %s""",(status,max(0,page-1)*25)).fetchall())


def validate_file(data):
    try:
        if data.startswith(b'%PDF-'):
            pdf = PdfReader(BytesIO(data),strict=True)
            if not pdf.is_encrypted and len(pdf.pages):
                return 'application/pdf'
        else:
            with Image.open(BytesIO(data),formats=['PNG','JPEG']) as img:
                if img.width*img.height <= 24000000:
                    mime = Image.MIME[img.format]
                    img.verify()
                    return mime
    except Exception:
        pass
    raise HTTPException(422,'열 수 있는 PDF, JPG, PNG 파일을 제출하세요.')


EXTENSIONS = {'application/pdf': {'pdf'}, 'image/png': {'png'}, 'image/jpeg': {'jpg', 'jpeg'}}


def check_declared(mime, name, declared):
    """다른 업로드(files.store)처럼 이름과 선언 MIME 도 본다 — 실제 바이트 형식과 하나라도 다르면 거절한다.
    `shell.php.png`·`a.pdf` 로 이름 붙인 PNG·image/png 로 선언한 PDF 같은 위장을 막는다."""
    if name and (SCRIPT.search(name) or extension(name) not in EXTENSIONS[mime]):
        raise HTTPException(422,'파일 이름의 확장자와 실제 형식이 다르거나 허용되지 않는 파일입니다. PDF, JPG, PNG 파일을 제출하세요.')
    declared = declared.split(';')[0].strip().lower()
    if declared not in ('', 'application/octet-stream', mime):
        raise HTTPException(422,'파일 형식(MIME)이 실제 내용과 다릅니다. PDF, JPG, PNG 파일을 제출하세요.')


def record(conn, rid, user_id, status, reason=''):
    conn.execute('INSERT INTO dc.qualification_event(request_id,actor,status,reason) VALUES(%s,%s,%s,%s)',
                 (rid,user_id,status,reason))


def submit(conn,uid,b,data,declared=''):
    mime = validate_file(data)
    check_declared(mime,b.name,declared)
    q = lookup(conn,b.kind,b.label)
    if q and not q['active']:
        raise HTTPException(422,'사용이 중지된 항목입니다.')
    if b.acquired > datetime.now(ZoneInfo('Asia/Seoul')).date() or b.expires and b.expires<b.acquired:
        raise HTTPException(422,'취득일 또는 유효기간을 확인하세요.')
    if b.kind=='LANGUAGE' and not b.score or b.kind=='CERTIFICATE' and not b.issuer:
        raise HTTPException(422,'발급기관 또는 어학 성적을 입력하세요.')
    if q and conn.execute("""SELECT 1 FROM dc.verified_award WHERE student_uid=%s AND qualification_id=%s
        AND (%s='CERTIFICATE' OR acquired=%s)""",(uid,q['id'],b.kind,b.acquired)).fetchone():
        raise HTTPException(409,'이미 인증된 항목입니다.')
    rid=uuid4()
    owner={'intg_uid':uid}
    ext={'application/pdf':'pdf','image/png':'png','image/jpeg':'jpg'}[mime]
    f=store(conn,owner,'QUALIFICATION_PROOF','proof.'+ext,data)
    try:
        claim(conn,owner,f['id'],'QUALIFICATION',str(rid),'QUALIFICATION_PROOF')
        conn.execute("""INSERT INTO dc.qualification_request(id,student_uid,kind,label,qualification_id,
          issuer,serial,score,acquired,expires,file_id) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
          (rid,uid,b.kind,b.label,q and q['id'],b.issuer,b.serial,b.score.upper(),b.acquired,
           b.expires if b.kind=='LANGUAGE' else None,f['id']))
        record(conn,rid,uid,'PENDING')
    except UniqueViolation:
        location(f['id']).unlink(missing_ok=True)
        raise HTTPException(409,'이미 심사 중인 항목입니다.')
    except Exception:
        location(f['id']).unlink(missing_ok=True)
        raise
    return {'id':rid}


@router.post('')
async def upload(request: Request, x_qualification: str=Header(), uid=Depends(student), conn=db):
    try:
        b=Submission.model_validate_json(unquote(x_qualification))
    except ValidationError:
        raise HTTPException(422,'명칭, 취득일, 입력 길이를 확인하세요.')
    data=await read_body(request)
    if len(data)>5242880:
        raise HTTPException(413,'5 MB 이하의 파일을 선택하세요.')
    return await run_in_threadpool(submit,conn,uid,b,data,request.headers.get('content-type',''))


def evidence(conn,rid,uid=None):
    row=conn.execute("""SELECT e.* FROM dc.file_object e JOIN dc.qualification_request r ON r.file_id=e.id
        AND e.owner_kind='QUALIFICATION' AND e.owner_id=r.id::text AND e.uploaded_by=r.student_uid
        AND e.slot='QUALIFICATION_PROOF' AND e.state='READY' WHERE r.id=%s AND (%s::text IS NULL OR r.student_uid=%s)""",
        (rid,uid,uid)).fetchone()
    if not row:
        raise HTTPException(404,'증빙을 찾을 수 없습니다.')
    return stream(row)


@router.get('/{rid}/proof')
def own_file(rid: UUID,uid=Depends(student),conn=db):
    return evidence(conn,rid,uid)


@router.get('/admin/{rid}/proof')
def admin_file(rid: UUID,user=admin,conn=db):
    return evidence(conn,rid)


@router.post('/admin/{rid}')
def review(rid: UUID,b: Decision,user=admin,conn=db):
    r=conn.execute('SELECT * FROM dc.qualification_request WHERE id=%s FOR UPDATE',(rid,)).fetchone()
    if not r or r['status']!=('APPROVED' if b.action=='REVOKED' else 'PENDING'):
        raise HTTPException(409,'처리 상태가 변경되었습니다. 새로고침하세요.')
    qid=r['qualification_id']
    months=None
    if b.action=='APPROVED':
        c=b.catalog
        if not c or c.kind!=r['kind'] or not c.active:
            raise HTTPException(422,'사용할 기준정보를 선택하세요.')
        q=save_catalog(conn,c)
        qid=q['id']
        if q['kind']=='LANGUAGE':
            months=q['months']
            import re
            if not (r['score'] in q['grades'] if q['grades'] else re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',r['score'])):
                raise HTTPException(422,'성적이 시험의 점수·등급 기준과 다릅니다.')
        if conn.execute("""SELECT 1 FROM dc.verified_award WHERE student_uid=%s AND qualification_id=%s
           AND (%s='CERTIFICATE' OR acquired=%s)""",(r['student_uid'],qid,r['kind'],r['acquired'])).fetchone():
            raise HTTPException(409,'이미 인증된 항목입니다.')
    elif not b.reason.strip():
        raise HTTPException(422,'사유를 입력하세요.')
    try:
        conn.execute("""UPDATE dc.qualification_request SET status=%s,reason=%s,qualification_id=%s,
          reviewed=now(),expires=least(expires,(acquired+make_interval(months=>%s::int))::date)
          WHERE id=%s""",(b.action,b.reason.strip(),qid,months,rid))
    except UniqueViolation:
        raise HTTPException(409,'이미 인증된 항목입니다.')
    record(conn,rid,user['intg_uid'],b.action,b.reason.strip())
    return {'status':b.action}
