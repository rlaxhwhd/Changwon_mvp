import { COMPETENCY_KIND_LABELS, type CompetencyKind } from '../data/competency'
import './CompetencyKindTabs.css'

// ─────────────────────────────────────────────────────────────────────────
// 5대 핵심역량 카드 하단의 「교과 / 비교과」 탭 (0029, 2026-11-30 사용자 확정).
// 학생 메인·AI 라운지·포트폴리오와 교직원 학생상세 GAP 탭이 같이 쓴다(admin 도 import).
// 상태는 각 카드의 로컬 상태다 — 저장·URL·전역 스토어에 두지 않는다. 기본은 「교과」.
// CSS 는 옆 파일을 컴포넌트가 import 하므로 두 SPA 에 한 벌로 들어간다(토큰은 폴백 필수).
// ─────────────────────────────────────────────────────────────────────────

const KINDS: { kind: CompetencyKind; label: string }[] = (['course', 'program'] as const)
  .map(kind => ({ kind, label: COMPETENCY_KIND_LABELS[kind] }))

interface Props {
  value: CompetencyKind
  onChange: (kind: CompetencyKind) => void
  /** 탭이 바꾸는 영역의 id — aria-controls */
  controls?: string
}

export default function CompetencyKindTabs({ value, onChange, controls }: Props) {
  return (
    <div className="competency-kind-tabs" role="tablist" aria-label="핵심역량 구분">
      {KINDS.map(({ kind, label }) => (
        <button
          key={kind}
          type="button"
          role="tab"
          data-kind={kind}
          aria-selected={value === kind}
          aria-controls={controls}
          tabIndex={value === kind ? 0 : -1}
          onClick={() => onChange(kind)}
        >
          {label}
        </button>
      ))}
    </div>
  )
}
