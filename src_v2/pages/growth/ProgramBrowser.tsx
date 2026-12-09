import { useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { LuSearch } from 'react-icons/lu'
import { PROGRAM_AUDIENCES, PROGRAM_ORDERS, PROGRAM_STATE_FILTERS, programAudiences, programNoticeState, sortPrograms } from '../../../src_admin/data/programs'
import type { ProgramAudience, ProgramOrder } from '../../../src_admin/data/programs'
import { PROGRAM_STATUSES, programStatusLabel } from '../../../src_admin/data/schema/program'
import type { Program, ProgramStatus } from '../../../src_admin/data/schema/program'
import ProgramCardGrid from './ProgramCardGrid'
import { pageNumbers } from '../../../shared/pagination'

// 가로 4 × 세로 3 — 한 페이지 12장.
const PAGE_SIZE = 12
import './ProgramBrowser.css'

const ALL = '전체'
const AUDIENCE_TABS: { value: ProgramAudience | typeof ALL; label: string }[] = [{ value: ALL, label: ALL }, ...PROGRAM_AUDIENCES]

interface Props {
  programs: Program[]
  onSelect: (id: string) => void
  /** 조건에 맞는 공고가 없을 때 보일 화면 — 포털마다 안내가 다르다. */
  empty: ReactNode
  /** 정렬 옆에 붙는 포털 전용 도구(학생의 찜 목록 보기). */
  actions?: ReactNode
  wished?: Set<string>
  onToggleWish?: (id: string) => void
  /** 대상·상태 선택 상자 대신 대상 태그 버튼을 쓴다(학생). */
  audienceTabs?: boolean
}

/** 비교과 공고 목록(검색·필터·정렬·카드) — 학생 /v2/programs 와 교직원 /admin/programs 가 같은 것을 쓴다. */
export default function ProgramBrowser({ programs, onSelect, empty, actions, wished, onToggleWish, audienceTabs }: Props) {
  const [query, setQuery] = useState('')
  const [audience, setAudience] = useState<ProgramAudience | typeof ALL>(ALL)
  const [status, setStatus] = useState<ProgramStatus | typeof ALL>(ALL)
  const [stateFilter, setStateFilter] = useState<(typeof PROGRAM_STATE_FILTERS)[number] | null>(null)
  const [order, setOrder] = useState<ProgramOrder>('recommended')
  const [page, setPage] = useState(1)
  // 조건이 바뀌면 첫 페이지부터 본다.
  useEffect(() => { setPage(1) }, [query, audience, status, stateFilter, order])

  const list = useMemo(() => {
    const q = query.trim().toLowerCase()
    const filtered = programs.filter(p => {
      if (audience !== ALL && !programAudiences(p).some(a => a.value === audience)) return false
      if (status !== ALL && p.status !== status) return false
      if (stateFilter && !stateFilter.states.includes(programNoticeState(p))) return false
      if (q && !`${p.title} ${p.desc} ${p.location}`.toLowerCase().includes(q)) return false
      return true
    })
    return sortPrograms(filtered, order)
  }, [programs, query, audience, status, stateFilter, order])

  // 필터·정렬이 바뀌어 페이지 수가 줄면 마지막 페이지로 붙인다.
  const pages = Math.max(1, Math.ceil(list.length / PAGE_SIZE))
  const current = Math.min(page, pages)

  return (
    <div className="pb">
      <div className="pb-filterbar">
        <div className="pb-search">
          <LuSearch />
          <input
            type="text"
            value={query}
            onChange={e => setQuery(e.target.value)}
            placeholder="프로그램명·장소 검색"
          />
        </div>
        {audienceTabs ? (
          <div className="pb-tabs" role="group" aria-label="대상">
            {AUDIENCE_TABS.map(a => (
              <button
                key={a.value}
                type="button"
                className={`pb-tab${audience === a.value ? ' active' : ''}`}
                aria-pressed={audience === a.value}
                onClick={() => setAudience(a.value)}
              >
                {a.label}
              </button>
            ))}
            {/* 모집 상태 — 다시 누르면 해제된다. 상태는 마감일·정원까지 본 파생값이다. */}
            <span className="pb-tabs-divider" aria-hidden="true" />
            {PROGRAM_STATE_FILTERS.map(f => (
              <button
                key={f.value}
                type="button"
                className={`pb-tab${stateFilter?.value === f.value ? ' active' : ''}`}
                aria-pressed={stateFilter?.value === f.value}
                onClick={() => setStateFilter(cur => (cur?.value === f.value ? null : f))}
              >
                {f.label}
              </button>
            ))}
          </div>
        ) : (
          <>
            <label className="pb-select">
              <span>대상</span>
              <select value={audience} onChange={e => setAudience(e.target.value as ProgramAudience | typeof ALL)}>
                <option value={ALL}>{ALL}</option>
                {PROGRAM_AUDIENCES.map(a => <option key={a.value} value={a.value}>{a.label}</option>)}
              </select>
            </label>
            <label className="pb-select">
              <span>상태</span>
              <select value={status} onChange={e => setStatus(e.target.value as ProgramStatus | typeof ALL)}>
                <option value={ALL}>{ALL}</option>
                {PROGRAM_STATUSES.map(s => <option key={s} value={s}>{programStatusLabel(s)}</option>)}
              </select>
            </label>
          </>
        )}
      </div>

      <div className="pb-toolbar">
        <span className="pb-count">검색 결과 {list.length}건</span>
        <div className="pb-tools">
          {actions}
          <label className="pb-select">
            <select aria-label="정렬" value={order} onChange={e => setOrder(e.target.value as ProgramOrder)}>
              {PROGRAM_ORDERS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </label>
        </div>
      </div>

      <section className="pb-card">
        {list.length === 0 ? empty : (
          <>
            <ProgramCardGrid programs={list.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE)} onSelect={onSelect} wished={wished} onToggleWish={onToggleWish} />
            {pages > 1 && (
              <nav className="pb-pagination" aria-label="프로그램 목록 페이지">
                <button type="button" aria-label="이전 페이지" disabled={current === 1} onClick={() => setPage(current - 1)}>‹</button>
                {pageNumbers(current, pages).map(n => (
                  <button type="button" key={n} aria-current={n === current ? 'page' : undefined} onClick={() => setPage(n)}>{n}</button>
                ))}
                <button type="button" aria-label="다음 페이지" disabled={current === pages} onClick={() => setPage(current + 1)}>›</button>
              </nav>
            )}
          </>
        )}
      </section>
    </div>
  )
}
