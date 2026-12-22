import { topicLabel, typeLabel } from '../../src_v2/data/careerProcess'
import { QUALITATIVE_ITEMS, type CounselTemplate } from '../data/schema/counselTemplate'
// 요약 스타일(.counsel-template-summary)이 이 파일에 있다 — 학생 SPA(상담 현황 상세)에서도 같은 모양을 받게 직접 가져온다.
import './CounselRecordFields.css'

/** Read-only assessment reused by preview, journal detail and printing. */
export default function CounselTemplateSummary({ template }: { template?: CounselTemplate | null }) {
  if (!template) return null
  return <div className="counsel-template-summary">
    {template.legacySummary && <details><summary>기존 양식의 상담내용</summary><p style={{ whiteSpace: 'pre-wrap' }}>{template.legacySummary}</p></details>}
    <dl>
      <div><dt>상담 방식</dt><dd>{template.channel || '미입력'}</dd></div>
      <div><dt>상담 일시</dt><dd>{template.conductedAt.replace('T', ' ') || '미입력'}</dd></div>
      {template.finalType && <div><dt>상담 확정 유형</dt><dd>{template.finalType} · {typeLabel(template.finalType)}</dd></div>}
      {QUALITATIVE_ITEMS.map(([key, label]) => template.qualitative[key] && <div key={key}><dt>{label}</dt><dd>{template.qualitative[key]}</dd></div>)}
    </dl>
    {template.topicNotes && Object.keys(template.topicNotes).length > 0 && <section><h3>유형별 상담질문</h3>
      <dl className="counsel-template-topics">{Object.entries(template.topicNotes).sort(([a], [b]) => a.localeCompare(b)).map(([code, note]) =>
        <div key={code}><dt>{code} {topicLabel(code)}</dt><dd>{note}</dd></div>)}</dl>
    </section>}
    {template.aiJournal && <section><h3>AI 상담일지 · 학생 비공개</h3><p>{template.aiJournal}</p></section>}
  </div>
}
