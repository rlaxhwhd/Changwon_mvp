import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { usePageHead } from '../../components/PageCrumb'
import { getActiveStudent } from '../../data/students'
import { ROADMAP_AXIS_MAP } from '../../data/schema/roadmap'
import type { RoadmapAxis, RoadmapCell } from '../../data/schema/roadmap'
// 3축 렌더는 로드맵을 그리는 다른 화면과 같은 공용 컴포넌트다 — 여기서 다시 그리지 않는다.
import RoadmapAxisBoard from '../../components/RoadmapAxisBoard'
// 로드맵 정본은 교직원 포털의 읽기 모델이다(base ⊕ 상담사 override ⊕ 프로그램 편입분).
import { getStudentRoadmap } from '../../../src_admin/data/roadmap'
import { useRoadmap } from '../../../shared/useRoadmapStore'
// 요청은 상담사 「변경 요청함」이 읽는 그 스토어에 그대로 쌓는다 — 새 저장소를 만들지 않는다.
import { addRoadmapRequest } from '../../../src_admin/data/roadmapRequests'
// 후보 선택 창은 상담사 편집기와 같은 공용 컴포넌트다(0035) — 학생 조건에 맞는 것만 서버가 준다.
import RoadmapCandidatePicker, { CANDIDATE_KIND_LABEL, candidateMeta } from '../../../shared/RoadmapCandidatePicker'
import type { RoadmapCandidate, RoadmapCandidateKind, RoadmapRequestOp } from '../../../shared/roadmapStore'
import { useAsyncAction } from '../../../shared/useAsyncAction'
import './RoadmapRequest.css'

// ─────────────────────────────────────────────────────────────────────────
// 로드맵 수정요청 — 학생이 바꾸고 싶은 것을 상담사에게 보내는 화면.
//
// ★ 여기서 고른다고 로드맵이 바로 바뀌지 않는다. 로드맵의 정본은 상담사가 쥔다
//   (PROCESS.md — 로드맵은 상담 자리에서 만들어지고 상담사가 수정한다).
//
// 요청 종류(0035, 코드표 ROADMAP_REQUEST_OP):
//   · 바꾸기·추가·빼기 = IAP(비교과)·핵심역량(강의·이뤄드림) 칸을 실제 DB 후보에서 고른다.
//     상담사가 「승인(반영)」하면 고른 그대로 로드맵에 들어가 이행률이 잡힌다.
//   · 글 요청 = 성장활동이나 전반적인 방향. 상담사가 편집기에서 직접 고친다.
// 제출하면 dc.roadmap_request 에 '대기'로 쌓인다 → 상담사 /admin/roadmap/requests.
// ─────────────────────────────────────────────────────────────────────────

const ALL_AXIS = '전체'

/** 축마다 고를 수 있는 후보 종류 — 성장활동은 글로만 요청한다(Q13). */
const AXIS_KINDS: Partial<Record<RoadmapAxis, RoadmapCandidateKind[]>> = {
  IAP: ['PROGRAM'], CORE: ['COURSE', 'ECO_PROGRAM'],
}

const MODES: { op: RoadmapRequestOp; label: string; hint: string }[] = [
  { op: 'REPLACE', label: '바꾸기', hint: '로드맵에서 바꿀 칸을 하나 누르고, 아래에서 대신 넣을 항목을 고르세요.' },
  { op: 'ADD', label: '추가', hint: '칸을 더할 영역을 고르고, 아래에서 넣을 항목을 고르세요.' },
  { op: 'REMOVE', label: '빼기', hint: '로드맵에서 뺄 칸을 하나 누르세요.' },
  { op: 'TEXT', label: '글로 요청', hint: '성장활동이나 전반적인 방향은 글로 요청합니다. 관련 칸이 있으면 눌러 함께 보내세요.' },
]

export default function RoadmapRequest() {
  usePageHead('로드맵 수정요청', '생성된 로드맵에서 바꾸고 싶은 부분을 상담사에게 요청합니다.')
  const navigate = useNavigate()
  const student = getActiveStudent()
  const revision = useRoadmap(student.id)
  const roadmap = useMemo(() => getStudentRoadmap(student.id), [student.id, revision])

  const [mode, setMode] = useState<RoadmapRequestOp>('REPLACE')
  const [axis, setAxis] = useState<RoadmapAxis | typeof ALL_AXIS>(ALL_AXIS)
  const [addAxis, setAddAxis] = useState<RoadmapAxis>('IAP')
  // 글 요청은 여러 칸을 함께 가리킬 수 있고, 바꾸기·빼기는 칸 하나만 고른다.
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [candidate, setCandidate] = useState<RoadmapCandidate | null>(null)
  const [notice, setNotice] = useState('')
  const [title, setTitle] = useState('')
  const [reason, setReason] = useState('')
  const [done, setDone] = useState(false)
  // 실패는 사실대로 보여 준다 — 성공 화면을 먼저 띄우지 않는다.
  const { run, saving, error } = useAsyncAction()

  // 로드맵이 없으면 요청할 대상도 없다 — 빈 화면 대신 다음 단계를 준다(CLAUDE.md 13조).
  if (!roadmap) {
    return (
      <div className="rr-page">
        <div className="rr-locked">
          <i className="fa-solid fa-circle-info" />
          <h3>아직 로드맵이 생성되지 않았습니다</h3>
          <p>
            로드맵은 진단과 상담을 마친 뒤 상담 자리에서 함께 만들어집니다.<br />
            로드맵이 있어야 바꿀 부분을 고를 수 있습니다.
          </p>
          <Link to="/counsel/career">상담 신청하러 가기</Link>
        </div>
      </div>
    )
  }

  const axes = roadmap.axes
  const shown = axis === ALL_AXIS ? axes : axes.filter(a => a.axis === axis)
  const cells = axes.flatMap(a => a.cells.map(cell => ({ ...cell, axis: a.axis })))
  const pickedCells = cells.filter(c => picked.has(c.id))
  const target: (RoadmapCell & { axis: RoadmapAxis }) | undefined = mode === 'REPLACE' || mode === 'REMOVE'
    ? pickedCells[0] : undefined
  const pickerKinds = mode === 'ADD' ? AXIS_KINDS[addAxis] : mode === 'REPLACE' && target ? AXIS_KINDS[target.axis] : undefined

  const reset = (next: RoadmapRequestOp) => {
    setMode(next); setPicked(new Set()); setCandidate(null); setNotice('')
  }

  const clickCell = (cell: RoadmapCell, cellAxis: RoadmapAxis) => {
    setNotice('')
    if (mode === 'TEXT') {
      setPicked(prev => {
        const next = new Set(prev)
        if (next.has(cell.id)) next.delete(cell.id)
        else next.add(cell.id)
        return next
      })
      return
    }
    if (mode === 'ADD') return
    // 바꾸기·빼기: 프로그램 편입 칸은 비교과가 정본이고, 성장활동은 글로만 요청한다.
    if (cell.origin === 'AUTO_PROGRAM') {
      setNotice('학교가 편입한 비교과 칸은 바꾸거나 뺄 수 없습니다.')
      return
    }
    if (cellAxis === 'GROWTH') {
      setNotice('성장활동은 「글로 요청」으로 보내 주세요.')
      return
    }
    if (mode === 'REPLACE' && cell.status === 'DONE') {
      setNotice('이미 완료한 칸은 다른 항목으로 바꿀 수 없습니다.')
      return
    }
    setPicked(prev => (prev.has(cell.id) ? new Set() : new Set([cell.id])))
    setCandidate(null)
  }

  const ready = reason.trim().length > 0 && (
    mode === 'TEXT' ? title.trim().length > 0
      : mode === 'ADD' ? !!candidate
        : mode === 'REPLACE' ? !!target && !!candidate
          : !!target)
  const missing = mode === 'TEXT' ? '제목과 사유를 모두 입력해 주세요'
    : mode === 'ADD' ? '넣을 항목을 고르고 사유를 입력해 주세요'
      : mode === 'REPLACE' ? '바꿀 칸과 새 항목을 고르고 사유를 입력해 주세요'
        : '뺄 칸을 고르고 사유를 입력해 주세요'

  const submit = () => {
    if (!ready) return
    // 학번·이름·학과 스냅샷과 선택형 요청의 제목은 서버가 확인해 붙인다. 클라이언트가 신원·제목을 만들지 않는다.
    const link = candidate ? { kind: candidate.kind, ref: candidate.ref } : undefined
    const input = mode === 'TEXT'
      ? {
          op: 'TEXT' as const,
          axis: axis === ALL_AXIS ? (pickedCells.length === 1 ? pickedCells[0].axis : undefined) : axis,
          targetItemId: pickedCells.length === 1 ? pickedCells[0].id : undefined,
          title: title.trim(),
          // 여러 칸을 골랐으면 사유에 함께 남긴다 — 상담사가 어느 칸 얘기인지 알아야 편집기에서 찾는다.
          reason: pickedCells.length > 1
            ? `${reason.trim()}\n\n[대상 칸] ${pickedCells.map(c => c.title).join(' / ')}`
            : reason.trim(),
        }
      : mode === 'ADD'
        ? { op: 'ADD' as const, axis: addAxis, link, reason: reason.trim() }
        : { op: mode, targetItemId: target!.id, link: mode === 'REPLACE' ? link : undefined, reason: reason.trim() }
    run(async () => {
      await addRoadmapRequest(student.id, input)
      setDone(true)
    })
  }

  if (done) {
    return (
      <div className="rr-page">
        <div className="rr-done" role="status">
          <span className="rr-done-mark"><i className="fa-solid fa-check" /></span>
          <h3>수정 요청을 보냈습니다</h3>
          <p>
            상담사가 요청을 확인하고 승인하면 로드맵에 반영됩니다.<br />
            진행 상태는 상담 현황에서 확인할 수 있습니다.
          </p>
          <div className="rr-done-actions">
            <button type="button" className="rr-btn-ghost"
                    onClick={() => { setDone(false); setTitle(''); setReason(''); reset(mode) }}>
              다른 요청 작성
            </button>
            <button type="button" className="rr-btn-primary" onClick={() => navigate('/roadmap/status')}>
              로드맵으로 돌아가기
            </button>
          </div>
        </div>
      </div>
    )
  }

  const modeMeta = MODES.find(m => m.op === mode)!

  return (
    <div className="rr-page">
      <div className="rr-note">
        <i className="fa-solid fa-circle-info" />
        <span>
          여기서 고른 내용은 <strong>요청</strong>으로만 전달됩니다. 상담사가 승인해야 로드맵이 실제로 바뀝니다.
        </span>
      </div>

      <div className="rr-modes" role="tablist" aria-label="요청 종류">
        {MODES.map(m => (
          <button key={m.op} type="button" role="tab" aria-selected={mode === m.op}
                  className={`rr-mode${mode === m.op ? ' is-on' : ''}`} onClick={() => reset(m.op)}>
            {m.label}
          </button>
        ))}
      </div>

      <div className="rr-body">
        <main className="rr-main">
          <section className="rr-sec">
            <div className="rr-sec-head">
              <h2>{mode === 'ADD' ? '칸을 더할 영역' : mode === 'TEXT' ? '관련 칸 고르기 (선택)' : `${modeMeta.label} 칸 고르기`}</h2>
              <p>{modeMeta.hint}</p>
            </div>

            {mode === 'ADD' ? (
              <div className="rr-axis-tabs" role="tablist" aria-label="추가할 영역">
                {axes.map(a => (
                  <button key={a.axis} type="button" role="tab" aria-selected={addAxis === a.axis}
                          className={`rr-axis-tab${addAxis === a.axis ? ' is-on' : ''}`}
                          onClick={() => { setAddAxis(a.axis); setCandidate(null) }}>
                    {ROADMAP_AXIS_MAP[a.axis].label}
                  </button>
                ))}
              </div>
            ) : (
              <div className="rr-axis-tabs" role="tablist" aria-label="로드맵 축">
                {[ALL_AXIS, ...axes.map(a => a.axis)].map(key => (
                  <button
                    key={key}
                    type="button"
                    role="tab"
                    aria-selected={axis === key}
                    className={`rr-axis-tab${axis === key ? ' is-on' : ''}`}
                    onClick={() => setAxis(key as RoadmapAxis | typeof ALL_AXIS)}
                  >
                    {key === ALL_AXIS ? ALL_AXIS : ROADMAP_AXIS_MAP[key as RoadmapAxis].label}
                  </button>
                ))}
              </div>
            )}

            {notice && <p className="rr-notice" role="status">{notice}</p>}

            {/* 로드맵은 로드맵처럼 보여야 한다 — 다른 화면과 같은 공용 3축 보드를 쓴다.
                칸을 누르면 골라지고 다시 누르면 풀린다(selectedIds 를 주면 고르기 모드). */}
            {mode === 'ADD' && !AXIS_KINDS[addAxis] ? (
              <p className="rr-notice">성장활동은 후보에서 고르지 않습니다. 「글로 요청」으로 원하는 활동을 적어 보내 주세요.</p>
            ) : (
              <RoadmapAxisBoard
                axes={mode === 'ADD' ? axes.filter(a => a.axis === addAxis) : shown}
                selectedIds={picked}
                onCellClick={(cell, plan) => clickCell(cell, plan.axis)}
                showEntry={false}
              />
            )}
          </section>

          {pickerKinds && (
            <section className="rr-sec rr-picker">
              <div className="rr-sec-head">
                <h2>{mode === 'ADD' ? '넣을 항목 고르기' : '대신 넣을 항목 고르기'}</h2>
                <p>지금 학년·학적·신청 기간에 맞고 로드맵에 아직 없는 항목만 보입니다.</p>
              </div>
              <RoadmapCandidatePicker
                key={`${mode}:${mode === 'ADD' ? addAxis : target?.id}`}
                studentId={student.id}
                kinds={pickerKinds}
                pickLabel="고르기"
                onPick={setCandidate}
              />
            </section>
          )}
        </main>

        <aside className="rr-side">
          <section className="rr-sec">
            <div className="rr-sec-head"><h2>요청 내용</h2></div>

            {mode !== 'TEXT' && (
              <dl className="rr-summary">
                {mode !== 'ADD' && (
                  <div>
                    <dt>{mode === 'REMOVE' ? '뺄 칸' : '바꿀 칸'}</dt>
                    <dd>{target ? target.title : <em>로드맵에서 칸을 눌러 고르세요</em>}</dd>
                  </div>
                )}
                {mode !== 'REMOVE' && (
                  <div>
                    <dt>{mode === 'ADD' ? `넣을 항목 · ${ROADMAP_AXIS_MAP[addAxis].label}` : '새 항목'}</dt>
                    <dd>
                      {candidate ? (
                        <>
                          <span className="rr-kind">{CANDIDATE_KIND_LABEL[candidate.kind]}</span> {candidate.title}
                          <small>{candidateMeta(candidate).join(' · ')}</small>
                        </>
                      ) : <em>아래 목록에서 고르세요</em>}
                    </dd>
                  </div>
                )}
              </dl>
            )}

            {mode === 'TEXT' && (
              <label className="rr-field">
                <span>요청 제목 <em>*</em></span>
                <input
                  type="text"
                  value={title}
                  onChange={e => setTitle(e.target.value)}
                  placeholder="예: 토익 목표 점수를 올리고 싶어요"
                  maxLength={60}
                />
              </label>
            )}

            <label className="rr-field">
              <span>상세 사유 <em>*</em></span>
              <textarea
                rows={7}
                value={reason}
                onChange={e => setReason(e.target.value)}
                placeholder="왜 바꾸고 싶은지 적어 주세요. 상담사가 이 내용을 보고 판단합니다."
              />
            </label>

            {mode === 'TEXT' && (
              <div className="rr-picked">
                <span className="rr-picked-label">선택한 칸 {pickedCells.length}개</span>
                {pickedCells.length === 0
                  ? <p className="rr-picked-empty">고른 칸이 없습니다. 전반적인 요청으로 전달됩니다.</p>
                  : (
                    <ul>
                      {pickedCells.map(c => (
                        <li key={c.id}>
                          {c.title}
                          <button type="button" aria-label={`${c.title} 선택 해제`} onClick={() => clickCell(c, c.axis)}>×</button>
                        </li>
                      ))}
                    </ul>
                  )}
              </div>
            )}

            {error && <p className="rr-error" role="alert">{error}</p>}

            <div className="rr-actions">
              <Link to="/roadmap/status" className="rr-btn-ghost">취소</Link>
              <button
                type="button"
                className="rr-btn-primary"
                disabled={!ready || saving}
                title={ready ? undefined : missing}
                onClick={submit}
              >
                {saving ? '보내는 중…' : '수정 요청 보내기'}
              </button>
            </div>
          </section>
        </aside>
      </div>
    </div>
  )
}
