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
  usePageHead('상담 현황', '지금까지의 상담 내역을 한눈에 확인하고, 앞으로의 상담 일정을 관리할 수 있습니다.')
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
  return <div className="student-history"><CounselHistory rows={rows} pageSizes={[5, 10, 20, 50]} onCancel={cancelCounselRequest} types={['진로취업', '교수']}
    mainFooter={<AiCommentCard studentId={getActiveStudentId()} kind="counsel" readOnly />} /></div>
}
