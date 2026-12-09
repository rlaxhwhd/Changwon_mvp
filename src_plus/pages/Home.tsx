import { useState } from 'react'
import { Link } from 'react-router-dom'
import banner1 from '../assets/img/main-banner-01.png'
import banner2 from '../assets/img/main-banner-02.png'
import { boards, fmtDate, fmtShort, home, programs, type HomeData, type ProgramCard } from '../plusApi'
import { useRemote } from '../remote'

/* 메인 — 현행 regMain.jsp 구성(진로·취업프로그램 → 공지사항 → AI 배너) 그대로.
   프로그램·공지는 DB 의 최근 글을 보여 주고, 없으면 현행의 "데이터 없음" 모양을 쓴다. 배너·팝업은 관리자 화면(배너관리·팝업관리)에서 온다. */

const STATUS = { OPEN: ['모집중', '-bg-green'], UPCOMING: ['모집예정', '-bg-blue-green'], CLOSED: ['모집완료', '-bg-gray'] } as const
const HIDE_KEY = 'plus_popup_hidden'

/** 「오늘 하루 보지 않기」 — 저장소를 못 쓰는 환경(사생활 보호 창 등)에서는 그냥 매번 보여 준다. */
function hiddenToday(): Record<string, string> {
  try { return JSON.parse(localStorage.getItem(HIDE_KEY) ?? '{}') as Record<string, string> } catch { return {} }
}
const todayKey = () => new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Seoul' })

function Popups({ items }: { items: HomeData['popups'] }) {
  const [closed, setClosed] = useState<number[]>([])
  const hidden = hiddenToday()
  const visible = items.filter(item => !closed.includes(item.id) && hidden[item.id] !== todayKey())
  const hideToday = (id: number) => {
    try { localStorage.setItem(HIDE_KEY, JSON.stringify({ ...hiddenToday(), [id]: todayKey() })) } catch { /* 저장 불가 — 이번 방문에서만 닫는다 */ }
    setClosed(current => [...current, id])
  }
  return (
    <>
      {visible.map(item => {
        const body = item.imageUrl ? <img src={item.imageUrl} alt={item.title} style={{ display: 'block', width: '100%' }} /> : <div dangerouslySetInnerHTML={{ __html: item.bodyHtml }} />
        return (
          <div key={item.id} className="plus-popup" role="dialog" aria-label={item.title} style={{ left: item.posX, top: item.posY, width: item.width, minHeight: item.height }}>
            <div className="plus-popup-body">
              {item.linkUrl ? <a href={item.linkUrl} target="_blank" rel="noreferrer">{body}</a> : body}
            </div>
            <div className="plus-popup-bar">
              <button type="button" onClick={() => hideToday(item.id)}>오늘 하루 보지 않기</button>
              <button type="button" onClick={() => setClosed(current => [...current, item.id])}>닫기</button>
            </div>
          </div>
        )
      })}
    </>
  )
}

function ProgramCards({ rows }: { rows: ProgramCard[] }) {
  return (
    <div className="card02">
      <ul>
        {rows.map(item => {
          const [label, cls] = STATUS[item.status]
          return (
            <li key={item.id}>
              <Link to={`/program/apply/${item.id}`}>
                <div className="-bttn-box"><span className={`bttn -xs h26 ${cls}`}><span>{label}</span></span></div>
                <p className="-img-box" style={item.thumbUrl ? { backgroundImage: `url(${item.thumbUrl})`, backgroundSize: 'cover' } : undefined} />
                <div className="-txt-box">
                  <p className="-desc">대학일자리플러스센터</p>
                  <p className="-tit">{item.title}</p>
                  <ul className="-cont-box">
                    <li><span className="navy">모집기간</span><span className="-val">{fmtShort(item.applyStart)} ~ {fmtShort(item.applyEnd)}</span></li>
                    <li><span className="navy">진행기간</span><span className="-val">{fmtShort(item.runStart)} ~ {fmtShort(item.runEnd)}</span></li>
                    <li><span className="navy">모집인원</span><span className="-val">{item.applied} / {item.capacity}</span></li>
                  </ul>
                </div>
              </Link>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

export default function Home() {
  const programList = useRemote(() => programs.list('close', 1), [])
  const noticeList = useRemote(() => boards.list('NOTICE', { page: 1 }), [])
  const extras = useRemote(() => home.get(), [])
  const cards = (programList.data?.rows ?? []).slice(0, 4)
  const notices = (noticeList.data?.rows ?? []).slice(0, 4)

  return (
    <>
      {extras.data && <Popups items={extras.data.popups} />}
      <section className="inner">
        <h2 className="arrow-tit"><Link to="/program/apply"><span>진로·취업프로그램</span></Link></h2>
        <div className="relative">
          {cards.length > 0 ? <ProgramCards rows={cards} /> : <p className="-no-data">모집 중인 프로그램이 없습니다.</p>}
        </div>
      </section>

      <section className="bg-gray">
        <div className="inner">
          <h2 className="arrow-tit"><Link to="/notice"><span>공지사항</span></Link></h2>
          <div className="noti-wrap -full">
            <ul className="noti-box">
              {notices.length === 0 && <li><div className="-no-data">등록된 내용이 없습니다</div></li>}
              {notices.map(row => (
                <li key={row.id}>
                  <Link to={`/notice/${row.id}`}><div className="-tit">{row.title}</div><div className="-date">{fmtDate(row.createdAt)}</div></Link>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      <section>
        <div className="inner">
          <div className="main-banner">
            <Link to="/program/ai-resume"><img src={banner1} alt="DeepResume 딥레쥬메 AI 자기소개서 생성 솔루션 서비스 바로가기" /></Link>
            <Link to="/program/ai-interview"><img src={banner2} alt="DeepInterview 딥인터뷰 AI 면접 솔루션 서비스 바로가기" /></Link>
          </div>
          {extras.data && extras.data.banners.length > 0 && (
            <ul className="plus-logo-strip">
              {extras.data.banners.map(banner => (
                <li key={banner.id}><a href={banner.linkUrl} target="_blank" rel="noreferrer"><img src={banner.imageUrl} alt={banner.title} width={139} height={40} /></a></li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </>
  )
}
