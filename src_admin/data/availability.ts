import { scheduleOf, saveSchedule, saveScheduleDates, type ScheduleDate, type ScheduleDateSlot } from '../../shared/counselOperationsStore'
import type { AvailabilitySlot, WeekdayKey } from './schema/availability'
export function getAvailability(id: string): AvailabilitySlot[] { return [...scheduleOf(id).available] }

/** 상담을 받을 수 있는 정시(09~17시 시작) — 학생 예약 화면·서버 /counsel-slots 와 같은 범위. */
export const SCHEDULE_HOURS = [9, 10, 11, 12, 13, 14, 15, 16, 17] as const
/** 한 시각의 설정 — 불가능으로 바꿔도 인원은 기억해 둔다(다시 켜면 그대로). */
export type HourSetting = { open: boolean; capacity: number }
/** SCHEDULE_HOURS 순서의 시간 표. */
export type HourGrid = HourSetting[]

const hh = (hour: number) => `${String(hour).padStart(2, '0')}:00`
export function weekdayOfDate(date: string): WeekdayKey {
  const [year, month, day] = date.split('-').map(Number)
  return new Date(year, month - 1, day).getDay() as WeekdayKey
}

/** 그 날짜만 따로 정한 시간(없으면 주간 기본을 따른다). */
export function getDateOverride(id: string, date: string): ScheduleDate | undefined {
  return scheduleOf(id).dates.find(entry => entry.date === date)
}

/** 구간들을 시간 표로 — 서버 판정(구간이 그 1시간을 통째로 덮어야 가능)과 같은 규칙. */
function gridOf(slots: { start: string; end: string; capacity?: number }[]): HourGrid {
  return SCHEDULE_HOURS.map(hour => {
    const covering = slots.find(slot => slot.start <= hh(hour) && slot.end >= hh(hour + 1))
    return covering ? { open: true, capacity: covering.capacity ?? 1 } : { open: false, capacity: 1 }
  })
}
export function weekdayGrid(id: string, weekday: WeekdayKey): HourGrid {
  return gridOf(getAvailability(id).filter(slot => slot.weekday === weekday))
}
/** 그 날짜에 실제로 적용되는 시간 표 — 날짜 설정이 있으면 그것, 없으면 그 요일의 주간 기본. */
export function dateGrid(id: string, date: string): HourGrid {
  const override = getDateOverride(id, date)
  return override ? gridOf(override.slots) : weekdayGrid(id, weekdayOfDate(date))
}

/** 시간 표 → 저장 구간. 인원이 같은 연속 시각은 한 구간으로 묶는다(09~12시 2명). */
export function gridToRanges(grid: HourGrid): ScheduleDateSlot[] {
  const ranges: ScheduleDateSlot[] = []
  grid.forEach((cell, index) => {
    if (!cell.open) return
    const hour = SCHEDULE_HOURS[index]
    const last = ranges[ranges.length - 1]
    if (last && last.end === hh(hour) && last.capacity === cell.capacity) last.end = hh(hour + 1)
    else ranges.push({ start: hh(hour), end: hh(hour + 1), capacity: cell.capacity })
  })
  return ranges
}
export const sameGrid = (a: HourGrid, b: HourGrid) =>
  a.every((cell, index) => cell.open === b[index].open && (!cell.open || cell.capacity === b[index].capacity))

/** 고른 요일들의 주간 기본을 같은 시간 표로 바꾼다. 다른 요일은 그대로 둔다. */
export async function saveWeekdayGrid(id: string, weekdays: WeekdayKey[], grid: HourGrid): Promise<void> {
  const kept = getAvailability(id).filter(slot => !weekdays.includes(slot.weekday))
  const added = weekdays.flatMap(weekday => gridToRanges(grid).map(range => ({ id: crypto.randomUUID(), weekday, ...range })))
  await saveSchedule(id, 'available', [...kept, ...added])
}
/** 고른 날짜들만 이 시간 표로 받는다. grid 가 null 이면 주간 기본으로 되돌린다. */
export async function saveDateGrid(id: string, dates: string[], grid: HourGrid | null): Promise<void> {
  await saveScheduleDates(id, dates, grid ? gridToRanges(grid) : null)
}

/** 그 날짜의 가능 시각(정시)과 1시간당 상담 인원. 서버 판정(check_personal_schedule)과 같은 규칙이다. */
export function getOpenHours(counselorId: string, date: string): { time: string; capacity: number }[] {
  const override = getDateOverride(counselorId, date)
  const weekday = weekdayOfDate(date)
  const slots = override ? override.slots : getAvailability(counselorId).filter(slot => slot.weekday === weekday)
  const hours = new Map<string, number>()
  for (const slot of slots) {
    const from = Number(slot.start.slice(0, 2))
    const to = Number(slot.end.slice(0, 2))
    if (Number.isNaN(from) || Number.isNaN(to)) continue
    for (let hour = from; hour < to; hour += 1) hours.set(hh(hour), slot.capacity ?? 1)
  }
  return [...hours].sort(([a], [b]) => a.localeCompare(b)).map(([time, capacity]) => ({ time, capacity }))
}
export type { AvailabilitySlot }
