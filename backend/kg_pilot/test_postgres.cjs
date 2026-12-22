// NODE_PATH must point at a temporary installation of @electric-sql/pglite.
const assert = require('node:assert/strict')
const {readFileSync} = require('node:fs')
const path = require('node:path')
const {PGlite} = require('@electric-sql/pglite')
const migration = n => readFileSync(path.join(__dirname,'../migrations',n),'utf8')
;(async () => {
  const db = new PGlite()
  await db.exec('CREATE SCHEMA dc; CREATE ROLE dc_app')
  await db.exec(migration('001_foundation.sql'))
  await db.exec(migration('221_job_knowledge_graph.sql'))
  await db.exec(migration('222_job_knowledge_graph_competencies.sql'))
  await db.exec(`
    INSERT INTO job_kg.source VALUES ('s','Synthetic',NULL,'Test only','2026-12-22');
    INSERT INTO job_kg.job(job_key,name,state,source_key) VALUES ('a','A','approved','s'),('b','B','draft','s');
    INSERT INTO job_kg.skill(skill_key,name) VALUES ('x','X'),('y','Y');
    INSERT INTO job_kg.job_skill VALUES
      ('a','x',0.9,true,'s','test:x','approved','tester',now()),
      ('a','y',0.5,false,'s','test:y','draft',NULL,NULL),
      ('b','x',0.9,true,'s','test:b','approved','tester',now());
    INSERT INTO job_kg.department_candidate VALUES
      ('본부','자산경영빅데이터학과','active',NULL,NULL),
      ('미래융합대학','자산경영빅데이터학과','active',NULL,NULL);
    INSERT INTO dc.department VALUES ('C','D','공과대학','컴퓨터공학과','학부');
    INSERT INTO job_kg.department_candidate VALUES ('공과대학','컴퓨터공학과','active','C','D');
    INSERT INTO job_kg.department_job VALUES
      ('공과대학','컴퓨터공학과','a','test','s','test:dept','approved','tester',now()),
      ('본부','자산경영빅데이터학과','a','test','s','test:unlinked','approved','tester',now()),
      ('미래융합대학','자산경영빅데이터학과','a','test','s','test:draft','draft',NULL,NULL);
  `)
  await assert.rejects(db.exec("UPDATE job_kg.job_skill SET state='approved' WHERE skill_key='y'"),/check constraint/)
  await assert.rejects(db.exec("UPDATE job_kg.job_skill SET importance=0 WHERE skill_key='x'"),/check constraint/)
  await assert.rejects(db.exec("INSERT INTO job_kg.department_candidate VALUES ('본부','자산경영빅데이터학과','active',NULL,NULL)"),/duplicate/)
  await db.exec('SET ROLE dc_app')
  assert.deepEqual((await db.query('SELECT job_key,skill_key FROM job_kg.approved_requirements')).rows,
    [{job_key:'a',skill_key:'x'}])
  assert.deepEqual((await db.query('SELECT * FROM job_kg.approved_academic_affinity')).rows,
    [{college_code:'C',dept_code:'D',job_key:'a'}])
  await assert.rejects(db.exec('SELECT * FROM job_kg.job'),/permission denied/)
  await assert.rejects(db.exec("UPDATE job_kg.job SET name='changed'"),/permission denied/)
  await db.close()
  console.log('PostgreSQL DDL, review visibility, constraints, duplicate-department handling and grants passed.')
})().catch(e => {console.error(e);process.exitCode=1})
