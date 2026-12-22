"""Deterministic evidence coverage. Unknown skills are not proof of absence."""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
import json
import sys


def recommend(requirements, evidence, limit=5):
    """Requirements must come from the approved-only view or synthetic tests."""
    best = {}
    for item in evidence:
        strength = Decimal(str(item['strength']))
        if not strength.is_finite() or not 0 < strength <= 1:
            raise ValueError('strength must be finite and in (0,1]')
        key = item['skill_key']
        candidate = (strength, item['evidence_ref'])
        if key not in best or candidate[0] > best[key][0] or (
            candidate[0] == best[key][0] and candidate[1] < best[key][1]
        ):
            best[key] = candidate
    by_job = defaultdict(list)
    for row in requirements:
        by_job[row['job_key']].append(row)
    ranked = []
    for key, rows in by_job.items():
        total, covered = Decimal(0), Decimal(0)
        matched, unknown = [], []
        for row in sorted(rows, key=lambda row: row['skill_key']):
            weight = Decimal(str(row['importance'])) * (2 if row['required'] else 1)
            skill = row['skill_key']
            total += weight
            trace = dict(skill_key=skill, skill_name=row['skill_name'], source_key=row['source_key'],
                         source_reference=row['source_reference'], required=row['required'])
            if skill in best:
                strength, ref = best[skill]
                covered += weight * strength
                matched.append(dict(trace, evidence_ref=ref, strength=float(strength)))
            elif row['required']:
                unknown.append(trace)
        if not matched:
            continue
        ratio = covered / total
        score = int((100 * ratio).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        ranked.append((ratio, {'job_key': key, 'job_name': rows[0]['job_name'],
                              'evidence_coverage': score, 'matched': matched,
                              'unconfirmed_required': unknown}))
    ranked.sort(key=lambda item: (-item[0], item[1]['job_key']))
    return [item for _, item in ranked[:limit]]


def recommend_local(conn, evidence):
    """Read the approved PostgreSQL view only; caller supplies normalized evidence."""
    from psycopg.rows import dict_row
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute('SELECT * FROM job_kg.approved_requirements')
        return recommend(cur.fetchall(), evidence)


if __name__ == '__main__':
    # Offline demo: only explicitly supplied synthetic JSON; no DB/API/LLM calls.
    payload = json.load(sys.stdin)
    print(json.dumps(recommend(payload['synthetic_requirements'], payload['synthetic_evidence']),
                     ensure_ascii=False, indent=2))
