-- Guard certificate goals outside the selectable catalog until an administrator classifies them.
CREATE OR REPLACE FUNCTION dc.qualification_goal(goal text)
RETURNS TABLE(qid text,category text,target text,grades text[]) LANGUAGE sql STABLE AS $$
 WITH t AS (SELECT upper(regexp_replace(goal,'\s','','g')) AS title),
 candidates AS (
 SELECT title AS key,'' AS target FROM t UNION ALL
 SELECT regexp_replace(title,'(자격증)?(취득|합격|획득)$',''),'' FROM t UNION ALL
 SELECT parts[1],parts[2] FROM t, LATERAL regexp_matches(title,
 '^(.+?)([0-9]+[.][0-9]+|[0-9]+|[A-Z]{1,3}[0-9]?)(점|등급|급)?(이상|취득|달성)?$') parts
 ), matched AS (
 SELECT id,kind,c.target,q.grades FROM candidates c JOIN dc.qualification q ON q.goal_key=c.key
 WHERE (c.target='' OR kind='LANGUAGE') ORDER BY length(key) DESC,id LIMIT 1
 )
 SELECT * FROM matched
 UNION ALL SELECT NULL,'CERTIFICATE','',ARRAY[]::text[] FROM t
 WHERE title ~ '(기술사|산업기사|기사|기능장|기능사|자격증)(취득|합격|획득)?$'
 AND NOT EXISTS(SELECT 1 FROM matched)
$$;

