import { useState, type FormEvent } from 'react'
import { LuChevronLeft, LuChevronRight, LuSearch } from 'react-icons/lu'
import { useWork24Jobs, type Work24Job, type Work24Query } from '../work24'
import { PageHead } from './Page'

/* 공채속보 화면 — 데이터는 ../work24 (고용24 210L01 서버 중계). */

const REGIONS = [
  { value: '48000', label: '경남' },
  { value: '26000', label: '부산' },
  { value: '31000', label: '울산' },
  { value: '', label: '전국' },
]

/** 고용24 날짜(YY-MM-DD) → YY.MM.DD */
const shortDate = (value: string) => value.replaceAll('-', '.')

export function JobList({ items }: { items: Work24Job[] }) {
  return (
    <ul className="plus-jobs">
      {items.map(job => (
        <li key={job.id}>
          <a href={job.url} target="_blank" rel="noreferrer">
            <div>
              <div className="plus-job-title">{job.title}</div>
              <div className="plus-job-meta">
                {job.company}{job.region && ` · ${job.region}`}
                {job.career && <span className="plus-chip">{job.career}</span>}
              </div>
            </div>
            <div className="plus-job-col">{job.salaryType} {job.salary}<br />{job.education}</div>
            <div className="plus-job-date">{shortDate(job.registeredAt)}<br />~ {shortDate(job.closesAt)}</div>
          </a>
        </li>
      ))}
    </ul>
  )
}

export default function Work24Jobs() {
  const [query, setQuery] = useState<Work24Query>({ page: 1, size: 10, region: '48000', keyword: '' })
  const [region, setRegion] = useState(query.region)
  const [keyword, setKeyword] = useState('')
  const { data, error, loading } = useWork24Jobs(query)
  const lastPage = data ? Math.max(1, Math.min(1000, Math.ceil(data.total / query.size))) : 1

  const search = (event: FormEvent) => {
    event.preventDefault()
    setQuery(current => ({ ...current, page: 1, region, keyword: keyword.trim() }))
  }
  const reset = () => {
    setRegion('48000')
    setKeyword('')
    setQuery(current => ({ ...current, page: 1, region: '48000', keyword: '' }))
  }
  const go = (page: number) => setQuery(current => ({ ...current, page }))

  return (
    <>
      <PageHead />
      <form className="plus-filter" onSubmit={search}>
        <span className="plus-total">
          {data && <>전체 <b>{data.total.toLocaleString()}</b>건</>}
        </span>
        <select value={region} onChange={event => setRegion(event.target.value)} aria-label="지역">
          {REGIONS.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
        </select>
        <input value={keyword} onChange={event => setKeyword(event.target.value)} maxLength={50}
          placeholder="채용 제목·기업명" aria-label="검색어" />
        <button type="submit" className="plus-btn primary"><LuSearch aria-hidden /> 검색</button>
        <button type="button" className="plus-btn" onClick={reset}>초기화</button>
      </form>
      {error && <p className="plus-error" role="alert">{error}</p>}
      {!error && data && data.items.length === 0 && !loading && <div className="plus-card plus-empty">조건에 맞는 공고가 없습니다.</div>}
      {!error && data && data.items.length > 0 && <JobList items={data.items} />}
      {!error && !data && loading && <div className="plus-card plus-empty">불러오는 중입니다…</div>}
      {data && data.total > 0 && (
        <nav className="plus-pager" aria-label="페이지">
          <button type="button" className="plus-btn" disabled={loading || query.page <= 1} onClick={() => go(query.page - 1)} aria-label="이전 페이지"><LuChevronLeft /></button>
          <span>{query.page} / {lastPage.toLocaleString()}</span>
          <button type="button" className="plus-btn" disabled={loading || query.page >= lastPage} onClick={() => go(query.page + 1)} aria-label="다음 페이지"><LuChevronRight /></button>
        </nav>
      )}
      <p className="plus-source">출처: 고용24 채용정보 · 공고를 누르면 고용24 상세 화면이 새 창으로 열립니다.</p>
    </>
  )
}
