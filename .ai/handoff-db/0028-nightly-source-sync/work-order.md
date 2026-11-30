# 0028 작업지시서 — 학사·이뤄드림 원천 매일 새벽 자동 복제(CentOS) · 변경분만 반영 · 실패 시 시스템 관리자 팝업

- 상태: **READY_FOR_SOL** (rev2, 팀장 2026-11-30) — ASTRA_APPROVED(rev2, 조건부) 확인, 사용자 결정(§1)과 일치. §7 단계 1(메타 점검 모드)까지 구현 후 멈춘다 → 팀장이 실제 업체 메타를 1회 읽어 JSON 을 고정한 뒤 단계 2 부터 재개. 그 전에는 어떤 DB 에도 적용하지 않는다.
- revision: **2** (rev1 팀장 2026-11-30 → rev2 Astra 교정 2026-11-30). 교정 근거는 `architecture-review.md`.
- 담당 구현: `SOL`
- migration: **185**(실행 기록·알림 확인) · **186**(이뤄드림 전체 뷰 사본). 학사 쪽은 스키마 변경 없음(rev1 의 `row_hash` 컬럼 폐기 — §3-2).

## 1. 사용자 지시 (원문, 2026-11-30)

> 이 학사 데이터는 매일 새벽에 복제를 해야될 거 같은데 가능해?

선택지 제시 후 답:

> 1. centos에서 받기
> 2. 학생 학과 13개는 매일하고 수강정보는 주1회로 하는데 이게 덮어쓰기나 다른 방식으로 안되나? 찌거끼 안생기게말야 예를들어 git diff처럼 다른 내용이 있다면 다른 내용만 가져오기 or 통째로 가져와서 덮어쓰기
> 3. 실패했을 때는 시스템 관리자에서 알림 팝업창 나오게
> 4. 중요한건데 이뤄드림 비교과 역량 점수를 포함해서 이뤄드림에서 전달해준 모든 뷰테이블을 복제해야해 이게 로드맵 생성시에 중요한 데이터 재료가 될거거든

추가 확정 (2026-11-30, 팀장 경유):

> 뷰 명세서 그 2개가 맞아 그거 전산원처럼 복제해서 써야하는거지

해석:
- **실행 위치 = CentOS 서버.** 이 PC·SSH 포워딩 경유를 운영 경로로 쓰지 않는다.
- **주기:** 학사 `DC_V_*` 중 수강(`REQUEST.DC_V_STU_SUGANG_INF`)을 뺀 뷰(현재 원본에 보이는 13개 + 아직 missing 인 LECT_OPEN·LECT_CAP) + 이뤄드림 전체 = 매일 새벽. 수강 = 주 1회(그날은 학사 전체 + 이뤄드림).
- **반영 방식:** 바뀐 행만 반영(「git diff 처럼」). 매번 전체를 DELETE+INSERT 해서 죽은 행·WAL 이 쌓이는 현재 방식을 바꾼다.
- **실패 알림:** 시스템 관리자(SY_AUTH `AUTH0006`, 교직원 포털 역할 `admin`)가 admin 에 들어오면 팝업으로 본다. 확인하면 다시 뜨지 않는다.
- **이뤄드림 = 업체가 준 뷰 2개가 전부다(사용자 확인).** `VW_ECO_ROADMAP_PROGRAM_TOPIC` · `VW_ECO_ROADMAP_APPLICATION` 을 **모든 컬럼·모든 행** 그대로 우리 DB 에 원본 사본으로 둔다. **전산원 학사 사본과 같은 패턴** — 서비스(지금은 합산 뷰, 후속 로드맵 생성기)는 우리 사본만 읽고 업체 DB 를 실시간으로 읽지 않는다. 생성기 연결은 이번 범위가 아니다(복제·검증·알림까지).
- 참고: 업체가 뷰를 추가로 주면 명세를 받아 새 revision 으로 다룬다(지금 할 일 없음).

## 2. 확인한 사실 (2026-11-30)

| 사실 | 근거 |
|---|---|
| 서버(192.168.0.250)에서 학사 Oracle `203.246.1.146:1521`, 업체 MySQL, 학사 사진 서버 TCP 연결 모두 OK(로그인 없이 TCP 만) | 팀장 SSH 점검 |
| 서버 호스트에 java·python3 없음. crond active, TZ Asia/Seoul. Docker 저장소 18G/30G 여유. 운영 API 이미지 `dreamcatch-api:profile-20261127` | 같은 점검 |
| PostgreSQL 17(0026 리뷰). 서버 DB 는 compose `db` 서비스(호스트 포트 미공개). 로컬 `compose.db.yaml` 은 `mem_limit 640m`·`work_mem 4MB` | `deploy/compose.company.yaml`·`compose.db.yaml` |
| 두 수집 스크립트 모두 PG 대상 호스트를 `127.0.0.1` 로 고정한다 — 컨테이너에서는 `db` 로 가야 한다 | `sync_academic.py main()`·`sync_eco_competency.py main()` |
| `sync_academic.py` 는 **Oracle 에 먼저 접속하고** PG 에 나중에 접속한다 | `main()` — `Source(args)` 가 먼저 |
| `sync_academic.py --source dc-views`: 메타 대조·스테이징·가산 해시 대조·공개 전 검사·짧은 공개 트랜잭션(DELETE+INSERT)·`unchanged` 생략. 실패 시 전체 미공개. 실패 기록은 남지 않는다(`academic.sync_run` 은 status 없음, 성공만) | 코드·`docs/ACADEMIC_SYNC.md` |
| 수강 뷰 4,326,226행, 추출 453초, 공개 시 WAL ≈0.94GB, 힙 418MB. 현재 수강 사본을 읽는 앱 경로 없음 | 같은 문서 |
| `dc.refresh_department_from_academic()` 은 이미 「바뀐 행만」 쓴다(`IS DISTINCT FROM` 가드, 비활성화는 활성 행만) | 177 |
| `sync_eco_competency.py`: 업체 고정 4문(READ ONLY). `eco.roadmap_application`(지급 이력 행만, 9컬럼) + `_skill_point` 를 DELETE+COPY. `eco.sync_run` PUBLISHED/ABORTED append-only. skill_scores 이상 1건이면 전체 중단 | 코드·183 |
| 앱이 `eco` 를 읽는 경로는 `dc.student_core_competency_combined` 하나이며 그 뷰는 `eco.roadmap_application_skill_point` 만 읽는다. `eco.roadmap_application` 을 읽는 앱·뷰 없음 | 183, `backend/app` grep |
| 업체 명세(`docs/program_view.xlsx`, Git 제외): 뷰 **2개** — `VW_ECO_ROADMAP_PROGRAM_TOPIC`(54컬럼, 키 program_id+topic_id, 2026-01-01 이후 등록 프로그램, PREVIEW 제외, HTML 상세·JSON 문자열 컬럼, `target_user_data`=지정 회원 고유값) · `VW_ECO_ROADMAP_APPLICATION`(11컬럼, 키 application_id, WRITING 포함 전체 신청서, skill_scores 미지급 NULL). 명세의 형식은 「숫자/문자/긴 문자/일시/JSON 문자열」뿐이며 **실제 MySQL 타입은 미확인** | 명세 파일(Astra 로컬 열람, 값 없음) |
| 명세: `status`·`status_code` 는 **조회 시점 현재 일시로 계산**된다 → 실제 수정이 없어도 날짜가 지나면 값이 바뀐다. `updated_at` 은 증분 판정 근거가 못 된다 | 같은 명세 「상태 값」 |
| 운영 서버 수집은 지금까지 1회 수동(신청서 13,419 / 학생 4,222 / 점수 40,665) | `docs/LOCAL_AI_WORKFLOW.md` 2026-11-30 |
| 시스템 관리자 검사 = `administration.administrator`(`AUTH0006` 활성·유효기간) 의존성. 프론트 역할 `admin` 은 `RequireRole roles={['admin']}` | `backend/app/administration.py`, `src_admin/App.tsx` |
| 공용 모달 `src_admin/components/AdminModal.tsx`, 쓰기 실패 표시 `shared/useAsyncAction` | 코드 |

## 3. 설계 (rev2 — Astra 교정 확정)

### 3-1. 실행 — 서버 cron + 전용 수집 이미지

**이미지** `dreamcatch-sync:<tag>` (`deploy/Dockerfile.sync`, API 이미지와 분리 — API 에 JVM 을 넣지 않는다):
- 베이스 `python:3.12-slim-bookworm@sha256:<digest>`(digest 고정).
- JRE = `COPY --from=eclipse-temurin:21-jre-jammy@sha256:<digest> /opt/java/openjdk /opt/java/openjdk`(digest 고정 멀티스테이지. apt JRE 를 쓰지 않는다).
- `ojdbc11` = Maven Central 고정 버전, 빌드 시 SHA256 검증(`ADD --checksum=sha256:…` 또는 `sha256sum -c`). 버전·해시는 Dockerfile 에 리터럴로.
- 파이썬 의존성 = 새 잠금 파일 `backend/requirements-sync.lock`(JPype1·psycopg[binary]·PyMySQL 과 전이 의존성, **`--hash` 포함**) → `pip install --require-hashes --no-deps`. `requirements-academic.txt` 는 로컬 venv 용으로 둔다(같은 버전 유지).
- `backend/scripts/{nightly_sync,sync_academic,sync_eco_competency}.py`, `backend/academic/*.json`, `backend/eco/vendor_view_columns.json` 만 COPY. 비밀·`.env*`·`deploy/secrets` 는 이미지에 넣지 않는다(빌드 컨텍스트 `.dockerignore` 확인).
- 비루트 실행(`USER 10001`). 이미지는 로컬에서 빌드해 기존 배포처럼 tar + SHA256 으로 서버에 옮긴다(서버에서 빌드하지 않는다).

**진입점** `backend/scripts/nightly_sync.py`(신규, 얇은 오케스트레이터 — 두 스크립트의 함수를 import 해 호출, 하위 프로세스 아님):
- `--plan daily|weekly`(필수), `--dry-run`(추출·검증·diff 계획 건수만, PG 쓰기 0), `--rearm-auth ACADEMIC|ECO`(수동 전용, §3-4 차단 해제), `--only ACADEMIC|ECO`(수동 점검용).
- 순서: **PG 접속 먼저** → 소스별(ACADEMIC → ECO) 차단 확인 → 소스 접속 → 동기화 → 실행 기록. 학사 실패가 이뤄드림을 막지 않는다(소스별 독립 try).
- PG 가 안 되면 **원천에 접속하지 않고** 종료 코드 2(기록 불가 → §3-4 정체 감지가 잡는다).
- 두 스크립트에 `--pg-host` 추가: 허용값 `127.0.0.1`(기본, 로컬) · `db`(컨테이너) 둘뿐(choices). 그 밖은 거부.
- `sync_academic.py main()` 도 PG 를 먼저 열도록 순서를 바꾼다(단독 실행 경로 포함).
- JVM 은 `-Xmx512m` 으로 시작한다(JPype `startJVM` 인자).

**서버 crontab(root)** — 시각은 Asia/Seoul:
```
30 3 * * 1-6  flock -n /var/lock/dreamcatch-sync.lock /opt/dreamcatch/sync/run.sh daily
30 3 * * 0    flock -n /var/lock/dreamcatch-sync.lock /opt/dreamcatch/sync/run.sh weekly
15 5 * * *    find /opt/dreamcatch/logs/sync -name '*.log' -mtime +30 -delete
```
`run.sh`(저장소 `deploy/sync/run.sh`, 서버에 복사):
```
docker run --rm --name dreamcatch-sync-$1 \
  --network <서버 compose 기본망 — C8 에서 `docker network ls` 로 확정> \
  --read-only --tmpfs /tmp:size=64m --cap-drop ALL --security-opt no-new-privileges \
  --user 10001 --memory 1g --pids-limit 256 \
  -v /opt/dreamcatch/secrets/sync/oracle_password:/run/secrets/oracle_password:ro \
  -v /opt/dreamcatch/secrets/sync/eco_vendor.env:/run/secrets/eco_vendor.env:ro \
  -v <서버 postgres 소유자 비밀 파일>:/run/secrets/postgres_password:ro \
  dreamcatch-sync:<tag> --plan "$1" --pg-host db \
  >> /opt/dreamcatch/logs/sync/$(date +%F)-$1.log 2>&1
```
- 호스트 포트 공개 없음, `--network host` 금지. 컨테이너가 닿는 곳은 compose 내부망의 `db` + 외부 Oracle·업체 MySQL 뿐이다(외부 송신 IP 제한은 선택 강화 — 이번 필수 아님).
- 비밀 파일은 `uid 10001` 이 읽을 수 있게 `0400`, 소유자 10001(또는 `0440` + 그룹). 값을 출력·커밋·로그하지 않는다. **서버로 Oracle·업체 비밀을 옮기는 것은 사용자 지시(「centos에서 받기」)의 필수 전제** — 배포 보고에 명시.
- PG 접속은 소유자(postgres) — 기존 두 스크립트와 같다. 전용 최소권한 역할(`dc_sync`)은 ANALYZE 소유권·refresh 함수 권한 문제로 이번 범위 밖, 수용 위험으로 기록(§6-5).
- 로그 = 건수·코드·해시·초만(지금 두 스크립트의 출력 수준). 30일 보관.
- **재시도 없음.** 같은 실행 안에서 다시 접속하지 않는다. 인증 실패는 다음 날에도 다시 시도하지 않는다(§3-4 차단).
- 로컬 Docker: 같은 이미지를 수동 실행만 한다(로컬 cron 없음). 로컬은 `--network` 를 로컬 compose 망으로, `--pg-host db`.

### 3-2. 변경분만 반영 (diff)

원천에 믿을 만한 변경 시각이 없다(학사 UPD_DT 로 증분 판정 금지 — 기존 결정. 업체 `status` 는 조회 시점 계산이고 `updated_at` 도 근거 아님). **추출은 매번 전체, 쓰기만 변경분**이다.

**학사 사본 `academic.dc_v_*` — 행 해시 다중집합 diff, 저장 컬럼 없음(rev1 `row_hash` 폐기).**

- 스테이징·검증은 지금 그대로(세션 임시 테이블 COPY, 원천 스트림 ↔ 스테이징 가산 해시 대조, 메타 재대조, 공개 전 검사, 20% 감소 중단, `unchanged` 생략).
- `unchanged` 가 아닌 뷰마다, 공개 트랜잭션 **전에**(autocommit, advisory lock 480093 보유 중) 같은 세션에서:
  ```sql
  SET work_mem = '64MB';
  CREATE TEMP TABLE st_h AS SELECT ctid AS tid, sha256(convert_to(s::text,'UTF8')) AS h FROM stage_x s;
  CREATE TEMP TABLE dt_h AS SELECT ctid AS tid, sha256(convert_to(d::text,'UTF8')) AS h FROM academic.dc_v_x d;
  -- 다중집합 차(EXCEPT ALL = 개수까지)
  CREATE TEMP TABLE del_h AS SELECT h, count(*) n FROM (SELECT h FROM dt_h EXCEPT ALL SELECT h FROM st_h) x GROUP BY h;
  CREATE TEMP TABLE ins_h AS SELECT h, count(*) n FROM (SELECT h FROM st_h EXCEPT ALL SELECT h FROM dt_h) x GROUP BY h;
  -- 지울 물리 행: 해시별 초과 개수만큼 ctid 선택
  CREATE TEMP TABLE del_tid AS SELECT tid, h FROM (
    SELECT t.tid, t.h, row_number() OVER (PARTITION BY t.h ORDER BY t.tid) rn, d.n FROM dt_h t JOIN del_h d USING (h)) x
    WHERE rn <= n;
  CREATE TEMP TABLE ins_tid AS SELECT tid FROM (
    SELECT t.tid, row_number() OVER (PARTITION BY t.h ORDER BY t.tid) rn, i.n FROM st_h t JOIN ins_h i USING (h)) x
    WHERE rn <= n;
  ```
  - `stage` 는 `LIKE dest INCLUDING DEFAULTS` 라 컬럼 순서·타입이 같아 **같은 세션에서** 행 텍스트(`row::text`)가 같으면 값이 같다. NULL 과 `''` 는 행 텍스트에서 구분된다. 같은 세션에서 계산해야 DateStyle 이 같다.
  - 표시상 차이(예: 제약 없는 numeric 의 자릿수)가 생겨도 결과는 「그 행 1개 삭제+삽입」일 뿐 정합성은 깨지지 않는다.
- **공개 트랜잭션**(하나, 큰 테이블부터):
  1. `SET LOCAL lock_timeout='10s'`, `SET LOCAL statement_timeout` = daily `'120s'` / weekly `'600s'`.
  2. 바뀐 뷰마다 `LOCK TABLE academic.dc_v_x IN SHARE ROW EXCLUSIVE MODE` — 읽기(ACCESS SHARE)는 막지 않고, 다른 쓰기·VACUUM/ANALYZE·VACUUM FULL 을 막아 ctid 를 고정한다.
  3. `DELETE FROM academic.dc_v_x d USING del_tid t WHERE d.ctid = t.tid AND sha256(convert_to(d::text,'UTF8')) = t.h` — **영향 행 수 = `del_tid` 행 수가 아니면 중단(VERIFY_MISMATCH)**.
  4. `INSERT INTO academic.dc_v_x SELECT s.* FROM stage_x s JOIN ins_tid t ON s.ctid = t.tid` — 영향 행 수 = `ins_tid` 행 수가 아니면 중단.
  5. **사후 대조**: `SELECT sha256(...) h, count(*) FROM academic.dc_v_x GROUP BY h` 와 `st_h` 의 그룹이 양방향 `EXCEPT` 공집합 + `count(*)` = 스테이징 행 수. 아니면 중단(전체 롤백, 직전 사본 유지).
  6. 바뀐 뷰가 하나라도 있으면 `dc.refresh_department_from_academic()`. 없으면 공개 트랜잭션은 `academic.sync_run`·`dc.source_sync_run` 기록만 한다.
  7. `academic.sync_run`(report 에 뷰별 `inserted`·`deleted` 추가) + `dc.source_sync_run` SUCCESS 를 **같은 트랜잭션**에서 쓴다.
- 공개 후(autocommit): 바뀐 뷰만 `ANALYZE`. `VACUUM (ANALYZE)` 는 그 뷰의 `deleted ≥ 공개 후 행 수의 10%` 일 때만(그 밖은 autovacuum 에 맡긴다). 임시 테이블 DROP.
- 결과: 죽은 행·WAL 이 **바뀐 행 수에 비례**한다. 수강이 안 바뀐 주는 `unchanged` 로 diff 도 하지 않는다.
- **daily 계획**: 수강 뷰는 메타 대조·추출·공개에서 빠진다. `academic.sync_run.report.views` 에는 수강 항목을 **직전 보고에서 그대로 복사**하고 `plan: "not_in_plan"` 표시만 더한다(다음 weekly 의 `unchanged` 판정 기준 유지). 수강 뷰의 메타 드리프트는 weekly 에서만 판정한다.
- **swap(새 테이블 COPY 후 이름 교체)은 채택하지 않는다** — §6-1.

**이뤄드림 — 키 기반 diff, `ON CONFLICT` 쓰지 않음.**
- `INSERT … ON CONFLICT DO UPDATE … WHERE …` 는 갱신하지 않는 충돌 행에도 행 잠금(xmax 기록·WAL)을 남긴다. 그래서 세 문장으로 나눈다(스테이징 = 임시 테이블 COPY):
  ```sql
  DELETE FROM eco.t d WHERE NOT EXISTS (SELECT 1 FROM stage_t s WHERE s.<key> = d.<key>);
  UPDATE eco.t d SET (<비키 컬럼>) = (s.<비키 컬럼>) FROM stage_t s
   WHERE s.<key> = d.<key> AND (d.*) IS DISTINCT FROM (s.*);
  INSERT INTO eco.t SELECT s.* FROM stage_t s WHERE NOT EXISTS (SELECT 1 FROM eco.t d WHERE d.<key> = s.<key>);
  ```
  컬럼 목록은 `vendor_view_columns.json` 에서 생성(손으로 쓰지 않는다). 파생 `eco.roadmap_application_skill_point` 도 같은 세 문장(키 `(application_id, seq)`).
- 반영 뒤 바뀐 표만 `ANALYZE`.

### 3-3. 이뤄드림 전체 뷰 복제 (전산원 패턴)

**명세 고정 — 구현 첫 단계(DDL 보다 먼저):**
1. `sync_eco_competency.py --inspect-metadata`(신규 모드): 아래 고정문 1·2·3·마지막 COMMIT 만 실행해 **두 뷰의 컬럼 메타만** 출력한다(행 값 SELECT 없음).
2. 결과로 `backend/eco/vendor_view_columns.json` 을 만든다: 뷰별 `ORDINAL_POSITION, COLUMN_NAME, DATA_TYPE, COLUMN_TYPE, IS_NULLABLE` + 매핑한 PG 타입 + 명세 설명 요약. 엑셀 원본은 계속 Git 제외.
3. 186 DDL 은 이 JSON 에서 **한 번 생성한 정적 SQL** 이다(176 과 같은 방식). 생성 스크립트 출력과 커밋된 SQL 이 같은지 테스트로 고정.

**PG 타입 매핑(원값 보존):**

| MySQL `DATA_TYPE` | PG |
|---|---|
| tinyint·smallint·mediumint·int(부호 무관)·bigint(signed) | `bigint` |
| bigint unsigned | `numeric(20,0)` |
| decimal(p,s) | `numeric(p,s)` |
| char·varchar·*text·enum·set·**json** | `text` |
| datetime·timestamp | `timestamp(DATETIME_PRECISION) without time zone` (명세: KST 벽시계, 기존 183 과 같음) |
| date | `date` |
| 그 밖(float·double·bit·binary·blob·time 등) | **첫 점검에서 나오면 구현 중단 → 팀장·Astra 에 revision 요청** |

- **JSON·HTML 컬럼(`essential_skills`·`target_course_data`·`skill_scores`·`program_detail`)은 `text` 원문 그대로.** jsonb 는 키 순서·공백·중복 키를 정규화해 원값이 아니고, 한 행이라도 파싱이 안 되면 사본 전체가 막힌다. 파싱·검증은 파생 단계(`skill_scores` → 지급 행)와 후속 소비자(로드맵 생성기)가 한다. 공개 보고에는 JSON 파싱 불가 건수만 컬럼별로 남긴다(보고만, 중단 아님 — `skill_scores` 는 예외, 아래).
- `program_detail` HTML 은 신뢰하지 않는 업체 입력이다. 나중에 화면에 그릴 때 기존 `html_security` 정화를 거친다(이번 범위 밖, 메모).

**사본 테이블(186, 스키마 `eco`, `dc_app` 권한 없음 — 학사 사본과 같은 원칙):**
- `eco.vw_eco_roadmap_program_topic` — 원천 이름 그대로 소문자, 컬럼명·순서 원천 그대로. `PRIMARY KEY (program_id, topic_id)`. 그 밖 NOT NULL·CHECK 없음.
- `eco.vw_eco_roadmap_application` — `PRIMARY KEY (application_id)`, `UNIQUE (application_id, student_id)`(파생 지급 행 FK 대상). skill_scores NULL·WRITING·학번 형식 이상 행 모두 보존. 그 밖 NOT NULL·CHECK 없음.
- 사본에는 원천 밖 컬럼(sync_run_id 등)을 넣지 않는다. 기준 시각은 `eco.sync_run`.
- 인덱스는 PK·UNIQUE 만. 학생별 조회 인덱스는 소비자(로드맵 생성기)가 생길 때 그 쿼리로 정한다.

**`eco.roadmap_application` 퇴역(186):**
- 전체 사본과 의미가 겹치고(지급 행의 9컬럼 부분집합) 읽는 곳이 없다. 186 에서:
  1. `ALTER TABLE eco.roadmap_application_skill_point DROP CONSTRAINT roadmap_application_skill_point_application_id_student_id_fkey;`(이름은 격리 DB 에서 `pg_constraint` 로 확인)
  2. `ALTER TABLE eco.roadmap_application_skill_point ADD CONSTRAINT skill_point_application_fk FOREIGN KEY (application_id, student_id) REFERENCES eco.vw_eco_roadmap_application (application_id, student_id) DEFERRABLE INITIALLY DEFERRED NOT VALID;`
     - `NOT VALID`: 186 시점에 새 사본은 비어 있고 기존 지급 행(운영 40,665)은 남겨야 화면 점수가 끊기지 않는다. 새로 쓰는 행은 즉시 검사된다. `DEFERRABLE`: 한 공개 트랜잭션 안에서 신청서·지급 행 순서와 무관하게 커밋 시 검사.
  3. `DROP TABLE eco.roadmap_application;`(CASCADE 금지 — 1 에서 의존을 먼저 끊는다).
- `eco.roadmap_application_skill_point` 의 표·인덱스·CHECK, `dc.student_core_competency_combined` 정의·권한은 **바꾸지 않는다.**
- 파생 규칙은 0026 그대로: `skill_scores` 가 NULL 이 아닌 행을 기존 `parse_skill_scores`·`EXPECTED_TITLES` 로 검증해 원소 1개 = 1행, 학번 형식 이상(`^\S{1,40}$` 불일치·NULL)은 지급 행에서만 제외(사본에는 남는다). **`skill_scores` 하나라도 형식 위반이면 두 뷰·지급 행 모두 미공개**(0026 규칙 유지 — 원본과 파생이 어긋나지 않게).
- 첫 성공 공개 뒤 매 공개 트랜잭션에서 고아 검사(지급 행 중 `(application_id, student_id)` 가 사본에 없는 수 = 0, 아니면 중단)를 한다. `VALIDATE CONSTRAINT` 는 서버 첫 성공 후 별도 마이그레이션으로(팀장이 `DB.md` §9 에 등록).

**업체 고정문(allowlist, 순서 고정 — 이 7개 밖은 실행 거부):**
1. `SET SESSION max_execution_time = 60000`
2. `START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY` — 두 뷰를 같은 스냅숏으로 읽는다(신청서의 program_id 가 프로그램 사본과 같은 시점).
3. `SELECT TABLE_NAME, ORDINAL_POSITION, COLUMN_NAME, DATA_TYPE, COLUMN_TYPE, IS_NULLABLE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME IN ('VW_ECO_ROADMAP_PROGRAM_TOPIC','VW_ECO_ROADMAP_APPLICATION') ORDER BY TABLE_NAME, ORDINAL_POSITION` — 받은 두 뷰 이름만, 현재 DB 만. 다른 객체 조회·나열 금지(`SHOW TABLES`·`information_schema.TABLES` 등 금지). 이름의 대소문자는 첫 점검에서 확인한 그대로 고정.
4. `SELECT <54컬럼 명시> FROM VW_ECO_ROADMAP_PROGRAM_TOPIC`
5. `SELECT <11컬럼 명시> FROM VW_ECO_ROADMAP_APPLICATION`
6. `COMMIT`
- 4·5 는 `pymysql.cursors.SSCursor` 로 스트리밍해 PG 스테이징에 COPY 한다(전체를 메모리에 올리지 않는다). 접속 옵션은 지금과 같다(`connect_timeout=5, read_timeout=120`).
- **드리프트(= SCHEMA_DRIFT, 전체 미공개)**: 뷰 누락, 컬럼 추가·삭제·이름·순서 변경, `DATA_TYPE` 변경, decimal 정밀도·스케일 변경, 정수 부호 변경. 문자 길이만 바뀐 경우는 보고(건수)만 — PG 는 `text` 라 영향이 없다.
- **검증(전체 미공개)**: 키 NULL·중복(KEY_DUPLICATE), 스트림 행 수 ≠ 스테이징 행 수(VERIFY_MISMATCH), 직전 공개 대비 0행 또는 20% 초과 감소(ROW_DROP), 일시 컬럼에 datetime 아닌 값(`0000-00-00` 등 → VALUE_INVALID), `skill_scores` 형식 위반(VALUE_INVALID, 세부 코드는 기존 Abort 코드).
- 공개 = 한 트랜잭션: 프로그램 사본 diff → 신청서 사본 diff → 지급 행 diff → 고아 검사 → `eco.sync_run` PUBLISHED(보고에 뷰별 rows·inserted·updated·deleted, 기존 집계 필드) + `dc.source_sync_run` SUCCESS. `lock_timeout 10s`, `statement_timeout 60s`. advisory lock 은 지금의 `eco-competency-sync` try-lock 그대로(바쁘면 SKIPPED).
- 학번·`target_user_data`·이름·개별 점수는 출력·로그·sync_run·source_sync_run 어디에도 값으로 남기지 않는다(건수만).
- 기존 `--dry-run` 기본 / `--publish` 명시는 단독 실행 경로에 유지한다. 오케스트레이터는 `--dry-run` 이 아니면 publish 로 호출한다.

### 3-4. 실행 기록·인증 차단·실패 알림 (185)

**`dc.source_sync_run`** — 관리자 화면용 공통 요약. append-only(`dc.reject_history_change` 트리거).
```
id uuid PRIMARY KEY,
source text NOT NULL CHECK (source IN ('ACADEMIC','ECO')),
plan text NOT NULL CHECK (plan IN ('daily','weekly','manual')),
started_at timestamptz NOT NULL,
finished_at timestamptz NOT NULL DEFAULT now(),
status text NOT NULL CHECK (status IN ('SUCCESS','FAILED','SKIPPED')),
failure_code text CHECK (failure_code IN ('SOURCE_AUTH','SOURCE_AUTH_BLOCKED','SOURCE_UNREACHABLE','SOURCE_TIMEOUT',
  'SCHEMA_DRIFT','ROW_DROP','VERIFY_MISMATCH','KEY_DUPLICATE','VALUE_INVALID','TARGET_ERROR','LOCK_BUSY','INTERNAL')),
summary jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(summary) = 'object'),
CHECK ((status = 'SUCCESS') = (failure_code IS NULL)),
CHECK (status <> 'SKIPPED' OR failure_code = 'LOCK_BUSY')
```
- 인덱스: `(source, started_at DESC)` 하나(정체·차단·최근 판정이 모두 이것으로 끝난다). 연 ~730행.
- 권한: `REVOKE ALL FROM PUBLIC; GRANT SELECT TO dc_app`. 쓰기는 소유자(수집기)만.
- `plan='manual'` = `--only`·`--rearm-auth`·로컬 수동 실행.
- **summary 허용 내용**: 뷰 키(`OWNER.VIEW` 또는 업체 뷰명) → `{status, rows, inserted, updated, deleted}`(정수·고정 문자열), 그리고 `detail`(고정 코드 — 예 `TITLE_MISMATCH`, Oracle/MySQL 정수 오류 코드), `publishSeconds`, `walBytes`. **값·학번·호스트·URL·예외 문자열 금지.** 오케스트레이터가 허용 키 밖을 버린다.
- 기존 `academic.sync_run`·`eco.sync_run` 은 유지한다(뷰별 해시 = 다음 실행 `unchanged` 기준, 소유자 전용). 새 표는 `dc_app` 이 읽을 수 있는 요약이다 — `dc_app` 에 academic/eco 권한을 주지 않으려고 따로 둔다(중복은 의도).
- SUCCESS 는 각 스크립트의 공개 트랜잭션 안에서(원자적), FAILED·SKIPPED 는 롤백 후 새 트랜잭션에서 쓴다.

**실패 분류(오케스트레이터가 예외 → 코드, 메시지 문자열을 보지 않는다):**
- Oracle `SQLException.getErrorCode()`: 1017·28000·28001 → `SOURCE_AUTH`; 12xxx 접속 계열·소켓 타임아웃 → `SOURCE_UNREACHABLE`; 1013·ReadTimeout → `SOURCE_TIMEOUT`.
- MySQL errno: 1045·1044 → `SOURCE_AUTH`; 2003·2005·2013(연결 단계) → `SOURCE_UNREACHABLE`; 3024·read timeout → `SOURCE_TIMEOUT`.
- 스크립트의 기존 중단(드리프트·감소·대조·키·검사)은 위 코드로 매핑. psycopg 오류 → `TARGET_ERROR`. 나머지 → `INTERNAL`.

**인증 실패 차단(재시도 0의 강제):**
- 소스별로 「가장 최근의 `SOURCE_AUTH` FAILED 이후 SUCCESS 가 없으면」 차단 상태다. 차단 중이면 **원천에 접속하지 않고** `FAILED / SOURCE_AUTH_BLOCKED` 를 기록한다(매일 1행 → 계정 잠금 카운트 증가 0).
- 해제 = 운영자가 비밀을 고친 뒤 수동으로 `--rearm-auth <SOURCE>` 1회 실행(그 실행만 접속을 시도한다). 성공하면 SUCCESS 로 차단이 풀리고, 또 실패하면 차단 유지. cron 은 이 옵션을 쓰지 않는다.

**`dc.source_sync_alert_ack`** — 확인 1회(append-only 트리거, 수정·삭제 불가):
```
alert_key text PRIMARY KEY CHECK (alert_key ~ '^(RUN:[0-9a-f-]{36}|STALE:(ACADEMIC|ECO):(daily|weekly):([0-9a-f-]{36}|NONE))$'),
acked_by text NOT NULL,          -- 관리자 intg_uid
acked_at timestamptz NOT NULL DEFAULT now()
```
- 권한: `GRANT SELECT, INSERT TO dc_app`.
- **확인은 전역**이다 — 관리자 한 명이 확인하면 다른 관리자에게도 다시 뜨지 않는다(`acked_by` 로 누가 했는지 남는다).

**알림 항목(GET 이 계산, 행을 쓰지 않는다):**
- **실패**: `status='FAILED'` 이고 `RUN:<id>` 확인이 없는 실행. 최근순 20개 + 전체 건수. 같은 소스의 더 늦은 SUCCESS 가 있으면 `resolved: true`(이미 복구됨을 표시).
- **정체(실행 자체가 없음)**: 아래 범위 안에 `status IN ('SUCCESS','FAILED')` 행이 하나도 없으면 항목 1개. 키 = `STALE:<source>:<plan>:<그 범위의 가장 최근 실행 id 또는 NONE>` — 확인 후에는 새 실행이 생겨 키가 바뀔 때까지 다시 뜨지 않는다.
  - `ACADEMIC daily`: 최근 26시간(`started_at`)에 ACADEMIC 실행(아무 plan) 없음.
  - `ACADEMIC weekly`: 최근 8일에 ACADEMIC `plan='weekly'` 실행 없음.
  - `ECO daily`: 최근 26시간에 ECO 실행 없음.
  - SKIPPED(LOCK_BUSY)는 실행으로 치지 않지만 알림도 아니다.

**API**(`backend/app/source_sync.py` 신규, `main.py` 에 라우터 등록, 의존성 = `administration.administrator` 재사용 → 비관리자 403):
- `GET /api/v1/system/source-sync/alerts` →
  ```json
  { "items": [ { "alertKey": "RUN:…", "kind": "FAILED", "source": "ACADEMIC", "plan": "daily",
                 "failureCode": "SCHEMA_DRIFT", "startedAt": "…Z", "finishedAt": "…Z", "resolved": false },
               { "alertKey": "STALE:ECO:daily:NONE", "kind": "STALE", "source": "ECO", "plan": "daily",
                 "failureCode": null, "startedAt": null, "finishedAt": null, "lastRunAt": "…Z|null", "resolved": false } ],
    "totalFailed": 1 }
  ```
  `summary` 는 응답에 넣지 않는다. 한국어 라벨은 프론트 고정 매핑(코드+라벨 분리).
- `POST /api/v1/system/source-sync/alerts/ack` body `{ "alertKeys": ["…"] }`(1~50개, `extra='forbid'`). 각 키는 지금 GET 이 낼 수 있는 키여야 한다(RUN = 존재하는 FAILED 실행, STALE = 지금 계산된 정체 키) — 아니면 404, 형식 오류 422. `INSERT … ON CONFLICT (alert_key) DO NOTHING` → `{ "acked": n }`. 집합 연산이라 그대로 멱등 — `Idempotency-Key` 헤더는 쓰지 않는다.
- rev1 의 `GET …/runs` 는 범위에서 뺀다(화면 소비자 없음).

**화면(src_admin):**
- `src_admin/data/sourceSync.ts`: API 호출 + 코드 → 한국어 라벨 고정 매핑(소스·plan·failureCode·STALE).
- `src_admin/components/SourceSyncAlert.tsx`: `Layout` 에 마운트. **활성 역할이 `admin` 일 때만** 마운트 시 1회 GET(다른 역할은 요청 0). 항목이 있으면 `AdminModal` 로 목록(소스·시각 KST·분류 라벨·「이후 복구됨」 표시) + 「확인」 1개 → 보이는 키 전부 POST → 성공 시 닫힘. 실패는 `useAsyncAction` 으로 모달 안에 표시하고 닫지 않는다. 닫기(X)는 확인이 아니다(다음 진입에 다시 뜬다).
- 공유 CSS 를 새로 만들지 않는다(기존 admin 토큰·모달 스타일).

## 4. 범위 밖

- 로드맵 생성기에 이뤄드림 프로그램 데이터를 재료로 연결하는 것(후속 작업).
- 이뤄드림 프로그램을 `dc.program` 에 투영하는 것.
- 학사 사진(실시간 프록시 유지 — 복제 대상 아님).
- 업체 쪽 다른 객체 조회(명세의 2개가 전부 — 사용자 확인).
- 전용 최소권한 수집 역할(`dc_sync`), 외부 송신 IP 방화벽 — 수용 위험으로 기록.
- `VALIDATE CONSTRAINT skill_point_application_fk` — 서버 첫 성공 후 별도 마이그레이션.

## 5. 검증 (팀장 게이트 — 구체 조건은 `architecture-review.md` §6)

C1 격리 DB: 001~186 적용·재실행 no-op. 183 데이터가 있는 DB 에 186 적용 시 지급 행 수·합산 뷰 결과 불변, `eco.roadmap_application` 없음, 새 FK `convalidated=false`·`condeferrable=true`.
C2 권한: `dc_app` 의 academic/eco 원본·사본 거부, `source_sync_run` SELECT 만, ack SELECT/INSERT 만(UPDATE/DELETE 거부), API 비관리자 403.
C3 학사 diff: 합성 원천으로 추가·삭제·변경·중복 개수 증감·NULL/'' 구분·변경 없음 → 사본 = 원천 다중집합, 쓰기 = 바뀐 행 수, 실패 주입 시 직전 사본 유지. daily 는 수강 미접촉·보고 이월.
C4 이뤄드림: 두 뷰 전체 컬럼·행, 재실행 쓰기 0, 지급 행·합산 뷰가 0026 파생과 동일, 위반·드리프트·감소 시 전체 미공개, 고정문 7개 밖 거부.
C5 실패·차단: 인증 실패 접속 1회 → 다음 실행 접속 0(`SOURCE_AUTH_BLOCKED`) → `--rearm-auth` 1회, PG 불가 시 원천 접속 0, 분류 코드, 정체 감지 경계, 민감값 비노출.
C6 팝업: ego-browser — admin 로그인 → 팝업 → 확인 → 새로고침 시 안 뜸. 비관리자 역할은 alerts 요청 0. 콘솔 오류 0·실패 요청 0.
C7 회귀: 기존 기준(10 failed 동일 집합) + `npx tsc -b`.
C8 로컬: 실제 원천으로 `--dry-run` → daily 반영 → 같은 날 daily 재실행(전부 unchanged 또는 소수 변경) → weekly 1회. 변경 건수·WAL·`n_dead_tup` 전후 기록.
C9 서버: 백업 → 185·186 → 이미지 전달(SHA256)·비밀 권한·네트워크명 확인 → **daily·weekly 를 수동으로 1회씩 지켜본 뒤** cron 등록 → 다음 날 아침 실행 기록·팝업 무알림 확인(`docs/LOCAL_AI_WORKFLOW.md`).

## 6. Astra 답 (rev1 질문)

1. **diff vs swap**: 해시 다중집합 diff 채택, swap 기각(뷰 의존성·ACCESS EXCLUSIVE·WAL 전량). 해시는 저장하지 않고 공개 직전에 계산(`row_hash` 컬럼·백필 불필요 → 학사 마이그레이션 없음). `VACUUM` 은 `deleted ≥ 10%` 일 때만.
2. **타입**: JSON·HTML 은 `text` 원문. `eco.roadmap_application` 은 186 에서 퇴역, 지급 행 FK 는 전체 사본으로(NOT VALID, DEFERRABLE).
3. **실행 기록**: 새 `dc.source_sync_run`(관리자 읽기용) + 기존 두 sync_run 유지. 정체는 계산형, ack 는 텍스트 키 한 표, 전역 확인.
4. **공개 트랜잭션**: 학사 daily ≤ 30초 목표(statement 120s), weekly(수강 변경 시) ≤ 180초 목표(statement 600s), 이뤄드림 ≤ 10초(statement 60s). `lock_timeout 10s`. 읽기를 막는 잠금(ACCESS EXCLUSIVE)·TRUNCATE 없음 → 서비스 무중단.
5. **공급망·네트워크**: §3-1(digest·SHA256·hash 잠금, 비루트·읽기 전용·cap drop, compose 내부망만, 포트 공개 없음). 소유자 PG 접속은 수용 위험.

## 7. Sol 실행 순서

1. `sync_eco_competency.py --inspect-metadata` 구현 → 팀장이 업체에서 1회 실행(메타만) → `backend/eco/vendor_view_columns.json` 커밋. 매핑 표 밖 타입이 있으면 중단·보고.
2. 185(`dc.source_sync_run`·`dc.source_sync_alert_ack`) · 186(JSON 에서 생성한 두 사본 + FK 교체 + `eco.roadmap_application` DROP) 작성 → 격리 DB C1·C2.
3. `sync_academic.py`: `--pg-host`, PG 먼저 접속, diff 공개(§3-2), daily/weekly 뷰 선택·보고 이월, inserted/deleted 보고, SUCCESS 기록 훅 → C3.
4. `sync_eco_competency.py`: 7개 고정문·SSCursor 스트리밍·두 사본 diff·지급 행 파생 diff·고아 검사·`--pg-host` → C4.
5. `nightly_sync.py`: 계획·차단·분류·FAILED/SKIPPED 기록·summary 허용 키 → C5.
6. `backend/app/source_sync.py` + 계약 테스트 → `src_admin` 데이터·컴포넌트 → `npx tsc -b` → C6.
7. `deploy/Dockerfile.sync`·`backend/requirements-sync.lock`·`deploy/sync/run.sh`·`.dockerignore` 확인 → 로컬 이미지로 C8.
8. 문서: `docs/ACADEMIC_SYNC.md`(diff·스케줄), `docs/CORE_COMPETENCY_DB.md`(전체 사본·퇴역), `implementation.md`. `DB.md`·`DB_SCHEMA.md` 는 팀장.
