import { useEffect, useRef, useState } from 'react'
import { PopupCard, center, type Position } from '../../shared/PopupStage'
import { api, apiResponse } from '../../shared/api'
import { PageTitle } from '../components/PageCrumb'
import './PortalContent.css'

const portals = {
  board: ['게시판관리', 'notice', '공지 게시판'],
  promotion: ['홍보게시판', 'promo', '홍보게시판'],
  banner: ['배너관리', 'banners', '배너'],
  popup: ['팝업관리', 'popups', '팝업'],
} as const
const initial = {
  title: '', body: '', image: '', href: '', active: false,
  sortOrder: 0, expectedVersion: 0,
}
type Item = Partial<Position> & typeof initial & { id?: string; startsAt: string | null; endsAt: string | null }
type List = { items: Item[]; totalCount: number }

export default function PortalContent({ kind }: { kind: keyof typeof portals }) {
  const [heading, plusPath, plusLabel] = portals[kind]
  const media = kind === 'banner' || kind === 'popup'
  const url = '/system/content/' + kind
  const [page, setPage] = useState(1)
  const [revision, refresh] = useState(0)
  const [list, setList] = useState<List>()
  const [draft, edit] = useState<Item>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const attempt = useRef({ payload: '', key: '' })
  const form = useRef<HTMLFormElement>(null)

  useEffect(() => {
    let current = true
    setList(undefined)
    setError('')
    api<List>(url + '?page=' + page)
      .then(data => { if (current) setList(data) })
      .catch(e => { if (current) setError(e.message) })
    return () => { current = false }
  }, [url, page, revision])

  function start(item: Item) {
    attempt.current = { payload: '', key: '' }
    setMessage('')
    setError('')
    edit(item)
    requestAnimationFrame(() => form.current?.querySelector('input')?.focus())
  }

  async function upload(file: File) {
    setBusy(true)
    setError('')
    try {
      const result = await api<{ image: string }>('/system/popup-images', {
        method: 'POST', body: file, headers: { 'Content-Type': file.type },
      })
      edit(current => current && { ...current, image: result.image })
    } catch (e) {
      setError(e instanceof Error ? e.message : '이미지를 올리지 못했습니다.')
    } finally { setBusy(false) }
  }

  async function save() {
    if (!draft || busy) return
    const { id, ...fields } = draft
    const payload = JSON.stringify(fields)
    if (attempt.current.payload !== payload) attempt.current = { payload, key: crypto.randomUUID() }
    setBusy(true)
    setError('')
    try {
      await api(id ? url + '/' + encodeURIComponent(id) : url, {
        method: id ? 'PUT' : 'POST', body: payload,
        headers: id ? {} : { 'Idempotency-Key': attempt.current.key },
      })
      setMessage('드림캐치 학생 포털에 저장했습니다.')
      edit(undefined)
      refresh(n => n + 1)
    } catch (e) {
      setError(e instanceof Error ? e.message : '저장에 실패했습니다.')
    } finally {
      setBusy(false)
    }
  }

  return <div className="admin-page portal-content">
    <header className="admin-page-head"><PageTitle>{heading}</PageTitle></header>
    <section className="pc-toolbar">
      <div><strong>드림캐치 학생 포털</strong><p>학생 홈에 표시됩니다. 게시 기간은 한국 시간 기준이며 종료일을 포함합니다.</p></div>
      <button className="admin-btn admin-btn-primary" disabled={!!draft} onClick={() => start({ ...initial, startsAt: null, endsAt: null })}>새로 등록</button>
    </section>
    {message && <p role="status">{message}</p>}
    {draft && <form ref={form} onSubmit={e => { e.preventDefault(); void save() }}>
      <fieldset disabled={busy}>
        <legend>{draft.id ? '수정' : '새로 등록'}</legend>
        <label>{media ? '이미지 설명' : '제목'}<input required maxLength={150} value={draft.title} onChange={e => edit({ ...draft, title: e.target.value })} /></label>
        {media ? <>
          {kind === 'popup' && <label>팝업 이미지 업로드<input type="file" accept="image/png,image/jpeg,image/webp,image/gif"
            onChange={e => { const file = e.target.files?.[0]; if (file) void upload(file); e.target.value = '' }} /></label>}
          <label>등록된 이미지 경로<input required maxLength={500} placeholder="/pop01.png" value={draft.image} onChange={e => edit({ ...draft, image: e.target.value })} /></label>
          <label>학생 포털 연결 경로<input required maxLength={500} placeholder="/jobs/notices" value={draft.href} onChange={e => edit({ ...draft, href: e.target.value })} /></label>
          {/^\/[-\w./]+\.(png|jpe?g|gif|webp)$/i.test(draft.image) && !draft.image.includes('//') && !draft.image.includes('..') &&
            (kind === 'popup' ? <Layout cached={list} key={draft.image} draft={draft} apply={pos => edit({ ...draft, ...pos })} /> :
            <img className="pc-preview"  src={draft.image} alt={draft.title || '이미지 미리보기'} />)}
        </> : <label>본문<textarea rows={7} maxLength={5000} required value={draft.body} onChange={e => edit({ ...draft, body: e.target.value })} /></label>}
        <div className="pc-options">
          <label>게시 시작일<input type="date" value={draft.startsAt ?? ''} onChange={e => edit({ ...draft, startsAt: e.target.value || null })} /></label>
          <label>게시 종료일<input type="date" min={draft.startsAt ?? ''} value={draft.endsAt ?? ''} onChange={e => edit({ ...draft, endsAt: e.target.value || null })} /></label>
          <label>표시 순서<input type="number" required value={draft.sortOrder} onChange={e => edit({ ...draft, sortOrder: Number(e.target.value) })} /></label>
          <label><input type="checkbox" checked={draft.active} onChange={e => edit({ ...draft, active: e.target.checked })} /> 공개</label>
        </div>
        <div className="pc-options">
          <button className="admin-btn admin-btn-primary">저장</button>
          <button type="button" className="admin-btn admin-btn-ghost" onClick={() => { edit(undefined); refresh(n => n + 1) }}>취소</button>
        </div>
      </fieldset>
    </form>}
    {error && <p role="alert">{error} <button className="admin-btn admin-btn-ghost" onClick={() => refresh(n => n + 1)}>다시 조회</button></p>}
    {!list && !error && <p role="status">불러오는 중…</p>}
    {list && <>
      <table className="dc-list-table data-table">
        <thead><tr><th>순서</th><th>{media ? '이미지 설명' : '제목'}</th><th>게시 기간</th><th>공개 설정</th><th>관리</th></tr></thead>
        <tbody>{list.items.map(row => <tr key={row.id}><td>{row.sortOrder}</td><td>{row.title}</td>
          <td>{row.startsAt || '제한 없음'} ~ {row.endsAt || '제한 없음'}</td><td>{row.active ? '공개' : '비공개'}</td>
          <td><button className="admin-btn admin-btn-ghost" disabled={!!draft} onClick={() => start(row)}>수정</button></td></tr>)}
          {!list.items.length && <tr><td colSpan={5}>등록된 항목이 없습니다.</td></tr>}</tbody>
      </table>
      <div className="pagination"><button className="admin-btn admin-btn-ghost" disabled={!!draft || page === 1} onClick={() => setPage(page - 1)}>이전</button>
        {page}페이지 · 총 {list.totalCount}건
        <button className="admin-btn admin-btn-ghost" disabled={!!draft || page * 20 >= list.totalCount} onClick={() => setPage(page + 1)}>다음</button></div>
    </>}
    <section className="pc-toolbar">
      <div><strong>Plus 포털</strong><p>Plus 운영자 계정으로 별도 관리합니다.</p></div>
      <div className="pc-options">
        {kind === 'board' && <a className="admin-btn admin-btn-ghost" target="_blank" rel="noopener noreferrer" href="/plus/admin/reviews">Plus 참여후기 관리 ↗</a>}
        <a className="admin-btn admin-btn-ghost" target="_blank" rel="noopener noreferrer" href={'/plus/admin/' + plusPath}>Plus {plusLabel} 관리 ↗</a>
      </div>
    </section>
  </div>
}

function usePreview(path: string) {
  const [image, set] = useState('')
  useEffect(() => {
    let active = true, url = ''
    if (!path.startsWith('/api/v1/popup-images/')) set(path)
    else apiResponse('/system/popup-images/' + path.split('/').pop())
      .then(r => r.blob()).then(blob => {
        if (active) { url = URL.createObjectURL(blob); set(url) }
      }).catch(() => set('error'))
    return () => { active = false; if (url) URL.revokeObjectURL(url) }
  }, [path])
  return image
}

function Existing({ row }: { row: Item }) {
  const image = usePreview(row.image)
  return image === 'error' ? <p role="alert">{row.title} 이미지 조회 실패</p> :
    image ? <PopupCard item={{ ...row, image }} /> : null
}

function Layout({ draft, apply, cached }: { cached?: List; draft: Item; apply: (pos: Position) => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const [pos, set] = useState(center)
  const [others, show] = useState<Item[]>([])
  const image = usePreview(draft.image)
  const [error, fail] = useState('')
  const [loading, wait] = useState(false)
  async function open() {
    wait(true)
    fail('')
    try {
      const rows: Item[] = []
      for (let page = 1; ; page++) {
        const data = cached && cached.totalCount === cached.items.length ? cached : await api<List>('/system/content/popup?page=' + page)
        rows.push(...data.items)
        if (!data.items.length || rows.length >= data.totalCount) break
      }
      show(rows.filter(row => row.id !== draft.id))
      set({ posX: draft.posX ?? 5000, posY: draft.posY ?? 5000, widthPx: draft.widthPx ?? 340 })
      ref.current?.showModal()
    } catch { fail('등록된 팝업을 불러오지 못했습니다.') }
    finally { wait(false) }
  }
  if (image === 'error') return <p role="alert">이미지를 불러오지 못했습니다.</p>
  return <>
    {image && <img className="pc-preview" src={image} alt={draft.title} />}
    <button type="button" disabled={!image || loading} onClick={open} className="admin-btn admin-btn-primary">팝업 위치 편집</button>
    {error && <p role="alert">{error}</p>}
    <dialog ref={ref} className="dc-popup-stage" aria-label="팝업 위치 편집" onClose={() => show([])}>
      <div className="dc-popup-area">
        {others.map(row => <Existing key={row.id} row={row} />)}
        <PopupCard item={{ ...pos, image, title: draft.title }} move={set} />
      </div>
      <div className="dc-popup-tools">
        <span>이미지를 끌어 이동 · 기존 {others.length}개</span>
        {(['posX','posY','widthPx'] as const).map((key,i) => <label key={key}>{['가로','세로','폭'][i]}
          <input type="range" min={i === 2 ? 180 : 0} max={i === 2 ? 1200 : 10000}
            value={pos[key]} onChange={e => set({ ...pos, [key]: +e.target.value })} /></label>)}
        <button type="button" onClick={() => ref.current?.close()}>취소</button>
        <button type="button" onClick={() => { apply(pos); ref.current?.close() }}>위치 적용</button>
      </div>
    </dialog>
  </>
}
