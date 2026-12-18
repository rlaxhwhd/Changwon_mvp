"""Release-only data preservation audit; hashes only, never row payloads."""
import json
import sys
from pathlib import Path

sys.path.insert(0, '/app')
import psycopg
from psycopg import sql
from app.settings import settings


def snapshot():
    out = {}
    with psycopg.connect(**settings.connection_kwargs()) as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        conn.execute("SET LOCAL statement_timeout='120s'")
        tables = conn.execute("""SELECT schemaname,tablename FROM pg_tables
            WHERE schemaname IN ('dc','academic','eco') ORDER BY 1,2""").fetchall()
        for schema, table in tables:
            key = schema + '.' + table
            omitted = []
            if key in ('academic.dc_v_usr_inf', 'academic.local_usr_inf',
                       'academic.v_usr_inf', 'academic.v_usr_inf_dup_inf'):
                omitted = ['post', 'addr1']
                if key in ('academic.v_usr_inf', 'academic.v_usr_inf_dup_inf'):
                    omitted.append('addr2')
            if key == 'dc.auth_user_event':
                omitted = ['ip']  # additive nullable column in 213
            if key == 'dc.schema_migration':
                omitted = ['applied_at']  # execution time differs between rehearsal and production
            query = sql.SQL("""SELECT count(*), md5(coalesce(string_agg(h,'' ORDER BY h),''))
                FROM (SELECT md5((to_jsonb(t) - %s::text[])::text) h FROM {} t) rows""").format(sql.Identifier(schema, table))
            count, digest = conn.execute(query, (omitted,)).fetchone()
            out[key] = {'count': count, 'hash': digest}
    return out


if __name__ == '__main__':
    Path(sys.argv[1]).write_text(json.dumps(snapshot(), indent=2) + '\n')
