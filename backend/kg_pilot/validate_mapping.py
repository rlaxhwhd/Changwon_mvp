"""Validate the separate draft catalog; no writes, approval, or academic-ID guesses."""
from collections import Counter
import json
from pathlib import Path
import sys


def validate(data):
    ids = [job['id'] for job in data['jobs']]
    names = [job['name'] for job in data['jobs']]
    identities = [(d['college'], d['name']) for d in data['departments']]
    for values in (ids, names, identities):
        if len(set(values)) != len(values):
            raise ValueError('duplicate job identity or college/department')
    known = set(ids)
    counts = Counter()
    for dept in data['departments']:
        status = dept['status']
        entries = dept['mappings']
        if status not in ('active', 'planned'):
            raise ValueError(f'unexpected department status {status}')
        if (status == 'active' and len(entries) < 8) or (status == 'planned' and entries):
            raise ValueError(f'incorrect mapping coverage: {dept["college"]}/{dept["name"]}')
        refs = [entry['job_id'] for entry in entries]
        if len(set(refs)) != len(refs) or not set(refs) <= known:
            raise ValueError(f'duplicate or unknown job in {dept["name"]}')
        if any(entry['review_status'].lower() != 'draft' or not entry['rationale'].strip()
               for entry in entries):
            raise ValueError(f'mappings must remain draft with rationale: {dept["name"]}')
        counts[status] += 1
        counts['mappings'] += len(entries)
    return dict(counts, jobs=len(ids))


if __name__ == '__main__':
    print(json.dumps(validate(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8')))))
