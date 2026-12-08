# 0036 architecture-review — 상담 가능 시간대 날짜별 예외

- 리뷰어: Astra(DB 설계 리뷰) · 2026-12-08
- 대상: `work-order.md` rev1(팀장) → **rev2 로 직접 교정**
- **판정: ASTRA_APPROVED** — 승인 revision = **rev2**. 사용자 결정 필요 항목 없음.
- 마이그레이션 **202 하나**(`202_counsel_schedule_date.sql`, 마지막 적용 파일 201 확인). DB 에 적용·쓰기한 것 없음, 코드 구현 없음.
- 확인한 원본: `backend/app/counsel_operations.py`(`public_slots`·`staff_row`·`audit`·`Slot`·`Schedule`·`schedule_dto`·`save_schedule`·`check_personal_schedule`), `backend/app/counsel.py` `check_slot`(호출처 4곳: L250·331·380·405), 마이그레이션 035·167, `tests/test_counsel_slot_capacity.py`, `tests/contracts/test_remaining_contract.py::test_availability_fixture_contract`, `src_admin/data/availability.ts`, `shared/counselOperationsStore.ts`, `backend/requirements.txt`(fastapi 0.141 · pydantic v2 · psycopg 3.3).
- 도구: graft 대신 grep 으로 `check_personal_schedule`·`counsel_schedule` 참조를 확인(백엔드 외부 참조는 `counsel.py` 한 곳, `staff.py` 는 `audit`·`staff_row` 만 import). Atlas 없음. ECC `database-reviewer` 는 별도 호출하지 않고 같은 렌즈로 직접 검토. 표가 수천 행 이하라 EXPLAIN 측정은 생략했다.

## 1. rev1 사실 검증

| rev1 주장 | 판정 | 보충 |
|---|---|---|
| 요일 행은 날짜 의미를 못 담는다 → 새 표 | 맞음 | `weekday NOT NULL`·UNIQUE 에 날짜가 없다. 「그날 휴무」(구간 0개)는 머리 행 없이는 표현 불가 → 머리/구간 2표가 맞다. JSONB 1표 대안은 covering 조회를 인덱스로 못 탄다 |
| version·advisory lock 공유 | 맞음 | `check_slot` 이 `counsel:{staff_uid}` 락을 쥐고 `check_personal_schedule` 을 부른다 → 날짜 저장과 예약 판정이 직렬화된다. version 공유는 주간·날짜를 한 화면에서 편집하므로 lost update 를 막는 올바른 선택(대가: 두 PUT 이 서로 409 를 낼 수 있음 → 스토어가 응답 DTO 로 version 을 교체하면 문제없음) |
| 035 GRANT 형식 | 맞음 | 035 는 슬롯 표에 `SELECT,INSERT,DELETE` 만 준다. 같은 형식으로 맞췄다(공백만 통일) |
| `/dates` 를 `/{kind}` 보다 먼저 | 맞음 | Starlette 는 경로 패턴으로 먼저 고르고 그 뒤 Literal 검증을 하므로, 뒤에 두면 `kind='dates'` 422 가 된다 |
| `public_slots` 추가 쿼리 1회 | 맞음 | 범위 조회 1회 + 파이썬 dict 분할. 루프 안 쿼리 금지를 명시했다 |
| 기존 계약 테스트 영향 없음 | 맞음 | `test_availability_fixture_contract` 는 `response.json()['available']` 만 비교한다 → `dates` 키 추가는 깨지 않는다 |
| 예외 날 EXCLUDED 유지 | 맞음 | 판정 순서 문구만 보강(§2-3) |

## 2. 교정한 설계와 근거

1. **`capacity smallint`** — 167 의 요일 표와 타입을 맞췄다. 두 표의 인원을 같은 코드 경로가 다룬다.
2. **`check_personal_schedule` 1회 조회** — 「머리 EXISTS + covering」 2왕복을 스칼라 서브쿼리 1회로 합쳤다(행 없음/NULL/값 3상태). 모든 상담 신청·변경·추가 쓰기 경로가 지나므로 왕복을 늘리지 않는다.
3. **우선순위 명시** — rev1 은 「요일 AVAILABLE 행이 하나도 없는 담당자」(종전: 제한 없음·1명)에게 날짜 예외가 먹는지 모호했다. 현재 코드는 `configured` 검사가 먼저라 그대로 붙이면 예외가 무시된다. 순서를 `EXCLUDED → 날짜 예외 → AVAILABLE 유무 → covering` 으로 고정했다.
4. **요청 모델과 422 항목 확정** — `slots` 를 **필수·null 허용**으로 해 키 누락(422)과 해제(null)를 구분했다. 09:00~18:00 범위 검사를 추가했다: `/counsel-slots` 는 9~17시만 내므로 범위 밖 구간은 저장돼도 화면에 영영 나타나지 않는 죽은 데이터가 된다. 겹침 규칙은 주간과 동일(맞닿음 허용).
5. **KST 오늘 = 파이썬 계산** — `db.py` 가 세션 TimeZone 을 고정하지 않아 `current_date` 는 서버 설정에 따라 UTC 날짜가 될 수 있다. 기존 `check_slot`·`public_slots` 처럼 `ZoneInfo('Asia/Seoul')` 를 쓴다. GET 필터·PUT 검증이 한 함수를 공유.
6. **저장 순서** — `counsel_schedule` upsert 가 머리 INSERT 보다 먼저여야 FK 가 성립한다(첫 저장 담당자는 `counsel_schedule` 행이 없다).
7. **다시간 일정과 구간 병합** — `check_slot` 은 일정 변경으로 생긴 13~15시 같은 긴 일정도 검사하며, covering 은 「한 구간이 통째로 덮음」이다. 화면이 시간 표를 1시간 구간 여러 개로 보내면 2시간 일정이 409 가 된다 → 「연속·같은 인원 시각은 한 구간으로 합쳐 보낸다」를 프론트 계약으로 넣었다.

## 3. 예상 주요 query 와 인덱스

| 경로 | 빈도 | 쿼리 | 인덱스 |
|---|---|---|---|
| `GET /counsel-slots` | 학생 예약 화면 진입·주 이동 | 머리 `slot_date ∈ [start, start+days)` LEFT JOIN 구간 1회 | `ix_counsel_schedule_date_day` + 구간 PK |
| `check_personal_schedule` | 상담 쓰기마다 | 머리 PK 1행 + 스칼라 서브쿼리(구간 PK 앞 2열 범위) | 두 PK |
| `GET /counsel-schedules/{id}` | 설정·접수함 진입 | `staff_uid=? AND slot_date>=오늘` | 머리 PK |
| `PUT …/dates` | 상담사 저장(드묾) | 락 → version → upsert → `DELETE … slot_date=ANY(?)`(CASCADE) → INSERT ≤31×9 | 두 PK |

규모: 담당자 수십 × 미래 예외 수십 → 수천 행 이하. 추가 인덱스 불필요. 지난 날짜 행은 남겨도 판정·GET 에 영향 없다(정리 작업 불필요).

## 4. 위험·migration·rollback

- **additive**: 새 표 2개·인덱스 1개·GRANT. 기존 표 변경 없음, 잠금 영향 없음. 재실행은 마이그레이션 러너 이력으로 막힌다(035·167 과 같이 `IF NOT EXISTS` 없이 작성).
- **rollback**: forward-only. 앱만 되돌리면 표는 읽히지 않고 판정은 요일 규칙으로 돌아간다. 이미 저장된 휴무 예외가 무시되어 그날 예약이 열리는 것이 유일한 영향 — 되돌릴 때 상담사에게 알릴 것.
- **동시성**: 저장과 예약 판정이 같은 advisory lock → 휴무 저장 직후 그 날짜 신청이 끼어드는 경쟁 없음. 이미 잡힌 예약은 유지(주간과 같은 정책).
- **권한**: 쓰기 = `require_staff` + `staff_row(own=True)`(타인 404) + 역할 career/psych/professor(403). 읽기는 기존 GET 정책 유지(학생도 읽음 — 새로 노출되는 건 담당자의 가능·휴무 날짜뿐, 개인정보 아님).
- **기존 불일치(범위 밖)**: 프론트 `getOpenHours` 는 요일 AVAILABLE 이 없으면 빈 목록, 서버는 「전부 가능·1명」. 이번에 고치지 않고 implementation.md 에 기록.

## 5. JSON 호환성 테스트 항목

- `test_availability_fixture_contract` 그대로 통과(`available` 모양 불변, `capacity` 포함).
- 새 테스트에서 GET DTO 모양 고정: `{version:int, available:[…], excluded:[…], dates:[{date:'YYYY-MM-DD', slots:[{start:'HH:MM', end:'HH:MM', capacity:int}]}]}`. 휴무일은 `slots: []`(키 생략 금지), 날짜순·시작순.
- `PUT …/dates` 응답이 GET 과 같은 모양.
- 프론트 `Schedule` 타입에 `dates` 추가(스토어 기본값 `dates: []` 는 이미 들어가 있음 — `scheduleOf`).

## 6. 실행 순서(구현자)

1. `202_counsel_schedule_date.sql`(work-order §4 rev2 그대로) → 로컬 DB 적용.
2. `counsel_operations.py`: KST 오늘 함수 → `schedule_dto` 에 `dates` → `DateSlot`·`ScheduleDates` 모델 → `save_dates`(라우트를 `save_schedule` **위에** 등록) → `check_personal_schedule`(§7 순서, 1회 조회) → `public_slots`(범위 1회 + dict).
3. `test_counsel_schedule_dates.py`(§9 + rev2 추가 8항) → 기존 `test_counsel_slot_capacity.py`·계약 테스트 회귀.
4. 프론트: 스토어 타입·`saveScheduleDates`(응답 DTO 로 교체) → `availability.ts` `getOpenHours(id, date)`·시간표⇄구간 변환(연속·같은 인원 병합) → `SettingsAvailability.tsx` → `CounselRequests.tsx` 호출 1곳. 저장 후 `reload()` 제거.
5. `npx tsc -b` → `npm run docker:up` → EgoLite: 설정 저장 → 접수함 시간축·학생 예약 화면 반영, 저장 1회당 요청 수(부팅 API 재호출 없음) 확인.
6. 문서: `SPEC.md` 가능 시간대 화면, `CLAUDE.md` 이벤트 표 1행. `DB_SCHEMA.md` 는 상담 스케줄 표를 다루지 않아 변경 없음.
