import { LuCalendarDays, LuChevronLeft, LuChevronRight, LuClock, LuSettings2 } from 'react-icons/lu'
import { useMemo, useState } from 'react'
import { getActiveCounselor, getActiveCounselorId } from '../data/counselors'
import {
  SCHEDULE_HOURS, dateGrid, getAvailability, getDateOverride, gridToRanges, sameGrid,
  saveDateGrid, saveWeekdayGrid, weekdayGrid, weekdayOfDate, type HourGrid,
} from '../data/availability'
import { WEEKDAY_LABEL, WEEKDAY_ORDER, type WeekdayKey } from '../data/schema/availability'
import AdminModal from '../components/AdminModal'
import './SettingsAvailability.css'

// 현행 드림캐치 「상담스케줄」(CoMc030L)·「스케줄 등록」 팝업을 옮겼다(2026-12-08, handoff 0036).
// 주간 기본 = 요일 × 시간(가능/불가능 + 1시간당 인원)을 여러 요일에 한 번에, 날짜별 설정 = 그 날짜만 덮어쓰기.

const pad = (value: number) => String(value).padStart(2, '0')
const isoOf = (day: Date) => `${day.getFullYear()}-${pad(day.getMonth() + 1)}-${pad(day.getDate())}`
const shortDate = (iso: string) => `${Number(iso.slice(5, 7))}/${Number(iso.slice(8, 10))}`
const longDate = (iso: string) => `${iso.slice(0, 4)}.${iso.slice(5, 7)}.${iso.slice(8, 10)}`
const mondayOf = (day: Date) => { const result = new Date(day.getFullYear(), day.getMonth(), day.getDate()); result.setDate(result.getDate() - ((result.getDay() + 6) % 7)); return result }
const weekDates = (monday: Date) => Array.from({ length: 7 }, (_, index) => isoOf(new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + index)))
const hourLabel = (hour: number) => `${pad(hour)}:00 ~ ${pad(hour + 1)}:00`
const CAPACITY_OPTIONS = Array.from({ length: 20 }, (_, index) => index + 1)

/** 구간 요약 — 「09:00–12:00 · 2명」. */
function RangeList({ grid, empty }: { grid: HourGrid; empty: string }) {
  const ranges = gridToRanges(grid)
  if (ranges.length === 0) return <p className="sched-none">{empty}</p>
  return <ul className="sched-ranges">{ranges.map(range => <li key={range.start}>{range.start}–{range.end} <b>{range.capacity}명</b></li>)}</ul>
}

type Editor =
  | { mode: 'weekday'; selected: WeekdayKey[] }
  | { mode: 'date'; dates: string[]; selected: string[] }

export default function SettingsAvailability() {
  const counselor = getActiveCounselor()
  const counselorId = getActiveCounselorId()
  // 저장하면 스토어(PUT 응답)가 바뀐다 — 새로고침 없이 다시 그리기만 한다.
  const [, setRevision] = useState(0)
  const today = isoOf(new Date())
  const [monday, setMonday] = useState(() => mondayOf(new Date()))
  const dates = useMemo(() => weekDates(monday), [monday])
  const [editor, setEditor] = useState<Editor | null>(null)
  const noDefault = getAvailability(counselorId).length === 0

  const openDates = (selected: string[]) => setEditor({ mode: 'date', dates, selected })
  const futureDates = dates.filter(date => date >= today)

  return (
    <div className="admin-page sched-page">
      <header className="admin-page-head">
        <div>
          <h1 className="admin-page-title">가능 시간대</h1>
          <p className="admin-page-desc">
            {counselor.name} · 요일별 기본 상담 시간을 정하고, 특정 날짜만 다르게 받을 수 있습니다. 학생 상담 신청과 신청 접수함이 이 시간을 따릅니다.
          </p>
        </div>
      </header>

      <section className="admin-card">
        <div className="admin-card-head">
          <h2><LuClock /> 주간 기본 시간</h2>
          <button type="button" className="admin-btn admin-btn-primary" onClick={() => setEditor({ mode: 'weekday', selected: [1, 2, 3, 4, 5] })}>
            <LuSettings2 /> 예약 기본 설정
          </button>
        </div>
        {noDefault && (
          <p className="admin-form-hint admin-form-hint-warn">
            주간 기본 시간이 없어 지금은 날짜별로 정한 날을 빼고 모든 요일·시간에 1시간당 1명씩 신청을 받습니다.
          </p>
        )}
        <ul className="sched-weekdays">
          {WEEKDAY_ORDER.map(weekday => (
            <li key={weekday}>
              <span className={`sched-day-badge${weekday === 0 ? ' is-sun' : weekday === 6 ? ' is-sat' : ''}`}>{WEEKDAY_LABEL[weekday]}</span>
              <RangeList grid={weekdayGrid(counselorId, weekday)} empty="상담 없음" />
              <button type="button" className="admin-btn admin-btn-ghost sm" onClick={() => setEditor({ mode: 'weekday', selected: [weekday] })}>수정</button>
            </li>
          ))}
        </ul>
      </section>

      <section className="admin-card">
        <div className="admin-card-head">
          <h2><LuCalendarDays /> 주간 일정</h2>
          <div className="sched-week-nav">
            <button type="button" className="admin-btn admin-btn-ghost sm" aria-label="지난주" onClick={() => setMonday(current => new Date(current.getFullYear(), current.getMonth(), current.getDate() - 7))}><LuChevronLeft /> 지난주</button>
            <strong>{longDate(dates[0])} ~ {longDate(dates[6])}</strong>
            <button type="button" className="admin-btn admin-btn-ghost sm" aria-label="다음주" onClick={() => setMonday(current => new Date(current.getFullYear(), current.getMonth(), current.getDate() + 7))}>다음주 <LuChevronRight /></button>
            <button type="button" className="admin-btn admin-btn-ghost sm" onClick={() => setMonday(mondayOf(new Date()))}>이번 주</button>
            <button type="button" className="admin-btn admin-btn-primary sm" disabled={futureDates.length === 0} onClick={() => openDates(futureDates)}>
              <LuSettings2 /> 이 주 설정
            </button>
          </div>
        </div>
        <div className="sched-week">
          {dates.map(date => {
            const weekday = weekdayOfDate(date)
            const past = date < today
            const override = getDateOverride(counselorId, date)
            return (
              <div key={date} className={`sched-week-day${past ? ' is-past' : ''}${date === today ? ' is-today' : ''}${override ? ' is-override' : ''}`}>
                <header>
                  <span className={weekday === 0 ? 'is-sun' : weekday === 6 ? 'is-sat' : ''}>{WEEKDAY_LABEL[weekday]} <small>{shortDate(date)}</small></span>
                  {!past && <button type="button" className="sched-day-set" onClick={() => openDates([date])}>설정</button>}
                </header>
                {override && <em className="sched-override-tag">날짜별 설정</em>}
                {past ? <p className="sched-none">지난 날짜</p> : <RangeList grid={dateGrid(counselorId, date)} empty={noDefault && !override ? '1명씩 신청 가능' : '상담 없음'} />}
              </div>
            )
          })}
        </div>
        <p className="admin-form-hint">「설정」으로 그 날짜만 시간·인원을 바꿉니다. 바꾼 날짜는 「날짜별 설정」으로 표시되고, 설정 창에서 주간 기본으로 되돌릴 수 있습니다.</p>
      </section>

      {editor && (
        <ScheduleEditor
          counselorId={counselorId}
          editor={editor}
          today={today}
          onClose={() => setEditor(null)}
          onSaved={() => { setRevision(value => value + 1); setEditor(null) }}
        />
      )}
    </div>
  )
}

function ScheduleEditor({ counselorId, editor, today, onClose, onSaved }: {
  counselorId: string; editor: Editor; today: string; onClose: () => void; onSaved: () => void
}) {
  const weekdayMode = editor.mode === 'weekday'
  const [selected, setSelected] = useState<string[]>(() => editor.selected.map(String))
  const gridFor = (key: string) => weekdayMode ? weekdayGrid(counselorId, Number(key) as WeekdayKey) : dateGrid(counselorId, key)
  const [grid, setGrid] = useState<HourGrid>(() => gridFor(String(editor.selected[0])))
  const [bulk, setBulk] = useState(1)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const options = weekdayMode
    ? WEEKDAY_ORDER.map(weekday => ({ key: String(weekday), label: `${WEEKDAY_LABEL[weekday]}요일`, disabled: false }))
    : editor.dates.map(date => ({ key: date, label: `${shortDate(date)} (${WEEKDAY_LABEL[weekdayOfDate(date)]})`, disabled: date < today }))
  // 고른 요일·날짜의 지금 설정이 서로 다르면 저장하면 이 표로 통일된다는 것을 미리 알린다.
  const mixed = selected.length > 1 && selected.some(key => !sameGrid(gridFor(key), gridFor(selected[0])))
  const overridden = weekdayMode ? [] : selected.filter(date => getDateOverride(counselorId, date))

  const toggle = (key: string) => setSelected(current => current.includes(key) ? current.filter(item => item !== key) : [...current, key])
  const setCell = (index: number, patch: Partial<HourGrid[number]>) => setGrid(current => current.map((cell, position) => position === index ? { ...cell, ...patch } : cell))
  const run = async (action: () => Promise<void>) => {
    if (saving) return
    setSaving(true); setError('')
    try { await action(); onSaved() }
    catch (e) { setError((e as Error).message); setSaving(false) }
  }
  const save = () => {
    if (selected.length === 0) { setError(weekdayMode ? '적용할 요일을 선택해 주세요.' : '적용할 날짜를 선택해 주세요.'); return }
    void run(() => weekdayMode
      ? saveWeekdayGrid(counselorId, selected.map(Number) as WeekdayKey[], grid)
      : saveDateGrid(counselorId, [...selected].sort(), grid))
  }

  return (
    <AdminModal title={weekdayMode ? '예약 기본 설정' : '날짜별 상담 시간 설정'} onClose={onClose} size="lg" className="sched-modal">
      <div className="sched-form">
        <div className="sched-form-row">
          <span className="sched-form-label">{weekdayMode ? '적용 요일' : '적용 날짜'}</span>
          <div className="sched-chip-group">
            {options.map(option => (
              <label key={option.key} className={`sched-chip${selected.includes(option.key) ? ' is-on' : ''}${option.disabled ? ' is-disabled' : ''}`}>
                <input type="checkbox" checked={selected.includes(option.key)} disabled={option.disabled || saving} onChange={() => toggle(option.key)} />
                {option.label}
              </label>
            ))}
            {weekdayMode && (
              <span className="sched-chip-quick">
                <button type="button" onClick={() => setSelected(['1', '2', '3', '4', '5'])}>평일</button>
                <button type="button" onClick={() => setSelected(WEEKDAY_ORDER.map(String))}>전체</button>
              </span>
            )}
          </div>
        </div>
        {mixed && <p className="admin-form-hint admin-form-hint-warn">선택한 {weekdayMode ? '요일' : '날짜'}의 지금 시간이 서로 다릅니다. 저장하면 모두 아래 표대로 바뀝니다.</p>}

        <div className="sched-bulk">
          <span>일괄</span>
          <button type="button" className="admin-btn admin-btn-ghost sm" onClick={() => setGrid(current => current.map(cell => ({ ...cell, open: true })))}>전체 가능</button>
          <button type="button" className="admin-btn admin-btn-ghost sm" onClick={() => setGrid(current => current.map(cell => ({ ...cell, open: false })))}>전체 불가능</button>
          <span className="sched-bulk-cap">
            인원
            <select value={bulk} onChange={event => setBulk(Number(event.target.value))} aria-label="일괄 인원">
              {CAPACITY_OPTIONS.map(value => <option key={value} value={value}>{value}명</option>)}
            </select>
            <button type="button" className="admin-btn admin-btn-ghost sm" onClick={() => setGrid(current => current.map(cell => ({ ...cell, capacity: bulk })))}>모든 시간에 적용</button>
          </span>
        </div>

        <table className="sched-grid">
          <thead><tr><th>상담 시간</th><th>상담 가능</th><th>1시간당 인원</th></tr></thead>
          <tbody>
            {SCHEDULE_HOURS.map((hour, index) => {
              const cell = grid[index]
              return (
                <tr key={hour} className={cell.open ? 'is-open' : ''}>
                  <th scope="row">{hourLabel(hour)}</th>
                  <td>
                    <div className="sched-toggle" role="radiogroup" aria-label={`${hourLabel(hour)} 상담 가능 여부`}>
                      <button type="button" role="radio" aria-checked={cell.open} className={cell.open ? 'is-on' : ''} onClick={() => setCell(index, { open: true })}>가능</button>
                      <button type="button" role="radio" aria-checked={!cell.open} className={!cell.open ? 'is-off' : ''} onClick={() => setCell(index, { open: false })}>불가능</button>
                    </div>
                  </td>
                  <td>
                    <select value={cell.capacity} disabled={!cell.open} onChange={event => setCell(index, { capacity: Number(event.target.value) })} aria-label={`${hourLabel(hour)} 인원`}>
                      {CAPACITY_OPTIONS.map(value => <option key={value} value={value}>{value}명</option>)}
                    </select>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>

        {error && <p role="alert" className="admin-form-hint admin-form-hint-warn">{error}</p>}
        <footer className="sched-modal-foot">
          {overridden.length > 0 && (
            <button type="button" className="admin-btn admin-btn-danger-ghost" disabled={saving} onClick={() => void run(() => saveDateGrid(counselorId, overridden, null))}>
              주간 기본으로 되돌리기 ({overridden.length})
            </button>
          )}
          <span className="sched-modal-foot-gap" />
          <button type="button" className="admin-btn admin-btn-ghost" onClick={onClose}>닫기</button>
          <button type="button" className="admin-btn admin-btn-primary" disabled={saving || selected.length === 0} onClick={save}>
            {saving ? '저장 중…' : '저장'}
          </button>
        </footer>
      </div>
    </AdminModal>
  )
}
