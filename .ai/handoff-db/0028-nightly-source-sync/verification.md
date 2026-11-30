# 0028 verification — 팀장 게이트 (2026-11-30)

판정: **PASS (로컬)** — T1~T9 통과. T10(서버)은 사용자 확인 후 별도 진행.

## 확인한 것

- **T1~T6·T8**: Sol 기록(`implementation.md`) 확인. 전체 회귀 10 failed / 991 passed / 2 skipped, FAILED 집합이 기준선과 같다.
- **T7**: `npx.cmd tsc -b` 0. ego-browser(로컬 Docker, round-17)
  - 로컬 DB 에 ECO `manual` FAILED(`SOURCE_UNREACHABLE`) 1행을 시드했다. 남겨 두며 확인 처리됨.
  - 시스템 관리자: 진입 시 모달 1회, 항목 1개, 「이뤄드림 비교과 · 수동 <시각> — 원천 서버에 연결하지 못했습니다」. alerts GET 1회.
  - 확인 → ack POST 1회, 모달 닫힘. 새로고침해도 모달 없음.
  - 진로상담사: alerts 요청 0.
  - 콘솔 오류 0, 실패 요청 0.
- **T9 실제 원천 로컬 실측**: 컨테이너 `dreamcatch-sync:0028-local`, compose 내부망, 읽기 전용, 비루트.
  - **업체 메타 1회** — 팀장 실행. 두 뷰 11·54컬럼, 매핑 밖 타입 0, `vendor_view_columns.json` 고정.

| 실행 | 학사 바뀐 행 | 학사 공개 | 학사 WAL | 이뤄드림 | 이뤄드림 WAL |
|---|---|---|---|---|---|
| daily `--dry-run` | 계획만(ORG +1, USR +35/−34) | — | — | — | — |
| daily | ORG +1, USR +35/−34, 나머지 unchanged, 수강 not_in_plan | 1.0초 | 584,272 B | 첫 사본: 프로그램 348·신청서 20,403 삽입, 지급 행 40,665 unchanged | 11,645,824 B |
| daily 같은 날 재실행 | 0 | 0.0초 | 10,224 B | 0 | 8,376 B |
| weekly(수강 포함) | 수강 +1/−0(4,326,227행, 추출 410초) | 29.2초 | 168,352 B | 프로그램 3 갱신, 신청서 +2 | 84,920 B |

  - 0021 전체 교체 공개 WAL 944,575,248 B 대비 weekly 168,352 B. 수강 `n_dead_tup` 0.
  - `dc.source_sync_run` 6행, 모두 SUCCESS.
- **로컬 반영**: `npm run docker:migrate`(백업 `local-before-migrate-20261130031941241.dump`) → 185·186. `npm run docker:up` 전체 healthy.

## 관찰 (조치 불필요 또는 §9)

- 업체 dry-run 출력 요약이 `{}`. dry-run 보고 키가 요약 허용 목록 밖이라 지워진다. 실제 실행 보고는 정상이다. 다음 수정 때 정리한다.
- 전산원 `LECT_OPEN`·`LECT_CAP` 가 새로 보였다. 실측 메타가 추정 명세와 이름·순서·타입·길이·NULL 이 같고 `DATA_LENGTH` 만 비어 있어 `drift_new` 였다 → 명세에 `DATA_LENGTH` 를 채워 고정했다. 176 표 그대로라 마이그레이션은 없다. 로컬 daily 로 첫 복제 160,072·251,399행, 값 대조 통과, 공개 6.0초.
- 미결 #51(FK VALIDATE)·#52(`dc_sync`)·#53(새벽 시각) 등록.

## 남은 것 (T10 서버)

1. 서버 백업.
2. 185·186.
3. API·웹 이미지 교체.
4. sync 이미지 전달.
5. 서버 비밀: `oracle_password`, `eco_vendor.env` 3키, 0400.
6. `/opt/dreamcatch/sync/sync.env`.
7. daily·weekly 수동 실행을 지켜본다.
8. crontab 등록.
9. 다음 날 03:30 SUCCESS 확인.
