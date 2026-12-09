"""대학일자리플러스센터(/plus) 지역청년 회원가입·로그인 — 현행 regJoin.do · regLogin.do 를 옮겼다(0037).
드림캐치 학생·교직원·기업회원 세션과 섞지 않는다. 비밀번호 해시·요청 제한은 기업회원 것을 그대로 쓴다."""
import hashlib
import re
import secrets
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from .company_members import password_hash, password_matches, same_site, throttle
from .db import connection
from .settings import settings

router = APIRouter(prefix='/plus/auth')
COOKIE = 'dc_plus_session'
EMAIL = re.compile(r'[0-9a-z._%+-]+@[0-9a-z-]+(\.[0-9a-z-]+)+')
BAD_LOGIN = '로그인에 실패하였습니다. 아이디 및 패스워드를 확인하세요'


def normalize_login_id(value: str) -> str:
    value = value.strip().lower()
    if len(value) > 200 or not EMAIL.fullmatch(value):
        raise ValueError('올바른 아이디(이메일 주소)가 아닙니다.')
    return value


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def public(row):
    return {'id': str(row['id']), 'loginId': row['login_id'], 'name': row['name'],
            'affiliation': row['affiliation'], 'isOperator': row['is_operator']}


class Registration(BaseModel):
    model_config = ConfigDict(extra='forbid')
    loginId: str = Field(max_length=200)
    password: SecretStr = Field(max_length=20)
    name: str = Field(max_length=30)
    sex: str
    birth: str = Field(max_length=8)
    phone: str = Field(max_length=11)
    affiliation: str = Field(max_length=50)
    agreeTerms: bool
    agreePrivacy: bool

    @field_validator('loginId')
    @classmethod
    def login_id(cls, value):
        return normalize_login_id(value)

    @field_validator('password')
    @classmethod
    def password_rule(cls, value):
        raw = value.get_secret_value()
        # 현행 fnJoinSave: 6자 이상, 영문·숫자·특수문자 조합.
        if len(raw) < 6 or not re.search(r'[0-9]', raw) or not re.search(r'[a-zA-Z]', raw) or not re.search(r'[^0-9a-zA-Z]', raw):
            raise ValueError('비밀번호는 6자리 이상 영문,숫자,특수문자 조합으로 입력해주세요.')
        return value

    @field_validator('name', 'affiliation')
    @classmethod
    def required(cls, value):
        value = value.strip()
        if not value:
            raise ValueError('필수 정보를 입력해 주세요.')
        return value

    @field_validator('sex')
    @classmethod
    def sex_code(cls, value):
        if value not in ('M', 'F'):
            raise ValueError('성별을 선택해주세요.')
        return value

    @field_validator('birth')
    @classmethod
    def birth_date(cls, value):
        try:
            parsed = date(int(value[:4]), int(value[4:6]), int(value[6:8])) if re.fullmatch(r'(19|20)[0-9]{6}', value) else None
        except ValueError:
            parsed = None
        if not parsed or parsed > date.today():
            raise ValueError('정확한 생년월일 8자리를 입력해주세요.')
        return value

    @field_validator('phone')
    @classmethod
    def phone_number(cls, value):
        if not re.fullmatch(r'01[016789][0-9]{7,8}', value):
            raise ValueError('정확한 핸드폰번호를 입력해주세요.')
        return value

    @field_validator('agreeTerms', 'agreePrivacy')
    @classmethod
    def agreed(cls, value):
        if not value:
            raise ValueError('필수 약관에 동의해주세요.')
        return value


class Credentials(BaseModel):
    model_config = ConfigDict(extra='forbid')
    loginId: str = Field(min_length=1, max_length=200)
    password: SecretStr = Field(min_length=1, max_length=128)


@router.get('/login-id', dependencies=[Depends(throttle)])
def login_id_available(value: str = Query(max_length=200), conn=Depends(connection, scope='function')):
    try:
        login_id = normalize_login_id(value)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    taken = conn.execute('SELECT 1 FROM dc.plus_member WHERE login_id=%s', (login_id,)).fetchone()
    return {'available': taken is None}


@router.post('/register', status_code=201, dependencies=[Depends(throttle)])
def register(body: Registration, response: Response, conn=Depends(connection, scope='function')):
    birth = date(int(body.birth[:4]), int(body.birth[4:6]), int(body.birth[6:8]))
    row = conn.execute('''INSERT INTO dc.plus_member(login_id,password_hash,name,sex_code,birth_date,phone,affiliation,
        terms_agreed_at,privacy_agreed_at) VALUES(%s,%s,%s,%s,%s,%s,%s,now(),now())
        ON CONFLICT(login_id) DO NOTHING RETURNING id''',
        (body.loginId, password_hash(body.password.get_secret_value()), body.name, body.sex, birth,
         body.phone, body.affiliation)).fetchone()
    if not row:
        raise HTTPException(409, '이미 존재하는 아이디(이메일 주소)입니다.')
    response.headers['Cache-Control'] = 'no-store'
    return {'message': '가입신청이 완료되었습니다.'}


@router.post('/login', dependencies=[Depends(throttle)])
def login(body: Credentials, request: Request, response: Response, conn=Depends(connection, scope='function')):
    member = conn.execute('SELECT * FROM dc.plus_member WHERE login_id=%s', (body.loginId.strip().lower(),)).fetchone()
    stored = member['password_hash'] if member else None
    # 없는 아이디·이관 계정(legacy:·NULL)도 해시 한 번은 계산해 응답 시간으로 존재 여부가 드러나지 않게 한다.
    usable = stored if stored and stored.startswith('scrypt-v1:') else None
    if not password_matches(body.password.get_secret_value(), usable) or not usable or member['status'] != 'ACTIVE':
        raise HTTPException(401, BAD_LOGIN)
    conn.execute('DELETE FROM dc.plus_login_session WHERE expires_at<=now() OR member_id=%s', (member['id'],))
    token = secrets.token_urlsafe(32)
    conn.execute('INSERT INTO dc.plus_login_session(token_hash,member_id) VALUES(%s,%s)', (token_hash(token), member['id']))
    response.set_cookie(COOKIE, token, max_age=28800, httponly=True, samesite='strict', path='/api/v1',
                        secure=settings.environment != 'development' or request.url.scheme == 'https')
    response.headers['Cache-Control'] = 'no-store'
    return public(member)


def plus_member(request: Request, conn=Depends(connection, scope='function')):
    token = request.cookies.get(COOKIE, '')
    member = conn.execute('''SELECT m.* FROM dc.plus_login_session s JOIN dc.plus_member m ON m.id=s.member_id
      WHERE s.token_hash=%s AND s.expires_at>now() AND m.status='ACTIVE' ''', (token_hash(token),)).fetchone() if token else None
    if not member:
        raise HTTPException(401, '로그인이 필요합니다.')
    return member


def plus_member_optional(request: Request, conn=Depends(connection, scope='function')):
    """공개 API 에서 작성자·운영자 예외 판정용. 쿠키가 없거나 만료면 None 이다(401 이 아니다)."""
    token = request.cookies.get(COOKIE, '')
    return conn.execute('''SELECT m.* FROM dc.plus_login_session s JOIN dc.plus_member m ON m.id=s.member_id
      WHERE s.token_hash=%s AND s.expires_at>now() AND m.status='ACTIVE' ''', (token_hash(token),)).fetchone() if token else None


def require_operator(member=Depends(plus_member, scope='function')):
    # 요청마다 DB 에서 다시 읽은 행이므로 운영자 해제는 즉시 반영된다.
    if not member['is_operator']:
        raise HTTPException(403, '운영자 권한이 필요합니다.')
    return member


@router.get('/me')
def me(response: Response, member=Depends(plus_member, scope='function')):
    response.headers['Cache-Control'] = 'no-store'
    return public(member)


@router.post('/logout', status_code=204, dependencies=[Depends(same_site)])
def logout(request: Request, response: Response, conn=Depends(connection, scope='function')):
    conn.execute('DELETE FROM dc.plus_login_session WHERE token_hash=%s', (token_hash(request.cookies.get(COOKIE, '')),))
    response.delete_cookie(COOKIE, path='/api/v1')
