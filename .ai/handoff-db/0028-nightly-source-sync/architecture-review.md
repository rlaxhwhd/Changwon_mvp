# 0028 architecture-review — 학사·이뤄드림 원천 매일 새벽 자동 복제

- 리뷰어: Astra(DB 설계 리뷰) · 2026-11-30
- 대상: `work-order.md` rev1(팀장, READY_FOR_ASTRA) → **rev2 로 직접 교정**
- **판정: ASTRA_APPROVED — 조건부.** 승인 revision = **rev2**. 조건은 §7. 업무 의미를 바꾸는 선택은 없다(`USER_DECISION_REQUIRED` 아님).
- migration: **185** `dc.source_sync_run`·`dc.source_sync_alert_ack` / **186** 이뤄드림 두 뷰 전체 사본 + 지급 행 FK 교체 + `eco.roadmap_application` 퇴역. 학사 쪽 스키마 변경 없음.
- 범위: 설계 리뷰만. **어떤 DB 에도 적용·실행하지 않았다**(로컬 포함). Oracle·업체 MySQL 접속 없음. 비밀 파일·`.env*` 를 열지 않았다. 업체 명세 `docs/program_view.xlsx` 는 로컬에서 읽기만 했다(컬럼 정의뿐, 행 값 없음, 커밋하지 않음). 이 문서의 시간·WAL 수치는 0021/0023 실측에 근거한 **예상**이며 실측은 C8 로 넘긴다.
- 확인한 원본: `backend/scripts/sync_academic.py`·`sync_eco_competency.py`, 마이그레이션 053·176·177·183, `docs/ACADEMIC_SYNC.md`, `DB_SCHEMA.md`(0026 항목), 0026 review, `backend/app/administration.py`(`administrator` 의존성), `src_admin/App.tsx`·`components/Layout.tsx`·`AdminModal.tsx`, `deploy/compose.db.yaml`·`compose.company.yaml`, 기존 테스트 `test_academic_sync.py`·`test_eco_competency_sync.py` 목록.
- 사용자 추가 확인(2026-11-30, 팀장 경유) 「뷰 명세서 그 2개가 맞아 그거 전산원처럼 복제해서 써야하는거지」를 work-order §1 에 기록했다.
- 도구: Graft MCP 는 이 세션에 노출되지 않아 grep·원문 열람으로 대체했다. Atlas 공유 기억 도구 없음 — 조회·저장 미수행. ECC `database-reviewer` 는 별도 호출하지 않았다(같은 렌즈로 직접 검토).

## 1. rev1 사실 검증

| rev1 사실 | 판정 | 보충 |
|---|---|---|
| sync_academic 절차·실패 시 미공개·실패 기록 없음 | 맞음 | 추가: **Oracle 에 먼저 접속**하고 PG 는 나중이다 → PG 가 죽은 날에도 Oracle 로그인이 일어난다. 차단 판정(§2-6)을 하려면 순서를 뒤집어야 한다 |
| 수강 4.3M 행·WAL 0.94GB | 맞음 | 현 코드는 공개 후 수강에 매번 `VACUUM (ANALYZE)` |
| 이뤄드림 고정 4문·DELETE+COPY | 맞음 | 앱은 `eco.roadmap_application` 을 읽지 않는다. 합산 뷰는 `_skill_point` 만 읽는다 |
| 업체 명세 2뷰 | 맞음 | 추가: **`status`·`status_code` 는 조회 시점 계산** — 날짜만 지나도 바뀐다. 실제 MySQL 타입은 명세에 없다(숫자/문자/일시만) |
| 관리자 = `AUTH0006` | 맞음 | `administration.administrator` 재사용 가능 |
| (누락) PG 대상 호스트 | rev1 에 없음 | 두 스크립트가 `127.0.0.1` 고정. 컨테이너는 compose `db` 로 가야 한다 |
| (누락) 로컬 DB 메모리 | rev1 에 없음 | 로컬 `mem_limit 640m`·`work_mem 4MB`. 해시 집계는 디스크로 넘치므로 세션 `work_mem 64MB` 이상 올리지 않는다 |

## 2. 교정한 설계와 근거

1. **`row_hash` 저장 컬럼 → 공개 직전 계산 해시(학사 마이그레이션 없음).** 수강에 32B 해시 + 인덱스를 저장하면 약 350MB 가 늘고 첫 백필이 필요하다. 같은 세션에서 `sha256(convert_to(row::text,'UTF8'))` 를 스테이징·사본 양쪽에 계산하면 저장 없이 같은 다중집합 diff 를 얻는다(스테이징은 `LIKE dest` 라 행 텍스트가 같으면 값이 같다). 첫 실행부터 diff 이고 백필 질문이 사라진다.
2. **ctid 삭제의 안전장치.** rev1 은 「초과 개수만큼 ctid 로 DELETE」만 적었다. ctid 는 VACUUM FULL·CLUSTER 로 바뀐다. 공개 트랜잭션에서 `SHARE ROW EXCLUSIVE` 로 사본을 잠그고(읽기는 그대로, 다른 쓰기·VACUUM 차단), DELETE 에서 해시를 다시 확인하며 영향 행 수가 계획과 다르면 중단, 끝에 사본 ↔ 스테이징 다중집합 사후 대조를 한다. 하나라도 어긋나면 전체 롤백 — 지금의 「실패하면 직전 공개본 유지」 계약을 그대로 지킨다.
3. **이뤄드림 `ON CONFLICT … WHERE IS DISTINCT FROM` → DELETE / UPDATE … WHERE IS DISTINCT FROM / INSERT … NOT EXISTS.** `ON CONFLICT DO UPDATE` 는 조건이 거짓이어도 충돌 행을 잠근다(튜플 헤더 기록·WAL). 「바뀐 행만 쓴다」를 지키려면 문장을 나눈다.
4. **JSON 컬럼은 `text`.** jsonb 는 원값이 아니다(키 순서·공백·중복 키 정규화). 또 사본은 「모든 행」이어야 하는데 한 행 파싱 실패가 사본 전체를 막는다. 검증은 파생 단계에 둔다. 단 `skill_scores` 위반은 0026 대로 전체 미공개(원본과 파생 지급 행이 어긋나지 않게).
5. **`eco.roadmap_application` 퇴역, 지급 행 FK 를 전체 사본으로.** 전체 사본의 부분집합이고 읽는 곳이 없다. 186 시점엔 새 사본이 비어 있으므로 FK 를 `NOT VALID` 로 붙여 기존 지급 행(=화면 점수)을 끊지 않는다. `DEFERRABLE INITIALLY DEFERRED` 로 공개 트랜잭션 안 순서 제약을 없앤다. 매 공개에 고아 0 검사, 서버 첫 성공 후 VALIDATE.
6. **인증 실패 차단(재시도 0을 날짜를 넘어서도 강제).** rev1 의 「재시도 없음, 다음 날 실행만」은 비밀이 틀린 채로 두면 **매일 1회씩 실패 로그인이 쌓여** 결국 Oracle 계정 잠금 정책(보통 실패 N회)에 걸린다. 마지막 `SOURCE_AUTH` 이후 성공이 없으면 접속하지 않고 `SOURCE_AUTH_BLOCKED` 만 기록, 운영자가 비밀을 고친 뒤 `--rearm-auth` 수동 1회로 해제. 상태는 DB 행으로 판정한다(호스트 상태 파일·추가 마운트 불필요).
7. **업체 두 뷰를 같은 스냅숏으로.** `START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY` — 신청서와 프로그램 사본이 같은 시점이 된다. 메타 문은 `TABLE_SCHEMA = DATABASE()` 를 더해 현재 DB 의 두 이름으로만 한정(다른 객체 나열 없음).
8. **업체 타입은 추측하지 않는다.** 명세에 MySQL 타입이 없다. DDL 전에 메타만 읽는 `--inspect-metadata` 로 JSON 을 고정하고 186 은 그 JSON 에서 생성한다. 매핑 표 밖 타입이 나오면 구현을 멈추고 revision.
9. **스트리밍.** `program_detail`(HTML)·`target_user_data` 크기를 모른다. `fetchall()` 대신 `SSCursor` → COPY.
10. **실행 기록·알림 단순화.** ack 를 run_id PK 표 + 정체용 별도 규칙 → **텍스트 키 한 표**(`RUN:<uuid>` / `STALE:<source>:<plan>:<최근 실행 id|NONE>`, 형식 CHECK). POST 는 집합 삽입이라 `Idempotency-Key` 불필요. rev1 의 `GET …/runs` 는 소비자가 없어 뺐다. 정체는 「실행 행(SUCCESS·FAILED) 자체가 없음」으로 정의해 실패 알림과 중복되지 않게 했다.
11. **SUCCESS 기록을 공개 트랜잭션 안으로.** 커밋은 됐는데 요약 행이 안 써지는 틈을 없앤다.
12. **이미지 공급망 구체화.** apt JRE(버전 미고정) 대신 digest 고정 Temurin 멀티스테이지 COPY, ojdbc SHA256, pip `--require-hashes` 잠금 파일, 비루트·읽기 전용·cap drop·메모리 상한, compose 내부망만.

## 3. 예상 주요 query 와 인덱스

| 동작 | 규모·빈도 | 형태 | 인덱스/근거 |
|---|---|---|---|
| 학사 diff 계획(뷰별) | 수강 4.3M(주 1, 바뀐 주만)·USR 117k(일 1)·나머지 ≤ 100k | 행 텍스트 sha256 → 임시 테이블, `EXCEPT ALL`, 윈도 `row_number` | 인덱스 불필요(전수). 임시 테이블은 WAL 없음. 수강 임시 ≈ 2×270MB 디스크 |
| 학사 DELETE | 바뀐 행 수 | `ctid = ANY` 조인 + 해시 재확인 | TID 스캔 |
| 학사 사후 대조 | 바뀐 뷰만 | `GROUP BY h` 양방향 `EXCEPT` | 전수. 수강 변경 주만 수십 초 |
| `refresh_department_from_academic()` | 바뀐 뷰가 있을 때 1회 | 기존(바뀐 행만) | 기존 176 인덱스 |
| 이뤄드림 diff | 신청서 수만·프로그램 수천 | 키 조인 DELETE/UPDATE/INSERT | PK `(application_id)`, `(program_id, topic_id)`, 지급 행 PK `(application_id, seq)` |
| 고아 검사 | 매 공개 | `NOT EXISTS` 지급 행 → 신청서 `(application_id, student_id)` | `UNIQUE (application_id, student_id)` |
| 차단·정체 판정 | 실행마다·GET 마다 | `WHERE source=$1 ORDER BY started_at DESC` / 기간 내 존재 | `ix (source, started_at DESC)` |
| 미확인 실패 목록 | 관리자 로그인 시 1회 | `status='FAILED' AND NOT EXISTS ack('RUN:'||id)` 최근 20 | 연 ~730행 — 같은 인덱스로 충분 |
| 합산 뷰(기존) | 프로필 점조회 | 불변 | `ix_eco_skill_point_student` 불변 |

## 4. 위험·migration·rollback

- **185**: 새 표 2개 + 트리거 + 권한만. 기존 객체 무접촉. 롤백 = 프론트·API 되돌린 뒤 `DROP TABLE dc.source_sync_alert_ack; DROP TABLE dc.source_sync_run;`(순서 무관, CASCADE 금지).
- **186**: `lock_timeout 5s`. `eco` 는 `dc_app` 이 접근하지 않으므로 FK 교체·DROP 의 잠금이 서비스 요청과 겹치지 않는다(합산 뷰는 지급 행만 읽고, 지급 행에는 SHARE ROW EXCLUSIVE 가 잠깐 걸린다 — 읽기 허용). 롤백 = 새 마이그레이션으로 183 의 `eco.roadmap_application` 재생성 → FK 를 옛 표로 되돌림 → 옛 수집기 `--publish` 1회(업체가 원천이라 재수집으로 복구). 두 새 사본은 DROP.
- **배포 순서 위험**: 186 적용 후 옛 수집기는 표가 없어 실패한다(실패 = 미공개, 안전). 186 과 새 수집기를 같은 배포에 넣는다.
- **첫 학사 diff**: 기존 사본이 이미 있으므로 첫 실행부터 diff 다. 사본 텍스트 표현이 스트림과 미세하게 다르면(예: 제약 없는 numeric 자릿수) 그 행들이 한 번 교체될 뿐이다 — C8 에서 「같은 날 재실행 시 변경 0 또는 소수」를 확인.
- **업체 상태 컬럼**: 날마다 일부 행의 `status` 가 바뀌어 UPDATE 가 생기는 것은 정상(원천 값이 실제로 바뀜).
- **새벽 시각**: V_BRDB 중계 뷰의 갱신 시각을 모른다. 갱신 도중 추출되면 20% 감소·키 검사·대조가 막을 수 있으나 부분 갱신 상태를 완전히 거르진 못한다. 팀장이 전산원에 중계 갱신 시각을 확인해 03:30 을 조정(업무 결정 아님, 사실 확인).
- **소유자 PG 비밀이 외부 송신 컨테이너에 있다**: 기존 수동 수집과 같은 수준. 이미지에 넣지 않고 읽기 전용 마운트, 컨테이너 권한 최소화. 전용 역할은 후속(DB.md §9 등록은 팀장).
- **개인정보**: 업체 사본에 학번·`target_user_data`(지정 회원 고유값)가 들어온다 — `eco` 스키마(`dc_app` 권한 없음)에만 둔다. 로그·요약에 값 금지.

## 5. JSON 호환성 테스트 항목

기존 mock JSON 계약은 없다(신규 관리자 기능). 새 계약을 테스트로 고정한다:
- `GET /system/source-sync/alerts`: 최상위 키 정확히 `items`·`totalFailed`. `items[]` 키 `alertKey`(str)·`kind`(`FAILED`|`STALE`)·`source`(`ACADEMIC`|`ECO`)·`plan`(`daily`|`weekly`|`manual`)·`failureCode`(str|null)·`startedAt`·`finishedAt`(ISO|null)·`resolved`(bool), STALE 는 `lastRunAt`(ISO|null) 추가. `summary`·예외 문자열 없음.
- `POST /system/source-sync/alerts/ack`: 요청 `{alertKeys: string[1..50]}`, 그 밖 키 422. 응답 `{acked: int}`.
- 수집기 보고 JSON(`academic.sync_run.report`, `eco.sync_run.report`, `dc.source_sync_run.summary`)의 허용 키 집합 — 시험 원천에 넣은 표식 문자열(학번·이름·호스트·비밀번호)이 어느 보고·stdout·stderr 에도 없다.

## 6. 구체 테스트 조건 (C1~C9 의 합격선)

**T1 마이그레이션(C1)** — 새 격리 DB 001~186 적용 후 재실행 no-op. 별도 격리 DB 에 183 까지 적용 + 지급 행·신청서 시험 데이터 → 186 적용 → 지급 행 수·`dc.student_core_competency_combined` 표본 학생 결과가 적용 전과 동일, `to_regclass('eco.roadmap_application') IS NULL`, `skill_point_application_fk` 의 `convalidated=false`·`condeferrable=true`·`condeferred=true`. 186 생성 스크립트 재생성 결과 = 커밋된 SQL.
**T2 권한(C2)** — `dc_app`: `eco.vw_eco_*` SELECT 거부, `academic.*` 거부(기존), `dc.source_sync_run` SELECT 성공·INSERT 거부, ack SELECT·INSERT 성공·UPDATE/DELETE 거부(권한 또는 트리거). 소유자도 두 표 UPDATE/DELETE 는 트리거가 거부.
**T3 학사 diff(C3, `FakeDcSource` 확장)** — 각 경우 사본 다중집합 = 원천 스트림 `Counter(fingerprint)`:
 (a) 변경 없음 → 모든 뷰 `unchanged`, 공개 트랜잭션에서 academic 표 `n_tup_ins`·`n_tup_del` 증가 0(`pg_stat_force_next_flush()` 후 `pg_stat_user_tables` 비교);
 (b) 1,000행 중 1행 값 변경 → deleted=1·inserted=1;
 (c) 같은 행 3개 → 2개: deleted=1, 남은 동일 행 2개; 2개 → 4개: inserted=2, deleted=0;
 (d) NULL ↔ '' 변경을 변경으로 잡는다;
 (e) `numeric(4,2)` 에 1.5/1.50 → 변경 0;
 (f) DELETE 직후 실패 주입·사후 대조 불일치 주입 → 전체 롤백, 사본·`academic.sync_run` 불변, `dc.source_sync_run` FAILED(`TARGET_ERROR`/`VERIFY_MISMATCH`);
 (g) daily: 수강 스테이징·메타 대조 없음(원천 SQL 호출 목록에 수강 SELECT 없음), 보고에 수강 항목 이월(`plan: not_in_plan`, rows·sha256 직전과 같음), 이어진 weekly 가 같은 원천이면 수강 `unchanged`;
 (h) daily 에서 수강 메타만 드리프트 → daily 성공, weekly 는 SCHEMA_DRIFT;
 (i) 바뀐 뷰 0개면 `refresh_department_from_academic()` 미호출, 있으면 1회;
 (j) 기존 테스트(로컬 충돌·학과 중복·missing/drift 규칙·`dc_app` 거부) 그대로 통과.
**T4 이뤄드림(C4)** — 가짜 업체(행 튜플 + 메타 행):
 (a) 두 뷰의 모든 컬럼·모든 행이 사본에 들어간다(WRITING·skill_scores NULL·학번 이상 행 포함);
 (b) 같은 원천 재실행 → 두 사본·지급 행 `n_tup_ins/upd/del` 0;
 (c) 1행 수정·1행 추가·1행 삭제 → 정확히 updated=1·inserted=1·deleted=1, 지급 행도 해당 신청서만 변경;
 (d) 같은 원천에서 지급 행 집합 = 기존 `validate()` 의 points 출력(0026 파생 동일), 합산 뷰 표본 결과 동일;
 (e) skill_scores 1건 위반 → 두 사본·지급 행 불변, FAILED `VALUE_INVALID`(detail = 기존 Abort 코드);
 (f) 키 중복·키 NULL → `KEY_DUPLICATE`; 직전 대비 0행·20% 초과 감소 → `ROW_DROP`; 메타에 컬럼 추가·순서 변경·DATA_TYPE 변경 → `SCHEMA_DRIFT`; varchar 길이만 변경 → 성공 + 보고 건수;
 (g) 실행 문장 = 고정 7개를 순서대로, 그 밖 문자열 `ValueError`; 메타 문에 `TABLE_SCHEMA = DATABASE()` 와 두 뷰 이름만 있다(문자열 단언);
 (h) 고아 지급 행 주입 → 공개 중단;
 (i) 일시 컬럼에 문자열 `'0000-00-00 00:00:00'` → `VALUE_INVALID`.
**T5 실패·차단(C5)** — 가짜 소스의 접속 시도 횟수를 센다:
 (a) Oracle 오류 코드 1017 → FAILED `SOURCE_AUTH`, 시도 1; 다음 실행 → 시도 0, FAILED `SOURCE_AUTH_BLOCKED`; `--rearm-auth ACADEMIC` → 시도 1, 성공 시 다음 실행 정상 시도; MySQL 1045 도 같다;
 (b) 학사 인증 실패여도 같은 실행의 ECO 는 정상 SUCCESS;
 (c) PG 접속 실패 → 두 원천 시도 0, 종료 코드 2;
 (d) advisory lock 점유 중 → SKIPPED `LOCK_BUSY`, 원천 시도 0;
 (e) 표식 문자열(비밀번호·호스트·학번·이름)이 stdout/stderr·세 보고 jsonb 어디에도 없다;
 (f) summary 에 허용 밖 키를 넣으면 기록 전 제거된다.
**T6 API(C2·C6)** — career·psych·professor·assistant·학생 세션 GET/POST 403; admin GET:
 (a) FAILED 미확인만 나오고 SUCCESS·SKIPPED 는 없음, 최근 20 + `totalFailed`;
 (b) 같은 소스 이후 SUCCESS 가 있으면 `resolved: true`;
 (c) 정체 경계: ACADEMIC 마지막 실행 `started_at = now()-25h59m` → 정체 없음, `-26h01m` → `STALE:ACADEMIC:daily:<id>`; weekly 8일 경계 동일; 실행 0건 → `…:NONE`; SKIPPED 만 있으면 정체;
 (d) ack: 유효 키 → `{acked:n}`, 같은 키 재전송 → 200·`acked:0`, 형식 오류 422, 존재하지 않는 RUN/지금 아닌 STALE → 404, 51개 → 422; ack 후 GET 에서 빠짐; 새 실행 행이 생기면 정체 키가 바뀌어 다시 뜸.
**T7 화면(C6)** — `npx tsc -b`. ego-browser 로컬 Docker: FAILED 1건 시드 → admin 로그인 → 모달 1회(소스·KST 시각·한국어 라벨) → 확인 → POST 200 → 새로고침 시 모달 없음, alerts GET 1회. POST 실패 주입 시 모달 안 오류·닫히지 않음. career·professor 로그인 → `/source-sync` 요청 0. 콘솔 오류 0·실패 요청 0.
**T8 회귀(C7)** — 기존 기준 10 failed 동일 집합(그 밖 실패 0).
**T9 로컬 실측(C8)** — 로컬 이미지로 `--plan daily --dry-run` → `--plan daily` → 같은 날 daily 재실행 → `--plan weekly`. 각 실행의 뷰별 inserted/deleted, 공개 초, `walBytes`, 수강·USR `n_dead_tup` 전후를 implementation.md 에 기록. 합격선: 재실행 daily 의 학사 쓰기가 원천 실제 변경 수준(0021 3차처럼 USR 일부)이고 수강 미접촉, weekly 공개 WAL 이 0021 의 0.94GB 보다 바뀐 행 비례로 작다, daily 공개 ≤ 30초, 이뤄드림 공개 ≤ 10초. 사본 전체 다중집합이 원천과 같다(스크립트 대조 통과).
**T10 서버(C9)** — 백업·`pg_restore --list` → 185·186 → 이미지 SHA256 일치 → 비밀 파일 권한·소유자(10001 읽기만) → compose 네트워크명 확인 → daily·weekly 수동 1회씩 성공 → crontab 등록 → 다음 날 03:30 실행 SUCCESS 행·로그(값 없음) 확인, 관리자 팝업 없음.

## 7. 승인 조건

1. `vendor_view_columns.json` 은 업체 메타 실측으로만 만든다. 매핑 표 밖 타입이 나오면 구현을 멈추고 rev3 를 받는다(186 DDL 이 바뀌므로).
2. 업체 문장은 rev2 §3-3 의 7개 그대로. Oracle 문장은 기존 허용 목록 그대로. 어떤 경로에서도 같은 실행 안 재접속·인증 재시도 없음, 인증 실패 후 날짜를 넘긴 재시도는 `--rearm-auth` 로만.
3. 학사 공개는 「계획 건수 = 영향 행 수」와 사후 다중집합 대조를 통과해야 커밋한다. 어느 하나라도 생략하면 승인 무효.
4. 186 은 CASCADE 없이 FK 를 먼저 끊고 옛 표를 지운다. 186 과 새 수집기는 같은 배포 단위로 낸다.
5. `dc_app` 에 academic·eco 권한을 주지 않는다. 관리자 API 는 `administrator` 의존성 재사용.
6. 로그·보고·요약·API 응답에 원천 값(학번·이름·`target_user_data`·점수 개별값·호스트·비밀) 없음 — T5(e) 로 고정.
7. 서버 첫 daily·weekly 는 사람이 지켜본 수동 실행 후에 cron 에 맡긴다.
8. 이 작업 중 실제 원천에 대한 첫 접속은 팀장이 수행·감독한다(메타 점검 포함). Sol 의 자동 테스트는 가짜 소스만 쓴다.

## 8. Sol 이 그대로 실행할 순서

`work-order.md` rev2 §7 과 같다: 메타 점검 → JSON → 185·186 → 학사 diff → 이뤄드림 전체 사본 → 오케스트레이터·차단·분류 → API·계약 테스트 → admin 팝업 → 이미지·run.sh → 로컬 실측 → 문서. 각 단계 끝에 §6 의 해당 T 를 통과시킨 뒤 다음으로 간다.

## 9. 팀장에게 넘기는 기록 항목(문서 소유자가 팀장)

- `DB.md` §9 신규 미결: ① `skill_point_application_fk` VALIDATE(서버 첫 성공 후 마이그레이션) ② 전용 수집 역할 `dc_sync`(소유자 비밀 축소) ③ V_BRDB 중계 갱신 시각 확인 후 cron 시각 확정.
- `DB_SCHEMA.md`: 구현·검증 후 185·186 반영(지금은 설계라 고치지 않았다).
