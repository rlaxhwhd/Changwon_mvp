import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useLocation, useParams, useSearchParams } from 'react-router-dom'
import { useRemote } from '../remote'
import { COMPANY_TYPES, WANTED_TYPES, openJobDetail, recordViewed, useOpenJobs, ymd, type OpenJob } from '../work24'

/* 공채속보 — 현행 ReJob010L(iframe: work24.njob.net dhsOpenEmpInfoAPI)과 같은 고용24 공채속보 API·검색 조건·상세 항목.
   목록만 현행 표 대신 채용 카드(.recruit)로 그린다. 검색 조건은 주소에 두어 상세에서 돌아와도 유지된다. */

const SIZE = 12
const types = (value: string) => value.split('|').filter(Boolean).join(', ')
const shortDay = (value: string) => /^\d{8}$/.test(value) ? `${value.slice(4, 6)}/${value.slice(6)}` : value

export function Logo({ job }: { job: OpenJob }) {
  const [broken, setBroken] = useState(false)
  return (
    <span className="flash-logo">
      {job.logoUrl && !broken
        ? <img src={job.logoUrl} alt={`${job.company} 로고`} loading="lazy" onError={() => setBroken(true)} />
        : <span className="flash-logo-name">{job.company}</span>}
    </span>
  )
}

/** 공채속보 카드 한 장 — 공채속보 목록과 메인이 같이 쓴다. */
export function FlashCard({ job, list }: { job: OpenJob; list?: string }) {
  return (
    <li>
      <Link to={`/jobs/flash/${job.id}`} state={list === undefined ? undefined : { list }}>
        <Logo job={job} />
        <div>
          {job.companyType && <span className="-badge">{job.companyType}</span>}
          <span className="-d-day">{shortDay(job.startsAt)} ~ {shortDay(job.endsAt)}</span>
        </div>
        <p className="-tit">{job.title}</p>
        <p className="-gray">{job.company}</p>
        <span className="-txt-box">{types(job.employmentType)}</span>
      </Link>
    </li>
  )
}

export function OpenJobList() {
  const [params, setParams] = useSearchParams()
  const query = {
    page: Math.max(1, Number(params.get('page')) || 1),
    size: SIZE,
    companyType: params.get('companyType') ?? '',
    wantedType: params.get('wantedType') ?? '',
    keyword: params.get('keyword') ?? '',
  }
  const [form, setForm] = useState({ companyType: query.companyType, wantedType: query.wantedType, keyword: query.keyword })
  const { data, error, loading } = useOpenJobs(query)
  const lastPage = data ? Math.max(1, Math.min(1000, Math.ceil(data.total / SIZE))) : 1
  const start = Math.floor((query.page - 1) / 10) * 10 + 1
  const pages = Array.from({ length: Math.min(10, lastPage - start + 1) }, (_, i) => start + i)

  /** 빈 조건과 1쪽은 주소에서 뺀다. */
  const apply = (next: Record<string, string>) => {
    const merged: Record<string, string> = { ...Object.fromEntries(params), ...next }
    setParams(Object.fromEntries(Object.entries(merged).filter(([key, value]) => value !== '' && !(key === 'page' && value === '1'))))
  }
  const search = (event: FormEvent) => {
    event.preventDefault()
    apply({ ...form, keyword: form.keyword.trim(), page: '' })
  }
  const reset = () => {
    setForm({ companyType: '', wantedType: '', keyword: '' })
    setParams({})
  }
  const go = (page: number) => apply({ page: String(Math.min(lastPage, Math.max(1, page))) })

  return (
    <div className="content">
      <form className="top-box" onSubmit={search}>
        <select className="slt" value={form.companyType} onChange={event => setForm({ ...form, companyType: event.target.value })} aria-label="기업구분">
          {COMPANY_TYPES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <select className="slt" value={form.wantedType} onChange={event => setForm({ ...form, wantedType: event.target.value })} aria-label="경력구분">
          {WANTED_TYPES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <label className="src max-w400">
          <input value={form.keyword} onChange={event => setForm({ ...form, keyword: event.target.value })} maxLength={50} placeholder="채용제목" aria-label="채용제목" />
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
        <ul className="recruit flash-cards">
          {data.items.map(job => (
            <FlashCard key={job.id} job={job} list={params.toString()} />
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
      <p className="-source">출처: 고용24 공채속보</p>
    </div>
  )
}

const ExternalLink = ({ url }: { url: string }) => url ? <a href={url} target="_blank" rel="noreferrer">{url}</a> : null

/** 현행 do_view.asp 의 항목 순서 그대로. 첨부파일은 API 가 주지 않아 뺐다. */
export function OpenJobView() {
  const { id = '' } = useParams()
  const location = useLocation()
  const listSearch = (location.state as { list?: string } | null)?.list ?? ''
  const { data, error, loading } = useRemote(() => openJobDetail(id), [id])
  useEffect(() => { if (data) recordViewed({ id: data.id, title: data.title, company: data.company }) }, [data])
  const back = <Link to={`/jobs/flash${listSearch ? `?${listSearch}` : ''}`} className="bttn-tertiary">목록</Link>

  if (loading) return <div className="content"><div className="cont-no-data">불러오는 중입니다…</div></div>
  if (error || !data) return <div className="content"><div className="cont-no-data" role="alert">{error || '공고를 찾을 수 없습니다.'}</div><div className="flash-actions">{back}</div></div>

  const rows: [string, ReactNode][] = [
    ['채용기업번호', data.id],
    ['채용제목', data.title],
    ['채용업체명', data.company],
    ['기업구분명', data.companyType],
    ['채용시작일자', ymd(data.startsAt)],
    ['채용종료일자', ymd(data.endsAt)],
    ['고용형태', types(data.employmentType)],
    ['제출서류', data.submitDocs],
    ['접수방법', data.receiptMethod],
    ['합격자발표일', data.announcement],
    ['문의사항', data.inquiry],
    ['기타사항', data.etc],
    ['채용기업로고', data.logoUrl ? <img className="flash-view-logo" src={data.logoUrl} alt={`${data.company} 로고`} /> : null],
    ['채용기업홈페이지', <ExternalLink url={data.homepage} />],
    ['채용사이트URL', <ExternalLink url={data.applyUrl} />],
    ['모바일채용사이트URL', <ExternalLink url={data.mobileApplyUrl} />],
    ['직종', data.jobs.join(', ')],
    ['자기소개서 질문', data.questions.length > 0 ? <ol>{data.questions.map((q, i) => <li key={i}>{q}</li>)}</ol> : null],
    ['전형정보', (
      <ul className="flash-steps">
        {data.steps.map((step, i) => (
          <li key={i}><strong>{step.name}</strong>{[step.schedule, step.content, step.memo].filter(Boolean).map((text, j) => <span key={j}>{text}</span>)}</li>
        ))}
      </ul>
    )],
    ['모집부분 전체요약', data.summary],
  ]

  return (
    <div className="content">
      <h3 className="flash-view-title">{data.title}</h3>
      <div className="flash-view">
        <table>
          <caption>공채속보 상세</caption>
          <colgroup><col width="20%" /><col width="*" /></colgroup>
          <tbody>{rows.map(([label, value]) => <tr key={label}><th scope="row">{label}</th><td>{value}</td></tr>)}</tbody>
        </table>
      </div>

      <h4 className="flash-view-sub">채용정보</h4>
      <div className="flash-view flash-recruits">
        <table>
          <caption>모집 부문</caption>
          <thead>
            <tr><th>채용모집명</th><th>직무설명</th><th>근무지</th><th>지원자격(경력)</th><th>지원자격(학력)</th><th>지원자격(기타)</th><th>모집인원수</th><th>비고</th></tr>
          </thead>
          <tbody>
            {data.recruits.length === 0 && <tr><td colSpan={8}>등록된 모집 부문이 없습니다.</td></tr>}
            {data.recruits.map((recruit, i) => (
              <tr key={i}>
                <td>{recruit.name}</td><td className="left">{recruit.duty}</td><td>{recruit.region}</td><td>{recruit.career}</td>
                <td>{recruit.education}</td><td className="left">{recruit.qualification}</td><td>{recruit.headcount}</td><td className="left">{recruit.memo}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {data.common && (
        <>
          <h4 className="flash-view-sub">공통사항</h4>
          <div className="flash-view"><table><caption>공통사항</caption><tbody><tr><td>{data.common}</td></tr></tbody></table></div>
        </>
      )}

      <div className="flash-actions">
        {data.applyUrl && <a className="bttn-secondary" href={data.applyUrl} target="_blank" rel="noreferrer">채용사이트 바로가기</a>}
        {back}
      </div>
    </div>
  )
}
