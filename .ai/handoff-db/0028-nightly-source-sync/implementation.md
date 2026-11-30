# 0028 implementation — 학사·이뤄드림 원천 매일 새벽 자동 복제

- 상태: **IMPLEMENTED_FOR_LEAD_REVIEW — 단계 1~8** (Sol, 2026-11-30). 단계 1 은 팀장 수락·실측 완료(`backend/eco/vendor_view_columns.json`, rev3 불필요). T7 의 ego-browser 와 T9(로컬 실원천)·T10(서버)은 팀장 몫.
- 기준: `work-order.md` rev2(READY_FOR_SOL) · `architecture-review.md`(ASTRA_APPROVED rev2, 조건부).
- migration: **185** `185_source_sync_run.sql` · **186** `186_eco_vendor_view_copy.sql`. 격리 `*_test` DB 에만 적용했다 — 로컬 `dreamcatch`·서버 미적용.
- 실제 원천 접속: **없음.** Oracle·업체 MySQL 에 dry-run 포함 한 번도 접속하지 않았다(승인 조건 8). 시험은 가짜 소스·가짜 `pymysql`·격리 `*_test` DB 만 썼다. `.env.local`·비밀 파일 내용을 열지 않았다(격리 DB 접속용 `deploy/secrets/postgres_password_local` 은 기존 시험처럼 경로로만 넘겼다). 서버 접속·커밋 없음. CLAUDE.md·RAG_VECTOR.md 무접촉.
- 도구: Graft MCP 가 이 세션에 노출되지 않아 grep 으로 호출자를 확인했다.

## 단계 2~8 요약 (2026-11-30)

### 변경 파일

| 단계 | 파일 |
|---|---|
| 2 | `backend/migrations/185_source_sync_run.sql`(신규) · `backend/migrations/186_eco_vendor_view_copy.sql`(신규, GENERATED 구간) · `backend/scripts/generate_eco_copy_ddl.py`(신규 생성기) · `backend/tests/test_source_sync_migrations.py`(신규 T1·T2) · `backend/tests/contracts/test_core_competency_contract.py`(픽스처가 퇴역한 `eco.roadmap_application` 대신 `eco.vw_eco_roadmap_application` 에 쓰도록 2곳) |
| 3 | `backend/scripts/sync_academic.py`(`SyncAbort`·`--pg-host`·`--plan`·PG 먼저·JVM `-Xmx512m`·해시 다중집합 diff·`on_publish` 훅·dry-run) · `backend/tests/test_academic_sync.py`(T3 6건 + 가짜 원천 SQL 기록) |
| 4 | `backend/scripts/sync_eco_competency.py`(고정문 6개·SSCursor 스트리밍·두 전체 사본·키 diff·지급 행 diff·고아 검사·`--pg-host`·`Abort.failure`·`LazyVendor`) · `backend/tests/test_eco_competency_sync.py`(옛 공개 시험 → T4) · `backend/tests/test_eco_vendor_metadata.py`(가짜 pymysql 에 `cursors`, 옛 SELECT 문 리터럴) |
| 5 | `backend/scripts/nightly_sync.py`(신규) · `backend/tests/test_nightly_sync.py`(신규 T5) |
| 6 | `backend/app/source_sync.py`(신규) · `backend/app/main.py`(라우터 등록 2줄) · `backend/tests/test_source_sync_api.py`(신규 T6) · `backend/tests/contracts/test_source_sync_contract.py` + `fixtures/source_sync_alerts.json`(신규) · `src_admin/data/sourceSync.ts`(신규) · `src_admin/components/SourceSyncAlert.tsx`(신규) · `src_admin/components/Layout.tsx`(마운트 1줄) |
| 7 | `deploy/Dockerfile.sync`(신규) · `backend/requirements-sync.lock`(신규) · `deploy/sync/run.sh`(신규) · `.gitattributes`(`deploy/sync/*.sh` LF 1줄) |
| 8 | `docs/ACADEMIC_SYNC.md` · `docs/CORE_COMPETENCY_DB.md` · 이 문서 |

### T 결과

| T | 시험 | 결과 |
|---|---|---|
| T1 | `test_source_sync_migrations.py` — 빈 DB 001~186 + 재실행 no-op, 186 GENERATED = 생성기 출력, 사본 컬럼 11/54·키 외 NOT NULL·CHECK 0, 184 까지 + 183 데이터 → 185·186 → 지급 행·합산 뷰 동일·옛 표 없음·FK `convalidated=f, condeferrable=t, condeferred=t`, 새 고아 지급 행은 커밋 때 거부 | 통과 |
| T2 | 같은 파일 — `dc_app`: eco 사본·스키마·academic 거부, `source_sync_run` SELECT 만, ack SELECT/INSERT 만, 소유자 UPDATE/DELETE 트리거 거부, CHECK 조합·키 형식 | 통과 |
| T3 | `test_academic_sync.py` — (a)(i) 변경 없음 = 전 뷰 unchanged·(ctid,xmin) 불변·refresh 미호출·훅 1회, (b) 1,000행 중 1행 = 1/1, (c) 3→2 = del 1, 2→4 = ins 2, (d) NULL↔'' = 변경, (e) numeric(3,1) 3.0/3.00 = 변경 아님, (f) DELETE 직후 실패·사후 대조 불일치 → 사본·sync_run 불변(FAILED 기록은 `test_nightly_sync.py::test_t3_f…`), (g) daily 수강 SELECT 없음·보고 이월·이어진 weekly unchanged, (h) 수강 메타만 드리프트 = daily 성공·weekly SCHEMA_DRIFT, (j) 기존 10건 | 16 통과 |
| T4 | `test_eco_competency_sync.py` — (a)(d) 전 컬럼·전 행(WRITING·미지급·학번 이상 포함), 지급 행 = 0026 `validate()` 출력, (b) 재실행 (ctid,xmin) 불변, (c) 신청서 ins1/upd1/del1·프로그램 upd1·지급 행 해당 신청서만, (e)(i) skill_scores·`0000-00-00` → VALUE_INVALID·불변, (f) 키 중복·NULL·0행·20%·컬럼 추가·순서·DATA_TYPE·부호·decimal 스케일·뷰 누락 → 중단 10종, varchar 길이·JSON 파싱 불가 = 보고만, (g) 고정문 6개 순서·컬럼 명시·허용 밖 거부, (h) 고아 → VERIFY_MISMATCH | 통과(기존 검증 시험 포함 파일 전체) |
| T5 | `test_nightly_sync.py` — (a) Oracle 1017·MySQL 1045 → 시도 1 → 다음 실행 시도 0 `SOURCE_AUTH_BLOCKED` → `--rearm-auth` 1회(실패 시 차단 유지, 성공 시 해제), (b) 학사 실패여도 ECO SUCCESS, (c) PG 불가 → 종료 2·시도 0·허용 밖 `--pg-host` 거부, (d) 두 잠금 점유 → SKIPPED·시도 0(ECO 는 실제 `eco.run` 잠금 경로), (e) 표식 문자열 stdout·summary 없음, (f) 허용 밖 summary 키 제거, 분류 13종, dry-run 기록 0·차단 존중 | 21 통과 |
| T6 | `test_source_sync_api.py` + 계약 — career/psych/professor/assistant/학생 GET·POST 403, (a) 미확인 FAILED 최근 20·`totalFailed`·SKIPPED 제외, (b) resolved, (c) 26h·8일 경계(25h59m/26h01m, 7d23h59m/8d1m)·실행 0건 NONE·SKIPPED 만 = 정체, (d) ack 멱등·요청 내 중복·422(형식·0개·51개·추가 키)·404(SUCCESS 실행·없는 실행·현재 아닌 STALE)·새 실행이 생기면 정체 키가 바뀌어 다시 뜸, 계약(FAILED·STALE·STALE NONE 세 변형) | 10 통과 |
| T7 | `npx.cmd tsc -b` 종료 0. 프론트 컴포넌트 시험 러너가 저장소에 없다(vitest 등 없음) — ego-browser 확인은 팀장 | tsc 통과 |
| T8 | 전체 회귀 `scripts/run_regression.py` — 착수 전 기준선 `dc_regression_20261130024544_f0aa5a_test`: 10 failed / 937 passed / 2 skipped. 완료 후 `dc_regression_20261130031428_86765d_test`: **10 failed / 991 passed / 2 skipped, FAILED 집합 동일**(test_api::test_server_pagination_and_aggregates · test_boot_contract 2 · test_counsel_history_menu · test_development_roadmap 2 · test_diagnosis::test_result_access_and_precomputed_not_exposed · test_growth::test_portfolio_projection_has_no_shared_sample_data · test_retire_jiwoo · test_roadmap_generator::test_live_provider_creates_without_fixture_and_records_actual_inputs). 마지막 수정 뒤 관련 파일 재실행 168 통과 | 기준선과 같음 |
| 이미지 | `docker build -f deploy/Dockerfile.sync -t dreamcatch-sync:0028-local backend` 성공(112MB, USER 10001). `--network none` + run.sh 와 같은 제한(read-only·cap drop·user 10001)으로: 모듈 import·JVM 21.0.13·ojdbc 23 로드·고정문 6·뷰 16 확인, PG 없음 → 종료 2 「no source was contacted」. 격리 DB(`src_sync_container_*_test`, 끝나고 DROP)에 두 원천 `SOURCE_AUTH` 를 미리 넣고 `dreamcatch-local_default` 망에서 `--plan daily --pg-host db` → 종료 1, `SOURCE_AUTH_BLOCKED` 2행(원천 비밀 미마운트 — 접속 자체가 불가능한 조건) | 통과 |

### rev2 와 다르게 간 곳·해석한 곳 (팀장 확인)

1. **업체 고정문 수:** rev2 §3-3 은 「이 7개 밖은 실행 거부」라 쓰지만 목록은 1~6 이다. 목록 6개를 그대로 허용 목록으로 했다(`VENDOR_STATEMENTS`, 시험이 6개·순서 고정).
2. **SELECT 컬럼 표기:** 고정문 4·5 의 컬럼은 `vendor_view_columns.json` 순서대로 백틱으로 감쌌다(`` `status` ``·`` `operator` `` 등 예약어 충돌 방지). 문장은 import 시 JSON 에서 만들고 시험이 대조한다.
3. **드리프트 판정 범위:** rev2 목록(DATA_TYPE·decimal 정밀도/스케일·정수 부호) 외에 **datetime 정밀도 변경도 중단**으로 했다(매핑 PG 타입 `timestamp(n)` 이 바뀌면 값이 조용히 반올림되므로). 보고만 하는 것은 COLUMN_TYPE·IS_NULLABLE 의 나머지 차이(문자 길이, enum 값 목록) — `columnTypeChanges` 건수.
4. **JSON 파싱 불가 보고 대상:** `essential_skills`·`target_course_data` 만 센다(`skill_scores` 는 0026 규칙으로 엄격 검증, `program_detail` 은 HTML).
5. **이뤄드림 하한(0행·20%)은 두 사본 각각**에 적용한다(옛 수집기는 지급 신청서 수 기준).
6. **T3(a) 쓰기 0 증거:** `pg_stat_user_tables` 의 `n_tup_ins/del` 대신 공개 전후 **모든 사본 행의 (ctid, xmin) 집합이 같음**으로 확인했다. 통계는 다른 세션에서 지연 반영돼 시험이 불안정하고, (ctid, xmin) 불변은 행 삽입·삭제·갱신이 0 이라는 더 직접적인 증거다. T4(b) 도 같다.
7. **단독 실행과 실행 기록:** `dc.source_sync_run` 은 `nightly_sync.py` 경유 실행만 기록한다(성공은 각 스크립트의 공개 트랜잭션 안 `on_publish` 훅으로). `sync_academic.py`·`sync_eco_competency.py` 를 직접 돌리면 기존 `academic.sync_run`·`eco.sync_run` 만 남는다. 로컬 수동 실행도 `nightly_sync.py --only`(plan=manual)로 하면 기록된다.
8. **실패 코드 세부:** Oracle 17002(thin 드라이버 IO 오류)·MySQL 2013 은 로그인 전이면 `SOURCE_UNREACHABLE`, 접속 후 읽는 중이면 `SOURCE_TIMEOUT`(메시지를 보지 않고 단계로 가른다). `TARGET_ERROR` 의 detail 은 SQLSTATE, `INTERNAL` 의 detail 은 예외 클래스명이다.
9. **PG 포트:** `--pg-port` 기본값을 호스트에 따라 정한다(`127.0.0.1` → 15432, `db` → 5432).
10. **run.sh:** 네트워크명·이미지 태그·서버 PG 비밀 경로는 `/opt/dreamcatch/sync/sync.env`(값 없음)에서 읽는다(rev2 는 자리표시자). `.gitattributes` 에 `deploy/sync/*.sh text eol=lf` 를 더했다(Windows 체크아웃에서 CRLF 가 되면 서버에서 실행 실패). 서버 사본은 `chmod 0755` 가 필요하다.
11. **프론트 시험:** 저장소에 프론트 시험 러너가 없어 T7 은 `tsc -b` 만 했다. 새 CSS 없음 — 모달 안 목록은 기본 `ul/li`, 버튼·힌트는 기존 `admin-btn`·`admin-form-hint`·`admin-form-actions`.
12. **계약 fixture:** 기존 mock 이 없는 새 기능이라 rev2 §3-4 의 응답 예시를 `tests/contracts/fixtures/source_sync_alerts.json`(FAILED·STALE·STALE NONE 세 변형)으로 옮겼다 — 팀장 선승인 대상.
13. **`sync_academic.py --plan`:** 단독 실행에도 `--plan daily|weekly`(기본 weekly = 전체)를 두었다.

### T9 — 팀장이 실행할 로컬 명령 (저장소 루트 PowerShell)

선행: 로컬 `dreamcatch` 에 185·186 적용(백업 포함) — `npm run docker:migrate`. 186 은 옛 `eco.roadmap_application` 을 지우고 지급 행은 남긴다(FK NOT VALID). 이미지 빌드:

```powershell
docker build -f deploy/Dockerfile.sync -t dreamcatch-sync:0028-local backend
```

공통 실행 묶음(원천 비밀·PG 비밀 읽기 전용 마운트, run.sh 와 같은 제한). 이뤄드림 값은 `.env.local` 의 `pro_ip`·`pro_id`·`pro_pw` 세 키만 읽는다:

```powershell
$sync = @('run','--rm','--network','dreamcatch-local_default','--read-only','--tmpfs','/tmp:size=64m',
  '--cap-drop','ALL','--security-opt','no-new-privileges','--user','10001','--memory','1g','--pids-limit','256',
  '-v',"${PWD}/deploy/secrets/oracle_password_local:/run/secrets/oracle_password:ro",
  '-v',"${PWD}/.env.local:/run/secrets/eco_vendor.env:ro",
  '-v',"${PWD}/deploy/secrets/postgres_password_local:/run/secrets/postgres_password:ro",
  'dreamcatch-sync:0028-local','--pg-host','db')
docker @sync --plan daily --dry-run     # 1. 추출·검증·바뀐 행 계획만(PG 쓰기 0, 실행 기록 0)
docker @sync --plan daily               # 2. daily 반영(수강 제외)
docker @sync --plan daily               # 3. 같은 날 재실행 — 전부 unchanged 또는 소수 변경
docker @sync --plan weekly              # 4. weekly(수강 포함)
```

각 실행 출력의 `ACADEMIC …`/`ECO …` 줄에 뷰별 rows·inserted·updated·deleted·`publishSeconds`·`walBytes` 가 나온다(값 없음). 전후 dead tuple:

```powershell
docker exec dreamcatch-dev-db psql -U postgres -d dreamcatch -c "SELECT relname,n_live_tup,n_dead_tup FROM pg_stat_user_tables WHERE relname IN ('dc_v_stu_sugang_inf','dc_v_usr_inf','vw_eco_roadmap_application','vw_eco_roadmap_program_topic','roadmap_application_skill_point') ORDER BY 1"
docker exec dreamcatch-dev-db psql -U postgres -d dreamcatch -c "SELECT source,plan,status,failure_code,started_at FROM dc.source_sync_run ORDER BY started_at"
```

- 인증 실패가 나면 다음 실행은 그 원천에 접속하지 않는다. 비밀을 고친 뒤 `docker @sync --plan daily --rearm-auth ACADEMIC`(또는 ECO) 1회.
- 호스트 venv 로 돌릴 때(이미지 없이): `backend/.venv/Scripts/python.exe backend/scripts/nightly_sync.py --plan daily --dry-run --oracle-url 'jdbc:oracle:thin:@//203.246.1.146:1521/dream' --oracle-user dreamcatch --oracle-password-file deploy/secrets/oracle_password_local --jvm "$env:LOCALAPPDATA/DBeaver/jre/bin/server/jvm.dll" --jdbc $academicJdbc --pg-password-file deploy/secrets/postgres_password_local --vendor-env-file .env.local` (`$academicJdbc` 는 `docs/ACADEMIC_SYNC.md` 와 같다).

### 남은 일 (팀장)

- T7 ego-browser(관리자 팝업 1회·확인·새로고침 무알림·다른 역할 요청 0), T9 로컬 실측과 기록, T10 서버(백업 → 185·186 → 이미지 SHA256 → 비밀 권한 10001 → `docker network ls` 로 `SYNC_NETWORK` 확정 → daily·weekly 수동 1회씩 → crontab).
- `DB.md` §9: `skill_point_application_fk` VALIDATE(서버 첫 성공 후 마이그레이션) · 전용 수집 역할 `dc_sync` · V_BRDB 중계 갱신 시각 확인 후 cron 시각 확정. `DB_SCHEMA.md` 185·186 반영.
- `program_detail` HTML 을 화면에 그릴 때는 `html_security` 정화(이번 범위 밖).

## 단계 1 — `sync_eco_competency.py --inspect-metadata`

### 변경 파일

| 파일 | 내용 |
|---|---|
| `backend/scripts/sync_eco_competency.py` | `METADATA_STATEMENTS`(rev2 §3-3 고정문 1·2·3·6 원문), `VENDOR_VIEWS`, `VIEW_SPEC`(뷰별 키·명세 요약), `SPEC_PATH`, `map_pg_type()`(§3-3 매핑표), `build_spec()`, `report_metadata()`, `Vendor.inspect_metadata()`, `Vendor._execute(..., allowed=)`, `main()` 의 `--inspect-metadata`·`--write-spec` 분기, `__main__` 이 `main()` 반환값으로 종료 |
| `backend/tests/test_eco_vendor_metadata.py` (신규) | 아래 시험 57건 |

기존 공개 경로(`VENDOR_STATEMENTS`·`fetch()`·`run()`·`publish()`)는 건드리지 않았다 — 7개 고정문·SSCursor 전환은 단계 4.

### 동작

- 실행 문장 = `SET SESSION max_execution_time = 60000` → `START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY` → `information_schema.COLUMNS`(TABLE_SCHEMA = DATABASE() + 두 뷰 이름) → `COMMIT`. 메타 모드 허용 목록은 이 4개뿐이라 기존 `SELECT_SQL`·옛 `START TRANSACTION READ ONLY`·`SHOW TABLES` 등은 `ValueError`.
- 접속 정보는 기존과 같은 `read_vendor_env(--vendor-env-file)`(pro_ip/pro_id/pro_pw), 접속 옵션도 기존 `Vendor` 그대로. **업체 로그인 1회, 재시도 없음**(실패하면 예외 → `error_line` = 클래스명 + errno 만, 종료 1).
- **PostgreSQL 을 열지 않는다**(`--pg-password-file` 은 메타 모드에서 불필요, 그 밖 경로에서는 여전히 필수).
- stdout = 스펙 JSON(뷰 → `key`, `summary`, `columns[]` = `ORDINAL_POSITION, COLUMN_NAME, DATA_TYPE, COLUMN_TYPE, IS_NULLABLE, pg_type`). 컬럼명·타입만 나오고 행 값·호스트·계정·비밀은 어디에도 없다.
- 문제 목록(stderr, 하나라도 있으면 종료 1, 스펙 파일 미작성 — 메타 전체는 그래도 stdout 에 나온다):
  - `PG_TYPE_UNMAPPED <뷰>.<컬럼> DATA_TYPE=… COLUMN_TYPE=…` — §3-3 표 밖 타입(float·double·bit·binary·blob·time·year 등, 정밀도 없는 decimal 포함).
  - `VIEW_MISSING <뷰>` · `VIEW_NAME_UNEXPECTED <반환된 이름>`(대소문자 다름) · `KEY_COLUMN_MISSING <뷰>.<키>`(work-order 의 PK 컬럼).
- `--write-spec`: 문제 0건일 때만 `backend/eco/vendor_view_columns.json` 작성(최상위 `source`·`typeMapping`·`inspectedAt`·`views`).

### rev2 와 다르게 간 곳 / 팀장 확인 필요

1. **정밀도 컬럼:** rev2 고정문 3 은 `DATETIME_PRECISION`·`NUMERIC_PRECISION`·`NUMERIC_SCALE` 을 SELECT 하지 않는다. 문장 원문을 바꾸지 않고 `COLUMN_TYPE`(`datetime(3)`·`decimal(10,2)`·`bigint unsigned`)에서 정밀도·스케일·부호를 읽었다. `datetime` 정밀도 생략 = 0 → `timestamp(0) without time zone`.
2. **명세 설명 요약:** 엑셀(`docs/program_view.xlsx`)은 열지 않았다. 뷰 단위 `key`·`summary` 는 work-order §2·§3-3 문장에서 옮겼다. 컬럼 단위 설명은 넣지 않았다 — 필요하면 팀장이 실측 후 판단(손으로 넣으면 `--write-spec` 재실행 시 덮인다).
3. `tinyint(1)`(불리언 관례)도 표대로 `bigint`. `int unsigned` 는 `bigint`, `bigint unsigned` 만 `numeric(20,0)`.

### 실행한 명령과 결과

```
cd backend
.venv/Scripts/python.exe scripts/run_regression.py -k "eco_vendor_metadata or eco_competency_sync"
→ Test database: dc_regression_20261130024248_bbd914_test
→ 81 passed, 868 deselected, 3 warnings (경고 3건은 기존 starlette/anyio/pypdf 폐기 경고)
```
81 = 신규 57 + 기존 `test_eco_competency_sync.py` 24(전부 통과, 수정 없음).
CLI: `--help` 정상, `--write-spec` 단독 → argparse 오류 종료 2(접속 없음).

신규 시험(`test_eco_vendor_metadata.py`):
- 실행 문장 = rev2 원문 4개를 순서대로(시험에 원문 리터럴 고정), 접속 옵션 동일, 메타 문에 `TABLE_SCHEMA = DATABASE()`·따옴표 리터럴은 두 뷰 이름뿐, 뷰 행 SELECT 없음.
- 허용 목록 거부 8종(`SHOW TABLES`, information_schema.TABLES, 뷰 SELECT, 기존 SELECT_SQL·시작문, 세미콜론·소문자·스키마 조건 제거 변형) — 거부 시 실행 0.
- 매핑표 38건(정수 부호·zerofill, decimal, 문자·json·enum·set, datetime/timestamp 정밀도, date, 대문자, 표 밖 11종 → None).
- 표 밖 타입 → 종료 1 + 컬럼·타입 명시 + 스펙 미작성. 뷰 누락·키 누락·이름 대소문자·0행 → 종료 1.
- `--write-spec` 파일 모양(키 집합·순서·bytes 디코드), 미지정 시 파일 없음.
- `main()` 경유: env 파일 값으로 1회 접속, PG 접속 0, stdout·stderr·스펙 파일에 호스트·계정·비밀 표식 없음. 로그인 실패(errno 1045, 메시지에 표식 포함) → 시도 1회·문장 0·`error_line` 에 표식 없음.
- 인자 보호: `--write-spec` 단독, `--inspect-metadata` + `--publish`/`--dry-run`, PG 비밀 없는 기존 경로 → 종료 2, 접속 0.

### 팀장 실측 명령(승인 조건 8 — 저장소 루트, 업체 로그인 1회)

```
backend/.venv/Scripts/python.exe backend/scripts/sync_eco_competency.py --inspect-metadata --write-spec --vendor-env-file .env.local
```
- 종료 0 → `backend/eco/vendor_view_columns.json` 작성됨(stdout 에도 같은 JSON). 검토 후 커밋.
- 종료 1 + `PG_TYPE_UNMAPPED`/`VIEW_*`/`KEY_COLUMN_MISSING` → 파일 미작성, stdout 의 메타를 근거로 rev3 요청(승인 조건 1). 같은 명령을 반복 실행하지 않는다.
- 종료 1 + `FAILED (…, errno N)` → 접속·인증 실패. 재시도하지 말고 원인(1045 = 인증) 확인.

### 남은 제한

- 단계 2~8 전부 미착수(185·186, diff 공개, 7개 고정문 스트리밍, 오케스트레이터, API·팝업, 이미지, 문서).
- 커밋하지 않았다.
