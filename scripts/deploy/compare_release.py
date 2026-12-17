"""Offline, release-specific catalog comparison. Never connects to a database.

python compare_release.py local-audit.json rehearsal-after.json
  --data-before before.json --data-after rehearsal-after.json
Only object identifiers and differing field names are reported, never row values.
"""
import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

SECTIONS = ('relations', 'columns', 'constraints', 'indexes', 'views',
            'functions', 'triggers', 'policies')
KEY_LENGTHS = (2, 3, 3, 3, 2, 3, 3, 3)
EXCLUDED = {'dc.schema_migration', 'dc.growth_profile'}


class InvalidSnapshot(ValueError):
    pass


def digest(value):
    return hashlib.sha256(json.dumps(value, default=str, ensure_ascii=False).encode()).hexdigest()


def one(rows, key):
    matches = [r for r in rows if r[:len(key)] == list(key)]
    if len(matches) != 1:
        raise InvalidSnapshot('expected exactly one catalog object: ' + '.'.join(key))
    return matches[0]


def normalized(snapshot):
    d = copy.deepcopy(snapshot.get('schema_definitions'))
    if not isinstance(d, list) or len(d) != 8 or any(not isinstance(s, list) for s in d):
        raise InvalidSnapshot('schema_definitions must contain all eight catalog sections')
    for rows, n in zip(d, KEY_LENGTHS):
        keys = []
        for row in rows:
            if not isinstance(row, list) or len(row) < n or not all(isinstance(x, str) for x in row[:n]):
                raise InvalidSnapshot('invalid catalog row')
            keys.append(tuple(row[:n]))
        if len(set(keys)) != len(keys):
            raise InvalidSnapshot('duplicate catalog object')
    r = one(d[0], ('dc', 'org_code_remap'))
    if len(r) != 5 or r[2:4] != ['r', 'postgres'] or r[4] not in (None, '{postgres=arwdDxtm/postgres}'):
        raise InvalidSnapshot('unapproved relation owner/ACL: dc.org_code_remap')
    r[4] = None
    company = one(d[1], ('dc', 'counsel_request', 'desired_company'))
    topic = one(d[1], ('dc', 'counsel_request', 'topic_group'))
    if len(company) != 12 or len(topic) != 12 or (company[3], topic[3]) not in ((21, 22), (22, 23)):
        raise InvalidSnapshot('unapproved column ordinal pair: dc.counsel_request')
    company[3], topic[3] = 21, 22
    # Release-specific equivalence: ((A AND B) AND C AND D) ==
    # (A AND B AND C AND D), including SQL UNKNOWN. No generic SQL rewrite.
    constraint = one(d[2], ('dc', 'growth_profile', 'ck_growth_profile_target_company'))
    grouped = "CHECK (((target_company IS NULL) OR (((char_length(target_company) >= 1) AND (char_length(target_company) <= 200)) AND (target_company = btrim(target_company)) AND (target_company !~ '[[:cntrl:]]'::text))))"
    flat = "CHECK (((target_company IS NULL) OR ((char_length(target_company) >= 1) AND (char_length(target_company) <= 200) AND (target_company = btrim(target_company)) AND (target_company !~ '[[:cntrl:]]'::text))))"
    if len(constraint) != 4 or constraint[3] not in (grouped, flat):
        raise InvalidSnapshot('unapproved CHECK definition: dc.growth_profile.ck_growth_profile_target_company')
    constraint[3] = flat
    for name, groups in (
        ('academic_people', (('0001', '0002'), ('0003', '0004', '0005'))),
        ('department_staff_candidates', (('0002', '0004'),)),
        ('student_core_competency_course', (('ACE1', 'ACE2', 'ACE3', 'ACE4', 'ACE5'),)),
    ):
        row = one(d[4], ('dc', name))
        if len(row) != 3 or not isinstance(row[2], str):
            raise InvalidSnapshot('invalid view definition: dc.' + name)
        for codes in groups:
            old = '((ARRAY[' + ', '.join("'" + c + "'::character varying" for c in codes) + '])::text[])'
            new = '(ARRAY[' + ', '.join("('" + c + "'::character varying)::text" for c in codes) + '])'
            if row[2].count(old) + row[2].count(new) != 1:
                raise InvalidSnapshot('unapproved ARRAY fragment: dc.' + name)
            row[2] = row[2].replace(old, new)
    return d


def schema_compare(left, right):
    a, b = normalized(left), normalized(right)
    differences = []
    for section, n, ar, br in zip(SECTIONS, KEY_LENGTHS, a, b):
        am, bm = {tuple(r[:n]): r for r in ar}, {tuple(r[:n]): r for r in br}
        for key in sorted(am.keys() | bm.keys()):
            if am.get(key) != bm.get(key):
                differences.append({'section': section, 'object': '.'.join(key),
                                    'reason': 'missing' if key not in am or key not in bm else 'definition'})
        if list(am) != list(bm) and am.keys() == bm.keys():
            differences.append({'section': section, 'reason': 'object_order'})
    return {'status': 'PASS' if a == b else 'FAIL',
            'raw_hashes': [digest(left['schema_definitions']), digest(right['schema_definitions'])],
            'normalized_hashes': [digest(a), digest(b)], 'differences': differences}


def data_compare(before, after):
    maps = []
    for snapshot in (before, after):
        data = snapshot.get('data')
        if not isinstance(data, dict):
            raise InvalidSnapshot('missing data fingerprint map')
        selected = {k: v for k, v in data.items() if k.startswith('dc.') and k not in EXCLUDED}
        if not selected:
            raise InvalidSnapshot('empty dc data fingerprint map')
        for key, value in selected.items():
            if (not isinstance(value, dict) or not {'count', 'hash'} <= value.keys()
                    or type(value['count']) is not int or value['count'] < 0
                    or not isinstance(value['hash'], str) or not value['hash']):
                raise InvalidSnapshot('invalid data fingerprint: ' + key)
        maps.append(selected)
    a, b = maps
    differences = []
    for key in sorted(a.keys() | b.keys()):
        fields = ['missing'] if key not in a or key not in b else [f for f in ('count', 'hash') if a[key][f] != b[key][f]]
        if fields:
            differences.append({'object': key, 'fields': fields})
    return {'status': 'FAIL' if differences else 'PASS', 'tables_compared': len(a.keys() & b.keys()),
            'excluded': sorted(EXCLUDED), 'differences': differences}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference')
    parser.add_argument('candidate')
    parser.add_argument('--data-before')
    parser.add_argument('--data-after')
    args = parser.parse_args()
    if bool(args.data_before) != bool(args.data_after):
        parser.error('--data-before and --data-after must be supplied together')
    try:
        result = {'schema': schema_compare(read(args.reference), read(args.candidate))}
        if args.data_before:
            result['data_preservation'] = data_compare(read(args.data_before), read(args.data_after))
        passed = all(v['status'] == 'PASS' for v in result.values())
        result['status'] = 'PASS' if passed else 'FAIL'
    except InvalidSnapshot as exc:
        result, passed = {'status': 'FAIL', 'validation_error': str(exc)}, False
    except (OSError, ValueError, TypeError, KeyError, IndexError):
        # Never echo parser exceptions: they can contain source data.
        result, passed = {'status': 'FAIL', 'validation_error': 'unreadable or malformed snapshot'}, False
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
