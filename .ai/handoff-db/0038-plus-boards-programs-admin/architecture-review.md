# 0038 architecture-review — Astra

- 판정: **ASTRA_APPROVED** — work-order **rev2** (USER_DECISION_REQUIRED 없음)
- DB 미적용·코드 미구현(리뷰만). 변경 근거는 work-order 끝 「Astra 교정」.

## 재사용 판단
- `dc.file_object`·`files.store/claim` 재사용 불가(CARE 소유 의미) → `dc.plus_file` + `plus_files.py`. 바이트 보관·검증(`files.location/read_body`, `validate_content`)·`html_security.clean_html`·`company_members.same_site`·`plus_auth.plus_member` 는 재사용. IP `throttle` 은 apply/upload 에 부적합(프록시 뒤 공유 버킷).
- 운영자 이력은 0037 이 미룬 append-only 설계를 `dc.plus_admin_event` 로 확정.

## 주요 query ↔ 인덱스
| query | 인덱스 |
|---|---|
| 공지/홍보/채용 목록 `board_code=$ AND state='ACTIVE' ORDER BY id DESC LIMIT 10 OFFSET` | plus_post_board |
| 승인 후기 목록 | plus_post_review_public |
| 내 후기 | plus_post_writer |
| 이전/다음글 `id<$`/`id>$ LIMIT 1` | plus_post_board / plus_post_review_public |
| hits `UPDATE … WHERE id=` (HOT) | PK |
| 프로그램 카드(대표 회차 DISTINCT ON + 신청 집계) | plus_program_round_close, UNIQUE(program_id,round_no), plus_program_apply_live, plus_program_list |
| 신청 `SELECT … FROM round WHERE id FOR UPDATE` → count → INSERT | PK, plus_program_apply_live, UNIQUE(round_id,member_id) |
| 내 신청 | plus_program_apply_member |
| 관리자 신청자 목록 | UNIQUE(round_id,member_id) 선두 컬럼 |
| 관리자 프로그램 목록 집계(page program_id 배열) | UNIQUE(program_id,round_no), plus_program_apply_live |
| 파일 소유자별 첨부 | plus_file_owner |
| 미귀속 상한·청소 | plus_file_orphan |
| 회원 목록 | plus_member_created (검색은 소규모 seq scan 수용) |
| 마지막 운영자 count | plus_member_operator |
| 이벤트 조회 | plus_admin_event_entity |

## 위험·migration·rollback
- additive 신규 8테이블 + plus_member 인덱스 2개, 기존 객체 무변경. `lock_timeout 5s`. DDL 순서: file → post → program → round → apply → banner → popup → event → 인덱스 → GRANT. 회원 계정은 이관 적재 시 plus_post 는 작성일 오름차순으로 넣을 것(id 정렬 의존).
- 롤백: event→apply→round→popup→banner→program→post→file DROP + plus_member 인덱스 2개 DROP. 파일 볼륨은 DB 롤백으로 지워지지 않음(별도 정리).
- 잠금 순서: 관리자 program→rounds(ORDER BY id), 신청은 round 만, 일괄 후기 id 정렬 잠금, 운영자·배너는 advisory lock. 순환 대기 없음.
- 잔여 위험: 미귀속 바이트 청소 작업 미구현, 최초 운영자 수동 지정 필요(배포 체크리스트), 후기 작성자명 마스킹 정책은 현행 확인 후 `mask_name()` 한 곳에서 조정.

## JSON 호환성 테스트 항목
- 목록 `{total,page,size,rows:[{id,no,title,writer,createdAt,hits}]}`, 상세(+prev/next/files `{id,name,size,contentType,downloadUrl}`), 프로그램 카드/상세/회차(`id,roundNo,applyStart,applyEnd,runStart,runEnd,capacity,applied,canApply`), home `{banners,popups}` 의 키·중첩·nullable 고정 — 응답 키 집합 스냅샷 테스트. 날짜는 ISO `YYYY-MM-DD`, 시각은 ISO 8601(+09:00). 비밀번호 해시·version·storage 경로는 어떤 DTO 에도 없음.
- 시험 목록은 work-order 「시험」 절 그대로(동시 신청·동시 운영자 해제·쿼리 수 상수 포함).

## Sol 실행 순서
1. 204 SQL(격리 DB 에서 재실행·rollback 확인) → 2. `plus_files.py`(업로드·귀속·스트리밍) → 3. `plus_boards.py`(목록·상세·hit·후기) → 4. `plus_programs.py`(목록·상세·신청·취소) → 5. `plus_admin.py`(게시판·후기·프로그램 회차 저장·배너·팝업·회원·이벤트) → 6. main.py 라우터 등록·422 마스킹 확장 필요 시 → 7. `test_plus_boards.py` 통과 → 8. src_plus 화면 연결(편집기는 이미지 업로드 후 내부 경로 삽입).
