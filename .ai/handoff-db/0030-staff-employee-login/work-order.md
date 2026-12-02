# 0030 교직원 사번 로그인 + Deep 상담사 자동 가입 (팀장 작성 2026-12-02)

상태: **ASTRA_APPROVED — rev2** (2026-12-02, `architecture-review.md`). rev1(DRAFT) 대비 §3-1 SQL·§3-2 메모를 Astra 가 교정했다. 확정 SQL = `backend/migrations/190_staff_employee_login.sql`. 적용은 팀장이 한다(Astra 는 어떤 DB 에도 적용하지 않았다).

## 1. 사용자 지시 (원문 요지, 2026-12-02)

> 목적: 상담사가 외부 api를 통해 iframe으로 학생들의 자소서 및 인터뷰 영상을 보고 컨설팅 기록을 남길 수 있는 기능. 단 이 컨설팅 기록은 우리쪽에 저장하지 않는다.
> 현상황: 사번을 통해 api전달해서 자동 회원가입처리되고 컨설턴트 권한을 받은 상태가 되어야 하는데 지금 사번을 통해 상담사들이 로그인을 하지 않는 상황이야.
> 그래서 임시로 박서준, 김진로에게 사번 98123, 98231 2개의 사번을 부여하고 사번을 통해 로그인 하는 기능을 붙여줘. DB작업이 필요하다면 astra승인과 더불어해.

사용자 확정(같은 날 질문 답변):
- 박서준 = **98123**, 김진로 = **98231** (박서준의 기존 `empNo` 63044 는 98123 으로 바뀐다).
- 로그인 = **사번 + 공통 비밀번호 `!`** (학생 임시 로그인 `/auth/student/login` 과 같은 방식, 개발 환경 전용). 기존 역할 버튼은 그대로 둔다.
- Deep 은 **학생용 외부 API(docs/Deep_API_v1.xlsx = v7 과 같은 문서)로 사번 가입**한다: `university_num`=사번, `school_code`=`changwon.ac.kr`. 컨설턴트 권한은 Deep 쪽에서 부여한다. 상담사용 열람 iframe API 는 문서에 없어 이번 범위가 아니다.
- 컨설팅 기록은 우리 DB에 저장하지 않는다 → Deep 연동 쪽 신규 테이블 없음.

## 2. 확인한 사실 (로컬 `dreamcatch`, 2026-12-02)

| 항목 | 값 |
|---|---|
| 사번 위치 | `dc.staff.profile->>'empNo'` (전용 컬럼 없음). 읽는 곳: `main.py` development_identities 정렬, `department_assignments.py:16` `COALESCE(s.profile->>'empNo', s.intg_uid)` |
| 박서준 | alias `career_park`, `intg_uid`=`63044`, `role_code`=career, empNo `63044` |
| 김진로 | alias `career_kim`, `intg_uid`=`local:career_kim`, role career, empNo 없음 |
| 사번 보유 행 | 39명 중 5명(70202·70201·80301·80302·63044), 중복 0 |
| 98123 · 98231 | `dc.person` alias·intg_uid 어디에도 없음 |
| 시드 | `seed_domains.py:27` 이 `empNo` 를 **intg_uid** 로 쓴다 → 시드 JSON 의 empNo 를 바꾸면 새 DB 에서 사람 키가 바뀐다. 그래서 시드는 고치지 않는다(INTG_UID 불변 원칙) |
| 교직원 신원 | 지금은 개발 토큰 + `X-Dc-Identity`(alias) 헤더. 교직원 서버 세션은 없다(`auth.principal`) |

## 3. 설계

### 3-1. migration `190_staff_employee_login.sql` (데이터 2행 + 인덱스 1)

**rev2 (Astra 교정) — 정본은 `backend/migrations/190_staff_employee_login.sql`.** 요지:

- `DO` 블록 하나로 두 행을 처리한다. 대상 행이 **없으면** NOTICE 후 건너뛰고(새 DB 는 migrate → seed 순서), 이미 목표 사번이면 건너뛰며(재실행 안전), 행은 있는데 가드(`role_code='career'` + `profile->>'name'` + **이전 사번** `63044` / 없음)가 어긋나면 **예외로 실패**한다. rev1 의 단순 UPDATE 는 서버에서 가드가 어긋나도 0행으로 조용히 통과했다.
- 인덱스 술어를 `WHERE profile ? 'empNo'` → **`WHERE profile->>'empNo' IS NOT NULL`** 로 바꿨다. `?` 술어는 로그인 조회(`profile->>'empNo' = $1`)가 함의를 증명하지 못해 인덱스를 타지 않는다(EXPLAIN 확인). 이름 `ux_dc_staff_emp_no` 유지.
- `SET LOCAL lock_timeout = '5s'` (187~189 관례). BEGIN/COMMIT·schema_migration 기록은 러너(`app/migrate.py`)가 한다.
- 이력: `admin_event` 를 쓰지 않는다(이유는 `architecture-review.md` Q3). 이전 값은 intg_uid(63044) 그대로라 손실 없이 되돌릴 수 있다.
- 사번 정본은 `dc.staff.profile->>'empNo'` 하나다. `dc.person.profile` 의 시드 스냅샷 `empNo` 는 갱신하지 않고 아무도 읽지 않는다 — 새 코드도 거기서 읽지 말 것.
- **새 DB(테스트 DB `rebuild-test-db.sh` 포함)에는 임시 사번이 없다.** 로그인 테스트는 `98123` 에 기대지 말고 고유 사번을 가진 자기 staff 행을 만든다.

### 3-2. API `POST /api/v1/auth/staff/login` (backend/app/staff_login.py 신규)

- 입력 `{empNo: str(1~20), password: SecretStr}`. 개발 토큰 검증 + `settings.environment == 'development'` 아니면 403(학생 임시 로그인과 동일).
- 비밀번호 `!` 상수 비교(compare_digest), 실패·미존재 모두 같은 401 문구.
- 조회: `SELECT p.alias, p.name, s.role_code, s.profile FROM dc.staff s JOIN dc.person p USING(intg_uid) WHERE s.profile->>'empNo' = %s` → `ux_dc_staff_emp_no` 사용. 2행 이상은 인덱스가 막는다.
- 응답 `{id: alias, name, role}` — 프런트는 기존 역할 버튼과 같은 `setActiveUser(alias)` 로 들어간다. **교직원 세션 테이블·쿠키를 새로 만들지 않는다**(신원 체계는 그대로, SSO 때 교체).
- Deep: 로그인 성공 뒤 DB 커넥션을 돌려준 다음 `deep.token_for(user)` 로 Deep 로그인(404 면 가입). `deep.identity()` 에 교직원 분기 추가 — `university_num`=empNo, `name`, `department`=profile.dept. Deep 실패는 로그인을 막지 않고 응답 `deep: {ok, message}` 로 알린다. **Deep 결과를 우리 DB에 저장하지 않는다.**
- 호출 제한: 기존 학생 로그인과 같은 수준(throttle 의존성이 있으면 재사용).
- (rev2) 조회 WHERE 는 인덱스 식과 같은 `s.profile->>'empNo' = %s` 를 그대로 쓴다(식을 바꾸면 인덱스를 못 탄다). `LIMIT`·`role_code` 필터는 필요 없다 — 유일성은 인덱스가 보장한다.
- (rev2) 계약 테스트: ① 맞는 사번+`!` → 200 `{id,name,role,deep:{ok,message}}` ② 틀린 비밀번호·없는 사번 → 같은 401 문구 ③ 비개발 환경 → 403 ④ 같은 사번을 두 staff 행에 넣으면 23505(인덱스) ⑤ Deep 비활성/실패여도 200 + `deep.ok=false`. 테스트 행은 uuid 접미 사번으로 직접 만든다.

### 3-3. 화면

`/admin/login` 역할 카드 위(또는 아래)에 사번·비밀번호 입력 폼. 실패 문구 표시, 성공 시 `setActiveUser(alias)`. Deep 결과는 로그인 뒤 안내로만.

## 4. Astra 에게 묻는 것

1. 사번을 `profile` JSON 에 두고 식 기반 부분 unique 인덱스로 막는 것이 맞는가, 아니면 컬럼(`employee_no`)으로 올려야 하는가(읽는 곳 2곳뿐).
2. 데이터 UPDATE 의 `WHERE intg_uid AND name` 가드가 서버 DB 에서도 안전한가(서버 DB 의 두 행 키가 같다는 가정).
3. 프로필 수정 이력이 필요한가(현재 `version` 증가만).
4. 그 밖에 트래픽·권한 관점에서 빠진 것.
