import { LuBriefcase, LuDownload, LuPlus } from 'react-icons/lu'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import EmptyState from '../components/EmptyState'
import AdminModal from '../components/AdminModal'
import JobWishersModal from '../components/JobWishersModal'
import { getInternalJobs, jobDeadlineAt, jobExportRows, jobHighlights, jobPostedDate, removeJob } from '../data/jobsSource'
import type { JobPosting } from '../data/jobsSource'
import { JOB_CODE_GROUPS, jobLabelsOf, jobOptions } from '../data/schema/job'
import { isRecommendedInternal, summarizeJob } from '../data/jobApplications'
import { EMPTY_JOB_FILTERS, JOB_RECRUIT_STATUSES, filterJobs, jobRecruitStatus } from '../data/jobManageFilter'
import type { JobManageFilters, JobRecruitStatus, JobSearchField } from '../data/jobManageFilter'
import { jobCapability } from '../../shared/jobStore'
import { useJobStore } from '../../shared/useJobStore'
import { downloadXlsx } from '../../shared/xlsx'

// ─────────────────────────────────────────────────────────────────────────
// 교내공고 관리 — 비교과 「프로그램 관리」(ProgramManage)와 같은 필터·표·엑셀 구성(2026-12-16 사용자 확정).
// 추천·일반을 나누지 않고 등록 순서대로 한 표에 두며, 추천 공고는 「추천채용」 표시로만 구분한다.
// 조회·찜 수는 서버 DTO(viewCount·wishCount). 지원·최종합격·찜 숫자는 파란 글자로 눌러진다는 것을 알린다 —
// 지원·최종합격은 그 공고의 지원자관리로, 찜은 찜한 학생 목록(GET /jobs/{id}/wishers)을 그때만 연다.
// ─────────────────────────────────────────────────────────────────────────

const SELECTS: { key: 'careerType' | 'gender' | 'employmentType' | 'companyType' | 'region'; label: string; group: string }[] = [
  { key: 'careerType', label: '경력여부', group: JOB_CODE_GROUPS.careerType },
  { key: 'gender', label: '성별', group: JOB_CODE_GROUPS.gender },
  { key: 'employmentType', label: '근무형태', group: JOB_CODE_GROUPS.employmentType },
  { key: 'companyType', label: '기업구분', group: JOB_CODE_GROUPS.companyType },
  { key: 'region', label: '지역', group: JOB_CODE_GROUPS.region },
]

function statusClass(status: JobRecruitStatus): string {
  if (status === '모집중') return 'admin-chip-ok'
  if (status === '마감임박') return 'admin-chip-penalty'
  return 'admin-chip-cancel'
}

function deadlineText(job: JobPosting): string {
  if (job.deadlineMode === 'ALWAYS') return '상시'
  const at = jobDeadlineAt(job)?.slice(0, 10) ?? ''
  return job.deadlineMode === 'ON_HIRE' ? `채용시 ${at}`.trim() : at
}

export default function JobManage() {
  const navigate = useNavigate()
  useJobStore()
  const jobs = getInternalJobs()
  const [draft, setDraft] = useState<JobManageFilters>(EMPTY_JOB_FILTERS)
  const [filters, setFilters] = useState<JobManageFilters>(EMPTY_JOB_FILTERS)
  const [checked, setChecked] = useState<Set<string>>(new Set())
  const [wishersOf, setWishersOf] = useState<JobPosting | null>(null)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState('')

  // 등록순(최신이 위) — 번호는 가장 먼저 등록한 공고가 1번이다.
  const visible = filterJobs(jobs, filters)
  // 지원·최종합격 수는 지원 스토어를 읽을 권한(jobs.4)이 있을 때만 안다 — 없으면 '—'로 둔다.
  const applicantsOf = jobCapability().canManageApplicants ? (job: JobPosting) => summarizeJob(job.id) : null
  const selectedJobs = visible.filter(job => checked.has(job.id))
  const allChecked = visible.length > 0 && visible.every(job => checked.has(job.id))
  const today = new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Seoul' }).replaceAll('-', '')

  const change = <K extends keyof JobManageFilters>(key: K, value: JobManageFilters[K]) => setDraft(old => ({ ...old, [key]: value }))
  const toggled = <T,>(list: T[], value: T) => list.includes(value) ? list.filter(x => x !== value) : [...list, value]

  // 필터로 가려진 공고가 선택에 남아 삭제되면 안 된다.
  const search = (event: FormEvent) => { event.preventDefault(); setFilters(draft); setChecked(new Set()) }
  const toggleCheck = (id: string) => setChecked(prev => { const next = new Set(prev); if (next.has(id)) next.delete(id); else next.add(id); return next })

  // 고른 공고가 있으면 그것만, 없으면 목록 전체를 받는다(프로그램 관리와 같은 규칙).
  const download = () => downloadXlsx(`교내채용공고_${today}.xlsx`, jobExportRows(selectedJobs.length ? selectedJobs : visible, applicantsOf))

  const deleteSelected = async () => {
    setDeleting(true); setDeleteError('')
    const failures: string[] = []
    for (const id of checked) {
      const job = jobs.find(j => j.id === id)
      if (!job) continue
      try {
        await removeJob(id, job.version)
        setChecked(prev => { const next = new Set(prev); next.delete(id); return next })
      } catch (error) { failures.push(`${job.role}: ${error instanceof Error ? error.message : '삭제 실패'}`) }
    }
    setDeleting(false)
    if (failures.length) setDeleteError(failures.join('\n'))
    else setDeleteOpen(false)
  }

  const edit = (job: JobPosting) => navigate(`/jobs/${job.id}/edit`)

  return (
    <div className="admin-page">
      <header className="admin-page-head">
        <div>
          <h1 className="admin-page-title">교내공고 관리</h1>
          <p className="admin-page-desc">등록된 교내 채용공고를 등록 순서대로 확인하고 관리합니다.</p>
        </div>
      </header>

      <form className="admin-card admin-program-filter" onSubmit={search}>
        <div className="admin-program-filter-row">
          {SELECTS.map(({ key, label, group }) => (
            <label key={key} className="admin-select"><select aria-label={label} value={draft[key]} onChange={e => change(key, e.target.value)}>
              <option value="">{label}</option>
              {jobOptions(group).map(o => <option key={o.code} value={o.code}>{o.label}</option>)}
            </select></label>
          ))}
          <button type="submit" className="admin-btn admin-btn-primary admin-filter-submit admin-program-filter-submit">검색</button>
        </div>
        <div className="admin-program-filter-row">
          <span className="admin-program-filter-label">등록일</span>
          <div className="admin-date-range">
            <label className="admin-dot-date">{draft.postedFrom.replaceAll('-', '.') || 'YYYY.MM.DD'}<input type="date" aria-label="등록일 시작" max={draft.postedTo || undefined} value={draft.postedFrom} onChange={e => change('postedFrom', e.target.value)} /></label>
            ~
            <label className="admin-dot-date">{draft.postedTo.replaceAll('-', '.') || 'YYYY.MM.DD'}<input type="date" aria-label="등록일 끝" min={draft.postedFrom || undefined} value={draft.postedTo} onChange={e => change('postedTo', e.target.value)} /></label>
          </div>
        </div>
        <div className="admin-program-filter-row">
          <span className="admin-program-filter-label">모집상태</span>
          {JOB_RECRUIT_STATUSES.map(status => (
            <label key={status} className="admin-check">
              <input type="checkbox" checked={draft.statuses.includes(status)} onChange={() => change('statuses', toggled(draft.statuses, status))} />
              <span>{status}</span>
            </label>
          ))}
          <span className="admin-program-filter-label">상세검색</span>
          <label className="admin-select"><select aria-label="검색 구분" value={draft.searchField} onChange={e => change('searchField', e.target.value as JobSearchField)}>
            <option value="all">전체</option>
            <option value="company">회사명</option>
            <option value="role">모집제목</option>
          </select></label>
          <div className="admin-search"><input aria-label="검색어" placeholder="검색어 입력" value={draft.q} onChange={e => change('q', e.target.value)} /></div>
        </div>
        <div className="admin-program-filter-row">
          <span className="admin-program-filter-label">직종</span>
          {jobOptions(JOB_CODE_GROUPS.category).map(o => (
            <label key={o.code} className="admin-check">
              <input type="checkbox" checked={draft.categories.includes(o.code)} onChange={() => change('categories', toggled(draft.categories, o.code))} />
              <span>{o.label}</span>
            </label>
          ))}
        </div>
      </form>

      <section className="admin-card">
        <div className="admin-program-list-bar">
          <span>Total <strong>{visible.length}</strong> ea{selectedJobs.length > 0 && <> · <strong>{selectedJobs.length}</strong>개 선택</>}</span>
          <div className="admin-head-actions">
            <Link to="/jobs/new" className="admin-btn admin-btn-primary sm"><LuPlus /> 공고 등록</Link>
            <button type="button" className="admin-btn admin-btn-primary sm" disabled={visible.length === 0} onClick={download}
              title="선택한 공고(없으면 목록 전체)를 엑셀로 받습니다">
              <LuDownload /> 엑셀 다운로드
            </button>
            <button type="button" className="admin-btn admin-btn-danger sm" disabled={selectedJobs.length === 0}
              onClick={() => { setDeleteError(''); setDeleteOpen(true) }}>선택 삭제</button>
          </div>
        </div>

        {visible.length === 0 ? (
          jobs.length === 0
            ? <EmptyState icon={LuBriefcase} title="등록된 교내 채용공고가 없습니다" message="공고를 등록하면 이곳에서 관리할 수 있습니다."
                action={{ label: '공고 등록', onClick: () => navigate('/jobs/new') }} />
            : <EmptyState icon={LuBriefcase} title="조건에 맞는 공고가 없습니다" message="필터를 바꿔 다시 검색해 주세요." />
        ) : (
          <div className="admin-roster admin-job-manage-roster">
            <div className="admin-roster-head">
              <span className="admin-check-cell"><input type="checkbox" checked={allChecked} aria-label="전체 선택"
                onChange={() => setChecked(allChecked ? new Set() : new Set(visible.map(job => job.id)))} /></span>
              <span>번호</span><span>등록일</span><span>회사명</span><span>모집제목</span><span>지역</span><span>마감일</span>
              <span>조회</span><span>지원</span><span>최종합격</span><span>찜</span><span>모집상태</span>
            </div>
            {visible.map((job, index) => {
              const applicants = applicantsOf?.(job)
              const status = jobRecruitStatus(job)
              return (
                <div key={job.id} role="button" tabIndex={0}
                  className={`admin-roster-row${status === '마감' ? ' is-closed' : ''}`}
                  onClick={() => edit(job)}
                  onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); edit(job) } }}>
                  <span className="admin-roster-cell admin-check-cell" onClick={e => e.stopPropagation()} onKeyDown={e => e.stopPropagation()}>
                    <input type="checkbox" checked={checked.has(job.id)} onChange={() => toggleCheck(job.id)} aria-label={`${job.role} 선택`} />
                  </span>
                  <span className="admin-roster-cell">{visible.length - index}</span>
                  <span className="admin-roster-cell">{jobPostedDate(job)}</span>
                  <span className="admin-roster-cell">{job.company}</span>
                  <span className="admin-roster-cell admin-job-title-cell">
                    <span className="admin-job-badges">
                      {job.recruitType === 'RECOMMENDATION' && <span className="admin-chip admin-chip-done">추천채용</span>}
                      {jobHighlights(job).filter(tag => tag !== '오늘마감').map(tag => <span key={tag} className="admin-chip admin-chip-wait">{tag}</span>)}
                    </span>
                    <strong>{job.role}</strong>
                  </span>
                  <span className="admin-roster-cell">{jobLabelsOf(JOB_CODE_GROUPS.region, job.regions).join(', ') || job.location || '—'}</span>
                  <span className="admin-roster-cell">{deadlineText(job)}</span>
                  <span className="admin-roster-cell">{job.viewCount ?? 0}</span>
                  {/* 지원·최종합격 = 그 공고의 추천채용 지원자관리로 간다(추천 공고만 지원을 받는다). */}
                  {(['total', 'passed'] as const).map(key => (
                    <span key={key} className="admin-roster-cell" onClick={e => e.stopPropagation()} onKeyDown={e => e.stopPropagation()}>
                      {!applicants ? '—' : isRecommendedInternal(job)
                        ? <Link className="admin-job-count-link" to={`/jobs/applicants/${job.id}`} title="지원자 관리로 이동"
                            aria-label={`${job.role} ${key === 'total' ? '지원' : '최종합격'} ${applicants[key]}명 — 지원자 관리`}>{applicants[key]}</Link>
                        : applicants[key]}
                    </span>
                  ))}
                  <span className="admin-roster-cell admin-job-wish-cell" onClick={e => e.stopPropagation()} onKeyDown={e => e.stopPropagation()}>
                    <button type="button" className="admin-job-count-link" aria-label={`${job.role} 찜한 학생 ${job.wishCount ?? 0}명 목록 보기`} title="찜한 학생 목록"
                      onClick={() => setWishersOf(job)}>{job.wishCount ?? 0}</button>
                  </span>
                  <span><span className={`admin-chip ${statusClass(status)}`}>{status}</span></span>
                </div>
              )
            })}
          </div>
        )}
      </section>

      {wishersOf && <JobWishersModal job={wishersOf} onClose={() => setWishersOf(null)} />}
      {deleteOpen && <AdminModal title="채용공고 삭제" onClose={() => { if (!deleting) setDeleteOpen(false) }}>
        <p>선택한 {checked.size}개 공고를 삭제합니다. 학생 화면에서 사라지며, 지원·전형 이력은 그대로 보존됩니다.</p>
        {deleteError && <p role="alert" style={{ whiteSpace: 'pre-line' }}>{deleteError}</p>}
        <div className="admin-head-actions">
          <button type="button" className="admin-btn" disabled={deleting} onClick={() => setDeleteOpen(false)}>취소</button>
          <button type="button" className="admin-btn admin-btn-danger" disabled={deleting || checked.size === 0} onClick={() => { void deleteSelected() }}>{deleting ? '삭제 중…' : '삭제'}</button>
        </div>
      </AdminModal>}
    </div>
  )
}
