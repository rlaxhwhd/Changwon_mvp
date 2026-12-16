import { studentDisplayName } from '../../shared/studentDisplayName'
import PageNumbers from '../../shared/components/PageNumbers'
import { useEffect, useRef, useState } from 'react'
import { LuArrowRightLeft, LuClipboardList, LuFileText, LuRefreshCw, LuSearch } from 'react-icons/lu'
import EmptyState from '../components/EmptyState'
import StudentPicker from '../components/StudentPicker'
import { PsychReferralFormView, PsychReferralFormWrite } from '../components/PsychReferralForm'
import { getActiveUser } from '../data/staff'
import { loadReferralOptions, loadReferrals, loadScreeningReferrals, REFERRAL_STATUS, sendReferral, updateReferral, updateScreeningReferral } from '../data/psychReferrals'
import type { Referral, ReferralList, ReferralOptions, ReferralStudent, ScreeningList, ScreeningReferral } from '../data/psychReferrals'
import './PsychReferrals.css'

const message = (e: unknown) => e instanceof Error ? e.message : '요청을 처리하지 못했습니다.'
const date = (value: string) => new Date(value).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', dateStyle: 'short', timeStyle: 'short' })

export default function PsychReferrals() {
  return <ReferralPage key={getActiveUser().id} />
}

function ReferralPage() {
  const [options, setOptions] = useState<ReferralOptions | null>(null)
  const [data, setData] = useState<ReferralList | null>(null)
  const [page, setPage] = useState(1)
  const [filter, setFilter] = useState('')
  const [revision, setRevision] = useState(0)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [student, setStudent] = useState<ReferralStudent | null>(null)
  const [picking, setPicking] = useState(false)
  const [counselorId, setCounselorId] = useState('')
  const [reasonCode, setReasonCode] = useState('')
  // 연계 요청 전 상담의뢰서(0039) — 학생 서명·동의를 받아야 요청이 나간다. viewing = 보낸·받은 의뢰서 열람.
  const [consenting, setConsenting] = useState(false)
  const [viewing, setViewing] = useState<string | null>(null)
  const [screening, setScreening] = useState<ScreeningList | null>(null)
  const [screeningPage, setScreeningPage] = useState(1)
  // C-5 자동 연계 목록은 심리상담사만 받는다 — 역할을 알고 있으니 옵션 응답을 기다리지 않고 함께 부른다.
  const psych = getActiveUser().role === 'psych'
  const mutation = useRef(false)

  useEffect(() => {
    const controller = new AbortController()
    let running = false
    const load = async () => {
      if (running || controller.signal.aborted) return
      running = true
      try {
        const [o, d, sc] = await Promise.all([loadReferralOptions(controller.signal), loadReferrals(page, filter, controller.signal),
          psych ? loadScreeningReferrals(screeningPage, controller.signal) : Promise.resolve(null)])
        if (!controller.signal.aborted) { setOptions(o); setData(d); setScreening(sc); setError('') }
      } catch (e) { if (!controller.signal.aborted) setError(message(e)) }
      finally { running = false }
    }
    const visible = () => { if (document.visibilityState === 'visible') void load() }
    void load()
    const timer = window.setInterval(visible, 30_000)
    window.addEventListener('focus', visible)
    return () => { controller.abort(); clearInterval(timer); window.removeEventListener('focus', visible) }
  }, [page, filter, revision, screeningPage, psych])

  async function act(work: () => Promise<unknown>, success: string) {
    if (mutation.current) return
    mutation.current = true; setBusy(true); setError(''); setNotice('')
    try { await work(); setNotice(success); setRevision(n => n + 1) }
    catch (e) { setError(message(e)) }
    finally { mutation.current = false; setBusy(false) }
  }

  function change(row: Referral, action: 'ACCEPT' | 'COMPLETE' | 'CANCEL') {
    const text = action === 'ACCEPT' ? '접수' : action === 'COMPLETE' ? '처리 완료' : '취소'
    if (!window.confirm(`${studentDisplayName(row.studentName, row.studentId)} 학생의 연계를 ${text}하시겠습니까?`)) return
    void act(() => updateReferral(row, action), `${text}했습니다.`)
  }

  function changeScreening(row: ScreeningReferral, action: 'ACCEPT' | 'COMPLETE') {
    const text = action === 'ACCEPT' ? '접수' : '처리 완료'
    if (!window.confirm(`${studentDisplayName(row.studentName, row.studentId)} 학생의 진단 연계를 ${text}하시겠습니까?`)) return
    void act(() => updateScreeningReferral(row, action), `${text}했습니다.`)
  }

  const career = options?.role === 'career'
  return <div className="admin-page psych-referrals">
    <header className="admin-page-head"><div>
      <h1 className="admin-page-title">심리상담센터 연계</h1>
      <p className="admin-page-desc">{career ? '심리상담이 필요한 학생을 담당 상담사에게 연계하고 처리 현황을 확인합니다.' : '전달받은 학생의 연계 사유를 확인하고 접수·처리 현황을 관리합니다.'}</p>
    </div><button type="button" className="admin-btn admin-btn-ghost" onClick={() => setRevision(n => n + 1)}><LuRefreshCw />새로고침</button></header>
    {error && <p className="admin-field-hint" role="alert">{error} 목록을 불러오지 못한 경우 새로고침해 주세요.</p>}
    {notice && <p className="admin-save-hint" role="status">{notice}</p>}
    {!options && !error && <p role="status">연계 현황을 불러오는 중입니다.</p>}
    {options && <>
      {data && <div className="admin-statsum">{Object.entries(REFERRAL_STATUS).map(([key, label]) => <div className="admin-statsum-card" key={key}><span>{label}</span><strong>{data.counts[key as keyof typeof REFERRAL_STATUS] ?? 0}건</strong></div>)}</div>}
      {career && <section className="admin-card referral-form">
        <div className="admin-card-head"><h2><LuArrowRightLeft />학생 연계하기</h2></div>
        <p className="admin-field-hint">학생을 검색해 고른 뒤 심리상담사와 연계 사유를 선택해 주세요.</p>
        <form onSubmit={e => { e.preventDefault(); if (student) { setError(''); setNotice(''); setConsenting(true) } }}>
          <div className="admin-form-grid">
            <div className="admin-form-field">연계 학생
              <div className="referral-student">
                <span aria-live="polite">{student ? `${studentDisplayName(student.name, student.id)} · ${student.studentNo} · ${student.major}` : '학생을 검색해 선택해 주세요'}</span>
                <button type="button" className="admin-btn admin-btn-ghost" onClick={() => setPicking(true)}><LuSearch />학생 검색</button>
              </div>
            </div>
            <label className="admin-form-field">담당 심리상담사<select aria-label="담당 심리상담사" required value={counselorId} onChange={e => setCounselorId(e.target.value)}><option value="">상담사 선택</option>{options.counselors.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
            <label className="admin-form-field">연계 사유<select aria-label="연계 사유" required value={reasonCode} onChange={e => setReasonCode(e.target.value)}><option value="">사유 선택</option>{options.reasons.map(r => <option key={r.code} value={r.code}>{r.label}</option>)}</select></label>
          </div>
          <p className="admin-field-hint">연계 요청을 누르면 학생상담센터 상담의뢰서가 열립니다. 학생이 서명·동의해야 담당 심리상담사에게 전달됩니다. 연계 사유는 진단 결과가 아닙니다.</p>
          {!options.counselors.length && <p role="status">등록된 심리상담사가 없습니다.</p>}
          <div className="referral-actions"><button className="admin-btn admin-btn-primary" disabled={busy || !student || !counselorId || !reasonCode}>{busy ? '처리 중' : '연계 요청'}</button></div>
        </form>
        {/* 담당 학생 개념이 없다 — 학생 목록과 같은 전체 학생 조회(GET /students)를 그대로 쓴다. */}
        {picking && <StudentPicker title="연계 학생 검색" enrolledOnly={false} pickLabel="선택" pickOnRowClick
          onPick={picked => { setStudent({ id: picked.id, name: picked.name, studentNo: picked.studentNo, major: picked.major }); setPicking(false) }}
          onClose={() => setPicking(false)} />}
        {consenting && student && <PsychReferralFormWrite studentId={student.id} senderName={getActiveUser().name}
          summary={{ counselor: options.counselors.find(c => c.id === counselorId)?.name ?? '', reason: options.reasons.find(r => r.code === reasonCode)?.label ?? '' }}
          onClose={() => setConsenting(false)}
          onSubmit={async form => {
            // 실패는 의뢰서 창 안에 남긴다(작성한 내용이 날아가지 않게) — 성공했을 때만 닫고 목록을 다시 읽는다.
            await sendReferral({ studentId: student.id, counselorId, reasonCode, form })
            setConsenting(false); setStudent(null); setReasonCode('')
            setNotice('학생 동의를 받아 심리상담사에게 연계를 요청했습니다.'); setRevision(n => n + 1)
          }} />}
      </section>}
      {viewing && <PsychReferralFormView referralId={viewing} onClose={() => setViewing(null)} />}
      {psych && screening && <>
        <div className="admin-card-head"><h2><LuClipboardList />진단센터 연계 리스트</h2>
          <span className="admin-field-hint">C-5 진단(PHQ-9·GAD-7) 평균 10점 이상 학생이 자동으로 추가됩니다. 심리상담사 전원이 함께 확인합니다.</span></div>
        <section className="admin-card">
          {!screening.items.length ? <EmptyState icon={LuClipboardList} message="진단으로 연계된 학생이 없습니다." /> : <div className="referral-table-wrap"><table className="dc-list-table referral-table">
            <thead><tr><th>연계일</th><th>학생</th><th>PHQ-9</th><th>GAD-7</th><th>평균</th><th>상태</th><th>처리</th></tr></thead>
            <tbody>{screening.items.map(row => <tr key={row.id}>
              <td>{date(row.createdAt)}</td><td><strong>{studentDisplayName(row.studentName, row.studentId)}</strong><small>{row.studentNo}<br />{row.major}</small></td>
              <td>{row.phq9}점</td><td>{row.gad7}점</td><td><strong>{Number(row.average)}점</strong></td>
              <td><span className={`admin-chip ${row.status === 'DONE' ? 'admin-chip-done' : row.status === 'PENDING' ? 'admin-chip-wait' : 'admin-chip-ok'}`}>{REFERRAL_STATUS[row.status]}</span>
                <small>{row.completedAt ? `${date(row.completedAt)} · ${row.completedByName}` : row.acceptedAt ? `${date(row.acceptedAt)} · ${row.acceptedByName}` : ''}</small></td>
              <td>{row.status === 'PENDING' ? <button className="admin-btn admin-btn-primary sm" disabled={busy} onClick={() => changeScreening(row, 'ACCEPT')}>접수</button>
                : row.status === 'IN_PROGRESS' ? <button className="admin-btn admin-btn-ghost sm" disabled={busy} onClick={() => changeScreening(row, 'COMPLETE')}>처리 완료</button> : '—'}</td>
            </tr>)}</tbody></table></div>}
        </section>
        {screening.totalCount > 20 && <div className="referral-pagination"><PageNumbers page={screeningPage} pages={Math.ceil(screening.totalCount / 20)} onChange={setScreeningPage} /><span>전체 {screening.totalCount}건</span></div>}
      </>}
      <div className="admin-card-head"><h2>{career ? '보낸 연계' : '받은 연계'}</h2>
        <label className="admin-form-field">처리 상태<select aria-label="처리 상태" value={filter} onChange={e => { setFilter(e.target.value); setPage(1); setData(null) }}><option value="">전체</option>{Object.entries(REFERRAL_STATUS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
      </div>
      <section className="admin-card">
        {!data ? <p className="referral-form" role="status">{error ? '목록 조회를 다시 시도해 주세요.' : '목록을 불러오는 중입니다.'}</p> : !data.items.length ? <EmptyState icon={LuArrowRightLeft} message="해당하는 연계 요청이 없습니다." /> : <div className="referral-table-wrap"><table className="dc-list-table referral-table">
          <thead><tr><th>연계일</th><th>학생</th><th>연계 사유</th><th>{career ? '담당 심리상담사' : '보낸 상담사'}</th><th>상태</th><th>처리</th></tr></thead>
          <tbody>{data.items.map(row => <tr key={row.id}>
            <td>{date(row.createdAt)}</td><td><strong>{studentDisplayName(row.studentName, row.studentId)}</strong><small>{row.studentNo}<br />{row.major}</small></td><td className="dc-cell-long">{row.reason}{row.hasForm && <button type="button" className="admin-btn admin-btn-ghost sm referral-form-btn" onClick={() => setViewing(row.id)}><LuFileText />의뢰서</button>}</td><td>{career ? row.recipientName : row.senderName}</td>
            <td><span className={`admin-chip ${row.status === 'DONE' ? 'admin-chip-done' : row.status === 'PENDING' ? 'admin-chip-wait' : 'admin-chip-ok'}`}>{REFERRAL_STATUS[row.status]}</span><small>{row.completedAt ? date(row.completedAt) : row.cancelledAt ? date(row.cancelledAt) : row.acceptedAt ? date(row.acceptedAt) : ''}</small></td>
            <td>{career && row.status === 'PENDING' ? <button className="admin-btn admin-btn-ghost sm" disabled={busy} onClick={() => change(row, 'CANCEL')}>연계 취소</button> : !career && row.status === 'PENDING' ? <button className="admin-btn admin-btn-primary sm" disabled={busy} onClick={() => change(row, 'ACCEPT')}>접수</button> : !career && row.status === 'IN_PROGRESS' ? <button className="admin-btn admin-btn-ghost sm" disabled={busy} onClick={() => change(row, 'COMPLETE')}>처리 완료</button> : '—'}</td>
          </tr>)}</tbody></table></div>}
      </section>
      {data && <div className="referral-pagination"><PageNumbers page={page} pages={Math.ceil(data.totalCount / 20)} onChange={n => { setData(null); setPage(n) }} /><span>전체 {data.totalCount}건 · {page} / {Math.max(1, Math.ceil(data.totalCount / 20))}페이지</span><button className="admin-btn admin-btn-ghost sm" disabled={page <= 1} onClick={() => { setData(null); setPage(p => p - 1) }}>이전</button><button className="admin-btn admin-btn-ghost sm" disabled={page * 20 >= data.totalCount} onClick={() => { setData(null); setPage(p => p + 1) }}>다음</button></div>}
    </>}
  </div>
}
