"""DB·네트워크 없는 /match 계약: python -m unittest deploy/rag/eval/test_match.py"""
import math
from pathlib import Path
import sys
import unittest
from unittest import mock

from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import service  # noqa: E402


class MatchTests(unittest.TestCase):
    def setUp(self):
        service.label_vectors.clear()

    def run_match(self, vectors, queries=('q1', 'q2'), labels=('SQL', 'far')):
        def embed(texts):
            return [vectors[text.rsplit('Query: ', 1)[-1]] for text in texts]
        with mock.patch.object(service, 'embed', embed):
            return service.match(service.Match(queries=list(queries), labels=list(labels)))['matches']

    def test_nearest_first_with_floor_and_no_student_cache(self):
        got = self.run_match({'SQL': [2, 0], 'far': [-1, 0], 'q1': [1, 1], 'q2': [3, 0]})
        self.assertEqual([hit['query'] for hit in got['SQL']], [1, 0])
        self.assertNotIn('far', got)
        self.assertEqual(set(service.label_vectors), {'SQL', 'far'})
        self.assertFalse(any('q1' in text for _, text in service.query_cache))

    def test_labels_of_other_departments_stay_cached(self):
        vectors = {'SQL': [1, 0], 'far': [0, 1], 'q1': [1, 0], 'q2': [1, 0]}
        self.run_match(vectors, labels=('SQL',))
        self.run_match(vectors, labels=('far',))
        self.assertEqual(set(service.label_vectors), {'SQL', 'far'})

    def test_bad_vectors_are_503_and_never_cached(self):
        good = {'SQL': [1, 0], 'far': [0, 1], 'q1': [1, 0], 'q2': [1, 0]}
        for name, bad in (('SQL', [0, 0]), ('SQL', [math.nan, 1]), ('SQL', [math.inf, 1]), ('SQL', [1, 0, 0]),
                          ('q1', [0, 0]), ('q2', [1, 0, 0])):
            with self.subTest(name=name, bad=bad):
                service.label_vectors.clear()
                with self.assertRaises(HTTPException) as caught:
                    self.run_match({**good, name: bad})
                self.assertEqual(caught.exception.status_code, 503)
                if name == 'SQL':
                    self.assertEqual(service.label_vectors, {})
        # 임베딩 서버가 요청보다 적은 벡터를 주면 실제 embed() 의 개수 검증이 503 으로 끝낸다.
        service.label_vectors.clear()
        response = mock.Mock(**{'json.return_value': {'embeddings': [[1, 0]]}})
        with mock.patch.object(service.httpx.Client, 'post', return_value=response):
            with self.assertRaises(HTTPException) as caught:
                service.match(service.Match(queries=['q1'], labels=['SQL', 'far']))
        self.assertEqual(caught.exception.status_code, 503)
        self.assertEqual(service.label_vectors, {})
        # 실패 뒤에도 슬롯이 반환된다.
        self.assertTrue(all(service.slots.acquire(blocking=False) for _ in range(4)))
        for _ in range(4):
            service.slots.release()


if __name__ == '__main__':
    unittest.main()
