import unittest
from collections import Counter

from .compile_graph import key
from .demo import inputs, sample
from app.job_ranking import rank


def row(j,s,required=True):
    return dict(job_key=j,job_name=j,skill_key=s,skill_name=s,importance=1,
                required=required,source_key='test',source_reference='test:proof')


def evidence(s,strength=1,confidence=1,ref='test'):
    return dict(skill_key=s,strength=strength,confidence=confidence,evidence_ref=ref)


class RankTests(unittest.TestCase):
    def test_expanded_catalog_graph(self):
        catalog,graph,rows=inputs()
        self.assertEqual(len(catalog['jobs']),285)
        self.assertEqual(len(rows),1710)
        self.assertEqual(set(Counter(r['job_key'] for r in rows).values()),{6})
        self.assertEqual(len(graph['nodes']),len({key(n['name']) for n in graph['nodes']}))
        self.assertEqual(len(graph['requirements']),len({(e['job_id'],e['node_id']) for e in graph['requirements']}))
        self.assertTrue(all(e['status']=='draft' for e in graph['requirements']))
        self.assertTrue(all(len(d['mappings'])==(8 if d['status']=='active' else 0) for d in catalog['departments']))

    def test_demo(self):
        first=sample()
        self.assertEqual(len(first['recommendations']),5)
        self.assertEqual(first,sample())
        self.assertTrue(all(r['matched_count']+len(r['unconfirmed'])==r['node_count']
                            for r in first['recommendations']))

    def test_normalized_no_size_advantage(self):
        rows=[row('a',s) for s in 'ab']+[row('b',s) for s in 'cdef']
        got=rank(rows,[evidence(s) for s in 'acd'])
        self.assertEqual([r['score'] for r in got],[42.5,42.5])
        self.assertEqual([r['job_key'] for r in got],['a','b'])

    def test_cross_major_and_no_affinity_only(self):
        rows=[row(j,s) for j in 'ab' for s in ('abcd' if j=='a' else 'efgh')]
        got=rank(rows,[evidence(s) for s in 'abcde'],['b'])
        self.assertEqual([r['job_key'] for r in got],['a','b'])
        self.assertEqual(got[1]['academic_affinity_points'],15)
        self.assertEqual(rank(rows,[],['b']),[])
        self.assertEqual(rank(rows,[evidence('a')])[0]['academic_affinity_points'],0)

    def test_confidence_best_and_tiebreak(self):
        rows=[row('b','a'),row('a','a')]
        ev=[evidence('a',.8,.5,'z'),evidence('a',.5,.8,'a')]
        out=rank(rows,ev)
        self.assertEqual(out,rank(reversed(rows),reversed(ev)))
        self.assertEqual(out[0]['job_key'],'a')
        self.assertEqual(out[0]['score'],34)
        self.assertEqual(out[0]['matched'][0]['evidence_ref'],'a')
        self.assertEqual(out[0]['unconfirmed'],[])

    def test_reject_nan_and_duplicate_edges(self):
        with self.assertRaises(ValueError):
            rank([row('a','a')],[evidence('a',float('nan'))])
        with self.assertRaises(ValueError):
            rank([row('a','a'),row('a','a')],[evidence('a')])
