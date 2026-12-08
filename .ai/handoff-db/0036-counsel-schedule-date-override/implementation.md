# 0036 implementation — 상담 스케줄 날짜별 설정

상태: **IMPLEMENTED_FOR_LEAD_REVIEW** · 구현: Claude(팀장 직접 — Sol 대행) · 2026-12-08
기준: `work-order.md` rev2 + `architecture-review.md` ASTRA_APPROVED rev2.

## 1. 바뀐 파일

| 파일 | 내용 |
|---|---|
| `backend/migrations/202_counsel_schedule_date.sql` (새) | 승인 DDL 그대로(머리·구간 2표, `capacity smallint`, CASCADE, 날짜 인덱스, GRANT SELECT/INSERT/DELETE) + `SET LOCAL lock_timeout='5s'` |
| `backend/app/counsel_operations.py` | `DateSlot`·`ScheduleDates`(slots 필수·null 허용)·`kst_today()`; `schedule_dto` 에 `dates`(KST 오늘 이후); `PUT /counsel-schedules/{identity}/dates`(`/{kind}` 앞에 등록, lock → version → upsert → DELETE ANY → executemany); `public_slots` 범위 쿼리 1회 + dict, 날짜 예외를 `positive` 보다 먼저; `check_personal_schedule` 서브쿼리 1회, EXCLUDED → 날짜 → 요일 |
| `backend/tests/test_counsel_schedule_dates.py` (새) | 7건: DTO·해제, 휴무일(공개 슬롯·check_slot 409·다음 주 요일 규칙 유지), 예외 인원이 요일 규칙 대체, 요일 행 없는 담당자 + EXCLUDED 공존, version 공유 409, 422 11종(슬롯 키 누락 포함) + 맞닿음 허용, 권한 404·학생 거부 |
| `shared/counselOperationsStore.ts` | `ScheduleDate` 타입, `Schedule.dates`, `saveScheduleDates` |
| `src_admin/data/availability.ts` | `SCHEDULE_HOURS`(9~17)·`HourGrid`, `weekdayGrid`·`dateGrid`·`gridToRanges`(연속·같은 인원 병합)·`saveWeekdayGrid`·`saveDateGrid`, `getOpenHours(id, date)` 날짜 인식. 쓰지 않게 된 `setAvailability`·`addSlot`·`removeSlot` 제거 |
| `src_admin/pages/SettingsAvailability.tsx`·`.css` | 전면 교체 — 「주간 기본 시간」(요일별 요약 + 「예약 기본 설정」 다중 요일 창) + 「주간 일정」(지난주/다음주, 날짜 「설정」, 「이 주 설정」, 「날짜별 설정」 표시) + 설정 창(적용 요일/날짜 칩, 일괄 가능·불가능·인원, 시각별 가능/불가능 + 인원, 주간 기본으로 되돌리기). 저장 후 `location.reload()` 제거 |
| `src_admin/pages/CounselRequests.tsx` | `getOpenHours(counselor.id, selectedDate)` — 날짜 예외가 접수함 시간축에도 반영. 고아가 된 `weekdayOf`·`WeekdayKey` import 제거 |
| `SPEC.md`·`CLAUDE.md` | 화면 규칙·이벤트 표 1행 |

## 2. 승인 설계와 다르게 간 곳

없음. 구현자만 Sol → 팀장(작업지시서 기재대로).

## 3. 남은 제약(범위 밖)

- 프론트 `getOpenHours` 는 요일 기본이 하나도 없을 때 빈 목록(서버는 전부 1명) — 기존 불일치, 화면에는 안내 문구로 표시.
- 이미 잡힌 예약이 있는 시간을 닫아도 기존 신청은 유지(주간 저장과 같은 정책).
- 현행의 가능대상·가능학년·객원상담사·30분 단위·월 적용은 옮기지 않음(사용자 확정).
