import { useState } from 'react'
import Modal from './Modal'

/** 학생상담센터 외부 사이트 주소 — 다른 업체가 구축 중이다(2026-12-15). 받으면 이 값만 채운다.
 *  비어 있는 동안 「예」는 준비 중 안내를 보여 준다. */
export const PSYCH_CENTER_URL = ''

interface Props {
  /** 진행 중인 C-CORE 재검사 요청 상태(없으면 undefined) */
  coreRequest?: 'PENDING' | 'APPROVED'
  requesting: boolean
  onRequestRetake: () => void
}

/**
 * C-CORE 결과가 학생상담센터 연계 유형(T5)일 때의 안내(2026-12-15 사용자 확정 기획안 Ⅰ-1).
 * 화면에 들어오면 레이어 팝업으로 먼저 띄운다(2026-12-17). 닫으면 다시 열 수 있는 한 줄 안내만 남는다.
 * C-CORE 재진단을 요청한(대기·승인) 학생에게는 자동으로 띄우지 않는다(2026-12-17).
 * 예 → 학생상담센터 사이트로 연결하고 CARE 7+ 대상이 아님을 알린다.
 * 아니오 → 바로 요청하지 않고 「재진단 요청을 희망하십니까?」를 한 번 더 묻는다(2026-12-17 사용자 요청 — 오해 방지).
 *   거기서 예 → C-CORE 재진단 요청(상담사 승인 후 응시), 아니오 → 팝업을 닫는다.
 * 어느 쪽이든 재진단 전에는 CARE 7+ 단계가 잠긴다.
 */
export default function PsychCenterGuide({ coreRequest, requesting, onRequestRetake }: Props) {
  // 직접 열고 닫기 전에는 재진단 요청이 없을 때만 자동으로 뜬다 — 재진단을 요청하면 다음 방문에도 안 뜬다.
  const [toggled, setOpenState] = useState<boolean | null>(null)
  const open = toggled ?? !coreRequest
  const [answer, setAnswer] = useState<'yes' | null>(null)
  const [step, setStep] = useState<'center' | 'retake'>('center')
  // 다시 열면 항상 첫 질문부터 보여 준다.
  const setOpen = (value: boolean) => { setOpenState(value); setStep('center'); setAnswer(null) }

  function yes() {
    setAnswer('yes')
    if (PSYCH_CENTER_URL) window.open(PSYCH_CENTER_URL, '_blank', 'noopener,noreferrer')
  }

  const status = coreRequest && (
    <div className="de-access-notice" role="status">
      <i className="fa-solid fa-rotate" />
      <span>{coreRequest === 'PENDING'
        ? 'C-CORE 재진단 요청이 접수되었습니다. 상담사가 승인하면 다시 응시할 수 있습니다.'
        : 'C-CORE 재진단이 승인되었습니다. 아래 C-CORE 카드에서 검사를 시작해 주세요.'}</span>
    </div>
  )

  return (
    <>
      <div className="de-access-notice pcg-bar" role="note">
        <i className="fa-solid fa-circle-info" />
        <span>진단 결과 학생상담센터 연계 유형입니다. CARE 7+ 진로 과정은 C-CORE 재진단 전까지 잠겨 있습니다.</span>
        <button type="button" className="pcg-btn" onClick={() => setOpen(true)}>안내 다시 보기</button>
      </div>
      {status}

      <Modal open={open} onClose={() => setOpen(false)} title="학생상담센터 안내" size="sm">
        <div className="pcg">
          <h2 className="pcg-heading">잠시 내 마음을 돌아볼 시기입니다</h2>
          <p className="pcg-body">
            진단 결과, 현재 진로와 대학 생활 속에서 잠시 내 마음을 돌아보고 점검해 볼 필요가 있는 시기로 나타났습니다.<br />
            우리 대학 학생상담센터는 여러분이 외부의 기준에 맞추려 애쓰던 마음을 잠시 내려놓고, 나 자신을 이해하며 의미 있는 삶을 설계할 수 있도록 전문적인 심리 상담을 지원하는 곳입니다.
          </p>

          {step === 'center' ? (
            <div className="pcg-ask">
              <strong>학생상담센터 상담을 희망하십니까?</strong>
              <div className="pcg-actions">
                <button type="button" className="pcg-btn is-primary" onClick={yes}>예</button>
                <button type="button" className="pcg-btn" onClick={() => { setAnswer(null); setStep('retake') }}>아니오</button>
              </div>
            </div>
          ) : (
            <div className="pcg-ask">
              <strong>재진단 요청을 통해 다시 진단이 가능합니다.<br />재진단 요청을 희망하십니까?</strong>
              <div className="pcg-actions">
                <button type="button" className="pcg-btn is-primary" disabled={requesting || !!coreRequest} onClick={onRequestRetake}>
                  {requesting ? '요청 중…' : '예'}
                </button>
                <button type="button" className="pcg-btn" disabled={requesting} onClick={() => setOpen(false)}>아니오</button>
              </div>
            </div>
          )}

          {answer === 'yes' && (
            <div className="de-access-notice" role="status">
              <i className="fa-solid fa-circle-info" />
              <span>
                {PSYCH_CENTER_URL ? '학생상담센터 사이트를 새 탭으로 열었습니다. ' : '학생상담센터 사이트는 준비 중입니다. 열리면 이 버튼으로 바로 연결됩니다. '}
                학생상담센터 연계 학생은 CARE 7+ 진로 과정(상담·로드맵·역량강화·취업지원)을 진행하지 않습니다.
                드림캐치를 다시 이용하려면 C-CORE 재진단이 필요합니다(상담사 승인 후 응시).
              </span>
            </div>
          )}
          {status}
        </div>
      </Modal>
    </>
  )
}
