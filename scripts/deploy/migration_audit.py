"""Release-only data preservation audit; hashes only, never row payloads."""
import json
import sys
from pathlib import Path

sys.path.insert(0, '/app')
import psycopg
from psycopg import sql
from app.settings import settings


def snapshot(profile='legacy211-214', intent=None):
    if profile not in ('legacy211-214', 'portal215-217', 'qualification218-220', 'knowledge221-227', 'staff228-236'):
        raise ValueError('Unreviewed data audit profile')
    if profile == 'staff228-236' and (not isinstance(intent,dict) or 'newAuthKeys' not in intent or 'expected' not in intent):
        raise ValueError('Staff preservation intent is required')
    out = {}
    with psycopg.connect(**settings.connection_kwargs()) as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        conn.execute("SET LOCAL statement_timeout='120s'")
        tables = conn.execute("""SELECT schemaname,tablename FROM pg_tables
            WHERE schemaname IN ('dc','academic','eco','job_kg') ORDER BY 1,2""").fetchall()
        for schema, table in tables:
            key = schema + '.' + table
            omitted = []
            if profile == 'legacy211-214' and key in ('academic.dc_v_usr_inf', 'academic.local_usr_inf',
                       'academic.v_usr_inf', 'academic.v_usr_inf_dup_inf'):
                omitted = ['post', 'addr1']
                if key in ('academic.v_usr_inf', 'academic.v_usr_inf_dup_inf'):
                    omitted.append('addr2')
            if profile == 'legacy211-214' and key == 'dc.auth_user_event':
                omitted = ['ip']  # additive nullable column in 213
            if key == 'dc.schema_migration':
                omitted = ['applied_at']  # execution time differs between rehearsal and production
            if profile == 'portal215-217' and key == 'dc.main_popup':
                # Compare the exact migration-217 projection, not a blanket exclusion of
                # position/version. Pre-217 rows are projected to their expected values;
                # post-217 rows retain their actual values, so any wrong value fails.
                query = sql.SQL("""SELECT count(*), md5(coalesce(string_agg(h,'' ORDER BY h),''))
                  FROM (SELECT md5(((j-'updated_at') || CASE WHEN j ? 'pos_x' THEN '{{}}'::jsonb
                    ELSE jsonb_build_object('pos_x',CASE WHEN total=1 THEN 5000
                      ELSE round(10000.0*(n-1)/(total-1))::integer END,
                      'pos_y',5000,'width_px',340,'version',(j->>'version')::bigint+1) END)::text) h
                    FROM (SELECT to_jsonb(t) j,row_number() OVER (ORDER BY sort_order,id) n,
                                 count(*) OVER () total FROM {} t) positioned) rows""").format(sql.Identifier(schema, table))
                count, digest = conn.execute(query).fetchone()
            elif profile == 'staff228-236':
                count, digest = staff_fingerprint(conn, key, intent)
            else:
                query = sql.SQL("""SELECT count(*), md5(coalesce(string_agg(h,'' ORDER BY h),''))
                    FROM (SELECT md5((to_jsonb(t) - %s::text[])::text) h FROM {} t) rows""").format(sql.Identifier(schema, table))
                count, digest = conn.execute(query, (omitted,)).fetchone()
            out[key] = {'count': count, 'hash': digest}
    return out


STAFF_SEED_FILTERS = {
 'dc.menu': "menu_code NOT IN ('stu-counsel.5','counsel.12','adm-counsel.satisfaction')",
 'dc.menu_auth': "menu_code NOT IN ('stu-counsel.5','counsel.12','adm-counsel.satisfaction')",
 'dc.code_group': "group_code NOT IN ('COUNSEL_SURVEY_AREA','COUNSEL_SURVEY_ITEM')",
 'dc.code_item': "group_code NOT IN ('COUNSEL_SURVEY_AREA','COUNSEL_SURVEY_ITEM')"}
DUMMY = "SELECT s.intg_uid FROM dc.staff s JOIN dc.person p USING(intg_uid) WHERE s.role_code='professor' AND p.source='local' AND s.intg_uid LIKE 'local:%'"


def staff_fingerprint(conn, key, intent=None, expected=False):
    # JSON projection compares every old field; only independently listed target changes are transformed.
    table=sql.Identifier(*key.split('.'))
    query=sql.SQL('SELECT to_jsonb(t) j FROM {} t').format(table)
    if key=='dc.schema_migration':
        query=sql.SQL("SELECT to_jsonb(t)-'applied_at' j FROM {} t").format(table)
    if key in STAFF_SEED_FILTERS:
        query += sql.SQL(' WHERE '+STAFF_SEED_FILTERS[key])
    if key=='dc.auth_user' and intent:
        query=sql.SQL("SELECT CASE WHEN (t.person_uid||chr(9)||t.role_code)=ANY(%s) THEN to_jsonb(t)-'valid_from' ELSE to_jsonb(t) END j FROM {} t").format(table)
        params=(intent['newAuthKeys'],)
    else: params=()
    if expected:
        removed={'dc.person':'intg_uid','dc.staff':'intg_uid','dc.department_staff_assignment':'staff_uid','dc.org_assignment':'staff_uid',
                 'dc.advisor_assignment':'professor_uid','dc.notification':'recipient_uid','dc.fixture_student_scope':'staff_uid'}
        if key in removed:
            query=sql.SQL('SELECT to_jsonb(t) j FROM {} t WHERE {} NOT IN ('+DUMMY+')').format(table,sql.Identifier(removed[key]))
        if key=='dc.auth_role':
            query=sql.SQL("""SELECT to_jsonb(t)||jsonb_build_object('version',version+CASE WHEN role_code='career' THEN 2 WHEN role_code IN ('psych','student','AUTH0006') THEN 1 ELSE 0 END)
              ||CASE WHEN role_code IN ('career','psych') THEN jsonb_build_object('base_group',false,'description','\uba85\uc2dc \ubd80\uc5ec \u2014 \ud604\ud589 \uc2e4\ubb34 \uc0c1\ub2f4\uc0ac(AUTH0012, \uae30\ubcf8\uadf8\ub8f9 N)\ub97c \uc9c4\ub85c\xb7\uc2ec\ub9ac\ub85c \ub098\ub208 \uac83. \uad00\ub9ac\uc790\uac00 \uc0ac\ub78c\uc5d0\uac8c \ubd80\uc5ec\ud55c\ub2e4') ELSE '{}'::jsonb END j FROM dc.auth_role t""")
        if key=='dc.metadata_revision':
            query=sql.SQL("SELECT to_jsonb(t)||jsonb_build_object('revision',revision+7) j FROM dc.metadata_revision t")
        if key=='dc.auth_user':
            query=sql.SQL("SELECT to_jsonb(t) j FROM dc.auth_user t UNION ALL SELECT jsonb_build_object('person_uid',s.intg_uid,'role_code',s.role_code,'valid_to',NULL) j FROM dc.staff s WHERE s.role_code IN ('career','psych') AND NOT EXISTS(SELECT 1 FROM dc.auth_user a WHERE a.person_uid=s.intg_uid AND a.role_code=s.role_code)")
            params=()
        if key=='dc.counsel_schedule_slot':
            query=sql.SQL("SELECT to_jsonb(t) j FROM dc.counsel_schedule_slot t WHERE NOT(kind='EXCLUDED' AND EXISTS(SELECT 1 FROM dc.staff st WHERE st.intg_uid=t.staff_uid AND st.role_code='professor' AND st.intg_uid NOT IN ("+DUMMY+")))")
        if key=='dc.counsel_schedule':
            query=sql.SQL("SELECT to_jsonb(t)||CASE WHEN EXISTS(SELECT 1 FROM dc.counsel_schedule_slot s JOIN dc.staff st ON st.intg_uid=s.staff_uid WHERE s.staff_uid=t.staff_uid AND s.kind='EXCLUDED' AND st.role_code='professor' AND st.intg_uid NOT IN ("+DUMMY+")) THEN jsonb_build_object('version',t.version+1) ELSE '{}'::jsonb END j FROM dc.counsel_schedule t")
        if key=='dc.department_staff_assignment':
            query=sql.SQL(r"""SELECT to_jsonb(a)||CASE WHEN a.is_active AND a.legacy_id IS NULL AND NOT a.snapshot ? 'intg_uid' AND u.intg_uid IS NOT NULL THEN jsonb_build_object('snapshot',a.snapshot||jsonb_build_object('intg_uid',u.intg_uid)) ELSE '{}'::jsonb END j FROM dc.department_staff_assignment a
            LEFT JOIN LATERAL (SELECT intg_uid FROM academic.dc_v_usr_inf u WHERE u.emp_no=a.staff_uid AND u.hofc_sta_cd='0006' AND u.intg_uid IS NOT NULL AND u.user_ty_cd=CASE a.role_code WHEN 'assistant' THEN '0004' ELSE '0002' END AND u.usr_nm::text=a.snapshot->>'name' AND regexp_replace(u.hp::text,'\D','','g')=regexp_replace(a.snapshot->>'mobile','\D','','g') LIMIT 1) u ON true
            WHERE a.staff_uid NOT IN ("""+DUMMY+")")
    wrapped=sql.SQL("SELECT count(*),md5(coalesce(string_agg(md5(j::text),'' ORDER BY md5(j::text)),'')) FROM ({}) projected").format(query)
    return conn.execute(wrapped,params if params else None).fetchone()


def staff_intent():
    keys=['dc.auth_role','dc.auth_user','dc.metadata_revision','dc.person','dc.staff','dc.department_staff_assignment','dc.org_assignment','dc.advisor_assignment','dc.notification','dc.fixture_student_scope','dc.counsel_schedule','dc.counsel_schedule_slot',*STAFF_SEED_FILTERS]
    with psycopg.connect(**settings.connection_kwargs()) as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        if conn.execute("SELECT count(*) FROM (SELECT emp_no,user_ty_cd FROM academic.dc_v_usr_inf WHERE hofc_sta_cd='0006' AND user_ty_cd IN ('0002','0004') AND emp_no IS NOT NULL GROUP BY 1,2 HAVING count(*)>1) d").fetchone()[0]:
            raise ValueError('Ambiguous active staff employee identity')
        if conn.execute(r"SELECT count(*) FROM dc.department_staff_assignment a JOIN academic.dc_v_usr_inf u ON u.emp_no=a.staff_uid AND u.hofc_sta_cd='0006' AND u.user_ty_cd=CASE a.role_code WHEN 'assistant' THEN '0004' ELSE '0002' END AND u.usr_nm::text=a.snapshot->>'name' WHERE a.is_active AND a.legacy_id IS NULL AND NOT a.snapshot ? 'intg_uid' AND regexp_replace(u.hp::text,'\D','','g')=regexp_replace(a.snapshot->>'mobile','\D','','g') AND regexp_replace(u.hp::text,'\D','','g')=''").fetchone()[0]:
            raise ValueError('Empty mobile identity cannot authorize assignment backfill')
        new=conn.execute("SELECT intg_uid||chr(9)||role_code FROM dc.staff s WHERE role_code IN ('career','psych') AND NOT EXISTS(SELECT 1 FROM dc.auth_user a WHERE a.person_uid=s.intg_uid AND a.role_code=s.role_code)").fetchall()
        result={'newAuthKeys':[r[0] for r in new]}
        result['expected']={}
        for key in keys:
            count,digest=staff_fingerprint(conn,key,result,True)
            result['expected'][key]={'count':count,'hash':digest}
        return result


if __name__ == '__main__':
    if sys.argv[2]=='staff-intent':
        data=staff_intent()
    else:
        intent=json.loads(Path(sys.argv[3]).read_text()) if len(sys.argv)>3 else None
        data=snapshot(sys.argv[2] if len(sys.argv)>2 else 'legacy211-214',intent)
    Path(sys.argv[1]).write_text(json.dumps(data,indent=2)+'\n')
