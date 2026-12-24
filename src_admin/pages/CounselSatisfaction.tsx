import { useCallback, useEffect, useState } from 'react'
import { LuPlus } from 'react-icons/lu'
import AdminModal from '../components/AdminModal'
import { PageTitle } from '../components/PageCrumb'
import SatisfactionResult from '../components/SatisfactionResult'
import { useAsyncAction } from '../../shared/useAsyncAction'
import {
  COUNSEL_SURVEY_STATUS_LABEL, createCounselSurvey, deleteCounselSurvey, dotDate, loadCounselSurveys, loadCounselSurveyStats,
  updateCounselSurvey, type CounselSurveyStats, type ManagedCounselSurvey,
} from '../../shared/counselSurveys'
import './CounselSatisfaction.css'

// 상담관리 › 상담만족도 관리 — 월별 조사를 등록하고 결과를 본다. 진로취업상담사와 시스템관리자가 함께 쓴다.

const STATUS_CHIP = { SCHEDULED: 'wait', OPEN: 'ok', CLOSED: 'cancel' } as const
const today = () => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Seoul' }).format(new Date())
/** 그 달의 말일(YYYY-MM-DD) */
const lastDay = (month: string) => {
  const [year, mon] = month.split('-').map(Number)
  return `${month}-${new Date(year, mon, 0).getDate()}`
}

/** 등록·기간 수정. 문항은 상담 만족도 양식으로 정해져 있어 월과 응답 기간만 고른다. */
function SurveyModal({ row, onClose, onSaved }: { row: ManagedCounselSurvey | null; onClose: () => void; onSaved: () => void }) {
  const [month, setMonth] = useState(row?.month ?? today().slice(0, 7))
  const [opensOn, setOpensOn] = useState(row?.opensOn ?? today())
  const [closesOn, setClosesOn] = useState(row?.closesOn ?? lastDay(today().slice(0, 7)))
  const { run, saving, error } = useAsyncAction()
  const changeMonth = (next: string) => {
    setMonth(next)
    if (!next) return
    // 지난달 조사는 오늘부터 이번 달 말까지, 다음 달 이후 조사는 그 달 1일부터 말일까지를 기본값으로 둔다.
    const opens = `${next}-01` > today() ? `${next}-01` : today()
    setOpensOn(opens); setClosesOn(lastDay(opens.slice(0, 7)))
  }
  const valid = !!month && opensOn >= `${month}-01` && closesOn >= opensOn
  return <AdminModal title={row ? `${row.title} 기간 수정` : '상담 만족도 조사 등록'} size="md" onClose={onClose}>
    <div className="csm-form">
      <label className="admin-field"><span>조사 월</span>
        <input type="month" value={month} disabled={!!row} onChange={e => changeMonth(e.target.value)} /></label>
      <div className="csm-period">
        <label className="admin-field"><span>시작일</span>
          <input type="date" value={opensOn} min={month ? `${month}-01` : undefined} onChange={e => setOpensOn(e.target.value)} /></label>
        <label className="admin-field"><span>마감일</span>
          <input type="date" value={closesOn} min={opensOn || undefined} onChange={e => setClosesOn(e.target.value)} /></label>
      </div>
      <p className="admin-field-hint">조사 월에 진로취업상담을 1회 이상 완료한 학생이 응답합니다. 기간 동안 응답하지 않은 학생에게 매일 알림이 갑니다.</p>
      {error && <p role="alert" className="admin-form-hint-warn">{error}</p>}
    </div>
    <div className="admin-form-actions">
      <button type="button" className="admin-btn admin-btn-ghost" onClick={onClose}>취소</button>
      <button type="button" className="admin-btn admin-btn-primary" disabled={!valid || saving} onClick={() => run(async () => {
        if (row) await updateCounselSurvey(row.id, { opensOn, closesOn, expectedVersion: row.version })
        else await createCounselSurvey({ month, opensOn, closesOn })
        onSaved()
      })}>{saving ? '저장 중…' : row ? '저장' : '등록'}</button>
    </div>
  </AdminModal>
}

function DeleteModal({ row, onClose, onDeleted }: { row: ManagedCounselSurvey; onClose: () => void; onDeleted: () => void }) {
  const { run, saving, error } = useAsyncAction()
  return <AdminModal title="상담 만족도 조사 삭제" size="md" onClose={onClose}>
    <p>「{row.title}」를 삭제합니다. 학생 화면에서도 사라집니다.</p>
    {error && <p role="alert" className="admin-form-hint-warn">{error}</p>}
    <div className="admin-form-actions">
      <button type="button" className="admin-btn admin-btn-ghost" onClick={onClose}>취소</button>
      <button type="button" className="admin-btn admin-btn-danger" disabled={saving}
        onClick={() => run(async () => { await deleteCounselSurvey(row); onDeleted() })}>{saving ? '삭제 중…' : '삭제'}</button>
    </div>
  </AdminModal>
}

function ResultModal({ row, onClose }: { row: ManagedCounselSurvey; onClose: () => void }) {
  const [stats, setStats] = useState<CounselSurveyStats | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let alive = true
    loadCounselSurveyStats(row.id).then(next => { if (alive) setStats(next) })
      .catch(e => { if (alive) setError(e instanceof Error ? e.message : '결과를 불러오지 못했습니다.') })
    return () => { alive = false }
  }, [row.id])
  return <AdminModal title={`${row.title} 결과`} size="xl" onClose={onClose}>
    {error && <p role="alert" className="admin-form-hint-warn">{error}</p>}
    {!stats && !error && <p role="status">응답을 집계하는 중입니다…</p>}
    {stats && <div className="pss">
      <p className="csm-summary">대상 <b>{stats.targets}명</b> · 응답 <b>{stats.responses}명</b>
        {stats.score !== null && <> · 100점 환산 <b>{stats.score}점</b></>}</p>
      {stats.published
        ? <SatisfactionResult responses={stats.responses} stats={stats} />
        : <p className="csm-hidden">익명 조사라 마감한 뒤 응답이 {stats.minResponses}명 이상일 때 점수와 의견을 공개합니다.</p>}
    </div>}
  </AdminModal>
}

type Open = { kind: 'create' } | { kind: 'edit' | 'delete' | 'result'; row: ManagedCounselSurvey } | null

export default function CounselSatisfaction() {
  const [rows, setRows] = useState<ManagedCounselSurvey[] | null>(null)
  const [error, setError] = useState('')
  const [open, setOpen] = useState<Open>(null)
  const reload = useCallback(() => {
    loadCounselSurveys().then(items => { setRows(items); setError('') })
      .catch(e => setError(e instanceof Error ? e.message : '조사 목록을 불러오지 못했습니다.'))
  }, [])
  useEffect(reload, [reload])
  const close = () => setOpen(null)
  const done = () => { close(); reload() }

  return <div className="admin-page">
    <header className="admin-page-head">
      <div><PageTitle>상담만족도 관리</PageTitle></div>
      <button type="button" className="admin-btn admin-btn-primary" onClick={() => setOpen({ kind: 'create' })}><LuPlus /> 조사 등록</button>
    </header>
    {error && <p role="alert" className="admin-form-hint-warn">{error}</p>}
    <div className="admin-toolbar"><span className="admin-toolbar-count" aria-live="polite">총 {rows?.length ?? 0}건</span></div>
    <section className="admin-card">
      <table className="dc-list-table">
        <thead><tr>{['조사', '응답 기간', '상태', '대상', '응답', '응답률', '관리'].map(h => <th scope="col" key={h}>{h}</th>)}</tr></thead>
        <tbody>{!rows?.length ? <tr><td colSpan={7}>{rows ? '등록된 조사가 없습니다. 「조사 등록」으로 월별 조사를 여세요.' : error ? '—' : '불러오는 중…'}</td></tr>
          : rows.map(row => <tr key={row.id}>
            <td>{row.title}</td>
            <td>{dotDate(row.opensOn)} ~ {dotDate(row.closesOn)}</td>
            <td><span className={`admin-chip admin-chip-${STATUS_CHIP[row.status]}`}>{COUNSEL_SURVEY_STATUS_LABEL[row.status]}</span></td>
            <td>{row.targets}명</td>
            <td>{row.responses}명</td>
            <td>{row.targets ? `${Math.round(row.responses / row.targets * 100)}%` : '—'}</td>
            <td><span className="csm-actions">
              <button type="button" className="admin-btn admin-btn-ghost sm" onClick={() => setOpen({ kind: 'result', row })}>결과 보기</button>
              <button type="button" className="admin-btn admin-btn-ghost sm" onClick={() => setOpen({ kind: 'edit', row })}>기간 수정</button>
              {row.responses === 0 && <button type="button" className="admin-btn admin-btn-danger-ghost sm" onClick={() => setOpen({ kind: 'delete', row })}>삭제</button>}
            </span></td>
          </tr>)}</tbody>
      </table>
    </section>
    {open?.kind === 'create' && <SurveyModal row={null} onClose={close} onSaved={done} />}
    {open?.kind === 'edit' && <SurveyModal row={open.row} onClose={close} onSaved={done} />}
    {open?.kind === 'delete' && <DeleteModal row={open.row} onClose={close} onDeleted={done} />}
    {open?.kind === 'result' && <ResultModal row={open.row} onClose={close} />}
  </div>
}
