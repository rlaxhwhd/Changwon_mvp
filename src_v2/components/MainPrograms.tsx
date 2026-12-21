import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../shared/api'
import type { Program } from '../../src_admin/data/schema/program'
import { categoryLabel } from '../../src_admin/data/schema/program'
import { activeRound, programDdayLabel, programNoticeState } from '../../src_admin/data/programs'

// 메인 「진행 중인 진로·취업 프로그램」 — 시안의 고정 포스터 5장(thumb1~5)을 dc.program 실데이터로 바꿨다(2026-12-21).
// 메인은 프로그램 스토어를 적재하지 않으므로 상태가 모집중인 공고 한 페이지만 따로 읽는다.
// 2초마다 한 칸씩 돌아간다(첫 카드가 맨 뒤로). 마우스를 올리거나 포커스가 들어오면 멈춘다.
const PAGE = 12
const INTERVAL = 2000

type Page = { items: Program[] }

export default function MainPrograms() {
  const [programs, setPrograms] = useState<Program[]>()
  const [error, setError] = useState('')
  const [start, setStart] = useState(0)
  const [move, setMove] = useState<{ dir: 'next' | 'prev'; n: number }>()
  const [paused, setPaused] = useState(false)

  useEffect(() => {
    let current = true
    api<Page>(`/programs?status=RECRUITING&pageSize=${PAGE}`)
      // 관리자 상태가 모집중인 공고를 모두 보이되, 지금 접수할 수 있는 공고를 앞에 둔다(접수가 끝난 공고는 배지가 「마감」).
      .then(page => { if (current) setPrograms([...page.items].sort((a, b) => Number(programNoticeState(b) === 'RECRUITING') - Number(programNoticeState(a) === 'RECRUITING'))) })
      .catch(e => { if (current) setError(e instanceof Error ? e.message : '프로그램을 불러오지 못했습니다.') })
    return () => { current = false }
  }, [])

  const count = programs?.length ?? 0
  const step = (dir: 'next' | 'prev') => {
    setStart(s => (s + (dir === 'next' ? 1 : count - 1)) % count)
    setMove(m => ({ dir, n: (m?.n ?? 0) + 1 }))
  }

  useEffect(() => {
    if (count < 2 || paused || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const timer = window.setInterval(() => { if (!document.hidden) step('next') }, INTERVAL)
    return () => window.clearInterval(timer)
  }, [count, paused])

  if (error) return <p className="program-empty" role="alert">{error}</p>
  if (!programs) return <p className="program-empty" role="status">프로그램을 불러오는 중…</p>
  if (!count) return <p className="program-empty">지금 모집 중인 프로그램이 없습니다.</p>

  const shown = [...programs.slice(start), ...programs.slice(0, start)]
  return (
    <div className="program-viewport" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)} onBlur={() => setPaused(false)}>
      <div key={move?.n ?? 0} className={`program-track${move ? ` is-${move.dir}` : ''}`} aria-label="모집 중인 프로그램 목록">
        {shown.map(program => {
          const round = activeRound(program)
          return (
            <Link key={program.id} className="program-card" to={`/program/${program.id}`}>
              {program.image ? <img src={program.image} alt="" /> : <span className="program-noimg" aria-hidden="true" />}
              <div className="program-copy">
                <div className="program-meta">
                  <span className="program-category">{categoryLabel(program.category)}</span>
                  <span className="program-dday">{programDdayLabel({ status: program.status, endDate: round.endDate, endTime: round.endTime })}</span>
                </div>
                <h3>{program.title}</h3>
              </div>
            </Link>
          )
        })}
      </div>
      {count > 1 && <>
        <div className="program-nav program-nav-prev"><button className="carousel-button" type="button" aria-label="이전 프로그램" onClick={() => step('prev')}><svg className="icon"><use href="#i-chevron-left" /></svg></button></div>
        <div className="program-nav program-nav-next"><button className="carousel-button" type="button" aria-label="다음 프로그램" onClick={() => step('next')}><svg className="icon"><use href="#i-chevron-right" /></svg></button></div>
      </>}
    </div>
  )
}
