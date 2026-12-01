# 0029 보완 — migration 189: 교과 점수 = 학점 × 평점 × 반영비율 (팀장 2026-12-01)

상태: **ASTRA_APPROVED — rev2** (Astra 2026-12-01, 근거·측정은 `architecture-review.md`「Amendment 189」). 187·188 은 로컬 적용·커밋(`5979285`·`20b1432`)됐으므로 고치지 않는다. 189 로 교과 뷰만 바꾼다.
rev1(팀장 DRAFT) → rev2 교정 위치는 〔rev2〕로 표시했다. 업무 의미 변경 없음 — 사용자 질문 없음.

## 1. 사용자 지시 (2026-12-01)

사용자가 학교의 공식 역량점수 산출식(안내 이미지)을 찾아 주었고 「응 진행해줘」로 반영을 지시했다.

| 구분 | 학교 산출식 |
|---|---|
| **교과** | 교과목 개설 학점(A) × 취득 평점(B) × 5대 핵심역량 반영비율(C) |
| | A: 교과목에 부여된 학점 · B: 취득 평점(A+=4.5, F=0, S/U 는 4.5/0) · C: 강의계획서 상 5대 핵심역량별 반영비율 |
| **비교과** | 비교과 마일리지(D) × 5대 핵심역량 반영비율(E) |

- 비교과는 **바꾸지 않는다** — 이뤄드림 지급값(예: 0.6)이 이미 마일리지 × 반영비율이다(0029 work-order 실측).
- 187·188 의 다른 규칙은 그대로: 이수 완료(`finish_yn='Y'`)만, 같은 과목은 마지막 이수만(188), 환산·정규화·교과+비교과 합산 없음, 4화면 탭.

## 2. 확인한 사실 (로컬 `dreamcatch` 집계, 팀장 2026-12-01 — 학생 값 출력 없음)

| 항목 | 값 |
|---|---|
| A 원천 | `academic.dc_v_stu_sugang_inf.get_cdt` numeric(3,1). 2022년 이후 이수 Y 443,244행 NULL 0. 교과목 마스터 `dc_v_subj_inf.cdt_num` 과 다른 행 0(조인 누락 0) → 수강 행의 `get_cdt` 를 그대로 쓴다(조인 추가 없음) |
| A 분포 | 3.0 329,256 · 2.0 61,199 · 0.0 25,612 · 1.0 25,322 · 6.0 1,329 · 4.0 321 · 12.0 135 · 8.0 52 … (2022+ 이수 Y) |
| B 원천 | `gpa` numeric(4,2). `grade` 코드(`DC_V_CODE_INF` GRADE): 1 A+ · 2 A0 · 3 B+ · 4 B0 · 5 C+ · 6 C0 · 7 D+ · 8 D0 · 9 F · S · U · 0(이름 없음) |
| B 실측 | 등급별 `gpa` 는 1=4.5 · 2=4.0 · 3=3.5 · 4=3.0 · 5=2.5 · 6=2.0 · 7=1.5 · 8=1.0 · 9=0.0 로 고정. **전 기간 이수 Y 행: 등급 1~8 은 `gpa` 전부 있음, S 322,529행은 `gpa` 전부 NULL, 그 밖 등급 0행** |
| S·U·F | S → 4.5(산출식). U 는 2022+ 8,911행 전부 `finish_yn='N'`, F(9)는 `gpa` 0 → 둘 다 산출식상 0 이고 이수 Y 가 아니어서 어차피 빠진다 |
| 0학점 | 2022+ 이수 Y 의 `get_cdt=0` 25,612행 중 25,611 이 S(P/F 류 0학점 과목) → 산출식대로 0 기여 |
| C 원천 | `academic.dc_v_lect_cap_inf.cap_point`(= `REQUEST.LECTURE_PLAN.ACE_ABILITY1~5`), 0~100, 강좌별 5개 합 100 → **반영비율 = `cap_point / 100`** |
| 배정 연도 | CORE 배정 2006~2026, 강좌 50,303개 |
| 기존 학사 점수 대조 | `DC_V_STU_CAP_INF` CORE(21학번까지, 19,543명) 96,525쌍에 이 산출식(전 이수·마지막 이수 둘 다)을 대면 정확 일치 0.1%, 비율 중앙값 0.19(p10 0.05 ~ p90 0.34), 상관 0.59. 일정 배율이 아니다 → 그 원값은 이 산출식 결과가 아니다(명세상 「연구용 비교과 합산자료」). **검증 기준으로 쓰지 않는다** |

## 3. 설계

- `189_core_competency_course_formula.sql`: `CREATE OR REPLACE VIEW dc.student_core_competency_course` — 열 이름·순서·타입(`student_uid varchar(40)`, `competency_code text`, `score numeric`) 188 그대로. 소비자 `students.py` 변경 없음(`float(score)`).
- 188 의 `DISTINCT ON` 파생 표에서 마지막 이수 1행의 학점 × 평점을 한 열 `w` 로 고른다(재수강 성적 = 마지막 이수 성적). 〔rev2〕 rev1 은 `get_cdt`·`pt` 두 열을 골라 다섯 축 식마다 곱을 반복했다 — 결과 동일, 식 한 곳.
- 평점 식 = `CASE btrim(s.grade) WHEN 'S' THEN 4.5 WHEN 'U' THEN 0 ELSE s.gpa END`. 실측(전 기간): 이수 Y 의 등급은 `1`~`8`·`S` 뿐이고 길이 1 — `btrim` 은 Oracle CHAR 패딩 방어로 남긴다(비용 무시 가능).
- 기여 = `s.w * l.cap_point * 0.01`. 축별 `sum(...) FILTER (WHERE cap_cd = 'ACEn')`. 〔rev2〕 `/ 100` → `* 0.01`: numeric 나눗셈은 결과 자릿수를 최소 16자리로 늘려 실측 `scale(score)` 가 20 이었다(`12.34500000000000000000`). 곱은 자릿수가 정확히 더해져 최대 5. 값은 전 재학생 53,420행에서 rev1 과 **차이 0**(나눗셈이 정확했으므로). 반올림은 뷰에서 하지 않는다(화면이 둘째 자리 반올림 — 실데이터에서 둘째 자리를 넘는 축 0건).
- **NULL 처리**: 학점 또는 평점이 NULL 인 이수(현재 0행)는 곱이 NULL → `sum` 이 무시 → 0 기여. 행 수 `n` 은 배정이 연결된 이수 수 그대로라, 이수·배정이 있으면 5행(0점 포함)이 나온다(188 과 같은 「빈 상태」 기준).
- 대상 학생 조건·배정 필터(`CORE`·`ACE1~5`·`cap_point IS NOT NULL`)·축 대응·권한·`security_invoker` 미사용은 188 그대로. COMMENT 는 뜻이 바뀌므로 새 문구.
- **인덱스 변경 없음** 예상 — 수강 쪽은 `ix_dc_v_stu_sugang_inf_intg_uid` 로 학생 행을 읽은 뒤 heap 에서 `get_cdt`·`gpa`·`grade` 를 읽는다(188 도 heap 에서 year·smt 등을 읽음). 배정 쪽은 187 인덱스 Index Only 그대로. Astra 가 측정으로 확인. 〔rev2〕 확인함: 수강 heap 버퍼 188·189 모두 5페이지(같은 행), 계획 모양 동일.

### 3-1. SQL 〔rev2 — 이 블록을 그대로 `189_core_competency_course_formula.sql` 로 쓴다〕

```sql
-- 0029 보완: 교과 핵심역량 = Σ(마지막 이수 강좌의 학점 × 평점 × 강의계획서 반영비율) — 학교 산출식(사용자 제공 2026-12-01).
-- Astra 승인(.ai/handoff-db/0029-core-competency-course-program-split/amendment-189.md rev2).
-- 평점: A+ 4.5 … D0 1.0(gpa 원값), S 4.5, U 0. 반영비율 = cap_point × 0.01(나눗셈 대신 곱 — 소수 자릿수가 정확히 유지된다).
-- 학점·평점 NULL 이수는 0 기여. 이수 완료만·같은 과목 마지막 이수만(188)·환산·반올림 없음은 그대로.
-- 열 이름·순서·타입은 188 과 같다(API 불변). 인덱스 추가 없음 — 학점·평점은 188 이 이미 읽는 수강 heap 행에서 나온다.
-- 롤백(forward-only 관례, 필요 시 수동): 188 본문을 CREATE OR REPLACE VIEW 로 다시 실행하고 188 COMMENT 를 되돌린다.
SET LOCAL lock_timeout = '5s';

CREATE OR REPLACE VIEW dc.student_core_competency_course AS
SELECT u.intg_uid AS student_uid, m.code AS competency_code, COALESCE(m.score, 0) AS score
FROM academic.dc_v_usr_inf u
CROSS JOIN LATERAL (
  SELECT count(*) AS n,
         sum(s.w * l.cap_point * 0.01) FILTER (WHERE l.cap_cd = 'ACE1') AS ace1,
         sum(s.w * l.cap_point * 0.01) FILTER (WHERE l.cap_cd = 'ACE2') AS ace2,
         sum(s.w * l.cap_point * 0.01) FILTER (WHERE l.cap_cd = 'ACE3') AS ace3,
         sum(s.w * l.cap_point * 0.01) FILTER (WHERE l.cap_cd = 'ACE4') AS ace4,
         sum(s.w * l.cap_point * 0.01) FILTER (WHERE l.cap_cd = 'ACE5') AS ace5
  FROM (SELECT DISTINCT ON (s.grad_div, s.curi_num) s.year, s.smt, s.grad_div, s.curi_num, s.course_cls,
               s.get_cdt * CASE btrim(s.grade) WHEN 'S' THEN 4.5 WHEN 'U' THEN 0 ELSE s.gpa END AS w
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
 'Course (curricular) core competency score = sum over the LAST completion of each course (student, grad_div, curi_num; order year, then term 1<3<2<4) of credit (get_cdt) x grade point (gpa; S=4.5, U=0) x syllabus CORE ratio (cap_point x 0.01). School formula (2026-12-01). No normalization, no rounding. Point lookup by student_uid only. API must apply student access scope.';
-- 같은 상태를 다시 선언한다(CREATE OR REPLACE 는 권한을 보존한다). security_invoker 는 켜지 않는다(187).
REVOKE ALL ON dc.student_core_competency_course FROM PUBLIC;
GRANT SELECT ON dc.student_core_competency_course TO dc_app;
```

### 3-2. Astra 에게 묻는 것

1. `score` 타입이 numeric 그대로인지(곱·나눗셈 결과 scale 이 커져도 열 타입은 `numeric` — `CREATE OR REPLACE` 가 받아들이는지). 반올림을 뷰에서 할지(현재 안 함, 화면이 소수 둘째 자리 반올림).
2. 학점·평점 NULL 이수를 0 기여로 두는 것이 맞는지, 아니면 동기화 보고에 이상 건수(이수 Y·등급 S 아님·`gpa` NULL)를 더할지. 현재 0행.
3. heap 접근 추가로 최다 이수 학생 점조회가 188(0.58~1.38ms) 대비 얼마나 변하는지. 2ms 이하면 인덱스 변경 없음.
4. 2022+ 재학생의 새 점수 분포(축별 중앙값·최대, 집계만) — 사용자 보고용.

〔rev2〕 Astra 답(측정 근거는 `architecture-review.md`「Amendment 189」):

1. **받아들인다.** 롤백 트랜잭션에서 rev1·rev2 본문을 실제 `CREATE OR REPLACE VIEW` 로 실행 — 성공, `\d` 열 `student_uid varchar(40)`·`competency_code text`·`score numeric` 그대로, `dc_app SELECT` 유지·PUBLIC 없음, ROLLBACK 뒤 원장 최신 188·정의 188 그대로. 반올림은 뷰에서 **하지 않는다** — 산출식 원값을 보존하고, 실데이터 축 값은 전부 소수 둘째 자리 이내(넘는 축 0/53,420)라 「총점 = 화면 막대 합」 불일치 학생 0명. 다만 rev1 의 `/ 100` 은 scale 20 꼬리를 만들어 `* 0.01` 로 교정(§3).
2. **0 기여 유지.** 근거: 학점·평점이 없으면 산출식의 곱이 정의되지 않으므로 더할 값이 없다. 현재 이수 Y 중 해당 0행(학점 NULL 0, 등급 `1`~`8` 은 `gpa` 전부 있음, S 만 `gpa` NULL). 동기화 보고 추가는 189 범위에 넣지 않는다 — `REPORT_CHECKS` 는 논리 키 중복 건수 모양뿐이라 새 검사 모양이 필요하다. 비차단 권고 B1 로 남긴다.
3. **인덱스 변경 없음.** 같은 트랜잭션에서 188·189 를 임시 뷰로 번갈아 20회씩: 최다 이수(이수 87행·과목 85) 중앙값 1.04 → 1.16ms(p90 1.11 → 1.27), 최다 반복 0.52 → 0.54, 중앙값급 0.32 → 0.35. generic plan 1.2~1.5ms. 수강 heap 버퍼 5페이지 동일.
4. 아래 측정 절에 기록(2022+ 입학 재학생 9,549명 — 축별 중앙값 20~36, 최대 128~267, 총점 중앙값 141, 188 대비 총점 비율 중앙값 0.093).

## 4. 테스트

- `academic_test_support.add_enrollment` 에 `get_cdt`·`grade`·`gpa` 인자를 추가한다. 〔rev2〕 기본값을 고정한다: **`get_cdt=Decimal('3.0')`, `grade='4'`, `gpa=Decimal('3.00')`**(3학점 B0 — 실데이터 최빈 학점, 비율 계수 3 × 3.0 / 100 = **0.09**). 기본값을 NULL 로 두면 기존 케이스가 전부 0 이 되어 단언이 「0 으로 다시 계산」되며 의미를 잃는다 — 금지. 헬퍼는 실데이터 불변식을 따른다: `grade='S'` 이면 `gpa=None`.
- 〔rev2〕 기존 단언은 기본 이수 행이면 188 값 × 0.09 로 교체한다. 예: `c1` [60,20,30,15,75] → [5.4,1.8,2.7,1.35,6.75], 「합 = 100 × 2」 → 「합 = 100 × 2 × 0.09 = 18」, `crep` [20]×5 → [1.8]×5, `cb`(그리고 `test_core_competency_contract.py` 의 `sb`) [10,20,30,15,25] → [0.9,1.8,2.7,1.35,2.25], `LAST_CASES` 기대 배정 각각 × 0.09, `czero` 0 그대로. 뷰 단언은 `Decimal` 문자열로 정확 비교(`scores()` 그대로).
- 〔rev2〕 **API 단언 주의**: API 는 `float(score)` 를 낸다. `Decimal('0.9') == 0.9` 는 Python 에서 **False**(Decimal–float 비교는 정확 비교)다. 188 까지는 정수라 우연히 통과했다. API 기대값은 `{k: float(v) for k, v in scores([...]).items()}` 로 만든다 — `float(Decimal('0.90000'))` 과 같은 float 이 된다.
- 새 케이스(합성값, 한 학생 = 한 케이스, 실제 학기 코드 `'1'`~`'4'`):
  1. 3학점 A+(`'1'`, 4.5) × 배정 30 → 4.05. 2학점 B0(`'4'`, 3.0) × 배정 50 → 3.0. 두 과목 같은 축 합 7.05(`Decimal('7.05')` 정확).
  2. S 등급(gpa NULL) → 4.5 로 계산. 0학점 S 만 이수한 학생 → 5행 0(빈 상태 아님).
  3. 재수강: 2023-1 C0 → 2024-1 A+ 이수 → A+ 와 2024-1 강좌 배정만. 〔rev2〕 반대 방향도: 2023-1 A+ → 2024-1 C0 → **C0** 로 계산(「최고 성적」이 아니라 「마지막 이수」).
  4. 학점 NULL 또는 (S 아님 + gpa NULL) 이수 → 0 기여. 〔rev2〕 같은 학생에 정상 과목 하나를 함께 넣어 그 축 합이 정상 과목 값 그대로인지 본다(NULL 이 축 전체를 NULL/0 으로 만들지 않음).
  5. N(미이수) 의 F·U 는 188 처럼 제외. 〔rev2〕 합성 `U` + 이수 Y 1행 → 0 기여(CASE 의 U 분기 — 실데이터엔 없음).
  6. 〔rev2〕 반올림 없음: 0.5학점 B+(`'3'`, 3.5) × 배정 15 → `Decimal('0.2625')` 그대로(뷰), API float 0.2625.
  7. 〔rev2〕 `grade='S '`(뒤 공백) → S 로 계산(`btrim`).
- 188 의 학기 순서·분반·`grad_div`·학기 NULL 케이스는 새 기대값(× 0.09)으로 그대로 통과해야 한다.
- 뷰 정의 확인: `pg_get_viewdef` 에 `DISTINCT ON`·`get_cdt`·`gpa` 가 있고, 열 목록·`dc_app SELECT`·COMMENT(`credit`·`LAST completion` 포함 — 188 테스트가 `LAST completion` 을 단언한다) 유지.
- 〔rev2〕 인덱스 경로 테스트(`test_point_lookups_can_use_the_indexes_custom_and_generic`)는 무수정 통과.
- API(`/students/{id}`·`/bootstrap/profiles`) 키 집합·타입(float 또는 null) 불변. 〔rev2〕 rev1 의 「기존 계약 테스트 무수정 통과」는 틀렸다 — **값 단언**(`c1`·`crep`·`cb`·`sb` 등)은 위 규칙으로 바뀐다. 무수정이어야 하는 것은 키 집합·타입·null 판정·비교과 값 단언이다.
- 회귀: FAILED 집합이 기준선(10)과 같음.

## 5. 문서·주석

- `docs/CORE_COMPETENCY_DB.md` 상단 결정 문단과 0029 절: 교과 = 학점 × 평점 × 반영비율(학교 산출식), 비교과 = 마일리지 × 반영비율(이뤄드림 지급값 그대로).
- `haksa.md` §역량(104행 「공식 배점인지 확인되지 않았다」)·`DC_V_LECT_CAP_INF` 비고: `CAP_POINT` = 반영비율(%), 학생 점수는 학점 × 평점 × 비율.
- `DB_SCHEMA.md` 189. `DB.md` §9 에 관련 미결이 있으면 해소 표시.
- 주석 문구만 갱신: `backend/app/students.py:79`, `src_v2/data/competency.ts`(상단 설명·`formatCompetencyTotal` 「교과는 수천 점」), `src_v2/data/students.ts:152`, 테스트 docstring 2곳.
- 화면 구조 변경 없음.

## 6. 실행 순서

1. Astra 리뷰 → rev2 승인(완료).
2. Sol: graft 로 `dc.student_core_competency_course` 소비처 재확인(앱 `students.py` `profile()` 한 곳) → 189 → 격리 DB 001~189 적용·재실행 no-op → §4 테스트 → 회귀.
3. 팀장: 로컬 `npm run docker:migrate`(백업) → 189, `docker:up`, ego-browser 로 메인·역량 GAP 교과 탭(총점 = 막대 합, 콘솔 오류 0), 문서, 커밋·dev 푸시. 서버 배포 없음.
   〔rev2〕 교과 총점이 188 대비 약 1/10 규모로 바뀌는 것이 정상이다(2022+ 입학 재학생 비율 중앙값 0.093 — 축 값이 1과목당 「배정 원값」에서 「학점 × 평점 × 비율」로 바뀜). 5명(2022+ 입학)은 배정이 연결된 마지막 이수가 전부 0학점 S 과목(집계 확인)이라 교과 탭이 「5축 0, 총점 0」으로 보인다 — 화면은 `peak > 0` 분기로 0 막대를 그린다(정상, 188 에선 없던 상태).
   〔rev2〕 `competency.ts` 주석 「교과는 수천 점」은 「교과는 수백 점」으로(실측 총점 최대 754.5).
