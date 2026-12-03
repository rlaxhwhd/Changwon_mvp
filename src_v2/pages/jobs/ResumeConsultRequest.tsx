import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { usePageHead } from '../../components/PageCrumb'
import { getConsultantCards } from '../../data/counselorsRead'
import { useJobStore } from '../../../shared/useJobStore'
import { getAllResumes } from './resumeMock'
import {
  loadMyResumeConsults, openResumeConsultResult, requestResumeConsult, RESUME_CONSULT_STATUS_LABEL, type ResumeConsult,
} from './resumeConsults'
import './JobsWorkspace.css'
import './ResumeConsultRequest.css'

const MESSAGE_LIMIT = 1000
const day = (iso: string | null) => (iso ? iso.slice(0, 10) : '')

/* ── 컨설턴트 컨설팅 신청(0031) — 자소서 1건 · 진로취업상담사 1명 ─────────────── */
export default function ResumeConsultRequest() {
  const [params] = useSearchParams()
  // 자소서 카드 「컨설턴트 컨설팅 보기」(view=last) — 결과 보기 전용 화면이다. 신청 폼·결과 보기 버튼 없이
  // 자소서 전체·지난 신청·가장 최근 결과만 보인다(2026-12-03 사용자 지시).
  const wantLast = params.get('view') === 'last'
  usePageHead(
    wantLast ? '컨설턴트 컨설팅 결과' : '컨설턴트 컨설팅 신청',
    wantLast ? '진로취업상담사의 자소서 컨설팅 결과를 확인합니다.' : '진로취업상담사 한 분을 골라 자소서 컨설팅을 신청합니다.',
  )
  const navigate = useNavigate()
  useJobStore()
  const resume = getAllResumes().find(row => row.id === params.get('resumeId'))
  const counselors = getConsultantCards()
  const [rows, setRows] = useState<ResumeConsult[] | null>(null)
  const [counselorId, setCounselorId] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let alive = true
    loadMyResumeConsults()
      .then(list => { if (alive) setRows(list) })
      .catch((cause: unknown) => { if (alive) { setRows([]); setError(cause instanceof Error ? cause.message : '신청 내역을 불러오지 못했습니다.') } })
    return () => { alive = false }
  }, [])

  const mine = (rows ?? []).filter(row => row.resumeId === resume?.id)
  const open = mine.find(row => row.status === 'REQUESTED')
  const history = mine.filter(row => row.status !== 'REQUESTED')

  const submit = async () => {
    if (!resume || !counselorId || busy) return
    setBusy(true); setError('')
    try {
      const created = await requestResumeConsult(resume.id, counselorId, message.trim())
      setRows(list => [created, ...(list ?? [])])
      setMessage(''); setCounselorId('')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '신청하지 못했습니다. 다시 시도해 주세요.')
    } finally {
      setBusy(false)
    }
  }

  // 완료된 컨설팅 결과는 DeepResume 결과 화면(읽기 전용·PDF)으로 본다 — 주소는 60초·1회용이라 열 때마다 받는다.
  const [result, setResult] = useState<{ id: string; url: string } | null>(null)
  const openResult = async (row: ResumeConsult) => {
    if (busy) return
    setBusy(true); setError('')
    try {
      setResult({ id: row.id, url: (await openResumeConsultResult(row.id)).iframeUrl })
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '컨설팅 결과를 열지 못했습니다.')
    } finally {
      setBusy(false)
    }
  }

  // 결과 보기 전용 화면은 가장 최근에 완료된 컨설팅 결과를 바로 연다(한 번만).
  const [autoOpened, setAutoOpened] = useState(false)
  useEffect(() => {
    if (!wantLast || autoOpened || rows === null) return
    setAutoOpened(true)
    const latest = mine.filter(row => row.status === 'DONE')
      .sort((a, b) => (b.closedAt ?? b.requestedAt).localeCompare(a.closedAt ?? a.requestedAt))[0]
    if (latest) void openResult(latest)
  })

  return (
    <div className={`rcq-wrap jobs-workspace${wantLast ? ' is-view' : ''}`}>
      <button type="button" className="rcq-back" onClick={() => navigate('/jobs/home/cover')}>
        <i className="fa-solid fa-arrow-left" /> 자소서 목록
      </button>

      {!resume ? (
        <p className="rcq-empty" role="alert">신청할 자소서를 찾을 수 없습니다. 자소서 목록에서 다시 골라 주세요.</p>
      ) : (
        <>
          <section className="rcq-resume" aria-label="신청할 자소서">
            <span className="rcq-badge">{resume.categoryLabel}</span>
            <h2>{resume.title}</h2>
            <p className="rcq-meta">
              <span><i className="fa-solid fa-building" /> {resume.company || '기업 미입력'}</span>
              <span><i className="fa-solid fa-briefcase" /> {[resume.jobType, resume.position].filter(Boolean).join(' · ') || '직무 미입력'}</span>
            </p>
            <p className={`rcq-preview${wantLast ? ' is-full' : ''}`}>{resume.content}</p>
          </section>

          {error && <p className="rcq-error" role="alert">{error}</p>}

          {rows === null ? (
            <p className="rcq-empty" role="status">신청 내역을 불러오는 중입니다.</p>
          ) : wantLast ? null : open ? (
            <section className="rcq-open" role="status">
              <div>
                <strong>{open.counselor.name} 상담사에게 신청했습니다.</strong>
                <span>{day(open.requestedAt)} 신청 · 상담사가 DeepResume 에서 컨설팅하면(신청 후 7일 이내) 여기서 결과를 볼 수 있습니다.</span>
              </div>
            </section>
          ) : (
            <section className="rcq-form" aria-labelledby="rcq-pick">
              <h3 id="rcq-pick">상담사 선택</h3>
              {counselors.length === 0 ? (
                <p className="rcq-empty">지금 신청할 수 있는 진로취업상담사가 없습니다.</p>
              ) : (
                <select className="rcq-select" aria-labelledby="rcq-pick" value={counselorId} onChange={e => setCounselorId(e.target.value)}>
                  <option value="">상담사를 선택해 주세요</option>
                  {counselors.map(c => (
                    <option key={c.id} value={c.id}>{c.name} 상담사{c.specialty ? ` · ${c.specialty}` : ''}</option>
                  ))}
                </select>
              )}
              <label className="rcq-message">
                <span>요청 내용 <small>(선택 · {message.length}/{MESSAGE_LIMIT}자)</small></span>
                <textarea value={message} maxLength={MESSAGE_LIMIT} rows={4}
                  placeholder="예) 지원동기 문항이 직무와 잘 이어지는지 봐 주세요."
                  onChange={e => setMessage(e.target.value)} />
              </label>
              <button type="button" className="rcq-submit" disabled={!counselorId || busy} onClick={submit}>
                {busy ? '신청 중…' : '컨설팅 신청'}
              </button>
            </section>
          )}

          {history.length > 0 && (
            <section className="rcq-history" aria-label="지난 신청">
              <h3>지난 신청</h3>
              {history.some(row => row.status === 'REJECTED') && (
                <p className="rcq-note">반려: 신청 후 7일 안에 컨설팅이 진행되지 않아 DeepResume 에서 자동으로 반려된 신청입니다. 다시 신청할 수 있습니다.</p>
              )}
              <ul>
                {history.map(row => (
                  <li key={row.id}>
                    <span>{row.counselor.name} 상담사</span>
                    <span>{day(row.requestedAt)}</span>
                    <span className={`rcq-status is-${row.status.toLowerCase()}`}>{RESUME_CONSULT_STATUS_LABEL[row.status]}</span>
                    {row.status === 'DONE' && !wantLast && (
                      <button type="button" className="rcq-result-btn" disabled={busy} onClick={() => openResult(row)}>결과 보기</button>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          )}

          {result && (
            <section className="rcq-result" aria-label="컨설팅 결과">
              <div className="rcq-result-head">
                <h3>컨설팅 결과</h3>
                {!wantLast && <button type="button" className="rcq-result-close" onClick={() => setResult(null)}>닫기</button>}
              </div>
              <iframe className="rcq-iframe" src={result.url} title="DeepResume 컨설팅 결과" />
            </section>
          )}
        </>
      )}
    </div>
  )
}
