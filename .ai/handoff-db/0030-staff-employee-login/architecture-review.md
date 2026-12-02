# 0030 교직원 임시 사번 로그인 — Astra 설계 리뷰

- 판정: **ASTRA_APPROVED**
- 승인 revision: `work-order.md` **rev2** (rev1 DRAFT 를 Astra 가 교정)
- 확정 SQL: `backend/migrations/190_staff_employee_login.sql`
- 리뷰일: 2026-12-02. 어떤 DB 에도 적용하지 않았다. 로컬 `dreamcatch` 에서는 읽기 조회·EXPLAIN·`BEGIN … ROLLBACK` 실험만 했고, 실험 뒤 두 행(version 1, empNo 63044 / 없음)과 인덱스 부재를 다시 확인했다.
- `DB_SCHEMA.md` 변경 없음(새 테이블·컬럼 없음, 인덱스 1개).

## 1. §4 질문 답

### Q1. 사번을 profile JSON 에 둘지, 컬럼으로 올릴지 → **JSON 유지 + 식 부분 unique 인덱스**

- 읽는 곳은 3곳(`main.py` 개발 신원 목록, `department_assignments.py` 후보 표시, 새 `staff_login.py`·`deep.staff_identity`)이고, 39행 테이블이다. 컬럼으로 올리면 시드 JSON(체크섬 잠금 — `app.seed` 가 변경을 거부)·`seed_domains` 투영·프로필 저장 경로를 같이 바꿔야 하는데, 값 자체가 **SSO 전 임시**다.
- SSO 이후 교직원 사번의 정본은 학사 미러 `academic.dc_v_usr_inf.emp_no`(로컬 8,018행) → `intg_uid` 다. 그때 이 profile 키와 인덱스는 은퇴 대상이지 승격 대상이 아니다. 지금 컬럼을 만들면 임시값을 위한 영구 스키마가 된다.
- 쓰기 경로 점검: `counsel_operations.save_profile`·`staff.save_professor_profile` 은 `profile || patch` 지만 patch 는 화이트리스트 필드뿐이라 empNo 를 쓰지 못한다 → 사용자가 사번을 바꾸거나 인덱스 충돌(23505)로 500 이 날 경로가 없다. 시드 `insert` 는 `ON CONFLICT DO NOTHING`(중재자 없음)이고 fixture 사번은 intg_uid 이기도 해서 서로 유일하다.
- **교정:** 술어 `WHERE profile ? 'empNo'` 는 로그인 조회 `WHERE s.profile->>'empNo' = $1` 에서 플래너가 함의를 증명하지 못해 **인덱스를 쓰지 않는다**(EXPLAIN: `staff_pkey` 전체 스캔 + Filter). `WHERE profile->>'empNo' IS NOT NULL` 로 바꾸면 `=`(strict)가 IS NOT NULL 을 함의해 `Index Scan using ux_…` 로 바뀐다(EXPLAIN 확인). JSON `null` 값도 자연히 제외된다.

### Q2. `WHERE intg_uid AND name` 가드가 서버 DB 에서 안전한가 → **rev1 은 조용히 실패할 수 있어 교정**

- rev1 은 가드가 어긋나면 UPDATE 0행으로 **성공 처리**된다. 서버에서 이름·사번이 다르면 마이그레이션은 기록되고 로그인만 안 되는, 늦게 발견되는 실패가 된다. 반대로 새 DB(`compose.yaml`·`rebuild-test-db.sh` 모두 migrate → seed 순서)에서는 0행이 정상이어야 한다.
- **교정:** `DO` 블록에서 세 경우를 가른다.
  1. 대상 `intg_uid` 행 없음 → NOTICE 후 건너뜀(새 DB).
  2. 이미 목표 사번 → 건너뜀, version 증가 없음(재실행·수동 선적용 안전).
  3. 행은 있음 → `role_code='career'` + `profile->>'name'` + **이전 사번**(`63044` / 키 없음) 가드로 정확히 1행 갱신. 아니면 **EXCEPTION** — 러너가 한 트랜잭션이라 190 전체가 롤백되고 기록도 남지 않는다.
- 이전 사번까지 가드에 넣은 이유: 누군가 이미 다른 사번을 넣어 둔 행을 덮어쓰지 않기 위해서다.
- 충돌 확인: 98123·98231 은 로컬의 `dc.person`(alias·intg_uid), `dc.student`, `dc.student_login_source`, `academic.dc_v_usr_inf`(intg_uid·emp_no) 어디에도 없다. 서버 미러는 같은 원천이라 같다고 보되, 인덱스 생성이 중복을 최종 차단한다.

### Q3. 프로필 수정 이력이 필요한가 → **추가 이력 없음**

- `dc.admin_event` 는 `changed_by` 가 `dc.person` FK 이고, 마이그레이션이 admin_event 를 쓴 전례가 없으며 시스템 행위자 person 도 없다. 이 두 행만을 위해 시스템 person 을 만드는 것은 범위 밖이다.
- 변경 근거는 사용자 지시 → 이 폴더 → 마이그레이션 파일 + `dc.schema_migration` 체크섬으로 이미 불변 기록된다. 박서준의 이전 사번은 `intg_uid`(63044) 그대로라 되돌릴 때 정보 손실이 없다.
- `version = version + 1` 은 유지한다 — 열려 있던 상담사 프로필 편집 폼이 낡은 version 으로 저장하면 409 가 난다(정상).

### Q4. 트래픽·권한 관점 추가 사항

- **트래픽:** 개발 환경 전용 로그인, 요청당 인덱스 조회 1회 + throttle 쓰기 1회. 커넥션은 조회 동안만 쥐고 Deep HTTP 전에 반납한다(현 `staff_login.py` 그대로 OK).
- **인덱스 생성 잠금:** 러너가 트랜잭션 안이라 `CONCURRENTLY` 불가. 39행이라 SHARE 잠금은 순간이고 `lock_timeout 5s` 로 상한을 둔다.
- **같은 트랜잭션 안에서는 인덱스를 못 탄다:** 갱신 직후 같은 트랜잭션에서 만든 인덱스는 `indcheckxmin=true`(확인함)라 그 트랜잭션에서만 쓰이지 않는다. 커밋 뒤 새 트랜잭션은 사용한다. 롤백 실험의 EXPLAIN 이 Filter 로 나온 이유이며 결함이 아니다.
- **권한:** 이 API 는 기존 역할 버튼(개발 토큰 + `X-Dc-Identity` alias)보다 권한을 넓히지 않는다. 같은 개발 토큰을 요구하고 결과도 같은 alias 다. 교직원 세션 테이블을 만들지 않는 결정에 동의한다.
- **Deep 신원 이름공간(중요):** Deep 계정 키는 `university_num + school_code` 이고 학생·교직원이 같은 키 공간을 쓴다. **교직원 사번이 어떤 학번과 같으면 그 학생의 Deep 계정으로 로그인된다.** 98123·98231 은 학번과 겹치지 않음을 확인했다. SSO 때 실제 사번을 쓸 때도 학번과의 충돌 여부를 확인해야 한다 → 팀장이 `DB.md` §9 미결 대장에 한 줄 남길 것을 권고한다(Deep 쪽에서 계정 종류를 구분하는지가 미확인).
- **사번 노출:** `GET /counselor-profiles` 와 개발 신원 목록은 profile 전체를 펼쳐 empNo 를 내보낸다. 지금은 공통 비밀번호 + 개발 전용이라 새 노출은 아니지만, SSO 전환 때 empNo 를 응답에서 빼는 것을 같은 미결 항목에 묶는다(이번 범위 아님).
- **throttle 버킷:** `company_members.throttle` 은 `request.client.host` 기준인데 nginx 뒤에서는 모든 사용자가 같은 IP 로 보여 경로당 15분 30회를 함께 쓴다. 개발 전용·두 명 대상이라 허용하지만 SSO 이후 로그인에는 재사용하지 말 것.

## 2. 예상 주요 query ↔ 인덱스

| 경로 | query | 인덱스 |
|---|---|---|
| `POST /auth/staff/login` | `… FROM dc.staff s JOIN dc.person p USING(intg_uid) WHERE s.profile->>'empNo' = $1` | `ux_dc_staff_emp_no` (식·술어 일치, EXPLAIN 확인) → `person_pkey` |
| Deep `staff_identity` | `WHERE s.intg_uid = $1` | `staff_pkey` |
| 개발 신원 목록·학과 배정 후보 | 기존 그대로 | 변경 없음 |

## 3. 위험·migration·rollback

- additive: 데이터 2행 + 인덱스 1개. 스키마 컬럼·뷰·권한 변경 없음.
- 실패 모드: 서버에 같은 사번 중복(인덱스 생성 실패), 가드 불일치(명시 예외). 둘 다 190 전체 롤백 → 원인 해결 후 재실행.
- 롤백(수동, forward-only 관례): 박서준 `empNo` 를 `'63044'` 로, 김진로 `empNo` 키 제거(`profile - 'empNo'`), 각각 `version+1`; `DROP INDEX dc.ux_dc_staff_emp_no`. SSO 전환 때 같은 절차로 은퇴시킨다.
- 실험 결과(로컬, 모두 ROLLBACK): ① 정상 적용 → 두 행 empNo 98123/98231·version 2 ② 같은 트랜잭션에서 DO 블록 재실행 → 건너뜀, version 2 유지 ③ 박서준 empNo 를 다른 값으로 바꾼 뒤 실행 → 지정 예외로 중단.

## 4. JSON·계약 테스트 항목

- 응답 `{id: alias, name, role, deep: {ok: bool, message: str}}` — key·타입 고정.
- 맞는 사번+`!` → 200 / 틀린 비밀번호·없는 사번 → **같은** 401 문구 / 비개발 환경 → 403 / 개발 토큰 없음 → 401.
- 같은 empNo 를 두 staff 행에 넣으면 23505.
- Deep 비활성·실패 시에도 200 + `deep.ok=false`.
- 기존 `test_professor_directory_contract_and_minimal_exposure`(교수 디렉터리에 empNo 미노출)가 계속 통과.
- 테스트 DB 는 migrate → seed 로 새로 만들어져 **임시 사번이 없다** — 테스트는 uuid 접미 사번으로 자기 행을 만든다.

## 5. 실행 순서 (팀장)

1. 승인 확인 후 로컬 `dreamcatch` 에 `python -m app.migrate` 로 190 적용 → 두 행·인덱스 확인, 로그인 조회 EXPLAIN 이 `ux_dc_staff_emp_no` 사용.
2. `staff_login.py` 조회 식은 지금처럼 `s.profile->>'empNo'=%s` 유지. 계약 테스트(§4) 추가·통과, `npx tsc -b`.
3. ego-browser 로 `/admin/login` 사번 로그인 2명 확인(콘솔 오류·실패 요청 0, Deep 결과 안내).
4. `npm run docker:up` 로컬 반영. 서버 적용은 사용자 명시 지시가 있을 때만.
