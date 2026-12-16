import './AttendanceWeek.css'

// 이번 주(월~일) 출석 칸 — 학생 퀘스트 보드(/v2/growth/quest)와 교직원 학생상세 「성장·퀘스트」 탭 공용.
// 연속 출석 카드(StudentStatCards renderFooter) 아래에 붙는다. 날짜는 KST 'YYYY-MM-DD' 문자열.

const DAYS = ['월', '화', '수', '목', '금', '토', '일']

/** today 가 속한 주의 7일과, 그 주가 지난달에 걸치면 그 달('YYYY-MM') */
export function attendanceWeek(today: string) {
  const [year, month, day] = today.split('-').map(Number)
  const monday = new Date(Date.UTC(year, month - 1, day))
  monday.setUTCDate(monday.getUTCDate() - (monday.getUTCDay() + 6) % 7)
  const week = Array.from({ length: 7 }, (_, index) => {
    const date = new Date(monday)
    date.setUTCDate(date.getUTCDate() + index)
    return date.toISOString().slice(0, 10)
  })
  const previousMonth = week[0].slice(0, 7) !== today.slice(0, 7) ? week[0].slice(0, 7) : null
  return { week, previousMonth }
}

/** dates = 이번 달 출석일(null 이면 아직 모름), previousDates = 지난달 출석일(null 이면 모름) */
export default function AttendanceWeek({ today, dates, previousDates }: { today: string; dates: string[] | null; previousDates: string[] | null }) {
  const { week } = attendanceWeek(today)
  const monthKey = today.slice(0, 7)
  return (
    <ol className="att-week" aria-label="이번 주 출석 현황">
      {week.map((date, index) => {
        const known = dates !== null && (date.slice(0, 7) === monthKey || previousDates !== null)
        const checked = (dates ?? []).includes(date) || (previousDates ?? []).includes(date)
        const future = date > today
        const status = future ? '예정' : !known ? '조회 중 또는 조회 불가' : checked ? '출석 완료' : '미출석'
        return <li key={date} className={checked ? 'is-checked' : future ? 'is-future' : ''} aria-label={`${date} ${status}`} aria-current={date === today ? 'date' : undefined}>
          <span>{DAYS[index]}</span>
          <b aria-hidden="true">{checked ? '✓' : !known && !future ? '·' : Number(date.slice(-2))}</b>
        </li>
      })}
    </ol>
  )
}
