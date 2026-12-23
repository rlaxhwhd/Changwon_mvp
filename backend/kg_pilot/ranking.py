"""Weighted normalized evidence plus a bounded academic affinity bonus."""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

D = Decimal


def fraction(value):
    if isinstance(value, bool):
        raise ValueError('Numeric strength/confidence required')
    x = D(str(value))
    if not x.is_finite() or not 0 <= x <= 1:
        raise ValueError('Strength/confidence must be finite and in [0,1]')
    return x


def points(value):
    return float((100 * value).quantize(D('.01'), rounding=ROUND_HALF_UP))


def rank(rows, evidence, academic=(), limit=5):
    academic = set(academic)
    best = {}
    for item in evidence:
        ref = item['evidence_ref']
        if not isinstance(ref, str) or not ref.strip():
            raise ValueError('Evidence reference required')
        strength, confidence = fraction(item['strength']), fraction(item['confidence'])
        if not strength * confidence:
            continue
        key = item['skill_key']
        choice = (-strength * confidence, ref, -strength, -confidence)
        if key not in best or choice < best[key]:
            best[key] = choice
    jobs = defaultdict(dict)
    for row in rows:
        job = jobs[row['job_key']]
        key = row['skill_key']
        if key in job:
            raise ValueError('Duplicate requirement')
        job[key] = row
    ranked = []
    for job_key, req in jobs.items():
        numerator = denominator = D(0)
        matched, unknown = [], []
        for key, row in sorted(req.items()):
            weight = (2 if row['required'] else 1) * fraction(row['importance'])
            if weight <= 0:
                raise ValueError('Requirement weight must be positive')
            denominator += weight
            trace = {name: row[name] for name in ('skill_key','skill_name','required','source_key','source_reference')}
            if key not in best:
                unknown.append(trace)
                continue
            effective, ref, strength, confidence = best[key]
            numerator -= effective * weight
            matched.append(dict(trace,evidence_ref=ref,strength=float(-strength),confidence=float(-confidence)))
        if not matched:
            continue
        coverage = numerator / denominator
        competency = D('.85') * coverage
        affinity = D('.15') if job_key in academic else D(0)
        total = competency + affinity
        ranked.append((total,coverage,job_key,dict(
            job_key=job_key,job_name=next(iter(req.values()))['job_name'],score=points(total),
            coverage_pct=points(coverage),competency_points=points(competency),
            academic_affinity_points=points(affinity),matched_count=len(matched),node_count=len(req),
            matched=matched,unconfirmed=unknown)))
    ranked.sort(key=lambda row: (-row[0],-row[1],row[2]))
    return [x[-1] for x in ranked[:limit]]


def rank_local(conn, evidence, college_code, dept_code):
    """Read only the approved graph and academic relationships with verified codes."""
    from psycopg.rows import dict_row
    with conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute('SELECT * FROM job_kg.approved_requirements').fetchall()
        affinity = cur.execute('SELECT job_key FROM job_kg.approved_academic_affinity WHERE college_code=%s AND dept_code=%s',
                               (college_code,dept_code)).fetchall()
        return rank(rows,evidence,[row['job_key'] for row in affinity])
