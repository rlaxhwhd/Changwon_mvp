import { useEffect, useState, type ReactNode } from 'react'
import AdminModal from './AdminModal'
import { loadReferralForm, loadReferralPrefill, MANAGER_KINDS } from '../data/psychReferrals'
import type { ManagerKind, ReferralFormInput, ReferralFormRecord, ReferralStudentSnapshot } from '../data/psychReferrals'
import './PsychReferralForm.css'

// ─────────────────────────────────────────────────────────────────────────
// 학생상담센터 상담의뢰서(0039) — 종이 양식 「학생상담센터 상담의뢰서」를 옮긴 것.
// 진로취업상담사가 학생과 함께 작성하고, 학생이 이름으로 서명·동의해야만 연계 요청이 나간다.
// 학생 인적사항은 서버가 학사 사본에서 채운다(화면에서 고치지 않는다). 제출 후에는 고칠 수 없다.
// 「상담의뢰를 원하지 않을 경우(거부 사유)」 칸은 옮기지 않았다 — 비동의면 연계 요청 자체가 만들어지지 않는다.
// ─────────────────────────────────────────────────────────────────────────

const INTRO = '국립창원대학교 학생상담센터로 상담 연계를 요청하기 위한 의뢰서입니다. 본 의뢰서에 기재된 내용은 학내 구성원의 학내 생활 적응과 심리적 안정을 위한 심리상담 서비스를 위해서 활용되며 이외 다른 목적으로는 활용되지 않습니다.'
const CONSENT = '서명자 본인은 국립창원대학교 학생상담센터에 상담을 의뢰하는 것을 동의합니다.'
const compact = (text: string) => text.replace(/\s/g, '')
const today = () => new Date().toLocaleDateString('ko-KR', { timeZone: 'Asia/Seoul', year: 'numeric', month: 'long', day: 'numeric' })
const message = (e: unknown) => e instanceof Error ? e.message : '요청을 처리하지 못했습니다.'

function StudentTable({ student, phone }: { student: ReferralStudentSnapshot; phone: ReactNode }) {
  return (
    <table className="prf-table">
      <tbody>
        <tr><th>이름</th><td>{student.name}</td><th>성별</th><td>{student.sex ?? '—'}</td><th>구분</th><td>학생</td></tr>
        <tr><th>학번</th><td>{student.studentNo}</td><th>비상연락처</th><td colSpan={3}>{phone}</td></tr>
        <tr><th>소속</th><td colSpan={5}>{[student.college, student.dept, student.grade ? `${student.grade}학년` : null].filter(Boolean).join(' · ') || '—'}</td></tr>
      </tbody>
    </table>
  )
}

/** 작성 — 동의·서명·의뢰 경위가 있어야 「동의하고 연계 요청」이 열린다. */
export function PsychReferralFormWrite({ studentId, senderName, summary, onSubmit, onClose }: {
  studentId: string
  senderName: string
  /** 앞 단계에서 고른 담당 심리상담사·연계 사유 */
  summary: { counselor: string; reason: string }
  onSubmit: (form: ReferralFormInput) => Promise<void>
  onClose: () => void
}) {
  const [student, setStudent] = useState<ReferralStudentSnapshot | null>(null)
  const [loadError, setLoadError] = useState('')
  const [phone, setPhone] = useState('')
  const [background, setBackground] = useState('')
  const [notes, setNotes] = useState('')
  const [managerKind, setManagerKind] = useState<ManagerKind | ''>('')
  const [managerName, setManagerName] = useState('')
  const [managerPhone, setManagerPhone] = useState('')
  const [agreed, setAgreed] = useState(false)
  const [signature, setSignature] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let alive = true
    loadReferralPrefill(studentId).then(s => { if (alive) setStudent(s) }).catch(e => { if (alive) setLoadError(message(e)) })
    return () => { alive = false }
  }, [studentId])

  const signed = !!student && signature.trim() !== '' && compact(signature) === compact(student.name)
  const missing = [
    !background.trim() && '의뢰 경위',
    !agreed && '동의',
    !signed && '대상자 서명(학생 이름)',
  ].filter(Boolean) as string[]

  const submit = async () => {
    if (saving || missing.length) return
    setSaving(true); setError('')
    try {
      await onSubmit({
        emergencyPhone: phone.trim(), background: background.trim(), notes: notes.trim(),
        manager: managerKind ? { kind: managerKind, name: managerName.trim(), phone: managerPhone.trim() } : null,
        studentSignature: signature.trim(), consent: true,
      })
    } catch (e) { setError(message(e)) } finally { setSaving(false) }
  }

  return (
    <AdminModal title="학생상담센터 상담의뢰서" size="md" onClose={onClose} className="prf-modal">
      <p className="prf-intro">{INTRO}</p>
      <p className="prf-summary">담당 심리상담사 <b>{summary.counselor}</b> · 연계 사유 <b>{summary.reason}</b></p>
      {loadError && <p role="alert" className="prf-error">{loadError}</p>}
      {!student && !loadError && <p role="status">학생 정보를 불러오는 중입니다.</p>}
      {student && <>
        <StudentTable student={student} phone={
          <input aria-label="비상연락처" maxLength={30} value={phone} onChange={e => setPhone(e.target.value)} placeholder="010-0000-0000" />} />

        <label className="prf-block">
          <span className="prf-head">의뢰 경위 <em>필수</em></span>
          <textarea rows={4} maxLength={2000} value={background} onChange={e => setBackground(e.target.value)}
            placeholder="누가, 언제, 어디서, 무엇을, 어떻게, 왜에 입각하여 기록" />
        </label>
        <label className="prf-block">
          <span className="prf-head">특이사항</span>
          <textarea rows={3} maxLength={2000} value={notes} onChange={e => setNotes(e.target.value)}
            placeholder="사건 전후 학생 행동, 말투, 대인관계, 생활습관 등 구체적으로 기록" />
        </label>

        <fieldset className="prf-block">
          <legend className="prf-head">관리담당자 지정</legend>
          <p className="prf-note">대상자의 상태를 지속 확인하고 학생상담센터와 소통할 소속 학과(부)·부서의 교직원 1인을 지정</p>
          <div className="prf-kinds">
            {MANAGER_KINDS.map(k => (
              <label key={k.value}><input type="radio" name="prf-manager" checked={managerKind === k.value} onChange={() => setManagerKind(k.value)} />{k.label}</label>
            ))}
            {managerKind && <button type="button" className="admin-btn admin-btn-ghost sm" onClick={() => { setManagerKind(''); setManagerName(''); setManagerPhone('') }}>지정 안 함</button>}
          </div>
          {managerKind && <div className="prf-inline">
            <label>성명<input maxLength={50} value={managerName} onChange={e => setManagerName(e.target.value)} /></label>
            <label>연락처<input maxLength={30} value={managerPhone} onChange={e => setManagerPhone(e.target.value)} /></label>
          </div>}
        </fieldset>

        <div className="prf-consent">
          <p className="prf-date">{today()}</p>
          <label className="prf-agree"><input type="checkbox" checked={agreed} onChange={e => setAgreed(e.target.checked)} /><span>[{CONSENT}]</span></label>
          <div className="prf-sign">
            <label>대상자<input aria-label="대상자 서명" maxLength={50} value={signature} onChange={e => setSignature(e.target.value)} placeholder="학생 이름 입력" /></label>
            <span>의뢰인 <b>{senderName}</b></span>
          </div>
          {signature.trim() !== '' && !signed && <p className="prf-error">대상자 서명은 학생 이름({student.name})과 같아야 합니다.</p>}
        </div>
      </>}

      {error && <p role="alert" className="prf-error">{error}</p>}
      <div className="admin-form-actions">
        {missing.length > 0 && student && <span className="admin-form-hint">{missing.join(' · ')}을(를) 마쳐야 연계를 요청할 수 있습니다.</span>}
        <button type="button" className="admin-btn admin-btn-ghost sm" onClick={onClose}>취소</button>
        <button type="button" className="admin-btn admin-btn-primary sm" disabled={!student || missing.length > 0 || saving} onClick={() => void submit()}>
          {saving ? '요청 중' : '동의하고 연계 요청'}
        </button>
      </div>
    </AdminModal>
  )
}

/** 열람 — 보낸 상담사·받은 심리상담사가 서명된 의뢰서를 본다. */
export function PsychReferralFormView({ referralId, onClose }: { referralId: string; onClose: () => void }) {
  const [data, setData] = useState<{ form: ReferralFormRecord; consentedAt: string } | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let alive = true
    loadReferralForm(referralId).then(d => { if (alive) setData(d) }).catch(e => { if (alive) setError(message(e)) })
    return () => { alive = false }
  }, [referralId])
  const f = data?.form
  const manager = f?.manager ? `${MANAGER_KINDS.find(k => k.value === f.manager!.kind)?.label ?? ''} ${f.manager.name} ${f.manager.phone}`.trim() : '지정 안 함'
  return (
    <AdminModal title="학생상담센터 상담의뢰서" size="md" onClose={onClose} className="prf-modal">
      {error && <p role="alert" className="prf-error">{error}</p>}
      {!data && !error && <p role="status">의뢰서를 불러오는 중입니다.</p>}
      {f && data && <>
        <p className="prf-intro">{INTRO}</p>
        <StudentTable student={f.student} phone={f.emergencyPhone || '—'} />
        <section className="prf-block"><span className="prf-head">의뢰 경위</span><p className="prf-text">{f.background}</p></section>
        <section className="prf-block"><span className="prf-head">특이사항</span><p className="prf-text">{f.notes || '—'}</p></section>
        <section className="prf-block"><span className="prf-head">관리담당자 지정</span><p className="prf-text">{manager}</p></section>
        <div className="prf-consent">
          <p className="prf-date">{new Date(data.consentedAt).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', dateStyle: 'long', timeStyle: 'short' })}</p>
          <p className="prf-agree"><span>[{CONSENT}]</span></p>
          <div className="prf-sign"><span>대상자 <b>{f.studentSignature}</b> (동의)</span><span>의뢰인 <b>{f.senderName}</b></span></div>
        </div>
      </>}
      <div className="admin-form-actions"><button type="button" className="admin-btn admin-btn-ghost sm" onClick={onClose}>닫기</button></div>
    </AdminModal>
  )
}
