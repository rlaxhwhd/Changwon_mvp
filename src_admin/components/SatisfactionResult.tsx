import type { SatisfactionStats, ScoreSummary } from '../../shared/surveyStore'
import '../pages/ProgramSurveyStats.css'

// 만족도 결과 — 비교과 만족도조사 탭과 상담만족도 관리가 함께 쓴다. 집계는 서버가 끝내고 여기서는 그린다.

const fmt = (n: number | null) => (n == null ? '—' : n.toFixed(2))
const SCORES = ['5', '4', '3', '2', '1'] as const

/** 점수 분포 막대 — 5점(진한 색)부터 1점까지 누적 폭. */
function Distribution({ row }: { row: ScoreSummary }) {
  if (!row.n) return <span className="pss-dist is-empty" aria-hidden="true" />
  return (
    <span className="pss-dist" title={SCORES.map(s => `${s}점 ${row.distribution[s]}명`).join(' · ')}>
      {SCORES.map(s => (
        <i key={s} className={`s${s}`} style={{ width: `${(row.distribution[s] / row.n) * 100}%` }} />
      ))}
    </span>
  )
}

export default function SatisfactionResult({ responses, stats, emptyNote }: {
  responses: number
  stats: Pick<SatisfactionStats, 'total' | 'areas' | 'comments'>
  /** 응답이 0명일 때 안내 */
  emptyNote?: string
}) {
  return (
    <>
      <section className="admin-card pss-total">
        <header>
          <h2>전체 만족도</h2>
          <p>응답 {responses}명 · {stats.total.n}개 응답 기준 · 5점 만점</p>
        </header>
        <div className="pss-total-body pss-total-body--sat">
          <div><small>전체 평균</small><strong>{fmt(stats.total.avg)}</strong></div>
          {stats.areas.map(area => (
            <div key={area.key}><small>{area.label}</small><strong>{fmt(area.avg)}</strong></div>
          ))}
        </div>
        {responses === 0 && emptyNote && <p className="pss-note">{emptyNote}</p>}
      </section>

      {stats.areas.map((area, i) => (
        <section className="admin-card pss-area" key={area.key}>
          <header>
            <h2><span>{i + 1}</span>{area.label}</h2>
            <div className="pss-area-sum"><span>평균 <b>{fmt(area.avg)}</b></span><span>응답 <b>{area.n}</b></span></div>
          </header>
          <div className="table-wrap">
            <table className="dc-list-table pss-table">
              <thead>
                <tr><th>번호</th><th>문항</th><th>평균</th><th>분포</th>{SCORES.map(s => <th key={s}>{s}점</th>)}<th>응답</th></tr>
              </thead>
              <tbody>
                {area.items.map((item, j) => (
                  <tr key={item.code}>
                    <td>{j + 1}</td>
                    <td className="wrap dc-cell-long">{item.prompt}</td>
                    <td>{fmt(item.avg)}</td>
                    <td><Distribution row={item} /></td>
                    {SCORES.map(s => <td key={s}>{item.distribution[s]}</td>)}
                    <td>{item.n}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}

      {stats.comments.map((comment, i) => (
        <section className="admin-card pss-area" key={comment.code}>
          <header>
            <h2><span>{stats.areas.length + i + 1}</span>{comment.prompt}</h2>
            <div className="pss-area-sum"><span>답변 <b>{comment.answers.length}</b></span></div>
          </header>
          {comment.answers.length === 0
            ? <p className="pss-note">아직 답변이 없습니다.</p>
            : <ul className="pss-comments">{comment.answers.map((text, k) => <li key={k}>{text}</li>)}</ul>}
        </section>
      ))}
      <p className="pss-legend">{SCORES.map(s => <span key={s}><i className={`s${s}`} /> {s}점</span>)}</p>
    </>
  )
}
