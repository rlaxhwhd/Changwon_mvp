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
// 카드는 외부 채용공고(Work24JobBoard)와 같은 .jc-card 모양이고, 누르면 원 공고가 새 창으로 열린다.
// 외부 응답에 없는 값(마감일·연봉·매칭 %)은 그리지 않는다.
// ─────────────────────────────────────────────────────────────────────────

function Card({ job }: { job: RecommendedJob }) {
  const source = sourceName(job.url)
  const go = source ? `${source}에서 보기` : '공고 보기'
  return (
    <a className="jc-card w24-card ajm-card" href={job.url} target="_blank" rel="noopener noreferrer"
      aria-label={`${job.company} ${job.title} — ${go}(새 창)`}>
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
        <span className="w24-go">{go} <i className="fa-solid fa-arrow-up-right-from-square" aria-hidden /></span>
      </div>
    </a>
  )
}

export default function AiJobMatch() {
  usePageHead('AI 맞춤채용')
  // hope 를 비우면(undefined) 서버가 로드맵 목표 직무를 쓴다 — 첫 화면.
  const [query, setQuery] = useState<RecoQuery>({ region: '' })
  const [form, setForm] = useState({ hope: '', region: '' })
  const { data, error, loading } = useJobRecommendations(query)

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
          <section className={`jc-grid${loading ? ' w24-loading' : ''}`} aria-label="AI 추천 채용공고" aria-busy={loading}>
            {data.items.map(job => <Card key={job.url} job={job} />)}
          </section>
        )}
        <p className="w24-source">
          학과·희망 직무·지역을 바탕으로 AI가 고른 공고입니다(학번·이름은 보내지 않습니다). 마감 여부와 지원 자격은 원 공고에서 확인하세요.
        </p>
      </div>
    </div>
  )
}
