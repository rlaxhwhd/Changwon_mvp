-- 학생 주소·우편번호를 우리 DB에서 지운다(2026-12-18 사용자 확정: 개인정보 최소 보관, 화면에서도 뺀다).
-- 새벽 수집(sync_academic DC_REDACTED)이 이제 원천에서 POST·ADDR1 을 읽지 않고 NULL 로 채운다 — 여기서는 이미 복제된 값만 비운다.
-- 열은 남긴다(사본 표 = 원천 열 구성, 메타데이터 비교·뷰 정의 유지). 학생 본인이 포트폴리오에 직접 적는 주소는 대상이 아니다.
-- 기관 주소(dc_v_org_inf.post_code)는 개인정보가 아니라 그대로 둔다.
-- Rollback: 값 복구 없음(의도된 삭제). 수집기 DC_REDACTED 를 되돌리면 다음 새벽 수집이 다시 채운다.
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '120s';

UPDATE academic.dc_v_usr_inf SET post = NULL, addr1 = NULL WHERE post IS NOT NULL OR addr1 IS NOT NULL;
UPDATE academic.local_usr_inf SET post = NULL, addr1 = NULL WHERE post IS NOT NULL OR addr1 IS NOT NULL;
-- 0021 이전 옛 미러(새벽 수집 대상 아님)에도 남은 값을 지운다.
UPDATE academic.v_usr_inf SET post = NULL, addr1 = NULL, addr2 = NULL
 WHERE post IS NOT NULL OR addr1 IS NOT NULL OR addr2 IS NOT NULL;
UPDATE academic.v_usr_inf_dup_inf SET post = NULL, addr1 = NULL, addr2 = NULL
 WHERE post IS NOT NULL OR addr1 IS NOT NULL OR addr2 IS NOT NULL;
