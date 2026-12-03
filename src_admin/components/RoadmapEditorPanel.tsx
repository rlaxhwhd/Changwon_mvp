import { LuArrowRightLeft, LuCheck, LuChevronDown, LuFrown, LuHistory, LuInfo, LuLock, LuPencilRuler, LuPlus, LuRotateCcw, LuTrash2 } from 'react-icons/lu'
import { useEffect, useMemo, useState } from 'react'
import { getActiveCounselor } from '../data/counselors'
import { STUDENTS } from '../../src_v2/data/students'
import { ROADMAP_AXES, axisLabel, planProgress } from '../../src_v2/data/schema/roadmap'
import type { RoadmapAxis, RoadmapAxisPlan, RoadmapCellLink } from '../../src_v2/data/schema/roadmap'
import { getMergedRoadmap, saveRoadmapOverride, resetRoadmapOverride } from '../data/roadmapOverrides'
import type { DraftCell } from '../data/roadmapOverrides'
import { getStudentRoadmap } from '../data/roadmap'
import { useRoadmap } from '../../shared/useRoadmapStore'
import { loadRoadmapEventPlan } from '../../shared/roadmapStore'
import type { RoadmapCandidate, RoadmapCandidateKind, RoadmapEventPlan } from '../../shared/roadmapStore'
import RoadmapCandidatePicker from '../../shared/RoadmapCandidatePicker'
import type { RoadmapHistoryEntry } from '../data/schema/roadmapEdit'
import { useAsyncAction } from '../../shared/useAsyncAction'
import RoadmapAxisBoard from '../../src_v2/components/RoadmapAxisBoard'
import AdminModal from './AdminModal'
import EmptyState from './EmptyState'

// ─────────────────────────────────────────────────────────────────────────
// 로드맵 편집 본문 — 편집 페이지(/roadmap/:studentId)와 학생 상세의 로드맵 탭이
// 같이 쓴다. 페이지 껍데기(헤더·링크)만 밖에 두고 편집 기능 전체가 여기 있다.
//
// 상담 중에는 학생 상세를 열어 둔 채로 고쳐야 하므로 편집이 페이지 전용일 수 없다.
// 그렇다고 편집 로직을 두 벌로 복사하면 draft·diff·override 저장이 갈라진다
// (CLAUDE.md 규칙 12) — 그래서 화면이 아니라 이 본문을 공유한다.
//
// 보이는 로드맵은 학생 화면과 같은 공용 컴포넌트(RoadmapAxisBoard)다.
// 편집용 폼을 따로 그리지 않는다: 보드의 칸을 눌러 고치고, 축 아래 버튼으로 칸을 더한다.
// 화면에 보이는 것이 곧 저장될 결과다(별도 미리보기 없음).
// ★ 우선순위(P0/P1)·중요도는 다루지 않는다. 폐기된 단·중·장기 3분할도 여기 없다.
// ─────────────────────────────────────────────────────────────────────────

const HISTORY_ACTION_LABEL: Record<string, string> = {
  EDIT: '수정', CONFIRM: '확정', REVIEW: '검토 요청', REOPEN: '다시 편집',
  RESTORE_EDIT: '수정 되돌리기', UNDO_GENERATION: '생성 취소',
}

/** 당시 로드맵을 어디서 찾았는지 — 상태만 바꾼 사건은 칸 내용을 따로 저장하지 않는다. */
const HISTORY_SOURCE_NOTE: Record<RoadmapEventPlan['source'], string> = {
  EVENT: '이 변경 직후의 로드맵입니다.',
  PREVIOUS_EDIT: '이 시점 직전 수정본입니다. 이 변경은 칸 내용을 바꾸지 않았습니다.',
  NEXT_EDIT: '다음 수정 직전의 로드맵입니다. 이 변경은 칸 내용을 바꾸지 않았습니다.',
  SNAPSHOT: '이 세대를 재생성할 때 보관한 로드맵입니다.',
  CURRENT: '이후 칸 수정이 없어 지금 로드맵과 같습니다.',
}

/** 변경 이력 한 줄 — 누르면 그 순간의 로드맵(읽기 전용 보드)을 아래로 펼친다. 한 번 받은 결과는 다시 쓴다. */
function HistoryItem({ studentId, entry }: { studentId: string; entry: RoadmapHistoryEntry }) {
  const [open, setOpen] = useState(false)
  const [plan, setPlan] = useState<RoadmapEventPlan | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const toggle = () => {
    const next = !open
    setOpen(next)
    if (!next || plan || loading) return
    setLoading(true); setError('')
    loadRoadmapEventPlan(studentId, entry.eventId)
      .then(setPlan)
      .catch(e => setError(e instanceof Error ? e.message : '당시 로드맵을 불러오지 못했습니다.'))
      .finally(() => setLoading(false))
  }
  const axes = plan
    ? ROADMAP_AXES.map(meta => plan.axes.find(a => a.axis === meta.code)).filter((a): a is RoadmapAxisPlan => !!a)
    : []
  const label = HISTORY_ACTION_LABEL[entry.action] ?? entry.action
  return (
    <li className={`admin-rm-history-item${open ? ' is-open' : ''}`}>
      <button type="button" className="admin-rm-history-row" aria-expanded={open} onClick={toggle}>
        <span className="admin-rm-history-ver">v{entry.version}</span>
        <div className="admin-rm-history-body">
          <strong>{entry.note || label}</strong>
          <small>{label} · {new Date(entry.at).toLocaleString('ko-KR')} · {entry.by}</small>
        </div>
        <LuChevronDown className="admin-rm-history-chevron" aria-hidden="true" />
      </button>
      {open && (
        <div className="admin-rm-history-plan">
          {loading && <p role="status" className="admin-field-hint">당시 로드맵을 불러오는 중…</p>}
          {error && <p role="alert" className="admin-form-hint-warn">{error}</p>}
          {plan && <>
            <p className="admin-field-hint">{HISTORY_SOURCE_NOTE[plan.source]}</p>
            {axes.length > 0
              ? <RoadmapAxisBoard axes={axes} />
              : <p className="admin-detail-note">이 시점에는 로드맵 칸이 없습니다.</p>}
          </>}
        </div>
      )}
    </li>
  )
}

let cellSeq = 0
/** 새 성장활동 글 칸 기본값 — 우선순위·중요도는 화면에서 다루지 않는다(스키마 기본값만 채운다) */
function blankCell(axis: RoadmapAxis): DraftCell {
  return { id: `${axis.toLowerCase()}-new-${(cellSeq += 1)}`, title: '', priority: 'P1', importance: 'IMPORTANT', why: '', status: 'TODO' }
}

/** 선택 창에서 고른 후보 → 보드에 보일 초안 칸. 저장 때는 키(pick)만 보내고 서버가 원천에서 칸을 만든다. */
function pickedLink(candidate: RoadmapCandidate): RoadmapCellLink {
  const meta = candidate.meta
  return {
    kind: candidate.kind, url: typeof meta.url === 'string' ? meta.url : null, snapshot: meta,
    ...(candidate.kind === 'PROGRAM' ? { programId: candidate.ref } : {}),
    ...(candidate.kind === 'COURSE' ? { curiNum: candidate.ref, term: candidate.term, courseState: candidate.courseState } : {}),
    ...(candidate.kind === 'ECO_PROGRAM'
      ? { ecoProgramId: Number(meta.programId), ecoTopicId: Number(meta.topicId) } : {}),
  }
}

/** 축마다 고를 수 있는 후보 종류(0034 §3-4) — 성장활동은 글 칸이라 후보가 없다. */
const AXIS_KINDS: Partial<Record<RoadmapAxis, RoadmapCandidateKind[]>> = {
  IAP: ['PROGRAM'], CORE: ['COURSE', 'ECO_PROGRAM'],
}

/** 축별 기본 칸 최대 수 — 서버 AXIS_LIMITS 와 같다. 버튼을 미리 막는 안내용이고 최종 판정은 서버(422)다. */
const AXIS_MAX: Record<RoadmapAxis, number> = { IAP: 5, CORE: 8, GROWTH: 5 }

/** 선택 창이 열린 이유 — 축에 새 칸을 넣거나, 기존 칸을 다른 후보로 바꾸거나. */
type PickerTarget = { axis: RoadmapAxis; replaceId?: string }

/** 칸이 가리키는 실물 키 — 초안에서 같은 후보를 두 번 고르지 않게 한다. */
function linkKey(cell: DraftCell): string | null {
  if (cell.pick) return `${cell.pick.kind}:${cell.pick.ref}`
  const link = cell.link
  if (!link) return null
  if (link.kind === 'PROGRAM') return `PROGRAM:${link.programId}`
  if (link.kind === 'COURSE') return `COURSE:${link.curiNum}`
  return `ECO_PROGRAM:${link.ecoProgramId}:${link.ecoTopicId}`
}

type Draft = Partial<Record<RoadmapAxis, RoadmapAxisPlan>>

/** 편집 대상 축을 깊은 복사해 draft 로 만든다. 프로그램 편입(AUTO) 칸은 비교과가 정본이라 빼고 따로 그린다. */
function cloneAxes(src: RoadmapAxisPlan[]): Draft {
  const out: Draft = {}
  for (const a of src) out[a.axis] = { ...a, cells: a.cells.filter(c => c.origin !== 'AUTO_PROGRAM').map(c => ({ ...c })) }
  return out
}

/** draft 를 base 원본과 비교해 변경된 축만 override 로 추출 */
function diffOverride(draft: Draft, base: Draft): Draft {
  const out: Draft = {}
  for (const meta of ROADMAP_AXES) {
    const d = draft[meta.code]
    if (!d) continue
    if (JSON.stringify(d) !== JSON.stringify(base[meta.code])) out[meta.code] = d
  }
  return out
}

/** 편집 중인 칸의 좌표 */
type CellRef = { axis: RoadmapAxis; id: string }

export interface RoadmapEditorPanelProps {
  studentId: string
  /**
   * 목표 직무·이행률 요약 카드를 그릴지. 편집 페이지는 그린다.
   * 학생 상세는 「목표 달성 계획」 카드가 이미 같은 값을 보여주므로 끈다.
   */
  showGoalSummary?: boolean
  /** 저장·초기화 후 처리. 기본은 페이지 새로고침(편집 페이지 기존 동작). */
  onSaved?: () => void
}

export default function RoadmapEditorPanel({ studentId, showGoalSummary = true, onSaved }: RoadmapEditorPanelProps) {
  const counselor = getActiveCounselor()

  const student = STUDENTS.find(s => s.id === studentId)
  // base 원본(override 미반영) — diff 비교 기준.
  // ⚠ 생성된 로드맵(dc_roadmap)이 base 인 학생도 있으므로 시드가 아니라 병합 로더에서 받는다.
  // 서버가 정본이다 — 저장 뒤 스토어가 다시 읽어 발행하면 그때 갱신된다.
  const revision = useRoadmap(studentId)
  const merged = useMemo(() => getMergedRoadmap(studentId), [studentId, revision])
  const composed = useMemo(() => getStudentRoadmap(studentId), [studentId, revision])
  // 프로그램에서 붙은 IAP 칸 — 읽기 전용(결정 1-a). 정본은 프로그램 쪽이라 override 에 넣지 않는다.
  // 0035: 선택으로 넣은 비교과(BASE)도 programId 를 가지므로 편입(AUTO) 여부로 가른다.
  const lockedCells = composed?.axes.find(axis => axis.axis === 'IAP')
    ?.cells.filter(cell => cell.origin === 'AUTO_PROGRAM') ?? []

  // draft 초기값 = 병합 결과(base ⊕ 기존 override) 깊은 복사
  const [draft, setDraft] = useState<Draft>(() => cloneAxes(getMergedRoadmap(studentId)?.axes ?? []))
  // 서버에서 계획을 처음 받아온 순간에도 편집 초안이 비어 있으면 안 된다.
  useEffect(() => { setDraft(cloneAxes(getMergedRoadmap(studentId)?.axes ?? [])) }, [studentId, revision])
  const [note, setNote] = useState('')
  const [saved, setSaved] = useState(false)
  const { run, saving, error } = useAsyncAction()
  const [editing, setEditing] = useState<CellRef | null>(null)
  const [editingAxis, setEditingAxis] = useState<RoadmapAxis | null>(null)
  const [picker, setPicker] = useState<PickerTarget | null>(null)

  if (!student || !merged) {
    return <EmptyState icon={LuFrown} message="해당 학생의 로드맵을 찾을 수 없습니다." />
  }

  // 시드 로드맵이 없는 학생(생성분이 base)은 override 비교 기준도 생성분이다.
  const baseAxes = cloneAxes(student.roadmapAxes ?? merged.axes)
  const overrideDiff = diffOverride(draft, baseAxes)
  const dirty = Object.keys(overrideDiff).length > 0
  const done = onSaved ?? (() => window.location.reload())

  // ── draft 변경 헬퍼 ──────────────────────────────────────────────────────
  const updateAxis = (axis: RoadmapAxis, patch: Partial<RoadmapAxisPlan>) =>
    setDraft(prev => {
      const cur = prev[axis]
      if (!cur) return prev
      return { ...prev, [axis]: { ...cur, ...patch } }
    })

  const updateCell = (axis: RoadmapAxis, id: string, patch: Partial<DraftCell>) =>
    setDraft(prev => {
      const cur = prev[axis]
      if (!cur) return prev
      return { ...prev, [axis]: { ...cur, cells: cur.cells.map(c => (c.id === id ? { ...c, ...patch } : c)) } }
    })

  // 성장활동 = 글 칸, IAP·핵심역량 = 선택 창에서 고른 후보만(0035 Q11).
  const addCell = (axis: RoadmapAxis) => {
    if (AXIS_KINDS[axis]) { setPicker({ axis }); return }
    const cell = blankCell(axis)
    setDraft(prev => {
      const cur = prev[axis]
      if (!cur) return prev
      return { ...prev, [axis]: { ...cur, cells: [...cur.cells, cell] } }
    })
    setEditing({ axis, id: cell.id })
  }

  /** 고른 후보를 초안에 넣는다. 제목은 후보 제목을 보여 주기만 하고, 저장 때 서버가 원천에서 다시 만든다. */
  const applyPick = (candidate: RoadmapCandidate) => {
    if (!picker) return
    const patch: Partial<DraftCell> = {
      title: candidate.title, why: '', pick: { kind: candidate.kind, ref: candidate.ref }, link: pickedLink(candidate),
    }
    if (picker.replaceId) {
      updateCell(picker.axis, picker.replaceId, patch)
    } else {
      const cell = { ...blankCell(picker.axis), ...patch }
      setDraft(prev => {
        const cur = prev[picker.axis]
        if (!cur) return prev
        return { ...prev, [picker.axis]: { ...cur, cells: [...cur.cells, cell] } }
      })
    }
    setPicker(null)
  }

  const removeCell = (axis: RoadmapAxis, id: string) =>
    setDraft(prev => {
      const cur = prev[axis]
      if (!cur) return prev
      return { ...prev, [axis]: { ...cur, cells: cur.cells.filter(c => c.id !== id) } }
    })

  // ── 확정 저장 ────────────────────────────────────────────────────────────
  const handleConfirm = () => {
    const changed = Object.keys(overrideDiff) as RoadmapAxis[]
    const autoNote =
      note.trim() ||
      changed.map(a => `${axisLabel(a)} ${overrideDiff[a]?.cells.length ?? 0}칸`).join(' · ') ||
      '로드맵 수정'
    run(async () => {
      await saveRoadmapOverride(student.id, overrideDiff, counselor.id, autoNote)
      setSaved(true)
      window.setTimeout(done, 600)
    })
  }

  const handleReset = () => {
    if (!window.confirm('상담사 수정분을 모두 삭제하고 학생 원본 로드맵으로 되돌립니다. 계속할까요?')) return
    run(async () => {
      await resetRoadmapOverride(student.id)
      done()
    })
  }

  const invalidItems = (Object.values(draft) as RoadmapAxisPlan[]).some(d =>
    d.cells.some(c => c.title.trim() === ''),
  )

  // 보드에 넘길 축 목록 — draft(편집 대상) + 프로그램 편입 칸(읽기 전용)을 합쳐 그린다.
  // 프로그램 칸을 빼고 그리면 상담사가 보는 로드맵과 학생이 보는 로드맵이 달라진다.
  // 보드는 programId 가 있는 칸을 누를 수 없게 한다(편입 칸 보호). 선택으로 넣은 비교과(BASE) 칸은
  // 교체·삭제할 수 있어야 하므로 보드에 넘기는 사본에서만 programId 를 뺀다 — 초안·저장 값은 그대로다.
  const boardAxes: RoadmapAxisPlan[] = ROADMAP_AXES
    .map(meta => draft[meta.code])
    .filter((a): a is RoadmapAxisPlan => !!a)
    .map(a => ({ ...a, cells: a.cells.map(c => (c.programId ? { ...c, programId: undefined } : c)) }))
    .map(a => (a.axis === 'IAP' && lockedCells.length > 0
      ? { ...a, cells: [...a.cells, ...lockedCells] }
      : a))

  const progress = planProgress(boardAxes)
  const editingCell = editing
    ? (draft[editing.axis]?.cells as DraftCell[] | undefined)?.find(c => c.id === editing.id) : undefined
  const editingPlan = editingAxis ? draft[editingAxis] : undefined
  const editingKinds = editing ? AXIS_KINDS[editing.axis] : undefined
  // 초안에 이미 있는 실물(저장 전에 고른 것 포함) — 선택 창에서 다시 보이지 않게 한다.
  const draftRefs = new Set((Object.values(draft) as RoadmapAxisPlan[])
    .flatMap(a => (a.cells as DraftCell[]).map(linkKey))
    .filter((key): key is string => !!key))

  return (
    <>
      <div className="admin-editor-hint">
        <LuInfo />
        칸을 누르면 내용을 고칩니다. 학생 원본 로드맵(JSON)은 변경되지 않고, 확정하면 수정분만
        override 로 저장되어 학생 화면에 병합·반영됩니다.
      </div>

      {/* 목표 직무·이행률 — 3축은 이 목표를 향한다. 이행률은 보드에 그려진 칸에서 파생. */}
      {showGoalSummary && (
        <section className="admin-card admin-rme-goal">
          <div>
            <span className="admin-record-label">목표 직무</span>
            <strong>{student.targetRole}</strong>
            <small>희망 기업 · {composed?.targetCompany || student.targetCompany?.name || '미입력'}</small>
          </div>
          <div className="admin-rme-meter">
            <span className="admin-record-label">이행률</span>
            <span className="admin-progress-track">
              <span className="admin-progress-fill" style={{ width: `${progress.pct}%` }} />
            </span>
            <em>{progress.pct}% · {progress.done}/{progress.total}칸</em>
          </div>
        </section>
      )}

      {/* 편집 대상 = 학생 화면과 같은 공용 보드. 여기 보이는 것이 저장될 결과다. */}
      <RoadmapAxisBoard
        axes={boardAxes}
        origin={merged.origin}
        onCellClick={(cell, axis) => setEditing({ axis: axis.axis, id: cell.id })}
        axisFooter={axis => {
          const baseCount = draft[axis.axis]?.cells.length ?? 0
          const full = baseCount >= AXIS_MAX[axis.axis]
          return (
          <>
            <button type="button" className="admin-btn admin-btn-ghost sm" disabled={full}
                    title={full ? `${axisLabel(axis.axis)}은 최대 ${AXIS_MAX[axis.axis]}칸입니다` : undefined}
                    onClick={() => addCell(axis.axis)}>
              <LuPlus /> {AXIS_KINDS[axis.axis] ? '후보에서 추가' : '칸 추가'}
            </button>
            <button type="button" className="admin-btn admin-btn-ghost sm" onClick={() => setEditingAxis(axis.axis)}>
              <LuPencilRuler /> 축 문구
            </button>
            {axis.axis === 'IAP' && lockedCells.length > 0 && (
              <span className="admin-field-hint">
                <LuLock /> 프로그램 편입 {lockedCells.length}칸은 비교과에서 관리합니다
              </span>
            )}
          </>
          )
        }}
      />

      {/* 확정 */}
      <section className="admin-card">
        <label className="admin-field admin-editor-note">
          <span>변경 메모 (선택)</span>
          <input
            type="text"
            value={note}
            onChange={e => setNote(e.target.value)}
            placeholder="예: 학생 요청 반영 — 내 성장 활동 어학 목표 상향"
          />
        </label>

        {invalidItems && dirty && (
          <p className="admin-form-hint admin-form-hint-warn">
            제목이 비어 있는 칸이 있습니다. 저장 전 모두 입력하세요.
          </p>
        )}
        {!dirty && <p className="admin-detail-note">변경 사항이 없습니다.</p>}
        {error && <p role="alert" className="admin-form-hint-warn">{error}</p>}

        <div className="admin-form-actions">
          {merged.meta && (
            <button className="admin-btn admin-btn-danger-ghost" onClick={handleReset} disabled={saving}>
              <LuRotateCcw /> 원본으로 초기화
            </button>
          )}
          <button
            className="admin-btn admin-btn-primary"
            disabled={!dirty || invalidItems || saved || saving}
            onClick={handleConfirm}
          >
            <LuCheck /> {saved ? '확정 저장됨' : saving ? '저장 중…' : `확정 (v${(merged.meta?.version ?? 0) + 1})`}
          </button>
        </div>
      </section>

      {/* 변경 이력 */}
      {merged.meta && merged.meta.history.length > 0 && (
        <section className="admin-card">
          <div className="admin-card-head"><h2><LuHistory /> 변경 이력</h2></div>
          {/* 이력을 누르면 그 순간의 로드맵을 아래로 펼친다(2026-12-01 사용자 지시). 세대 번호는 겹치므로 key 는 사건 id. */}
          <ul className="admin-rm-history-list">
            {[...merged.meta.history].reverse().map(h => (
              <HistoryItem key={h.eventId} studentId={studentId} entry={h} />
            ))}
          </ul>
        </section>
      )}

      {editing && editingCell && (
        <AdminModal title={`${axisLabel(editing.axis)} — 칸 편집`} size="md" onClose={() => setEditing(null)}>
          <label className="admin-field">
            <span>칸 제목</span>
            <input
              type="text"
              autoFocus
              className={editingCell.title.trim() === '' ? 'invalid' : undefined}
              value={editingCell.title}
              disabled={!!editingCell.link}
              onChange={e => updateCell(editing.axis, editing.id, { title: e.target.value })}
              placeholder="예: 정보처리기사 필기 합격"
            />
          </label>
          <label className="admin-field">
            <span>이 칸이 필요한 이유</span>
            <textarea
              rows={3}
              value={editingCell.why}
              onChange={e => updateCell(editing.axis, editing.id, { why: e.target.value })}
              placeholder="학생 화면 칸 아래에 그대로 보입니다"
            />
          </label>
          {/* 완료는 연결 칸 = 수료·이수 자동, 성장활동 = 학생 본인 체크다(0034 Q12) — 여기서 바꾸지 않는다. */}
          <p className="admin-field-hint">
            {editingCell.link
              ? '제목은 비교과·강의·이뤄드림 원천 값입니다. 완료는 수료·이수 기록으로 자동 반영됩니다.'
              : editing.axis === 'GROWTH' ? '완료는 학생이 직접 체크합니다.' : '이 칸은 후보에 연결되지 않은 옛 글 칸입니다.'}
          </p>
          <div className="admin-form-actions">
            <button
              type="button"
              className="admin-btn admin-btn-danger-ghost"
              onClick={() => { removeCell(editing.axis, editing.id); setEditing(null) }}
            >
              <LuTrash2 /> 칸 삭제
            </button>
            {editingKinds && editingCell.status !== 'DONE' && (
              <button type="button" className="admin-btn admin-btn-ghost"
                      onClick={() => { setPicker({ axis: editing.axis, replaceId: editing.id }); setEditing(null) }}>
                <LuArrowRightLeft /> 다른 항목으로 교체
              </button>
            )}
            <button type="button" className="admin-btn admin-btn-primary" onClick={() => setEditing(null)}>
              <LuCheck /> 닫기
            </button>
          </div>
        </AdminModal>
      )}

      {editingAxis && editingPlan && (
        <AdminModal title={`${axisLabel(editingAxis)} — 축 문구`} size="md" onClose={() => setEditingAxis(null)}>
          <label className="admin-field">
            <span>헤드라인</span>
            <input
              type="text"
              autoFocus
              value={editingPlan.headline}
              onChange={e => updateAxis(editingAxis, { headline: e.target.value })}
              placeholder="이 축의 핵심 목표 한 줄 — 보드 칸 위에 보입니다"
            />
          </label>
          <div className="admin-form-actions">
            <button type="button" className="admin-btn admin-btn-primary" onClick={() => setEditingAxis(null)}>
              <LuCheck /> 닫기
            </button>
          </div>
        </AdminModal>
      )}

      {picker && AXIS_KINDS[picker.axis] && (
        <AdminModal title={`${axisLabel(picker.axis)} — ${picker.replaceId ? '교체할 항목 고르기' : '추가할 항목 고르기'}`}
                    size="lg" onClose={() => setPicker(null)}>
          <RoadmapCandidatePicker
            studentId={student.id}
            kinds={AXIS_KINDS[picker.axis]!}
            excludeRefs={draftRefs}
            pickLabel={picker.replaceId ? '이 항목으로 교체' : '추가'}
            onPick={applyPick}
          />
        </AdminModal>
      )}
    </>
  )
}
