# 0039 verification — 심리상담센터 연계 상담의뢰서·동의

판정: **PASS** (팀장, 2026-12-16) — 구현은 팀장 직접(Astra 승인 rev 2 그대로, 다르게 간 곳 없음)

## 구현

- `backend/migrations/210_psych_referral_consent_form.sql` — rev 2 DDL 그대로(열 2개·CHECK 3개·불변 트리거).
- `backend/app/psych_referrals.py` — `student_snapshot()`(prefill·POST 공용), `GET /psych-referrals/form-prefill`, `POST` 의 `form`(서명 공백 제거 비교·`consent: Literal[True]`), `GET /psych-referrals/{id}/form`(sender·recipient 만, no-store), 공통 SELECT 에 `hasForm`.
- `src_admin/components/PsychReferralForm.tsx`(작성·열람 모달) · `src_admin/pages/PsychReferrals.tsx`(연계 요청 → 의뢰서 모달, 목록 「의뢰서」 버튼) · `src_admin/data/psychReferrals.ts`.
- 범위 밖(사용자 확인 필요): 원본 양식의 「상담의뢰를 원하지 않을 경우(거부 사유)」 — 비동의면 연계 행을 만들지 않으므로 기록하지 않는다. 의뢰서 보존기간·파기(Astra 잔여 질문)도 미정.

## 자동 검증

- `test_psych_referrals.py` 13 passed(신규 3: 동의·서명·경위·키 검증 / prefill·열람 범위·옛 행 404 / DB 불변 트리거·전이 미발동).
- 전체 회귀 `scripts/run_regression.py`: 변경 후 **12 failed / 1234 passed / 2 skipped**, 변경 전(같은 날 같은 방식, 백엔드 변경 stash) **12 failed / 1226 passed + 수집 오류 1**. 실패 12건 동일 목록 — 이번 변경으로 생긴 실패 0.
  수집 오류는 2026-12-15(37a2024) 학생 심리 신청 제거 때 `test_psych.apply_psych_test` 가 없어졌는데 `test_counsel_consent.py` 가 계속 import 하던 것 — 그 시험(학생 심리 동의서 저장)은 기능이 없어져 삭제했다.
- `npx tsc -b` 통과.

## 로컬 Docker

- `npm run docker:up` — 마이그레이션 전 백업(`_workspace/db-backups/local-before-migrate-20261216082241069.dump`) 후 210 적용, `dc.schema_migration` 확인.

## EgoLite 왕복 QA (career_kim)

| 동작 | 결과 |
|---|---|
| 학생 20262324 · 심리상담사 · 사유 선택 → 연계 요청 | 의뢰서 모달, prefill 14ms(설송현·여·공과대학·첨단소재융합공학과·1학년) |
| 빈 상태 | 「동의하고 연계 요청」 비활성, 안내 「의뢰 경위 · 동의 · 대상자 서명…」 |
| 경위·동의 입력, 서명 「홍길동」 | 비활성 + 「대상자 서명은 학생 이름(설송현)과 같아야 합니다.」 |
| 서명 「설송현」 → 제출 | `POST /psych-referrals` 201 40ms, 모달 닫힘, 안내 문구, 목록 행에 「의뢰서」 |
| 의뢰서 열람 | `GET …/form` 200 11ms, 양식 그대로(비상연락처·경위·관리담당자 지도교수 김교수·동의 시각·대상자/의뢰인) |
| 콘솔 오류·실패 요청 | 0 / 0 |
| 정리 | 시험 연계를 UI 「연계 취소」로 취소(의뢰서 있는 행의 상태 전이 정상 = 트리거 미발동) |
