# 공통 배포 도구

배포 때 `_workspace/deploy-*`에 `build.py`, `remote.py`, 검증용 Python을 새로 작성하거나 복사하지 않는다.
실행 코드는 이 디렉터리에서 재사용한다. 배포별 입력·진행 상태·커밋·도구/SQL/API/이미지 체크섬은
`_workspace/deploy-<이름>/release.json`에, 결과는 로그와 JSON에 남긴다. 비밀번호·토큰은 저장하지 않는다.

## 범위

- `release.py`: Git 커밋 고정 → 웹/API 빌드 → 로컬 구조 조회 → 서버 사전 점검 → 전송 → 교체 → 검증.
- `Dockerfile.api`: 회사 런타임을 유지하면서 기존 app/migrations를 비운 후 원본 전체를 복사한다.
  삭제된 모듈이나 SQL이 베이스 이미지에 남는 문제를 방지한다.
- `audit.py`, `canonical_schema.py`, `compare_release.py`: 기존 읽기 전용 비교 도구를 보존한 공통 정본.
  카탈로그 동등성 예외는 과거 승인된 특정 객체에만 적용한다. 배포 runner의 활성화 조건은 더 엄격한 원본 구조 hash 일치다.
- 기본 배포 경로는 **DB 마이그레이션을 자동 실행하지 않는다.** 승인된 DB 계획이 없으면 새 SQL의 사전 점검/전환을 거부한다.
  DB가 포함된 릴리스는 Astra 승인·백업·쓰기 중지·정상 migration runner·예상 데이터 지문 대조를
  담당하는 공통 migration 단계를 사용한다. `database_release.py`는 별도 검토한 정확한 배치
  211~214, 215~217, 218~220, 221~227, 228~236만 지원한다. 다른 SQL은 해당 계약을 다시 검토한다. 기본 runner는 SQL 집합이 같은
  웹/API/RAG 릴리스만 지원한다. 이미 DB만 먼저 올렸어도 옛 API 이미지의 SQL 집합이 다르면 차단된다.
  이를 편법으로 우회하거나 별도 임시 Python을 양산하지 않는다.
  RAG는 아래 공통 절차로 지원한다. 새벽 복제·비밀 설정 변경은 별도 범위이며 필요 시 공통 도구에 검토된 기능을 추가한다.
- `probe` 등 원격 단계는 해당 작업에서 서버 배포를 명시적으로 지시받았을 때만 실행한다.
  자동으로 서버를 종료하거나 이미지를 삭제하지 않는다.

## 실행 예시 (PowerShell)

DB228~236은 `staff228-236` 계약과 기존227 원장을 고정한다.
`prepare → probe → fetch-bases(필요 시) → build → local-audit → transfer → migrate → deploy → verify` 순서다.
`migrate`는 전체 백업을 복원한 격리 DB에서 두 번 실행한 뒤 운영에 적용한다.
더미 교수와 연결된 지정 행의 삭제, 교수 제한 일정 정리, 역할 버전·학과 배정 snapshot 변경은
적용 전 읽기 전용 SQL로 계산한 예상 지문과 대조한다. 나머지 모든 기존 행은 보존한다.
236의 새 코드·메뉴·권한은 동결 SQL의 값과 기본값까지 대조하고, 새 조사 표4개는 비어 있어야 한다.
이 검증은 새벽 수집 작업이나 학사 원천을 변경하지 않는다.

서버 원천이 달랐던21과목의 증분 보완은 별도 `repair-courses` 단계로 수행한다.
새 SQL 없이 `prepare → build → local-audit → probe → transfer → repair-courses → deploy → verify`를 사용한다.
`course-repair.json`은 서버 강의 원문/해시·이전 원문/해시·추출 방식·결과를 보존하고,
`course-repair-approval.json`에 Astra 판정·고정 커밋·정확한 대상 ID·자료/worker SHA·검토된 복원 DB를 명시한다.
기존6136과목/17860연결을 보존하고, 이미 존재하는 대상은 덮어쓰지 않는다. 추출은 적재 전에 수행한다.
적재 단계는 야간 잠금·API 중지·강의 두 표 백업·복원 DB 검증·운영 적용 후 기존 API 정상 복구 순서다.
모델을 호출하지 않으며 새 근거의20과목과 줄바꿈만 달라 기존 근거를 재사용하는1과목을 구분한다.

DB221~227은 `knowledge221-227` Astra 승인 계획과 기존220 원장을 고정한다.
전체 업무 데이터 및 새 `job_kg` 스키마를 같은 parity helper로 검사한다. 새 표10개 중
지정 시드 표7개의 정확한 건수와 draft 상태를 확인하고 나머지는 비어 있어야 한다.
`prepare → probe → fetch-bases → build → local-audit → transfer → migrate → load-courses → deploy → verify` 순서다.
강의 추출 자료는 묶음의 `course-data.jsonl`로 보관하고 `course-approval.json`에 승인 커밋·자료 SHA·worker SHA를 고정한다.
`load-courses`는 API 중지·nightly flock 상태에서 빈 표만 대상으로 서버 강의 원본 해시를 확인한다.
모델을 호출하지 않고 기존 `course_skills.store`로 적재하며, 먼저 복원 DB에서 실행한 뒤 운영 결과와 정확히 비교한다.
강의 두 표 외의 전체 업무 데이터 지문을 보존한다. 실패 시 API를 재개하거나 데이터를 덮어쓰지 말고 원인을 조사한다.
기존 모델·비밀·복제 설정은 유지하고 RAG를 함께 배포할 때는 `--components web,api,rag`와 실제 `--rag-base`를 지정한다.

AI 맞춤채용 키를 새로 연결할 때는 사용자의 환경별 키 재사용 승인을 받은 뒤
`prepare → configure-job-reco --password-prompt → probe` 순서로 실행한다.
`configure-job-reco`는 `deploy/secrets/job_reco_key_local`을 서버 비밀 파일로 옮기고
기존 Work24 설정을 기준으로 API의 읽기 전용 secret 연결만 추가한다. 다른 서버 키를 덮어쓰지 않으며,
기존 compose를 보존하고 후보 전체 compose 검증 후 교체한다. 실행 중 서비스는 `deploy`에서 바뀐다.
비밀 값은 manifest·로그·커밋에 기록하지 않는다.

DB 215~217 배포는 Astra 승인 계획을 넣은 뒤 `probe → fetch-bases → build → local-audit → transfer → migrate → deploy → verify`를 사용한다.
이 배치는 수집기 변경이 없어 `sync-deploy`가 필요하지 않다. 기존 모든 업무 행을 대조하고,
팝업 배치는 217의 정확한 위치·크기·버전 변환 예상값과 비교한다. 갱신 시각만 제외하고 위치 필드는 제외하지 않는다.
새 배너·게시물·편집이력 테이블은 비어 있어야 한다. 이미지 파일 볼륨을 유지하며,
`app.content_images backfill`과 `sweep`은 배포 중 자동 실행하지 않는다. 기존 data URL도 호환된다.

Python 3.12 이상, Docker Desktop, backend 가상환경의 Paramiko가 필요하다.
서버에 실제 적용된 API/web 태그를 확인해서 두 base 인자를 지정한다. 예시 태그는 현재 서버 상태를 보장하지 않는다.

```powershell
$releaseName = 'feature-20261218'
$runner = 'scripts/deploy/release.py'
$python = 'backend/.venv/Scripts/python.exe'
git fetch origin
& $python -B $runner prepare --name $releaseName --ref origin/dev --components web --api-base dreamcatch-api:referral-20261216 --web-base dreamcatch-web:counsel-guide-20261217
& $python -B $runner build --name $releaseName
& $python -B $runner local-audit --name $releaseName --audit-image dreamcatch-api:referral-20261216
```

API도 바뀌면 prepare에 `--components web,api`를 사용한다. API만이면 `--components api`다.
`local-audit`는 전체 카탈로그가 보이는 postgres 역할로 읽고, 서버 데이터는 로컬에 덮어쓰지 않는다.
API 소스가 바뀌었으면 먼저 로컬 API 빌드/검증을 완료해야 전환 조건을 충족한다.

### API와 RAG를 함께 배포

`prepare --components api,rag --rag-base dreamcatch-rag:<서버의 현재 태그>`를 사용한다.
기존 API/web base도 실제 서버 태그를 지정한다. RAG corpus/service/의존성 파일 해시와 corpus 버전을 manifest에 고정한다.
로컬 보관 정책으로 회사 API 런타임이 없어졌다면 `prepare → probe → fetch-bases → build → local-audit → transfer → deploy → verify` 순서로 실행한다.
`fetch-bases`는 서버 실행 이미지 태그·archive SHA256·런타임 설정/RootFS 레이어 해시를 대조해 로컬로 가져오며 서버 서비스/설정을 변경하지 않는다.
Docker Desktop containerd와 CentOS classic 저장소는 같은 archive도 image ID 표현이 다를 수 있어 ID는 증거로 남기고 실제 설정/레이어로 동일성을 판정한다.
배포별 Python을 만들지 않는다. 각 원격 단계의 인증 방식은 아래 예시와 같다.

RAG는 회사 런타임을 재사용하되 requirements가 다르면 빌드를 차단한다. 의존성 변경은 별도 전체 런타임 검토가 필요하다.
두 compose 후보를 함께 검증한 후 교체하고, RAG를 먼저 기동해 최대 900초 동안 색인을 기다린다.
준비 상태·corpus 버전·소스·문서 수·포인트 수를 확인한 뒤 API를 기동한다.
기존 Qdrant 컬렉션은 지우지 않는다. 색인 실패 시 성공으로 기록하지 않고, 두 보존 compose와 이전 이미지로 복구한다.
`rag-health.json`에 최종 컬렉션/색인 정보를 남긴다. 검색 품질 평가는 `deploy/rag/eval/run_eval.py`의 동일 평가 세트를 사용하며
ready/건강 상태 확인만으로 품질 향상을 주장하지 않는다.

로컬 반영은 기존 `npm run docker:up` 절차를 유지한다. 이미 만든 웹을 반영하려면 기존 태그를
`before-<이름>`으로 보호하고 `verify-<이름>`을 `dreamcatch-web:local`로 태그한 뒤
`npm run docker:up -- --no-build`를 실행한다. 회사 API 이미지를 무조건 로컬 기본 이미지에 덮어쓰지 않는다.

명시적으로 서버 배포가 허용된 작업에서만 다음을 실행한다. 암호는 프롬프트 또는 비밀 저장소에서 stdin으로 전달한다.
암호를 명령 문자열·JSON·스크립트에 적지 않는다. 기본 주소/포트는 프로젝트 내부 서버이며 옵션으로 변경 가능하다.
기존 `~/.ssh/known_hosts` 검증을 강제한다. 미등록/다른 호스트 키를 자동 수락하지 않는다.

```powershell
& $python -B $runner probe --name $releaseName --password-prompt
& $python -B $runner transfer --name $releaseName --password-prompt
& $python -B $runner deploy --name $releaseName --password-prompt
& $python -B $runner verify --name $releaseName --password-prompt
npm run workspace:cleanup
```

`--password-stdin`은 프롬프트 대신 stdin 한 줄을 읽는다. 키 인증은 두 옵션을 생략한다.
각 단계 성공 후 manifest가 갱신된다. 동일 단계 재실행이나 동시 실행은 차단한다.
실패 시 성공으로 표시하지 않으며, 운영 상태/로그를 확인한 후 필요한 공통 도구 수정을 수행한다.
도구를 수정한 뒤에는 기존 manifest로 진행하지 않고 새 이름으로 준비한다.
배포 도중 장애가 난 bundle은 임의 삭제하거나 잠금 파일만 제거해 재실행하지 않는다.
복구는 서버 bundle의 `compose.before`와 기존 이미지로 수행하고, DB를 과거 dump로 무심코 되돌리지 않는다.

## 생성 파일과 정리

### DB 211~214 및 주소 수집 중단

`prepare --sync-base <실제 SYNC_IMAGE> --components web,api`로 동결하고,
묶음의 `database-approval.json`에 Astra 판정·동결 commit·baseline 원장·신규 SQL checksum·
`migration_audit.py` checksum을 기록한다. `probe → fetch-bases → build → local-audit → transfer → sync-deploy → migrate → deploy → verify` 순서다.
`fetch-bases`는 sync 런타임도 서버에서 가져와 Config/RootFS를 검증한다.
`sync-deploy`는 예약 환경 파일에서 SYNC_IMAGE 한 줄만 바꾸며 원천 수집은 실행하지 않는다.
`migrate`는 nightly flock 확보·API 중지·전체 custom dump·고유 DB 복원·정식 migrate 두 번 실행 후,
클론 구조/소스/원장과 전체 업무 지문을 검증하고 운영에 적용한다.
스키마는 복원 직후→업그레이드 후의 8개 카탈로그 그룹 전체 행 추가·삭제 집합이
운영 기준→로컬 목표의 추가·삭제 집합과 정확히 같아야 한다. pg_restore가 바꾼 기존 컬럼 번호·뷰 표현 등은
같은 클론의 전후 비교에서 상쇄되며, 임의 허용 목록을 추가하지 않는다.
적용 직전 운영 원장·원본 구조를 다시 확인하고, 적용 후에는 운영 원본 구조가 로컬과 정확히 같아야 한다.
주소/신규 nullable IP/원장 적용 시각만 정규화하며 메뉴·권한·메타데이터 revision도 클론 예상값과 정확히 대조한다.
실패하면 API를 중지 상태로 두고 원인을 조사한다. 백업을 무조건 운영에 덮어쓰거나 지워진 주소를 복구하지 않는다.
덤프와 리허설 DB는 서버에 보존하고 외부로 개인정보를 출력하지 않는다.

서버 이미지 정리는 해당 작업에서 사용자가 명시적으로 요청한 경우에만 `image-plan → image-cleanup`을 실행한다.
두 단계 모두 기존 서버 사전 점검(`probe`)을 통과한 묶음을 사용한다. API/web의 사용하지 않는 이미지 중 생성 시각이 최신인
5개 이미지 ID를 백업으로 남기고, 실행·중지 컨테이너가 참조하는 이미지는 개수와 별개로 보호한다.
DB/RAG/터널 등 인프라는 정리 대상이 아니다. 계획 이후 이미지/컨테이너가 바뀌면 중단하며, 삭제 직전에도 참조와 태그 ID를 다시 확인한다.
강제 삭제·volume prune·전체 system prune은 사용하지 않는다. 계획/삭제 결과는 JSON으로 보관한다.
태그 정리로 현재 이미지의 레이어 수는 줄어들지 않는다. API 베이스가 100개 이상의 레이어이면 빌드 단계에서
host 데이터/비밀을 마운트하지 않은 새 컨테이너의 파일시스템을 내보내 단일 레이어 런타임을 만든다.
원래 Config(환경·사용자·명령·healthcheck 등)와 아키텍처/OS를 그대로 유지하고 export SHA256·최종 Config를 대조한다.
VOLUME이 선언된 베이스는 데이터 누락 위험 때문에 자동 통합을 거부한다. 근거는 manifest의 `flattenedApiBase`에 남긴다.
이는 CentOS classic Docker의 `max depth exceeded`를 해결하기 위한 처리이며 현재 실행 컨테이너를 export하지 않는다.

- `source.tar`, `source/`: 고정된 Git 원본과 빌드 입력. 작업 트리의 미커밋/미추적 파일을 포함하지 않는다.
- `artifact/`, `web-artifact.tar.gz`, 선택적 `api.tar.gz`: 이미지 및 전송 산출물.
- `release.json`, `*-structure.json`, `preflight.json`, 로그: 배포 입력·검증 증거. DB JSON은 행 내용 대신 hash/건수/구조만 기록한다.
- **배포 폴더에 새로운 `.py`는 생성하지 않는다.** 서버에는 공통 검증 도구만 `tools/`에 전송하고 그 checksum을 manifest에 남긴다.
- `npm run workspace:compact`: 이전 방식으로 남은 배포 폴더 최상위 `.py`들을 D에 ZIP 보관하고
  전 항목 SHA256 검증 후 C 복사본을 정리한다. JSON·SQL·이미지·dump·원본 소스·graphify 자료는 유지한다.
  기존 최신 3개 묶음/DB 백업 보관 규칙도 함께 적용한다. D/검증 실패 시 원본을 남긴다.
- 실행 전 확인만 하려면 `powershell.exe -NoProfile -File scripts/workspace-retention.ps1 -CompactDeployTools`.
  D의 과거 ZIP은 복구 기록이므로 다시 풀어서 Python을 실행하거나 ZIP 내용을 일괄 삭제하지 않는다.
- 배포 폴더 이외의 완료된 일회성 도구는 확인한 파일만 명시해 정리한다.
  예: `& scripts/workspace-retention.ps1 -ArchivePython @('plus-access-20261211/probe.py') -Apply`.
  날짜가 붙은 작업 폴더의 최상위 Python 파일만 받으며, 경로 이탈·중첩 소스·Graphify/도구 데이터는 거부한다.

## 검증

```powershell
backend/.venv/Scripts/python.exe -B -m unittest discover -s scripts/deploy -p test_release.py -v
powershell.exe -NoProfile -File scripts/workspace-retention.test.ps1
```

테스트는 경로 이탈·미적용 SQL·원본 변경·동시 실행·compose 변경 시 교체 차단과
백업 실패 시 보존, JSON/소스 보존을 확인한다. 실제 서비스 배포/브라우저 시험을 대신하지 않는다.
