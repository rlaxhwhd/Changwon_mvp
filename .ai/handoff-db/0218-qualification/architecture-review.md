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
