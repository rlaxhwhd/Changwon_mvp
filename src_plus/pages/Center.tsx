import { LuExternalLink } from 'react-icons/lu'
import { PageHead } from './Page'

/* 센터소개 정적 화면 — 문구는 현행 ItCt040L.do·InCt080L.do 를 그대로 옮겼다(2026-12-09). */

export function CenterIntro() {
  return (
    <>
      <PageHead />
      <section className="plus-card plus-intro">
        <h2>국립창원대학교 대학일자리플러스센터에<br />방문하신 것을 환영합니다.</h2>
        <p>대학일자리플러스센터사업은 고용노동부와 지자체, 대학이 협력하여 청년에게 진로·취업 상담과 취업 준비를 원스톱으로 제공하는 사업입니다.</p>
        <p>국립창원대학교 대학일자리플러스센터는 청년특화 원스톱 취업지원 인프라 구축을 통해 청년 직업탐색 및 전문상담 지원, 취업컨설팅 및 일자리 매칭 서비스 제공, 청년정책 체감도 제고, 지역청년 고용거버넌스 기반 고용지원 서비스를 제공하고 있습니다.</p>
        <p>우리 센터는 재학생과 졸업생뿐만 아니라 취업을 원하는 청년 누구에게나 열려있으니, 여러분들의 많은 참여 기다리고 있겠습니다.</p>
        <p>항상 여러분들의 꿈을 응원합니다.</p>
      </section>
    </>
  )
}

const ADDRESS = '경남 창원시 의창구 창원대학로 20 국립창원대학교 사림관(6호관) 2층'

export function CenterLocation() {
  return (
    <>
      <PageHead />
      <section className="plus-card">
        <dl className="plus-dl">
          <dt>주소</dt><dd>(51140) {ADDRESS}</dd>
          <dt>이메일</dt><dd><a href="mailto:cwjob@changwon.ac.kr">cwjob@changwon.ac.kr</a></dd>
          <dt>지도</dt>
          <dd>
            <a className="plus-more" href={`https://map.kakao.com/?q=${encodeURIComponent('국립창원대학교 사림관')}`} target="_blank" rel="noreferrer">
              카카오맵에서 보기 <LuExternalLink aria-hidden />
            </a>
          </dd>
        </dl>
      </section>
    </>
  )
}
