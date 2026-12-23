-- 로드맵 생성 전 직무 추천이 읽는 뷰 (2026-12-22 사용자 확정: 검토 전 초안도 추천에 쓰고 화면에 초안임을 표시한다).
-- 승인 전용 뷰(221·222)와 state 값은 그대로 둔다. 여기서 빠지는 것은 폐기(retired)뿐이다.
CREATE VIEW job_kg.current_requirements AS
  SELECT j.job_key,j.name AS job_name,k.skill_key,k.name AS skill_name,
         e.importance,e.required,e.source_key,e.source_reference,
         (j.state='approved' AND e.state='approved') AS approved
  FROM job_kg.job j JOIN job_kg.job_skill e USING(job_key) JOIN job_kg.skill k USING(skill_key)
  WHERE j.state<>'retired' AND e.state<>'retired';
-- 학과는 dc.department 의 (단대명, 학과명) 쌍으로 풀고 조회는 학과코드로 한다(dept_code 는 UNIQUE).
-- 같은 단대의 동명 학과는 과정(학부·대학원)이 달라도 같은 직무 묶음을 쓴다.
CREATE VIEW job_kg.current_academic_affinity AS
  SELECT d.college_code,d.dept_code,e.job_key,(j.state='approved' AND e.state='approved') AS approved
  FROM job_kg.department_candidate c
  JOIN dc.department d ON d.college_name=c.college_name AND d.dept_name=c.dept_name
  JOIN job_kg.department_job e ON e.college_name=c.college_name AND e.dept_name=c.dept_name
  JOIN job_kg.job j USING(job_key)
  WHERE c.lifecycle='active' AND j.state<>'retired' AND e.state<>'retired';
GRANT SELECT ON job_kg.current_requirements,job_kg.current_academic_affinity TO dc_app;
