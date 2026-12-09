import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useMember } from '../auth'
import { REVIEW_STATE_LABEL, boards, fmtDate, type BoardCode, type FileDto, type PostRow } from '../plusApi'
import { errorText, useRemote } from '../remote'
import { AttachmentField, FileLinks, Loading, Pager, RequireLogin, RequireOperator, RichEditor, SearchBox } from '../ui'

/* 공지사항(BD 42) · 홍보게시판(44) · 채용정보(45) · 프로그램 참여후기 — 현행 BdCm040L/D 와 pgmRegPoss* 마크업·문구 그대로(2026-12-09).
   일반 화면은 /notice 등, 관리자 화면은 /admin/notice 등으로 같은 컴포넌트를 쓰고 mode 만 다르다. */

interface BoardConfig { label: string; base: string; admin: string; caption: string }
const BOARDS: Record<BoardCode, BoardConfig> = {
  NOTICE: { label: '공지사항', base: '/notice', admin: '/admin/notice', caption: '지역청년공지사항 목록' },
  PROMO: { label: '홍보게시판', base: '/program/promo', admin: '/admin/promo', caption: '홍보게시판 목록' },
  JOBS: { label: '채용정보', base: '/jobs/board', admin: '/admin/jobs', caption: '채용정보 목록' },
  REVIEW: { label: '프로그램 참여후기', base: '/policy/reviews', admin: '/admin/reviews', caption: '프로그램 참여후기 목록' },
}

type Mode = 'public' | 'admin'
const baseOf = (code: BoardCode, mode: Mode) => (mode === 'admin' ? BOARDS[code].admin : BOARDS[code].base)

function ListTable({ code, rows, base, showState }: { code: BoardCode; rows: PostRow[]; base: string; showState?: boolean }) {
  return (
    <div className="bbsList">
      <table cellPadding={0} cellSpacing={0} summary={BOARDS[code].caption}>
        <caption>{BOARDS[code].caption}</caption>
        <colgroup>
          <col width="7%" /><col width="*" />{showState && <col width="9%" />}<col width="10%" /><col width="12%" /><col width="7%" />
        </colgroup>
        <thead>
          <tr><th>번호</th><th>제목</th>{showState && <th>상태</th>}<th>작성자</th><th>작성일</th><th>조회수</th></tr>
        </thead>
        <tbody>
          {rows.length === 0 && <tr><td colSpan={showState ? 6 : 5}>등록된 게시물이 없습니다.</td></tr>}
          {rows.map(row => (
            <tr key={row.id}>
              <td>{row.no}</td>
              <td className="ellipsis left"><Link to={`${base}/${row.id}`} title={row.title}><span>{row.title}</span></Link></td>
              {showState && <td>{row.reviewState ? REVIEW_STATE_LABEL[row.reviewState] : ''}</td>}
              <td>{row.writer}</td>
              <td>{fmtDate(row.createdAt)}</td>
              <td>{row.hits}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** 목록 — 검색 조건·쪽을 주소(query)에 두어 뒤로 가기·새로 고침에서도 유지한다. */
export function BoardListPage({ code, mode = 'public' }: { code: BoardCode; mode?: Mode }) {
  const [params, setParams] = useSearchParams()
  const member = useMember()
  const page = Math.max(1, Number(params.get('page')) || 1)
  const type = params.get('type') ?? 'T'
  const word = params.get('word') ?? ''
  const mine = code === 'REVIEW' && params.get('tab') === 'mine' && !!member
  const config = BOARDS[code]
  const base = baseOf(code, mode)
  const { data, error } = useRemote(
    () => (mine ? boards.mine(page) : boards.list(code, { type, word, page })),
    [code, mine, page, type, word, mode])
  const update = (next: Record<string, string>) => {
    const merged = new URLSearchParams(params)
    for (const [key, value] of Object.entries(next)) { if (value) merged.set(key, value); else merged.delete(key) }
    setParams(merged)
  }
  const canWrite = mode === 'admin' ? !!member?.isOperator : code === 'REVIEW'
  const writeTo = mode === 'admin' ? `${base}/new` : `${config.base}/new`

  return (
    <div className="content">
      <div className="TABORDER_CONT TAB01">
        {code === 'REVIEW' && member && (
          <ul className="tabBtn_new TAB01">
            <li><a href="#tab1" className={`TABORDER TAB01${mine ? '' : ' on'}`} onClick={event => { event.preventDefault(); update({ tab: '', page: '' }) }}>프로그램 참여후기</a></li>
            <li><a href="#tab2" className={`TABORDER TAB02${mine ? ' on' : ''}`} onClick={event => { event.preventDefault(); update({ tab: 'mine', page: '' }) }}>내가 등록한 프로그램 참여후기</a></li>
          </ul>
        )}
        {!mine && <SearchBox type={type} word={word} onSearch={(t, w) => update({ type: w ? t : '', word: w, page: '' })} />}
        {(code === 'REVIEW' || canWrite) && (
          <dl className="titleGB">
            <dt>게시물 검색은 상단에 검색란을 이용하여주시기 바랍니다.</dt>
            {canWrite && <dd><Link to={writeTo} className="btn4">등록</Link></dd>}
          </dl>
        )}
        {error ? <Loading error={error} /> : (
          <>
            <ListTable code={code} rows={data?.rows ?? []} base={base} showState={mine} />
            <Pager page={data?.page ?? page} total={data?.total ?? 0} size={data?.size ?? 10} onChange={next => update({ page: next > 1 ? String(next) : '' })} />
          </>
        )}
      </div>
    </div>
  )
}

/** 상세 — 조회수는 화면을 열 때 한 번만 올린다(운영자·작성자 본인은 서버가 제외). */
export function BoardDetailPage({ code, mode = 'public' }: { code: BoardCode; mode?: Mode }) {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const base = baseOf(code, mode)
  const { data, error } = useRemote(() => boards.detail(code, id), [code, id])
  const [hit, setHit] = useState<{ id: string; hits: number } | null>(null)
  const counted = useRef<string>('')
  useEffect(() => {
    if (!data || counted.current === id) return
    counted.current = id
    boards.hit(code, id).then(result => setHit({ id, hits: result.hits })).catch(() => undefined)
  }, [data, code, id])

  if (error) return <Loading error={error} />
  if (!data) return <Loading />
  const hits = hit?.id === id ? hit.hits : data.hits
  const remove = async () => {
    if (!window.confirm('삭제하시겠습니까?')) return
    try { await boards.remove(code, id); navigate(base, { replace: true }) } catch (failure) { alert(errorText(failure)) }
  }
  return (
    <div className="content">
      <div className="viewArea">
        <div className="bvInfo">
          <dl className="infoTitle"><dt>{data.title}</dt></dl>
          <dl className="infoArea">
            <dt><span>작성자</span>{data.writer}<span>등록일 </span>{fmtDate(data.createdAt)}</dt>
            <dd><span>조회수</span>{hits}</dd>
          </dl>
          {data.programName && <dl className="infoArea"><dt><span>프로그램명</span>{data.programName}</dt></dl>}
          {data.reviewState && <dl className="infoArea"><dt><span>신청상태</span>{REVIEW_STATE_LABEL[data.reviewState]}</dt></dl>}
          {data.externalUrl && (
            <dl className="infoArea"><dt><span>채용공고</span><a href={data.externalUrl} target="_blank" rel="noreferrer">{data.externalUrl}</a></dt></dl>
          )}
          {data.attachments.length > 0 && <dl className="infoArea"><dt><span>첨부파일</span><FileLinks files={data.attachments} /></dt></dl>}
        </div>
        <div className="bvCtn" style={{ color: '#000000' }} dangerouslySetInnerHTML={{ __html: data.bodyHtml }} />
        <dl className="bvBtn">
          <dt>&nbsp;</dt>
          <dd>
            {data.canEdit && <Link to={`${base}/${id}/edit`} className="bttn-tertiary">수정</Link>}
            {data.canEdit && <button type="button" className="bttn-tertiary" onClick={remove}>삭제</button>}
            <Link to={base} className="bttn-tertiary">목록</Link>
          </dd>
        </dl>
      </div>
      <div className="viewPN">
        <table cellPadding={0} cellSpacing={0} summary="이전글/다음글">
          <caption>이전글/다음글</caption>
          <colgroup><col width="124px" /><col width="*" /></colgroup>
          <tbody>
            <tr><th>이전글</th><td>{data.prev ? <Link to={`${base}/${data.prev.id}`}>{data.prev.title}</Link> : '이전글이 없습니다.'}</td></tr>
            <tr><th>다음글</th><td>{data.next ? <Link to={`${base}/${data.next.id}`}>{data.next.title}</Link> : '다음글이 없습니다.'}</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  )
}

interface FormState { title: string; programName: string; externalUrl: string; bodyHtml: string; attachments: FileDto[]; version?: number }
const EMPTY: FormState = { title: '', programName: '', externalUrl: '', bodyHtml: '', attachments: [] }

function BoardForm({ code, mode, id, initial }: { code: BoardCode; mode: Mode; id?: string; initial: FormState }) {
  const navigate = useNavigate()
  const [form, setForm] = useState(initial)
  const [busy, setBusy] = useState(false)
  const base = baseOf(code, mode)
  const set = (patch: Partial<FormState>) => setForm(current => ({ ...current, ...patch }))
  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (code === 'REVIEW' && (!form.programName.trim())) { alert('프로그램명을 입력해 주세요.'); return }
    setBusy(true)
    try {
      const input = {
        title: form.title.trim(), bodyHtml: form.bodyHtml,
        programName: code === 'REVIEW' ? form.programName.trim() : null,
        externalUrl: code === 'JOBS' ? (form.externalUrl.trim() || null) : null,
        attachmentIds: form.attachments.map(file => file.id),
      }
      const saved = id ? await boards.update(code, id, { ...input, version: form.version }) : await boards.create(code, input)
      navigate(`${base}/${saved.id}`, { replace: true })
    } catch (error) { alert(errorText(error)) } finally { setBusy(false) }
  }
  return (
    <div className="content">
      <div className="TABORDER_CONT TAB01">
        <form onSubmit={submit}>
          {code === 'REVIEW' && (
            <dl className="titleGB"><dt>프로그램 일정, 프로그램 내용, 좋았던 점, 개선사항, 아이디어 제안 등 상세하게 작성바랍니다. (1000자 이상 작성바람)</dt></dl>
          )}
          <fieldset>
            <legend>{BOARDS[code].label}</legend>
            <div className="tableView">
              <table cellPadding={0} cellSpacing={0} summary={BOARDS[code].label}>
                <caption>{BOARDS[code].label}</caption>
                <colgroup><col width="22%" /><col width="28%" /><col width="22%" /><col width="*" /></colgroup>
                <tbody>
                  <tr>
                    <th>제목 <span className="colorRed">*</span></th>
                    <td colSpan={3}><input type="text" title="제목" className="input w99p" maxLength={code === 'REVIEW' ? 50 : 200} required value={form.title} onChange={event => set({ title: event.target.value })} /></td>
                  </tr>
                  {code === 'REVIEW' && (
                    <tr>
                      <th>프로그램명 <span className="colorRed">*</span></th>
                      <td colSpan={3}><input type="text" title="프로그램명" className="input w99p" maxLength={50} required value={form.programName} onChange={event => set({ programName: event.target.value })} /></td>
                    </tr>
                  )}
                  {code === 'JOBS' && (
                    <tr>
                      <th>채용공고 주소</th>
                      <td colSpan={3}><input type="url" title="채용공고 주소" className="input w99p" maxLength={500} placeholder="https://www.work24.go.kr/…" value={form.externalUrl} onChange={event => set({ externalUrl: event.target.value })} /></td>
                    </tr>
                  )}
                  <tr>
                    <th>첨부파일</th>
                    <td colSpan={3}><AttachmentField items={form.attachments} onChange={attachments => set({ attachments })} /></td>
                  </tr>
                </tbody>
              </table>
              <RichEditor initial={initial.bodyHtml} onChange={bodyHtml => set({ bodyHtml })} />
            </div>
          </fieldset>
          <dl className="bvBtn">
            <dt>&nbsp;</dt>
            <dd>
              <button type="submit" className="btn4" disabled={busy}>{id ? '수정' : '등록'}</button>
              <Link to={id ? `${base}/${id}` : base} className="bttn-tertiary">목록</Link>
            </dd>
          </dl>
        </form>
      </div>
    </div>
  )
}

/** 등록·수정 — 수정은 상세를 읽어 폼을 채운 뒤 연다(version 으로 낙관적 잠금). */
export function BoardFormPage({ code, mode = 'public' }: { code: BoardCode; mode?: Mode }) {
  const { id } = useParams()
  const { data, error } = useRemote(() => (id ? boards.detail(code, id) : Promise.resolve(null)), [code, id])
  const guard = (body: React.ReactNode) => (mode === 'admin' ? <RequireOperator>{body}</RequireOperator> : <RequireLogin>{body}</RequireLogin>)
  if (error) return <Loading error={error} />
  if (data === undefined) return <Loading />
  const initial: FormState = data
    ? { title: data.title, programName: data.programName ?? '', externalUrl: data.externalUrl ?? '', bodyHtml: data.bodyHtml, attachments: data.attachments, version: data.version }
    : EMPTY
  return guard(<BoardForm key={id ?? 'new'} code={code} mode={mode} id={id} initial={initial} />)
}
