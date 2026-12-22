-- Additive only. No candidate data is loaded or approved by this migration.
CREATE SCHEMA job_kg;
CREATE TABLE job_kg.source (
    source_key text PRIMARY KEY, title text NOT NULL, url text, reuse_note text NOT NULL,
    recorded_on date NOT NULL
);
CREATE TABLE job_kg.job (
    job_key text PRIMARY KEY, name text NOT NULL UNIQUE,
    legacy_job_id text UNIQUE REFERENCES dc.job_role(job_id),
    state text NOT NULL DEFAULT 'draft' CHECK (state IN ('draft','reviewed','approved','retired')),
    source_key text NOT NULL REFERENCES job_kg.source
);
CREATE TABLE job_kg.job_alias (
    alias text PRIMARY KEY, job_key text NOT NULL REFERENCES job_kg.job
);
CREATE TABLE job_kg.skill (
    skill_key text PRIMARY KEY, name text NOT NULL UNIQUE,
    legacy_skill_id text UNIQUE REFERENCES dc.skill(skill_id)
);
CREATE TABLE job_kg.department_candidate (
    college_name text NOT NULL, dept_name text NOT NULL,
    lifecycle text NOT NULL CHECK (lifecycle IN ('active','planned')),
    college_code text, dept_code text,
    PRIMARY KEY (college_name, dept_name), UNIQUE (college_code,dept_code),
    CHECK ((college_code IS NULL) = (dept_code IS NULL)),
    FOREIGN KEY (college_code,dept_code) REFERENCES dc.department
);
CREATE TABLE job_kg.department_job (
    college_name text NOT NULL, dept_name text NOT NULL, job_key text NOT NULL REFERENCES job_kg.job,
    rationale text NOT NULL, source_key text NOT NULL REFERENCES job_kg.source,
    source_reference text NOT NULL,
    state text NOT NULL DEFAULT 'draft' CHECK (state IN ('draft','reviewed','approved','retired')),
    reviewed_by text, reviewed_at timestamptz,
    CHECK (state NOT IN ('reviewed','approved') OR (NULLIF(btrim(reviewed_by),'') IS NOT NULL AND reviewed_at IS NOT NULL)),
    PRIMARY KEY (college_name,dept_name,job_key),
    FOREIGN KEY (college_name,dept_name) REFERENCES job_kg.department_candidate
);
CREATE TABLE job_kg.job_skill (
    job_key text NOT NULL REFERENCES job_kg.job, skill_key text NOT NULL REFERENCES job_kg.skill,
    importance numeric NOT NULL CHECK (importance > 0 AND importance <= 1),
    required boolean NOT NULL, source_key text NOT NULL REFERENCES job_kg.source,
    source_reference text NOT NULL,
    state text NOT NULL DEFAULT 'draft' CHECK (state IN ('draft','reviewed','approved','retired')),
    reviewed_by text, reviewed_at timestamptz,
    CHECK (state NOT IN ('reviewed','approved') OR (NULLIF(btrim(reviewed_by),'') IS NOT NULL AND reviewed_at IS NOT NULL)),
    PRIMARY KEY (job_key,skill_key)
);
CREATE INDEX ON job_kg.job_skill (skill_key) WHERE state='approved';
CREATE VIEW job_kg.approved_requirements AS
  SELECT j.job_key,j.name AS job_name,k.skill_key,k.name AS skill_name,
         e.importance,e.required,e.source_key,e.source_reference
  FROM job_kg.job j JOIN job_kg.job_skill e USING(job_key) JOIN job_kg.skill k USING(skill_key)
  WHERE j.state='approved' AND e.state='approved';
GRANT USAGE ON SCHEMA job_kg TO dc_app;
GRANT SELECT ON job_kg.approved_requirements TO dc_app;
