import { studentDisplayName } from '../../shared/studentDisplayName'
import {
  LuCheck, LuChevronDown, LuDownload, LuFileText, LuFolderOpen, LuInfo,
  LuPen, LuPrinter, LuSearch,
} from 'react-icons/lu'
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import AdminModal from '../components/AdminModal'
import EmptyState from '../components/EmptyState'
import StudentDetailModal from '../components/StudentDetailModal'
import { StudentNoteButton, StudentNoteMark } from '../components/StudentNotes'
import { useStudentNoteCounts } from '../data/studentNotes'
import { getActiveCounselor, getActiveCounselorId } from '../data/counselors'
import {
  getJournalFilterOptions, getJournalRows, getJournalSummary, JOURNAL_STATUSES, JOURNAL_STATUS_CLASS,
} from '../data/counselJournals'
import type { JournalRow, JournalStatus } from '../data/counselJournals'
import { buildRecord, nextPsychSession, upsertRecord } from '../data/counselRecords'
import type { RecordSource } from '../data/counselRecords'
import type { RecordStatus } from '../data/schema/counselRecord'
import { toJournalRows } from '../data/counselExport'
import { downloadXlsx } from '../../shared/xlsx'
import { studentTypeClass } from '../data/studentRoster'
import type { EnrollStatus } from '../data/studentRoster'
import CounselJournalFields from '../components/CounselJournalFields'
import CounselRecordPreview from '../components/CounselRecordPreview'
import CounselJournalBody from '../components/CounselJournalBody'
import CounselRecordContext, { type RecordContext } from '../components/CounselRecordContext'
import { counselContent, counselTemplateErrors, emptyCounselTemplate } from '../data/schema/counselTemplate'
import { emptyPsychJournal, psychJournalErrors } from '../data/schema/psychJournal'
import { isCare7 } from '../../src_v2/data/counselTrack'
import { typeLabel } from '../../src_v2/data/careerProcess'

// ─────────────────────────────────────────────────────────────────────────
// 상담일지 — 완료된 상담의 일지 작성 대장 겸 완료 내역 열람.
//
// 옛 「완료 상담 내역」(/counsel/records)은 이 화면의 '완료' 필터와 같은 집합이라
// 여기로 흡수했다. 같은 record.comment 를 두 화면이 각각 편집하던 것도 함께 끝난다.
// 목록·집계·기록 조립은 전부 데이터층이다 — 화면은 다시 세지 않는다.
//
// 범위는 '내가 담당한 상담'(assigneeId) 이다. 홈 KPI '상담일지 미작성'과 같은
// 기준이라 두 숫자가 어긋나지 않는다.
// ─────────────────────────────────────────────────────────────────────────

const ALL = '전체'

/** 일지 작성 패널 — 임시저장(작성중) · 제출(완료) 둘 다 dc_counsel_records 에 쓴다. */
function JournalForm({
  row, source, onClose, onSaved, context,
}: {
  row: JournalRow
  context: RecordContext
  source: RecordSource
  onClose: () => void
  onSaved: () => void
}) {
  const record = context.record ?? undefined
  const career = row.type === '진로취업'
  const care7 = career && isCare7(row.careTrack)
  const [template, setTemplate] = useState(() => record?.template ?? emptyCounselTemplate(row.method, row.date, row.time.split('~')[0]))
  // 방금 저장한 기록을 들고 있어야 한다 — 부모의 row 는 모달이 열린 시점 것이라
  // 이걸 안 잇고 두 번 저장하면 같은 상담에 기록이 두 벌 생긴다(id 가 새로 발급된다).
  const [current, setCurrent] = useState(record)
  const [psychJournal, setPsychJournal] = useState(() => record?.psychJournal
    ?? emptyPsychJournal(row.method, row.date, row.time.split('~')[0], nextPsychSession(source.studentId, source.requestId), record?.summary ?? ''))
  const [comment, setComment] = useState(record?.comment ?? '')
  // 후속 조치 입력란은 없앴다(2026-10-21). 예전에 쓴 값은 저장할 때 그대로 둔다.
  const followUp = record?.followUp ?? ''
  const [justSaved, setJustSaved] = useState(false)
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState('')

  // 제출 조건은 상담 진행 화면(CounselSession)과 같다 — 소견과 공개 코멘트 둘 다 필요.
  const recordSummary = career ? counselContent(template) : psychJournal.content
  const formErrors = career ? counselTemplateErrors(template, care7, context.typeLocked, comment) : psychJournalErrors(psychJournal, comment)
  const canSubmit = formErrors.length === 0 && recordSummary.trim() !== '' && comment.trim() !== ''

  const save = async (status: RecordStatus) => {
    if (saving) return
    setSaving(true)
    setSaveError('')
    try {
    const next = buildRecord(source, { summary: recordSummary, comment, followUp, template: career ? template : undefined, psychJournal: career ? undefined : psychJournal }, status, current)
    const saved = await upsertRecord(next)
    setCurrent(saved)
    if (saved.template) setTemplate(value => ({ ...value, legacySummary: saved.template?.legacySummary }))
    onSaved()
    if (status === '완료') { onClose(); return }
    setJustSaved(true)
    window.setTimeout(() => setJustSaved(false), 2000)
    } catch (error) {
      setSaveError(error instanceof Error ? error.message : '상담일지를 저장하지 못했습니다.')
    } finally { setSaving(false) }
  }

  return (
    <AdminModal title={`상담일지 — ${studentDisplayName(row.studentName, row.studentId)}`} size="lg" onClose={onClose}>
      {saveError && <p role="alert">{saveError}</p>}
      <div className="admin-editor-hint">
        <LuInfo />
        <span>
          <strong>{career ? '상담내용·AI 일지' : '상담일지 양식'}는 내부 기록, 공개 코멘트는 학생에게 보여줄 문구</strong>입니다 — 나누어 작성하세요.
          제출하면 작성상태가 「완료」로 바뀝니다. 첨부파일은 아직 연결되지 않았습니다.
        </span>
      </div>

      <dl className="admin-journal-brief">
        <div><dt>학생</dt><dd>{studentDisplayName(row.studentName, row.studentId)} · {row.studentNo}</dd></div>
        <div><dt>학과</dt><dd>{row.studentMajor}</dd></div>
        <div><dt>상담일시</dt><dd>{row.date} {row.time}</dd></div>
        <div><dt>유형 · 방식</dt><dd>{row.type} · {row.method}</dd></div>
        <div><dt>장소</dt><dd>{row.place || '—'}</dd></div>
        <div><dt>상담 주제</dt><dd>{row.topic}</dd></div>
      </dl>

      <CounselJournalFields record={record} career={career} care7={care7}
        requestId={source.requestId}
        template={template} setTemplate={setTemplate}
        psychJournal={psychJournal} setPsychJournal={setPsychJournal}
        people={{ counselor: source.counselorName, client: row.studentName, studentNo: row.studentNo }}
        comment={comment} setComment={setComment}
        diagnosisType={context.diagnosisType} typeLocked={context.typeLocked} saving={saving} />

      {formErrors.length > 0 && <p className="admin-form-hint">{formErrors.join(' ')}</p>}
      <div className="admin-form-actions">
        {justSaved && <span className="admin-save-hint"><LuCheck /> 임시 저장됨</span>}
        <CounselRecordPreview template={career ? template : undefined} psychJournal={career ? undefined : psychJournal} summary={recordSummary} comment={comment} followUp={followUp} disabled={saving} />
        <button type="button" className="admin-btn admin-btn-ghost sm" onClick={onClose}>닫기</button>
        <button type="button" className="admin-btn admin-btn-ghost sm" onClick={() => save('작성중')} disabled={saving}>
          임시저장
        </button>
        <button
          type="button"
          className="admin-btn admin-btn-primary sm"
          disabled={!canSubmit || saving}
          title={canSubmit ? undefined : '필수 상담내용을 입력해 주세요'}
          onClick={() => save('완료')}
        >
          일지 제출
        </button>
      </div>
    </AdminModal>
  )
}

export default function CounselJournals() {
  const me = getActiveCounselor()
  const meId = getActiveCounselorId()
  // 저장하면 rev 를 올려 대장을 다시 읽는다 — 새로고침 없이 작성상태·요약이 따라온다.
  const [, setRev] = useState(0)
  const allRows = getJournalRows(me.id)
  // 드롭다운에 넣을 값은 데이터층이 고른다 — 학과·학년·상담사 목록을 화면에 적어 두지 않는다.
  const options = useMemo(() => getJournalFilterOptions(allRows), [allRows])
  // 상담사 선택은 상단 집계까지 그 상담사 몫으로 좁힌다 — 「작성 대상」이 고른 사람의 건수가 된다.
  const [counselor, setCounselor] = useState<string>(ALL)
  const rows = useMemo(() => counselor === ALL ? allRows : allRows.filter(r => r.counselorId === counselor), [allRows, counselor])
  const summary = useMemo(() => getJournalSummary(rows), [rows])

  const [query, setQuery] = useState('')
  // 상담 통계의 「상담일지 미작성」 카드가 ?status=미작성 으로 들어온다.
  const [searchParams] = useSearchParams()
  const [status, setStatus] = useState<JournalStatus | typeof ALL>(() => {
    const initial = searchParams.get('status') as JournalStatus | null
    return initial && JOURNAL_STATUSES.includes(initial) ? initial : ALL
  })
  const [major, setMajor] = useState<string>(ALL)
  const [grade, setGrade] = useState<string>(ALL)
  const [enroll, setEnroll] = useState<EnrollStatus | typeof ALL>(ALL)
  const [writing, setWriting] = useState<JournalRow | null>(null)
  const [infoId, setInfoId] = useState<string | null>(null)
  const noteCounts = useStudentNoteCounts(rows.map(r => r.studentId))
  const [checked, setChecked] = useState<Set<string>>(new Set())
  const [opened, setOpened] = useState<Set<string>>(new Set())

  const list = useMemo(() => {
    const q = query.trim().toLowerCase()
    return rows.filter(r => {
      if (status !== ALL && r.status !== status) return false
      if (major !== ALL && r.studentMajor !== major) return false
      if (grade !== ALL && String(r.studentGrade ?? '') !== grade) return false
      if (enroll !== ALL && r.studentStatus !== enroll) return false
      // 학과는 드롭다운이 맡았다 — 검색어까지 학과를 훑으면 두 조건이 서로를 덮는다.
      if (q && !`${studentDisplayName(r.studentName, r.studentId)} ${r.studentNo} ${r.topic}`.toLowerCase().includes(q)) return false
      return true
    })
  }, [rows, query, status, major, grade, enroll])

  useEffect(() => { setChecked(new Set()) }, [query, status, major, grade, enroll, counselor])
  const allChecked = list.length > 0 && list.every(r => checked.has(r.requestId))

  const toggle = (requestId: string) => {
    setChecked(prev => {
      const next = new Set(prev)
      if (next.has(requestId)) next.delete(requestId)
      else next.add(requestId)
      return next
    })
  }

  const toggleAll = () => {
    setChecked(prev => {
      const next = new Set(prev)
      list.forEach(r => (allChecked ? next.delete(r.requestId) : next.add(r.requestId)))
      return next
    })
  }

  const toggleOpen = (requestId: string) => {
    setOpened(prev => {
      const next = new Set(prev)
      if (next.has(requestId)) next.delete(requestId)
      else next.add(requestId)
      return next
    })
  }

  /** 기록에 복사될 스냅샷 — 신청(대장 행)과 담당자에서 온다. */
  const sourceOf = (r: JournalRow): RecordSource => ({
    requestId: r.requestId,
    studentId: r.studentId,
    studentName: r.studentName,
    studentMajor: r.studentMajor,
    type: r.type,
    method: r.method,
    topic: r.topic,
    date: r.date,
    counselorId: meId,
    counselorName: me.name,
  })

  // Excel includes only explicitly selected rows.
  const targetRows = list.filter(r => checked.has(r.requestId))
  // 인쇄는 작성된 일지만 — 미작성 행은 인쇄할 서식이 없다.
  const printIds = (checked.size ? targetRows : list).flatMap(r => (r.record ? [r.record.id] : []))

  const downloadExcel = () => {
    if (targetRows.length === 0) return
    downloadXlsx(`상담일지대장_${new Date().toISOString().slice(0, 10).replaceAll('-', '')}.xlsx`, toJournalRows(targetRows))
  }

  return (
    <div className="admin-page">
      <header className="admin-page-head">
        <div>
          <h1 className="admin-page-title">상담일지</h1>
          <p className="admin-page-desc">
            완료된 상담의 일지 작성 현황과 내역입니다. 작성률 {summary.rate}% · 미작성 {summary.미작성}건
          </p>
        </div>
      </header>

      <div className="admin-editor-hint">
        <LuInfo />
        <span>
          상담이 <strong>완료</strong>로 바뀌면 이 대장에 한 건이 생깁니다. 상담 주제를 누르면
          {' '}작성된 소견·코멘트를 펼쳐 볼 수 있고, 학생에게는 <strong>공개 코멘트만</strong> 노출됩니다.
        </span>
      </div>

      <div className="admin-stat-grid">
        <div className="admin-stat-card">
          <span className="admin-stat-icon"><LuFileText /></span>
          <div className="admin-stat-body">
            <span className="admin-stat-label">작성 대상</span>
            <span className="admin-stat-value">{summary.total}<em>건</em></span>
          </div>
        </div>
        <div className="admin-stat-card">
          <span className="admin-stat-icon accent"><LuPen /></span>
          <div className="admin-stat-body">
            <span className="admin-stat-label">미작성</span>
            <span className="admin-stat-value">{summary.미작성}<em>건</em></span>
          </div>
        </div>
        <div className="admin-stat-card">
          <span className="admin-stat-icon info"><LuPen /></span>
          <div className="admin-stat-body">
            <span className="admin-stat-label">작성중</span>
            <span className="admin-stat-value">{summary.작성중}<em>건</em></span>
          </div>
        </div>
        <div className="admin-stat-card">
          <span className="admin-stat-icon success"><LuFileText /></span>
          <div className="admin-stat-body">
            <span className="admin-stat-label">제출 완료</span>
            <span className="admin-stat-value">{summary.완료}<em>건</em></span>
          </div>
        </div>
      </div>

      <div className="admin-filterbar">
        <label className="admin-select">
          <span>상담사</span>
          <select value={counselor} onChange={e => setCounselor(e.target.value)}>
            <option value={ALL}>{ALL}</option>
            {options.counselors.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        <div className="admin-search">
          <LuSearch />
          <input
            type="text"
            value={query}
            onChange={e => setQuery(e.target.value)}
            placeholder="학생 이름·학번·주제 검색"
          />
        </div>
        <label className="admin-select">
          <span>학과</span>
          <select value={major} onChange={e => setMajor(e.target.value)}>
            <option value={ALL}>{ALL}</option>
            {options.majors.map(m => <option key={m} value={m}>{m}</option>)}
          </select>
        </label>
        <label className="admin-select">
          <span>학년</span>
          <select value={grade} onChange={e => setGrade(e.target.value)}>
            <option value={ALL}>{ALL}</option>
            {options.grades.map(g => <option key={g} value={String(g)}>{g}학년</option>)}
          </select>
        </label>
        <label className="admin-select">
          <span>학적상태</span>
          <select value={enroll} onChange={e => setEnroll(e.target.value as EnrollStatus | typeof ALL)}>
            <option value={ALL}>{ALL}</option>
            {options.statuses.map(s => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
        <label className="admin-select">
          <span>작성상태</span>
          <select value={status} onChange={e => setStatus(e.target.value as JournalStatus | typeof ALL)}>
            <option value={ALL}>{ALL}</option>
            {JOURNAL_STATUSES.map(s => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
        <span className="admin-toolbar-count">검색 결과 {list.length}건</span>
        {list.length > 0 && (
          <div className="admin-toolbar-actions">
            <Link
              to={`/counsel/records/print?ids=${printIds.join(',')}`}
              className={`admin-btn admin-btn-ghost sm${printIds.length === 0 ? ' is-disabled' : ''}`}
              target="_blank"
              rel="noreferrer"
              aria-disabled={printIds.length === 0}
              title={printIds.length === 0 ? '작성된 일지가 없습니다' : undefined}
            >
              <LuPrinter /> 선택 인쇄 ({printIds.length})
            </Link>
            <button type="button" className="admin-btn admin-btn-primary sm" onClick={downloadExcel} disabled={!targetRows.length}>
              <LuDownload /> 엑셀 다운로드 ({targetRows.length})
            </button>
          </div>
        )}
      </div>

      <section className="admin-card">
        {list.length === 0 ? (
          <EmptyState
            icon={LuFolderOpen}
            message={rows.length === 0 ? '작성 대상 상담이 없습니다.' : '조건에 맞는 일지가 없습니다.'}
          />
        ) : (
          <div className="admin-roster admin-journal-roster">
            <div className="admin-roster-head">
              <span className="admin-check-cell">
                <input type="checkbox" checked={allChecked} onChange={toggleAll} aria-label="전체 선택" />
              </span>
              <span>번호</span>
              <span>상담일</span>
              <span>시간</span>
              <span>학생</span>
              <span>학과</span>
              <span>진단유형</span>
              <span>유형 · 방식</span>
              <span>상담 주제</span>
              <span>작성상태</span>
              <span>작업</span>
              <span>상담사</span>
            </div>
            {list.map((r, index) => {
              const open = opened.has(r.requestId)
              return (
                <div key={r.requestId}>
                  <div className="admin-roster-row">
                    <span className="admin-roster-cell admin-check-cell">
                      <input
                        type="checkbox"
                        checked={checked.has(r.requestId)}
                        onChange={() => toggle(r.requestId)}
                        aria-label={`${studentDisplayName(r.studentName, r.studentId)} 상담일지 선택`}
                      />
                    </span>
                    <span className="admin-roster-cell">{list.length - index}</span>
                    <span className="admin-roster-cell">{r.date}</span>
                    <span className="admin-roster-cell"><small>{r.time || '—'}</small></span>
                    <span className="admin-roster-cell admin-name-cell">
                      <button type="button" className="admin-inline-link" onClick={() => setInfoId(r.studentId)}>
                        {studentDisplayName(r.studentName, r.studentId)}
                      </button>
                      <small>{r.studentNo}</small>
                      <StudentNoteMark studentId={r.studentId} studentName={r.studentName} count={noteCounts[r.studentId]} />
                    </span>
                    <span className="admin-roster-cell">{r.studentMajor}</span>
                    <span className="admin-roster-cell">
                      <span className={studentTypeClass(r.studentType)}>{typeLabel(r.studentType)}</span>
                    </span>
                    <span className="admin-roster-cell">{r.type}<small>{r.record?.template?.channel ?? r.method}</small></span>
                    {/* 작성된 일지가 있는 행만 펼침 — 미작성은 펼칠 내용이 없다 */}
                    <span className="admin-roster-cell dc-cell-long">
                      {r.record ? (
                        <button
                          type="button"
                          className={`admin-journal-topic-toggle${open ? ' is-open' : ''}`}
                          aria-expanded={open}
                          onClick={() => toggleOpen(r.requestId)}
                        >
                          <LuChevronDown /> {r.topic}
                        </button>
                      ) : r.topic}
                    </span>
                    <span className="admin-roster-cell">
                      <span className={`admin-chip ${JOURNAL_STATUS_CLASS[r.status]}`}>{r.status}</span>
                    </span>
                    <span className="admin-roster-cell admin-journal-actions">
                      <button type="button" className="admin-btn admin-btn-ghost sm" onClick={() => setWriting(r)}>
                        <LuPen /> {r.status === '미작성' ? '작성' : '수정'}
                      </button>
                      <StudentNoteButton studentId={r.studentId} studentName={studentDisplayName(r.studentName, r.studentId)}
                        context={{ sourceCode: 'COUNSEL_JOURNAL', sourceRef: r.requestId, sourceLabel: `${r.date} ${r.topic}` }} />
                    </span>
                    <span className="admin-roster-cell">{r.counselorName || '미배정'}</span>
                  </div>

                  {open && r.record && (
                    <CounselJournalBody record={r.record} />
                  )}
                </div>
              )
            })}
          </div>
        )}
      </section>

      {writing && (
        <CounselRecordContext key={writing.requestId} requestId={writing.requestId}>
        {context => <JournalForm
          context={context}
          row={writing}
          source={sourceOf(writing)}
          onClose={() => setWriting(null)}
          onSaved={() => setRev(v => v + 1)}
        />}
        </CounselRecordContext>
      )}
      {infoId && <StudentDetailModal studentId={infoId} role={me.role} onClose={() => setInfoId(null)} />}
    </div>
  )
}
