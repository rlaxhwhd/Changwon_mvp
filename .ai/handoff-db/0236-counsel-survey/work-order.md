# 0236 월별 상담 만족도 조사 (rev1)

사용자 확정(2026-12-24): 상담 건별이 아니라 월별 조사다. 상담사가 「상담관리 › 상담만족도 관리」에서 월 버전을 직접 등록하고,
학생은 「학생상담센터 › 상담 만족도 조사」에서 월 카드를 골라 응답한다. 열려 있는 동안 알림·이번 주 할 일·오늘 할 일로 계속 알린다.

## 가정 (사용자에게 보고)
- 대상 = 그 달에 진로취업상담(CAREER·JOB)을 1회 이상 완료(DONE)한 학생. 심리·교수·집단상담 제외. 월 기준일 = slot_date, 없으면 completed_at(KST).
- 학생×월 1회. 양식이 익명이라 상담사별 점수는 내지 않는다.
- 관리 권한 = 진로취업상담사 + 시스템관리자(AUTH0006).

## 재사용 검토
- `dc.survey_response` 는 program_id·student_uid·phase NOT NULL 이고 snapshot 에 이름·학번이 들어간다 → 익명 조사에 재사용 불가.
- 응답 화면 `shared/components/SurveyQuestions`, 집계 함수 `score_summary`, 통계 화면 `ProgramSatisfaction` 의 결과부는 재사용.

## 변경
1. `backend/migrations/236_counsel_survey.sql` — 4테이블, 코드 그룹 2, 메뉴 3.
2. `backend/app/counsel_surveys.py` — 학생 `/my/counsel-surveys*`, 관리 `/counsel-surveys*`.
3. `lounge.weekly_items`(할 일), `communications.notifications_summary`(하루 1회 알림 행), `stats_kpi`(상담 만족도 값).
4. 계약 테스트 `backend/tests/test_counsel_surveys.py`.

## 리뷰 요청
- participant ↔ response 를 잇는 단서가 남는지(익명성), 동시 제출·기간 변경·삭제 경쟁.
- `/notifications/summary` 는 학생마다 60초 폴링이다. GET 안의 INSERT…SELECT 비용과 잠금.
- LIST 의 월별 대상 집계(counsel_request 전체 1회 스캔), 인덱스 충분성, 롤백.

## rev2 — Astra 1차(CHANGES_REQUIRED) 반영
- 점수 영역: 현재 code_item 대신 등록 시 저장한 `questions` 로 계산. 코드 변경 후 점수 불변 테스트 추가.
- 익명성 범위: 화면·API 를 쓰는 상담사·관리자까지다. DB 직접 접속 운영자는 범위 밖(xmin·WAL 로 이을 수 있음)이며 사용자에게 보고한다.
- 결과 공개(2026-12-24 사용자 지시로 변경): 진행 중에도 응답 1명부터 점수·의견을 준다. KPI 도 같다. 기간은 결과 공개 뒤에도 바꿀 수 있다. 결과를 숨기던 최소 인원과 KPI 조회 잠금은 제거했다. 단건 결과의 FOR UPDATE 는 인원·분포·점수를 같은 시점으로 맞추려고 둔다.
- 단건 관리 응답의 대상 집계는 그 달로 제한. 목록은 월 1건(연 12행)이라 페이지를 두지 않는다.
- 동시 제출 테스트(`test_counsel_survey_race.py`, 실제 커밋 2스레드) 추가.

## rev3 — Astra 2차 반영
- 제출은 `FOR SHARE` 를 얻은 뒤 날짜를 판정한다. 결과·KPI 는 같은 조사 행을 `FOR UPDATE` 로 잡아 진행 중인 제출을 기다린다.
- 경쟁 테스트를 독립 연결로 확장: 중복 제출, 제출↔삭제, 제출↔기간 변경, 대기 중 마감, 자정을 넘긴 제출↔결과·KPI. 대기 제한·정리 finally 포함.

## rev4 — Astra 3차 반영
- `score_100` 은 날짜를 한 번만 보고, 실제로 `FOR UPDATE` 로 잠근 조사 id 만 집계한다. 잠금 뒤 자정이 지나는 테스트 추가.
