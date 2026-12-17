import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Modal from '../../components/Modal'
import { loadJournalEntries, type Entry } from '../../data/growthJournal'
import { getActiveStudentId } from '../../data/students'
import {
  AI_PROMPT_MAX_CHARS, deleteUserResume, getAllResumes, requestAiDraft, resumeCategoryOptions, upsertUserResume,
  type SavedResume,
} from '../jobs/resumeMock'
import { useMetadata } from '../../../shared/useMetadata'
import './AiResume.css'
import '../jobs/JobsWorkspace.css'
import { useGrowth } from '../../../shared/useRoadmapStore'
import GrowthLoadNotice from '../../../shared/GrowthLoadNotice'
import { usePageHead } from '../../components/PageCrumb'
import ResumeApplicationFields, { type ResumeApplication } from './ResumeApplicationFields'

const emptyApplication: ResumeApplication = {
  occupation: '', industry: '', companyType: '', position: '', company: '', experience: '', keywords: [],
}

// 자소서 분야 선택지는 여기 배열이 아니라 DB(dc.code_item JOB_RESUME_CATEGORY)가 정본이다.
// 관리자가 항목을 더하면 배포 없이 나타난다(DB.md §8-5 · CLAUDE.md 규칙 4).

function makeJournalSnippet(entry: Entry) {
  return [
    `[성장일지 첨부: ${entry.title}]`,
    `상황: ${entry.situation}`,
    `나의 역할: ${entry.role}`,
    `행동: ${entry.action}`,
    `결과: ${entry.result}`,
    `배운 점: ${entry.learning}`,
    `자소서 활용 메모: ${entry.resumeMemo}`,
  ].join('\n')
}

type DraftState = 'idle' | 'loading' | 'done'

export default function AiResume() {
  usePageHead('AI 자소서 생성')
  const navigate = useNavigate()
  useMetadata()
  const categories = resumeCategoryOptions()
  const [activeCategory, setActiveCategory] = useState<string>('MOTIVE')
  const [filterTab, setFilterTab] = useState('전체')
  const [title, setTitle] = useState('')
  const [application, setApplication] = useState(emptyApplication)
  const [step, setStep] = useState<1 | 2>(1)
  const stepHeadingRef = useRef<HTMLHeadingElement>(null)
  const goToStep = (next: 1 | 2) => {
    setStep(next)
    window.requestAnimationFrame(() => {
      stepHeadingRef.current?.focus({ preventScroll: true })
      stepHeadingRef.current?.scrollIntoView({ block: 'start' })
    })
  }
  const [text, setText] = useState('')
  // 「포함 내용」 — AI 초안 생성 때 Deep 에 보낸다. 우리 DB에 저장하지 않는다(2026-11-13).
  const [brief, setBrief] = useState('')
  const [guideOpen, setGuideOpen] = useState(false)
  // 일지 ID 는 서버가 발급한 문자열이다 — 학생마다 1,2,3… 이던 숫자는 학생 간에 겹쳤다.
  const [attachedIds, setAttachedIds] = useState<string[]>([])
  const [draftState, setDraftState] = useState<DraftState>('idle')
  // 자소서 정본은 서버다 — 저장·삭제 뒤 스토어를 다시 읽어 목록을 만든다.
  const [, bumpList] = useState(0)
  const savedList = getAllResumes()
  const [saveError, setSaveError] = useState('')
  // 우리 저장은 끝났지만 DeepResume 반영이 실패한 경우의 안내 — 오류와 구분한다.
  const [deepNotice, setDeepNotice] = useState('')
  const [saving, setSaving] = useState(false)
  const saveInFlight = useRef(false)
  const [openResume, setOpenResume] = useState<SavedResume | null>(null)
  const studentId = getActiveStudentId()
  useGrowth(studentId)
  const journalEntries = loadJournalEntries(studentId)
  // 세션 내에서 자소서 id 유지 → 재생성 시 컨설팅 목록의 같은 항목을 덮어씀
  const resumeIdRef = useRef<string | null>(null)

  const charLimit = 1000

  const categoryLabelOf = (code: string) => categories.find(c => c.code === code)?.label ?? code

  // id·작성일은 서버가 부여한다. 같은 문서를 다시 저장하면 회차가 아니라 수정이다.
  // allowEmpty: AI 초안은 빈 본문에서도 시작할 수 있어 먼저 문서를 만든다.
  const saveResume = async (content: string, allowEmpty = false) => {
    if ((!allowEmpty && !content.trim()) || saveInFlight.current) return null
    saveInFlight.current = true
    setSaving(true)
    setSaveError('')
    try {
      const saved = await upsertUserResume({
      id: resumeIdRef.current ?? undefined,
      title: title.trim() || `${categoryLabelOf(activeCategory)} 자소서 초안`,
      company: application.company.trim(),
      jobType: application.occupation,
      position: application.position.trim(),
      categoryCode: activeCategory,
      content,
      })
      resumeIdRef.current = saved.id
      setDeepNotice(saved.deepSync?.status === 'FAILED'
        ? `드림캐치에는 저장했지만 DeepResume에 반영하지 못했습니다. ${saved.deepSync.message ?? ''} 다음 저장 때 다시 반영합니다.`
        : '')
      bumpList(x => x + 1)
      return saved
    } catch (cause: unknown) {
      setSaveError(cause instanceof Error ? cause.message : '저장하지 못했습니다.')
      return null
    } finally {
      saveInFlight.current = false
      setSaving(false)
    }
  }

  const handleEditResume = (resume: SavedResume) => {
    // editor로 자소서 로드 (수정 후 다시 저장 시 같은 id로 upsert)
    resumeIdRef.current = resume.id
    setTitle(resume.title)
    setText(resume.content)
    setApplication({ ...emptyApplication, company: resume.company, occupation: resume.jobType, position: resume.position })
    if (resume.categoryCode) setActiveCategory(resume.categoryCode)
    setDraftState('done')
    setOpenResume(null)
    goToStep(2)
  }

  // 「새 문서」 — 편집기를 비우고 1단계로 돌아간다. 쓰던 본문이 있으면 먼저 묻는다(저장된 문서는 목록에 그대로 있다).
  const startNewResume = () => {
    if (text.trim() && !window.confirm('작성 중인 내용을 비우고 새 자소서를 시작할까요? 저장하지 않은 내용은 사라집니다.')) return
    resumeIdRef.current = null
    setTitle('')
    setText('')
    setBrief('')
    setAttachedIds([])
    setApplication(emptyApplication)
    setDraftState('idle')
    setSaveError('')
    setDeepNotice('')
    goToStep(1)
  }

  const handleDeleteResume = (id: string) => {
    if (!window.confirm('이 자소서를 삭제하시겠습니까?')) return
    void deleteUserResume(id).then(() => {
      if (resumeIdRef.current === id) resumeIdRef.current = null
      bumpList(x => x + 1)
      setOpenResume(null)
    }).catch((cause: unknown) => {
      setSaveError(cause instanceof Error ? cause.message : '삭제하지 못했습니다.')
    })
  }

  // DeepResume AI 초안 생성 — 먼저 지금 글을 저장하고, 「포함 내용」으로 새로 쓴 초안으로 본문을 교체해 양쪽에 저장한다.
  const handleAiDraft = async () => {
    if (draftState === 'loading' || saving) return
    if (!application.occupation) {
      setSaveError('AI 초안을 받으려면 1단계 지원정보에서 직종을 선택해 주세요.')
      return
    }
    if (brief.length > AI_PROMPT_MAX_CHARS) {
      setSaveError(`포함 내용은 ${AI_PROMPT_MAX_CHARS.toLocaleString()}자 이내로 줄여 주세요.`)
      return
    }
    if (text.trim() && !window.confirm('지금 본문을 AI 초안으로 바꿉니다. 계속할까요?')) return
    setSaveError('')
    setDraftState('loading')
    try {
      const saved = await saveResume(text, true)
      if (!saved) { setDraftState(text.trim() ? 'done' : 'idle'); return }
      const result = await requestAiDraft(saved.id, {
        industry: application.industry, companyType: application.companyType,
        experience: application.experience, keywords: application.keywords,
      }, brief.trim())
      setText(result.resume.content)
      setDeepNotice('')
      bumpList(x => x + 1)
      setDraftState('done')
    } catch (cause: unknown) {
      setSaveError(cause instanceof Error ? cause.message : 'AI 초안을 받지 못했습니다.')
      setDraftState(text.trim() ? 'done' : 'idle')
    }
  }

  const handleGoConsulting = async () => {
    const saved = await saveResume(text)
    if (saved) navigate(`/jobs/home/consulting?resumeId=${encodeURIComponent(saved.id)}`)
  }
  const attachedEntries = journalEntries.filter(entry => attachedIds.includes(entry.id))

  // 우측 사이드바에 노출할 자소서 목록 — 사용자 저장 + 기본 mock. filterTab은 카테고리별 필터.
  const filteredResumes = savedList.filter(r => filterTab === '전체' || r.categoryLabel === filterTab)
  // 탭은 실제로 가진 분야에서 만든다 — 고정 3종을 박아 두면 다른 분야가 숨는다.
  const filterTabs = ['전체', ...Array.from(new Set(savedList.map(r => r.categoryLabel).filter(Boolean)))]

  // 성장일지는 본문이 아니라 「포함 내용」에 붙는다 — AI 초안의 소재로 Deep 에 함께 간다.
  // 한도를 넘어도 몰래 자르지 않는다. 글자 수가 빨갛게 바뀌고 생성 전에 막는다.
  const attachJournal = (entry: Entry) => {
    if (attachedIds.includes(entry.id)) return
    const snippet = makeJournalSnippet(entry)
    setAttachedIds(prev => [...prev, entry.id])
    setBrief(prev => `${prev}${prev.trim() ? '\n\n' : ''}${snippet}`)
  }

  const detachJournal = (entryId: string) => {
    const entry = journalEntries.find(item => item.id === entryId)
    setAttachedIds(prev => prev.filter(id => id !== entryId))
    if (entry) {
      const snippet = makeJournalSnippet(entry)
      setBrief(prev => prev.replace(snippet, '').replace(/\n{3,}/g, '\n\n').trim())
    }
  }

  return (
    <div className="rs-wrap jobs-workspace">
      <main className="rs-main">
        <nav className="rs-steps" aria-label="자소서 작성 단계">
          <ol>
            <li aria-current={step === 1 ? 'step' : undefined} className={step === 1 ? 'active' : 'complete'}>
              <span>1</span> 지원정보 입력
            </li>
            <li aria-current={step === 2 ? 'step' : undefined} className={step === 2 ? 'active' : ''}>
              <span>2</span> 자소서 작성
            </li>
          </ol>
        </nav>
        <h2 className="rs-step-heading" ref={stepHeadingRef} tabIndex={-1}>
          {step === 1 ? '지원정보 입력' : '자소서 작성'}
        </h2>

        <section className="rs-editor-card rs-step-panel rs-application-step" hidden={step !== 1} aria-label="1단계 지원정보 입력">
          <ResumeApplicationFields value={application} onChange={setApplication} />
          <div className="rs-step-actions">
            <button type="button" className="rs-primary-btn" onClick={() => goToStep(2)}>
              다음: 자소서 작성 <i className="fa-solid fa-arrow-right" aria-hidden="true" />
            </button>
          </div>
        </section>

        <div className="rs-step-panel" hidden={step !== 2}>
        <div className="rs-step-back">
          <button type="button" className="rs-outline-btn" onClick={() => goToStep(1)}>
            <i className="fa-solid fa-arrow-left" aria-hidden="true" /> 이전: 지원정보
          </button>
          <button type="button" className="rs-outline-btn" onClick={() => setGuideOpen(true)}>
            <i className="fa-regular fa-circle-question" aria-hidden="true" /> 작성 가이드
          </button>
        </div>

        <section className="rs-editor-card">
          <div className="rs-title-row">
            <label className="rs-category-select">
              <span>자소서 항목 카테고리</span>
              <select value={activeCategory} onChange={event => setActiveCategory(event.target.value)}>
                {categories.map(category => (
                  <option key={category.code} value={category.code}>{category.label}</option>
                ))}
              </select>
            </label>
            <label className="rs-title-input">
              <span>자소서 제목</span>
              <input
                type="text"
                value={title}
                onChange={event => setTitle(event.target.value)}
                placeholder="예: 삼성전자 SW직군 지원동기"
                maxLength={60}
              />
            </label>
          </div>

          <div className="rs-brief">
            <div className="rs-editor-head">
              <div>
                <h2><label htmlFor="rs-brief-input">포함 내용</label></h2>
                <p id="rs-brief-desc">강조할 경험·역량·수치를 적거나 아래 성장일지를 첨부하세요. AI가 이 내용을 바탕으로 초안을 새로 씁니다.</p>
              </div>
              <span className={brief.length > AI_PROMPT_MAX_CHARS ? 'rs-count-over' : undefined}>
                {brief.length.toLocaleString()} / {AI_PROMPT_MAX_CHARS.toLocaleString()}자
              </span>
            </div>
            <textarea
              id="rs-brief-input"
              value={brief}
              onChange={event => setBrief(event.target.value)}
              aria-describedby="rs-brief-desc"
              placeholder="예: 동아리 회계를 맡아 1년 예산 오차 0원을 만든 경험, 꼼꼼함과 책임감을 강조"
            />
          </div>

          {/* 초안 칸은 AI 초안을 받았거나 저장된 자소서를 불러왔을 때만 연다 — 입력칸 두 개가 헷갈린다는 피드백(2026-11-23). */}
          {draftState !== 'idle' && (<>
          <div className="rs-editor-head">
            <div>
              <h2>{categoryLabelOf(activeCategory)}</h2>
              <p>AI가 쓴 초안입니다. 내 경험에 맞게 자유롭게 고쳐 쓰세요.</p>
            </div>
            <span>{text.length} / {charLimit.toLocaleString()}자</span>
          </div>

          <div className="rs-editor-body">
            <textarea
              value={text}
              onChange={event => {
                // AI 가 쓴 글은 제한을 넘을 수 있다 — 입력으로 몰래 잘라내지 않고, 넘친 상태에서 늘리는 입력만 막는다.
                const next = event.target.value
                setText(prev => (next.length > charLimit && next.length > prev.length ? prev : next))
              }}
              aria-label="자기소개서 내용"
            />

            {draftState === 'loading' && (
              <div className="rs-loading-overlay" role="status" aria-live="polite">
                <div className="rs-loading-inner">
                  <div className="rs-loading-spinner">
                    <i className="fa-solid fa-wand-magic-sparkles" />
                    <span className="rs-loading-ring" />
                  </div>
                  <p className="rs-loading-title">AI가 자소서 초안을 작성하고 있어요</p>
                  <p className="rs-loading-sub">
                    지원정보와 포함 내용으로 <strong>{categoryLabelOf(activeCategory)}</strong> 초안을 쓰는 중입니다…
                  </p>
                  <div className="rs-loading-bar">
                    <div className="rs-loading-fill" />
                  </div>
                </div>
              </div>
            )}
          </div>
          </>)}

          <div className="rs-editor-actions">
            <button
              type="button"
              className="rs-primary-btn"
              onClick={handleAiDraft}
              disabled={draftState === 'loading' || saving}
              aria-describedby="rs-generation-notice"
            >
              <i className="fa-solid fa-wand-magic-sparkles" />
              {draftState === 'loading' ? 'AI 작성 중…' : draftState === 'done' ? 'AI 초안 다시 생성' : 'AI 초안 생성'}
            </button>
            {draftState === 'done' && (<>
              <button type="button" className="rs-consult-btn" onClick={handleGoConsulting} disabled={!text.trim() || saving}>
                <i className="fa-solid fa-magnifying-glass-chart" /> 저장 후 AI 컨설팅
              </button>
              <button
                type="button"
                className="rs-save-btn"
                onClick={() => saveResume(text)}
                disabled={!text.trim() || saving}
              >
                <i className="fa-regular fa-floppy-disk" /> {saving ? '저장 중…' : '저장'}
              </button>
            </>)}
          </div>
          <p id="rs-generation-notice" className="rs-application-hint">AI 작성은 DeepResume가 제공합니다. 포함 내용을 바탕으로 초안을 새로 써서 본문을 바꾸며, 본문은 드림캐치와 DeepResume에 함께 저장됩니다.</p>
          {deepNotice && <p className="rs-application-hint" role="status">{deepNotice}</p>}
          {saveError && <p className="rs-keyword-error" role="alert">{saveError}</p>}
        </section>

        <section className="rs-journal-card">
          <div className="rs-section-head">
            <div>
              <h2><i className="fa-solid fa-book-open" /> 성장일지 첨부</h2>
              <p>첨부한 경험은 「포함 내용」에 들어가 AI 초안의 소재가 됩니다.</p>
            </div>
            <span>{attachedEntries.length}개 첨부됨</span>
          </div>

          {attachedEntries.length > 0 && (
            <div className="rs-attached-list">
              {attachedEntries.map(entry => (
                <span key={entry.id}>
                  {entry.title}
                  <button onClick={() => detachJournal(entry.id)} aria-label={`${entry.title} 첨부 해제`}>
                    <i className="fa-solid fa-xmark" />
                  </button>
                </span>
              ))}
            </div>
          )}

          <div className="rs-journal-list">
            <GrowthLoadNotice studentId={studentId} />
            {journalEntries.map(entry => (
              <article key={entry.id} className="rs-journal-item">
                <div>
                  <strong>{entry.title}</strong>
                  <p>{entry.resumeMemo || entry.desc}</p>
                  <small>{entry.date} · {entry.tags.slice(0, 3).map(tag => `#${tag}`).join(' ')}</small>
                </div>
                <button
                  className={attachedIds.includes(entry.id) ? 'attached' : ''}
                  onClick={() => attachJournal(entry)}
                  disabled={attachedIds.includes(entry.id)}
                >
                  {attachedIds.includes(entry.id) ? '첨부됨' : '첨부'}
                </button>
              </article>
            ))}
          </div>
        </section>

        </div>
      </main>

      <aside className="rs-right">
        <div className="rs-doc-head">
          <h2>저장된 자소서</h2>
          <button type="button" onClick={startNewResume}><i className="fa-solid fa-plus" /> 새 문서</button>
        </div>

        {saveError && <p className="rs-doc-empty" role="alert">{saveError}</p>}

        <div className="rs-doc-tabs">
          {filterTabs.map(tab => (
            <button key={tab} className={filterTab === tab ? 'active' : ''} onClick={() => setFilterTab(tab)}>
              {tab}
            </button>
          ))}
        </div>

        <div className="rs-doc-list">
          {filteredResumes.length === 0 ? (
            <div
              className="rs-doc-empty"
              style={{
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                justifyContent: 'center',
                gap: 12,
                padding: '48px 16px',
                textAlign: 'center',
                color: 'var(--color-text-muted)',
              }}
            >
              <i className="fa-regular fa-folder-open" style={{ fontSize: 36 }} />
              <p style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>해당하는 자소서가 없습니다.</p>
            </div>
          ) : (
            filteredResumes.map(resume => (
              <button
                key={resume.id}
                type="button"
                className="rs-doc-card rs-doc-card--button"
                onClick={() => setOpenResume(resume)}
              >
                <div className="rs-doc-top">
                  <span className="rs-status writing">{resume.categoryLabel}</span>
                  <span className="rs-doc-open-hint"><i className="fa-solid fa-arrow-up-right-from-square" /></span>
                </div>
                <h3>{resume.title}</h3>
                <p className="rs-doc-meta"><i className="fa-solid fa-building" /> {resume.company} · {resume.jobType} · {resume.position}</p>
                <p className="rs-doc-preview">{resume.content.slice(0, 80)}…</p>
                <div className="rs-doc-bottom">
                  <span>{resume.createdAt.slice(0, 10)}</span>
                  <span>{resume.content.length.toLocaleString()}자</span>
                </div>
              </button>
            ))
          )}
        </div>
      </aside>

      {/* ── 작성 가이드 ─────────────────────────────────────────── */}
      <Modal open={guideOpen} onClose={() => setGuideOpen(false)} title="AI 자소서 작성 가이드">
        <ol className="rs-guide">
          <li>
            <strong>지원정보 입력</strong>
            <p>1단계에서 직종·산업·기업 형태 등 지원정보를 입력합니다. 직종은 AI 초안에 꼭 필요합니다.</p>
          </li>
          <li>
            <strong>항목·제목 정하기</strong>
            <p>자소서 항목 카테고리(지원동기 등)를 고르고, 나중에 찾기 쉽도록 제목을 적습니다.</p>
          </li>
          <li>
            <strong>포함 내용 적기</strong>
            <p>강조하고 싶은 경험·역량·수치를 적습니다. 아래 성장일지를 「첨부」하면 그 내용이 포함 내용에 자동으로 들어갑니다. 최대 {AI_PROMPT_MAX_CHARS.toLocaleString()}자까지 쓸 수 있습니다.</p>
          </li>
          <li>
            <strong>AI 초안 생성</strong>
            <p>버튼을 누르면 AI가 초안을 써서 입력칸에 보여 줍니다. 내 경험에 맞게 직접 고쳐 쓰세요. 다시 생성하면 본문이 새 초안으로 바뀝니다.</p>
          </li>
          <li>
            <strong>저장 · AI 컨설팅</strong>
            <p>「저장」하면 오른쪽 저장된 자소서 목록에 남고, 「저장 후 AI 컨설팅」으로 바로 AI 컨설팅을 받을 수 있습니다.</p>
          </li>
        </ol>
        <p className="rs-application-hint">포함 내용은 초안을 만들 때만 쓰이고 따로 저장되지 않습니다.</p>
      </Modal>

      {/* ── 저장된 자소서 상세 모달 ─────────────────────────────── */}
      <Modal
        open={openResume !== null}
        onClose={() => setOpenResume(null)}
        title={openResume?.title}
        size="lg"
      >
        {openResume && (
          <div className="rs-detail">
            <div className="rs-detail-meta">
              <span className="rs-detail-chip">{openResume.categoryLabel}</span>
              <span><i className="fa-solid fa-building" /> {openResume.company}</span>
              <span><i className="fa-solid fa-briefcase" /> {openResume.jobType} · {openResume.position}</span>
              <span><i className="fa-solid fa-calendar" /> {openResume.createdAt.slice(0, 10)}</span>
              <span><i className="fa-solid fa-align-left" /> {openResume.content.length.toLocaleString()}자</span>
            </div>
            <div className="rs-detail-body">
              {openResume.content.split('\n').map((line, i) => (
                <p key={i}>{line || ' '}</p>
              ))}
            </div>
            <div className="rs-detail-actions">
              <button
                type="button"
                className="rs-detail-danger"
                onClick={() => handleDeleteResume(openResume.id)}
                title="삭제"
              >
                <i className="fa-solid fa-trash-can" /> 삭제
              </button>
              <div className="rs-detail-right">
                <button type="button" className="rs-outline-btn" onClick={() => setOpenResume(null)}>닫기</button>
                <button type="button" className="rs-primary-btn" onClick={() => handleEditResume(openResume)}>
                  <i className="fa-solid fa-pen-to-square" /> 수정
                </button>
              </div>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}
