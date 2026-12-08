-- 상담 가능 시간대의 날짜별 예외(2026-12-08 사용자 지시 · 0036).
-- 머리 행이 있으면 그 날짜는 구간 행만 가능(구간 0개 = 그날 상담 안 받음), 없으면 요일 규칙(counsel_schedule_slot).
-- 제한 시간(EXCLUDED)은 예외와 무관하게 계속 적용된다. 버전은 dc.counsel_schedule.version 을 주간 설정과 공유한다.
-- 신규 테이블뿐이라 backfill 없음. 복구는 forward-only — 앱을 되돌리면 이 표는 읽히지 않는다.
SET LOCAL lock_timeout = '5s';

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
