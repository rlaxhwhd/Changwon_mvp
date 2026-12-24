import { studentDisplayName } from '../../shared/studentDisplayName'
import AdminModal from '../components/AdminModal'
import AdminPager from '../components/AdminPager'
import CounselRecordContext from '../components/CounselRecordContext'
import CounselJournalFields from '../components/CounselJournalFields'
import { PageTitle } from '../components/PageCrumb'
import { emptyCounselTemplate } from '../data/schema/counselTemplate'
import { emptyPsychJournal } from '../data/schema/psychJournal'
import { isCare7 } from '../../src_v2/data/counselTrack'
import { downloadCounselHistoryXlsx } from '../data/counselExport'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import CounselHistoryView, { type CounselHistoryRow } from '../../shared/components/CounselHistory'
import { counselRecords, loadCounselRecords } from '../../shared/counselStore'
import { useStore } from '../../shared/useRoadmapStore'
import { getRequestsByAssignee, markNoShow, refreshCounselRequests, rejectRequest } from '../data/counselRequests'
import { useAsyncAction } from '../../shared/useAsyncAction'
import { getActiveCounselor, getCounselorById } from '../data/counselors'
import { getActiveUser } from '../data/staff'
import './CounselHistory.css'

export default function CounselHistory() {
  const me = getActiveCounselor()
  useStore('dc:counsel-updated')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [detail, setDetail] = useState<CounselHistoryRow | null>(null)
  // 불참 처리는 접수함과 같은 서버 전이를 쓴다 — 두 화면이 같은 상태를 만든다.
  const noShow = useAsyncAction()
  // 확정 건 취소(2026-12-17) — 접수함 「상담 처리」와 같은 서버 전이, 사유 필수.
  const [cancelling, setCancelling] = useState(false)
  const [cancelReason, setCancelReason] = useState('')
  const closeDetail = () => { setDetail(null); setCancelling(false); setCancelReason('') }
  useEffect(() => {
    let active = true
    void Promise.all([refreshCounselRequests(), loadCounselRecords()])
      .catch(e => { if (active) setError(e instanceof Error ? e.message : '상담기록을 불러오지 못했습니다.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [me.id])
  const records = new Map(counselRecords().filter(r => r.status === '완료').map(r => [r.requestId, r]))
  const detailRequest = detail ? getRequestsByAssignee(me.id).find(r => r.id === detail.id) : undefined
  const rows: CounselHistoryRow[] = getRequestsByAssignee(me.id).map(r => {
    const record = records.get(r.id)
    return {
      id: r.id, studentName: r.studentName, studentNo: r.studentNo, type: r.type, status: r.status,
      counselor: getCounselorById(r.assignedCounselorId)?.name ?? '배정 중', topic: r.topic,
      comment: r.status === '완료' ? record?.comment ?? '' : '',
      date: (r.status === '완료' ? record?.date : undefined) || r.slot?.date || '',
      time: r.slot?.start ?? '', requestedAt: r.requestedAt, method: r.method, place: r.slot?.place ?? '',
    }
  })
  return <div className="admin-page admin-counsel-history">
    {/* 같은 화면을 심리상담사 메뉴에서는 「상담현황」(counsel.10)으로 부른다. */}
    <header className="admin-page-head"><div><PageTitle>{getActiveUser().role === 'psych' ? '상담현황' : '상담기록'}</PageTitle></div></header>
    {error && <p role="alert">{error}</p>}
    {loading && <p role="status">상담기록을 불러오는 중입니다.</p>}
    <CounselHistoryView rows={rows} showStudent onExport={downloadCounselHistoryXlsx} onOpenDetail={setDetail}
      renderPager={(page, pages, onChange) => <AdminPager page={page} pages={pages} onChange={onChange} />} />
    {detail && <AdminModal title={`상담일지 — ${studentDisplayName(detail.studentName, detail.studentNo)}`} size="lg" onClose={closeDetail}>
      <dl className="admin-journal-brief">
        <div><dt>학생</dt><dd>{studentDisplayName(detail.studentName, detail.studentNo)} · {detail.studentNo}</dd></div>
        <div><dt>상담유형 · 상태</dt><dd>{detail.type} · {detail.status}</dd></div>
        <div><dt>상담일시</dt><dd>{detail.date || '일정 미정'} {detail.time}</dd></div>
        <div><dt>상담사</dt><dd>{detail.counselor}</dd></div>
        <div><dt>상담 주제</dt><dd>{detail.topic}</dd></div>
      </dl>
      <CounselRecordContext key={detail.id} requestId={detail.id}>{context => context.record ? <>
        <p className="admin-field-hint">일지 작성상태: {context.record.status}</p>
        <CounselJournalFields record={context.record} career={detail.type === '진로취업'}
          care7={isCare7(detailRequest?.careTrack)}
          template={context.record.template ?? emptyCounselTemplate(detail.method, detail.date, detail.time)}
          psychJournal={context.record.psychJournal ?? emptyPsychJournal(detail.method, detail.date, detail.time, null, context.record.summary)}
          setPsychJournal={() => {}} comment={context.record.comment}
          diagnosisType={context.diagnosisType} typeLocked={context.typeLocked}
          setTemplate={() => {}} setComment={() => {}} readOnly attachments={detail.type !== '교수'} />
      </> : <p role="status">작성된 상담일지가 없습니다.</p>}</CounselRecordContext>
      {cancelling && <label className="admin-field"><span>취소 사유 <em className="counsel-required">필수</em></span>
        <textarea rows={2} value={cancelReason} onChange={e => setCancelReason(e.target.value)} placeholder="취소 사유를 입력하세요. 처리 이력에 기록됩니다." /></label>}
      {noShow.error && <p role="alert" className="admin-form-hint-warn">{noShow.error}</p>}
      <div className="admin-form-actions"><Link className="admin-btn admin-btn-ghost" to="/counsel/journals">상담일지 작성·관리</Link>
        {/* 취소·불참은 약속이 잡힌 '확정' 건에만 뜬다 — 접수함의 「상담 처리」와 같은 규칙이다. */}
        {detail.status === '확정' && (cancelling ? <>
          <button type="button" className="admin-btn admin-btn-ghost" onClick={() => { setCancelling(false); setCancelReason('') }}>취소 중단</button>
          <button type="button" className="admin-btn admin-btn-danger" disabled={!cancelReason.trim() || noShow.saving}
            onClick={() => noShow.run(async () => { await rejectRequest(detail.id, cancelReason.trim()); closeDetail() })}>취소 확정</button>
        </> : <>
          <button type="button" className="admin-btn admin-btn-ghost" onClick={() => setCancelling(true)}>상담 취소</button>
          <button type="button" className="admin-btn admin-btn-danger" disabled={noShow.saving}
            onClick={() => noShow.run(async () => { await markNoShow(detail.id); closeDetail() })}>불참</button>
        </>)}
        <button type="button" className="admin-btn admin-btn-ghost" onClick={closeDetail}>닫기</button></div>
    </AdminModal>}
  </div>
}
