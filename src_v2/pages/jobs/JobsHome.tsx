import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Modal from '../../components/Modal'
import { deleteUserResume, getAllResumes, loadEvaluatedResumeIds, type SavedResume } from './resumeMock'
import { doneConsultResumeIds, loadMyResumeConsults, openConsultByResume, type ResumeConsult } from './resumeConsults'
import { useJobStore } from '../../../shared/useJobStore'
import './JobsHome.css'
import './JobsWorkspace.css'
import { usePageHead } from '../../components/PageCrumb'

/* ── AI 자소서/인터뷰 홈 ─────────────────────────────────────────── */
export default function JobsHome() {
  usePageHead('AI 자소서')
  const navigate = useNavigate()
  // 자소서 정본은 서버다 — 삭제하면 AI 자소서 화면에서도 같이 사라진다.
  useJobStore()
  const [, refresh] = useState(0)
  const resumes = getAllResumes()
  const [viewResume, setViewResume] = useState<SavedResume | null>(null)
  // 컨설팅 받은 자소서 id. null = 아직 모름(조회 중·실패) — 그동안은 「컨설팅 하기」로 둔다.
  const [evaluated, setEvaluated] = useState<Set<string> | null>(null)
  const [evaluatedError, setEvaluatedError] = useState('')
  // Deep 에 올라간 자소서가 있을 때만 묻는다. 목록이 바뀌면(삭제·새 저장) 다시 묻는다.
  const linkedKey = resumes.filter(resume => resume.deepLinked).map(resume => resume.id).join(',')

  useEffect(() => {
    if (!linkedKey) { setEvaluated(new Set()); return }
    let alive = true
    loadEvaluatedResumeIds()
      .then(ids => { if (alive) { setEvaluated(ids); setEvaluatedError('') } })
      .catch((cause: unknown) => {
        if (alive) setEvaluatedError(cause instanceof Error ? cause.message : '컨설팅 이력을 불러오지 못했습니다.')
      })
    return () => { alive = false }
  }, [linkedKey])

  // 컨설턴트 컨설팅 진행 중 신청(자소서별). 못 읽으면 버튼은 「컨설턴트 컨설팅」으로 두고 신청 화면이 다시 판정한다.
  const [openConsults, setOpenConsults] = useState<Map<string, ResumeConsult>>(() => new Map())
  // 컨설턴트 컨설팅을 받은 자소서 — 진행 중 신청이 없으면 「컨설턴트 컨설팅 보기」로 결과를 바로 연다.
  const [doneConsults, setDoneConsults] = useState<Set<string>>(() => new Set())
  useEffect(() => {
    if (resumes.length === 0) return
    let alive = true
    loadMyResumeConsults()
      .then(rows => { if (alive) { setOpenConsults(openConsultByResume(rows)); setDoneConsults(doneConsultResumeIds(rows)) } })
      .catch(() => { /* 버튼 문구만 기본값으로 남는다 */ })
    return () => { alive = false }
  }, [resumes.length])

  const openConsulting = (resume: SavedResume) => {
    const view = evaluated?.has(resume.id)
    navigate(`/jobs/home/consulting?resumeId=${encodeURIComponent(resume.id)}${view ? '&view=last' : ''}`)
  }

  const [deleting, setDeleting] = useState<SavedResume | null>(null)
  const [deleteBusy, setDeleteBusy] = useState(false)
  const [deleteError, setDeleteError] = useState('')
  const confirmDelete = async () => {
    if (!deleting || deleteBusy) return
    setDeleteBusy(true)
    setDeleteError('')
    try {
      await deleteUserResume(deleting.id)
      setDeleting(null)
      refresh(x => x + 1)
    } catch (cause: unknown) {
      setDeleteError(cause instanceof Error ? cause.message : '삭제하지 못했습니다.')
    } finally {
      setDeleteBusy(false)
    }
  }

  return (
    <div className="jh-wrap jobs-workspace">
      {/* 목록 머리 — 건수 + 할 일 버튼. 전에는 맨 아래 큰 카드 두 장이 같은 이동을 맡아 목록이 길면 보이지 않았다. */}
      <div className="jh-toolbar">
        <h2>작성된 자소서 <span className="jh-count">{resumes.length}</span></h2>
        <div className="jh-toolbar-actions">
          <button type="button" className="jh-btn jh-btn--ghost" onClick={() => navigate('/jobs/home/consulting')}>
            <i className="fa-solid fa-magnifying-glass-chart" aria-hidden="true" /> AI 컨설팅
          </button>
          <button type="button" className="jh-btn jh-btn--primary" onClick={() => navigate('/jobs/home/resume')}>
            <i className="fa-solid fa-plus" aria-hidden="true" /> 새 자소서 생성
          </button>
        </div>
      </div>
      {evaluatedError && <p className="jh-notice" role="alert">컨설팅 이력을 불러오지 못했습니다. {evaluatedError}</p>}

      {resumes.length === 0 ? (
        <div className="jh-empty">
          <i className="fa-solid fa-file-circle-plus" />
          <p>아직 작성된 자소서가 없습니다.</p>
          <button type="button" className="jh-btn jh-btn--primary" onClick={() => navigate('/jobs/home/resume')}>
            <i className="fa-solid fa-wand-magic-sparkles" aria-hidden="true" /> AI로 첫 자소서 만들기
          </button>
        </div>
      ) : (
        <div className="jh-resume-grid">
          {resumes.map(resume => (
            <article
              key={resume.id}
              className="jh-resume-card"
              onClick={() => setViewResume(resume)}
            >
              <div className="jh-resume-top">
                <span className="jh-resume-badge">{resume.categoryLabel}</span>
                <button
                  className="jh-resume-del"
                  onClick={e => { e.stopPropagation(); setDeleteError(''); setDeleting(resume) }}
                  aria-label={`${resume.title} 삭제`}
                >
                  <i className="fa-solid fa-trash" />
                </button>
              </div>
              <h3 className="jh-resume-title">{resume.title}</h3>
              <div className="jh-resume-meta">
                <span><i className="fa-solid fa-building" /> {resume.company}</span>
                <span><i className="fa-solid fa-briefcase" /> {resume.jobType} · {resume.position}</span>
              </div>
              <p className="jh-resume-preview">{resume.content}</p>
              <div className="jh-resume-foot">
                <span><i className="fa-solid fa-calendar" /> {resume.createdAt.slice(0, 10)}</span>
                <span>{resume.content.length}자</span>
              </div>
              <div className="jh-resume-actions">
                <button
                  type="button"
                  className={`jh-resume-consult${evaluated?.has(resume.id) ? ' is-view' : ''}`}
                  onClick={e => { e.stopPropagation(); openConsulting(resume) }}
                >
                  <i className={`fa-solid ${evaluated?.has(resume.id) ? 'fa-clipboard-check' : 'fa-magnifying-glass-chart'}`} />
                  {evaluated?.has(resume.id) ? 'AI 컨설팅 보기' : 'AI 컨설팅'}
                </button>
                {/* 컨설턴트 컨설팅(0031) — 진행 중이면 「신청됨」, 받은 적 있으면 「보기」(신청 화면이 최근 결과를 바로 연다). */}
                {(() => {
                  const requested = openConsults.has(resume.id)
                  const done = !requested && doneConsults.has(resume.id)
                  return (
                    <button
                      type="button"
                      className={`jh-resume-consult is-consultant${requested || done ? ' is-view' : ''}`}
                      onClick={e => { e.stopPropagation(); navigate(`/jobs/home/cover/consultant?resumeId=${encodeURIComponent(resume.id)}${done ? '&view=last' : ''}`) }}
                    >
                      <i className={`fa-solid ${requested ? 'fa-user-check' : done ? 'fa-clipboard-check' : 'fa-user-tie'}`} />
                      {requested ? '컨설턴트 신청됨' : done ? '컨설턴트 컨설팅 보기' : '컨설턴트 컨설팅'}
                    </button>
                  )
                })()}
              </div>
            </article>
          ))}
        </div>
      )}

      {/* 삭제 확인 — 휴지통 한 번에 바로 지워졌다(되돌릴 수 없다). */}
      <Modal open={deleting !== null} onClose={() => !deleteBusy && setDeleting(null)} title="자소서 삭제" size="sm">
        {deleting && (
          <div className="jh-confirm">
            <p><strong>{deleting.title}</strong> 자소서를 삭제할까요? 삭제하면 되돌릴 수 없습니다.</p>
            {deleteError && <p className="jh-notice" role="alert">{deleteError}</p>}
            <div className="jh-confirm-actions">
              <button type="button" className="jh-btn jh-btn--ghost" disabled={deleteBusy} onClick={() => setDeleting(null)}>취소</button>
              <button type="button" className="jh-btn jh-btn--danger" disabled={deleteBusy} onClick={() => void confirmDelete()}>
                {deleteBusy ? '삭제하는 중…' : '삭제'}
              </button>
            </div>
          </div>
        )}
      </Modal>

      {/* 자소서 상세 보기 모달 */}
      <Modal
        open={viewResume !== null}
        onClose={() => setViewResume(null)}
        title={viewResume?.title ?? ''}
        size="md"
      >
        {viewResume && (
          <div className="jh-view">
            <div className="jh-view-tags">
              <span className="jh-resume-badge">{viewResume.categoryLabel}</span>
              <span className="jh-view-date">
                <i className="fa-solid fa-calendar" /> {viewResume.createdAt.slice(0, 10)}
              </span>
            </div>
            <div className="jh-view-info">
              <span><i className="fa-solid fa-building" /> {viewResume.company}</span>
              <span><i className="fa-solid fa-briefcase" /> {viewResume.jobType} · {viewResume.position}</span>
            </div>
            <div className="jh-view-content">{viewResume.content}</div>
            <div className="jh-view-foot">{viewResume.content.length}자</div>
          </div>
        )}
      </Modal>
    </div>
  )
}
