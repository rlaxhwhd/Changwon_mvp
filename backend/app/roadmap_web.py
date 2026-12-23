"""로드맵 생성용 웹조사 (0034 work-order rev2 §5-2) — chatbot_web 의 검색·공개 페이지 읽기를 동기로 감싼다.

rag.retrieve_sync 와 같은 자리(생성 트랜잭션 밖, before_network 뒤)에서 부른다. 전체 벽시계는 WALL_SECONDS 다.
검색어는 템플릿 + 목표 직무·희망 기업·학과명만 쓰고 모두 safe_search_query 를 통과한다(학번·전화·이메일 거부).
학생 이름·학번·성적은 검색어에 넣지 않는다. 개별 질의 0건은 허용하고, **모든 질의가 실패하면** WebResearchFailed — 생성은 웹 근거 없이 계속한다(2026-12-23).
"""
import asyncio
import re
from urllib.parse import urlsplit

from . import chatbot_web

WALL_SECONDS = 20
DIGITS = re.compile(r'\d{5,}')
PAGE_CHARS = 1500
OFFICIAL_SUFFIXES = ('.q-net.or.kr', '.go.kr', '.ac.kr')


class WebResearchFailed(Exception):
    pass


def queries(role, company, dept, grade, year):
    """①「{직무} 신입 채용 필수 역량 자격증」 ②「{직무} 관련 자격증 시험 일정 {연도}」 ③(희망 기업)「{기업} {직무} 채용 요건」.
    목표 직무가 비어 있으면 학과명으로 대신한다. 학년은 검색어에 넣지 않는다(외부로 나가는 값을 줄인다 —
    학년 수준 판단은 LLM 입력의 학생 근거가 한다)."""
    subject = (role or '').strip() or (f'{dept} 전공' if (dept or '').strip() else '')
    if not subject:
        raise WebResearchFailed('no subject')
    texts = [f'{subject} 신입 채용 필수 역량 자격증', f'{subject} 관련 자격증 시험 일정 {year}']
    if (company or '').strip():
        texts.append(f'{company.strip()} {subject} 채용 요건')
    safe = []
    for text in texts:
        # safe_search_query 는 9자리 이상 숫자열만 막는다 — 8자리 학번도 밖으로 내보내지 않게 5자리 이상 숫자를 거른다
        # (연도 4자리는 통과). 걸린 질의는 버리고 나머지로 진행한다.
        if DIGITS.search(text):
            continue
        try:
            safe.append(chatbot_web.safe_search_query(text))
        except chatbot_web.WebToolError:
            continue
    if not safe:
        raise WebResearchFailed('no safe query')
    return safe


def official(url):
    host = (urlsplit(url).hostname or '').lower()
    return host == 'q-net.or.kr' or host.endswith(OFFICIAL_SUFFIXES)


async def _research(texts, wall):
    loop = asyncio.get_running_loop()
    started = loop.time()
    tasks = [asyncio.create_task(chatbot_web.search_web(text)) for text in texts]
    done, pending = await asyncio.wait(tasks, timeout=wall)
    for task in pending:
        task.cancel()
    await asyncio.gather(*pending, return_exceptions=True)
    items, seen, failed = [], set(), 0
    for task in tasks:
        if task in pending or task.exception() is not None:
            failed += 1
            continue
        for row in task.result():
            if row['url'] in seen:
                continue
            seen.add(row['url'])
            items.append({'key': f'W{len(items) + 1}', 'url': row['url'], 'title': row['title'],
                          'snippet': row['snippet'][:250]})
    if not items:
        raise WebResearchFailed('all queries failed')
    page = None
    target = next((item for item in items if official(item['url'])), None)
    remaining = wall - (loop.time() - started)
    if target and remaining > 1:
        try:
            text = await asyncio.wait_for(chatbot_web.fetch_public_page(target['url']), remaining)
            page = {'key': target['key'], 'url': target['url'], 'text': text[:PAGE_CHARS]}
        except Exception:  # 공식 페이지는 보조 근거다 — 못 읽어도 검색 결과로 진행한다.
            page = None
    return {'queries': len(texts), 'failedQueries': failed, 'items': items, 'page': page}


def research_sync(role, company, dept, grade, year, wall=WALL_SECONDS):
    """동기 래퍼 — FastAPI 동기 엔드포인트(스레드풀)에서 부른다. 이벤트 루프가 없는 스레드라 asyncio.run 을 쓴다."""
    texts = queries(role, company, dept, grade, year)
    try:
        return asyncio.run(_research(texts, wall))
    except WebResearchFailed:
        raise
    except Exception as error:
        raise WebResearchFailed(type(error).__name__) from None
