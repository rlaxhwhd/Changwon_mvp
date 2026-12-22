import { useEffect, useState } from 'react'
import { LuCircleCheck, LuClipboardList, LuClock, LuInfo, LuRotateCcw, LuTriangleAlert } from 'react-icons/lu'
import AdminModal from './AdminModal'
import { api } from '../../shared/api'
import { loadStudentDiagnoses, type RetakeState } from '../../shared/diagnosisStore'
import { getModuleByTestId } from '../../src_v2/data/careerProcess'
import DiagnosisResultReport from '../../src_v2/components/DiagnosisResultReport'
import DiagnosisAttemptSelect from '../../shared/DiagnosisAttemptSelect'
import DiagnosisHistory from '../../shared/DiagnosisHistory'
import type { RosterStudent } from '../data/studentRoster'
import './DiagnosisManagementModal.css'

const day = (iso: string) => iso.slice(0, 10)

/** initialResult(`${testId}:${attemptNo}`) — 진단현황의 「결과」처럼 특정 회차에서 열 때 그 결과를 바로 보여 준다. */
export default function DiagnosisManagementModal({ student, initialResult, onClose }: {
  student: Pick<RosterStudent, 'id' | 'name'>; initialResult?: string; onClose: () => void
}) {
  const [data, setData] = useState<Awaited<ReturnType<typeof loadStudentDiagnoses>>>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [selected, setSelected] = useState<string | undefined>(initialResult)
  const [attemptsByTest, setAttemptsByTest] = useState<Record<string, number>>(() => {
    const [test, attempt] = initialResult?.split(':') ?? []
    return test ? { [test]: Number(attempt) } : {}
  })
  const [historyTest, setHistoryTest] = useState<string>()
  useEffect(() => {
    let live = true
    loadStudentDiagnoses(student.id).then(value => { if (live) setData(value) }).catch(e => { if (live) setError(e.message) })
    return () => { live = false }
  }, [student.id])
  async function approve(testId: string) {
    if (busy) return
    setBusy(true); setError(''); setNotice('')
    try {
      const retake = await api<RetakeState>(`/diagnosis/students/${encodeURIComponent(student.id)}/retakes/${testId}`, { method: 'POST' })
      setData(previous => previous ? { ...previous, retake } : previous)
      setNotice('재응시를 허용했습니다. 학생에게 알림이 전달됩니다.')
    } catch (e) { setError(e instanceof Error ? e.message : '승인하지 못했습니다.') }
    finally { setBusy(false) }
  }
  async function rejectRequest(testId: string, requestId: number) {
    if (busy) return
    setBusy(true); setError(''); setNotice('')
    try {
      const retake = await api<RetakeState>(`/diagnosis/students/${encodeURIComponent(student.id)}/retakes/${testId}/${requestId}/reject`, { method: 'POST' })
      setData(previous => previous ? { ...previous, retake } : previous)
      setNotice('재응시 요청을 거절했습니다. 학생에게 알림이 전달됩니다.')
    } catch (e) { setError(e instanceof Error ? e.message : '요청을 거절하지 못했습니다.') }
    finally { setBusy(false) }
  }
  async function cancelApproval(testId: string, requestId: number) {
    if (busy) return
    setBusy(true); setError(''); setNotice('')
    try {
      const retake = await api<RetakeState>(`/diagnosis/students/${encodeURIComponent(student.id)}/retakes/${testId}/${requestId}`, { method: 'DELETE' })
      setData(previous => previous ? { ...previous, retake } : previous)
      setNotice('재응시 허용을 취소했습니다. 기존 진단 결과는 보존됩니다.')
    } catch (e) { setError(e instanceof Error ? e.message : '허용을 취소하지 못했습니다.') }
    finally { setBusy(false) }
  }
  const result = data?.results.find(r => `${r.testId}:${r.attemptNo}` === selected)
  const tests = [...new Set(data?.attempts.map(a => a.testId) ?? [])]
  return <AdminModal title={`${student.name} · 진단 관리`} size="xl" className={historyTest ? 'dmm-modal-history' : ''} onClose={onClose}>
    <div className="dmm">
      {!historyTest && <p className="dmm-banner"><LuInfo aria-hidden />기존 진단 결과는 보존됩니다. 재응시 허용은 다음 진단 1회에 적용됩니다.</p>}
      {error && <p className="dmm-banner is-error" role="alert"><LuTriangleAlert aria-hidden />{error}</p>}
      {notice && <p className="dmm-banner is-ok" role="status"><LuCircleCheck aria-hidden />{notice}</p>}
      {!data ? <p className="dmm-empty">진단 이력을 불러오는 중입니다.</p> : <>
        {!historyTest && <>
        <section className="dmm-section">
          <h3 className="dmm-section-title"><LuRotateCcw aria-hidden />재응시 허용</h3>
          {tests.length === 0 ? <p className="dmm-empty">응시한 진단이 없습니다.</p> : <div className="dmm-cards">
            {tests.map(test => {
              const request = data.retake.requests.find(q => q.testId === test && (q.status === 'PENDING' || q.status === 'APPROVED'))
              const attempts = data.attempts.filter(a => a.testId === test)
              const latest = attempts.reduce((n, a) => Math.max(n, a.attemptNo), 0)
              const last = attempts.map(a => a.completedAt || a.startedAt || '').sort().pop()
              const approved = request?.status === 'APPROVED'
              const pending = request?.status === 'PENDING'
              const cancelled = data.retake.requests.find(q => q.testId === test)
              const lastCancelled = !request && cancelled?.status === 'CANCELLED' ? cancelled : undefined
              const cancelledLabel = lastCancelled?.source === 'STUDENT' && !lastCancelled.approvedAt ? '요청 거절' : '허용 취소'
              const currentTest = test === 'ccore' || test === data.retake.followUpTest
              return <div key={test} className={`dmm-card${approved && currentTest ? ' is-approved' : pending && currentTest ? ' is-pending' : ''}`}>
                <span className="dmm-card-head">
                  <strong>{getModuleByTestId(test)?.name ?? test}</strong>
                  <span className="dmm-chip">{!currentTest ? '과거 진단' : approved ? '허용됨' : pending ? '요청 대기' : lastCancelled ? `${cancelledLabel}됨` : '응시 완료'}</span>
                </span>
                <span className="dmm-card-meta">{latest}회 응시{last ? ` · 최근 ${day(last)}` : ''}</span>
                {pending && <span className="dmm-card-meta"><LuClock aria-hidden />학생 요청 {new Date(request.requestedAt).toLocaleString('ko-KR')} · 모든 상담사 처리 가능</span>}
                {lastCancelled?.cancelledAt && <span className="dmm-card-meta">{cancelledLabel} {day(lastCancelled.cancelledAt)} · {lastCancelled.cancelledBy}</span>}
                {!currentTest && <span className="dmm-card-meta">현재 후속진단 대상이 아닙니다. 결과 조회만 가능합니다.</span>}
                {approved ? <>
                  {currentTest && <span className="dmm-card-meta"><LuCircleCheck aria-hidden />재응시 허용됨</span>}
                  <button type="button" className="dmm-card-cta is-cancel" disabled={busy}
                    aria-label={`${getModuleByTestId(test)?.name ?? test} 허용 취소`}
                    onClick={() => void cancelApproval(test, request.id)}>허용 취소</button>
                </> : <button type="button" className="dmm-card-cta" disabled={busy || !currentTest}
                  onClick={() => void approve(test)}>{!currentTest ? '재응시 불가' : pending ? '요청 승인하기' : '재응시 허용하기'}</button>}
                {pending && <button type="button" className="dmm-card-cta is-cancel" disabled={busy}
                  aria-label={`${getModuleByTestId(test)?.name ?? test} 요청 거절`}
                  onClick={() => void rejectRequest(test, request.id)}>요청 거절</button>}
              </div>
            })}
          </div>}
        </section>

        <section className="dmm-section">
          <h3 className="dmm-section-title"><LuClipboardList aria-hidden />응시 이력</h3>
          <div className="dmm-table-wrap">
            <table className="dc-list-table dmm-table">
              <thead><tr><th>진단</th><th>회차</th><th>응시일</th><th>상태</th><th className="dmm-col-action">결과</th><th className="dmm-col-action">전체 결과 이력</th></tr></thead>
              <tbody>{tests.map(test => {
                const attempts = data.attempts.filter(a => a.testId === test).sort((a, b) => b.attemptNo - a.attemptNo)
                const a = attempts.find(item => item.attemptNo === attemptsByTest[test]) ?? attempts[0]
                const key = `${a.testId}:${a.attemptNo}`
                const showResult = () => { setSelected(key); setHistoryTest(undefined) }
                return <tr key={test} className={!historyTest && key === selected ? 'is-selected' : undefined}>
                  <td className="dmm-strong">{getModuleByTestId(a.testId)?.name ?? a.testId}</td>
                  <td><DiagnosisAttemptSelect label={`${getModuleByTestId(test)?.name ?? test} 응시 회차`} value={a.attemptNo}
                    attempts={attempts.map(item => ({ ...item, testedAt: item.completedAt || item.startedAt }))}
                    onChange={number => {
                      setAttemptsByTest(previous => ({ ...previous, [test]: number }))
                      setSelected(`${test}:${number}`); setHistoryTest(undefined)
                    }} /></td>
                  <td>{day(a.completedAt || a.startedAt || '') || '—'}</td><td><span className="admin-tag">{a.status}</span></td>
                  <td className="dmm-col-action"><button className="admin-btn sm admin-btn-ghost" type="button" disabled={!data.results.some(r => r.testId === a.testId && r.attemptNo === a.attemptNo)} onClick={showResult}>
                    {!historyTest && key === selected ? '보는 중' : '결과 보기'}
                  </button></td>
                  <td className="dmm-col-action"><button className="admin-btn sm admin-btn-ghost" type="button"
                    disabled={!data.results.some(r => r.testId === test)} aria-pressed={historyTest === test}
                    onClick={() => setHistoryTest(test)}>전체 결과 이력</button></td>
                </tr>
              })}</tbody>
            </table>
          </div>
        </section>
        </>}
        {historyTest ? <section className="dmm-section">
          <nav className="dmm-history-nav" aria-label="진단 결과 이력 선택">
            <button className="admin-btn sm admin-btn-ghost" type="button" onClick={() => setHistoryTest(undefined)}>회차별 결과로 돌아가기</button>
            <div className="dmm-history-tests">
              {tests.filter(test => data.results.some(item => item.testId === test)).map(test =>
                <button key={test} className="admin-btn sm admin-btn-ghost" type="button" aria-pressed={historyTest === test}
                  onClick={() => setHistoryTest(test)}>{getModuleByTestId(test)?.name ?? test}</button>)}
            </div>
          </nav>
          <DiagnosisHistory results={data.results} studentId={data.studentId} testId={historyTest} />
        </section> : selected && <section className="dmm-section dmm-result">
          {result ? <DiagnosisResultReport result={result} showChart /> : <p className="dmm-empty">이 회차는 아직 결과가 등록되지 않았습니다.</p>}
        </section>}
      </>}
    </div>
  </AdminModal>
}
