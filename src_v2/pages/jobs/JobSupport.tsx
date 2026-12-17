import { useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { getJobsByScope } from '../../../src_admin/data/jobsSource'
import type { JobScope } from '../../../src_admin/data/jobsSource'
import JobBoard from '../../components/JobBoard'
import Work24JobBoard from '../../components/Work24JobBoard'
import './JobSupport.css'
import { usePageHead } from '../../components/PageCrumb'

/** scope 별 화면 문구 — 같은 목록 컴포넌트를 교내/외부 두 화면이 공유한다. */
const SCOPE_COPY: Record<JobScope, { eyebrow: string; title: string; emptyMain: string; emptyHint: string }> = {
  internal: {
    eyebrow: '학교가 직접 등록·검증한 실제 채용공고',
    title: '교내 채용공고',
    emptyMain: '등록된 교내 채용공고가 없습니다.',
    emptyHint: '상담사가 채용공고를 등록하면 이곳에 노출됩니다.',
  },
  external: {
    eyebrow: '고용24 공채속보 — 주요 기업 공개채용 공고',
    title: '외부 채용공고',
    emptyMain: '조건에 맞는 공고가 없습니다.',
    emptyHint: '',
  },
}

export default function JobSupport({ scope }: { scope: JobScope }) {
  const copy = SCOPE_COPY[scope]
  usePageHead(copy.title, copy.eyebrow)
  return (
    <div className="job-page">
      {/* 외부 = 고용24 공채속보(2026-12-17) — 카드를 누르면 고용24 상세가 새 창으로 열린다. */}
      {scope === 'external' ? <Work24JobBoard /> : <InternalJobs copy={copy} />}
    </div>
  )
}

function InternalJobs({ copy }: { copy: (typeof SCOPE_COPY)['internal'] }) {
  const navigate = useNavigate()
  // 단일소스: 서버(dc.job_posting) 교직원 등록분.
  const all = useMemo(() => getJobsByScope('internal'), [])
  // 목록 본문은 교직원 /admin/jobs 와 같은 컴포넌트다 — 화면이 갈리지 않는다.
  return (
    <JobBoard
      jobs={all}
      onOpen={job => navigate(`/jobs/${job.id}`)}
      showWish
      split
      emptyMain={copy.emptyMain}
      emptyHint={copy.emptyHint}
    />
  )
}
