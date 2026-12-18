-- 시스템관리자 GNB 를 현행 관리자 메뉴 트리(adnMain.do, 2026-12-18 수집)대로 펼치고, 접속·업무접근 기록과 관리자 IP 허용 목록을 둔다.
-- 2026-12-18 사용자 지시: 현행 관리자 서브페이지를 우리 시스템관리자에 구현, 권한관리·접속기록은 필수,
--   상담관리의 집단심리검사현황·심리검사현황·워크넷검사결과는 제외. 화면이 아직 없는 메뉴는 자리(NotReady)로 연다.
-- 메뉴 코드는 navConfig 의 menuCode 와 짝이다. 하위 그룹(멘토링·상담내역 관리 등)은 3단계로 둔다.
-- Rollback(forward-only): 새 마이그레이션에서 새 메뉴를 is_active=false 로 내리고 API 기록을 멈춘다.
--   접속·업무접근 로그와 이력 표는 지우지 않는다(개인정보 접속기록 보존 대상 — 보존기간은 DB.md §9).
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '60s';

-- ── 1. 대메뉴 라벨·순서·대표 경로 (현행 순서 → 우리가 더한 메뉴) ─────────────────────
UPDATE dc.menu SET sort_order = 0, version = version + 1 WHERE menu_code = 'adm-forecast';
UPDATE dc.menu SET sort_order = 1, route = '/members/assistants', version = version + 1 WHERE menu_code = 'adm-members';
UPDATE dc.menu SET sort_order = 2, label = '진로취업프로그램', route = '/extracurricular/programs', version = version + 1 WHERE menu_code = 'adm-programs';
UPDATE dc.menu SET sort_order = 3, route = '/counsel-mgmt/counselors', version = version + 1 WHERE menu_code = 'adm-counsel';
UPDATE dc.menu SET sort_order = 4, route = '/companies/postings', version = version + 1 WHERE menu_code = 'adm-companies';
UPDATE dc.menu SET sort_order = 5, version = version + 1 WHERE menu_code = 'adm-notices';
UPDATE dc.menu SET sort_order = 6, version = version + 1 WHERE menu_code = 'system';
UPDATE dc.menu SET sort_order = 7, version = version + 1 WHERE menu_code = 'adm-diagnosis';
UPDATE dc.menu SET sort_order = 8, version = version + 1 WHERE menu_code = 'adm-quests';
UPDATE dc.menu SET sort_order = 9, route = '/blacklists/sms', version = version + 1 WHERE menu_code = 'adm-blacklists';
-- 비교과 블랙리스트는 현행처럼 진로취업프로그램 아래로 옮긴다(adm-programs.blacklist). SMS 블랙리스트만 남는다.
UPDATE dc.menu SET is_active = false, version = version + 1 WHERE menu_code = 'adm-blacklists.0';
UPDATE dc.menu SET sort_order = 3, version = version + 1 WHERE menu_code = 'adm-members.2';

-- ── 2. 하위 메뉴 (부모가 먼저 들어가야 parent FK 가 맞는다) ──────────────────────────
INSERT INTO dc.menu(menu_code, parent_code, portal, label, route, sort_order) VALUES
 ('adm-forecast.0', 'adm-forecast', 'admin', '졸업자 취업현황', '/forecast', 0),
 ('adm-members.portfolio', 'adm-members', 'admin', '학생 포트폴리오', '/members/portfolios', 2),

 ('adm-programs.opened', 'adm-programs', 'admin', '프로그램 개설현황', '/extracurricular/programs', 0),
 ('adm-programs.blacklist', 'adm-programs', 'admin', '블랙리스트 관리', '/extracurricular/blacklist', 1),
 ('adm-programs.satisfaction', 'adm-programs', 'admin', '만족도조사', '/extracurricular/satisfaction', 2),
 ('adm-programs.point-criteria', 'adm-programs', 'admin', '포인트 지급기준', '/extracurricular/point-criteria', 3),
 ('adm-programs.point-approvals', 'adm-programs', 'admin', '포인트 승인관리', '/extracurricular/point-approvals', 4),
 ('adm-programs.student-points', 'adm-programs', 'admin', '학생별 포인트 현황', '/extracurricular/student-points', 5),
 ('adm-programs.licenses', 'adm-programs', 'admin', '자격증 관리', '/extracurricular/licenses', 6),
 ('adm-programs.mentoring', 'adm-programs', 'admin', '멘토링', '/extracurricular/mentors', 7),
 ('adm-programs.online-mentoring', 'adm-programs', 'admin', '온라인 멘토링', '/extracurricular/online-mentors', 8),
 ('adm-programs.reviews', 'adm-programs', 'admin', '프로그램 참여후기 관리', '/extracurricular/reviews', 9),

 ('adm-counsel.counselors', 'adm-counsel', 'admin', '상담사 관리', '/counsel-mgmt/counselors', 0),
 ('adm-counsel.history', 'adm-counsel', 'admin', '상담내역 관리', '/counsel-mgmt/records', 1),
 ('adm-counsel.advisor', 'adm-counsel', 'admin', '전담교수상담', '/counsel-mgmt/advisor-records', 2),
 ('adm-counsel.stats', 'adm-counsel', 'admin', '상담통계', '/counsel-mgmt/stats', 3),

 ('adm-companies.jobs', 'adm-companies', 'admin', '채용정보', '/companies/postings', 0),
 ('adm-companies.recommend', 'adm-companies', 'admin', '추천채용 지원현황', '/companies/recommend', 1),
 ('adm-companies.stats', 'adm-companies', 'admin', '채용통계', '/companies/stats', 2),
 ('adm-companies.overseas', 'adm-companies', 'admin', '해외취업정보', '/companies/overseas', 3),

 ('adm-notices.notice', 'adm-notices', 'admin', '공지사항', '/notices', 0),
 ('adm-notices.promotion', 'adm-notices', 'admin', '홍보게시판', '/notices/promotion', 1);

INSERT INTO dc.menu(menu_code, parent_code, portal, label, route, sort_order) VALUES
 ('adm-programs.mentoring.mentors', 'adm-programs.mentoring', 'admin', '멘토 현황', '/extracurricular/mentors', 0),
 ('adm-programs.mentoring.mentees', 'adm-programs.mentoring', 'admin', '멘티 현황', '/extracurricular/mentees', 1),
 ('adm-programs.online-mentoring.mentors', 'adm-programs.online-mentoring', 'admin', '멘토 현황', '/extracurricular/online-mentors', 0),

 ('adm-counsel.history.records', 'adm-counsel.history', 'admin', '상담현황', '/counsel-mgmt/records', 0),
 ('adm-counsel.history.groups', 'adm-counsel.history', 'admin', '집단상담현황', '/counsel-mgmt/groups', 1),
 ('adm-counsel.history.schedules', 'adm-counsel.history', 'admin', '상담스케줄', '/counsel-mgmt/schedules', 2),
 ('adm-counsel.advisor.records', 'adm-counsel.advisor', 'admin', '전담교수 상담현황', '/counsel-mgmt/advisor-records', 0),
 ('adm-counsel.advisor.assign', 'adm-counsel.advisor', 'admin', '전담교수 배정관리', '/counsel-mgmt/advisor-assign', 1),
 ('adm-counsel.advisor.limits', 'adm-counsel.advisor', 'admin', '상담 제한일정 관리', '/counsel-mgmt/advisor-limits', 2),

 ('adm-companies.jobs.postings', 'adm-companies.jobs', 'admin', '채용공고 관리', '/companies/postings', 0),
 ('adm-companies.jobs.company-postings', 'adm-companies.jobs', 'admin', '기업신청공고관리', '/companies/company-postings', 1),
 ('adm-companies.jobs.youth-policy', 'adm-companies.jobs', 'admin', '청년고용정책관리', '/companies/youth-policy', 2),
 ('adm-companies.jobs.worknet', 'adm-companies.jobs', 'admin', '워크넷 채용정보', '/companies/worknet', 3),
 ('adm-companies.jobs.companies', 'adm-companies.jobs', 'admin', '기업관리', '/companies/list', 4);

INSERT INTO dc.menu_auth(menu_code, role_code)
SELECT menu_code, 'AUTH0006' FROM dc.menu
 WHERE menu_code IN (
  'adm-forecast.0', 'adm-members.portfolio',
  'adm-programs.opened', 'adm-programs.blacklist', 'adm-programs.satisfaction', 'adm-programs.point-criteria',
  'adm-programs.point-approvals', 'adm-programs.student-points', 'adm-programs.licenses', 'adm-programs.mentoring',
  'adm-programs.online-mentoring', 'adm-programs.reviews',
  'adm-programs.mentoring.mentors', 'adm-programs.mentoring.mentees', 'adm-programs.online-mentoring.mentors',
  'adm-counsel.counselors', 'adm-counsel.history', 'adm-counsel.advisor', 'adm-counsel.stats',
  'adm-counsel.history.records', 'adm-counsel.history.groups', 'adm-counsel.history.schedules',
  'adm-counsel.advisor.records', 'adm-counsel.advisor.assign', 'adm-counsel.advisor.limits',
  'adm-companies.jobs', 'adm-companies.recommend', 'adm-companies.stats', 'adm-companies.overseas',
  'adm-companies.jobs.postings', 'adm-companies.jobs.company-postings', 'adm-companies.jobs.youth-policy',
  'adm-companies.jobs.worknet', 'adm-companies.jobs.companies',
  'adm-notices.notice', 'adm-notices.promotion')
ON CONFLICT DO NOTHING;

-- ── 3. 사용자 접속이력 (현행 「사용자 접속이력」·「접속통계」·「접근경로」) ─────────────
-- 브라우저 세션이 시작될 때 1건. 같은 사람·포털은 30분 안에 다시 쌓지 않는다(API 가 판정).
-- 구분·소속은 접속 시점 스냅샷이다 — 나중에 학년·학과가 바뀌어도 그날 통계는 그대로다.
CREATE TABLE dc.access_log (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  person_uid    text NOT NULL REFERENCES dc.person(intg_uid),
  portal        text NOT NULL CHECK (portal IN ('admin', 'student')),
  user_group    text NOT NULL CHECK (user_group IN ('student', 'career', 'psych', 'professor', 'assistant', 'admin', 'staff')),
  college_code  text,
  dept_code     text,
  grade         integer CHECK (grade BETWEEN 1 AND 10),
  ip            inet,
  device        text NOT NULL CHECK (device IN ('PC', 'MOBILE')),
  referrer_host text CHECK (referrer_host IS NULL OR length(referrer_host) <= 200),
  accessed_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX access_log_at_idx ON dc.access_log (accessed_at DESC);
CREATE INDEX access_log_person_idx ON dc.access_log (person_uid, portal, accessed_at DESC);

-- ── 4. 업무접근 현황 (교직원이 연 메뉴·조회 대상 학생) ───────────────────────────────
-- 같은 사람·경로는 60초 안에 다시 쌓지 않는다. target_uid 는 학사 사본에만 있는 학생일 수 있어 FK 를 걸지 않는다.
CREATE TABLE dc.work_access_log (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  staff_uid   text NOT NULL REFERENCES dc.person(intg_uid),
  menu_code   text REFERENCES dc.menu(menu_code),
  path        text NOT NULL CHECK (length(path) BETWEEN 1 AND 300),
  target_uid  text CHECK (target_uid IS NULL OR length(target_uid) <= 100),
  ip          inet,
  accessed_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX work_access_log_at_idx ON dc.work_access_log (accessed_at DESC);
CREATE INDEX work_access_log_staff_idx ON dc.work_access_log (staff_uid, path, accessed_at DESC);
-- 목록의 행별 「이 교직원이 이 학생을 본 횟수」(staff_uid, target_uid) 와 학생별 열람자 조회를 한 인덱스로 받는다.
CREATE INDEX work_access_log_target_idx ON dc.work_access_log (target_uid, staff_uid, accessed_at DESC) WHERE target_uid IS NOT NULL;

-- ── 5. 관리자 IP 허용 목록 (현행 「관리자 IP관리」) ───────────────────────────────────
-- 활성 행이 하나라도 있으면 시스템관리자 API 는 목록 안의 IP 에서만 열린다. 비어 있으면 제한 없음(현행 기본값).
-- 변경 이력은 dc.admin_event(entity='admin_ip_allow') 에 쌓는다.
CREATE TABLE dc.admin_ip_allow (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  ip_range   cidr NOT NULL UNIQUE,
  memo       text NOT NULL DEFAULT '' CHECK (length(memo) <= 200),
  is_active  boolean NOT NULL DEFAULT true,
  updated_by text NOT NULL REFERENCES dc.person(intg_uid),
  updated_at timestamptz NOT NULL DEFAULT now(),
  version    integer NOT NULL DEFAULT 1
);

-- 로그는 앱이 쌓고 읽기만 한다(수정·삭제 없음). 보존기간은 미정(DB.md §9).
-- 접속기록 위·변조 방지 — 다른 이력 표와 같이 행 수정·삭제를 막는다. 보존기간 만료 정리는 그때 소유자 마이그레이션으로 한다.
CREATE TRIGGER access_log_immutable BEFORE UPDATE OR DELETE ON dc.access_log
 FOR EACH ROW EXECUTE FUNCTION dc.reject_history_change();
CREATE TRIGGER work_access_log_immutable BEFORE UPDATE OR DELETE ON dc.work_access_log
 FOR EACH ROW EXECUTE FUNCTION dc.reject_history_change();
GRANT SELECT, INSERT ON dc.access_log, dc.work_access_log TO dc_app;
GRANT SELECT, INSERT, UPDATE ON dc.admin_ip_allow TO dc_app;

-- 권한변경이력(현행 SY_AUTH_LOG 화면)은 전체를 일시 역순으로 읽고 변경 IP 를 보여 준다.
ALTER TABLE dc.auth_user_event ADD COLUMN ip inet;
CREATE INDEX auth_user_event_at_idx ON dc.auth_user_event (changed_at DESC);
