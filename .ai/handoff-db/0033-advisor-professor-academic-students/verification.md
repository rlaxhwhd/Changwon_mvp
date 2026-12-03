# 0033 verification — 팀장 게이트 (2026-12-03)

판정: **PASS (로컬)**. 마이그레이션 없음 — 서버 반영 때는 API·웹 이미지만 바뀐다. 서버 반영은 사용자 지시를 기다린다.

## 확인한 것

- **코드 리뷰**: `student_login.ensure_student`(범위 → 학사 재학·휴학 단 1행 → `enroll_student`, 아니면 None), 배정(`assign`)·교수 상담기록(`professor_record`)이 입력 검증 뒤에 부른다. `student_basic`(GET)은 행을 만들지 않고 학사 연락처로 채운다. 배정 목록·요약·교수 홈은 `dc.student_login_source` + 범위, 지도학생 현황(`counsel_base`)은 학사 학년·학적 표시. `StudentPicker source="academic"` 은 교수 상담기록 작성만 — rev2 와 일치.
- **Sol 기록**: 신규 계약 테스트 9 포함 36 통과, 전체 회귀 10 failed / 1064 passed / 2 skipped(실패 집합 기준선과 같음), `tsc -b` 0. 상담사 `/bootstrap/profiles` 는 학생 1명 늘 때 약 +750B, 시간 차이는 잡음 수준.
- **로컬 반영**: Sol 이 api·web 만 다시 빌드·재시작(다른 세션 마이그레이션을 건드리지 않으려고 `docker:up` 안 씀).
- **ego-browser** (`C:/Users/njob/ego/stats-population-20261202/round-06·07.mjs`, 읽기 전용, 숫자만)

| 화면 | 전 | 후 | 실패 요청 | 콘솔 오류 |
|---|---|---|---|---|
| 조교 전담교수 배정 | 「학생 7명」 | 「학생 660명」(재학·휴학), 기본 재학 필터 459명. summary 83~88ms·roster 61ms | 0 | 0 |
| 조교 지도학생 상담현황 | 「학생 2명 · 미배정 5명」 | 「학생 2명 · 미배정 658명」 | 0 | 0 |
| 교수 홈 | `dc.student` 학년별 | 학사 재학생 학년별(Sol 측정 398명), `/professor-counsel/home` 200·45ms | 0 | 0 |
| 교수 미예약 상담 등록 → 학생 검색 | `/students`(로그인 학생) | `/academic-students` 범위 안 학사 394명 | 0 | 0 |

- 저장(배정·기록)은 화면에서 하지 않았다 — 계약 테스트와 Sol 의 API 실측 1건(배정 후 해제)으로 확인. 그 1건의 학생 행은 로컬 DB 에 남아 있다(rev2 롤백 계획대로).

## 남은 것

- 상담현황 화면(`/assistant/advisor/records`)이 `/students/metadata`·`/summary`·`/counsel-summary` 를 학과별로 3번씩 부른다 — 0033 이전부터 있던 중복, 별도 정리 후보.
- 로그인한 적 없는 학생도 배정·기록이 생기면 상담사 목록·개인통계에서 로그인 학생처럼 보인다(실제 로그인 여부 표시 없음 — Astra 메모, 별도 작업).
- 서버 반영 — 「서버 반영해」 대기.
