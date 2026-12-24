"""Read-only checks for the exact catalog seeds in reviewed migration 236."""
import re
from pathlib import Path


DEFAULTS = {
    'code_group': "'{\"legacy_group\":null,\"is_active\":true}'::jsonb",
    'code_item': "'{\"legacy\":null,\"up_group_code\":null,\"up_code\":null,\"is_active\":true,\"payload\":{},\"version\":1,\"updated_by\":null}'::jsonb",
    'menu': "'{\"is_active\":true,\"version\":1}'::jsonb",
    'menu_auth': "'{}'::jsonb",
}


def checks(source: Path):
    """Compare full seeded rows, including defaults, using frozen SQL's VALUES.

    Existing rows are protected separately by the migration preservation audit.
    No INSERT is executed here; only literal VALUES feed a SELECT comparison.
    """
    text = (source / 'backend/migrations/236_counsel_survey.sql').read_text(encoding='utf-8')
    inserts = re.findall(r'INSERT INTO dc\.(\w+)\(([^)]+)\) VALUES\s*(.*?);', text, re.S)
    if [table for table, _, _ in inserts] != ['code_group', 'code_item', 'code_item', 'menu', 'menu_auth']:
        raise ValueError('Unreviewed migration-236 seed statements')
    expected = {}
    for table, columns, values in inserts:
        columns = [c.strip() for c in columns.split(',')]
        if not all(re.fullmatch(r'[a-z_]+', c) for c in columns):
            raise ValueError('Invalid seed columns')
        pairs = ','.join("'" + c + "',e." + c + ('::jsonb' if c == 'payload' else '') for c in columns)
        select = 'SELECT ' + DEFAULTS[table] + ' || jsonb_build_object(' + pairs + ') j FROM (VALUES ' + values + ') e(' + ','.join(columns) + ')'
        expected.setdefault(table, []).append(select)
    predicates = {
        'code_group': "group_code IN ('COUNSEL_SURVEY_AREA','COUNSEL_SURVEY_ITEM')",
        'code_item': "group_code IN ('COUNSEL_SURVEY_AREA','COUNSEL_SURVEY_ITEM')",
        'menu': "menu_code IN ('stu-counsel.5','counsel.12','adm-counsel.satisfaction')",
        'menu_auth': "menu_code IN ('stu-counsel.5','counsel.12','adm-counsel.satisfaction')",
    }
    result = []
    for table, parts in expected.items():
        actual = 'SELECT to_jsonb(t)' + ("-'updated_at'" if table == 'code_item' else '') + ' j FROM dc.' + table + ' t WHERE ' + predicates[table]
        result.append('WITH expected AS (' + ' UNION ALL '.join(parts) + '), actual AS (' + actual + ') '
                      'SELECT count(*) FROM ((SELECT * FROM expected EXCEPT ALL SELECT * FROM actual) '
                      'UNION ALL (SELECT * FROM actual EXCEPT ALL SELECT * FROM expected)) differences')
    return result
