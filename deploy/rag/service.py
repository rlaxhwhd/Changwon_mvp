"""Private retrieval service. Corpus is a reviewed build artifact; embeddings come from Ollama."""
import hashlib
import json
import logging
import math
import os
import re
import secrets
import threading
import time
import uuid
from collections import OrderedDict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

MODEL = os.environ.get('EMBEDDING_MODEL', 'qwen3-embedding:0.6b')
OLLAMA = os.environ.get('OLLAMA_URL', 'http://ollama:11434').rstrip('/')
# Qwen3-Embedding is instruction-aware: queries carry the task, passages do not.
QUERY_TASK = 'Given a question from a university student or career counselor, retrieve the guidance passage that answers it'
# Direct FAQ answers match the question against each approved document's example questions (its title).
FAQ_TASK = 'Given a question from a university student, retrieve questions that ask the same thing'
# Job graph: which student evidence (course, certificate, activity titles) is closest to each skill name.
SKILL_TASK = 'Given a university course, certificate or activity title, retrieve the job skill or knowledge it develops'
# Several queries can come from one course (title + syllabus sentences); the caller keeps the best one per course.
MATCH_THRESHOLD, MATCH_TOP = 0.42, 12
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
query_cache: OrderedDict[tuple[str, str], list[float]] = OrderedDict()
faq_vectors: list[tuple[str, list[float]]] = []
label_lock = threading.Lock()
label_vectors: dict[str, list[float]] = {}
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


def embed_queries(text, tasks):
    """One vector per task; uncached ones are embedded in a single request."""
    keys = [(task, text) for task in tasks]
    found = {}
    with cache_lock:
        for item in keys:
            if item in query_cache:
                query_cache.move_to_end(item)
                found[item] = query_cache[item]
    missing = [item for item in keys if item not in found]
    if missing:
        vectors = embed(['Instruct: ' + task + '\nQuery: ' + text for task, _ in missing])
        with cache_lock:
            for item, vector in zip(missing, vectors):
                found[item] = query_cache[item] = vector
            while len(query_cache) > 1024:
                query_cache.popitem(last=False)
    return [found[item] for item in keys]


def faq_examples():
    return [(document['id'], question.strip()) for document in DOCUMENTS.values() if document.get('faq')
            for question in re.split(r'(?<=\?)\s*|\s+/\s+', document['title']) if len(question.strip()) > 3]


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b)) / math.sqrt(sum(x * x for x in a) * sum(y * y for y in b))


def faq_match(vector):
    """Best approved document by example-question similarity, with its lead over the runner-up."""
    best = {}
    for document_id, example in faq_vectors:
        best[document_id] = max(best.get(document_id, -1.0), cosine(vector, example))
    ranked = sorted(best.items(), key=lambda item: item[1], reverse=True)
    if not ranked:
        return None
    document_id, score = ranked[0]
    gap = score - (ranked[1][1] if len(ranked) > 1 else 0.0)
    return {**DOCUMENTS[document_id], 'score': round(score, 4), 'gap': round(gap, 4), 'version': VERSION}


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
            examples = faq_examples()
            vectors = embed([question for _, question in examples]) if examples else []
            faq_vectors[:] = [(document_id, vector) for (document_id, _), vector in zip(examples, vectors)]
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
            tasks = [QUERY_TASK, FAQ_TASK] if body.kind == 'chat' else [QUERY_TASK]
            vector, *faq_vector = embed_queries(body.query, tasks)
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
        # The caller decides whether the match is close enough to answer without generation.
        return {'documents': results, 'version': VERSION, 'model': MODEL,
                'faq': faq_match(faq_vector[0]) if faq_vector else None}
    finally:
        slots.release()


class Match(BaseModel):
    model_config = ConfigDict(extra='forbid')
    queries: list[Annotated[str, Field(min_length=1, max_length=230)]] = Field(min_length=1, max_length=600)
    labels: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(min_length=1, max_length=3000)


def normalized(vector):
    size = math.sqrt(math.sumprod(vector, vector))
    if not math.isfinite(size) or size <= 0:
        raise RuntimeError('Invalid embedding vector')
    return [x / size for x in vector]


def embed_all(texts):
    vectors = []
    for offset in range(0, len(texts), 64):
        vectors += [normalized(vector) for vector in embed(texts[offset:offset + 64])]
    if len({len(vector) for vector in vectors}) > 1:
        raise RuntimeError('Embedding dimension mismatch')
    return vectors


@app.post('/match', dependencies=[Depends(authenticated)])
def match(body: Match):
    """Closest queries per label. Label vectors stay in memory; queries are student data and are never cached."""
    if not slots.acquire(timeout=10):
        raise HTTPException(429, 'Retrieval is busy; retry shortly')
    try:
        try:
            with label_lock:
                missing = [label for label in dict.fromkeys(body.labels) if label not in label_vectors]
                label_vectors.update(zip(missing, embed_all(missing)))
                labels = {label: label_vectors[label] for label in body.labels}
                # Each department asks for its own skills, so keep earlier labels; only bound the memory.
                if len(label_vectors) > 3000:
                    label_vectors.clear()
            queries = embed_all(['Instruct: ' + SKILL_TASK + '\nQuery: ' + text for text in body.queries])
            if len(queries[0]) != len(next(iter(labels.values()))):
                raise RuntimeError('Embedding dimension mismatch')
        except (httpx.HTTPError, RuntimeError, KeyError, ValueError, TypeError) as exc:
            raise HTTPException(503, 'Embedding service unavailable') from exc
        matches = {}
        for label, vector in labels.items():
            scored = sorted(((math.sumprod(query, vector), -index) for index, query in enumerate(queries)), reverse=True)
            hits = [{'query': -index, 'score': round(score, 4)} for score, index in scored[:MATCH_TOP] if score >= MATCH_THRESHOLD]
            if hits:
                matches[label] = hits
        return {'matches': matches, 'model': MODEL}
    finally:
        slots.release()


@app.get('/documents/{document_id}', dependencies=[Depends(authenticated)])
def document(document_id: str):
    if document_id not in DOCUMENTS:
        raise HTTPException(404, 'Document not found')
    return {**DOCUMENTS[document_id], 'version': VERSION}
