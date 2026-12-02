import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { LuArrowLeft, LuCircleCheck, LuExternalLink, LuFileText, LuRefreshCw, LuX } from 'react-icons/lu'
import PageNumbers from '../../shared/components/PageNumbers'
import EmptyState from '../components/EmptyState'
import {
  loadResumeConsult, loadResumeConsults, openResumeConsultSession, RESUME_CONSULT_STATUS_LABEL, syncResumeConsult,
  type ResumeConsultDetail, type ResumeConsultPage, type ResumeConsultStatus,
} from '../data/resumeConsults'
import './ResumeConsults.css'

// ─────────────────────────────────────────────────────────────────────────
// 상담 관리 > 자소서 컨설팅(0031, counsel.11) — 학생이 나를 골라 보낸 컨설턴트 컨설팅 신청.
// 컨설팅은 DeepResume 컨설턴트 작업 화면(iframe, Deep_API v8)에서 하고 의견은 Deep 에만 저장된다.
// 완료는 Deep 상태로만 바뀐다(수동 완료 없음). 본문은 신청 시점 사본(우리 DB) — iframe 이 안 열릴 때의 대체 보기.
// ─────────────────────────────────────────────────────────────────────────

const PAGE_SIZE = 20
const message = (e: unknown) => (e instanceof Error ? e.message : '요청을 처리하지 못했습니다.')
const when = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', dateStyle: 'short', timeStyle: 'short' }) : '—'
const gradeText = (grade: number | null) => (grade ? ` · ${grade}학년` : '')

const TABS: { value: ResumeConsultStatus | ''; label: string }[] = [
  { value: 'REQUESTED', label: '신청됨' }, { value: 'DONE', label: '컨설팅 완료' }, { value: 'REJECTED', label: '반려' },
  { value: '', label: '전체' },
]

export default function ResumeConsults() {
  const [status, setStatus] = useState<ResumeConsultStatus | ''>('REQUESTED')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<ResumeConsultPage | null>(null)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    loadResumeConsults(status, page, controller.signal)
      .then(result => { setData(result); setError('') })
      .catch(e => { if (!controller.signal.aborted) setError(message(e)) })
    return () => controller.abort()
  }, [status, page, revision])

  const pages = Math.max(1, Math.ceil((data?.totalCount ?? 0) / PAGE_SIZE))
  return (
    <div className="admin-page resume-consults">
      <header className="admin-page-head">
        <div>
          <h1 className="admin-page-title">자소서 컨설팅</h1>
          <p className="admin-page-desc">학생이 나를 지정해 보낸 자소서 컨설팅 신청입니다. 컨설팅 의견은 DeepResume 에서 남기며 드림캐치에는 저장하지 않습니다.</p>
        </div>
      </header>

      <div className="admin-tabs" role="tablist" aria-label="신청 상태">
        {TABS.map(tab => (
          <button key={tab.label} type="button" role="tab" aria-selected={status === tab.value}
            className={`admin-tab${status === tab.value ? ' active' : ''}`}
            onClick={() => { setData(null); setPage(1); setStatus(tab.value) }}>
            {tab.label}
            {status === tab.value && data && <span className="admin-tab-count">{data.totalCount}</span>}
          </button>
        ))}
      </div>

      {error && <p role="alert" className="rc-error">{error} <button type="button" className="admin-btn" onClick={() => setRevision(n => n + 1)}>다시 조회</button></p>}

      <section className="admin-card">
        {!data ? <p role="status" className="rc-muted">신청을 불러오는 중입니다.</p>
          : data.items.length === 0 ? <EmptyState icon={LuFileText} message="해당하는 자소서 컨설팅 신청이 없습니다." />
          : (
            <>
              <table className="dc-list-table rc-table">
                <thead><tr><th>신청일</th><th>학생</th><th>학과·학년</th><th>자소서</th><th>지원 기업·직무</th><th>상태</th><th aria-label="열기" /></tr></thead>
                <tbody>
                  {data.items.map(row => (
                    <tr key={row.id}>
                      <td>{when(row.requestedAt)}</td>
                      <td>{row.student.name} <small className="rc-muted">{row.student.studentNo}</small></td>
                      <td>{row.student.major}{gradeText(row.student.grade)}</td>
                      <td className="rc-title">{row.resume.title}</td>
                      <td>{[row.resume.company, row.resume.position].filter(Boolean).join(' · ') || '—'}</td>
                      <td><span className={`rc-status is-${row.status.toLowerCase()}`}>{RESUME_CONSULT_STATUS_LABEL[row.status]}</span></td>
                      <td><Link className="admin-btn" to={`/counsel/resume-consults/${encodeURIComponent(row.id)}`}>열기</Link></td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {pages > 1 && <PageNumbers page={page} pages={pages} onChange={setPage} />}
            </>
          )}
      </section>
    </div>
  )
}

export function ResumeConsultDetailPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const [detail, setDetail] = useState<ResumeConsultDetail | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [iframeUrl, setIframeUrl] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    loadResumeConsult(id, controller.signal)
      .then(row => { setDetail(row); setError('') })
      .catch(e => { if (!controller.signal.aborted) setError(message(e)) })
    return () => controller.abort()
  }, [id])

  // Deep 상태를 읽어 「컨설팅 완료」면 서버가 닫는다. 완료 표시는 Deep 상태로만 바뀐다.
  const sync = async () => {
    if (busy) return
    setBusy(true); setError('')
    try { setDetail(await syncResumeConsult(id)) }
    catch (e) { setError(message(e)) }
    finally { setBusy(false) }
  }

  // 작업 화면 iframe — 주소는 60초·1회용이라 열 때마다 새로 받는다.
  const openDeep = async () => {
    if (busy) return
    setBusy(true); setError('')
    try { setIframeUrl((await openResumeConsultSession(id)).iframeUrl) }
    catch (e) { setError(message(e)) }
    finally { setBusy(false) }
  }

  // iframe 이 완료를 알리면(source=deepresume-interview, type=finished) 상태를 다시 읽는다. 보낸 곳(origin)을 확인한다.
  useEffect(() => {
    if (!iframeUrl) return
    const deepOrigin = new URL(iframeUrl).origin
    const onMessage = (event: MessageEvent) => {
      const data = event.data as { source?: string; type?: string } | null
      if (event.origin !== deepOrigin || data?.source !== 'deepresume-interview' || data.type !== 'finished') return
      void syncResumeConsult(id).then(setDetail).catch(e => setError(message(e)))
    }
    window.addEventListener('message', onMessage)
    return () => window.removeEventListener('message', onMessage)
  }, [iframeUrl, id])

  return (
    <div className="admin-page resume-consults">
      <header className="admin-page-head">
        <div>
          <button type="button" className="rc-back" onClick={() => navigate('/counsel/resume-consults')}><LuArrowLeft /> 자소서 컨설팅 목록</button>
          <h1 className="admin-page-title">{detail ? detail.resume.title : '자소서 컨설팅'}</h1>
          {detail && <p className="admin-page-desc">
            {detail.student.name} ({detail.student.studentNo}) · {detail.student.major}{gradeText(detail.student.grade)} · {when(detail.requestedAt)} 신청
          </p>}
        </div>
        {/* 반려(Deep 이 7일 뒤 자동 처리)된 신청은 Deep 이 작업 화면을 열어 주지 않는다(409 not_workable). */}
        {detail && (detail.status === 'REQUESTED' || detail.status === 'DONE') && (
          <div className="rc-head-actions">
            {detail.status === 'REQUESTED' && (
              <button type="button" className="admin-btn" disabled={busy} onClick={sync}><LuRefreshCw /> 상태 새로고침</button>
            )}
            <button type="button" className="admin-btn admin-btn-primary" disabled={busy} onClick={openDeep}>
              <LuExternalLink /> {detail.status === 'DONE' ? 'DeepResume 컨설팅 보기' : 'DeepResume에서 컨설팅하기'}
            </button>
          </div>
        )}
      </header>

      {iframeUrl && (
        <section className="admin-card rc-iframe-card" aria-label="DeepResume 컨설팅 화면">
          <div className="rc-iframe-head">
            <strong>DeepResume 컨설팅 화면</strong>
            <span className="rc-muted">문항별 의견·평점과 종합 의견을 쓰고 완료하면 이 신청이 「컨설팅 완료」로 바뀝니다. 의견은 DeepResume 에만 저장됩니다.</span>
            <button type="button" className="admin-btn" onClick={() => setIframeUrl('')}><LuX /> 닫기</button>
          </div>
          <iframe className="rc-iframe" src={iframeUrl} title="DeepResume 컨설팅 작업 화면" />
        </section>
      )}

      {error && <p role="alert" className="rc-error">{error}</p>}
      {!detail && !error && <p role="status" className="rc-muted">신청을 불러오는 중입니다.</p>}

      {detail && (
        <div className="rc-detail">
          <section className="admin-card rc-resume">
            <div className="rc-resume-head">
              <span className={`rc-status is-${detail.status.toLowerCase()}`}>{RESUME_CONSULT_STATUS_LABEL[detail.status]}</span>
              {detail.closedAt && <span className="rc-muted">{when(detail.closedAt)} 처리</span>}
              {detail.status === 'REJECTED' && <span className="rc-muted">신청 후 7일 안에 컨설팅하지 않아 DeepResume 에서 자동 반려되었습니다.</span>}
            </div>
            <dl className="rc-facts">
              <div><dt>분야</dt><dd>{detail.resume.categoryLabel || '—'}</dd></div>
              <div><dt>지원 기업</dt><dd>{detail.resume.company || '—'}</dd></div>
              <div><dt>직종·직무</dt><dd>{[detail.resume.jobType, detail.resume.position].filter(Boolean).join(' · ') || '—'}</dd></div>
            </dl>
            {detail.message && <p className="rc-request"><strong>학생 요청</strong>{detail.message}</p>}
            {detail.content === null ? (
              <p className="rc-notice">학생이 취소한 신청이라 자소서 본문을 보여 주지 않습니다.</p>
            ) : (
              <>
                {(detail.currentResume.changed || detail.currentResume.deleted) && (
                  <p className="rc-notice">
                    신청 뒤 학생이 자소서를 {detail.currentResume.deleted ? '삭제했습니다' : '고쳤습니다'}. 아래 본문은 신청할 때의 내용입니다.
                  </p>
                )}
                <div className="rc-content">{detail.content}</div>
                <p className="rc-count rc-muted">{detail.content.length.toLocaleString()}자</p>
              </>
            )}
          </section>

          <aside className="admin-card rc-deep" aria-label="컨설팅 안내">
            <LuCircleCheck />
            <strong>컨설팅은 DeepResume 에서</strong>
            <p>「DeepResume에서 컨설팅하기」를 누르면 이 학생 자소서의 컨설팅 작업 화면이 열립니다. 신청 후 7일 안에 마쳐 주세요.</p>
            <p className="rc-muted">컨설팅 의견은 드림캐치에 저장하지 않습니다. 왼쪽 본문은 신청할 때의 사본입니다.</p>
          </aside>
        </div>
      )}
    </div>
  )
}
