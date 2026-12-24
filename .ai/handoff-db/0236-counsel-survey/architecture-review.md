차단: 없음.

- `backend/app/counsel_surveys.py:152–165`: 날짜를 한 번만 평가하고, `FOR UPDATE`로 확보한 ID만 집계하므로 3차의 잠금·집계 대상 불일치는 해소됐습니다.
- `backend/tests/test_counsel_surveys.py:223`의 자정 경계 테스트와 `backend/tests/test_counsel_survey_race.py`의 제출 대기 테스트가 해당 회귀를 다룹니다.
- KPI는 ID 오름차순으로 잠그고, 제출·수정·삭제·단건 결과는 조사 한 건만 잠급니다. 검토 범위에서 새 교착 경로는 발견하지 못했습니다.

비차단: 없음. 추가 수정 제안 없습니다.

정적 검토만 수행했습니다. DB 접속·테스트 실행·파일 수정은 하지 않았습니다. Graft 호출은 승인 제약으로 실패했고, Atlas 도구가 없어 기억 조회·저장은 미수행입니다.

ASTRA_APPROVED0f87111556b494c9e2eac77f0299c573e7b06ce0de80ff00fb4cc2aa70177dad *backend/migrations/236_counsel_survey.sql
