import './ProgramConsentForm.css'

/**
 * 비교과 신청서의 「개인정보 제3자 제공 동의서」 — 현행 신청 시 추가정보 팝업(EpMnAddReqArt.do) 양식 그대로.
 * 제공받는자 칸의 마지막 줄만 상담사가 기관명을 적는다(`org`, 질문의 content). 나머지 문구는 고정이다.
 * 상담사 화면에서는 `onOrgChange` 로 기관명을 입력받고, 학생 화면에서는 `onChange` 로 예/아니오를 받는다.
 */
export default function ProgramThirdPartyConsent({ org = '', onOrgChange, value, onChange }: {
  org?: string; onOrgChange?: (org: string) => void
  value?: 'yes' | 'no'; onChange?: (next: 'yes' | 'no') => void
}) {
  return <div className="program-consent">
    <section className="program-consent-box">
      <h4>개인정보 제 3자 제공 동의서</h4>
      <p>국립창원대학교 취업전략센터 및 대학일자리플러스센터는 이 프로그램과 관련하여 아래와 같이 개인정보를 제 3자에게 제공하고자 합니다.<br />내용을 자세히 읽으신 후 동의 여부를 결정하여 주십시오.</p>
      <p className="program-consent-h">□ 개인정보 제 3자 제공 내역</p>
      <table className="program-consent-table">
        <thead><tr><th>제공받는자</th><th>항목</th><th>제공목적</th><th>보유이용기간</th></tr></thead>
        <tbody>
          <tr>
            <td>한국고용정보원</td>
            <td rowSpan={3}>(신청일 기준) 성명, 연락처, 소속 대학, 주소(주민등록상, 실거주지), 신청일 기준 학년, 졸업 예정년월, 전공(학과, 계열), 주민 등록번호 등</td>
            <td>고용보험 피보험자격 현황 조회</td>
            <td rowSpan={3}>졸업(예정)일로부터 5년</td>
          </tr>
          <tr><td>고용노동부<br />(고용복지+센터)</td><td>취업정보, 컨설팅 등 취업지원 서비스 안내</td></tr>
          <tr>
            <td>{onOrgChange
              ? <input className="pf-input" aria-label="제공받는 기관명" placeholder="기관명 입력" maxLength={100} value={org} onChange={e => onOrgChange(e.target.value)} />
              : org}</td>
            <td>진로‧취업지원 프로그램 운영 및 학생지도</td>
          </tr>
        </tbody>
      </table>
      <div className="program-consent-yn">
        <span className="program-consent-yn-q">본인은 「개인정보보호법」 제 17조에 따라 본인의 개인정보를 제 3자에게 제공하는 것을 동의 합니다.</span>
        {(['yes', 'no'] as const).map(v => <label key={v} className={value === v ? 'on' : ''}>
          <input type="radio" name="program-consent-third" checked={value === v} disabled={!onChange} onChange={() => onChange?.(v)} />
          <span>{v === 'yes' ? '예' : '아니오'}</span>
        </label>)}
      </div>
    </section>
  </div>
}
