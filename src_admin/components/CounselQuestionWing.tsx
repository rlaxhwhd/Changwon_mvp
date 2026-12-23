import { useEffect, useId, useState } from 'react'
import { LuRotateCcw, LuSparkles } from 'react-icons/lu'
import { loadCounselQuestions, type CounselQuestion } from '../data/counselQuestions'
import './CounselQuestionWing.css'

/** 상담 기록지 오른쪽을 따라다니는 AI 추천질문 윙배너 — 번호에 마우스를 올리거나 포커스하면 질문이 말풍선으로 뜬다. */
export default function CounselQuestionWing({ requestId }: { requestId: string }) {
  const id = useId()
  const [questions, setQuestions] = useState<CounselQuestion[]>()
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  const [hovered, setHovered] = useState<number | null>(null)
  const [focused, setFocused] = useState<number | null>(null)
  const open = hovered ?? focused

  useEffect(() => {
    let active = true
    setQuestions(undefined)
    setError('')
    loadCounselQuestions(requestId)
      .then(value => { if (active) setQuestions(value) })
      .catch(e => { if (active) setError(e instanceof Error ? e.message : '추천질문을 만들지 못했습니다.') })
    return () => { active = false }
  }, [requestId, retry])

  return (
    <div className="cq-rail">
      <aside className="cq-wing" aria-label="AI 추천질문"
        onKeyDown={e => { if (e.key === 'Escape') { setHovered(null); setFocused(null) } }}>
        <span className="cq-title" title="AI 추천질문"><LuSparkles aria-hidden /><span>AI 추천질문</span></span>
        {error ? (
          <div className="cq-item" onMouseEnter={() => setHovered(0)} onMouseLeave={() => setHovered(null)}>
            <button type="button" className="cq-num" aria-label="추천질문 다시 받기" aria-describedby={`${id}-error`}
              onFocus={() => setFocused(0)} onBlur={() => setFocused(null)}
              onClick={() => { setHovered(null); setFocused(null); setRetry(n => n + 1) }}><LuRotateCcw aria-hidden /></button>
            <div id={`${id}-error`} role="tooltip" className="cq-bubble" hidden={open !== 0}>
              <div><p className="cq-why" role="alert">{error}</p><p className="cq-why">눌러서 다시 받아 주세요.</p></div>
            </div>
          </div>
        ) : questions ? questions.map((item, index) => (
          <div key={item.question} className="cq-item" onMouseEnter={() => setHovered(index)} onMouseLeave={() => setHovered(null)}>
            <button type="button" className={`cq-num${open === index ? ' is-open' : ''}`} aria-label={`AI 추천질문 ${index + 1}`}
              aria-describedby={`${id}-${index}`} onFocus={() => setFocused(index)} onBlur={() => setFocused(null)}>{index + 1}</button>
            <div id={`${id}-${index}`} role="tooltip" className="cq-bubble" hidden={open !== index}>
              <div><p className="cq-question">{item.question}</p><p className="cq-why">{item.why}</p></div>
            </div>
          </div>
        )) : <span className="cq-loading" role="status" title="AI가 질문을 고르는 중입니다"><i /><i /><i /><span className="cq-sr">AI가 추천질문을 고르는 중입니다</span></span>}
      </aside>
    </div>
  )
}
