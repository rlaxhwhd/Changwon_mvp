import { studentDisplayName } from '../../shared/studentDisplayName'
import { useExportSelection } from '../../shared/useExportSelection'
// ─────────────────────────────────────────────────────────────────────────────
// 추천채용 지원자관리 — 공고 1건
//
// 지원자 목록 하나만 둔다(2026-12-16 사용자 확정 — 전형 단계 정의·관리 카드와 「관리」 열을 뺐다).
// 「전형」 칸의 드롭다운으로 지원 · 전형 단계 · 최종합격 · 탈락을 바로 지정한다(POST …/stage, 이력 SET_STAGE).
// 「제출 서류」 = 학생이 덧붙인 추가 서류 목록(줄마다 하나, 내려받기), 「지원서」 = 입사지원서 또는 포트폴리오 제출본.
//
// 상태 전이·정합성·집계는 전부 서버가 한다 — 이 화면은 부르고 그린다.
// 쓰기는 async 이고 실패하면 사유가 화면에 남는다(조용히 삼키지 않는다).
// ─────────────────────────────────────────────────────────────────────────────
import { useMemo, useState } from 'react'
import { Link, Navigate, useParams } from 'react-router-dom'
import { LuArrowLeft, LuDownload, LuFileText, LuUsers } from 'react-icons/lu'
import EmptyState from '../components/EmptyState'
import { PageTitle } from '../components/PageCrumb'
import { wrapDept } from '../components/wrapEvery'
import { getJobById, jobDdayLabel } from '../data/jobsSource'
import {
  APPLICANT_FILTER_ALL,
  APPLICATION_STATUS_LABEL,
  attachmentUrl,
  getApplicantFilterOptions,
  isRecommendedInternal,
  queryJobApplicants,
  setApplicationStage,
  stageSelectOptions,
  stageSelectValue,
  summarizeJob,
} from '../data/jobApplications'
import { fetchJobApplicantCsv } from '../data/jobApplicationExport'
import { JOB_CODE_GROUPS, jobLabelOf } from '../data/schema/job'
import { enrollStatusClass } from '../data/studentRoster'
import type { EnrollStatus } from '../data/studentRoster'
import { useAsyncAction } from '../../shared/useAsyncAction'
import { downloadXlsx, parseCsv } from '../../shared/xlsx'
import { useJobStore } from '../../shared/useJobStore'
import type { JobApplication } from '../data/schema/jobApplication'

export default function JobApplicants() {
  const { jobId } = useParams()
  // 저장 뒤 스토어가 서버에서 다시 읽어 발행하면 여기서 갱신된다.
  const tick = useJobStore()
  const { run, saving, error } = useAsyncAction()
  // 전형 단계 필터 — 'ALL' | 단계 id | 상태 코드. 판정은 데이터층(queryJobApplicants)이 한다.
  const [stageFilter, setStageFilter] = useState<string>(APPLICANT_FILTER_ALL)

  const job = jobId ? getJobById(jobId) : undefined
  const filterOptions = useMemo(() => (jobId ? getApplicantFilterOptions(jobId) : []), [jobId, tick])
  const stageOptions = useMemo(() => (jobId ? stageSelectOptions(jobId) : []), [jobId, tick])
  const applications = useMemo(
    () => (jobId ? queryJobApplicants(jobId, stageFilter) : []),
    [jobId, stageFilter, tick],
  )
  const summary = useMemo(() => (jobId ? summarizeJob(jobId) : undefined), [jobId, tick])

  const selection = useExportSelection(JSON.stringify([jobId, stageFilter]), applications, row => row.id)

  // 지원 접수 대상이 아닌 공고는 이 화면에 들어올 이유가 없다.
  if (!job || !isRecommendedInternal(job)) return <Navigate to="/jobs/applicants" replace />

  const changeStage = (application: JobApplication, name: string, target: string) => {
    const label = stageOptions.find(o => o.value === target)?.label ?? target
    if (!window.confirm(`${studentDisplayName(name, application.studentId)} 지원자를 「${label}」(으)로 바꿉니다.`)) return
    void run(() => setApplicationStage(application.id, target))
  }

  const downloadExcel = () => {
    if (!jobId || !selection.count) return
    void run(async () => {
      // 명단은 서버가 만든다 — 목록·집계와 같은 필터와 범위를 쓰고 다운로드가 감사된다.
      const body = await fetchJobApplicantCsv({ postingId: jobId }, selection.ids)
      const today = new Date().toISOString().slice(0, 10).replaceAll('-', '')
      downloadXlsx(`${job.company}_지원자현황_${today}.xlsx`, parseCsv(body))
    })
  }

  return (
    <div className="admin-page">
      <Link to="/jobs/applicants" className="admin-inline-link">
        <LuArrowLeft /> 추천채용 지원자관리
      </Link>

      <header className="admin-page-head">
        <div>
          <PageTitle>[추천채용] {job.company} — {job.role}</PageTitle>
          <p className="admin-page-meta">
            {job.companyType && `${jobLabelOf(JOB_CODE_GROUPS.companyType, job.companyType)} · `}마감 {jobDdayLabel(job)}
            {summary && ` · 지원 ${summary.total}명 (진행중 ${summary.open} · 합격 ${summary.passed} · 탈락 ${summary.rejected})`}
          </p>
        </div>
        <div className="admin-head-actions">
          <button
            type="button"
            className="admin-btn admin-btn-primary"
            onClick={downloadExcel}
            disabled={!selection.count || saving}
          >
            <LuDownload /> {saving ? '처리 중…' : `엑셀 다운로드 (${selection.count})`}
          </button>
        </div>
      </header>

      {error && <p className="admin-form-error" role="alert">{error}</p>}

      <section className="admin-card">
        <div className="admin-card-head">
          <h2>지원자 현황</h2>
          <span className="admin-card-count">{applications.length}명</span>
        </div>

        {/* 전형 단계 필터 — 선택지·인원 모두 데이터층이 만든다(getApplicantFilterOptions).
            교내 절차(서류 검토·기업 전달)도 실제 진행 단계라 함께 나온다. */}
        <div className="admin-filterbar">
          <label className="admin-select">
            <span>전형 단계</span>
            <select value={stageFilter} onChange={e => setStageFilter(e.target.value)}>
              {filterOptions.map(o => (
                <option key={o.value} value={o.value}>{o.label} ({o.count})</option>
              ))}
            </select>
          </label>
          {stageFilter !== APPLICANT_FILTER_ALL && (
            <button
              type="button"
              className="admin-btn admin-btn-ghost"
              onClick={() => setStageFilter(APPLICANT_FILTER_ALL)}
            >
              필터 해제
            </button>
          )}
        </div>

        {applications.length === 0 ? (
          <EmptyState
            icon={LuUsers}
            title={stageFilter === APPLICANT_FILTER_ALL ? '아직 지원자가 없습니다' : '이 단계에 있는 지원자가 없습니다'}
            message={stageFilter === APPLICANT_FILTER_ALL
              ? '학생이 교내 채용공고에서 지원하면 이곳에 표시됩니다.'
              : '다른 전형 단계를 선택하거나 필터를 해제해 보세요.'}
          />
        ) : (
          <div className="admin-roster admin-jobapp-applicant-roster">
            <div className="admin-roster-head">
              <span>{selection.header}</span><span>번호</span><span>학생</span>
              <span>학번</span>
              <span>학과</span>
              <span>학년</span>
              <span>학적</span>
              <span>지원일</span>
              <span>제출 서류</span>
              <span>전형</span>
              <span>지원서</span>
            </div>
            {applications.map((a, index) => {
              // 표시는 신청 시점 스냅샷을 쓴다(CLAUDE.md 규칙 2).
              const snap = a.currentAttempt
              const name = snap?.studentName ?? a.studentName ?? a.studentId
              const enrollment = snap?.enrollmentStatus ?? ''
              const resume = attachmentUrl(snap)
              const documents = snap?.documents ?? []
              const canceled = a.status === 'CANCELED'
              return (
                <div key={a.id} className="admin-roster-row">
                  <span>{selection.checkbox(a, name)}</span><span>{index + 1}</span><span className="admin-roster-student"><strong>{studentDisplayName(name, a.studentId)}</strong></span>
                  <span className="admin-roster-cell">{snap?.studentNo ?? ''}</span>
                  <span className="admin-roster-cell">{wrapDept(snap?.deptLabel ?? snap?.studentMajor ?? '')}</span>
                  <span className="admin-roster-cell">{snap?.grade ? `${snap.grade}학년` : ''}</span>
                  <span className="admin-roster-cell">
                    <span className={enrollStatusClass(enrollment as EnrollStatus)}>{enrollment}</span>
                  </span>
                  <span className="admin-roster-cell">
                    {a.appliedAt.slice(0, 10)}
                    {a.lastEventAt && <small>변경 {a.lastEventAt.slice(0, 10)}</small>}
                  </span>
                  {/* 추가 서류 — 줄마다 하나. 다운로드는 권한을 확인하는 API 경로이고 열람이 감사된다. */}
                  <span className="admin-roster-cell admin-jobapp-docs">
                    {documents.length ? documents.map(d => (
                      <a key={d.id} href={d.downloadUrl} target="_blank" rel="noreferrer" title={d.name}>{d.name}</a>
                    )) : '—'}
                  </span>
                  <span className="admin-roster-cell">
                    <select
                      className="admin-jobapp-stage"
                      aria-label={`${studentDisplayName(name, a.studentId)} 전형`}
                      value={canceled ? 'CANCELED' : stageSelectValue(a)}
                      disabled={canceled || saving}
                      onChange={e => changeStage(a, name, e.target.value)}
                    >
                      {canceled
                        ? <option value="CANCELED">{APPLICATION_STATUS_LABEL.CANCELED}</option>
                        : stageOptions.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
                    </select>
                  </span>
                  <span className="admin-request-actions">
                    {/* 지원서 = 입사지원서 파일 또는 포트폴리오 제출본만. 추가 서류는 「제출 서류」 칸에 있다. */}
                    {snap?.attachmentKind === 'PORTFOLIO' ? (
                      <Link className="admin-btn admin-btn-ghost sm" to={`/jobs/applications/${a.id}/portfolio`}>
                        <LuFileText /> 포트폴리오
                      </Link>
                    ) : resume ? (
                      <a className="admin-btn admin-btn-ghost sm" href={resume} target="_blank" rel="noreferrer" title={snap?.attachmentName ?? undefined}>
                        <LuFileText /> 입사지원서
                      </a>
                    ) : (
                      <span className="admin-field-hint">—</span>
                    )}
                  </span>
                </div>
              )
            })}
          </div>
        )}
      </section>
    </div>
  )
}
