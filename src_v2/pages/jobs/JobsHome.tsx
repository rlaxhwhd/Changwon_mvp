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
  usePageHead('AI 자소서', 'AI가 작성을 도와주고, 완성된 자소서를 평가해드립니다.')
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

  const removeResume = (id: string) => {
    void deleteUserResume(id).then(() => refresh(x => x + 1)).catch(() => { /* 서버 상태 유지 */ })
  }

  return (
    <div className="jh-wrap jobs-workspace">
      {/* 헤더 */}
      {/* 작성된 자소서 */}
      <div className="jh-section-head">
        <h2><i className="fa-solid fa-folder-open" /> 작성된 자소서</h2>
        <p>총 {resumes.length}개의 자소서가 저장되어 있습니다.</p>
      </div>
      {evaluatedError && <p className="jh-notice" role="alert">컨설팅 이력을 불러오지 못했습니다. {evaluatedError}</p>}

      {resumes.length === 0 ? (
        <div className="jh-empty">
          <i className="fa-solid fa-file-circle-plus" />
          <p>아직 작성된 자소서가 없습니다.</p>
          <span>아래 [AI 자소서 생성] 버튼을 눌러 첫 자소서를 만들어보세요.</span>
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
                  onClick={e => { e.stopPropagation(); removeResume(resume.id) }}
                  aria-label="삭제"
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

      {/* 액션 버튼 */}
      <div className="jh-actions">
        <button className="jh-action jh-action--create" onClick={() => navigate('/jobs/home/resume')}>
          <span className="jh-action-icon">
            <i className="fa-solid fa-wand-magic-sparkles" />
          </span>
          <span className="jh-action-text">
            <strong>AI 자소서 생성</strong>
            <small>기본정보 입력부터 AI 생성까지 한 번에</small>
          </span>
          <i className="fa-solid fa-arrow-right jh-action-arrow" />
        </button>

        <button className="jh-action jh-action--consult" onClick={() => navigate('/jobs/home/consulting')}>
          <span className="jh-action-icon">
            <i className="fa-solid fa-magnifying-glass-chart" />
          </span>
          <span className="jh-action-text">
            <strong>AI 컨설팅</strong>
            <small>작성된 자소서를 AI가 평가합니다</small>
          </span>
          <i className="fa-solid fa-arrow-right jh-action-arrow" />
        </button>
      </div>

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
