-- Keep private evidence out of shared file URLs and portfolio attachments.
SET LOCAL lock_timeout='3s';
CREATE TABLE dc.qualification (
 id text PRIMARY KEY, kind text NOT NULL CHECK(kind IN ('CERTIFICATE','LANGUAGE')),
 label text NOT NULL CHECK(length(trim(label)) BETWEEN 1 AND 200),
 issuer text NOT NULL DEFAULT '', tier text CHECK(tier IN ('1군','2군')),
 grades text[] NOT NULL DEFAULT '{}', months integer CHECK(months BETWEEN 1 AND 600),
 active boolean NOT NULL DEFAULT true, version int NOT NULL DEFAULT 1,
 UNIQUE(id,kind)
);
CREATE UNIQUE INDEX qualification_label ON dc.qualification(kind,lower(regexp_replace(label,'\s','','g')));
CREATE TABLE dc.qualification_source (
 row_no int PRIMARY KEY,label text NOT NULL,source_type text NOT NULL,tier text NOT NULL CHECK(tier IN ('1군','2군')),
 UNIQUE(row_no,tier)
);
ALTER TABLE dc.qualification ADD COLUMN source_type text NOT NULL DEFAULT '',
 ADD COLUMN source_row int REFERENCES dc.qualification_source,
 ADD FOREIGN KEY(source_row,tier) REFERENCES dc.qualification_source(row_no,tier),
 ADD CHECK(kind<>'CERTIFICATE' OR tier IS NOT NULL);
GRANT SELECT ON dc.qualification_source TO dc_app;
INSERT INTO dc.qualification(id,kind,label,active,grades)
 SELECT code,CASE WHEN group_code='GROWTH_CERT_OPTION' THEN 'CERTIFICATE' ELSE 'LANGUAGE' END,label,is_active,
 CASE WHEN label LIKE 'OPIc%' THEN ARRAY['NL','NM','NH','IL','IM1','IM2','IM3','IH','AL']
 WHEN label='JLPT' THEN ARRAY['N5','N4','N3','N2','N1'] ELSE '{}'::text[] END
 FROM dc.code_item WHERE group_code='GROWTH_LANGUAGE_OPTION'
 ON CONFLICT DO NOTHING;

CREATE TABLE dc.qualification_request (
 id uuid PRIMARY KEY, student_uid text NOT NULL REFERENCES dc.student,
 kind text NOT NULL CHECK(kind IN ('CERTIFICATE','LANGUAGE')), label text NOT NULL,
 qualification_id text, FOREIGN KEY(qualification_id,kind) REFERENCES dc.qualification(id,kind),
 issuer text NOT NULL, serial text NOT NULL, score text NOT NULL,
 acquired date NOT NULL, expires date CHECK(expires>=acquired),
 status text NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING','APPROVED','REJECTED','REVOKED')),
 reason text NOT NULL DEFAULT '', submitted timestamptz NOT NULL DEFAULT now(), reviewed timestamptz,
 CHECK(status<>'APPROVED' OR (qualification_id IS NOT NULL AND reviewed IS NOT NULL)),
 CHECK(status NOT IN ('REJECTED','REVOKED') OR length(trim(reason))>0)
);
CREATE INDEX qualification_queue ON dc.qualification_request(status,submitted DESC,id);
CREATE INDEX qualification_history ON dc.qualification_request(student_uid,submitted DESC,id);
CREATE UNIQUE INDEX qualification_one ON dc.qualification_request(student_uid,qualification_id,
 (CASE WHEN kind='LANGUAGE' THEN acquired END)) NULLS NOT DISTINCT WHERE status='APPROVED';
CREATE UNIQUE INDEX qualification_pending ON dc.qualification_request(student_uid,kind,
 lower(regexp_replace(label,'\s','','g')),(CASE WHEN kind='LANGUAGE' THEN acquired END))
 NULLS NOT DISTINCT WHERE status='PENDING';
ALTER TABLE dc.file_object
 DROP CONSTRAINT file_object_owner_kind_check,
 ADD CONSTRAINT file_object_owner_kind_check CHECK(owner_kind IN
 ('JOB_POSTING','JOB_APPLICATION_ATTEMPT','GROWTH_ENTRY','PROGRAM','PROGRAM_APPLICATION','COUNSEL_REQUEST',
 'STUDENT_PORTFOLIO','MAIN_POPUP','QUALIFICATION')),
 DROP CONSTRAINT file_object_slot_check,
 ADD CONSTRAINT file_object_slot_check CHECK(slot IN
 ('LOGO','ATTACHMENT','RESUME','PORTFOLIO_ATTACHMENT','PROGRAM_ATTACHMENT','PROGRAM_APPLICATION_ATTACHMENT',
 'COUNSEL_ATTACHMENT','PORTFOLIO_PHOTO','PORTFOLIO_DOCUMENT','APPLY_DOCUMENT','PROGRAM_IMAGE','JOB_IMAGE','POPUP_IMAGE','QUALIFICATION_PROOF'));
ALTER TABLE dc.qualification_request ADD COLUMN file_id text UNIQUE REFERENCES dc.file_object NOT NULL,
 ADD CHECK ((status='PENDING')=(reviewed IS NULL));
ALTER TABLE dc.qualification ADD CHECK(version>0);
CREATE TABLE dc.qualification_event (
 request_id uuid REFERENCES dc.qualification_request, actor text NOT NULL REFERENCES dc.person,
 status text NOT NULL, reason text NOT NULL, created timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(request_id,status)
);
ALTER TABLE dc.qualification_event ADD CHECK(status IN ('PENDING','REJECTED','APPROVED','REVOKED'));
CREATE TRIGGER qualification_immutable BEFORE UPDATE OR DELETE ON dc.qualification_event
 FOR EACH ROW EXECUTE FUNCTION dc.reject_history_change();
GRANT SELECT,INSERT ON dc.qualification_event TO dc_app;
GRANT SELECT,INSERT,UPDATE ON dc.qualification,dc.qualification_request TO dc_app;

CREATE VIEW dc.verified_award AS
 SELECT student_uid,qualification_id,acquired,score,expires,reviewed FROM dc.qualification_request WHERE status='APPROVED'
 UNION ALL
 SELECT s.intg_uid,coalesce(q.id,'legacy:'||s.cert_id),s.acquired_dt,'',NULL,s.acquired_dt::timestamptz
 FROM dc.student_cert s JOIN dc.cert c USING(cert_id)
 LEFT JOIN dc.qualification q ON q.kind='CERTIFICATE' AND lower(regexp_replace(q.label,'\s','','g'))=lower(regexp_replace(c.label,'\s','','g'))
 WHERE s.verified AND s.acquired_dt IS NOT NULL;

ALTER TABLE dc.qualification ADD COLUMN goal_key text GENERATED ALWAYS AS
 (upper(regexp_replace(regexp_replace(label,'\s*\(영어\)$',''),'\s','','g'))) STORED;
CREATE INDEX qualification_goal_key ON dc.qualification(goal_key) WHERE active;
CREATE FUNCTION dc.qualification_goal(goal text)
RETURNS TABLE(qid text,category text,target text,grades text[]) LANGUAGE sql STABLE AS $$
 WITH t AS (SELECT upper(regexp_replace(goal,'\s','','g')) AS title),
 candidates AS (
 SELECT title AS key,'' AS target FROM t UNION ALL
 SELECT regexp_replace(title,'(자격증)?(취득|합격|획득)$',''),'' FROM t UNION ALL
 SELECT parts[1],parts[2] FROM t, LATERAL regexp_matches(title,
 '^(.+?)([0-9]+[.][0-9]+|[0-9]+|[A-Z]{1,3}[0-9]?)(점|등급|급)?(이상|취득|달성)?$') parts
 )
 SELECT id,kind,c.target,q.grades FROM candidates c JOIN dc.qualification q ON q.goal_key=c.key
 WHERE active AND (c.target='' OR kind='LANGUAGE')
 ORDER BY length(key) DESC,id LIMIT 1
$$;
CREATE FUNCTION dc.award_meets(target text,grades text[],score text) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$
 SELECT CASE WHEN coalesce(target,'') IN ('','취득','이상','응시','합격') THEN true
 WHEN cardinality(grades)>0 THEN EXISTS(SELECT 1 FROM unnest(grades) WITH ORDINALITY g(label,n)
 WHERE target=label AND array_position(grades,upper(score))>=n)
 WHEN score ~ '^[0-9]+(\.[0-9]+)?$' THEN score::numeric >= substring(target FROM '[0-9]+\.?[0-9]*')::numeric
 ELSE false END
$$;
CREATE FUNCTION dc.roadmap_effective(p_student text,p_as_of timestamptz)
 RETURNS TABLE(item dc.roadmap_item,qid text,category text,effective_status text,verified_at timestamptz)
 LANGUAGE sql STABLE AS $$
 SELECT i,g.qid,g.category,
 CASE WHEN g.category IS NULL THEN i.status WHEN a.reviewed IS NULL THEN 'TODO' ELSE 'DONE' END,
 a.reviewed FROM dc.roadmap_item i
 LEFT JOIN LATERAL dc.qualification_goal(CASE WHEN i.axis='GROWTH' AND i.origin_code='BASE'
   AND i.link_kind IS NULL THEN i.title END) g ON true
 LEFT JOIN LATERAL (
   SELECT v.reviewed FROM dc.verified_award v JOIN dc.qualification q ON q.id=v.qualification_id
   WHERE v.student_uid=i.student_uid AND q.kind=g.category AND q.id=g.qid
     AND (v.expires IS NULL OR v.expires >= (p_as_of AT TIME ZONE 'Asia/Seoul')::date)
     AND (g.category='CERTIFICATE' OR dc.award_meets(g.target,g.grades,v.score))
   ORDER BY v.reviewed DESC LIMIT 1
 ) a ON g.category IS NOT NULL WHERE i.student_uid=p_student
$$;
GRANT SELECT ON dc.verified_award TO dc_app;
CREATE OR REPLACE FUNCTION dc.roadmap_progress(p_student text,p_as_of timestamptz)
 RETURNS TABLE(done integer,total integer,pct integer) LANGUAGE sql STABLE AS $$
 SELECT count(*) FILTER(WHERE effective_status='DONE')::int,count(*)::int,
 coalesce(round(100.0*count(*) FILTER(WHERE effective_status='DONE')/nullif(count(*),0))::int,0)
 FROM dc.roadmap_effective(p_student,p_as_of) WHERE dc.roadmap_item_alive(effective_status,(item).entry,(item).expires_at,p_as_of)
$$;
INSERT INTO dc.menu(menu_code,parent_code,portal,label,route,sort_order)
 VALUES('system.qualifications','system','admin','자격·어학 인증 관리','/system/qualifications',27);
INSERT INTO dc.menu_auth(menu_code,role_code) VALUES('system.qualifications','AUTH0006');

UPDATE dc.auth_role SET version=version+1 WHERE role_code='AUTH0006';
