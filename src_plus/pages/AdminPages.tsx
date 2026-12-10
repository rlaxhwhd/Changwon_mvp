import { useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import {
  REVIEW_STATE_LABEL, adminBanners, adminMembers, adminPopups, adminPrograms, adminReviews, files, fmtDate,
  type AdminBanner, type AdminRound, type Applicant, type MemberRow, type ProgramInput, type PopupInput,
} from '../plusApi'
import { errorText, useRemote } from '../remote'
import { Loading, Pager, RequireOperator, RichEditor } from '../ui'

/* 마이페이지(관리자) — 현행 CpReg010L(회원) · EpReg010L/M(프로그램) · pgmRegPossMngL(후기) · SyBm020M(배너) · SyPo010L(팝업) 마크업·문구 그대로(2026-12-09).
   모든 화면은 운영자 전용이다(서버도 403). */

const guard = (node: React.ReactNode) => <RequireOperator>{node}</RequireOperator>

/** 검색 조건을 주소에 두는 공통 훅. */
function useQuery() {
  const [params, setParams] = useSearchParams()
  const get = (key: string, fallback = '') => params.get(key) ?? fallback
  const set = (next: Record<string, string>) => {
    const merged = new URLSearchParams(params)
    for (const [key, value] of Object.entries(next)) { if (value) merged.set(key, value); else merged.delete(key) }
    setParams(merged)
  }
  return { get, set, page: Math.max(1, Number(params.get('page')) || 1) }
}

function useChecked() {
  const [ids, setIds] = useState<number[]>([])
  const toggle = (id: number) => setIds(current => (current.includes(id) ? current.filter(item => item !== id) : [...current, id]))
  return { ids, toggle, setAll: (all: number[], on: boolean) => setIds(on ? all : []), clear: () => setIds([]) }
}

/* ───────── 프로그램 참여후기 관리 ───────── */

export function AdminReviewsPage() {
  const q = useQuery()
  const [form, setForm] = useState({ state: q.get('state'), type: q.get('type', 'T'), word: q.get('word') })
  const checked = useChecked()
  const { data, error, reload } = useRemote(
    () => adminReviews.list({ state: q.get('state'), type: q.get('type', 'T'), word: q.get('word'), page: q.page }),
    [q.get('state'), q.get('type'), q.get('word'), q.page])
  const rows = data?.rows ?? []
  const run = async (task: () => Promise<unknown>, done: string) => {
    if (!checked.ids.length) { alert('게시물을 선택해 주세요.'); return }
    try { await task(); alert(done); checked.clear(); reload() } catch (failure) { alert(errorText(failure)) }
  }
  return guard(
    <div className="content">
      <div className="TABORDER_CONT">
        <form onSubmit={event => { event.preventDefault(); q.set({ state: form.state, type: form.word ? form.type : '', word: form.word, page: '' }) }}>
          <fieldset>
            <legend>게시물 검색</legend>
            <div className="common_search user_sch">
              <ul>
                <li className="common_schF">
                  <ul className="schF_inner">
                    <li className="schF_innerCL">
                      <select className="select" title="상태" value={form.state} onChange={event => setForm({ ...form, state: event.target.value })}>
                        <option value="">전체</option><option value="REQUESTED">신청</option><option value="APPROVED">승인</option><option value="REJECTED">미승인</option>
                      </select>
                      <select className="select" title="검색분류" value={form.type} onChange={event => setForm({ ...form, type: event.target.value })}>
                        <option value="T">제목</option><option value="R">작성자</option><option value="C">내용</option>
                      </select>
                    </li>
                    <li className="schF_innerCR"><input type="text" maxLength={50} title="검색어" className="input" value={form.word} onChange={event => setForm({ ...form, word: event.target.value })} /></li>
                  </ul>
                </li>
                <li className="common_schB"><a href="#search" onClick={event => { event.preventDefault(); q.set({ state: form.state, type: form.word ? form.type : '', word: form.word, page: '' }) }}>검색</a></li>
              </ul>
            </div>
          </fieldset>
        </form>
        <dl className="titleGB">
          <dt>게시물 검색은 상단에 검색란을 이용하여주시기 바랍니다.</dt>
          <dd>
            <button type="button" className="btn4 -line" onClick={() => run(() => adminReviews.remove(checked.ids), '삭제했습니다.')}>삭제</button>
            <button type="button" className="btn4" onClick={() => run(() => adminReviews.setState(checked.ids, 'APPROVED'), '승인했습니다.')}>승인</button>
            <button type="button" className="btn4 -line" onClick={() => run(() => adminReviews.setState(checked.ids, 'REJECTED'), '미승인 처리했습니다.')}>미승인</button>
            <Link to="/policy/reviews/new" className="btn4">등록</Link>
          </dd>
        </dl>
        {error ? <Loading error={error} /> : (
          <>
            <div className="bbsList">
              <table cellPadding={0} cellSpacing={0} summary="프로그램 참여후기 관리 목록">
                <caption>프로그램 참여후기 관리 목록</caption>
                <colgroup><col width="6%" /><col width="7%" /><col width="*" /><col width="9%" /><col width="10%" /><col width="12%" /><col width="7%" /></colgroup>
                <thead>
                  <tr>
                    <th><input type="checkbox" aria-label="전체 선택" checked={rows.length > 0 && checked.ids.length === rows.length} onChange={event => checked.setAll(rows.map(row => row.id), event.target.checked)} /></th>
                    <th>번호</th><th>제목</th><th>상태</th><th>작성자</th><th>작성일</th><th>조회수</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.length === 0 && <tr><td colSpan={7}>등록된 게시물이 없습니다.</td></tr>}
                  {rows.map(row => (
                    <tr key={row.id}>
                      <td><input type="checkbox" aria-label="선택" checked={checked.ids.includes(row.id)} onChange={() => checked.toggle(row.id)} /></td>
                      <td>{row.no}</td>
                      <td className="ellipsis left"><Link to={`/admin/reviews/${row.id}`}><span>{row.title}</span></Link></td>
                      <td>{REVIEW_STATE_LABEL[row.reviewState]}</td><td>{row.writer}</td><td>{fmtDate(row.createdAt)}</td><td>{row.hits}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager page={data?.page ?? q.page} total={data?.total ?? 0} size={data?.size ?? 10} onChange={next => q.set({ page: next > 1 ? String(next) : '' })} />
          </>
        )}
      </div>
    </div>,
  )
}

/* ───────── 진로·취업프로그램 관리 ───────── */

export function AdminProgramsPage() {
  const q = useQuery()
  const [form, setForm] = useState({ method: q.get('method'), operating: q.get('operating'), title: q.get('title'), content: q.get('content') })
  const checked = useChecked()
  const { data, error, reload } = useRemote(
    () => adminPrograms.list({ method: q.get('method'), operating: q.get('operating'), title: q.get('title'), content: q.get('content'), page: q.page }),
    [q.get('method'), q.get('operating'), q.get('title'), q.get('content'), q.page])
  const rows = data?.rows ?? []
  const search = () => q.set({ ...form, page: '' })
  const remove = async () => {
    if (!checked.ids.length) { alert('삭제할 프로그램을 선택해 주세요.'); return }
    if (!window.confirm(`선택한 ${checked.ids.length}개 프로그램을 삭제하시겠습니까?`)) return
    try {
      for (const id of checked.ids) await adminPrograms.remove(id)
      checked.clear(); reload()
    } catch (failure) { alert(errorText(failure)); reload() }
  }
  return guard(
    <div className="content">
      <form onSubmit={event => { event.preventDefault(); search() }}>
        <fieldset>
          <legend>게시물 검색</legend>
          <div className="searchTable">
            <table cellPadding={0} cellSpacing={0} summary="게시물 검색하세요.">
              <caption>게시물 검색</caption>
              <colgroup><col width="*" /><col width="12%" /></colgroup>
              <tbody>
                <tr>
                  <td>
                    교육방법 <select className="select w100" title="교육방법" value={form.method} onChange={event => setForm({ ...form, method: event.target.value })}>
                      <option value="">전체</option><option value="01">온라인 운영</option><option value="02">오프라인 운영</option>
                    </select>&nbsp;&nbsp;&nbsp;
                    운영상태 <select className="select w100" title="운영상태" value={form.operating} onChange={event => setForm({ ...form, operating: event.target.value })}>
                      <option value="">전체</option><option value="true">진행</option><option value="false">마감</option>
                    </select>
                  </td>
                  <th rowSpan={2} className="stBtn"><a href="#search" className="btnS w50" onClick={event => { event.preventDefault(); search() }}>검색</a></th>
                </tr>
                <tr>
                  <td>
                    모집제목 <input type="text" title="모집제목" className="input w300" maxLength={100} value={form.title} onChange={event => setForm({ ...form, title: event.target.value })} />&nbsp;&nbsp;&nbsp;
                    내용 <input type="text" title="내용" className="input w300" maxLength={100} value={form.content} onChange={event => setForm({ ...form, content: event.target.value })} />
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </fieldset>
      </form>
      <dl className="titleEaB">
        <dt className="total">총 <strong>{data?.total ?? 0}</strong> 개</dt>
        <dd>
          <Link to="/admin/programs/new" className="btn3 w100">프로그램 등록</Link>
          <button type="button" className="btn3 -line" onClick={remove}>삭제</button>
        </dd>
      </dl>
      {error ? <Loading error={error} /> : (
        <>
          <div className="tableListScrollSmall">
            <table cellPadding={0} cellSpacing={0} summary="진로·취업 프로그램 관리">
              <caption>진로·취업 프로그램 관리</caption>
              <colgroup><col width="5%" /><col width="5%" /><col width="10%" /><col width="*" /><col width="5%" /><col width="5%" /><col width="5%" /><col width="5%" /><col width="10%" /><col width="10%" /></colgroup>
              <thead>
                <tr>
                  <th><input type="checkbox" aria-label="전체 선택" checked={rows.length > 0 && checked.ids.length === rows.length} onChange={event => checked.setAll(rows.map(row => row.id), event.target.checked)} /></th>
                  <th>번호</th><th>교육방법</th><th>모집제목</th><th>총회차</th><th>모집<br />인원</th><th>신청<br />인원</th><th>수료<br />인원</th><th>운영상태</th><th>등록일</th>
                </tr>
              </thead>
              <tbody>
                {rows.length === 0 && <tr><td colSpan={10}>등록된 프로그램이 없습니다.</td></tr>}
                {rows.map(row => (
                  <tr key={row.id}>
                    <td><input type="checkbox" aria-label="선택" checked={checked.ids.includes(row.id)} onChange={() => checked.toggle(row.id)} /></td>
                    <td>{row.no}</td><td>{row.eduMethodName}</td>
                    <td style={{ textAlign: 'left' }}><Link to={`/admin/programs/${row.id}/edit`}>{row.title}</Link></td>
                    <td>{row.roundCount}</td><td>{row.capacity}</td>
                    <td><Link to={`/admin/programs/${row.id}/applicants`}>{row.applied}</Link></td>
                    <td>{row.completed}</td><td>{row.operating ? '진행' : '마감'}</td><td>{fmtDate(row.createdAt)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager page={data?.page ?? q.page} total={data?.total ?? 0} size={data?.size ?? 10} onChange={next => q.set({ page: next > 1 ? String(next) : '' })} />
        </>
      )}
    </div>,
  )
}

const CATEGORIES = [['01', '자격증교육'], ['02', '직무교육'], ['03', '취업소양교육'], ['04', '행사'], ['05', '공모전']]
const newRound = (roundNo: number): AdminRound => ({ roundNo, applyStart: '', applyEnd: '', runStart: '', runEnd: '', capacity: 10 })

function ProgramForm({ id, initial, thumbUrl, version }: { id?: string; initial: ProgramInput; thumbUrl: string | null; version?: number }) {
  const navigate = useNavigate()
  const [form, setForm] = useState(initial)
  const [preview, setPreview] = useState(thumbUrl)
  const [busy, setBusy] = useState(false)
  const picker = useRef<HTMLInputElement>(null)
  const set = (patch: Partial<ProgramInput>) => setForm(current => ({ ...current, ...patch }))
  const setRound = (index: number, patch: Partial<AdminRound>) => set({ rounds: form.rounds.map((round, i) => (i === index ? { ...round, ...patch } : round)) })
  const pickThumb = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    try { const saved = await files.upload(file, 'PROGRAM', 'IMAGE'); set({ thumbFileId: saved.id }); setPreview(saved.downloadUrl) } catch (failure) { alert(errorText(failure)) }
  }
  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!form.rounds.length) { alert('회차를 한 개 이상 입력해 주세요.'); return }
    setBusy(true)
    try {
      const saved = id ? await adminPrograms.update(id, { ...form, version }) : await adminPrograms.create(form)
      navigate(`/admin/programs/${saved.id}/edit`, { replace: true })
      alert('저장했습니다.')
    } catch (failure) { alert(errorText(failure)) } finally { setBusy(false) }
  }
  return (
    <div className="content">
      <form onSubmit={submit}>
        <fieldset>
          <legend>진로·취업프로그램 등록</legend>
          <div className="tableView">
            <table cellPadding={0} cellSpacing={0} summary="진로·취업프로그램 등록">
              <caption>진로·취업프로그램 등록</caption>
              <colgroup><col width="18%" /><col width="*" /></colgroup>
              <tbody>
                <tr>
                  <th>진행여부 <span className="colorRed">*</span></th>
                  <td>
                    <label><input type="radio" name="operating" checked={form.operating} onChange={() => set({ operating: true })} /> 진행</label>&nbsp;&nbsp;
                    <label><input type="radio" name="operating" checked={!form.operating} onChange={() => set({ operating: false })} /> 마감</label>
                  </td>
                </tr>
                <tr>
                  <th>구분 <span className="colorRed">*</span></th>
                  <td>
                    <select className="select w200" title="구분" value={form.categoryCode} onChange={event => set({ categoryCode: event.target.value })}>
                      {CATEGORIES.map(([code, label]) => <option key={code} value={code}>{label}</option>)}
                    </select>
                  </td>
                </tr>
                <tr>
                  <th>모집제목 <span className="colorRed">*</span></th>
                  <td><input type="text" title="모집제목" className="input w99p" maxLength={200} required value={form.title} onChange={event => set({ title: event.target.value })} /></td>
                </tr>
                <tr>
                  <th>교육방법 <span className="colorRed">*</span></th>
                  <td>
                    <label><input type="radio" name="method" checked={form.eduMethodCode === '01'} onChange={() => set({ eduMethodCode: '01' })} /> 온라인 운영</label>&nbsp;&nbsp;
                    <label><input type="radio" name="method" checked={form.eduMethodCode === '02'} onChange={() => set({ eduMethodCode: '02' })} /> 오프라인 운영</label>
                  </td>
                </tr>
                <tr>
                  <th>운영장소</th>
                  <td><input type="text" title="운영장소" className="input w99p" maxLength={200} value={form.place ?? ''} onChange={event => set({ place: event.target.value || null })} /></td>
                </tr>
                <tr>
                  <th>회차 <span className="colorRed">*</span></th>
                  <td>
                    <table className="rounds">
                      <thead><tr><th>회차</th><th>모집기간</th><th>진행기간</th><th>모집인원</th><th /></tr></thead>
                      <tbody>
                        {form.rounds.map((round, index) => (
                          <tr key={round.id ?? `new-${index}`}>
                            <td><input type="number" min={1} className="input w50" aria-label="회차" value={round.roundNo} onChange={event => setRound(index, { roundNo: Number(event.target.value) })} /></td>
                            <td>
                              <input type="date" required className="input" aria-label="모집 시작" value={round.applyStart} onChange={event => setRound(index, { applyStart: event.target.value })} /> ~{' '}
                              <input type="date" required className="input" aria-label="모집 종료" value={round.applyEnd} onChange={event => setRound(index, { applyEnd: event.target.value })} />
                            </td>
                            <td>
                              <input type="date" required className="input" aria-label="진행 시작" value={round.runStart} onChange={event => setRound(index, { runStart: event.target.value })} /> ~{' '}
                              <input type="date" required className="input" aria-label="진행 종료" value={round.runEnd} onChange={event => setRound(index, { runEnd: event.target.value })} />
                            </td>
                            <td><input type="number" min={1} required className="input w70" aria-label="모집인원" value={round.capacity} onChange={event => setRound(index, { capacity: Number(event.target.value) })} />명</td>
                            <td><button type="button" className="btn1 -line" onClick={() => set({ rounds: form.rounds.filter((_, i) => i !== index) })}>삭제</button></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <button type="button" className="btn6 w70" onClick={() => set({ rounds: [...form.rounds, newRound(Math.max(0, ...form.rounds.map(round => round.roundNo)) + 1)] })}>회차추가</button>
                  </td>
                </tr>
                <tr>
                  <th>썸네일 이미지</th>
                  <td>
                    <input ref={picker} type="file" accept="image/png,image/jpeg,image/gif,image/webp" hidden onChange={pickThumb} />
                    <button type="button" className="btn6 w70" onClick={() => picker.current?.click()}>파일선택</button>
                    {preview && <div className="mt5"><img src={preview} alt="썸네일 미리보기" style={{ maxWidth: 240 }} /></div>}
                  </td>
                </tr>
              </tbody>
            </table>
            <RichEditor initial={initial.bodyHtml} imageKind="PROGRAM" onChange={bodyHtml => set({ bodyHtml })} />
          </div>
        </fieldset>
        <dl className="bvBtn">
          <dt>&nbsp;</dt>
          <dd>
            <button type="submit" className="btn4" disabled={busy}>확인</button>
            <Link to="/admin/programs" className="bttn-tertiary">목록으로</Link>
          </dd>
        </dl>
      </form>
    </div>
  )
}

export function AdminProgramFormPage() {
  const { id } = useParams()
  const { data, error } = useRemote(() => (id ? adminPrograms.detail(id) : Promise.resolve(null)), [id])
  if (error) return <Loading error={error} />
  if (data === undefined) return <Loading />
  const initial: ProgramInput = data
    ? { title: data.title, categoryCode: data.categoryCode, eduMethodCode: data.eduMethodCode, operating: data.operating, place: data.place, bodyHtml: data.bodyHtml, thumbFileId: data.thumbFileId, rounds: data.rounds }
    : { title: '', categoryCode: '03', eduMethodCode: '02', operating: true, place: null, bodyHtml: '', thumbFileId: null, rounds: [newRound(1)] }
  return guard(<ProgramForm key={id ?? 'new'} id={id} initial={initial} thumbUrl={data?.thumbUrl ?? null} version={data?.version} />)
}

const APPLY_STATE = { APPLIED: '신청', COMPLETED: '수료', CANCELED: '취소' } as const

export function AdminApplicantsPage() {
  const { id = '' } = useParams()
  const { data, error, reload } = useRemote(() => adminPrograms.applicants(id), [id])
  if (error) return <Loading error={error} />
  const toggle = async (row: Applicant) => {
    try { await adminPrograms.complete(id, row.applyId, row.status !== 'COMPLETED'); reload() } catch (failure) { alert(errorText(failure)) }
  }
  return guard(
    <div className="content">
      <dl className="titleEaB"><dt className="total">신청자 <strong>{data?.rows.length ?? 0}</strong>명</dt><dd><Link to="/admin/programs" className="btn3 w100">목록으로</Link></dd></dl>
      <div className="tableList mt10">
        <table cellPadding={0} cellSpacing={0} summary="프로그램 신청자 목록">
          <caption>프로그램 신청자 목록</caption>
          <thead><tr><th>회차</th><th>이름</th><th>휴대폰번호</th><th>소속기관</th><th>신청일</th><th>상태</th><th>수료</th></tr></thead>
          <tbody>
            {data && data.rows.length === 0 && <tr><td colSpan={7}>신청자가 없습니다.</td></tr>}
            {data?.rows.map(row => (
              <tr key={row.applyId}>
                <td>{row.roundNo}</td><td>{row.name}</td><td>{row.phone}</td><td>{row.affiliation ?? ''}</td><td>{fmtDate(row.appliedAt)}</td><td>{APPLY_STATE[row.status]}</td>
                <td>{row.status !== 'CANCELED' && <a href="#complete" onClick={event => { event.preventDefault(); toggle(row) }}>{row.status === 'COMPLETED' ? '수료취소' : '수료'}</a>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>,
  )
}

/* ───────── 배너관리 ───────── */

const MAX_BANNERS = 5

export function AdminBannersPage() {
  const { data, error } = useRemote(() => adminBanners.list(), [])
  if (error) return <Loading error={error} />
  if (!data) return <Loading />
  return guard(<BannerEditor key="banners" initial={data.items} />)
}

function BannerEditor({ initial }: { initial: AdminBanner[] }) {
  const [items, setItems] = useState(initial)
  const [busy, setBusy] = useState(false)
  const patch = (index: number, next: Partial<AdminBanner>) => setItems(current => current.map((item, i) => (i === index ? { ...item, ...next } : item)))
  const move = (index: number, delta: number) => setItems(current => {
    const target = index + delta
    if (target < 0 || target >= current.length) return current
    const copy = [...current];[copy[index], copy[target]] = [copy[target], copy[index]]
    return copy
  })
  const upload = async (index: number, event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    try { const saved = await files.upload(file, 'BANNER', 'IMAGE'); patch(index, { imageFileId: saved.id, imageUrl: saved.downloadUrl }) } catch (failure) { alert(errorText(failure)) }
  }
  const save = async () => {
    if (items.some(item => !item.imageFileId || !item.title.trim() || !item.linkUrl.trim())) { alert('이미지·제목·링크 URL 을 모두 입력해 주세요.'); return }
    setBusy(true)
    try {
      const saved = await adminBanners.save(items.map((item, index) => ({ ...item, sortOrder: index + 1, title: item.title.trim(), linkUrl: item.linkUrl.trim() })))
      setItems(saved.items); alert('저장했습니다.')
    } catch (failure) { alert(errorText(failure)) } finally { setBusy(false) }
  }
  return (
    <div className="content">
      <ul className="explain mt15"><li>이미지 사이즈는 139 X 40 입니다. 사이즈가 틀릴 경우 이미지가 정상적으로 표시되지 않습니다. 주의하시기 바랍니다.</li></ul>
      <dl className="titleGbigB">
        <dt>항목을 추가하실려면 우측의 항목추가 버튼를 클릭하세요.</dt>
        <dd><button type="button" className="btn3 w100" disabled={items.length >= MAX_BANNERS} onClick={() => setItems([...items, { sortOrder: items.length + 1, title: '', linkUrl: '', imageFileId: null }])}>항목추가</button></dd>
      </dl>
      <div className="tableList">
        <table className="grid-fixed" cellPadding={0} cellSpacing={0} summary="관리">
          <caption>관리</caption>
          <colgroup><col width="7%" /><col width="30%" /><col width="*" /></colgroup>
          <thead><tr><th>순서</th><th>미리보기</th><th>파일업로드</th></tr></thead>
          <tbody>
            {items.length === 0 && <tr><td colSpan={3}>등록된 배너가 없습니다.</td></tr>}
            {items.map((item, index) => (
              <tr key={item.id ?? `new-${index}`}>
                <td>{index + 1}</td>
                <td>{item.imageUrl ? <img src={item.imageUrl} width={139} height={40} alt={item.title} /> : null}</td>
                <th className="vt" style={{ padding: 20 }}>
                  <div className="tableViewBox">
                    <table cellPadding={0} cellSpacing={0} summary="파일 업로드">
                      <caption>파일 업로드</caption>
                      <colgroup><col width="25%" /><col width="*" /></colgroup>
                      <tbody>
                        <tr><th><label className="btn6 w70">파일선택<input type="file" accept="image/png,image/jpeg,image/gif,image/webp" hidden onChange={event => upload(index, event)} /></label></th><td>{item.imageFileId ? '이미지가 선택되었습니다.' : ''}</td></tr>
                        <tr><th>제목 <span className="colorRed">*</span></th><td><input type="text" title="제목" className="input w99p" maxLength={100} value={item.title} onChange={event => patch(index, { title: event.target.value })} /></td></tr>
                        <tr><th>링크 URL <span className="colorRed">*</span></th><td><input type="text" title="링크 URL" className="input w99p" maxLength={500} value={item.linkUrl} onChange={event => patch(index, { linkUrl: event.target.value })} /></td></tr>
                      </tbody>
                    </table>
                  </div>
                  <dl className="areaLR mt15">
                    <dt>
                      <button type="button" className="btn6" onClick={() => move(index, -1)} disabled={index === 0}>위로</button>
                      <button type="button" className="btn6" onClick={() => move(index, 1)} disabled={index === items.length - 1}>아래로</button>
                    </dt>
                    <dd><button type="button" className="btn1 -line" onClick={() => setItems(items.filter((_, i) => i !== index))}>삭제</button></dd>
                  </dl>
                </th>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <dl className="bvBtn"><dt>&nbsp;</dt><dd><button type="button" className="btn4" disabled={busy} onClick={save}>저장</button></dd></dl>
    </div>
  )
}

/* ───────── 팝업관리 ───────── */

export function AdminPopupsPage() {
  const q = useQuery()
  const { data, error, reload } = useRemote(() => adminPopups.list(q.page), [q.page])
  if (error) return <Loading error={error} />
  const flip = async (id: number, enabled: boolean) => {
    try {
      const current = await adminPopups.detail(id)
      await adminPopups.update(id, { ...current, enabled })
      reload()
    } catch (failure) { alert(errorText(failure)) }
  }
  const remove = async (id: number) => {
    if (!window.confirm('삭제하시겠습니까?')) return
    try { await adminPopups.remove(id); reload() } catch (failure) { alert(errorText(failure)) }
  }
  return guard(
    <div className="content">
      <dl className="titleGB"><dd><Link to="/admin/popups/new" className="btn4 w100">팝업 등록</Link></dd></dl>
      <div className="tableList">
        <table className="grid-fixed -title-left" cellPadding={0} cellSpacing={0} summary="목록">
          <caption>팝업목록</caption>
          <colgroup><col style={{ width: '8%' }} /><col /><col style={{ width: '10%' }} /><col style={{ width: '14%' }} /><col style={{ width: '10%' }} /><col style={{ width: '20%' }} /></colgroup>
          <thead><tr><th>번호</th><th>제목</th><th>위치</th><th>등록일</th><th>상태</th><th>관리</th></tr></thead>
          <tbody>
            {data && data.rows.length === 0 && <tr><td colSpan={6}>등록된 팝업이 없습니다.</td></tr>}
            {data?.rows.map(row => (
              <tr key={row.id}>
                <td>{row.no}</td>
                <td style={{ wordBreak: 'break-all' }}><Link to={`/admin/popups/${row.id}/edit`}>{row.title}</Link></td>
                <td>{row.posX},{row.posY}</td><td>{fmtDate(row.createdAt)}</td><td>{row.enabled ? '게시' : '미게시'}</td>
                <td>
                  <a href="#toggle" onClick={event => { event.preventDefault(); flip(row.id, !row.enabled) }}>{row.enabled ? '미게시' : '게시'}</a> I{' '}
                  <Link to={`/admin/popups/${row.id}/edit`}>수정</Link> I{' '}
                  <a href="#delete" onClick={event => { event.preventDefault(); remove(row.id) }}>삭제</a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pager page={data?.page ?? q.page} total={data?.total ?? 0} size={data?.size ?? 10} onChange={next => q.set({ page: next > 1 ? String(next) : '' })} />
    </div>,
  )
}

const today = () => new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Seoul' })

function PopupForm({ id, initial, imageUrl }: { id?: string; initial: PopupInput; imageUrl: string | null }) {
  const navigate = useNavigate()
  const [form, setForm] = useState(initial)
  const [preview, setPreview] = useState(imageUrl)
  const [busy, setBusy] = useState(false)
  const picker = useRef<HTMLInputElement>(null)
  const set = (patch: Partial<PopupInput>) => setForm(current => ({ ...current, ...patch }))
  const pick = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    try { const saved = await files.upload(file, 'POPUP', 'IMAGE'); set({ imageFileId: saved.id }); setPreview(saved.downloadUrl) } catch (failure) { alert(errorText(failure)) }
  }
  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!form.bodyHtml.trim() && !form.imageFileId) { alert('본문 또는 이미지를 입력해 주세요.'); return }
    setBusy(true)
    try {
      if (id) await adminPopups.update(id, form); else await adminPopups.create(form)
      navigate('/admin/popups', { replace: true })
    } catch (failure) { alert(errorText(failure)) } finally { setBusy(false) }
  }
  const num = (key: 'posX' | 'posY' | 'width' | 'height', label: string) => (
    <label>{label} <input type="number" className="input w70" value={form[key]} onChange={event => set({ [key]: Number(event.target.value) })} /></label>
  )
  return (
    <div className="content">
      <form onSubmit={submit}>
        <fieldset>
          <legend>팝업 등록</legend>
          <div className="tableView">
            <table cellPadding={0} cellSpacing={0} summary="팝업 등록">
              <caption>팝업 등록</caption>
              <colgroup><col width="18%" /><col width="*" /></colgroup>
              <tbody>
                <tr><th>제목 <span className="colorRed">*</span></th><td><input type="text" title="제목" className="input w99p" maxLength={100} required value={form.title} onChange={event => set({ title: event.target.value })} /></td></tr>
                <tr><th>게시 기간 <span className="colorRed">*</span></th><td>
                  <input type="date" required className="input" aria-label="게시 시작" value={form.showStart} onChange={event => set({ showStart: event.target.value })} /> ~{' '}
                  <input type="date" required className="input" aria-label="게시 종료" value={form.showEnd} onChange={event => set({ showEnd: event.target.value })} />
                </td></tr>
                <tr><th>위치·크기(px)</th><td>{num('posX', '왼쪽')} {num('posY', '위쪽')} {num('width', '너비')} {num('height', '높이')}</td></tr>
                <tr><th>링크 URL</th><td><input type="text" title="링크 URL" className="input w99p" maxLength={500} value={form.linkUrl ?? ''} onChange={event => set({ linkUrl: event.target.value || null })} /></td></tr>
                <tr><th>이미지</th><td>
                  <input ref={picker} type="file" accept="image/png,image/jpeg,image/gif,image/webp" hidden onChange={pick} />
                  <button type="button" className="btn6 w70" onClick={() => picker.current?.click()}>파일선택</button>
                  {preview && <div className="mt5"><img src={preview} alt="팝업 이미지 미리보기" style={{ maxWidth: 240 }} /></div>}
                </td></tr>
                <tr><th>게시</th><td><label><input type="checkbox" checked={form.enabled} onChange={event => set({ enabled: event.target.checked })} /> 게시함</label></td></tr>
              </tbody>
            </table>
            <RichEditor initial={initial.bodyHtml} imageKind="POPUP" onChange={bodyHtml => set({ bodyHtml })} />
          </div>
        </fieldset>
        <dl className="bvBtn"><dt>&nbsp;</dt><dd><button type="submit" className="btn4" disabled={busy}>확인</button><Link to="/admin/popups" className="bttn-tertiary">목록으로</Link></dd></dl>
      </form>
    </div>
  )
}

export function AdminPopupFormPage() {
  const { id } = useParams()
  const { data, error } = useRemote(() => (id ? adminPopups.detail(id) : Promise.resolve(null)), [id])
  if (error) return <Loading error={error} />
  if (data === undefined) return <Loading />
  const initial: PopupInput = data ?? {
    title: '', bodyHtml: '', imageFileId: null, linkUrl: null, posX: 0, posY: 0, width: 400, height: 500, showStart: today(), showEnd: today(), enabled: true,
  }
  return guard(<PopupForm key={id ?? 'new'} id={id} initial={initial} imageUrl={data?.imageUrl ?? null} />)
}

/* ───────── 회원관리 ───────── */

export function AdminMembersPage() {
  const q = useQuery()
  const [form, setForm] = useState({ loginId: q.get('type') === 'id' ? q.get('word') : '', name: q.get('type') === 'name' ? q.get('word') : '', phone: q.get('type') === 'phone' ? q.get('word') : '', sex: q.get('sex') })
  const { data, error, reload } = useRemote(
    () => adminMembers.list({ type: q.get('type'), word: q.get('word'), sex: q.get('sex'), page: q.page }),
    [q.get('type'), q.get('word'), q.get('sex'), q.page])
  const search = (event: React.FormEvent) => {
    event.preventDefault()
    // 서버 검색은 한 번에 한 조건(아이디·이름·휴대폰 중 하나) + 성별이다 — 입력된 첫 항목을 쓴다.
    const entry = form.loginId ? ['id', form.loginId] : form.name ? ['name', form.name] : form.phone ? ['phone', form.phone] : ['', '']
    q.set({ type: entry[0], word: entry[1], sex: form.sex, page: '' })
  }
  const grant = async (row: MemberRow) => {
    const next = !row.isOperator
    if (!window.confirm(next ? `${row.name} 회원을 관리자로 승인하시겠습니까?` : `${row.name} 회원의 관리자 승인을 해제하시겠습니까?`)) return
    try { await adminMembers.setOperator(row.id, next); reload() } catch (failure) { alert(errorText(failure)) }
  }
  if (error) return guard(<Loading error={error} />)
  return guard(
    <div className="content">
      <form onSubmit={search}>
        <fieldset>
          <legend>게시물 검색</legend>
          <div className="searchTable">
            <table cellPadding={0} cellSpacing={0} summary="게시물 검색하세요.">
              <caption>게시물 검색</caption>
              <colgroup><col width="*" /><col width="12%" /></colgroup>
              <tbody>
                <tr>
                  <td>
                    <strong>아이디(이메일 주소)</strong> <input type="text" title="아이디(이메일 주소)" className="input w300" maxLength={100} value={form.loginId} onChange={event => setForm({ ...form, loginId: event.target.value })} />
                    &nbsp; &nbsp;<strong>이름 </strong> <input type="text" title="이름" className="input w200" maxLength={100} value={form.name} onChange={event => setForm({ ...form, name: event.target.value })} /><br />
                    <strong>휴대폰번호</strong> <input type="text" title="휴대폰번호" className="input w200" maxLength={100} value={form.phone} onChange={event => setForm({ ...form, phone: event.target.value })} />
                    &nbsp; &nbsp;<strong>성별 </strong>
                    <select title="성별" className="select w100" value={form.sex} onChange={event => setForm({ ...form, sex: event.target.value })}>
                      <option value="">전체</option><option value="M">남</option><option value="F">여</option>
                    </select>
                  </td>
                  <th className="stBtn"><input type="submit" value="검색" className="btnS w70" title="검색" /></th>
                </tr>
              </tbody>
            </table>
          </div>
        </fieldset>
      </form>
      <dl className="titleEaB"><dt className="total">총 <strong>{data?.total ?? 0}</strong>개</dt></dl>
      <div className="tableList mt10">
        <table cellPadding={0} cellSpacing={0} summary="지역청년 회원 목록" border={1}>
          <caption>지역청년 회원 목록</caption>
          <colgroup><col width="5%" /><col width="*" /><col width="7%" /><col width="5%" /><col width="9%" /><col width="10%" /><col width="12%" /><col width="10%" /><col width="12%" /><col width="8%" /></colgroup>
          <thead><tr><th>번호</th><th>아이디(이메일 주소)</th><th>이름</th><th>성별</th><th>생년월일</th><th>휴대폰번호</th><th>소속기관</th><th>가입일</th><th>관리자</th><th>관리승인</th></tr></thead>
          <tbody>
            {data && data.rows.length === 0 && <tr><td colSpan={10}>회원이 없습니다.</td></tr>}
            {data?.rows.map(row => (
              <tr key={row.id}>
                <td>{row.no}</td><td>{row.loginId}</td><td>{row.name}</td><td>{row.sexCode === 'M' ? '남' : row.sexCode === 'F' ? '여' : ''}</td>
                <td>{fmtDate(row.birthDate)}</td><td>{row.phone ?? ''}</td><td>{row.affiliation ?? ''}</td><td>{fmtDate(row.createdAt)}</td>
                <td>{row.isOperator ? '관리자' : ''}</td>
                <td><a href="#operator" onClick={event => { event.preventDefault(); grant(row) }}>{row.isOperator ? '미승인' : '승인'}</a></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pager page={data?.page ?? q.page} total={data?.total ?? 0} size={data?.size ?? 10} onChange={next => q.set({ page: next > 1 ? String(next) : '' })} />
    </div>,
  )
}
