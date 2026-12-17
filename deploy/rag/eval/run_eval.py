"""Retrieval evaluation for the reviewed corpus (RAG_VECTOR.md §10).

Mirrors service.py search: kind filter, top-16 chunks, parent-document dedupe, top-3.
  python deploy/rag/eval/run_eval.py --embedder ollama --ollama http://192.168.0.230:11435
  docker run --rm -v "$PWD/deploy/rag:/w" <baseline-image> python /w/eval/run_eval.py \
      --embedder fastembed --chunker char100 --chat-filter none --threshold 0.2
"""
import argparse
import json
import math
import re
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUERY_TASK = 'Given a question from a university student or career counselor, retrieve the guidance passage that answers it'
FAQ_TASK = 'Given a question from a university student, retrieve questions that ask the same thing'


def sentence_chunks(document, size=600):  # same rule as service.chunks
    parts, current = [], ''
    for sentence in re.split(r'(?<=[.!?])\s+', document['text'].strip()):
        if current and len(current) + len(sentence) + 1 > size:
            parts.append(current)
            current = sentence
        else:
            current = (current + ' ' + sentence).strip()
    if current:
        parts.append(current)
    return [document['title'] + '\n' + part for part in parts]


def char_chunks(document):  # the previous MiniLM service rule
    return [document['title'] + ': ' + document['text'][offset:offset + 100]
            for offset in range(0, len(document['text']), 80)]


class Ollama:
    def __init__(self, url, model):
        self.url, self.model = url.rstrip('/'), model

    def _embed(self, texts):
        body = json.dumps({'model': self.model, 'input': texts, 'truncate': False,
                           'options': {'num_ctx': 2048}}).encode()
        request = urllib.request.Request(self.url + '/api/embed', body, {'Content-Type': 'application/json'})
        with urllib.request.urlopen(request, timeout=300) as response:
            return json.load(response)['embeddings']

    def passages(self, texts):
        return [v for offset in range(0, len(texts), 16) for v in self._embed(texts[offset:offset + 16])]

    def query(self, text):
        return self._embed(['Instruct: ' + QUERY_TASK + '\nQuery: ' + text])[0]

    def faq_query(self, text):
        return self._embed(['Instruct: ' + FAQ_TASK + '\nQuery: ' + text])[0]


def faq_report(embedder, documents, cases, score_min, gap_min):
    """Mirrors service.faq_match plus the chatbot's FAQ_SCORE/FAQ_GAP decision."""
    examples = [(document_id, question.strip()) for document_id, document in documents.items() if document.get('faq')
                for question in re.split(r'(?<=\?)\s*|\s+/\s+', document['title']) if len(question.strip()) > 3]
    vectors = embedder.passages([question for _, question in examples])

    def direct(text):
        query = embedder.faq_query(text)
        best = {}
        for (document_id, _), vector in zip(examples, vectors):
            best[document_id] = max(best.get(document_id, -1), cosine(query, vector))
        ranked = sorted(best.items(), key=lambda item: item[1], reverse=True)
        gap = ranked[0][1] - (ranked[1][1] if len(ranked) > 1 else 0)
        return ranked[0][0] if ranked[0][1] >= score_min and gap >= gap_min else None, round(ranked[0][1], 3)

    data = json.loads((HERE / 'faq_cases.json').read_text(encoding='utf-8'))
    paraphrases = [(text, gold, *direct(text)) for text, gold in data['paraphrases']]
    questions = [(case['q'], case['gold'][0], *direct(case['q'])) for case in cases
                 if case['type'] == 'question' and case.get('gold') and case.get('route') in ('FAQ', '안내', '내 정보', '내 정보+FAQ')]
    negatives = [(text, *direct(text)) for text in data['negatives']]
    return {
        'scoreMin': score_min, 'gapMin': gap_min, 'examples': len(examples),
        'paraphrasesDirect': sum(1 for row in paraphrases if row[2]), 'paraphrases': len(paraphrases),
        'paraphrasesWrongDoc': [row[0] for row in paraphrases if row[2] and row[2] != row[1]],
        'questionsDirect': sum(1 for row in questions if row[2]), 'questions': len(questions),
        'questionsWrongDoc': [row[0] for row in questions if row[2] and row[2] != row[1]],
        'negativesDirect': [row[0] for row in negatives if row[1]], 'negatives': len(negatives),
        'negativeScoreMax': max(row[2] for row in negatives),
    }


class FastEmbed:
    def __init__(self, model):
        from fastembed import TextEmbedding
        self.model = TextEmbedding(model, cache_dir='/models', threads=2, local_files_only=True)

    def passages(self, texts):
        return [v.tolist() for v in self.model.passage_embed(texts, batch_size=8)]

    def query(self, text):
        return next(self.model.query_embed(text)).tolist()


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--embedder', choices=['ollama', 'fastembed'], default='ollama')
    parser.add_argument('--ollama', default='http://192.168.0.230:11435')
    parser.add_argument('--model', default='')
    parser.add_argument('--chunker', choices=['sentences600', 'char100'], default='sentences600')
    parser.add_argument('--chat-filter', choices=['kinds', 'none'], default='kinds')
    parser.add_argument('--threshold', type=float, default=0.35)
    parser.add_argument('--split', choices=['all', 'tune', 'test'], default='all')
    parser.add_argument('--corpus', default=str(HERE.parent / 'corpus.json'))
    parser.add_argument('--faq-score', type=float, default=0.70)  # backend/app/chatbot.py FAQ_SCORE
    parser.add_argument('--faq-gap', type=float, default=0.05)  # FAQ_GAP
    parser.add_argument('--out', default='')
    args = parser.parse_args()

    documents = {row['id']: row for row in json.loads(Path(args.corpus).read_text(encoding='utf-8'))}
    cases = json.loads((HERE / 'questions.json').read_text(encoding='utf-8'))
    if args.split != 'all':
        cases = [case for case in cases if case.get('split', 'test') == args.split or case['type'] == 'fixed']
    if args.embedder == 'ollama':
        embedder = Ollama(args.ollama, args.model or 'qwen3-embedding:0.6b')
    else:
        embedder = FastEmbed(args.model or 'sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2')
    split = sentence_chunks if args.chunker == 'sentences600' else char_chunks

    chunks = [(document_id, text) for document_id, document in documents.items() for text in split(document)]
    started = time.monotonic()
    vectors = embedder.passages([text for _, text in chunks])
    index_seconds = time.monotonic() - started

    rows, latencies = [], []
    for case in cases:
        kind = case.get('kind', 'chat')
        started = time.monotonic()
        query = embedder.query(case['q'])
        latencies.append((time.monotonic() - started) * 1000)
        scored = []
        for (document_id, _), vector in zip(chunks, vectors):
            if kind == 'chat' and args.chat_filter == 'none' or kind in documents[document_id]['kinds']:
                scored.append((cosine(query, vector), document_id))
        scored.sort(reverse=True)
        top, seen = [], set()
        for score, document_id in scored[:16]:
            if score < args.threshold or document_id in seen:
                continue
            seen.add(document_id)
            top.append((document_id, round(score, 3)))
            if len(top) == 3:
                break
        gold = case.get('gold', [])
        rank = next((i + 1 for i, (document_id, _) in enumerate(top) if document_id in gold), None)
        staff = [d for d, _ in top if kind == 'chat' and 'chat' not in documents[d]['kinds']]
        rows.append({**case, 'top': top, 'rank': rank, 'staffLeak': staff,
                     'best': round(scored[0][0], 3) if scored else None})

    answerable = [row for row in rows if row['type'] == 'question' and row.get('gold')]
    unanswerable = [row for row in rows if row['type'] == 'question' and not row.get('gold')]
    fixed = [row for row in rows if row['type'] == 'fixed']
    summary = {
        'embedder': args.embedder, 'model': args.model or ('qwen3-embedding:0.6b' if args.embedder == 'ollama' else 'MiniLM-L12-v2'),
        'chunker': args.chunker, 'chatFilter': args.chat_filter, 'threshold': args.threshold, 'split': args.split,
        'chunks': len(chunks), 'indexSeconds': round(index_seconds, 2),
        'answerable': len(answerable),
        'hit@1': round(sum(1 for r in answerable if r['rank'] == 1) / max(len(answerable), 1), 3),
        'hit@3': round(sum(1 for r in answerable if r['rank']) / max(len(answerable), 1), 3),
        'mrr': round(sum(1 / r['rank'] for r in answerable if r['rank']) / max(len(answerable), 1), 3),
        'unanswerableReturningDocs': sum(1 for r in unanswerable if r['top']), 'unanswerable': len(unanswerable),
        'staffDocsInStudentChat': sum(len(r['staffLeak']) for r in rows),
        'fixedQueriesEmpty': [r['id'] for r in fixed if not r['top']],
        # AI 코멘트 질의에 유형·검사 코드를 붙였을 때 그 유형 문서가 3위 안에 드는가
        'fixedGoldHit@3': f"{sum(1 for r in fixed if r.get('gold') and r['rank'])}/{sum(1 for r in fixed if r.get('gold'))}",
        'fixedTop': {r['id']: [d for d, _ in r['top']] for r in fixed},
        'goldBestScoreMin': min((r['best'] for r in answerable), default=None),
        'unanswerableBestScoreMax': max((r['best'] for r in unanswerable), default=None),
        'queryMsP50': round(sorted(latencies)[len(latencies) // 2], 1),
        'misses': [{'id': r['id'], 'q': r['q'], 'gold': r['gold'], 'top': r['top']} for r in answerable if r['rank'] != 1],
        'faq': faq_report(embedder, documents, cases, args.faq_score, args.faq_gap) if args.embedder == 'ollama' else None,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if args.out:
        Path(args.out).write_text(json.dumps({'summary': summary, 'rows': rows}, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
