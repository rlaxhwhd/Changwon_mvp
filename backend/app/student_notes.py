"""학생 특이사항 메모(206) — 벌점과 별개인 교직원 전용 메모.

열람·작성: 그 학생을 볼 수 있는 교직원(auth.student_access). 학생에게는 어떤 경로로도 내보내지 않는다.
수정·삭제: 상담사(career·psych) 누구나(2026-12-15 사용자 확정). 삭제는 deleted_at 만 채우고 모든 변경은 event 에 쌓는다.
"""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from .auth import is_counselor, principal, require_staff, student_access
from .db import connection

router = APIRouter(prefix='/student-notes')

SourceCode = Literal['COUNSEL_SESSION', 'COUNSEL_JOURNAL', 'PROGRAM_APPLICANT', 'PROGRAM_SELECTED']

SELECT = '''SELECT n.id,p.alias AS "studentId",n.body,n.source_code AS "sourceCode",n.source_ref AS "sourceRef",
  n.source_label AS "sourceLabel",n.version,n.created_at AS "createdAt",c.name AS "createdByName",
  n.updated_at AS "updatedAt",u.name AS "updatedByName"
  FROM dc.student_note n JOIN dc.person p ON p.intg_uid=n.student_uid
  JOIN dc.person c ON c.intg_uid=n.created_by JOIN dc.person u ON u.intg_uid=n.updated_by'''


def staff_student(conn, user, identity: str):
    require_staff(user)
    return student_access(conn, user, identity)


def note_for_change(conn, user, note_id: int, expected_version: int):
    """수정·삭제 공통 — 상담사만, 살아 있는 메모만, 버전이 맞을 때만."""
    require_staff(user)
    if not is_counselor(user):
        raise HTTPException(403, '메모 수정·삭제는 상담사만 할 수 있습니다.')
    row = conn.execute('SELECT * FROM dc.student_note WHERE id=%s AND deleted_at IS NULL FOR UPDATE', (note_id,)).fetchone()
    if not row:
        raise HTTPException(404, '메모를 찾을 수 없습니다.')
    if row['version'] != expected_version:
        raise HTTPException(409, '다른 사용자가 메모를 수정했습니다. 새로 조회한 뒤 다시 시도해 주세요.')
    return row


@router.get('')
def listing(studentId: str = Query(min_length=1, max_length=100),
            user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    student = staff_student(conn, user, studentId)
    items = conn.execute(SELECT+' WHERE n.student_uid=%s AND n.deleted_at IS NULL ORDER BY n.created_at DESC,n.id DESC',
                         (student['intg_uid'],)).fetchall()
    return dict(items=items, canEdit=is_counselor(user))


class SummaryQuery(BaseModel):
    model_config = ConfigDict(extra='forbid')
    studentIds: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(max_length=2000)


@router.post('/summary')
def summary(body: SummaryQuery, user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    """목록 화면의 메모 표시 — 메모가 있는 학생만 {studentId: 건수} 로 돌려준다(한 번의 호출).
    상담사가 아닌 교직원은 열람 범위(auth.staff_may_read 와 같은 규칙) 밖 학생을 빼고 센다."""
    require_staff(user)
    if not body.studentIds:
        return dict(counts={})
    scope, values = '', [list(set(body.studentIds))]
    if not is_counselor(user):
        scope = '''AND (EXISTS(SELECT 1 FROM dc.staff_student_scope g WHERE g.staff_uid=%s AND g.student_uid=n.student_uid)
          OR EXISTS(SELECT 1 FROM dc.counsel_request r WHERE r.counselor_uid=%s AND r.student_uid=n.student_uid))'''
        values += [user['intg_uid'], user['intg_uid']]
    rows = conn.execute(f'''SELECT p.alias AS "studentId",count(*)::int AS n FROM dc.student_note n
      JOIN dc.person p ON p.intg_uid=n.student_uid
      WHERE p.alias=ANY(%s) AND n.deleted_at IS NULL {scope} GROUP BY p.alias''', values).fetchall()
    return dict(counts={r['studentId']: r['n'] for r in rows})


class NoteCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    studentId: str = Field(min_length=1, max_length=100)
    body: str = Field(min_length=1, max_length=2000)
    sourceCode: SourceCode
    sourceRef: str | None = Field(default=None, max_length=100)
    sourceLabel: str | None = Field(default=None, max_length=300)


@router.post('', status_code=201)
def create(body: NoteCreate, user=Depends(principal, scope='function'), conn=Depends(connection, scope='function')):
    student = staff_student(conn, user, body.studentId)
    row = conn.execute('''INSERT INTO dc.student_note(student_uid,body,source_code,source_ref,source_label,created_by,updated_by)
      VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id,version''',
      (student['intg_uid'], body.body, body.sourceCode, body.sourceRef or None, body.sourceLabel or None,
       user['intg_uid'], user['intg_uid'])).fetchone()
    conn.execute('INSERT INTO dc.student_note_event(note_id,kind,body,version,actor_uid) VALUES (%s,%s,%s,%s,%s)',
                 (row['id'], 'CREATE', body.body, row['version'], user['intg_uid']))
    return conn.execute(SELECT+' WHERE n.id=%s', (row['id'],)).fetchone()


class NoteUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    body: str = Field(min_length=1, max_length=2000)
    expectedVersion: int = Field(ge=1)


@router.patch('/{note_id}')
def update(note_id: int, body: NoteUpdate, user=Depends(principal, scope='function'),
           conn=Depends(connection, scope='function')):
    note_for_change(conn, user, note_id, body.expectedVersion)
    row = conn.execute('''UPDATE dc.student_note SET body=%s,version=version+1,updated_by=%s,updated_at=now()
      WHERE id=%s RETURNING version''', (body.body, user['intg_uid'], note_id)).fetchone()
    conn.execute('INSERT INTO dc.student_note_event(note_id,kind,body,version,actor_uid) VALUES (%s,%s,%s,%s,%s)',
                 (note_id, 'UPDATE', body.body, row['version'], user['intg_uid']))
    return conn.execute(SELECT+' WHERE n.id=%s', (note_id,)).fetchone()


@router.delete('/{note_id}', status_code=204)
def delete(note_id: int, expectedVersion: int = Query(ge=1), user=Depends(principal, scope='function'),
           conn=Depends(connection, scope='function')):
    before = note_for_change(conn, user, note_id, expectedVersion)
    row = conn.execute('''UPDATE dc.student_note SET deleted_at=now(),version=version+1,updated_by=%s,updated_at=now()
      WHERE id=%s RETURNING version''', (user['intg_uid'], note_id)).fetchone()
    conn.execute('INSERT INTO dc.student_note_event(note_id,kind,body,version,actor_uid) VALUES (%s,%s,%s,%s,%s)',
                 (note_id, 'DELETE', before['body'], row['version'], user['intg_uid']))
