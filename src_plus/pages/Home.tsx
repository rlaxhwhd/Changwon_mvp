import { useEffect, useRef, useState } from 'react'
import { LuChevronLeft, LuChevronRight } from 'react-icons/lu'
import { Link } from 'react-router-dom'
import banner1 from '../assets/img/main-banner-01.png'
import banner2 from '../assets/img/main-banner-02.png'
import { boards, fmtDate, fmtShort, home, programs, type HomeData, type PostRow, type ProgramCard } from '../plusApi'
import { useRemote } from '../remote'
import { recentJobs, useOpenJobs, type OpenJob } from '../work24'
import { FlashCard } from './Work24Jobs'

const FLASH_QUERY = { page: 1, size: 8, companyType: '', wantedType: '', keyword: '' }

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

interface LogEntry { key: string; kind: '조회' | '등록'; title: string; sub: string; to: string; at: number }

/** 활동 로그 — 이 브라우저에서 최근 연 공채속보와, 이 시스템에 등록된 채용공고(채용정보 게시판)를 시간순으로 섞어 보여 준다. */
function ActivityLog({ posts }: { posts: PostRow[] }) {
  const viewed = recentJobs()
  const entries: LogEntry[] = [
    ...viewed.map(job => ({ key: `v${job.id}`, kind: '조회' as const, title: job.title, sub: job.company, to: `/jobs/flash/${job.id}`, at: job.viewedAt })),
    ...posts.map(post => ({ key: `p${post.id}`, kind: '등록' as const, title: post.title, sub: post.writer, to: `/jobs/board/${post.id}`, at: new Date(post.createdAt).getTime() })),
  ].sort((a, b) => b.at - a.at).slice(0, 7)
  const when = (at: number) => new Date(at).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false })

  return (
    <aside className="hero-log" aria-label="최근 활동">
      <div className="hero-log-head"><strong>최근 활동</strong><Link to="/jobs/board">채용정보 전체 ›</Link></div>
      {entries.length === 0
        ? <p className="-no-data">최근 조회한 공채와 등록된 채용공고가 여기에 쌓입니다.</p>
        : (
          <ol>
            {entries.map(entry => (
              <li key={entry.key}>
                <Link to={entry.to}>
                  <span className={`log-kind ${entry.kind === '조회' ? '-view' : '-post'}`}>{entry.kind === '조회' ? '조회한 공채' : '등록 채용공고'}</span>
                  <span className="log-title">{entry.title}</span>
                  <span className="log-meta">{entry.sub} · {when(entry.at)}</span>
                </Link>
              </li>
            ))}
          </ol>
        )}
    </aside>
  )
}

/** 공채속보 — 4장만 보이고 2초마다 한 칸씩 왼쪽으로 밀려 맨 앞 카드가 맨 뒤로 돈다. 마우스를 올리면 멈춘다. */
function FlashRotator({ jobs }: { jobs: OpenJob[] }) {
  const [order, setOrder] = useState(jobs)
  const [sliding, setSliding] = useState(false)
  const paused = useRef(false)
  const rotating = jobs.length > 4
  useEffect(() => { setOrder(jobs) }, [jobs])
  const busy = useRef(false)
  const settle = useRef(0)
  const next = () => {
    if (busy.current) return
    busy.current = true
    setSliding(true)
    settle.current = window.setTimeout(() => {
      setOrder(list => [...list.slice(1), list[0]])
      setSliding(false)
      busy.current = false
    }, 500)
  }
  const prev = () => { if (!busy.current) setOrder(list => [list[list.length - 1], ...list.slice(0, -1)]) }
  useEffect(() => {
    if (!rotating || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const tick = window.setInterval(() => { if (!paused.current) next() }, 2000)
    return () => { window.clearInterval(tick); window.clearTimeout(settle.current); busy.current = false }
  }, [rotating])
  const shown = rotating ? order.slice(0, 5) : order
  return (
    <div className="flash-wrap" onMouseEnter={() => { paused.current = true }} onMouseLeave={() => { paused.current = false }}>
      <div className="flash-rotator">
        <ul className={`recruit flash-cards${sliding ? ' is-sliding' : ''}`}>
          {shown.map(job => <FlashCard key={job.id} job={job} />)}
        </ul>
      </div>
      {rotating && <>
        <button type="button" className="flash-nav -prev" aria-label="이전 공채" onClick={prev}><LuChevronLeft size={20} aria-hidden="true" /></button>
        <button type="button" className="flash-nav -next" aria-label="다음 공채" onClick={next}><LuChevronRight size={20} aria-hidden="true" /></button>
      </>}
    </div>
  )
}

export default function Home() {
  const programList = useRemote(() => programs.list('close', 1), [])
  const noticeList = useRemote(() => boards.list('NOTICE', { page: 1 }), [])
  const jobPosts = useRemote(() => boards.list('JOBS', { page: 1 }), [])
  const extras = useRemote(() => home.get(), [])
  const flash = useOpenJobs(FLASH_QUERY)
  const cards = (programList.data?.rows ?? []).slice(0, 12)
  const notices = (noticeList.data?.rows ?? []).slice(0, 4)

  return (
    <>
      {extras.data && <Popups items={extras.data.popups} />}
      <section className="inner hero-wrap">
        <div className="hero">
          <div className="hero-copy">
            <p className="-desc">지역청년 여러분의 내일을 같이해요.</p>
            <h2 className="-tit">국립창원대학교<br />대학일자리플러스센터</h2>
            <div className="hero-go">
              <Link to="/program/apply" className="hero-btn -main">프로그램 신청</Link>
              <Link to="/jobs/flash" className="hero-btn">공채속보 보기</Link>
            </div>
          </div>
          <ActivityLog posts={(jobPosts.data?.rows ?? []).slice(0, 5)} />
        </div>
      </section>

      <section className="inner">
        <h2 className="arrow-tit"><Link to="/jobs/flash"><span>공채속보</span></Link></h2>
        {flash.error && <p className="-no-data">{flash.error}</p>}
        {!flash.error && !flash.data && <p className="-no-data">불러오는 중입니다…</p>}
        {flash.data && flash.data.items.length === 0 && <p className="-no-data">진행 중인 공채속보가 없습니다.</p>}
        {flash.data && flash.data.items.length > 0 && (
          <FlashRotator jobs={flash.data.items} />
        )}
        <p className="-source">출처: 고용24 공채속보</p>
      </section>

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
