"""Print the eco copy-table DDL of migration 186 from backend/eco/vendor_view_columns.json (handoff 0028 rev2 §3-3).

The migration holds this output verbatim between its GENERATED markers; tests/test_eco_vendor_metadata.py
asserts they are equal. Column names, order and PG types come only from the measured vendor metadata.
  backend/.venv/Scripts/python.exe backend/scripts/generate_eco_copy_ddl.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC_PATH = ROOT / 'backend/eco/vendor_view_columns.json'
VIEWS = ('VW_ECO_ROADMAP_PROGRAM_TOPIC', 'VW_ECO_ROADMAP_APPLICATION')
# (application_id, student_id) is the FK target of eco.roadmap_application_skill_point (rev2 §3-3).
UNIQUE = {'VW_ECO_ROADMAP_APPLICATION': ('application_id', 'student_id')}


def generate(spec=None):
    spec = spec if spec is not None else json.loads(SPEC_PATH.read_text(encoding='utf-8'))
    blocks = []
    for view in VIEWS:
        entry = spec['views'][view]
        columns = entry['columns']
        if [c['ORDINAL_POSITION'] for c in columns] != list(range(1, len(columns) + 1)):
            raise ValueError(f'{view}: ordinal positions are not 1..n')
        if any(c['pg_type'] is None for c in columns):
            raise ValueError(f'{view}: unmapped column type')
        lines = [f'  "{c["COLUMN_NAME"]}" {c["pg_type"]}' for c in columns]
        lines.append('  PRIMARY KEY (' + ', '.join(f'"{k}"' for k in entry['key']) + ')')
        if view in UNIQUE:
            lines.append('  UNIQUE (' + ', '.join(f'"{k}"' for k in UNIQUE[view]) + ')')
        blocks.append(f'CREATE TABLE eco.{view.lower()} (\n' + ',\n'.join(lines) + '\n);')
    return '\n'.join(blocks) + '\n'


if __name__ == '__main__':
    print(generate(), end='')
