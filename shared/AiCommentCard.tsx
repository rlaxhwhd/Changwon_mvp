import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { streamAi, type ChatReply } from './chatbotApi'
import './AiCommentCard.css'
import { api, queryString } from './api'

type Props = {
  studentId: string
  kind: 'diagnosis' | 'counsel' | 'comprehensive' | 'roadmap'
  testId?: string
  attemptNo?: number
  counselRequestId?: string
  readOnly?: boolean
  /** 본문을 이 줄 수까지만 보여 주고 나머지는 「더보기」로 편다(교직원 학생상세처럼 좁은 자리). */
  clampLines?: number
  /** 저장된 코멘트가 없거나 오래됐으면 열자마자 생성해 이어 쓰기로 보여 준다(학생 진단 결과 상세). */
  autoGenerate?: boolean
}
const labels = { diagnosis: '진단 결과 AI 코멘트', counsel: '상담현황 AI 코멘트', comprehensive: '종합 AI 코멘트', roadmap: '로드맵 AI 검토' }

export default function AiCommentCard(props: Props) {
  return <Comment key={JSON.stringify(props)} {...props} />
}

function Comment(props: Props) {
  const { readOnly, clampLines, autoGenerate, ...request } = props
  const [canGenerate, setCanGenerate] = useState(false)
  // 서버가 정한다 — 상담사는 종합 코멘트를 조회만 한다(생성 버튼은 보이되 비활성).
  const [viewOnly, setViewOnly] = useState(false)
  const [refreshPending, setRefreshPending] = useState(false)
  const [reply, setReply] = useState<ChatReply | null>(null)
  const [studentReply, setStudentReply] = useState<ChatReply | null>(null)
  const [progress, setProgress] = useState('')
  // 생성 중 모델이 쓰는 초안 — 챗봇처럼 이어 붙여 보여 주고, 저장된 결과(done)가 오면 그것으로 바꾼다.
  const [draft, setDraft] = useState('')
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const [loading, setLoading] = useState(true)
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => controller.current?.abort(), [])
  useEffect(() => {
    const abort = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    function load() {
    void api<{ comment: ChatReply | null; studentComment: ChatReply | null; canGenerate: boolean; viewOnly?: boolean; refreshPending: boolean }>(`/ai/comments?${queryString(request)}`, { signal: abort.signal })
      .then(result => { if (!abort.signal.aborted) {
        setError(''); setReply(result.comment); setStudentReply(result.studentComment); setCanGenerate(result.canGenerate); setViewOnly(!!result.viewOnly); setRefreshPending(result.refreshPending)
        if (result.refreshPending) timer = setTimeout(load, 10000)
        if (autoGenerate && result.canGenerate && (!result.comment || result.comment.stale)) void generate()
      } })
      .catch(e => { if (!abort.signal.aborted) setError(e instanceof Error ? e.message : '저장된 코멘트를 불러오지 못했습니다.') })
      .finally(() => { if (!abort.signal.aborted) setLoading(false) })
    }
    load()
    return () => { abort.abort(); clearTimeout(timer) }
  }, [])
  async function generate() {
    if (controller.current) return
    const abort = new AbortController()
    controller.current = abort
    setPending(true); setError(''); setDraft(''); setProgress('근거 자료를 확인하고 있어요.')
    try {
      setReply(await streamAi('/ai/comments', request, abort.signal, setProgress,
        text => setDraft(current => text === null ? '' : current + text)))
      if (props.kind === 'comprehensive') setCanGenerate(false)
    }
    catch (e) { setError(abort.signal.aborted ? '생성을 중지했습니다.' : e instanceof Error ? e.message : '코멘트를 생성하지 못했습니다.') }
    finally { controller.current = null; setPending(false); setProgress(''); setDraft('') }
  }
  const drafting = pending && !!draft
  return <section className="dc-ai-comment" aria-label={labels[props.kind]} aria-busy={pending || loading}>
    <div className="dc-ai-comment-head"><div><strong>{labels[props.kind]}</strong>
      <p>기록과 참고 자료를 바탕으로 작성하며, 완성된 코멘트는 자동 저장됩니다.</p></div>
      {!readOnly && (props.kind === 'comprehensive' || props.kind === 'roadmap') && <button type="button" disabled={pending || loading || !canGenerate} onClick={() => void generate()}>
        {pending ? <><span className="dc-ai-spinner" aria-hidden="true" /> 생성 중</> : loading ? '불러오는 중' : reply ? '다시 생성' : '코멘트 생성'}
      </button>}</div>
    {viewOnly ? <small>상담사는 종합 AI 코멘트를 조회만 할 수 있습니다. 코멘트는 학생이 생성합니다.</small>
      : props.kind === 'comprehensive' && reply && !canGenerate && <small>종합 코멘트는 하루 한 번 생성할 수 있습니다.</small>}
    {refreshPending && <p role="status">저장된 상담일지로 전체 상담현황 분석을 갱신하고 있습니다.</p>}
    {(pending || loading) && <div className="dc-ai-comment-loading" role="status" aria-live="polite">
      <div className="dc-ai-comment-progress"><span className="dc-ai-spinner" aria-hidden="true" /><span>{pending ? progress : '저장된 코멘트를 불러오고 있어요.'}</span></div>
      {!drafting && <>
        <div className="dc-ai-comment-bar" aria-hidden="true"><span /></div>
        <div className="dc-ai-comment-skeleton" aria-hidden="true"><span /><span /><span /></div>
      </>}
    </div>}
    {drafting && <div className="dc-ai-comment-result" aria-busy="true">
      <div className="dc-ai-comment-text">{formatted(draft)}<span className="dc-ai-comment-caret" aria-hidden="true" /></div>
    </div>}
    {error && <p role="alert">{error}</p>}
    {!loading && !pending && !error && !reply && !studentReply && props.kind === 'diagnosis' && <p role="status">이 회차에 저장된 AI 코멘트가 없습니다.</p>}
    {reply && !drafting && <CommentResult reply={reply} label={studentReply ? '상담사용 코멘트' : undefined} clampLines={clampLines} />}
    {studentReply && <CommentResult reply={studentReply} label="학생에게 표시되는 코멘트" clampLines={clampLines} />}
  </section>
}

/** 모델이 쓰는 **굵게** 만 살린다 — 작성 중 초안과 저장된 코멘트가 같은 모양으로 보이게. */
function formatted(text: string) {
  return text.split(/(\*\*[^*\n]+\*\*)/g).map((part, index) =>
    part.startsWith('**') && part.endsWith('**') ? <strong key={index}>{part.slice(2, -2)}</strong> : part)
}

function CommentResult({ reply, label, clampLines }: { reply: ChatReply; label?: string; clampLines?: number }) {
  const textRef = useRef<HTMLDivElement>(null)
  const [expanded, setExpanded] = useState(false)
  const [overflowing, setOverflowing] = useState(false)
  // 넘침은 글자 수로 어림잡지 않고 실제 렌더 높이로 판정한다 — 카드 폭이 화면마다 다르다.
  // 펼친 동안에는 판정하지 않는다(풀린 높이로 재면 버튼이 사라진다).
  useLayoutEffect(() => {
    const element = textRef.current
    if (!clampLines || !element || expanded) return
    const measure = () => setOverflowing(element.scrollHeight > element.clientHeight + 1)
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(element)
    return () => observer.disconnect()
  }, [clampLines, expanded, reply.text])
  const clamped = !!clampLines && !expanded
  return <div className="dc-ai-comment-result">
      {label && <strong className="dc-ai-comment-audience">{label}</strong>}
      {reply.savedAt && <p className="dc-ai-comment-saved">저장됨 · {new Date(reply.savedAt).toLocaleString('ko-KR')}</p>}
      {reply.stale && <p className="dc-ai-comment-stale">생성 이후 참고 기록이 변경되었습니다.</p>}
      <div ref={textRef} className={`dc-ai-comment-text${clamped ? ' is-clamped' : ''}`}
        style={clamped ? { WebkitLineClamp: clampLines, lineClamp: clampLines } : undefined}>{formatted(reply.text)}</div>
      {clampLines && (overflowing || expanded) && <button type="button" className="dc-ai-comment-more" aria-expanded={expanded} onClick={() => setExpanded(value => !value)}>
        {expanded ? '접기' : '더보기'}
      </button>}
      <details><summary>참고 근거 {reply.sources.length}개</summary>
        {reply.sources.map(source => <article key={source.id}>
          <strong>[{source.id}] {source.title}</strong><small>{source.origin}</small><p>{source.snippet}</p>
        </article>)}
      </details>
      {reply.notices.map(notice => <small key={notice}>{notice}</small>)}
    </div>
}
