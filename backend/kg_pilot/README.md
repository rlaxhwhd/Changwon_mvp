# 드림캐치 직무 지식그래프 파일럿

> **2026-12-22 연동됨:** 로드맵 생성 패널의 「AI 추천직무」가 이 그래프를 쓴다(`app/job_graph.py`, 계약은
> `.ai/handoff-db/0221-job-knowledge-graph/work-order.md`). 순위 계산은 `app/job_ranking.py`로 옮겼고,
> 초안은 `kg_pilot/build_seed.py`가 만든 마이그레이션 224로 적재한다. 사용자 결정으로 **초안도 추천에 쓰되
> 화면에 「검토 전 초안」을 표시**한다. 아래 본문은 연동 전 PoC 기록이다 — 「연결하지 않습니다」류 설명은 당시 상태다.

직무 발견 TOP 5 파일럿입니다. 현재 운영 중인 채용공고 추천 app/job_recommendations.py,
로드맵, 학생 UI에는 연결하지 않습니다. **공고 추천과 직무 발견은 별개**입니다.
운영 DB에 마이그레이션을 실행하거나 실학생 데이터를 사용하지 않았습니다.

## 기존 DB와 연결 지점

- 학과 실제 키는 dc.department의 (college_code, dept_code), 학생 소속은 dc.student
  (동일 복합 외래키)입니다. 첨부 목록에는 키가 없어 (대학명, 학과명)으로 초안만
  적재합니다. 운영 연동 시 공식 소속 코드와 데이터 관리자 확인이 필요합니다.
  본부/미래융합대학 자산경영빅데이터학과는 별개이며, 개설 예정은 별도 상태입니다.
- 기존 dc.job_role, dc.skill, dc.job_skill을 확인했습니다. 그래프는 기존 ID를
  검증 후 연결할 수 있으나 초안에서는 연결을 추정하지 않습니다.
- 교과 dc.subject → dc.course_skill → dc.student_course; 자격 dc.cert →
  dc.cert_skill → dc.student_cert; 비교과 dc.student_program_history 및
  dc.program_apply; 포트폴리오 dc.student_portfolio. 실제 범위·품질 확인 뒤
  교과 이수/자격 검증/프로그램 수료/프로젝트를 별도 강도 증거로 정규화합니다.
  이 파일럿은 학생 원문·식별자를 그래프에 저장하거나 외부 전달하지 않습니다.
- 221 SQL은 job_kg 스키마와 출처/직무/역량/학과 및 관계를 추가합니다.
  dc_app은 승인 직무·승인 관계 뷰만 읽을 수 있습니다. 검토자·시각 없는 관계는
  승인할 수 없습니다. 기존 테이블 데이터는 수정하지 않습니다.

## 재현

backend 디렉터리에서 실행:

    python -m kg_pilot.scoring < kg_pilot/synthetic.json
    python -m unittest -v kg_pilot.test_pilot

12개 자가 작성 합성 직무 중 증거가 맞는 직무만 정렬합니다. 요구 역량 가중치를
2배로 반영하며, 동일 역량 중 가장 강한 증거를 쓰고 동점은 직무 키로 정렬합니다.
점수는 **관측된 증거의 커버리지**, 합격 확률·학생 평가가 아닙니다.
미확인 요구 역량은 부족하다고 단정하지 않습니다. 추천 근거에 출처·증거를 남깁니다.

별도 PostgreSQL 테스트:

    npm install --prefix /tmp/dreamcatch-kg-pg-test @electric-sql/pglite
    NODE_PATH=/tmp/dreamcatch-kg-pg-test/node_modules node kg_pilot/test_postgres.cjs

메모리 내 PostgreSQL 엔진에서 실제 001, 221 SQL을 실행합니다. 서버 데몬·운영
Compose·전체 마이그레이션 검증은 별도입니다. 조직에서 허가한 로컬 *_test DB에도
기존 설치 절차로 DDL을 적용한 뒤 draft JSON을 시험할 수 있습니다:

    python -m kg_pilot.validate_mapping kg_pilot/department_jobs_draft.json
    KG_TEST_DATABASE=dreamcatch_kg_test python -m kg_pilot.import_draft kg_pilot/department_jobs_draft.json

가져오기는 비어 있는 테스트 DB 전용이며 신규 그래프를 승인하지 않습니다.
승인된 운영 자료가 준비되기 전까지 recommend_local은 실제 추천을 반환하지 않습니다.

## 다음 단계

- NCS 직무능력표준 https://www.data.go.kr/data/15128213/openapi.do,
  고용정보원 NCS 표준직무기술서 https://www.data.go.kr/data/15088876/openapi.do 를
  신청해 출처 ID·수집일·이용조건·승인자를 기록합니다. Work24/CareerNet 원문은
  별도 이용조건을 확인하기 전에는 커밋 또는 적재하지 않습니다.
- 대표 직무 10~20개부터 상담사와 매핑 및 한국어 결과를 검토한 뒤 약 250개로
  확대합니다. 여러 학과가 동일 직무 마스터를 공유합니다.
- 실제 DB에서 SELECT version() 및 pg_available_extensions의 vector 행을 확인합니다.
  pgvector가 확보되면 한국어·다국어 후보 Qwen3-Embedding-0.6B의 설정 버전,
  출력 1024 차원 및 직무 설명 검색을 검증합니다. 초기 정확 검색으로 시작하며
  벡터 유사도는 후보 검색에만 씁니다. 활성화·확장 설치를 이 마이그레이션에서
  자동화하지 않습니다.
- app의 Qwen 연동은 승인된 근거로 설명을 생성하는 후속 단계입니다. 점수·순위
  산정과 분리합니다. 승인된 자료와 학내 시험 환경으로 테스트하기 전 실제 추천
  품질 및 데이터 보호, pgvector/LLM 연결, 성능은 미검증입니다.

### 실서비스 연결 전 확인 순서

1. 권한이 있는 학사 담당자가 승인한 학과 기준표에서 대학·학과 이름에 대응하는
   복합코드만 내보냅니다(학생 레코드는 필요 없음). 동일 이름/여러 후보/미연결은
   자동 추정하지 말고 미연결 목록으로 반환합니다. 검토된 코드만 테스트 그래프에
   먼저 넣습니다. 예정 학과·전공 미선택은 운영 중 학과로 승격하지 않습니다.
2. 담당자가 직무·역량 분류, 교육과정 연결, NCS 원문 식별자·이용조건, 직무별
   자격을 확인합니다. 기존 직무/역량 ID는 실제 dc.job_role / dc.skill을 조회해
   정확히 같은 의미로 검토된 경우에만 nullable legacy ID 필드에 기록합니다.
   초안 적재와 정식 승인 작업의 권한은 분리합니다.
3. 테스트 환경에서 새 학생 본인 전용 FastAPI 직무 발견 엔드포인트를 별도 기능
   플래그(기본 비활성)로 연결합니다. 서버 인증의 student UID로 승인된 근거만
   읽어 역량 증거로 정규화하고 recommend_local을 호출합니다. 현재 채용공고
   추천 엔드포인트는 대체하지 않습니다. 전체 점수·근거를 확보한 후 필요할 때
   Qwen 설명을 추가하고, 실패 시 근거 목록을 그대로 반환하는 방식으로 검증합니다.

## 2차 파일럿: 동일 역량 노드 공유와 TOP 5 그래프

운영 중 80개 학과 × 8개 = 640개 초안 연결, 공통 직무 285개, 직무당 6개
요구 역량으로 관계 1,710개입니다. 962개 공통 노드 중 266개가 여러 직무에
재사용됩니다. 전공 관련만으로 직무를 정하지 않으며, 17개 신설 예정 학과에는
연결을 만들지 않았습니다. 검증이 필요한 직무·역량 예시이며 공식 직무 분류나
자격 충족을 뜻하지 않습니다.

같은 노드 이름은 NFKC·대소문자·공백 정규화와 명시적 별칭으로 합칩니다. 분류가
서로 다르면 작성 다수 분류, 동률에서는 기술 → 지식 → 역량 순서로 임시 결정합니다.
이견은 category_candidates에 남겨 담당자가 검토할 수 있게 했습니다.

점수 = 역량 증거 충족률 × 85점 + 학과 관련도 × 15점. 충족률은 전체 요구 노드
가중치 합으로 나눕니다. 필수:우대 가중치는 2:1이고, 학생 증거의 강도 × 신뢰도로
기여를 조정합니다. 동일 노드의 중복 증거는 가장 강한 하나만 쓰고, 학과 일치만
있고 역량 증거가 없으면 추천하지 않습니다. 전공 밖 직무도 상위에 나올 수 있습니다.
총점·충족률 동률이면 직무 키로 재현 가능하게 정렬합니다. 점수는 확률·학생 등급이
아니며 확인되지 않은 기술은 '미확인'으로 남깁니다. 결과에는 점수 내역, 매칭 개수,
노드별 증거와 미확인 노드가 포함됩니다.

    python -m kg_pilot.demo
    python -m unittest -v kg_pilot.test_pilot kg_pilot.test_rank_graph
    KG_TEST_DATABASE=dreamcatch_kg_test python -m kg_pilot.import_draft \
      kg_pilot/department_jobs_draft.json kg_pilot/skill_graph_draft.json

222 SQL을 추가한 뒤에만 확장 그래프를 적재하십시오. 초안 적재에는 학사 원본 코드나
학생 개인정보가 없습니다. 임의 승인 없이 자동으로 동작하는 것은 명시적으로
실행하는 합성 시연 CLI뿐입니다. 승인 DB 함수는 승인된 관계만 읽고, 승인된
대학·학과 코드 연결이 있어야 학과 점수를 적용합니다. 기존 화면과 FastAPI
직무 추천 라우트는 수정하지 않았습니다.
