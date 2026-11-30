# 0029 보완 — migration 188: 같은 과목 반복 이수는 마지막 이수만 (팀장 2026-11-30)

상태: **ASTRA_APPROVED** — 승인 revision = **rev2**(이 문서). 187 은 로컬에 적용됐고 커밋(`5979285`)됐으므로 고치지 않는다. 188 로 교과 뷰만 바꾼다.

> rev2 표기: 〔rev2〕 = Astra 가 추가·교정한 곳. 근거·측정은 `architecture-review.md` 「Amendment 188」.

## 1. 사용자 지시 (원문, 2026-11-30)

> 응 당연히 마지막 이수만 인정이지

`DB.md` §9 #55(0029 Q1)에 대한 답이다. 같은 학생이 같은 과목을 여러 학기에 이수 완료(`finish_yn='Y'`)했으면 **가장 늦은 학기의 이수 1건만** 교과 점수에 넣는다.

## 2. 확인한 사실 (로컬 집계)

| 항목 | 값 |
|---|---|
| `smt` 코드 | `1` 1학기 2,055,261 · `2` 2학기 1,857,856 · `3` 하계 계절 49,657 · `4` 동계 계절 39,158 · NULL 6,511 (`haksa.md` §4 SMT) |
| 시간 순서 | 같은 연도 안에서 **1 → 3(하계) → 2 → 4(동계)**. 코드 값 정렬(1<2<3<4)은 하계를 2학기 뒤로 보내 틀린다 |
| 반복 이수 | (학생, `grad_div`, `curi_num`) 기준 이수 Y 2회 이상 91,777묶음, 빠질 행 140,267, 최대 12회 |
| 같은 학기 중복 | (학생, `grad_div`, `curi_num`, `year`, `smt`) 이수 Y 중복 0 → 「가장 늦은 학기」 1행이 항상 하나로 정해진다 |
| `smt` NULL | 6,511행. 키가 NULL 이라 배정과 원래 연결되지 않는다(187 과 같음) |
| `chk_recuri` | 이수 Y 행 전부 NULL — 재수강 표시로 고를 수 없다 |
| 〔rev2〕 `year` | `varchar(4)`, 이수 Y 행 전부 4자리 숫자(NULL·형식 오류 0, `smt` NULL 행에 `0000` 있음) → 문자열 내림차순 = 연도 내림차순 |
| 〔rev2〕 `smt` NULL 행 | 연도 `0000`~`2021`(학기 변환 미확인 과거 값, `haksa.md` 수강 SMT). 같은 묶음에 학기 있는 이수와 섞인 묶음 579개 — NULL 행이 더 늦은 해 500 · 같은 해 11 · 더 이른 해 68. 더 늦은 해 500묶음에서 학기 있는 이수 쪽에 CORE 배정이 연결된 경우 **0** → 아래 처리 방식에 따른 현재 점수 차이 0 |
| 〔rev2〕 이수 뒤 미이수 시도 | 이수 Y 뒤에 더 늦은 해의 N·NULL 수강이 있는 묶음 3,239(진행 중 학기 수강 포함). 미이수는 이수가 아니므로 앞선 이수가 마지막 이수로 남는다 |
| 〔rev2〕 `grad_div` | 배정 표에서 같은 `curi_num` 이 두 과정에 걸친 경우 17개 → 과목 동일성에 `grad_div` 를 넣는다 |
| 〔rev2〕 시험 fixture | `test_core_competency_split_contract.py` 의 `course()` 기본 학기가 실제 코드가 아닌 `'10'`·`'20'` 이다. 아래 SQL 은 알 수 없는 학기 코드를 걸러내지 않으므로 기존 fixture 는 그대로 동작한다 |

## 3. 설계

- `188_core_competency_course_last_completion.sql`: `CREATE OR REPLACE VIEW dc.student_core_competency_course` — 열 이름·순서·타입은 187 그대로(소비자 `students.py` 변경 없음).
- 과목 동일성 = `(intg_uid, grad_div, curi_num)`. 분반(`course_cls`)이 달라도 같은 과목이다.
- 묶음마다 마지막 이수 1행 = `year` 내림차순, 학기 순서 `CASE smt WHEN '1' THEN 1 WHEN '3' THEN 2 WHEN '2' THEN 3 WHEN '4' THEN 4 END` 내림차순.
- 〔rev2〕 후보 = 그 학생의 **이수 Y 행 전부**(학기 NULL·알 수 없는 학기 코드 포함). 학기 순위는 `DESC NULLS LAST` — 연도가 먼저 정하고, 같은 해 안에서만 학기를 모르는 행이 가장 앞(가장 이른 것)으로 밀린다. 더 늦은 해의 학기 NULL 이수가 마지막이면 그 과목은 배정과 이어지지 않아 0 기여다(「마지막 이수만」 문자 그대로, 현재 데이터 영향 0). 학기 IN 필터로 걸러내지 않는다 — 걸러내면 더 늦은 이수를 건너뛰고 앞선 이수를 세게 된다.
- 〔rev2〕 같은 학기 동률(현재 0, 동기화 `sugangKeyDuplicates` 가 이미 보고)은 `course_cls DESC` 로 결정적으로 1행을 고른다. 점수가 실행마다 흔들리지 않게 하는 장치일 뿐 업무 의미는 없다.
- 고른 1행의 강좌 키(5열)로 배정을 잇는다. **마지막 이수 강좌에 배정이 없으면 그 과목은 0 기여**(앞선 이수의 배정으로 대체하지 않는다 — 「마지막 이수만 인정」 문자 그대로).
- 〔rev2〕 모양 = **`DISTINCT ON`** 을 LATERAL 안 파생 표로(학생 행만 정렬, 강좌 탐색은 고른 행만). `row_number()` 는 같은 계획 + WindowAgg 라 약간 느리고 계획 시간이 두 배, `NOT EXISTS(더 늦은 이수)` 는 학생 수강 행을 두 번 읽는 Hash Anti Join 이라 최다 이수 학생에서 가장 느렸다. 세 모양 결과는 2,000명 표본에서 행 단위로 같다.
- 〔rev2〕 **인덱스 변경 없음.** 수강은 187 과 같은 `ix_dc_v_stu_sugang_inf_intg_uid` 로 학생 행(최대 ~100)만 읽고 메모리 정렬(29kB), 배정은 `ix_dc_v_lect_cap_inf_course` Index Only(Heap Fetches 0)로 **고른 강좌 수만큼만** 탐색한다(187 보다 탐색 횟수가 같거나 적다). 정렬을 인덱스로 없애려면 CASE 순위 표현식 인덱스가 필요한데, 4.3M행 주간 공개에 쓰기 비용을 더하면서 줄이는 것은 학생당 0.03ms 정렬뿐이다.
- 권한·COMMENT·대상 학생 조건은 187 그대로. 〔rev2〕 `CREATE OR REPLACE VIEW` 는 소유자·GRANT·COMMENT 를 보존한다(롤백 트랜잭션에서 `dc_app SELECT` 유지·COMMENT 유지 확인). COMMENT 는 뜻이 바뀌었으므로 새 문구로 다시 단다. `REVOKE`/`GRANT` 는 같은 상태를 다시 선언하는 멱등 문장으로 남긴다.

### 3-1. 〔rev2〕 188 SQL (이대로, 주석 포함)

```sql
-- 0029 보완: 같은 과목 반복 이수는 마지막 이수만 교과 핵심역량에 넣는다(사용자 확정 2026-11-30, DB.md §9 #55).
-- Astra 승인(.ai/handoff-db/0029-core-competency-course-program-split/amendment-188.md rev2).
-- 과목 = (학생, grad_div, curi_num). 분반이 달라도 같은 과목. 마지막 = year 내림차순, 같은 해는 1 → 3(하계) → 2 → 4(동계).
-- 후보는 이수 Y 행 전부(학기 NULL·모르는 코드 포함, 같은 해 안에서 가장 이른 것으로 본다). 마지막 이수 강좌에 배정이 없으면 0 기여.
-- 열 이름·순서·타입은 187 과 같다(API 불변). 인덱스 추가 없음 — 187 의 두 인덱스 경로 그대로.
-- 롤백(forward-only 관례, 필요 시 수동): 187 의 CREATE VIEW 본문을 CREATE OR REPLACE VIEW 로 다시 실행하고 187 COMMENT 를 되돌린다.
SET LOCAL lock_timeout = '5s';

CREATE OR REPLACE VIEW dc.student_core_competency_course AS
SELECT u.intg_uid AS student_uid, m.code AS competency_code, COALESCE(m.score, 0) AS score
FROM academic.dc_v_usr_inf u
CROSS JOIN LATERAL (
  SELECT count(*) AS n,
         sum(l.cap_point) FILTER (WHERE l.cap_cd = 'ACE1') AS ace1,
         sum(l.cap_point) FILTER (WHERE l.cap_cd = 'ACE2') AS ace2,
         sum(l.cap_point) FILTER (WHERE l.cap_cd = 'ACE3') AS ace3,
         sum(l.cap_point) FILTER (WHERE l.cap_cd = 'ACE4') AS ace4,
         sum(l.cap_point) FILTER (WHERE l.cap_cd = 'ACE5') AS ace5
  FROM (SELECT DISTINCT ON (s.grad_div, s.curi_num) s.year, s.smt, s.grad_div, s.curi_num, s.course_cls
        FROM academic.dc_v_stu_sugang_inf s
        WHERE s.intg_uid = u.intg_uid AND s.finish_yn = 'Y'
        ORDER BY s.grad_div, s.curi_num, s.year DESC,
                 CASE s.smt WHEN '1' THEN 1 WHEN '3' THEN 2 WHEN '2' THEN 3 WHEN '4' THEN 4 END DESC NULLS LAST,
                 s.course_cls DESC) s
  JOIN academic.dc_v_lect_cap_inf l
    ON l.year = s.year AND l.smt = s.smt AND l.grad_div = s.grad_div
   AND l.curi_num = s.curi_num AND l.course_cls = s.course_cls
  WHERE l.cap_div = 'CORE' AND l.cap_cd IN ('ACE1', 'ACE2', 'ACE3', 'ACE4', 'ACE5')
    AND l.cap_point IS NOT NULL) c
CROSS JOIN LATERAL (VALUES ('LOCAL_LEADER', c.ace1), ('CREATIVE', c.ace2), ('CONVERGENCE', c.ace3),
                           ('COMMUNICATION', c.ace4), ('GLOBAL', c.ace5)) m(code, score)
JOIN dc.core_competency k ON k.code = m.code
WHERE u.user_ty_cd = '0001'
  AND NOT EXISTS (SELECT 1 FROM dc.student_login_override o WHERE o.intg_uid = u.intg_uid)
  AND NOT EXISTS (SELECT 1 FROM dc.fixture_student_login f WHERE f.student_uid = u.intg_uid)
  AND c.n > 0;
COMMENT ON VIEW dc.student_core_competency_course IS
 'Course (curricular) core competency raw score = sum of syllabus CORE allocation over the LAST completion of each course (student, grad_div, curi_num; order year, then term 1<3<2<4). No normalization. Point lookup by student_uid only. API must apply student access scope.';
-- 같은 상태를 다시 선언한다(CREATE OR REPLACE 는 권한을 보존한다). security_invoker 는 켜지 않는다(187).
REVOKE ALL ON dc.student_core_competency_course FROM PUBLIC;
GRANT SELECT ON dc.student_core_competency_course TO dc_app;
```

- 〔rev2〕 학생 대상 조건·배정 필터·축 대응은 187 과 한 글자도 다르지 않다. 바뀐 곳은 `FROM` 의 수강 파생 표와 `WHERE` 첫 줄(학생·이수 조건이 파생 표 안으로 들어감)뿐이다.
- 〔rev2〕 이 문서 외 마이그레이션 파일을 만들거나 187 을 고치지 않는다. 비교과 뷰·180·183 뷰·인덱스는 건드리지 않는다.

## 4. 테스트

- 같은 과목 2·3회 이수 → 마지막만 합산. 하계(3)가 1학기 뒤·2학기 앞인 순서. 동계(4)가 같은 해 마지막.
- 분반이 다른 반복 이수도 한 과목으로 본다. 마지막 이수 강좌에 배정 없음 → 0.
- 반복 없는 학생은 187 결과와 같음.
- `test_core_competency_split_contract.py` 보강, 회귀 10 failed 기준선 유지.
- 〔rev2〕 기존 단언 교체: `crep`(R1 2023 + R2 2024, 각 EVEN 20×5) = `scores([20]*5)`(187 의 40×5 단언과 주석 「Q1 기본값」을 바꾼다). 다른 기존 학생(c1·cnon·cun·czero·cb·제외 계정)의 단언은 그대로 통과해야 한다.
- 〔rev2〕 새 학기 순서 케이스는 **실제 코드 `'1'`~`'4'`** 로 만든다(fixture 기본 `'10'`·`'20'` 를 쓰지 않는다). 최소 묶음:
  1. 같은 해 `1`·`3` 이수 → `3`(하계) 강좌 배정만. 같은 해 `3`·`2` → `2`. 같은 해 `2`·`4` → `4`.
  2. 3회 이수(2023-1, 2023-2, 2024-1, 서로 다른 배정) → 2024-1 배정만.
  3. 분반만 다른 반복(2023-1 분반 01 배정 있음, 2024-1 분반 02 **배정 없음**) → 그 과목 0 기여. 학생의 다른 과목이 없으면 행 없음(`courseCompetencyScores` null).
  4. 마지막 이수 뒤 더 늦은 N·NULL 수강 → 마지막 이수(Y) 배정이 그대로 들어간다.
  5. 같은 해 학기 NULL 이수 + 학기 `1` 이수 → `1` 강좌 배정. 더 늦은 해의 학기 NULL 이수 + 앞선 해 배정 있는 이수 → 0 기여.
  6. 같은 `curi_num` 을 다른 `grad_div` 로 이수 → 서로 다른 과목으로 각각 더한다.
- 〔rev2〕 뷰 정의 확인 1건: `pg_get_viewdef` 에 `DISTINCT ON` 이 있고, 열 목록·`dc_app SELECT`·COMMENT(`LAST completion` 포함)가 유지된다.
- 〔rev2〕 API(`/students/{id}`·`/bootstrap/profiles`) 키 집합·타입 불변 — 기존 §6 계약 테스트가 무수정 통과하면 충분. 새 API 테스트는 만들지 않는다.

## 5. 문서

- `DB.md` §9 #55 해소 표시, `docs/CORE_COMPETENCY_DB.md` 0029 절에 「마지막 이수만」 한 줄, `DB_SCHEMA.md` 188.
- 〔rev2〕 `architecture-review.md` §6 JSON 호환 6번(「같은 강좌번호 2학기 이수 → 두 번 합산」)은 188 로 대체됐다 — Amendment 188 절에 기록했다.

## 6. 〔rev2〕 실행 순서 (Sol 또는 팀장)

1. graft 로 `dc.student_core_competency_course` 읽는 곳 재확인(앱은 `students.py` `profile()` 한 곳, 테스트 2파일). 다르면 멈추고 보고.
2. `backend/migrations/188_core_competency_course_last_completion.sql` = §3-1 그대로.
3. 격리 테스트 DB 001~188 적용·재실행 no-op → §4 테스트 작성·통과(`crep` 단언 교체 포함).
4. 전체 회귀: FAILED 집합이 기준선(10)과 같음.
5. 팀장 확인 후 로컬 `npm run docker:up`(백업 → 188). 적용 후 같은 측정 1회(리터럴 가림): 최다 이수 학생 점조회 ≤ 2ms.
6. 화면 재검증은 교과 탭 한 화면이면 충분(키·형식 불변, 값만 같거나 작아진다). 문서 §5, 커밋·dev 푸시. 서버 배포 없음.
