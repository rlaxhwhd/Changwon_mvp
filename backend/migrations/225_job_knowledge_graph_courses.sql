-- 강의별 역량과 역량 사이 포함 관계 (2026-12-23 사용자 확정 — PROCESS.md §6-8 의 「과목↔스킬 매핑 테이블을 만들지 않는다」를 대체).
-- 사람이 손으로 매핑하지 않는다. app.course_skills 가 강의계획서를 읽어 채우고, 강의목표가 바뀐 과목만 다시 읽는다.
-- 학생 자료는 없다. 학생별 역량은 저장하지 않고 수강 이력과 조인해 그때 계산한다.
CREATE TABLE job_kg.course_profile (
    curi_num text PRIMARY KEY, course_name text NOT NULL,
    goal_hash text NOT NULL, revision text NOT NULL,
    extracted_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE job_kg.course_skill (
    curi_num text NOT NULL REFERENCES job_kg.course_profile ON DELETE CASCADE,
    skill_key text NOT NULL REFERENCES job_kg.skill,
    level smallint NOT NULL CHECK (level IN (2,3)),   -- 3 = 직접 가르침, 2 = 바탕 이론
    excerpt text,                                     -- 근거가 된 강의계획서 문장. NULL = 과목명
    PRIMARY KEY (curi_num,skill_key)
);
CREATE INDEX ON job_kg.course_skill (skill_key);
-- skill_key 를 갖춘 사람은 covers_key 도 갖춘 것으로 본다(엑셀 모델링 → 스프레드시트). 방향이 있고, 같은 뜻이면 양쪽 두 행이다.
CREATE TABLE job_kg.skill_cover (
    skill_key text NOT NULL REFERENCES job_kg.skill,
    covers_key text NOT NULL REFERENCES job_kg.skill,
    source_key text NOT NULL REFERENCES job_kg.source,
    state text NOT NULL DEFAULT 'draft' CHECK (state IN ('draft','reviewed','approved','retired')),
    reviewed_by text, reviewed_at timestamptz,
    CHECK (skill_key<>covers_key),
    CHECK (state NOT IN ('reviewed','approved') OR (NULLIF(btrim(reviewed_by),'') IS NOT NULL AND reviewed_at IS NOT NULL)),
    PRIMARY KEY (skill_key,covers_key)
);
CREATE VIEW job_kg.current_course AS SELECT curi_num,course_name FROM job_kg.course_profile;
CREATE VIEW job_kg.current_course_skill AS
  SELECT c.curi_num,c.skill_key,k.name AS skill_name,c.level,c.excerpt
  FROM job_kg.course_skill c JOIN job_kg.skill k USING(skill_key);
CREATE VIEW job_kg.current_skill_cover AS SELECT skill_key,covers_key FROM job_kg.skill_cover WHERE state<>'retired';
GRANT SELECT ON job_kg.current_course,job_kg.current_course_skill,job_kg.current_skill_cover TO dc_app;
