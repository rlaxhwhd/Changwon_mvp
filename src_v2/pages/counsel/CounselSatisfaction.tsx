import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { usePageHead } from '../../components/PageCrumb'
import SurveyQuestions from '../../../shared/components/SurveyQuestions'
import { useAsyncAction } from '../../../shared/useAsyncAction'
import {
  COUNSEL_SURVEY_STATUS_LABEL, dotDate, loadMyCounselSurvey, loadMyCounselSurveys, submitCounselSurvey,
  type MyCounselSurvey, type MyCounselSurveyForm,
} from '../../../shared/counselSurveys'
import '../../../shared/components/CounselHistory.css'
import '../growth/ProgramSurvey.css'
import './CounselSatisfaction.css'

const LIST = '/counsel/satisfaction'
const canAnswer = (row: MyCounselSurvey) => row.status === 'OPEN' && row.eligible && !row.submittedOn

/** 카드 상태 한 줄 — 배지(진행중·마감완료)와 별도로 내가 무엇을 하면 되는지 적는다. */
function hint(row: MyCounselSurvey) {
  if (row.submittedOn) return `${dotDate(row.submittedOn)} 제출 완료`
  if (!row.eligible) return '이 달에 완료한 진로취업상담이 없습니다'
  return row.status === 'OPEN' ? '조사 참여하기' : '응답 기간이 끝났습니다'
}

/** 상담 만족도 조사 목록 — 상담사가 등록한 월별 조사를 카드로 보여 준다. */
export default function CounselSatisfaction() {
  usePageHead('상담 만족도 조사')
  const [rows, setRows] = useState<MyCounselSurvey[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let alive = true
    loadMyCounselSurveys().then(items => { if (alive) setRows(items) })
      .catch(e => { if (alive) setError(e instanceof Error ? e.message : '조사 목록을 불러오지 못했습니다.') })
    return () => { alive = false }
  }, [])

  return (
    <div className="cs-page">
      <p className="csat-intro">진로취업상담을 받은 달마다 한 번 참여합니다. 익명 조사이며, 상담사가 보는 결과에 이름과 학번은 표시되지 않습니다.</p>
      {error && <p className="cs-load-state" role="alert">{error}</p>}
      {!rows && !error && <p className="cs-load-state" role="status">조사 목록을 불러오는 중입니다.</p>}
      {rows?.length === 0 && <div className="cs-panel cs-empty"><strong>등록된 상담 만족도 조사가 없습니다.</strong></div>}
      <ul className="csat-list">{rows?.map(row => {
        const body = <>
          <span className={`csat-status${row.status === 'OPEN' ? ' is-open' : ''}`}>{COUNSEL_SURVEY_STATUS_LABEL[row.status]}</span>
          <strong>{row.title}</strong>
          <span className="csat-period">{dotDate(row.opensOn)} ~ {dotDate(row.closesOn)}</span>
          <span className="csat-hint">{hint(row)}</span>
        </>
        return <li key={row.id}>{canAnswer(row)
          ? <Link className="csat-card is-open" to={`${LIST}/${row.id}`}>{body}</Link>
          : <div className="csat-card">{body}</div>}</li>
      })}</ul>
    </div>
  )
}

/** 상담 만족도 조사 응답. 제출한 답은 익명이라 다시 볼 수 없다. */
export function CounselSatisfactionForm() {
  const { id = '' } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [form, setForm] = useState<MyCounselSurveyForm | null>(null)
  const [error, setError] = useState('')
  const [answers, setAnswers] = useState<Record<string, number | string>>({})
  const action = useAsyncAction()
  usePageHead(form?.title ?? '상담 만족도 조사')
  useEffect(() => {
    let alive = true
    setForm(null); setError(''); setAnswers({})
    loadMyCounselSurvey(id).then(next => { if (alive) setForm(next) })
      .catch(e => { if (alive) setError(e instanceof Error ? e.message : '조사를 불러오지 못했습니다.') })
    return () => { alive = false }
  }, [id])

  if (!form) return <div className="cs-page">
    <p className="cs-load-state" role={error ? 'alert' : 'status'}>{error || '조사 문항을 불러오는 중입니다.'}</p>
    {error && <Link className="cs-button" to={LIST}>조사 목록으로</Link>}
  </div>

  const open = canAnswer(form)
  const remaining = form.areas.flatMap(a => a.items).filter(i => i.kind === 'SCALE' && answers[i.code] == null).length
  const submit = () => action.run(async () => {
    await submitCounselSurvey(form.id, answers)
    navigate(LIST, { replace: true })
  })
  return (
    <div className="cs-page ps-page">
      <section className="cs-panel ps-head">
        <p>상담서비스를 이용한 학생의 만족도를 조사해 서비스 개선에 활용합니다. 익명 조사이니 솔직하게 답해 주세요.</p>
        <p>응답 기간 {dotDate(form.opensOn)} ~ {dotDate(form.closesOn)}</p>
        {!open && <p className="ps-reason">{hint(form)}</p>}
      </section>
      {open && <section className="ps-document">
        <SurveyQuestions areas={form.areas} answers={answers} disabled={action.saving}
          onChange={(code, value) => setAnswers(prev => ({ ...prev, [code]: value }))} />
      </section>}
      <section className="cs-panel ps-submit">
        {action.error && <p role="alert" className="ps-error">{action.error}</p>}
        {open && <p>{remaining > 0 ? `아직 응답하지 않은 문항이 ${remaining}개 있습니다.` : '제출하면 수정하거나 다시 볼 수 없습니다.'}</p>}
        <div className="ps-actions">
          <Link className="cs-button" to={LIST}>조사 목록으로</Link>
          {open && <button type="button" className="cs-button is-primary" disabled={remaining > 0 || action.saving} onClick={submit}>
            {action.saving ? '제출 중…' : '제출하기'}</button>}
        </div>
      </section>
    </div>
  )
}
