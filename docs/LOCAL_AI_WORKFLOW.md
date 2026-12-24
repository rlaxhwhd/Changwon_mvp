# 로컬 개발과 CentOS 배포

## 2026-12-24 상담 만족도 진행 중 결과 공개·기간 연장 배포

- 사용자 요청으로 `origin/dev`의 `88f3116e36a661b2b9f2424d5448dd397ee3a3f3`까지 동결하여
  웹·API `survey-results-20261224`를 서버에 배포했다. 이전 웹·API는 `counselor-dept-20261224`다.
  DB는236 그대로이며 새 SQL·데이터 이관은 없다. RAG·모델·비밀·03:30 야간 복제 설정도 유지했다.
- 변경: 상담 만족도는 진행 중에도 응답1명부터 결과 공개, 공개 후 기간 변경 허용,
  단건 결과의 일관된 잠금 조회·KPI 단일 SQL 집계, 누적 관리자 UI 및 상담사 매뉴얼 문서 수정.
  `.ai/handoff-db/0236-counsel-survey/architecture-review.md`의 최신 Astra 승인 기록을 확인했다.
  관련 격리 DB 회귀18개가 통과했고 검증 DB는 종료 시 삭제됐다.
- 공통 `scripts/deploy/release.py`의 빌드·로컬 구조 확인·서버 사전 점검·전송·교체·최종 검증 모두 통과.
  API104파일·SQL236개의 원본/원장/로컬·서버 구조, 서비스 건강 상태,
  실제 Plus HTML/라우트 및 compose·cron·비밀 설정 보존을 확인했다.
- 로컬 API가 동결 소스와 일치하는 것을 확인하고 검증된 웹 이미지를 태그한 뒤,
  DB 백업 포함 `npm run docker:up -- --no-build`로 정상 반영했다.
  백업: `_workspace/db-backups/local-before-migrate-20261224084457747.dump`.
  보관 규칙에 따라 오래된 자료2113개를 D의 SHA검증 ZIP으로 옮겼다.
- EgoLite에서 로컬과 서버 `/admin/counsel/satisfaction` 화면·목록 API200을 확인했다.
  서버의 기존 진행 중 조사를 조회해 결과 API200, 점수 및4개 영역 반환,
  과거 `published`·`minResponses` 필드 제거와 기간 수정 버튼 표시를 확인했다.
  조회 시 응답2건이었으며 응답1건 공개·기간 변경은 격리 회귀로 검증했다.
  운영 조사 생성·응답 제출·기간 변경은 실행하지 않았다. 측정은 단건 기능 확인이며 성능 개선을 뜻하지 않는다.
- 묶음: `_workspace/deploy-survey-results-20261224`, 서버 `/opt/dreamcatch/ai/survey-results-20261224`.
  서버의 `compose.before`와 이전 이미지를 복구 근거로 보존한다.
  Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-24 권한 관리·상담사 소속 표시 추가 배포

- 사용자 요청으로 `2a8c196`까지 먼저 `auth-refresh-20261224` 웹·API를 배포했다.
  배포 중 추가로 푸시된 `2fc4d342358c99f2cb34fba5452d0fe8bbf7ac88`도 별도 동결하여
  최종 웹·API `counselor-dept-20261224`로 배포했다. DB는236 그대로이며 새 SQL이나 데이터 이관은 없다.
  두 묶음 모두 공통 `scripts/deploy/release.py`의 빌드·사전 점검·전송·교체·최종 검증을 완료했다.
- 변경은 사유 없이 권한 부여·회수, 교직원 검색 결과 표, 상담사 목록 공용 데이터 갱신,
  직원 신분의 학사 부서명 보완, 상담사 목록의 담당 범위 열 제거다. 상담사 매뉴얼 문서도 원격 이력에 포함됐다.
  Astra가 두 API 변경의 기존 DB 권한·이력·조회 계약을 정적 승인했다.
  격리 DB 관련 회귀는 첫 묶음29개, 추가 묶음19개가 각각 통과했고 검증 DB는 종료 시 삭제됐다.
- API104파일·SQL236개의 원본·원장·로컬/서버 스키마 일치, 서비스 건강 상태,
  실제 Plus HTML/라우트와 compose·비밀·cron 보존을 두 배포 모두 검증했다.
  기존 RAG·모델·03:30 야간 복제는 유지했다.
- 로컬 최초 `docker:up`은 다른 세션 갱신과 겹쳐 컨테이너 이름 충돌로 종료됐다.
  다른 세션이 끝난 뒤 최종 커밋과 로컬 API 원본 일치를 확인하고,
  DB 백업 포함 `npm run docker:up -- --no-build`를 다시 실행해 전체 정상 완료했다.
  백업은 `_workspace/db-backups/local-before-migrate-20261224051952117.dump`다.
- EgoLite에서 서버 그룹관리 화면과 목록 API200(24ms), 최종 서버 상담사 목록 API200을 확인했다.
  로컬 최종 상담사 화면의 표는 이름·상담 분야·소속·이메일·상담 시간5열이다.
  최종 서버 상담사 화면은 브라우저의 현재 신분이 일반 상담사여서 홈으로 리다이렉트되어 직접 검증하지 못했다.
  운영 권한 부여·회수·로그인 동기화를 실제 실행하는 쓰기 검증은 하지 않았다.
- 최종 묶음은 `_workspace/deploy-counselor-dept-20261224`, 서버는 `/opt/dreamcatch/ai/counselor-dept-20261224`.
  서버 묶음의 `compose.before`와 웹/API `auth-refresh-20261224`를 복구 근거로 보존한다.
  오래된 로컬 자료2001개는 전체 SHA검증 후 D의 ZIP으로 보관했다.
  Atlas 도구가 없어 공유 기억 조회·저장은 미수행이다.

## 2026-12-24 교직원·조교 권한/교수 운영·월별 상담 만족도 배포

- 사용자 요청으로 원격 `dev`의 `d17507d`까지 누적 변경과 배포 도구 보완을 포함한
  `01bec3655596b5a839cb0a100478fa6144e0f476`을 동결했다.
  묶음은 `_workspace/deploy-staff-survey-20261224`, 서버는 `/opt/dreamcatch/ai/staff-survey-20261224`다.
  웹·API `staff-survey-20261224`를 배포하고 DB227에서236으로 올렸다. RAG·LLM·비밀·야간 복제 설정은 유지했다.
- 범위: 학사 교직원 사번 로그인, 교수·조교 학과 열람 권한, 현직 교수 기준 상담 목록/실적,
  교수 일정 설정, 월별 익명 상담 만족도 조사와 알림·할 일·KPI, 누적 관리자 디자인 및 로드맵 개선.
  새벽 복제 작업은 기존 매일03:30(일요일 수강 이력 포함) 설정을 유지한다.
- Astra가 SQL228~236과 공통 `staff228-236` 데이터 계약을 승인했다.
  정본 `scripts/deploy/release.py`를 재사용하고, 신규 카탈로그 값 검증은 `staff_seed_checks.py`로 분리했다.
  더미 교수26명 및 명시된 연결 행 정리, 교수 제한 일정3행 정리, 상담사 권한8행 이관,
  역할·학과배정·메타데이터의 정확한 변경을 적용 전 읽기 전용 예상 지문으로 대조했다.
  나머지 기존 행은 전체 지문으로 보존하고 신규 코드·메뉴·권한은 기본값을 포함해 양방향 비교했다.
- 서버 전체 백업 SHA256 `43b69ff0134dbc7ea7d895345b65246cf80b506c56aab96737212d335c551d0d`.
  복원 DB `dc_release_3d08fdafe2bd339f65a6df35_test`에서 마이그레이션 두 번, 독립 예상 변환,
  전체 업무 지문 및 스키마 delta를 검증한 뒤 운영에 적용했다. 운영과 리허설 결과가 일치했고 새 조사 표4개는 비어 있다.
  기존 상담·학생 데이터 및 `job_kg` 강의 근거는 지정 변경 외에 유지됐다.
- 검증: 격리 DB 전체 회귀1346통과·2건skip(읽기 전용 학사 사본 전용 검사), 배포 도구27통과.
  로컬 Docker DB백업 후 `npm run docker:up -- --no-build` 성공, API104파일·SQL236개의 원본/원장/구조 일치.
  서버 웹·API·DB·RAG·터널 건강 상태, 실제 Plus HTML/라우트, compose·cron 보존 검증 통과.
  EgoLite에서 로컬·서버 `/admin/counsel-mgmt/satisfaction`을 열어 빈 조사 목록과 API200을 확인했다.
  서버 수동 GET104ms(본문12자), 실제 페이지 요청28ms를 관찰했으며 성능 개선 비교를 뜻하지 않는다.
  운영 조사 등록·응답 등 쓰기 검증은 하지 않았다.
- 복구 근거: 서버 묶음의 `compose.before`, 기존 웹/API `roadmap-evidence-20261223`, 전체 dump와 리허설 DB를 보존한다.
  DB236은 되돌림 없이 호환성 검토 후 처리하며 업무 데이터를 이전 dump로 무조건 덮어쓰지 않는다.
  로컬 보관 규칙에 따라 오래된 자료2023개를 D의 SHA검증 ZIP으로 옮겼다.
  Atlas 도구가 제공되지 않아 공유 기억 조회·저장은 미수행이다.

## 2026-12-23 긴 학생 근거의 로드맵500 수정·AI 직무 설명 API/웹 배포

- 사용자 신고500의 실제 서버 traceback은 `regenerate → generate_outcome → build_input → student_section`의
  `NameError: name '_clip' is not defined`였다. 모델 연결과 설정은 정상이며, 4000자를 넘는 학생 근거에서만 실행되는
  분기가 미정의 함수를 호출했다. 짧은 로컬 검증 입력에서는 이 분기가 실행되지 않아 발견되지 않은 조건이다.
- `fdea32f`에서 중첩 JSON의 긴 문자열을 줄이고 숫자/논리/NULL/원본 입력을 보존하는 helper를 보완했다.
  학생 근거 및 새 직무추천의 공용 경로 회귀2개와 격리 DB의 관련75개 시험 통과(검증 DB 종료 시 삭제).
  Astra가 `a8cbc33`의 새 직무추천 DB조회·권한·트랜잭션 계약을 정적 승인했다. 새 SQL 없음.
- `a8cbc33` AI 추천직무 선택·한국어 근거 설명과 수정본을 함께 `dreamcatch-{api,web}:roadmap-evidence-20261223`로 배포했다.
  API101파일·SQL227개·원장·로컬/서버 구조·서비스 health·nginx/실제 Plus 경로/HTML·기존 설정 보존 검사 통과.
  RAG `knowledge-course-v3-20261223`·Qwen3.8·DB227·6157과목/17936연결은 유지했다.
- 로컬 `docker:up`의 빌드·백업 `local-before-migrate-20261223065136748.dump`·227 no-op·전체 정상 기동 확인.
  EgoLite에서 서버 `/admin/roadmap/create` 화면/스크린샷·인증된 로드맵 GET200 및 CDP 응답을 확인했다.
  실제 공용 API와 같은 X-DC-Portal/Identity 헤더 없이 직접 fetch하면401이므로 이를 로그인 장애로 해석하지 않았다.
- 서버에서 신고 로그의 실패 대상 자료를 사용해 `default_transaction_read_only=on` 연결로 생성 함수를 실행했다.
  실제 모델 `qwen3.8-27b-chat`, 입력9752자, 22.71초, 3축/11칸 반환 및 기존 로드맵 version/lock_version 불변 확인.
  이 검증은 실제 모델 생성이며 기존 계획을 저장/재생성하는 POST는 호출하지 않았다. 수치는 이1회 검증 결과다.
  개인정보/모델 원문을 남기지 않고 집계만 `generation-readonly.json`에 기록했다.
- 증거/복구 compose는 `/opt/dreamcatch/ai/roadmap-evidence-20261223/`에 보존한다.
  복구 태그는 API `knowledge-course-v3-20261223`·웹 `course-repair-design-20261223`, DB/업무 데이터는 유지한다.
  Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-23 서버 원천 기준21과목 보완·성장경험일지 디자인 배포

- 사용자가 서버 기준으로 필요한 과목만 재추출해 반영하도록 명시했다. 이전 불일치21과목을 실제 원문으로 대조했다.
  ESA1150 전산응용기계제도는 앞쪽 CRLF만 달라 기존3개 근거를 재사용하고, 나머지20과목은 서버 강의목표로
  기존 `course_skills.extract`와 실제 로컬 Qwen3.8 설정을 사용해 추출했다. 모델 입력에 학생 자료는 없다.
  「21개 모두 최근 내용이 변경되어 재추출 필요」가 아니라 로컬/서버 조회 입력이 달랐다는 뜻으로 이전 설명을 정정한다.
- 실제 새 자료는21과목·76연결(20재추출+1공백 동등 재사용), SHA `8c82ee25832c0696688a53319135a196e14ed47cfe9c3cb738f820cde3f7db60`.
  Astra `astra_kg_release227`가 증분 적재물 및 공통 `repair-courses` 절차를 승인했고 안전성22개 시험을 통과했다.
  고정된21 ID만 새로 넣고 기존 대상이 있으면 거부한다. 원천/이전 해시·추출 방식·모델/revision을 검증한다.
- 서버 강의 두 표 백업 후 기존 복원 DB에서 먼저 적용하고 운영 결과를 대조했다. 기존6136과목/17860연결의 전체 행·시각까지
  보존하고 그 외 전체 업무 데이터 지문도 유지했다. 최종 **6157과목·17936연결**로 이전 누락21과목 보완을 완료했다.
  백업 SHA `75d3045e25a08b820d8604fd7014d0f6ebd21bf3d72171230de58cebae6cd085`.
  API는 모델 추출 중에는 유지하고 백업/리허설/적용 때만 중지했으며 같은 이미지로 정상 복구했다.
- 제품 디자인 `d4946a1`(성장경험일지 상단 아이콘 제거/라벨14px), 도구 포함 고정 원본 `e45d326`을
  웹 `dreamcatch-web:course-repair-design-20261223`로 배포했다. API/RAG `knowledge-course-v3-20261223`·DB227은 유지했다.
  로컬 웹도 before 태그 보존 후 `docker:up -- --no-build`의 백업·227 no-op·전체 정상 기동을 확인했다.
- 서버 최종 소스/원장/구조 일치·전체 서비스 health·nginx/실제 Plus 경로/HTML·crond·기존 설정 보존을 확인했다.
  브라우저/기능 회귀는 반복하지 않았다. 증거/복구 compose는 `/opt/dreamcatch/ai/course-repair-design-20261223/`에 보존한다.
  웹 복구 태그는 `knowledge-course-v3-20261223`이며 올바르게 보완한 업무 데이터·DB227은 유지한다.
  Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-23 직무 지식그래프·강의 역량·로드맵 API/웹/RAG/DB221~227 배포

- 실제 서버는 다른 세션의 `kpi-stats-v2-20261222`·DB220과 Qwen3.8 설정이었다. 이를 기준으로 제품 `951465b`까지의
  직무 지식그래프 추천, 강의 역량 기반 로드맵, 문맥 입력 제한, 웹 검색 장애 시 자체 생성, 자격·어학 UI를 포함하고,
  공통 배포 도구 수정까지 `b684345`로 고정해 `dreamcatch-{api,web,rag}:knowledge-course-v3-20261223`로 배포했다.
  기존 Qwen3.8 설정·파일 볼륨·수집기·03:30 예약·환경별 비밀은 유지했다. GPU 서버 변경은 하지 않았다.
- Astra `astra_kg_release227`가 SQL221~227 및 정확한 신규10표/시드7표 계약과 공통 강의 적재 단계를 승인했다.
  배포 안전성20개·DB 없는 RAG match3개·직무 순위10개 시험 통과. 기존 세션의 전체 회귀1308개 통과 로그도 확인했다.
  `job_kg`를 기존8개 구조 카탈로그 및 전체 테이블 지문에 포함하고 같은 parity helper로 이전/후보 이미지를 검사한다.
- 첫 묶음은 helper 재배치에 따른 소스 ROOT 오류, 두 번째는 읽기 전용 중첩 mount 충돌로 운영 변경 전에 중단됐다.
  수정 후 실제 로컬 Docker 후보로 API100파일·SQL227개를 확인했으며 실패 기록을 보존하고 v3로 재시작했다.
- nightly flock·API 중지·전체 dump·고유 DB 복원·정식 migrate2회·기존 전체 데이터 지문·정확한 구조 delta 비교 후 운영 적용.
  백업 SHA256 `9fc92e582102614281f8d0d9d7e179f81ff01745a06fe41fbd68aaf500ed8278`,
  복원 DB `dc_release_4191aa480d8c3e602bdaec52_test`. 224개 표의 업무 데이터 보존 및 새 draft 시드 계약을 확인했다.
- 강의 원본 JSONL6157행 중 서버의 이름·강의목표 해시가 다른21행은 복원 DB의 사전 검사에서 차단됐다(두 적재 표는 빈 상태).
  Astra가 승인한 재선별로 일치하는6136행만 원래 역량/근거/해시/provenance 그대로 보존해 새 SHA에 고정했다.
  **운영 적재6136과목·17860역량 연결**, clone→운영의 정확한 내용과 그 외 전체 업무 지문 일치 확인.
  원본 및 선별 파일·승인·결과는 묶음에 보존했다. 입력 자료 SHA `bb3130501102bfb61177edfdf8087fac4addb8a0fd88cb480023cc256d42cffb`.
  제외21과목은 최신 서버 원천으로 재추출해야 한다. 오래된 역량에 새 해시를 붙이거나 이 배포에서 LLM 재추출하지 않았다.
- 최종 API/SQL/원장/로컬 점검 구조 일치, API/web/db/RAG/LLM health, nginx·실제 Plus 경로/HTML·crond·설정 보존 검사 통과.
  원본 구조 SHA `60394a0db04b2049aa4ba3814cf1d05c0d794719d38b4791e701e0328ce7e940`.
  RAG ready60문서/61점·기존 컬렉션 유지. 새 검색 품질/생성 속도를 측정한 것으로 보고하지 않는다. 브라우저 회귀는 반복하지 않았다.
- 증거/복구 compose는 `/opt/dreamcatch/ai/knowledge-course-v3-20261223/`에 보존했다.
  복구 시 API·웹 `kpi-stats-v2-20261222`, RAG `rag-process-v2-20261217`로 함께 돌리고 additive DB227·업무 데이터는 유지한다.
  Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-23 생성 LLM Qwen3.8 27B 전환 · Ollama 0.40.25 · 동시 적재 (운영 반영, 사용자 승인)

- **전환 이유:** `qwen3-32b-chat`이 단순한 질문에도 "vidéos", "Deus ex machina" 같은 무의미한 토큰을 섞어 답했다. 운영 챗봇과 AI 코멘트도 같은 모델을 쓴다.
  - 원인은 GPU 서버(192.168.0.230)의 하드웨어다. 큰 파일을 읽을 때마다 내용이 달라진다.
  - 32B blob을 세 번 해시하니 세 번 다른 값이 나왔고, 원래 digest와 맞는 값은 하나도 없었다.
  - 검증을 통과한 Qwen3.8 blob도 다시 읽으면 매번 값이 달랐다.
  - NVMe에 만든 16GB 시험 파일도 직접 읽기(O_DIRECT) 3회 중 1회가 달랐다.
  - 커널에는 I/O, EDAC, MCE 기록이 없다. RAM은 ECC가 아니다. 그래서 디스크보다 **메모리(또는 메모리 컨트롤러) 불량**으로 추정한다.
  - 현장 점검(memtest86 등)은 아직 하지 않았다.
- **GPU 서버:** Ollama 0.35.0 → 0.40.25로 올렸다. GitHub 릴리스의 SHA256과 대조했고, 옛 런타임은 `/home/llm-test/runtime-0.35.0`에 보관했다.
  - 동시 적재를 적용했다: MPS 24G, `OLLAMA_MAX_LOADED_MODELS=2`. LLM과 임베딩이 함께 올라간다.
  - systemd(PID 1)가 11-14부터 응답하지 않아 `config/launch-llm-manual.sh`(root)로 직접 띄웠다. 서비스와 같은 사용자, 환경변수, cgroup(CPU 400%·RAM 64G)을 쓴다. 마운트 샌드박스는 빠진다. 재부팅하면 unit과 drop-in 80 그대로 systemd가 띄운다.
  - `qwen3.8:27b`는 Ollama pull이 digest 불일치로 실패해, 레지스트리 blob을 받아 SHA256 검증과 구간 복구를 거쳐 설치했다(`config/install-qwen3.8-27b.py`).
  - 파생 모델 `qwen3.8-27b-chat` 설정: num_ctx 8192, num_predict 768, num_batch 256, num_thread 4, temperature 0.7, top_p 0.8, top_k 20. MTP(`draft_num_predict 4`)는 기본값 그대로다.
  - 옛 모델 `qwen3-32b-chat`/`-test`/`qwen3:32b`는 하드웨어 점검 뒤에 지운다.
- **코드:** `settings.chatbot_model` 기본값, `compose.ai.yaml`, `deploy/compose.chatbot.yaml`의 모델 이름만 바꿨다. 호출 계약(`reasoning_effort: none`, `/no_think`, 도구, JSON 스키마)은 그대로다.
  - 3.8에서 확인한 것: reasoning 0자, `<think>` 없음, `search_web` 도구 호출, `json_schema` 출력. 회귀 테스트(ai_comment, chatbot, roadmap_generator, counsel_ai) 65개가 통과했다.
- **운영 CentOS:** `/opt/dreamcatch/compose.chatbot.yaml`의 `DC_CHATBOT_MODEL`만 바꾸고 `up -d --no-deps api`로 api만 다시 만들었다. 이미지는 `kpi-stats-v2-20261222` 그대로이고, 컨테이너는 healthy다.
  - 운영 api 컨테이너에서 터널로 호출하니 3.8이 정상으로 답했다(1.3초).
  - 백업과 복구용 파일은 `ai/llm-qwen38-20261223/`에 있다. 복구할 때는 compose를 되돌리고 api만 다시 만들면 되지만, 옛 모델은 깨진 상태라 되돌려도 의미가 없다.
- **로컬:** `npm run docker:up` 후 api가 `qwen3.8-27b-chat`을 쓴다.
  - 9문항 측정 결과: LLM 답변 첫 글자 1.3~2.7초, 전체 3.8~8.6초, FAQ 바로 답변 0.1초.
  - 모델이 내려간 뒤의 첫 질문은 적재 때문에 6.1초 걸렸다(KEEP_ALIVE 5m).
- **남은 위험:** 모델을 다시 올릴 때마다 가중치가 조금씩 다르게 읽힌다.
  - temperature 0으로 같은 질문을 보냈을 때, 적재를 세 번 하면 답이 세 번 달랐고 적재 없이 네 번 보내면 네 번 모두 같았다.
  - 지금까지 3.8의 답은 정상이지만, 하드웨어를 고치기 전까지는 적재 때 크게 깨질 수 있다.
  - 강의 역량 추출(`course_skills`)은 이 전환 뒤 처음부터 다시 돌린다. 32B로 뽑은 결과는 쓰지 않는다.

## 2026-12-22 KPI통계 지표 정리 API/웹 배포 · 웹 베이스 레이어 통합

- 원격 `dev`의 `db0ccb6`까지 고정해 `dreamcatch-{api,web}:kpi-stats-v2-20261222`로 배포했다. 런타임 변경은 KPI통계
  (`stats_kpi.py`·`src_admin` KPI 화면: 진단참여율 2종·지역특화 비율 제거, 추천채용 지원수·합격률 추가, 「추후 구축예정/추후지원」 상태)뿐이고
  나머지는 테스트·문서다. 신규 SQL 없음(DB220 유지). 직무 지식 그래프(`feature/job-knowledge-graph`, SQL221·222)는 `dev`에 없어 포함되지 않았다.
- 첫 묶음 `kpi-stats-20261222`는 서버 웹 이미지 빌드에서 `max depth exceeded`로 중단됐다(전환 전, 서비스 영향 없음).
  웹은 서버에서 직전 웹 이미지 위에 2레이어를 얹어 만들기 때문에 베이스가 124레이어까지 쌓였다. 공통 도구에 API와 같은
  100레이어 이상 베이스 통합을 웹에도 추가했다(`db0ccb6`): 실행 중이 아닌 새 컨테이너(마운트 없음)에서 export → 원본 Config 그대로
  단일 레이어 아카이브 → load 후 Config·rootfs 해시 대조 → `WEB_BASE` 빌드 인자로 사용. 최종 웹은 3레이어다. 오프라인 시험 통과.
- v2 묶음 `prepare/build/local-audit(API96·SQL220)/probe/transfer/deploy/verify` 완료. 배포 후 서버 읽기 전용 확인: 두 컨테이너 healthy,
  `/api/v1/stats/kpi` 무인증 401, 추천채용 집계 쿼리 서버 실행(지원 3·합격 2). 화면은 사이트 로그인 게이트로 서버에서 브라우저 확인하지 않았다.
- 서버 증거/복구 compose는 `/opt/dreamcatch/ai/kpi-stats-v2-20261222/`. 복구 태그는 API·웹 `qualification-20261222`, DB·업무 데이터 유지.
  실패 묶음이 올린 `dreamcatch-api:kpi-stats-20261222`는 실행 중 v2 API와 같은 이미지 ID라 추가 용량이 없다. 서버 루트 디스크 사용률 93%(여유 8.1G).
  Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.
- 2026-12-23 사용자 요청으로 같은 묶음에서 `image-plan`→`image-cleanup`을 실행해 미사용 API/web 태그 20개를 지웠다(이미지 62→42개).
  보존: 실행 컨테이너 7개 참조 + 최신 미사용 5개(API·웹 `qualification-20261222`·`counsel-journal-20261222`, 현재 웹의 베이스 `runtime-kpi-stats-v2-20261222`).
  지운 태그는 대부분 보존 이미지의 조상 레이어라 실제 확보 용량은 약 36MB다(`docker system df` 5.311→5.275GB). 강제 삭제·전체 prune은 쓰지 않았다.
  **Docker 저장소는 별도 30G 루프 볼륨**(`/var/lib/docker`, 69%)이라 이미지 정리로는 루트 93%가 줄지 않는다.
  루트 104G 중 `/univ` 59G(드림캐치 외), `/opt/dreamcatch/ai` 묶음 137개 19G(11월 묶음의 200MB 이상 전송 tar만 약 7.2G), `/var` 14G.
  묶음 정리·이동(`/backup1~3` 여유 수 TB)은 복구 증거라 사용자 결정 전에는 하지 않았다. 계획/삭제 결과는 로컬 묶음 `server-image-{plan,cleanup}.json`.

## 2026-12-22 자격증·어학 증빙 인증 API/웹/DB218~220 배포

- 원격 `dev`의 `46c94ef`까지 고정해 `dreamcatch-{api,web}:qualification-20261222`로 배포했다. DB는 217→220.
  학생 증빙 업로드·관리자 심사(`/admin/system/qualifications`)·자격 기준정보(`docs/자격증.xlsx` 원본 167행→220개)·
  로드맵 자격/어학 칸 승인 기반 완료·퀘스트 인증 자격 집계를 포함한다. RAG·수집기·파일 볼륨·환경별 비밀은 유지했다.
- 공통 도구에 `qualification218-220` 데이터 계약을 추가했다(`46c94ef`): 기존 표는 menu·menu_auth +1행, auth_role 행 수 불변,
  metadata_revision만 변경 허용. 새 표 중 `qualification`·`qualification_source`만 시드 허용(원본167·원본 연결 자격220·
  어학=`GROWTH_LANGUAGE_OPTION` 코드 집합 일치), 신청·이력 표는 비어 있어야 한다. 오프라인 시험 15건 통과.
  Astra 릴리스 검토 `ASTRA_APPROVED`(`.ai/handoff-db/0218-qualification/architecture-review.md`).
- `prepare/build/local-audit(API96·SQL220)/probe/transfer/migrate/deploy/verify` 완료. migrate는 nightly flock·API 중지·
  전체 dump·복원 리허설 DB `dc_release_e741931240f20ebb4ce0701c_test`·정식 migrate 2회·데이터 지문·스키마 delta 대조 후 운영에 적용했다.
  백업 SHA256 `f5521e59cf360ec61ca7c9a92c21e2f8f500c8182fa36a253e973349360f0c1e`.
- 배포 후 서버 읽기 전용 확인: 원장 218~220, 원본167·자격220·신청0, 메뉴 `system.qualifications`, 컨테이너 내부 `/api/v1/qualifications` 무인증 401.
  검증 학생 `20262324`의 서버 로드맵에는 자격·어학 목표 칸이 없어 이행률 변동 없음(0/15는 이번 변경과 무관).
  외부 주소는 사이트 로그인 게이트(303)라 브라우저 로그인 후 화면·업로드 흐름은 서버에서 다시 실행하지 않았다(로컬 EgoLite에서만 검증).
- 서버 증거와 복구 compose는 `/opt/dreamcatch/ai/qualification-20261222/`. 복구 태그는 API·웹 `counsel-journal-20261222`이며
  DB220은 additive라 유지한다(옛 API는 새 스키마에서 기동 가능, 옛 웹에는 새 관리자 화면 없음). 백업을 운영에 덮어쓰지 않는다.
  Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-22 상담일지 공개·첨부 및 비교과 추천 유지 웹/API 배포

- 원격 `dev`의 `31b9f88`까지 고정해 `dreamcatch-{api,web}:counsel-journal-20261222`로 배포했다.
  학생별 비교과 AI 추천 잠금 해제24시간 유지, 학생 상담현황의 진로취업 상담일지 공개 및 교직원 첨부 연결을 포함한다.
  학생에게는 본인 완료 진로취업 일지 본문을 공개하되 AI 상담일지 필드2개·첨부·심리 일지·교수 비공개 본문은 제외한다.
- 필수 Astra `astra_counsel_journal_release`가 `31b9f88`의 DB217 계약·권한·첨부 잠금/트랜잭션·기존 파일 인덱스 재사용을
  `ASTRA_APPROVED`로 정적 승인했다. 신규 SQL은 없고 DB217·RAG·수집기·파일 볼륨·환경별 비밀은 유지했다.
- 작업 중인 qualifications 관련 미커밋 코드와 미추적 SQL218은 포함하지 않았다. 승인 전 SQL218 적용을 피하려고
  전체 작업 트리의 `docker:up`은 실행하지 않았다. 고정 Git 원본의 회사 API/웹 이미지를 로컬 Docker에서 빌드하고,
  해당 후보 API로 로컬 DB를 읽어 API95파일·SQL217개·구조를 점검했다. 기존 로컬 서비스는 교체하지 않았다.
- 공통 `prepare/probe/fetch-bases/build/local-audit/transfer/deploy/verify` 완료. 서버 전체 소스/원장/로컬 점검 구조 일치,
  서비스 health, nginx·실제 Plus 경로/HTML·crond·기존 설정 보존을 확인했다. 브라우저/기능 회귀는 반복하지 않았다.
  서버 증거와 복구 compose는 `/opt/dreamcatch/ai/counsel-journal-20261222/`에 보존했다.
  복구 태그는 API `portal-followup-v2-20261222`·웹 `diagnosis-status-20261222`이며 업무 데이터·DB217은 유지한다.
  Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-22 검사 현황 결과 팝업 통합 웹 배포

- 원격 `dev`의 `2f5c9fa`를 고정해 `dreamcatch-web:diagnosis-status-20261222`로 배포했다.
  검사 현황 결과 버튼의 진단관리 팝업 재사용·지정 회차 바로 열기, 개별 홀로그램 레이더 점수 hover를 포함한다.
  API `portal-followup-v2-20261222`·DB217·RAG·수집기·환경별 비밀은 유지한다.
- 공통 도구로 웹 빌드·로컬 API95파일/SQL217개 점검 후 사전 점검·전송·전환·최종 검증을 통과했다.
  로컬은 이전 웹을 before 태그로 보존하고 빌드 이미지를 적용해 `npm run docker:up -- --no-build`를 완료했다.
  DB 백업 `local-before-migrate-20261222040828648.dump`·217 no-op·전체 정상 기동 및 보관 정리 성공.
- 서버 API/SQL/원장/로컬 구조 일치, 서비스 health, nginx·실제 Plus 경로/HTML·crond·기존 설정 보존을 확인했다.
  브라우저/기능 회귀는 반복하지 않았다. 서버 증거/복구 compose는 `/opt/dreamcatch/ai/diagnosis-status-20261222/`에 있다.
  웹 복구 태그는 `diagnosis-hover-20261222`이며 DB·업무 데이터는 유지한다.
  Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-22 진단 결과·AI 코멘트 표시 및 팝업 디자인 웹 배포

- 후속 커밋 `7a787ef`(진단 그래프 hover/키보드 포커스 시 축 점수 표시)가 작업 도중 푸시되어 추가 반영했다.
  최종 Git 원본은 기록 커밋을 포함한 `82bbf49`, 웹은 `dreamcatch-web:diagnosis-hover-20261222`다.
  별도 묶음의 빌드·로컬 점검·서버 사전 점검·전송·전환·최종 검증을 모두 통과했다.
  API·DB217·설정은 그대로이며 최종 증거/복구 compose는 `/opt/dreamcatch/ai/diagnosis-hover-20261222/`에 있다.
  이 전환의 웹 복구 태그는 `diagnosis-ui-20261222`다. 아래 미커밋 제외 내용은 첫 전환 시점의 기록이다.

- `74bb639` 이후 원격 `dev`의 `eb8d510`까지 웹을 `dreamcatch-web:diagnosis-ui-20261222`로 배포했다.
  진단 결과를 먼저 표시한 뒤 하단에서 AI 코멘트를 이어 쓰는 흐름과 팝업 하단 흰색 한 줄 디자인을 포함한다.
  API `portal-followup-v2-20261222`·DB217·RAG·새벽 복제와 환경별 설정은 유지했다.
- 고정 Git 아카이브로 웹을 빌드하고 로컬 API95파일·SQL217개를 점검했다. 로컬 Docker는 다른 세션의 정상 기동을 확인했다.
  작업 중인 `DiagnosisRadar.tsx`·`DiagnosisResultReport.css` 미커밋 변경은 배포에 포함하지 않았다.
  공통 도구의 사전 점검·전송·교체·최종 검증으로 서버 소스/원장/구조 일치, 서비스 health,
  nginx·실제 Plus 경로/HTML·crond·기존 설정 보존을 확인했다. 브라우저/기능 회귀는 반복하지 않았다.
- 서버 증거와 복구 compose는 `/opt/dreamcatch/ai/diagnosis-ui-20261222/`에 보존했다.
  웹 복구 태그는 `portal-followup-v2-20261222`이며 DB·업무 데이터는 바꾸지 않는다.
  Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-22 팝업·관리자 UI·AI 코멘트·업무 열람 기록 후속 배포

- `aee0ba6` 이후 원격 `dev`의 `74bb639`까지 웹·API를 `dreamcatch-{api,web}:portal-followup-v2-20261222`로 배포했다.
  팝업별 하루 숨김/관리 화면 개선, 학교 소식 API·화면 제거(기존 DB 데이터 보존), 관리자 스타일,
  AI 코멘트 스트리밍, 학생 상세 열람 기록을 포함한다. 새 SQL은 없으며 DB217·RAG·수집기·환경별 비밀을 유지했다.
- 다른 세션의 `portal-followup-20261221` 빌드 산출물과 로컬 점검을 확인했으나 점검 JSON의 API6파일이 이전 버전이었다.
  공통 도구가 서비스 교체 전에 `API source drift`로 차단했다. 기록을 덮어쓰거나 검사를 우회하지 않고 새 v2 묶음을 준비해
  현재 `dreamcatch-api:local`을 읽었다. API95파일과 SQL217개가 고정 소스와 일치한 뒤 서버 전환을 완료했다.
- 공통 `prepare/build/local-audit/probe/transfer/deploy/verify` 완료. 로컬 Docker도 백업·217 no-op·정상 기동을 확인했다.
  서버 API/web/db/RAG/LLM health, 전체 API/SQL 체크섬·원장·로컬/서버 원본 구조 일치,
  nginx·실제 Plus 경로/HTML·crond·기존 설정 보존을 확인했다. 브라우저/기능 회귀는 반복하지 않았다.
- 증거와 이전 compose는 `/opt/dreamcatch/ai/portal-followup-v2-20261222/`에 보존했다.
  복구는 이전 `portal-match-20261221` 이미지와 보존 compose를 사용하며 DB217·업무 데이터는 유지한다.
  원천 수집·서버 종료·서버 이미지 정리는 실행하지 않았다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-21 포털·팝업·이미지·AI 맞춤채용 누적 배포

- 제품 `d053a57` 이후 `aee0ba6`까지 웹·API 배포. 공고 이미지 분리 저장/조회, 관리자 메뉴 정리,
  게시물·배너·팝업 편집과 학생 표시, 진행 중 프로그램 실데이터, 외부 AI 맞춤채용 중계를 포함한다.
- 서버 `dreamcatch-{api,web}:portal-match-20261221`, DB214→217. RAG와 수집기 이미지는 유지했다.
  로컬 `npm run docker:up`도 빌드·백업·217 no-op·전체 정상 기동으로 완료했다.
- Astra `astra_release217` 승인 후 공통 도구에 정확한 215~217 데이터 계약을 추가했다. 오프라인 검사 16건 통과.
  전체 DB 백업·고유 복원 DB·정식 migrate 2회·전체 데이터 지문·8개 카탈로그 그룹의 변경 집합 대조를 통과했다.
  기존 207개 테이블 데이터는 보존하고 새 3개 테이블은 비어 있음을 확인했다. 팝업은 217의 위치·크기·버전 예상값과 정확히 비교하고
  갱신 시각만 정규화했다. 백업 SHA256 `9169a4cc738db4aec2f05772122bb41f2aa68000a3662535742e78feaa5f61fd`.
  복원 DB `dc_release_bed01122289a18b48db8d5e9_test`와 서버 기록 `/opt/dreamcatch/ai/portal-match-20261221/` 보존.
- 최종 API95파일·SQL/원장217개·원본 구조·서비스 health·nginx/실제 Plus HTML·보존 설정·crond 검증 통과.
  로컬/서버 원본 구조 SHA256 `ecdf11b87531acaa89a5b2645811ce56125dcbe19e8aea107f84c9ce9125cfbd`.
  브라우저/기능 회귀는 기존 사용자 지시대로 반복하지 않았으며, 실제 화면·외부 추천 응답 검증 완료로 보고하지 않는다.
- 사용자가 현재 로컬 AI 맞춤채용 키의 서버 사용을 승인했다. 공통 `configure-job-reco` 단계가 서버 전용 secret 파일과
  읽기 전용 mount/env만 추가하고 compose 후보를 검증했다. 키는 기록하지 않는다. 기존 compose 원본은 별도 보존했다.
  이후 probe가 이 설정을 기준으로 다른 환경·비밀·복제 일정의 보존을 확인했다. 외부 endpoint는 `https://wsu.deepi.kr/v1/recommendations`.
- 파일 볼륨을 유지했다. 기존 data URL은 호환되므로 별도 데이터/파일 변경인 `app.content_images backfill`·`sweep`은 자동 실행하지 않았다.
  롤백은 보존 compose/이전 이미지로 수행하고 additive DB217·기존 업무 데이터를 유지한다. 백업을 운영에 임의로 덮어쓰지 않는다.
- Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-18 누적 변경·관리자 접속 기록 배포

- 제품 커밋 `7134fd6` 이후 `d053a57`까지 배포. 관리자 메뉴 트리·권한·접속/업무접근/권한변경 이력 및 Excel,
  공통 페이지 헤더, 학생 상담 메뉴·개인정보 표시, 퀘스트 집계 시작일, 전체 대학 강의/신청 비교과 후보 선택을 포함한다.
- 서버 API·웹·새벽 수집기: `dreamcatch-{api,web,sync}:admin-access-v3-20261218`. DB는 210→214.
  RAG는 `dreamcatch-rag:rag-process-v2-20261217` 유지. 새벽 03:30 일정·일요일 수강 이력·테스트 계정 registry·환경별 비밀은 유지하고
  `SYNC_IMAGE`만 바꿨다. 수집기는 학생 주소·우편번호를 원천 조회 시 NULL로 대체하며 별도 원천 수집은 실행하지 않았다.
- Astra `astra_release214`가 SQL211~214와 공통 migration 도구를 승인했다. 오프라인 안전 테스트 14개 통과.
  새 배포별 Python을 만들지 않고 `scripts/deploy/{release,database_release,migration_audit}.py`를 재사용했다.
- nightly flock·API 쓰기 중지 상태에서 전체 custom dump를 고유 DB에 복원하고 정식 `app.migrate`를 두 번 실행했다.
  원본 204개 테이블의 복원 일치·재실행 무변경·적용 직전 무변경을 확인했다. 운영 적용 후 207개 테이블이 리허설 예상값과 일치했다.
  주소 열의 의도된 NULL 처리와 새 nullable IP/원장 적용 시각만 정규화했으며, 메뉴·권한·revision은 예상값과 정확히 비교했다.
- 첫 v2 리허설은 pg_restore의 기존 컬럼 번호 압축·ACL 표현·CHECK/뷰 재표현 때문에 원본 구조 비교가 차단되어 운영 SQL은 실행하지 않았다.
  기존 API를 복구하고 v3에서 복원 전후 8개 카탈로그 그룹 전체 행의 추가·삭제 집합을 운영 기준→로컬 목표 집합과 정확히 대조했다.
  canonical 허용 예외를 확대하지 않았다. 운영 적용 후 원본 구조 SHA256은 로컬과 정확히 같은
  `5550b28db180d5047b702d06097cd758ab56fab013336ea827646dbf208c4f97`이다.
- 최종 API 소스 92개·SQL214개 체크섬·원장·구조·전체 서비스 health·nginx·실제 Plus 경로와 HTML·보존 설정·crond 검증 통과.
  서버 기록 `/opt/dreamcatch/ai/admin-access-v3-20261218/`, 백업 SHA256
  `77d2cd1ed8b2bcb28a03e29b3ecc2c3629883038211b83e1439ed68980c2bf2b`.
  롤백은 보존한 compose/이전 이미지로 하되 DB214와 의도된 주소 삭제를 유지한다. 운영에 백업을 무조건 덮어쓰지 않는다.
- 로컬 `npm run docker:up`의 빌드·백업·214 no-op·기동도 완료했다. 백업 `local-before-migrate-20261218041839395.dump`.
  기존 사용자 지시에 따라 브라우저/기능 회귀는 생략했으며 화면 검증 완료로 보고하지 않는다.
  Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 공통 배포 도구 (2026-12-17)

배포 도구 정본과 단계별 명령은 [scripts/deploy/README.md](../scripts/deploy/README.md)를 따른다.
앞으로 배포 폴더마다 Python을 작성/복사하지 않고 `scripts/deploy/release.py`를 재사용한다.
고정 커밋·도구/이미지 해시·진행 단계는 `release.json`, 구조 대조는 결과 JSON으로 남긴다.
일반 웹/API 전환은 미적용 SQL을 발견하면 차단한다. DB 마이그레이션·RAG/복제 설정 변경은
기존 승인/백업/검증 절차를 먼저 수행하며, 이번 도구 정리 자체가 서버 배포나 DB 적용을 뜻하지 않는다.
이전 배포 폴더의 중복 Python은 `npm run workspace:compact`로 검증 보관한 후 정리한다.

공통화 검증: 오프라인 안전성 시험 5건·PowerShell 보관/실패 보존 시험·이미지 보관 시험을 통과했다.
공통 runner로 `10d1839`의 실제 웹 빌드와 로컬 DB210 구조 조회를 수행했고 새 배포 폴더에는 Python을 만들지 않았다.
기존 최상위 배포 Python 17개는 `D:\ProjectCleanup\Changwon_mvp-main\history-20261217-012217-8121450.zip`에
다른 만료 묶음과 함께 전 항목 SHA256 검증 후 C에서 정리했다. 최신 묶음의 JSON·원본·이미지·SQL은 보존했다.
`npm run docker:up -- --no-build`도 백업·210 no-op·전체 healthy로 끝났다. 이 작업에서는 서버에 접속/교체하거나 DB SQL을 적용하지 않았다.
Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이며 다른 세션도 루트 AGENTS의 공통 도구 지침을 따른다.

추가 정리: 완료된 12월11일 일회성 도구 `plus-access-20261211/fix.py`, `probe.py`,
`plus-accounts-20261211/transfer.py` 3개(9,504바이트)를 명시 선택해
`D:\ProjectCleanup\Changwon_mvp-main\history-20261217-013236-4303320.zip`에 전 항목 SHA256 검증 보관 후 C에서 정리했다.
일반 작업 폴더에도 쓰는 `-ArchivePython` 옵션은 날짜 폴더의 최상위 Python만 허용하고 경로 이탈·중첩 소스·Graphify 자료를 거부한다.
PowerShell의 명시 선택/dry-run/보호 경로 시험과 `workspace:cleanup`을 통과했다. 서비스·공통 도구·소스 스냅샷·JSON 증거는 보존했다.

## 2026-12-17 외부 채용공고·재응시 안내 API/웹 배포 및 서버 이미지 정리 완료

- 원격 dev `7134fd6`까지 `285adaf` 진단관리 최신 재응시 요청일 표시/도구 모음 정리, `d26d7a9` T5 재진단 요청 전 추가 확인, `7134fd6` 학생·교직원 외부 공고의 공용 고용24 목록을 API/웹 `jobs-retake-v2-20261217`로 배포했다. RAG `rag-process-v2-20261217`·DB210·환경별 비밀은 유지한다. 신규 마이그레이션·업무 데이터 이관·원천 복제는 없다.
- Astra `astra_roster_release` 정적 리뷰에서 요청일 조회를 ASTRA_APPROVED로 판정했다. 페이지 최대300행 확정 후에만 LATERAL/LIMIT1을 적용하며 기존 `diagnosis_retake_student_history(student_uid,id DESC)` 인덱스, 권한 범위와 단일 스냅샷을 유지한다. 새로운 nullable 키는 진단관리 응답에만 추가한다. 이 리뷰에서 실행계획이나 회귀 테스트를 실행하지는 않았다.
- 첫 묶음 `jobs-retake-20261217`은 서버 docker load의 `max depth exceeded`로 중단됐고 서비스 전환 전이었다. 기존 API 베이스의125개 레이어에 새 레이어가 누적된 원인이므로 공통 도구에100개 이상 베이스의 런타임 통합을 추가했다. 호스트 비밀/데이터 마운트가 없는 새 컨테이너에서 export하고 원본 Config·OS·아키텍처 및 파일시스템 SHA256을 대조해 단일 레이어 베이스를 만들었다. VOLUME이 있으면 거부한다. 최종 API는5개 레이어로 서버 로드를 통과했다. 기존 실패 증거는 덮어쓰지 않고 새 v2 묶음으로 전 단계를 완료했다.
- 로컬 `npm run docker:up` 빌드·DB 백업 `local-before-migrate-20261217045829447.dump`·정상 기동을 확인했다. 공통 도구 안전성 시험10개도 통과했다. 화면/기능/회귀 시험은 기존 사용자 생략 지시대로 반복하지 않았으며, Graft가 배포 도구를 색인하지 않아 수정 전후 trace no symbol을 원본과 오프라인 시험으로 보완했다.
- 서버 API91파일·SQL/원장210개·로컬/서버 원본 구조가 일치하고 API/웹/DB/RAG/LLM healthy, nginx/실제 Plus 경로/HTML SHA/crond 정상이다. 호스트 nginx·RAG compose·복제 env/runner/계정 registry·03:30 cron은 바이트 그대로다. 증거/복구 compose는 `/opt/dreamcatch/ai/jobs-retake-v2-20261217/`, 웹 archive `1446b4d0e28e1b296f3f26430dbe42c9f1ae536203a64c6a3851788930fa54d3`, API archive `9e6174d9a2ef180cb35dc3823773d6dc50fa4f131ee7774dba003ae3067fbc90`. 복구는 이전 API `rag-process-v2-20261217`·웹 `counsel-record-cancel-20261217`로 되돌리며 DB210은 유지한다.
- 사용자의 추가 요청에 따라 공통 image-plan/image-cleanup으로 사용하지 않는 API/web 태그63개를 정리했다. 생성 시각 기준 최신 미사용 백업 이미지 ID5개와 실행/중지 컨테이너 참조 이미지를 별도로 보호한다. DB/RAG/터널 등 인프라·volume·DB 백업·서버 복구 파일은 삭제하지 않았다. 삭제 전후 계획/ID/참조를 재확인하고 강제 삭제나 전체 prune은 쓰지 않았다. 정리 후 검증을 다시 통과했으며 전체 Docker 이미지 수는99개에서 새 배포를 거쳐38개가 됐다. 공유 레이어/인프라 때문에 이를 동일한 디스크 절약량으로 해석하지 않는다. 계획/삭제 결과는 로컬 묶음 JSON에 있다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.
- 로컬 최종 정리도1,776파일·258,726,218바이트를 `D:\ProjectCleanup\Changwon_mvp-main\history-20261217-050909-5075623.zip`에 전 항목 SHA256 검증 보관 후 C에서 제거해 성공했다. 최신3개 묶음/DB 백업과 컨테이너 참조 이미지는 유지했다.

## 2026-12-17 PROCESS 업무 지식·유형별 AI 코멘트 API/RAG 배포 완료

- 원격 dev `4fde0ef`를 Git 아카이브로 고정해 API/RAG `rag-process-v2-20261217`을 서버에 배포했다. PROCESS 기준 교직원 문서13개·오래된 설명 수정, AI 코멘트 검색에 검사/유형/목표 직무 코드 추가, 근거의 내부 경로 대신 업무 기준 표기(기존 저장 코멘트 반환 포함)를 반영했다. 웹 `counsel-record-cancel-20261217`·DB210은 유지한다. 새 SQL·데이터 이관·서버 비밀 변경은 없다.
- 공통 `scripts/deploy/release.py`에 api,rag 동시 배포·회사 런타임 복구·RAG 의존성 일치 검사·두 compose 후보 검증·RAG 준비 후 API 교체·색인/소스 검증을 추가했다. 별도 배포 Python은 만들지 않았다. 기존 SQL/구조 대조 차단과 설정 보존은 유지하며 안전성 시험8개를 통과했다. Graft는 새 공통 배포 Python을 색인하지 않아 수정 전후 trace가 no symbol을 반환했으며 원본/오프라인 시험으로 보완했다.
- 첫 묶음 `rag-process-20261217`은 서버 classic Docker와 Desktop containerd의 image ID 표현 차이로 런타임 복구 단계에서 차단됐다. 서버 서비스 전환 전 실패였으며, 공통 도구를 archive SHA256 및 실제 Config/RootFS 레이어 해시 대조로 수정하고 ID는 증거로 보관하도록 했다. 새 묶음에서 prepare/probe/local-audit/fetch-bases/build/transfer/deploy/verify를 모두 통과했다. 실패 묶음과 로그는 성공으로 덮어쓰지 않았다.
- 로컬 `npm run docker:up` 빌드·DB 백업 `local-before-migrate-20261217025311415.dump`·정상 기동을 확인했다. 같은 평가 코드/질문/임베딩 모델로 이전·신규 corpus를 비교했다. 학생 질문 hit@1 `0.925→0.925`, hit@3 `0.962→0.962`, 유형 문서 hit@3 `0/10→10/10`, 교직원 문서의 학생 검색 혼입0·빈 고정 질의0이다. 결과는 첫 묶음의 `baseline-evaluation.json`·`local-evaluation.json`에 남겼다. 이는 로컬 검색 평가이며 서버 생성 답변 품질/성능을 새로 측정한 수치가 아니다. 화면/기능 시험은 기존 사용자 지시대로 반복하지 않았다.
- 서버 RAG ready: 문서60·포인트61·컬렉션 `dreamcatch_knowledge_40421092acaf`, corpus version `50bb69879e15851ab8437c6b2604196c876bc4539d272bfb3924808b6078e28f`. 로컬 corpus와 정규화한 파일 해시는 같고 줄바꿈 바이트 차이로 로컬 버전은 다르다. 기존 컬렉션 삭제는 수행하지 않는다. 서버 API91파일·SQL/원장210개·로컬/서버 원본 구조 일치, API/웹/DB/RAG/LLM healthy, nginx/실제 Plus 경로/crond 정상이다. RAG compose는 이미지 태그만 변경했으며 nginx·복제 env/runner/계정 registry·03:30 cron은 바이트 그대로다.
- 서버 증거와 두 compose 복구본은 `/opt/dreamcatch/ai/rag-process-v2-20261217/`, 단계/해시는 로컬·서버 `release.json`에 남겼다. API archive `cb49fca2817c2d40610f6ba50793be7a49743d6e609ff938ffe803d6f15c3417`, RAG archive `31352a71372b92cb07593b8977320a4107d62cd3b391f4b2e143affe2359d21f`. 복구 시 두 보존 compose의 API `referral-20261216`·RAG `release-20261216`으로 되돌리며 DB210과 업무 기록은 유지한다. 서버 종료·이미지 정리·즉시 원천 복제는 하지 않았다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.
- 최종 `workspace:cleanup`은 만료 묶음1,879파일·209,193,423바이트를 `D:\ProjectCleanup\Changwon_mvp-main\history-20261217-025904-4366897.zip`에 전체 SHA256 검증 보관 후 C에서 정리했다. 최신3개 묶음/DB 백업과 컨테이너 참조 이미지는 유지한다. 로컬의 구 API `referral-20261216` 태그는 보관 정책으로 다시 정리됐으며 향후 필요하면 공통 fetch-bases로 복구한다.

## 2026-12-17 상담기록 상세 확정 상담 취소 웹 배포 완료

- 원격 dev `b27fe12`를 Git 아카이브로 고정해 공통 `scripts/deploy/release.py`의 prepare/build/local-audit/probe/transfer/deploy/verify 전 단계를 완료했다. 상담기록 상세에서도 신청함과 같은 기존 API로 확정 상담을 사유와 함께 취소한다. 배포별 Python 파일은 생성하지 않았다.
- 동일 웹을 로컬 Docker와 서버 `dreamcatch-web:counsel-record-cancel-20261217`에 반영했다. 로컬 `npm run docker:up -- --no-build`의 DB 백업 `local-before-migrate-20261217015110232.dump`와 정상 기동을 확인했다. API `referral-20261216`·DB210은 유지하며 신규 SQL·데이터 이관은 없다. 화면/기능 시험은 기존 사용자 생략 지시에 따라 수행하지 않았다.
- 서버 API91파일·SQL/적용 원장210개·로컬/서버 원본 DB 구조가 일치했고 API/웹/DB/RAG/LLM healthy, nginx 문법·실제 Plus 경로·admin/v2/plus HTML SHA·crond active를 확인했다. 호스트 nginx·chatbot compose·복제 env/runner/테스트 계정 registry·03:30 cron은 배포 전후 바이트 그대로다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.
- 증거·복구 compose는 `/opt/dreamcatch/ai/counsel-record-cancel-20261217/`, 로컬 묶음의 `release.json`에 전체 단계와 해시를 남겼다. 웹 archive SHA256 `d9c629b28a0981d46d992114c7df6eeeb71b6c1747f6d43abe70eee2409c7531`, admin HTML `34b18d6afa24582ea394e9df347b4a3f35ce5266fc9754248be55fde93c00341`; v2/plus HTML은 직전 배포와 동일하다. 복구는 보존 compose의 웹 `counsel-guide-20261217`로 되돌린다. 서버 종료·이미지 정리·즉시 원천 수집은 하지 않았다.
- 로컬 정리는 만료 묶음/백업 1,886파일·600,601,200바이트를 `D:\ProjectCleanup\Changwon_mvp-main\history-20261217-015140-1286235.zip`에 전체 SHA256 검증 보관 후 C에서 제거했다. 최신 세 묶음/백업을 유지하고 마지막 `workspace:cleanup`도 성공했다. 로컬 이미지 보관 정책으로 오래된 `dreamcatch-api:referral-20261216` 태그는 정리됐으므로 후속 로컬 감사에서 이 태그의 존재를 가정하지 않는다. 서버의 동일 API 태그는 유지됐다.

## 2026-12-17 T5 안내 팝업·확정 상담 취소 웹 배포 완료

- 원격 dev `281f551`까지 새 3커밋(`52740ef`, `b1fdc2e`, `281f551`)을 깨끗한 Git 아카이브로 고정해 웹 `counsel-guide-20261217`을 서버에 배포했다. 학생상담센터 T5 안내를 레이어 팝업으로 표시하고 C-CORE 재진단 요청이 있으면 자동 표시하지 않으며, 상담 신청함에서 기존 API를 이용해 확정 상담도 사유와 함께 취소할 수 있게 한다. 제품 API/SQL/의존성 변경은 없고 추가 백엔드 파일은 기존 취소 동작의 회귀 시험이다.
- 타입/Vite 빌드를 통과한 동일 웹을 로컬 Docker에 반영하고 `npm run docker:up -- --no-build`로 DB 백업 `local-before-migrate-20261217011142512.dump`·210 no-op·정상 기동을 확인했다. 화면·기능 시험은 기존 사용자 요청대로 생략했다.
- 서버는 웹만 교체하고 API `referral-20261216`·DB210 및 다른 모든 컨테이너 이미지를 유지했다. 서버 API91파일·210 원장/SQL 체크섬은 릴리스 원본과 같으며, 로컬/서버 8구역 원본 구조 SHA256 `945288c3640ae305e7571b4b4e45f5e42eee669717289e9c743f7cc3004387b3`가 일치했다. 신규 마이그레이션·DB 쓰기·데이터 이관은 하지 않았다.
- 서버 API/웹/DB/RAG/LLM healthy, nginx 문법·실제 Plus 두 경로·admin/v2/plus HTML SHA를 확인했다. 호스트 nginx template·RAG compose·복제 env·03:30 cron은 바이트 그대로이며 crond active다. 제한 권한 비교 파일을 읽는 보조 컨테이너의 실행 역할 오류는 root 읽기 전용 비교로 바로잡았고 운영 권한이나 파일 모드는 완화하지 않았다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.
- compose/template 원본·원본/구조 audit·산출물은 `/opt/dreamcatch/ai/counsel-guide-20261217/`. 웹 archive SHA256 `e88efd59c82a5e9001479c35ff998cfce7c48ec3bbd4e79014934ddf54f7fd3f`, 서버 웹 image `1156354955e4`. 복구는 보존 compose의 웹 `referral-20261216`을 사용한다. 서버 이미지 정리·즉시 원천 수집·서버 종료는 하지 않았다.

## 2026-12-16 학생상담센터 연계 의뢰서·동의 API/웹/DB 배포 완료

- 원격 dev `869cbad`를 깨끗한 Git 아카이브로 고정해 API/웹 `referral-20261216`을 서버에 배포했다. 연계 전 의뢰서 작성·학생 동의·서명 확인, 학생 정보 스냅샷, 보낸/받은 상담사만 의뢰서 열람, 기존 연계 상태 전이를 포함한다. `.ai/handoff-db/0039-psych-referral-consent-form/architecture-review.md`의 `ASTRA_APPROVED` revision 2와 기존 구현 검증 기록을 확인했으며 이번에는 화면/기능 시험을 반복하지 않았다.
- 로컬은 이미 210이 적용되어 있었고, 타입/Vite·API 이미지 빌드 후 동일 산출물을 반영했다. `npm run docker:up -- --no-build`로 백업 `local-before-migrate-20261216082914216.dump`·210 no-op·정상 기동을 확인했다. 보관 규칙에 따라 오래된 1,761파일/452,351,113바이트를 D의 `history-20261216-082954-9136086.zip`으로 검증 보관하고 C 원본을 정리했으며, 별도 `workspace:cleanup`도 성공했다.
- 서버 복제 flock과 API 쓰기 중지 상태에서 전체 DB dump/복원 목차를 확인하고 정상 러너로 210을 적용했다. 기존 `psych_referral`의 새 두 열 NULL 결과를 읽기 전용으로 미리 계산해 실제 행 지문과 비교했고, 그 외 업무표 건수/행 지문·기존 원장·owner/ACL이 그대로임을 확인했다. 210 전체 SQL 체크섬과 로컬/서버 8구역 원본 구조 SHA256 `945288c3640ae305e7571b4b4e45f5e42eee669717289e9c743f7cc3004387b3`가 일치했다.
- 서버 API/웹/DB/RAG/LLM healthy, API91파일 원본 일치·로그 오류0, nginx 문법·실제 Plus 두 경로·admin/v2/plus HTML SHA를 확인했다. 호스트 nginx template·RAG compose·복제 env·03:30 cron은 바이트 그대로이며 crond active·flock 해제를 확인했다. 기존 요청대로 화면·기능 테스트는 생략했고, Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.
- 제한 권한 백업·승인·구조/데이터 audit·산출물은 `/opt/dreamcatch/ai/referral-20261216/`. API archive SHA256 `44eb45006b7c5d46eb007b48dc340defbf8cb69bf0af346c79a1f5d99a9590f3`, 웹 archive `886bb2c3e98add03c550b1e31933de9287a48713dfaf9d0595519069639209ca`, 서버 웹 image `d8b04fcf2262`. 복구는 보존 compose의 API/웹 `ui-20261216`을 사용하고 additive DB210과 이후 의뢰서를 유지한다. 원천 즉시 수집·업무 데이터 이관·서버 이미지 정리·서버 종료는 하지 않았다.

## 2026-12-16 관리자·성장 출석 카드·Plus 헤더 API/웹 배포 완료

- 원격 dev `ad1abcb`까지 직전 배포 이후 11커밋을 깨끗한 Git 아카이브로 고정해 API/웹 `ui-20261216`을 서버에 배포했다. 교직원 학생 상세의 주간 출석 공용 카드와 월별 조회, 상담일지 상담사 필터·열, 상담 요청 필터 정리, 관리자 상태 표시·홈 색상·비교과 카드, Plus 헤더 로고 배치를 포함한다. API 변경은 기존 권한 범위의 quest-summary에 검증된 month 매개변수를 전달하는 것이며 신규 SQL/마이그레이션은 없다.
- 타입/Vite·API 이미지 빌드 후 동일 산출물을 로컬에 반영하고 `npm run docker:up -- --no-build`로 DB 백업 `local-before-migrate-20261216075123146.dump`·209 no-op·정상 기동을 확인했다. 로컬 보관 정리는 오래된 1,867파일/276,741,240바이트를 D의 `history-20261216-075202-0587829.zip`으로 검증 보관한 뒤 C 원본을 정리했다.
- 서버 복제 flock과 API 중지 상태에서 전체 DB dump와 복원 목차를 보존했다. 교체 전후 모든 업무표 건수/행 지문·209 원장/SQL 체크섬·구조/ACL이 같고, 로컬/서버 8구역 원본 구조 SHA256 `29fc288699812558109968f994e89b7443266916c1a0f10e0dac23fedcacb2b7`가 일치했다. DB 적용·데이터 이관은 하지 않았다.
- 서버 API/웹/DB/RAG/LLM healthy, API91파일 원본 일치·오류 로그0, nginx 문법·실제 Plus 두 경로·admin/v2/plus HTML SHA를 확인했다. 호스트 nginx template·RAG compose·복제 env·03:30 cron은 바이트 그대로이며 crond active·flock 해제를 확인했다. 화면·기능 시험은 기존 사용자 요청대로 생략했다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.
- 제한 권한 백업·원본/구조 audit·산출물은 `/opt/dreamcatch/ai/ui-20261216/`. API archive SHA256 `909d1943457f3f3e4bb021aba34a866352ceda6cc3b4939fc7452435fb98b5ce`, 웹 archive `f9ca4fbe2167805567ae9178471a2e3ef6389cbc54f063831f77d73479bb21bd`, 서버 웹 image `4df70f6d10ef`. 복구는 보존 compose의 API/웹 `release-20261216`을 사용하고 DB209를 유지한다. 원천 즉시 수집·서버 이미지 정리·서버 종료는 하지 않았다.

## 2026-12-16 채용공고·학생상담센터 이관 API/웹/DB/RAG 배포 완료

- 원격 dev `dcf7f79`까지 8커밋을 깨끗한 Git 아카이브로 고정하고 API·웹·RAG `release-20261216`을 서버에 배포했다. 채용공고 관리 표·찜 명단·추가 지원 서류·지원자 단계 지정, C-5 종료와 학생상담센터 안내, 관련 챗봇 문서를 포함한다. 다른 세션의 새 미커밋 변경은 포함하지 않았다. API 이미지에 남은 삭제된 `c5_screening.py`도 제거해 현재 91개 API 파일과 일치시켰다.
- Astra 승인 후 서버 복제 flock과 API 쓰기 중지 상태에서 전체 DB dump/복원 목차를 확인하고 정상 러너로 207~209를 적용했다. T5 후속검사 NULL·두 학생 메뉴 권한 삭제·jobs.1 활성화/버전·metadata revision 증가의 예상 결과를 읽기 전용 SQL로 미리 계산해 실제 행 지문과 대조했다. 그 외 모든 업무표 건수/행 지문과 기존 relation owner/ACL은 그대로다. 전체 209 원장/SQL 체크섬과 로컬·서버 8구역 구조 원본 SHA256 `29fc288699812558109968f994e89b7443266916c1a0f10e0dac23fedcacb2b7`가 일치했다.
- 로컬은 이미 현재 API와 209가 반영된 상태였고, 웹 반영 후 `npm run docker:up -- --no-build`로 백업 `local-before-migrate-20261216052046975.dump`·209 no-op·전체 healthy를 확인했다. 로컬/서버 RAG 문서 본문은 정규화한 텍스트 SHA가 같고 줄바꿈 바이트 차이로 컬렉션 이름이 다르다. 서버는 corpus version `e1855992ed88709dae8cb79221d05e7ef478515c70f64dc7a2849245a1bee805`, 새 컬렉션 `dreamcatch_knowledge_f5e87075acb0`, 47문서/48포인트/ready를 확인하고 이전 컬렉션을 보존했다. 검색 품질/응답 성능 평가와 기능·화면 시험은 기존 사용자 지시대로 생략했다.
- 복제기 `75af313`도 빌드했으나 서버에는 이미 다른 세션의 `dreamcatch-sync:eco-synthkey-20261215`가 설치돼 있었다. 실제 이미지의 네 스크립트 SHA가 고정 소스와 같아 예약 설정을 재교체하지 않았다. 신청번호 없는 옛 점수 행에 안정된 합성 키를 부여하는 변경이 다음 정기 실행에 사용된다. registry 6명/6표, 매일03:30KST·일요일 수강 포함 cron, runner/env/registry는 보존했다. 즉시 업체 수집·게시와 다음 정기 실행의 성공 여부는 이번 작업에서 확인하지 않았다.
- 서버 API/웹/DB/RAG/LLM healthy, 새 API Traceback/ERROR0, 고용24 비밀 파일 가독성, nginx 문법·실제 Plus 두 경로·admin/v2/plus HTML SHA 일치를 확인했다. 호스트 nginx template와 환경별 비밀을 유지했다. API·웹 복구 이미지는 `student-notes-20261215`/`program-summary-20261215`, RAG는 `faq-stats-20261202`이며 T5/메뉴 의미가 바뀌므로 이미지 교체만으로 전체 업무 상태를 되돌리지 않는다. 209의 새 파일/이벤트 값을 사용한 뒤에는 확장 CHECK를 유지해야 한다.
- 산출물/제한 권한 백업/승인/manifest는 서버 `/opt/dreamcatch/ai/release-20261216/`, 로컬 `_workspace/deploy-release-20261216/`에 있다. 새 로컬 보관 규칙에 따라 배포 묶음·DB 백업 각 최신3개와 보호 대상 이미지를 유지하고 오래된 자료를 D 드라이브 ZIP으로 옮긴 뒤 SHA256 검증 후 C 원본을 정리했다. 운영 이미지 삭제·서버 종료는 하지 않았다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-15 비교과 복제 NULL 신청번호·타입 변경 수정 서버 반영 대조 완료

- 원격 dev `561b574`는 비교과 복제기와 관련 시험만 변경하며 API/웹/마이그레이션 변경은 없다. 신청 뷰의 NULL application_id 행을 제외하고 `skippedApplicationIdNull`로 집계하며 PG 매핑/unsigned가 동일한 업체 타입 변경을 허용한다. Astra는 다음 정기 실행 이미지 반영을 승인했다. 유효 원본 행 수가 이전의 80% 미만이면 중단하는 기존 보호는 유지되지만 개별 신청/점수 보존이나 별도의 제외 건수 상한을 보장하지 않는다.
- 깨끗한 `561b574` Git 아카이브의 전용 Dockerfile로 로컬 `dreamcatch-sync:eco-keys-20261215`를 빌드했다. 서버 확인 결과 다른 세션이 이미 `dreamcatch-sync:eco-skipnull-20261215`를 예약 설정에 반영한 상태였다. 신뢰된 SSH 호스트 키로 접속하고 네트워크 없는 읽기 전용 uid10001 컨테이너에서 서버 이미지의 복제 스크립트4개 SHA256이 릴리스 원본과 모두 같음을 확인했다. 중복 이미지 전송·예약 설정 재교체는 하지 않았다.
- 서버 실제 worker의 CLI help, 등록 파일 로드(테스트 계정6명/6표 기준값), runner의 registry 필수 마운트/옵션, 매일03:30KST·일요일 weekly/수강 포함 cron, crond active·flock 가용성을 확인했다. registry/runner/cron/env/compose는 확인 전후 바이트 그대로다. API `student-notes-20261215`·웹 `program-summary-20261215`·DB206 등 서비스는 유지했다.
- 이번 작업은 업체 접속·즉시 수집/publish·DB 변경·브라우저/기능 시험을 실행하지 않았다. 실제 NULL 제외 건수와 새벽 게시 성공은 검증하지 않았다. 확인 기록·기존 설정 제한 권한 사본·Astra 승인·검증 manifest는 `/opt/dreamcatch/ai/eco-keys-20261215/`. 복제 이미지 복구는 향후 실행에만 영향을 주며 이미 커밋된 원본 복제 데이터를 되돌리지 않는다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-15 비교과 명단 줄바꿈·선발자 특이사항 집계 웹 배포 완료

- 원격 dev의 `474dc37`·`1b5865c`를 깨끗한 `1b5865c` Git 아카이브로 빌드해 웹 `program-summary-20261215`에 배포했다. 비교과 명단의 대학명을 앞 5글자 뒤 한 번 줄바꿈하고, 선발자 관리의 특이사항 카드는 선발된 학생만 집계한다. 제품 변경은 `src_admin/pages/ProgramDetail.tsx` 한 파일이며 API/DB/의존성 변경은 없다.
- 타입/Vite 빌드 후 동일 웹을 로컬 Docker에 반영했다. `npm run docker:up -- --no-build`로 백업(`local-before-migrate-20261215030150040.dump`)·206 no-op·healthy를 확인했다. 릴리스의 API92파일·206 SQL 체크섬은 직전 검증된 서버 릴리스와 동일하다. 서버는 웹만 교체하고 API `student-notes-20261215`·DB206·나머지 모든 컨테이너 이미지를 유지했다.
- 서버 웹 healthy·nginx 문법·실제 Plus 두 경로·호스트 template 바이트 보존·admin/v2/plus HTML SHA 일치를 확인했다. 기존 지시대로 기능/화면 테스트는 생략했다. 업무 데이터·비밀·복제 설정 변경, 서버 종료, 이미지 정리는 하지 않았다.
- compose/template 원본·이미지 목록·산출물/manifest는 `/opt/dreamcatch/ai/program-summary-20261215/`. 웹 archive SHA256 `958d434b7af5c0039e18dfae29498551324f548e0a93529b8509e874944dea3f`, 서버 웹 image `7ede51bad5e3`. 복구는 보존 compose의 웹 `student-notes-20261215`만 사용한다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-15 학생 특이사항 메모·상담/비교과 관리 API/웹/DB 배포 완료

- 원격 dev의 `f4bf84a`~`717baa9` 6커밋을 깨끗한 `717baa9` Git 아카이브로 빌드해 API/웹 `student-notes-20261215`에 배포했다. 학생 특이사항 메모 작성/상담사 수정·소프트 삭제·변경 이력, 메모 표시/레이어 팝업, 상담 목록의 기존 취소 API 연결, 비교과 신청/선발 학생 상세 연결·학과 줄바꿈·요약 카드 변경을 포함한다.
- Astra가 메모 API의 학생 차단·교직원 열람 범위·상담사 변경 권한·행 잠금/버전 검사를 승인한 뒤 206을 적용했다. 서버 새벽 복제 flock과 API 쓰기 중지 상태에서 전체 DB dump/복원 목차를 확인하고 정상 migration runner로 실행했다. 기존 업무표 전체 건수/행 지문·owner/ACL은 그대로이며 새 `student_note`/`student_note_event`는 비어 있었다. 로컬/서버 206 전체 체크섬·8구역 구조 원본 hash `0f69c0580e080fc04ec13bc61fa3ea7583908f629b26b4831a176b40bf7c51eb`가 일치했다.
- 최초 구조 비교는 로컬 앱 역할과 서버 관리자 역할의 information_schema 가시성 차이로 중단됐다. 로컬을 같은 postgres 역할로 재조회하자 원본 구조가 완전히 일치했으며, 비교 예외 확대나 운영 DB 수정 없이 전환을 재개했다. 로컬은 이미 206/현재 API92파일이 반영되어 있었고, 동일 웹과 `npm run docker:up -- --no-build`로 백업(`local-before-migrate-20261215021653819.dump`)·206 no-op·healthy를 확인했다.
- 서버 API/웹/DB/RAG/LLM healthy, 새 API 로그 Traceback/ERROR0, nginx 문법·실제 Plus 경로·admin/v2/plus HTML SHA 일치를 확인했다. 환경별 비밀·고용24 키·호스트 nginx template·복제 runner/env/테스트 학생 registry/03:30KST 및 일요일 수강 포함 cron을 보존했으며 crond active·flock 해제를 확인했다. 기존 사용자 지시대로 기능·브라우저 시험은 생략했다.
- 정적 검토의 후속 제약: 열린 메모 패널에서 대상 학생만 바뀌는 경로가 있으면 이전 응답/초안이 남을 수 있어 실제 전환 확인이 필요하다. 신규 메모 POST에는 요청 멱등 키가 없으므로 불확실한 생성 응답은 목록을 확인한 뒤 재시도한다. 이번 배포에서 이 화면 전환·중복 생성 재현이나 코드 수정은 하지 않았다.
- 백업·승인·compose/template 원본·데이터/구조 audit·산출물/manifest는 `/opt/dreamcatch/ai/student-notes-20261215/`. API archive SHA256 `565b601a5685f9e4af5ddefa2461e5d9a2485e0290024164729638309f7ee219`, 웹 archive `ca6776bdaa205103395413656a4b2ad362db0a2da84b909da8cc500164560db9`, 서버 웹 image `9d0985286244`. 복구는 API `program-certificate-20261214`·웹 `student-cards-20261214`와 보존 compose를 사용하고 additive DB206 및 이후 메모/이력은 유지한다. 원천 수집·계정 이관·서버 종료·이미지 정리는 하지 않았다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-14 상담·비교과 현황·퀘스트 누적 웹 배포 완료

- 서버 실행 웹의 HTML 지문이 앞선 `program-certificate-20261214` 배포와 같음을 확인하고, 이후 원격 dev의 `b95762d`~`af926a1` 누적 화면 변경을 깨끗한 `af926a1` Git 아카이브로 빌드했다. 상담 이력 기본 5건·캘린더 제거, 비교과 현황 탭/인증서/표, 퀘스트 개별 가로 카드·출석 스트릭·아이콘 정리를 포함한다. Graft 도구 업데이트는 개발 도구 변경으로 서버 서비스 배포 대상이 아니다.
- 타입/Vite 빌드 후 로컬 Docker에 동일 웹을 반영했다. `npm run docker:up -- --no-build`로 로컬 DB 백업(`local-before-migrate-20261214083221069.dump`)·마이그레이션 no-op·healthy를 확인했다. 읽기 전용 release parity로 로컬/서버 API91파일·205개 마이그레이션 파일/원장 체크섬·전체 DB 구조 원본 hash 일치를 확인했다. API/DB 변경이 없어 서버 웹만 `student-cards-20261214`로 교체하고 다른 컨테이너 이미지는 모두 유지했다.
- 서버 웹 healthy·nginx 문법·실제 `/plus` 두 경로·호스트 template 바이트 보존·실행 admin/v2/plus HTML의 산출물 SHA256 일치를 확인했다. 기존 지시대로 기능/화면 테스트는 생략했다. API `program-certificate-20261214`·DB205와 환경별 비밀·업무 데이터·새벽 복제 설정은 변경하지 않았다. 서버 종료·이미지 정리는 하지 않았다.
- compose/template 원본·이미지 목록·산출물·manifest는 `/opt/dreamcatch/ai/student-cards-20261214/`. 웹 산출물 SHA256 `1c4ec3c1f5f8d2147758ef0879ee8119c58e79baabe8907ddd0a76b614fe452a`, 서버 웹 image ID `fee1e93189e4`. 복구는 보존 compose의 직전 웹 `program-certificate-20261214`만 사용하고 API/DB/복구된 Plus 경로를 유지한다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-14 비교과 참여인증서·신청 동의·이수율 API/웹/DB 배포 완료

- 원격 `dev`의 `305daf1`·`e9964a4`를 확인하고 깨끗한 `e9964a4` 아카이브로 API·웹 `program-certificate-20261214`를 빌드·배포했다. 비교과 참여인증서 발급/PDF·수료시간 저장, 제3자 제공 동의 문항, 수료/(수료+미수료) 이수율, 관리자 목록의 선발/수료 인원·긴 제목/복수 담당자 표시를 포함한다. 이전 Plus 웹 변경도 전체 웹 산출물에 포함됐다.
- Astra 승인 후 새벽 복제 flock·API 쓰기 중지 상태에서 전체 DB dump와 복원 목차를 확인하고 205를 정상 migration runner로 적용했다(lock_timeout3초, statement_timeout120초). 기존 프로그램은 수료시간 NULL이며 새 인증서 대장은 비어 있다. 원장 이외 기존 모든 업무표의 건수/행 fingerprint를 비교하고, 프로그램은 신규 컬럼을 제외한 원래 필드 전체의 일치를 확인했다. 기존 Plus 계정·세션·권한 및 relation owner/ACL이 보존됐다. 로컬/서버8구역 DB 구조의 원본 hash와 205 전체 SQL 체크섬이 일치한다.
- 로컬 실행 API91파일이 릴리스와 일치했고 `npm run docker:up -- --no-build`의 DB 백업(`local-before-migrate-20261214020618202.dump`)·205 no-op·healthy를 확인했다. 서버 API/웹/DB/RAG/LLM healthy, nginx 정상, 실행 admin/v2/plus HTML의 릴리스 hash 일치와 실제 `/plus` 경로를 확인했다. 새 API 로그 Traceback/ERROR0. 환경별 비밀·고용24 키·호스트 nginx template·sync runner/env·테스트 학생 registry·03:30KST/일요일 수강 포함 cron을 보존했으며 crond active·flock 해제를 확인했다.
- 기존 사용자 지시대로 기능·화면 시험은 생략했다. Astra 정적 검토에서 최초 인증서 발급 시 자격/프로그램 정보 조회와 관리자 동시 수정 간 경쟁 가능성을 기록했으며 이번 배포에서 동시 동작 재현/코드 변경은 수행하지 않았다. 실제 PDF 내려받기·동의 문항·변경 이수율 화면의 동작 검증은 미수행이다.
- 전체 백업·복원 목차·compose/template 원본·데이터/구조 audit·Astra 승인·manifest·산출물은 `/opt/dreamcatch/ai/program-certificate-20261214/`. 복구 시 API `plus-ui-20261210`·웹 `plus-login-gate-20261211`과 보존 compose를 사용하되 additive DB205·이후 발급 이력은 유지한다. 원천 수집·회원 복사·서버 종료·이미지 정리는 하지 않았다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-11 Plus 비로그인 팝업·메뉴 닫힘 웹 배포 완료

- 원격 `dev`의 `385c85d`·`3e069fb`·`ec0936a`·`eb1b881`을 확인하고 깨끗한 `eb1b881` Git 아카이브로 웹 `plus-login-gate-20261211`을 빌드했다. 최종 동작은 비로그인 메인/센터 소개 공개, 제한 페이지 이동 시 현재 화면 위 로그인·회원가입 팝업, 메뉴 클릭 후 포커스 해제로 하위 메뉴 닫힘이다. 제품 변경은 `src_plus/index.css`·`src_plus/layout/PlusLayout.tsx`이며 API·DB·의존성 변경은 없다.
- 타입/Vite 빌드와 로컬 Docker·서버 웹 교체/healthy를 확인했다. 서버 nginx 문법·실제 `/plus` 및 `/plus/` 경로·호스트 template 바이트 보존·실행 `plus.html`의 산출물 SHA 일치를 확인했다. 기존 사용자 지시에 따라 기능·화면 시험은 생략했다. API `plus-ui-20261210`·DB204·그 외 모든 서버 컨테이너 이미지를 유지했고 회원 계정/권한·마이그레이션·새벽 복제·환경별 비밀에는 변경이 없다.
- 서버 compose/template·이미지 목록·배포 manifest·산출물은 `/opt/dreamcatch/ai/plus-login-gate-20261211/`. 복구는 보존 compose로 직전 웹 `plus-controls-20261211`만 사용하며 복구된 호스트 `/plus` 경로는 유지한다. 서버 종료·이미지 정리는 하지 않았다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-11 로컬 Plus 로그인 계정 서버 이전 완료

- 사용자 명시 요청으로 로컬 `dc.plus_member` 회원 3개(운영자 1개)를 서버에 이전했다. 서버 기존 회원은 0개였고 ID·로그인 ID·레거시 번호 충돌이 없었다. 비밀번호 해시·프로필·동의 시각·운영자 권한을 포함한 회원 행을 그대로 보존하고 로그인 세션·게시물·프로그램·학생 데이터는 복사하지 않았다. 계정 식별자·개인정보·해시는 이 기록이나 Git에 포함하지 않는다.
- Astra 승인 후 신뢰된 SSH 호스트 키 확인, 회원/세션 백업 및 두 TABLE DATA 목차 확인, COPY STDIN 전송, 회원 테이블 잠금과 단일 트랜잭션으로 처리했다. 서버 회원 0개 및 입력 3개/운영자 1개를 재확인하고, 삽입 결과의 모든 필드 일치와 이관 세션 0개를 커밋 전에 검증했다. 백업은 `/opt/dreamcatch/ai/plus-accounts-20261211/members-before.dump`에 제한 권한으로 보관한다.
- 기존 로컬 비밀번호로 서버에서 새로 로그인할 수 있는 회원 데이터가 반영됐다. 평문 비밀번호를 수집하지 않아 실제 로그인/화면 시험은 수행하지 않았다. 코드·이미지·DB 구조/204 원장·새벽 복제 설정 변경이나 서비스 재기동은 없다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-11 plus 히어로·정렬·공채 조작 버튼 웹 배포 완료

- 원격 `dev`의 2커밋 `4035172`·`155ebb0`을 확인하고 깨끗한 `155ebb0` Git 아카이브로 웹 `plus-controls-20261211`을 빌드·배포했다. plus 히어로/최근 활동 가로 비율, 프로그램 정렬 select 겹침, 공채 회전 이전·다음 버튼을 포함한다. 변경은 `src_plus/index.css`·`src_plus/pages/Home.tsx`뿐이며 API/마이그레이션/의존성은 직전과 같다.
- 사용자 지시에 따라 기능·화면 테스트는 생략하고 타입/Vite 빌드·로컬 웹 Docker 교체/healthy·서버 웹 healthy/nginx 설정을 확인했다. 실제 마운트된 서버 template의 `/plus`·`/plus/` 경로를 배포 전후 확인하고 템플릿 바이트 보존 및 실행 웹 `plus.html`의 릴리스 hash 일치를 확인했다. API `plus-ui-20261210`·DB204·다른 모든 컨테이너 이미지는 그대로이며 DB 작업/백업·API 재기동·키 변경·원천 수집은 하지 않았다.
- compose/template 원본·이미지 목록·산출물/manifest는 `/opt/dreamcatch/ai/plus-controls-20261211/`. 복구는 보존 compose의 직전 웹 `plus-ui-20261210`으로만 되돌린다. 복구된 호스트 `/plus` 경로·고용24 키·새벽 복제 설정을 유지한다. 서버 종료·이미지 정리는 하지 않았다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-11 서버 `/plus` 빈 화면 복구 및 배포 확인 절차 정정

- 증상: 인증된 브라우저에서 `/plus`를 열면 일반 랜딩 HTML(`main-*.js`, 제목 「창원대학교 진로·취업 통합 지원 시스템」)이 내려와 root가 빈 상태로 남았다. 서버/포트·API·웹 health는 정상이었고 `plus.html`과 번들도 존재했다. 비인증 요청의 `/__demo/login` 303은 기존 데모 인증 동작이며 빈 화면의 원인이 아니다.
- 원인: 회사 웹은 `/opt/dreamcatch/nginx.conf.template`을 `/etc/nginx/templates/default.conf.template`에 읽기 전용 bind mount한다. 12/09·12/10 이미지 안의 company template에는 `/plus`가 있었지만 실제 호스트 템플릿에는 두 경로가 없어 일반 `/index.html` fallback이 실행됐다. 이전 배포 기록의 nginx 반영/정상 기동 확인은 이미지 산출물과 health/문법에 한정됐으며, 실제 마운트된 경로 설정 검증을 누락했다.
- 복구: `/opt/dreamcatch/ai/plus-access-20261211/nginx.template.before`에 호스트 템플릿을 백업하고 `location = /plus { try_files /plus.html =404; }`와 `location /plus/ { try_files $uri /plus.html; }`만 추가했다. 파일 bind mount는 원자 교체 후 기존 inode를 계속 볼 수 있으므로 웹만 같은 `plus-ui-20261210` 이미지로 force-recreate했다. nginx 문법·실제 렌더링된 두 경로·healthy를 확인했다. API/DB/다른 이미지·데모 인증·고용24 키는 변경하지 않았다.
- EgoLite에서 수정 전 빈 화면(snapshot/screenshot·일반 랜딩 script)을 확인하고 수정 후 `/plus` 제목/헤더/홈/실제 공채 카드와 `/plus/notice` 직접 진입·공지 목록을 확인했다. 전체 회귀·회원 데이터 변경은 수행하지 않았다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.
- **이후 회사 웹 배포 필수 확인**: 이미지의 template COPY만으로 반영됐다고 판단하지 않는다. `docker inspect`의 실제 mount와 호스트 template을 확인하고, 버전별 template 변경이 있으면 기존 호스트 수정사항·환경 설정을 보존해 백업 후 적용한다. 컨테이너 재생성 후 렌더링된 실제 경로와 대상 HTML의 제목/entry script를 확인한다. `nginx -T` 전체에는 프록시 인증값이 포함될 수 있으므로 전체 출력 대신 필요한 location/timeout 줄만 조회한다. health200·nginx 문법 통과만으로 신규 SPA 경로 반영을 보장하지 않는다.

## 2026-12-10 플러스센터 홈·공채속보·채용행사 API/웹 배포 완료

- 사용자 요청으로 원격 `dev`의 `10da33b` 이후 14커밋(`ed7ef99`~`d5b3254`)을 확인하고 깨끗한 `d5b3254` 아카이브로 API·웹 `plus-ui-20261210`을 배포했다. `/plus` 홈/활동 로그·프로그램/공채 카드 슬라이드·GNB/서브메뉴·로고·검색 버튼·관리 목록 간격과 공채속보 210L21/210D21 및 채용행사 210L11/210D11 목록/내부 상세 API를 함께 포함한다. 다른 세션의 미추적 mockups/자료는 포함하지 않았다.
- 신규 마이그레이션·의존성·DB SQL 변경은 없다. 서버204 원장/전체 SQL 체크섬과 로컬·서버8구역 구조·API91파일을 대조했다. DB 마이그레이션·시드·원천 수집·회원/운영자 이관은 실행하지 않았다. 기존 고용24 key secret/env·TLS·데모 인증·첨부 볼륨·RAG/Qdrant와 새벽 복제 이미지/runner/env/학생 registry/03:30KST·일요일 수강 포함 cron을 보존했고 crond active를 확인했다.
- 사용자 지시대로 기능·API·화면 테스트와 고용24 외부 호출은 생략했다. 타입/Vite/API 이미지 빌드, 로컬 실행 API 소스 일치와 `npm run docker:up -- --no-build`의 백업·204 no-op·healthy, 서버 API/웹/DB/RAG/LLM healthy·nginx 설정·고용24 secret 읽기 가능·새 API 오류0만 확인했다.
- 배포 직전 전체 DB dump/restore-list·기존 compose·산출물 hash와 manifest는 `/opt/dreamcatch/ai/plus-ui-20261210/`. 직전 API·웹 `plus-20261209`와 compose를 보존했으며 복구 시 DB204와 이후 업무 기록/파일을 유지한다. 서버 종료·이미지 정리는 하지 않았다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-09 대학일자리플러스센터 API·웹·DB 서버 배포 완료

- 원격 `dev`의 직전 배포 기록 `56a609a` 이후 8커밋(`11bccc7`~`190c845`)을 확인하고 깨끗한 `190c845` 아카이브로 API·웹 `plus-20261209`를 배포했다. 기존 비교과 12개 페이징/유형 안내와 신규 `/plus` SPA, 회원가입·로그인, 센터 소개/고용24, 게시판·후기, 프로그램 회차/신청, 배너·팝업·회원 운영 화면과 API를 포함한다. 회사 nginx에 `/plus` 진입 경로를 추가하고 TLS·데모 인증을 유지했다.
- 0037·0038 rev2 및 이번 배포 Astra 승인 후 sync host flock·API 중지 상태에서 전체 DB dump/restore-list와 compose를 보존하고 203·204를 적용했다(연결 lock_timeout5초·statement_timeout120초). 신규 10개 테이블은 비어 있으며 모든 기존 업무표 값/건수와 기존 relation owner/ACL이 보존됐다. API91파일·원장204/모든 SQL 체크섬과 로컬/서버8구역 구조를 대조했다. 회원·운영자·프로그램·게시물·테스트 자료는 이관/시드하지 않았다. 플러스 최초 운영자 지정은 별도 필요하다.
- 사용자가 현재 로컬 고용24 키를 서버에도 사용하도록 명시적으로 승인했다. 키를 서버 비밀 파일로 설치하고 API에 전용 secret/env를 추가했으며 실행 컨테이너의 읽기 가능 여부만 확인했다. 값은 Git/로그/manifest에 남기지 않았다. 고용24 실제 외부 호출은 사용자 테스트 생략 지시로 수행하지 않았다.
- 기능·API·화면 테스트는 생략했다. 타입/Vite/API 이미지 빌드, 로컬 Docker 백업·204 no-op·healthy, 서버 API·웹·DB·RAG·LLM healthy·nginx 설정·새 API 오류0을 확인했다. 로컬 실행 API 소스도 릴리스와 일치한다. 새벽 복제 이미지/runner/env/학생 보존 registry/03:30KST·일요일 수강 포함 cron은 원본 바이트 그대로이며 crond active·host flock 해제를 확인했다. 원천 수집·서버 종료·이미지 정리는 하지 않았다.
- 증거·백업·Astra 승인·manifest는 `/opt/dreamcatch/ai/plus-20261209/`. 복구용 직전 API·웹 `counsel-filters-20261208`와 compose를 보존했고 앱 복구 시 additive DB203·204 및 이후 생성된 플러스 기록·업로드는 유지한다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-08 상담 일정·필터·비교과 API/웹 서버 배포 완료

- `fdb5f64` 이후 원격 8커밋(`9735133`~`8a284b6`)을 깨끗한 Git 아카이브로 빌드해 API·웹 `counsel-filters-20261208`로 배포했다. 강의 후보 필터/대상학년, 공백 단대명 표시, 코드 기반 대학·학과 필터와 학생 목록 자기조인 제거, 비교과 썸네일/유형별 신청 조건·선발방식, 상담 주간 일정/날짜별 예외와 평일 기본 설정을 포함한다.
- Astra 승인 후 nightly host flock·API 중지 상태에서 전체 DB dump/restore-list와 compose를 보존하고 정상 러너로 200~202를 적용했다. 200의 공백 단대명 4행 보정은 예상 hash와 일치했고 그 외 기존 업무표 값/건수·metadata revision·relation owner/ACL은 그대로다. 202 신규 두 표는 비어 있고 원장202/SQL 체크섬·API84파일과 로컬/서버8구역 구조가 일치했다.
- 사용자 지시로 기능·API·화면 테스트는 생략하고 타입/Vite/API 빌드, 로컬 Docker 백업·202 no-op·healthy, 서버 기동/health·nginx 설정·새 API 오류0을 확인했다. sync 이미지/runner/env/학생 보존 registry/03:30KST·일요일 수강 포함 cron·RAG/Qdrant·환경별 비밀을 유지했다. 시드·원천 수집·학생 이관·서버 종료·이미지 정리는 하지 않았다.
- 증거·백업·manifest는 `/opt/dreamcatch/ai/counsel-filters-20261208/`. 직전 API `course-material-20261204`·웹 `course-layout-20261204`와 compose를 보존했다. 앱 복구 시 DB200~202는 유지하며 구버전 API는 날짜 예외를 무시하므로 예약 영향을 확인해야 한다. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다. 이 절의 이전 인코딩 손상을 2026-12-09 배포 증거로 복원했다.

## 2026-12-04 수강 카드 CORE 배치 UI 웹 배포 완료

- 사용자 테스트 생략·즉시 배포 지시로 `99ec34c`의 수강 재료 CORE 셀 배치를 깨끗한 Git 아카이브에서 빌드해 웹 `course-layout-20261204`로 반영했다. 타입/Vite 빌드와 컨테이너 기동/health·nginx 설정만 확인했고 기능/API·화면 테스트는 하지 않았다. 로컬 Docker도 웹 이미지만 교체했다.
- API `course-material-20261204`, DB199, RAG·복제·학생 보존 설정은 그대로다. API/DB 재기동·마이그레이션·데이터 수집 없이 웹만 정상 기동했고 다른 컨테이너 이미지가 모두 그대로임을 확인했다. 기존 웹 이미지와 compose를 보존했으며 복구 시 웹 `course-material-20261204`를 사용한다.
- 산출물 hash·manifest·compose backup은 `/opt/dreamcatch/ai/course-layout-20261204/`. Atlas 도구 미제공으로 공유 기억 조회·저장은 수행하지 못했다.

## 2026-12-04 수강 재료 무한 로딩 수정 서버 배포 완료

- 사용자가 다른 세션의 완료된 변경 그대로 커밋·푸시·서버 배포를 지시하여 `a78df1305a08adea53ab8118231209841f09ba01`을 깨끗한 Git 아카이브에서 빌드하고 API·웹 `course-material-20261204`로 배포했다. 생성 패널의 수강 자료를 별도 `/ai/roadmap-courses/{identity}`에서 읽는다. 원인은 DB 지연이 아니라 근거 상담을 선택하지 못하면 기존 effect가 종료되어 요청 자체가 없는데 수강 로딩 표시가 유지되는 것이었다. 수정 전 EgoLite에서 portfolio 요청15ms만 있고 수강 요청0·목록0·로딩 유지 상태를 확인했다.
- 새 조회는 require_staff/student_access 후 기존 생성기 `academic_courses`를 사용한다. 진단 상태·상담·AI 코멘트 조회를 거치지 않으며 생성/추천 권한은 바꾸지 않는다. 학생별 응답 키와 AbortController로 학생 전환/닫기 후 늦은 응답을 차단하고 로딩/빈 목록/오류를 구분한다. 기존 evidence 기본 응답의 courses는 유지하며 새 화면만 includeCourses=false로 중복 조회를 피한다.
- 추가 작업 중단 지시 전에 관련 격리5시험이 통과했다(상담 없는 조회·접근 범위·빈 목록·기존 응답 호환/중복 조회 방지·공용 수강 필터). 첫 시험 과목번호의 길이 초과는 합성 키 길이만 수정했다. 이후 사용자 지시대로 추가 기능/화면 시험을 수행하지 않았다. 배포용 타입/Vite/API 빌드, 로컬 Docker 백업·199 no-op·기동과 서버 기동/설정/로그 확인만 수행했다. 운영 수정 후 수강 표시 시간은 측정하지 않았으므로 수치 개선을 주장하지 않는다.
- 신규 migration/schema/원천 수집/학생 이관은 없다. 서버 직전 전체 DB dump/restore-list와 compose를 보관하고 API·웹만 교체했다. API84파일·199 원장/SQL 체크섬·구조는 릴리스와 일치한다. API·웹·DB·RAG·LLM healthy, nginx 정상, 새 API Traceback/ERROR/HTTP5xx0. sync test-students-20261204·registry·runner/env·03:30KST/일요일 수강 포함 cron은 원본 그대로이고 crond active다.
- 산출물·백업·manifest는 `/opt/dreamcatch/ai/course-material-20261204/`. 복구는 보관 compose와 API·웹 직전 roadmap-evidence-20261204를 사용하며 DB199/테스트 학생 보존 설정은 유지한다. 서버 종료·이미지 정리는 하지 않았다. Atlas 도구 미제공으로 공유 기억 조회·저장은 수행하지 못했다.

## 2026-12-04 로드맵 생성 재료·진단 재응시 거절 서버 배포 완료

- 사용자 요청으로 직전 배포 이후 원격3커밋 `6f2c948`·`94311bf`·`f6983ac`을 확인하고 깨끗한 `f6983ac85b4a5ee7957d06460fcaddc5d94a5137` 아카이브에서 API·웹을 `roadmap-evidence-20261204`로 배포했다. 로드맵 축5칸 초과 스크롤·퀘스트 누적 그래프·재응시 대기 요청 거절·실제 수강/성장 기록 생성 재료 표시를 포함한다. source 생성기와 화면은 기존 `academic_courses` 및 성장 projection을 공유한다.
- Astra가199의 CHECK 확장과 관련 API SQL/배포 절차를 승인했다. migration199 SHA256 `a2f512ad62d423624d518c0d9d0e4c4310636cac5c887ea2175f8136a99f1ee0`. 운영198 full backup을 별도 `dc_roadmap_evidence_20261204_test`에 복원해199 적용·runner 재실행 no-op·전체 업무표 count/multiset hash 보존을 확인했다. 변경은 diagnosis_retake_check와 원장199 추가뿐이며 기존198 체크섬·owner/ACL/index/metadata revision은 그대로다. 취소 이력이 생긴 뒤149 CHECK로 축소하거나 가짜 승인시각을 넣어 복구하지 않는다. 앱 복구는 직전 `growth-ui-20261204`와 확장된 DB199를 유지한다.
- 사용자 테스트 생략 지시 전에 격리 관련56시험(재응시/퀘스트27+생성연계29)이 통과했고, rollback 전용 제약 시험에서 미승인 COUNSELOR 취소와 completed_attempt가 있는 취소 거부·미승인 STUDENT 거절 허용을 확인했다. 타입/Vite/API 빌드와 로컬 Docker 백업·199 적용·기동도 완료했다. 로컬 수강 근거 응답16과목/57ms/1843bytes, 복원본 dc_app API55과목/503.1ms/8830bytes에서 공용 생성기 결과 일치·익명401/학생403/다른 상담종류404를 확인했다. 복원본에서 인위적 DB read-only를 강제한 최초 호출은 기존 진단조회→연간자격 INSERT로 실패했으며, 테스트 DB의 정상 트랜잭션으로 확인했다. 원천/AI 생성 호출은 하지 않았다.
- 운영은 nightly host flock→API drain→직전 full backup/restore-list→199→전표 hash/구조/원장 보존 확인→API·웹 healthy 기동 순서로 반영했다. 최종 서버 API84파일·199 SQL 체크섬·원장·전체8구역 구조가 로컬 릴리스와 일치했다. 복원본과 원본의 PostgreSQL 표현 차이는 이전 승인 `compare_release.py`의 제한된 비교 규칙만 사용했으며 새 예외를 추가하지 않았다. 사용자의 추가 테스트 생략 지시 후에는 운영 기능·화면 시험을 하지 않고 배포 기동/설정/로그/구조만 확인했다.
- API·웹·DB·RAG·LLM healthy, nginx 정상, 새 API Traceback/ERROR/HTTP5xx0. sync `test-students-20261204`, runner/env/학생 registry/03:30KST·일요일 수강 포함 cron은 원본 바이트 그대로이며 crond active·host flock 해제를 확인했다. 서버 종료/이미지 정리/업무 데이터 재수집은 하지 않았다. 백업·승인·산출물·보존 결과·manifest는 `/opt/dreamcatch/ai/roadmap-evidence-20261204/`. Atlas 도구 미제공으로 공유 기억 조회·저장은 미수행이다.

## 2026-12-04 성장·퀘스트 및 누적 UI 서버 배포 완료

- 사용자 요청으로 `ac70426` 이후 원격 `dev`의6커밋(`bf2a6f8`~`54abf07`)을 확인해 깨끗한 `54abf076442f0c62ab7a85a6154c3853f2de95ef` Git 아카이브에서 API·웹을 빌드하고 `growth-ui-20261204`로 배포했다. 상담기록 미리보기/모달 portal·선택 상자, 관리자 학생상세 성장·퀘스트 실데이터/기간 탭/그래프, 비교과 신청 대기 취소, 포트폴리오 공용 역량 패널을 포함한다. 다른 세션의 미추적 파일은 포함하지 않았다.
- 신규 마이그레이션·의존성·nginx 계약 변경은 없다. 운영198 원장 전체와 릴리스 SQL 체크섬이 일치하므로 운영 migrate/seed/원천 수집/학생 재이관을 실행하지 않았다. 배포 전후 API84파일·전체198 체크섬·8구역 DB 구조 hash를 대조했다. 구조와 권한은 그대로다. 복구용 전체 DB dump/restore-list와 기존 compose·복제 설정을 `/opt/dreamcatch/ai/growth-ui-20261204/`에 보관했다. 장애 시 보관 compose와 API·웹 직전 `cell-limits-20261204`로 복구하며 DB198은 유지한다.
- 격리 DB의 퀘스트/비교과 관련33시험 통과,1164제외,기존 경고3개. 타입검사/Vite 빌드가 포함된 웹 Docker 빌드와 API 빌드가 통과했다. 로컬 `npm run docker:up -- --no-build`로 이미 빌드한 동일 소스를 적용했고 DB 백업·198 no-op·전체 healthy를 확인했다.
- 로컬 Docker 및 공개 HTTPS에서 admin/v2 HTML hash·로그인/me/logout·교과/비교과5축·새 퀘스트 요약을 확인했다. 본인 요약·상담사 요약·기존 퀘스트 대시보드 응답이 일치하고 미인증401/타 학생404를 확인했다. 서버 단일 관측: 본인 요약29.1ms/2559bytes, 기존 대시보드22.4ms, 상담사 요약21.1ms. 브라우저 화면 검증 생략 지시를 유지했으며 전체 회귀·실제 프로그램 신청 취소는 운영에서 수행하지 않았다.
- API·웹·DB·RAG·LLM healthy, nginx 정상, 새 API Traceback/ERROR/HTTP5xx0. 복제 이미지 `test-students-20261204`, runner/env/학생 보존 registry/매일03:30KST·일요일 수강 포함 cron은 원본 바이트 그대로이며 crond active다. RAG·Qdrant·서버 비밀·업무 데이터는 변경하지 않았다. 서버 종료/이미지 정리는 하지 않았다. Atlas 도구가 없어 공유 기억 조회·저장은 수행하지 못했다.

## 2026-12-04 테스트 학생 6명 서버 이관·새벽 복제 보존 적용

- 사용자 요청으로 `a3bfe0c`에서 로컬 생성한 합성 학생6명만 서버에 이관했다. 로컬 전용 donor 재선택/삭제 SQL을 서버에서 실행하지 않고, 고정6명의 학사 기본6·수강304·역량30·전공7·업체 신청36·점수61행만 추출했다. 실제 donor의 연락처/주소/사진/생년정보(age)는 NULL로 제거했고 서비스 진단·상담·로드맵 이력은 복사하지 않았다. 업체 신청1행은 로컬에도 프로그램 참조가 없는 기존 역사 기록이므로 보존하고, 로컬에 존재하던 참조는 서버 존재를 검증했다. 이관 전후 모든 대상 원값과 교과/비교과 파생점수를 대조했다.
- 사용자가 새벽 복제 후에도 유지하도록 확정하여 `21972e0`의 공용 보존 모듈을 배포했다. 코드에 학번/이름을 넣지 않고, 운영 전용 registry가 대상ID와6표의 건수/md5 기준을 제공한다. 원천 검증 후 공개 전 임시 stage에 기존 합성 행을 병합하므로 정상 복제 중에도 이 행들이 삭제되지 않는다. 원천 hash/행수와 fixture hash/행수는 구분하고, 급감 검사는 fixture를 제외한 원천 행수로 수행한다. 학사 충돌은 cohort 필터 전 검사하며 업체 신청ID 충돌·등록 데이터 변조/손실·기존 프로그램 참조의 신규 소멸은 중단한다. 이미 참조 없는 역사 기록은 유지한다. 원천 강의 배정/프로그램 정보가 바뀌어 미래 파생점수가 달라질 가능성까지 동결하는 기능은 아니다.
- Astra가 import/export·영구보존 SQL·실제 runner·권한/복구 절차를 승인했다. 가짜 원천과 격리 DB 관련90시험 통과/1106제외/기존 경고3개. 일간/주간/no-op·급감·필터 전 충돌·신청PK 충돌·기존 역사 orphan·기준값 손실·중간 실패 rollback·registry 오류를 포함한다. 최초 추가 시험의 원천 owner 명칭 오기는 시험에서 수정했다. 전체 회귀·실제 Oracle/업체 수집은 수행하지 않았다. 로컬 Docker는 백업·198 no-op·전체 healthy를 확인했고 새 복제 이미지를 깨끗한21972e0 Git 아카이브에서 빌드했다.
- 서버198 전체 백업을 별도 `dc_import_test_students_20261204_test`에 복원해 동일 payload를 리허설했다. 처음의 엄격한 프로그램 참조 검사가 기존 역사 orphan1행을 찾아 전체 rollback했고, 기존 원천 참조와 이미 없는 역사 기록을 구분하는 제한 예외를 승인받아 재실행했다. 운영은 host flock→API 정상 종료→직전 전체 backup→로그인6개 잠금과 학사/업체 advisory lock 하의 단일 트랜잭션 insert→검증→API 재기동 순서다. 모든 비대상 행 지문·전체198 원장·schema/ACL이 그대로이며 새 계정은 정상 첫 로그인으로 service person/student를 생성했다. API·웹 이미지 `cell-limits-20261204`와 DB198은 유지한다.
- 복제 이미지는 `dreamcatch-sync:test-students-20261204`로 전환했다. `/opt/dreamcatch/sync/test-students.json`(uid10001/0400)을 readonly mount하고 runner는 `SYNC_TEST_STUDENTS_FILE`과 파일 존재를 필수 검사하여 설정 누락 시 원천 접속 전에 중단한다. UID10001/read-only/cap-drop 실제 컨테이너에서 registry 로드·6표 기준값 및 커밋된4스크립트 hash를 검증했다(원천 키/접속 없이 DB 읽기 전용). CLI 옵션/누락 파일 실패/셸 문법도 확인했다. 최종 일정 비교용 backup 업로드 누락으로 보호 절차가 cron을 잠시 이동시켰으며, 원본 바이트 일치 확인 후 원위치로 복구했다. 매일03:30KST·일요일 수강 포함 cron과 crond active, host flock 해제를 확인했다.
- 공개 HTTPS에서6명 각각 login/me/profile/logout, 모든 교과/비교과 점수=로컬 snapshot을 확인했다. API·웹·DB·RAG·LLM healthy, API 오류0. 브라우저 화면 검증은 기존 사용자 지시대로 생략했다. 다음 예약 실행을 미리 성공으로 판정하지 않는다. 백업·승인·registry/산출물 hash·이관/구조/score 검증 manifest는 `/opt/dreamcatch/ai/test-students-20261204/`에 접근 제한 보관한다. 학생 데이터 파일은 커밋하지 않았으며 다른 세션의 GrowthJournal.tsx 변경은 보존했다. Atlas 부재로 공유 기억 조회·저장은 미수행이다.
- 복구 주의: 보존 옵션 없는 옛 복제 이미지/runner로 되돌리면 다음 원천 복제가 테스트 행을 삭제한다. 새 설정 연결 실패 시 복제 일정을 중단하고 수정해야 하며, registry를 비우거나 검사를 우회해 재시도하지 않는다. API·웹의 독립 복구는 기존 경로를 따른다. 운영 데이터 전체 복원은 이후 실제 업무 쓰기를 고려한 별도 판단이 필요하다.

## 2026-12-04 로드맵 추천 칸 수 설정·학생 프로필 카드 서버 배포 완료 (198)

- 사용자 서버 배포 지시로 직전 `e7e61ba` 이후 원격 `dev`의 `20a23d8`(시스템 코드관리에서 AI 로드맵 추천 칸 수 최소·최대 설정), `ad34463`(학생 프로필 카드 학사 정보)과 배포 검토 보완 `4c8ec8d`를 반영했다. API·웹은 `cell-limits-20261204`, DB 원장은198이다. 깨끗한 Git 아카이브4c8ec8d를 사용했고 다른 세션의 미커밋 GrowthJournal.tsx·미추적 자료·환경별 비밀은 포함하지 않았다. 복제 이미지는 `roadmap-links-20261203`, RAG는 `faq-stats-20261202` 그대로다.
- Graft 영향 조회와 Postgres/RAG/평가 지침을 확인하고 Astra가198 및 보완 코드·배포 보존 도구를 승인했다. 198은 코드 그룹1개·항목6개만 추가한다(SHA256 `89ffdff0949166c87a2b31f5c515dc9085b42adccd6f96ed127fb7cc5bf5771e`). 코드 설정을 낮춘 뒤 기존 계획의 구조 편집이 막히는 문제는 편집 전 개수 보존으로 고쳤다. 생성기는 분류별 가능한 최소를 먼저 확보하고 남은 칸을 우선순위로 채우며, 모델이 최소를 빠뜨리면 기존1회 재요청 경로를 사용한다. 서버가 후보를 임의 추가하지 않는다. 생성 요청의 설정은 `_input.cellLimits`에 기록하여 저장 시까지 동일하게 검증한다. 새 세대에는 이전 계획의 개수를 이월하지 않는다.
- 격리 DB 관련84시험 통과/1103제외/기존 경고3개. 분류 최소·총 최소·후보 부족·중복/위조 키·설정 축소 후 구조 편집·증가 거부·관리자403/409 및 서로 다른 설정의 동시 저장 검증을 포함한다. 최초 추가 시험의 UUID fixture 오류1개는 시험값을 바로잡아 해소했다. 전체 회귀나 실제 LLM/외부 신청은 실행하지 않았다. API 회사 이미지와 웹 TypeScript/Vite 빌드 성공. 로컬 `docker:up -- --no-build`의 백업·198 no-op·API 반영 후 웹에서 서버용 TLS 설정을 로컬에 연결한 오류가 발생해, 같은 산출물의 로컬용 웹 이미지로 교체했다. 최종 로컬 API·웹 healthy, HTTP health 및 admin/v2 HTML 해시 일치다.
- 서버197 전체 백업을 `dc_deploy_cell_limits_20261204_test`로 실제 복원한 뒤198 적용·재실행 no-op·보존·앱 역할 API를 리허설했다. 운영은 공유 host flock으로 복제 중첩을 막고 API 정상 종료→직전 전체 DB/첨부파일2197항목 백업→187개 기존 dc/academic/eco 물리 표 지문→198→정확 비교→API·웹 교체 순서다. 리허설/운영 모두 기존 모든 행의 정렬 multiset 지문이 같고 신규 그룹/항목은 모든 고정 필드(신규 항목 updated_at만 제외)가 일치한다. 원장197개 체크섬 유지+198만 추가, metadata revision 정확+1을 확인했다. 운영에 검증 학생·계획·설정 변경을 쓰거나 원천을 재수집하지 않았다.
- 로컬 릴리스/복원 서버/운영의 앱84파일·마이그레이션198개/원장이 일치한다. 전체8구역 스키마는 기존 승인 비교기로 일치하며 새 정규화는 없다. 로컬/운영 원본 스키마 SHA256 `0684c70bdf8d2efd79de52a70b6e4f217aff51182287113666ed1a9579f6eb7a`; 복원 DB의 기존 cast/ACL/열 순번 표기는 승인된 비교 범위만 사용했다. 공개 HTTPS 학생 login/me/logout·점수/bootstrap 일치·타 학생 거부·보호 사진·정확한 admin/v2 HTML을 확인했다. 새 설정 GET은 관리자200/정확한6개 항목·상담사403이다. 기존 사용자 지시대로 브라우저 화면 검증은 생략했으며 API 검증과 구분한다.
- API·웹·DB·RAG·LLM healthy, nginx 정상, API 오류/HTTP5xx0, 원본 nginx/overlay/비밀/복제 설정·매일03:30KST(일요일 수강 포함) cron 유지, crond active 확인. host guard 해제와 독립 flock 획득 성공을 확인했다. 이 배포에서 새벽 작업을 수동 실행하지 않았으며 다음 예약 성공을 검증했다는 뜻은 아니다. Qdrant/기존 색인/활성 Docker backing file repaired.ext4는 유지했다.
- 백업·승인·산출물·보존/구조 지문·manifest는 `/opt/dreamcatch/ai/cell-limits-20261204/`에 접근 제한 보관한다. 이번 변경의 앱 복구는 직전 `roadmap-links-20261203` API·웹으로 함께 되돌리고198의 추가 설정/원장은 유지하는 경로다. 전체 DB 복원은 이후 업무 쓰기를 고려한 별도 판단이 필요하다. Atlas 도구가 없어 공유 기억 조회·저장은 미수행이다.

## 2026-12-03 로드맵 DB 연결·상담·학사 모집단 누적 서버 배포 완료 (190~197)

- 사용자 지시로 직전 `30607a7` 이후 원격 dev의 18커밋(`9d7ce8b`~`38ec565`)을 API·웹·복제 이미지 `roadmap-links-20261203`으로 배포했다. 사번 로그인·DeepResume 컨설턴트 신청/반려/결과 화면, 미로그인 학사 학생의 지도교수 배정/상담, 통계 모집단, 실제 비교과·강의·이뤄드림 후보를 쓰는 로드맵 생성/선택형 편집/변경 요청/자동 완료/학생 성장활동 체크를 포함한다. 깨끗한 Git 아카이브38ec565 기준이며 미추적 자료·환경별 비밀·로컬 학생은 이관하지 않았다. RAG 이미지는 직전 `faq-stats-20261202` 그대로다.
- Graft 영향 조회, Postgres 및 RAG/평가 지침을 확인했다. Astra가0030~0034 승인/196 후속 편차/197 인덱스와 배포 절차를 대조 승인했다. 신규 SQL190~197 체크섬을 고정하고, 기존189개 원장 체크섬을 확인했다. 193은 승인된 조건의 학사 사본4표만 정리하며 dc.student가 있는 학생의 사본은 보호한다. 196은 기존 program 칸을 PROGRAM 연결로 채우고 새 연결 열·후보 읽기 뷰·정합 함수를 추가한다. 이는 모든 행이 불변인 배포가 아니다.
- API·웹(TypeScript/Vite)·복제 이미지 빌드 성공. 관련 시험은 서로 다른288개 통과했다. 기존 문서의 실패4건(개발 로드맵 권한2, C5 메타데이터1, 재진단 상담 게이트에 걸리는 provider 시험1)은 이번에도 남아 있다. 전체 회귀는 반복하지 않았다. 첫 격리 아카이브 실행에서 로컬 시험용 비밀 경로 누락으로 오류/건너뜀이 있었으며 경로 제공 후 해소했다. 새 학생 체크 시험의 무작위 UUID 정렬을 시간순으로 가정한 단언은 정확한 COMPLETE/REOPEN 두 사건 집합 검사로 고쳐 해당3시험 통과했다. 제품 API/SQL은 그 때문에 변경하지 않았다. `npm run docker:up`으로 로컬 백업·197 no-op·빌드/기동 완료.
- 서버 전체 백업을 별도 `dc_deploy_roadmap_links_20261203_test`에 실제 복원하여190~197 적용·재실행 no-op을 검증했다. 승인된 배포 전용 비교기는193의 보호 조건을 포함한 잔존 학사 행 전체와190 staff/191 role/196 backfill의 기대값을 계산한다. 리허설/운영 모두181표의 기대 multiset, 기존 코드/메뉴/권한 보존, 정확한3코드그룹/13코드/메뉴1/권한1 추가, 생성 열 상수와 metadata revision +4를 확인했다. 도구의 SQL 조립 오류는 격리 before 단계에서 발견해 식별자 인용을 유지한 채 수정하고 Astra 재승인 후 재실행했다. 운영에는 검증용 행을 만들지 않았다.
- 운영 적용 구간은 API 정상 종료→직전 전체 DB/첨부파일2197항목 백업→보존 지문→원장190~197 단일 트랜잭션 적용→기대값 대조→A-3 유지보수→API/웹/복제 이미지 교체 순서다. 전체 구간 host flock으로 새벽 복제를 막고 각 원천 지문/유지보수는 학사·업체 advisory lock 아래 실행했다. 193/196은 자체 잠금을 획득하도록 별도 세션 잠금을 적용 중 붙잡지 않았다. 원천 직접 쓰기 권한을 dc_app에 주지 않았다. 사본 사용자/수강 VACUUM FULL ANALYZE는 각각3.25초/3.02초, 관계 크기 약40.1→16.3MB/451.1→125.8MB였고 역량/전공은 일반 VACUUM ANALYZE만 실행했다. 업무 데이터의 로컬 복원·seed·외부 원천 재수집은 없다.
- 복원 DB의 실제 dc_app TestClient에서 학생 login/me/logout, 점수=DB·bootstrap 일치, 개인정보/사진/타 학생 접근 제한, 상담사 후보3종·진단 hasAccount·자소서 상담 목록을 확인했다. 정합 함수는 dc_app 실행 거부, 새 뷰는 SELECT 가능함을 확인했다. 공개 HTTPS에서도 기존 학생 로그인/정보/점수/사진과 정확한 admin/v2 HTML을 확인했다. 새 후보 API는 PROGRAM16.5ms/COURSE73.9ms/ECO_PROGRAM261.7ms(각1회, 일반 성능 보장 아님), 다른 학생 조회는 거부됐다. 운영 LLM 생성·Deep 실제 신청/컨설팅·원천 수집은 실행하지 않았다. 구현 세션의 로컬 실생성/화면 검증 기록을 확인했으며 기존 사용자 지시대로 이번 브라우저 검증은 생략했다.
- 최종 API 소스 전체·SQL197개 파일/원장·전체8구역 스키마가 로컬 릴리스와 일치한다. 원본 구조 SHA256 `0684c70bdf8d2efd79de52a70b6e4f217aff51182287113666ed1a9579f6eb7a`; 복원 DB의 기존 승인 표현 차이는 기존 비교 정규화로만 확인했다. API·웹·DB·RAG·LLM healthy, nginx 정상, API Traceback/ERROR/HTTP5xx0. 새 복제 이미지의 스크립트 바이트·AST·nonroot/read-only 네트워크 없는 실행 검증 통과. 매일03:30KST/일요일 수강 포함 cron과 비밀·실행 제한은 그대로이고 crond active/enabled다. 배포 guard를 해제했다. 새 이미지의 다음 예약 실행 성공을 아직 관찰했다는 뜻은 아니다.
- 백업·승인·산출물·manifest·지문은 `/opt/dreamcatch/ai/roadmap-links-20261203/`에 접근 제한 보관한다. 새 연결 형식 계획이 생기면 옛 API의 쓰기 계약과 호환되지 않으므로 앱만 이전 버전으로 되돌리는 자동 롤백은 하지 않는다. 검토된 forward-fix가 우선이며 전체 복원은 이후 업무/외부 신청을 고려한 별도 복구 절차가 필요하다. 기존 RAG/Qdrant/색인/활성 repaired.ext4는 유지했다. 로드맵 LLM 생성 품질과 지연의 기존 한계는0034 verification에 남아 있다. Atlas 도구 부재로 공유 기억 조회·저장은 미수행이다.

## 2026-12-02 통계 차트·비교과 모집 상태·FAQ 즉답 서버 배포 완료

- 사용자 지시로 직전 배포 기록 `6f777b5` 이후 원격 dev의 7커밋(`631411c`~`f613673`)을 API·웹·RAG `faq-stats-20261202`에 배포했다. 통계 ztd 차트/Sankey·수료/미수료 분기, 비교과 마감 하단 정렬·모집완료 상태, 검토된 FAQ 즉답을 포함한다. 빌드는 깨끗한 f613673 Git 아카이브 기준이다. 이후 다른 세션에서 수정 중인 StatsCharts.tsx/index.css와 미추적 자료는 배포·커밋에서 제외했다.
- 신규 마이그레이션 없이 원장189를 유지했다. Astra가 기존 모집단/취소 제외/KST 신청일/권한/쿼리 수를 유지한 읽기 집계 변경을 승인했다. 관련 격리 시험42 passed/998 deselected, 기존 경고3개. 운영 dc_app의 읽기 전용 REPEATABLE READ에서 전체 범위·2026년 프로그램 집계 결과가 동일 CTE의 코드별 원본 집계와 일치했다. COMPLETED와 NOT_COMPLETED+ABSENT를 대조하고 다른 결과의 제외를 확인했다. 직접 집계 호출은 HTTP 인가 검증을 대신하지 않으며 인가 회귀는 관련 시험에 포함된다.
- RAG·임베딩·평가·Qdrant 지침에 따라 운영 서비스를 유지한 비공개 candidate에서 먼저 검증했다. 공개 지식47개/1024차원/Cosine 새 컬렉션 `dreamcatch_knowledge_1813ae457179`의 문서ID·버전·kinds 인덱스를 확인했다. 기존 컬렉션은 모두 보존하고 직전 운영 컬렉션을 스냅샷으로 백업했다. 모델은 기존 qwen3-embedding:0.6b, Qdrant1.19.1은 재시작/교체하지 않았다. RAG 이미지는 동일 코드/의존성에 CentOS 호환 Debian12 기반을 사용했다.
- 실제 서버 검색62문항은 candidate/전환 후 모두 hit@1=94.34%, hit@3=96.23%, 학생 검색의 교직원 문서0, 고정 질의 빈 결과0이었다. FAQ60문항(유사 질문38/부정 질문22)은 두 환경 모두 즉답19건/잘못된 즉답0건이었다. 이는 해당 평가 세트의 결과이며 전체 정확도 보장이 아니다. 공개 HTTPS 실제 FAQ 첫 질문은 SSE200, 검토 문서1개와 FAQ 안내를 반환했다(재요청 측정0.09초, 캐시가 있을 수 있어 일반 지연 보장 아님). FAQ는 최종 done 이벤트로 즉시 답하며 delta가 없는 것이 정상이다.
- 서버 직전 전체 DB 백업과 restore-list, compose/nginx 원본을 보관했다. 신규 DDL이 없고 기존189 실제 복원 증거와 현재 원장/구조가 일치하므로 Astra 승인대로 전체 복원 리허설을 반복하지 않았다. 마이그레이션/seed/원천 재수집/로컬 학생 이관은 실행하지 않았다. 로컬 Docker는 npm run docker:up으로 백업·189 no-op·빌드·기동을 완료했다.
- 최종 운영 API 소스 전체·189 SQL 체크섬·전체8구역 스키마가 깨끗한 로컬 릴리스와 일치했다. 원본 구조 SHA256 `ac37c687e78965cf50f2bc0c25259e09230373fa998c71eff6c171a5c59063b6`. 기존 승인 비교 정규화만 사용했다. 공개 HTTPS 로그인/me/logout·본인 학사/교과/비교과 응답·bootstrap 일치·타 학생 거부·보호 사진·admin/v2 HTML 해시를 확인했다. 사용자 화면 검증 생략 지시를 유지해 브라우저 검증은 하지 않았다.
- API·웹·RAG healthy, nginx 정상, API Traceback/ERROR/HTTP5xx0. 임시 candidate 컨테이너만 제거했다. 복제 이미지 `competency-20261201`, 매일03:30KST·일요일 수강 포함 일정과 비밀을 유지했다. 서버 종료·이미지/기존 색인 정리를 하지 않았다. 활성 Docker backing file repaired.ext4도 그대로 유지했다.
- 백업·승인·산출물·검증·manifest는 `/opt/dreamcatch/ai/faq-stats-20261202/`. 복구는 보관 compose와 API·웹·RAG 직전 `chat-stream-20261201`을 함께 복원하고189 DB는 유지한다. Atlas 도구가 없어 공유 기억 조회·저장을 수행하지 못했다.

## 2026-12-01 누적 UI·챗봇 스트리밍·RAG 서버 배포 완료

- 사용자 지시로 직전 `300ec4f` 이후 푸시된11커밋(`d66e1c9`~`19d21a2`)과 배포 검토 중 보완한 `37df29a`를 포함해 API·웹·RAG를 `chat-stream-20261201`로 반영했다. 진로 여정/핵심역량 공용 패널·로그인 후 라운지 이동·마감 태그·로드맵 변경 이력·학생 지식·챗봇 스트리밍을 포함한다. 복제 이미지는 기존 `competency-20261201`, DB189 그대로이며 신규 마이그레이션/운영 seed/로컬 학생 이관은 없다.
- Graft 영향 조회와 RAG/embedding/evaluation/Qdrant Advisor 지침을 확인했다. Qdrant 공식 모델 이관 지침에 따라 기존384차원3컬렉션을 보존·각각 스냅샷으로 백업하고,47개 공개 지식 문서만 새1024차원 Cosine 컬렉션 `dreamcatch_knowledge_f46ea0e0f5fa`에 색인했다. 학생 개인정보를 벡터에 적재하지 않았다. 문서ID·버전·개수·kinds 인덱스 확인. Qdrant1.19.1 자체는 재기동/업그레이드하지 않았다.
- 기존 SSH 터널의 Ollama `/api/embed`에서 `qwen3-embedding:0.6b`1024차원 응답200을 먼저 확인했다. 서버 전용 compose overlay의 rag에 `OLLAMA_URL=http://llm-tunnel:11435`, `EMBEDDING_MODEL=qwen3-embedding:0.6b`만 명시해 기존 비밀·제한을 유지했다. 로컬 compose.ai.yaml을 운영에 덮어쓰지 않았다. RAG는 CentOS 호환 Debian12 기반에서 커밋된 동일 코드/고정 Python 의존성을 빌드했다.
- 새 RAG를 비공개 candidate 컨테이너에서 먼저 검증한 뒤 본서비스로 바꾸고 candidate는 제거했다. 같은62문항(정답 있는 학생 질문53개) 실제 서버 검색: 기존10문서 구성 hit@1/hit@3=0/0%, 학생 검색의 교직원 문서147건; 새47문서 구성94.34/96.23%, 교직원 문서0건, 고정 질의 빈 결과0. 전환 후에도 같은 결과. 이는 지식·모델·청킹·필터를 함께 바꾼 구성 비교이며 모델만의 개선 수치가 아니다. 단일 순차 평가 검색시간 중앙값은 기존68.10ms/전환 후80.15ms로 지연 개선을 주장하지 않는다.
- 배포 전 Astra 읽기 SQL/권한 리뷰에서 원본 `1d47495` 이력 추론 결함을 발견했다. 칸은 편집 외에도 프로그램 편입/완료/시간 만료로 바뀌므로 이웃 편집/스냅샷/현재 계획을 당시 상태로 대체하면 부정확하다. `37df29a`에서 **선택한 EDIT/RESTORE_EDIT 자신의 전체 after.axes만** 반환하고, 부분/손상 기록은 명시적404 안내로 바꿨다. 학생·다른 학생 이력 접근 제한을 유지하고 읽기SQL1개만 사용한다. 모든 이력에 전체 계획이 있다고 보장하지 않는다. 과거 전체 복원기는 별도 후속이다.
- 수정된 기능은 Astra 승인 후 관련44시험 통과(챗봇 delta/reset/think 제거·라우팅, 이력14개 매개변수 사례, 권한/append-only 포함). 최초 선택 실행에서 기존 이력 시험이 다른 시험의 EDIT 생성에 의존해 실패했으며, 해당 시험에서 자체 fixture를 만들도록 고친 뒤44/44 통과했다. 전체 회귀 반복은 하지 않았다. 코드·시험2파일은 `37df29a`로 dev 푸시했다. `npm run docker:up`으로 로컬 백업/189 no-op/빌드/기동을 완료하고 API·웹·RAG healthy 확인.
- 서버 직전 DB 전체 백업을 격리 `dc_deploy_chat_stream_20261201_test`로 실제 복원해 앱 역할의 프로필/DB값/학사 정보·보호 사진·상담사 범위·이력20건을 검증했다. 전환 직전 온라인 전체 백업도 별도 보관했다. 운영 DB에 검증용 학생/이력은 넣지 않았다. API 소스는37df29a와 모든 파일 해시 일치, 마이그레이션189 체크섬과 전체8구역 스키마는 로컬/운영 일치, DB 구조 변경 없음.
- 복원한189 교과 뷰의 ACE1~ACE5 배열 cast 표현 차이만 Astra가 배포 전용 비교기에 정확히 추가 승인했다. 코드 순서/타입/뷰/다른 바이트를 바꾸거나 중복/누락하면 실패한다. 운영/로컬 원본 스키마 해시도 동일. 정규화 해시 `06089563d58b790ce0284f3669612c6798a5f3511585604663db0e7914094627`.
- 공개 HTTPS: demo gate·실제 기존 학생 로그인/me/logout·교과/비교과/ bootstrap 일치·다른 학생 접근 거부·본인 학사/보호 사진·HTML 해시 확인. 실제 챗봇1문항 SSE200, delta204개, 첫 글자6.2초/전체12.5초, 조각 합=최종 답변, think 노출0, 새 지식 출처3개. 한 문항의 실측이며 운영 전체 P95/호출 수 개선을 보장하지 않는다. 사용자 화면 검증 생략 지시에 따라 이번 브라우저 검증은 하지 않았다.
- 최종 API·웹·RAG healthy, nginx 정상, API Traceback/ERROR/HTTP5xx0. 새벽 복제 이미지/03:30KST 및 일요일 수강 포함 일정은 그대로, crond active/enabled. 외부 원천 재수집·서버 종료·백업 이미지 정리는 하지 않았다.
- 백업/산출물/집계/승인/manifest: `/opt/dreamcatch/ai/chat-stream-20261201/`. 복구는 보관 compose 원본과 API·웹 `competency-20261201`, RAG `ai-jobs-20261029`를 복원하고189 DB는 유지한다. 기존 컬렉션을 삭제하지 않았다. 임베딩 모델·분할·지식 버전이 함께 맞도록 RAG 이미지를 되돌린다. Atlas 도구 미연결로 공유 기억 조회·저장은 수행하지 못했다.

## 2026-12-01 핵심역량 교과·비교과 분리 서버 배포 완료 (187~189)

- 사용자 지시로 `c7271b2`까지 미배포 4커밋(`5979285`, `20b1432`, `ae0e1f9`, `c7271b2`)을 API·웹·복제 이미지 `competency-20261201`에 반영했다. DB 원장은 189. 다른 세션의 미커밋 파일·환경별 비밀·로컬 학생 데이터는 배포하지 않았다.
- 교과/비교과 탭과 탭별 총점, 같은 과목 마지막 이수만 인정, 교과 `학점 × 평점 × 강의계획서 반영비율`(S=4.5/U=0)을 포함한다. 비교과는 업체 지급 점수 그대로이며 교과와 합산하지 않는다. 복제 코드 변경은 `lectCapKeyDuplicates` 보고 1줄뿐이다. ANALYZE 동작 변경은 없다.
- 0029 Astra 승인 SQL 187~189와 배포 리뷰를 대조했다. 깨끗한 Git 아카이브에서 세 이미지 빌드(TypeScript/Vite 포함) 통과. 격리 관련 시험 73 passed/3 skipped 후 로컬 비밀의 격리 아카이브 내 경로를 제공해 해당 3 passed, 최종 서로 다른 76건 통과. 전체 회귀는 이번 배포에서 반복하지 않았으며 구현 세션의 1000 passed/10 기존 실패/2 skipped 기록을 확인했다. 로컬 Docker189와 기존 화면 검증은 구현 세션 완료 기록을 대조했다.
- 운영186 전체 백업을 `dc_deploy_competency_20261201_test`에 실제 복원해 187~189 적용·재실행 no-op·API 계약을 확인했다. 리허설의 원본/업무186표 지문 모두 보존. 운영은 API 정상 종료 후 별도 직전 전체 백업·첨부파일2194항목을 보관하고 마이그레이션을 적용했다.
- 운영 dc/eco156표(성장 프로필 포함)는 API 중지 중 전후 지문이 같았다. 학사30표는 API 계정의 원본 쓰기 불가를 확인하고, 공유 host flock과 학사/업체 PostgreSQL advisory lock을 전후 해시 내내 유지해 동일 테이블·행수·해시로 대조했다. 학사 대조만 서비스 중지 밖에서 수행하는 절차를 Astra가 승인했으며 모두 동일한 뒤 잠금을 해제했다. 원천 재수집·seed·업무 데이터 변경 없음.
- 최다 이수 교과·다수 지급 비교과의 dc_app 실제 점조회 custom/generic 중앙값 합1.33/1.35ms, 큰 표 인덱스 사용·대형 순차 스캔 없음. 상수5행과 core_competency5행의 program Hash Join만 검증기의 과도한 단언 예외로 Astra 승인했다. 권한 확대·SQL/인덱스 임의 수정 없음. 강좌 배정 중복0, 옛180·183뷰 유지.
- 소스·마이그레이션189 체크섬 및 전체8구역 스키마를 로컬과 비교해 일치. 기존 승인된 좁은 카탈로그 정규화만 사용했으며 해시 `4588a81247a934c6de9dff41faeb757a7e05b1d2f4b3c3bc9f7fcae1730179ad`. 운영과 로컬 원본 스키마 해시도 같았다.
- 공개 HTTPS에서 demo 진입, 실제 기존 학생 로그인/me/logout, 새 교과·비교과 응답과 bootstrap 일치, 타 학생 접근 거부, 본인 학사 프로필·보호 사진을 확인했다. 격리 DB 앱 역할에서 점수=DB·상담사 범위·관리자 알림도 확인했다. 관리자 알림 실패/정체0, 학생 알림403. API·웹 healthy, nginx 정상, API Traceback/ERROR/5xx0. 사용자 지시로 브라우저 화면 검증은 생략했다.
- **첫 예약 복제 실제 성공 확인:** 2026-12-01 KST03:30:02 학사 시작,03:38:44 업체 완료, 두 원천 daily SUCCESS. 수강은 계획대로 제외; 프로그램348, 신청20427, 지급40665행. 학사 사용자12행·개설12행·배정60행 교체, 업체 프로그램21행 수정·신청25추가/24수정/4삭제, 지급 변경0. 성공 원장 시각과 컨테이너의 후속 ANALYZE 종료 시각은 다를 수 있다.
- `/etc/cron.d/dreamcatch-sync`는 변경하지 않았다. 매일03:30KST, 월~토daily/일요일weekly(수강 포함), crond active/enabled. sync.env의 이미지만 교체했으며 비밀·nonroot/readonly/resource/mount를 유지하고 네트워크 없는 실행으로 스크립트 바이트·비밀 읽기만 검증했다. 새 이미지의 다음 예약 실행은 아직 미관찰이다.
- 백업·산출물·감사·승인·manifest: `/opt/dreamcatch/ai/competency-20261201/`. 복구는 API·웹을 직전 `nightly-20261130`으로 되돌리되 추가된189 스키마/원장은 유지한다. 원본 DB를 자동 복원하거나 적용 SQL을 수정하지 않는다. 원천 상위 갱신 시각·전용 sync역할·기존 FK VALIDATE·옛180/183뷰 DROP는 별도 후속이다. Atlas 공유 기억 도구 미연결로 조회/저장은 수행하지 못했다.

## 2026-11-30 야간 원천 복제 서버 배포 완료 (185·186) — 첫 예약 실행 관찰 대기

- 사용자 지시로 푸시된 코드 `aa5a8866af534c32ab31e1938d0697285e6ba71d`와 배포 중 추가된 `66086376ba54357e43a5aae3c4b1173b51e692f2`까지 포함했다. 6608637은 미사용 차트 패키지 추가 2파일뿐이며 API·복제 코드·DB는 aa5a886과 동일하다. 추가 웹 빌드도 통과했고 산출 HTML/JS는 같았다. API·웹과 전용 `dreamcatch-sync:nightly-20261130`을 묶으며, 성장 항목 자동완성·비교과 폼 디자인 변경도 포함한다. 미커밋 CLAUDE.md/RAG_VECTOR.md 및 다른 세션의 임시 파일은 제외했다. API·웹은 `nightly-20261130`, 운영 DB는 186이며 실제 운영 daily·weekly 검증 후 cron 등록을 완료했다.
- **사용자 확정 일정: 한국시간 매일 03:30. 월~토 daily, 일요일 weekly(수강 이력 포함).** daily는 수강을 제외한 학사 15뷰와 이뤄드림 2뷰, weekly는 학사 16뷰와 이뤄드림 2뷰를 읽는다. 전체 원천을 읽어 검증하되 사본에는 변경된 행만 쓴다. upstream 중계 갱신 시각 자체를 확인했다는 뜻은 아니다.
- 0028 rev2 및 Astra 배포 리뷰를 확인했다. 185는 실행/알림 확인 이력, 186은 이뤄드림 전체 사본 2표와 지급행 FK 교체·옛 부분 사본 퇴역이다. 기존 지급 행과 합산 뷰를 보존했다. FK는 승인대로 `NOT VALID / DEFERRABLE / INITIALLY DEFERRED`; VALIDATE 및 전용 수집 역할은 별도 후속 작업이다. 새 강의 2뷰의 DATA_LENGTH 명세 변경은 176의 기존 표와 맞아 추가 마이그레이션이 없다.
- 깨끗한 Git 아카이브로 API·웹·복제 이미지를 빌드했다. 격리 관련 테스트 132 passed/17 skipped 후 비밀 파일 경로를 제공해 DB 전용 19 passed를 확인했다(중복 2건, 최종 해당 시험 149개 통과). 전체 회귀를 재실행한 것은 아니며 0028의 기존 전체 기준선 991 passed/10 기존 실패/2 skipped 기록을 확인했다. 실행 중인 로컬 API도 깨끗한 코드와 일치한다.
- 서버 실제 출발점 `profile-20261127`/184를 확인하고 전체 DB 백업을 `dc_deploy_nightly_20261130_test`에 실제 복원했다. 185·186 직후 모든 기존 dc 업무/성장 프로필·지급 행 해시가 동일하며 옛 부분 사본만 승인대로 퇴역했다. 최초 업체 dry-run은 프로그램 348·전체 신청서 20,405·지급 행 40,665를 확인했고 기존 지급행 삽입/수정/삭제 계획은 모두 0, 미확정/미완료 지급 대상 0이었다. 첫 raw 사본은 비어 있어 감소 하한만으로는 안전성을 판정할 수 없으므로 별도 검토했다.
- 서버 제한 컨테이너 리허설 daily·weekly 모두 두 원천 SUCCESS. daily의 학사 공개 7.6초/WAL 101,089,072B, 업체 공개 0.2초/WAL 11,649,272B. 새 강의 사본 160,072·251,399행이 복제됐다. weekly 수강 4,326,227행 추출 463.3초, 실제 추가 1행·학사 공개 40.3초/WAL 190,224B. 업체 프로그램 348·신청서 20,406, 지급 40,665행은 불변이며 고아 0/축별 합계·범위 일치. 매번 새 원천 조회이므로 이후 건수가 달라질 수 있다. 학과 정렬 변경 0, 기존 dc 업무 해시 변화는 마이그레이션 원장 외 0이었다.
- 운영 daily는 실제 `/opt/dreamcatch/sync/run.sh daily`를 공유 flock으로 실행해 두 원천 SUCCESS를 확인했다. 학사 공개 7.0초/WAL 101,028,928B(ORG +1, USR 30/30, 강의 160,072·251,399 첫 적재), 업체 공개 0.2초/WAL 11,643,368B(프로그램 348·전체 신청서 20,406), 지급 40,665행 변경 0/고아 0/축별 소수 합계 일치. 실제 점조회 custom/generic 1.145/0.231ms, 대규모 순차 스캔 0. 운영 weekly도 같은 서버 wrapper로 두 원천 SUCCESS: 수강 4,326,227행 추출 441.9초·실제 1행만 추가, 학사 공개 37.4초/WAL 151,520B, 업체 모든 행 unchanged/공개 0.3초/WAL 24,744B(실행 이력 포함). 최종 기존 dc 업무·성장 프로필 및 지급행 해시는 마이그레이션 원장 외 변화 0, local_usr_inf/fixture/override 보존, 정렬 변경 0이었다. 공개 관리자 alerts GET 200/학생 403/원본 요약 비노출, 최종 실패 0·정체 0을 확인했다.
- 리허설에서 실제 dc_app으로 로그인/me/logout, 5축 API=DB, 본인 학사/사진·상담사 범위·비노출, 신규 관리자 alerts가 빈 목록이며 학생/상담사 403임을 확인했다. 원본 academic/eco 스키마 접근 거부, 새 실행 이력 읽기만·ack SELECT/INSERT만, 이력 불변 트리거와 FK 상태도 확인했다. 새 API·웹 전환 후 공개 HTTPS의 데모 인증·로그인·학사 프로필·합산·사진 및 HTML 해시도 통과했다. 웹 브라우저 화면/콘솔/네트워크 검증은 사용자 지시에 따라 생략했다.
- 서버 `/opt/dreamcatch/ai/nightly-20261130/`에 사전/중지 직후 DB dump·restore-list·첨부파일 tar·Compose/nginx 원본·감사 자료·Astra 리뷰·집계 로그를 보관한다. 운영 API 정상 종료→즉시 백업→185·186→보존/ACL/FK/구조 확인→새 API·웹 기동 순서로 적용했다. 소스 추출 전체 동안 API를 중지하지 않는다. 운영 신규 트래픽 전 기존 업무·성장 프로필·지급행 해시 차이 0을 확인했다. 그 이후 실제 사용자 활동/로그인 세션 변경은 별도로 구분한다. 로컬 DB 행은 서버에 덮어쓰지 않았다.
- 원본 PG 비밀 파일은 0400/root 소유를 그대로 유지하고 서버 내 동일 값의 별도 사본을 uid10001/0400으로 제공했다. 원천 비밀도 필요한 파일/업체 3키만 제공하며 이미지에 넣지 않았다. 실제 읽기 전용 rootfs·uid10001·cap-drop ALL·no-new-privileges·memory1g·pids256·tmpfs64m·compose 내부망에서 JVM/비밀 읽기 및 두 실행을 검증했다. 복제 컨테이너 관측 메모리는 약 125~138MiB다. API/복제 이미지는 전송 아카이브의 config digest와 일치하며 복제 코드/명세 7파일이 aa5a886과 일치한다.
- 강의 개설 표의 postcommit ANALYZE 통계 계산이 수분 걸리는 것을 관측했다(sample8572/8572, CPU 약 1코어, I/O 대기 없음). 특정 컬럼/콜레이션이 원인이라고 확정하지 않았다. 변경된 표는 전체 ANALYZE하므로 1행 변경에도 비용이 재발할 수 있다. 리허설 및 운영 통계 갱신 중 실제 업무 API 응답도 확인했다: 운영 학생 33.2ms/성장 프로필 25.2ms(단일 측정, 성능 보장 아님). 공개 이후 ANALYZE 오류가 나면 CLI 실패와 실제 SUCCESS 원장이 다를 수 있으므로 원장/공개 상태 확인 없이 재실행하지 않는다.
- 전체 dc/academic/eco 구조는 기존의 제한된 카탈로그 표기 차이와 `ck_growth_profile_target_company`의 관측된 AND 괄호 결합 두 문자열만 Astra 승인으로 동등 비교했다. 제약의 범위·함수·NULL/정규식 변경은 허용하지 않았다. 정규화 해시 `7d8da2ead66efa84dbe5a5c74e3089eb65cc02e63c2d28f15479381d811d80db`, 로컬/운영 원본 해시도 동일하다. 인증 실패 자동 재시도/자동 rearm은 없다. Atlas 도구가 없어 공유 기억 조회·저장은 수행하지 못했다.
- 스케줄은 root crontab 대신 **`/etc/cron.d/dreamcatch-sync`**(0644/root)에 설치했다. `CRON_TZ=Asia/Seoul`, 월~토 `30 3 * * 1-6` daily·일요일 `30 3 * * 0` weekly, 공유 `/var/lock/dreamcatch-sync.lock`. 기존 crontab/시스템 스케줄의 중복 없음, 실제 중첩 flock 거부, crond active/enabled와 KST +0900을 확인했다. wrapper는 `/opt/dreamcatch/sync/run.sh`(0755), 비밀 없는 설정은 `sync.env`(0600), 집계 로그는 `/opt/dreamcatch/logs/sync/YYYY-MM-DD-{daily,weekly}.log`이다. 05:15에는 이 경로의 30일 초과 정규 로그 파일만 정리한다. 복제 컨테이너는 배치 때 생성되고 완료 시 제거된다.
- cron 엔진도 별도 일회성 예약으로 확인했다: **2026-11-30 14:29:01 KST**에 시각 파일(0600/root)을 실제 생성했다. 원천/DB에는 접속하지 않았고 임시 예약 파일은 제거했다. 이는 cron 실행 자체의 검증이며 다음 날 03:30 실제 복제 성공을 대신하지 않는다.
- 다음 예약은 **2026-12-01 03:30 KST daily**이며, 이 미래 시각의 실제 실행은 아직 검증하지 않았다. 해당 로그와 `dc.source_sync_run`의 ACADEMIC/ECO daily SUCCESS를 확인하는 단계만 남았다. 배포 당시 수동 daily/weekly 4개 SUCCESS, API·웹 healthy, nginx 검증/HTML 해시 일치, API 예외·ERROR·HTTP5xx 0, RAG/환경별 비밀 및 RW Docker 저장소 유지 확인. 공개 주간 반영 중 업무 API는 학생 200.7ms/성장 프로필 34.4ms로 응답했다(단일 측정). 운영 manifest·수동 4회 집계·테스트 요약·Astra 리뷰는 위 배포 디렉터리에 남겼다.

## 2026-11-30 학사 프로필·사진·핵심역량 합산·목표기업 서버 배포 완료 (180~184)

- 11월 27일 중단된 배포를 재개했다. 재개 시 실제 서버는 `academic-20261126` API·웹/DB 179로 정상 운영 중이었고 운영 마이그레이션·업체 수집은 아직 실행되지 않았다. 원격 `dev`를 다시 조회해 최종 코드 `1ea17872aa5fd58b9637dd817b4ec91a667d4922`까지 포함했다. 9db3faf 이후 1ea1787의 변경은 프론트·공유 모듈 6개이며 백엔드·마이그레이션은 동일하다. 다른 세션의 미커밋 변경과 임시 파일은 포함하지 않았다.
- 배포 범위: API·웹, 180 학사 연락처·주소·교과 역량, 181 생년월일·입학일·이수학기·다전공, 182 보호된 증명사진 프록시, 183 외부 비교과 역량 사본·교과/비교과 합산, 184 학생 입력 목표기업. 비교과 현황/명단·포트폴리오·프로필·그래프·성장 목표기업·활동 로그의 누적 커밋도 포함한다. 실행 이미지는 `dreamcatch-api:profile-20261127`, `dreamcatch-web:profile-20261127`이며 날짜 태그는 준비 당시 이름을 유지했다. RAG·LLM·Qdrant 설정은 변경하지 않았다.
- Astra의 기존 0023~0027 승인과 배포 재검토를 확인했다. 깨끗한 코드 아카이브로 회사 API·웹 빌드, 격리 DB 관련 테스트 **267 passed / 625 deselected / 3 warnings**를 확인했다. 이번에 전체 회귀를 다시 실행한 것은 아니다. 로컬 실행 API·DB 184는 배포 코드와 일치했고 admin HTML도 일치했다. v2 HTML은 줄바꿈·빈 줄만 달랐으며 정규화 후 내용이 동일해 로컬 실행 이미지를 다시 교체하지 않았다.
- 서버 전체 DB 백업을 별도 `dc_deploy_profile_20261127_test`에 복원해 180~184 적용 및 업체 수집을 리허설했다. 학생 로그인/me/logout, 본인 학사 프로필과 사진, 상담사 학사 상세, 타 학생 사진 거부, 상담사의 성장 프로필 원본 학사정보 비노출을 API로 확인했다. 프로필의 정확한 5개 축 점수가 DB 합산 뷰와 일치했다. 리허설 학생 프로필 54ms, 합산 점조회 EXPLAIN custom/generic 6.546/0.905ms로 대규모 순차 스캔은 없었다(단일 측정이며 성능 보장을 뜻하지 않는다).
- 사용자의 **외부 역량 데이터 1회 수집** 지시에 따라 승인된 `sync_eco_competency.py`를 그대로 사용했다. 업체에는 읽기 전용 조회만 수행하고 SSH 포워딩 목적지가 서버 DB인지 확인한 뒤 dry-run → 보고 검토 → publish 순으로 리허설/운영에 각각 새로 조회했다. 로컬 DB 행이나 업체 인증정보를 서버에 복사하지 않았다. 운영 수집은 **신청서 13,419건 / 학생 4,222명 / 점수 40,665건**, 모두 `CONFIRMED|True`, 불완료·미확정 0, 고정 역량명 매핑 5개가 검증됐다. 원천 최대 갱신일은 2026-11-25 13:35:12다. 학사 일치 4,148명·미일치 74명이며 별도 override/fixture 제외 1명은 기존 합산 정책대로 유지했다. 자동 반복 수집 일정은 추가하지 않았다.
- 운영 절차: API 정상 종료 → 직전 전체 DB/첨부파일 백업 → 180~184 트랜잭션 적용 → 업체 dry-run/원자 공개 → 보존·권한·구조 검증 → API·웹 동시 교체. 자료는 서버 `/opt/dreamcatch/ai/profile-20261127/`의 사전/직전 dump·restore-list·첨부파일 tar·Compose/nginx 원본·전후 감사·수집 집계·Astra 리뷰에 보관했다. 기존 업무표 **149개**의 건수와 전체 값 해시가 중지 직전/적용 직후 동일했다(`schema_migration`·`growth_profile` 제외). 성장 프로필은 기존 모든 필드의 해시가 동일하고 새 `target_company`는 NULL로 확인했다. 실제 로그인 검증은 이 보존 검증 이후 실행했으므로 로그인 세션 정리는 별도 정상 동작이다.
- 앱 파일·모든 마이그레이션/원장 184·dc/academic/eco 전체 구조가 일치했다. 복원 리허설의 기존 owner-only ACL 표기 1건, 삭제된 열에 따른 순번 2건, 두 기존 뷰의 배열 캐스트 표기 3곳은 Astra가 정확한 객체/표현에 한해 동등성을 승인했다. 승인 범위만 정규화한 전체 구조 SHA256은 `8295a3008fd5508311278be683bb3f61654d8faf5a64aeb5ea78452ba3ba9693`; 로컬/운영은 원본 구조 해시도 동일했다. 다른 차이를 무시하지 않았다.
- 운영 업체 점수의 축별 건수·소수 합계·최솟값/최댓값이 수집 보고와 일치하고 고아 행 0이다. `dc_app`의 academic/eco 원본 스키마 접근 거부, 허용된 학사/합산 뷰 읽기, 새 eco의 PUBLIC/default 권한 부재, 수집 기록 불변 트리거를 확인했다. 운영 합산 점조회 custom/generic 0.564/0.221ms, 대규모 순차 스캔 0이었다. 보호된 사진 프록시는 실제 이미지 200/private,no-store/nosniff로 확인했고 원본 파일명·사진은 로그에 저장하지 않았다.
- 최종 API·웹 healthy, nginx 설정 검증 통과, 기존 nginx 설정·환경별 비밀 유지, Docker 저장소 RW를 확인했다. 공개 HTTPS에서 데모 인증·API/DB health·기존 학생 로그인/me/logout·5축 합산·학사 프로필·사진 및 admin/v2 HTML의 정확한 해시를 확인했다. API 아카이브 SHA256 `bb0f8b5cf674bda68c16c4a7b110329f011385a1a04a976f7aaeec87468fde86`, 웹 아카이브 `64be5d652b8d3df36b6e3a96f874946fa500e58000b875dbb65fcb31837bd005`; admin HTML `b490683fd4c3cfb0c7cacd07425868b7c0e62ad2d572999c0f361493c9d9949a`, v2 HTML `c017a5d5debd8ab1bbeed61e9086426b9238994527eb094f571a879b20e09440`.
- **사용자 지시에 따라 브라우저/웹 화면·레이아웃·브라우저 콘솔/네트워크는 검증하지 않았다.** API 검증과 화면 검증을 구분한다. Atlas 도구가 노출되지 않아 공유 기억 조회·변경 확인·저장은 수행하지 못했다. 복구 시 새 데이터와 180~184의 추가 구조를 유지하며 이전 API·웹 `academic-20261126`으로 함께 되돌리는 경로를 보존했다. 운영 데이터 전체 복원·새 구조 삭제는 별도 복구 판단이 필요하다. 활성 Docker backing file `/backup1/dreamcatch-recovery-20261119/repaired.ext4`는 정리 대상이 아니며 삭제하지 않았다.

## 2026-11-27 핵심역량 교과+비교과 합산(183) 로컬 반영 — 업체 수집 전·서버 미배포

- 0026(rev2, Astra 조건부 승인): migration 183 — 스키마 `eco`(이뤄드림 사본 3표, `dc_app` 권한 없음)와 합산 뷰 `dc.student_core_competency_combined`. 프로필 API `coreCompetencySource='ACADEMIC_PROGRAM'`, 마이페이지·메인·교직원 상세 문구 갱신. 업체 수집기 `backend/scripts/sync_eco_competency.py`(dry-run 기본) — **업체 접속·`--publish` 는 아직 하지 않았다**(로컬 `eco` 0행 → 화면은 교과만 보인다).
- `npm run docker:migrate`(백업 `_workspace/db-backups/local-before-migrate-20261127063915888.dump`) → `npm run docker:up` 전체 healthy. 격리 전체 회귀 `dc_regression_20261127063402_b2af89_test` 10 failed/871 passed/2 skipped — 기준선 `dc_regression_20261127053353_38f602_test` 와 실패 집합 diff 0(+28 = 새 계약·수집기 시험). `npx tsc -b` 통과.
- 서버 배포 시: 웹+API+마이그레이션 183(새 스키마·표·뷰, 데이터 변경 없음, 180 선행). 서버 `eco` 는 비어 있는 채로 시작하며 수집은 별도 지시. 기록 `.ai/handoff-db/0026-core-competency-merge/implementation.md`.

## 2026-11-27 학사 증명사진 프록시(182) 로컬 반영 — 서버 미배포

- 0025(rev3, Astra 조건부 승인): migration 182 — `dc.academic_student_details` 끝에 `photo_file`(source 원천만). 학생 마이페이지 마스트헤드·교직원 학생상세 인적사항 왼쪽에 증명사진. 브라우저는 우리 API(`/students/{id}/academic-photo`·`/academic-students/{id}/photo`)만 부르고, 서버가 권한 검사 뒤 `ACADEMIC_PHOTO_BASE_URL`(기본 `http://chains.changwon.ac.kr/onestop/haksa/photo/`)에서 받아 저장 없이 내려준다.
- `npm run docker:migrate`(백업 `_workspace/db-backups/local-before-migrate-20261127053842328.dump`) → `npm run docker:up` 전체 healthy. 격리 전체 회귀 `dc_regression_20261127053353_38f602_test` 10 failed/843 passed/2 skipped — 기준선과 실패 집합 diff 0. `npx tsc -b` 통과.
- 서버 배포 시: 웹+API+마이그레이션 182(뷰 열 추가, 데이터 변경 없음, 181 선행). **서버에서 chains 로 http 아웃바운드가 되는지 먼저 확인**하고, 안 되면 `ACADEMIC_PHOTO_BASE_URL=` 빈 값으로 끈다. 검증 기록 `.ai/handoff-db/0025-academic-photo/verification.md`.

## 2026-11-27 학사 생년월일·입학일·이수학기·졸업예정·집전화·다전공 표시(181) 로컬 반영 — 서버 미배포

- 0024(rev4, Astra 조건부 승인): migration 181 — `dc.academic_student_details` 에 4열 추가, 새 뷰 `dc.academic_student_majors`. 학생 마이페이지 「학사 정보」(다전공·생년월일·입학일·이수학기·졸업예정)·「연락처」(집전화), 교직원 학생상세 인적사항 표(집전화)·「기본사항」 탭(입학일·이수학기·다전공). 생년월일·졸업예정 칸은 동시 세션 커밋 `6779c96`(학생상세 재배치) 화면이 같은 응답 키를 읽는다. 증명사진은 이미지 경로 미확정으로 보류.
- `npm run docker:migrate`(백업 `_workspace/db-backups/local-before-migrate-20261127031734011.dump`) → `npm run docker:up` 전체 healthy, API `dc_app` 접속. 격리 전체 회귀 `dc_regression_20261127031348_374b5d_test` 10 failed/807 passed/2 skipped — 0023 기준선과 실패 집합 diff 0. `npx tsc -b` 통과.
- 서버 배포 시: 웹+API+마이그레이션 181(뷰 열 추가·읽기 뷰 추가, 데이터 변경 없음). 180 이 먼저 적용돼 있어야 한다. 검증 기록 `.ai/handoff-db/0024-academic-profile-more/verification.md`.

## 2026-11-27 학사 GPA·핵심역량·연락처·주소 화면 표시(180) 로컬 반영 — 서버 미배포

- 0023(rev3, Astra 조건부 승인): migration 180 — `dc.academic_student_details` 에 `post_code`·`address` 추가, 새 뷰 `dc.academic_student_core_competency`(학사 CORE 원점수). 학생 마이페이지(포트폴리오 기본 정보)에 GPA·이수학점·휴대폰·이메일·주소·핵심역량 원점수, 메인·라운지 역량 그래프는 원점수+본인 최고 축 기준(목표선 없음), 교직원 학사 상세 헤더에 휴대폰·이메일·주소, 「역량 GAP」은 원점수면 목표·갭 숨김. `/students/{id}` GPA 는 정책 미설정·detail 없음일 때 학사 평점.
- `npm run docker:migrate`(백업 `_workspace/db-backups/local-before-migrate-20261127011359360.dump`) → `npm run docker:up` 전체 healthy, API `dc_app` 접속 확인. 회귀 `dc_regression_20261127010942_aba24e_test` 10 failed/799 passed/2 skipped — 0022 기준선과 실패 집합 diff 0. 대상 선택 165 passed(`dc_regression_20261127012158_e3c831_test`). `npx tsc -b` 통과.
- 서버 배포 시: 웹+API+마이그레이션 180(DB 객체 추가·뷰 열 추가, 데이터 변경 없음). 서버 `academic.dc_v_stu_cap_inf` 적재 여부를 먼저 확인한다(없으면 역량은 잠김 유지). 검증 기록 `.ai/handoff-db/0023-academic-profile-display/verification.md`.

## 2026-11-26 학사 DC_V 전환·교수/조교 범위 및 비교과·채용 UI 서버 배포

- 원격 dev 최종 fetch `7ffbbb0`까지 확인. 직전 운영 `9624c70` 이후 라운지 디자인 최종판(db5c166/fcac6f9), 학사 DC_V 전환(fd2a02d), 교수·조교 범위(ae48f57), 비교과 신청 집계/신청자 유지/통계 링/고정 카드(7b611cd/97372ec/f1e9e5a/b1efc45), 채용 찜/근무부서·지원 링크/미리보기 흔들림(a498a79/4a737cb/7ffbbb0)과 관련 커밋을 모두 포함했다. RAG_VECTOR.md·스킬 추가는 기획/문서 변경이며 RAG·Qdrant 런타임 교체는 하지 않았다. clean git archive로 빌드하고 타 세션 CLAUDE.md 및 미추적 자료를 제외했다.
- API/웹 태그 모두 `academic-20261126`. API는 `backend/Dockerfile.company`와 기존 CentOS 기반 `stats-jobs-20261123`, 웹은 clean TypeScript/Vite 산출물과 기존 `ui-consent-20261124` 기반 COPY 이미지다. 환경 비밀·Deep 설정·nginx 호스트 템플릿은 유지했다. 원본/회사 이미지/실행 API의 앱 해시, 마이그레이션179개 체크섬 및 로컬/서버 전체 canonical schema MATCH(기존 직렬화 정규화3종만).
- 0021(rev2·176/177/178 및 사후 리뷰),0022(rev2·179)의 Astra 승인/로컬 PASS를 확인했다. 이번 배포 실행·기존 계정 보존 SQL도 Astra 조건부 승인 후 적용했다. 176~179 SHA256은 각각 b0173b725a3274113a2428c815b1c97fa34af2d20f2a1d365e8615facc646f82 / 6f9593c365b8e6980af064b92c2db2e8edb7005abe8ac7050bac7b8ae25ee2f4 / 3fec3530df3c2c446423f7b6b18c66f9062d6eec31a349ad27d7fa36683e51e9 / e6ea799849113afe91e0432ae70f8a8e2e26c7c5b74fbfe176ae29165a7f9d54. 176이 갱신하는 시드 원장5행의 존재/허용 체크섬과 PostgreSQL17 호환을 확인했으며 app.seed는 운영에서 실행하지 않았다.
- 신규 격리 DB `dc_regression_20261126065034_f74304_test`: academic/student_login/department_assignment/student_contact/program_content/programs/program_roster_upload/job_guide_template/counsel_dashboard/jobs 선택 **159 passed,2 skipped,640 deselected**, 기존 경고3개(35.12초). clean Docker TypeScript/Vite/API 빌드 통과. 전체 회귀는 0021/0022 검증의 기존 실패집합 diff0 증거를 확인했고 이번에는 관련 선택만 새로 실행했다.
- 로컬 실행 API/179는 이미 clean 소스와 일치했고 웹은 admin만 일치·v2가 달랐다. 기존 local 웹을 before-academic-20261126으로 보존하고 clean 이미지로 교체, `npm run docker:up -- --no-build`의 백업/179 skip/전체 healthy를 확인했다(백업 local-before-migrate-20261126065545134.dump). EgoLite 로컬 학생 정상 로그인/라운지, 채용 등록 폼의 근무부서·신청방법 미리보기 screenshot 열람, 실패 요청/Runtime 예외0. 미저장 폼은 폐기했다.
- 서버 `/opt/dreamcatch/ai/academic-20261126/`에 사전/중지 직후 full DB dump와 restore-list, Compose/chatbot/nginx, 첨부파일 전체 tar, 전후 감사·manifest·Astra 리뷰·보존 SQL·동기화 보고를 보관했다. 최초~중지 직전 업무표150개 해시/건수 변화0. DB175 백업을 서버 격리 `dc_deploy_academic_20261126_test`에 복원해176~179→전산원 fresh SELECT 동기화→계정 보존→권한/이력 검증을 리허설했다. 로컬 DB 행은 서버로 복사하지 않았다.
- 동기화는 clean 커밋의 기존 sync_academic.py를 로컬 JVM/JDBC에서 실행하되 SSH loopback 포워딩으로 **서버 격리DB와 운영DB에 각각 직접 적재**했다. 운영은 API stop -t240/exited0→직전 DB/파일 백업→176~179→fresh 원천 추출·검증·원자 공개→계정 보존→이력/권한/구조 대조→API/웹 교체 순서다. 초기 SSH 목적지 확인의 inet 문자열 /32 표기를 정규화하고 Oracle 조회 전에 정확한 운영 DB/서버/버전을 확인했다. 추출·검증 동안 API 이용은 중단됐다.
- 리허설/운영 모두14뷰 값 대조 PASS, 알려진 LECT_OPEN/LECT_CAP 2뷰만 missing. 운영 원본 합4,655,945행(USR117,379·수강4,326,226), 학생/학과/단대 키 중복·로컬 충돌0, schema drift0. 공개13.6초/WAL944,605,104B, 수강 heap418,037,760B/index32,882,688B/total451,059,712B, ANALYZE/VACUUM 완료. 학과595/활성389, 서비스 학생 조직8건 정합. 원본의 교직원UID중복1·수강 논리키중복32·동일사번 다른이름1은 승인 정책대로 보고만 하고 보존했다. Oracle은 테이블별 SELECT 시점이며 전체 단일 시점 스냅샷을 주장하지 않는다.
- 기존 서버 테스트7계정은 donor 개인정보 복사 스크립트를 사용하지 않고 **서버의 기존 본인 이름/학과/학년만** local_usr_inf에 INSERT했다(새 서비스 계정/별칭/override/학과 보정 없음). release-only SQL revision2 SHA256 eb77f212bdc96ee6f7ead5ea49c7e46909e0aaf48e73ebbc0a94891d992ba837, Astra 승인 바이트 그대로 리허설7삽입→재실행0→운영7삽입. NULL학년2명 그대로. 알 수 없는 학적·UNIV·성별·GPA·연락처는 NULL이며 이7명은 재학 KPI에 포함되지 않는다. 이전 학사 원본과 업무 기록은 삭제하지 않았다. 로컬 donor 보완/fixture2명 학과보정과 서버 업무 데이터가 다른 것은 의도적 범위 차이다.
- 변경 허용표 외 모든 업무표의 전체 값/건수, 허용표의 조직 관련 컬럼 외 값 및 시드5행 외 원장 해시가 전후 동일했다. 진단·상담·로드맵·비교과·채용·동의/지원/파일 이력의 설명되지 않은 변경0. 승인된 조직/학과/시드/원장·새 org_code_remap 및 학사 원본만 달라졌다. API 개방 전 dc_app의 로그인/fixture/179뷰 읽기, raw academic 접근·refresh 실행 거부, 기존7로그인 소스1행/학년NULL2를 확인했다.
- 서버 격리 DB의 실제 dc_app TestClient: 기존7명 login200/me200/logout204, 교수2·조교2·상담사1의 목록/메타, 범위 안 상세200/밖404·교수/조교 export403 PASS. 목록 모집단/메타와 DB범위 일치. 교수/조교는 서비스 미이용 학사 인원도 조회한다. 마이그레이션 재실행도 no-op이었다. 운영에는 시험 공고/지원/선발/상담/AI생성 요청을 하지 않았다.
- EgoLite 공개 서버: 상담사 전체목록106,108명, 교수 학생검색2,142명/기본재학390, 조교5,529명/기본재학454, 교수 학생 상세 학사요약, 채용 등록 미저장 템플릿/근무부서 미리보기, 고정 완료 검증 학생 로그인→라운지를 실제 확인하고 screenshot을 열람했다. 정상 인증·검증 구간 실패 요청/Runtime 예외0, 학생 logout204/TaskSpace종료. 상담사 동일 목록 전1,375.6ms→후1,416.5ms, 메타 전1,312.4ms→후1,161.1ms 각1회(원본/응답 모집단 변경으로 성능 개선 주장 없음). 교수 목록132.8ms/메타270.6ms. 시험용 프로그램/공고는 저장하지 않았다. 전 페이지·모바일·외부AI 생성이나 실제 신청/선발 왕복은 이번 운영 검증 범위가 아니다.
- 전달 API archive84,356,674B SHA3005b45a648fb5db9fbef964242174b323d8d22641ef3f7049d31f547e76f431, 웹14,690,586B SHAa12125af248f7a32c337a28aa0ece723e53014e7381fc436446e9bc26eb4dca7. admin HTML803973002916e45d437ca7cb1e85a024d6948f0c432291c6f391a2f55bcb14a6 / v2 4e72e3e533528fa6b5fa504129502f971b3814b9d1d8f923114517ece124adc0이 로컬·서버 일치. nginx -t 정상, API/웹/DB/RAG/LLM/SearXNG healthy,Qdrant running, 저장소rw/root16GB/Docker19GB여유. 활성 repaired.ext4 저장소를 유지했다.
- 복구는176 계약상 **앱만 이전 버전으로 되돌리지 않고 forward-fix**한다. 즉시 백업/기존 이미지·설정·파일/옛 학사 미러를 보존했다. 재해복원은 별도 검증된 전체 복구 절차가 필요하며 운영 데이터를 로컬 DB로 덮어쓰지 않는다. SPA HTML 캐시 헤더 문제는 남아 있어 기존 브라우저는 강력 새로고침이 필요할 수 있다(검증은 해당 Page 캐시 끔). Graft·Postgres 배포 지침·EgoLite 스킬을 적용했다. Atlas 도구 부재로 공유기억 조회/변경 확인/저장은 미수행이다.

## 2026-11-26 교수·조교 학과 배정 범위 학사 학생 전체로 확장(179) 로컬 반영 — 서버 미배포

- 핸드오프 `.ai/handoff-db/0022-staff-academic-dept-scope/`(work-order rev2·Astra 조건부 승인·implementation·verification). `npm run docker:migrate` 로 179 적용(백업 `_workspace/db-backups/local-before-migrate-20261126010946843.dump`), `docker:up` 전체 healthy.
- 격리 회귀 10 failed/788 passed — 실패 집합이 변경 전과 같다(diff 0). `npx tsc -b` exit 0.
- EgoLite: 교수 「학생 검색」 5 → 2,142명, 조교 「학생 현황」 6 → 5,531명(재학 기본). 목록 116~212ms·메타 271~360ms, 「보기」 403 → 200. 실패 요청 0·콘솔 오류 0. 상담사 전체 학생 목록 1.23~1.34s(회귀 없음).
- ⚠️ nginx 가 SPA HTML 에 `Cache-Control` 을 주지 않아 브라우저가 전날 열었던 딥링크를 옛 번들로 열 수 있다 — 검증은 캐시 끔으로 한다. 배포 설정 후속 후보.

## 2026-11-25~26 학사 전산원 DC_V_* 전환·조직코드 통일(176~178) 로컬 반영 — 서버 미배포

- 핸드오프 `.ai/handoff-db/0021-academic-dc-view-cutover/`(work-order rev2·Astra 승인·사후 리뷰·178 리뷰·implementation·verification). 로컬 `dreamcatch` 에 전산원 14개 뷰 실적재(LECT_OPEN·LECT_CAP 은 ORA-00942 로 미제공), 176·177(Sol)·178(팀장, Astra 승인) 적용. 백업 `_workspace/backups/dreamcatch-before-0021-20261125-164553.dump`, `local-before-migrate-20261125085145897.dump`.
- 격리 회귀: 변경 전 10 failed/765 passed → 변경 후 10 failed/779 passed, 실패 10건은 같은 테스트·같은 메시지(기존 실패). `npx tsc -b` exit 0. `npm run docker:up` 전체 healthy.
- `docker:up` 후 EgoLite 에서 **모든 학생 로그인 500** 발견 — 앱 계정 `dc_app` 에 `dc.fixture_student_login` 권한 누락(테스트는 소유자 계정이라 통과). 178 + `dc_app` 역할 회귀 테스트로 고쳤다(178 없이 실패·있으면 통과 확인).
- 로컬 테스트 학생 스크립트(`backend/scripts/seed_local_academic_test_students.sql`)가 시드 fixture 2명의 자기모순 학과(세무학과·법학과 코드 ↔ 컴퓨터공학과·경영학과 라벨)를 바로잡는다. 재실행 쓰기 0건.
- 재측정(EgoLite·curl, 기준선 `baseline.md` 대비): 학생 7명 로그인 200(14~33ms)·학과 정상, `/v2/main` 두 검증 학생 API 9~10건 실패 0·콘솔 오류 0. 교직원 5역할 8화면 실패 0·콘솔 오류 0. 로스터 1쪽 1.71~2.16s → 1.37~1.40s(학생 92,521 → 106,108), 검색 0.31~0.41s, `/departments` 10KB → 94KB(595행).
- 원본 관찰: `DC_V_COL_INF` 단대 코드 `0` 의 이름이 공백 — 그 아래 4학과(문화테크노학과 136·1001, 문화융합기술협동과정 1712·2708, 학생 93명)가 단대 없이 보인다. 이름을 지어 넣지 않았다(전산원 확인 대상).

## 2026-11-24 비교과 동의서·공용 UI·학생 파랑 팔레트 웹 서버 배포

- origin/dev 최종 fetch9624c70. 직전a89fb88 이후081da1c/ b5fc3d0/916adb7/52f9e19 비교과 신청 동의서·선택 답변,ea91eae 학생 파랑 팔레트,53c44d6 카드 배경/토큰,a7ffe6d 공용 버튼·카드·달력,9624c70 오늘 할일/진단 버튼을 모두 포함한다. clean archive로 빌드했으며 타 세션 CLAUDE.md/untracked 자료를 보존했다. DESIGN.md의 커밋된 규격도 산출물에 포함된다.
- API 앱·마이그레이션·requirements·Compose/nginx 변경 없음. 새 DB 리뷰/SQL 적용 없이 웹만 교체했다. 원본 API/175개 SQL과 기존 회사 API stats-jobs-20261123 해시 일치; 로컬/서버의 적용175 체크섬 및 전체 canonical schema MATCH(기존 정규화만). 서버 API와 DB 컨테이너 ID는 배포 전후 동일하며 DB 업무 데이터 교체/마이그레이션은 하지 않았다.
- 신규 격리 DB dc_regression_20261124060757_567689_test에서 program_content/programs/program_roster_upload 39 passed,738 deselected,기존 경고3개(6.06초). TypeScript/Vite/Docker 웹 빌드 통과. 변경된 동의 consents 및 필수 답변의 기존 API 계약을 검증했다. 운영 비교과 신청 제출·신규 공고 저장은 검증 중 수행하지 않았다.
- 로컬 웹 admin HTML은 처음부터 clean 빌드와 같았고 v2는 달라, 이전 web:local을 before-ui-consent-20261124로 보존하고 clean 이미지로 교체했다. npm run docker:up -- --no-build의 백업/175 skip/전체 healthy 통과,백업 local-before-migrate-20261124061033281.dump. 기존 로컬 API와 다른 서비스는 이 명령의 환경 설정대로 재기동됐으나 서버는 web만 교체했다.
- 서버 태그 dreamcatch-web:ui-consent-20261124. clean 정적 파일+company template을 기존 CentOS 기반에 COPY,전체 파일 manifest/전송 SHA 검증. web-artifact14688311B SHA256 f97f912deeda21b255f300d71f28ce437dcf87c58ab45dab84472f0c25c228ae. /opt/dreamcatch/ai/ui-consent-20261124/에 DB dump/restore-list·Compose·nginx·전후 감사 보존. 환경별 비밀/nginx 호스트 bind template/API stats-jobs-20261123/DB175는 유지했다.
- 로컬/서버 HTML SHA256 admin bb5bddfb668b9aaf4ccdba728d18338f5649bb99cd293b798dbb9ce90f3cf37b,v2 8fd1687b374da068e9c7419700183da783f2d73d997b5e0bcac9000316a04789 일치. nginx -t 정상,web/API/DB/RAG/LLM/SearXNG healthy,Qdrant running. Docker 저장소rw/root17GB/Docker21GB 여유 유지. 배포는 web 단독 up -d --no-deps; API 쓰기 중지는 없었다.
- EgoLite 로컬/서버에서 지정된 완료 테스트 계정 로그인·라운지 screenshot 열람,primary#1a5fcc/cta#3b82f6 및 서버 가로넘침 없음 확인. 교직원 새 비교과 폼→추가 설정→개인정보 동의서 미리보기·예/아니오 라디오6개를 snapshot/screenshot으로 확인했고 미저장 입력은 폐기했다. 로컬/서버 수집 구간 실패API/Runtime예외0,테스트 학생 세션 로그아웃204 완료. 기존 구현 세션의 신청/서명 저장 검증은 문서에 있으나 이번 운영 검증은 실제 신청 제출 없이 미리보기·정적 UI·로그인까지만 수행했다. 전체 페이지/모든 달력/모바일 및 실제 AI 생성은 이번 검증 범위 밖이다.
- 롤백은 저장 Compose의 web태그 stats-jobs-20261123으로 돌리고 web만 재기동한다. API/DB175·업무 기록·환경별 비밀은 유지한다. Graft 관련 경로 조회 완료. Atlas 공유 기억 도구 부재로 조회/저장은 미수행이다.

## 2026-11-24 공용 버튼·카드·달력 규격(shared/ui) 로컬 반영

- 사용자 지시: 화면마다 다른 버튼·카드·달력을 공용 규격으로. `shared/ui/ui.css`(두 포털 main.tsx import) + `Button.tsx`·`Card.tsx` 신설. 규격은 DESIGN.md §4(높이 32·40·52, 모서리 버튼 10·카드 12, 포커스 링 2px, 그림자·그라데이션 없음), 색은 포털 토큰(학생 파랑 · 교직원 초록).
- 옛 화면별 버튼 18개 계열(모달·페이지 주 버튼/외곽선 버튼, 교직원 `.counsel-*-btn`)과 카드 20개 계열은 `ui.css` 의 연결 목록(`html body :is(...)`)으로 같은 규격을 받는다. 전역 `.button`(학생)·`.admin-btn`(교직원)은 치수를 직접 맞췄고, 채용 작업공간(JobsWorkspace.css)·퀘스트 버튼의 자체 규칙은 원본에서 규격 값으로 고쳤다. 비교과 신청서 버튼은 `<Button>` 으로 이전(첫 사례). `programs/new`(.pf-*)·JobForm(.jf-*)은 의도된 별도 팔레트라 건드리지 않았다.
- 달력: 상담이력·출석·퀘스트·교직원 상담 신청 달력의 날짜 칸(오늘 테두리·선택 연한 면·hover)과 이동 버튼(32px 원형)을 통일. 교직원 상담이력 달력이 학생 토큰 폴백(보라)으로 그려지던 것도 같이 해소.
- 로컬 Docker·ego-browser(1440px): 학생 퀘스트·상담현황·AI 컨설팅·로드맵 요청, 교직원 신청 접수함·비교과 관리·학생 목록에서 버튼 h40/r10/14px·700, 콘솔 오류·예외 0. 서버 배포는 하지 않았다.

## 2026-11-24 카드 배경 그라데이션 제거·종합 AI 코멘트 토큰화·카드/버튼 규격·--sky-tint

- 사용자 지시: 라운지 종합 AI 코멘트 버튼을 토큰(var)으로, 카드 배경 그라데이션은 전부 단색으로. `shared/AiCommentCard.css` 의 보라 직접값(#7353ea 등)을 `--cta`·`--cta-hover`(학생 파랑) / `--color-primary`·`--primary-hover`(교직원 초록) 폴백 체인으로 바꿨고, 라운지의 돌던 네온 테두리(conic-gradient)를 걷었다.
- 카드·배너·히어로 배경 그라데이션 약 35곳을 단색으로(학생 Main·AiLounge·GrowthHome·ProgramDetail·ProgramReco·JobsHome·Portfolio 등 + admin 학생상세 목표 카드 2·AI 추천 카드). 진한 카드는 `--deep-end`, 연한 카드는 `--card`·`--blue-wash`. 진행 막대·도넛·이미지 위 어둡게 깔기·잠금 흐림·마스크·스피너·버튼(GradientButton)·작은 아이콘 칩은 카드 배경이 아니라 남겼다.
- DESIGN.md §4 를 참고 디자인(DESIGN_v1, 사람인)의 카드·버튼 구조로 다시 썼다 — 색·폰트·radius 는 우리 토큰 유지. 보조색 `--sky-tint` #ebfaff 를 두 포털 `:root` 와 DESIGN.md §2 Assist·§10 에 추가.
- 로컬 Docker·ego-browser(1440px): 학생 main·lounge·growth·jobs 에서 160×60 이상 요소의 배경 그라데이션 0건, 종합 AI 코멘트 상단선·버튼 rgb(59,130,246), 콘솔 오류·예외 0. 서버 배포는 하지 않았다.

## 2026-11-24 학생 포털 보라 → admin 파랑 토큰 로컬 반영

- 사용자 지시: 학생은 보라가 주색이고 admin은 초록·파랑이 주색이니 admin 기준으로 맞춘다. `src_v2/index.css` 1층 값만 바꿨다 — `--primary` #1a5fcc(admin `--on-blue`), `--cta` #3b82f6(admin `--blue`), `--violet*`·`--blue` 도 admin 파랑, `--mint` #24b37a·`--mint-ink` #157a52(admin 초록). 토큰 이름(`--violet*`)은 그대로라 화면 CSS 수정 없이 일괄 전환된다. 정본 기록은 `DESIGN.md` §2 머리말.
- 보라와 파랑이 한 세트였던 색 칸은 옛 파랑 칸을 옮겼다: 로드맵 2축·진단 2번·하루 1번·진로여정 띠 가운데 → `--sky`, 지표 3번 → `--amber`. dataviz 검사기로 지표 5종 전부 통과, 나머지는 ΔE 8.7→11.1 로 지금보다 구분이 좋아졌다. 직접 박힌 보라(학생 지표 카드·진단 리포트(admin 공용)·그라데이션 버튼·진단 레이더·복수 신청 배지·AI 자소서 막대)와 폴백 값도 파랑으로 바꿨다. 사이트 푸터 링크 hover 보라는 admin GNB·푸터 accent 와 같은 고정색이라 남겼다.
- 로컬 Docker·ego-browser(1440px): 학생 메인·로드맵·진단센터·비교과 신청 동의서(테두리 rgb(26,95,204)·머리 rgb(232,241,255)) 확인, 콘솔 오류·예외 0. 검증용 공고는 지웠다. 서버 배포는 하지 않았다.

## 2026-11-24 비교과 신청 시 추가 정보 — 제 3자 제공 동의서 양식·객관식 답변 항목 로컬 반영

- 「신청 시 추가 정보 설정」의 「개인정보 동의서」 유형은 현행 드림캐치 팝업(EpMnAddReqArt.do)에 보이는 양식 그대로다(`shared/components/ProgramConsentForm.tsx` — 개인정보 수집·이용 동의서 · 고유식별정보 제공 동의 · 불이익 안내 확인 · 안내사항 · 신청자). 문구가 고정이라 상담사가 적는 값은 없고(제 3자 제공·제공받는자 입력은 사용자 지시로 뺐다), 상담사 팝업은 미리보기만 보여 준다. 공고당 동의서 1개. DB 구조 변경 없음(`dc.program.application_questions` jsonb 그대로).
- 객관식(선택형·복수 선택형)은 현행처럼 답변 항목을 줄마다 +/− 로 늘리고 줄인다(옛 「한 줄에 하나씩」 textarea 제거). 유형을 바꾸면 답변 항목을 비운다.
- 학생 신청서(`ProgramApplyModal`)의 동의서는 **상담사가 동의서 항목을 넣은 공고에서만** 나온다(2026-11-24 사용자 지시 — 전에는 항상 나왔다). 세 항목의 예/아니오는 `consents{agreeCollect,agreeIdent,agreeNotice}` 로 저장되고, 모두 「예」면 CONSENT 질문의 답이 `yes`, 하나라도 「아니오」면 `no`. 동의서 없는 공고는 `consents` 가 `{}`. 동의서 바탕은 흰색(회색 금지). 옛 `agree3rd` 는 더 이상 보내지 않는다(엑셀 내보내기의 제 3자 열은 빈칸).
- 동의서 조작은 상담 동의서(`CounselConsentModal`)와 맞췄다 — 항목마다 「동의하십니까? [예] [아니오]」 알약 라디오, 아래 「모두 동의」 버튼(세 항목을 한 번에 「예」, 다시 누르면 해제), 「신청자 : 이름 [서명]」 버튼(누르면 서명한 것으로 본다 → `consents.signed=true`). 세 항목 응답 + 서명이 있어야 「신청」이 열린다. 상담사 미리보기는 같은 모양을 비활성으로 보여 주고 설명 문구는 뺐다. 옛 체크박스 전체동의(`.pam-agree-all`)는 없앴다. 로컬 Docker·ego-browser에서 미리보기 라디오 6개·버튼 비활성, 학생 신청 서명 전 비활성→서명 후 신청, DB `{agreeCollect,agreeIdent,agreeNotice:yes, signed:true}` 확인, 콘솔 오류·예외 0.
- 테스트 DB: tests/test_program_content.py·test_programs.py·test_program_roster_upload.py 34 passed. 로컬 Docker 반영 후 ego-browser(1440px)로 상담사 팝업(항목 +/−, 동의서 미리보기, 동의서 중복 선택 불가)과 학생 신청(제공받는 자 「○○기업」 표시, 복수 선택 답변·동의 yes 저장) 확인, 콘솔 오류·예외 0. 검증용 공고는 지웠다. 서버 배포는 하지 않았다.

## 2026-11-23 누적 통계·채용공고·AI 자소서 API/웹/173~175 서버 배포

- 최종 fetch 기능소스 a89fb88: ca36884 AI 자소서 초안 전 요약/가이드 팝업,791cbca 가이드 버튼,5ddcab3 교내공고 관리 필터 표/조회수,6daa3a0 통계 현황,71b5101 KPI/달력 기간,0b0fcd0 시군구 지역 코드,f90f55b textarea 높이,a89fb88 템플릿 끄기/켜기 입력 보존을 모두 포함한다. clean git archive로 빌드하고 타 세션 CLAUDE.md와 untracked 자료를 보존했다. c9faafb에 Astra 승인문서와 DB_SCHEMA.md 보완을 dev 푸시했다. 앱/SQL 추가 수정은 하지 않았다.
- 0020 Astra revision1 승인 후 신규 테스트/운영 적용.173 SHA256 ae46321b735d8c78347fa086544991354d47031266f7592f619080fc872e994a,174 8d96f6d0acfc7b65d6465d6716a89c6937adda0664ba2ac29bd2661e082854e3,175 8df356e3209507fc8d532727a6e2257807e99f6a924615cac8a6aad02dfd4f73. 로컬은 타 세션이175까지 적용한 상태였다. 원본/실행 로컬 API/회사 API와175개 파일/적용 체크섬 일치. 승인 후 dc_release_stats_jobs_20261123_approved_test에 로컬 덤프를 복원해 참조 스키마를 검증했다.
- 신규 격리 DB dc_regression_20261123072305_2a2d75_test에서 stats/job/administration/remaining_migrations 선택107 passed,670 deselected,기존 경고3개(16.87초). 학생·날짜당 중복 조회/교직원 제외, 시군구 부모 검증, 코드 관리, 통계 범위/역할/기간/응답 계약 포함. TypeScript/Vite 및 회사 API/웹 빌드 통과(기존 native-config/큰 chunk 경고 유지). 로컬 웹 v2 HTML이 clean 빌드와 달라 이전 태그를 보존하고 clean 웹으로 교체; npm run docker:up -- --no-build의 백업/175 skip/전체 healthy 확인. 백업 local-before-migrate-20261123072501292.dump.
- API/웹 태그 stats-jobs-20261123. API 전체소스/마이그레이션 묶음83879910B SHA256 639a81a39629367f73b23230333303cc50fa9fddc30c8af24fed92e04fcb6aa9,웹 정적 산출물14686650B SHA256 7a430b6589e96bb8b6430c01f940d9e1ab15dc0910ff34745a52ccf17712b4c6. 전송/웹 파일 manifest 일치. 서버는 기존 CentOS 웹 기반에 검증된 정적 파일만 COPY. nginx 호스트 템플릿/환경별 비밀/Deep 구성은 유지했다.
- 서버 preflight PostgreSQL170011, job_posting_option56행/49152B,새 메뉴/코드/테이블 충돌0·대기 잠금0. /opt/dreamcatch/ai/stats-jobs-20261123/에 Compose/nginx/DB dump·전후 감사 보존. 서버 백업을 dc_deploy_stats_jobs_20261123_test에 복원→173~175 한 transaction→ANALYZE dc.job_posting_option→전체 canonical schema/값 검증→runner 재실행 no-op 리허설 통과. 운영은 API stop -t240/exited0로 메뉴·코드·공고 쓰기를 중지하고 직전 추가 백업/감사 후 같은 순서로 적용했다.173의30초 statement timeout이175에도 유효한 조건으로 성공했다.
- 기존172 체크섬/기존 업무 테이블 값·건수/공고 옵션의 기존 generated group 값은 보존. 빈 job_posting_view만 새로 생성; stats.2/grant/부모 역할 version 증가,신규 JOB_REGION_DISTRICT 코드와 NULL 시도legacy의 명세상 보강/version/time,metadata_revision/schema_migration 외 변경 없음. 기존 비NULL legacy는 보존했다. 지역 카탈로그는 생성 시각만 제외하고 local과 같음. 서버 데이터를 로컬 테스트 fixture로 사용하거나 로컬 업무 데이터를 운영에 덮어쓰지 않았다.
- 실행 소스/175개 파일·적용/전체 canonical schema MATCH(기존 검증된 직렬화 정규화만). API/웹/DB/RAG/LLM/SearXNG healthy,Qdrant running,nginx -t 통과. 로컬/서버 HTML SHA256 admin3de8038ef8361add875a0b4af81d707b594a98ebebf2b9721b41fe1e73e346d8,v2 2c092163be7d7193f7b8addfc3ce6c4829258886a1d66e64eac5892a60c23278. Docker backing file/복구 저장소 유지,rw/root17GB/Docker21GB 여유 확인.
- EgoLite 로컬 KPI/통계현황/지역 입력,서버 정상 역할 선택 후 KPI/상담→채용 영역/교내공고 표의 조회 열/경남→창원시 선택을 snapshot·screenshot 열람. 운영 공고는 저장하지 않고 미저장 입력을 폐기했다. 로컬 KPI resource156ms/6562B,overview58ms/3166B; 서버 KPI189ms/1947B,overview92ms/1161B 및 영역변경34ms/1060B(캐시/압축/서로 다른 업무DB라 성능 개선으로 해석하지 않음). 각 동작당 통계 resource1회; 마지막 수집 구간 실패API/Runtime예외0,목록 가로넘침 없음. 이전 인증서 경고는 기존 시연주소의 UI 확인 후 진행했고 배포 중 API 중지 구간에서만502를 한 번 관찰,재기동 뒤 정상 확인. 학생 신규 로그인/실제 외부AI 생성·전체 자소서 작성은 이번 서버 검증에서 수행하지 않았다.
- 복구는 Compose의 API/웹 ai-menu-20261120으로 되돌리되 additive173~175/조회이력/지역옵션은 유지. 구 API는 공고 저장 시 DISTRICT를 지울 수 있어 롤백 중 공고 쓰기를 중지해야 한다. 이미 사용 중인 district의 부모 재지정은 기존 REGION과 불일치 가능하므로 별도 보호 구현 전 운영상 금지. 통계 pipeline/KPI와 상담 상세의 종류별 집계 범위 차이,긴 KPI기간 성능 한계는0020 리뷰에 기록했다. Atlas 도구 부재로 공유기억 조회/저장은 미수행이다.

## 2026-11-23 KPI통계·기간 필터 정리 API/웹/174 로컬 반영

- 새 메뉴 「KPI통계」(/stats/kpi, 174 `stats.2` — Astra 승인, 변경 없음)와 읽기 전용 집계 `GET /stats/kpi`(backend/app/stats_kpi.py): 재학생 = `dc.student_login_source` 재학(0001) 기준 7단계 참여 퍼널, 최저 전환 구간 자동 진단, 사용자 상세 지표표 27행(목표 = 코드 상수 `INDICATORS`; COSS·만족도조사·HR 파워링크·고용정보원·공시·사후관리는 「집계 전」; 대플 행 제외; 졸특 분모는 졸업자만, 졸업예정은 학사 연동 후). 역량향상률은 비교과 사전·사후 설문 쌍의 평균 증가율, 프로그램 만족도는 만족도 설문 100점 환산, 기업정보플랫폼 구축률은 `dc.company` 수/50.
- 통계 현황·KPI통계가 같은 필터 한 줄(`components/StatsFilterBar.tsx`)을 쓴다 — 기간 프리셋(개월)은 사용자 지시로 빼고 달력 날짜만 남겼다.
- 테스트 DB에 174 적용 후 tests/test_stats_kpi.py 2 + test_stats_overview.py 9 passed. 로컬은 `npm run docker:up`(174 자동 적용)으로 반영, 서버 배포는 하지 않았다.

## 2026-11-23 통계 현황 대시보드 API/웹 로컬 반영

- 새 읽기 전용 집계 `GET /stats/overview`(backend/app/stats.py)와 `/admin/stats/personal`·`/admin/stats/overall` 한 화면(내 통계/전체 통계 토글, 영역 탭 진단·상담·로드맵·비교과·채용, 필터 기간·단과대·학과·학년·진단유형). 새 테이블·마이그레이션 없음이라 Astra 리뷰 없이 진행. 차트는 SVG·CSS 키트(src_admin/components/charts/StatsCharts.tsx)로 세로막대·선·가로순위·누적·분할막대·히트맵·미터·퍼널·KPI 타일, 카드마다 「표」 전환.
- 테스트 DB에서 tests/test_stats_overview.py 8 passed. test_counsel_dashboard의 jobs 분할 1건 실패는 변경 전(stash)에서도 동일 — 이번 변경과 무관.
- `npm run docker:up` 3회(차트 폭·학과 로더·정수 눈금 수정), 백업 local-before-migrate-20261123045817581.dump, 전체 healthy. EgoLite 1440px에서 career_kim 5영역·범위 토글·1년 프리셋·학과(단대 5→전자공학과)·유형(T2) 필터·초기화·표 전환·툴팁, psych_lee 「심리상담」 탭과 상담 종류 카드 미노출 확인. 조건 변경당 /stats/overview 1회(18~130ms), 필터 연타 시 이전 요청 abort(ERR_ABORTED 1건은 의도), Runtime 예외·콘솔 오류 0, 가로 넘침 없음. 서버 배포는 하지 않았다.

## 2026-11-20 AI 컨설팅 디자인·학생 하위 메뉴 API/웹/171·172 서버 배포

- origin/dev f87e8f3까지 확인: 03cf7c4 상세평가 주석/강조 연결, 3b95fdd 점수 행, 54c50c0 색상, f87e8f3 라운지형 점수 카드와 AI 자소서/생성/컨설팅/인터뷰/결과 메뉴를 포함한다. clean archive로 빌드하고 타 세션 미커밋 변경은 보존했다. 후속 안전 보정 cebd49c도 dev에 푸시했다.
- Astra 0019 revision1 승인 후 적용. 로컬에 이미171이 적용되어 있으므로 불변 유지했고, 새172로 해당 auth_role.version을 증가시켜 배포 전 메뉴관리 화면의 전체 권한 덮어쓰기를 차단한다. 171 SHA256=0a6bba04176920ca9d80cf16b64dbc16359bfff7521dd744ca45fc6fde7ca433,172 SHA256=103b73675a56b41486d3264130f0efa790f85f0257b04ff736e77a3c5e9f8758.
- 로컬 npm run docker:up -- --no-build의 백업/172 적용/전체 healthy 확인. 신규 격리 DB dc_regression_20261120062652_27f368_test에서 jobs_ai_menus/administration/remaining_migrations 17 passed,745 deselected,기존 경고3개. 새 테스트는 다섯 경로/정렬·오래된 version 저장409·현재 version 동일권한 저장200을 검증한다. 넓은 menu 선택은16passed/2failed; 상담기록 psych grant 기대값과 개발 로드맵 권한 기대값 실패는 직전08415ba clean archive+새 격리 DB에서도 동일2건 재현했다. 기존 실패를 이번 변경의 통과로 간주하지 않았다.
- API/웹 ai-menu-20261120. API Dockerfile.company에 전체 소스/172개 마이그레이션 포함. clean TypeScript/Vite 빌드 통과(기존 native-config/큰 chunk 경고 유지). API archive SHA256 af6f62f16d9137213e766826f7ff30b56a5ce4a1cfe3fbd72f3abe86eccc62d2,웹 정적 artifact SHA256 b6bacd4be1ec5000b7cda38d30216a53d27c22cb1f659448c997c88e551b7445. 전송/파일 해시 검증. 환경별 비밀·nginx 호스트 템플릿 유지.
- 서버 /opt/dreamcatch/ai/ai-menu-20261120/에 DB dump·Compose·nginx·전후 감사 보존. 서버 백업을 dc_deploy_ai_menu_20261120_test에 복원해171+172→전체 구조/값 대조→runner 재실행 no-op 리허설 통과. 운영 API drain/exited0→직전 추가 dump→171+172 한 transaction→값 대조→API/웹 교체. 신규 메뉴3개/부모 역할 grant/기존2개 sort+version/해당 역할 version/metadata_revision/schema_migration만 변경, 모든 다른 업무값 및 기존170체크섬 보존. 로컬 데이터를 운영에 복원하지 않았다.
- 실행 소스·172개 적용/파일·전체 canonical schema MATCH(기존 검증된 직렬화 정규화만 사용). API/웹/DB/RAG/LLM/SearXNG healthy, Qdrant running, nginx -t 통과. 로컬/서버 HTML SHA256 admin e71b6c0cfd912d8464c1dd75f3202044277a7c8fb2f49418252709630e74dd8f,v2 fb08ed43d978b51014b12f6e1c1e49443f626ec77004c6a877d627fb82108946. Docker 저장소 rw,root17GB/Docker21GB 여유.
- EgoLite 로컬에서 기존 평가 결과 조회와 새 점수 카드 screenshot 열람. 서버 실제 학생 로그인/상단 하위 메뉴5개 순서·각 경로·동의 진입을 snapshot/screenshot으로 확인했다. 동의를 대신 등록하지 않았으므로 서버 상세 결과는 동의 화면 이후 미검증. 외부 AI 생성 없이 기존 결과만 로컬 조회했다. 수집된 로컬/서버 실패API 및 Runtime예외0. 검증 학생 로그아웃204 완료. 성능 개선은 측정/주장하지 않는다.
- 복구: 저장 Compose의 API/웹 ai-consult-20261120으로 되돌리고 additive171/172·학생 기록·증가한 역할 version은 유지한다. Atlas 도구 부재로 공유기억 조회/저장 미수행. 추가 인계용 기억 파일은 만들지 않았다.

## 2026-11-20 AI 컨설팅 상세 결과·채용공고 개선 API/웹/170 서버 배포

- origin/dev 최종 fetch=08415ba. 직전4fadd9f 이후 e7513b0(상세 단계 카드/하단 문구 제거), 5a45e3b(Deep v3 문항별 상세평가·예상 면접 질문/답변), 66aa487(지원링크 스킴 보완·PC/모바일 미리보기), 526e0d1(직종·업무 하위 줄·경력 pill·자격/우대 통합·경력무관), 08415ba(포스터 우대 제목15px)를 clean git archive로 빌드했다. 타 세션 미커밋 변경은 제외/보존했다. 전날 CSS 배포 한 건의 테스트 생략 요청은 이번 기능/API/DB 배포에 확대하지 않았다.
- 0018 architecture-review ASTRA_APPROVED와 교정된 work-order/verification을 읽었다. 170의 실행기 기준 UTF-8 read_text SHA256=11e39378068bd113b85ce040e83b3db54a60ab929a23459e6250c744a187dd85. 승인된 ANY 경력무관1행 INSERT 및 롤백 주석 교정본을 그대로 사용했고 SQL/기존 이력 수정이나 중복 리뷰는 하지 않았다. 로컬은 타 세션 docker:up으로 이미170 적용·실행 중이며 clean 소스/실행 API/회사 API 및170개 마이그레이션 일치, dc_release_ai_consult_20261120_ref_test 복원 참조와 전체 스키마를 대조했다.
- 신규 격리 DB dc_regression_20261120015705_a54c82_test에서 deep/job/remaining_migrations 선택: 103 passed,658 deselected,기존 경고3개,19.17초. Deep v3/이전 응답 DTO, 상세평가/질문 및 채용공고 링크 정규화·기존 계약을 포함하며 외부 Deep는 테스트 대체 서버를 사용했다. 실제 외부 AI 평가 생성은 호출하지 않았다. TypeScript/Vite 빌드 통과, 기존 native-config/큰 chunk 경고 유지.
- API는 Dockerfile.company로 전체 소스·마이그레이션을 담아 직전 회사 API 기반으로 로컬 빌드했다. 웹은 clean 정적 파일·새 company.conf.template을 기존 CentOS 호환 웹 기반에 COPY하는 동일 Dockerfile을 로컬/서버에서 빌드했다. 태그는 API/웹 ai-consult-20261120. API 묶음82992827B SHA256=02e535be2384678df1ebaf05e27277168b0f82b283648f981dc72e0b02e33f16, 웹 산출물14668173B SHA256=e34938fb53f6b9b5dd6cec1d3b56e10396323ae66f7f393d9e628b60238bc7b7. 전송 해시와 웹 파일 전체 해시 일치.
- 백업/Compose/nginx/감사자료 /opt/dreamcatch/ai/ai-consult-20261120/. 서버 백업을 dc_deploy_ai_consult_20261120_test에 복원→170→전체 스키마·업무값 보존→재실행 no-op 확인 후 운영 적용했다. API stop -t240/exited0→추가 직전 백업·감사→170→직후 비교→API/웹 함께 교체했다. 기존169 체크섬·기존 코드 전체값·모든 업무 테이블 값/건수 보존. JOB_CAREER_TYPE ANY/경력무관/sort_order2/active=true만 추가, metadata_revision+1, migration170 한 건만 추가 확인. 로컬 데이터를 운영에 복원하지 않았다.
- 웹은 /opt/dreamcatch/nginx.conf.template을 bind mount하므로 이미지 변경만으로 새 timeout이 적용되지 않는다. 교체 전에 서버 템플릿이 직전 커밋 company.conf.template과 정확히 같은 것을 확인하고 백업 뒤 새 커밋 템플릿을 반영했다. runtime 설정에서 evaluation 경로 proxy_read_timeout330s 한 건 확인, backend Deep 호출300s(종전150s)와 대응. nginx -t 정상이며 nginx -T 전체 출력으로 비밀을 노출하지 않았다. 환경별 비밀·Deep 연결 설정·나머지 서비스는 유지했다.
- 실행 소스/적용·파일170개/전체 canonical schema MATCH(기존 검증된 직렬화 정규화3종만 사용). API/웹/DB/RAG/LLM tunnel/SearXNG healthy, Qdrant 실행. clean 웹/서버 HTML SHA256 일치: admin e71b6c0cfd912d8464c1dd75f3202044277a7c8fb2f49418252709630e74dd8f, v2 68d213c160169b378338a3d1c461b9b1938e1566f9ce660f1f23e58be1c195ab. nginx 템플릿 SHA256=9aa0f69952955d59791a0386bb983fd740bd47b18ffb3c0f17644468c3dc3ea0. 기존 복구 저장소 rw 유지, root17GB/Docker21GB 여유.
- EgoLite 로컬 등록 폼의 경력무관/포스터 PC 미리보기, 서버 역할 선택 로그인 후 등록 폼의 경력무관과 PC·모바일 미리보기 전환을 확인했다. 로컬/서버 스크린샷 촬영·열람, 운영 공고 저장 없이 미저장 미리보기를 폐기하고 목록으로 돌아왔다. 같은 등록 폼 reload의 metadata 전80ms/후145ms 각1회·200, 수집 구간 실패 API/Runtime 예외0(속도 개선 주장 없음). 초기 역할 선택 전 정보 로드 오류는 정상 역할 선택 뒤 해소됐다. 실제 외부 AI 평가가 수 분 걸리는 경로와 실평가 상세 UI는 이번 서버 검증 범위 밖이다.
- 복구는 저장 Compose의 직전 API job-guide-20261119/웹 job-style-20261119와 nginx.conf.template.before를 함께 사용하며170/ANY·신규 업무 데이터는 지우지 않는다. 이전 API/UI는 상세 v3 필드를 표시하지 않고 평가 대기 시간도 예전 정책으로 돌아간다. Graft 구조 그래프 OK. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다.

## 2026-11-19 채용공고 템플릿 CSS 웹 단독 배포 — 테스트 생략 요청

- origin/dev 최종4fadd9f: JobDetailView.css의 요약 라벨84px 통일, JobGuide.css의 max-width760px 제거만 기능 변경이다. 사용자 지시에 따라 회귀 테스트·브라우저/화면 검증은 생략했다. clean git archive로 TypeScript/Vite·로컬 배포 이미지를 빌드했고 기존 native-config/큰 chunk 경고는 남는다. 미커밋 타 작업은 제외/보존했다.
- 전체 이미지 대신 clean 빌드의 정적 파일 약14.7MB를 Dockerfile·전체 파일 SHA256 목록과 묶어 전송했다. 서버의 기존 CentOS 호환 job-guide-20261119 웹 이미지에 COPY만 수행해 job-style-20261119를 만들었다. 최초 목록의 Windows CRLF가 Linux 파일명에 포함돼 검증이 실패했으나 컨테이너 교체 전 중단됐으며, LF로 고쳐 재전송·전체 파일 검증 후 진행했다. 최종 artifact.tar.gz SHA256 8d31d946d22268e0b5bb18da1f18602052451e1b3908783199b9b0ee9bce3071. 서버에서는 Node 빌드나 앱 소스 수정을 하지 않았다.
- /opt/dreamcatch/ai/job-style-20261119/에 이전 Compose/산출물을 보관하고 web 태그만 교체했다. API·DB 컨테이너 ID 불변, 마이그레이션169 상태 유지(신규 적용 없음), 다른 서비스·비밀 유지. 웹/API/DB/RAG/터널/SearXNG healthy, Qdrant 실행, nginx 설정 정상. 로컬 산출물/실행 웹 HTML 해시 일치: admin085d75deb77a2a581f63f091eec4a21243f29674f9272811a26119ba772fd8a8, v2 e6931bd9a15255e39df42369df8f10e014945513733fa0f7d0be121373a0e281. 복구 저장소 rw, root17GB/Docker21GB 여유. 이 상태 확인은 화면/기능 테스트 완료를 뜻하지 않는다. 복구는 저장 Compose의 직전 웹 job-guide-20261119로 web만 재생성한다.
- Graft 구조 그래프 OK. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다.

## 2026-11-19 채용공고 마감 시각·찜·다운로드·모집요강 템플릿 서버 배포

- origin/dev 최종 fetch=64a3422. 직전60510df 이후 d23dea1/431f811(공통 표 라벨 폭·글씨), 339df62(마감 시각·찜 집계/목록·다운로드·성별 선택 제거), d4fdbd1(문서), 41dd677(모집요강 템플릿), 64a3422(좁은 폼+우측 sticky 미리보기)를 clean git archive로 빌드했다. 미커밋 타 작업은 보존/제외했다. API는 전체 소스/마이그레이션을 포함한 Dockerfile.company와 기존 CentOS 호환 capacity-20261119 기반, 웹은 clean TypeScript/Vite 산출물과 같은 호환 nginx 기반이다. 새 API/웹 태그 job-guide-20261119.
- 0016/0017 architecture-review의 ASTRA_APPROVED/work-order revision2와 각 verification을 읽었다. 실행기와 같은 UTF-8 read_text 체크섬: 168 ec7ea0dfd24e9b731127c9670eb8ec5c97081339ce1451f9b1e49f17348854d4, 169 0373040d929508896d8f7cdc322f9313852511988f6be99addb32e39cc9f5ef4 — 승인값과 일치. SQL 변경이나 중복 리뷰 없이 기존 승인을 사용했다. 로컬은 다른 세션의 docker:up으로 이미169 상태이며 실행 API/clean 소스/회사 API 및169개 적용·파일 체크섬 일치, dc_release_job_guide_20261119_ref_test 복원 참조와 전체 스키마도 대조했다.
- 신규 격리 DB dc_regression_20261119072932_8f031f_test에서 job/boot_contract/remaining_migrations/counsel_dashboard 선택: 103 passed, 2 failed, 654 deselected, 기존 경고3개(30.83초). 실패는 test_student_portal_boots_while_the_plan_is_a_draft의 비어 있는 gate.reasons 접근과 test_student_type_is_one_answer_for_screen_and_server의 gates.py 소스 문자열 기대값이다. 직전60510df clean archive+신규 격리 DB dc_regression_20261119073206_574315_test에서도 같은 assertion 두 건 재현(2 failed/736 deselected,7.47초). 채용공고 관련 신규/기존 선택 테스트는 통과했다. 배포 범위에서 이전 부팅 계약/게이트는 고치지 않았다. TypeScript/Vite 빌드 통과, 기존 native-config/큰 chunk 경고 유지.
- DB/Compose 백업·감사자료 /opt/dreamcatch/ai/job-guide-20261119/. release.tar.gz 721504836B, SHA256 0b014d41192d654a8b0b74e2394b7782e377f8dc2c3f12f8f29b7445ab751813 전송 검증 일치. 서버 백업을 dc_deploy_job_guide_20261119_test에 복원→168/169→전체 스키마/업무값 보존→마이그레이션 재실행 no-op 확인 후 운영 적용했다. 로컬 업무 데이터를 운영으로 복원하지 않았다.
- 운영 API stop -t240/exited0→추가 직전 DB 백업/감사→168/169→직후 비교→API/웹 함께 교체. 기존167 체크섬 보존·168/169만 추가. 기존 업무 테이블 전체값·건수 및 공고의 기존 컬럼 전체 해시 불변, 기존 공고 마감23:59/템플릿·값 NULL 확인. 지원·찜·이력은 변경하지 않았다. 실행 소스/마이그레이션169개/전체 canonical schema MATCH(기존 검증된 직렬화 정규화3종만 사용).
- API/웹/DB/RAG/LLM tunnel/SearXNG healthy, Qdrant 실행, nginx 정상. clean 웹/서버 HTML SHA256 일치: admin167323585797d5c6c54a01b94680b1d3864dbb5b5423b6d1f979ac0071d66b74, v2 b458df253227362607cc223e53dffda9715f9d68b6e1dc407b7cd7548bb3dcbe. 복구 저장소 /backup1/dreamcatch-recovery-20261119/repaired.ext4 rw 유지. 여유 root17GB/Docker21GB/backup1약3.2TB, 확인 구간 read-only/PANIC/비정상 종료/공간 부족 없음. 환경별 비밀·Deep 설정·다른 서비스는 유지했다. 복구는 저장 Compose와 직전 API/웹 capacity-20261119를 함께 쓰고168/169·신규 데이터는 유지한다. 구 앱은 새 템플릿을 표시하지 않으며 마감 시각 대신 날짜 끝까지 열어 두므로 되돌릴 때 이 의미 차이를 고려한다.
- EgoLite 로컬 등록 폼과 우측 미리보기, 공개 서버 교내공고 관리·찜 숫자·마감23:59 표시를 확인했다. 같은 관리 화면 /jobs 전73ms/483609 encoded bytes→후83ms/483707 encoded bytes, 각1회·HTTP200·중복 없음(최적화 성능 주장 없음). 공개 목록 응답9건에 deadlineTime HH:MM/wishCount 정수/guideTemplate·guideFields 키 확인. 조회 구간 실패 API/Runtime 예외0. 실제 찜한 학생 모달1행/totalCount1·HTTP200·정확한7필드 확인, 신원은 로그/문서에 기록하지 않았다.
- 서버 목록 다운로드로 xlsx5904B를 받고 ZIP/XML 검사: 헤더14열(마감/지원자 수/찜한 학생 수 포함), 헤더+3행 확인. Excel 프로그램에서 시각적으로 열어 본 것은 아니다. 서버 새 등록 폼에서 미저장 제목·연봉4200·2026-12-31 18:00을 입력하고 템플릿3종 전환 시 미리보기 반영·우측 배치를 확인했다. 폼 검증 구간 API 쓰기0, 마지막에 목록으로 돌아가 미저장 상태 폐기. 최초 자동 date/time fill은 DOM값만 바꿔 React 상태가 갱신되지 않았으며 실제 방향키 입력으로 교정 후 세 종류 모두18:00 유지 확인(앱 소스 수정 없음). role+nth 자동화 선택자 실패도 fresh snapshot ref로 교정했다.
- 운영에 시험용 공고/찜/지원/템플릿을 생성·수정하지 않았다. 템플릿 저장/수정 유지·마감 경계 지원·학생 찜 왕복/권한은 위 격리 테스트와0016/0017 로컬 검증 범위이며 이번 서버에서는 학생 로그인 후 새 템플릿 상세까지 직접 확인하지 않았다. 로컬/서버 스크린샷 촬영·열람, 작업 공간 종료. Graft 구조 그래프 OK. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다.

## 2026-11-19 상담 시간대별 정원·통합 일정 및 포트폴리오 배치 서버 배포

- origin/dev 최종 fetch=60510df까지 확인했다. 직전 운영 80321f9 이후의 기능 변경 c47d30b(포트폴리오 목록을 대표 포트폴리오 위로), 60510df(시간대별 정원·신청/일정 통합)를 깨끗한 git archive로 빌드했다. 타 세션 미커밋 파일은 보존하고 이미지에 넣지 않았다. API는 backend/Dockerfile.company와 직전 회사 이미지 기반, 웹은 clean TypeScript/Vite 산출물과 직전 CentOS 호환 nginx 기반이다. 이미지 태그는 API/웹 모두 capacity-20261119.
- 0015 architecture-review ASTRA_APPROVED/work-order revision2 및 로컬 verification을 읽었다. 167의 실행기와 같은 read_text UTF-8 체크섬은 승인값 3b3c2442006bade57d3cb1b740f018b7c0fc1a8d2488e897e93d1271702c359b와 일치했다. git archive는 Windows 설정으로 CRLF 출력해 bytes 해시는 달랐지만 LF로 읽는 실행기 내용은 동일하다. 적용된 SQL이나 승인 SQL은 수정하지 않았다. 로컬 DB의 적용167개·API 소스/회사 이미지/실행 API 일치, 복원 참조 DB dc_release_capacity_20261119_ref_test의 전체 구조도 대조했다. 로컬 Docker는 타 세션에서 이미 반영한167 상태를 확인했으며 재빌드로 미커밋 화면 작업을 덮어쓰지 않았다.
- 신규 격리 DB dc_regression_20261119021708_e5ce57_test에서 counsel/availability/remaining_migrations 선택: 124 passed, 1 failed, 613 deselected, 기존 경고3개(36.94초). 실패는 test_counsel_history_menu_keeps_existing_contract의 psych 권한 기대값이다. 이전 배포 80321f9를 별도 clean archive와 신규 격리 DB dc_regression_20261119021910_cb8993_test에서 실행해 같은 assertion 실패를 재현했다(1 failed/732 deselected,9.21초). 이번 정원 테스트5건은 통과했다. 기존 메뉴 권한이나 테스트 기대값은 배포 작업에서 바꾸지 않았다. 빌드의 기존 Vite native-config/큰 chunk 경고는 남는다.
- 운영 저장소의 rw 및 DB 읽기/쓰기·서비스 건강 상태를 먼저 확인했다. 복구한 /backup1/dreamcatch-recovery-20261119/repaired.ext4와 부팅 의존성을 보존했다. 서버 DB/Compose 백업 및 감사자료는 /opt/dreamcatch/ai/capacity-20261119/. gzip 이미지 묶음 706649787B, SHA256 48153910514dccc5b5dc0426779f3a6304a8a11677e276d0348327f5947d6ec6 전송 일치.
- 서버 백업을 별도 dc_deploy_capacity_20261119_test에 복원→167 적용→전체 canonical schema/업무값 보존→마이그레이션 재실행 no-op 확인 후 운영에 적용했다. API stop -t240/exited0→직전 추가 DB 백업·감사→167→직후 비교→API/웹 함께 교체 순서다. 기존166 체크섬 보존·167 한 건만 추가, 기존 업무 테이블 전체값/건수와 시간대 기존 컬럼 해시 불변, 기존 시간대15건 capacity=1 확인. 로컬 데이터를 운영에 복원하지 않았다.
- 실행 소스·전체 마이그레이션167개·전체 스키마 MATCH(기존 검증된 직렬화 정규화3종만 사용). API/웹/DB/RAG/LLM tunnel/SearXNG healthy, Qdrant 실행, nginx 설정 정상. clean 웹/서버 HTML SHA256 일치: admin c6adf4ce01c71072f470ca30bae62dc53933807c30116b9c33b070306b48f646, v2 3df19178e15014b936cfd6c5b1f82ab9de63cd645efcdc3a4eaf64c68b068340. 저장소 rw 유지, 여유 root18GB/Docker21GB/backup1약3.2TB. 확인 구간 DB PANIC/read-only/공간 부족/비정상 종료 없음. 복구는 저장 Compose와 직전 API/웹 interview-20261118을 함께 사용하고167·기존/신규 데이터를 유지한다. 구 앱은 capacity>1도 1명으로 취급한다.
- EgoLite로 로컬 인원 입력 화면, 서버 역할 선택 로그인→가능 시간대의 '1시간당 인원'/기존1명 표시→통합 신청 접수함의 시간대별0/1명/학생 추가를 확인했다. 운영 시간대·예약을 시험용으로 변경하지 않았다. 설정 조회 동일 동작 전16ms/후37ms 각1회, 통합 접수함 일정15ms/events18ms/requests81ms와70ms였다. bootstrap과 페이지 refresh의 requests 2회는 남아 있으며 최적화는 하지 않았다. 정상 인증 후 수집 API는200, Runtime 예외0. 초기 역할 선택 전401은 정상 역할 선택 뒤200으로 확인했다. 자동화의 stale ref/불완전 role/복수 time locator는 fresh snapshot과 고유 CSS로 교정했다.
- 실제 서버 학생 로그인200/me200 및 포트폴리오 메뉴에서 목록 영역이 대표 영역 위에 오는 빈 목록 경로와 portfolios GET200을 확인했다. 비어 있지 않은 목록 카드와 대표 변경/PDF/신규 생성·예약 정원 저장은 운영에서 실행하지 않았다(정원 판정은 격리 테스트·기존0015 로컬 검증 범위). 로컬/서버 스크린샷 촬영 후 열람, 테스트 학생 세션 logout204. Graft 구조 그래프 OK. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다.

## 2026-11-19 공개 주소 내부 로그인 장애 — Docker 저장소 복구

- 데모 게이트는 열리지만 학생 로그인이 실패했다. API unhealthy 및 PostgreSQL의 `Read-only file system`을 확인했다. 호스트 커널에는 11-18 15:59경 loop0 쓰기 오류 `-28`(공간 부족), 디렉터리 오류, 21:58:48 journal abort와 read-only remount가 남아 있었다. 루트 공간을 확보한 뒤에도 파일시스템 오류는 자동 복구되지 않았다. 인증 코드나 166 마이그레이션 변경으로 해결한 문제가 아니다.
- Docker/socket을 중지하고 컨테이너 프로세스 종료를 확인했다. 기존 `/var/lib/dreamcatch-docker-storage.ext4` 전체를 `/backup1/dreamcatch-recovery-20261119/original.ext4`로 복사했다. 두 파일 SHA256 `d97ccb9c8f92a6aa8a6ebdc6dde11f4e0ef68abdc9507f241afe219beb1ce709` 일치 후 별도 `repaired.ext4`를 만들었다. 원본과 백업에는 fsck를 적용하지 않았다.
- 마운트되지 않은 repaired.ext4에 `e2fsck -p -f`를 적용했다. journal recovery 및 미사용 inode를 가리키던 PostgreSQL core dump 파일 5건의 디렉터리 항목 정리 후 exit 1이었다. 이어 `e2fsck -f -n`의 모든 검사 단계가 exit 0으로 통과했다. 읽기 전용 임시 마운트에서 DB 볼륨 존재를 확인하고 해제한 뒤 Docker 저장소를 전환했다. 호스트에 python3가 없어 fstab 변경 단계가 한 차례 중단됐으며, 당시 Docker는 정지 상태였다. 호스트 python으로 해당 단계만 재개했다.
- **현재 운영 중인 Docker 저장소 원본은 `/backup1/dreamcatch-recovery-20261119/repaired.ext4`이다. 이름에 recovery가 있어도 백업 정리 대상으로 삭제·이동하면 안 된다.** /etc/fstab의 loop 마운트 경로와 `/etc/systemd/system/var-lib-docker.mount.d/backup-storage.conf`의 Requires/After=backup1.mount를 설정했다. 생성된 mount unit, 실제 losetup 경로, rw 마운트와 쓰기를 확인했다. 재부팅 자체는 실행하지 않았다. 기존 fstab과 Docker storage unit은 같은 복구 디렉터리에 보관했다.
- 같은 API/웹 interview-20261118 이미지를 재기동했다. PostgreSQL 자동 WAL 복구·checkpoint 후 접속 가능, pg_is_in_recovery=false/transaction_read_only=off, 적용 마이그레이션 166개를 확인했다. 운영 DB 전체 pg_dump 성공(약 13MB), `after-recovery.dump` SHA256 `299792017daa26f5b6d6d2077684b6b20c437e983c38c21342b6a833b1858a6f`. 과거 dump 또는 로컬 DB를 운영에 복원하거나 SQL/마이그레이션을 변경하지 않았다. 전체 데이터의 과거 시점별 동일성·인덱스 무결성까지 검증했다는 의미는 아니다.
- API/웹/DB/RAG/LLM tunnel/SearXNG healthy, Qdrant 실행을 확인했다. 루트 여유 19GB, 별도 디스크 여유 약 3.2TB, Docker 파일시스템 여유 21GB였다. 복구 후 확인 구간 PostgreSQL PANIC/ERROR/read-only/segfault 기록은 없었다.
- EgoLite로 사용자 제시 공개 HTTPS 주소의 데모 게이트→내부 학생 로그인→v2/main을 실제 확인하고 스크린샷을 열람했다. 로그인 200/39ms, me 200/34ms, 수집된 초기 API 200, Runtime exception 0이었다. 로그아웃 이동으로 취소된 ERR_ABORTED 1건은 구분했다. 테스트 세션은 마지막에 logout 204로 종료했다. 학생 개인정보·세션 토큰은 이 문서에 기록하지 않는다. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다.

## 2026-11-18 인터뷰 결과·면접 방식·공통 동의 API/웹/166 배포 및 이미지 정리

- 원격 dev=80321f9까지 확인, caae49d(자소서에 저장된 지원정보), 149244d(Deep 결과 화면), 94462ff(자소서 없이·기업별 면접), 80321f9(결과 목록/상세·AI 자소서/면접 공통 1회 동의)를 깨끗한 git archive로 빌드했다. 미커밋 타 작업은 제외했고 최종 fetch에 추가 기능 커밋은 없었다. 동의서 현재 버전은 2026-11-18.1이며 기존 동의가 있더라도 확장된 수집 범위에 대해 1회 재동의한다.
- `.ai/handoff-db/0014-job-interview-direct/architecture-review.md` ASTRA_APPROVED revision1 및 verification을 읽었다. 리뷰 승인 뒤 DDL 동일/롤백 주석 정정만 한 최종166 SHA256=62f2712c88eda0e7685516d7469df5f529bbcbcde1765d7176b41273499bdbf3와 일치했다. 별도 중복 리뷰나 적용된 SQL 수정은 하지 않았다. mode cover/no_cover/company 및 direct_input JSONB, 자소서 참조 NULL 허용/CHECK를 추가하고 기존 행은 mode=cover/direct_input=NULL이다. 기존 불변 트리거가 새 컬럼도 보호한다.
- 격리 DB dc_regression_20261118072930_fc1f08_test: 149 passed, 584 deselected, 기존 경고3개, 25.79초. 직접 면접 필수값/외부 오류/소유권·결과 목록/상세·허용 origin·기존 자소서/동의/지원/포트폴리오 관련 계약을 포함한다. 실제 Deep API 대신 가짜 외부 서버를 사용했다. TypeScript/Vite 통과, 기존 native-config·큰 번들 경고 유지. npm run docker:up -- --no-build 완료, 로컬 백업 local-before-migrate-20261118073016852.dump.
- 최초 서버는 루트 104G 중 여유20K(100%)였고 모든 healthcheck 대상이 unhealthy, docker exec도 no space left on device로 실패했다. /var/lib/docker는 별도30G 파일시스템으로 여유가 있었으며 루트의 /opt/dreamcatch/ai Docker 압축 백업 누적을 확인했다. 사용자 요청에 따라 오래된 Docker 이미지 태그 및 이미지 압축 파일만 정리했다. DB dump·Compose·감사 자료·볼륨·업무 파일·키는 삭제하지 않았다. 최초 정리 후 기존 서비스들은 재시작 없이 healthy로 회복했다. /univ 등 다른 경로는 조사 중 크기만 확인하고 변경하지 않았다.
- 정리 결과(배포 후 재정리 포함): image tag 110개, Docker 압축 백업 62개·21853518336B 삭제. API·웹 repo는 생성일 최신 이미지 각각5개(현재 사용 포함), release.tar/web.tar/images.tar 압축 파일은 수정시각 최신5개를 남겼다. 다른 실행 서비스 이미지와 모든 컨테이너 참조 이미지는 보호했다. 부모 레이어가 후속 이미지에 쓰이는 경우 Docker가 유지하며 무차별 prune·강제 rmi·volume 삭제는 하지 않았다. 최종 루트 여유약19G/사용률83%, Docker 파일시스템 여유21G. 초기/최종 inventory와 삭제 manifest는 로컬 _workspace/deploy-interview-20261118/에 있다.
- 서버 백업/Compose/감사자료는 /opt/dreamcatch/ai/interview-20261118/. release.tar 1116943360B SHA256=d6417d4b4bbc298e3b618f3e2f67677044bc4ffb110c2bae1ec693f4cb490f2d, 전송 검증 일치. 대용량 전송 중 압축 파일도 로컬에 준비했으나 기존 tar 전송이 먼저 완료되어 배포는 원래 tar로 했다. 서버 백업을 dc_deploy_interview_20261118_test에 복원→166 적용→전체 스키마/데이터 보존 비교→실행기 재실행 no-op 확인. 로컬 업무 데이터를 서버에 복원하지 않았다.
- 운영 구 API stop -t240 후 exited0 확인, 정지 구간 추가 백업 immediate-before.dump 및 감사→166 적용→직후 비교→API/웹 함께 interview-20261118로 기동했다. 기존 업무 테이블 전체값/건수 불변, 세션 원래 컬럼 전체 해시 불변, 새 mode cover/direct_input null 확인. 기존165개 적용 체크섬 보존·166 한 건만 추가. 로컬 소스/실행 API/회사 API 및166개 migration 일치, 복원 참조 dc_release_interview_20261118_ref_test와 서버 전체 스키마 MATCH(11-05의 세 가지 검증된 직렬화 차이만 정규화). API/web healthy, nginx 정상, RAG/LLM/Qdrant/SearxNG/DB도 정상. DeepResume 활성·testapi 주소·학교 코드 유지.
- 로컬/서버 HTML SHA256 admin=b6c0f6cbc413f426913e548d40fbb63ef386990a35c673766c291ad5ecd8369b, v2=7199f51aba6f662c84092f1a85bf3f54b7e781c7c0be4904549e17c2303031af. 복구는 이전 API/웹 consent-20261116과 저장 Compose를 함께 사용하되, mode<>cover 새 기록이 있으면 이전 API는 NULL 스냅샷을 처리하지 못하므로 돌아가지 않고 forward-fix한다. 166 및 새 면접/동의 데이터는 지우지 않는다. 최신5개 보관 원칙에 따라 아주 오래된 문서의 이미지/압축 파일은 더 이상 서버에 없을 수 있다. 서버 실행 유지.
- EgoLite 공간5에서 로컬 실제 학생의 동의 완료 경로로 질문 방식3종 선택, 자소서 없이 경험 textarea 및 기업별 지원정보가 표시됨을 확인했다. 로컬·서버 스크린샷을 촬영하고 열어 확인했다. 서버는 실제 로그인 후 확장된 공통 동의서4개 체크박스와 GET /job-interview-consent 200(25ms/319B), 실패 요청/Runtime 예외 없음. 운영 학생에게 대리 동의하지 않아 동의 이후 실제 결과 화면·자동완성·녹화·Deep 세션/결과 조회는 이번 운영 확인 범위 밖이다. 관련 계약은 위 격리 테스트와 기존0014 로컬 검증 근거이며 실제 완료 영상/결과까지 검증했다고 주장하지 않는다. 임시 인증서 허용 원복·작업 공간 종료 완료.
- Graft 자동갱신 후 구조 그래프 OK. 코드·DB 탐색에 Graft, Postgres 검토 및 브라우저 스킬을 읽고 적용했다. 앱 코드 수정은 하지 않았다. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다.


## 2026-11-16 AI 인터뷰 동의 1회 API/웹/165 서버 배포

- origin/dev c917e03까지의 변경을 깨끗한 git archive로 빌드했다. 학생·동의서 버전별 1회 동의를 dc.job_interview_consent에 저장하며, 이미 동의하면 화면은 장치 확인으로 넘어간다. 새 동의서 버전이면 새 동의가 필요하다. 새 세션에는 근거 동의의 원래 시각·응답을 복사한다. 미커밋 타 작업은 제외했다.
- 165의 기존 승인 기록을 발견하지 못해 Astra 리뷰어가 신규 검토했다. `.ai/handoff-db/0013-job-interview-consent/architecture-review.md` ASTRA_APPROVED, work-order revision1, 승인 commit c917e03a8b299d673682d99b08e26cc4ed67972f, SQL SHA256=a6d78ba7b0186751e28876645f117b3edbaa8e6b12babb0766a23f38a7546978. SQL/앱 원본은 바꾸지 않았으며 DB_SCHEMA.md에164~165 설명을 보완했다. 상세 실제 검증 결과는 같은 폴더 verification.md에 기록했다.
- 격리 DB dc_regression_20261116043627_6fce91_test: 144 passed, 584 deselected, 기존 경고 3개(28.95초). 추가 검증으로 백필 최초 행/동률 순서·불변 트리거·실제 dc_app 최소 권한·두 연결 동시 재동의/최초 시각 보존 및 롤백을 확인했다. TypeScript/Vite 통과(기존 경고 유지). npm run docker:up -- --no-build 완료, 백업 local-before-migrate-20261116043640880.dump. 로컬 실행/회사 API/커밋 원본 app·165개 마이그레이션 일치, dc_release_consent_20261116_ref_test 복원 참조 검증.
- 서버 DB·Compose 백업과 이미지/감사 자료: /opt/dreamcatch/ai/consent-20261116/. release.tar 1102087168B SHA256=89e7e723a4b655ed4fb80d1bf44e0564c8d3ebe29e77f455c148c4720df1004a, 전송 검증 일치. dc_deploy_consent_20261116_test에 서버 백업 복원→165 적용→전체 스키마/백필/기존 데이터 보존→실행기 재실행 no-op 확인. 로컬 데이터를 서버에 복원하지 않았다.
- 운영 구 API를 stop -t 240으로 중지하고 exited 0 확인, 정지 구간에 immediate-before.dump 추가 백업·감사→165 적용→전체 스키마·데이터 비교→새 API/웹 consent-20261116 기동. 구 API가 백필 후 세션을 새로 쓰는 공백을 차단했다. 기존 세션의 동의 버전/정확한 세 응답은 유효, 기존 업무 테이블·세션 전체 값과 건수 불변, 새 동의는 가장 이른 세션의 전체 값 해시와 동일. 기존 적용 164개 checksum 보존, 165 한 건 추가. 앱 권한 SELECT/INSERT=true, UPDATE/DELETE/TRUNCATE=false 확인. API/web healthy, nginx 정상, RAG=ai-jobs-20261029 및 기존 DeepResume 활성 설정 유지.
- 로컬/서버 app·적용165개·전체 스키마 MATCH(11-05의 세 가지 검증된 직렬화 표현만 정규화). HTML SHA256 admin=b6c0f6cbc413f426913e548d40fbb63ef386990a35c673766c291ad5ecd8369b, v2=4200d047f9f14d3ba0acd9e276933b2fb803a5747bdfd59ffc7bd7b426b485d4. 복구는 백업 Compose와 이전 API/웹 deep-20261116을 함께 쓰고 새 동의·세션·165 이력은 보존한다. 구 API 복구 후 다시 배포한다면 그동안 생성된 세션의 누락 동의 보강은 별도 승인 절차가 필요하다. 서버 실행 유지.
- EgoLite 실제 로컬 기존 동의 학생의 consented=true 및 동의 단계 생략→카메라/마이크 준비 화면을 확인했다. 서버는 실제 학생의 GET /job-interviews 200, items 배열/consented=false boolean과 인터뷰 화면을 확인했다. 로컬 조회 단회38ms/329B, 서버17ms·27ms/330B(두 번째는 검증용 명시 조회), 성능 개선 주장은 없다. 확인 구간 HTTP 실패·Runtime 예외 없음. 스크린샷 촬영 후 열람. 운영 동의를 대리 저장하거나 녹화·외부 면접을 시작하지 않았다. 최초 동의 저장·오류 반환·다른 권한·반복 동의 쓰기는 격리 테스트 범위다. ‘다음’ 정확한 이름 선택자의 자동화 실패는 fresh snapshot 후 CSS로 교정했다. 임시 인증서 허용 원복·공간 종료 완료.
- Graft 구조 그래프 OK. HTTP 라우트 호출자는 그래프에 없어 프런트 interviewApi의 실제 요청과 원본으로 대조했다. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다. 기존 첫 로드맵 생성 취소 DELETE 권한 문제는 이번 범위 밖이다.


## 2026-11-16 DeepResume 서버 연동 활성화 — 사용자 설정 승인 반영

- 앞선 배포의 deepEnabled=false 상태를 대체한다. 사용자가 비동기 질문에 ‘현재 로컬 키·테스트 API를 서버에도 사용’이라고 명시적으로 답했다. 승인한 로컬 deploy/secrets/deep_service_key_local을 서버 /opt/dreamcatch/secrets/deep_service_key로 SFTP 복사했으며 값·해시는 출력/커밋하지 않고 전송 일치 여부만 내부 검증했다. 파일 소유자는 API의 실제 UID/GID, 모드는 0600이다.
- 설정 변경 전 Compose는 /opt/dreamcatch/ai/deep-20261116/compose.yaml.before-deep-enable에 보관했다. 서버 Compose에 deep_service_key secret과 DC_DEEP_KEY_FILE, DC_DEEP_API_URL=https://testapi.deepresume.kr, DC_DEEP_SCHOOL_CODE=changwon.ac.kr를 추가했다. Compose config --quiet 통과 후 API만 재생성, API/web healthy. 코드·DB·마이그레이션·다른 서비스는 변경하지 않았다.
- 실제 서버 런타임에서 deepEnabled=true, keyReadable=true와 URL/학교 코드를 확인했다. 서버에서 TLS 검증을 유지한 무인증 GET /external/v1/의 HTTP 404 응답으로 호스트 연결을 확인했으나 이는 키 인증 성공을 뜻하지 않는다. 실제 Deep 계정 로그인·가입·자소서 전송·생성/평가·면접 녹화는 실행하지 않았다. 앞서 노출됐다고 알린 로컬 키를 사용자가 승인해 재사용했으며 키 교체 필요성은 남는다.
- EgoLite 공간 4에서 실제 학생 자소서 홈 및 목록 GET 200(18ms/327B), GET /api/v1/job-resume-evaluations 200, 해당 구간 HTTP 실패·Runtime 예외 없음. 학생의 연결된 자소서가 없어 이 조회는 외부 API를 호출하지 않는다. 처음 자동 확인에서 존재하지 않는 /job-resumes/evaluated를 요청해 404를 받았고 원본 라우트 확인 후 올바른 경로로 교정했다. 앱 오류로 집계하지 않는다. 인증서 임시 허용 원복·공간 종료 완료. 실제 AI 호출과 면접 origin 허용 여부는 추가 실사용 확인 범위다.
- Graft에서 service_key/enabled/client 원본과 구조 그래프 OK를 확인했다. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다. 이 항목에는 비밀 값·학생 개인정보를 기록하지 않는다.


## 2026-11-16 DeepResume 자소서·인터뷰 API/웹/162~164 서버 배포

- origin/dev=bf58212까지 확인. 794055e(자소서 저장·Deep 사본 동기화·AI 작성/평가), b472319(필수 포함 내용 기반 초안), 82504e6(과거 컨설팅), 84a2167(질문 문장·기존 결과 진입), 831090b(자소서/인터뷰 선택·동의·장치 확인·면접 iframe), 4b06e52·bf58212 문서 정리 포함. git archive bf58212의 깨끗한 소스만 빌드했고 미커밋 타 작업은 제외했다. 최종 fetch에서 추가 기능 커밋 없음.
- Astra 162 검토 문서 .ai/handoff-db/0012-job-resume-deep-link/architecture-review.md의 조건부 승인을 읽고 짧은 DB 커넥션·외부 호출 분리·resume_lock·동시 수정 시 동기화 표시 해제 구현을 확인했다. 163·164 승인은 각각 84a2167·831090b 커밋 본문에 명시돼 있고 별도 검토 문서는 발견하지 못했다. 적용된 SQL은 수정하지 않았고 중복 리뷰는 실행하지 않았다.
- 격리 DB dc_regression_20261116030209_5d0698_test에서 143 passed, 584 deselected, 기존 경고 3개(29.72초). Deep 장애·기존 회원 거부·소유권·버전 경합·초안/평가·질문 문장·동의 누락/허용 origin·인터뷰 결과 소유권·종료 멱등성·기존 지원/포트폴리오 회귀 포함. 실제 Deep 서버를 호출하지 않는 가짜 외부 API 테스트다. TypeScript/Vite 통과, 기존 native-config·큰 번들 경고 및 npm 감사 취약점 19개 유지.
- API는 backend/Dockerfile.company 전체 app/migrations + 기존 CentOS 기반 c5-portfolio-20261109, 웹은 기존 growth-colors-20261110 기반에 검증 HTML을 복사했다. runtime requirements/RAG 소스 변경 없음. npm run docker:up -- --no-build 완료, 로컬 백업 local-before-migrate-20261116030430069.dump. 커밋/로컬 실행/회사 API 파일 해시 일치, 마이그레이션 164개 체크섬 일치. 로컬 DB 복원 참조 dc_release_deep_20261116_ref_test 검증.
- 서버 백업·Compose 원본·이미지·감사 자료는 /opt/dreamcatch/ai/deep-20261116/. release.tar 1087241216B SHA256=656bbfffb2390232d27de4e7ababf1db82322063cb3c9b6b07fec92a4a61d3b7, 전송 검증 일치. 서버 백업을 dc_deploy_deep_20261116_test에 복원한 뒤 162~164 적용·전체 스키마 일치·데이터 보존을 검증하고 운영에 적용했다. 로컬 데이터를 서버에 복원하지 않았다.
- 162는 job_resume nullable 연결 컬럼 3개와 CHECK/부분 UNIQUE를 추가한다. 원래 자소서 전체 값 해시는 새 컬럼을 제외하고 동일, 새 연결은 모두 NULL. 163은 JOB_RESUME_CATEGORY 22개 기존 payload에 question만 추가하고 version+1·updated_at 갱신, metadata_revision 정확히 +1. 각 코드의 나머지 값 및 다른 코드 전체 해시는 동일하다. 164는 인터뷰 동의·스냅샷·세션/결과 ID용 빈 테이블, 소유자/날짜 인덱스·세션/결과 UNIQUE·1회 종료 갱신 트리거와 앱 권한을 추가한다. 답변 영상/평가는 저장하지 않는다. 리허설 및 운영 적용 직전/직후 모두 이 변경과 마이그레이션 이력 3건 추가 외 다른 업무 테이블 전체 해시·건수 동일. 화면 검증용 재로그인은 운영 직전 감사 이전에 수행했다.
- 최종 API/web=deep-20261116 healthy, RAG=ai-jobs-20261029 유지, nginx 정상. 로컬/서버 app·164개 적용 마이그레이션·전체 스키마 MATCH(11-05에 명시한 세 가지 직렬화 표현 차이만 정규화). HTML SHA256 admin=b6c0f6cbc413f426913e548d40fbb63ef386990a35c673766c291ad5ecd8369b, v2=bc3ce44fe6b670f24d766b5f98e19facf0606c335ced76eb856ac453e9bd48fe. 복구는 저장된 Compose와 이전 API=c5-portfolio-20261109·웹=growth-colors-20261110을 사용하고 추가된 컬럼·연결·동의/세션 기록·문항과 적용 이력은 보존한다. 서버 실행 상태 유지.
- 서버에는 Deep 서비스 키가 없음을 확인했다. 환경별 비밀 유지 원칙에 따라 로컬 키를 무단 복사하지 않았다. 재사용/테스트 API 사용 여부를 사용자에게 비동기 질문했으나 이 배포 검증 시점까지 답변이 없어 기존 설정으로 코드·DB 배포를 완료했다. 런타임 deepEnabled=false, URL=https://testapi.deepresume.kr, schoolCode=changwon.ac.kr. AI 생성·평가·면접 시작은 키 설정 후에만 동작한다. iframe 실제 시작은 외부 허용 origin 등록 여부도 추가 확인이 필요하다. 로컬 .env.local 점검 출력에서 잘못된 키 이름 추출로 연동 키 값이 포함되는 실수가 있어 사용자에게 알렸다. 비밀을 기록/커밋하지 않았으며 키 교체와 서버용 설정 확인이 필요하다.
- EgoLite 0.6.3.14/가이드 2.2.1, 공간 3에서 로컬과 서버 실제 학생 화면의 자소서/인터뷰 허브·자소서 홈·작성 1단계·인터뷰 준비 화면을 확인했다. 로컬 인터뷰 API job-resumes 14ms/1361B, job-interviews 26ms/312B. 서버 job-resumes 10ms/327B 및 작성 화면 9ms/327B 단회 관측, 모든 외부 AI 호출·가입·문서 저장·평가·녹화·면접 세션 생성은 하지 않았다. 인터뷰 원본 스크린샷(로컬/서버)과 서버 작성 화면을 촬영하고 열어 확인했다. 정상 확인 구간 HTTP 오류·Runtime 예외 없음. 초기에 허브 이동을 a태그로 오인, 작성 1단계에서 textarea를 기다린 자동화 선택자 오류는 원본 snapshot을 확인해 실제 버튼/지원정보 입력으로 교정했다. 앱 오류로 집계하지 않는다. 인증서 임시 허용 원복·작업 공간 종료 완료. 실제 AI/장치 권한/영상/iframe/결과 쓰기는 미검증이며 관련 계약은 위 격리 테스트 범위다.
- Graft 자동 갱신 후 구조 그래프 OK, saved_with_sync 호출자가 create_resume/update_resume임을 확인했다. 앱 코드를 새로 수정하지 않았다. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다. 기존 첫 로드맵 생성 취소 DELETE 권한 문제는 이번 범위 밖이다.


## 2026-11-10 내 성장 대기 항목 축 색상 웹 배포

- origin/dev 39855be까지 확인, f3dd777·c65fe05·39855be의 최종 GrowthHome.css를 깨끗한 git archive 소스로 빌드했다. 로드맵 축 칸과 같은 color-mix(axis-soft 42%, color-bg) 배경, 축 라벨은 축 본색, 항목 제목은 foreground 색이다. 미커밋 타 작업은 제외했다. API·DB·마이그레이션 변경은 없다.
- TypeScript/Vite 빌드 통과(기존 native-config·큰 번들 경고 유지), 저영향 CSS 변경으로 별도 회귀 테스트는 미실행이다. 꺼진 Docker Desktop을 기동하고 npm run docker:up -- --no-build로 로컬 반영, 백업 local-before-migrate-20261110003023855.dump. 커밋 API·161개 마이그레이션 체크섬과 로컬 감사 일치.
- 웹만 growth-colors-20261110으로 배포했다. API=c5-portfolio-20261109, RAG=ai-jobs-20261029, 적용 마이그레이션 161개 유지. 백업·Compose 원본·감사 자료는 /opt/dreamcatch/ai/growth-colors-20261110/. web.tar 863651328B SHA256=621f52a5436df964dc0ee04e9dbb3e81eb6a19ca539003c93a38ab83f322f741, 전송 검증 완료. 배포용 SQL 쓰기·운영 마이그레이션·로컬 데이터 복원은 하지 않았다. 화면 검증용 로그인 세션 변경은 아래에 별도로 기록한다.
- API·웹 healthy, nginx 정상. 로컬/서버 API·마이그레이션·전체 스키마 MATCH(11-05에 근거를 남긴 직렬화 차이만 정규화). 최초 전체 데이터 동일 검사는 실패했으며 조사 결과 dc.student_login_session만 3→1건으로 변경됐다. 같은 구간 확인용 실제 학생 재로그인이 있었고, 기존 student_login.login은 이전 쿠키 세션·만료 세션 삭제 후 신규 세션을 만든다. 세션의 개별 원문이나 토큰은 출력하지 않았으며 각 삭제의 원인을 개별 확정하지 않는다. 세션 이외 모든 테이블 건수·전체 값 해시는 동일하다. 감사는 세션만 별도 보고하고 다른 변경은 계속 차단하도록 했다. HTML SHA256 admin=b6c0f6cbc413f426913e548d40fbb63ef386990a35c673766c291ad5ecd8369b, v2=00b07c1fed63b7139c026f09f7a798e311cf7a3040e4bf35e208bf7003cd9f32. 복구는 저장된 Compose와 이전 웹 growth-20261109, 서버 실행 유지.
- EgoLite 공간 2에서 실제 학생 로그인 후 로컬·서버 내 성장 화면의 DOM 및 세 축 배경/라벨/제목 계산 색상을 확인했다. 로컬·서버 스크린샷을 촬영해 확인했으며 서버는 카드 위치까지 스크롤했다. 확인 구간 HTTP 실패·Runtime 예외는 없다. 업무 기록 쓰기는 하지 않았다. API 응답 시간은 단회 관측으로 성능 개선을 주장하지 않는다.
- Graft MCP는 현재 노출되지 않아 프로젝트 CLI로 조회, 구조 그래프 OK. 최초 Docker 미기동으로 실패했으나 Docker 기동 후 정상 조회했다. GrowthHome의 인덱스 호출자는 없었고 앱 코드 수정은 하지 않았다. EgoLite 임시 인증서 허용 원복 및 작업 공간 종료 완료. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다.


## 2026-11-09 내 성장·포트폴리오 UI 서버 배포

- origin/dev ddb5d56까지 확인, 916fef4(내 성장 활동 기록·대기 항목 스크롤), 8d42b4d(기술역량 표기), ddb5d56(활동 카드 높이·축별 색상)를 git archive의 깨끗한 소스로 빌드했다. 미커밋 타 작업은 제외했다. 새 API·SQL·마이그레이션은 없다.
- TypeScript/Vite 빌드 통과(기존 native-config·큰 번들 경고 유지). 저영향 UI 변경으로 별도 회귀 테스트는 실행하지 않았다. npm run docker:up -- --no-build 완료, 로컬 백업 local-before-migrate-20261109075229194.dump. API 소스·161개 마이그레이션 체크섬이 커밋 원본과 일치한다.
- 웹만 growth-20261109로 교체했다. API=c5-portfolio-20261109, RAG=ai-jobs-20261029 유지. 서버 백업·Compose 원본·감사 자료는 /opt/dreamcatch/ai/growth-20261109/. web.tar 849244672B, SHA256=73376ff4e4b157c69d6e5d808b1542d889885d10f27fc44eedd17fd28159ff63, 전송 체크섬 일치. 운영 DB 마이그레이션·쓰기나 로컬 데이터 복원은 하지 않았다.
- 서버 API·웹 healthy, nginx 정상. release_parity.py 기반 감사로 로컬/서버 API·161개 적용 마이그레이션·전체 스키마 MATCH(아래 11-05에 근거를 남긴 세 가지 직렬화 차이만 정규화). 배포 전후 모든 업무 테이블 건수·전체 값 해시 동일. 로컬/서버 HTML SHA256: admin=b6c0f6cbc413f426913e548d40fbb63ef386990a35c673766c291ad5ecd8369b, v2=5ee1c919610e83cc8ba08a0b3cb77fdfd49851f07369e003b7b82983da20745b. 복구는 저장된 Compose와 이전 웹 c5-portfolio-20261109 사용. 서버 실행 상태 유지.
- EgoLite 작업 공간 7에서 로컬 내 성장 DOM·370px 스크롤 한도, 서버 실제 학생 화면을 확인했다. 배포 전 활동 기록 3건/높이 제한 없음 → 배포 후 5건/370px, 대기 목록 370px, IAP 민트·CORE 파랑·GROWTH 보라, ‘보유 기술역량’ 표기를 확인했다. 서버의 확인 구간 HTTP 실패·Runtime 예외 없음. 배포 후 activity-log GET 39ms/13ms 두 번 호출이 관측됐으며 중복 호출을 수정하거나 성능 향상을 주장하지 않는다. 로컬 계정은 활동 0건으로 5건 표시는 서버의 기존 기록으로 확인했다. 쓰기 동작은 하지 않았다.
- 스크린샷은 EgoLite 창 최소화로 실패했고 Browser.getWindowForTarget 복원 시도도 No web contents여서 픽셀 검증은 미수행이다. 브라우저 재호출 시 인증서 허용이 유지되지 않아 첫 서버 재로딩은 NET::ERR_CERT_AUTHORITY_INVALID였고, 임시 허용 후 같은 URL로 재진입해 위 결과를 확인했다. 임시 인증서 허용 원복 및 작업 공간 종료 완료.
- Graft 자동 갱신 후 구조 그래프 OK. ActivityTimeline 호출자를 Graft로 조회했으나 인덱스에 들어오지 않아 원본 검색으로 내 성장(collapsed=5)·라운지(기본 3)를 확인했다. 앱 코드는 수정하지 않았다. Atlas 도구가 없어 공유기억 조회·저장은 미수행이다. 기존 첫 로드맵 생성 취소 DELETE 권한 문제는 이번 범위 밖이다.


## 2026-11-09 C-5 선별·대표 포트폴리오 API/웹/160~161 서버 배포

- 원격 dev=2b8355d까지 확인했다. 기능 커밋 4fbd412·6196f0b(포트폴리오 개편), f4d68ef(C-5 PHQ-9/GAD-7 자체 응시·자동 심리 연계), 3e778c9(대표 포트폴리오·기록 읽기 전용·색상), 321cc1e(패널 상단 띠 제거)를 포함한다. 4021325·2b8355d의 지침/스킬 변경도 커밋 이력에 포함되지만 런타임 스킬 설치는 수행하지 않았다. git archive 2b8355d의 깨끗한 소스로 빌드해 미커밋 타 작업을 제외했고 마지막 fetch에도 새 커밋은 없었다.
- 160의 Astra 승인은 f4d68ef 커밋 본문에 명시돼 있다(별도 설계 리뷰 문서는 이번 조회에서 발견하지 못함). 161은 `.ai/handoff-db/0011-portfolio-representative/architecture-review.md`의 ASTRA_APPROVED revision 2와 work-order 구현·검증 기록을 확인했다. 중복 리뷰·적용된 SQL 수정은 하지 않았다. 160은 기존 진단 회차/결과를 재사용하고 척도·문항·심리 자동연계·불변 이벤트 테이블 4개와 코드/요인 2개씩을 추가한다. 161은 대표 플래그 기본 false, 논리삭제와의 CHECK, 학생당 한 대표 부분 UNIQUE, 이력 action 확장을 추가한다. 기존 응답/진단/상담/지원/파일은 보존한다.
- 격리 DB dc_regression_20261109024818_90ab54_test에서 C-5·심리 연계·포트폴리오·채용 관련 139 passed, 569 deselected, 기존 경고 3개. C-5 문항/권한/정확한 경계값/저득점 재진단 권유/고득점 전 심리상담사 연계·접수·완료·이벤트 불변 및 대표 지정/권한/파일 범위를 포함한다. 전체 회귀 통과를 의미하지 않으며 기존 알려진 다른 테스트 실패를 수정하지 않았다. TypeScript/Vite 빌드 통과, 기존 native-config·큰 번들 경고 유지.
- npm run docker:up -- --no-build 완료, 로컬 백업 local-before-migrate-20261109025028761.dump. 로컬 실행 API·깨끗한 소스·회사 API 해시와 161개 마이그레이션 체크섬 일치. dc_release_c5_portfolio_20261109_ref_test 복원 참조 검증. 회사 API는 backend/Dockerfile.company 전체 소스/마이그레이션, 웹은 기존 CentOS 호환 이미지 위에 검증된 HTML을 복사했다. API/web=c5-portfolio-20261109, RAG=ai-jobs-20261029 유지.
- 서버 백업·Compose 원본·이미지·감사 자료는 /opt/dreamcatch/ai/c5-portfolio-20261109/. release.tar 1043559424B, SHA256=ece3011a5597d0391500b641f35bd4f07268cde76a6f71b247bb79b9445febb3, 전송 체크섬 일치. 서버 백업을 dc_deploy_c5_portfolio_20261109_test에 복원해 160·161 적용·전체 스키마 MATCH 후 운영에 적용했다. 로컬 데이터를 운영에 복원하지 않았다.
- 리허설 및 운영 직전/직후: 원래 포트폴리오 값은 새 플래그 제외 전체 해시 동일·새 플래그 모두 false, 기존 코드/요인 값 전체 해시 동일 및 각 2행 추가, metadata_revision 정확히 +1, 척도 2개·문항 16개, 새 연계·이벤트 0행, 그 외 모든 업무 테이블 건수·해시 동일. 기존 159개 적용 체크섬은 그대로이며 이력 2건만 추가됐다. 정상 사용자 활동에 따른 이후 변화는 별도다.
- 최종 API/web healthy, nginx 정상. 코드·161개 마이그레이션·전체 스키마 MATCH(11-05에 규명한 세 가지 직렬화 표현 차이만 동일하게 정규화). 로컬/서버 HTML SHA256: admin=4d536bd39e5f28a09bb291676f6770fea271c0a24f0872e5e6da3edf036f3cc8, v2=5e8c15c99eb13cd490f0c66e9c421127358e168270ecacd476551220ccde6393. 복구는 백업 Compose와 이전 API/web portfolio-20261106로 하되 새 응답·심리 연계·대표 설정·이력·파일과 적용된 마이그레이션은 보존한다. 서버 실행 상태 유지.
- EgoLite 로컬 포트폴리오 개편 화면/대표 버튼 및 C-5 진입, 서버 실제 학생 로그인 후 새 대표 탭의 빈 상태·새로 만들기와 C-5 조회를 확인했다. 로컬/서버 스크린샷을 촬영하고 열어 확인했다. 운영 생성·대표 지정·진단 제출·심리 알림 발송·접수/완료 변경은 하지 않았다. 이런 쓰기 동작은 위 격리 테스트 범위이며 실제 운영 문항 제출·교직원 심리 연계 화면·대표 문서/PDF는 이번 브라우저 검증 범위 밖이다.
- 서버 같은 포트폴리오 진입의 기존 projection은 배포 전 76ms/12ms, 후 135ms/9ms, 각 647B로 두 번 호출됐다. 로컬도 102ms/48ms 두 번이며 기존 중복 호출을 이번에 고치지 않았다. C-5 조회는 로컬 81ms/2807B, 서버 74ms/1384B 단회 관측으로 환경/캐시가 달라 성능 개선율을 뜻하지 않는다. 정상 확인 구간 HTTP 오류·실패 요청·Runtime 예외 없음. 브라우저 대기 선택자가 중복 문구를 잡은 두 자동화 오류는 구체적 역할 선택자로 재확인했으며 앱 오류로 집계하지 않았다. 인증서 임시 허용 원복·브라우저 공간 종료 완료.
- Graft 자동 갱신 후 구조 그래프 OK, scales의 form/submit 공유와 loadRepresentativePortfolio의 학생/관리자 공용 호출 관계 확인. 새 앱 코드는 수정하지 않았다. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다. 기존 첫 로드맵 생성 취소 DELETE 권한 누락은 범위 밖으로 유지된다.

## 2026-11-06 비교과 관리·회사 제출용 포트폴리오 API/웹/158~159 서버 배포

- 원격 dev의 c19a195(비교과 관리 필터·학생 명단 엑셀), d4e1f61·7b4bc4f(설계/리뷰 지침), 55e2265(회사 제출용 포트폴리오)를 확인했다. git archive 55e2265의 깨끗한 소스로 빌드했고 미커밋 타 작업은 제외했다. 최종 fetch에도 새 기능 커밋은 없었다. API/web=portfolio-20261106, RAG=ai-jobs-20261029 유지. 서버 실행 상태 유지.
- 사용자가 클로드 세션에서 Astra 리뷰를 마쳤다고 알려 중복 실행하지 않았다. `.ai/handoff-db/0010-program-manage-filters/work-order.md`의 필수 교정·팀장 검증 마감 허용 및 반영 기록, `0009-student-portfolio/architecture-review.md`의 ASTRA_APPROVED revision 3와 implementation.md의 팀장 검수를 확인했다. 158은 다른 세션에서 승인 전 로컬 적용 및 주석 체크섬 갱신을 했다고 기록돼 있다. 이번 배포에서는 적용 파일을 변경하지 않고 원격 커밋 체크섬과 서버의 기존 157개 이력 보존을 검증했다.
- 158은 program.certificate_issued 기본 true와 학사 상세 뷰의 mobile/email을 추가한다. 목록에 연락처를 추가하지 않고 권한 있는 비교과 명단 엑셀에서 사용한다. 159는 포트폴리오 4개 테이블, 불변 제출본·파일 참조·이력 트리거, 파일 owner/slot CHECK 확장, 복합 FK와 인덱스 및 dc_app 권한을 추가한다. 실제 DDL과 API/웹 전체 소스를 회사 이미지에 포함했다.
- 격리 DB dc_regression_20261106062325_661ef0_test에서 관련 테스트 153 passed, 1 failed, 543 deselected, 기존 경고 3개. 실패는 test_growth.py::test_portfolio_projection_has_no_shared_sample_data의 샘플 이메일 기대값과 NULL 응답 차이다. 이전 배포 커밋 5fe57f7을 별도 깨끗한 소스·격리 DB dc_regression_20261106062627_e6c410_test에서 실행해 같은 실패를 재현했다(1 failed, 615 deselected). 이번 배포에서 이 기존 실패를 수정하거나 전체 통과로 보고하지 않는다. TypeScript/Vite 빌드 통과, 기존 native-config·큰 번들 경고 유지.
- npm run docker:up -- --no-build 완료, 백업 local-before-migrate-20261106062908387.dump. 실제 로컬 API·커밋 소스·회사 API 파일 해시 및 159개 마이그레이션 체크섬 일치. 로컬 DB 복원 참조 dc_release_portfolio_20261106_ref_test도 검증했다. 로컬 업무 데이터를 서버에 덮어쓰지 않았다.
- 서버 백업·Compose 원본·이미지·감사 자료: /opt/dreamcatch/ai/portfolio-20261106/. release.tar 1028734464B, SHA256=f1298ab8ae68d2c5d69a70b05f6736d30bd47aaeabaddd2fdd681c293977e4c2, 전송 체크섬 일치. 서버 백업을 dc_deploy_portfolio_20261106_test에 복원해 158·159 적용 및 전체 스키마 일치 확인 후 운영에 적용했다. 리허설과 운영 직전·직후 감사에서 기존 program 값은 새 기본 컬럼 제외 전체 해시 불변·새 값 모두 true, 나머지 기존 업무 테이블 해시 불변, 새 4개 테이블은 빈 상태, 마이그레이션 이력은 기존 체크섬 보존 및 2개 추가만 확인했다. 이후 정상 사용자 활동은 별도다.
- 최종 API/web healthy, nginx 정상, 코드·159개 마이그레이션·전체 스키마 MATCH. 스키마 비교는 바로 아래 11-05 기록의 세 가지 검증된 직렬화 표현 차이만 동일하게 정규화했고 다른 정의는 생략하지 않았다. 로컬/서버 HTML SHA256: admin=10c092ba2c290d19dbb156502fdc8bb8ac49878c3d53215a0c2d6d475f41f150, v2=4ac67c15f5a6d676d6af5a9f798c3d1f08048f5b3601a4b36119d1e1e7fca6e9.
- 복구는 백업 Compose와 이전 API/web job-recommender-20261105로 한다. nullable/additive 구조와 새로 생긴 포트폴리오·제출본·첨부·이력은 보존하고 적용된 158·159를 삭제/수정하지 않는다. 새 제출본을 만든 뒤 구조 축소나 이전 앱의 지원 정책 복귀에는 별도 검토가 필요하다.
- EgoLite 로컬의 세션 만료 401은 재로그인 후 해소됐고, 비교과 관리 필터·그룹 등록 표시 및 미발급 검색 시 0행을 확인했다. 해당 정상 조회 구간 API 모두 200, Runtime 예외 없음. /programs 단일 관측 441ms·전송 약 1.12MB이며 성능 개선율이나 부하 측정은 아니다. 기존 1280px 관리자 최소 너비로 작은 뷰포트에서는 가로 스크롤이 발생해 검색 동작은 1440px CDP 뷰포트로 확인했다. 유효 명단 엑셀 다운로드·운영 포트폴리오 작성/지원 제출은 수행하지 않았다.
- 서버 실제 학생 로그인 후 포트폴리오 versions 탭의 회사 제출용 목록·새로 만들기 표시를 확인했다. 이 구간 목록 API 40ms/323B, 기존 portfolio projection 46ms/647B 단일 관측, HTTP 오류·네트워크 실패·Runtime 예외 없음. 생성/수정/지원 제출은 누르지 않았다. 서버 스크린샷은 창 최소화로 실패하여 snapshot·DOM·네트워크까지만 검증했다. 로컬 스크린샷은 촬영하고 열어 확인했다. 인증서 임시 허용 원복 및 작업 공간 종료 완료. EgoLite 업데이트 알림이 있었으나 설치는 변경하지 않았다.
- Graft 구조 자동 갱신 및 current_attempt의 목록·상세·지원·내 지원·전환 호출 관계를 확인했다. 기존 메타데이터/홈 부팅 중복 조회와 첫 로드맵 생성 취소 DELETE 권한 누락은 이번에 수정하지 않았다. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다.

## 2026-11-05 채용 메뉴 정리·추천 선생님 API/웹/156~157 서버 배포

- 요청 시작 시 원격 최신 d61e8b8(중복 채용 관리/등록 메뉴 및 교내 목록 안내문 제거)을 먼저 배포했다. 진행 중 다른 세션의 484ee8f(채용 지원 회차별 추천 선생님 선택·서버 검증·이름 스냅샷)가 커밋·푸시되어 추가 배포했다. 각 git archive의 깨끗한 소스를 사용했다. 157은 미커밋 상태에서는 제외했고 커밋 확인 후에만 포함했다. 마지막 fetch의 최신 기능 커밋은 484ee8f였다. 최종 API/web=job-recommender-20261105, RAG=ai-jobs-20261029 유지, 마이그레이션 157 적용 완료다.
- 156은 dc.menu의 jobs.1/jobs.2만 비활성화하고 각 version +1, 트리거로 metadata_revision +1이 발생한다. 기존 등록·수정 경로와 메뉴 권한 행은 보존했다. 서버 백업 복원본 및 운영 적용 직전·직후에 두 메뉴의 다른 모든 값과 다른 메뉴·업무 테이블 해시 불변을 확인했다. 운영의 물리 스키마 해시도 156 전후 동일했다.
- 157은 dc.job_application_attempt에 nullable recommender_uid/snap_recommender_name, staff FK, 두 값의 NULL 동시성 CHECK 및 부분 인덱스 job_attempt_by_recommender를 추가한다. 기존 지원 회차의 두 새 값은 모두 NULL이고, 새 컬럼을 제외한 기존 값의 전체 건수·해시가 일치한다. 전체 152개 테이블 중 마이그레이션 이력과 해당 회차 테이블 외에는 모든 해시가 동일했다. 전체 스키마 정의에서도 이 두 컬럼·FK/CHECK·인덱스를 제외한 다른 변경이 없음을 검증했다. 추천 대상은 진로취업상담사이며 목록은 기존 counselor-profiles를 재사용한다. 재지원 시 추천 선택은 회차별로 보존한다. 추천별 통계 화면은 이번 커밋 범위에 없다.
- 첫 단계의 격리 DB dc_regression_20261105050812_764bb2_test에서 관리/권한 테스트 9개 통과. 추가 단계의 dc_regression_20261105052323_2710ac_test에서 채용/관리/권한 테스트 51개 통과, 565개 제외, 기존 경고 3개. 추천 생략·career 저장/응답·다른 역할/미존재 alias 거절·취소 후 재지원 회차 보존을 포함한다. 두 단계 모두 TypeScript/Vite 빌드를 통과했고 기존 native-config·큰 번들 경고는 유지했다. 사용자의 명시적 요청으로 EgoLite 화면·브라우저 네트워크 검증과 실제 운영 지원 제출은 수행하지 않았다.
- npm run docker:up -- --no-build를 두 단계 모두 완료했다. 로컬 백업은 local-before-migrate-20261105051100541.dump 및 local-before-migrate-20261105052602314.dump다. 첫 단계 도중 다른 세션이 로컬 DB에 157을 먼저 적용해 156과의 엄격한 이력 대조가 중단됐고, 되돌리지 않고 156 격리 DB/복원 참조 dc_release_job_menus_20261105_ref_test를 사용했다. 추가 단계에서는 실제 로컬 DB와 실행 로컬 API·커밋 소스·회사 이미지의 Python 71개 파일 및 157개 마이그레이션 체크섬이 일치했다. dc_release_job_recommender_20261105_ref_test 복원 참조도 검증했다. 로컬 업무 데이터를 서버에 복원하지 않았다.
- 첫 서버 복원 리허설에서 원시 schema_hash 차이가 검출돼 운영 적용을 보류하고 전체 정의를 조사했다. 차이는 counsel_request의 삭제 컬럼 자리로 인한 ordinal_position 공백(복원 시 압축), academic_student_details 뷰의 동일 배열 타입 변환 표현, clear_confirmed_generation_undo 함수 본문의 CRLF/LF뿐이었다. 컬럼의 상대 순서·이름·타입·기본값·권한 등은 모두 보존한 채 이 세 표현 차이만 정규화해 전체 스키마를 대조했다. 프로젝트 release_parity.py·운영 DB 정의는 이 때문에 수정하지 않았다. 관련 read-only 감사·정규화 스크립트와 전체 정의 근거는 아래 배포 자료에 있다. 향후 새 격리 DB·백업 복원본 비교에서도 원시 해시의 이 표현 차이에 유의한다.
- 서버 DB·Compose 백업/감사 자료는 /opt/dreamcatch/ai/job-menus-20261105/ 및 /opt/dreamcatch/ai/job-recommender-20261105/다. 서버 별도 복원 DB dc_deploy_job_menus_20261105_test 및 dc_deploy_job_recommender_20261105_test에서 해당 마이그레이션을 먼저 적용하고 코드·마이그레이션·전체 스키마 및 위 예상 데이터 변경만 발생함을 확인했다. 이미지 전송 체크섬 일치: 첫 release.tar 998012928B / SHA256=43bb96f94ced80f5591e6cdfa30d6d80fde29ef0bf2a5af060e1b45b6cb01996, 추가 release.tar 1013342720B / SHA256=a64beece08251099d6552afe44a7cc2992c71d820142d5a9b3b4577d4eb56727.
- 최종 API/web healthy, nginx 정상, 코드·157개 마이그레이션·전체 스키마(위 표현 차이 정규화) MATCH. 로컬/서버 HTML SHA256 일치: admin=c4886dfe19655e1cf37a5618206411cf2c850e633dd436910bab66d79199df74, v2=c4b0b03195d48a3edaa621c630bb1c59d8fc3200bcd29ee56fc0f3150503b8bd. 서버는 실행 상태다. 157의 복구는 Compose 백업 및 이전 API/web job-menus-20261105로 하되 nullable 컬럼·새로 생성된 업무 기록은 보존한다. 156의 메뉴를 되살려야 한다면 새 순방향 마이그레이션으로 재활성화하고 navConfig를 복구한다. 적용된 마이그레이션은 삭제·수정하지 않는다.
- Graft로 JobList/JobView 및 current_attempt의 목록·상세·지원·상태 전환 호출 관계를 확인했다. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다. 기존 metadata 중복 호출 및 첫 로드맵 생성 취소의 dc_app DELETE 권한 누락은 이번 배포에서 수정하지 않았다.

## 2026-11-05 실제 DOCX·HWP 이력서 업로드 API/웹 배포

- 원격 dev의 새 기능 커밋 c38dee6 한 건을 배포했다. 정상 DOCX의 OOXML 관계 URL에 포함된 package 문자열을 내장 객체로 오인하던 검사를 관계 타입 마지막 조각 기준으로 수정하고, HWP의 기본 빈 스크립트 틀과 문서 내부 BMP/EMF/WMF를 허용한다. 실행 스크립트·매크로·내장 객체 거절은 유지한다. 학생 채용 지원 모달에 파일당 10MB 이하 안내를 추가한다. git archive c38dee6의 깨끗한 소스로 빌드했으며 미커밋 타 작업은 제외했다. 마지막 fetch에서도 추가 기능 커밋은 없었다.
- 격리 DB dc_regression_20261105043522_c9785a_test의 content_security 테스트 29개 통과, 586개 제외, 기존 경고 3개. 정상 OOXML 관계, 빈 HWP 스크립트, 실행 코드·손상 스트림 거절과 기존 파일 업로드 API 경계 검사를 포함한다. TypeScript/Vite 빌드 통과. 기존 native-config·큰 번들 경고는 유지된다. API는 backend/Dockerfile.company의 기존 CentOS 호환 API 기반, 웹은 기존 list-tables-20261105 기반에 새 HTML을 복사했다. API/web=uploads-20261105, RAG=ai-jobs-20261029 유지. 신규 마이그레이션 없이 155 유지.
- npm run docker:up -- --no-build로 로컬 Docker 반영·백업 local-before-migrate-20261105043810610.dump·전체 healthy를 확인했다. 커밋 소스·실행 로컬 API·회사 이미지의 Python 71개 파일 해시와 마이그레이션 체크섬이 일치한다. 로컬 복원 참조 DB dc_release_uploads_20261105_ref_test 및 서버 복원 DB dc_deploy_uploads_20261105_test에서 코드·155개 마이그레이션·DB 구조 MATCH를 확인했다.
- 서버 DB·Compose 백업 및 감사/이미지 자료: /opt/dreamcatch/ai/uploads-20261105/. release.tar 983205888B, SHA256=881760a98249059cc0a71037e145c6cbd1b904a0867be7386aa55016e64e8565, 전송 체크섬 일치. 서버 백업을 서버 별도 테스트 DB에 복원한 리허설과 운영 적용 직전·직후 감사에서 전체 152개 테이블 건수·해시 불변을 확인했다. 누락 마이그레이션 없음으로 종료했으며 로컬 업무 데이터를 운영에 복원하지 않았다.
- 최종 API/web healthy, nginx 정상, 코드·마이그레이션·스키마 MATCH. 로컬/서버 HTML SHA256 일치: admin=60973d49ef21dae70bfe9be78f1209f7bddf18e2e2fbe47b4f52d5014f4e67ca, v2=92810c86c1936074e24c33b02d0afd357005a86b8b4d68a31559c8cdf77d4306. 복구는 Compose 백업 및 이전 API roster-rates-20261104·웹 list-tables-20261105로 한다. 업무 데이터를 보존하며 서버는 실행 상태다.
- EgoLite로 배포 전 서버 및 배포 후 로컬/서버 학생 채용 목록·상세 조회를 확인했다. 확인한 공고는 모두 마감 상태여서 지원 버튼이 비활성이고, 운영 공고 기간 변경·지원 제출·이력서 업로드는 수행하지 않았다. 새 모달 안내의 실제 펼침 및 유효 파일 업로드는 브라우저에서 미검증이며 파일 판정과 업로드 경계는 위 격리 테스트 범위다. 로컬 상세 확인 구간 HTTP 실패/네트워크 실패/Runtime 예외 0, 서버 배포 후 상세도 동일하다. 서버 jobs 헤더 수신 44.742ms는 단회 관측이며 성능 개선 주장은 없다.
- 브라우저 창 최소화로 screenshot 촬영이 거절됐고 창 복원 CDP도 No web contents 오류로 실패하여 시각 검증은 미수행이다. snapshot·DOM·네트워크 검증만 수행했으며 임시 인증서 허용을 원복하고 작업 공간을 종료했다. Graft 자동 갱신 후 구조 그래프 동기화 OK, validate_content 공통 저장 경로와 JobApplyModal의 JobDetail 사용 관계 확인. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다. 기존 metadata 중복 요청과 첫 로드맵 생성 취소의 dc_app DELETE 권한 누락은 범위 밖으로 미해결이다.

## 2026-11-05 공통 목록 표·학생 대상 필터 웹 배포

- 원격 dev의 15681e4(학생 비교과 대상 태그 필터), 88e079a(ATTENDED 참여인원 포함 및 상태 카드 너비), b091088(교수 홈 기준 공통 목록 표 디자인·긴 글 왼쪽 정렬) 3건을 배포했다. git archive b091088의 깨끗한 소스를 사용하고 미커밋 타 작업을 제외했다. 마지막 fetch에서도 추가 기능 커밋은 없었다. 웹=list-tables-20261105, API=roster-rates-20261104 및 RAG=ai-jobs-20261029 유지. API 재시작·운영 마이그레이션 실행·업무 데이터 변경은 수행하지 않았다.
- 참여율 Node 테스트 5건 및 TypeScript/Vite 프로덕션 빌드 통과. 기존 native-config·큰 번들 경고 유지. 서버의 기존 호환 웹 기반에 새 HTML을 복사했다. npm run docker:up -- --no-build로 로컬 백업 local-before-migrate-20261105003756967.dump·마이그레이션 155·전체 healthy 확인. 커밋 API 71개 파일·마이그레이션 체크섬이 로컬 감사와 같고 서버 배포 전후 release_parity.py의 코드·155개 마이그레이션·스키마 MATCH를 확인했다. 웹 전용 배포라 별도 DB 복원 리허설과 API 회귀 테스트는 실행하지 않았다.
- 서버 DB·Compose 백업·이미지·감사 자료: /opt/dreamcatch/ai/list-tables-20261105/. pg_dump 백업 목록 검증 완료. web.tar 762853888B, SHA256=ce7a99e17558f9a07dc1c5c01e244eab8935c4addb9d7125d5f1a792482e2a5a, 전송 체크섬 일치. 최종 API/web healthy, nginx 정상. 로컬/서버 HTML SHA256 일치: admin=60973d49ef21dae70bfe9be78f1209f7bddf18e2e2fbe47b4f52d5014f4e67ca, v2=d353298ae0aab6ae080cca7220bcde7f45d0f83b7e7aaadb4949879ee7facf91. 복구는 Compose 백업과 이전 웹 roster-rates-20261104를 사용한다. 서버는 실행 상태다.
- EgoLite 로컬 교수 홈의 표 4개, 헤더 14px/600/상단선 2px/패딩 16px 12px 확인. 로컬 비교과 선발자 격자 헤더·참여율/이수율 카드, 학생 대상 태그 클릭(재학생 4건·졸업생 0건), 학생 내 프로그램의 공통 표 적용을 확인했다. 교수 홈·학생 필터·서버 선발자 화면 스크린샷을 촬영하고 열어 확인했다. 학생 내 프로그램 확인 구간 HTTP 실패/Runtime 예외 0.
- 1179px 브라우저에서 관리자 화면의 가로 스크롤을 확인했다. 이전 커밋에도 있는 admin-layout 최소 너비 1280px 때문이며 이번 변경에서 수정하지 않았다. 1440px로 측정한 로컬 교수 홈·선발자 및 서버 선발자·상담일지의 페이지 가로 넘침은 없다. 넓은 명단은 기존 내부 스크롤을 사용한다. 전체 변경 63개 파일에 연결된 모든 화면을 각각 검증한 것은 아니다.
- 서버 선발자 화면에서 공통 격자 헤더 및 참여율 50%·이수율 100%를 확인했고 상담일지에서 헤더 14px·긴 글 왼쪽 정렬 칸 10개를 확인했다. 상담일지는 table이 아닌 격자이므로 최초 table 선택자 대기를 수정해 확인했다. 마지막 상담일지 조회 구간 HTTP 모두 200, Runtime 예외 0. counsel-records 헤더 수신 87ms는 단회 관측이며 성능 개선 주장은 없다. 인증서 임시 허용 원복 및 브라우저 작업 종료 완료. 서버 학생 로그인 후 필터는 별도로 검증하지 않았으며 동일 빌드의 로컬 실제 학생 화면으로 확인했다.
- Graft 자동 갱신 후 구조 그래프 동기화 OK, programRates의 ProgramDetail 호출 관계 확인. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다. 기존 metadata 중복 호출과 첫 로드맵 생성 취소의 dc_app DELETE 권한 누락은 범위 밖으로 미해결이다.

## 2026-11-04 비교과 명단 등록·참여율 API/웹 배포

- 원격 dev의 c3d9d58·1e37c50(카드 태그 색·세로 배치), 55a044e(신청/선발 명단 엑셀 등록·다운로드·첨부 ZIP), 1f7b40b(선발자 참여율·이수율 카드) 4개 커밋을 배포했다. git archive 1f7b40b의 깨끗한 소스를 사용하고 미커밋 타 작업은 제외했다. 마지막 fetch에서도 추가 기능 커밋은 없었다. API/web=roster-rates-20261104, RAG=ai-jobs-20261029 유지. 신규 마이그레이션 없이 155 유지.
- 격리 DB dc_regression_20261104071519_21e3d4_test의 블랙리스트·신청경로·다회차·선착순·엑셀 명단/ZIP 관련 50개 통과, 555개 제외, 경고 3개. 권한, 차수, 정원, 오류 시 전체 롤백, 중복 건너뛰기, 선착순 자동 선발을 포함한다. 참여율·이수율 Node 테스트 4개 통과. TypeScript/Vite 빌드 통과, 기존 native-config/큰 번들 경고 유지. API는 backend/Dockerfile.company, 웹은 기존 CentOS 기반에 새 HTML을 복사했다.
- npm run docker:up -- --no-build로 로컬 DB 백업 local-before-migrate-20261104071840661.dump·155 확인·전체 healthy 완료. 커밋 소스·실행 로컬 API·회사 이미지의 Python 71개 파일 해시 일치. 로컬 복원 참조 DB dc_release_roster_rates_20261104_ref_test 및 서버 복원 DB dc_deploy_roster_rates_20261104_test에서 구조 일치를 확인했다.
- 서버 DB·Compose 백업 및 감사/이미지 자료는 /opt/dreamcatch/ai/roster-rates-20261104/에 있다. release.tar 954031616B, SHA256=68a9cf75596178ce7560b95d8508941185098c6d790ebb913e6494e959729890. 전송 체크섬 일치. 서버 백업을 서버의 별도 DB에 복원해 새 API·155개 마이그레이션·스키마 MATCH와 전체 152개 테이블 건수/해시 불변을 확인했다. 운영 적용 직전·직후에도 152개 테이블 데이터 불변. 마이그레이션 실행은 누락 없음으로 종료했으며 로컬 업무 데이터를 서버에 복원하지 않았다.
- 최종 API/web healthy, nginx 정상, 코드·마이그레이션·DB 구조 MATCH. 로컬/서버 HTML SHA256 동일: admin=cebdc5b2b48721ba60a299b220dfdbc7f2c020f4eb701c823dec5a32e860f3d0, v2=e6f1052481fb346a580b5248c0998651248786c5ec18e89dc69e88d1cc800052. 복구는 백업 Compose 및 이전 API program-blacklist-20261104·웹 program-browser-20261104로 하며 생성된 신청·선발·첨부 기록을 보존한다. 서버는 실행 상태다.
- EgoLite 로컬 선발자 화면의 참여율 50%·이수율 100%, 엑셀 팝업·실제 양식 다운로드·빈 양식 업로드 422/‘올릴 행이 없습니다’ 확인. API 전환 직후 로컬 첫 화면이 비어 있었으나 새로고침 후 정상 재현됐고, 그 정상 구간의 HTTP 실패·네트워크 실패·Runtime 예외는 없었다. 최초 빈 화면의 원인은 확정하지 않았다. 유효 명단 등록·ZIP 내용은 격리 테스트에서 검증했으며 운영 등록·상태 변경·다운로드한 개인정보 파일의 보관은 수행하지 않았다.
- 서버 선발자 카드(참여율/이수율 각 0%, 결과 미입력 2명), 새 도구 버튼·업로드 팝업과 신청자 탭에서 비율 카드 숨김을 확인했다. 첨부 없는 공고의 ZIP 버튼 비활성 확인. 카드 태그 column 배치와 파란 단색 확인. 로컬 태그/업로드·서버 비율 스크린샷을 촬영하고 열어 확인했다. 해당 서버 화면 API 200/헤더 수신 15ms·10ms, Runtime 예외 0은 단회 관측이며 성능 개선율을 주장하지 않는다. 학생 로그인 화면은 이번 배포에서 별도 확인하지 않았다. SMS전송은 해당 커밋의 자리 표시용 버튼으로 실제 발송 기능이 없다. 인증서 임시 허용 원복 후 브라우저 작업 종료.
- Graft 구조 그래프 동기화 OK 및 insert_application의 일반 신청/명단 업로드 호출자, programRates의 ProgramDetail 호출 관계를 확인했다. 기존 상세 진입 metadata 중복 GET 4회는 배포 전에도 관측됐고 개선하지 않았다. 첫 로드맵 생성 취소의 dc_app DELETE 권한 누락도 범위 밖으로 유지된다. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다.

## 2026-11-04 비교과 공통 목록·선발 인원 웹 배포

- 원격 dev의 448eb34(학생·관리자 비교과 목록 공통 ProgramBrowser, 대상/상태 필터·검색·정렬·대상 배지·현재 차수 기간)와 3fe0291(카드 및 상세의 신청/선발 정원 공통 계산)를 배포했다. git archive 3fe0291의 깨끗한 소스에서 TypeScript/Vite 빌드를 통과했다. 미커밋 타 작업은 제외했다. 배포 후 fetch에서도 추가 기능 커밋은 없었다.
- 웹만 program-blacklist-20261104 → program-browser-20261104로 교체했다. API=program-blacklist-20261104, RAG=ai-jobs-20261029 및 DB 155 유지. API 재시작·운영 마이그레이션 실행·업무 데이터 쓰기는 수행하지 않았다. 서버 실행 중인 웹 기반에 새 HTML을 복사해 CentOS 호환성을 유지했다. 기존 Vite native-config 경고는 남는다.
- npm run docker:up -- --no-build로 로컬 백업 local-before-migrate-20261104055127479.dump 및 전체 healthy를 확인했다. 커밋 API 71개 파일·마이그레이션 파일 체크섬이 로컬 감사와 일치한다. 서버 배포 전후 release_parity.py로 소스/로컬/서버 API·155개 마이그레이션·DB 구조 MATCH를 확인했다. 웹 전용 배포라 별도 DB 복원 리허설·회귀 테스트는 실행하지 않았다.
- 서버 백업·Compose 원본·이미지·감사 자료: /opt/dreamcatch/ai/program-browser-20261104/. DB pg_dump 백업 목록 검증 완료. web.tar 734071296B, SHA256=a5fe8cbcf59083412a59824919b5aebe119dac3b9c35499453137ac24344506c. 전송 후 체크섬 일치. 최종 웹/API healthy, nginx 정상. 로컬/서버 HTML SHA256 일치: admin=36cf65e1083b10c1c400239c6bdcd7079d0dc3fd4b4fda6fce4134de7a80d2d0, v2=637db9e0bd3859b3e185c316f52810be0f07dd41fb6ca054bc16d2cb8b9ff1db. 복구는 백업 Compose와 이전 웹 program-blacklist-20261104로 한다. 서버는 실행 상태다.
- EgoLite 로컬 관리자와 실제 학생의 비교과 목록에서 공통 대상/상태 필터·4개 정렬 옵션·학생 찜 버튼을 확인했다. 로컬 관리자 대상 재학생 필터 7→4건, 검색 1건, 최신순 선택 확인. 로컬 관리자/학생 및 서버 관리자 스크린샷을 촬영하고 열어 확인했으며 가로 넘침은 없었다. 네이티브 사용자 메뉴 전환이 안정적으로 작동하지 않아 DOM click으로 데모 역할을 전환한 뒤 실제 화면을 확인했다.
- 서버 관리자 목록에서 새 필터·졸업생 필터 1건·최신순·대상/다회차 배지를 확인했다. 같은 공고의 카드 1명/30명과 상세 신청인원/선발인원 1명/30명이 일치하고, 상세 신청현황은 모집 정원 기준 1명/99명으로 구분된다. 저장·신청·선발은 실행하지 않았다. 서버 목록 API 200/헤더 수신 93ms는 단회 관측이며 성능 개선 주장은 없다. 로컬/서버 확인 구간 API 실패 및 Runtime 예외 0. 인증서 임시 허용 원복 후 작업 공간 종료 완료.
- Graft 자동 갱신 후 구조 그래프 동기화 OK. 공통 목록의 두 import와 programSelectionStatus의 ProgramCardGrid/ProgramNotice 호출 관계를 확인했다. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다. 기존 metadata 중복 호출 및 첫 로드맵 생성 취소의 dc_app DELETE 권한 누락은 이번 범위 밖으로 미해결이다.




## 2026-11-04 비교과 정렬·신청현황·블랙리스트 엑셀 API/웹 배포

- 원격 dev의 대기 커밋 b1369fd(학생/관리자 공통 정렬 선택), 8d63e18(비교과 벌점·SMS 블랙리스트 엑셀 양식/일괄 등록), 97aabae(카드 신청현황·전 차수 모집정원 공통 계산)를 모두 배포했다. git archive 97aabae의 깨끗한 소스를 사용했으며 미커밋 타 작업은 제외했다. 배포 후 fetch에서도 추가 기능 커밋은 없었다. API/web=program-blacklist-20261104, RAG=ai-jobs-20261029 유지. 신규 마이그레이션 없이 기존 155 유지.
- Graft로 공통 계산 함수와 ProgramList/ProgramApply/ProgramNotice 호출 관계를 확인했고 구조 그래프 동기화 OK다. 격리 DB dc_regression_20261104024401_8a64d1_test의 블랙리스트·신청·선착순·다회차 관련 테스트 45개 통과, 555개 제외, 경고 3개. TypeScript/Vite 빌드 통과. 기존 native-config/큰 번들 경고와 npm ci 의존성 감사 경고(24건)는 남아 있으며 이번 배포에서 의존성을 변경하지 않았다.
- 로컬에 기존 CentOS 기반 이미지가 없어 첫 회사 API 빌드가 실패했다. 서버 실행 중인 apply-route-20261103 API/웹 이미지를 가져와 API는 backend/Dockerfile.company의 COMPANY_API_BASE로 지정하고 웹은 동일 기반에 새 HTML을 복사해 호환성을 유지했다. 소스·실행 로컬 API·회사 API의 Python 71개 파일 일치. npm run docker:up -- --no-build로 로컬 DB 백업(local-before-migrate-20261104024822767.dump)과 155 확인·전체 healthy 완료.
- 서버 DB·Compose 백업과 배포/감사 자료는 /opt/dreamcatch/ai/program-blacklist-20261104/에 있다. release.tar 924857856B, SHA256=382bcadc33e2e914422e14438a96bffa8cc701ce771fe0c6691663bce37f92c1. 서버 백업을 dc_deploy_program_blacklist_20261104_test에 복원해 코드·155개 마이그레이션·스키마 MATCH 및 전체 152개 테이블 건수/해시 불변을 확인했다. 운영 교체 직전·직후에도 전체 152개 테이블 데이터 불변. 로컬 업무 데이터의 운영 복원 없음.
- 최종 API/web healthy, nginx 정상, 코드·마이그레이션·구조 MATCH. 로컬/서버 HTML SHA256 동일: admin=2bbe42a757560d352c9fa5c9658e147e9a2e642e1b142675f1f0a9d749a547c8, v2=686f0c0b063e155e9b72ac68eb67efbeda8a5952c6f455a29707ac307e5dc7a1. 복구는 백업 Compose 및 이전 API/web apply-route-20261103을 사용하고 기존 업무 기록은 유지한다. 서버는 실행 상태다.
- EgoLite 로컬/서버의 비교과 정렬 선택(추천순·최신순·마감임박순·인기순)과 신청/모집 카드, 비교과/SMS 블랙리스트 새 버튼을 확인했다. 로컬 비교과 양식을 실제 다운로드하고 헤더만 있는 파일 업로드가 '올릴 행이 없습니다'로 거부됨을 확인했다. 유효 데이터 업로드는 격리 테스트 범위이며 운영 차단·벌점·신청·선발 변경은 수행하지 않았다. 서버 카드와 상세의 1명/99명 동일 표시, 가로 넘침 없음 확인. 로컬 목록·서버 블랙리스트 스크린샷을 촬영하고 열어 확인했다. 학생 로그인 후 학생 목록은 이번 배포에서 별도 확인하지 않았다.
- 마지막 서버 목록 요청은 200/헤더 수신 21ms, 상세 200/14ms 단회 관측이며 성능 개선 주장은 없다. 해당 구간 Runtime 예외 0. 상세 진입 중 metadata GET 4회(41~134ms)가 관측됐으며 중복 조회 개선은 이번 배포에서 수행하지 않았다. 역할 전환 재로드의 bootstrap 재호출과 구분한다. 브라우저 임시 인증서 허용 원복 및 작업 종료 완료. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다. 기존 첫 로드맵 생성 취소의 dc_app DELETE 권한 누락은 범위 밖으로 미해결이다.

## 2026-11-03 비교과 신청경로·전체동의 API/웹/155 서버 배포

- 직전 배포 이후 원격 기능 커밋 e895a12 한 건을 확인해 배포했다. 신청서 지원경로를 코드관리 선택형으로 바꾸고 전체동의·서명란 제거를 포함한다. git archive e895a12로 추출한 커밋 소스에서 API/웹을 새로 빌드했으며 미커밋 타 작업은 제외했다. API/web=apply-route-20261103, RAG=ai-jobs-20261029 유지.
- 격리 DB dc_regression_20261103075956_f43b4e_test의 신청경로·다회차·선착순·프로그램 관련 58개 통과, 540개 제외, 경고 3개. 코드 유효성 422 및 코드/라벨/스냅샷 저장을 포함한다. TypeScript/Vite 빌드 통과, 기존 native-config/큰 번들 경고 유지. 소스·실행 로컬 API·회사 API의 Python 71개 파일 일치, 155개 마이그레이션 및 구조 일치. 로컬 Docker 반영과 npm run docker:up -- --no-build 전체 healthy, 백업 _workspace/db-backups/local-before-migrate-20261103080600324.dump 확인.
- 서버 DB/Compose 백업·이미지·감사 자료는 /opt/dreamcatch/ai/apply-route-20261103/에 있다. tar 467148800B, SHA256=e927fea2bbf8d855de29fd29c1b85a99267b09b64392a2dd631e90efb894ebc8. 서버 백업을 dc_deploy_apply_route_20261103_test에 복원해 155 적용 및 로컬 복원 참조와 MATCH 후 운영에 적용했다. 기존 154개 체크섬 보존, 로컬 업무 데이터의 서버 복원 없음.
- 리허설 및 운영 적용 직전·직후 기존 152개 테이블 감사에서 예상 변화는 schema_migration, program_apply의 nullable apply_route_code 추가, 새 PROGRAM_APPLY_ROUTE 코드 그룹/활성 코드 12개, metadata_revision 정확히 +1뿐이다. 새 컬럼을 제외한 기존 신청의 모든 원래 값·기존 코드 그룹/항목 해시가 일치하며 신규 컬럼은 모두 NULL이다. 나머지 테이블 건수·해시 모두 동일. 기존 신청 답변을 추정해 변경하지 않았다.
- 최종 API/web healthy, nginx 정상, 코드·155개 마이그레이션·DB 구조 MATCH. 로컬/서버 HTML SHA256 동일: admin=da520e5af2ecf4e86535e175ac4ea4c562b0e523a48945b2683a146a98dad818, v2=9b25e41ecd7341c5b5aef27e714c12db2bf212e5fba937481f3266153973a8e2. Graft 구조 그래프 동기화 확인.
- EgoLite 서버의 실제 기존 신청서를 배포 전후 확인했다. 배포 후 선택 항목 12개, SNS 선택, 전체동의 시 네 항목 모두 예, 해제 시 전체 선택 해제, 서명 문구 제거를 확인했다. 신청 제출·동의 저장·등록/선발 변경은 수행하지 않았다. 대상 프로그램 GET 200은 전 42ms/665B, 후 17ms/665B 단회 관측이며 성능 개선율을 주장하지 않는다. 서버 최종 Runtime 예외 0. 로컬 실제 프로그램 목록·기존 신청 상태 확인은 했으나 해당 로컬 계정은 기존 신청이 있어 새 신청 모달까지 검증하지 못했다. 로컬/서버는 별도 업무 DB이며 운영 권한/데이터를 바꿔 검증하지 않았다. 창 최소화로 일부 native 클릭/스크린샷은 제한되어 DOM 동작 확인을 사용했으며 시각 검증은 미수행이다. 인증서 임시 허용 원복 후 브라우저 작업 종료.
- 복구는 Compose 백업과 API/web rounds-20261103을 사용하되 추가 컬럼·코드 및 생성된 신청 기록을 보존한다. 155의 주석에 있는 파괴적 역변경 SQL은 실행하지 않는다. 기존 첫 로드맵 생성 취소의 dc_app DELETE 권한 누락은 이번 커밋 범위 밖으로 미해결이다. Atlas 기억 도구 부재로 공유기억 조회·저장은 미수행이다.

## 2026-11-03 비교과 다회차 API/웹/154 서버 배포

- 원격 dev의 직전 배포 이후 기능 커밋은 e2632bf 한 건이다. 회차별 접수·운영기간, 장소, 모집·선발 정원과 선착순 처리, 관리자 차수 추가/신청·선발 관리, 학생 회차 선택 신청 및 기본 정원 50/50을 포함한다. git archive e2632bf의 깨끗한 커밋 소스에서 회사 API와 웹을 빌드했다. 무관한 미커밋 변경은 제외했다. API/web=rounds-20261103, RAG=ai-jobs-20261029 유지.
- 관련 격리 DB 회귀 테스트 57개 통과, 540개 제외, 경고 3개. TypeScript/Vite 빌드 통과. 기존 Vite native config·큰 번들 경고는 남는다. 소스·실행 로컬 API·회사 이미지의 Python 71개 파일이 일치하고, 154개 마이그레이션·DB 구조가 일치한다. 새 웹을 로컬에 반영한 npm run docker:up -- --no-build는 백업·마이그레이션 확인·전체 healthy를 통과했다. 로컬 백업은 _workspace/db-backups/local-before-migrate-20261103064103825.dump다.
- 서버 DB 및 Compose 백업·이미지·감사 자료는 /opt/dreamcatch/ai/rounds-20261103/에 있다. 전송 tar는 452756992B, SHA256=2a561b3632aee4e19e7f2ace0b9373b85fb039ea1d958b21f271f6dea08c8818. 서버 백업을 dc_deploy_rounds_20261103_test에 복원해 154를 적용하고 로컬 복원 참조와 MATCH 확인 후 운영에 적용했다. 기존 153개 체크섬을 보존했으며 로컬 업무 데이터는 서버로 복원하지 않았다.
- 리허설과 운영 적용 직전·직후 기존 151개 테이블의 행 수·해시에서 schema_migration만 변경됐다. 새 dc.program_round는 0건이며 기존 신청·선발·학생·로드맵·공고 데이터는 모두 보존됐다. 154는 새 테이블·복합 PK·FK·CHECK·dc_app 권한만 추가한다. 기존 신청의 round_no=1 기록을 바꾸지 않는다. 최종 152개 테이블, 154개 마이그레이션·코드·DB 구조 MATCH, API/web healthy, nginx 정상.
- 로컬/서버 웹 HTML SHA256 일치: admin=da520e5af2ecf4e86535e175ac4ea4c562b0e523a48945b2683a146a98dad818, v2=e1f19736a185077e789163b174a40b030c1fbfc79535c107ff49364453520a12. Graft 구조 그래프 동기화 확인.
- EgoLite 로컬·서버 개설 화면의 기본 정원 50/50, 총회차 읽기 전용, 차수 표와 차수 추가 팝업 입력을 DOM으로 확인했다. 서버 기존 선발자 목록의 1차·선발 1명 표시 및 프로그램 API 200(15ms/874B 단회 관측)을 확인했다. 서버 확인 구간 Runtime 예외 0. 공고 등록·회차 저장·신청·선발 변경은 수행하지 않았다. 창 최소화로 native 클릭/스크린샷이 제한되어 팝업은 DOM click으로 열었고 시각 검증은 미수행이다. 로컬 최초 연결은 IdleInTransactionSessionTimeout에 따른 500 후 재연결 정상 200이었으며 별도 코드 수정은 하지 않았다. 인증서 임시 허용은 원복했다.
- 복구 이미지/Compose는 counsel-program-20261103이다. 추가 테이블과 업무 기록은 유지한다. 운영에서 2차 이상 신청 기록이 생긴 뒤에는 이전 API가 해당 회차를 처리하지 못하므로 단순 다운그레이드 전에 호환성을 다시 확인해야 한다. 기존 첫 로드맵 생성 취소의 dc_app DELETE 권한 누락은 이번 커밋 범위 밖으로 미해결이다. Atlas 기억 도구가 없어 공유기억 조회·저장은 미수행이다.

## 2026-11-03 비교과 운영·AI 로딩 API/웹/153 배포

- 사용자 지시로 원격 `dev=00baa6a`까지 대기 기능 커밋 4개를 배포했다. `719701e` 공고의 신청/선발 인원·참가대상·담당자 연락처, `7ae22f6` 선발자 목록의 탈락 처리, `7939e3a` 상담사의 전체 신청자 조회, `00baa6a` 상담·로드맵 생성 화면의 공통 AI 로딩 창이다. API/web=`counsel-program-20261103`, RAG=`ai-jobs-20261029` 유지. 배포 후 원격을 다시 조회해 추가 기능 커밋이 없음을 확인했다. 무관한 미커밋 변경은 포함하지 않았다.
- `git archive 00baa6a`로 추출한 커밋 소스에서 회사 API와 웹을 새로 빌드했다. TypeScript/Vite 빌드 통과. 격리 DB `dc_regression_20261103050044_1694b9_test`의 비교과 담당자·선착순·신청·공고·로드맵 생성 관련 63개 통과, 529개 제외, 경고 3개. 소스·실행 로컬 API·회사 API의 Python 71개 파일 및 마이그레이션 153개가 일치한다. 새 웹을 로컬 Docker에 반영하고 `npm run docker:up -- --no-build`의 백업·마이그레이션 확인·전체 healthy를 통과했다. 로컬 백업은 `_workspace/db-backups/local-before-migrate-20261103050317886.dump`다.
- 서버 백업·Compose 원본·배포 이미지·감사 자료는 `/opt/dreamcatch/ai/counsel-program-20261103/`에 있다. tar 438366208B, SHA256=`df1b93957aeb19a55a8ffb440209964597be1580bc2e5bbd8c71ac9caeffd24e`. 서버 백업을 `dc_deploy_counsel_program_20261103_test`에 복원하고 153을 적용해 로컬 복원 참조와 코드·스키마 MATCH를 확인한 뒤 운영에 적용했다. 이전 152개 마이그레이션 체크섬을 보존했다. 로컬 업무 데이터를 서버에 복원하지 않았다.
- 리허설과 운영 적용 직전·직후 151개 테이블의 건수·해시를 비교했다. 변경은 schema_migration과 program_manager에 nullable phone 컬럼이 추가된 행 모양뿐이다. phone을 제외한 기존 담당자 행의 해시가 같고, 추가 직후 phone은 모두 NULL이며 나머지 테이블은 동일하다. 기존 선발·신청·학생·로드맵 데이터를 변경하지 않았다. 마이그레이션 연결에 lock_timeout 3초·statement_timeout 60초를 설정했다.
- API/web healthy, nginx 정상, 최종 코드·153개 마이그레이션·DB 구조 MATCH. admin HTML SHA256=`883c058afcb137d49c54a4c7a5fc40f89f369fbb20817be06be3b37328f73b38`, v2=`4947eff770a06410485691281db6e4f65608b6e30da41d2796e22144dc930e21`로 로컬 실행·서버 일치. 복구는 백업 Compose 및 이전 API/web `program-forecast-20261102`를 사용하고 추가된 phone 컬럼·업무 기록은 유지한다.
- EgoLite 로컬의 담당자 연락처 입력란(최대 30자), 서버의 참가대상·신청/선발 인원, 수정 화면 연락처 입력란, 선발자 1명 표시 및 상태 옵션의 탈락을 확인했다. 연락처가 아직 없는 공고는 공개 연락처 행을 숨기는 계약이라 운영 전화번호를 임의 등록하지 않았다. 선발 상태 변경·저장은 실행하지 않았다. 서버 공고 상세 24ms/872B, 카탈로그 56ms/402584B는 단회 관측이며 성능 개선율이나 부하 시험 결과가 아니다.
- 서버 로드맵 생성 화면의 실제 AI 추천 요청에서 로딩 창·ESC/Tab 차단·부모 팝업 유지를 스냅샷과 스크린샷으로 확인했다. HTTP 200, 24675ms/764B로 직무 5개가 표시되고 로딩이 끝났다. 재생성 입력을 취소해 기존 로드맵을 유지했으며 운영 로드맵 생성·확정은 실행하지 않았다. 이 정상 확인 구간의 실패 요청·HTTP 오류·Runtime 예외는 없다. 최초에 과거 삭제된 공고 URL의 404를 확인한 뒤 현재 목록으로 진입했다. 자체 서명 인증서 임시 허용은 종료 전 원복했다.
- 기존 로컬 검증에서 발견한 첫 로드맵 생성 취소 API의 dc_app DELETE 권한 누락은 이번 4개 커밋에 수정이 없어 미해결이다. 운영에서 해당 쓰기 동작을 재현하지 않았다. Atlas 기억 도구 부재로 공유기억 조회·저장은 미수행이다.

## 2026-11-02 취업예측·엑셀·비교과 선착순 API/웹/151–152 배포

- 사용자 지시로 `e20d75f`까지 다른 세션의 대기 커밋을 함께 배포했다. `7cea847` 취업예측 대장, `db12cb9` 공용 실제 XLSX 내보내기, `6fd6493` 취업현황 업로드 오류·일괄 처리 수정, `328142d` 학생 비교과 정렬, `e20d75f` 선착순 선발·공통 신청 집계다. API/web=`program-forecast-20261102`, RAG=`ai-jobs-20261029` 유지. 무관한 미커밋 변경은 포함하지 않았다.
- 격리 DB `dc_regression_20261102071605_519131_test`에서 취업현황·비교과·설문·상담사 홈 관련 81개 통과, 505개 제외, 경고 3개. 회사 API 이미지·소스·로컬 실행 API의 71개 Python 파일 일치, 152개 마이그레이션·구조 MATCH. 기존 로컬 Docker 검증 및 전체 빌드 결과를 사용했고 로컬/배포 웹 HTML 해시를 대조했다.
- 서버 백업·Compose 원본·이미지·감사 자료: `/opt/dreamcatch/ai/program-forecast-20261102/`. tar SHA256=`ffc40912c5da6f2fb181c6bbbf00181d6dabc1ed89cdea35378aa5e001ce51f8`. 서버 백업을 `dc_deploy_program_forecast_20261102_test`에 복원하고 151·152를 적용해 로컬 복원 참조와 구조 MATCH를 확인한 뒤 운영에 적용했다. 로컬 업무 데이터를 서버에 복원하지 않았다.
- 리허설·운영 적용 전후 기존 150개 테이블을 대조했다. 예상 변경은 마이그레이션 기록, 취업 지역 코드 추가, 해당 두 INSERT 문에 따른 metadata_revision 정확히 +2, program의 두 새 컬럼뿐이다. program에서 새 컬럼을 제외한 전체 원래 값과 새 지역 그룹을 제외한 기존 코드의 해시가 일치한다. 다른 기존 테이블은 모두 동일하고, 새 employment_report는 0건이다. 기존 공고는 REVIEW/선발 정원 NULL로 보존되어 임의 선발되지 않았다.
- 운영 API/web healthy, nginx 정상, 소스·152개 마이그레이션·DB 구조 MATCH. admin HTML SHA256=`f72d756a66a1aeaaa8bd7eb07299e0fc809ad9f32d59667b3e6624fb95c57237`, v2=`15660cf5c0eab62ed01993e0c8d9f95fd0bc892c2f27a2f427a0c3615bbfebaa`로 로컬 실행·배포 이미지·서버 일치.
- EgoLite에서 서버 공고 상세의 기존 0/100명 표시가 배포 후 1/100명으로 바뀐 것을 DOM·스크린샷으로 확인했다. 공통 집계는 전체 인원을 보여주되 신청자 명단의 권한 범위는 유지한다. 시스템관리자 `/admin/forecast`의 신규등록·엑셀업로드 버튼과 실제 목록/옵션 API 200을 확인했다(각 51ms/50B, 49ms/421B 단회 관측). 정상 확인 구간 요청·Runtime 오류 없음. 공고 상세 18ms/1013B, 기존 카탈로그 전체 응답 107ms/401616B는 개선율을 주장할 비교 조건이 아니다. 운영 업무 데이터의 등록·변경은 하지 않았다. 자체 서명 인증서는 작업 CDP에서 일시 허용했고 종료 전 원복했다.
- 복구는 백업 Compose와 이전 API/web `stats-grade-20261102`로 한다. 추가 테이블·컬럼·뷰 및 생성된 기록은 유지하고, 삭제가 필요하면 새 마이그레이션으로 처리한다. 기존 공고는 과거 선발 방식이 DB에 없으므로 자동 추정하지 않는다. 선착순 전환이 필요한 공고는 상담사가 방식·선발 인원을 지정해 저장해야 기존 대기가 신청 순으로 처리된다. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다.

## 2026-11-02 상담통계·5학년 지원 API/웹/150 배포

- 사용자 지시로 원격 `dev=ee0e4ca`까지의 4개 커밋을 배포했다. `132caf8` 상담통계 YYYY.MM.DD 기간, `1fb3b71` 미작성 일지 연결, `696323a` 진단유형 필터·집계, `ee0e4ca` 건축학과 등 5년제의 5학년 필터·퀘스트 대상 지원이다. API/web=`stats-grade-20261102`, RAG=`ai-jobs-20261029` 유지. 미커밋 타 작업 제외.
- 기존 로컬 Docker에 반영된 150과 실행 API를 확인했다. 소스·로컬 실행 API·회사 API의 70개 Python 파일 해시 일치. 동일 소스로 별도 Docker 웹 빌드를 수행해 배포 이미지의 admin/v2 HTML 해시 일치를 확인했다. 격리 DB `dc_regression_20261102022947_a042d5_test`의 퀘스트 관리 15개 통과·542개 제외·경고 3개, 5학년 허용/6학년 거부 포함.
- 백업·Compose 원본·배포 이미지·감사 자료: `/opt/dreamcatch/ai/stats-grade-20261102/`. tar SHA256=`b437595fa46e3fd76f1e4b7fc6cd2ef58fb199f12e5f04f14e9451a98ad63341`. 서버 백업을 `dc_deploy_stats_grade_20261102_test`에 복원하고 150 적용·로컬 복원 참조와 구조 MATCH·기존 데이터 보존을 확인한 뒤 운영에 적용했다. 리허설과 운영 적용 전후 150개 테이블에서 schema_migration만 변경됐다. 로컬 업무 데이터를 서버에 복원하지 않았다.
- 운영 API/web healthy, nginx 정상. 소스·150개 마이그레이션·DB 구조 MATCH. admin HTML SHA256=`f18caba17ce59f19989e9260ae2c23e10301ee73250817c4cbbed22068b45dd0`, v2=`844899aff1195f19d4f9ae048f5779c6c3288161e71027e3b17bb66a3c310000`로 로컬 빌드·배포 이미지·운영 일치.
- EgoLite 로컬 상담통계의 기간·유형 필터와 미작성 일지 URL의 실제 필터 상태를 확인했다. 서버 상담통계에서 T6 선택 후 1건으로 집계되는 것과 진단현황의 1~5학년 선택지를 DOM 스냅샷으로 확인했다. 서버 정상 재연결 후 요청·Runtime 오류 없음(상담 신청 45ms/3723B, 상담 기록 78ms/4363B 단회 관측). 비교 기준이 없는 성능 개선율이나 전체 서비스 검증을 주장하지 않는다.
- 브라우저 창이 최소화돼 native click 타임아웃·스크린샷 실패가 있었고, 창 복원 CDP도 지원 오류를 반환했다. 이후 DOM 동작과 네트워크로 확인했으며 시각 검증은 미수행이다. 서버 자체 서명 인증서 때문에 최초 인증서/Failed to fetch 오류 후 해당 작업 CDP에서 일시 허용·재연결해 정상 확인했고 작업 종료 전 원복했다. 운영 기록 생성·수정은 수행하지 않았다.
- 복구는 백업 Compose와 이전 API `retake-20261030`·웹 `resume-ui-20261030`을 사용한다. 150은 제약 확장이므로 유지 가능하며, 제약을 축소하려면 5학년 대상 편성 존재 여부를 먼저 확인하고 새 마이그레이션을 사용한다. Atlas 도구 부재로 공유기억 조회·저장은 미수행이다.

## 2026-10-30 자소서 작업 화면 웹 배포

- 사용자가 제시한 두 줄은 Dockerfile이며, 다른 세션에서 실제로 `dreamcatch-web:resume-ui-20261030` 이미지 및 `_workspace/deploy-resume-ui-20261030/web.tar`까지 생성한 상태였다. 원격 dev/체크아웃은 `d8205a3`까지 일치하며 `efd5c95`·`dc69b0d`·`dce1f86`·`d8205a3`의 지원 정보, 2단계 작성, 컨설팅 진입, 파랑·민트 버튼 변경을 포함한다.
- TypeScript/Vite 빌드 통과. 호스트 직접 빌드와 일부 asset 해시가 달라 깨끗한 Docker 소스 빌드를 별도로 수행했고, 그 결과 75개 파일이 기존 서버용 이미지와 모두 일치했다. tar의 이미지 태그·실제 레이어도 확인했다. 따라서 기존에 준비된 이미지를 사용했다. 실행 중 로컬 Docker 웹과 해당 이미지의 admin/v2 HTML 해시도 동일했다.
- 서버 웹만 `retake-20261030`→`resume-ui-20261030`으로 교체했다. API=`retake-20261030`, RAG=`ai-jobs-20261029`, DB 마이그레이션 149 유지. 백업·Compose 원본·이미지·감사 자료는 `/opt/dreamcatch/ai/resume-ui-20261030/`, tar SHA256=`fa8f4b5fa6bade66ecd612ddfad6f0a318b358fa61bc119a1df4537ad93db2ec`. 복구는 Compose 백업 또는 이전 웹 태그를 사용한다.
- 소스·마이그레이션·DB 구조에 대해 로컬/서버 MATCH, 배포 직전·직후 150개 테이블 데이터 동일. 웹 healthy 및 nginx 설정 정상. 서버 admin HTML 해시=`35d03b99c9883b1e77c8ca17051a61b8c4491b334e2edbf7d69e73e369e006b6`, v2=`844899aff1195f19d4f9ae048f5779c6c3288161e71027e3b17bb66a3c310000`로 로컬·배포 이미지와 일치한다.
- EgoLite 로컬 지원 정보 1단계 스냅샷·화면 캡처 및 API 실패/실행 오류 없음 확인. 기존 서버는 배포 전 단일 작성 화면임을 확인했다. 배포 후 실제 화면 재검증 직전 작업 공간 11이 외부에서 없어져 이후 브라우저 검증은 미수행했다. 사용자 소유 다른 작업 공간은 접근하지 않았다. 저장·생성·평가와 같은 업무 데이터 쓰기는 수행하지 않았다. 로컬에서 메타데이터 재조회가 여러 차례 관측됐으나 이번 웹 배포에서 성능 개선을 주장하지 않는다. Atlas 기억 도구 부재로 공유기억 조회·저장은 미수행이다.

## 2026-10-30 재응시 제한·허용 취소 서버 배포

- 사용자 지시로 `e3cd3fd`의 API·웹과 마이그레이션 149를 CentOS에 배포했다. 앞선 `efacbdf`의 AI 자소서·컨설팅 화면 재개방도 포함한다. 이미지 API/web=`retake-20261030`, RAG=`ai-jobs-20261029` 유지. 미커밋 타 작업 제외.
- 백업·Compose 원본·배포 이미지·감사 자료: `/opt/dreamcatch/ai/retake-20261030/`. 전송 tar SHA256 `a10d1f5b8d02b714a01011abcecda665d92d98446f956d0a54213ce3d11657db`. 서버 백업을 별도 `dc_deploy_retake_20261030_test`에 복원하고 149 적용 후 로컬 복원 참조 DB와 코드·마이그레이션·스키마 MATCH, 업무 데이터 보존 확인 후 운영에 적용했다. 로컬 DB를 서버에 복원하지 않았다.
- 운영 적용 전후 150개 테이블 비교에서 마이그레이션 이력 및 diagnosis_retake의 추가 NULL 컬럼에 의한 해시 변화만 있었다. 재응시 테이블은 신규 취소 컬럼을 제외한 기존 모든 컬럼의 건수·해시 동일 및 취소 값 0건을 별도로 검증했다. 즉 기존 승인·진단 결과에 대한 취소·삭제·변경은 수행하지 않았다.
- 소스·실행 중 로컬 API·회사 API 70개 Python 파일 일치. 운영과 로컬의 149개 마이그레이션·DB 구조 MATCH. 웹 admin/v2 HTML SHA256도 로컬 Docker와 서버가 일치한다. API/web healthy, nginx 설정 정상.
- EgoLite 서버 진단 관리 팝업에서 과거 후속검사 표시, 결과 열람 유지 및 허용 취소 버튼을 확인했다. 기존 과거 승인 행을 보존한 상태에서도 응시 권한이 true→false로 차단되고 현재 후속검사 권한은 유지됨을 확인했다. 운영 승인 취소 버튼은 클릭하지 않았다(실제 취소는 앞선 로컬 검증으로 확인). 화면 캡처 확인, 가로 넘침·검증 중 API/실행 오류 없음. 진단 조회 전 23ms/2629B→후 82ms/2641B, 별도 확인용 조회 23ms/2641B는 단회 관측이며 중복 앱 호출이나 성능 개선으로 해석하지 않는다.
- 복구 시 이전 API `job-scope-20261029`·웹 `target-company-20261029` 및 Compose 백업을 사용하고, 취소 기록이 생겼다면 구 제약조건으로 강제 복구하지 않는다. C-6 외부 응시 URL 미등록 제약은 유지된다. Atlas 기억 도구 부재로 공유기억 조회·저장은 미수행이다.

## 2026-10-30 후속진단 재응시 제한·허용 취소 로컬 반영

- 현재 재진단의 후속검사와 다른 과거 검사는 기존 APPROVED 행이 있어도 학생 응시 권한을 부여하지 않는다. 상담사 승인 API도 같은 대상을 검사한다. 진단 관리 팝업은 과거 검사에 결과 열람만 제공하고, 남은 승인에는 허용 취소 버튼을 제공한다. 상담 확정 유형과 재진단 진행 유형의 기존 구분은 유지한다.
- 마이그레이션 149는 재응시 승인에 CANCELLED·취소자·취소 시각을 추가하며 원본 승인과 검사 결과는 보존한다. 취소 API는 학생 단위 잠금과 승인 ID를 사용하며 완료된 승인은 취소하지 않는다. 50% 자동 승인 취소 후 같은 로드맵에서 자동 재승인되지 않는다. 복구 제약은 해당 SQL과 DB_SCHEMA.md 참고.
- 격리 DB `dc_regression_20261030041329_81ceb0_test`에서 재응시·연도별 자격·상담 최종 유형·검사기관 결과 관련 57개 통과, 학생 진단 카드 Node 테스트 3개 통과. TypeScript/Vite 빌드 통과. 최초 추가 테스트 편집 시 기존 테스트 꼬리가 새 테스트에 붙어 발생한 NameError를 바로잡고 위 전체 범위를 재실행했다.
- `npm run docker:up`으로 DB 백업 `_workspace/db-backups/local-before-migrate-20261030041531087.dump` 후 149 적용·서비스 healthy 확인. EgoLite 로컬 `/admin/diagnosis/manage`에서 승인→취소→팝업 다시 열기, 취소 상태 지속과 결과/전체 이력 버튼 활성화를 확인했다. 화면 캡처 확인·가로 넘침 없음·검증 동작의 API/실행 오류 없음. 진단 조회 32ms(변경 전)/38ms(변경 후), 승인 63ms, 취소 44ms는 단회 관측치이며 성능 개선 수치가 아니다.
- CentOS 배포는 이번 작업에서 수행하지 않았다. C-6는 후속검사 권한 대상으로 판정되지만 검사기관 응시 URL이 현재 LAUNCH_URLS에 없으므로 실제 외부 검사 시작은 별도 계약 확인이 필요하다. Atlas 기억 도구가 노출되지 않아 공유기억 조회·저장은 미수행이다.

## 2026-10-29 채용 지원자 조회 범위 API 배포

- 사용자 요청으로 원격 `dev=ec3b2bb`를 확인하고 API `job-scope-20261029`만 CentOS에 배포했다. 커밋 제목은 희망 기업 기능이지만 실제 직전 배포 대비 diff는 `jobs.py`의 상담사 지원자 범위 및 관련 보안 테스트다. 상담사(career/psych)는 전체 학생 범위, 그 밖 교직원은 기존 staff_student_scope, 학생은 본인 범위를 사용한다. 메뉴 권한 검사는 유지된다. 웹 `target-company-20261029`, RAG `ai-jobs-20261029`, 마이그레이션 148 유지. 미커밋 타 작업 제외.
- 현재 소스·실행 중 로컬 API·회사 API의 애플리케이션 70개 파일 일치. 격리 DB `dc_regression_20261029065646_2836ee_test`에서 채용 보안 관련 9개 통과·544개 제외·경고 3개. 학생 간 자료 격리·파일 경로·메뉴 권한·상담사와 다른 교직원 범위를 포함한다.
- 서버 DB/Compose 백업·이미지·감사 자료: `/opt/dreamcatch/ai/job-scope-20261029/`. 배포 전후 코드·148개 마이그레이션·DB 구조 MATCH, 배포 직전·직후 150개 테이블의 행 수·해시 동일. API healthy 및 기존 웹·RAG·부대 서비스 정상, nginx 정상. DB 수정·마이그레이션 적용·로컬 데이터의 운영 복원 없음.
- EgoLite 로컬/서버 `/admin/jobs/applicants`의 실제 DOM snapshot·Network/Runtime 확인. 동일 서버 상담사 화면은 배포 전 누적 지원 0명 → 후 1명, 추천 공고의 지원/진행중 각각 1명으로 표시됐다. 지원 내역은 생성·수정하지 않았다. 로컬 요청 200/20ms/51B, 서버 전 200/85ms/51B → 후 200/22ms/882B로 실제 조회 범위에 따라 응답이 달라졌다. 정상 흐름 HTTP 오류·실패 요청·Runtime 예외 없음. 파일 다운로드·CSV는 브라우저로 수행하지 않았으며 스크린샷은 창 최소화로 촬영하지 못해 시각 검증은 미수행이다. 단일 관측으로 DB 성능 개선율을 주장하지 않는다.
- 아카이브 SHA256 `2375903a8c619aa084fe918bfff6a7944541643cc6b9d62130376de488de268d`. 복구는 백업 Compose와 이전 API `target-company-20261029`로 API만 교체하며 DB는 복원하지 않는다. 서버 실행 상태 유지. Graft CLI 구조 그래프 동기화 확인. Atlas 도구 부재로 공유기억 조회·저장은 미수행했다.

## 2026-10-29 희망 기업·홈 KPI 추가 API/웹 배포

- 사용자 요청으로 원격 `dev=cb0bf2d`까지 API·웹 `target-company-20261029`를 CentOS에 배포했다. `4c69e43` 홈 KPI 바 색상, `1953efc` 선택 입력 희망 기업의 생성 근거·저장 반영, `cb0bf2d` 학생 라운지/편집 요약 기업 표시를 포함한다. 신규 마이그레이션 없음, 148 유지. RAG는 `ai-jobs-20261029` 유지. 미커밋 타 작업은 포함하지 않았다.
- 이미 반영된 로컬 Docker API·웹을 사용했다. 소스·실행 API·회사 이미지의 애플리케이션 70개 파일 일치 및 로컬 148 확인. 격리 DB `dc_regression_20261029050136_7670a0_test`의 생성·복구·희망 기업 관련 테스트 14개 통과·1개 실패·537개 제외·경고 3개. 실패 `test_regeneration_snapshots_and_carries_nothing_forward`는 fixture `jiwoo`의 roadmap=None이라 시작 조건에서 실패했다. 변경 전 `f19959d`를 별도 디렉터리·DB `dc_baseline_target_company_20261029_test`로 실행해 같은 위치·원인으로 재현했다. 해당 테스트는 변경된 기업 저장 assertion까지 도달하지 못했으므로 전체 통과나 그 assertion의 검증 완료로 간주하지 않는다. 테스트·업무 규칙은 수정하지 않았다.
- 서버 DB/Compose 백업·이미지·감사 자료: `/opt/dreamcatch/ai/target-company-20261029/`. 배포 전후 코드·148개 마이그레이션·DB 구조 MATCH. 배포 직전·직후 150개 테이블의 행 수·해시 동일, 업무 데이터·환경별 비밀 보존. DB 수정·마이그레이션 적용·로컬 데이터의 운영 복원 없음.
- EgoLite 로컬·서버 로드맵 목록 → 기존 로드맵 상세 → 재생성 입력 영역에서 희망 기업 입력과 기존 기업명 표시, 목표 카드의 희망 기업 표시를 확인했다. 서버 홈 KPI 색상 화면도 확인. 확인한 흐름의 HTTP 오류·실패 요청·Runtime 예외와 가로 넘침 없음. 생성·저장은 누르지 않고 재생성 입력을 취소했다. 실제 새 기업으로 LLM 생성·저장과 학생 라운지 로그인 화면은 이번 배포에서 브라우저로 검증하지 않았다.
- 서버 동일 홈 대시보드 단일 관측은 배포 전 111ms→후 68ms, 1034B, HTTP 200. 이번 변경의 DB/성능 개선율이나 부하 시험을 의미하지 않는다. API·웹 및 기존 부대 서비스 healthy, nginx 정상.
- 로컬/서버 HTML SHA256 일치: admin `f4ee7f95d33b57a6744b49ee103b6afe28b4aa106be0f4005e435953daed0983`, v2 `c1398a80142b5fdb56cac2c1aeb8a1dab6abaff50bb3e72159171ed38e7c5f18`. 이미지 아카이브 SHA256 `73c0464c721390830ebd8d13d83c1cea5b97efe1de99cc4b7d44e9181948c856`.
- 복구는 백업 Compose와 이전 API·웹 `home-stats-20261029`를 사용한다. DB는 복원하지 않고 현재 기록을 보존한다. 서버 실행 상태 유지. Graft CLI 구조 그래프 동기화 확인. Atlas 도구 부재로 공유기억 조회·저장은 미수행했다.

## 2026-10-29 관리자 홈·개인통계 API/웹/148 배포

- 사용자 요청으로 원격 `dev=f19959d`까지 API·웹 `home-stats-20261029`를 CentOS에 배포했다. `ee33860` 통계 카드의 개인통계 이동·통계 메뉴, `cb9248f` 홈 모집중 비교과/채용공고·카드 재배치, `f19959d` 첫 행 175px·우측 상단 KPI 아이콘·16px 간격을 포함한다. RAG는 앞선 `ai-jobs-20261029` 유지. 미커밋 타 작업은 포함하지 않았다.
- 이미 반영된 로컬 Docker API·웹을 확인했다. 소스·실행 API·회사 이미지의 애플리케이션 70개 파일 일치, 로컬 148 확인. 격리 DB `dc_regression_20261029020430_6ba782_test`의 대시보드·심리상담 관련 테스트 39개 통과·512개 제외·경고 3개. 모집중 프로그램·추천/일반채용·역할별 집계 등 포함.
- 서버 DB/Compose 백업·아카이브·감사 자료: `/opt/dreamcatch/ai/home-stats-20261029/`. 서버 백업을 `dc_deploy_home_stats_20261029_test`에 복원해 148 적용 후 운영에 적용했다. 148은 통계 메뉴 3개와 career/psych 권한을 추가한다. 리허설·운영 적용 전후 150개 테이블 감사에서 menu/menu_auth/metadata_revision/schema_migration만 변경되고 기존 업무 데이터 행 수·해시는 보존됐다.
- 최초 리허설 parity는 이전 로컬 복원 참조의 `academic_student_details` 뷰에서 문자열 배열 형 변환 표현이 달라 멈췄다. 구조 상세 대조에서 이 뷰 표현 차이만 확인했고 운영 DB와 현재 로컬 구조는 일치했다. 현재 로컬 DB를 로컬에서 새로 dump/restore한 `dc_release_home_stats_20261029_ref_test`로 참조를 만들어 서버 복원 DB와 완전히 MATCH했다. 운영은 원래 로컬 참조로 코드·148개 마이그레이션·구조 MATCH. 정본 parity 비교 기준을 완화하거나 적용된 마이그레이션을 수정하지 않았다. 서버 업무 데이터를 로컬에 복원하지 않았다.
- EgoLite 로컬/서버 홈의 KPI·비교과·채용 현황과 `/admin/stats/personal`의 통계 4개 영역 확인. 서버 개인통계 상담 탭 전환·학생 목록 연결 경로와 가로 넘침 없음, 확인한 흐름의 API HTTP 오류·실패 요청·Runtime 예외 없음. `/admin/stats/overall`은 커밋 의도대로 준비 중 화면이다. 운영 기록 생성·수정 및 전체 서비스 검증은 하지 않았다.
- 서버 동일 홈 진입 단일 관측: counsel-dashboard 92ms/1050B → 68ms/1034B, 개인통계 63ms/1034B, 모두 HTTP 200. 로컬 최초 홈은 대시보드 요청 2회(44/115ms) 및 메타데이터 재조회가 관측됐다. 이는 기존 부팅/메타데이터 갱신 흐름 점검 여지로 남기며 이번 배포에서 수정하지 않았다. 처리 시간 분해·부하 시험 또는 성능 개선율을 검증한 결과는 아니다.
- API·웹·기존 부대 서비스 healthy, nginx 정상. 로컬/서버 HTML SHA256 일치: admin `bdfb3590c35ea0a16a6f01d3f550cad92dc5ab73b745e2f45e3b9b66a2b5b39e`, v2 `d4499498b7e8058e8c0a940c90091050ac0045aca474ec33d4d8a8a5a83c5a64`. 이미지 아카이브 SHA256 `b0720f0a8b0f403d8efb17ffd99c8678c0d2268d4e54f5382c0e40ffe85d2f8b`.
- 복구는 백업 Compose와 이전 API·웹 `ai-jobs-20261029`를 사용한다. 새 통계 메뉴를 숨겨야 하면 별도 보상 마이그레이션에서 비활성화하고 148 이력·업무 데이터는 보존한다. 서버 실행 상태 유지. Graft CLI 구조 그래프 동기화 확인, Atlas 도구 부재로 공유기억 조회·저장은 미수행했다.

## 2026-10-29 AI 추천직무 API·웹·RAG 배포

- 사용자 요청으로 원격 `dev=24a765a`까지 확인하고 API·웹·RAG `ai-jobs-20261029`를 CentOS에 배포했다. 직전 `81db640` 배포 이후 기능 변경은 로드맵 생성 화면의 AI 추천직무 5개와 적합도·근거, 선택한 직무의 목표 입력 반영, RAG 추천 기준 문서다. 미커밋 타 작업은 포함하지 않았다. 신규 마이그레이션 없음, 147 유지.
- 꺼져 있던 로컬 Docker Desktop을 기동하고 `npm run docker:up`의 빌드·DB 백업·147 확인·서비스 healthy까지 완료했다. 백업 `_workspace/db-backups/local-before-migrate-20261029001103588.dump`. 현재 소스·실행 중 로컬 API·회사 API의 70개 파일 해시 일치. 격리 DB `dc_regression_20261029001050_f5f9ba_test`에서 로드맵 생성 관련 회귀 11개 통과·539개 제외·경고 3개. 추천 정렬·입력 투영의 식별자/자격번호 제외·응답 형식 오류·학생 권한 거부 등 포함.
- 서버 DB·두 Compose·기존 RAG corpus 백업 및 이미지·감사 자료: `/opt/dreamcatch/ai/ai-jobs-20261029/`. 코드·147개 마이그레이션·DB 구조 MATCH. 배포 직전·직후 150개 테이블의 행 수·해시 동일. 환경별 비밀과 업무 데이터 보존. DB 마이그레이션 적용·로컬 데이터의 운영 복원 없음.
- RAG 서비스 소스가 기존 런타임과 일치함을 확인하고 기존 회사 이미지 `ai-process-20261008` 위에 커밋된 corpus만 추가해 서버에서 빌드했다. 신규 corpus 버전에 별도 Qdrant 컬렉션을 만들며 기존 컬렉션은 보존한다. 로컬·서버 RAG 문서 10개, health 정상, corpus SHA256 `30b36584732daaec6485c8fca45172c5201fce30b91b7c107eb752fc82df0913` 일치.
- EgoLite 로컬 로드맵 목록·상세·재생성 입력 영역의 AI 추천직무 표시 및 완료 상담 근거 없는 경우 버튼 비활성 확인. 로컬 재기동 중 최초 접근의 일시적 502 이후 정상 재접속했다. 서버는 기존 테스트 학생의 재생성 입력 영역에서 실제 AI 추천 요청 HTTP 200, 24,378ms, 788B를 확인했다. 직무 5개가 적합도 내림차순으로 표시되고 추천 선택 시 목표 직무 입력이 채워졌다. 확인한 정상 기동 후 흐름의 API 오류·실패 요청·Runtime 예외 및 가로 넘침 없음. 이는 응답 계약·UI 동작 확인이며 추천 문장 전체의 사실성·모든 학생 사례를 검증한 결과는 아니다.
- 운영 로드맵 생성·저장은 누르지 않고 재생성 입력을 취소했다. 기존 로드맵·이행률을 유지한다. 24.4초는 RAG/LLM을 포함한 브라우저 전체 관측으로 서버 처리·DB 시간 분해나 부하 시험 결과가 아니다. 이번 배포는 새 기능이므로 구버전의 동일 추천 API 전후 성능 비교는 없다.
- API·웹·RAG 및 기존 부대 서비스 정상, nginx 설정 정상. 로컬/서버 HTML SHA256 일치: admin `67f24f4a8a387c4f96db6e40b1c912bab0f6fbf05d2df212a50010e029ccc4eb`, v2 `d4499498b7e8058e8c0a940c90091050ac0045aca474ec33d4d8a8a5a83c5a64`. 이미지 아카이브 SHA256 `981c2f15cf7484b6cb058049e2492434c6c97fc8f781ab73b099a17afa6998b7`.
- 복구는 백업 Compose 두 개와 이전 API·웹 `academic-20261028`, RAG `ai-process-20261008`을 사용한다. DB·Qdrant를 덮어쓰거나 새/기존 컬렉션을 삭제하지 않는다. 서버 실행 상태 유지. Graft MCP 부재로 프로젝트 CLI를 사용했으며 구조 그래프 동기화 확인. Atlas 도구 부재로 공유기억 조회·저장은 미수행했다.

## 2026-10-28 학생 상세·대학별 학과 필터 API/웹/147 배포

- 사용자 요청으로 `origin/dev=81db640`까지 API·웹 `academic-20261028`을 CentOS에 배포했다. 직전 배포 이후 `fd70d4e` 대학별 학과 필터, `82bcea8` 학생 상세 외국인 여부, `81db640` 상세 요약의 성장레벨 카드와 관련 문서를 포함한다. 로컬 Docker에 이미 적용된 웹 산출물을 사용했으며 미커밋 타 작업은 포함하지 않았다.
- Graft·postgres-patterns·database-migrations·Supabase Postgres 지침을 읽고 적용했다. 회사 API 이미지의 애플리케이션 70개 파일과 현재 소스·실행 중 로컬 API가 일치했다. 로컬 DB 147 확인. 격리 DB `dc_regression_20261028063223_fb4729_test`에서 학사 학생·진단 모집단 메타데이터 관련 10개 통과·539개 제외·경고 3개.
- 서버 DB/Compose 백업·이미지·전후 감사 자료: `/opt/dreamcatch/ai/academic-20261028/`. 서버 백업을 서버 내부 `dc_deploy_academic_20261028_test`로 복원해 기존 146개 체크섬과 147 적용을 확인했다. 이전 배포에서 생성한 로컬 복원 참조 DB `dc_release_20261027_ref_test`에도 147을 적용해 복원 시 열 순번 정리가 동일한 참조로 리허설 구조 MATCH. 운영에는 원래 로컬 DB 참조로 대조해 코드·147개 마이그레이션·구조 MATCH했다. 정본 parity 비교 기준을 변경하지 않았다.
- 147은 기존 `dc.academic_student_details` 뷰 끝에 `foreigner_code`만 추가한다. 리허설과 운영 적용 직전·직후 150개 테이블 감사에서 `dc.schema_migration`만 변경되고 기존 업무 데이터 행 수·해시는 모두 보존됐다. 서버 업무 데이터를 로컬에 가져오거나 로컬 데이터를 운영에 복원하지 않았다.
- EgoLite 로컬·서버 전체 학생 검색 → 상세에서 외국인 표시·성장레벨 카드 확인. 서버 대학 선택 시 학과 옵션 368→123개로 축소되고 컴퓨터공학과 유지 확인. 해당 흐름의 API HTTP 오류·실패 요청·Runtime 예외 및 상세 가로 넘침 없음. 운영 데이터를 생성·수정하지 않았다. AI 생성·전체 서비스 회귀까지 검증한 결과는 아니다.
- 서버 동일 목록 진입 단일 관측: 메타데이터 배포 전 1681ms/2803B → 후 965ms/4122B, 목록 1075ms→1022ms. 새 collegeMajors 응답으로 크기가 증가했다. 상세 20ms/560B, 검색 307ms/440B, 모두 HTTP 200. 로컬 메타데이터 1211ms·목록 1275ms·검색 358ms·상세 35ms. 단일 관측이며 DB 처리 시간 분해·부하 시험이나 성능 개선율 검증은 아니다.
- API·웹 및 기존 부대 서비스 정상, nginx 설정 정상. 서버/로컬 HTML SHA256 일치: admin `667999bee59db0fffb3bcfc0352f9890acd31139461904d184951c66eab53a55`, v2 `491ab0fee5639cef8bdfe50fa569e535060ada1eee72fc164ae2db2884eccd09`. 아카이브 SHA256 `3801d2d16fa73f65d7a954409c2a05e2c431af920401a608bb3b084233051472`.
- 복구는 백업 Compose와 이전 API `staff-booking-20261027`·웹 `type-confirm-20261028`을 사용하고, 호환되는 추가 뷰 열과 147 이력은 보존한다. 뷰를 되돌려야 하면 API 복구 뒤 별도 보상 마이그레이션을 작성하며 운영 DB를 백업으로 덮어쓰지 않는다. 서버 실행 상태 유지. Graft 구조 그래프 동기화 확인. Atlas 도구 부재로 공유기억 조회·저장은 미수행했다.

## 2026-10-28 상담 최종 유형 변경 확인 웹 배포

- 사용자 요청으로 `origin/dev=5d6a8ef`의 상담 최종 유형 변경 확인 팝업을 CentOS 웹 `type-confirm-20261028`로 배포했다. 최근 진단과 다른 최종 유형 선택 시 3개 확인 항목을 모두 체크한 뒤 변경을 확정하는 화면이다. 이미 반영된 로컬 Docker 웹 산출물을 회사용 런타임에 복사했다. 미커밋 타 작업은 포함하지 않았다.
- 앞선 사용자 테스트 생략 요청에 따라 화면·회귀·브라우저 검증은 수행하지 않았다. 배포 확인으로 웹 healthy·nginx 설정 정상 및 로컬/서버 admin·v2 HTML 해시 일치를 확인했다. API `staff-booking-20261027`과 마이그레이션 146 유지, 배포 전후 API 파일·마이그레이션·DB 구조 감사 동일. DB 수정이나 마이그레이션 적용은 없다.
- Compose 백업·아카이브·감사 자료: `/opt/dreamcatch/ai/type-confirm-20261028/`. 복구는 백업 Compose와 이전 웹 `picker-ui-20261027`을 사용한다. 아카이브 SHA256 `c7a8bc1640bec44448e8f8d0121b43a986ef69683a5420df7530224b78744346`. HTML SHA256: admin `8823eca9ec5ba3020ead525e858c5a7143e539cb937bb266540e717e993fa9a1`, v2 `28123d75e63acdc772a4ebd6a988d175c665fc3d24215c73a23b8cec2ead3383`. 서버 실행 상태 유지.
- Graft 조회 갱신 후 구조 그래프가 코드와 동기화됨을 확인했다. Atlas 도구 부재로 공유기억 조회·저장은 미수행했다.

## 2026-10-27 학생 검색 UI 추가 웹 배포

- 사용자 요청으로 `2827970`까지 로컬 Docker 웹 산출물을 CentOS `dreamcatch-web:picker-ui-20261027`로 배포했다. `007b905` 취소 배지 연한 빨강, `0f77311` 상담 예약 학생 선택의 검색 전용 모드, `4c6070f` 학과·학년 필터, `2827970` 제출 시 검색 및 상담 트랙 표기를 포함한다. API는 `staff-booking-20261027`, 마이그레이션은 146을 유지했다.
- 사용자가 테스트 생략을 명시해 회귀·화면·브라우저 검증은 수행하지 않았다. 웹 healthy 및 nginx 설정 정상, 서버/로컬 admin·v2 HTML SHA256 일치만 배포 확인으로 수행했다. API 파일·마이그레이션·DB 구조 감사는 배포 전후 동일하다. DB 수정·마이그레이션 적용은 없다.
- Compose 백업·아카이브·전후 감사 자료: `/opt/dreamcatch/ai/picker-ui-20261027/`. 복구는 백업 Compose와 이전 웹 `staff-booking-20261027`을 사용한다. 서버는 실행 상태다. 아카이브 SHA256 `2efa84762c000867801461583c133860914c7fe2e0081eab728120f129092ea5`. admin HTML `77f196209a34b29558ec206c231c75c31c010b8fd4b760f47548ce867a540fa7`, v2 `13d22d0ca60d66311468e423183e08f06c15d2adabbc0068dd65534d5433f27e`.
- Graft 구조 그래프는 조회 갱신 후 코드와 동기화됨을 확인했다. Atlas 도구가 없어 공유기억 조회·저장은 미수행했다.

## 2026-10-27 상담사 직접 예약 및 상담 화면 추가 배포

- 사용자 요청으로 `origin/dev=b8939d0`까지 API·웹 `staff-booking-20261027`을 CentOS에 배포했다. 직전 누적 배포 이후 `df44e27` 상담 질문의 목표 안내, `47f42b0/c86cff8` 오늘 상담 브리핑의 호버 표시, `b8939d0` 상담사 직접 예약을 포함한다. 미커밋 타 작업은 포함하지 않았다.
- 이미 반영된 로컬 Docker 산출물을 사용했다. 실행 중 로컬 API와 회사 이미지의 애플리케이션 70개 파일 해시 일치, 웹 admin/v2 HTML 해시 일치. 마이그레이션은 양쪽 모두 146이며 추가 적용은 없다. 격리 DB `dc_regression_20261027062306_1dd0ae_test`에서 직접 예약 관련 회귀 3개 통과·546개 제외·경고 3개.
- 서버 DB와 Compose 백업 및 감사 자료는 `/opt/dreamcatch/ai/staff-booking-20261027/`에 보관했다. 배포 전후 코드·146개 마이그레이션·DB 구조 MATCH, 배포 직전·직후 150개 테이블의 행 수와 데이터 해시 동일. 환경별 비밀과 업무 데이터를 보존했다. API·웹 및 기존 부대 서비스 정상, nginx 설정 정상.
- EgoLite 로컬·서버 상담 접수함 → 상담일정 → 빈 시간의 학생 추가 → 검색 → 학생 선택 → 상담유형 잠금 확인. 운영 예약은 생성하지 않았다. 확정 저장·학생 알림·겹침 방지는 격리 DB 테스트에서 검증했다. 해당 연도 CARE7+ 완료 자격이 있으면 일반 상담을 유지하는 기존 정책을 변경하지 않았고, 서버 등록 모달에서 후속진단 미완료 CARE7+ 잠금과 일반 상담 활성화를 확인했다. 확인한 인증 후 흐름의 HTTP 오류·실패 요청·Runtime 예외와 가로 넘침 없음. 기존 학생 세션으로 관리자 경로에 처음 접근했을 때 로딩 오류를 보였으나 진로취업상담사로 로그인 후 정상 진입했다.
- 단일 관측: 서버 학생 검색 32/43ms, 상담 가능 여부 24ms, 모두 HTTP 200. 로컬 학생 목록 최초 795ms·검색 20ms·가능 여부 26ms. 동일 데이터 규모의 성능 비교나 DB 원인 분석 결과는 아니다. 상담 접수함 초기 목록의 기존 중복 요청은 이번 배포에서도 관측됐다.
- 서버/로컬 HTML SHA256: admin `548265c62fcb3d1cca771c739a3ca5a7923f8272d99c8da4c002e8ed39a4337c`, v2 `13d22d0ca60d66311468e423183e08f06c15d2adabbc0068dd65534d5433f27e`. 이미지 아카이브 SHA256 `213929cfcfbf345722ae5c1dbe55f01935bc8cd0a4ba5c916f2affe17ca8b247`. 복구는 백업 Compose와 이전 API·웹 `cumulative-20261027`을 사용하며 DB 복원은 필요 없다. 서버는 실행 상태로 유지했다. Atlas 도구 부재로 공유기억 조회·저장은 미수행했다.

## 2026-10-27 누적 변경 CentOS 배포

- 사용자 요청으로 원격 `dev`의 `aacce12`까지 확인하고 API·웹 `cumulative-20261027`을 배포했다. 기능 코드는 `5cc37df`까지이며, 상담 동의서 보존·심리 상담일지·유형별 상담 질문·상담 완료 후 이동·관리자 화면별 데이터 로딩·진단 목록 조회 개선·비교과 `/program` 경로 변경·학생상담센터 명칭 등을 포함한다. 미완료 로컬 변경은 포함하지 않았다.
- `npm run docker:up` 빌드·백업·기동 성공. 로컬 백업: `_workspace/db-backups/local-before-migrate-20261027015537081.dump`. 소스와 회사 이미지의 애플리케이션 70개·마이그레이션 146개 해시 일치. 로컬 Docker API·웹 정상.
- 서버 백업·기존 Compose·감사 자료·이미지 아카이브: `/opt/dreamcatch/ai/cumulative-20261027/`. 서버 업무 DB를 같은 서버의 `dc_deploy_cumulative_20261027_test`에 복원해 기존 141개 체크섬과 142~146 적용을 검증한 뒤 운영에 적용했다. 서버 데이터를 로컬로 가져오거나 로컬 업무 데이터를 운영에 복원하지 않았다.
- `pg_restore`는 삭제된 열의 내부 순번을 정리한다. 최초 리허설 대조에서 `counsel_request.desired_company/topic_group`의 `ordinal_position`만 달랐다. 전체 구조 정의를 대조해 이 두 값만 차이임을 확인했다. 로컬 백업을 별도 로컬 DB `dc_release_20261027_ref_test`에 복원한 참조와 서버 리허설이 완전히 MATCH했고, 운영 적용 후에는 원래 로컬 DB 참조와 완전히 MATCH했다. 정본 `release_parity.py`의 비교 기준을 완화하지 않았다.
- 운영 적용 직전·직후 150개 테이블 감사: 143의 학생/팝업 경로 변경과 145의 nullable 일지 열 추가를 정규화해 확인했다. 해당 변화 및 메뉴·권한·메타데이터·마이그레이션 이력 외 기존 업무 데이터 해시는 동일하다. 비교과 프로그램 2개 보존. 신규 동의서 테이블은 비어 있으며 기존 신청을 소급 동의 처리하지 않았다.
- 관련 백엔드 테스트 57개 통과, 기존 부팅 계약 테스트 2개 실패(`test_student_portal_boots_while_the_plan_is_a_draft`, `test_student_type_is_one_answer_for_screen_and_server`). 이전 배포 코드 `74e6a1b`를 별도 디렉터리와 DB에서 실행해 같은 두 실패를 재현했다. 프론트 데이터 로더 테스트는 9개 통과·1개 실패: `/jobs/home`은 현재 `ComingSoon`으로 추가 데이터 로딩이 없는데 테스트는 `resumes`를 기대한다. 현재 준비 중 정책과 충돌하는 테스트이며 이번 배포에서 정책이나 테스트를 수정하지 않았다.
- EgoLite 실제 검증: 로컬 상담 접수함, 학생 진로상담 선택·시간/상담사 선택·동의서 모달(라디오 6개), 서버 상담 접수함과 학생 진로상담 카드·`/v2/program` 메뉴/현황 링크 확인. 확인한 흐름의 HTTP 오류·실패 요청·Runtime 예외 없음. 운영 상담 신청·기록은 생성하지 않았다. 전체 서비스 모든 화면과 AI 생성까지 검증한 결과는 아니다.
- 동일 서버 상담 접수함 진입 관측: 배포 전에는 비교과 약 401KB·채용 약 483KB 등 해당 화면에서 사용하지 않는 목록을 부팅에 함께 받았고, 배포 후에는 이 요청들이 사라졌다. 배포 후 상담 신청 107ms/3,405B, 기록 92ms/3,517B(캐시·단일 관측; DB 성능 개선 수치로 해석하지 않는다). 로컬 접수함 새로고침에서는 상담 신청 목록이 두 번 관측돼 추가 점검 여지가 있다.
- API·웹·기존 부대 서비스 healthy, nginx 설정 정상. 운영 코드·146개 마이그레이션·구조 MATCH. 서버/로컬 HTML SHA256 일치: admin `e483c542c3731c9b1a7cdef506bccaed76aa440ff86eafbdc985d63dc6201b14`, v2 `2ba7d96ce8a6987dfc8123a140d3b358899abf560df6e9f8f09f7fc5e4353137`. 아카이브 SHA256 `54df7e95960b387541334a42ff9ef77e95f9cc9cb404a9ce8e85571fc9398cd5`.
- 복구는 기존 API·웹 `psych-pages-20261021`과 백업 Compose를 이용한다. DB 146 및 수집된 동의서/일지는 보존하고, 메뉴·경로를 되돌릴 필요가 있으면 별도 보상 마이그레이션을 검토한다. 운영 활동을 잃는 전체 DB 덮어쓰기 복구는 하지 않는다. 이번 세션에는 Atlas 도구가 없어 공유기억 조회·저장은 미수행했다.

## 2026-10-22 진단 관리 조회 범위 및 재검사 대기 버튼

- `admin/diagnosis/manage`의 목록·집계·엑셀은 `DONE/REVIEW/INCOMPLETE` 진단 이력이 있는 학생 ID를 중복 제거해 먼저 추린다. 기존 상태 기준·학사 정보 연결·권한은 유지한다. 일반 전체 학생 조회는 기존 모집단을 사용한다.
- 진단 필터용 조회에는 학사 정보·현재 진단 유형·STAR 소속만 구성한다. 상담·비교과 횟수·로드맵 이행률은 목록 페이지 또는 엑셀 선택 대상을 확정한 뒤 기존 `dc.student_list`로 계산한다. 목록의 총원과 페이지 정보는 같은 SQL 스냅샷을 사용한다. 스키마 변경 없음.
- 재검사 대기 체크박스를 CARE 7+와 같은 스타일의 토글 버튼으로 바꿨다. 대기 요청 건수가 아닌 대상 학생 수를 표시하고 다른 필터와 교집합으로 동작한다. 전체 버튼은 대기 조건도 해제하며, 진단 관리 모달을 닫으면 목록·버튼 인원을 갱신한다.
- 격리 DB `dc_regression_20261022064035_d38174_test`: 관련 회귀 10개 통과, 526개 제외, 경고 3개. 미진단 학사 학생 제외, 기존 부가 지표 일치, 중복 대기 요청 집계, 페이지·엑셀 범위를 검증했다. 로컬 프로덕션 빌드 통과.
- 동일 로컬 DB에서 read-only EXPLAIN ANALYZE: 집계 실행 451.720→7.249ms, 1명 페이지 실행 470.170→2.698ms. 변경 후 학사 모집단 11행·페이지 1행을 확인했다. 이는 현재 진단 학생 11명에 대한 관측으로, 진단 학생 7만 명 부하 시험 결과는 아니다.
- `npm run docker:up` 빌드·백업·마이그레이션 확인·기동 성공. 백업 `_workspace/db-backups/local-before-migrate-20261022064205477.dump`, 로컬 서비스 모두 healthy. Chrome 동일 요청 측정: 집계 605→25ms, 100명 페이지 목록 415→28ms, 모두 HTTP 200. 버튼 선택·CARE 7+ 교집합·전체 해제 요청 각 1회, 콘솔 오류·경고 및 가로 넘침 없음. 공통 포털 초기 일괄 조회는 기존대로 남아 있다. Atlas 도구 부재로 공유 기억 조회·저장은 미수행.

## 2026-10-22 사용자 요청: 진단 조회 필터 이전 이미지로 로컬 복원

- 현재 이미지를 제외한 최신 보관 API·웹 `psych-pages-20261021`로 복원했다. 실행 이미지 ID는 API `c5c59bed5bcb`, 웹 `8da0f35a3175`; 애플리케이션 소스(`backend/app`, `src_admin`, `src_v2`)는 `74e6a1b`와 일치한다. 이 이미지 기준으로 맞추면서 이후 emSign 패치 및 개인 활동 화면 변경도 되돌렸다.
- 기존 커밋은 로컬 `backup/before-image-rollback-20261022` 브랜치, 미커밋 진단 필터 및 미완료 빌드/조회 수정은 `backup: diagnosis filter and unfinished build fixes before requested image rollback 20261022` Git stash에 보관했다. 기존 API·웹·RAG 이미지는 `before-rollback-20261022` 태그로 보관했다.
- 재빌드 없이 보관 이미지를 실행하는 `npm run docker:up -- --no-build` 경로를 추가했다. DB 백업·마이그레이션 확인 절차는 유지한다. 이번 백업은 `_workspace/db-backups/local-before-migrate-20261022061938397.dump`; 기존 DB와 볼륨을 유지했고 서버에는 배포하지 않았다.
- 로컬 API·웹·DB·RAG·SearXNG healthy. Chrome `localhost:8080/admin/diagnosis/manage`에서 기존 재검사 대기 체크박스 확인, 메타데이터 HTTP 200/334ms/464B 및 목록 HTTP 200/357ms/4298B, 콘솔 오류·경고 없음. 이는 복원 직후 관측치이며 이전 쿼리의 간헐적 타임아웃까지 해결됐다는 의미는 아니다.
- Atlas 기억 도구는 이 세션에서 제공되지 않아 공유 기억 조회·저장을 수행하지 못했다.

## 2026-10-21 누적 심리상담 화면 배포

- 공유 기억 대신 원격 Git을 fetch해 `origin/dev=74e6a1b`를 확인했다. 직전 `4606ba6` 이후 `3276d3f`, `65e0d93`, `fd99f96`, `74e6a1b` 전체를 API·웹 `psych-pages-20261021`로 배포하고140·141을 적용했다. 화면 정렬, 심리상담 전용 메뉴·검사 신청·추가 신청·상담일지 및 홈 검사 신청 카드를 포함한다.
- 로컬 `npm run docker:up`의 빌드·백업·141 확인·기동 완료. 백업 `_workspace/db-backups/local-before-migrate-20261021081058801.dump`. 새 격리 DB `dc_regression_20261021081044_4a5476_test` 관련 회귀63개 통과·1개 실패·471개 제외·경고3개. 실패는 `test_psych_referrals.py::test_scope_reason_and_recipient_validation`의 예상404/실제201로,127 이전 및129 배포에도 기록된 기존 실패다. 이번에 과거 코드를 새로 실행해 비교한 것은 아니며 전체 통과로 간주하지 않는다.
- 서버 기존139개 체크섬 일치·DB/Compose 백업 후 서버 내부 `dc_deploy_psych_pages_20261021_test`로 복원해140·141 리허설을 통과했다. 소스68개·마이그레이션141개·구조 MATCH,149개 테이블.140이 counsel_request.topic_group을 재생성하므로 단순 테이블 해시는 변경된다. 이 컬럼을 제외한 상담39건의 행 수·해시는 복원 전후 및 운영 적용 전후 모두 일치했다. 그 외 변경은 code_group/code_item/menu/menu_auth/metadata_revision/schema_migration이며 기존 업무·비교과2건을 보존했다. 신규 psych_extra_request는 운영 테스트 데이터를 넣지 않았다.
- 로컬 Chrome: 심리 홈 카드, 검사현황21ms/1089B, 추가 신청25ms/249B 정상. 서버 Chrome: 홈에 검사 카드 없음→있음, dashboard200은 배포 전89ms/772B→후86ms/809B(속도 개선 주장 아님). 검사현황200/51ms/50B, 추가 신청200/37ms/50B, 학생 `/v2/counsel/psych-test`의4개 검사 종류·시간표·슬롯200/46ms/143792B 확인. 각 신규 목록은1회 호출, 확인 화면 콘솔 오류·경고 및 가로 넘침 없음. 신청·검사 결과 저장 등 운영 쓰기는 실행하지 않았다. 기존 관리자 초기 일괄조회는 남아 있다.
- API·웹·DB healthy, nginx 정상. 로컬/서버 HTML SHA256: admin `5f1a1caf855ee53fe3a21389053f0acd24380023ff7f626de49487cc3714bc61`, v2 `edb801297c72c6f26eea54bc33cd94bcccebf919779ead13295f481705871750`. LLM 터널 healthy 관측, 모델 생성은 미검증.
- 백업·Compose·이미지·대조 결과 `/opt/dreamcatch/ai/psych-pages-20261021/`, 이미지 묶음 SHA256 `af2b5a526353ced172def0fb509d96bd65ce0614eddca7659dc4a78d3bd52281`. 이전 API `professor-home-20261021`, 웹 `professor-tables-20261021`. 코드 복구는 새 보정 마이그레이션으로 메뉴 권한을 복원해야 하며 DB141·업무 기록을 보존한다. PSY 검사 신청이 쌓인 뒤 topic_group을 되돌리면 새 topic_code와 FK가 맞지 않을 수 있으므로140의 복구 주석과 실제 데이터 호환성을 먼저 확인한다. 서버는 기동 유지했다.

## 2026-10-15 활동 로그·메뉴·상담사 코멘트 권한 배포

- `d2f7e0a`, `65d0083`을 API·웹 `activity-menu-20261015`로 배포했다. 서버 DB 백업과 기존 126개 체크섬 대조 후 `127_menu_roadmap_status_and_labels.sql`만 적용했다. 업무 데이터와 환경별 비밀을 유지했다.
- 격리 회귀 테스트 13개 통과. 서버 스냅샷을 새 로컬 DB에 복원하여 127 적용·회사 이미지 검증 후 배포했다. `release_parity.py`에서 애플리케이션 66개·마이그레이션 127개·스키마 MATCH, 로컬/서버 admin·v2 HTML 해시 일치, API·웹 healthy, nginx 검사 통과.
- 서버 Chrome: 학생 성장 활동 로그·미이행 로드맵 표시, 이전 경로에서 `/v2/roadmap/status` 이동, 관리자 홈 CARE7·상담기록 분리 링크와 심리검사 메뉴 숨김 확인. 상담사 종합코멘트 GET 200에서 `viewOnly=true`, `canGenerate=false` 확인. 성장 화면 API 14건 모두 200(7~99ms), 콘솔 오류·가로 넘침 없음. 초기 활동 로그 요청은 2회(66/22ms) 관찰되어 단일 호출이라고 주장하지 않는다. 검증 중 잘못 지정한 수동 조회 경로/학생 식별자의 404는 올바른 요청으로 재확인했다.
- 백업: `/opt/dreamcatch/ai/activity-menu-20261015/`의 `before.dump`, Compose 두 파일 및 감사 JSON. 이미지 묶음 SHA256 `ce2d71e793ec16fd4d5945e23e8375051d61728bc3fef4662b681660a0b1e05a`. API 복구 태그 `history-cards-20261013`, 웹 `lounge-level-20261014`. 메뉴 변경 복구가 필요하면 백업의 대상 5개 메뉴 값으로 새 보정 마이그레이션을 작성하며, 적용된 127 이력이나 새 업무 데이터를 삭제하지 않는다.
- 일회성 마이그레이션 컨테이너는 DB 비밀 파일 접근에 소유자 권한(`--user 0`)이 필요했다. 최초 권한 실패는 DB 변경 전에 발생했으며 소유자 실행으로 해결했다. 서비스 컨테이너의 실행 권한은 유지했다.

## 2026-10-14 라운지 성장레벨 잠금 해제 — 서버 배포 완료

- `0f549ef`을 웹 `dreamcatch-web:lounge-level-20261014`로 배포했다. 로드맵 확정 후 성장레벨 카드 잠금을 해제하고 기존 퀘스트 API의 실제 레벨·XP를 표시한다. API·DB 변경 없음. 웹·API healthy, 로컬/서버 index·v2 HTML 해시 일치.
- 서버의 기존 확정 로드맵 합성 계정으로 실제 로그인하여 라운지를 검증했다. 응답 모의 변경 없이 성장레벨·로드맵 이행률 잠금 해제, LV 0·0/1,000 XP·학년 상한 표시, 퀘스트 GET 1회 200/68ms 확인. 실패 요청·콘솔 오류/경고·가로 넘침 없음. 이전 로컬 모의 확정 검증의 종합 코멘트 409는 이번 실제 서버 검증에서 발생하지 않았다.
- 복구 자료: `/opt/dreamcatch/ai/lounge-level-20261014/`의 compose 백업. 직전 웹 태그는 `pre-release-20261014`이며 web만 되돌린다. 배포 묶음 SHA256 `1b518c0201bf5aa8931e84cac2c2b608146bfc7be5b16a4c63e90d2018f79939`.

## 2026-10-14 학교 공개 전 준비중 화면 — CentOS 웹 배포 완료

- `39e8837`의 로컬 Docker 웹을 CentOS 호환 이미지 `dreamcatch-web:pre-release-20261014`로 배포했다. API는 기존 `history-cards-20261013` 그대로이며 백엔드 소스 차이와 신규 DB 마이그레이션은 없다. 기존 마이그레이션 126건, 웹·API healthy, nginx 설정 검사 통과.
- 서버 Chrome에서 `/` → `/login?type=internal`, 준비중 경로 6개(`/jobs/joblist`, `/jobs/home`, `/jobs/home/resume`, `/jobs/home/consulting`, `/mypage/attendance`, `/records`; 학생 경로는 `/v2` 접두사), `/v2/roadmap/ai` → `/v2/growth/roadmap-status`를 확인했다. 검사한 각 페이지의 실패 요청과 가로 넘침은 없었다. 서버 index/v2 HTML SHA256은 로컬 Docker와 일치했다.
- 배포 파일 SHA256: `07c110372922c3ad2ce8b9cee6bd1ab205e64ecea96e87155ed4efc13dd0223b`. `/opt/dreamcatch/ai/pre-release-20261014/`에 웹 이미지와 배포 전 compose 두 파일을 보관했다. 복구 시 웹 태그를 직전 `dreamcatch-web:history-cards-20261013`으로 되돌리고 web만 재기동한다. 업무 데이터·환경별 비밀은 변경하지 않았다.
- 메인의 AI 추천 채용공고 샘플 카드는 이번 커밋에 남아 있으며 전체 보기만 준비중 화면으로 연결된다. 이번 배포에서 추가 구현하지 않았다.

## 2026-10-14 요청 테스트 학생 데이터만 서버 반영

- 사용자 지정 합성 계정 한 명의 학사 미러·로그인 연결·서비스 학생 정보와 입학년도·어학 요약·기관 확인 자격 2건을 서버에 반영했다. 계정 식별자와 인증정보는 기록하지 않는다. 앱 이미지와 스키마 마이그레이션은 변경하지 않았다.
- 기존 `register_test_student.sql`의 신원 충돌·소속 검증을 재사용했다. 자격 및 입학년도·어학 값이 기존 데이터와 다르면 중단하도록 제한했다. 백업·로컬 롤백 리허설·서버 롤백 리허설 후 적용했다. 재실행 시 추가 INSERT 0건, 자격 2건 유지. 대상 학사·서비스·로그인·자격 데이터는 로컬과 서버가 일치했다.
- 복구 자료와 실행 SQL은 서버 `/opt/dreamcatch/ai/requested-student-20261014/`에 접근 제한하여 보관했다. 전체 DB 백업의 `pg_restore --list` 검증 완료. 이후 사용 이력이 생기면 전체 백업 복원으로 다른 업무 데이터를 덮지 않고 대상 데이터만 검토한다.
- Chrome에서 서버 로그인 200/36ms, 학사 조회 200/67ms, 포트폴리오 API 200/21ms 및 자격 2건, 학생 상세 API 어학 요약을 확인했다. 포트폴리오 화면 콘솔 오류·경고/실패 요청/가로 넘침 없음. 단, 기존 학생 포트폴리오의 스킬·자격증 탭에는 기관 확인 자격이 표시되지 않았다. API 저장·조회 검증과 화면 표시를 구분하며, 이번 요청은 데이터 이관만이므로 UI를 수정하지 않았다.

## 2026-10-13 유형 변경 후 과거 진단 카드 — 배포 및 서버 종료

- 코드 `1185a93`을 API·웹 `history-cards-20261013`으로 배포했다. 학생·관리자 상세에 현재 필수 검사와 과거 응시 기록을 함께 표시하며, 현재 대상이 아닌 과거 후속진단은 학생 결과 조회만 허용한다. 학생 재응시 요청 API도 현재 후속진단을 확인한다. 상담사의 명시적 개별 승인은 유지한다.
- 로컬 격리 DB 관련 14개·공통 목록 테스트 2개, TypeScript·Docker 빌드와 Chrome 재현 검증을 통과했다. 관리자 상세의 기존 ESLint 오류 3건은 미수정이며 전체 lint 통과를 주장하지 않는다. 새 마이그레이션은 없다.
- 서버 DB 백업 및 복구 목록 확인 후 기존 마이그레이션 126개 체크섬을 대조했다. `Dockerfile.company` 전체 소스 이미지 교체 후 API·웹 healthy, `release_parity.py` 소스 66개·마이그레이션 126개·DB 구조 MATCH, 로컬/서버 admin·v2 HTML 해시 MATCH를 확인했다. 환경별 비밀과 업무 데이터를 유지했다.
- 서버 Chrome 실제 T3→T4 변경 사례: 관리자 CCORE·C4·C3 카드와 C3 결과 팝업, 학생 C3 시작 비활성·결과 활성·재응시 요청 없음, C4 시작 활성 및 C3 결과 페이지의 점수표를 확인했다. 관찰한 학생 목록 API 15건은 모두 200(11~131ms), 콘솔 오류/경고·실패 API·가로 넘침 없음. 신규 응시·재응시 신청은 실행하지 않았다.
- 복구 자료는 `/opt/dreamcatch/ai/history-cards-20261013/`의 `before.dump`, compose 백업과 `rollback.sh`다. 롤백은 직전 `counsel-release-20261013` API·웹으로 복구한다. 이미지 묶음 SHA256은 `e1fcfebd26fad4e4842c54e1f82f6066ff65f8122378c17b41c7789d36379937`이다.
- 배포 검증 후 사용자 요청으로 `shutdown -h now`를 전송했다. SSH 채널 종료 후 SSH 3499·HTTPS 18443 접속 불가를 확인했다. 물리 전원 상태는 직접 확인하지 않았다.

## 2026-10-13 상담·학생 조회·디자인 누적 변경 — CentOS 배포 완료

- 배포 기준 커밋은 `597ce8e`이며, 이전 배포 이후 `8687c5b`, `f11a33c`, `6483f8a`, `cd1049b`, `4e24845`, `597ce8e`를 모두 포함한다. 진단 카드 높이 통일, 닫기 버튼 배경 제거, 상담 기록지 폭 대응, 학생 페이지별 데이터 조회, CARE7 희망기업 선택 입력과 로드맵 생성 패널 보완이다. 아래 과거 미배포 기록은 이 배포로 해소됐다.
- 서버를 직접 확인한 결과 기존 적용 이력은 123이 아닌 125개였다. 기존 125개 체크섬을 대조한 뒤 DB·compose 백업 및 `pg_restore --list` 검증을 수행하고, `126_counsel_desired_company.sql`만 트랜잭션으로 적용했다. 선택 입력 컬럼 추가이며 기존 업무 데이터·환경별 비밀·AI 구성은 유지했다.
- 로컬 상담 관련 격리 DB 회귀 34개와 학생 페이지 로딩 회귀 9개 통과. API·웹 Docker 빌드 및 로컬 반영 완료. Chrome에서 CARE7 신청 동의 화면→예약 모달의 희망기업 입력(200자), 관리자 상담 기록지와 정상 API·콘솔을 확인했다. 실제 신청 저장은 격리 DB API 테스트로 검증했으며 서버에 검증용 상담 기록을 추가하지 않았다. 이전 Claude 검증의 별도 학생 집계 테스트 실패는 이번 배포 범위 밖이며 전체 테스트 통과를 주장하지 않는다.
- 최종 이미지 `dreamcatch-api:counsel-release-20261013`, `dreamcatch-web:counsel-release-20261013` 모두 healthy. 전체 백엔드를 포함하는 `Dockerfile.company`로 빌드했으며 `release_parity.py`에서 소스 66개·마이그레이션 126개·DB 구조 MATCH, 서버/배포 이미지의 admin/v2 HTML 체크섬 MATCH를 확인했다. 이미지 묶음 SHA256: `f053ab3071db29ca6467e89460812b70e25a2a27aed2852f686599c055c477de`.
- 서버 Chrome: CARE7 희망기업 입력 및 200자 제한, 비교과 페이지 초기 API 10건(관찰 범위 7~136ms, 모두 200), 관리자 상담 기록지 338px 폭에서 내부 넘침 0, 진단 상세 닫기 배경 투명, 로드맵 AI 검토 카드 제거와 생성 패널 AI 분석 10줄 제한을 확인했다. 확인 화면의 실패 요청·콘솔 오류/경고 없음. 비교과 목록 응답 약 1.38MB는 남아 있으며 부하 시험이나 응답시간 개선율은 측정하지 않았다. 실제 상담 저장 직후 코멘트 갱신·AI 생성은 서버에서 실행하지 않았다.
- 복구 자료는 `/opt/dreamcatch/ai/counsel-release-20261013/`의 `before.dump`, compose 백업과 `rollback.sh`이다. 코드 롤백은 직전 API `care7-bootstrap-20261013`, 웹 `care7-final-20261013`으로 되돌리며 추가된 126 컬럼과 업무 기록은 유지한다. 읽기 전용 API 컨테이너의 감사 자료는 tmpfs에 스트림으로 전달했고 임시 소유자 비밀 파일은 제거했다.

## 2026-10-13 학생 페이지별 데이터 조회 — 로컬 검증 완료, CentOS 미배포

- 학생 공통 부팅은 인증·프로필·메타데이터·진단·상담 신청·로드맵·알림 요약만 조회한다. 이 데이터는 GNB, StageGate, 연도별 접근 판정의 기존 계약에 필요하다. 관리자 초기화는 기존 역할별 조회를 유지한다.
- `shared/studentPageData.ts`와 학생 라우트 loader가 비교과 목록/찜, 채용 목록/찜/지원, 자소서, 상담사/교수/시간표, 공지, 팝업, 라운지/STAR 성장 자료를 필요한 화면 진입 전에 적재한다. 이미 자체 조회가 있는 상세·조사·일지·미션 등은 해당 로더를 유지한다. 동시 조회는 합치고 재방문은 재조회하며 실패는 페이지 재시도로 복구한다.
- 진로·심리 상담의 모듈 최상위 상담사 배열을 렌더 시점 조회로 변경했다. 지연 조회 전에 빈 배열이 고정되던 문제를 Chrome에서 발견하고 수정했다. 비교과 상세 직접 진입은 해당 공고 1건과 찜·학과 정보만 읽고 로딩/실패 상태를 표시한다.
- 같은 로컬 신규 학생의 `/v2/growth/program` 새로고침: 초기 API 29→9건, API 응답 본문 합계 2,164,917→1,263,487바이트(브라우저 decodedBodySize, 압축 전). 기존 잠금 안내와 권한 판정 유지. 비교과가 열린 기존 fixture에서도 목록 6개 표시 확인. 열린 계정은 로드맵 이벤트 조회가 추가돼 초기 10건이다.
- Chrome MCP 실제 화면/API: 비교과 목록→상세→새로고침, 다른 메뉴→비교과(SPA 진입 시 목록·찜 2건), 채용 목록·자소서·공지, 진로/심리/교수 상담과 상담 기록, 홈·라운지, 관리자 진단 관리 진입 확인. 비교과 상세는 전체 목록 없이 공고 단건 1회 조회. 정상 확인 화면의 관련 요청은 200, 콘솔 오류/경고 없음. 브라우저에서 비교과 조회를 한 번만 503으로 대체한 실패 검증은 재시도 후 실제 API 목록으로 복구했으며, 다음 탐색에서 대체를 제거했다.
- 별도 진단 화면 확인에서는 기존 외부 결과 import 경로가 2건 502(`진단 결과 연동 설정이 준비되지 않았습니다.`)를 반환했다. 로컬 외부검사 연동 설정 제약으로 남아 있으며 이 작업에서 연동 설정이나 진단 로직을 수정하지 않았다.
- 자동 회귀 9개(학생/관리자 부팅, 인증 실패, 페이지 선택, 이동·재방문, 동시 중복, 실패 재시도)와 변경 코드 ESLint, Docker TypeScript/Vite 빌드 통과. `compose.yaml` + `compose.ai.yaml`의 web만 빌드·교체해 healthy 확인. 이번 변경은 API/DB/마이그레이션 변경이 없어 DB 갱신은 수행하지 않았다. 기존 Vite configLoader·큰 청크 경고는 유지된다.
- 비교과 목록 자체 약 1.1MB와 메타데이터 약 150KB는 남아 있다. 측정 중 API 응답은 수십~수백 ms로 변동했고 컨테이너 교체 직후 약 0.5초 응답도 관찰돼 응답시간 개선율은 주장하지 않는다. 서버 처리·DB 시간 분해나 동시사용자 부하 시험은 수행하지 않았다. CentOS 웹 배포는 아직 수행하지 않았다.

## 2026-10-13 요청 테스트 계정 — 로컬·CentOS DB 등록 완료

- 기존 로그인·학사 조회 구조를 사용한 데이터 이관이다. `backend/scripts/register_test_student.sql`에 등록값을 psql 변수로 전달하며 학생 식별자·프로필은 저장소에 넣지 않는다. 조직 코드 확인·신원 충돌 방지·트랜잭션·롤백 시연·중복 실행 검증을 포함한다. 진단·상담·유형·로드맵 자료는 생성하지 않는다. 새 스키마 마이그레이션은 없다.
- 격리 DB 관련 테스트 11개 통과. 로컬 DB 백업 `_workspace/test-student-20261013/before-local.dump` 후 롤백 시연→등록→재실행 INSERT 0 확인. 서버도 같은 SQL의 체크섬 확인 후 DB 백업→롤백 시연→등록→재실행 INSERT 0. 복구 자료 `/opt/dreamcatch/ai/test-student-20261013-043950/`의 `before.dump`, SQL·적용 로그에 보관했다. 기존 업무 데이터와 환경별 비밀은 유지한다.
- 로컬·서버 Chrome 학생 로그인 HTTP 200, 학과·학년·평점·성별의 요청값 일치 및 관리자 학사 조회 1건 확인. 새 학생 홈페이지와 기존 계정의 빈 이력 처리 검증 완료. 계정은 테스트 fixture로 표시돼 있다. 학사 전체 스냅샷 교체 시 미러용 프로필이 제거될 수 있어 동일 데이터 스크립트로 복원하며, fallback 로그인은 유지된다.
- 이번 서버 작업은 DB 계정 등록이다. 기존 API/웹 이미지와 서버 스키마 마이그레이션 123은 유지하며, 앞선 로컬 기능/UI 변경의 서버 배포 상태는 그대로 미배포다. 로컬 DB를 서버에 복원하지 않았다.

## 2026-10-13 재응시 요청 안내 높이 축소 — 로컬 완료, CentOS 미배포

- 안내 문구 오른쪽에 재응시 요청 버튼을 한 줄로 배치하고 세로 중앙 정렬했다. 문구/버튼 12px, 박스 여백 8px 10px, 버튼 여백 3px 7px로 축소했다. 요청 API·권한·대기 상태는 유지한다.
- 로컬 Docker 웹 TypeScript/Vite 빌드·기동 완료. Chrome 390px에서 안내 높이 87→42.8px, 버튼 33.5→24.8px, 문구 오른쪽 버튼·세로 중앙 정렬·가로 넘침 없음·콘솔 오류/실패 요청 없음 확인. 승인 대기의 긴 안내도 좁은 화면 안에서 배치된다. CentOS 미배포.
- 추가 사용자 지시로 요청 버튼을 `mint-soft` 배경·`mint-ink` 글자의 초록 계열로 변경하고 테두리를 제거했다. 테두리 두께만큼 여백을 보정해 버튼/박스 높이는 24.8/42.8px로 유지했다. Docker 빌드·Chrome 실제 배경/글자·테두리 0px 확인, 오류·넘침 없음. 이 변경도 CentOS 미배포.

## 2026-10-13 승인된 재응시의 기존 결과 조회 복구 — 로컬 완료, CentOS 미배포

- 원인: C-CORE 완료 결과와 유효한 저장 AI 코멘트가 DB에 있는데도 학생 카드의 재응시 APPROVED 조건이 `preferStored=false`로 외부 조회를 강제하고 승인 미소비 상태이면 결과를 잠갔다. 관리자 결과는 저장 DB를 읽어 정상이며, 학생 경로만 외부 502로 실패했다.
- 일반 카드 확인·결과보기는 승인 유무와 관계없이 DB 우선 조회를 사용한다. 재응시 권한과 가이드는 유지하고 기존 결과 열람으로 승인을 완료 처리하지 않는다. 새로운 결과 갱신은 기존 개별 페이지의 「새응시결과확인」을 사용한다. PROCESS.md의 앞선 '승인 시 카드에서 외부 갱신' 규칙을 이 동작으로 대체했다. 백엔드·DB·마이그레이션 변경 없음.
- 관련 회귀 26개 통과. 추가 회귀는 APPROVED 중에도 저장 결과 조회가 검사기관에 연락하지 않으며 결과와 승인이 유지됨을 검증한다. 로컬 Docker 웹 TypeScript/Vite 빌드·반영 완료.
- Chrome 해당 학생 로그인→카드→개별 C-CORE 결과보기 실제 검증: 카드 Core/C3 조회 각각 200/19ms, 200/11ms, C-CORE 그래프·점수표·저장 AI 코멘트 표시, 콘솔 오류/실패 요청 없음. 결과 1건 및 APPROVED 상태 유지. 학생 기록·개인정보는 이 문서에 남기지 않았다.
- 명시적인 추가 외부 조회는 자동 승인 검토가 학생 식별자의 외부 전송 가능성을 이유로 거부했다. 이를 우회하지 않고 DB 조회만으로 복구·검증했다. 실제 신규 외부 결과 수신은 미검증이며 CentOS에는 이번 수정과 앞선 연도별/두 버튼/검사별 요청 변경도 미배포다.

## 2026-10-13 검사시작 호버·검사별 재응시 요청 — 로컬 완료, CentOS 미배포

- 응시 완료 후 재응시 권한이 없는 검사시작에 블러를 표시하고 호버·포커스·터치에서 안내와 재응시 요청 버튼을 연다. C-3 등 후속진단은 해당 진단을 요청한다. `/diagnosis/retake-request`가 선택적 `testId` 본문을 받도록 확장했으며 기존 본문 없는 Core 호출은 유지한다. 본인 응시 이력 검사·학생 잠금·검사별 열린 요청 UNIQUE·상담사 알림을 재사용한다. 중복 요청은 추가 행/알림을 만들지 않는다. 신규 스키마·마이그레이션 없음.
- 관련 격리 DB 회귀 25개 통과(검사별 신청·승인·완료, C3/CORE 동시 중복 방지, 입력·권한 검사, 연도별 자격·기존 결과 조회). Docker API·웹의 TypeScript/Vite 빌드 및 로컬 기동 완료.
- Chrome 검증은 회귀 DB `dc_regression_20261013020412_ecd1bf_test`에 연결한 별도 임시 API·웹에서 수행했다. C3 실제 hover에서 안내가 나타나고, 클릭 요청 201/35ms/770B → C3 PENDING 1건·상담사 알림 8건, 승인 API 200/49ms → 승인 후 검사시작 활성화·응시 URL 조회 200/31ms를 확인했다. 모바일 390px 터치 안내와 가로 넘침 없음도 확인했다. 로컬 업무 DB에 테스트 요청을 넣지 않았다. 검사기관 결과 조회의 기존 502는 남아 있어 실제 새 외부 결과 수신은 회귀 테스트로만 확인했다. 임시 컨테이너는 검증 후 제거했다.
- 코드·로컬 Docker만 반영했으며 CentOS 미배포다. 직전 연도별 자격 변경(124·125)과 두 버튼 변경도 서버 배포가 필요하다. 서버 재기동·접속 확인 후 전체 API·웹과 누락 마이그레이션을 함께 배포해야 한다.

## 2026-10-13 진단 카드 두 버튼 — 로컬 완료, CentOS 미배포

- 카드별 검사시작·결과보기를 함께 표시한다. 기존 응시 권한은 유지하며, 페이지 진입과 검사 후 포커스 복귀에서 DB 우선/외부 결과 조회로 결과보기 상태를 결정한다. 승인 재진단은 새 외부 결과를 확인한다. 결과 없음은 블러·잠금, 조회 실패는 같은 버튼으로 재시도한다. 단일 버튼을 기억하던 sessionStorage 로직은 제거했다. 백엔드·DB·마이그레이션 변경 없음.
- TypeScript/Vite 및 로컬 Docker 웹 빌드·기동 완료. 격리 DB 회귀 `hrtest_import or diagnosis_retake` 18개 통과. Chrome 실제 페이지에서 두 버튼과 권한 처리를 확인했다. 로컬 검사기관 연동은 502(14~84ms)를 반환해 실패 재시도 상태를 확인했으며, 실제 신규 외부 결과 수신은 이번 검증에서 확인하지 못했다.
- 브라우저 전용 응답으로 결과 있음/없음, 검사 후 복귀 시 잠금 해제, 승인 재진단의 이전 결과로 완료하지 않기, 결과보기 클릭 후 개별 결과 경로 이동을 확인했다. 모바일 390px 두 버튼·잠금 아이콘·블러 표시와 가로 넘침 없음을 확인했다. 결과 확인 뒤 포커스 재진입은 추가 결과 조회 0회였다. 정상 fixture 흐름 콘솔 오류·실패 요청 없음. fixture는 검증 후 제거했다. 업무 데이터에 테스트 진단을 추가하지 않았다.
- CentOS에는 아직 미배포다. 직전 연도별 완료 자격 변경도 미배포이므로 함께 배포할 때 API·웹과 124·125 마이그레이션을 포함해야 한다. 서버는 사용자의 종료 요청으로 shutdown을 실행했던 상태이며 재기동·접속 확인이 선행돼야 한다.

## 2026-10-12 CARE7+ 연도별 완료 자격 — 로컬 검증 완료, CentOS 미배포

- 사용자 확정: 연중 선택 재진단은 기존 메뉴 접근을 유지하고 안내만 표시한다. 2027-01-01부터 매년 한국 시간 1월 1일에 Core→해당 유형 후속진단→CARE7+ 상담 완료→새 로드맵 확정이 필요하다. 이전 진단·상담·로드맵·참여 기록은 삭제하지 않으며 `/v2/records`에서 조회한다.
- migration 124는 학생/연도별 완료 자격을 저장한다. 한번 얻은 해당 연도 자격은 재진단 승인·유형 변경·로드맵 초안 재생성으로 취소하지 않는다. 2026년은 기존 완료 이력을 인정한다. 125는 마이페이지에 기록 메뉴를 추가한다. 로컬 DB 백업 후 두 마이그레이션 적용 완료, 서버는 아직 123이다. 이미지 롤백 시 추가 테이블과 기록은 보존한다.
- 격리 DB `dc_regression_20261012065732_5823b2_test`: 관련 회귀 76개 통과. 연중 접근 유지, 2027/2028 갱신, 한국 시간 자정 경계, 단계별 완료, 과거 상담의 재사용 차단, 필수 진단과 무관한 추가 검사 허용, 타 학생 기록 접근 차단을 확인했다. 더 넓은 로드맵 검사에서 나온 기존 실패 3개는 변경 전 `c6fe09f`에서도 동일하게 재현했다(학생 범위 권한 2개, live provider 재진단 상담 기준 1개).
- 로컬 Docker API·웹 및 TypeScript/Vite 빌드 통과. Chrome 실제 기록 페이지/API는 HTTP 200, 19ms, 1,329B였고 모바일 390px 카드·진단 이력 링크·로드맵 펼치기와 콘솔 오류/실패 요청 없음을 확인했다. 연도별 메뉴·가이드는 브라우저 응답 fixture로 확인했으며 운영 시계나 업무 데이터를 바꾸지 않았다. 열린 화면도 연도 변경 응답 수신 시 새로고침 없이 잠긴다. 연도 판단 자체와 서버 접근 제어는 격리 DB 테스트로 검증했다. fixture는 검증 후 해제했다.
- CentOS 배포 시 새 API와 웹을 함께 배포하고 서버 DB 백업 후 124·125를 적용해야 한다. 전체 회사용 API 이미지와 release parity로 소스·마이그레이션·DB 구조를 대조한다. 아래 진단 UI 서버 배포 완료 기록은 이 연도별 변경의 배포 완료를 의미하지 않는다.

## 2026-10-12 진단 화면 누적 변경 서버 배포 완료

- `6223e60`부터 `e6c38f9`까지의 진단 UI 변경을 `dreamcatch-web:diagnosis-ui-final-20261012`로 배포했다. 아래 과거 미배포 기록은 이 배포로 해소됐다. 진단별 표 색상, 전체 이력 실제 축명·진단 전환, 눈금 숫자 제거, 개별 축 14px, 여유 폭 기반 줄바꿈, 설명 문구와 전체 이력 중복 배너 제거를 포함한다.
- 로컬 Docker 빌드·Chrome 검증을 마친 산출물로 회사용 웹 이미지를 만들고 웹만 교체했다. 웹 healthy, API·DB 컨테이너 ID 유지. 최신 로컬 대조 자료로 배포 전후 애플리케이션 65개 파일·마이그레이션 123개·DB 구조 MATCH를 확인했다. 업무 데이터·환경별 비밀·마이그레이션 변경 없음.
- 서버 Chrome: 관리자 C3/Core 전체 이력 전환, 실제 축명 14px 및 긴 단어 한 줄 표시, 진단별 표 색상, 관리 표·중복 배너·눈금 숫자·설명 문구 제거 확인. 이력 HTTP 200, 29ms, 전송 1,730B. 학생 390px 모바일 전체 이력에서 축명 SVG 내 포함·페이지 넘침 없음, 이력 부팅/페이지 조회 각각 200 84ms/13ms. 학생 개별 결과도 축 14px 확인. 확인한 화면의 실패 요청·콘솔 오류/경고 없음.
- 아카이브 SHA256: `d46a0b4d34f2773dcb8bf696a208aecca8be4a45bb89fa7f6f69455ce1d392d5`. 서버와 로컬 배포 이미지의 HTML 해시 일치: admin `ae1e7414f3a6f77a5fcf99450973bb9247db63b3af67664c6cfdc364bdd446f2`, v2 `edef22e11f6f17e626913594b9ff22f4a46bba451d36d8fb92748a9eb90ed7b3`.
- 복구 자료: `/opt/dreamcatch/ai/diagnosis-ui-final-20261012/compose.before.yaml`, `rollback.sh`. 이전 웹 `dreamcatch-web:diagnosis-history-compare-20261012`로 웹만 복구할 수 있다.

## 2026-10-12 전체 이력 전환 화면·그래프 축소

- 관리자 전체 이력 모드에서 재응시 허용·응시 이력 영역을 숨기고 돌아가기 버튼 오른쪽에 진단별 전환 버튼을 배치했다. 저장된 결과가 있는 검사만 선택하며 선택 표시와 결과 이력이 함께 바뀐다. 복귀하면 관리 카드·회차 표가 복원된다.
- 공용 진단 그래프와 기존 진단 결과 그래프에서 눈금 숫자 렌더를 제거했다. 공용 그래프 최대폭 560→420px, 좁은 결과 카드 최대폭 540→380px 및 폭 90%, 축 글자 12→11px/전체 이력 16→14px로 축소했다. 점수표·격자·평균 기준선·AI 계약은 유지했다.
- Docker TS/Vite 421모듈 빌드 및 로컬 웹 반영 완료. Chrome 관리자 전체 이력에서 관리 카드/표 0개, 진단 전환 버튼 2개, C3↔Core 전환과 복귀 정상. 이력 조회는 전환 전후 1회 유지(200, 20ms, 7,967B). 카드 그래프 폭 380px, 눈금 숫자 0개. 학생 C3 전체 이력 390px 모바일에서 실제 축명 5개가 SVG 안에 포함되고 눈금 숫자·가로 넘침 없음, 단일 결과에서도 눈금 숫자 없음 확인. 정상 흐름 실패 요청·콘솔 오류/경고 없음.
- API·DB 변경 없음. 이번 변경과 앞선 진단별 표 색상·실제 축명 수정은 CentOS 미배포 상태다. 기존 Vite configLoader 및 청크 크기 경고는 유지된다.

## 2026-10-12 진단별 표 색상·이력 그래프 축명 보완

- 공용 `DiagnosisResultReport` 표 헤더를 진단별 강조색 계열로 변경했다. 관리자처럼 학생 전용 색상 토큰이 없는 화면에도 동일 팔레트를 제공한다. 전체 이력의 `DiagnosisRadar`는 실제 축명을 줄바꿈해 표시하고 숫자와 아래 축명 목록을 제거한다. 점수·축의 의미·AI/API/DB 변경 없음.
- 로컬 Docker TS/Vite 421모듈 빌드 및 웹 갱신 완료. Chrome에서 C3 단일 결과·전체 이력·관리자 전체 이력의 초록 계열 헤더와 그래프, C-CORE의 보라 계열 헤더를 확인했다. 390px 학생 C-CORE/C3 이력의 실제 축명 각 5개, 숫자/축명 목록 0개, SVG 안에 축명 전체 포함, 페이지 가로 넘침 없음. 관리자 이력 HTTP 200 32ms/7,967B, 정상 화면 실패 요청·콘솔 오류/경고 없음.
- 브라우저의 이전 HTML 캐시 때문에 Core 진입에 구버전이 한 번 표시됐으며 캐시를 무시한 새로고침 후 새 번들 적용을 확인했다. Vite의 기존 configLoader 및 큰 청크 경고는 유지된다. 이번 표시 보완은 로컬 반영 상태이며 CentOS에는 아직 배포하지 않았다.

## 2026-10-12 회차 선택·전체 결과 이력 검증 및 CentOS 배포

- 관리자 진단 관리 표를 검사별 회차 선택으로 구성하고 결과 컬럼 다음에 전체 이력 버튼을 추가했다. 학생 상세 결과 팝업에도 같은 회차 선택·이력 비교를 연결했다. 학생 결과 페이지 버튼은 `/v2/diagnosis/employment/:testId/history`로 이동한다.
- `DiagnosisHistory`·`DiagnosisAttemptSelect`를 공용으로 사용한다. 회차별 그래프·영역점수는 기존 결과 컴포넌트 그대로, AI 코멘트는 기본 접힘·최초 펼침 시 조회한다. 학생 외부검사의 실제 제공기관 결과 필터와 API 권한을 유지했다. API·마이그레이션 변경 없음.
- TypeScript 및 로컬 Docker TS/Vite 빌드 통과(421개 모듈). `compose.yaml` + `compose.ai.yaml` 웹만 갱신했다. 기존 Vite 미래 configLoader 호환성과 500KB 초과 청크 경고는 남아 있다.
- Chrome MCP 실제 저장 결과: 관리자 진단 관리의 회차 선택 2개, 전체 이력 그래프와 기본 접힘, 팝업 폭 1,040→1,680px 확인. 이력 HTTP 200 27ms/7,967B, 최초 펼침 AI 조회 200 61ms/5,191B. 관리자 학생 상세 팝업의 회차 선택·그래프·전체 이력도 확인했다.
- 학생 로그인 후 실제 결과 페이지에서 `새 응시 결과 확인` 오른쪽 버튼→전체 이력→복귀, 직접 진입·새로고침, 실제 저장 AI 코멘트 조회를 확인했다. 390px 모바일에서 페이지 가로 넘침·표 잘림 없음.
- 여러 회차는 DB를 변경하지 않는 브라우저 응답 대체로 검증했다. 1~3회차 각각 그래프·표 표시, 1↔3회차 선택, 진행 중 4회차의 결과 보기 비활성화, 1280px 관리자/390px 학생의 비교 영역 좌우 스크롤, AI 기본 요청 0회·펼친 회차만 1회·재펼침 추가 요청 없음 확인. 합성 회차는 서버에 없으므로 AI 응답도 검증용 빈 결과를 사용했고 실제 1회차 AI는 원본 API로 별도 확인했다. 임시 조회 실패→재시도 복구도 브라우저에서 확인했다.
- 검증용 응답 대체를 제거하고 원본 API 화면으로 복원했다. 정상 동작 검사에서 실패 요청·콘솔 오류/경고 없음.
- 사용자 요청 후 코드 `988a62b`를 CentOS 웹 `dreamcatch-web:diagnosis-history-compare-20261012`로 배포했다. 웹 healthy, API·DB 컨테이너 ID 유지, 배포 전후 `release_parity.py`의 application/migrations/schema MATCH 확인. 운영 업무 데이터와 환경별 비밀, 마이그레이션 변경 없음.
- 서버 Chrome: 관리자 회차 선택 2개·선택 결과·전체 이력·기본 접힘·AI 펼침 정상. 1440px 화면에서 팝업 폭 1040→1376px, 가로 넘침 없음. 이력 HTTP 200 22ms/7,754B, AI 200 16ms/5,191B. 학생 로그인 후 전체 이력 직접 진입·그래프·기본 접힘과 390px 모바일 표 잘림/가로 넘침 없음 확인. 정상 화면 실패 요청·콘솔 오류/경고 없음. 다중 회차 변경 동작은 위 로컬 브라우저 검증을 따르며 운영에 검증용 결과를 추가하지 않았다.
- 복구: `/opt/dreamcatch/ai/diagnosis-history-compare-20261012/compose.before.yaml` 및 `rollback.sh`, 이전 웹 `dreamcatch-web:diagnosis-modal-style-20261012`. 이미지 아카이브 SHA256 `4e7e4ca08762355a0dcccd2d13d0de35f41fd42287dffc1afdc81fce52eac478` 전송 전후 일치. 서버 실행 `admin.html` SHA256 `bb7affa1fb5c0b63d4b89b21dc2eadef6b1266126ace26d7e3a332245647b49c`, `v2.html` SHA256 `70d31b6ed56fe6eb5ce7c1a7600db0d0082c3695e8a74f1665914296eddef7f7`도 배포 이미지와 일치.

## 2026-10-12 진단 관리 팝업 디자인 배포

- Claude 작업 `diagnosis.manage-modal-style-20261012`, 코드 `2339807`을 로컬 Docker 및 CentOS 웹에 반영했다. 진단 관리 버튼 테두리·아이콘, 재응시 카드, 안내 배너, 이력 선택 강조 및 `보는 중` 표시를 포함한다.
- 로컬 `.env.docker.local`과 `compose.yaml`·`compose.ai.yaml`로 웹 TypeScript/Vite/Docker 빌드 및 기동 성공. Chrome MCP에서 버튼 11개, 카드·이력 각 2개, 결과 그래프, 선택 표시와 가로 넘침 없음을 확인했다. 관련 API 모두 200, 목록/메타데이터 512/509ms, 이력 33ms, 콘솔 오류·경고 없음. 기존 Vite 설정 호환성 및 큰 청크 경고는 남아 있다.
- 서버 웹 이미지 `dreamcatch-web:diagnosis-modal-style-20261012` 정상 실행(healthy). 기존 CentOS 호환 웹 이미지를 기반으로 로컬 검증 산출물을 포함했다. API·DB 컨테이너 ID는 배포 전후 동일하며, `release_parity.py`로 코드·마이그레이션 123개·DB 구조 일치를 재확인했다. 마이그레이션이나 업무 데이터 변경은 없다.
- 서버 Chrome MCP에서도 목록 버튼, 재응시 카드·이력 각 2개, 결과 그래프와 선택 강조가 정상이다. 관련 API 모두 200, 목록/메타데이터 각 1회 415/413ms(1,108/764B), 이력 68ms(2,030B). 실패 요청·콘솔 오류·경고·가로 넘침 없음. 실제 재응시 승인(쓰기)은 실행하지 않았다.
- 백업·복구: `/opt/dreamcatch/ai/diagnosis-modal-style-20261012/compose.before.yaml`, `rollback.sh`. 이전 웹 `dreamcatch-web:diagnosis-retake-20261012`로 복구한다. 아카이브 SHA256 `b4e1f349f0725eb3f078b8fbb01b61e042c0521fdc0fe8907516f7a7cf58af22` 전송 후 일치 확인. 서버 `admin.html` SHA256 `f84274c1e417c528fe09f76b2461daa95f09faeb0661b6cd69c36bc3865bae43` 및 `v2.html` 체크섬이 배포 이미지와 일치한다.

## 2026-10-12 진단 관리·재응시 검증 및 CentOS 배포

- `/admin/diagnosis/manage`: 진단 응시 학생 목록, 요청 대기 필터, 회차별 결과 팝업과 재응시 승인. 기존 학생 목록을 재사용하고 진로·심리상담사 공용 권한을 적용했다.
- 학생 재검사 요청·알림·1회 승인, 로드맵 실제 완료 비율 50% 자동 관문, 새 Core 유형 후속진단과 상담·로드맵 안내를 연결했다. 이전 상담으로 새 재진단 주기를 건너뛰는 로드맵 생성은 서버에서 거절한다.
- 신규 마이그레이션 121~123은 격리 DB와 백업 후 로컬 DB에 적용했다. `npm run docker:up`의 빌드→백업→마이그레이션→기동 절차 및 최종 API/웹 추가 빌드가 성공했다. 적용된 파일은 변경하지 않았다.
- 격리 DB 관련 회귀 67개 통과. 이후 로드맵 우회 차단을 추가해 해당 진단·상담·로드맵 회귀 29개가 다시 통과했다. 중복 동시 요청·서로 다른 상담사의 동시 승인, 반올림 50%/실제 49.5% 경계, 이전 C2 이력 보존과 T3/C3 개방을 포함한다.
- Chrome MCP: 로컬 Docker 목록·메뉴·회차 결과 팝업, 격리 테스트 DB 웹의 학생 로그인→요청→심리상담사 승인→학생 응시 가능, 자동 관문 안내와 T3 후속진단 전환 확인. 자동 관문·Core 결과 전환은 격리 DB의 합성 자료로 검증했으며 검사기관에서 실제 문항을 제출하지 않았다. 관련 요청 HTTP 200/201, 최종 화면 콘솔 오류·경고 없음. 목록/메타데이터 각 1회, 초기 651/638ms(4,599/764B), 별도 재조회 346/337ms, 승인 후 응시 권한 API 26ms. 서버 처리·DB 시간과 분리한 성능 개선 주장은 하지 않는다.
- 복구는 이전 API/웹 이미지로 되돌리고 신규 요청 이력 테이블은 보존한다. 기존 진단 결과·로드맵 이력을 삭제하거나 로컬 테스트 DB를 서버에 복원하지 않는다.
- 사용자 승인 후 코드 `3e4da35`를 CentOS에 배포했다. API/웹 이미지는 `dreamcatch-{api,web}:diagnosis-retake-20261012`; API는 `backend/Dockerfile.company`, 웹은 기존 CentOS 호환 이미지에 로컬 검증 산출물을 포함했다. 다른 서비스와 DB 컨테이너는 유지했다.
- 서버 백업·복구 위치: `/opt/dreamcatch/ai/diagnosis-retake-20261012/`. `before.dump`는 `pg_restore --list`로 확인했고 기존 Compose, 이미지명, DB 컨테이너 ID, 배포 전후 parity 자료와 `rollback.sh`를 보관했다. 기존 120개 마이그레이션 체크섬 일치 후 121~123을 한 트랜잭션으로 적용했다. 로컬 DB·학생 자료·비밀정보를 서버에 복원하지 않았다.
- `release_parity.py --reference` 결과 **application, migrations, schema MATCH**: 애플리케이션 65개 파일·마이그레이션 123개 및 DB 구조 일치. 서버 API/웹 healthy, API 로그의 traceback/HTTP 5xx 없음. 웹 `v2.html`·`admin.html` 체크섬도 배포 이미지와 일치했다.
- 서버 Chrome MCP: 시연 로그인 후 심리상담사 진단 관리 목록 11행, 진단 유형→진단 관리→학점 컬럼 순서, 이력 팝업·결과 보기·요청 대기 필터 확인. 관련 API 모두 200, 목록/메타데이터 각 1회 387/377ms(1,108/764B), 학생 진단 이력 30ms(1,071B), 대기 필터 297ms(351B). 가로 넘침과 콘솔 오류·경고 없음. 서버에서는 학생 재응시 권한을 임의로 변경하거나 검사기관 문항을 제출하지 않았으며, 요청→승인·자동 관문·유형 전환의 변경 동작 검증은 위 격리 DB 결과를 따른다.
- 진로상담사로 전환한 뒤에도 진단 관리 메뉴·목록 11행과 메타데이터/목록 HTTP 200(364/348ms), 콘솔 오류·경고 없음을 확인했다.
- 기존 공통 초기 로딩에서 프로그램 약 774KB·채용 약 483KB 응답이 관찰됐다(211/169ms). 진단 목록의 중복 호출은 없었다. 공통 초기 로딩 최적화와 검사기관 실제 재응시는 이번 배포 검증 범위에 포함하지 않았다.
- 배포 이미지 묶음 SHA256: `b2255937c05933803385ed034899fcbe2b9d91723ba8cc4e5640bab0db15249e`. 서버 전송 후 일치를 확인했다.

코드를 로컬에서 수정하고 로컬 검증을 통과한 뒤 CentOS7에 배포한다.
로컬 환경 구성 명령은 CentOS에 접속하거나 배포하지 않는다.

## 구성

| 구성 요소 | 로컬 검증 환경 |
|---|---|
| 웹·FastAPI·PostgreSQL | 로컬 Docker, 웹 `http://127.0.0.1:8080` |
| 생성 LLM | 기존 GPU 서버 `192.168.0.230:11435` |
| RAG·Qdrant·SearXNG | 로컬 Docker 전용 서비스·볼륨·인증키 |

생성 요청은 GPU 서버의 연산 자원을 공유하므로 운영 생성 요청과 겹치면 느려질 수 있다.
생성 결과는 요청한 환경의 PostgreSQL에 저장한다. 로컬 학생·결과가 CentOS DB에 저장되지 않는다.
RAG에는 저장소의 검토된 `deploy/rag/corpus.json`을 색인하며 학생 개인정보를 색인하지 않는다.
RAG·Qdrant·검색 서비스에는 호스트 공개 포트를 만들지 않는다.

## 기동·업데이트

첫 PC에서는 `npm run docker:bootstrap`으로 DB·기본 인증 파일을 준비한다.
`.env.docker.local`에 다음을 지정하면 AI 서비스를 함께 사용한다. 파일은 Git 제외 대상이다.

```ini
DC_LOCAL_AI_ENABLED=true
DC_LOCAL_LLM_API_URL=http://192.168.0.230:11435/v1/chat/completions
DC_LOCAL_LLM_MODEL=qwen3.8-27b-chat
```

```powershell
npm run docker:up
npm run docker:ps
npm run docker:logs
```

`docker:up`은 빌드 → DB 기동 → `_workspace/db-backups` 백업 → 마이그레이션 → 서비스 기동을 수행한다.
마이그레이션이 실패하면 새 API 기동 단계로 넘어가지 않는다. 시드는 다시 실행하지 않는다.
DB만 갱신하려면 `npm run docker:migrate`를 사용한다. `docker:down`은 볼륨을 삭제하지 않는다.
로컬 전용 인증키는 `deploy/secrets/*_local`에 자동 생성되며 Git에 넣지 않는다.

GPU 서버가 꺼져 있거나 사내망에 접속할 수 없으면 실제 생성은 실패할 수 있다.
이미 저장된 AI 코멘트는 로컬 DB에서 계속 조회할 수 있다.
외부 진단 API의 허용 IP 조건은 별개다. 로컬에 API 키를 복사하는 것만으로 호출이 허용되지 않으며,
현재 로컬 AI 설정은 HRTest 운영 인증키를 복사하거나 외부 검사 결과를 임의 생성하지 않는다.

## 변경 검증과 배포

1. 로컬 코드·새 마이그레이션을 작성한다. 이미 적용된 마이그레이션은 수정하지 않는다.
2. 격리 테스트 DB에서 관련 회귀 테스트를 실행한다. 예: backend 폴더에서
   `.venv/Scripts/python.exe scripts/run_regression.py -k 'ai_comment or chatbot or hrtest or roadmap_generator or empty_student_profile'`.
3. `npm run docker:up`으로 로컬 실행 환경을 갱신하고 Chrome에서 해당 학생·역할의 화면과 실제 API를 확인한다.
4. 실제 AI 변경은 생성·DB 저장·새로고침 복원·권한·실패 동작을 확인한다. 네트워크 시간과 모델 처리 시간을 구분한다.
5. 검증된 변경으로 배포 이미지를 준비한다. CentOS DB 백업과 적용 이력·스키마 호환성을 확인한 뒤 필요한 마이그레이션만 적용한다.
6. CentOS 환경 설정과 비밀을 유지하며 API·웹 등 해당 서비스만 교체하고 동일 동작을 재검증한다.

2026-10-08에 서버 DB 복사본에서 검증한 뒤 CentOS에 누락 마이그레이션 110~113을 적용했다.
서버와 로컬의 적용 이력은 001~118로 일치하며, 이전 운영 문서의 110~113 제외 지침은 해소됐다.
전체 백엔드 소스와 마이그레이션을 포함하는 `backend/Dockerfile.company`를 사용한다.
`backend/Dockerfile.ai-company`는 과거 부분 배포용이며 신규 배포에 사용하지 않는다.
CentOS 호환 런타임과 의존성도 확인하고, 회사용 이미지를 로컬 운영 DB 복사본에서 검증한다.

## 서버 기준으로 로컬 맞추기와 배포 일치 검증

- 사용자 확정: 서버를 업무 데이터의 기준으로 삼는다. 로컬 업무 데이터를 서버에 덮어쓰지 않는다.
- 새 기능 개발 중에는 로컬 코드·스키마가 먼저 바뀔 수 있다. 배포 완료 시에는 검증한 릴리스의
  코드·마이그레이션·스키마를 서버와 맞춘다. 서버의 접속 설정·비밀은 로컬에 복사하지 않는다.
- 서버 스냅샷을 로컬에 반영할 때는 기존 로컬 DB와 업로드 파일을 먼저 백업한다.
  서버 DB는 새 로컬 DB에 복원해 검증한 뒤 실행 DB로 전환한다. 시드를 다시 넣지 않는다.
  `dc.file_object`의 실제 업로드 파일도 함께 반영한다. 운영 데이터·덤프·파일은 Git에 넣지 않는다.
- 두 환경은 별도 DB이므로 이후 로그인·검사·신청·개발 작업으로 업무 데이터가 달라질 수 있다.
  데이터 일치는 서버 스냅샷 시점 기준이며 실시간 양방향 복제를 뜻하지 않는다.
- 스키마 소유자 권한과 해당 환경의 비밀 파일을 사용해 다음 읽기 전용 검증을 실행한다.
  출력에는 코드·스키마 해시와 테이블별 건수·해시만 포함되며 원문 데이터는 포함하지 않는다.

```powershell
# backend 디렉터리에서, DC_DB_*는 검사할 환경으로 지정한다.
.venv/Scripts/python.exe scripts/release_parity.py --output ../_workspace/server-release.json
.venv/Scripts/python.exe scripts/release_parity.py --reference ../_workspace/server-release.json
# 같은 서버 스냅샷을 복원한 직후 데이터까지 비교하려면 양쪽에 --data를 추가한다.
```

비교가 실패하면 코드·마이그레이션·스키마 중 어디가 다른지 해결한 뒤 배포 완료로 판단한다.
적용된 마이그레이션 파일을 수정하거나 이력을 지워 차이를 숨기지 않는다.
전체 테이블 해시는 운영 데이터 규모와 부하를 고려해 스냅샷 검증에 사용한다.

### 2026-10-08 일치 검증과 복구 기준

- 서버 API: `dreamcatch-api:parity-20261008`, 웹: `dreamcatch-web:lounge-ai-comment-20261007`.
  API에 전체 백엔드를 포함했고 110~113만 새로 적용했다. 다른 적용 파일의 체크섬 변경은 없었다.
- 새 격리 DB의 관련 회귀 테스트 54개 통과. 운영 복사본에서 프로그램 테스트 35개와
  고유 식별자를 사용하는 로그인 테스트 4개 통과. 회사용 API 이미지도 로컬 복사본에서 기동 검증했다.
- 서버 스냅샷을 복원한 로컬 실행 DB와 백엔드 63개 파일·마이그레이션 118개·스키마·
  144개 테이블 데이터 해시 일치. 업로드 파일 1,928개도 바이트 해시 일치.
  양쪽 실행 웹의 `v2.html`·`admin.html` 해시도 일치했다.
- Chrome MCP: 서버 학생 로그인 200(67ms), 프로그램 조회 200(165ms), 주간 일정 200(38ms).
  로컬에서 서버의 실제 Core 결과가 표시되고 5개 영역의 상세 표가 정상 동작했다.
  관리자 신규 프로그램 화면은 양쪽에서 담당자·신청 질문·시간 입력 5개·파일 입력 3개 확인.
  서버 관리자 API 29건 모두 200, 최대 214ms, 콘솔 오류·경고 없음.
  로컬 관리자 API 29건 모두 200, 최대 294ms, 콘솔 오류·경고 없음.
  등록·신청 등의 쓰기 검증은 격리 DB에서 수행했으며 운영에 검증 데이터를 넣지 않았다.
- 기존 큰 프로그램/채용 부팅 응답(약 1.1MB/0.73MB)과 진단 조회 중복은 이 배포에서 변경하지 않았다.
- 서버 백업: `/opt/dreamcatch/ai/parity-20261008/`의 `before-apply.dump`와 기존 Compose 파일.
  API 복구는 이미지를 `dreamcatch-api:student-profile-20261002`로 돌리고 API만 재기동한다.
  추가 스키마·담당자 연결은 보존하며, 새 업무 데이터 위에 과거 DB 전체를 복원하지 않는다.
- 이전 로컬 DB는 `dreamcatch_before_server_sync_20261008`로 보존했다.
  로컬 백업·서버 스냅샷·이전 업로드 파일은 `_workspace/parity-20261008/`에 보관한다.
  로컬 복구 시 API/web을 멈추고 보존한 DB와 파일을 전환한 뒤 같은 릴리스를 기동한다.

실패 복구는 이전 애플리케이션 이미지 복귀를 우선한다. 사용자 활동이 추가된 DB에 과거 덤프를 덮어쓰지 않는다.

## 2026-10-08 진단 결과 조회 후속 배포

- API·웹은 `dreamcatch-api:diagnosis-history-20261008`,
  `dreamcatch-web:diagnosis-history-20261008`로 갱신했다. 기존 회차 저장 구조를 사용하므로
  새 마이그레이션은 없으며 적용 이력 118건을 유지한다.
- 격리 DB 진단 회귀 41개, 그래프·수준 테스트 11개 통과. 로컬 Docker 빌드·백업·기동 성공.
  로컬과 배포 API의 코드 63개·마이그레이션 118개·스키마 해시가 일치하고,
  양쪽 실행 웹의 v2.html/admin.html 해시도 일치했다.
- Chrome 실제 서버: 저장 결과 조회 200/51ms(cached=true), 명시적 외부 재조회
  200/1169ms(cached=false, 새 회차 없음, 기존 결과 유지). 미응시 검사 조회는
  200/937ms, found=0 이후 미완료 alert와 목록 복귀를 확인했다. 콘솔 오류·경고 없음.
- 로컬 실제 결과 5영역 요약과 10항목 상세, 390px에서 가로 넘침 없음 및 14px/13px 유지.
  1·2회차 선택 전환은 로컬 브라우저에서만 주입한 검증 데이터로 확인하고 즉시 제거했다.
  실제 회차별 점수·중복 방지·외부 장애 시 저장본 조회·학생 분리는 격리 DB API 테스트로 검증했다.
  로컬 외부 키 미설정으로 새 결과 조회가 502인 경우에도 기존 결과가 유지됨을 확인했다.
- 기존 프로그램/채용 부팅 응답 약 1.1MB/0.73MB는 유지한다. 진단 DB 조회는 부팅 때와
  결과 페이지의 최신 이력 확인 때 각각 발생하지만 외부 조회는 저장본 유무/명시적 갱신으로 제한한다.
- 백업 `/opt/dreamcatch/ai/diagnosis-history-20261008/`: before.dump, Compose 원본,
  컨테이너 목록, release.tar, 코드/스키마 해시. release.tar SHA256:
  `4d54cac947e71b5c75c336637a38c5b2338675adf93600ef7f43376e51d3c00f`.
- 복구는 API를 `dreamcatch-api:parity-20261008`, 웹을
  `dreamcatch-web:lounge-ai-comment-20261007`로 되돌리고 두 서비스만 재기동한다.
  DB 구조 변경이 없으므로 DB 덤프 복원은 필요하지 않다.

## 2026-10-02 로컬 구성 검증

- 관련 회귀 테스트 75개 통과, Docker 프런트엔드 빌드 통과.
- GPU LLM 모델 조회 200, 로컬 RAG 검색 200·근거 3건.
- 로컬 SearXNG 검색 200·결과 30건·Google/Bing/DuckDuckGo 응답 확인(약 1.0초).
- 로컬 라운지 실제 코멘트 생성 200·15.46초, RAG/모델 처리 15.37초.
- 본문 559자와 모델명·근거가 로컬 PostgreSQL에 저장됨을 별도로 확인.
- Chrome 새로고침 후 동일 본문 복원, 저장본 조회 200·31ms, 실패 요청과 콘솔 오류 없음.
- 이번 구성 작업에서 CentOS 서비스·DB 또는 GPU 서버 설정을 변경하지 않았다.

## 2026-10-08 진단 디자인 변경 웹 배포

- Claude 커밋 `140b518`의 수준 배지 폭 통일과 Core 레이더 제목 제거를
  `dreamcatch-web:diagnosis-ui-polish-20261008`로 CentOS에 반영했다.
  사용자가 브라우저 화면 테스트를 하지 말라고 명시하여 해당 검증은 생략했다.
- 준비된 `web.tar`의 로컬·서버 SHA256은
  `858508e9c5d4b6eae795fa4e29b08bd168278077abf094b50c8ee09a8dc42e46`로 일치했다.
  서버 실행 `v2.html` SHA256은
  `876e7cef9081e3f504fd84c28d082026dc835de801a427f6fece9c98a958b07a`,
  `admin.html`은 `11ef3ceef60551e66e5f390afebc3e0349f4265dd28d1f041bac36567a2370da`로
  로컬 배포 이미지와 일치한다. Docker load 이후 이미지 ID는 환경 사이에 달랐으므로
  아카이브 및 실제 배포 파일 해시로 무결성을 확인했다.
- `/opt/dreamcatch/compose.yaml`의 웹 태그만 갱신하고 기존 `compose.chatbot.yaml`과 함께
  `up -d --no-deps web`으로 교체했다. 웹·API·DB 모두 healthy, 웹 `healthz`는 `ok`.
  API·DB 컨테이너 ID는 배포 전후 동일하다. API·DB 자료·마이그레이션 변경은 없다.
- 백업은 `/opt/dreamcatch/ai/diagnosis-ui-polish-20261008/`에 Compose 원본과 이전 웹 이미지,
  컨테이너 ID·HTML 해시·전송 아카이브를 보관했다.
  복구는 웹 태그를 `dreamcatch-web:diagnosis-history-20261008`로 되돌린 뒤
  `/opt/dreamcatch`에서 다음 명령으로 웹만 재기동한다.

  ```sh
  docker compose -f compose.yaml -f compose.chatbot.yaml up -d --no-deps web
  ```

브라우저에서 새 디자인이 표시되는지와 콘솔·실제 화면 API 동작은 사용자가 직접 확인한다.

### 결과표 수준 배지·헤더 후속 변경 (2026-10-08)

- `DiagnosisResultReport.css`에서 수준 배지를 68px 고정 폭으로 통일했다.
  작은 컨테이너(480px 이하)의 상세표에서는 모든 배지를 52px로 통일한다.
  매우낮음·매우높음까지 포함하며, `mid` 너비 규칙을 `th.mid`, `td.mid`로 한정해
  보통 배지에 열 너비가 적용되던 충돌을 제거했다.
- 표의 `thead th`는 배경 `#6548CF`, 글자 흰색이다. 본문의 영역 그룹 헤더는 기존 색을 유지한다.
  공유 진단 결과표에 적용하며 점수·수준 판정·API·DB 계약은 변경하지 않는다.
- 로컬 TypeScript 검사와 Vite 빌드 통과, 생성된 CSS의 고정 폭과 헤더 색 포함을 확인했다.
  로컬 웹을 갱신하고 서버 런타임을 유지하는 `dreamcatch-web:diagnosis-table-style-20261008`을 배포했다.
  아카이브 SHA256은 `af9d9a7ff958d85218f21656bcab3b7e21cb3eab87e4077879e49cc2ed919798`.
  서버 실행 `v2.html`은 `4b8872718b1d358d4cfcd36b2288703664c33b74c2adb5db10b09357f2958787`,
  `admin.html`은 `3c8616e7fae4e9980726c51644c465f8072581abad1e02c218353e1eb006d226`로
  로컬 배포 이미지와 일치한다.
- 백업 경로는 `/opt/dreamcatch/ai/diagnosis-table-style-20261008/`.
  복구는 웹 태그를 `dreamcatch-web:diagnosis-ui-polish-20261008`로 되돌리고 위 Compose 명령으로 웹만 재기동한다.
  사용자 요청에 따라 브라우저 화면 테스트는 수행하지 않았다.

### 배포 보류: 결과표 컬럼 헤더 14px (2026-10-08)

사용자 후속 지시로 표 상단의 영역·유형·수준·평균 T점수/T점수만 14px로 변경한다.
`DiagnosisResultReport.css`의 `.drr .drr-table thead th`에만 적용하며,
본문의 진로명확성 등 항목·점수·수준 배지 글자 크기는 유지한다.
이 선택자는 작은 화면 상세표의 글자 크기 규칙보다 우선하므로 헤더는 14px를 유지한다.

이 변경은 로컬 이미지 `dreamcatch-web:diagnosis-table-header-20261008`으로만 준비한다.
서버 전송·배포와 로컬 실행 컨테이너 교체는 보류한다.
서버의 마지막 배포 태그는 `dreamcatch-web:diagnosis-table-style-20261008`이며,
추가 변경을 모아 배포하라는 사용자 지시를 받기 전까지 그대로 유지한다.

### 배포 보류: 학생 상세 공용 탭 유지 (2026-10-08)

`StudentDetailView.tsx`는 학사 학생의 서비스 프로필이 초기 목록에 없을 때도
기존 권한 검사 API `/students/{identity}`로 개별 조회하고 동일한 상세 본문을 사용한다.
서비스 프로필이 없거나 열람할 수 없어 404인 경우에도 공용 8개 탭을 유지하되,
권한이 필요한 활동 API를 추가 호출하지 않고 기록 없음 상태를 표시한다.
학사 API의 상담·비교과 요약은 계속 표시하며, 다른 API 오류는 빈 데이터로 숨기지 않는다.
빈 프로필의 성장 수치에는 `undefined` 대신 미제공 표시를 사용한다.
진단·상담 더미 추가, DB·백엔드 변경은 수행하지 않았다.

이전 헤더 14px 및 동의서 스타일 변경과 함께 웹 이미지
`dreamcatch-web:student-detail-tabs-20261008`을 준비한다.
사용자 지시에 따라 화면 테스트, 서버 전송·배포, 실행 컨테이너 교체는 보류한다.

### 배포 완료: 대기 웹 변경 일괄 반영 (2026-10-08)

후속 사용자 일괄 배포 지시로 위 배포 보류 상태를 해제했다.
서버 웹에 `dreamcatch-web:student-detail-tabs-20261008`을 배포했다.
`c30cbe2` 결과표 헤더 14px, Claude `20c7116` 상담 동의서 중앙 정렬·블루 색상,
`6272af4` 학생 상세 공용 탭 수정이 모두 포함된다.
원격 `origin/dev`와 로컬 HEAD가 `6272af4`로 일치하고 추가 런타임 변경이 없음을 확인했다.
로컬 TypeScript·Vite·Docker 빌드를 통과한 이미지를 사용했다.

- 아카이브 SHA256: `5ae406527f84b2ce9086bddd9f7b4cd46afaea1e64f66a69c55e64644758c042`
- 서버 `v2.html`: `65a844719fc60e9da6515fccb173c868c17f999ae0b20a4619e49483fcaa6104`
- 서버 `admin.html`: `58f12b31aa73b48dc277a848214493aa55476598f3dcdf5df51ce7b51a8ea73d`
- 백업: `/opt/dreamcatch/ai/student-detail-tabs-20261008/`

서버 아카이브와 HTML 해시가 로컬 배포 이미지와 일치한다.
웹·API·DB는 running/healthy이며 웹 healthz는 ok다.
API·DB 컨테이너 ID는 배포 전후 동일하고 데이터·마이그레이션 변경은 없다.
복구는 웹 태그를 `dreamcatch-web:diagnosis-table-style-20261008`로 되돌리고
`docker compose -f compose.yaml -f compose.chatbot.yaml up -d --no-deps web`을 실행한다.
사용자 지시로 브라우저 화면 테스트는 하지 않았다. 화면 동작 확인은 사용자 확인 범위다.

### 첫 이용자의 상담 진행 지원 (2026-10-08)

학생 존재·접근 권한과 선택적인 `dc.student.detail` JSON을 분리한다.
`/bootstrap/profiles`는 기존 권한 범위 안의 서비스 학생을 상세 JSON 유무로 제외하지 않는다.
개별 학생 응답은 기존 값을 유지하며 누락된 컬렉션만 빈 기본값으로 제공한다.
빈 기본값은 응답에서 구성하고 DB에 더미 JSON·진단·상담 이력을 생성하지 않는다.
상담 진행 화면은 공통 `loadStudentProfile`로 기존 권한 검사 API를 개별 조회한다.
로딩·조회 실패·재시도를 구분하며, 실패한 조회에서 이전 캐시로 상담을 진행하지 않는다.
상세 공용 화면도 같은 로더를 사용한다.

직전 테스트 계정에 임시로 채운 로컬 JSON은 marker와 빈 내용을 확인해 NULL로 복원했다.
해당 임시 SQL 파일은 제거했으며 서버에는 이 임시 JSON을 적용하지 않았다.
새 격리 DB 회귀 6개 통과: NULL JSON 새 이용자의 상담 신청→확정→기록 저장→완료,
빈 프로필 조회, 부분 JSON 기본값, 미배정 교직원 조회 차단 및 기존 상담 게이트.
최종 TypeScript/Vite·로컬 Docker API/웹 및 회사용 API/웹 이미지 빌드가 통과했다.
서버 배포 태그는 `dreamcatch-{api,web}:first-user-counsel-20261008`이다.
백업·복구 기준은 `/opt/dreamcatch/ai/first-user-counsel-20261008/`이며,
API는 `diagnosis-history-20261008`, 웹은 `student-detail-tabs-20261008`로 되돌릴 수 있다.
스키마 변경이나 마이그레이션 추가는 없으며 브라우저 화면 테스트 생략 지시는 유지한다.

서버 배포 완료 후 웹·API·DB running/healthy, healthz ok를 확인했다.
release parity는 로컬·서버 63개 앱 파일·118개 마이그레이션·스키마 MATCH다.
서버 대상 테스트 계정은 NULL JSON 그대로 상담사 bootstrap과 개별 학생 조회에 포함됨을
읽기 전용 백엔드 함수 호출로 확인했고 기존 상담 신청 1건을 보존했다.
묶음 SHA256은 `56165edf054184584c9a830945211aa2e98efa6d41959cb3fcd932dfcf903730`이며,
실행 웹의 v2/admin HTML 해시도 로컬 배포 이미지와 일치한다.
실제 브라우저 상담 버튼·화면 동작은 사용자가 직접 확인한다.

### AI 최종 프로세스 서버 배포 완료 (2026-10-08)

구현 커밋 `ce25311`을 `origin/dev`에 푸시하고, 회사용 전체 소스 빌드의
`dreamcatch-{api,web,rag}:ai-process-20261008`을 배포했다. 서버 업무 데이터는 유지하며
119·120만 PostgreSQL 트랜잭션으로 적용했고 DB 컨테이너 ID가 배포 전후 동일하다.
환경별 비밀은 교체하지 않았다.

- 로컬 관련 테스트 69개 통과, 타입·Vite·Docker 빌드 통과.
- 실제 LLM+RAG의 4항목 상담일지 생성과 격리 DB API 저장·완료·자동 이력 분석 검증 통과.
- 전체 회귀의 기존 실패 12개는 이전 HEAD에서도 동일하게 재현되어 이번 배포 범위에서 미해결.
- 서버 API·웹·DB·RAG 모두 running/healthy. API·웹·RAG health 응답 정상.
- release parity: 로컬·서버 소스 64개, 마이그레이션 120개와 DB 구조 MATCH.
- 배포 묶음 SHA256: `9ca8782a0c1bec433492146bc76275f8923e6d138effdc2a18de4c3e391678c6`.
- 서버 v2 HTML: `ed01bad9075177b43e409c20e821bceac1228647b1ff78f9ecbd73f32877bbc7`.
- 서버 admin HTML: `569f37bde8569f8e6f5a225ebfc3aca6e109bc5ef7e69e51266a8f358b903c4f`.
- RAG corpus: `221cf3e462c148c9495edf33b60d75136186297f03b917e333fe23aacea1e2ae`, 9개 문서, 로컬 이미지와 일치.

백업 경로는 `/opt/dreamcatch/ai/ai-process-20261008/`이며 `before.dump`의 목차 검증,
기존 compose 구성·이미지 목록·DB ID·배포 전 parity를 보관했다. 같은 경로의 `rollback.sh`는
API·웹을 `first-user-counsel-20261008`, RAG를 `20261001`로 되돌리고 추가 테이블·업무 데이터는 유지한다.
전체 DB 복원은 이후 업무 기록을 덮어쓰므로 단순 이미지 롤백에 사용하지 않는다.
사용자의 명시적 지시로 브라우저 화면을 열거나 화면 테스트는 수행하지 않았다.
# 2026-10-13 누적 작업 CentOS 배포 완료

- 아래 과거 미배포 상태를 대체한다. 연도별 CARE7+ 접근, 기록 조회, 진단 카드 두 버튼, 검사별 재응시 요청과 초록색 인라인 버튼, 저장된 결과 우선 조회를 모두 배포했다. 웹은 `dreamcatch-web:care7-final-20261013`, API는 `dreamcatch-api:care7-bootstrap-20261013`이며 모두 healthy다.
- 서버 DB 백업 후 124·125를 적용했다. 최종 release parity는 애플리케이션 66개 파일·마이그레이션 125개·DB 구조 MATCH다. 기존 업무 데이터와 환경별 비밀을 유지했다. 전체 배포 백업은 `/opt/dreamcatch/ai/care7-final-20261013/`, 후속 API 교체와 계정 등록 전 백업은 `/opt/dreamcatch/ai/care7-bootstrap-20261013/`에 있다. API 복구 시 후자의 compose 백업을 사용하며 DB 기록은 보존한다.
- 요청받은 두 합성 테스트 계정을 양쪽 DB에 등록했다. 두 번째 계정은 기존 등록 스크립트의 롤백 리허설→적용→멱등 재실행을 통과했고 진단·상담·로드맵 이력은 0건이다. 원본 Oracle이나 로컬 업무 DB 전체를 운영에 덮어쓰지 않았다.
- 최종 검증 중 선택적 detail JSON에 phases가 없는 학생이 bootstrap의 students에서 제외되어 화면 초기화가 실패하는 문제를 발견했다. `79a0987`은 로그인한 학생 본인을 반드시 students에 포함한다. 학생별 조회 범위와 관리자 기존 분류는 유지하며 임시 이력 데이터를 채우지 않는다.
- 누적 변경 관련 격리 회귀 91개, 추가 bootstrap·등록·로그인 회귀 11개 통과. 새 계정의 로컬·서버 Chrome 로그인과 `/v2/records` 실제 렌더를 확인했다. 서버 bootstrap HTTP 200, 관측 20ms, 본인 프로필 1건, 콘솔 오류·실패 요청 없음. 기존 학생의 저장된 Core 결과·그래프·점수·AI 코멘트와 두 버튼·재응시 팝업도 서버에서 확인했다.
# 로드맵 대상 필터·학년별 비교과 추천 배포 완료 (2026-10-15)

- `96e9414`, `4a011a5`를 포함한 커밋 `be6eb3c` 기준으로 CentOS API·웹 `roster-recommend-20261015` 배포 완료. 비교과 삭제 스크립트는 자동 실행하지 않았다.
- 관련 격리 회귀 21개 및 로컬 API·웹 빌드 통과. 로컬 Chrome 로드맵 대상 4행/유형미정 없음 확인.
- `release_parity.py`: 소스 66개·마이그레이션 127개·DB 구조 MATCH. 새 마이그레이션과 운영 데이터 변경 없음. API·웹 healthy, nginx 검사 통과.
- 서버 Chrome `/admin/roadmap/create` 대상 5행/유형미정 없음, 목록 API 200/36ms. 학생 비교과 추천 버튼 200/31ms, 요청 1회. 서버 프로그램은 삭제 상태라 추천은 빈 목록이며 실제 추천 항목 선별은 격리 회귀에서 검증했다. 목록 및 관련 통계 모두 0 유지, 두 화면 실패 요청·콘솔 오류 없음.
- 백업·복구: `/opt/dreamcatch/ai/roster-recommend-20261015/`에 서버 내부 DB 백업과 목차, Compose 두 파일, 배포·감사 자료 보관. API·웹 모두 `activity-menu-20261015`로 되돌려 복구 가능하며 DB 전체 복원은 하지 않는다. 운영 DB 다운로드 없음.
- 이미지 묶음 SHA256 `8c4ed6755a389d3dff9a263d0eca78157b35c93c6090a9c6b196fbf37aa0afca`. 로컬/서버 웹 HTML 해시 일치: v2 `7e51f28dce02baec2935ddde6caeb8c9238f4265a89d3d97e4dfcd1f33c58775`, admin `08dd456d133d240a250973872e47c1f4935cfc1ad270a3a4c6f8123cf2694a90`.
# 상담 캘린더·성장 기록·AI 카드 웹 배포 (2026-10-15)

- `c48659a`, `8c1adf5`, `9617ef1`을 웹 `dreamcatch-web:counsel-growth-20261015`로 배포했다. API `roster-recommend-20261015`와 DB127 및 업무 데이터는 유지했다.
- 로컬 Docker 빌드 성공, Chrome 활동 기록 3→16건 펼치기·상담 AI 카드 메인 하단 확인. 서버 Chrome 활동 기록 3→13건, AI 카드 메인 열/카드 폭 모두 1080px 확인.
- 서버 진로·심리·교수상담에서 다음 주 이동 시 2026-10-19 공개 슬롯 요청 각 200(72/46/70ms), 실패 요청·콘솔 오류 없음. 실제 상담 신청 제출은 하지 않았다.
- 서버 웹/API healthy, nginx 정상. release parity 소스66/마이그레이션127/스키마 MATCH. 웹 HTML 로컬/서버 일치: v2 `c991b16a517757772683b17fe3654d8d0c812f8713a88da3138f9566c1b75ed1`, admin `a460194eebc73bf886b169e8ade5251c1aa633f5e512f8dccc275d2e73b4d435`.
- 백업 `/opt/dreamcatch/ai/counsel-growth-20261015/`에 Compose 두 파일 및 이미지 묶음 보관. 묶음 SHA256 `be5c9b965cc21f4e8fd103708d6a608810b8dbccbcb9cc0fad4a09853a725b1d`. 복구는 웹 태그를 `roster-recommend-20261015`로 되돌려 웹만 재기동한다.

# 상담 진행 대장·심리 연계 사유 배포 (2026-10-19)

- 사용자 지정 `97241e6`과 선행 `7046004`를 포함하여 API·웹 `dreamcatch-{api,web}:counsel-sessions-20261019`로 배포했다. API 로직은 직전 배포와 동일하며 회사용 이미지에 전체 마이그레이션을 포함했다. 서버 DB127에서 128·129만 적용했다.
- 로컬 TypeScript·Vite·Docker 빌드, 격리 DB 메뉴·심리 연계 회귀 10개 통과(507개 제외). 기존 실패로 기록된 `test_scope_reason_and_recipient_validation`, `test_staff_requires_both_menu_and_student_scope`는 이번 재실행에서 제외했으며 해결됐다고 주장하지 않는다. 로컬 Chrome 대장 6행·상담 진행 이동·사유 5개 확인, 콘솔 오류 없음.
- 서버 내부 `before.dump` 목차 검증 후 별도 `dc_deploy_counsel_sessions_20261019_test` DB에 복원하여 128·129를 먼저 검증했다. 기존 127개 체크섬 일치, `release_parity.py` 소스66·마이그레이션129·DB 구조 MATCH. 운영 DB는 다운로드하지 않았다.
- 적용 전후 148개 업무 테이블 해시 비교에서 변경은 `menu`, `menu_auth`, `metadata_revision`, `psych_referral_reason`, `schema_migration`뿐이다. 메타데이터 버전은 기존 메뉴 트리거에 의해 갱신된다. 기존 비교과 프로그램 2건을 포함한 나머지 데이터는 보존됐다.
- 서버 웹·API·DB healthy, nginx 검사 통과. 로컬/서버 HTML SHA256: admin `0bc77bfc073cd4f19c5cf87257ac7b668f7f50bef3cbc5ef86638969d7fc600f`, v2 `fa8718efd96ca2a205d135aea1b40e9f66e84bca3d1f63d29012c2af17ae10ec`.
- 서버 Chrome `/admin/counsel/sessions` 9행·메뉴 표시·진행 화면 이동 확인. 목록 요청 200/82ms, 진입 후 갱신 200/59ms로 총 2회(기존 초기화와 화면 갱신). 심리 사유 5개 200/28ms, 진행 화면 관련 조회 200/11~74ms. 검사한 화면 콘솔 오류·경고/실패 요청/가로 넘침 없음. 실제 상담 저장·완료 처리는 실행하지 않았다. 공통 초기 로딩의 프로그램 약565KB·채용 약733KB 응답은 남아 있다.
- 기존 제약: 같은 학생에게 확정 상담이 여러 건이면 진행 URL이 학생 ID만 받아 첫 확정 건이 열린다. 배포 전부터 LLM 터널은 unhealthy이며 이번 웹·DB 변경으로 해결하지 않았다. AI 생성 동작은 이번 검증 대상이 아니다.
- 백업·감사·이미지는 `/opt/dreamcatch/ai/counsel-sessions-20261019/`에 접근 제한 보관. 이미지 묶음 SHA256 `c2a433192e687cdca15e7876b75ddb95e7b376179c3c64253ce0d50bbf551126`. 복구는 Compose 백업의 API `roster-recommend-20261015`·웹 `counsel-growth-20261015`로 되돌린다. DB129 이력·업무 데이터는 유지하며 메뉴/사유 원복이 필요하면 백업을 근거로 새 보정 마이그레이션을 작성한다. 전체 DB 덮어쓰기나 적용된 마이그레이션 수정은 하지 않는다.

# 관리자 종합 AI 코멘트 접기 웹 배포 (2026-10-19)

- `c7a2fb9`를 웹 `dreamcatch-web:ai-comment-clamp-20261019`로 배포했다. 사용자 지시로 이번 배포의 회귀테스트는 생략했다. 로컬 TypeScript·Vite·Docker 빌드는 통과했고 API·DB 컨테이너 ID는 유지됐다.
- 로컬·서버 Chrome 학생상세 종합 코멘트의 5줄 115px → 더보기 370px → 접기 전환 확인. 서버 콘솔 오류·경고/실패 API/가로 넘침 없음. AI 생성이나 DB 쓰기는 실행하지 않았다.
- 웹·API·DB healthy, nginx 검사 정상, 기존 소스66·마이그레이션129·DB 구조 MATCH. 배포 전부터 unhealthy인 LLM 터널은 그대로다.
- 로컬/서버 HTML SHA256 일치: admin `eb1bc615810fad7c3b0eb2eecf4ab785c5967d3d7c54abc403c0ebfbc1388916`, v2 `aab2b29f08070ded1ec4eed59eff38951cf42cc7dafe576b53da29f9f5821149`.
- 백업 `/opt/dreamcatch/ai/ai-comment-clamp-20261019/`에 Compose 원본·이미지·컨테이너 ID 보관. 묶음 SHA256 `0f87e18206cbfea5be2725472d95a4b7e850a5b0eddcd77c47cd7592b01c36fe`. 복구는 웹을 직전 `counsel-sessions-20261019` 태그로 되돌려 web만 재기동한다.

# 상담 선택 카드 디자인 누적 배포 (2026-10-19)

- `daac096`까지 웹 `dreamcatch-web:career-cards-20261019`로 배포했다. `ad0866c` CARE+ 7 표기·왼쪽 배치, `77c772b` 제공 배경이미지·파란 강조, `cb0b427` 중요·왕관 제거, `aab09b8` 진단 미완료 블러·잠금과 두 카드 radius 20px, `daac096` 일반 상담 텍스트·신청 버튼 가운데 정렬을 포함한다.
- 기존 `isDiagnosisDone` 조건과 `getNextAction`을 유지한다. 미완료 시 신청 버튼은 disabled·inert 처리하고 잠금 안내와 진단 이동만 제공한다. 별도 API·DB 변경은 없다.
- 로컬 TypeScript·Vite·Docker 빌드·웹 반영 완료. 사용자의 화면 검증 생략 지시를 따라 이번 로컬/서버 Chrome 검증은 하지 않았다. 디자인 변경에 별도 회귀테스트는 추가하지 않았다.
- 서버 웹·API·DB healthy, nginx 검사 정상. API `counsel-sessions-20261019`와 DB 컨테이너 ID는 배포 전후 동일하다. release parity 소스66·마이그레이션129·DB 구조 MATCH. 기존 LLM 터널 unhealthy 상태는 남아 있다.
- 로컬/서버 HTML SHA256 일치: admin `6855cb6f6628825083797e791fb814f6bd4869699bb24c5384855f346ae04b21`, v2 `278df0341af7f9b5600b55fd68ea381a36cab73a1d11f0054f4489272ae00f4c`.
- 백업 `/opt/dreamcatch/ai/career-cards-20261019/`에 Compose 두 파일·이미지 묶음·API/DB 컨테이너 ID 보관. 묶음 SHA256 `9915c244062c284357b3cb32524e82972e37efc23abe957f9fe4eb5ac3017652`. 복구는 웹 태그를 `ai-comment-clamp-20261019`로 되돌려 web만 재기동한다. 서버는 기동 유지했다.

## 같은 날 후속: 배경 교체·일반 상담 좌측 정렬

- `c5fec3d`의 배경 `/care7+2.png` 교체와 `9cf9cec`의 일반 상담 텍스트·버튼 좌측 정렬 및 제목 20px을 웹 `career-cards-v2-20261019`로 배포했다. 이전 가운데 정렬을 사용자 요청으로 대체했으며 진단 블러·잠금은 유지한다.
- 로컬 TypeScript·Vite·Docker 빌드·웹 반영 완료. 사용자 지시로 화면 검증은 생략했다. API·DB 컨테이너 ID 유지, 웹·API·DB healthy, nginx 정상, 소스66·마이그레이션129·DB 구조 MATCH. 기존 LLM 터널 unhealthy 상태는 그대로다.
- 로컬/서버 HTML 해시 일치: admin `6855cb6f6628825083797e791fb814f6bd4869699bb24c5384855f346ae04b21`, v2 `9d9323894ef80479ca1ff50bca5fc69e71ff0131489df19f7948ac75ce07b5b0`.
- 백업 `/opt/dreamcatch/ai/career-cards-v2-20261019/`, 이미지 묶음 SHA256 `f47c8987fc3353a097f2616dc84280e69d2de1a6e069a329ffbe8f652b40d242`. 복구는 웹을 직전 `career-cards-20261019`로 되돌리고 web만 재기동한다.

## 같은 날 후속: 블러 잠금 안내 좌측 정렬

- `05df067`의 잠금 안내 문구·진단 이동 버튼 좌측 정렬 및 안쪽 여백 24px을 웹 `career-lock-left-20261019`로 배포했다. 로컬 TypeScript·Vite·Docker 빌드·반영 완료. 사용자 지시로 화면 검증은 생략했다.
- 웹·API·DB healthy, nginx 정상, API·DB 컨테이너 ID 유지, 소스66·마이그레이션129·DB 구조 MATCH. 로컬/서버 admin HTML은 위와 동일하며 v2 SHA256은 `65ff55ef0949bec512970c05ddc479b2b4034bbedd6344130a168f4e4c72651c`로 일치한다. 기존 LLM 터널 unhealthy는 유지된다.
- 백업 `/opt/dreamcatch/ai/career-lock-left-20261019/`, 이미지 묶음 SHA256 `2a4643b7a16a24394e8dbc0e7604cec5750426a16f12d3fe77c89e99622d2e01`. 복구는 웹을 직전 `career-cards-v2-20261019`로 되돌려 web만 재기동한다.


# Semester growth deployment (2026-10-20)

## Quest start button follow-up deployment (2026-10-20, 6ae0af4)

- Deployed web-only `dreamcatch-web:quest-start-20261020`: monthly/semester incomplete quests link to their activity page. API remains `quest-catalog-20261020`; DB remains migration133. API/DB container IDs were unchanged.
- Local Docker web build reused matching successful TypeScript/Vite build layers. Source matches6ae0af4. Prior implementation session recorded local Chrome button verification; this deployment's test student was blocked by diagnosis prerequisites, so authenticated quest-button interaction was not repeated.
- Server web/API/DB healthy, nginx valid, release parity application/migrations/schema MATCH. Local/server admin SHA256 `102f4289acd3230bc439e302041bcc7f061367e41c4747b9910de93e0338f93e`; v2 `7c9077d371b25d652c4c4124ee73425382af344133d56dc92aec1b49dc9ad9ec`.
- Server Chrome entry and new App asset returned200, new button class/path present, no console errors/warnings on login redirect. No production quest or XP records were created for verification. Existing LLM tunnel remains unhealthy.
- Compose backup and image archive: `/opt/dreamcatch/ai/quest-start-20261020/`. Archive SHA256 `05983db13b2c24e0e4f930d22ac1f4f40694005c67bb8f654986a1bab94ac4e0`. Rollback: restore web tag `quest-catalog-20261020` and recreate only web. Server remains running.

- Deployed ad04b8e and accumulated web changes as dreamcatch-{api,web}:quest-growth-20261020. Server already had migrations128/129; verified all129 checksums and applied only130.
- Local Docker build/backup/migration/start passed. Isolated related regression:41 passed,2 previously documented test_roadmap request failures reproduced;475 deselected,3 warnings.
- Server-internal backup restored into dc_deploy_quest_growth_20261020_test before migration rehearsal. release_parity:66 application files,130 migrations,schema MATCH. Of148 table hashes, only code_group/code_item/metadata_revision/schema_migration changed. Business data,including2 programs,preserved.
- API/web/DB healthy;nginx valid. Matching local/server HTML SHA256:admin6855cb6f6628825083797e791fb814f6bd4869699bb24c5384855f346ae04b21;v2 0b35a3d4319ab0450e72dabf82ec3e01433019070f25e18de1ec3ce4349056e4.
- Local/server Chrome code management verified semester and tier groups. Server semester list200/22ms/options200/11ms;console errors/warnings0. Only one inactive QA semester exists. Actual semester dates await user input;no invented schedule,no production attendance/XP mutations. XP remains disabled until an active actual semester is registered.
- Backup/image/audits:/opt/dreamcatch/ai/quest-growth-20261020/. Archive SHA256:7c6f7ca8cd5f23477d4423590e1c016f079c77eac0a7f91b6991a8d81ede7c70. Rollback API to counsel-sessions-20261019 and web to career-lock-left-20261019;retain DB130/business records. Existing unhealthy LLM tunnel remains unresolved. Server remains running.

## 누적 퀘스트·조교 배정 변경 배포 (2026-10-20)

- `825b661`까지 `origin/dev`와 로컬 HEAD 일치를 확인하고 API·웹 `quest-catalog-20261020`으로 배포했다. `877fb6b`, 이를 대체한 `5b6a36f` 학년도별 학기 등록, `e66caa0` 타 학과 교수 배정·조교 필터, `825b661` 퀘스트 활동17종을 포함한다. 최종 학기 설정은 코드관리의 `QUEST_SEMESTER`이며 중간 월/일 반복 설정은 폐기됐다.
- 로컬 Docker 빌드·DB 백업·133 확인·기동 완료. 새 격리 DB에서 관련 회귀64개 통과(460개 제외, 경고3개). 이전에 확인된 무관한 `test_roadmap` 실패는 이번 선택에서 제외했다.
- 서버 기존130개 체크섬 일치, 서버 내부 백업을 별도 `dc_deploy_quest_catalog_20261020_test`에 복원해131~133 리허설 후 운영에 적용했다. 소스66·마이그레이션133·DB 구조 MATCH. 148개 테이블 대조에서 metadata_revision/schema_migration만 변경됐고 기존 업무 데이터와 비교과2건은 보존됐다.
- API·웹·DB healthy, nginx 정상. 로컬/서버 HTML 해시 일치: admin `102f4289acd3230bc439e302041bcc7f061367e41c4747b9910de93e0338f93e`, v2 `779b178758b0bde708a38e3d5d7e881840d39836f0a203f49b9fad87bc449f9f`.
- 로컬/서버 Chrome에서 퀘스트 활동 그룹·상담 세부 기준, 학기 달력·자동 코드, 조교 학과·학년·학적·배정년도 필터 확인. 확인 화면 콘솔 오류·경고와 가로 넘침 없음. 서버 퀘스트 options39ms/목록27ms, 조교 roster62ms. 초기 조교 summary/counsel-summary는 각4회 호출(276~306ms)이 남아 있으며 최적화하지 않았다. 운영에 테스트 퀘스트·배정·학기를 저장하지 않았다.
- 서버 실제 학기는 여전히 미등록(비활성 QA1건만 존재). 코드관리에서 실제 학기를 등록해야 XP 지급이 가능하다. 로컬 테스트 학기·퀘스트를 서버로 복사하지 않았다. 기존 LLM 터널 unhealthy 상태는 미해결이며 서버는 기동 유지했다.
- 백업·복구 자료 `/opt/dreamcatch/ai/quest-catalog-20261020/`, 이미지 묶음 SHA256 `2ba5d98dce1887e1ae0d0aeee58d4fe526a6ee487049242542e18425117045f6`. API·웹은 직전 `quest-growth-20261020`으로 복구 가능하고 DB133 및 업무 기록은 유지한다. 새 활동17종 정의가 운영에 등록된 이후에는 이전 API가 처리하지 못하는 활동이 있을 수 있으므로 롤백 전 호환성 확인이 필요하다.
