import { LuInfo, LuPlus } from 'react-icons/lu'
import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { getJobsByScope, countJobs } from '../data/jobsSource'
import type { JobPosting, JobScope } from '../data/jobsSource'
import JobWishersModal from '../components/JobWishersModal'
import JobBoard from '../../src_v2/components/JobBoard'
import Work24JobBoard from '../../src_v2/components/Work24JobBoard'
import { summarizeJob } from '../data/jobApplications'

/** scope 별 화면 문구 — 교내(직접 등록)와 외부(API 수집) 목록이 같은 컴포넌트를 공유한다. */
const SCOPE_COPY: Record<JobScope, { title: string; hint?: string; emptyTitle: string; emptyMessage: string }> = {
  internal: {
    title: '교내 채용공고 목록',
    emptyTitle: '등록된 교내 채용공고가 없습니다',
    emptyMessage: '공고를 직접 등록하면 이 목록과 학생 화면에 함께 노출됩니다.',
  },
  external: {
    title: '외부 채용공고 목록',
    hint: '고용24 공채속보를 실시간으로 불러온 공고입니다. 원본이 고용24에 있어 수정·삭제할 수 없으며, 카드를 누르면 고용24 공고 상세가 새 창으로 열립니다. 학생 화면과 같은 목록입니다.',
    emptyTitle: '수집된 외부 채용공고가 없습니다',
    emptyMessage: '외부 채용 API 연동 공고가 들어오면 이 목록에 표시됩니다.',
  },
}

export default function JobList({ scope }: { scope: JobScope }) {
  const navigate = useNavigate()
  const copy = SCOPE_COPY[scope]
  const all = useMemo(() => getJobsByScope(scope), [scope])
  const counts = useMemo(() => countJobs(scope), [scope])
  const [wishersOf, setWishersOf] = useState<JobPosting | null>(null)

  return (
    <div className="admin-page">
      <header className="admin-page-head">
        <div>
          <h1 className="admin-page-title">{copy.title}</h1>
          {scope === 'internal' && (
            <p className="admin-page-desc">
              등록 {counts.total}건 · 게시 {counts.POSTED} · 마감 {counts.CLOSED}
            </p>
          )}
        </div>
        {scope === 'internal' && (
          <div className="admin-head-actions">
            <Link to="/jobs/new" className="admin-btn admin-btn-primary">
              <LuPlus /> 공고 등록
            </Link>
          </div>
        )}
      </header>

      {copy.hint && (
        <div className="admin-editor-hint">
          <LuInfo />
          {copy.hint}
        </div>
      )}

      {/* 목록 본문은 학생 /v2/jobs 와 같은 컴포넌트다 — 카드 디자인이 갈리지 않는다.
          찜(별)은 학생 전용이라 여기선 끈다.
          카드 클릭 = '보기'(학생 화면에 어떻게 나가는지 확인), 카드 하단 '수정' = 편집 화면.
          일반채용 행은 수정 버튼이 없어 '보기'의 「공고 수정」으로 간다.
          외부 공고 = 고용24 공채속보(2026-12-17) — 학생 화면과 같은 Work24JobBoard. 지원자·찜은 고용24 공고에 없어 그리지 않는다. */}
      {scope === 'external' ? <Work24JobBoard /> : (
        <JobBoard
          applicantCountOf={job => summarizeJob(job.id).total}
          onWishersOpen={setWishersOf}
          jobs={all}
          onOpen={job => navigate(`/jobs/${job.id}`)}
          cardAction={{ label: '수정', onClick: job => navigate(`/jobs/${job.id}/edit`) }}
          split
          emptyMain={copy.emptyTitle}
          emptyHint={copy.emptyMessage}
        />
      )}

      {wishersOf && <JobWishersModal job={wishersOf} onClose={() => setWishersOf(null)} />}
    </div>
  )
}
