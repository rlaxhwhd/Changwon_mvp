ALTER TABLE job_kg.skill ADD COLUMN category text NOT NULL DEFAULT 'SKILL'
    CHECK (category IN ('SKILL','KNOWLEDGE','COMPETENCY'));
CREATE VIEW job_kg.approved_academic_affinity AS
    SELECT d.college_code,d.dept_code,j.job_key
    FROM job_kg.department_candidate d
    JOIN job_kg.department_job e USING(college_name,dept_name)
    JOIN job_kg.job j USING(job_key)
    WHERE d.lifecycle='active' AND d.dept_code IS NOT NULL
        AND e.state='approved' AND j.state='approved';
GRANT SELECT ON job_kg.approved_academic_affinity TO dc_app;
