import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { LuArrowUpRight, LuChevronRight, LuFileText, LuMic } from 'react-icons/lu'
import { PLUS_NAV, groupEntry, isExternal } from '../nav'
import { useWork24Jobs } from '../work24'
import { JobList } from './Work24Jobs'

/* 메인 — 현행 regMain.do 구성(인사말 → 아이콘 메뉴 → 진로·취업프로그램 → 공지사항 → AI 배너)을 따른다. */

function QuickMenu() {
  return (
    <nav className="plus-quick" aria-label="바로가기">
      {PLUS_NAV.map(group => {
        const Icon = group.icon
        const to = groupEntry(group)
        const body = <><span className="plus-icon-tile" aria-hidden><Icon /></span>{group.label}</>
        return isExternal(to)
          ? <a key={group.key} href={to} target="_blank" rel="noreferrer">{body}</a>
          : <Link key={group.key} to={to}>{body}</Link>
      })}
    </nav>
  )
}

function Section({ title, to, children }: { title: string; to: string; children: ReactNode }) {
  return (
    <section className="plus-section">
      <div className="plus-section-head">
        <h2>{title}</h2>
        <Link to={to} className="plus-more">더보기 <LuChevronRight aria-hidden /></Link>
      </div>
      {children}
    </section>
  )
}

export default function Home() {
  const jobs = useWork24Jobs({ page: 1, size: 5, region: '48000', keyword: '' })
  return (
    <>
      <section className="plus-hero">
        <div>
          <p>지역청년 여러분의 내일을 같이해요.</p>
          <h1>국립창원대학교<br />대학일자리플러스센터</h1>
          <small>진로·취업 상담부터 취업 준비까지, 재학생·졸업생·지역청년 누구에게나 열려 있습니다.</small>
        </div>
      </section>
      <QuickMenu />

      <Section title="진로·취업프로그램" to="/program/apply">
        <div className="plus-card plus-empty">프로그램 등록 기능을 연결하면 모집 중인 프로그램이 여기에 표시됩니다.</div>
      </Section>

      <Section title="공채속보" to="/jobs/flash">
        {jobs.error && <p className="plus-error" role="alert">{jobs.error}</p>}
        {!jobs.error && jobs.data && <JobList items={jobs.data.items} />}
        {!jobs.error && !jobs.data && <div className="plus-card plus-empty">불러오는 중입니다…</div>}
      </Section>

      <Section title="공지사항" to="/notice">
        <div className="plus-card plus-empty">공지사항 등록 기능을 연결하면 최근 공지가 여기에 표시됩니다.</div>
      </Section>

      <section className="plus-section plus-grid-2">
        <Link to="/program/ai-resume" className="plus-ai">
          <div><strong><LuFileText aria-hidden /> AI 자기소개서</strong><span>DeepResume 자기소개서 생성 솔루션</span></div>
          <LuArrowUpRight aria-hidden />
        </Link>
        <Link to="/program/ai-interview" className="plus-ai">
          <div><strong><LuMic aria-hidden /> AI 면접</strong><span>DeepInterview 면접 연습 솔루션</span></div>
          <LuArrowUpRight aria-hidden />
        </Link>
      </section>
    </>
  )
}
