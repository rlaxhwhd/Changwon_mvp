import { useLayoutEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ROADMAP_AXIS_MAP, axisProgress } from '../data/schema/roadmap'
import type { RoadmapAxis, RoadmapAxisPlan, RoadmapCell } from '../data/schema/roadmap'
import './RoadmapAxisBoard.css'

// ─────────────────────────────────────────────────────────────────────────
// 로드맵 3축 보드 (읽기 전용) — 학생 포털(src_v2) · 교직원 포털(src_admin) 공용.
//
// 디자인은 /v2/lounge '목표 달성 계획' 카드의 3열(.goal-plan-column)을 그대로 따른다.
// 축 정의·이행률은 data/schema/roadmap.ts 가 단일 소스다. 이 컴포넌트는 그리기만 한다.
// 수정은 여기 한 곳에서만 — 화면마다 3축 마크업을 다시 쓰지 않는다.
//
// 색은 축별로 CSS 에서 준다(.rab-axis.is-IAP …). 두 SPA 의 토큰 이름이 달라
// var() 폴백 사슬로 각 SPA 가 가진 토큰을 고르게 했다 — 새 색을 만들지 않는다.
// ⚠️ 우선순위(P0/P1/P2)·중요도는 표시하지 않는다. 칸은 '수행 여부'만 말한다.
// ─────────────────────────────────────────────────────────────────────────

/** 축 머리 아이콘 — 라운지 시안이 쓴 심볼과 같은 도형. 스프라이트에 기대지 않고 직접 그린다
 *  (교직원 포털에는 학생 포털의 아이콘 스프라이트가 없다). */
const AXIS_ICON: Record<RoadmapAxis, ReactNode> = {
  IAP: <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M16 3v4M8 3v4M3 10h18" /></>,
  CORE: <><rect x="3" y="3" width="7" height="7" rx="1" /><rect x="14" y="3" width="7" height="7" rx="1" /><rect x="3" y="14" width="7" height="7" rx="1" /><rect x="14" y="14" width="7" height="7" rx="1" /></>,
  GROWTH: <><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="5" /><circle cx="12" cy="12" r="1" /></>,
}

interface RoadmapAxisBoardProps {
  axes: RoadmapAxisPlan[]
  /** 축별로 '상담사 수정' 배지를 붙일지 — 편집 흔적 표시용 */
  origin?: Record<string, 'base' | 'override'>
  /** 칸 클릭 (없으면 정적). 개설 자동 편입(AUTO_PROGRAM) 칸은 클릭 대상이 아니다 — 정본이 프로그램 쪽이다. */
  onCellClick?: (cell: RoadmapCell, axis: RoadmapAxisPlan) => void
  /** 축 카드 맨 아래에 붙일 조작 영역 (편집 화면 전용). 없으면 읽기 전용 그대로. */
  axisFooter?: (axis: RoadmapAxisPlan) => ReactNode
  /**
   * 고른 칸 id 들. 주면 '고르기 모드'가 된다 — 고른 칸에 표시가 붙고,
   * 프로그램 편입 칸도 고를 수 있다. 고르는 건 편집이 아니라 가리키는 것이라
   * "정본이 프로그램 쪽" 이라는 편집기의 제약이 여기엔 걸리지 않는다.
   */
  selectedIds?: ReadonlySet<string>
  /** 편입 배지(필수·추천)를 붙일지. 기본은 붙인다 — 이행률 분모를 좌우하는 값이라(PROCESS.md §6-4). */
  showEntry?: boolean
  /** 0034: 비교과 연결 칸의 상세 경로(학생 포털 /program/:id). 없으면 링크를 붙이지 않는다. */
  programLink?: (programId: string) => string
  /** 0034 §5-1: 성장활동 글 칸 체크(학생 본인만). 주면 그 칸에 체크박스가 붙는다 — 다른 칸은 자동 완료다. */
  onCheck?: (cell: RoadmapCell) => void
  /** 체크 저장 중 — 체크박스를 잠근다 */
  checkBusy?: boolean
  /** 학생 로드맵 진행 현황(/v2/roadmap/status) 읽기 모드 — 글자를 키우고, 잘린 제목·근거를 칸에서 펼치고,
   *  수강 중 강의 칸에 테두리를 그린다(2026-12-23). 칸 자체가 버튼인 화면(onCellClick)에서는 펼치기를 붙이지 않는다. */
  readable?: boolean
}

/** 축별 칸 목록이 MAX_ROWS 를 넘으면 MAX_ROWS 칸 높이까지만 보이고 세로 스크롤한다.
 *  칸 높이가 제각각이라 실제 5번째 칸 아래 끝을 재서 높이를 정한다. 라운지 3열도 같이 쓴다. */
const MAX_ROWS = 5
export function useAxisRowCap<T extends HTMLElement>(count: number) {
  const ref = useRef<T>(null)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const apply = () => {
      const rows = el.children
      // 칸이 펼쳐져 높아지면(상세 근거 펼치기) 다시 잰다 — 목록 상자는 max-height 에 묶여 크기가 안 바뀐다.
      for (const row of Array.from(rows)) observer.observe(row)
      if (count <= MAX_ROWS || rows.length <= MAX_ROWS) { el.style.maxHeight = ''; el.classList.remove('is-row-capped'); return }
      const top = rows[0].getBoundingClientRect().top
      const bottom = rows[MAX_ROWS - 1].getBoundingClientRect().bottom
      if (bottom - top <= 0) return // 숨은 탭 안 — 보일 때 다시 잰다
      el.style.maxHeight = `${Math.ceil(bottom - top)}px`
      el.classList.add('is-row-capped')
    }
    const observer = new ResizeObserver(apply)
    apply()
    observer.observe(el)
    return () => observer.disconnect()
  }, [count])
  return ref
}

/** 축 하나의 칸 목록 — 5칸 넘으면 스크롤. 라운지처럼 자체 마크업을 쓰는 화면도 className 만 바꿔 쓴다. */
export function AxisCells({ count, className = 'rab-cells', children }: { count: number; className?: string; children: ReactNode }) {
  const ref = useAxisRowCap<HTMLDivElement>(count)
  return <div ref={ref} className={className}>{children}</div>
}

export default function RoadmapAxisBoard({
  axes, origin, onCellClick, axisFooter, selectedIds, showEntry = true, programLink, onCheck, checkBusy = false,
  readable = false,
}: RoadmapAxisBoardProps) {
  const selecting = Boolean(selectedIds)
  if (axes.length === 0) {
    return <p className="rab-empty">아직 로드맵이 생성되지 않았습니다. 상담을 완료하면 3축 로드맵이 만들어집니다.</p>
  }

  return (
    <div className={readable ? 'rab is-readable' : 'rab'}>
      {axes.map(axis => {
        const meta = ROADMAP_AXIS_MAP[axis.axis]
        const prog = axisProgress(axis)
        return (
          <section key={axis.axis} className={`rab-axis is-${axis.axis}`}>
            <header className="rab-axis-head">
              <span className="rab-axis-mark" aria-hidden="true">
                <svg viewBox="0 0 24 24">{AXIS_ICON[axis.axis]}</svg>
              </span>
              <div className="rab-axis-copy">
                <b>{meta.label}</b>
                <span>{meta.desc}</span>
              </div>
              <span className="rab-axis-count">{prog.done}/{prog.total}</span>
            </header>

            {origin?.[axis.axis] === 'override' && <span className="rab-badge-edit">상담사 수정</span>}
            {axis.headline && <p className="rab-axis-headline">{axis.headline}</p>}

            <AxisCells count={axis.cells.length}>
              {axis.cells.map(cell => (
                <RoadmapCellRow
                  key={cell.id}
                  cell={cell}
                  showEntry={showEntry}
                  selected={selecting ? selectedIds!.has(cell.id) : undefined}
                  // 0034: 잠금은 개설 자동 편입(AUTO) 칸만 — 생성·선택으로 들어간 BASE 비교과 칸은 편집기에서 누를 수 있다.
                  onClick={onCellClick && (selecting || cell.origin !== 'AUTO_PROGRAM') ? () => onCellClick(cell, axis) : undefined}
                  programLink={programLink}
                  // 체크는 성장활동 기본 글 칸만 — 연결 칸은 수료·이수 결과로 닫힌다(Q12).
                  onCheck={onCheck && axis.axis === 'GROWTH' && cell.origin !== 'AUTO_PROGRAM' && !cell.link
                    ? () => onCheck(cell) : undefined}
                  checkBusy={checkBusy}
                  expandable={readable && !onCellClick}
                />
              ))}
              {/* IAP 는 조건에 맞는 비교과가 없으면 0칸이다 — 글로 채우지 않는다(Q2) */}
              {axis.axis === 'IAP' && axis.cells.length === 0 && (
                <p className="rab-cells-empty">지금 신청할 수 있는 비교과가 없습니다.</p>
              )}
            </AxisCells>

            {axisFooter && <div className="rab-axis-foot">{axisFooter(axis)}</div>}
          </section>
        )
      })}
    </div>
  )
}

const LINK_KIND_LABEL = { PROGRAM: '비교과', COURSE: '강의', ECO_PROGRAM: '이뤄드림' } as const
const COURSE_STATE_LABEL = { ENROLLED: '수강 중', OPEN: '개설', PLANNED: '개설 예정' } as const

/** 스냅샷 날짜(YYYY-MM-DD 또는 ISO) → MM.DD. 형식 밖이면 빈 문자열. */
function shortDate(value: unknown): string {
  const text = typeof value === 'string' ? value : ''
  return /^\d{4}-\d{2}-\d{2}/.test(text) ? text.slice(5, 10).replace('-', '.') : ''
}

function period(start: unknown, end: unknown): string {
  const [from, to] = [shortDate(start), shortDate(end)]
  return from || to ? `신청 ${from || '?'}~${to || '?'}` : ''
}

/** 오늘(브라우저 현지 날짜) YYYY-MM-DD — 비교과 「예정」(신청 시작 전) 표시용. 판정은 서버가 한다. */
function today(): string {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
}

/** 연결 칸·출처의 한 줄 정보. interactive=false(칸 자체가 버튼)면 링크를 넣지 않는다 — 버튼 안 링크는 HTML 위반이다. */
function CellMeta({ cell, interactive, programLink }: {
  cell: RoadmapCell; interactive: boolean; programLink?: (programId: string) => string
}) {
  // 편집 패널의 저장 전 초안 칸은 link 만 있고 snapshot·courseState 등 서버 필드가 빠질 수 있다 — 있는 것만 그린다.
  const link = cell.link && cell.link.kind in LINK_KIND_LABEL ? cell.link : null
  const sources = interactive ? cell.sources ?? [] : []
  if (!link && sources.length === 0) return null
  const snap = (link?.snapshot ?? {}) as Record<string, unknown>
  const parts: ReactNode[] = []
  if (link?.kind === 'PROGRAM') {
    if (typeof snap.applyStart === 'string' && snap.applyStart.slice(0, 10) > today()) {
      parts.push(<span key="up" className="rab-meta-flag">예정</span>)
    }
    const text = period(snap.applyStart, snap.applyEnd)
    if (text) parts.push(<span key="p">{text}</span>)
    if (interactive && programLink && link.programId) {
      parts.push(<Link key="go" className="rab-meta-link" to={programLink(link.programId)}>상세 보기</Link>)
    }
  } else if (link?.kind === 'COURSE') {
    if (link.courseState && link.courseState in COURSE_STATE_LABEL) {
      parts.push(<span key="s" className={link.courseState === 'ENROLLED' ? 'rab-meta-flag' : undefined}>
        {COURSE_STATE_LABEL[link.courseState]}</span>)
    }
    if (typeof link.term === 'string' && link.term) parts.push(<span key="t">{link.term.replace('-', '년 ')}학기</span>)
    if (typeof snap.comdivLabel === 'string' && snap.comdivLabel) parts.push(<span key="c">{snap.comdivLabel}</span>)
  } else if (link?.kind === 'ECO_PROGRAM') {
    const text = period(snap.signinStart, snap.signinEnd)
    if (text) parts.push(<span key="p">{text}</span>)
    if (interactive && link.url) {
      parts.push(<a key="go" className="rab-meta-link" href={link.url} target="_blank" rel="noopener noreferrer">신청하기</a>)
    }
  }
  return (
    <span className="rab-cell-meta">
      {link && <span className="rab-kind">{LINK_KIND_LABEL[link.kind]}</span>}
      {parts}
      {sources.map((source, index) => (
        <a key={source.url} className="rab-meta-link" href={source.url} target="_blank" rel="noopener noreferrer"
           title={source.title}>출처 {index + 1}</a>
      ))}
    </span>
  )
}

/** 제목·근거가 한 줄 말줄임으로 잘렸는지 — 잘린 칸에만 「펼치기」를 붙인다. 폭이 바뀌면(창 크기·3열↔1열) 다시 잰다. */
function useClipped(enabled: boolean, open: boolean) {
  const ref = useRef<HTMLSpanElement>(null)
  const [clipped, setClipped] = useState(false)
  useLayoutEffect(() => {
    const el = ref.current
    if (!enabled || open || !el) return
    const measure = () => setClipped(Array.from(el.querySelectorAll(':scope > b, :scope > small'))
      .some(node => node.scrollWidth > node.clientWidth + 1))
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    return () => observer.disconnect()
  }, [enabled, open])
  return { ref, clipped }
}

function RoadmapCellRow({
  cell, onClick, showEntry, selected, programLink, onCheck, checkBusy = false, expandable = false,
}: {
  cell: RoadmapCell; onClick?: () => void; showEntry: boolean; selected?: boolean
  programLink?: (programId: string) => string; onCheck?: () => void; checkBusy?: boolean; expandable?: boolean
}) {
  const done = cell.status === 'DONE'
  const [open, setOpen] = useState(false)
  const { ref: copyRef, clipped } = useClipped(expandable, open)
  const cls = [
    'rab-cell',
    done ? 'is-done' : '',
    onClick ? 'is-clickable' : '',
    selected ? 'is-picked' : '',
    cell.link?.kind === 'COURSE' && cell.link.courseState === 'ENROLLED' ? 'is-enrolled' : '',
    open ? 'is-open' : '',
  ].filter(Boolean).join(' ')
  // 학생 체크 칸 — 상담사가 닫은 옛 칸(MANUAL·LEGACY)은 학생이 풀 수 없다(서버도 409).
  const checkbox = onCheck && !onClick && !cell.qualificationKind
  const locked = checkBusy || (done && cell.completionSource !== 'STUDENT_CHECK')

  const body = (
    <>
      {checkbox
        ? <input type="checkbox" className="rab-cell-check" checked={done} disabled={locked}
                 onChange={onCheck} aria-label={`${cell.title} ${done ? '완료 해제' : '완료 체크'}`} />
        : <span className="rab-cell-box" aria-hidden="true" />}
      <span className="rab-cell-copy" ref={copyRef}>
        <b>{cell.title}</b>
        {cell.why && <small>{cell.why}</small>}
        {expandable && (clipped || open) && (
          <button type="button" className="rab-cell-more" aria-expanded={open} onClick={() => setOpen(v => !v)}>
            {open ? '접기' : '근거 펼쳐 보기'}
            <i className={`fa-solid fa-chevron-${open ? 'up' : 'down'}`} aria-hidden="true" />
          </button>
        )}
        {cell.qualificationKind && <a href="/v2/growth#qualification-proof-section">증빙 등록·인증 내역</a>}
        <CellMeta cell={cell} interactive={!onClick} programLink={programLink} />
      </span>
      <span className="rab-cell-side">
        {/* 편입 값은 이행률 분모를 좌우한다(PROCESS.md §6-4) — 우선순위와 달리 남긴다 */}
        {showEntry && cell.entry === 'REQUIRED' && <span className="rab-entry is-req">필수</span>}
        {showEntry && cell.entry === 'RECOMMEND' && <span className="rab-entry">추천</span>}
        <span className={`rab-cell-status${done ? '' : ' is-planned'}`}>{done ? '완료' : '예정'}</span>
      </span>
    </>
  )

  return onClick
    ? (
      <button
        type="button"
        className={cls}
        onClick={onClick}
        // 고르기 모드에서는 누름 상태를 읽어 줘야 한다 — 테두리 색만으로는 안 읽힌다.
        aria-pressed={selected}
        title={cell.why}
      >
        {body}
      </button>
    )
    : <div className={cls} title={cell.why}>{body}</div>
}
