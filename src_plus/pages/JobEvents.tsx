import { useState, type FormEvent } from 'react'
import { Link, useLocation, useParams, useSearchParams } from 'react-router-dom'
import { useRemote } from '../remote'
import { Pager } from '../ui'
import { EVENT_AREAS, jobEvent, jobEvents } from '../work24'

/* 채용행사 — 현행 ReJob020L(iframe: work24.njob.net empEventApi)과 같은 고용24 채용행사 API·지역 검색·표 목록·상세 항목.
   검색 조건·쪽은 주소에 두어 상세에서 돌아와도 유지된다. */

const SIZE = 10

export function JobEventList() {
  const [params, setParams] = useSearchParams()
  const page = Math.max(1, Number(params.get('page')) || 1)
  const area = params.get('area') ?? ''
  const [form, setForm] = useState(area)
  const { data, error, loading } = useRemote(() => jobEvents(page, area), [page, area])

  const apply = (next: { area?: string; page?: number }) => {
    const merged = { area, page, ...next }
    const search: Record<string, string> = {}
    if (merged.area) search.area = merged.area
    if (merged.page > 1) search.page = String(merged.page)
    setParams(search)
  }
  const submit = (event: FormEvent) => { event.preventDefault(); apply({ area: form, page: 1 }) }
  const reset = () => { setForm(''); setParams({}) }

  return (
    <div className="content">
      <form className="event-search" onSubmit={submit}>
        <select className="select" title="지역" value={form} onChange={event => setForm(event.target.value)}>
          {EVENT_AREAS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <button type="submit" className="event-btn">검색</button>
        <button type="button" className="event-btn -light" onClick={reset}>초기화</button>
      </form>

      <div className="bbsList event-list">
        <table cellPadding={0} cellSpacing={0} summary="채용행사 목록">
          <caption>채용행사 목록</caption>
          <colgroup><col width="8%" /><col width="*" /><col width="14%" /><col width="19%" /><col width="11%" /></colgroup>
          <thead><tr><th>No</th><th>행사제목</th><th>지역</th><th>행사기간</th><th>시작일자</th></tr></thead>
          <tbody>
            {error && <tr><td colSpan={5} role="alert">{error}</td></tr>}
            {!error && loading && !data && <tr><td colSpan={5}>불러오는 중입니다…</td></tr>}
            {!error && data && data.items.length === 0 && <tr><td colSpan={5}>등록된 행사가 없습니다.</td></tr>}
            {!error && data?.items.map(row => (
              <tr key={`${row.areaCode}-${row.id}`}>
                <td>{row.id}</td>
                <td className="ellipsis left"><Link to={`/jobs/events/${row.areaCode}/${row.id}`} state={{ list: params.toString() }} title={row.title}>{row.title}</Link></td>
                <td>{row.area}</td>
                <td>{row.term}</td>
                <td>{row.startsAt}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {data && data.total > 0 && <Pager page={page} total={Math.min(data.total, 1000 * SIZE)} size={SIZE} onChange={next => apply({ page: next })} />}
      <p className="-source">출처: 고용24 채용행사</p>
    </div>
  )
}

/** 현행 do_view.asp 의 항목 순서 그대로. */
export function JobEventView() {
  const { area = '', id = '' } = useParams()
  const location = useLocation()
  const listSearch = (location.state as { list?: string } | null)?.list ?? ''
  const { data, error, loading } = useRemote(() => jobEvent(area, id), [area, id])
  const back = <Link to={`/jobs/events${listSearch ? `?${listSearch}` : ''}`} className="event-btn">목록</Link>

  if (loading) return <div className="content"><div className="cont-no-data">불러오는 중입니다…</div></div>
  if (error || !data) return <div className="content"><div className="cont-no-data" role="alert">{error || '행사를 찾을 수 없습니다.'}</div><div className="flash-actions">{back}</div></div>

  const rows: [string, string][] = [
    ['행사명', data.title], ['행사기간', data.term], ['행사장소', data.place], ['참여기업구인정보', data.companies],
    ['부대사항', data.extra], ['문의전화', data.phone], ['팩스', data.fax], ['담당자', data.manager], ['이메일', data.email], ['오시는길', data.directions],
  ]
  return (
    <div className="content">
      <div className="flash-view">
        <table>
          <caption>채용행사 상세</caption>
          <colgroup><col width="16%" /><col width="*" /></colgroup>
          <tbody>{rows.map(([label, value]) => <tr key={label}><th scope="row">{label}</th><td>{value}</td></tr>)}</tbody>
        </table>
      </div>
      <div className="flash-actions">{back}</div>
    </div>
  )
}
