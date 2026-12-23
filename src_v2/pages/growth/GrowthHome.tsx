import QualificationRecords, { type QualificationRecordsHandle } from '../../components/QualificationRecords'
// ★ 이 화면에 있던 공통 초기 상수(SKILLS·PROJECTS·QUALIFICATIONS·GROWTH_RECORDS)를 걷었다.
//   useStoredList 가 mount 직후 그 상수를 **학생별 키에 그대로 저장**해서, 아무도 쓴 적 없는
//   실적이 모든 학생에게 자기 것처럼 보였다. 정본은 서버(dc.growth_entry)이고, 소유자가
//   증명되지 않은 자료는 이관하지 않았다. 비어 있으면 비어 있는 것이 사실이다.
import { useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import Modal from '../../components/Modal'
import { getActiveStudent } from '../../data/students'
import { typeLabel } from '../../data/careerProcess'
// 성장 활동 기록은 손으로 쓰지 않는다 — 플랫폼에서 일어난 일을 서버가 모아 준 로그다.
import { useActivityLog } from '../../data/activityLog'
import ActivityTimeline from '../../components/ActivityTimeline'
import { axisLabel } from '../../data/schema/roadmap'
import { roadmapEnvelope } from '../../../shared/roadmapStore'
// 스킬 후보·분류는 사전 단일소스에서 온다 — 여기에 스킬명·분류 리터럴을 두지 않는다.
import { catalogOptions, catalogText } from '../../data/growthInputCatalog'
import GrowthAutocomplete from '../../components/GrowthAutocomplete'
import { codeLabel } from '../../../shared/metadataStore'
import { useMetadata } from '../../../shared/useMetadata'
import { createGrowthEntry, deleteGrowthEntry, growthEntries, growthLoadError, growthState, reloadGrowth,
         saveGrowthProfile, updateGrowthEntry } from '../../../shared/growthStore'
import { ApiError } from '../../../shared/api'
import { growthTargetCompany } from '../../data/growthTargetCompany'
import type { GrowthEntry } from '../../../shared/growthStore'
import { useGrowth, useRoadmap } from '../../../shared/useRoadmapStore'
import './GrowthHome.css'
import { usePageHead } from '../../components/PageCrumb'

interface Project { id: string; title: string; role: string; period: string; description: string
                    stack: string[]; result: string }
interface Skill { id: string; name: string; level: number; category: string }
interface Qualification { id: string; title: string; detail: string; date: string; icon: string }
type EditorKind = 'project' | 'skill' | 'qualification'

const text = (content: Record<string, unknown>, field: string): string =>
  typeof content[field] === 'string' ? content[field] as string : ''

const dateOf = (entry: GrowthEntry): string => entry.occurredOn ?? entry.dateText ?? ''

function toProject(entry: GrowthEntry): Project {
  return { id: entry.id, title: entry.title, role: text(entry.content, 'role'),
           period: text(entry.content, 'periodText'), description: text(entry.content, 'description'),
           stack: Array.isArray(entry.content.stack) ? entry.content.stack as string[] : [],
           result: text(entry.content, 'result') }
}

function toSkill(entry: GrowthEntry): Skill {
  return { id: entry.id, name: entry.title, level: Number(entry.content.level) || 1,
           category: entry.categoryCode ?? 'LANGUAGE' }
}

function toQualification(entry: GrowthEntry): Qualification {
  return { id: entry.id, title: entry.title, detail: [text(entry.content, 'language'), text(entry.content, 'issuer'), text(entry.content, 'scoreText')].filter(Boolean).join(' · '),
           date: dateOf(entry), icon: text(entry.content, 'icon') || 'fa-certificate' }
}

interface EditorState {
  kind: EditorKind
  index: number | null
  fields: Record<string, string>
}

const EDITOR_LABEL: Record<EditorKind, string> = {
  project: '프로젝트', skill: '기술역량', qualification: '자격·어학',
}

export default function GrowthHome() {
  usePageHead('나의 성장 기록')
  useMetadata()
  const skillCategories = catalogOptions('GROWTH_SKILL_CATEGORY')
  const skillOptions = catalogOptions('GROWTH_SKILL_OPTION').filter(item => skillCategories.some(category => category.code === catalogText(item, 'categoryCode')))
  const student = getActiveStudent()
  // 서버가 정본이다. 저장 뒤 스토어가 다시 읽어 발행하면 그때 갱신된다.
  useGrowth(student.id)
  useRoadmap(student.id)
  const projectRows = growthEntries(student.id, 'PROJECT')
  const skillRows = growthEntries(student.id, 'SKILL')
  const certRows = [...growthEntries(student.id, 'CERTIFICATE'), ...growthEntries(student.id, 'LANGUAGE')]
  const projects = projectRows.map(toProject)
  const skills = skillRows.map(toSkill)
  const qualifications = certRows.map(toQualification)
  const activity = useActivityLog(student.id)
  const [editor, setEditor] = useState<EditorState | null>(null)
  const proofRef = useRef<QualificationRecordsHandle>(null)
  // 저장 실패는 사실대로 보여 준다 — 성공 토스트를 먼저 띄우거나 로컬로 되돌리지 않는다.
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const isSenior = student.grade >= 4
  const strengths = student.strengthWeakness.filter(item => item.type === 'strength')
  const completedPhases = student.phases.filter(phase => phase.status === 'done').length
  // 목표는 확정 로드맵이 덮어쓴 값(targetRole·targetCompany)이 정본이다 — 시드 전용 finalRoadmap 을 읽지 않는다.
  const goalRole = student.targetRole || '미정'
  // 목표 기업 = 확정 로드맵에서 정한 기업, 없으면 학생이 직접 적은 기업(0027). 판정은 셀렉터 하나만 한다.
  const growthProfile = growthState(student.id)?.profile
  const target = growthTargetCompany(student, growthProfile)
  const goalCompany = target?.name || '미정'
  // null = 입력 칸이 닫혀 있다. 저장 실패·충돌 때는 입력값을 그대로 둔다.
  const [companyDraft, setCompanyDraft] = useState<string | null>(null)
  // 다음에 채울 기록 = 확정 로드맵에서 아직 이행하지 않은 칸. 라운지 「목표 달성 계획」과 같은 정본이다.
  const plan = roadmapEnvelope(student.id)?.roadmap
  const confirmedPlan = plan?.confirmed ? plan : null
  const pendingCells = confirmedPlan?.axes.flatMap(axis => axis.cells
    .filter(cell => cell.status !== 'DONE').map(cell => ({ ...cell, axis: axis.axis }))) ?? []

  const openCreate = (kind: EditorKind) => {
    const defaults: Record<EditorKind, Record<string, string>> = {
      project: { title: '', role: '', period: '', description: '', stack: '', result: '' },
      skill: { name: '', category: skillCategories[0]?.code ?? '', level: '3' },
      qualification: { qualificationKind: 'CERTIFICATE', title: '', detail: '', date: '', scoreText: '', language: '', certificateNumber: '', description: '' },
    }
    setError('')
    setEditor({ kind, index: null, fields: defaults[kind] })
  }

  const openEdit = (kind: EditorKind, index: number) => {
    if (kind === 'project') {
      const item = projects[index]
      setEditor({ kind, index, fields: { title: item.title, role: item.role, period: item.period,
                                         description: item.description, stack: item.stack.join(', '),
                                         result: item.result } })
    } else if (kind === 'skill') {
      const item = skills[index]
      setEditor({ kind, index, fields: { name: item.name, category: item.category,
                                         level: String(item.level) } })
    } else {
      const row = certRows[index]
      setEditor({ kind, index, fields: { qualificationKind: row.kind, title: row.title, detail: text(row.content, 'issuer'), date: dateOf(row),
        scoreText: text(row.content, 'scoreText'), language: text(row.content, 'language'), certificateNumber: text(row.content, 'certificateNumber'), description: text(row.content, 'description') } })
    }
  }

  const run = (task: Promise<void>) => {
    task.then(() => setError('')).catch(cause => setError(
      cause instanceof Error ? cause.message : '저장하지 못했습니다. 다시 시도해 주세요.'))
  }

  const removeItem = (kind: EditorKind, index: number, label: string) => {
    if (!window.confirm(`'${label}' 기록을 삭제할까요?`)) return
    if (kind === 'project') run(deleteGrowthEntry(student.id, projectRows[index]))
    if (kind === 'skill') run(deleteGrowthEntry(student.id, skillRows[index]))
    if (kind === 'qualification') run(deleteGrowthEntry(student.id, certRows[index]))
  }

  // 목표 기업 저장·지우기 — 서버 응답을 기다린 뒤 닫는다. 실패는 머리말 아래 알림으로 남긴다.
  const saveCompany = async (value: string | null) => {
    if (saving) return
    setSaving(true); setError('')
    try {
      await saveGrowthProfile(student.id, { targetCompany: value })
      setCompanyDraft(null)
    } catch (cause) {
      if (cause instanceof ApiError && cause.code === 'VERSION_CONFLICT') {
        setError('다른 곳에서 성장 기록이 바뀌었습니다. 새로 불러온 뒤 다시 저장해 주세요.')
        reloadGrowth(student.id)
      } else {
        setError(cause instanceof Error ? cause.message : '목표 기업을 저장하지 못했습니다. 다시 시도해 주세요.')
      }
    } finally { setSaving(false) }
  }

  const submitCompany = (event: FormEvent) => {
    event.preventDefault()
    const value = companyDraft?.trim() ?? ''
    if (value) void saveCompany(value)
  }

  const removeCompany = (name: string) => {
    if (!window.confirm(`목표 기업 '${name}'을(를) 지울까요?`)) return
    void saveCompany(null)
  }

  const updateField = (name: string, value: string) => {
    setEditor(current => current ? { ...current, fields: { ...current.fields, [name]: value } } : current)
  }

  const saveEditor = async (event: FormEvent) => {
    event.preventDefault()
    if (!editor || saving) return
    const { kind, index, fields } = editor
    setSaving(true); setError('')
    // 자기신고다(source_kind=SELF_REPORTED). 서버는 verified 같은 권한 필드를 받지 않는다.
    const write = (input: Parameters<typeof createGrowthEntry>[1], rows: GrowthEntry[]) =>
      index === null
        ? createGrowthEntry(student.id, input)
        : updateGrowthEntry(student.id, rows[index], { ...input, content: { ...rows[index].content, ...input.content } })
    try {
      if (kind === 'project') {
        await write({ kind: 'PROJECT', title: fields.title.trim(),
                    content: { role: fields.role.trim(), periodText: fields.period.trim(),
                               description: fields.description.trim(), result: fields.result.trim(),
                               stack: fields.stack.split(',').map(item => item.trim()).filter(Boolean) } },
                   projectRows)
      } else if (kind === 'skill') {
        await write({ kind: 'SKILL', title: fields.name.trim(), categoryCode: fields.category,
                    content: { level: Math.min(5, Math.max(1, Number(fields.level))) } }, skillRows)
      } else {
        const qualificationKind = fields.qualificationKind === 'LANGUAGE' ? 'LANGUAGE' : 'CERTIFICATE'
        await write({ kind: qualificationKind, title: fields.title.trim(), occurredOn: fields.date || null,
          datePrecision: fields.date ? 'DAY' : 'UNKNOWN',
          content: qualificationKind === 'LANGUAGE'
            ? { language: fields.language.trim(), testName: fields.title.trim(), scoreText: fields.scoreText.trim(), issuer: fields.detail.trim(), description: fields.description.trim() }
            : { issuer: fields.detail.trim(), scoreText: fields.scoreText.trim(), certificateNumber: fields.certificateNumber.trim(), description: fields.description.trim() } }, certRows)
      }
      setEditor(null)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '저장하지 못했습니다. 입력 내용을 확인해 주세요.')
    } finally { setSaving(false) }
  }

  return (
    <main className="gh-shell">
      <section className="gh-cover" aria-labelledby="growth-title">
        <div className="gh-cover-profile">
          <span className="gh-eyebrow">{isSenior ? 'CAREER PORTFOLIO' : 'MY GROWTH RECORD'}</span>
          <div className="gh-target">
            <span className="gh-target-label" id="growth-title">목표 기업</span>
            {target?.source === 'ROADMAP' ? (
              <>
                <strong className="gh-target-name">{target.name}</strong>
                <small className="gh-target-note"><i className="fa-solid fa-route" aria-hidden="true" /> 로드맵에서 정한 목표</small>
              </>
            ) : companyDraft !== null ? (
              <form className="gh-target-form" onSubmit={submitCompany}>
                <input aria-labelledby="growth-title" maxLength={200} autoFocus disabled={saving}
                       placeholder="가고 싶은 기업 이름" value={companyDraft}
                       onChange={event => setCompanyDraft(event.target.value)} />
                <div className="gh-target-actions">
                  <button type="submit" disabled={saving || !companyDraft.trim()}>{saving ? '저장 중…' : '저장'}</button>
                  <button type="button" disabled={saving} onClick={() => { setCompanyDraft(null); setError('') }}>취소</button>
                </div>
              </form>
            ) : target ? (
              <>
                <strong className="gh-target-name">{target.name}</strong>
                <div className="gh-target-actions">
                  <button type="button" disabled={saving} onClick={() => setCompanyDraft(target.name)}>고치기</button>
                  <button type="button" disabled={saving} onClick={() => removeCompany(target.name)}>지우기</button>
                </div>
              </>
            ) : growthProfile?.capabilities.canEdit ? (
              <>
                <p className="gh-target-empty">목표 기업을 추가해 보세요</p>
                <button type="button" className="gh-target-add" onClick={() => { setError(''); setCompanyDraft('') }}>
                  <i className="fa-solid fa-plus" aria-hidden="true" /> 목표 기업 추가
                </button>
              </>
            ) : (
              <p className="gh-target-empty">{growthLoadError(student.id) ?? (growthProfile ? '미정' : '불러오는 중…')}</p>
            )}
          </div>
        </div>
        <div className="gh-cover-copy">
          <strong>{student.targetRole || '나에게 맞는 진로를 탐색하고 있어요'}</strong>
          <p>{student.insight}</p>
          <div className="gh-cover-tags">
            <span>{typeLabel(student.studentType)}</span>
            <span>목표 직무 · {goalRole}</span>
            <span>관심 기업 · {goalCompany}</span>
          </div>
        </div>
        <div className="gh-cover-actions">
          {isSenior ? (
            <Link className="gh-primary-action" to="/mypage/portfolio">취업 포트폴리오 편집 <i className="fa-solid fa-arrow-right" /></Link>
          ) : (
            <div className="gh-grade-policy">
              <i className="fa-solid fa-seedling" />
              <div><strong>{student.grade}학년 {typeLabel(student.studentType)}</strong><span>지금은 서류 작성보다 경험과 역량을 충분히 쌓는 시기입니다.</span></div>
            </div>
          )}
        </div>
      </section>

      {error && <p className="gh-empty" role="alert">{error}</p>}

      <section className="gh-portfolio-grid" aria-label="개인 성장 기록">
        <article className="gh-card gh-projects">
          <header className="gh-card-head">
            <div><span className="gh-section-kicker">SELECTED WORK</span><h2>수상, 공모전, 외부활동, 개인활동</h2><p>활동을 나열하지 않고 내가 맡은 역할과 결과가 보이도록 정리했습니다.</p></div>
            <div className="gh-head-actions"><span className="gh-count">{projects.length}개</span><button type="button" className="gh-add-btn" onClick={() => openCreate('project')}><i className="fa-solid fa-plus" /> 프로젝트 등록</button></div>
          </header>
          <div className="gh-project-list">
            {projects.map((project, index) => (
              <section className="gh-project" key={project.id}>
                {/* 띠에는 제목이 들어간다. 그림 아이콘은 프로젝트마다 index 로 골라 박아 둔
                    것이라(등록한 세 번째 프로젝트부터는 고를 것도 없었다) 걷어냈다. */}
                <div className={`gh-project-visual tone-${index + 1}`}><span>PROJECT 0{index + 1}</span><h3>{project.title}</h3></div>
                <div className="gh-project-body">
                  <div className="gh-project-meta"><span>{project.period}</span><b>{project.result}</b></div>
                  <div className="gh-item-actions"><button type="button" onClick={() => openEdit('project', index)} aria-label={`${project.title} 수정`}><i className="fa-solid fa-pen" /></button><button type="button" onClick={() => removeItem('project', index, project.title)} aria-label={`${project.title} 삭제`}><i className="fa-regular fa-trash-can" /></button></div>
                  <strong>{project.role}</strong><p>{project.description}</p>
                  <div className="gh-tag-list">{project.stack.map(stack => <span key={stack}>{stack}</span>)}</div>
                </div>
              </section>
            ))}
            {projects.length === 0 && <p className="gh-empty">등록된 프로젝트가 없습니다. 첫 프로젝트를 추가해 보세요.</p>}
          </div>
        </article>

        <aside className="gh-card gh-profile-card">
          <header className="gh-card-head"><div><span className="gh-section-kicker">PROFILE</span><h2>나를 설명하는 정보</h2></div></header>
          <dl className="gh-profile-list">
            <div><dt>목표 직무</dt><dd>{goalRole}</dd></div>
            <div><dt>관심 기업</dt><dd>{goalCompany}</dd></div>
            <div><dt>현재 유형</dt><dd>{typeLabel(student.studentType)}</dd></div>
            <div><dt>로드맵</dt><dd>{completedPhases}/{student.phases.length}단계 이행</dd></div>
          </dl>
          <div className="gh-strengths"><h3>진단에서 확인한 강점</h3>{strengths.map(item => <div key={item.label}><span>{item.label}</span><div><i style={{ width: `${item.value}%` }} /></div><strong>{item.value}</strong></div>)}</div>
        </aside>

        <article className="gh-card gh-skills">
          <header className="gh-card-head"><div><span className="gh-section-kicker">CAPABILITIES</span><h2>보유 기술역량</h2><p>프로젝트와 학습 활동으로 확인된 기술 역량입니다.</p></div><button type="button" className="gh-add-btn" onClick={() => openCreate('skill')}><i className="fa-solid fa-plus" /> 기술역량 등록</button></header>
          <div className="gh-skill-grid">
            {skills.map((skill, index) => <div className="gh-skill" key={skill.id}><div><strong>{skill.name}</strong><span>{codeLabel('GROWTH_SKILL_CATEGORY', skill.category)}</span></div><div className="gh-skill-controls"><div className="gh-level" aria-label={`${skill.name} 숙련도 ${skill.level}/5`}>{[1, 2, 3, 4, 5].map(level => <i className={level <= skill.level ? 'filled' : ''} key={level} />)}</div><div className="gh-item-actions"><button type="button" onClick={() => openEdit('skill', index)} aria-label={`${skill.name} 수정`}><i className="fa-solid fa-pen" /></button><button type="button" onClick={() => removeItem('skill', index, skill.name)} aria-label={`${skill.name} 삭제`}><i className="fa-regular fa-trash-can" /></button></div></div></div>)}
            {skills.length === 0 && <p className="gh-empty">등록된 기술역량이 없습니다.</p>}
          </div>
        </article>

        <article className="gh-card gh-qualifications">
          <header className="gh-card-head"><div><span className="gh-section-kicker">CERTIFICATES</span><h2>자격·어학</h2><p>취득한 자격과 공인 어학 성적입니다.</p></div><button type="button" className="gh-add-btn" onClick={() => proofRef.current?.open()}><i className="fa-solid fa-plus" /> 기록 등록</button></header>
          <div id="qualification-proof-section"><QualificationRecords ref={proofRef} /></div>{qualifications.length > 0 && <p>기존 직접 입력 기록은 미인증 기록입니다.</p>}<div className="gh-qualification-list">
            {qualifications.map((item, index) => <div key={item.id}><span className="gh-record-icon"><i className={`fa-solid ${item.icon}`} /></span><div><strong>{item.title}</strong><small>{item.detail}</small></div><time>{item.date}</time><div className="gh-item-actions"><button type="button" onClick={() => openEdit('qualification', index)} aria-label={`${item.title} 수정`}><i className="fa-solid fa-pen" /></button><button type="button" onClick={() => removeItem('qualification', index, item.title)} aria-label={`${item.title} 삭제`}><i className="fa-regular fa-trash-can" /></button></div></div>)}
            {qualifications.length === 0 && <p className="gh-empty">등록된 자격·어학 기록이 없습니다.</p>}
          </div>
        </article>

        <article className="gh-card gh-archive">
          <header className="gh-card-head"><div><span className="gh-section-kicker">GROWTH ARCHIVE</span><h2>성장 활동 기록</h2><p>진단, 상담, 로드맵 이행, 비교과, 자격·프로젝트 등록이 자동으로 기록됩니다.</p></div></header>
          <ActivityTimeline items={activity.items} error={activity.error} collapsed={5} />
        </article>

        <aside className="gh-card gh-next">
          <header className="gh-card-head"><div><span className="gh-section-kicker">NEXT CHAPTER</span><h2>다음에 채울 기록</h2><p>로드맵에서 아직 이행하지 않은 항목입니다.</p></div></header>
          {!confirmedPlan ? <p className="gh-empty">상담 후 로드맵이 확정되면 이행할 항목이 여기에 표시됩니다.</p>
            : pendingCells.length === 0 ? <p className="gh-empty">로드맵의 모든 항목을 이행했습니다.</p>
            : <ul className="gh-pending-list">{pendingCells.map(cell => <li key={cell.id} className={`is-${cell.axis}`}><span>{axisLabel(cell.axis)}</span><strong>{cell.title}</strong></li>)}</ul>}
          {confirmedPlan && <Link className="gh-pending-link" to="/roadmap/status">로드맵 진행 현황 보기 <i className="fa-solid fa-arrow-right" /></Link>}
        </aside>
      </section>

      <Modal
        open={editor !== null}
        onClose={() => { if (!saving) setEditor(null) }}
        title={editor ? `${EDITOR_LABEL[editor.kind]} ${editor.index === null ? '등록' : '수정'}` : undefined}
        size="md"
      >
        {editor && (
          <form className="gh-editor-form" onSubmit={event => void saveEditor(event)}>
            {error && <p role="alert" className="gh-empty">{error} (입력한 내용은 그대로 있습니다)</p>}
            <fieldset disabled={saving} className="gh-editor-fields">
            {editor.kind === 'project' && (
              <>
                <GrowthAutocomplete label="프로젝트명" required maxLength={200} placeholder="예: 지역 상권 매출 분석 프로젝트" value={editor.fields.title} onChange={value => updateField('title', value)} options={catalogOptions('GROWTH_PROJECT_EXAMPLE')} onPick={item => updateField('title', item.label)} />
                <div className="gh-form-row"><label><span>담당 역할</span><input required maxLength={200} placeholder="예: 팀장, 데이터 분석, 기구 설계" value={editor.fields.role} onChange={event => updateField('role', event.target.value)} /></label><label><span>활동 기간</span><input required placeholder="2026.03 ~ 2026.06" value={editor.fields.period} onChange={event => updateField('period', event.target.value)} /></label></div>
                <label><span>성과</span><input required placeholder="수상, 배포, 사용자 수 등" value={editor.fields.result} onChange={event => updateField('result', event.target.value)} /></label>
                <label><span>사용 기술</span><input required placeholder="React, TypeScript, Figma" value={editor.fields.stack} onChange={event => updateField('stack', event.target.value)} /><small>쉼표로 구분해 주세요.</small></label>
                <label><span>프로젝트 설명</span><textarea required maxLength={10000} placeholder="목표·문제 → 내가 맡은 역할과 행동 → 결과 → 배운 점 순서로 작성해 보세요." rows={4} value={editor.fields.description} onChange={event => updateField('description', event.target.value)} /></label>
              </>
            )}
            {editor.kind === 'skill' && (
              <>
                <div className="gh-form-row">
                  <GrowthAutocomplete label="기술역량명" required maxLength={200} placeholder="예: Python, 엑셀 피벗테이블, AutoCAD" value={editor.fields.name} onChange={value => updateField('name', value)} options={skillOptions} onPick={item => setEditor(current => current ? { ...current, fields: { ...current.fields, name: item.label, category: catalogText(item, 'categoryCode') } } : current)} />
                  <label><span>분류</span><select required value={editor.fields.category} onChange={event => updateField('category', event.target.value)}><option value="" disabled>분류 선택</option>{skillCategories.map(category => <option key={category.code} value={category.code}>{category.label}</option>)}</select></label>
                  <label><span>숙련도 · 자기평가</span><select value={editor.fields.level} onChange={event => updateField('level', event.target.value)}>{['1단계 · 기초 학습', '2단계 · 도움을 받아 활용', '3단계 · 독립적으로 활용', '4단계 · 복잡한 문제 해결', '5단계 · 설계·지도 가능'].map((label, index) => <option value={index + 1} key={label}>{label}</option>)}</select></label>
                </div>
              </>
            )}
            {editor.kind === 'qualification' && (
              <>
                <label><span>구분</span><select disabled={editor.index !== null} value={editor.fields.qualificationKind} onChange={event => setEditor(current => current ? { ...current, fields: { ...current.fields, qualificationKind: event.target.value, title: '', detail: '', scoreText: '', language: '', certificateNumber: '', description: '' } } : current)}><option value="CERTIFICATE">자격증</option><option value="LANGUAGE">어학시험</option></select></label>
                <GrowthAutocomplete label="자격·시험명" required maxLength={100} placeholder={editor.fields.qualificationKind === 'LANGUAGE' ? '예: TOEIC, JLPT' : '예: 한국사능력검정시험'} value={editor.fields.title} onChange={value => updateField('title', value)} options={catalogOptions(editor.fields.qualificationKind === 'LANGUAGE' ? 'GROWTH_LANGUAGE_OPTION' : 'GROWTH_CERT_OPTION')} onPick={item => setEditor(current => current ? { ...current, fields: { ...current.fields, title: item.label, language: catalogText(item, 'language') } } : current)} />
                {editor.fields.qualificationKind === 'LANGUAGE' && <label><span>언어</span><input required maxLength={100} placeholder="예: 영어, 일본어, 중국어" value={editor.fields.language} onChange={event => updateField('language', event.target.value)} /></label>}
                <div className="gh-form-row">
                  <label><span>발급·시행기관</span><input maxLength={200} placeholder="증명서에 기재된 기관명" value={editor.fields.detail} onChange={event => updateField('detail', event.target.value)} /></label>
                  <label><span>점수·등급</span><input required={editor.fields.qualificationKind === 'LANGUAGE'} maxLength={100} placeholder={editor.fields.qualificationKind === 'LANGUAGE' ? '예: 850점, IH, N2, 6.5' : '예: 1급, 최종 합격'} value={editor.fields.scoreText} onChange={event => updateField('scoreText', event.target.value)} /></label>
                </div>
                <label><span>취득일·응시일</span><input required type="date" value={editor.fields.date} onChange={event => updateField('date', event.target.value)} /></label>
                {editor.fields.qualificationKind === 'CERTIFICATE' && <label><span>자격번호 · 선택</span><input maxLength={100} value={editor.fields.certificateNumber} onChange={event => updateField('certificateNumber', event.target.value)} /></label>}
                <label><span>추가 설명 · 선택</span><textarea maxLength={10000} rows={2} placeholder="세부 분야나 활용 경험을 적어주세요." value={editor.fields.description} onChange={event => updateField('description', event.target.value)} /></label>
              </>
            )}
            </fieldset>
            <div className="gh-form-actions"><button type="button" disabled={saving} onClick={() => setEditor(null)}>취소</button><button type="submit" disabled={saving}>{saving ? '저장 중…' : editor.index === null ? '등록하기' : '수정 완료'}</button></div>
          </form>
        )}
      </Modal>
    </main>
  )
}
