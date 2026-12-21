import { Link } from 'react-router-dom'
import { QUALITY_LABEL, companyMark as mark, sourceName, useJobRecommendations } from '../data/jobRecommendations'

// 메인 「AI 추천 채용공고」 카드 본문 — /jobs/joblist 첫 화면과 같은 조건(로드맵 목표 직무·전국)이라 한 번만 부른다.
// 마크업·클래스는 시안(Main.css 의 featured-job · job-row) 그대로다. 외부 응답에 없는 마감일·매칭 % 는 그리지 않는다.
// 취업지원 단계가 잠긴 학생은 API 를 부르지 않고 안내만 준다(서버도 403 으로 거른다).

function Picks() {
  const { data, error } = useJobRecommendations({ region: '' })
  if (error) return <p className="job-picks-note" role="alert">{error}</p>
  if (!data) return <p className="job-picks-note">나에게 맞는 공고를 찾는 중입니다…</p>
  const [first, ...rest] = data.items
  if (!first) return <p className="job-picks-note">추천할 공고를 찾지 못했습니다. <Link to="/jobs/joblist">희망 직무를 바꿔 추천받기</Link></p>
  return (
    <div className="jobs-layout">
      <article className="featured-job">
        <div className="featured-top"><span className="company-mark">{mark(first.company)}</span><span className="match-badge">AI {QUALITY_LABEL[first.quality]}</span></div>
        <h3>{first.company}<br />{first.title}</h3>
        {first.roles.length > 0 && <p>{first.roles.join(' · ')}</p>}
        {first.location && <div className="job-tags"><span>{first.location}</span></div>}
        <div className="featured-footer">
          <strong>{sourceName(first.url) || '채용'} 공고</strong>
          <a className="featured-link" href={first.url} target="_blank" rel="noopener noreferrer" aria-label={`${first.company} 공고 보기(새 창)`}><svg className="icon"><use href="#i-external" /></svg></a>
        </div>
      </article>
      <div className="job-list">
        {rest.slice(0, 4).map(job => (
          <a key={job.url} className="job-row" href={job.url} target="_blank" rel="noopener noreferrer">
            <span className="job-logo">{mark(job.company)}</span>
            <div className="job-copy"><span className="job-match">AI {QUALITY_LABEL[job.quality]}</span><h3>{job.title}</h3><p>{[job.company, job.location].filter(Boolean).join(' · ')}</p></div>
            <div className="job-deadline is-source"><b>{sourceName(job.url) || '공고'}</b><span>새 창</span></div>
          </a>
        ))}
      </div>
    </div>
  )
}

export default function MainJobPicks({ open }: { open: boolean }) {
  if (!open) return <p className="job-picks-note">로드맵이 확정되면 학과·목표 직무에 맞는 공고를 추천해 드려요.</p>
  return <Picks />
}
