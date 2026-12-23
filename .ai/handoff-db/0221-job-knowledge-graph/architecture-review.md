# 직무 지식그래프 변경 검토

2026-12-23 · 검토 대상 work-order revision 2

판정: **USER_DECISION_REQUIRED**. 승인 revision 없음. 아래 업무 선택과 기술 검증이 남아 있으며 DB 적용 승인으로 사용하지 않는다.

## 주요 발견

1. `job_graph.match_evidence`: academic 목록을 rough 후보보다 먼저 연결하고 16개로 자른다. 부·복수전공을 합쳐 16개 이상이면 타 전공 근거 후보가 확인 대상에서 사라진다. 전공 후보 우선과 근거 후보 보존 비율은 추천 의미를 바꾸므로 사용자 결정 필요.
2. `recommend_jobs`: required 행이 있는 전공 직무로만 보충한다. 미연결 학과·폐기·요구 역량 부재 시 0~4개 응답이 가능하다. 5개를 채울 수 없는 경우 빈/부족 결과를 허용할지 사용자 결정 필요. 새 직무 생성은 기존 계약상 금지다.
3. `build_seed`: 기존에는 그래프 노드·간선 검증 없이 SQL을 생성하고 알 수 없는 kind를 preferred처럼 처리했다. ID/이름 중복, category, 간선 참조·중복, kind와 출처 공백 검증을 추가했다. SQL의 백슬래시 해석 환경 의존을 없애기 위해 트랜잭션 로컬 standard_conforming_strings 설정을 생성하며 224를 재생성했다.
4. `/match`: 인증과 슬롯 제한, 학생 query 미캐싱, labels 전용 메모리 캐시는 적절하다. 다만 normalized의 0 벡터 나눗셈, 차원 불일치의 ValueError, NaN/Inf 및 반환 벡터 개수 부족은 명시적으로 검증하지 않는다. 현재 예외 목록으로 모두 503 처리되지 않는다. 후속 구현에서 유한값·차원·개수·양의 norm 검사 및 장애 응답 계약 테스트가 필요하다.
5. `test_job_graph.py`는 실제 DB에 기록하는 통합 테스트다. fixture는 컴퓨터공학과 학생을 설정한다고 설명하지만 실제로는 growth_entry만 삽입한다. 배경 학과 fixture에 의존하고, 네트워크 전 트랜잭션 종료·실제 dc_app 권한·/match 장애 계약을 입증하지 않는다. 이번에는 실행하지 않았다.

## SQL 및 조회 구조

221의 별도 source/job/skill 및 관계 테이블은 기존 직무·역량과 optional UNIQUE FK로 연결되어 초안과 기존 정본을 혼동하지 않는다. 관계 PK로 중복을 막고 상태 및 검토자 CHECK를 둔다. 222 승인 전용 뷰는 명시 코드가 없는 현재 seed에서 학과 결과가 없으며, 223 이름 기반 serving 뷰와 의미가 다르다. 현재 draft 사용 계약과 모순은 아니다. 앱에는 뷰 SELECT만 부여한다.

| 조회 | 인덱스 대응 및 판단 |
|---|---|
| current_requirements 전체 정렬 조회 | job/skill PK, job_skill 복합 PK. 1710행 전체 조회이므로 approved 부분 인덱스는 현재 경로를 가속하지 않음 |
| dept_code=ANY 학과 직무 | department dept_code UNIQUE, candidate 및 department_job의 (college_name,dept_name) 선두 PK. 이름 조인 실제 계획은 미측정 |
| 학생 근거 | 학생별 필터로 조회하나 과목 및 인증 근거는 Python 상한 이전에 읽음. EVIDENCE_LIMIT=150이 DB 읽기 상한은 아님 |

N+1 직무 조회는 없지만 요청마다 전체 요구 역량을 읽고 최대 962개 label을 /match에 전송한다. cold 임베딩과 warm 캐시를 나눠 측정해야 한다. 순위 함수는 Decimal 정규화, 중복 요구 거절, 최고 근거 선택 및 결정적 동점 정렬을 제공한다. 점수는 확률이 아니다.

## 이행·복구 및 JSON 검증

미적용 221~224를 순서대로 단일 버전 트랜잭션으로 실행해야 한다. seed는 ON CONFLICT가 없는 단회 적재이며 임의 재실행하지 않는다. 구 이미지 복원은 그래프 테이블을 남기는 방식이며 새 클라이언트와 구 API의 fit null/basis/draft 호환성까지 자동 보장하지 않는다. UI/API를 함께 복구하고 이미 기록된 마이그레이션을 삭제하지 않는다.

응답 jobs의 title/string, fit/int|null, basis/EVIDENCE|MAJOR, reasons·gaps 문자열 배열 및 draft/bool을 검증한다. 권한·상담 조건은 호출 엔드포인트 계약의 회귀 검증이 필요하다. LLM 제한 선택 스키마는 자유 직무 생성을 막지만 입력 자료의 지시문에 의한 잘못된 후보 선택까지 입증하지 않는다.

Sol 실행 순서: 업무 선택 확정 → 후보/보충 및 임베딩 장애 처리 수정 → DB 없는 단위 테스트 → 별도 적용 허가 후 격리 DB 마이그레이션·앱 역할 테스트 → 실제 화면 및 CDP 측정 → 재리뷰. 현재 지시에서는 DB 적용·docker:up·커밋 모두 금지다.

## 이번 검증 및 한계

- `python -X utf8 -m unittest kg_pilot.test_pilot kg_pilot.test_rank_graph`: 10개 통과.
- 생성기로 224 재생성 성공. DB 적용 및 실행 계획 측정 없음. 통합 테스트·EgoLite 화면/네트워크 검증 없음.
- Atlas 도구 미제공으로 조회·저장 미수행. Graft MCP는 interactive approval unavailable, CLI는 PowerShell 실행 정책으로 실패하여 호출자 그래프 검증 미완료.
- 이 문서는 지정된 변경의 정적 리뷰다. 실제 권한·성능·배포 완료나 전체 스키마 검증을 주장하지 않는다.

## Revision 3 재검토 — 2026-12-23

판정: **USER_DECISION_REQUIRED**. 승인 revision 없음. 격리 `*_test` 및 로컬 dreamcatch 적용 승인을 부여하지 않는다. 이전 revision 2 판정은 위에 보존한다.

### 지적별 처리

1. candidates는 rough 상위 8개 → 전공 → 나머지 rough 순으로 중복 제거 후 16개를 보존한다. 전공 24개 사례 테스트도 추가됐다. 단, 8개 배분은 기존 85/15 점수와 별개의 후보 절단 정책이다. 최종 점수 불변만으로 이전에 요구한 후보 정책의 업무 승인을 대체하지 못한다.
2. 0~4개 반환과 화면 직접 입력 안내는 일관된 구현 방향이나, 기존 ‘5개 채움’을 ‘상한’으로 변경하는 결정이다. revision 3이 인용한 2026-12-22 기존 문구만으로 사용자가 부족 결과를 승인했다고 확정할 수 없다. 두 정책을 명시적으로 확정한 근거가 필요하다.
3. build_seed의 중복·참조·category·kind·출처 검증 및 SET LOCAL 설정을 확인했다. 224는 생성기 출력과 비교했다. 생성물을 수동 수정하지 않았다.
4. /match는 norm의 유한성·양수, 배치 내부 차원과 query/label 차원을 검증한다. embed가 개수 불일치를 RuntimeError로 바꾼다. 다만 test_match는 embed 자체를 mock하므로 실제 개수 검증 경로를 검증하지 않으며 개수 부족 사례가 없다. query 검증 전에 정상 label은 캐시에 들어가므로 ‘실패 시 캐시에 남지 않는다’는 문구는 잘못된 label 벡터에 한정해 해석해야 한다. query/label 차원 불일치 때도 label 캐시는 유지된다.
5. 통합 테스트에 dc_app SELECT·기본 테이블 권한 부재, IDLE, 후보 보존, 장애 502가 추가됐다. IDLE 검사는 직접 전달한 conn.commit을 검증하며 실제 HTTP 엔드포인트의 callback 연결까지 입증하지 않는다. 미연결 학과는 academic_jobs mock이므로 실제 미연결 학과 SQL 경로의 검증은 아니다. 기존 fixture의 학과 가정은 설명에서 제거됐지만 학과 자체를 구성하지는 않는다. retired 제외 회귀도 추가 확인이 필요하다.

### SQL·실행 순서 및 검증 범위

221~223의 별도 스키마·FK·PK·상태 CHECK·뷰 전용 GRANT 구조는 기존 평가와 같다. 224는 단회 INSERT이며 버전 기록과 동일 트랜잭션에서 적용해야 한다. 요구 역량 전체 조회는 job_skill PK, 전공 조회는 department 코드 UNIQUE 및 이름 조인/관계 PK에 대응한다. 승인 전용 부분 인덱스는 draft 조회의 성능 근거가 아니다. 실행 계획은 측정하지 않았다.

업무 정책 확정 → DB 없는 /match 개수 부족 회귀 및 후보 회귀 검증 → 적용 승인 재검토 → 격리 DB에서 권한·폐기·다과정·실제 엔드포인트 IDLE·JSON 계약·실행 계획 검증 → 백업 후 로컬 적용 순서를 유지한다. UI/API는 함께 복구하고 기존 migration 기록은 삭제하지 않는다. CentOS는 승인 범위 밖이다.

실행 결과: backend 디렉터리에서 `python -X utf8 -m unittest kg_pilot.test_pilot kg_pilot.test_rank_graph` 10개 통과. /match 테스트는 현재 Python에 fastapi가 없어 import 실패했으며 통과로 기록하지 않는다. DB 통합 테스트·마이그레이션·docker:up·커밋은 실행하지 않았다. dreamcatch 조회 및 EgoLite 측정도 이번 검토에서는 수행하지 않았다. revision 3의 GPU 수치는 제출 자료이며 독립 재측정 결과가 아니다.

Atlas 도구가 노출되지 않아 조회·저장하지 못했다. Graft MCP는 interactive approval unavailable, CLI는 실행 정책 차단으로 호출 관계를 확인하지 못했다. 이 기록은 제한된 정적 재검토이며 전체 스키마·실행 권한·성능 검증 완료를 의미하지 않는다.
## Revision 4 재검토 — 2026-12-23

판정: **ASTRA_APPROVED**, 승인 작업지시서 revision **4**. 승인 범위는 아래 두 단계로 분리한다. revision 2·3의 업무 정책 미결 판정은 2026-12-23 사용자의 명시적 선택으로 해소되었다. 이전 기록은 이력으로 보존한다.

1. **격리 `*_test` DB: ASTRA_APPROVED.** 현재 검토한 221~224의 순차 적용과 해당 격리 DB에서의 회귀·권한·실행 계획 검증을 승인한다. DB 이름과 연결 대상을 먼저 확인하고 기존 버전 관리 실행기로 각 migration SQL과 버전 기록을 같은 트랜잭션에 확정한다. 224는 단회 INSERT이므로 수동 재실행하지 않는다.
2. **로컬 `dreamcatch` DB: ASTRA_APPROVED — 선행 검증 통과 조건부.** 아래 격리 검증 결과와 복구 가능한 로컬 백업이 확보된 뒤에만 같은 221~224를 적용할 수 있다. 현재 검증 통과 또는 적용 완료를 뜻하지 않는다. 실패·누락 시 로컬 적용을 중단하고 원인 수정 및 재검증한다. SQL·업무 계약이 변경되면 이 승인에 자동 포함되지 않는다. CentOS·운영 DB는 승인 범위 밖이다.

### 판정 근거와 남은 실행 조건

- `candidates()`는 근거 상위 8개, 전공, 나머지 근거 순으로 중복 제거 후 최대 16개를 유지한다. revision 4의 사용자 선택과 일치한다. 최종 순위는 기존 rank가 결정한다. 부족한 결과를 0~5개로 반환하고 전공 보충에는 점수를 붙이지 않는 것도 확정 정책에 부합한다.
- `/match` 개수 부족 테스트는 HTTP 응답만 대체하고 실제 embed 경로를 거쳐 503과 빈 label 캐시를 확인한다. 정상 label 캐시가 질의 실패 후 유지될 수 있다는 문서 정정도 적절하다.
- `test_job_graph.py`에 실제 HTTP 엔드포인트의 임베딩 callback에서 idle-in-transaction 0건 확인, 실제 SQL 학과 조회, 직무·학과 관계·역량 관계 retired 제외가 추가되었다. `roadmap.job_recommendations`의 `before_network=conn.commit` 연결도 원본에서 확인했다. 테스트가 존재하는 것과 실제 통과는 구분한다.
- 격리 DB에서는 `test_job_graph.py` 전체와 관련 roadmap 회귀를 실행한다. 285 직무·962 역량·1710 요구 관계·640 학과 관계의 적재 및 draft 유지, dc_app 뷰 SELECT/기본 테이블 권한 부재, 동명 학과의 과정별 코드 매핑, 미연결 학과 0건, retired 제외, 후보 보존, HTTP 트랜잭션 종료, 장애 502, 권한·상담 조건을 검증한다. fixture 의존으로 실패하면 검증 완료로 처리하지 않는다.
- JSON은 jobs 최대 5개, title 문자열, fit 정수 또는 null, basis EVIDENCE/MAJOR, reasons/gaps 문자열 배열, draft boolean을 확인한다. 근거 없음·전공 보충·0건·LLM 불완전 응답도 포함한다.

### 조회·무결성·복구 검토

| 주요 조회 | 대응 구조와 확인 조건 |
|---|---|
| current_requirements 전체 정렬 | job/skill PK와 job_skill 복합 PK. 1710행 전체 조회 자체는 설계 의도이며 approved 부분 인덱스가 draft 조회를 가속한다고 주장하지 않는다. 격리 DB에서 실제 실행 계획·행 수·시간을 기록한다. |
| dept_code=ANY 학과 조회 | department 코드 UNIQUE, candidate/department_job의 이름 선두 PK. 이름 조인과 GROUP BY/정렬 비용 및 과정별 매핑을 실행 계획으로 확인한다. |
| 학생 근거 조회 | 학생 조건으로 조회하며 직무별 N+1은 없다. EVIDENCE_LIMIT 150은 Python 결과 상한으로 DB 읽기 상한이 아니다. 관련 회귀와 이후 실제 화면 측정에서 확인한다. |

221~223은 별도 스키마, FK·UNIQUE·PK·상태 CHECK 및 serving view SELECT 권한을 사용한다. 224는 생성기 결과와 일치하며 모든 seed는 draft로 유지한다. 앱이 기본 그래프 테이블을 수정할 권한은 필요하지 않다. 기본 테이블 삭제나 기존 업무 데이터 덮어쓰기는 승인하지 않는다. 실제 권한은 격리 DB에서 확인해야 한다.

실행 순서: 격리 대상 확인 → 221~224 적용 → 위 통합 회귀·권한·JSON·실행 계획 결과 보관 → 통과 확인 및 로컬 백업/복구 경로 확인 → 로컬 적용 → UI/API를 함께 반영하고 EgoLite 화면·CDP로 동일 동작 검증. cold/warm 임베딩과 LLM 시간을 구분한다. 문제 시 UI/API를 함께 이전 이미지로 복구하고 additive 스키마와 migration 기록은 보존한다. 기존 기록을 지워 seed를 다시 실행하지 않는다.

### 이번에 직접 수행한 검증과 한계

- backend venv로 `/match` unittest 2개 통과. `kg_pilot.test_pilot`, `kg_pilot.test_rank_graph` 10개 통과.
- `build_seed.render()`와 224 파일 전체 문자열 일치 확인. SQL 원본 221~223 및 224 생성 경로, job_graph와 추가 테스트를 검토했다.
- DB 통합 테스트·DB 조회·마이그레이션 적용·docker:up·EgoLite 측정·커밋은 실행하지 않았다. revision 3의 GPU 수치는 제출 자료이며 이번 재측정 결과가 아니다.
- Atlas 도구가 없어 기억 조회·저장은 미수행. Graft MCP는 interactive approval unavailable, CLI callers는 실행 정책 차단으로 실패했다. 호출 연결은 원본 검색으로 보완했으며 그래프 검증 완료로 주장하지 않는다.
- 이 판정은 지정 변경의 단계별 적용 승인이다. 전체 DB 스키마 감사 또는 실제 성능·배포 완료를 의미하지 않는다.

