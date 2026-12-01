# 0028 verification — 팀장 게이트 (2026-11-30)

판정: **PASS (로컬 T1~T9 및 서버 배포·수동 실행·cron 등록)**. T10의 다음 날 예약 실행 관찰만 대기 중이다.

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

## T10 서버 적용 (2026-11-30)

- `aa5a886` + 프론트 의존성만 추가한 `6608637`까지 빌드·반영, DB185·186. 서버 전체 백업 복원 리허설, 적용 직전 백업·보존/ACL/FK·전체 구조·API 검증을 통과했다. 원본 PG 비밀의 권한은 유지하고 서버 내부 별도 읽기 전용 사본을 uid10001에 제공했다.
- 실제 제한 컨테이너로 리허설/운영 모두 daily·weekly 두 원천 SUCCESS. 운영 수강 4,326,227행 중 추가 1행만 반영, 강의 160,072/251,399행 복제. 업체 프로그램348/신청서20,406 및 지급40,665행 검증·고아0, 기존 업무·점수·로컬 로그인 매핑 보존. 관리자 alerts 실패0/정체0, 학생403. 웹 화면 테스트는 명시적 사용자 지시로 생략했다.
- 사용자 확정 **03:30 KST 월~토 daily/일요일 weekly**를 `/etc/cron.d/dreamcatch-sync`에 등록했다. CRON_TZ/host KST, crond active/enabled, 실행 파일·설정 권한 및 공유 flock 중복 방지를 확인했다. 상세 근거·로그·복구 경계는 [배포 기록](../../../docs/LOCAL_AI_WORKFLOW.md)의 2026-11-30 야간 복제 항목과 서버 `/opt/dreamcatch/ai/nightly-20261130/`에 있다.
- **대기: 2026-12-01 03:30 KST 첫 예약 실행의 실제 SUCCESS 확인.** 수동 성공과 미래 예약 성공을 구분한다. 로그 `/opt/dreamcatch/logs/sync/2026-12-01-daily.log`, 원장 `dc.source_sync_run`의 두 원천 daily를 확인한다. FK VALIDATE·전용 dc_sync 역할은 별도 후속이며, 원천 중계 갱신 시각은 여전히 확인되지 않았다(사용자가 실행 시각을 확정한 것과 구분).

## 첫 예약 실행 관찰 완료 (2026-12-01)

오늘03:30:02 KST cron의 ACADEMIC daily 실행,03:38:44 ECO daily 완료, 두 원천 source_sync_run SUCCESS와 `/opt/dreamcatch/logs/sync/2026-12-01-daily.log` 확인. 이전 T10의 첫 예약 실행 대기는 해소됐다. 수강 제외·지급40665행 유지·관리자 실패/정체0. 같은 날 새 복제 이미지 `competency-20261201`로 중복 배정 보고1줄을 반영했으며 기존03:30/일요일weekly 일정은 유지했다. 새 이미지의 이후 예약 실행은 미관찰이며 원천 상위 갱신 시각 확인과는 별개다.
