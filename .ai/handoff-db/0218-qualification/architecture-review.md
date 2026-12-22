# 자격·어학 인증 DB 리뷰

판정: **ASTRA_APPROVED**

승인 대상: `work-order.md` revision 2, migration 218·219·220 및 연결 API/조회 설계. 검토일: 2026-12-22. 이는 설계·적용 허가이며 테스트 통과나 Docker 반영 완료를 뜻하지 않는다.

## Revision 2 — 220 추가 승인

`qualification_goal`의 반환 signature/기존 정확 명칭 매칭을 유지하며 미등록 자격 접미사의 fallback을 1행만 추가한다. matched가 있으면 fallback이 없으므로 lateral JOIN 행 증식이 없다. NULL qid는 승인 실적과 결합되지 않아 TODO이며, category는 증빙 등록 경로와 API 수동 체크 거부에 쓰인다. 등록 후 동일 함수의 정확 명칭 매칭으로 qid가 생긴다. 비활성 catalog도 식별하므로 비활성화가 수동 체크 우회로가 되지 않는다. 기존 승인 근거는 별도 REVOKED/만료 규칙으로 처리하며 active 변경으로 삭제하지 않는다.

220 적용을 승인한다. active 부분 goal_key 인덱스는 비활성 포함 조회 전체에 쓸 수 없으므로 소규모 기준정보 전체 스캔이 예상된다. 대표 roadmap_effective 조회의 EXPLAIN으로 확인한다. unknown `반도체설계산업기사`, 알려진 `정보처리기사 취득`, 점수형 어학, 일반 활동 및 NULL에 대한 회귀를 추가한다. 이전 218·219 실제 적용/187개 통과는 구현 담당 보고이며 리뷰어 독립 실행 결과와 구분한다.

## 교정과 근거

- 상급/중급 및 인코딩 손상된 `1?`/`2?` CHECK를 원본의 1군/2군으로 교정했다. 원본 행·군 복합 FK와 자격증 군 NOT NULL로 API 외 쓰기에서도 분류 정합성을 보장한다.
- source_type은 자격 유형이며 issuer와 별도 보존한다. 신규 심사 항목의 source_row는 NULL이다. 원본 행은 앱 계정 SELECT만 허용한다.
- 카탈로그 조회의 생성열 goal_key를 API 편집 DTO에서 제외했다. source_type/source_row는 읽기 메타데이터로 받고 수정 SQL에는 사용하지 않는다. 원본 군 변경은 API 422 및 DB FK로 차단한다.
- 퀘스트가 qualification inner join 때문에 원본 목록 밖 기존 verified 자격을 누락하던 문제를 LEFT JOIN으로 교정했다. 학사 기록을 선택 목록에 무조건 복제하지 않는다.
- 제출 실패 시 새 파일 바이트를 정리하여 중복 신청/이력 실패로 증빙만 남지 않게 했다. DB 변경은 요청 트랜잭션에서 함께 rollback된다.
- 별도 심사 엔티티는 생명주기·증빙 권한·반려/취소 이력이 기존 growth_entry와 달라 필요하다. 파일 저장은 기존 구현을 재사용한다.

## 주요 조회와 인덱스

| 조회 | 대응 |
|---|---|
| 관리자 상태별 최신 25건 | qualification_queue(status,submitted DESC,id) |
| 학생 제출 이력 | qualification_history(student_uid,submitted DESC,id) |
| 동일 명칭 및 군 원본 확인 | qualification_label 및 source PK/복합 UNIQUE |
| 승인 중복 및 동일 pending 재제출 | qualification_one/qualification_pending 부분 UNIQUE, NULLS NOT DISTINCT |
| 로드맵 제목→기준 항목 | qualification_goal_key(active 부분 인덱스) |
| 증빙 1건 소유권 | request PK·file_id UNIQUE·file PK, 실제 소유 종류/학생/슬롯 재확인 |

목록 규모는 시드 220개와 어학 코드이며 학생 이력은 본인 범위다. 관리자 큐는 서버 25건 paging이다. 전체 상태별 counts는 집계 스캔이므로 8천 명 부하에서 실행계획·실측으로 확인할 항목이며 속도를 보장하지 않는다. 로드맵 lateral 조회도 기존 대표 조회와 함께 측정한다.

## 적용·복구 및 JSON 검증

218→219 순서의 additive 적용을 승인한다. 기존 verified 학사 행과 성장 기록은 삭제하지 않는다. migration 자체는 1회 실행용이며 기존 migration runner의 기록으로 재실행을 방지한다. 백업과 forward-fix 절차는 작업지시서를 따른다.

필수 검증: catalog 배열의 key/type와 편집 요청 왕복, 원본 군 변경 거부, 소유 학생/시스템관리자 외 증빙 거부, 동일 신청 동시 심사 1회, 서로 다른 pending을 같은 자격으로 승인할 때 1회, 학사 기존 verified 포함, 신규·미등록 이름 승인, 어학 성적/유효기간/취소 후 로드맵 재계산, 전체/학생 퀘스트 회귀. 생성된 SQL 167 source/220 catalog와 실제 workbook 대조도 수행한다.

리뷰 중 DB 적용은 하지 않았다. Python 문법 검사만 통과했다. 실제 DB/API·EgoLite 검증과 성능 값은 구현/검증 담당이 후속 기록한다. Atlas 도구가 이 세션에 없어 공유 기억 조회·저장은 수행하지 못했다.

## Release review (server 218-220) — 2026-12-22

판정: **ASTRA_APPROVED** — 묶음 `_workspace/deploy-qualification-20261222`, 동결 commit `46c94efb3b1f81b18a1b190b9c6bea4d186c3e20`, 데이터 계약 `qualification218-220`, `migration_audit.py` sha256 `7f40a7fb…a3607d`. 승인 파일 `database-approval.json`(baseline 001~217, 신규 218~220 checksum은 release.json에서 그대로 복사, 동결 source로 재계산 일치).

검토 결과:
- **데이터 계약 완전성:** 218~220의 기존 테이블 데이터 변경은 `dc.menu` INSERT 1, `dc.menu_auth` INSERT 1, `dc.auth_role` UPDATE(AUTH0006 version+1)와 이 세 문장의 statement 트리거(009 `menu_revision`·`menu_auth_revision`, 039 `auth_role_revision`)가 만드는 `dc.metadata_revision` UPDATE뿐이다. 그 외 기존 테이블에 대한 INSERT/UPDATE/DELETE·트리거는 없다. `dc.file_object`는 CHECK 교체만(데이터 불변 → 허용 목록 밖이 맞다), `dc.student_cert`·`dc.code_item`은 읽기만. 신규 테이블의 생성열 `goal_key`, 뷰 `verified_award`, 함수 `roadmap_effective`·`qualification_goal`·`award_meets`, `roadmap_progress` 교체는 저장 행을 바꾸지 않는다. 계약은 충분히 좁다 — 허용 테이블도 운영 적용 후 리허설 지문과 해시 일치를 다시 요구한다.
- **시드 검사:** 219 INSERT는 ON CONFLICT 없이 source 167·catalog 220행(LANGUAGE 0행), 218 어학 행은 서버 자신의 `code_item`과 집합 비교한다. 서버 코드가 로컬과 달라도 자기 일관적이며, 정규화 라벨 충돌로 ON CONFLICT가 행을 버리면 리허설에서 실패한다(운영 미적용).
- **잠금·실행 시간:** `app.migrate`는 전 파일을 한 트랜잭션으로 실행하므로 `SET LOCAL lock_timeout='3s'`가 유효하다. API 중지·nightly flock 상태라 경합은 사실상 없다. file_object CHECK 재검증은 전체 스캔이지만 217 목록의 엄격한 상위집합이라 위반 행이 존재할 수 없다. FK 생성 대상(student·person·file_object·qualification*)은 신규 빈 테이블 쪽이라 검증 비용이 없다.
- **롤백:** forward-fix 전용, 모두 additive. 옛 API(`counsel-journal-20261222`)는 시작 시 migration을 실행·대조하지 않고 `roadmap_progress(text,timestamptz)` 시그니처·반환형이 같아 새 스키마에서 기동 가능하다. 단 옛 web에는 `/system/qualifications` 라우트가 없어 AUTH0006 메뉴가 빈 화면이 된다(롤백 시에만).
- **도구 diff:** `46c94ef~1` 대비 `data_contract`에 분기 추가, `SEEDS.get(profile, 빈값)` 기본으로 legacy211-214·portal215-217 동작 불변. 오프라인 테스트 `test_release.py` OK 재확인.

조건:
1. `migrate` 진입 시 서버 원장이 정확히 001~217 baseline이어야 한다(도구가 강제). 불일치면 진행하지 말고 서버 상태를 다시 조사한다.
2. 실패 시 API를 중지 상태로 두고 원인 조사. 리허설 단계 실패는 운영 무변경이다. 트래픽 재개 후 `before.dump`로 운영을 덮어쓰지 않는다.
3. 업무 가시 효과: 승인 증빙이 없는 자격 목표 칸(성장활동 BASE·링크 없음)은 수동 체크와 무관하게 TODO로 계산되어 일부 학생 이행률이 내려갈 수 있다(revision 2 승인 의미). 배포 후 `verify`에서 20262324 로드맵 이행률과 관리자 `/system/qualifications` 진입을 확인한다.
4. 관리자 큐 counts·roadmap lateral 조회의 서버 실측은 여전히 후속 항목이다.

리뷰 중 DB·서버 접근은 하지 않았다.
