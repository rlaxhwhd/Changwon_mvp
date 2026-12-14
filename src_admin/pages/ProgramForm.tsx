import {
  LuCalendar, LuCalendarClock, LuCalendarRange, LuChevronRight,
  LuCircleHelp, LuClipboardList, LuClock, LuGripVertical, LuHouse, LuImage,
  LuMapPin, LuMinus, LuPlus, LuSmile,
  LuUpload, LuUserRound, LuUsers, LuX,
} from 'react-icons/lu'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import AdminModal from '../components/AdminModal'
import ProgramSurveySelect from '../components/ProgramSurveySelect'
import RichEditor from '../components/RichEditor'
import { DOCUMENT_ACCEPT, IMAGE_ACCEPT, validateUpload } from '../../shared/uploadPolicy'
import { getActiveUser, STAFF_USERS } from '../data/staff'
import { FIXED_TITLE, QUESTION_TYPES, defaultConsentQuestion, noticeParts, uploadProgramFile, type ApplicationQuestion, type ProgramFile } from '../../shared/programContent'
import ProgramConsentForm from '../../shared/components/ProgramConsentForm'
import ProgramThirdPartyConsent from '../../shared/components/ProgramThirdPartyConsent'
import { addProgram, getProgramById, updateProgram } from '../data/programs'
import { competencySurveyGroups, pinnedSurveyForm, satisfactionSurveySummary } from '../data/schema/program'
import type { ProgramRound } from '../data/schema/program'
import { codeItems, codeLabel } from '../../shared/metadataStore'
import { useMetadata } from '../../shared/useMetadata'
import { api } from '../../shared/api'
import { STUDENT_TYPES, typeLabel } from '../../src_v2/data/careerProcess'
import type { StudentType } from '../../src_v2/data/careerProcess'
import { ROADMAP_ENTRIES, ROADMAP_ENTRY_DESC, ROADMAP_ENTRY_LABEL } from '../../src_v2/data/schema/roadmap'
import type { RoadmapEntry } from '../../src_v2/data/schema/roadmap'
import './ProgramForm.css'

const FISCAL_YEARS = ['2026', '2027']
/** 신청 제한 인원·선발 인원의 새 공고 기본값 — 차수 추가 팝업도 같은 값에서 시작한다. */
const DEFAULT_HEADCOUNT = 50
const optionsOf = (group: string) => codeItems.filter(item => item.group_code === group && item.is_active).sort((a, b) => a.sort_order - b.sort_order)
const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토']

type ExtraItem = ApplicationQuestion

const pad = (n: number) => String(n).padStart(2, '0')

/**
 * 오늘 YYYY-MM-DD — 날짜칸 기본값.
 * toISOString() 은 UTC 라 KST 오전 9시 전에는 어제가 나온다. 로컬 값으로 조립한다.
 */
function todayISO(): string {
  const d = new Date()
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/** 썸네일 저장 한도 — 권장 800x450 을 담을 수 있는 긴 변 기준. */
const THUMB_MAX_PX = 800

/** 고른 이미지를 THUMB_MAX_PX 안으로 줄여 data URL 로 만든다(채용공고 로고와 같은 방식). */
function toThumbDataUrl(file: File): Promise<string> {
  validateUpload(file, IMAGE_ACCEPT)
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('파일을 읽지 못했습니다.'))
    reader.onload = () => {
      const img = new Image()
      img.onerror = () => reject(new Error('이미지 파일만 등록할 수 있습니다.'))
      img.onload = () => {
        const scale = Math.min(1, THUMB_MAX_PX / Math.max(img.width, img.height))
        const w = Math.max(1, Math.round(img.width * scale))
        const h = Math.max(1, Math.round(img.height * scale))
        const canvas = document.createElement('canvas')
        canvas.width = w; canvas.height = h
        const ctx = canvas.getContext('2d')
        if (!ctx) { reject(new Error('이미지를 처리하지 못했습니다.')); return }
        ctx.drawImage(img, 0, 0, w, h)
        // 사진 계열이라 JPEG 가 PNG 보다 훨씬 작다 — 저장 한도를 넘기지 않는 쪽을 고른다.
        resolve(canvas.toDataURL('image/jpeg', 0.85))
      }
      img.src = reader.result as string
    }
    reader.readAsDataURL(file)
  })
}
function fmtDate(date: string, time: string) {
  if (!date) return ''
  const [y, m, d] = date.split('-').map(Number)
  const wd = WEEKDAYS[new Date(y, m - 1, d).getDay()]
  return `${y}.${pad(m)}.${pad(d)} (${wd})${time ? ` ${time}` : ''}`
}

export default function ProgramForm() {
  useMetadata()
  const majorOptions = optionsOf('PROGRAM_CATEGORY')
  const middleOptions = optionsOf('PROGRAM_MIDDLE_CATEGORY')
  const targetOptions = optionsOf('PROGRAM_TARGET_STATUS')
  const gradeOptions = optionsOf('PROGRAM_TARGET_GRADE')
  const navigate = useNavigate()
  const { id } = useParams<{ id: string }>()
  const editing = Boolean(id)
  const existing = useMemo(() => (id ? getProgramById(id) : undefined), [id])
  const today = todayISO()

  const [majorChoice, setMajorCat] = useState(existing?.category ?? '')
  const [minorChoice, setMinorCat] = useState(existing?.middleCategory ?? '')
  const majorCat = majorChoice || majorOptions[0]?.code || ''
  const minorCat = minorChoice || middleOptions[0]?.code || ''
  // CARE 7+ 분류 — 6유형 중복 선택. 코드(T1~T6)만 담고 라벨은 typeLabel()로 그린다.
  const [careTypes, setCareTypes] = useState<StudentType[]>(existing?.careTypes ?? [])
  // 로드맵 편입 — 선택한 유형 학생의 IAP 실행 축에 칸을 만든다(PROCESS.md §6-4)
  const [roadmapEntry, setRoadmapEntry] = useState<RoadmapEntry>(existing?.roadmapEntry ?? 'NONE')
  const [title, setTitle] = useState(existing?.title ?? '')
  const [fiscalYear, setFiscalYear] = useState(existing?.fiscalYear ?? FISCAL_YEARS[0])
  const [purpose, setPurpose] = useState(existing?.desc ?? '')
  // 새로 등록할 때 날짜칸은 전부 오늘에서 시작한다 — 담당자가 지나간 날짜를 지우고
  // 다시 쓰지 않게. 수정할 때는 저장된 값이 우선이다.
  const [noticeDate, setNoticeDate] = useState(existing ? noticeParts(existing.noticeAt).date : today)
  const [noticeTime, setNoticeTime] = useState(existing ? noticeParts(existing.noticeAt).time : '10:00')
  const [applyStartDate, setApplyStartDate] = useState(existing?.startDate ?? today)
  const [applyStartTime, setApplyStartTime] = useState(existing ? existing.startTime?.slice(0, 5) ?? '' : '10:00')
  const [applyEndDate, setApplyEndDate] = useState(existing?.endDate ?? today)
  const [applyEndTime, setApplyEndTime] = useState(existing ? existing.endTime?.slice(0, 5) ?? '' : '17:00')
  const [runStartDate, setRunStartDate] = useState(existing?.runStartDate ?? today)
  const [runStartTime, setRunStartTime] = useState(existing ? existing.runStartTime?.slice(0, 5) ?? '' : '10:00')
  const [runEndDate, setRunEndDate] = useState(existing?.runEndDate ?? today)
  const [runEndTime, setRunEndTime] = useState(existing ? existing.runEndTime?.slice(0, 5) ?? '' : '17:00')
  const [place, setPlace] = useState(existing?.location ?? '')
  // 2차부터의 차수 — 1차는 위의 접수·운영기간·장소·인원 칸이다. 총회차는 1 + 차수 수다.
  const [rounds, setRounds] = useState<ProgramRound[]>(existing?.rounds ?? [])
  const [roundDraft, setRoundDraft] = useState<ProgramRound | null>(null)
  // 수정 중인 차수의 원래 번호 — null 이면 새 차수 추가다.
  const [roundOrigin, setRoundOrigin] = useState<number | null>(null)
  const [roundError, setRoundError] = useState('')
  const sessions = 1 + rounds.length
  const [managerIds, setManagerIds] = useState<string[]>(() => existing
    ? existing.managerIds ?? [] : getActiveUser() ? [getActiveUser().id] : [])
  const [managerChoice, setManagerChoice] = useState('')
  // 담당자 연락처 — 전산원 교직원 뷰 연동 전이라 새 담당자는 빈 칸에서 시작한다.
  const [managerPhones, setManagerPhones] = useState<Record<string, string>>(() =>
    Object.fromEntries((existing?.managers ?? []).map(m => [m.id, m.phone ?? ''])))
  const managerName = managerIds.map(managerId => STAFF_USERS.find(staff => staff.id === managerId)?.name ?? managerId).join(', ')
  const [targets, setTargets] = useState<string[]>(existing?.targetStatuses ?? [])
  const [grades, setGrades] = useState<string[]>(existing?.targetGrades ?? [])
  const [limitCount, setLimitCount] = useState(existing ? String(existing.capacity) : String(DEFAULT_HEADCOUNT))
  const [selectCount, setSelectCount] = useState(existing ? String(existing.selectionCapacity ?? existing.capacity) : String(DEFAULT_HEADCOUNT))
  const [selectMethod, setSelectMethod] = useState<'FIRST_COME' | 'REVIEW'>(existing?.selectionMethod ?? (existing ? 'REVIEW' : 'FIRST_COME'))
  const [certificate, setCertificate] = useState<'발급' | '미발급'>(existing?.certificateIssued === false ? '미발급' : '발급')
  const [completeHours, setCompleteHours] = useState(existing?.completionHours != null ? String(existing.completionHours) : '2')
  // 기존 글을 불러온다 — 예전에는 항상 빈 값으로 시작해서, 수정하려고 열면
  // 이미 쓴 상세 내용이 사라진 것처럼 보였다.
  const [detail, setDetail] = useState(existing?.detail ?? '')
  // 썸네일 — 올려둘 서버가 없어 THUMB_MAX_PX 로 줄여 data URL 로 담는다.
  // 원본을 그대로 담으면 목록(dc_programs) 하나가 localStorage 한도를 넘겨 저장이
  // 통째로 실패한다(채용공고 로고와 같은 규약). DB 전환 시 이 자리는 파일 URL 이 된다.
  const [thumb, setThumb] = useState(existing?.image ?? '')
  const [thumbError, setThumbError] = useState('')
  const [extraOpen, setExtraOpen] = useState(false)
  const [extras, setExtras] = useState<ExtraItem[]>(existing?.applicationQuestions ?? [defaultConsentQuestion()])
  const [extraDraft, setExtraDraft] = useState<ExtraItem[]>([])
  const [attachments, setAttachments] = useState<ProgramFile[]>(existing?.attachments ?? [])
  const attachmentInput = useRef<HTMLInputElement>(null)
  const [uploading, setUploading] = useState(false)
  const [saveError, setSaveError] = useState('')
  const [saving, setSaving] = useState(false)
  const [pinned, setPinned] = useState(existing?.pinned ?? false)
  // 만족도 조사 — 실시할 때만 질문지를 고른다. 질문지는 관리자 모듈이 사전 등록한다.
  const [satisfaction, setSatisfaction] = useState(existing?.satisfactionSurvey ?? true)
  // 역량향상률 조사 — 실시할 때만 조사 영역을 고른다. 체크한 영역의 질문지만 조사된다.
  const [competency, setCompetency] = useState(existing?.competencySurvey ?? true)
  const [competencyAreas, setCompetencyAreas] = useState<string[]>(existing?.competencyAreas ?? [])
  const [competencyFormId, setCompetencyFormId] = useState<number | null>(() => pinnedSurveyForm('COMPETENCY', existing?.competencyFormId)?.id ?? null)
  const [satisfactionFormId, setSatisfactionFormId] = useState<number | null>(() => pinnedSurveyForm('SATISFACTION', existing?.satisfactionFormId)?.id ?? null)
  // 통계값 반영 — 미포함이면 통계 요청의 참가/수료 인원에서 빠진다.
  const [includeInStats, setIncludeInStats] = useState(existing?.includeInStats ?? true)
  const [saved, setSaved] = useState(false)
  const [surveyLocks, setSurveyLocks] = useState<{ competency: boolean; satisfaction: boolean } | null>(null)
  const [surveyLockError, setSurveyLockError] = useState('')
  const [lockRevision, setLockRevision] = useState(0)
  useEffect(() => {
    if (!id) return
    let controller: AbortController
    const load = () => {
      controller?.abort()
      controller = new AbortController()
      const { signal } = controller
      setSurveyLocks(null); setSurveyLockError('')
      api<{ competency: boolean; satisfaction: boolean }>(`/programs/${encodeURIComponent(id)}/survey-locks`, { signal })
        .then(locks => { if (!signal.aborted) setSurveyLocks(locks) })
        .catch((error: unknown) => { if (!signal.aborted) setSurveyLockError(error instanceof Error ? error.message : '설문 응답 여부를 확인하지 못했습니다.') })
    }
    load()
    window.addEventListener('focus', load)
    return () => { controller.abort(); window.removeEventListener('focus', load) }
  }, [id, lockRevision])

  const targetSummary = targets.map(code => codeLabel('PROGRAM_TARGET_STATUS', code)).join(', ')
    + (grades.length ? ` (${grades.map(code => codeLabel('PROGRAM_TARGET_GRADE', code)).join(', ')})` : '')
  const capacityLabel = `${selectCount || '-'}명 / ${limitCount || '-'}명 (${selectMethod === 'FIRST_COME' ? '선착순 선발' : '심사 후 선발'})`

  const canSave = title.trim() !== '' && applyStartDate !== '' && applyEndDate !== '' && managerName !== '' && majorCat !== '' && minorCat !== '' && targets.length > 0 && grades.length > 0 && !saved
    && !saving && !uploading && (!editing || !!surveyLocks) && (!satisfaction || !!satisfactionFormId) && (!competency || !!competencyFormId)

  const handleSave = () => {
    if (!canSave) return
    setSaveError('')
    if (Boolean(noticeDate) !== Boolean(noticeTime)) {
      setSaveError('공고 날짜와 시간을 함께 입력해 주세요.'); return
    }
    if (![limitCount, selectCount].every(v => v.trim() !== '' && Number.isInteger(Number(v)) && Number(v) >= 0 && Number(v) <= 100000)
        || Number(selectCount) > Number(limitCount)) {
      setSaveError('모집·선발 인원을 확인해 주세요. 선발 인원은 모집 인원 이하여야 합니다.'); return
    }
    setSaving(true)
    const payload = {
      title: title.trim(),
      // 두 칸은 서로 다른 것이다 — 한 칸에 합치면 상세 내용이 프로그램 내용을 덮어썼다.
      desc: purpose.trim(),
      detail: detail.trim() || undefined,
      category: majorCat,
      middleCategory: minorCat,
      targetStatuses: targets,
      targetGrades: grades,
      careTypes,
      // 유형을 아무것도 안 골랐으면 편입할 대상이 없다 — 값이 남지 않게 정리한다.
      roadmapEntry: careTypes.length === 0 ? ('NONE' as RoadmapEntry) : roadmapEntry,
      startDate: applyStartDate,
      endDate: applyEndDate,
      runStartDate,
      runEndDate,
      noticeAt: noticeDate ? `${noticeDate}T${noticeTime}:00+09:00` : null,
      startTime: applyStartTime || null, endTime: applyEndTime || null,
      runStartTime: runStartTime || null, runEndTime: runEndTime || null,
      applicationQuestions: extras,
      attachmentFileIds: attachments.map(file => file.id),
      fiscalYear,
      sessions,
      // 읽기 전용 합계·등록자는 서버가 채운다 — 보낼 것은 차수 설정뿐이다.
      rounds: rounds.map(({ applyCount: _a, selectedCount: _s, createdBy: _b, createdAt: _c, ...round }) => round),
      manager: managerName,
      managerIds,
      managerPhones: Object.fromEntries(managerIds.map(managerId => [managerId, managerPhones[managerId]?.trim() ?? ''])),
      capacity: Number(limitCount),
      selectionCapacity: Number(selectCount),
      selectionMethod: selectMethod,
      location: place.trim(),
      status: existing?.status ?? 'RECRUITING',
      pinned,
      satisfactionSurvey: satisfaction,
      satisfactionFormId: satisfaction || surveyLocks?.satisfaction ? satisfactionFormId : null,
      // 미실시면 질문지 선택은 의미가 없다 — 값이 남지 않게 정리한다.
      competencySurvey: competency,
      competencyFormId: competency || surveyLocks?.competency ? competencyFormId : null,
      competencyAreas: competency ? competencyAreas : [],
      includeInStats,
      certificateIssued: certificate === '발급',
      completionHours: completeHours === '' ? null : Number(completeHours),
      // 안 고르면 필드를 만들지 않는다 — 빈 문자열이 남으면 공고가 '이미지 있음'으로 읽는다.
      image: thumb || '',
    }
    const saving = editing && id ? updateProgram(id, payload) : addProgram(payload).then(() => undefined)
    saving.then(() => {
      setSaved(true)
      window.setTimeout(() => navigate(editing ? '/programs/manage' : '/programs'), 400)
    }).catch((error: unknown) => {
      // 서버가 거절한 이유를 그대로 보여 준다 — 저장된 척하고 넘어가지 않는다.
      setSaveError(error instanceof Error ? error.message : '저장하지 못했습니다.')
    }).finally(() => setSaving(false))
  }

  /** 유형 체크 토글 — 저장 순서는 항상 T1~T6를 유지한다. */
  const toggleCareType = (code: StudentType) =>
    setCareTypes(prev => {
      const next = prev.includes(code) ? prev.filter(c => c !== code) : [...prev, code]
      return STUDENT_TYPES.filter(t => next.includes(t.code)).map(t => t.code)
    })

  /** 조사 영역 체크 토글 — 저장 순서는 항상 코드관리 영역 순서를 유지한다. */
  // 선택한 게시본의 영역을 보여 준다. 응답이 생긴 뒤에는 버전과 역량 영역이 고정된다.
  const competencyForm = pinnedSurveyForm('COMPETENCY', competencyFormId)
  const satisfactionForm = pinnedSurveyForm('SATISFACTION', satisfactionFormId)
  const surveyGroups = competencySurveyGroups(competencyFormId)
  const satisfactionSummary = satisfactionSurveySummary(satisfactionFormId)
  const toggleArea = (key: string) =>
    setCompetencyAreas(prev => {
      const next = prev.includes(key) ? prev.filter(k => k !== key) : [...prev, key]
      return surveyGroups.flatMap(g => g.areas.map(a => a.key)).filter(k => next.includes(k))
    })

  const addExtra = () => setExtraDraft(prev => [...prev, { id: `extra_${crypto.randomUUID()}`, type: 'TEXT', question: '', required: false, options: [], content: '', maxFiles: 1 }])
  const removeExtra = (id: string) => setExtraDraft(prev => prev.filter(x => x.id !== id))
  const patchExtra = (id: string, patch: Partial<ExtraItem>) => setExtraDraft(prev => prev.map(x => (x.id === id ? { ...x, ...patch } : x)))
  /** 유형을 바꾸면 현행처럼 답변항목을 비우고, 객관식은 빈 항목 한 줄에서, 동의서는 고정 제목으로 시작한다. */
  const changeExtraType = (item: ExtraItem, type: ExtraItem['type']) => patchExtra(item.id, {
    type, content: '',
    options: ['SINGLE', 'MULTIPLE'].includes(type) ? [''] : [],
    question: FIXED_TITLE[type] ?? (FIXED_TITLE[item.type] ? '' : item.question),
  })
  const patchOption = (item: ExtraItem, index: number, value: string) => patchExtra(item.id, { options: item.options.map((x, i) => (i === index ? value : x)) })
  const taken = (type: string, item: ExtraItem) => !!FIXED_TITLE[type as ExtraItem['type']] && item.type !== type && extraDraft.some(q => q.type === type)
  const extraValid = extraDraft.every(q => q.question.trim()
    && (!['SINGLE', 'MULTIPLE'].includes(q.type) || (q.options.length > 0 && q.options.every(x => x.trim()) && new Set(q.options.map(x => x.trim())).size === q.options.length))
    )
    && extraDraft.filter(q => q.type === 'CONSENT').length <= 1
    && extraDraft.filter(q => q.type === 'THIRD_PARTY').length <= 1
  const addAttachments = async (selected: File[]) => {
    if (uploading) return
    if (attachments.length + selected.length > 20) { setSaveError('첨부파일은 최대 20개입니다.'); return }
    setUploading(true); setSaveError('')
    try {
      for (const file of selected) {
        const uploaded = await uploadProgramFile(file)
        setAttachments(prev => [...prev, uploaded])
      }
    } catch (error) { setSaveError(error instanceof Error ? error.message : '파일을 올리지 못했습니다.') }
    finally { setUploading(false) }
  }

  /** 차수 팝업 열기 — 새 차수는 비어 있는 다음 번호에서, 장소·선발 방식은 1차 값에서 시작한다. */
  const openRound = (round?: ProgramRound) => {
    setRoundError('')
    setRoundOrigin(round?.round ?? null)
    setRoundDraft(round ? { ...round } : {
      round: Math.max(1, ...rounds.map(r => r.round)) + 1,
      startDate: '', startTime: '', endDate: '', endTime: '',
      runStartDate: '', runStartTime: '', runEndDate: '', runEndTime: '',
      location: place.trim(), capacity: DEFAULT_HEADCOUNT, selectionCapacity: DEFAULT_HEADCOUNT, selectionMethod: selectMethod,
    })
  }
  const patchRound = (patch: Partial<ProgramRound>) => setRoundDraft(prev => (prev ? { ...prev, ...patch } : prev))
  // 팝업의 차수 선택지 — 다른 차수가 쓰지 않는 번호(2차부터). 수정 중인 번호는 남긴다.
  const roundNumbers = Array.from({ length: Math.max(1, ...rounds.map(r => r.round)) + 1 }, (_, i) => i + 2)
    .filter(n => n === roundOrigin || !rounds.some(r => r.round === n))
  /** 팝업 확인 — 저장은 프로그램 저장 때 서버가 한 번에 한다(신청자가 있는 차수 삭제·정원 축소는 서버가 거절). */
  const saveRound = () => {
    if (!roundDraft) return
    const d = roundDraft
    const headcount = (n: number | null | undefined) => Number.isInteger(n) && (n as number) >= 0 && (n as number) <= 100000
    if (!d.startDate || !d.endDate) { setRoundError('접수기간 시작일과 종료일을 입력해 주세요.'); return }
    if (d.endDate < d.startDate) { setRoundError('접수 종료일은 시작일 이후여야 합니다.'); return }
    if (d.runStartDate && d.runEndDate && d.runEndDate < d.runStartDate) { setRoundError('운영 종료일은 시작일 이후여야 합니다.'); return }
    if (!headcount(d.capacity) || !headcount(d.selectionCapacity) || (d.selectionCapacity ?? 0) > d.capacity) {
      setRoundError('신청 제한·선발 인원을 확인해 주세요. 선발 인원은 신청 제한 인원 이하여야 합니다.'); return
    }
    const clean: ProgramRound = {
      ...d, startTime: d.startTime || null, endTime: d.endTime || null,
      runStartDate: d.runStartDate || null, runEndDate: d.runEndDate || null,
      runStartTime: d.runStartTime || null, runEndTime: d.runEndTime || null, location: d.location.trim(),
    }
    setRounds(prev => [...prev.filter(r => r.round !== roundOrigin), clean].sort((a, b) => a.round - b.round))
    setRoundDraft(null)
  }
  const roundDate = (date?: string | null, time?: string | null) =>
    date ? <>{date.replaceAll('-', '.')}<br />{time ? time.slice(0, 5) : '00:00'}</> : '—'

  return (
    <div className={`pf${editing ? ' pf-embedded' : ''}`}>
      <div className="pf-inner">
        {saveError && <p className="pf-thumb-error" role="alert">{saveError}</p>}
        {/* Top bar — 신규 등록(standalone)에서만. 수정 탭은 부모 셸이 헤더·탭을 제공. */}
        {!editing && (
          <div className="pf-topbar">
            <div>
              <h1 className="pf-title">프로그램 개설 관리</h1>
              <nav className="pf-crumbs" aria-label="breadcrumb">
                <Link to="/"><LuHouse /></Link>
                <LuChevronRight className="pf-crumb-sep" />
                <Link to="/programs/manage">프로그램 관리</Link>
                <LuChevronRight className="pf-crumb-sep" />
                <span className="is-current">프로그램 개설 관리</span>
              </nav>
            </div>
            <div className="pf-topbar-actions">
              <button type="button" className="pf-btn pf-btn-ghost" onClick={() => navigate('/programs')}>취소</button>
              <button type="button" className="pf-btn pf-btn-primary" disabled={!canSave} onClick={handleSave}>{saved ? '저장됨' : '저장'}</button>
            </div>
          </div>
        )}

        <div className="pf-grid">
          {/* ── 기본 정보 ── */}
          <section className="pf-card">
            <div className="pf-card-head">
              <h2><span className="pf-head-icon"><LuClipboardList /></span> 기본 정보</h2>
              <span className="pf-req-note"><span className="pf-req">*</span> 필수 입력 항목</span>
            </div>

            <div className="pf-fields">
              {/* 상단 고정 — 목록 최상단 우선 노출 */}
              <div className="pf-field">
                <span className="pf-label">상단 고정</span>
                <label className="pf-check">
                  <input type="checkbox" checked={pinned} onChange={e => setPinned(e.target.checked)} />
                  프로그램 목록 상단에 고정 노출
                </label>
                <span className="pf-help">체크 시 등록일과 무관하게 목록 최상단에 우선 노출됩니다.</span>
              </div>

              {/* 프로그램 분류 */}
              <div className="pf-field">
                <span className="pf-label">프로그램 분류 <span className="pf-req">*</span></span>
                <div className="pf-cols-2">
                  <div className="pf-field" style={{ gap: 6 }}>
                    <span className="pf-sub">대분류</span>
                    <select className="pf-select" value={majorCat} onChange={e => setMajorCat(e.target.value)}>
                      {majorChoice && !majorOptions.some(c => c.code === majorChoice) && <option value={majorChoice}>{codeLabel('PROGRAM_CATEGORY', majorChoice)} (기존 분류)</option>}
                      {majorOptions.map(c => <option key={c.code} value={c.code}>{c.label}</option>)}
                    </select>
                  </div>
                  <div className="pf-field" style={{ gap: 6 }}>
                    <span className="pf-sub">중분류</span>
                    <select className="pf-select" value={minorCat} onChange={e => setMinorCat(e.target.value)}>
                      {minorChoice && !middleOptions.some(c => c.code === minorChoice) && <option value={minorChoice}>{codeLabel('PROGRAM_MIDDLE_CATEGORY', minorChoice)} (기존 분류)</option>}
                      {middleOptions.map(c => <option key={c.code} value={c.code}>{c.label}</option>)}
                    </select>
                  </div>
                </div>
                <span className="pf-help">프로그램 성격에 맞는 분류를 선택해주세요.</span>
              </div>

              {/* CARE 7+ 분류 — 진단 6유형(T1~T6) 중복 선택 */}
              <div className="pf-field">
                <span className="pf-label">CARE 7+ 분류</span>
                <div className="pf-inline">
                  {STUDENT_TYPES.map(t => (
                    <label key={t.code} className="pf-check">
                      <input
                        type="checkbox"
                        checked={careTypes.includes(t.code)}
                        onChange={() => toggleCareType(t.code)}
                      />
                      {typeLabel(t.code)}
                    </label>
                  ))}
                </div>
                <span className="pf-help">이 프로그램을 권장할 진단 유형을 선택해주세요. 중복 선택할 수 있습니다.</span>
              </div>

              {/* 로드맵 편입 — 선택한 유형 학생의 IAP 실행 축에 칸을 만든다 */}
              <div className="pf-field">
                <span className="pf-label">로드맵 편입</span>
                <div className="pf-inline">
                  {ROADMAP_ENTRIES.map(e => (
                    <label key={e} className="pf-radio">
                      <input
                        type="radio"
                        name="roadmapEntry"
                        checked={roadmapEntry === e}
                        disabled={careTypes.length === 0}
                        onChange={() => setRoadmapEntry(e)}
                      />
                      {ROADMAP_ENTRY_LABEL[e]}
                    </label>
                  ))}
                </div>
                <span className="pf-help">
                  {careTypes.length === 0
                    ? 'CARE 7+ 분류에서 대상 유형을 먼저 선택해주세요.'
                    : ROADMAP_ENTRY_DESC[roadmapEntry]}
                </span>
                {roadmapEntry !== 'NONE' && careTypes.length > 0 && (
                  <span className="pf-help">
                    {careTypes.map(t => typeLabel(t)).join(' · ')} 학생의 <b>IAP 실행</b> 축에 이 프로그램 칸이 추가됩니다.
                    칸은 학생이 <b>수료</b>하면 자동으로 완료 처리됩니다.
                  </span>
                )}
              </div>

              {/* 프로그램명 */}
              <div className="pf-field">
                <span className="pf-label">프로그램명 <span className="pf-req">*</span></span>
                <div className="pf-inputwrap">
                  <input className="pf-input has-counter" maxLength={100} value={title} onChange={e => setTitle(e.target.value)} placeholder="프로그램명을 입력해주세요." />
                  <span className="pf-counter">{title.length} / 100</span>
                </div>
              </div>

              {/* 회계년도 */}
              <div className="pf-field">
                <span className="pf-label">회계년도 <span className="pf-req">*</span></span>
                <select className="pf-select" style={{ maxWidth: 280 }} value={fiscalYear} onChange={e => setFiscalYear(e.target.value)}>
                  {FISCAL_YEARS.map(y => <option key={y} value={y}>{y}</option>)}
                </select>
                <span className="pf-help">프로그램 예산 및 정산이 이루어지는 회계연도를 선택해주세요.</span>
              </div>

              {/* 프로그램 내용 — 학생 공고의 「프로그램 내용」 칸에 그대로 나간다 */}
              <div className="pf-field">
                <span className="pf-label">프로그램 내용 <span className="pf-req">*</span></span>
                <div className="pf-textarea-wrap">
                  <textarea className="pf-textarea" maxLength={1000} value={purpose} onChange={e => setPurpose(e.target.value)} placeholder="프로그램의 목적과 진행 내용을 입력해주세요." />
                  <span className="pf-counter">{purpose.length} / 1000</span>
                </div>
              </div>

              {/* 공고 일시 */}
              <div className="pf-field">
                <span className="pf-label">공고 일시 <span className="pf-req">*</span></span>
                <div className="pf-datetime" style={{ maxWidth: 360 }}>
                  <input className="pf-input" type="date" value={noticeDate} onChange={e => setNoticeDate(e.target.value)} />
                  <input className="pf-input" type="time" value={noticeTime} onChange={e => setNoticeTime(e.target.value)} />
                </div>
              </div>

              {/* 접수 기간 */}
              <div className="pf-field">
                <span className="pf-label">접수 기간 <span className="pf-req">*</span></span>
                <div className="pf-range">
                  <div className="pf-datetime">
                    <input className="pf-input" type="date" value={applyStartDate} onChange={e => setApplyStartDate(e.target.value)} />
                    <input className="pf-input" type="time" value={applyStartTime} onChange={e => setApplyStartTime(e.target.value)} />
                  </div>
                  <span className="pf-range-sep">~</span>
                  <div className="pf-datetime">
                    <input className="pf-input" type="date" value={applyEndDate} onChange={e => setApplyEndDate(e.target.value)} />
                    <input className="pf-input" type="time" value={applyEndTime} onChange={e => setApplyEndTime(e.target.value)} />
                  </div>
                </div>
              </div>

              {/* 운영 기간 */}
              <div className="pf-field">
                <span className="pf-label">운영 기간 <span className="pf-req">*</span></span>
                <div className="pf-range">
                  <div className="pf-datetime">
                    <input className="pf-input" type="date" value={runStartDate} onChange={e => setRunStartDate(e.target.value)} />
                    <input className="pf-input" type="time" value={runStartTime} onChange={e => setRunStartTime(e.target.value)} />
                  </div>
                  <span className="pf-range-sep">~</span>
                  <div className="pf-datetime">
                    <input className="pf-input" type="date" value={runEndDate} onChange={e => setRunEndDate(e.target.value)} />
                    <input className="pf-input" type="time" value={runEndTime} onChange={e => setRunEndTime(e.target.value)} />
                  </div>
                </div>
              </div>

              {/* 실시 장소 */}
              <div className="pf-field">
                <span className="pf-label">실시 장소 <span className="pf-req">*</span></span>
                <div className="pf-inputwrap">
                  <input className="pf-input has-counter" maxLength={100} value={place} onChange={e => setPlace(e.target.value)} placeholder="실시 장소를 입력해주세요." />
                  <span className="pf-counter">{place.length} / 100</span>
                </div>
              </div>

              {/* 참가 대상 */}
              <div className="pf-field">
                <span className="pf-label">참가 대상 <span className="pf-req">*</span></span>
                <div className="pf-field-inline">
                  <span className="pf-sub">구분</span>
                  <div className="pf-inline">
                    {targetOptions.map(k => (
                      <label key={k.code} className="pf-check">
                        <input type="checkbox" checked={targets.includes(k.code)} onChange={e => setTargets(prev => e.target.checked ? [...prev, k.code] : prev.filter(code => code !== k.code))} />
                        {k.label}
                      </label>
                    ))}
                  </div>
                </div>
                <div className="pf-field-inline">
                  <span className="pf-sub">학년</span>
                  <div className="pf-inline">
                    {gradeOptions.map(g => (
                      <label key={g.code} className="pf-check">
                        <input type="checkbox" checked={grades.includes(g.code)} onChange={e => setGrades(prev => e.target.checked ? [...prev, g.code] : prev.filter(code => code !== g.code))} />
                        {g.label}
                      </label>
                    ))}
                  </div>
                </div>
                <span className="pf-help">참가대상 구분과 학년을 각각 선택해 주세요.</span>
              </div>

              {/* 담당자 */}
              <div className="pf-field">
                <span className="pf-label">담당자 <span className="pf-req">*</span></span>
                <div className="pf-inline pf-manager-picker">
                  <select aria-label="추가할 담당자" className="pf-select" value={managerChoice} onChange={e => setManagerChoice(e.target.value)}>
                    <option value="">담당자를 선택해주세요.</option>
                    {STAFF_USERS.filter(staff => !managerIds.includes(staff.id)).map(staff => (
                      <option key={staff.id} value={staff.id}>{staff.name} ({staff.roleLabel} · {staff.dept})</option>
                    ))}
                  </select>
                  <button type="button" className="pf-btn-outline" disabled={!managerChoice || managerIds.length >= 50} onClick={() => {
                    setManagerIds(ids => ids.includes(managerChoice) ? ids : [...ids, managerChoice])
                    setManagerChoice('')
                  }}>담당자 추가</button>
                </div>
                {managerIds.length > 0 && (
                  <table className="pf-manager-table" aria-label="지정된 담당자">
                    <thead><tr><th scope="col">이름</th><th scope="col">소속</th><th scope="col">담당자 연락처</th><th scope="col">삭제</th></tr></thead>
                    <tbody>
                      {managerIds.map(managerId => {
                        const staff = STAFF_USERS.find(person => person.id === managerId)
                        const saved = existing?.managers?.find(m => m.id === managerId)
                        const name = staff?.name ?? saved?.name ?? managerId
                        return <tr key={managerId}>
                          <td>{name}</td>
                          <td>{staff?.dept || saved?.dept || '-'}</td>
                          <td>
                            <input className="pf-input" type="tel" maxLength={30} aria-label={`${name} 연락처`} placeholder="예: 055-213-0000"
                              value={managerPhones[managerId] ?? ''} onChange={e => setManagerPhones(prev => ({ ...prev, [managerId]: e.target.value }))} />
                          </td>
                          <td>
                            <button type="button" className="pf-manager-remove" aria-label={`${name} 담당자 제거`} onClick={() => setManagerIds(ids => ids.filter(value => value !== managerId))}><LuMinus /></button>
                          </td>
                        </tr>
                      })}
                    </tbody>
                  </table>
                )}
                {existing?.manager && !existing.managerIds?.length && !managerIds.length && <span className="pf-help">기존 담당자: {existing.manager}. 목록에서 담당자를 지정해 주세요.</span>}
                <span className="pf-help">학생이 신청하면 지정된 담당자 모두에게 알림이 전달됩니다.</span>
              </div>

              {/* 인원·선발방식·수료·인증서 — 열 정렬 그리드 (참여 인증서를 선발 인원과 같은 열에) */}
              <div className="pf-fieldgrid">
                {/* 1행 1열: 신청 제한 인원 */}
                <div className="pf-field">
                  <span className="pf-label">신청 제한 인원 <span className="pf-req">*</span></span>
                  <div className="pf-suffix-wrap">
                    <input className="pf-input" type="number" min={0} value={limitCount} onChange={e => setLimitCount(e.target.value)} />
                    <span className="pf-suffix">명</span>
                  </div>
                  <span className="pf-help">0 또는 비워두면 제한 없음</span>
                </div>

                {/* 1행 2열: 선발 인원 */}
                <div className="pf-field">
                  <span className="pf-label">선발 인원 <span className="pf-req">*</span></span>
                  <div className="pf-suffix-wrap">
                    <input className="pf-input" type="number" min={0} value={selectCount} onChange={e => setSelectCount(e.target.value)} />
                    <span className="pf-suffix">명</span>
                  </div>
                </div>

                <div className="pf-field">
                  <span className="pf-label">총회차 <span className="pf-req">*</span></span>
                  <div className="pf-suffix-wrap">
                    <input className="pf-input" type="number" value={sessions} readOnly aria-describedby="pf-sessions-help" />
                    <span className="pf-suffix">회</span>
                  </div>
                  <span className="pf-help" id="pf-sessions-help">아래 차수 정보의 차수 수입니다.</span>
                </div>

                {/* 1행 3열: 선발 방식 */}
                <div className="pf-field">
                  <span className="pf-label">선발 방식 <span className="pf-req">*</span></span>
                  <div className="pf-radio-row">
                    <label className="pf-radio"><input type="radio" name="selectMethod" checked={selectMethod === 'FIRST_COME'} onChange={() => setSelectMethod('FIRST_COME')} /> 선착순 선발</label>
                    <label className="pf-radio"><input type="radio" name="selectMethod" checked={selectMethod === 'REVIEW'} onChange={() => setSelectMethod('REVIEW')} /> 심사 후 선발</label>
                  </div>
                </div>

                {/* 2행 1열: 수료 시간 */}
                <div className="pf-field">
                  <span className="pf-label">수료 시간 <span className="pf-req">*</span></span>
                  <div className="pf-suffix-wrap">
                    <input className="pf-input" type="number" min={0} value={completeHours} onChange={e => setCompleteHours(e.target.value)} />
                    <span className="pf-suffix">시간</span>
                  </div>
                  <span className="pf-help">프로그램 수료 시 인정되는 시간입니다.</span>
                </div>

                {/* 2행 2열: 참여 인증서 (선발 인원과 같은 열) */}
                <div className="pf-field">
                  <span className="pf-label">참여 인증서 <span className="pf-req">*</span></span>
                  <div className="pf-radio-row">
                    <label className="pf-radio"><input type="radio" name="certificate" checked={certificate === '발급'} onChange={() => setCertificate('발급')} /> 발급</label>
                    <label className="pf-radio"><input type="radio" name="certificate" checked={certificate === '미발급'} onChange={() => setCertificate('미발급')} /> 미발급</label>
                  </div>
                </div>
              </div>

              {/* 차수 정보 — 운영기간 동안 같은 프로그램을 여러 번 연다. 1차는 위의 기본 칸이다. */}
              <div className="pf-field">
                <div className="pf-round-head">
                  <span className="pf-label">차수 정보</span>
                  <button type="button" className="pf-btn-outline" disabled={rounds.length >= 998} onClick={() => openRound()}><LuPlus /> 차수 추가</button>
                </div>
                <div className="pf-round-scroll">
                  <table className="pf-round-table" aria-label="비교과 프로그램 차수 정보">
                    <thead><tr>
                      <th scope="col">차수</th><th scope="col">신청시작일</th><th scope="col">신청종료일</th>
                      <th scope="col">행사시작일</th><th scope="col">행사종료일</th><th scope="col">실시장소</th>
                      <th scope="col">모집</th><th scope="col">선발</th><th scope="col">선착순</th>
                      <th scope="col">등록자</th><th scope="col">등록일</th><th scope="col">수정</th><th scope="col">삭제</th>
                    </tr></thead>
                    <tbody>
                      <tr>
                        <td>1</td>
                        <td>{roundDate(applyStartDate, applyStartTime)}</td><td>{roundDate(applyEndDate, applyEndTime)}</td>
                        <td>{roundDate(runStartDate, runStartTime)}</td><td>{roundDate(runEndDate, runEndTime)}</td>
                        <td>{place.trim() || '—'}</td><td>{limitCount || '—'}</td><td>{selectCount || '—'}</td>
                        <td>{selectMethod === 'FIRST_COME' ? 'Y' : 'N'}</td>
                        <td>—</td>
                        <td>{existing ? existing.createdAt.slice(0, 10).replaceAll('-', '.') : '저장 전'}</td>
                        <td className="pf-round-muted" title="1차는 위의 접수·운영기간, 장소, 인원 칸에서 고칩니다.">기본 정보</td>
                        <td className="pf-round-locked" title="1차는 삭제할 수 없습니다.">불가</td>
                      </tr>
                      {rounds.map(r => (
                        <tr key={r.round}>
                          <td>{r.round}</td>
                          <td>{roundDate(r.startDate, r.startTime)}</td><td>{roundDate(r.endDate, r.endTime)}</td>
                          <td>{roundDate(r.runStartDate, r.runStartTime)}</td><td>{roundDate(r.runEndDate, r.runEndTime)}</td>
                          <td>{r.location || '—'}</td><td>{r.capacity}</td><td>{r.selectionCapacity ?? r.capacity}</td>
                          <td>{r.selectionMethod === 'FIRST_COME' ? 'Y' : 'N'}</td>
                          <td>{r.createdBy ?? getActiveUser()?.name ?? '—'}</td>
                          <td>{r.createdAt ? r.createdAt.slice(0, 10).replaceAll('-', '.') : '저장 전'}</td>
                          <td><button type="button" className="pf-btn pf-btn-primary pf-btn-sm" onClick={() => openRound(r)}>수정</button></td>
                          <td>{r.applyCount
                            ? <span className="pf-round-locked" title="신청자가 있는 차수는 삭제할 수 없습니다.">불가</span>
                            : <button type="button" className="pf-manager-remove" aria-label={`${r.round}차 삭제`} onClick={() => setRounds(prev => prev.filter(x => x.round !== r.round))}><LuX /></button>}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <span className="pf-help">차수마다 접수·운영기간과 인원을 따로 둡니다. 학생은 차수 하나를 골라 신청하고, 변경 내용은 저장할 때 반영됩니다.</span>
              </div>

              {/* 첨부 파일 */}
              <div className="pf-field">
                <span className="pf-label">첨부 파일</span>
                <div className="pf-dropzone" onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); void addAttachments(Array.from(e.dataTransfer.files)) }}>
                  <span className="pf-dropzone-title"><LuUpload /> 파일 선택 또는 드래그하여 업로드</span>
                  <span className="pf-dropzone-hint">문서·이미지·ZIP 파일 지원 (파일당 최대 10MB, 20개)</span>
                  <input ref={attachmentInput} aria-label="공고 첨부파일" type="file" multiple accept={DOCUMENT_ACCEPT} className="pf-dropzone-input" disabled={uploading} onChange={e => { void addAttachments(Array.from(e.target.files ?? [])); e.target.value = '' }} />
                </div>
                <div><button type="button" className="pf-btn-outline" disabled={uploading} onClick={() => attachmentInput.current?.click()}><LuPlus /> {uploading ? '업로드 중…' : '파일 추가'}</button></div>
                {attachments.map(file => <div key={file.id} className="pf-attachment"><span>{file.name} ({Math.ceil(file.size / 1024)}KB)</span><button type="button" className="pf-btn-danger-soft" onClick={() => setAttachments(prev => prev.filter(f => f.id !== file.id))} aria-label={`${file.name} 제거`}><LuX /></button></div>)}
              </div>

              {/* 신청 시 추가 정보 */}
              <div className="pf-field">
                <span className="pf-label">신청 시 추가 정보</span>
                <div><button type="button" className="pf-btn-outline" onClick={() => { setExtraDraft(structuredClone(extras)); setExtraOpen(true) }}>추가 설정 ({extras.length})</button></div>
                <span className="pf-help">신청서 작성 시 추가로 수집할 정보를 설정합니다.</span>
              </div>

              {/* 만족도 조사 */}
              <div className="pf-field">
                <span className="pf-label">만족도 조사 <span className="pf-req">*</span></span>
                {surveyLockError && <div role="alert" className="pf-help">{surveyLockError} <button type="button" className="pf-btn-outline" onClick={() => setLockRevision(v => v + 1)}>다시 시도</button></div>}
                {editing && !surveyLocks && !surveyLockError && <span className="pf-help" role="status">설문 응답 여부를 확인하고 있습니다.</span>}
                <ProgramSurveySelect kind="SATISFACTION" value={satisfaction ? satisfactionFormId : null} disabled={editing && (!surveyLocks || surveyLocks.satisfaction)}
                  onChange={value => { setSatisfaction(value !== null); setSatisfactionFormId(value) }} />
                {surveyLocks?.satisfaction && <span className="pf-help">만족도 응답이 등록되어 설문 버전이 고정되었습니다.</span>}

                {satisfaction && (
                  <div className="pf-survey-body">
                    <span className="pf-survey-group-head">
                      <b>프로그램 만족도 설문{satisfactionForm ? ` v${satisfactionForm.version}` : ''}</b>
                      <small>{satisfactionSummary.areas}개 영역 · 5점 척도 {satisfactionSummary.scale}문항 · 서술형 {satisfactionSummary.text}문항</small>
                    </span>
                  </div>
                )}

                <span className="pf-help">
                  실시하면 수료한 학생에게 만족도 조사가 열립니다. 문항은 시스템관리 › 코드관리(설문 · 조사 영역/문항)에서 관리합니다.
                </span>
              </div>

              {/* 역량향상률 조사 */}
              <div className="pf-field">
                <span className="pf-label">역량향상률 조사 <span className="pf-req">*</span></span>
                <ProgramSurveySelect kind="COMPETENCY" value={competency ? competencyFormId : null} selectedAreas={competencyAreas} disabled={editing && (!surveyLocks || surveyLocks.competency)}
                  onChange={value => {
                    setCompetency(value !== null); setCompetencyFormId(value)
                    const allowed = competencySurveyGroups(value).flatMap(g => g.areas.map(a => a.key))
                    setCompetencyAreas(prev => prev.filter(key => allowed.includes(key)))
                  }} />
                {surveyLocks?.competency && <span className="pf-help">역량 조사 응답이 등록되어 설문 버전과 조사 영역이 고정되었습니다.</span>}

                {competency && (
                  <div className="pf-survey-body">
                    <span className="pf-sub">
                      중분류
                      {competencyForm && ` · 역량향상률 설문지 v${competencyForm.version}`}
                    </span>
                    {surveyGroups.map(g => (
                      <div className="pf-survey-group" key={g.code}>
                        <span className="pf-survey-group-head">
                          <b>{g.label}</b>
                          <small>{g.areas.length}개 영역 · 총 {g.itemCount}개 항목</small>
                        </span>
                        <div className="pf-inline">
                          {g.areas.map(a => (
                            <label key={a.key} className="pf-check">
                              <input
                                type="checkbox"
                                checked={competencyAreas.includes(a.key)}
                                disabled={editing && (!surveyLocks || surveyLocks.competency)}
                                onChange={() => toggleArea(a.key)}
                              />
                              {a.label} <small>({a.itemCount})</small>
                            </label>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                <span className="pf-help">
                  설문조사 할 영역만 중복 체크합니다. 체크에 따라 해당 영역 질문지만 활성화되고 조사됩니다.
                  {competencyForm && !competencyForm.isCurrent
                    && ' 선택한 설문 버전은 최신 게시본과 영역이 다를 수 있습니다.'}
                </span>
              </div>

              {/* 통계값 반영 유무 */}
              <div className="pf-field">
                <span className="pf-label">통계값 반영 유무 <span className="pf-req">*</span></span>
                <div className="pf-radio-row">
                  <label className="pf-radio">
                    <input type="radio" name="includeInStats" checked={includeInStats} onChange={() => setIncludeInStats(true)} /> 포함
                  </label>
                  <label className="pf-radio">
                    <input type="radio" name="includeInStats" checked={!includeInStats} onChange={() => setIncludeInStats(false)} /> 미포함
                  </label>
                </div>
                <span className="pf-help">
                  미포함을 선택하면 이 프로그램은 통계 요청의 참가/수료 인원에 포함되지 않습니다.
                </span>
              </div>

              {/* 썸네일 이미지 — 고르면 800px 로 줄여 담고, 학생 공고 배너에 쓰인다. */}
              <div className="pf-field">
                <span className="pf-label">썸네일 이미지</span>
                <div className="pf-attach-row">
                  <label className="pf-dropzone">
                    <span className="pf-dropzone-title"><LuUpload /> 파일 선택 또는 드래그하여 업로드</span>
                    <span className="pf-dropzone-hint">JPG, PNG 파일 지원 (권장 사이즈 800x450px, 최대 5MB)</span>
                    <input
                      type="file"
                      accept={IMAGE_ACCEPT}
                      className="pf-dropzone-input"
                      onChange={async e => {
                        const file = e.target.files?.[0]
                        e.target.value = ''
                        if (!file) return
                        try {
                          setThumb(await toThumbDataUrl(file))
                          setThumbError('')
                        } catch (err) {
                          setThumbError(err instanceof Error ? err.message : '이미지를 등록하지 못했습니다.')
                        }
                      }}
                    />
                  </label>
                  <div className={`pf-thumb-preview${thumb ? ' has-img' : ''}`}>
                    {thumb ? <><img className="pf-thumb-bg" src={thumb} alt="" aria-hidden="true" /><img className="pf-thumb-img" src={thumb} alt="썸네일 미리보기" /></> : <><LuImage /> 미리보기</>}
                  </div>
                </div>
                {thumb && (
                  <button type="button" className="pf-thumb-clear" onClick={() => setThumb('')}>
                    썸네일 제거
                  </button>
                )}
                {thumbError && <p className="pf-thumb-error">{thumbError}</p>}
              </div>

              {/* 상세 내용 */}
              <div className="pf-field">
                <span className="pf-label">상세 내용 <span className="pf-req">*</span></span>
                <RichEditor value={detail} onChange={setDetail} height={320} placeholder="프로그램의 상세 내용을 입력해주세요." />
              </div>
            </div>

            <div className="pf-form-actions">
              <button type="button" className="pf-btn pf-btn-ghost" onClick={() => navigate(editing ? '/programs/manage' : '/programs')}>취소</button>
              <button type="button" className="pf-btn pf-btn-primary" disabled={!canSave} onClick={handleSave}>{saved ? '저장됨' : '저장'}</button>
            </div>
          </section>

          {/* ── 썸네일 미리보기 ── */}
          <aside className="pf-aside">
            <section className="pf-card">
              <div className="pf-card-head" style={{ marginBottom: 18 }}>
                <h2 style={{ fontSize: 16 }}>썸네일 미리보기 <LuCircleHelp style={{ width: 15, height: 15, color: 'var(--pf-muted)' }} /></h2>
              </div>
              <div className="pf-preview-img">{thumb ? <img src={thumb} alt="프로그램 썸네일 미리보기" /> : <LuImage />}</div>
              <div className="pf-preview-title">{title.trim() || '프로그램명이 표시됩니다'}</div>
              <div className="pf-badges">
                <span className="pf-badge">{codeLabel('PROGRAM_CATEGORY', majorCat)}</span>
                <span className="pf-badge is-alt">{codeLabel('PROGRAM_MIDDLE_CATEGORY', minorCat)}</span>
              </div>
              <div className="pf-preview-meta">
                <div className="pf-meta-row"><LuCalendar /><span className="pf-meta-label">공고일시</span><span className="pf-meta-value">{fmtDate(noticeDate, noticeTime) || '—'}</span></div>
                <div className="pf-meta-row"><LuCalendarClock /><span className="pf-meta-label">접수기간</span><span className="pf-meta-value">{fmtDate(applyStartDate, applyStartTime)} ~ {fmtDate(applyEndDate, applyEndTime)}</span></div>
                <div className="pf-meta-row"><LuCalendarRange /><span className="pf-meta-label">운영기간</span><span className="pf-meta-value">{fmtDate(runStartDate, runStartTime)} ~ {fmtDate(runEndDate, runEndTime)}</span></div>
                <div className="pf-meta-row"><LuMapPin /><span className="pf-meta-label">장소</span><span className={`pf-meta-value${place.trim() ? '' : ' is-empty'}`}>{place.trim() || '장소가 표시됩니다'}</span></div>
                <div className="pf-meta-row"><LuUsers /><span className="pf-meta-label">대상</span><span className={`pf-meta-value${targetSummary ? '' : ' is-empty'}`}>{targetSummary || '대상 미선택'}</span></div>
                <div className="pf-meta-row"><LuSmile /><span className="pf-meta-label">인원</span><span className="pf-meta-value">{capacityLabel}</span></div>
                <div className="pf-meta-row"><LuClock /><span className="pf-meta-label">수료시간</span><span className="pf-meta-value">{completeHours || 0}시간</span></div>
                <div className="pf-meta-row"><LuUserRound /><span className="pf-meta-label">담당자</span><span className={`pf-meta-value${managerName ? '' : ' is-empty'}`}>{managerName || '미지정'}</span></div>
              </div>
            </section>
            <p className="pf-preview-foot">* 미리보기는 실제 화면과 다를 수 있습니다.</p>
          </aside>
        </div>
      </div>

      {/* ── 신청 시 추가 정보 설정 modal ── */}
      {extraOpen && (
        <AdminModal title="신청 시 추가 정보 설정" size="lg" onClose={() => setExtraOpen(false)}>
          <div className="pf-modal">
            <p className="pf-modal-desc">신청서 작성 시 추가로 수집할 정보를 설정합니다.</p>
            <div className="pf-modal-add">
              <button type="button" className="pf-btn pf-btn-primary pf-btn-sm" onClick={addExtra}><LuPlus /> 항목 추가</button>
            </div>
            <div className="pf-extra-list">
              {extraDraft.map(item => (
                <div key={item.id} className="pf-extra-row">
                  <span className="pf-extra-handle" aria-hidden="true"><LuGripVertical /></span>
                  <div className="pf-extra-col">
                    <span>유형 선택</span>
                    <select aria-label="질문 유형" className="pf-select" value={item.type} onChange={e => changeExtraType(item, e.target.value as ExtraItem['type'])}>
                      {Object.entries(QUESTION_TYPES).map(([key, label]) => <option key={key} value={key} disabled={taken(key, item)}>{label}</option>)}
                    </select>
                    <label><input type="checkbox" checked={item.required} onChange={e => patchExtra(item.id, { required: e.target.checked })} /> 필수 응답</label>
                  </div>
                  <div className="pf-extra-col">
                    <span>질문 내용</span>
                    <input className="pf-input" value={item.question} disabled={!!FIXED_TITLE[item.type]} onChange={e => patchExtra(item.id, { question: e.target.value })} placeholder="질문 내용을 입력해주세요." />
                    {['SINGLE', 'MULTIPLE'].includes(item.type) && <div className="pf-extra-options">
                      <span>답변 항목</span>
                      {item.options.map((option, index) => <div key={index} className="pf-extra-option">
                        <input className="pf-input" aria-label={`답변 항목 ${index + 1}`} value={option} maxLength={100} placeholder={`${index + 1}번 답변 항목`} onChange={e => patchOption(item, index, e.target.value)} />
                        <button type="button" className="pf-extra-option-btn" aria-label="항목 추가" title="항목 추가" onClick={() => patchExtra(item.id, { options: [...item.options.slice(0, index + 1), '', ...item.options.slice(index + 1)] })}><LuPlus /></button>
                        <button type="button" className="pf-extra-option-btn" aria-label="항목 삭제" title="항목 삭제" disabled={item.options.length <= 1} onClick={() => patchExtra(item.id, { options: item.options.filter((_, i) => i !== index) })}><LuMinus /></button>
                      </div>)}
                    </div>}
                    {item.type === 'FILE' && <label>최대 파일 개수 <input type="number" min={1} max={5} value={item.maxFiles} onChange={e => patchExtra(item.id, { maxFiles: Number(e.target.value) })} /><span className="pf-help">문서·이미지·ZIP, 파일당 10MB 이하</span></label>}
                  </div>
                  <button type="button" className="pf-btn-danger-soft pf-extra-del" onClick={() => removeExtra(item.id)}>삭제</button>
                  {item.type === 'CONSENT' && <div className="pf-extra-consent">
                    <ProgramConsentForm />
                  </div>}
                  {item.type === 'THIRD_PARTY' && <div className="pf-extra-consent">
                    <ProgramThirdPartyConsent org={item.content} onOrgChange={org => patchExtra(item.id, { content: org })} />
                  </div>}
                </div>
              ))}
            </div>
            <div className="pf-modal-foot">
              <button type="button" className="pf-btn pf-btn-ghost" onClick={() => setExtraOpen(false)}>취소</button>
              <button type="button" className="pf-btn pf-btn-primary" disabled={!extraValid} onClick={() => { setExtras(extraDraft); setExtraOpen(false) }}>설정 적용</button>
            </div>
          </div>
        </AdminModal>
      )}

      {/* ── 차수 추가·수정 modal ── */}
      {roundDraft && (
        <AdminModal title={roundOrigin === null ? '비교과 프로그램 차수 추가' : `${roundOrigin}차 수정`} size="lg" onClose={() => setRoundDraft(null)}>
          <div className="pf-modal">
            <dl className="pf-round-form">
              <dt>차수선택</dt>
              <dd>
                <select aria-label="차수" className="pf-select pf-round-narrow" value={roundDraft.round} onChange={e => patchRound({ round: Number(e.target.value) })}>
                  {roundNumbers.map(n => <option key={n} value={n}>{n}차</option>)}
                </select>
              </dd>
              <dt>접수기간</dt>
              <dd className="pf-range">
                <div className="pf-datetime">
                  <input aria-label="접수 시작일" className="pf-input" type="date" value={roundDraft.startDate} onChange={e => patchRound({ startDate: e.target.value })} />
                  <input aria-label="접수 시작 시각" className="pf-input" type="time" value={roundDraft.startTime?.slice(0, 5) ?? ''} onChange={e => patchRound({ startTime: e.target.value })} />
                </div>
                <span className="pf-range-sep">~</span>
                <div className="pf-datetime">
                  <input aria-label="접수 종료일" className="pf-input" type="date" value={roundDraft.endDate} onChange={e => patchRound({ endDate: e.target.value })} />
                  <input aria-label="접수 종료 시각" className="pf-input" type="time" value={roundDraft.endTime?.slice(0, 5) ?? ''} onChange={e => patchRound({ endTime: e.target.value })} />
                </div>
              </dd>
              <dt>운영기간</dt>
              <dd className="pf-range">
                <div className="pf-datetime">
                  <input aria-label="운영 시작일" className="pf-input" type="date" value={roundDraft.runStartDate ?? ''} onChange={e => patchRound({ runStartDate: e.target.value })} />
                  <input aria-label="운영 시작 시각" className="pf-input" type="time" value={roundDraft.runStartTime?.slice(0, 5) ?? ''} onChange={e => patchRound({ runStartTime: e.target.value })} />
                </div>
                <span className="pf-range-sep">~</span>
                <div className="pf-datetime">
                  <input aria-label="운영 종료일" className="pf-input" type="date" value={roundDraft.runEndDate ?? ''} onChange={e => patchRound({ runEndDate: e.target.value })} />
                  <input aria-label="운영 종료 시각" className="pf-input" type="time" value={roundDraft.runEndTime?.slice(0, 5) ?? ''} onChange={e => patchRound({ runEndTime: e.target.value })} />
                </div>
              </dd>
              <dt>실시장소</dt>
              <dd><input aria-label="실시장소" className="pf-input" maxLength={100} value={roundDraft.location} onChange={e => patchRound({ location: e.target.value })} /></dd>
              <dt>신청제한인원</dt>
              <dd>
                <div className="pf-suffix-wrap pf-round-narrow">
                  <input aria-label="신청제한인원" className="pf-input" type="number" min={0} value={Number.isNaN(roundDraft.capacity) ? '' : roundDraft.capacity} onChange={e => patchRound({ capacity: e.target.value === '' ? NaN : Number(e.target.value) })} />
                  <span className="pf-suffix">명</span>
                </div>
              </dd>
              <dt>선발인원</dt>
              <dd className="pf-inline">
                <div className="pf-suffix-wrap pf-round-narrow">
                  <input aria-label="선발인원" className="pf-input" type="number" min={0} value={roundDraft.selectionCapacity == null || Number.isNaN(roundDraft.selectionCapacity) ? '' : roundDraft.selectionCapacity} onChange={e => patchRound({ selectionCapacity: e.target.value === '' ? NaN : Number(e.target.value) })} />
                  <span className="pf-suffix">명</span>
                </div>
                <label className="pf-check">
                  <input type="checkbox" checked={roundDraft.selectionMethod === 'FIRST_COME'} onChange={e => patchRound({ selectionMethod: e.target.checked ? 'FIRST_COME' : 'REVIEW' })} />
                  선착순선발
                </label>
              </dd>
            </dl>
            {roundError && <p className="pf-thumb-error" role="alert">{roundError}</p>}
            <div className="pf-modal-foot">
              <button type="button" className="pf-btn pf-btn-primary" onClick={saveRound}>{roundOrigin === null ? '차수추가' : '수정'}</button>
              <button type="button" className="pf-btn pf-btn-ghost" onClick={() => setRoundDraft(null)}>닫기</button>
            </div>
          </div>
        </AdminModal>
      )}
    </div>
  )
}
