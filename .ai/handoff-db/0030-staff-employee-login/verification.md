# 0030 구현·검증 기록 (팀장, 2026-12-02)

승인: Astra rev2(`architecture-review.md`). 승인 설계와 다르게 간 곳 없음.

## 구현

| 파일 | 내용 |
|---|---|
| `backend/migrations/190_staff_employee_login.sql` | Astra 작성 그대로 — 박서준 63044→98123, 김진로 →98231(가드·재실행 안전), `ux_dc_staff_emp_no` |
| `backend/app/staff_login.py` | `POST /api/v1/auth/staff/login` — 개발 토큰·개발 환경 전용, 사번+`!`, `throttle` 재사용, 조회 동안만 풀 커넥션, 응답 `{id,name,role,deep:{ok,message}}` |
| `backend/app/deep.py` | `staff_identity()` — 교직원은 `university_num`=사번, `department`=profile.dept. `identity()` 는 `kind=='STAFF'` 일 때만 분기(학생 경로 불변). 학생 Deep API 는 `jobs.require_deep` 가 학생만 통과시켜 교직원은 이 로그인으로만 Deep 에 닿는다 |
| `backend/app/main.py` | 라우터 등록 |
| `src_admin/pages/Login.tsx` · `src_admin/index.css` | 「사번으로 로그인」 폼(역할 카드 위). Deep 성공이면 바로 진입, 실패면 이유와 「드림캐치로 들어가기」 |
| `backend/tests/test_staff_login.py` | rev2 계약 5건(고유 사번 행 직접 생성) |

## 검증

- `npm run docker:migrate` — 190 적용, 백업 `_workspace/db-backups/local-before-migrate-20261202025421232.dump`. 적용 후 career_park 98123·career_kim 98231(version 2), 인덱스 존재. `npm run docker:up` 전체 healthy.
- 테스트 DB 재구축(`scripts/rebuild-test-db.sh`, 190 포함) 후 `test_staff_login.py` 5 + `test_stats_overview.py` 10 = 15 passed, `test_deep.py`·`test_student_login.py` 33 passed. `npx tsc -b` 통과.
- ego-browser(로컬 Docker `/admin/login`): 98123+틀린 비밀번호 → 같은 401 문구, 98123+`!` → `/admin` 박서준(career_park), 98231+`!` → 김진로(career_kim). API 직접 호출: 두 사번 200·`deep.ok=true`(「DeepResume 상담사 계정에 연결했습니다」), 옛 사번 63044 → 401.
- Deep 테스트 서버에 두 사번 계정이 생겼다(첫 로그인 때 가입). 컨설턴트 권한 부여는 Deep 쪽 작업이다.

## 남은 것

- 상담사가 학생 자소서·면접 영상을 보고 컨설팅을 남기는 iframe 은 Deep 문서에 API 가 없어 미구현.
- `DB.md` §9 #56(Deep 계정 키 공유·사번 노출·throttle).
