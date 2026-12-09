import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useMember } from '../auth'
import { fmtShort, programs, type ProgramCard, type ProgramStatus } from '../plusApi'
import { errorText, useRemote } from '../remote'
import { Loading, Pager } from '../ui'

/* 진로·취업프로그램 > 프로그램 신청(EpReg010L · EpReg010D) — 카드 목록과 상세·회차별 신청. 현행 마크업(card02 -t02 · program-info)을 그대로 쓴다. */

const STATUS: Record<ProgramStatus, { label: string; cls: string }> = {
  OPEN: { label: '모집중', cls: '-bg-green' },
  UPCOMING: { label: '모집예정', cls: '-bg-blue-green' },
  CLOSED: { label: '모집완료', cls: '-bg-gray' },
}

const range = (from: string, to: string) => `${fmtShort(from)} ~ ${fmtShort(to)}`

function Card({ item }: { item: ProgramCard }) {
  const status = STATUS[item.status]
  return (
    <li>
      <Link to={`/program/apply/${item.id}`}>
        <div className="-bttn-box"><span className={`bttn -xs h26 ${status.cls}`}><span>{status.label}</span></span></div>
        <div className="-img-box" style={item.thumbUrl ? { backgroundImage: `url(${item.thumbUrl})`, backgroundSize: 'cover' } : undefined} />
        <div className="-txt-box">
          <p className="-tit">{item.title}</p>
          <ul className="-cont-box">
            <li><span className="navy">모집기간</span><span className="-val">{range(item.applyStart, item.applyEnd)}</span></li>
            <li><span className="navy">진행기간</span><span className="-val">{range(item.runStart, item.runEnd)}</span></li>
            <li><span className="navy">모집인원</span><span className="-val">{item.capacity}명</span></li>
          </ul>
        </div>
      </Link>
    </li>
  )
}

export function ProgramListPage() {
  const [params, setParams] = useSearchParams()
  const sort = params.get('sort') ?? 'close'
  const page = Math.max(1, Number(params.get('page')) || 1)
  const { data, error } = useRemote(() => programs.list(sort, page), [sort, page])
  const update = (next: Record<string, string>) => {
    const merged = new URLSearchParams(params)
    for (const [key, value] of Object.entries(next)) { if (value) merged.set(key, value); else merged.delete(key) }
    setParams(merged)
  }
  if (error) return <Loading error={error} />
  return (
    <div className="content depth03-0201">
      <div className="card-top">
        <div className="-total">총<strong>{data?.total ?? 0}</strong>개</div>
        <div className="slt -l">
          <select value={sort} onChange={event => update({ sort: event.target.value === 'close' ? '' : event.target.value, page: '' })} aria-label="정렬">
            <option value="close">종료임박순</option>
            <option value="popular">인기순</option>
            <option value="new">최신순</option>
          </select>
        </div>
      </div>
      <div className="card02 -t02">
        {data && data.rows.length === 0 ? <p className="-no-data">모집 중인 프로그램이 없습니다.</p> : <ul>{data?.rows.map(item => <Card key={item.id} item={item} />)}</ul>}
      </div>
      <Pager page={data?.page ?? page} total={data?.total ?? 0} size={data?.size ?? 12} onChange={next => update({ page: next > 1 ? String(next) : '' })} />
    </div>
  )
}

export function ProgramDetailPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const member = useMember()
  const { data, error, reload } = useRemote(() => programs.detail(id), [id, member?.id])
  if (error) return <Loading error={error} />
  if (!data) return <Loading />
  const status = STATUS[data.status]
  // 대표 회차 = 신청 가능한 첫 회차, 없으면 첫 회차(서버가 카드 목록과 같은 순서로 준다).
  const lead = data.rounds.find(round => round.canApply) ?? data.rounds[0]
  const act = async (roundId: number, cancel: boolean) => {
    if (!member) { navigate('/login', { state: { from: `/program/apply/${id}` } }); return }
    try {
      if (cancel) await programs.cancel(roundId); else await programs.apply(roundId)
      alert(cancel ? '신청을 취소했습니다.' : '신청이 완료되었습니다.')
      reload()
    } catch (failure) { alert(errorText(failure)) }
  }
  return (
    <div className="content depth03-0202">
      <div className="program-info">
        <div className="-img-wrap">
          <div className="-img-box">
            <div className="-img-pc" style={data.thumbUrl ? { backgroundImage: `url(${data.thumbUrl})` } : undefined} />
            <div className="-img-mo" style={data.thumbUrl ? { backgroundImage: `url(${data.thumbUrl})` } : undefined} />
            <span className={`bttn -xs h26 ${status.cls}`}><span>{status.label}</span></span>
          </div>
        </div>
        <div className="-txt-wrap">
          <div className="-tit-box">
            <div className="-tit">{data.title}</div>
            <div className="-desc">대학일자리플러스센터</div>
          </div>
          <ul className="-txt-box">
            {lead && <li><strong className="-tit">모집기간</strong><p className="-cont">{range(lead.applyStart, lead.applyEnd)}</p></li>}
            {lead && <li><strong className="-tit">진행기간</strong><p className="-cont">{range(lead.runStart, lead.runEnd)}</p></li>}
            {lead && <li><strong className="-tit">모집인원</strong><p className="-cont">{lead.applied} / {lead.capacity}명</p></li>}
            <li><strong className="-tit">구분</strong><p className="-cont">{data.categoryName}</p></li>
            <li><strong className="-tit">교육방법</strong><p className="-cont">{data.eduMethodName}</p></li>
            {data.place && <li><strong className="-tit">운영장소</strong><p className="-cont">{data.place}</p></li>}
          </ul>
        </div>
      </div>

      {data.rounds.length > 0 && (
        <>
          <div className="sub-title"><h3 className="h2">회차별 신청</h3></div>
          <div className="tbl center">
            <table>
              <caption>회차별 모집기간, 진행기간, 모집인원과 신청 버튼을 보여주는 표 입니다.</caption>
              <colgroup><col style={{ width: 70 }} /><col /><col /><col style={{ width: 110 }} /><col style={{ width: 130 }} /></colgroup>
              <thead><tr><th scope="col">회차</th><th scope="col">모집기간</th><th scope="col">진행기간</th><th scope="col">신청 / 정원</th><th className="-last" scope="col">신청</th></tr></thead>
              <tbody>
                {data.rounds.map(round => (
                  <tr key={round.id}>
                    <td>{round.roundNo}</td>
                    <td>{range(round.applyStart, round.applyEnd)}</td>
                    <td>{range(round.runStart, round.runEnd)}</td>
                    <td>{round.applied} / {round.capacity}명</td>
                    <td className="-last">
                      {round.myStatus === 'COMPLETED' ? '수료'
                        : round.myStatus === 'APPLIED'
                          ? <button type="button" className="bttn-tertiary" onClick={() => act(round.id, true)}>신청취소</button>
                          : round.canApply
                            ? <button type="button" className="bttn-tertiary" onClick={() => act(round.id, false)}>신청하기</button>
                            : '신청불가'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      <div className="sub-title"><h3 className="h2">세부내용</h3></div>
      <div className="gray-box -program" dangerouslySetInnerHTML={{ __html: data.bodyHtml }} />
      <div className="btm-box">
        <Link to="/program/apply" className="bttn-tertiary -l -left"><span>목록</span></Link>
      </div>
    </div>
  )
}
