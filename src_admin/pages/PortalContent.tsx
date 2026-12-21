import { useEffect, useRef, useState } from 'react'
import { PopupCard, center, type Position } from '../../shared/PopupStage'
import { api, apiResponse } from '../../shared/api'
import { PageTitle } from '../components/PageCrumb'
import './PortalContent.css'

// 팝업관리(/system/popups) — 학생 포털 팝업(dc.main_popup).
// 2026-12-21 게시판관리·홍보게시판·배너관리(학생 메인 「학교 소식」)는 화면·API 에서 뺐다.
const URL_BASE = '/system/content/popup'
const initial = {
  title: '', image: '', href: '', active: false,
  sortOrder: 0, expectedVersion: 0,
}
type Item = Partial<Position> & typeof initial & { id?: string; startsAt: string | null; endsAt: string | null }
type List = { items: Item[]; totalCount: number }

/** 등록된 팝업 전부(20건씩 끝까지). 첫 페이지에 다 들어 있으면 다시 부르지 않는다. */
async function allPopups(cached?: List): Promise<Item[]> {
  if (cached && cached.totalCount === cached.items.length) return cached.items
  const rows: Item[] = []
  for (let page = 1; ; page++) {
    const data = await api<List>(URL_BASE + '?page=' + page)
    rows.push(...data.items)
    if (!data.items.length || rows.length >= data.totalCount) break
  }
  return rows
}

export default function PortalContent() {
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
    api<List>(URL_BASE + '?page=' + page)
      .then(data => { if (current) setList(data) })
      .catch(e => { if (current) setError(e.message) })
    return () => { current = false }
  }, [page, revision])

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
      await api(id ? URL_BASE + '/' + encodeURIComponent(id) : URL_BASE, {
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
    <header className="admin-page-head"><PageTitle>팝업관리</PageTitle></header>
    <section className="pc-toolbar">
      <div><strong>드림캐치 학생 포털</strong><p>학생 홈에 표시됩니다. 게시 기간은 한국 시간 기준이며 종료일을 포함합니다.</p></div>
      <div className="pc-options">
        <BulkLayout cached={list} disabled={!!draft || !list?.totalCount}
          done={text => { setMessage(text); refresh(n => n + 1) }} />
        <button className="admin-btn admin-btn-primary" disabled={!!draft} onClick={() => start({ ...initial, startsAt: null, endsAt: null })}>새로 등록</button>
      </div>
    </section>
    {message && <p role="status">{message}</p>}
    {draft && <form ref={form} onSubmit={e => { e.preventDefault(); void save() }}>
      <fieldset disabled={busy}>
        <legend>{draft.id ? '수정' : '새로 등록'}</legend>
        <label>이미지 설명<input required maxLength={150} value={draft.title} onChange={e => edit({ ...draft, title: e.target.value })} /></label>
        <label>팝업 이미지 업로드<input type="file" accept="image/png,image/jpeg,image/webp,image/gif"
          onChange={e => { const file = e.target.files?.[0]; if (file) void upload(file); e.target.value = '' }} /></label>
        <label>등록된 이미지 경로<input required maxLength={500} placeholder="/pop01.png" value={draft.image} onChange={e => edit({ ...draft, image: e.target.value })} /></label>
        <label>학생 포털 연결 경로<input required maxLength={500} placeholder="/jobs/notices" value={draft.href} onChange={e => edit({ ...draft, href: e.target.value })} /></label>
        {/^\/[-\w./]+\.(png|jpe?g|gif|webp)$/i.test(draft.image) && !draft.image.includes('//') && !draft.image.includes('..') &&
          <Layout cached={list} key={draft.image} draft={draft} apply={pos => edit({ ...draft, ...pos })} />}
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
        <thead><tr><th>순서</th><th>이미지 설명</th><th>게시 기간</th><th>공개 설정</th><th>관리</th></tr></thead>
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
        <a className="admin-btn admin-btn-ghost" target="_blank" rel="noopener noreferrer" href="/plus/admin/popups">Plus 팝업 관리 ↗</a>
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

/** 등록된 팝업 한 장. move 를 주면 끌어서 옮길 수 있다(전체 수정). */
function Existing({ row, move }: { row: Item; move?: (pos: Position) => void }) {
  const image = usePreview(row.image)
  return image === 'error' ? <p role="alert">{row.title} 이미지 조회 실패</p> :
    image ? <PopupCard item={{ ...row, image }} move={move} /> : null
}

function positionOf(row: Item): Position {
  return { posX: row.posX ?? center.posX, posY: row.posY ?? center.posY, widthPx: row.widthPx ?? center.widthPx }
}

function Sliders({ pos, set }: { pos: Position; set: (pos: Position) => void }) {
  return <>{(['posX', 'posY', 'widthPx'] as const).map((key, i) => <label key={key}>{['가로', '세로', '폭'][i]}
    <input type="range" min={i === 2 ? 180 : 0} max={i === 2 ? 1200 : 10000}
      value={pos[key]} onChange={e => set({ ...pos, [key]: +e.target.value })} /></label>)}</>
}

/** 한 건 수정 — 편집 중인 팝업만 옮기고, 나머지는 자리만 보인다. */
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
      show((await allPopups(cached)).filter(row => row.id !== draft.id))
      set(positionOf(draft))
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
        <Sliders pos={pos} set={set} />
        <button type="button" onClick={() => ref.current?.close()}>취소</button>
        <button type="button" onClick={() => { apply(pos); ref.current?.close() }}>위치 적용</button>
      </div>
    </dialog>
  </>
}

/** 전체 수정 — 등록된 팝업을 모두 끌어 옮기고, 바뀐 팝업만 한 건씩 저장한다(각자 버전 검사). */
function BulkLayout({ cached, disabled, done }: { cached?: List; disabled: boolean; done: (message: string) => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const [rows, setRows] = useState<Item[]>([])
  const [moved, setMoved] = useState<Record<string, Position>>({})
  const [selected, select] = useState('')
  const [state, setState] = useState<'' | 'loading' | 'saving'>('')
  const [error, fail] = useState('')

  async function open() {
    setState('loading')
    fail('')
    try {
      const all = await allPopups(cached)
      setRows(all)
      setMoved({})
      select(all[0]?.id ?? '')
      ref.current?.showModal()
    } catch { fail('등록된 팝업을 불러오지 못했습니다.') }
    finally { setState('') }
  }

  const place = (row: Item) => moved[row.id!] ?? positionOf(row)
  const move = (id: string) => (pos: Position) => { select(id); setMoved(m => ({ ...m, [id]: pos })) }
  const current = rows.find(row => row.id === selected)
  const changed = rows.filter(row => moved[row.id!])

  async function save() {
    setState('saving')
    fail('')
    const failed: string[] = []
    for (const row of changed) {
      const { id, ...fields } = row
      try {
        await api(URL_BASE + '/' + encodeURIComponent(id!), { method: 'PUT', body: JSON.stringify({ ...fields, ...moved[id!] }) })
      } catch (e) {
        failed.push(`${row.title}: ${e instanceof Error ? e.message : '저장 실패'}`)
      }
    }
    setState('')
    if (failed.length) { fail(failed.join(' / ')); return }
    ref.current?.close()
    done(`팝업 ${changed.length}개의 위치를 저장했습니다.`)
  }

  return <>
    <button type="button" className="admin-btn admin-btn-ghost" disabled={disabled || state === 'loading'} onClick={open}>전체 수정</button>
    {error && !ref.current?.open && <p role="alert">{error}</p>}
    <dialog ref={ref} className="dc-popup-stage" aria-label="팝업 전체 위치 편집" onClose={() => { setRows([]); fail('') }}>
      <div className="dc-popup-area">
        {/* 순서는 고정한다 — 끄는 중에 DOM 순서가 바뀌면 포인터 캡처가 풀려 드래그가 끊긴다. */}
        {rows.map(row => <Existing key={row.id} row={{ ...row, ...place(row) }} move={move(row.id!)} />)}
      </div>
      <div className="dc-popup-tools">
        <span>모든 팝업을 끌어 이동 · 바뀐 팝업 {changed.length}개</span>
        <label>조정할 팝업
          <select value={selected} onChange={e => select(e.target.value)}>
            {rows.map(row => <option key={row.id} value={row.id}>{row.title}</option>)}
          </select>
        </label>
        {current && <Sliders pos={place(current)} set={move(current.id!)} />}
        {error && <span role="alert">{error}</span>}
        <button type="button" onClick={() => ref.current?.close()}>취소</button>
        <button type="button" disabled={!changed.length || state === 'saving'} onClick={() => void save()}>
          {state === 'saving' ? '저장 중…' : '전체 저장'}
        </button>
      </div>
    </dialog>
  </>
}
