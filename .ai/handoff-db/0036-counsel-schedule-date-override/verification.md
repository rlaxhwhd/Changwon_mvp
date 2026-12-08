# 0036 verification — 상담 스케줄 날짜별 설정

판정: **PASS** (팀장, 2026-12-08)

## 자동 검증

- 새 시험 `test_counsel_schedule_dates.py` 7건 + 기존 `test_counsel_slot_capacity`·`test_availability_fixture_contract`·`test_remaining_migrations` → 20 passed(격리 `_test` DB, migrate+seed 새로 생성).
- 전체 회귀 `scripts/run_regression.py`: 1198 passed / 10 failed / 2 skipped. 실패 10건은 모두 같은 날 변경 전 회귀(`dc_regression_20261208061954_59339e_test`, 12 failed)에도 있던 것 — 이번 변경으로 생긴 실패 0.
- `npx tsc -b` 통과.

## 로컬 Docker

- `npm run docker:up` — 백업·202 적용(`dc.schema_migration` 확인)·빌드·전체 healthy.

## EgoLite 왕복 QA (career_kim, 1920px)

| 동작 | 결과 |
|---|---|
| 화면 진입 | 화면 고유 호출 `GET /counsel-schedules/career_kim` 1회 17ms (변경 전 26ms·0.7KB) |
| 예약 기본 설정: 화요일만 09~12시 2명 | `PUT …/available` 1회 29ms·857B, **새로고침 없음**(변경 전: 저장마다 전체 reload → 부팅 API 8회 재호출) |
| 12/10(목) 날짜 설정 전체 불가능 | `PUT …/dates` 29ms, 「날짜별 설정 · 상담 없음」, `/counsel-slots` 그날 가능 0, 접수함 그날 14:00 신청이 「가능 시간대 밖」 |
| 12/11(금) 10~12시 3명 | `/counsel-slots` 10·11시만 가능, 접수함 시간축 10:00·11:00 `0/3명` + 학생 추가 |
| 이 주 설정 | 지난 날짜 비활성, 서로 다른 날 선택 시 통일 경고, 「주간 기본으로 되돌리기 (2)」로 해제 → 요일 기본 복귀 |
| 콘솔 오류·실패 요청 | 0 / 0 |
| 정리 | career_kim 로컬 데이터 원래 주간 기본(월14-18·수14-17·목14-18·금14-17, 1명)으로 복원, 날짜 예외 0 |

`/metadata` 추가 호출 2회는 기존 `useMetadata` 의 focus 폴링(자동화 창 포커스)이며 이 화면과 무관.
