# 상담 스케줄 날짜별 설정 DB 전환 작업지시서

- 상태: `ASTRA_APPROVED`
- revision: `2` (rev1 → Astra 교정 2026-12-08, 근거는 `architecture-review.md`)
- 담당 구현: 팀장 직접(Claude — 규모가 작아 Sol 대행. 다르게 간 곳은 implementation.md 에 기록)
- 대상 handoff: `.ai/handoff-db/0036-counsel-schedule-date-override/`
- 관련 화면/기능: `/admin/settings/availability`(진로취업·심리상담사 가능 시간대), `/admin/counsel/requests`(신청 접수함 시간축), 학생 상담 신청(`GET /counsel-slots`), 모든 상담 신청·일정 변경·학생 추가(`check_slot` → `check_personal_schedule`)

## 0. 배경(사용자 지시 2026-12-08)

현행 드림캐치 「상담스케줄」(CoMc030L) + 「스케줄 등록」 팝업(CoMcSchdule_pop) 방식을 옮긴다. 현행 팝업은
시간(09~18시)별 `가능/불가능 + 인원`을 **여러 요일에 한 번에** 적용하고, 적용기간(년·월·주·일)으로 특정 주·날짜만 덮어쓴다.
사용자 확정: **주간 기본(요일×시간 표) + 날짜별 예외** 범위만 옮긴다. 가능대상(재학/졸업)·가능학년·객원상담사·30분 단위는 옮기지 않는다.
시간 범위는 지금처럼 **09~17시 시작(마지막 17:00~18:00)** 유지.

## 1. 기존 계약

| 항목 | 경로/값 |
|---|---|
| 원본 mock JSON | 없음 — 날짜별 예외는 신규 계약. 주간 기본은 기존 `backend/seeds/admin/availability.seed.json` 계약 그대로 |
| 현재 loader/selector | `shared/counselOperationsStore.ts` `loadSchedule`·`scheduleOf`·`saveSchedule`, `src_admin/data/availability.ts` `getOpenHours(counselorId, weekday)` |
| localStorage | 없음 |
| 쓰는 화면 | `src_admin/pages/SettingsAvailability.tsx` (요일·시작·종료·인원 한 줄씩 추가) |
| 읽는 화면 | `CounselRequests.tsx`(시간축 `getOpenHours`), 학생 `CareerCounsel`·심리상담(`/counsel-slots`) |
| 기존 API | `GET /counsel-schedules/{identity}`, `PUT /counsel-schedules/{identity}/{available\|excluded}`, `GET /counsel-slots` |
| 기존 table | `dc.counsel_schedule`(version), `dc.counsel_schedule_slot`(요일 반복, kind AVAILABLE/EXCLUDED, capacity 1~20 — 167) |

## 2. 데이터 요구

| 동작 | 읽기/쓰기 | 필드 | 소유자 | 권한 | 생명주기 |
|---|---|---|---|---|---|
| 특정 날짜(들)의 시간을 덮어쓰기 | 쓰기 | 날짜 1~31개, 시간 구간[{start,end,capacity 1~20}] 0~24개(0개 = 그날 상담 안 받음) | 상담 담당자 본인 | 본인·역할 career/psych/professor (기존 `save_schedule` 과 동일) | 저장 = 그 날짜들의 예외 전체 치환, 이력 = `counsel_operation_event` 감사(기존 audit) |
| 날짜 예외 해제(주간 기본으로 되돌리기) | 쓰기 | 날짜 1~31개 | 〃 | 〃 | 행 삭제 + 감사 |
| 날짜 예외 읽기 | 읽기 | 오늘(KST) 이후 예외 | 〃 | 기존 GET 과 동일 | — |
| 판정 | 읽기 | 날짜 예외가 있으면 그날은 예외 구간만 가능, 없으면 기존 요일 규칙. EXCLUDED(교수 제한일정)는 예외와 무관하게 계속 적용 | — | — | — |

## 3. 재사용 판정

- 판정: `CREATE_TABLE_AND_API` (+ 기존 GET DTO 키 추가, 판정 함수 2곳 확장)
- 근거: 요일 반복 행(`counsel_schedule_slot`)은 `weekday NOT NULL` 이라 날짜 의미를 담을 수 없다. 날짜 예외는 cardinality(상담사×날짜×구간)·생명주기(지난 날짜는 의미 없음)가 다르다. 「그날 상담 안 받음」(구간 0개)을 표현하려면 날짜 머리 행이 따로 있어야 한다.
- 재사용: `dc.counsel_schedule.version`(낙관적 잠금 공유 — 주간·날짜 저장 모두 같은 version 을 올린다), advisory lock 키 `counsel:{uid}`, `audit()`, `staff_row()`.
- 새 테이블 2개(머리·구간).

## 4. DDL — `backend/migrations/202_counsel_schedule_date.sql`

```sql
-- 상담 가능 시간대의 날짜별 예외(2026-12-08 사용자 지시 · 0036).
-- 머리 행이 있으면 그 날짜는 구간 행만 가능(구간 0개 = 그날 상담 안 받음), 없으면 요일 규칙(counsel_schedule_slot).
-- 제한 시간(EXCLUDED)은 예외와 무관하게 계속 적용된다. 버전은 dc.counsel_schedule.version 을 주간 설정과 공유한다.
-- 신규 테이블뿐이라 backfill 없음. 복구는 forward-only — 앱을 되돌리면 이 표는 읽히지 않는다.
CREATE TABLE dc.counsel_schedule_date (
  staff_uid text NOT NULL REFERENCES dc.counsel_schedule(staff_uid),
  slot_date date NOT NULL,
  PRIMARY KEY (staff_uid, slot_date)
);
CREATE TABLE dc.counsel_schedule_date_slot (
  staff_uid text NOT NULL,
  slot_date date NOT NULL,
  start_time time NOT NULL,
  end_time time NOT NULL,
  capacity smallint NOT NULL CHECK (capacity BETWEEN 1 AND 20),
  CHECK (start_time < end_time),
  PRIMARY KEY (staff_uid, slot_date, start_time),
  FOREIGN KEY (staff_uid, slot_date) REFERENCES dc.counsel_schedule_date(staff_uid, slot_date) ON DELETE CASCADE
);
CREATE INDEX ix_counsel_schedule_date_day ON dc.counsel_schedule_date(slot_date);
GRANT SELECT,INSERT,DELETE ON dc.counsel_schedule_date,dc.counsel_schedule_date_slot TO dc_app;
```

- `capacity` 는 167 의 `counsel_schedule_slot.capacity` 와 같은 `smallint`(rev2). UPDATE 권한은 주지 않는다 — 저장은 「삭제 후 삽입」 치환뿐이다(035 슬롯과 같은 GRANT 형식).
- backfill 없음(신규). 복구: forward-only — 앱을 되돌리면 테이블은 읽히지 않을 뿐 판정은 종전(요일 규칙)으로 돌아간다.
- 겹침·정시·범위 검사는 API 에서(기존 요일 슬롯과 같은 방식, §6). DB 에 시각 CHECK 를 더 걸지 않는다(요일 표와 같은 수준 유지).

## 5. Query와 인덱스

| API/동작 | 규모·빈도 | 쿼리 | 인덱스 |
|---|---|---|---|
| `GET /counsel-slots`(학생 주간 예약) | 학생 화면 진입·주 이동마다, 5~14일 | `SELECT d.staff_uid,d.slot_date,s.start_time,s.end_time,s.capacity FROM dc.counsel_schedule_date d LEFT JOIN dc.counsel_schedule_date_slot s USING(staff_uid,slot_date) WHERE d.slot_date>=%s AND d.slot_date<%s` 1회 추가 | `ix_counsel_schedule_date_day`, 구간은 PK |
| `check_personal_schedule`(신청·변경·추가 쓰기) | 쓰기당 1회 | **한 번에(rev2):** `SELECT (SELECT capacity FROM dc.counsel_schedule_date_slot s WHERE s.staff_uid=d.staff_uid AND s.slot_date=d.slot_date AND s.start_time<=%(start)s AND s.end_time>=%(end)s ORDER BY s.start_time LIMIT 1) AS capacity FROM dc.counsel_schedule_date d WHERE d.staff_uid=%(uid)s AND d.slot_date=%(date)s` — 행 없음 = 예외 없음, 행 있고 capacity NULL = 409, 값 = 인원 | 머리 PK, 구간 PK 앞 2열 |
| `GET /counsel-schedules/{id}` | 설정·접수함 진입 1회 | `WHERE d.staff_uid=%s AND d.slot_date >= %s`(파이썬 KST 오늘) 머리 LEFT JOIN 구간 `ORDER BY d.slot_date, s.start_time` | PK |
| `PUT …/dates` | 상담사 설정 저장 | advisory lock → version 비교 → `counsel_schedule` upsert(version+1, **머리 INSERT 보다 먼저** — FK) → `DELETE 머리 WHERE staff_uid=%s AND slot_date = ANY(%s)`(CASCADE) → (slots ≠ null 이면) 머리·구간 INSERT(`executemany` 또는 `unnest`, 최대 31×9행) | PK |

- 규모: 담당자 수십 명 × 앞으로의 예외 날짜 수십 개 — 표 전체가 수천 행 이하다. `ix_counsel_schedule_date_day` 는 `/counsel-slots` 범위 조회용이며 그 외 인덱스는 더하지 않는다.
- 지난 날짜 행은 지우지 않는다(감사·판정 영향 없음 — `check_slot` 이 과거 시각을 422 로 막고 GET 은 오늘 이후만 준다).

## 6. API 계약

| method/path | request | response | 권한 | 오류·동시성 |
|---|---|---|---|---|
| `GET /counsel-schedules/{identity}` | — | 기존 `{version, available, excluded}` + **`dates: [{date:'YYYY-MM-DD', slots:[{start:'HH:MM', end:'HH:MM', capacity}]}]`** (오늘 KST 이후, 날짜순, 구간 시작순. 구간 0개 = 그날 휴무) | 기존과 동일 | — |
| `PUT /counsel-schedules/{identity}/dates` | `{expectedVersion:int≥0, dates:[date] 1~31 중복 금지, slots:[{start,end,capacity 1~20}] 0~24 \| null}` — `null` = 예외 해제 | 갱신된 schedule DTO(위 GET 과 같은 모양) | 본인, role career/psych/professor | 403(역할), 404(타인), 409 version 불일치, 422(지난 날짜·겹침·정시 아님·dates 중복/개수). 같은 advisory lock + `counsel_schedule.version+1`. 감사 `audit(entity='SCHEDULE', action='DATES')` |

- 라우트 순서: `/dates` 를 `/{kind}`(Literal) 보다 먼저 등록한다(아니면 `{kind}` 가 먼저 잡혀 422).
- 이미 잡힌 예약이 있는 시간을 닫아도 기존 신청은 그대로 둔다(주간 저장과 같은 정책).
- **요청 모델(rev2):** `Strict` 상속. `dates: list[date] = Field(min_length=1, max_length=31)`, `slots: list[DateSlot] | None = Field(max_length=24)` — **기본값 없이 필수·null 허용**(키를 빠뜨려 실수로 해제되는 일을 막는다. 빈 배열 `[]` = 휴무, `null` = 해제). `DateSlot = {start: time, end: time, capacity: int 1~20}`, tz 없는 시각.
- **422 항목(rev2 확정):** ① dates 중복 ② dates 중 하나라도 `< KST 오늘`(오늘은 허용) — 해제(null)에도 같은 규칙 ③ 구간 시각이 정시가 아님(`minute/second/microsecond ≠ 0`) ④ 구간이 09:00~18:00 밖(`start < 09:00` 또는 `end > 18:00` — `/counsel-slots` 가 9~17시만 내므로 밖의 구간은 저장돼도 영영 안 보인다) ⑤ 구간끼리 겹침(시작순 정렬 후 `a.end > b.start`, 맞닿음은 허용 — 주간과 같은 규칙) ⑥ 개수(dates 0·32개, slots 25개). 같은 메시지 문구는 기존 `'시간대가 중복되거나 겹칩니다.'` 를 재사용해도 된다.
- **KST 오늘** = 파이썬 `datetime.now(ZoneInfo('Asia/Seoul')).date()`. DB `current_date` 를 쓰지 않는다(세션 TimeZone 을 고정하지 않는다 — `db.py` 에 설정 없음). GET 필터와 PUT 검증이 같은 값을 쓰도록 한 함수로 둔다.
- 감사: `audit(conn,user,'SCHEDULE',uid,'DATES',before,after)` — before/after 는 기존 주간 저장과 같은 전체 DTO(`dates` 포함). `counsel_operation_event.action` 에 CHECK 가 없어 DDL 변경 불필요.
- `schedule_dto` 에 `dates` 가 붙으므로 기존 `PUT …/{available|excluded}` 응답·감사에도 `dates` 가 함께 실린다(의도된 동작 — 스토어가 응답 전체로 교체하므로 오히려 맞다).
- 노출: `GET /counsel-schedules/{identity}` 는 기존처럼 로그인 사용자 누구나 읽는다(학생 포함). 새로 노출되는 것은 담당자의 휴무·가능 날짜뿐이라 기존 정책을 유지한다.

## 7. 판정 변경

- `public_slots`: 담당자·날짜에 예외 머리가 있으면 `covering = 그 날짜 구간 중 start<=begin AND end>=end`, `capacity = covering.capacity`, 없으면 불가. 예외가 없으면 기존 요일 규칙 그대로. EXCLUDED 검사·학생 중복·인원 검사는 그대로.
- `check_personal_schedule`: EXCLUDED 409 → (예외 머리 있으면) 구간 covering 없으면 409 `'담당자의 가능 시간대 밖입니다.'`, 있으면 그 capacity → (없으면) 기존 요일 로직.
- **우선순위 명시(rev2):** 날짜 예외는 「요일 AVAILABLE 행이 하나도 없는 담당자」(= 종전 「제한 없음, 한 시각 1명」)에게도 적용된다. 즉 판정 순서는 `EXCLUDED → 날짜 예외 → 요일 AVAILABLE 유무 → 요일 covering`. `public_slots` 도 같은 순서로 `positive` 검사보다 날짜 예외를 먼저 본다.
- `public_slots` 구현: 날짜 범위 쿼리 1회 결과를 `{(staff_uid, slot_date): [구간…]}` 로 미리 나눠 둔다(LEFT JOIN 의 구간 NULL 행 = 빈 리스트). 담당자×일×시간 루프 안에서 쿼리하지 않는다.
- **다시간 신청(일정 변경으로 생긴 13~15시 등)은 한 구간이 통째로 덮어야 한다** — 요일 규칙과 같다. 그래서 화면의 「시간 표 → 구간」 변환은 **연속하고 인원이 같은 시각을 한 구간으로 합쳐** 보낸다(09·10·11시 2명 → `09:00~12:00 2명`). 인원이 다른 이웃 시각에 걸친 다시간 일정은 409 가 된다(주간 규칙과 동일, 이번 범위에서 바꾸지 않음).
- 프론트 `getOpenHours(id, date)` 도 같은 순서: 그 날짜 예외가 있으면 예외 구간만(빈 배열이면 시각 없음), 없으면 기존 요일 계산. ⚠️ 기존 `getOpenHours` 는 요일 AVAILABLE 이 하나도 없을 때 빈 목록을 주지만 서버는 「전부 가능·1명」으로 본다 — 기존 불일치이며 이번 범위에서 바꾸지 않는다(implementation.md 에 남긴다).

## 8. 구현 파일

- DDL: `backend/migrations/202_counsel_schedule_date.sql`
- API: `backend/app/counsel_operations.py` (`schedule_dto`·`save_dates` 신설·`public_slots`·`check_personal_schedule`)
- frontend: `shared/counselOperationsStore.ts`(`dates` 타입·`saveScheduleDates`), `src_admin/data/availability.ts`(`getOpenHours(id, date)` 날짜 인식, 시간 표 ⇄ 구간 변환·요일/날짜 저장), `src_admin/pages/SettingsAvailability.tsx` 전면 교체(주간 캘린더 + 설정 모달), `CounselRequests.tsx` 호출 1곳(요일 → 날짜)
- 화면 저장 후 `window.location.reload()` 를 없앤다 — PUT 응답으로 스토어가 갱신되므로 다시 그리기만 한다(저장마다 부팅 API 8회 재호출 제거).
- 문서: `SPEC.md` 가능 시간대 화면, `CLAUDE.md` 이벤트 표 1행

## 9. 자동 검증 게이트

- `backend/tests/test_counsel_schedule_dates.py`(새): 저장·해제·DTO 모양, 휴무일(구간 0) → `/counsel-slots` 전부 불가·`check_slot` 409, 예외 날만 다른 인원 적용, 예외 없는 날은 요일 규칙 유지, EXCLUDED 와 공존, 409 version, 422(지난 날짜·겹침·정시 아님·중복 날짜·32개), 403/404 권한
  - rev2 추가: ① **version 공유** — 날짜 저장 뒤 옛 version 으로 주간 `PUT …/available` 이 409, 반대도 409 ② 요일 AVAILABLE 이 **없는** 담당자에게 휴무 예외 → 그날만 불가, 다른 날은 종전대로 가능 ③ 09:00 이전·18:00 이후 구간 422 ④ `slots` 키 누락 422(null 과 구분) ⑤ 해제(null) 후 GET `dates` 에서 사라지고 판정이 요일 규칙으로 돌아옴 ⑥ 오늘 날짜 저장 허용 ⑦ 같은 날짜 재저장은 치환(구간 수가 줄어든다) ⑧ 다시간(2시간) `check_slot` 이 한 구간에 덮이면 통과, 두 구간에 걸치면 409
  - 테스트는 기존 `test_counsel_slot_capacity.py` 처럼 `db` 픽스처 트랜잭션 안에서 하고 롤백한다. API 왕복 테스트가 커밋한다면 해당 담당자의 머리 행을 끝에 지운다(CASCADE).
- 기존 `test_counsel_slot_capacity.py`·`test_remaining_contract.py::test_availability_fixture_contract` 통과
- `npx tsc -b`, 로컬 Docker 반영 후 EgoLite 왕복 QA: 설정 저장 → 접수함 시간축·학생 예약 화면 반영
