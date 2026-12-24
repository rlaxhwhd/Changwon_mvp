import { useEffect, useState } from 'react'
import { useOutletContext } from 'react-router-dom'
import { LuClipboardCheck, LuMessageSquareText, LuSmile, LuUserCheck } from 'react-icons/lu'
import type { ProgramTabContext } from './ProgramShell'
import { loadSatisfactionStats, type SatisfactionStats } from '../../shared/surveyStore'
import EmptyState from '../components/EmptyState'
import SatisfactionResult from '../components/SatisfactionResult'
import './ProgramSurveyStats.css'

// 만족도조사 탭 — 집계는 서버(/programs/{id}/survey/satisfaction/stats)가 끝내고 여기서는 그린다.
// 문항은 코드관리(SURVEY_AREA group=SATISFACTION)에서 온다: 5점 척도 문항별 평균·분포와 서술형 답변 목록.

export default function ProgramSatisfaction() {
  const { program } = useOutletContext<ProgramTabContext>()
  const [stats, setStats] = useState<SatisfactionStats | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let alive = true
    setStats(null); setError('')
    loadSatisfactionStats(program.id)
      .then(next => { if (alive) setStats(next) })
      .catch(e => { if (alive) setError(e instanceof Error ? e.message : '통계를 불러오지 못했습니다.') })
    return () => { alive = false }
  }, [program.id])

  if (error) return <section className="admin-card"><p role="alert">{error}</p></section>
  if (!stats) return <p role="status" className="admin-page-meta">응답을 집계하는 중입니다…</p>
  if (!stats.satisfactionSurvey) {
    return (
      <section className="admin-card">
        <EmptyState icon={LuSmile} message="이 프로그램은 만족도 조사를 실시하지 않습니다. 프로그램 수정에서 「실시」로 바꾸면 수료 후 조사가 열립니다." />
      </section>
    )
  }
  if (stats.areas.length === 0) {
    return (
      <section className="admin-card">
        <EmptyState icon={LuSmile} message="등록된 만족도 문항이 없습니다. 시스템관리 › 코드관리(설문 · 조사 영역/문항)에서 문항을 등록하면 조사가 열립니다." />
      </section>
    )
  }
  const p = stats.participation
  const rate = p.completed ? Math.round((p.responses / p.completed) * 100) : 0
  const cards = [
    { label: '수료 인원', value: p.completed, unit: '명', icon: LuUserCheck, tint: '' },
    { label: '만족도 응답', value: p.responses, unit: '명', icon: LuClipboardCheck, tint: 'success' },
    { label: '응답률', value: rate, unit: '%', icon: LuSmile, tint: 'info' },
    { label: '서술형 답변', value: stats.comments.reduce((n, c) => n + c.answers.length, 0), unit: '건', icon: LuMessageSquareText, tint: 'accent' },
  ]

  return (
    <div className="pss">
      <section className="admin-stat-grid">
        {cards.map(c => {
          const Icon = c.icon
          return (
            <article key={c.label} className="admin-stat-card">
              <span className={`admin-stat-icon ${c.tint}`}><Icon /></span>
              <div className="admin-stat-body">
                <span className="admin-stat-label">{c.label}</span>
                <span className="admin-stat-value">{c.value}<em>{c.unit}</em></span>
              </div>
            </article>
          )
        })}
      </section>

      <SatisfactionResult responses={p.responses} stats={stats}
        emptyNote="아직 만족도 조사를 제출한 학생이 없습니다. 응답 여부는 선발자 관리에서 O/X 로 확인합니다." />
    </div>
  )
}
