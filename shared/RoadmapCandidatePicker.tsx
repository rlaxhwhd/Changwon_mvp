import { useEffect, useState } from 'react'
import { queryRoadmapCandidates } from './roadmapStore'
import type { CandidateFacets, RoadmapCandidate, RoadmapCandidateKind } from './roadmapStore'
import './RoadmapCandidatePicker.css'

// ─────────────────────────────────────────────────────────────────────────
// 로드맵 칸 선택 창(0035) — 상담사 편집기와 학생 변경 요청이 같이 쓴다.
// 후보는 서버가 준다: 학생 조건에 맞고 지금 계획에 없는 것만(Q11 a). 검색·페이지도 서버가 한다.
// 고른 값은 {kind, ref} 키뿐이다 — 칸 제목·연결 값은 저장할 때 서버가 원천에서 다시 만든다.
// 두 SPA 가 같이 쓰므로 바깥 모달은 각 SPA 가 감싸고, 이 본문은 var(--x, 폴백) 토큰만 쓴다.
// ─────────────────────────────────────────────────────────────────────────

export const CANDIDATE_KIND_LABEL: Record<RoadmapCandidateKind, string> = {
  PROGRAM: '비교과', COURSE: '강의', ECO_PROGRAM: '이뤄드림',
}

const COURSE_STATE_LABEL: Record<string, string> = { ENROLLED: '수강 중', OPEN: '개설', PLANNED: '개설 예정' }
const PAGE_SIZE = 10

function day(value: unknown): string {
  if (typeof value !== 'string' || !value) return ''
  return value.slice(5, 10).replace('-', '.')
}

/** 강의 개설 대상 학년 — 서버가 [] 로 주면 전 학년. */
function gradeLabel(value: unknown): string {
  return Array.isArray(value) && value.length > 0 ? `${value.join('·')}학년 대상` : '전 학년 대상'
}

/** 후보 한 줄 보조 정보 — 학생 값(성적 등)은 서버가 보내지 않는다. */
export function candidateMeta(candidate: RoadmapCandidate): string[] {
  const meta = candidate.meta
  if (candidate.kind === 'PROGRAM') {
    const period = [day(meta.applyStart), day(meta.applyEnd)].filter(Boolean).join('~')
    return [candidate.upcoming ? '신청 예정' : '신청 가능', period && `신청 ${period}`].filter(Boolean) as string[]
  }
  if (candidate.kind === 'COURSE') {
    return [COURSE_STATE_LABEL[candidate.courseState ?? ''] ?? '', candidate.term ?? '',
      meta.collegeCode === 'LIBERAL' ? '' : String(meta.deptName ?? ''),
      String(meta.comdivLabel ?? meta.comdivCode ?? ''),
      typeof meta.credits === 'number' ? `${meta.credits}학점` : ''].filter(Boolean)
  }
  const category = [meta.category1, meta.category2].filter(Boolean).join(' · ')
  return [category, day(meta.signinEnd) && `마감 ${day(meta.signinEnd)}`].filter(Boolean) as string[]
}

export interface RoadmapCandidatePickerProps {
  studentId: string
  /** 이 축에 넣을 수 있는 종류. IAP = 비교과, 핵심역량 = 강의·이뤄드림. */
  kinds: RoadmapCandidateKind[]
  onPick: (candidate: RoadmapCandidate) => void
  /** 아직 저장하지 않은 편집 초안에서 이미 고른 후보 — 다시 보여 주지 않는다. */
  excludeRefs?: ReadonlySet<string>
  /** 선택 버튼 문구 */
  pickLabel?: string
}

export default function RoadmapCandidatePicker({ studentId, kinds, onPick, excludeRefs, pickLabel = '선택' }:
                                               RoadmapCandidatePickerProps) {
  const [kind, setKind] = useState<RoadmapCandidateKind>(kinds[0])
  const [draft, setDraft] = useState('')
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const [items, setItems] = useState<RoadmapCandidate[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [college, setCollege] = useState('')
  const [dept, setDept] = useState('')
  const [facets, setFacets] = useState<CandidateFacets | null>(null)

  useEffect(() => {
    let live = true
    setLoading(true); setError('')
    const course = kind === 'COURSE'
    queryRoadmapCandidates(studentId, { kind, q: q || undefined, page, pageSize: PAGE_SIZE,
      college: course && college ? college : undefined, dept: course && dept ? dept : undefined })
      .then(result => { if (live) { setItems(result.items); setTotal(result.totalCount); setFacets(result.facets ?? null) } })
      .catch(cause => { if (live) { setItems([]); setTotal(0); setError(cause instanceof Error ? cause.message : '후보를 불러오지 못했습니다.') } })
      .finally(() => { if (live) setLoading(false) })
    return () => { live = false }
  }, [studentId, kind, q, page, college, dept])

  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const shown = items.filter(item => !excludeRefs?.has(`${item.kind}:${item.ref}`))

  return (
    <div className="rcp">
      {kinds.length > 1 && (
        <div className="rcp-kinds" role="tablist" aria-label="후보 종류">
          {kinds.map(value => (
            <button key={value} type="button" role="tab" aria-selected={kind === value}
                    className={`rcp-kind${kind === value ? ' is-on' : ''}`}
                    onClick={() => { setKind(value); setPage(1); setCollege(''); setDept('') }}>
              {CANDIDATE_KIND_LABEL[value]}
            </button>
          ))}
        </div>
      )}
      <form className="rcp-search" role="search" onSubmit={event => { event.preventDefault(); setQ(draft.trim()); setPage(1) }}>
        <input type="search" value={draft} onChange={event => setDraft(event.target.value)}
               placeholder={`${CANDIDATE_KIND_LABEL[kind]} 이름으로 찾기`} aria-label="후보 검색" maxLength={100} />
        <button type="submit">검색</button>
      </form>
      {kind === 'COURSE' && facets && (
        <div className="rcp-filters">
          <select value={college} aria-label="단과대학"
                  onChange={event => { setCollege(event.target.value); setDept(''); setPage(1) }}>
            <option value="">단과대학 전체</option>
            {facets.colleges.map(f => <option key={f.code} value={f.code}>{f.name}</option>)}
          </select>
          <select value={dept} aria-label="학과·전공(교양은 영역)"
                  onChange={event => { setDept(event.target.value); setPage(1) }}>
            <option value="">학과·전공 전체</option>
            {facets.depts.map(f => <option key={f.code} value={f.code}>{f.name}</option>)}
          </select>
        </div>
      )}
      <p className="rcp-hint">학생 조건(학년·학적·신청 기간·이수 여부)에 맞고 로드맵에 아직 없는 항목만 보입니다.</p>
      {error && <p className="rcp-error" role="alert">{error}</p>}
      {loading ? <p className="rcp-empty" role="status">후보를 불러오는 중…</p>
        : shown.length === 0 && !error ? <p className="rcp-empty">조건에 맞는 {CANDIDATE_KIND_LABEL[kind]} 후보가 없습니다.</p>
        : (
          <ul className="rcp-list">
            {shown.map(item => (
              <li key={`${item.kind}:${item.ref}`} className="rcp-item">
                <div className="rcp-item-body">
                  <strong>
                    {item.title}
                    {item.kind === 'COURSE' && <span className="rcp-grade">{gradeLabel(item.meta.targetGrades)}</span>}
                  </strong>
                  <small>{candidateMeta(item).join(' · ')}</small>
                </div>
                <button type="button" className="rcp-pick" onClick={() => onPick(item)}>{pickLabel}</button>
              </li>
            ))}
          </ul>
        )}
      {pages > 1 && (
        <div className="rcp-pager">
          <button type="button" disabled={page <= 1 || loading} onClick={() => setPage(page - 1)}>이전</button>
          <span>{page} / {pages} · 총 {total}건</span>
          <button type="button" disabled={page >= pages || loading} onClick={() => setPage(page + 1)}>다음</button>
        </div>
      )}
    </div>
  )
}
