import { useState, type FormEvent } from 'react'
import { useWork24Jobs, type Work24Query } from '../work24'

/* 공채속보 — 현행은 외부 iframe 이지만 여기서는 고용24 210L01 서버 중계(../work24)를
   현행 채용 카드(.recruit)·검색(.top-box)·페이징(.paging) 모양으로 그린다. */

const REGIONS = [
  { value: '48000', label: '경남' },
  { value: '26000', label: '부산' },
  { value: '31000', label: '울산' },
  { value: '', label: '전국' },
]
const SIZE = 12

const shortDate = (value: string) => value.replaceAll('-', '.')

export default function Work24Jobs() {
  const [query, setQuery] = useState<Work24Query>({ page: 1, size: SIZE, region: '48000', keyword: '' })
  const [region, setRegion] = useState(query.region)
  const [keyword, setKeyword] = useState('')
  const { data, error, loading } = useWork24Jobs(query)
  const lastPage = data ? Math.max(1, Math.min(1000, Math.ceil(data.total / SIZE))) : 1
  const start = Math.floor((query.page - 1) / 10) * 10 + 1
  const pages = Array.from({ length: Math.min(10, lastPage - start + 1) }, (_, i) => start + i)

  const search = (event: FormEvent) => {
    event.preventDefault()
    setQuery(current => ({ ...current, page: 1, region, keyword: keyword.trim() }))
  }
  const reset = () => {
    setRegion('48000')
    setKeyword('')
    setQuery(current => ({ ...current, page: 1, region: '48000', keyword: '' }))
  }
  const go = (page: number) => setQuery(current => ({ ...current, page: Math.min(lastPage, Math.max(1, page)) }))

  return (
    <div className="content">
      <form className="top-box" onSubmit={search}>
        <select className="slt" value={region} onChange={event => setRegion(event.target.value)} aria-label="지역">
          {REGIONS.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
        </select>
        <label className="src max-w400">
          <input value={keyword} onChange={event => setKeyword(event.target.value)} maxLength={50} placeholder="채용 제목·기업명을 입력해주세요" aria-label="검색어" />
          <button type="submit" className="ico -search-03"><span className="hide">검색</span></button>
        </label>
        <button type="button" className="ico -reset" onClick={reset}><span>초기화</span></button>
      </form>

      <div className="card-top">
        <p className="-total">전체<strong>{data ? data.total.toLocaleString() : 0}</strong>건</p>
      </div>

      {error && <div className="cont-no-data" role="alert">{error}</div>}
      {!error && !data && <div className="cont-no-data">불러오는 중입니다…</div>}
      {!error && data && data.items.length === 0 && !loading && <div className="cont-no-data">조건에 맞는 공고가 없습니다.</div>}
      {!error && data && data.items.length > 0 && (
        <ul className="recruit">
          {data.items.map(job => (
            <li key={job.id}>
              <a href={job.url} target="_blank" rel="noreferrer">
                <div>
                  {job.career && <span className="-badge">{job.career}</span>}
                  <span className="-d-day">~ {shortDate(job.closesAt)}</span>
                </div>
                <p className="-tit">{job.title}</p>
                <p className="-gray">{job.company}</p>
                <span className="-txt-box">{job.region}<span>{job.salaryType} {job.salary}</span></span>
              </a>
            </li>
          ))}
        </ul>
      )}

      {data && data.total > 0 && (
        <div className="paging">
          <button type="button" className="ico -first" disabled={loading || query.page <= 1} onClick={() => go(1)}><span className="hide">처음</span></button>
          <button type="button" className="ico -prev" disabled={loading || query.page <= 1} onClick={() => go(query.page - 1)}><span className="hide">이전</span></button>
          {pages.map(page => page === query.page
            ? <strong key={page} className="is-selected">{page}</strong>
            : <button key={page} type="button" disabled={loading} onClick={() => go(page)}>{page}</button>)}
          <button type="button" className="ico -next" disabled={loading || query.page >= lastPage} onClick={() => go(query.page + 1)}><span className="hide">다음</span></button>
          <button type="button" className="ico -last" disabled={loading || query.page >= lastPage} onClick={() => go(lastPage)}><span className="hide">마지막</span></button>
        </div>
      )}
      <p className="-source">출처: 고용24 채용정보 · 공고를 누르면 고용24 상세 화면이 새 창으로 열립니다.</p>
    </div>
  )
}
