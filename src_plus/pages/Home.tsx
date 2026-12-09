import { Link } from 'react-router-dom'
import banner1 from '../assets/img/main-banner-01.png'
import banner2 from '../assets/img/main-banner-02.png'

/* 메인 — 현행 regMain.jsp 구성(진로·취업프로그램 → 공지사항 → AI 배너) 그대로.
   프로그램·공지는 등록 기능을 붙이기 전이라 현행의 "데이터 없음" 모양으로 둔다. */

export default function Home() {
  return (
    <>
      <section className="inner">
        <h2 className="arrow-tit"><Link to="/program/apply"><span>진로·취업프로그램</span></Link></h2>
        <div className="relative"><p className="-no-data">모집 중인 프로그램이 없습니다.</p></div>
      </section>

      <section className="bg-gray">
        <div className="inner">
          <h2 className="arrow-tit"><Link to="/notice"><span>공지사항</span></Link></h2>
          <div className="noti-wrap -full">
            <ul className="noti-box">
              <li><div className="-no-data">등록된 내용이 없습니다</div></li>
            </ul>
          </div>
        </div>
      </section>

      <section>
        <div className="inner">
          <div className="main-banner">
            <Link to="/program/ai-resume"><img src={banner1} alt="DeepResume 딥레쥬메 AI 자기소개서 생성 솔루션 서비스 바로가기" /></Link>
            <Link to="/program/ai-interview"><img src={banner2} alt="DeepInterview 딥인터뷰 AI 면접 솔루션 서비스 바로가기" /></Link>
          </div>
        </div>
      </section>
    </>
  )
}
