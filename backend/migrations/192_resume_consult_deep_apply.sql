-- 0031 amendment 192 — DeepResume 컨설팅 API(docs/Deep_API_v1.xlsx v8, 2026-12-02) 연결. Astra 승인(architecture-review.md 「Amendment 192」).
-- 우리 신청 1건 = Deep 컨설팅 신청 1건(POST consulting/applications 응답 id). 컨설턴트 작업 iframe·학생 결과 iframe·완료 확인이
-- 모두 이 id 로 Deep 을 부른다. Deep 에는 취소 API 가 없어 앞으로 CANCELLED 행은 만들지 않는다(191 CHECK 값은 남긴다).
-- 191 행이 0 인 상태에서만 적용된다 — 191·192 는 같은 배포로 나간다. 행이 있으면 NOT NULL 추가가 실패해 배포가 멈춘다(의도).
-- id 형식은 Deep 이 정하지 않았다(정수 또는 UUID). 어댑터 deep._apply_id 와 같은 정규식이다 — 둘을 함께 바꾼다.
-- 되돌리기(forward-only): 기능을 끄려면 191 주석대로 counsel.11 을 끈다. 열·제약은 남긴다.
SET LOCAL lock_timeout = '3s';

ALTER TABLE dc.resume_consult_request
  ADD COLUMN deep_apply_id text NOT NULL
  CONSTRAINT resume_consult_deep_apply_format CHECK (deep_apply_id ~ '^[A-Za-z0-9_-]{1,64}$');

-- Deep 신청 1건은 우리 신청 1건에만 묶인다. iframe finished(apply_id) 로 우리 신청을 찾는 조회도 이 인덱스가 받는다.
ALTER TABLE dc.resume_consult_request
  ADD CONSTRAINT ux_resume_consult_deep_apply UNIQUE (deep_apply_id);
