# 0039 심리상담센터 연계 상담의뢰서·동의 — Astra 설계 리뷰

- 판정: `ASTRA_APPROVED`
- 승인 revision: `work-order.md` revision `2` (Astra 교정본, 2026-12-16)
- 리뷰 범위: `work-order.md` rev 1, `backend/app/psych_referrals.py`, `backend/app/auth.py` `student_access`, `backend/app/student_contact.py`,
  migrations 067·104·106·128·201·207, `backend/tests/test_psych_referrals.py`. DB 적용·코드 구현은 하지 않았다.

## 1. 재사용 판정 — 동의

`EXTEND_TABLE_AND_API` 가 맞다. 의뢰서는 연계 1건당 1장이고 같은 트랜잭션에서 생기며 이후 바뀌지 않는다(1:1, 동일 생명주기, 동일 권한 = sender/recipient).
별도 테이블은 조인·권한 중복만 늘린다. 필드를 정규화 열로 풀 필요도 없다 — 검색·집계·정렬 대상이 아니고 서명 시점 서류 사본이다(jsonb 적합).

## 2. 교정한 설계와 근거

| # | rev 1 | rev 2 교정 | 근거 |
|---|---|---|---|
| 1 | 「이후 수정 없음」을 앱 규칙으로만 둠 | `BEFORE UPDATE OF referral_form, consented_at` 트리거로 변경 거부 | `dc_app` 은 067 에서 표 단위 `UPDATE` 를 받았다. 서명된 서류의 불변성을 앱 하나에 맡기지 않는다(CLAUDE.md 규칙 11). `UPDATE OF` 로 한정해 기존 `transition()` 은 발동하지 않는다. 옛 행에 나중에 의뢰서를 붙이는 것도 막힌다(의도). |
| 2 | 크기 제한 없음(jsonb) | `octet_length(referral_form::text) <= 32768` CHECK + Pydantic 필드별 상한 명시(emergencyPhone ≤30, signature 1~50 등) | 민감 서술 텍스트를 받는 쓰기 API 에 DB 백스톱. 입력 상한 합계 약 13KB(한글 3바이트) |
| 3 | `sex: "M|F|null"` | `"남|여|null"` 라벨, 원값 변환 규칙은 `student_contact.SEX_LABEL` 과 동일(`'0'`=남, 그 외 비어있지 않음=여) | 학사 `sex_code` 원값은 `M/F` 가 아니다(201·employment_report.py). rev 1 대로면 항상 오변환 |
| 4 | 학년 출처 `dc.student.grade` | `student_contact.ACADEMIC_GRADE`(학사 `stu_schgr`) 우선, 폴백 `dc.student.grade` | `student_contact.py` 주석: `dc.student` 는 첫 로그인 값에서 멈춘다. 이미 있는 상수를 재사용 |
| 5 | 이름 출처 불명확 | `student_login_source.name` 우선, 폴백 `dc.person.name`. 서명 비교도 같은 스냅샷 이름과, 양쪽 공백 전부 제거 | 학사 정본 이름이 서류 이름. 학사 행이 없는 fixture 학생도 동작 |
| 6 | prefill 과 POST 가 각자 계산 | 스냅샷 조립 함수 1개를 공유 | 모달에 보인 값과 저장값이 달라지는 것을 막는다(재생성 금지) |
| 7 | `manager.kind` 에 `null` 허용 | `manager` 자체가 `null` 또는 `kind` 필수 객체 | 담당자 성명만 있고 구분이 없는 반쪽 입력을 계약에서 제거 |
| 8 | 캐시 헤더 언급 없음 | prefill·GET form `Cache-Control: no-store`, 로그·알림에 본문 금지 | 심리 관련 민감정보(비상연락처·경위·특이사항). 목록은 이미 `no-store` |
| 9 | GET form 권한 검사 순서 미기재 | `role()` 통과 후 sender/recipient 조건 — 학생 403, 제3 상담사 404 | `role()` 은 `counsel.7` 메뉴권한 + career/psych 로 제한한다. 다른 역할 교직원이 id 만으로 접근하는 경로 차단 |
| 10 | `hasForm` 을 목록에만 | 공통 `SELECT` 상수에 넣어 목록·POST·transition 응답이 같은 shape | 같은 행 DTO 가 응답마다 키가 달라지면 프론트 스토어가 깨진다 |
| 11 | 기존 테스트 영향 미기재 | `test_psych_referrals.py` `create()` 헬퍼에 유효 form 기본값 추가 | form 필수화로 기존 테스트 전부 422 가 된다 |
| 12 | rollback 문구만 | 완전 제거 DDL 순서 기재 | forward-only 이지만 절차는 남긴다 |

`DB_SCHEMA.md` 변경 불필요(새 테이블 없음, 기존 엔티티 열 추가). `DB.md` §8-3 이관 대장 변경 없음.

## 3. 주요 query·인덱스 대응

| API | query | 인덱스 | 판단 |
|---|---|---|---|
| `GET /psych-referrals/form-prefill` | `student_access`(alias/intg_uid) + `student_login_source WHERE intg_uid=%s LIMIT 1` | dc.student PK·person alias, academic.usr_inf intg_uid 점조회 | advisor_assignments.py 와 같은 점조회 경로. 모달 1회 |
| `POST /psych-referrals` | 스냅샷 1회 + 기존 lock·중복검사·INSERT | `psych_referral_open_student` | 열 2개 추가뿐 |
| `GET /psych-referrals/{id}/form` | PK + sender/recipient 조건 | PK | 1행 |
| `GET /psych-referrals` | 기존 + `referral_form IS NOT NULL` | `psych_referral_sender`·`_recipient` | 본문을 가져오지 않음(TOAST 미접근). 새 인덱스 불필요 |

8천 명 규모에서 연계는 수십~수백 건/년. 성능 위험 없음.

## 4. 위험·migration·rollback

- **잠금·재작성:** nullable·기본값 없는 `ADD COLUMN` 은 카탈로그만 바꾼다. 세 CHECK 추가는 ACCESS EXCLUSIVE 하에 기존 행 스캔이 필요하지만 행 수가 매우 적어 즉시 끝난다 — `NOT VALID`+`VALIDATE` 분리는 불필요. `lock_timeout 3s` 로 대기열 폭주 방지.
- **기존 행:** 두 열 모두 NULL → `(NULL IS NULL)=(NULL IS NULL)` 참, object·size CHECK 는 `IS NULL OR` 로 통과. backfill 없음.
- **트리거:** `UPDATE OF` 대상 열이 UPDATE SET 에 없으면 발동하지 않는다. 104·106 류 fixture 퇴역 스크립트는 DELETE 라 무관.
- **경쟁 상태:** 기존 advisory lock + 부분 unique 인덱스가 중복 연계를 막는다. 의뢰서는 같은 INSERT 에 들어가므로 별도 경쟁 없음.
- **권한:** 새 GRANT 없음(067 의 INSERT/UPDATE/SELECT). 트리거 함수는 `SET search_path = pg_catalog`.
- **Rollback:** 앱 되돌리기로 충분(열은 읽히지 않음). 단, 새 앱이 form 을 필수로 받으므로 앱만 롤백하면 그 사이 생긴 행은 의뢰서가 남은 채 정상 행으로 계속 동작한다 — 무해.
- **개인정보:** 상담사가 학생 동의를 받아 대리 입력하는 서류다. 전자서명 법적 효력·원본 보관 기간은 업무 결정 사항이지만 이번 승인을 막지 않는다(사용자가 「동의해야 넘어가게」만 요구). 보존·파기 정책은 `DB.md` §9 에 기존 개인정보 보존 미결과 함께 다룰 대상으로 팀장이 판단.

## 5. JSON 호환성 테스트 항목

- 목록·POST·transition 응답 행: 기존 키 전부 + `hasForm: boolean`. 기존 키·type 변경 없음.
- prefill: `{name: str, studentNo: str, sex: "남"|"여"|null, college: str|null, dept: str|null, grade: int|null}` 정확히 6키.
- GET form: `{form: {student{6키}, emergencyPhone: str, background: str, notes: str, manager: obj|null, studentSignature: str, senderName: str}, consentedAt: ISO str}`.
- 프론트 `src_admin/data/psychReferrals.ts` 의 행 타입에 `hasForm` 추가, `sendReferral` 시그니처에 form 추가 — 셀렉터 동기 유지.
- 나머지는 `work-order.md` §7 목록 그대로.

## 6. 실행 순서(구현자 = 팀장 대행)

1. `backend/migrations/210_psych_referral_consent_form.sql` 을 §4 그대로 작성 → `_test` DB 에 적용, 트리거·CHECK 테스트.
2. `psych_referrals.py`: 스냅샷 조립 함수(SEX_LABEL·ACADEMIC_GRADE 재사용) → `form-prefill` → `Create.form` 중첩 모델·서명 검사·INSERT → `GET …/{id}/form` → 공통 `SELECT` 에 `hasForm`. 라우트 순서 주의: `/psych-referrals/form-prefill` 은 `/{referral_id}` 계열과 경로 길이가 달라 충돌 없음.
3. `test_psych_referrals.py` 헬퍼 갱신 + §7 계약 테스트 → pytest(기존 실패 4건 제외 규칙 유지).
4. `src_admin/data/psychReferrals.ts` → `PsychReferrals.tsx` 의뢰서 모달·열람 모달. `npx tsc -b`.
5. 로컬 Docker 반영 후 ego-browser 로 전후 네트워크(모달 열 때 prefill 1회, 목록 응답 크기 불변) 확인.
