import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { useMember } from './auth'
import { files, type FileDto } from './plusApi'
import { errorText } from './remote'

/* 게시판·관리자 화면이 같이 쓰는 조각 — 현행 마크업(common_search · listPaging · 첨부 목록)을 그대로 옮겼다. */

export function Loading({ error }: { error?: string }) {
  return <div className="content"><div className="cont-no-data"><p className="-pending-tit">{error ?? '불러오는 중입니다.'}</p></div></div>
}

/** 로그인 필요 — 비로그인이면 /login 으로 보내고, 로그인 뒤 원래 화면으로 돌아오게 from 을 넘긴다. */
export function RequireLogin({ children }: { children: ReactNode }) {
  const member = useMember()
  const location = useLocation()
  if (member === undefined) return <Loading />
  if (!member) return <Navigate to="/login" state={{ from: location.pathname }} replace />
  return <>{children}</>
}

/** 운영자 전용 — 현행은 운영자가 아니면 메뉴 자체가 없다. 주소로 들어와도 서버가 403 이고, 화면도 안내만 한다. */
export function RequireOperator({ children }: { children: ReactNode }) {
  const member = useMember()
  const location = useLocation()
  if (member === undefined) return <Loading />
  if (!member) return <Navigate to="/login" state={{ from: location.pathname }} replace />
  if (!member.isOperator) return <Loading error="관리자만 이용할 수 있는 화면입니다." />
  return <>{children}</>
}

const PAGE_GROUP = 10

/** 현행 listPaging — 처음·이전·숫자(10개 묶음)·다음·마지막. */
export function Pager({ page, total, size, onChange }: { page: number; total: number; size: number; onChange: (page: number) => void }) {
  const last = Math.max(1, Math.ceil(total / size))
  const start = Math.floor((page - 1) / PAGE_GROUP) * PAGE_GROUP + 1
  const end = Math.min(last, start + PAGE_GROUP - 1)
  const go = (target: number) => (event: React.MouseEvent) => { event.preventDefault(); onChange(Math.min(last, Math.max(1, target))) }
  const numbers = []
  for (let n = start; n <= end; n += 1) {
    numbers.push(<a key={n} href="#page" onClick={go(n)}><span className={n === page ? 'on' : undefined}>{n}</span></a>)
  }
  return (
    <div className="listPaging" id="paging_bar">
      <a href="#first" className="first" onClick={go(1)}><span className="hide">첫페이지</span></a>
      <a href="#prev" className="prev" onClick={go(start - 1)}><span className="hide">이전페이지</span></a>
      {numbers}
      <a href="#next" className="next" onClick={go(end + 1)}><span className="hide">다음페이지</span></a>
      <a href="#last" className="last" onClick={go(last)}><span className="hide">마지막페이지</span></a>
    </div>
  )
}

/** 현행 게시물 검색(제목·작성자·내용). 입력은 제출할 때만 반영한다. */
export function SearchBox({ type, word, onSearch }: { type: string; word: string; onSearch: (type: string, word: string) => void }) {
  const [t, setT] = useState(type)
  const [w, setW] = useState(word)
  const submit = (event: React.FormEvent) => { event.preventDefault(); onSearch(t, w.trim()) }
  return (
    <form onSubmit={submit}>
      <fieldset>
        <legend>게시물 검색</legend>
        <div className="common_search user_sch">
          <ul>
            <li className="common_schF">
              <ul className="schF_inner">
                <li className="schF_innerCL">
                  <label htmlFor="SCH_TYPE" className="hidden">검색분류</label>
                  <select id="SCH_TYPE" className="select" title="검색분류" value={t} onChange={event => setT(event.target.value)}>
                    <option value="T">제목</option>
                    <option value="R">작성자</option>
                    <option value="C">내용</option>
                  </select>
                </li>
                <li className="schF_innerCR">
                  <label htmlFor="SCH_WORD" className="hidden">검색어</label>
                  <input type="text" maxLength={50} id="SCH_WORD" title="검색어" className="input" value={w} onChange={event => setW(event.target.value)} />
                </li>
              </ul>
            </li>
            <li className="common_schB"><a href="#search" onClick={event => { event.preventDefault(); onSearch(t, w.trim()) }}>검색</a></li>
          </ul>
        </div>
      </fieldset>
    </form>
  )
}

export function FileLinks({ files: list }: { files: FileDto[] }) {
  return (
    <>
      {list.map((file, index) => (
        <span key={file.id}>
          <a href={file.downloadUrl} download>{file.name}</a>{index < list.length - 1 && <>&nbsp;/&nbsp;</>}
        </span>
      ))}
    </>
  )
}

/** 첨부 업로드 — 올리자마자 서버에 예약하고, 글 저장 때 id 목록을 넘겨 귀속한다. */
export function AttachmentField({ items, onChange }: { items: FileDto[]; onChange: (next: FileDto[]) => void }) {
  const [busy, setBusy] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const pick = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const selected = Array.from(event.target.files ?? [])
    event.target.value = ''
    if (!selected.length) return
    setBusy(true)
    try {
      const added: FileDto[] = []
      for (const file of selected) added.push(await files.upload(file, 'POST', 'ATTACHMENT'))
      onChange([...items, ...added])
    } catch (error) { alert(errorText(error, '파일을 올리지 못했습니다.')) } finally { setBusy(false) }
  }
  return (
    <div className="mt5">
      <input ref={input} type="file" multiple hidden onChange={pick} />
      <button type="button" className="btn6 w70" disabled={busy} onClick={() => input.current?.click()}>{busy ? '올리는 중' : '파일선택'}</button>
      <ul className="fileList">
        {items.map(file => (
          <li key={file.id}>{file.name}{' '}
            <button type="button" className="rte-x" onClick={() => onChange(items.filter(item => item.id !== file.id))} aria-label={`${file.name} 제거`}>×</button>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** 본문 편집기 — contentEditable 기반의 단순 리치 입력. 서버가 저장 전에 HTML 을 다시 정제하므로 여기는 편의일 뿐 방어선이 아니다. */
export function RichEditor({ initial, onChange, imageKind = 'POST' }: { initial: string; onChange: (html: string) => void; imageKind?: 'POST' | 'PROGRAM' | 'POPUP' }) {
  const area = useRef<HTMLDivElement>(null)
  const picker = useRef<HTMLInputElement>(null)
  useEffect(() => { if (area.current) area.current.innerHTML = initial }, [initial])
  const run = (command: string, value?: string) => {
    area.current?.focus()
    document.execCommand(command, false, value)
    if (area.current) onChange(area.current.innerHTML)
  }
  const insertImage = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    try {
      const saved = await files.upload(file, imageKind, 'IMAGE')
      run('insertImage', saved.downloadUrl)
    } catch (error) { alert(errorText(error, '이미지를 올리지 못했습니다.')) }
  }
  const link = () => {
    const url = window.prompt('링크 주소(https://…)')
    if (url && /^https?:\/\//i.test(url)) run('createLink', url)
  }
  return (
    <div className="rte">
      <div className="rte-bar">
        <button type="button" onClick={() => run('bold')} title="굵게"><b>B</b></button>
        <button type="button" onClick={() => run('italic')} title="기울임"><i>I</i></button>
        <button type="button" onClick={() => run('underline')} title="밑줄"><u>U</u></button>
        <select aria-label="글자 크기" defaultValue="" onChange={event => { if (event.target.value) run('fontSize', event.target.value); event.target.value = '' }}>
          <option value="">크기</option><option value="2">작게</option><option value="3">보통</option><option value="5">크게</option><option value="6">아주 크게</option>
        </select>
        <select aria-label="글자 색" defaultValue="" onChange={event => { if (event.target.value) run('foreColor', event.target.value); event.target.value = '' }}>
          <option value="">색</option><option value="#000000">검정</option><option value="#007038">초록</option><option value="#d31a1a">빨강</option><option value="#1a5fcc">파랑</option>
        </select>
        <button type="button" onClick={() => run('justifyLeft')} title="왼쪽 정렬">좌</button>
        <button type="button" onClick={() => run('justifyCenter')} title="가운데 정렬">중</button>
        <button type="button" onClick={() => run('insertUnorderedList')} title="목록">• 목록</button>
        <button type="button" onClick={link} title="링크">링크</button>
        <button type="button" onClick={() => picker.current?.click()} title="이미지">이미지</button>
        <input ref={picker} type="file" accept="image/png,image/jpeg,image/gif,image/webp" hidden onChange={insertImage} />
      </div>
      <div ref={area} className="rte-area" contentEditable suppressContentEditableWarning onInput={() => area.current && onChange(area.current.innerHTML)} />
    </div>
  )
}
