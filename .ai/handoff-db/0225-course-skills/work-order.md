# 강의별 역량·역량 포함 관계·학과 보충 작업지시서

Revision: 3 · 2026-12-23 · 상태: ASTRA_APPROVED(225·226·227 — 격리 `*_test`·로컬 `dreamcatch`) · 전체 회귀 1,308 통과·로컬 적용 완료·추출은 qwen3.8-27b-chat(course-skill-v2) · 서버 미배포

## 사용자 확정 (2026-12-23)

학과별 직무 8개, 강의별 역량의 세세한 추출, 역량 하나가 여러 직무로 이어지는 연결, 그 결과로 만드는 좋은 로드맵을 원한다.
강의별 역량표를 두지 않던 방침(`PROCESS.md` §6-8)을 바꾸고, 직무가 빈 학과(메카트로닉스대학 등)도 채운다.

## DB (모두 additive)

| 파일 | 내용 |
|---|---|
| 225 | `course_profile`(과목·강의목표 해시·추출 규칙 버전), `course_skill`(과목→역량, 3 직접/2 이론, 근거 문장), `skill_cover`(역량→포함 역량), 읽기 뷰 3개와 `dc_app` SELECT |
| 226 | 직무가 없던 학과명 174개(이전·대학원·융합)를 `department_candidate`·`department_job`에 8개씩. `kg_pilot/build_extension.py` 생성, 전부 draft. 새 직무 없음 |
| 227 | `skill_cover` 초안. 생성 후 별도 검토 |

- 쓰기는 스키마 소유자로 도는 배치 `app.course_skills`뿐이다. 과목마다 한 트랜잭션으로 갈아 끼운다. 바뀐 과목(해시·버전)만 다시 읽는다.
- 예상 크기: 과목 약 7천, 과목–역량 약 3~5만 행. 학생 자료 없음.
- 읽기: `job_skills.course_evidence`(학생 1명 수강 이력 × 과목 역량), `course_tags`(후보 강의 약 300개), `target_focus`(직무명 1건), `skill_covers`(전체 약 1~2천 행).
- 뷰 `current_academic_affinity`는 바꾸지 않는다. 226 뒤 학과코드 연결이 152개에서 약 330개로 는다.

## 복구

앱을 이전 이미지로 되돌리면 새 표를 읽지 않는다. 226은 `source_key='changwon-department-extension-2026-12-23'` 행을 `retired`로 바꾸면 추천에서 빠진다.

## Revision 2 — 1차 리뷰 지적 처리

1. 배치는 세션 advisory lock 으로 하나만 돈다(`--load` 포함).
2. 추출 여부는 과목번호로 판단한다. `student_evidence(conn, uid, extracted)`가 그 번호의 과목만 빼고, 같은 이름의 미추출 과목과 자격·활동은 남긴다.
3. 강의목표는 연도 → 학기 → 길이 순으로 최신을 고른다.

## Revision 3 — 2차 지적과 227

- `course_evidence`는 이수했거나 **현재 학기**에 듣는 과목만 본다(`academic_courses`와 같은 기준).
- 227 은 `kg_pilot/skill_covers.txt`에서 생성한다(617쌍, 전부 draft). LLM 자동 판정은 지나치게 후해 버리고 목록을 읽어 직접 작성했다. 직무 1개에만 닿던 역량 696 → 391개, 역량당 평균 직무 1.8 → 4.0개.

## 추출 결과 (2026-12-23)

- 6,157과목 전부 적재(역량 있음 5,075 · 연결 17,919건 · 역량 781종 · 과목당 평균 8.5개 직무). 재학생 이수 기록의 99.1%가 추출된 과목이다.
- 원본 JSONL: `_workspace/course-skills-v2-20261223.jsonl`(git 제외). 다른 환경은 `python -m app.course_skills --load` 로 모델 없이 적재한다.
- 반복성: 같은 입력을 연속 실행하면 40/40 일치. 역량 목록의 제시 순서를 바꾸면 22/40(겹침 0.68), 같은 순서로 과목 묶음만 다르면 31/40(0.83). 한 번 읽기로는 핵심 역량도 가끔 빠진다(노동조합론 → 노동관계 기초).
