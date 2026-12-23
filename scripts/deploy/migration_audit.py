"""Release-only data preservation audit; hashes only, never row payloads."""
import json
import sys
from pathlib import Path

sys.path.insert(0, '/app')
import psycopg
from psycopg import sql
from app.settings import settings


def snapshot(profile='legacy211-214'):
    if profile not in ('legacy211-214', 'portal215-217', 'qualification218-220', 'knowledge221-227'):
        raise ValueError('Unreviewed data audit profile')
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
            else:
                query = sql.SQL("""SELECT count(*), md5(coalesce(string_agg(h,'' ORDER BY h),''))
                    FROM (SELECT md5((to_jsonb(t) - %s::text[])::text) h FROM {} t) rows""").format(sql.Identifier(schema, table))
                count, digest = conn.execute(query, (omitted,)).fetchone()
            out[key] = {'count': count, 'hash': digest}
    return out


if __name__ == '__main__':
    Path(sys.argv[1]).write_text(json.dumps(snapshot(sys.argv[2] if len(sys.argv)>2 else 'legacy211-214'), indent=2) + '\n')
