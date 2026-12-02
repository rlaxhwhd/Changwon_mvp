// ─────────────────────────────────────────────────────────────────────────────
// 통계 대시보드 차트 키트 — 차트 본체는 ztd-charts(2026-11-30 도입)로 그린다.
// ztd 방식: 한 항목만 강조색(admin primary), 나머지는 회색 — 무엇을 봐야 하는지 한눈에.
// 카드 틀(제목·「표」 전환·빈 상태)과 KPI 타일은 admin 디자인 그대로 둔다.
// ─────────────────────────────────────────────────────────────────────────────
import { useState, type CSSProperties, type ReactNode } from 'react'
import {
  BarChart, BulletChart, FunnelChart, Heatmap as ZtdHeatmap, LineChart as ZtdLineChart,
  SegmentedBar as ZtdSegmentedBar, ThemeProvider, type ChartTheme,
} from 'ztd-charts'
import type { Bucket, MonthSeries } from '../../data/statsOverview'

const fmt = (n: number) => n.toLocaleString('ko-KR')
export const monthLabel = (key: string) => `${Number(key.slice(5))}월`

/** admin 토큰(index.css :root)의 실제 값 — ztd 가 대비를 계산하므로 var() 가 아닌 hex 로 준다. */
const ADMIN_CHART_THEME: Partial<ChartTheme> = {
  bg: '#FFFFFF', panel: '#FFFFFF', ink: '#1D2433', muted: '#5F6B7A',
  accent: '#157A52', accentText: '#157A52', onAccent: '#FFFFFF', tint: 'rgba(21, 122, 82, 0.12)',
  line: '#E2E6EC', line2: '#F1F3F6', lift: '#F1F3F6',
  fontFamily: "'Pretendard Variable', 'Pretendard', 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif",
}

/** 통계 화면 전체를 감싼다 — 차트마다 테마·한국어 형식을 따로 주지 않도록. */
export function ChartTheme({ children }: { children: ReactNode }) {
  return <ThemeProvider base="light" theme={ADMIN_CHART_THEME} locale="ko-KR">{children}</ThemeProvider>
}

// ── 카드 + 표 전환 ──────────────────────────────────────────────────────────
export interface TableTwin { head: string[]; rows: (string | number)[][] }

export function ChartCard({ title, caption, table, children, wide }: {
  title: string; caption?: string; table: TableTwin; children: ReactNode; wide?: boolean
}) {
  const [showTable, setShowTable] = useState(false)
  const empty = table.rows.length === 0 || table.rows.every(r => r.slice(1).every(v => v === 0 || v === '0'))
  return (
    <section className={`sd-card${wide ? ' sd-card-wide' : ''}`}>
      <header className="sd-card-head">
        <div>
          <h3>{title}</h3>
          {caption && <p>{caption}</p>}
        </div>
        {!empty && <button type="button" className={`sd-table-toggle${showTable ? ' active' : ''}`} aria-pressed={showTable}
          onClick={() => setShowTable(v => !v)}>{showTable ? '그래프' : '표'}</button>}
      </header>
      {empty ? <p className="sd-empty">조건에 맞는 데이터가 없습니다.</p>
        : showTable ? (
          <div className="sd-table-wrap"><table className="sd-table">
            <thead><tr>{table.head.map(h => <th key={h}>{h}</th>)}</tr></thead>
            <tbody>{table.rows.map((row, i) => <tr key={i}>{row.map((v, j) => <td key={j}>{typeof v === 'number' ? fmt(v) : v}</td>)}</tr>)}</tbody>
          </table></div>
        ) : children}
    </section>
  )
}

interface SeriesInput { key: string; label: string; values: number[] }

/** 한 해 안이면 「3월」, 해를 넘기면 「'25.12월」 — x 라벨은 겹치면 안 된다. */
function monthAxis(months: string[]): string[] {
  const oneYear = months.every(m => m.slice(0, 4) === months[0]?.slice(0, 4))
  return months.map(m => oneYear ? monthLabel(m) : `'${m.slice(2, 4)}.${monthLabel(m)}`)
}

/** 계열 배열 → ztd 넓은 표(행 = 범주, 열 = 계열 라벨) */
const wideRows = (xs: string[], series: SeriesInput[]) =>
  xs.map((x, i) => Object.fromEntries([['x', x], ...series.map(s => [s.label, s.values[i] ?? 0])]))

const PLOT_H = 260
const rowsHeight = (n: number) => Math.max(120, n * 36 + 36)

// ── 세로 막대(월별·구간) ─────────────────────────────────────────────────────
export function ColumnChart({ categories, series, isMonths, unit = '건' }: {
  categories: string[]; series: SeriesInput[]; isMonths?: boolean; unit?: string
}) {
  const xs = isMonths ? monthAxis(categories) : categories
  return <BarChart data={wideRows(xs, series)} x="x" y={series.map(s => s.label)} unit={unit} height={PLOT_H} />
}

// ── 선(월별 추이) ───────────────────────────────────────────────────────────
export function LineChart({ months, series, unit = '건' }: { months: string[]; series: SeriesInput[]; unit?: string }) {
  return <ZtdLineChart data={wideRows(months, series)} x="x" y={series.map(s => s.label)} xType="date" zero curve="linear"
    area={series.length === 1} unit={unit} height={PLOT_H} />
}

// ── 가로 순위 막대 ───────────────────────────────────────────────────────────
export function RankedBars({ items, unit = '건' }: { items: Bucket[]; unit?: string }) {
  return <BarChart data={items.map(b => ({ x: b.label, y: b.count }))} orientation="horizontal" unit={unit}
    height={rowsHeight(items.length)} />
}

// ── 가로 누적 막대(완료/미완료 등) ───────────────────────────────────────────
export function StackedBars({ rows, series, unit = '칸' }: {
  rows: { label: string; values: number[] }[]; series: string[]; unit?: string
}) {
  return <BarChart data={rows.map(r => Object.fromEntries([['x', r.label], ...series.map((s, i) => [s, r.values[i] ?? 0])]))}
    x="x" y={series} layout="stacked" orientation="horizontal" unit={unit} height={rowsHeight(rows.length)} />
}

// ── 분할 막대(전체 대비 비중) ────────────────────────────────────────────────
export function SegmentedBar({ items, unit = '건' }: { items: Bucket[]; unit?: string }) {
  return <ZtdSegmentedBar data={items.filter(b => b.count > 0).map(b => ({ label: b.label, value: b.count }))} unit={unit} />
}

// ── 히트맵(요일 × 시간) ──────────────────────────────────────────────────────
const DOWS = ['월', '화', '수', '목', '금', '토', '일']
export function Heatmap({ cells }: { cells: { dow: number; hour: number; count: number }[] }) {
  const lo = Math.min(9, ...cells.map(c => c.hour))
  const hi = Math.max(18, ...cells.map(c => c.hour))
  const hours = Array.from({ length: hi - lo + 1 }, (_, i) => lo + i)
  const at = (d: number, h: number) => cells.find(c => c.dow === d && c.hour === h)?.count ?? 0
  // 빈 칸도 행으로 준다 — 없으면 ztd 가 그 요일·시간 칸을 그리지 않는다.
  const data = DOWS.flatMap((name, i) => hours.map(h => ({ x: `${h}시`, y: name, value: at(i + 1, h) })))
  return <ZtdHeatmap data={data} unit="건" />
}

// ── 정원 대비(실적 vs 목표) ──────────────────────────────────────────────────
export function MeterList({ rows, unit = '명' }: { rows: { label: string; value: number; limit: number | null }[]; unit?: string }) {
  return <BulletChart data={rows.map(r => ({ label: r.label, value: r.value, target: r.limit ?? undefined }))}
    unit={unit} height={rowsHeight(rows.length) + 20} />
}

// ── 퍼널(순서가 있는 단계) — 전 단계 대비 전환율 ────────────────────────────
/** 단계 색 고정 순서 — KPI 표의 단계 점과 같은 색(엔티티=색). */
export const STAGE_COLORS = ['var(--blue)', 'var(--teal)', 'var(--green)', 'var(--orange)', 'var(--purple)', 'var(--yellow)', 'var(--red)']

/**
 * ztd 퍼널은 강조 1단계만 색을 준다. 막대가 var(--ztd-neutral)/var(--ztd-accent) 로 칠해지므로
 * 단계 묶음(g.ztd-mark)마다 그 변수를 다시 정의해 단계별 색을 입힌다(index.css .sd-funnel-colored).
 */
export function FunnelBars({ steps, unit = '건', flow }: { steps: Bucket[]; unit?: string; flow?: 'down' | 'right' }) {
  const vars = Object.fromEntries(STAGE_COLORS.map((c, i) => [`--stage-${i + 1}`, c])) as CSSProperties
  return <div className="sd-funnel-colored" style={vars}>
    <FunnelChart data={steps.map(s => ({ label: s.label, value: s.count }))} unit={unit} flow={flow} />
  </div>
}

// ── 갈래 퍼널(비교과) — 두 단계를 지난 뒤 결과가 두 갈래로 나뉜다 ─────────────
/**
 * ztd 퍼널은 한 줄로만 이어지므로 직접 그린다. 막대는 파랑 한 색, 흐름 띠는 연한 파랑.
 * 갈래 두 막대는 같은 줄에 놓고 이름은 막대 바로 아래에 쓴다.
 * 갈래 합이 앞 단계보다 작으면 그 차이(결과 대기)는 띠가 이어지지 않는 가운데 빈 곳으로 남는다.
 */
export function BranchFunnel({ steps, branches, unit = '건', pendingLabel = '결과 대기' }: {
  steps: Bucket[]; branches: [Bucket, Bucket]; unit?: string; pendingLabel?: string
}) {
  const W = 640, X0 = 96, X1 = 584, PW = X1 - X0, CX = (X0 + X1) / 2, BAR = 30, GAP = 46
  const max = Math.max(1, ...steps.map(s => s.count), ...branches.map(b => b.count))
  const width = (v: number, cap = PW) => Math.min(cap, Math.max(4, (v / max) * PW))
  const rate = (a: number, b: number) => b > 0 ? `${Math.round((a / b) * 100)}%` : '—'
  const rows = steps.map((s, i) => ({ ...s, y: i * (BAR + GAP), w: width(s.count) }))
  const last = rows[rows.length - 1]
  const by = rows.length * (BAR + GAP)
  const half = PW / 2 - 12
  const br = branches.map((b, i) => ({ ...b, cx: CX + (i === 0 ? -1 : 1) * (PW / 4), w: width(b.count, half) }))
  // 마지막 단계 아래 가장자리를 갈래 몫만큼 왼쪽·오른쪽 끝에서 잘라 띠를 잇는다.
  const lx = CX - last.w / 2, rx = CX + last.w / 2
  const share = (v: number) => last.count > 0 ? (v / last.count) * last.w : 0
  const pending = Math.max(0, last.count - branches[0].count - branches[1].count)
  const H = by + BAR + 44
  const band = (x1: number, x2: number, y1: number, x3: number, x4: number, y2: number) =>
    `M${x1},${y1} L${x2},${y1} L${x4},${y2} L${x3},${y2} Z`
  const summary = [...steps, ...branches].map(s => `${s.label} ${fmt(s.count)}${unit}`).join(', ')
  return (
    <svg className="sd-branch-funnel" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={summary}>
      {rows.slice(1).map((r, i) => {
        const p = rows[i]
        return <g key={`band-${r.key}`}>
          <path className="sd-bf-band" d={band(CX - p.w / 2, CX + p.w / 2, p.y + BAR, CX - r.w / 2, CX + r.w / 2, r.y)} />
          <text className="sd-bf-rate" x={W - 4} y={p.y + BAR + GAP / 2 + 4} textAnchor="end">{rate(r.count, p.count)}</text>
        </g>
      })}
      {br.map((b, i) => {
        const [x1, x2] = i === 0 ? [lx, lx + share(b.count)] : [rx - share(b.count), rx]
        return b.count > 0 && <path key={`bb-${b.key}`} className="sd-bf-band"
          d={band(x1, x2, last.y + BAR, b.cx - b.w / 2, b.cx + b.w / 2, by)} />
      })}
      {rows.map(r => <g key={r.key}>
        <text className="sd-bf-label" x={X0 - 12} y={r.y + 13} textAnchor="end">{r.label}</text>
        <text className="sd-bf-count" x={X0 - 12} y={r.y + 28} textAnchor="end">{fmt(r.count)}{unit}</text>
        <rect className="sd-bf-bar" x={CX - r.w / 2} y={r.y} width={r.w} height={BAR} rx={6} />
      </g>)}
      {br.map(b => <g key={b.key}>
        <rect className="sd-bf-bar" x={b.cx - b.w / 2} y={by} width={b.w} height={BAR} rx={6} />
        <text className="sd-bf-label" x={b.cx} y={by + BAR + 18} textAnchor="middle">{b.label}</text>
        <text className="sd-bf-count" x={b.cx} y={by + BAR + 35} textAnchor="middle">
          {fmt(b.count)}{unit} · {last.label} 대비 {rate(b.count, last.count)}</text>
      </g>)}
      {pending > 0 && <text className="sd-bf-count" x={CX} y={last.y + BAR + GAP / 2 + 4} textAnchor="middle">
        {pendingLabel} {fmt(pending)}{unit}</text>}
    </svg>
  )
}

// ── KPI 타일 ────────────────────────────────────────────────────────────────
export function StatTile({ label, value, unit, detail }: { label: string; value: number | string; unit?: string; detail?: string }) {
  return (
    <div className="sd-tile">
      <span className="sd-tile-label">{label}</span>
      <strong className="sd-tile-value">{typeof value === 'number' ? fmt(value) : value}{unit && <em>{unit}</em>}</strong>
      {detail && <small className="sd-tile-detail">{detail}</small>}
    </div>
  )
}

export function monthTable(ms: MonthSeries, labels: string[]): TableTwin {
  return { head: ['월', ...labels], rows: ms.months.map((m, i) => [m, ...ms.series.map(s => s.values[i])]) }
}
export function bucketTable(items: Bucket[], head = ['구분', '건수']): TableTwin {
  return { head, rows: items.map(b => [b.label, b.count]) }
}
