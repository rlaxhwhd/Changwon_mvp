import { useEffect, useState, type FormEvent } from 'react'
import { usePageHead } from '../../components/PageCrumb'
import {
  QUALITY_LABEL, REGIONS, sourceName, useJobRecommendations, type RecoQuery, type RecommendedJob,
} from '../../data/jobRecommendations'
import '../../components/JobBoard.css'
import '../../components/Work24JobBoard.css'
import './JobSupport.css'
import './AiJobMatch.css'

// ─────────────────────────────────────────────────────────────────────────
// AI 맞춤채용(/jobs/joblist) — 외부 추천 API 가 학과·희망 직무·지역으로 고른 공고 5건(2026-12-21).
// 처음에는 로드맵 목표 직무로 부르고, 학생이 희망 직무·지역을 바꿔 다시 추천받을 수 있다.
// 카드는 외부 채용공고(Work24JobBoard)와 같은 .jc-card 모양이다. 넓은 화면(>1024px)에서는 카드를 누르면
// 목록이 왼쪽 한 줄로 접히고 원 공고가 우측 미리보기(iframe)에 뜬다(2026-12-21). 좁은 화면은 새 창으로 연다.
// iframe 을 막는 사이트(서버가 embedUrl='' 로 알려 줌)는 빈 화면 대신 새 창 안내를 보인다.
// 외부 응답에 없는 값(마감일·연봉·매칭 %)은 그리지 않는다.
// ─────────────────────────────────────────────────────────────────────────

const WIDE = '(min-width: 1025px)'

function useWide() {
  const [wide, setWide] = useState(() => window.matchMedia(WIDE).matches)
  useEffect(() => {
    const mq = window.matchMedia(WIDE)
    const onChange = () => setWide(mq.matches)
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [])
  return wide
}

function Card({ job, active, onOpen }: { job: RecommendedJob; active: boolean; onOpen?: (job: RecommendedJob) => void }) {
  const source = sourceName(job.url)
  const go = onOpen ? '오른쪽에서 보기' : source ? `${source}에서 보기` : '공고 보기'
  return (
    <a className={`jc-card w24-card ajm-card${active ? ' is-active' : ''}`} href={job.url} target="_blank" rel="noopener noreferrer"
      aria-current={active || undefined}
      aria-label={`${job.company} ${job.title} — ${go}${onOpen ? '' : '(새 창)'}`}
      onClick={onOpen && (event => { event.preventDefault(); onOpen(job) })}>
      <div className="jc-headmain">
        <div className="jc-top">
          <span className="jc-company">{job.company}</span>
          <span className={`ajm-quality is-${(job.quality || 'none').toLowerCase()}`}>{QUALITY_LABEL[job.quality]}</span>
        </div>
        <h3 className="jc-title">{job.title}</h3>
        {job.roles.length > 0 && (
          <div className="jc-tags">{job.roles.map(role => <span key={role} className="jc-tag ajm-role">{role}</span>)}</div>
        )}
      </div>
      <div className="jc-foot">
        <span className="ajm-location">{job.location && <><i className="fa-solid fa-location-dot" aria-hidden /> {job.location}</>}</span>
        <span className="w24-go">{go} <i className={`fa-solid ${onOpen ? 'fa-arrow-right' : 'fa-arrow-up-right-from-square'}`} aria-hidden /></span>
      </div>
    </a>
  )
}

// 우측 미리보기 — 원 공고 페이지를 그대로 띄운다. sandbox 에 allow-top-navigation·allow-modals 를 주지 않아
// 원 사이트 스크립트가 우리 화면을 이동시키거나 alert 를 띄우지 못한다(고용24 마감 공고는 alert 후 history.back 한다).
function Viewer({ job, onClose }: { job: RecommendedJob; onClose: () => void }) {
  const [loaded, setLoaded] = useState(false)
  const source = sourceName(job.url) || '원 공고'
  return (
    <aside className="ajm-viewer" aria-label={`${job.company} 공고 미리보기`}>
      <header className="ajm-viewer-head">
        <div className="ajm-viewer-title">
          <span>{job.company}{job.location && ` · ${job.location}`}</span>
          <strong>{job.title}</strong>
        </div>
        <a className="ajm-viewer-open" href={job.url} target="_blank" rel="noopener noreferrer">
          새 창 <i className="fa-solid fa-arrow-up-right-from-square" aria-hidden />
        </a>
        <button type="button" className="ajm-viewer-close" onClick={onClose} aria-label="미리보기 닫기">
          <i className="fa-solid fa-xmark" aria-hidden />
        </button>
      </header>
      {job.embedUrl ? (
        <div className="ajm-viewer-body">
          {!loaded && <div className="ajm-viewer-wait"><i className="fa-solid fa-spinner fa-spin" aria-hidden /> {source} 페이지를 불러오는 중…</div>}
          <iframe title={`${job.company} ${job.title} 원 공고`} src={job.embedUrl} onLoad={() => setLoaded(true)}
            sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-popups-to-escape-sandbox"
            referrerPolicy="no-referrer" />
          <p className="ajm-viewer-note">화면이 비어 있으면 마감된 공고이거나 사이트가 미리보기를 막은 경우입니다 — 「새 창」으로 확인해 주세요.</p>
        </div>
      ) : (
        <div className="ajm-viewer-blocked">
          <i className="fa-regular fa-window-restore" aria-hidden />
          <p>이 사이트는 다른 화면 안에서 공고를 보여 주지 않습니다.</p>
          <span>새 창에서 원 공고를 확인해 주세요.</span>
          <a className="w24-submit" href={job.url} target="_blank" rel="noopener noreferrer">{source} 새 창으로 열기</a>
        </div>
      )}
    </aside>
  )
}

export default function AiJobMatch() {
  usePageHead('AI 맞춤채용')
  // hope 를 비우면(undefined) 서버가 로드맵 목표 직무를 쓴다 — 첫 화면.
  const [query, setQuery] = useState<RecoQuery>({ region: '' })
  const [form, setForm] = useState({ hope: '', region: '' })
  const { data, error, loading } = useJobRecommendations(query)
  const wide = useWide()
  const [openUrl, setOpenUrl] = useState<string | null>(null)
  // 조건을 바꿔 목록이 바뀌면 사라진 공고의 미리보기는 닫는다.
  const opened = wide ? data?.items.find(job => job.url === openUrl) : undefined

  // 첫 응답의 희망 직무(=로드맵 목표 직무)를 입력칸에 채운다.
  const firstHope = query.hope === undefined ? data?.hope : undefined
  useEffect(() => {
    if (firstHope !== undefined) setForm(f => ({ ...f, hope: firstHope }))
  }, [firstHope])

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setQuery({ hope: form.hope.trim(), region: form.region })
  }

  return (
    <div className="job-page">
      <div className="jb">
        <form className="jb-toolbar ajm-toolbar" aria-label="AI 맞춤채용 조건" onSubmit={submit}>
          <div className="ajm-dept" title="학과는 학사 정보로 정해집니다">
            <span>학과</span><strong>{data?.department ?? '…'}</strong>
          </div>
          <div className="jb-search">
            <i className="fa-solid fa-briefcase" aria-hidden />
            <input placeholder="희망 직무 (예: 생산기술, 데이터 분석가)" value={form.hope} maxLength={50}
              onChange={e => setForm({ ...form, hope: e.target.value })} aria-label="희망 직무" />
          </div>
          <label className="jb-select">
            <span>희망 지역</span>
            <select value={form.region} onChange={e => setForm({ ...form, region: e.target.value })}>
              {REGIONS.map(region => <option key={region} value={region}>{region || '전국'}</option>)}
            </select>
          </label>
          <button type="submit" className="w24-submit" disabled={loading}>추천받기</button>
        </form>
        {data?.targetRole && form.hope !== data.targetRole && (
          <button type="button" className="ajm-target" onClick={() => {
            setForm({ ...form, hope: data.targetRole })
            setQuery({ hope: data.targetRole, region: form.region })
          }}>
            <i className="fa-solid fa-bullseye" aria-hidden /> 로드맵 목표 직무 「{data.targetRole}」로 추천받기
          </button>
        )}

        {error ? (
          <div className="jb-empty" role="alert"><i className="fa-solid fa-triangle-exclamation" /><p>{error}</p><span>잠시 후 다시 시도해 주세요.</span></div>
        ) : !data ? (
          <div className="jb-empty"><i className="fa-solid fa-spinner fa-spin" /><p>나에게 맞는 공고를 찾는 중입니다…</p></div>
        ) : data.items.length === 0 ? (
          <div className="jb-empty"><i className="fa-regular fa-folder-open" /><p>추천할 공고를 찾지 못했습니다.</p><span>희망 직무나 지역을 바꿔 다시 추천받아 보세요.</span></div>
        ) : (
          <div className={opened ? 'ajm-split' : undefined}>
            <section className={`jc-grid${opened ? ' ajm-list' : ''}${loading ? ' w24-loading' : ''}`} aria-label="AI 추천 채용공고" aria-busy={loading}>
              {data.items.map(job => (
                <Card key={job.url} job={job} active={job === opened} onOpen={wide ? next => setOpenUrl(next.url) : undefined} />
              ))}
            </section>
            {opened && <Viewer key={opened.url} job={opened} onClose={() => setOpenUrl(null)} />}
          </div>
        )}
        <p className="w24-source">
          학과·희망 직무·지역을 바탕으로 AI가 고른 공고입니다(학번·이름은 보내지 않습니다). 마감 여부와 지원 자격은 원 공고에서 확인하세요.
        </p>
      </div>
    </div>
  )
}
