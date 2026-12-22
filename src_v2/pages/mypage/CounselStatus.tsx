import '../StudentActivity.css'
import CounselHistory, { type CounselHistoryRow } from '../../../shared/components/CounselHistory'
import { getActiveStudentId, getStudentCounselRequests } from '../../data/students'
import { getCounselorLabel } from '../../data/counselorsRead'
import { PROFESSOR_GROUPS } from '../../data/professors'
import { counselRecords } from '../../../shared/counselStore'
import { useStore } from '../../../shared/useRoadmapStore'
import { cancelCounselRequest } from '../../data/counselRequestsWrite'
import { usePageHead } from '../../components/PageCrumb'
import AiCommentCard from '../../../shared/AiCommentCard'
import CounselJournalBody from '../../../src_admin/components/CounselJournalBody'

function professorLabel(id?: string): string {
  for (const group of PROFESSOR_GROUPS) {
    for (const professors of Object.values(group.divisions)) {
      const found = professors.find(p => p.id === id)
      if (found) return `${found.name} 교수`
    }
  }
  return '교수 배정 중'
}

export default function CounselStatus() {
  usePageHead('상담 현황')
  useStore('dc:counsel-updated')
  const records = new Map(counselRecords().filter(r => r.status === '완료').map(r => [r.requestId, r]))
  const rows: CounselHistoryRow[] = getStudentCounselRequests(getActiveStudentId()).map(r => {
    const record = records.get(r.id)
    return {
      id: r.id, type: r.type, status: r.status,
      counselor: r.type === '교수' ? professorLabel(r.professorId) : getCounselorLabel(r.assignedCounselorId),
      topic: r.topic, method: r.method, place: r.slot?.place ?? '', requestedAt: r.requestedAt,
      comment: r.status === '완료' ? record?.comment || r.counselorComment || '' : '',
      date: (r.status === '완료' ? record?.date : undefined) || r.slot?.date || (r.completedAt ? new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date(r.completedAt)) : ''),
      time: r.slot?.start ?? '',
    }
  })
  // 심리상담 행은 서버가 학생에게 돌려주지 않는다(counsel.visibility) — 필터에서도 뺀다.
  // 상세보기 — 상담사가 상담일지 대장에서 보는 일지 본문을 그대로 보여 준다(2026-12-22).
  // 서버가 학생에게는 진로취업 일지만, AI 상담일지는 빼고 내려준다. 첨부파일은 학생 경로가 없다.
  const journal = (row: CounselHistoryRow) => {
    const record = row.type === '진로취업' ? records.get(row.id) : undefined
    if (!record || (!record.template && !record.summary)) return null
    return <section className="cs-journal"><h4>상담일지</h4><CounselJournalBody record={record} showComment={false} className="cs-journal-body" /></section>
  }
  return <div className="student-history"><CounselHistory rows={rows} pageSizes={[5, 10, 20, 50]} onCancel={cancelCounselRequest} types={['진로취업', '교수']}
    detailActions={journal}
    mainFooter={<AiCommentCard studentId={getActiveStudentId()} kind="counsel" readOnly />} /></div>
}
