# 심리상담센터 연계 — 상담의뢰서·동의 작업지시서

- 상태: `READY_FOR_ASTRA_REVIEW` → Astra 교정 완료(revision 2, `architecture-review.md` 참조)
- revision: `2` (rev 1 팀장 작성 · rev 2 Astra 교정 2026-12-16)
- 담당 구현: 팀장 직접(Claude — 규모가 작아 Sol 대행)
- 대상 handoff: `.ai/handoff-db/0039-psych-referral-consent-form/`
- 관련 화면/기능: `/admin/counsel/psych-referrals`(진로취업상담사 「학생 연계하기」 → 연계 요청, 심리상담사 「받은 연계」)

## 0. 배경(사용자 지시 2026-12-16)

> 진로취업 상담사가 심리상담이 필요하다고 판단하고 학생도 희망하는 경우 심리상담센터로 연계가 되어야 한다 …
> 연계요청 전에 동의서가 팝업 혹은 새로운 페이지창(작게) 하나 나왔으면 좋겠어.
> 양식은 「학생상담센터 상담의뢰서.hwp」 — 이걸 온라인 형태로 구현해서 동의를 해야만 넘어가게 해줘

원본 양식(학생상담센터 상담의뢰서) 항목:
이름·성별·구분(학생/교직원)·학번/사번·비상연락처·소속(대학·부서 / 학과(부)·팀 / 학년·직위),
의뢰 경위(누가·언제·어디서·무엇을·어떻게·왜), 특이사항(사건 전후 학생 행동·말투·대인관계·생활습관),
관리담당자 지정(지도교수/학과장/조교/직원/기타 + 성명 + 연락처),
상담의뢰를 원하지 않을 경우(거부 사유), 날짜, 「서명자 본인은 … 상담을 의뢰하는 것을 동의/비동의 합니다」, 대상자(인)·의뢰인(인).

범위 판정(팀장): 동의해야만 연계 요청이 만들어진다 → **비동의·거부 사유 기록은 이번 범위가 아니다**(거부면 연계 행이 생기지 않는다). 구분은 학생 고정(이 화면은 학생만 연계).

## 1. 기존 계약

| 항목 | 경로/값 |
|---|---|
| 기존 table | `dc.psych_referral`(067·128), `dc.psych_referral_event`(append-only) |
| 기존 API | `GET /psych-referrals/options`, `GET /psych-referrals`, `POST /psych-referrals`{studentId,counselorId,reasonCode}, `POST /psych-referrals/{id}/transition` |
| 쓰는 화면 | `src_admin/pages/PsychReferrals.tsx` → `src_admin/data/psychReferrals.ts` `sendReferral` |
| 기존 테스트 | `backend/tests/test_psych_referrals.py` — `create()` 헬퍼가 form 없이 POST 한다 → **form 을 넣도록 같이 고친다**(아니면 기존 테스트 전부 422) |
| localStorage | 없음 |

## 2. 데이터 요구

| 동작 | 읽기/쓰기 | 필드 | 소유자 | 권한 | 생명주기 |
|---|---|---|---|---|---|
| 의뢰서 미리 채우기 | 읽기 | 학생 이름·학번·성별·단과대·학과·학년(학사 사본 `dc.student_login_source` 우선, 없으면 `dc.student`/`dc.person`) | 학사(읽기전용) | 진로취업상담사(`role()=='career'`) + `student_access` | — |
| 의뢰서 작성 + 동의 + 연계 요청 | 쓰기 | 비상연락처(선택 ≤30), 의뢰 경위(필수 1~2000), 특이사항(선택 ≤2000), 관리담당자 {구분 ADVISOR/HEAD/ASSISTANT/STAFF/OTHER, 성명 ≤50, 연락처 ≤30}(선택), 대상자 서명(학생 성명 타이핑 — 스냅샷 이름과 공백 제거 후 일치), 동의 true(필수) | 연계 요청 행 | 기존 POST 와 동일(career) | 연계 행과 함께 1회 기록, **이후 수정 없음 — DB 트리거로 강제**(서명된 서류) |
| 의뢰서 열람 | 읽기 | 위 전부 + 작성 시점 학생 스냅샷 + 의뢰인(보낸 상담사) 성명·동의 시각 | — | 보낸 상담사(sender) 또는 받은 심리상담사(recipient) 본인, `role()` 통과 필수 | — |

## 3. 재사용 판정

- 판정: `EXTEND_TABLE_AND_API`
- 근거: 의뢰서는 연계 요청 1건당 정확히 1장(1:1)이고, 같은 트랜잭션에서 함께 생기며 이후 바뀌지 않는다. 별도 테이블의 cardinality·생명주기 이점이 없다.
  CLAUDE.md 코드 규칙 2(이벤트 레코드에 발생 시점 스냅샷)에 따라 학생 정보는 작성 시점 값으로 함께 저장한다.
- 기존 행(동의 기능 이전 연계)은 의뢰서가 없다 → nullable, 새 요청은 API 가 필수로 받는다.
- 목록 SELECT 는 `r.*` 를 쓰지 않으므로 jsonb 본문이 목록에 실리지 않는다. `transition()` 의 `SELECT * … FOR UPDATE` 는 본문을 읽지만 1행이라 무시 가능.

## 4. DDL — `backend/migrations/210_psych_referral_consent_form.sql`

```sql
-- 심리상담센터 연계 상담의뢰서·동의(2026-12-16 사용자 지시 · 0039).
-- 연계 요청 1건 = 의뢰서 1장. 작성 시점 학생 스냅샷 + 상담사 입력값을 referral_form 에, 동의 시각을 consented_at 에 둔다.
-- 이전 연계 행은 의뢰서가 없어 둘 다 NULL 로 남는다(backfill 없음). 새 요청은 API 가 필수로 받는다.
-- 의뢰서는 서명된 서류라 INSERT 이후 바뀌지 않는다 — dc_app 이 표 단위 UPDATE 권한을 가지므로 트리거로 막는다.
-- Rollback(forward-only): 앱을 되돌리면 두 열은 읽히지 않는다. 완전 제거가 필요하면 새 마이그레이션에서
--   DROP TRIGGER psych_referral_form_immutable ON dc.psych_referral; DROP FUNCTION dc.reject_psych_referral_form_change();
--   ALTER TABLE dc.psych_referral DROP COLUMN referral_form, DROP COLUMN consented_at; (CHECK 는 열과 함께 사라진다)
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '30s';

ALTER TABLE dc.psych_referral
  ADD COLUMN referral_form jsonb,
  ADD COLUMN consented_at timestamptz,
  ADD CONSTRAINT psych_referral_form_consent CHECK ((referral_form IS NULL) = (consented_at IS NULL)),
  ADD CONSTRAINT psych_referral_form_object CHECK (referral_form IS NULL OR jsonb_typeof(referral_form) = 'object'),
  ADD CONSTRAINT psych_referral_form_size CHECK (referral_form IS NULL OR octet_length(referral_form::text) <= 32768);

CREATE FUNCTION dc.reject_psych_referral_form_change() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
  IF NEW.referral_form IS DISTINCT FROM OLD.referral_form OR NEW.consented_at IS DISTINCT FROM OLD.consented_at THEN
    RAISE EXCEPTION 'psych_referral referral form is immutable' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER psych_referral_form_immutable BEFORE UPDATE OF referral_form, consented_at ON dc.psych_referral
  FOR EACH ROW EXECUTE FUNCTION dc.reject_psych_referral_form_change();
```

- `dc_app` 은 이미 `dc.psych_referral` 에 INSERT·UPDATE·SELECT 를 가진다(067) — 새 GRANT 없음. 트리거 함수는 dc_app 이 직접 호출하지 않는다(트리거로만 실행).
- `ADD COLUMN` nullable·기본값 없음 → 테이블 재작성 없음. 세 CHECK 는 기존 행 검증 스캔이 필요하지만(ACCESS EXCLUSIVE 동안) 행 수가 수십 건이라 즉시 끝난다. 기존 행은 두 열 모두 NULL 이라 세 CHECK 를 모두 통과한다.
- 트리거는 `UPDATE OF referral_form, consented_at` 로 한정 — 기존 `transition()` 의 UPDATE(status·시각·version)는 발동하지 않는다. 104·106 같은 DELETE 는 영향 없다.
- 32768 바이트 상한은 DB 백스톱이다(입력 상한 합계 한글 3바이트 기준 약 13KB). 실제 상한은 Pydantic 이 건다.

## 5. JSON 계약

`referral_form` (저장값, 서버가 조립):

```json
{
  "student": {"name": "…", "studentNo": "…", "sex": "남|여|null", "college": "…|null", "dept": "…|null", "grade": 3},
  "emergencyPhone": "",
  "background": "…",
  "notes": "",
  "manager": {"kind": "ADVISOR|HEAD|ASSISTANT|STAFF|OTHER", "name": "", "phone": ""} ,
  "studentSignature": "홍길동",
  "senderName": "김진로"
}
```

- `manager` 는 입력이 없으면 `null`(빈 객체가 아니라 키 자체를 `null`). 있으면 `kind` 필수, `name`·`phone` 은 빈 문자열 허용.
- `student.sex` 는 학사 원값 `sex_code` 를 `'0'`→`남`, 비어 있지 않은 그 밖의 값→`여`, NULL/''→`null` 로 변환한 라벨이다(`student_contact.SEX_LABEL` 규칙과 같다. 원값은 `M/F` 가 아니다). `grade` 는 `student_contact.ACADEMIC_GRADE`(학사 `stu_schgr`) 우선, 숫자가 아니거나 학사 행이 없으면 `dc.student.grade`, 둘 다 없으면 `null`. **`dc.student.grade` 는 첫 로그인 값에서 멈추므로 우선 출처가 아니다.**
- `student.name` 은 `student_login_source.name` 우선, 없으면 `dc.person.name`. 서명 비교도 이 스냅샷 이름과 한다.

API:
- `GET /psych-referrals/form-prefill?studentId=` → `{name, studentNo, sex, college, dept, grade}` (`role()=='career'` 아니면 403, `student_access` 통과 못하면 404). `Cache-Control: no-store`.
  쿼리: `student_access` 결과의 `intg_uid` 로 `SELECT … FROM dc.student_login_source a WHERE a.intg_uid=%s LIMIT 1`(LEFT 의미 — 없으면 dc.student/person 값으로 채움). **스냅샷 조립 함수 하나를 prefill 과 POST 가 같이 쓴다**(같은 값을 두 번 다르게 계산하지 않는다).
- `POST /psych-referrals` body 에 `form` 추가(필수, `extra=forbid` 중첩 모델):
  `{emergencyPhone?: str≤30, background: str 1~2000(strip 후 비면 422), notes?: str≤2000, manager?: {kind: Literal[...], name?: str≤50, phone?: str≤30} | null, studentSignature: str 1~50, consent: Literal[True]}`.
  `studentSignature` 는 양쪽 모두 공백 전부 제거 후 스냅샷 이름과 같아야 함(아니면 422). 학생 스냅샷·senderName 은 서버가 채운다(클라이언트 값 안 받음 — 스키마에 없으므로 보내면 422). `consent` 는 저장하지 않고 `consented_at=now()` 로 기록한다.
  INSERT 에 `referral_form`(psycopg `Jsonb`), `consented_at=now()` 함께. 검증 순서: 기존 권한·상담사·사유 검사 → 스냅샷 조립·서명 검사 → advisory lock·중복 검사 → INSERT. 응답은 기존 SELECT 행(+`hasForm`).
- `GET /psych-referrals/{id}/form` → `{form, consentedAt}` — `role()` 통과 후 `id=%s AND (sender_uid=%s OR recipient_uid=%s)`, 아니면 404, 의뢰서 없는 옛 행도 404. `Cache-Control: no-store`. 상태(취소·완료)와 무관하게 sender·recipient 는 열람 가능.
- 목록·POST·transition 응답 행에 `hasForm: boolean`(`r.referral_form IS NOT NULL AS "hasForm"` 를 공통 `SELECT` 상수에 추가) — 본문 jsonb 는 목록에 싣지 않는다.
- 로그·알림 본문에 의뢰서 내용을 넣지 않는다(알림 문구는 기존 그대로).

## 6. Query와 인덱스

| API | 빈도 | 쿼리 | 인덱스 |
|---|---|---|---|
| form-prefill | 연계 모달 열 때 1회 | `student_access`(PK·alias 조회) + `student_login_source WHERE intg_uid=%s LIMIT 1` | `academic.usr_inf` intg_uid 점조회(advisor_assignments 와 같은 경로) |
| POST | 연계 1건당 1회 | 위 스냅샷 1회 + 기존 INSERT 에 열 2개 | 기존 `psych_referral_open_student` |
| GET form | 열람 클릭 1회 | `SELECT referral_form,consented_at FROM dc.psych_referral WHERE id=%s AND (sender_uid=%s OR recipient_uid=%s)` | PK |
| 목록 | 기존과 동일 | `hasForm` 은 행 단위 NULL 판정 — 추가 조인 없음 | 기존 sender/recipient 인덱스 |

새 인덱스 없음(jsonb 내부를 검색·정렬하지 않는다).

## 7. 검증

- 계약 테스트(`backend/tests/test_psych_referrals.py`, 기존 `create()` 헬퍼에 유효 form 기본값 추가):
  - form 없음 → 422, `consent` 없음/false → 422, 서명 불일치 → 422, 서명 공백 차이(`홍 길동`)는 통과, background 공백만 → 422, background 2001자 → 422, form 에 `student`/`senderName` 등 미정의 키 → 422, manager.kind 미정의 값 → 422.
  - 정상 → 201 + `hasForm` true, DB 의 `referral_form.student.name` 이 스냅샷과 같고 `senderName` 이 보낸 상담사 이름, `consented_at` NOT NULL.
  - sender GET form → 200, recipient GET form → 200, 제3 심리상담사·제3 진로상담사 GET form → 404, 학생 토큰 → 403, 옛 행(form NULL) GET form → 404, 응답 헤더 `Cache-Control: no-store`.
  - form-prefill: career 200(키 6개·type 일치), psych 403, 없는 학생 404.
  - DB: `UPDATE dc.psych_referral SET referral_form='{}'` → 트리거 예외, `transition()` 수락·완료·취소는 기존대로 통과(트리거 미발동 확인), `consented_at` 만 NULL 인 INSERT → CHECK 위반.
- 화면: 연계 요청 → 의뢰서 모달(prefill 값 읽기 전용 표시) → 동의 체크·서명 전 「동의하고 연계 요청」 비활성 → 제출(await + 실패 표시) → 목록에 `hasForm` 행만 「의뢰서」 열람 버튼 → 열람 모달. 콘솔 오류 0·실패 요청 0.
