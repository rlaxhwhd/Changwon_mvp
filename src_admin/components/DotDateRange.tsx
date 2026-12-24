import { useRef } from 'react'

function DotDate({ label, value, min, max, onChange }: {
  label: string; value: string; min?: string; max?: string; onChange: (value: string) => void
}) {
  const ref = useRef<HTMLInputElement>(null)
  return (
    <span className="admin-dot-date">
      <input ref={ref} type="date" aria-label={label} value={value} min={min || undefined} max={max || undefined}
        onClick={() => ref.current?.showPicker?.()} onChange={event => onChange(event.target.value)} />
      <span aria-hidden="true">{value.replaceAll('-', '.') || 'YYYY.MM.DD'}</span>
    </span>
  )
}

/** 기간 검색 칸 — 진로상담사 「상담 통계」와 같은 모양. 비워 두면 전체 기간이다. */
export default function DotDateRange({ from, to, onChange }: {
  from: string; to: string; onChange: (patch: { dateFrom?: string; dateTo?: string }) => void
}) {
  return (
    <div className="admin-select">
      <span>기간</span>
      <div className="admin-date-range">
        <DotDate label="시작일" value={from} max={to} onChange={dateFrom => onChange({ dateFrom })} />
        <span aria-hidden="true">~</span>
        <DotDate label="종료일" value={to} min={from} onChange={dateTo => onChange({ dateTo })} />
      </div>
    </div>
  )
}
