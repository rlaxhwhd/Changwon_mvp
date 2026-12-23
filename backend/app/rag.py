"""Shared retrieval adapter; personal context never enters the vector index."""
from pathlib import Path

import httpx
from fastapi import HTTPException

from .settings import settings


def headers():
    if not settings.rag_enabled or not settings.rag_key_file:
        raise HTTPException(503, '근거 자료 검색 서비스 설정이 필요합니다.')
    return {'X-Rag-Key': Path(settings.rag_key_file).read_text().strip()}


KNOWLEDGE_ORIGIN = '드림캐치 업무 기준'


def sources(payload):
    # 작성 근거 파일·절(doc['source'])은 corpus 관리용이다. 화면에는 내부 파일 경로를 내보내지 않는다.
    return [{'id': f'R{i + 1}', 'kind': 'knowledge', 'title': doc['title'], 'documentId': doc['id'],
             'url': '', 'snippet': doc['text'], 'origin': KNOWLEDGE_ORIGIN, 'version': doc['version']}
            for i, doc in enumerate(payload['documents'])]


def public_sources(items):
    """Saved comments from before the label change still hold file paths in origin."""
    return [{**item, 'origin': KNOWLEDGE_ORIGIN} if item.get('kind') == 'knowledge' else item for item in items or []]


async def search(query: str, kind: str = 'chat'):
    """Raw search payload, including each document id and score."""
    async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
        response = await client.post(settings.rag_url + '/search', headers=headers(),
                                     json={'query': query[:400], 'kind': kind})
        response.raise_for_status()
        return response.json()


async def retrieve(query: str, kind: str = 'chat'):
    return sources(await search(query, kind))


def match_sync(queries, labels):
    """{label: [{query: index, score}…]} — the closest student evidence titles for each skill name."""
    with httpx.Client(timeout=60, trust_env=False) as client:
        response = client.post(settings.rag_url + '/match', headers=headers(),
                               json={'queries': queries, 'labels': labels})
        response.raise_for_status()
        return response.json()['matches']


def retrieve_sync(query: str, kind: str):
    with httpx.Client(timeout=15, trust_env=False) as client:
        response = client.post(settings.rag_url + '/search', headers=headers(),
                               json={'query': query[:400], 'kind': kind})
        response.raise_for_status()
        return sources(response.json())
