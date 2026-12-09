import { Fragment } from 'react'
import graduateVisual from '../assets/img/visual-01.png'
import qr from '../assets/img/qr.png'
import { ORG_ROWS } from './orgData'

/* 졸업생 특화 프로그램 · 재학생 맞춤형 고용서비스 · 조직도 — 현행 ItCt060L · ItCt080L · ItCt050L 마크업·문구 그대로(2026-12-09). */

export function CenterGraduate() {
  return (
    <div className="content intro">
      <div className="flex-1"><img src={graduateVisual} alt="" /></div>
      <div className="-txt-box flex-1">
        <p>국립창원대학교 대학일자리플러스센터는 청년특화 원스톱 취업지원 인프라 구축과 졸업생 특화 프로그램 서비스를 제공하고 있습니다.</p>
        <p>원스톱 취업지원 인프라 구축을 통해서는 청년 직업 탐색 및 전문 상담 지원, 취업컨설팅 및 일자리 매칭 서비스 제공, 청년 정책 체감도 제고, 지역청년 고용거버넌스 기반 고용지원 서비스를 제공하고 있습니다.</p>
        <p>졸업생 특화 프로그램을 통해서는 성공적인 사회 진입을 위한 맞춤형 프로그램, 직접 프로그램을 기획하여 참여할 수 있는 자기주도형, 직무에 대한 정보를 얻을 수 있는 현직자 멘토링을 제공하고 있습니다</p>
        <p>우리 센터는 재학생과 졸업생뿐만 아니라 취업을 원하는 청년 누구에게나 열려있으니, <br className="pc-ver" />여러분들의 많은 참여 기다리고 있겠습니다.</p>
        <p>항상 여러분들의 꿈을 응원합니다.</p>
      </div>
    </div>
  )
}

const ENROLLED_PROJECTS = [
  {
    title: '빌드업(Build-Up)프로젝트:저학년중심',
    lead: '직업·진로탐색 기반 직업탐색 토대마련 관심 직업경랙개발로드맵 설계 후속 진로역량 강화 프로그램 제공',
    steps: ['잡케어 수행 및 참여신청', '참여자격 확인 및 승인', '기초상담', '심층상담 및 경력개발로드맵 설계', '진로역량 강화 프로그램 제공'],
  },
  {
    title: '점프업(Jump-Up)프로젝트:고학년중심',
    lead: '본격적으로 취업을 준비하는 재학 청년에게 훈련·일 경험연계 등 맞춤형 고용서비스 지원',
    steps: ['잡케어 수행 및 참여신청', '참여자격 확인 및 승인', '기초상담 및 유형분류진단', '취업활동계획(IAP)수립', '직업훈련·일경험·취업역량강화프로그램 참여', '접프업 포인트 신청 및 지급'],
  },
]

export function CenterEnrolled() {
  return (
    <div className="content">
      <h3 className="title">재학생 맞춤형 고용서비스란? </h3>
      <p className="txt-fs18 mt20">재학단계부터 심층상담 기반의 개인별 맞춤형 고용서비스를 조기에 지원하여 직업세계 탐색부터 취업성공까지 적극 지원</p>
      <div className="card-wrap gray-box mt20">
        {ENROLLED_PROJECTS.map(project => (
          <div className="-card-box" key={project.title}>
            <div className="sub-title mt0"><h3 className="h3 green">{project.title}</h3></div>
            <p className="fs16">{project.lead}</p>
            <ul className="card -arrow mt20">{project.steps.map(step => <li key={step}>{step}</li>)}</ul>
          </div>
        ))}
      </div>
      <div className="mt40 w120"><img src={qr} alt="qr코드로 해당 화면으로 이동합니다." /></div>
    </div>
  )
}

export function CenterOrg() {
  return (
    <div className="content">
      <div className="sub-title mb0 bd-none"><h3 className="h2">대학일자리플러스센터 조직도</h3></div>
      <div className="tbl center">
        <table>
          <caption>대학일자리 플러스센터의 직위, 이름, 담당업무, 전화번호를 보여주는 표 입니다.</caption>
          <colgroup><col style={{ width: 150 }} /><col style={{ width: 120 }} /><col style={{ width: 400 }} /><col style={{ width: 170 }} /></colgroup>
          <thead>
            <tr><th scope="col">직위</th><th scope="col">이름</th><th scope="col">담당업무</th><th className="-last" scope="col">전화번호</th></tr>
          </thead>
          <tbody>
            {ORG_ROWS.map((row, index) => (
              <tr key={index}>
                <td>{row.position}</td>
                <td>{row.name}</td>
                <td className="left">{row.duties.map((duty, i) => <Fragment key={i}>- {duty}{i < row.duties.length - 1 && <br />}</Fragment>)}</td>
                <td className="-last">{row.tel}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
