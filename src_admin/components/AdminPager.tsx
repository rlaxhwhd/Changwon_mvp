import { LuChevronLeft, LuChevronRight, LuChevronsLeft, LuChevronsRight } from 'react-icons/lu'
import PageNumbers from '../../shared/components/PageNumbers'

/** 교직원 포털 공통 페이지 이동 줄 — « ‹ 번호 › » 와 「현재 / 전체 페이지 · 총 N건」. total 없이 pages 만 주면 안내 글은 뺀다. */
export default function AdminPager({ page, total, onChange, pageSize = 20, pages = Math.max(1, Math.ceil((total ?? 0) / pageSize)), unit = '건', disabled = false }: {
  page: number
  total?: number
  onChange: (page: number) => void
  pageSize?: number
  pages?: number
  unit?: string
  disabled?: boolean
}) {
  const first = disabled || page <= 1
  const last = disabled || page >= pages
  return <div role="navigation" className="admin-pagination admin-pager" aria-label="목록 페이지">
    <button type="button" className="admin-page-btn" aria-label="첫 페이지" disabled={first} onClick={() => onChange(1)}><LuChevronsLeft /></button>
    <button type="button" className="admin-page-btn" aria-label="이전 페이지" disabled={first} onClick={() => onChange(page - 1)}><LuChevronLeft /></button>
    <PageNumbers page={page} pages={pages} onChange={onChange} disabled={disabled} />
    <button type="button" className="admin-page-btn" aria-label="다음 페이지" disabled={last} onClick={() => onChange(page + 1)}><LuChevronRight /></button>
    <button type="button" className="admin-page-btn" aria-label="마지막 페이지" disabled={last} onClick={() => onChange(pages)}><LuChevronsRight /></button>
    {total !== undefined && <span className="admin-page-info">{page} / {pages} 페이지 · 총 {total.toLocaleString()}{unit}</span>}
  </div>
}
