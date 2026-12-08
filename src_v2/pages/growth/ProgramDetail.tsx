import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import Modal from '../../components/Modal'
import ProgramApplyModal from '../../components/ProgramApplyModal'
import {
  applyToProgram, cancelMyProgramApplication, getProgramById, isProgramClosed, isProgramUpcoming, isRoundClosed, isRoundFull, isRoundUpcoming, programRounds,
} from '../../../src_admin/data/programs'
import type { ProgramRound } from '../../../src_admin/data/schema/program'
import ProgramNotice from './ProgramNotice'
import './ProgramDetail.css'
import { usePageHead } from '../../components/PageCrumb'
import { PROGRAM_EVENT, refreshProgram } from '../../../shared/programStore'
import { useStore } from '../../../shared/useRoadmapStore'
import { programParticipation } from '../../../shared/myPrograms'
import { getActiveStudent, getActiveStudentId, getStudentType } from '../../data/students'
import { typeLabel } from '../../data/careerProcess'
import ProgramParticipationActions from '../../components/ProgramParticipationActions'

export default function ProgramDetail() {
  const { id } = useParams<{ id: string }>()
  const programId = id ?? ''
  useStore(PROGRAM_EVENT)
  const program = getProgramById(programId)
  const studentId = getActiveStudentId()
  usePageHead(program?.title, '프로그램 내용과 일정을 확인하고 신청합니다.')
  // 신청 모달이 신청할 차수 — null 이면 닫혀 있다. 1회차 공고는 늘 1차다.
  const [applyRound, setApplyRound] = useState<number | null>(null)
  const applyOpen = applyRound !== null
  const setApplyOpen = (open: boolean) => setApplyRound(open ? 1 : null)
  const [applied, setApplied] = useState(false)
  const [saving, setSaving] = useState(false)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    let controller: AbortController
    const load = () => {
      controller?.abort()
      controller = new AbortController()
      const { signal } = controller
      setLoading(true); setLoadError('')
      refreshProgram(programId, signal)
        .catch((error: unknown) => {
          if (!signal.aborted) setLoadError(error instanceof Error ? error.message : '신청 상태를 불러오지 못했습니다.')
        })
        .finally(() => { if (!signal.aborted) setLoading(false) })
    }
    load()
    window.addEventListener('focus', load)
    return () => { controller.abort(); window.removeEventListener('focus', load) }
  }, [programId, studentId, revision])
  const participation = program ? programParticipation(program, studentId) : null
  // 대상 진단유형을 정한 프로그램은 그 유형의 학생만 신청한다(서버도 같은 판정으로 거부한다).
  const careTypes = program?.careTypes ?? []
  const myType = getStudentType(getActiveStudent())
  const typeBlocked = careTypes.length > 0 && (!myType || !careTypes.includes(myType))
  const [typeNoticeOpen, setTypeNoticeOpen] = useState(false)

  // 마감 판정은 데이터층이 한다 — 목록·공고가 같은 답을 낸다.
  const closed = program ? isProgramClosed(program) : true
  const upcoming = program ? isProgramUpcoming(program) : false
  // 다회차면 회차를 골라 신청한다 — 우측 버튼은 맨 아래 회차별 표로 보낸다.
  const multi = program ? programRounds(program).length > 1 : false
  const myRound = program?.applicants.find(a => a.studentId === studentId)?.round ?? null
  const roundAction = (round: ProgramRound) => {
    if (!program) return null
    if (participation) return <span className="pn-round-state">{myRound === round.round ? '신청완료' : '—'}</span>
    if (isRoundClosed(program, round)) return <span className="pn-round-state">{isRoundFull(round) ? '모집완료' : '마감'}</span>
    if (isRoundUpcoming(round)) return <span className="pn-round-state">접수예정</span>
    if (typeBlocked) return <button type="button" className="jd-apply-btn jd-apply-btn-blocked" onClick={() => setTypeNoticeOpen(true)}>신청불가</button>
    return <button type="button" className="jd-apply-btn" disabled={loading || saving} onClick={() => setApplyRound(round.round)}>신청하기</button>
  }

  // 서버에 저장된 뒤에만 완료로 표시한다. 마감·중복·정원은 서버가 판정하므로
  // 여기서 미리 성공을 알리면 저장되지 않은 신청이 완료로 보인다.
  const handleApplySubmit = (payload: {
    routeCode: string; motive: string
    consents: import('../../../shared/components/ProgramConsentForm').ProgramConsentAnswers
    answers: import('../../../shared/programContent').ApplicationAnswers
  }) => {
    if (saving) return
    setSaving(true)
    const { routeCode, motive, answers, consents } = payload
    applyToProgram(programId, { routeCode, motive, consents, answers, round: applyRound ?? 1 })
      .then(() => {
        setApplyOpen(false)
        setApplied(true)
        window.setTimeout(() => setApplied(false), 3000)
      })
      .catch((error: unknown) =>
        window.alert(error instanceof Error ? error.message : '신청하지 못했습니다.'))
      .finally(() => setSaving(false))
  }

  // 신청 취소 — 내가 신청했고 아직 선발 대기인 신청에만 보인다. 선발·탈락·취소된 신청에는 없다.
  const cancellable = !!participation && !participation.cancelledAt && participation.selection === 'PENDING'
  const handleCancel = () => {
    if (saving || !program || !window.confirm(`«${program.title}» 신청을 취소할까요?`)) return
    setSaving(true)
    cancelMyProgramApplication(programId)
      .catch((error: unknown) =>
        window.alert(error instanceof Error ? error.message : '신청을 취소하지 못했습니다.'))
      .finally(() => setSaving(false))
  }

  if (!program) return (
    <div role={loadError ? 'alert' : 'status'}>
      <p>{loadError || '프로그램을 불러오는 중…'}</p>
      {loadError && <button type="button" onClick={() => setRevision(v => v + 1)}>다시 시도</button>}
    </div>
  )

  return (
    <>
      <ProgramNotice
        programId={programId}
        backTo="/program"
        showWish
        roundAction={roundAction}
        action={program && (
          <>
            {loadError ? <div role="alert"><p>{loadError}</p><button type="button" className="jd-apply-btn" onClick={() => setRevision(v => v + 1)}>다시 시도</button></div>
              : !loading && participation ? <ProgramParticipationActions participation={participation} notice />
              : !loading && typeBlocked && !closed && !upcoming ? <button type="button" className="jd-apply-btn jd-apply-btn-blocked" onClick={() => setTypeNoticeOpen(true)}>신청불가</button>
              : <button
              type="button"
              className="jd-apply-btn"
              disabled={loading || closed || upcoming || saving}
              onClick={() => (multi
                ? document.getElementById('program-rounds')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                : setApplyOpen(true))}
            >
              {loading ? '신청 상태 확인 중…' : closed ? '신청 마감' : upcoming ? '접수 예정' : saving ? '신청 중…' : multi ? '회차 선택 후 신청' : '신청하기'}
            </button>}
            {!loadError && !loading && cancellable && (
              <button type="button" className="jd-apply-btn jd-apply-btn-ghost" disabled={saving} onClick={handleCancel}>
                {saving ? '취소 중…' : '신청 취소'}
              </button>
            )}
            {applied && (
              <p className="pn-applied-toast" role="status">신청이 완료되었습니다.</p>
            )}
          </>
        )}
      />

      <Modal open={typeNoticeOpen} onClose={() => setTypeNoticeOpen(false)} title="신청 대상 진단유형이 아닙니다" size="sm">
        <p>이 프로그램은 <strong>{careTypes.map(typeLabel).join(' · ')}</strong> 학생만 신청할 수 있습니다.</p>
        <p>현재 진단유형: <strong>{myType ? typeLabel(myType) : '없음(진단 전)'}</strong></p>
        <p>진단유형은 진로·취업 상담을 통해 다시 확인하고 바꿀 수 있습니다. 상담을 예약해 주세요.</p>
        <div className="pd-type-notice-actions" style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', marginTop: 16 }}>
          <button type="button" className="jd-apply-btn jd-apply-btn-ghost" onClick={() => setTypeNoticeOpen(false)}>닫기</button>
          <Link to="/counsel/career" className="jd-apply-btn">상담 예약하기</Link>
        </div>
      </Modal>

      {program && applyOpen && (
        <ProgramApplyModal
          open={applyOpen}
          onClose={() => setApplyOpen(false)}
          programTitle={multi ? `${program.title} (${applyRound}회차)` : program.title}
          questions={program.applicationQuestions}
          saving={saving}
          onSubmit={handleApplySubmit}
        />
      )}
    </>
  )
}
