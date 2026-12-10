import { useEffect, useRef, useState } from 'react'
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

function ProgramItem({ item }: { item: ProgramCard }) {
  const [label, cls] = STATUS[item.status]
  return (
    <li>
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
}

const SLIDE_MS = 450
const AUTO_MS = 2000

/** 4장을 넘으면 2초마다 한 칸씩 오른쪽 카드가 왼쪽으로 밀려 오며 돈다. 마우스를 올리거나 초점이 있으면 멈추고, 버튼으로 직접 넘길 수 있다. */
function ProgramSlider({ rows }: { rows: ProgramCard[] }) {
  const [order, setOrder] = useState(rows)
  const [shift, setShift] = useState(0)   // 1 = 왼쪽으로 한 칸 밀린 상태, -1 = 오른쪽으로 한 칸 밀린 시작 위치
  const [animate, setAnimate] = useState(false)
  const [paused, setPaused] = useState(false)
  const busy = useRef(false)

  useEffect(() => { setOrder(rows) }, [rows])

  const move = (direction: 1 | -1) => {
    if (busy.current) return
    busy.current = true
    if (direction === 1) {
      setAnimate(true); setShift(1)
      window.setTimeout(() => {
        setAnimate(false); setOrder(list => [...list.slice(1), list[0]]); setShift(0)
        window.setTimeout(() => { busy.current = false }, 30)
      }, SLIDE_MS)
    } else {
      // 마지막 카드를 맨 앞에 먼저 붙이고(−1칸 위치에서 시작) 0칸으로 밀어 온다.
      setAnimate(false); setOrder(list => [list[list.length - 1], ...list.slice(0, -1)]); setShift(-1)
      window.setTimeout(() => { setAnimate(true); setShift(0) }, 30)
      window.setTimeout(() => { setAnimate(false); busy.current = false }, SLIDE_MS + 30)
    }
  }

  const moveRef = useRef(move)
  useEffect(() => { moveRef.current = move })
  useEffect(() => {
    if (paused) return
    const timer = window.setInterval(() => moveRef.current(1), AUTO_MS)
    return () => window.clearInterval(timer)
  }, [paused])

  return (
    <div className="card02 -slide" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)} onFocus={() => setPaused(true)} onBlur={() => setPaused(false)}>
      <div className="card-viewport">
        <ul className={`card-track${animate ? ' -anim' : ''}`} style={{ '--shift': shift } as React.CSSProperties}>
          {order.map(item => <ProgramItem key={item.id} item={item} />)}
        </ul>
      </div>
      <button type="button" className="card-nav -prev" aria-label="이전 프로그램" onClick={() => move(-1)}><i aria-hidden="true" /></button>
      <button type="button" className="card-nav -next" aria-label="다음 프로그램" onClick={() => move(1)}><i aria-hidden="true" /></button>
    </div>
  )
}

function ProgramCards({ rows }: { rows: ProgramCard[] }) {
  if (rows.length > 4) return <ProgramSlider rows={rows} />
  return (
    <div className="card02">
      <ul>{rows.map(item => <ProgramItem key={item.id} item={item} />)}</ul>
    </div>
  )
}

export default function Home() {
  const programList = useRemote(() => programs.list('close', 1), [])
  const noticeList = useRemote(() => boards.list('NOTICE', { page: 1 }), [])
  const extras = useRemote(() => home.get(), [])
  const cards = (programList.data?.rows ?? []).slice(0, 12)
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
