import { LuChevronLeft, LuChevronRight } from 'react-icons/lu'
import PageNumbers from '../../shared/components/PageNumbers'

/** 시스템관리자 화면 공통 페이지 이동 줄 — ‹ 번호 › 와 「현재 / 전체 페이지 · 총 N건」. */
export default function AdminPager({ page, total, onChange, pageSize = 20, unit = '건', disabled = false }: {
  page: number
  total: number
  onChange: (page: number) => void
  pageSize?: number
  unit?: string
  disabled?: boolean
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  return <nav className="admin-pagination admin-pager" aria-label="목록 페이지">
    <button type="button" className="admin-page-btn" aria-label="이전 페이지" disabled={disabled || page <= 1} onClick={() => onChange(page - 1)}><LuChevronLeft /></button>
    <PageNumbers page={page} pages={pages} onChange={onChange} disabled={disabled} />
    <button type="button" className="admin-page-btn" aria-label="다음 페이지" disabled={disabled || page >= pages} onClick={() => onChange(page + 1)}><LuChevronRight /></button>
    <span className="admin-page-info">{page} / {pages} 페이지 · 총 {total.toLocaleString()}{unit}</span>
  </nav>
}
