import { LuMessageSquareMore } from 'react-icons/lu'
import CounselTemplateSummary from './CounselTemplateSummary'
import PsychJournalSummary from './PsychJournalSummary'
import type { CounselRecord } from '../data/schema/counselRecord'

/** Internal journal content shared by the journal register and counseling history.
 *  학생 상담 현황 상세(2026-12-22)도 같은 본문을 쓴다 — 공개 코멘트는 그 화면이 따로 보여 주므로 showComment 로 뺀다. */
export default function CounselJournalBody({ record, showComment = true, className = 'admin-journal-body' }: {
  record: CounselRecord; showComment?: boolean; className?: string
}) {
  return (
<div className={className}>
                      <CounselTemplateSummary template={record.template} />
                      <PsychJournalSummary journal={record.psychJournal} />
                      <div className="admin-record-item-summary">
                        <span className="admin-record-label">상담내용</span>
                        <p>{record.summary || '아직 작성되지 않았습니다.'}</p>
                      </div>
                      {showComment && <div className="admin-record-item-comment">
                        <span className="admin-record-label">
                          <LuMessageSquareMore /> 학생 공개 코멘트
                        </span>
                        <p>{record.comment || '아직 작성되지 않았습니다.'}</p>
                      </div>}
                      {record.followUp && (
                        <div className="admin-record-item-followup">
                          <span className="admin-record-label">후속 조치</span>
                          <p>{record.followUp}</p>
                        </div>
                      )}
                    </div>
  )
}
