import { useId, useState } from 'react'
import type { CSSProperties } from 'react'
import CompetencyRadarChart from './CompetencyRadarChart'
import CompetencyKindTabs from './CompetencyKindTabs'
import {
  COMPETENCY_KIND_LABELS, formatCompetencyScore, formatCompetencyTotal, getCompetencyAxes, getCompetencyGoal,
  type CompetencyKind,
} from '../data/competency'
import type { StudentData } from '../data/students'
import './CoreCompetencyPanel.css'

// ─────────────────────────────────────────────────────────────────────────
// 5대 핵심역량 패널 (공용) — 학생 홈(/v2/main) 카드가 기준이다(2026-12-01 사용자 지시).
// 학생 홈 · 교직원 학생 상세(역량 GAP 탭)가 같은 레이더 + 막대 + 교과/비교과 탭을 그린다.
// 카드 껍데기(제목·높이)는 화면이 그리고, 이 패널은 카드 내용만 그린다.
// 점수·목표는 데이터층(data/competency)이 준다 — 여기서 계산하지 않는다.
// ─────────────────────────────────────────────────────────────────────────

interface Props {
  student: StudentData
  /** 탭 패널 id 접두사 — 한 화면에 두 패널이 있어도 겹치지 않게. */
  idPrefix: string
}

export default function CoreCompetencyPanel({ student, idPrefix }: Props) {
  // 0029: 교과·비교과를 하단 탭으로 나눈다(합산 없음). 기본 「교과」.
  const [kind, setKind] = useState<CompetencyKind>('course')
  const axes = getCompetencyAxes(student, kind)
  const goal = getCompetencyGoal(axes, kind)
  const hasTarget = axes.length > 0 && axes.every(a => a.target != null)
  // '나의 현재' 면·선 그라데이션 id — useId 의 콜론은 url(#…) 에서 깨지므로 뗀다.
  const fillId = `ccp-mine-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`
  const panelId = `${idPrefix}-competency-panel`

  return (
    <div className="ccp" style={{ '--ccp-mine': `url(#${fillId})` } as CSSProperties}>
      <div id={panelId} role="tabpanel" data-kind={kind}
        className={`ccp-layout${axes.length ? '' : ' ccp-layout--empty'}`}>
        <div className="ccp-radar">
          <CompetencyRadarChart
            axes={axes}
            kind={kind}
            currentFill={fillId}
            classes={{
              svg: 'ccp-chart', grid: 'ccp-grid', axis: 'ccp-axis',
              target: 'ccp-target', current: 'ccp-current', label: 'ccp-label',
            }}
          >
            {/* SVG 는 CSS 그라데이션을 못 받으므로 여기 정의하고 fill·stroke 가 url(#…)로 참조한다. */}
            <defs>
              <linearGradient id={fillId} x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor="var(--ccp-current)" />
                <stop offset="100%" stopColor="var(--ccp-growth)" />
              </linearGradient>
            </defs>
          </CompetencyRadarChart>
          {hasTarget && <div className="ccp-legend" aria-label="차트 범례">
            <span><i className="ccp-legend-mine" />나의 현재</span>
            <span><i className="ccp-legend-target" />목표 수준</span>
          </div>}
        </div>
        {axes.length > 0 && <div className="ccp-side">
          <div className="ccp-total">
            <span>{COMPETENCY_KIND_LABELS[kind]} 총점</span>
            <strong>{formatCompetencyTotal(axes)}{goal && <small> / {goal.targetTotal}</small>}</strong>
          </div>
          {goal && <div className="ccp-goal">
            <span>목표 달성</span>
            <span className="ccp-goal-track" role="img" aria-label={`목표 달성 ${goal.rate}%`}>
              <i style={{ width: `${Math.min(100, goal.rate)}%` }} />
            </span>
            <b>{goal.rate}%</b>
          </div>}
          <div className="ccp-axes">
            {axes.map(axis => (
              <div key={axis.key} className="ccp-axis-item">
                <div className="ccp-axis-head">
                  <b>{axis.label}</b>
                  <strong>
                    {formatCompetencyScore(axis.score)}
                    {axis.targetScore != null && <small> / {formatCompetencyScore(axis.targetScore)}</small>}
                  </strong>
                </div>
                <div className="ccp-track">
                  <i style={{ width: `${axis.plot}%` }} />
                  {axis.target != null && <u style={{ left: `${axis.target}%` }} aria-hidden="true" />}
                </div>
              </div>
            ))}
          </div>
        </div>}
      </div>
      <CompetencyKindTabs value={kind} onChange={setKind} controls={panelId} />
    </div>
  )
}
