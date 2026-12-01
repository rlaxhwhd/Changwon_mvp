"""Private retrieval service. Corpus is a reviewed build artifact; embeddings come from Ollama."""
import hashlib
import json
import logging
import os
import re
import secrets
import threading
import time
import uuid
from collections import OrderedDict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

MODEL = os.environ.get('EMBEDDING_MODEL', 'qwen3-embedding:0.6b')
OLLAMA = os.environ.get('OLLAMA_URL', 'http://ollama:11434').rstrip('/')
# Qwen3-Embedding is instruction-aware: queries carry the task, passages do not.
QUERY_TASK = 'Given a question from a university student or career counselor, retrieve the guidance passage that answers it'
SCORE_THRESHOLD = float(os.environ.get('SCORE_THRESHOLD', '0.35'))
CHUNK_CHARS = 600
CHUNKER = 'sentences-600-v1'
CORPUS = Path(__file__).with_name('corpus.json').read_bytes()
DOCUMENTS = {row['id']: row for row in json.loads(CORPUS)}
VERSION = hashlib.sha256(CORPUS).hexdigest()
INDEX = hashlib.sha256(CORPUS + MODEL.encode() + CHUNKER.encode()).hexdigest()
COLLECTION = 'dreamcatch_knowledge_' + INDEX[:12]
QDRANT = os.environ.get('QDRANT_URL', 'http://qdrant:6333')
log = logging.getLogger('rag')
slots = threading.Semaphore(4)
cache_lock = threading.Lock()
query_cache: OrderedDict[str, list[float]] = OrderedDict()
ready = False
index_error = ''


def key(name):
    return Path('/run/secrets/' + name).read_text().strip()


def authenticated(x_rag_key: str = Header(default='')):
    if not secrets.compare_digest(x_rag_key, key('rag_key')):
        raise HTTPException(401, 'Authentication required')


def qdrant(method, path, **kwargs):
    with httpx.Client(timeout=30, trust_env=False) as client:
        response = client.request(method, QDRANT + path, headers={'api-key': key('qdrant_key')}, **kwargs)
        response.raise_for_status()
        return response.json()


def embed(texts):
    with httpx.Client(timeout=120, trust_env=False) as client:
        response = client.post(OLLAMA + '/api/embed', json={
            'model': MODEL, 'input': texts, 'truncate': False, 'options': {'num_ctx': 2048}})
        response.raise_for_status()
        vectors = response.json()['embeddings']
    if len(vectors) != len(texts):
        raise RuntimeError('Embedding count mismatch')
    return vectors


def embed_query(text):
    with cache_lock:
        if text in query_cache:
            query_cache.move_to_end(text)
            return query_cache[text]
    vector = embed(['Instruct: ' + QUERY_TASK + '\nQuery: ' + text])[0]
    with cache_lock:
        query_cache[text] = vector
        while len(query_cache) > 512:
            query_cache.popitem(last=False)
    return vector


def chunks(document):
    # Reviewed documents are short; keep whole sentences and only split long ones.
    parts, current = [], ''
    for sentence in re.split(r'(?<=[.!?])\s+', document['text'].strip()):
        if current and len(current) + len(sentence) + 1 > CHUNK_CHARS:
            parts.append(current)
            current = sentence
        else:
            current = (current + ' ' + sentence).strip()
    if current:
        parts.append(current)
    return [(index, document['title'] + '\n' + part) for index, part in enumerate(parts)]


def build():
    passages = [(document, index, text) for document in DOCUMENTS.values() for index, text in chunks(document)]
    existing = qdrant('GET', '/collections')['result']['collections']
    if any(item['name'] == COLLECTION for item in existing):
        count = qdrant('POST', '/collections/' + COLLECTION + '/points/count', json={'exact': True})['result']['count']
        if count == len(passages):
            return  # Same corpus, model and chunker: reuse without re-embedding.
        qdrant('DELETE', '/collections/' + COLLECTION)
    vectors = []
    for offset in range(0, len(passages), 16):
        vectors += embed([item[2] for item in passages[offset:offset + 16]])
    qdrant('PUT', '/collections/' + COLLECTION, json={
        'vectors': {'size': len(vectors[0]), 'distance': 'Cosine'}, 'on_disk_payload': True})
    qdrant('PUT', '/collections/' + COLLECTION + '/index?wait=true',
           json={'field_name': 'kinds', 'field_schema': 'keyword'})
    points = [{'id': str(uuid.uuid5(uuid.NAMESPACE_URL, INDEX + document['id'] + ':' + str(index))),
               'vector': vector, 'payload': {'documentId': document['id'], 'kinds': document['kinds'], 'version': VERSION}}
              for (document, index, _), vector in zip(passages, vectors)]
    for offset in range(0, len(points), 32):
        qdrant('PUT', '/collections/' + COLLECTION + '/points?wait=true', json={'points': points[offset:offset + 32]})
    count = qdrant('POST', '/collections/' + COLLECTION + '/points/count', json={'exact': True})['result']['count']
    if count != len(points):
        raise RuntimeError('Incomplete knowledge index')


def initialize():
    # The embedding server may be busy or offline; keep retrying instead of failing the container.
    global ready, index_error
    while not ready:
        try:
            build()
            ready, index_error = True, ''
        except Exception as exc:
            index_error = type(exc).__name__
            log.warning('Knowledge index not ready: %s', index_error)
            time.sleep(15)


@asynccontextmanager
async def lifespan(app):
    threading.Thread(target=initialize, daemon=True).start()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


class Search(BaseModel):
    model_config = ConfigDict(extra='forbid')
    query: str = Field(min_length=1, max_length=400)
    kind: Literal['chat', 'roadmap', 'diagnosis', 'counsel', 'comprehensive'] = 'chat'


@app.get('/healthz')
def health():
    return {'status': 'ok' if ready else 'indexing', 'ready': ready, 'error': index_error,
            'documents': len(DOCUMENTS), 'version': VERSION, 'model': MODEL}


@app.post('/search', dependencies=[Depends(authenticated)])
def search(body: Search):
    if not ready:
        raise HTTPException(503, 'Knowledge index is not ready')
    if not slots.acquire(timeout=10):
        raise HTTPException(429, 'Retrieval is busy; retry shortly')
    try:
        try:
            vector = embed_query(body.query)
        except (httpx.HTTPError, RuntimeError, KeyError) as exc:
            raise HTTPException(503, 'Embedding service unavailable') from exc
        # Every kind, including student chat, only sees documents reviewed for that use.
        request = {'query': vector, 'limit': 16, 'with_payload': True, 'score_threshold': SCORE_THRESHOLD,
                   'filter': {'must': [{'key': 'kinds', 'match': {'value': body.kind}}]}}
        hits = qdrant('POST', '/collections/' + COLLECTION + '/points/query', json=request)['result']['points']
        results = []
        seen = set()
        for hit in hits:
            document_id = hit['payload']['documentId']
            if document_id in seen:
                continue
            seen.add(document_id)
            results.append({**DOCUMENTS[document_id], 'score': hit['score'], 'version': VERSION})
            if len(results) == 3:
                break
        return {'documents': results, 'version': VERSION, 'model': MODEL}
    finally:
        slots.release()


@app.get('/documents/{document_id}', dependencies=[Depends(authenticated)])
def document(document_id: str):
    if document_id not in DOCUMENTS:
        raise HTTPException(404, 'Document not found')
    return {**DOCUMENTS[document_id], 'version': VERSION}
