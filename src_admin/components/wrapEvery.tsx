/**
 * 표 셀 줄바꿈 공용 함수(2026-12-15 사용자 지시 — 비교과 신청자·선발자 표에서 시작, 2026-12-16 채용 지원자 표로 확장).
 * 학과명은 10글자마다, 대학명은 앞 5글자 뒤에서 한 번만 바꾼다(`once` — 「글로컬첨단 / 과학기술대학」, 끝 한 글자만 따로 떨어지지 않게).
 * 셀이 flex column 이라 조각마다 요소를 두면 줄 간격(gap)이 벌어진다 — 한 덩어리 안에서 줄을 바꾼다(.admin-major-wrap: pre-line).
 */
export function wrapEvery(text: string | null | undefined, n: number, once = false) {
  if (!text) return text
  if (once) {
    const chars = Array.from(text)
    return chars.length > n ? <span className="admin-major-wrap">{chars.slice(0, n).join('') + '\n' + chars.slice(n).join('')}</span> : text
  }
  const parts = Array.from(text).reduce<string[]>((acc, ch, i) => {
    if (i % n === 0) acc.push('')
    acc[acc.length - 1] += ch
    return acc
  }, [])
  return <span className="admin-major-wrap">{parts.join('\n')}</span>
}

/** 학과명 표시 — 10글자마다 줄을 바꾼다. 학과를 보여 주는 표는 이것을 쓴다. */
export const wrapDept = (text: string | null | undefined) => wrapEvery(text, 10)
