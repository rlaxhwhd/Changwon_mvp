# 0038 implementation — Sol (백엔드만, 프론트 미착수)

상태: **IMPLEMENTED_FOR_LEAD_REVIEW** (최종 PASS 는 팀장만 기록)
근거: work-order rev2 + `ASTRA_APPROVED` (revision 일치). 프론트(src_plus)는 건드리지 않았다. 커밋·푸시 없음.

## 변경 파일
- 신규 `backend/migrations/204_plus_boards_programs.sql` — work-order SQL 그대로(8테이블 + plus_member 인덱스 2 + GRANT). 유일한 변경: `edu_method_code` 주석을 팀장 정정(01=온라인 운영, 02=오프라인 운영)으로 교정, `operating` 주석 추가. 제약·인덱스는 동일.
- 신규 `backend/app/plus_common.py` — KST 날짜(`TODAY`)·LIKE 이스케이프·`mask_name`·본문 정제 래퍼·이벤트 기록 등 공용 도구(요청한 4개 모듈 외 추가 모듈).
- 신규 `backend/app/plus_files.py` — 업로드/다운로드, `reserve`(귀속 검증·잠금)·`bind`(귀속 확정·잔여 파일 논리삭제).
- 신규 `backend/app/plus_boards.py` — 게시판 목록·상세·hit·작성/수정/삭제·내 후기.
- 신규 `backend/app/plus_programs.py` — 공개 목록·상세·신청·취소·내 신청.
- 신규 `backend/app/plus_admin.py` — 후기 관리·프로그램·신청자/수료·배너·팝업·홈·회원/운영자.
- 신규 `backend/tests/test_plus_boards.py` — 19개 시험.
- 수정 `backend/app/plus_auth.py` — `plus_member_optional`, `require_operator` 의존성 추가(기존 코드 불변).
- 수정 `backend/app/html_security.py` — `clean_html(value, image_src_pattern=None)` 선택 인자 추가(기본 동작 불변, 기존 호출자 영향 없음).
- 수정 `backend/app/main.py` — 라우터 4개 등록(prefix `/api/v1`). 422 마스킹 핸들러는 `/plus/auth/` 그대로(새 경로에는 비밀번호가 없다).
- `files.py`·`upload_security.py`·`work24.py` 는 수정하지 않았다.

## 마이그레이션
- 번호 **204**. 격리 DB 에서 203 다음에 적용 성공, 트랜잭션 안에서 롤백 SQL(event→apply→round→popup→banner→program→post→file DROP + 인덱스 2 DROP) 후 204 재적용까지 확인(테이블 2 → 10).
- 로컬 개발 DB(`dreamcatch`)에는 **적용하지 않았다**(팀장이 `npm run docker:migrate`/`docker:up` 절차로 적용). 로컬 `tjkim@njob.co.kr` 운영자 행은 건드리지 않았다.

## 실행한 명령과 결과
- 격리 DB 직접 생성(`*_test`, owner 계정) → `python -m app.migrate` → `pytest tests/test_plus_auth.py tests/test_plus_boards.py`: **23 passed**(auth 4 + boards 19).
- 같은 시험을 애플리케이션 계정 `dc_app` 으로도 실행(시험 정리용 DELETE 만 임시 GRANT): 18 passed + 1 expected-fail(그 임시 GRANT 때문에 `DELETE 거부` 검증만 통과 불가). 즉 API 가 쓰는 모든 SQL 이 `dc_app` 권한으로 동작한다.
- 전체 회귀: 아래 「전체 회귀」 절.

## 팀장 합의 계약 대비 — 달라진 점·해석한 점
1. **경로**: 게시판 쓰기는 합의 계약대로 `/plus/boards/{code}`(work-order 의 `/admin/boards` 가 아님). 후기 운영은 `/plus/admin/reviews…`, 그 외 운영자는 `/plus/admin/…`.
2. **eduMethodName**: 01=`온라인 운영`, 02=`오프라인 운영`(팀장 정정). `operating` 은 boolean 만 내려준다(문구는 프론트). 프로그램 구분(categoryName): 01 자격증교육 02 직무교육 03 취업소양교육 04 행사 05 공모전.
3. **파일 업로드**: `POST /plus/files?kind=&purpose=&name=<파일명>` — `jobs.py`·`growth.py` 와 같이 본문=원시 바이트, 파일명=`name` 쿼리(필수, ≤300자). 비운영자는 `kind=POST` 만(그 외 403), BANNER/POPUP 은 IMAGE 만(422). 확장자: ATTACHMENT=`files.ALLOWED['ATTACHMENT']`, IMAGE=png/jpg/jpeg/webp/gif. 미귀속 20개 초과 429(회원 단위 advisory lock 으로 동시 업로드도 직렬화).
4. **작성자 표기**: 운영자가 쓴 공지·홍보·채용의 `writer` 는 상수 `'관리자'`(`plus_common.OPERATOR_WRITER`, 운영자 실명 비노출). 후기는 작성자 실명을 저장하고 비작성자·비운영자에게 `홍*동` 마스킹(`MASK_REVIEW_WRITER`/`mask_name` 한 곳). 마스킹을 우회하지 못하도록 후기 `type=R` 검색은 운영자에게만 동작(그 외 0건).
5. **`canEdit`** = 운영자 또는 본인 후기(상태 무관, 합의대로). 단 승인된 후기의 PUT 은 409(work-order). 삭제는 본인 후기 상태 무관 가능.
6. **상세 `reviewState`**: REVIEW 글만 값, 그 외 null. `programName`/`externalUrl` 도 해당 게시판 외 null. 이전글=`id<현재`(더 오래된 글), 다음글=`id>현재`(더 새 글), 공개 가시성 조건(후기는 승인 건만)만 사용.
7. **후기 필수값**: `programName` 은 선택(DB 가 NULL 허용, 계약에 필수 언급 없음). 비-후기 게시판에 programName, 비-채용 게시판에 externalUrl 을 보내면 422. 빈 문자열은 null 로 처리. 첨부는 최대 10개(내 선택, 422).
8. **본문 이미지 귀속**: 글/프로그램/팝업 저장 시 본문이 참조하는 `/api/v1/plus/files/{uuid}` 중 내가 올린 미귀속 이미지는 자동 귀속(그래야 공개 글에서 이미지가 보임). 저장 때 그 소유자에 붙어 있던 나머지 파일은 DELETED(`attachmentIds` 는 첨부의 전체 집합으로 취급).
9. **신청자 목록**: CANCELED 신청은 제외(`status` 는 APPLIED|COMPLETED). `/plus/programs/mine` 은 취소 건 포함 전체(최대 200, 최신순).
10. **PUT /admin/members/{id}/operator** 응답은 회원 행에서 `no` 만 없다(그 외 키 동일). 본인 해제·마지막 운영자 해제·탈퇴 회원 지정은 409, 해제된 운영자의 이후 요청은 403(요청마다 DB 재조회 + 락 획득 후 actor 재확인).
11. **이벤트**: 운영자 지정/해제, 후기 승인/반려/삭제, 수료/수료취소, 운영자의 게시글·프로그램·배너·팝업 생성·수정·삭제를 `dc.plus_admin_event` 에 기록(work-order 이상으로 게시글 CUD 도 기록).
12. **상태 판정**: 카드/상세 `status` — 오늘(KST)<모집시작=`UPCOMING`, 기간 안이고 신청수<정원=`OPEN`, 그 외 `CLOSED`. 상세의 `status` 는 대표 회차 기준(회차 없으면 null). 비진행(`operating=false`) 프로그램은 공개 목록·상세 404(운영자는 상세 조회 가능).
13. **타임스탬프**는 `+09:00` ISO8601, 날짜는 `YYYY-MM-DD`, 모든 id 중 파일·회원은 문자열 uuid, 게시글·프로그램·회차·배너·팝업·신청 id 는 정수.

## mock → API 매핑
이 작업은 신규 도메인이라 기존 mock JSON 이 없다. 계약 기준은 팀장이 합의한 응답·요청 키이며, `test_plus_boards.py` 가 응답 키 집합(목록·상세·카드·상세 프로그램·회차·내신청·관리자 목록·배너·팝업·홈·회원 행)을 `==` 로 고정한다. 비밀번호 해시·version(회원)·저장 경로는 어떤 DTO 에도 없다.

## 시험 범위(19개)
권한(401/403/404)·정제(script·외부/`data:` img)·길이 상한·목록 검색(LIKE 이스케이프)/페이징/번호 역순/범위 밖 page·상세 읽기 전용+hit(운영자·작성자 제외, version 불변)·이전/다음·삭제·version 409·후기 전 과정(비공개→승인→마스킹→승인 후 수정 409→반려 후 수정→REQUESTED→일괄 삭제·이벤트)·파일(확장자/내용 422·남의 파일 403·재귀속 409·20개 429·IMAGE 공개 캐시/첨부 no-store·삭제 시 404)·프로그램 CRUD/필터/논리삭제·신청(기간·KST 경계일·중복·취소·재신청이 같은 행 재사용·수료 후 취소 409)·정원 1 회차 동시 신청 6건 중 1건만 201·대표 회차/정렬 3종/쿼리 수 상수(12건 추가해도 동일)·회차 보호(신청 있는 회차 삭제/정원 하향 409, 번호 맞바꾸기, 남의 회차 id 422)·동시 수정 version 409·배너(맞바꿈·5개 초과·`//evil.com`·`javascript:`·중복 순서/이미지·파일 DELETED)·팝업(기간 밖 비노출/이미지 404)·회원(검색·성별·운영자 지정/해제 즉시 반영·본인/마지막 해제 거부·**서로 동시 해제 시 최소 1명 유지**·해시 미노출)·`dc_app` 권한.

## 전체 회귀
`python scripts/run_regression.py` → 격리 DB `dc_regression_20261209060049_1cf72e_test`(전체 마이그레이션 204 포함 + 시드): **11 failed / 1226 passed / 2 skipped** (3m55s).
실패 11건은 모두 plus 와 무관한 기존 항목이다(메뉴 권한 기대값·로드맵 재진단 게이트·학생 fixture 개수·gates.py 소스 문자열·hrtest FK 등: test_api 학생 페이징, test_boot_contract 2, test_counsel_history_menu, test_development_roadmap 2, test_diagnosis, test_growth, test_programs, test_retire_jiwoo, test_roadmap_generator). 이 중 plus 테이블·라우트를 건드리는 것은 없고, 새 plus 시험 19 + 기존 test_plus_auth 4 는 전부 통과했다. 팀장이 알려 준 기존 실패 4건 외 7건은 이 작업 이전 기준선과 대조하지 못했다(기준선 DB 미보유) — 실패 원인이 위와 같이 plus 와 무관함만 확인했다.

## 남은 제한
- 파일 바이트 청소(24시간 지난 미귀속·DELETED) 작업 미구현(Astra 잔여 위험 그대로). 볼륨은 DB 백업에 포함되지 않는다.
- 최초 운영자는 API 로 만들 수 없다 — 배포 체크리스트(운영 SQL 로 1명 지정). 로컬 DB 에는 이미 `tjkim@njob.co.kr` 가 운영자다.
- 본문 검색(`type=C`)은 HTML 태그·속성 텍스트도 매칭(Astra 가 수용한 한계).
- 후기 작성자명 마스킹·운영자 작성자 표기는 현행 확인 후 `plus_common.py` 상수 한 곳에서 조정.
- 팝업은 version 컬럼이 없어 마지막 저장이 이긴다(스키마 승인안 그대로).
- 배너/팝업 이미지 교체 시 이전 파일은 논리삭제만 하고 바이트는 남는다(청소 작업 대상).
