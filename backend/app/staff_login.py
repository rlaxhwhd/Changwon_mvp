"""Temporary, pre-SSO staff login by employee number (2026-12-02 user decision, handoff 0030).

Development only, like the student login: employee number + the shared password '!'.
It resolves the staff alias the admin SPA already uses as its identity (X-Dc-Identity) —
no staff session is created. After login the server signs the staff member into DeepResume as a
consultant (consultant_id = employee number, sign-up on first use — Deep_API v8); nothing from Deep is stored here.
"""
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field, SecretStr

from . import deep, staff_identity
from .auth import validate_development_token
from .company_members import throttle
from .db import pool
from .settings import settings

router = APIRouter()
FAILED = '사번 또는 비밀번호가 올바르지 않습니다.'
NO_ROLE = '드림캐치 사용 권한이 없습니다. 사용이 필요하면 관리자에게 권한을 신청해 주세요.'


class Login(BaseModel):
    empNo: str = Field(min_length=1, max_length=20)
    password: SecretStr


@router.post('/auth/staff/login', dependencies=[Depends(throttle)])
def login(body: Login, request: Request, x_dc_token: str = Header(default='')):
    validate_development_token(x_dc_token)
    if settings.environment != 'development':
        raise HTTPException(403, 'SSO 전 임시 사번 로그인은 개발 환경에서만 사용합니다.')
    if not secrets.compare_digest(body.password.get_secret_value().encode(), b'!'):
        raise HTTPException(401, FAILED)
    emp_no = body.empNo.strip()
    # 커넥션은 조회 동안만 쥔다 — 아래 Deep HTTP 동안 풀 커넥션을 붙잡지 않는다.
    with pool.connection() as conn:
        # 데모·고정 계정이 먼저다(프로필 전환 유지). 없으면 학사 재직 교직원으로 들인다(228).
        if not conn.execute('''SELECT 1 FROM dc.staff s JOIN dc.person p USING(intg_uid)
            WHERE s.profile->>'empNo'=%s AND p.source<>'academic' ''', (emp_no,)).fetchone():
            academic = staff_identity.academic_staff(conn, emp_no=emp_no)
            if not academic:
                raise HTTPException(401, FAILED)
            if staff_identity.sync(conn, academic) == staff_identity.NO_ROLE:
                raise HTTPException(403, NO_ROLE)
        row = conn.execute('''SELECT p.alias,p.name,p.intg_uid,p.kind,s.role_code FROM dc.staff s
          JOIN dc.person p USING(intg_uid) WHERE s.profile->>'empNo'=%s''', (emp_no,)).fetchone()
    if not row:
        raise HTTPException(401, FAILED)
    return {'id': row['alias'], 'name': row['name'], 'role': row['role_code'], 'deep': deep_signin(row)}


def deep_signin(user):
    """Deep 컨설턴트 로그인(미가입이면 가입, consultant_id=사번 — Deep_API v8). 실패해도 우리 로그인은 막지 않는다."""
    if not deep.enabled():
        return {'ok': False, 'message': 'DeepResume 연동이 설정되지 않았습니다.'}
    try:
        deep.consultant_token_for(user['intg_uid'])
    except deep.DeepError as error:
        return {'ok': False, 'message': error.message}
    return {'ok': True, 'message': 'DeepResume 컨설턴트 계정에 연결했습니다.'}
