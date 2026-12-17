import { useState, type FormEvent } from 'react'
import { COMPANY_TYPES, WANTED_TYPES, useOpenJobs, type OpenJob } from '../../src_plus/work24'
import JobLogo from '../../shared/JobLogo'
import './JobBoard.css'
import './Work24JobBoard.css'

// ─────────────────────────────────────────────────────────────────────────
// 외부 채용공고 = 고용24 공채속보(2026-12-17 사용자 요청) — 학생 /v2/jobs/external · 교직원 /admin/jobs/external 공용.
// 대플센터 /plus/jobs/flash 와 같은 서버 중계 API(backend/app/work24.py)를 그대로 쓴다. 우리 DB 에 저장하지 않는다.
// 카드는 교내 공고(JobBoard)의 .jc-card 모양을 따르고, 누르면 고용24 공고 상세가 새 탭으로 열린다.
// 고용24 공고에 없는 값(찜·지원자 수·매칭도·연봉·지역)은 그리지 않는다.
// ─────────────────────────────────────────────────────────────────────────

const SIZE = 12
/** 고용24 공채속보 상세 — 목록 API 의 empSeqno 가 이 화면의 wantedAuthNo 와 같다(2026-12-17 확인). */
export const work24JobUrl = (id: string) =>
  `https://www.work24.go.kr/wk/a/b/1500/empDetailAuthView.do?wantedAuthNo=${encodeURIComponent(id)}&infoTypeCd=OEW&infoTypeGroup=tb_workinfoopen`

const dot = (value: string) => /^\d{8}$/.test(value) ? `${value.slice(4, 6)}.${value.slice(6)}` : value

/** 마감까지 남은 날 — 고용24 종료일(yyyymmdd)을 한국 날짜 기준으로 센다. */
function dday(endsAt: string): { label: string; closed: boolean } {
  if (!/^\d{8}$/.test(endsAt)) return { label: '상시', closed: false }
  const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Seoul' }).format(new Date())
  const end = `${endsAt.slice(0, 4)}-${endsAt.slice(4, 6)}-${endsAt.slice(6)}`
  const days = Math.round((Date.parse(end) - Date.parse(today)) / 86_400_000)
  if (days < 0) return { label: '마감', closed: true }
  return { label: days === 0 ? '오늘마감' : `D-${days}`, closed: false }
}

function Card({ job }: { job: OpenJob }) {
  const left = dday(job.endsAt)
  const types = job.employmentType.split('|').filter(Boolean)
  return (
    <a className={`jc-card w24-card${left.closed ? ' is-closed' : ''}`} href={work24JobUrl(job.id)}
      target="_blank" rel="noopener noreferrer" aria-label={`${job.company} ${job.title} — 고용24에서 보기(새 창)`}>
      <div className="jc-head">
        {job.logoUrl && <span className="jc-logo"><JobLogo src={job.logoUrl} alt={`${job.company} 로고`} /></span>}
        <div className="jc-headmain">
          <div className="jc-top">
            <span className="jc-company">{job.company}</span>
            <span className={`jc-dday${left.closed ? ' is-closed' : ''}`}>{left.label}</span>
          </div>
          <h3 className="jc-title">{job.title}</h3>
          <div className="jc-tags">
            {job.companyType && <span className="jc-companytype">{job.companyType}</span>}
            {types.map(t => <span key={t} className="jc-tag jc-tag-emp">{t}</span>)}
          </div>
        </div>
      </div>
      <div className="jc-foot">
        <span className="jc-foot-dates"><span>접수 {dot(job.startsAt)} ~ {dot(job.endsAt)}</span></span>
        <span className="w24-go">고용24에서 보기 <i className="fa-solid fa-arrow-up-right-from-square" aria-hidden /></span>
      </div>
    </a>
  )
}

export default function Work24JobBoard() {
  const [page, setPage] = useState(1)
  const [form, setForm] = useState({ companyType: '', wantedType: '', keyword: '' })
  const [applied, setApplied] = useState(form)
  const { data, error, loading } = useOpenJobs({ page, size: SIZE, ...applied })
  // 고용24 는 1000쪽까지만 준다(work24.py 의 page 상한).
  const lastPage = data ? Math.max(1, Math.min(1000, Math.ceil(data.total / SIZE))) : 1
  const start = Math.floor((page - 1) / 10) * 10 + 1
  const pages = Array.from({ length: Math.min(10, lastPage - start + 1) }, (_, i) => start + i)

  const search = (event: FormEvent) => {
    event.preventDefault()
    setApplied({ ...form, keyword: form.keyword.trim() })
    setPage(1)
  }
  const go = (next: number) => setPage(Math.min(lastPage, Math.max(1, next)))

  return (
    <div className="jb">
      <form className="jb-toolbar" aria-label="외부 채용공고 검색" onSubmit={search}>
        <div className="jb-search">
          <i className="fa-solid fa-magnifying-glass" />
          <input placeholder="공고 제목으로 검색" value={form.keyword} maxLength={50}
            onChange={e => setForm({ ...form, keyword: e.target.value })} aria-label="공고 제목으로 검색" />
        </div>
        <label className="jb-select">
          <span>기업구분</span>
          <select value={form.companyType} onChange={e => setForm({ ...form, companyType: e.target.value })}>
            {COMPANY_TYPES.map(([value, label]) => <option key={value} value={value}>{value ? label : '전체'}</option>)}
          </select>
        </label>
        <label className="jb-select">
          <span>경력구분</span>
          <select value={form.wantedType} onChange={e => setForm({ ...form, wantedType: e.target.value })}>
            {WANTED_TYPES.map(([value, label]) => <option key={value} value={value}>{value ? label : '전체'}</option>)}
          </select>
        </label>
        <button type="submit" className="w24-submit">검색</button>
        <div className="jb-count">총 <strong>{data ? data.total.toLocaleString() : 0}</strong>건</div>
      </form>

      {error ? (
        <div className="jb-empty" role="alert"><i className="fa-solid fa-triangle-exclamation" /><p>{error}</p><span>잠시 후 다시 시도해 주세요.</span></div>
      ) : !data ? (
        <div className="jb-empty"><i className="fa-solid fa-spinner fa-spin" /><p>고용24 공고를 불러오는 중입니다…</p></div>
      ) : data.items.length === 0 ? (
        <div className="jb-empty"><i className="fa-regular fa-folder-open" /><p>조건에 맞는 공고가 없습니다.</p><span>다른 조건으로 검색해 보세요.</span></div>
      ) : (
        <section className={`jc-grid${loading ? ' w24-loading' : ''}`} aria-label="고용24 공채속보" aria-busy={loading}>
          {data.items.map(job => <Card key={job.id} job={job} />)}
        </section>
      )}

      {data && data.total > SIZE && (
        <nav className="w24-paging" aria-label="페이지">
          <button type="button" disabled={loading || page <= 1} onClick={() => go(page - 1)} aria-label="이전 페이지"><i className="fa-solid fa-chevron-left" /></button>
          {pages.map(n => n === page
            ? <strong key={n} aria-current="page">{n}</strong>
            : <button key={n} type="button" disabled={loading} onClick={() => go(n)}>{n}</button>)}
          <button type="button" disabled={loading || page >= lastPage} onClick={() => go(page + 1)} aria-label="다음 페이지"><i className="fa-solid fa-chevron-right" /></button>
        </nav>
      )}
      <p className="w24-source">출처: 고용24 공채속보 · 카드를 누르면 고용24 공고 상세가 새 창으로 열립니다.</p>
    </div>
  )
}
