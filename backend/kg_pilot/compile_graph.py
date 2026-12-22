import hashlib
import json
from pathlib import Path
from collections import Counter
import sys
import unicodedata

SOURCE = 'editorial-draft-only'
CATEGORIES = ['SKILL','KNOWLEDGE','COMPETENCY']
ALIASES = {'structured query language':'sql','sql 질의':'sql','db 설계':'데이터베이스 설계',
           '프로젝트 관리(pm)':'프로젝트 관리','project management':'프로젝트 관리','문서작성':'문서 작성','분광분석':'분광 분석','전시기획':'전시 기획','에너지시스템':'에너지 시스템'}
PREFERRED = {'sql':'SQL','python':'Python'}


def key(label):
    simple = ' '.join(unicodedata.normalize('NFKC',label).split()).casefold()
    return ALIASES.get(simple,simple)


def compile_graph(catalog, segments):
    expected = {job['id'] for job in catalog['jobs']}
    seen, labels, categories, edges = set(), {}, {}, []
    for segment in segments:
        for job_id, specs in segment:
            if job_id not in expected or job_id in seen:
                raise ValueError(f'Unknown or duplicate job: {job_id}')
            seen.add(job_id)
            names = set()
            for label,category,kind in specs:
                canon = key(label)
                if canon in names or not canon or category not in CATEGORIES or kind not in ('required','preferred'):
                    raise ValueError(f'Invalid or duplicate edge {job_id}: {label}/{category}/{kind}')
                names.add(canon)
                labels.setdefault(canon,set()).add(label)
                categories.setdefault(canon,Counter())[category] += 1
                edges.append((job_id,canon,kind))
            if not 6 <= len(names) <= 8:
                raise ValueError(f'{job_id}: {len(names)} nodes, expected 6–8')
    if seen != expected:
        raise ValueError(f'Missing jobs: {sorted(expected-seen)}')
    ids = {name:'node-'+hashlib.sha256(name.encode()).hexdigest()[:20] for name in labels}
    if len(set(ids.values())) != len(ids):
        raise ValueError('Node ID collision')
    nodes=[]
    for name in sorted(labels):
        counts=categories[name]
        category=min(counts,key=lambda c:(-counts[c],CATEGORIES.index(c)))
        label=PREFERRED.get(name, name if name in ALIASES.values() else sorted(labels[name])[0])
        item=dict(id=ids[name],name=label,category=category)
        if len(counts)>1:
            item['category_candidates']=sorted(counts)
        if labels[name] - {label}:
            item['aliases']=sorted(labels[name]-{label})
        nodes.append(item)
    return dict(review_status='draft',source_key=SOURCE,nodes=nodes,requirements=[
        dict(job_id=j,node_id=ids[n],kind=k,status='draft',source_key=SOURCE,
             source_reference=f'editorial-review:{j}/{ids[n]}') for j,n,k in sorted(edges)])


if __name__ == '__main__':
    catalog,*segments=[json.loads(Path(p).read_text()) for p in sys.argv[1:]]
    print(json.dumps(compile_graph(catalog,segments),ensure_ascii=False,indent=2))
