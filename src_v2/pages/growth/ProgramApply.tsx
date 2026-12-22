import { studentDisplayName } from '../../../shared/studentDisplayName'
import { useMetadata } from '../../../shared/useMetadata'
import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { loadProgramRecommendations, type RecommendedProgram } from '../../data/programRecommendations'
import { getActiveStudent } from '../../data/students'
import { getWishlist, toggleWish as toggleWishStore } from '../../data/wishlist'
import { useStore } from '../../../shared/useRoadmapStore'
import { GROWTH_EVENT } from '../../../shared/growthStore'
import { getPrograms } from '../../../src_admin/data/programs'
import ProgramBrowser from './ProgramBrowser'
import './ProgramApply.css'
import './ProgramReco.css'
import { usePageHead } from '../../components/PageCrumb'

const RECO_UNLOCK_KEY = 'dc_program_reco_unlocked'
const RECO_UNLOCK_MS = 24 * 60 * 60 * 1000

function isUnlockRemembered(key: string): boolean {
  try {
    const at = Number(localStorage.getItem(key))
    if (at && Date.now() - at < RECO_UNLOCK_MS) return true
    localStorage.removeItem(key)
  } catch { /* 저장소를 못 쓰면 매번 잠금으로 시작한다 */ }
  return false
}

function rememberUnlock(key: string) {
  try { localStorage.setItem(key, String(Date.now())) } catch { /* 위와 같다 */ }
}

export default function ProgramApply() {
  useMetadata()
  usePageHead('비교과 프로그램 신청')
  const navigate = useNavigate()
  const profile = getActiveStudent()
  const programs = useMemo(() => getPrograms(), [])
  // 찜은 서버가 정본이다(dc.program_wishlist) — 저장 뒤 스토어가 다시 읽어 발행한다.
  const wishRevision = useStore(GROWTH_EVENT)
  const wishlist = useMemo(() => new Set(getWishlist()), [wishRevision])
  const [showWishOnly, setShowWishOnly] = useState(false)

  // ── AI 맞춤 추천 잠금 상태 (locked → loading → unlocked) ───────
  // 한 번 열면 학번별로 24시간 「열었다」만 기억한다(2026-12-22). 목록은 저장하지 않고 들어올 때마다 새로 조회한다
  // — 마감·진단유형 변경이 바로 반영되고, 공용 PC에서 다른 학생에게 넘어가지 않는다.
  const unlockKey = `${RECO_UNLOCK_KEY}:${profile.id}`
  const [remembered] = useState(() => isUnlockRemembered(unlockKey))
  const [recoState, setRecoState] = useState<'locked' | 'loading' | 'unlocked'>(remembered ? 'unlocked' : 'locked')
  const [recommendations, setRecommendations] = useState<RecommendedProgram[] | null>(null)
  const [recoError, setRecoError] = useState('')
  const handleUnlock = async () => {
    if (recoState === 'loading') return
    setRecoState('loading')
    setRecoError('')
    try {
      setRecommendations(await loadProgramRecommendations())
      setRecoState('unlocked')
      rememberUnlock(unlockKey)
    } catch (error) {
      setRecoError(error instanceof Error ? error.message : '추천 프로그램을 불러오지 못했습니다.')
      setRecoState('locked')
    }
  }
  // 기억된 학생은 잠금·로딩 연출 없이 바로 조회한다.
  useEffect(() => {
    if (!remembered) return
    let alive = true
    loadProgramRecommendations()
      .then(items => { if (alive) setRecommendations(items) })
      .catch(error => {
        if (!alive) return
        setRecoError(error instanceof Error ? error.message : '추천 프로그램을 불러오지 못했습니다.')
        setRecoState('locked')
      })
    return () => { alive = false }
  }, [remembered])

  const toggleWish = (id: string) => { void toggleWishStore(id) }

  return (
    <div className="pa-shell">
      <div className="pa-wrap">
        {/* AI 맞춤 추천 — 잠금 → 로딩 → 잠금해제 3단계 */}
        <section className="pr-reco" aria-label="AI 맞춤 추천">
          <div className="pr-reco-head">
            <span className="pr-reco-badge">
              <i className="fa-solid fa-wand-magic-sparkles" /> AI 맞춤 추천
            </span>
            <h2>{studentDisplayName(profile.name, profile.id)}님께 추천</h2>
            <p>
              내 학년과 CARE 7+ 진단유형에 맞는 비교과 프로그램을 신청 마감일이 가까운 순서로 보여드립니다.
            </p>
          </div>

          {recoState === 'loading' ? (
            <div className="pr-reco-loading" role="status" aria-live="polite">
              <div className="pr-reco-spinner">
                <i className="fa-solid fa-wand-magic-sparkles" />
                <span className="pr-reco-spinner-ring" />
              </div>
              <p className="pr-reco-loading-title">{studentDisplayName(profile.name, profile.id)}님에게 맞는 프로그램을 찾고 있어요</p>
              <p className="pr-reco-loading-sub">
                학년과 CARE 7+ 진단유형에 맞는 프로그램을 조회 중입니다…
              </p>
              <div className="pr-reco-loading-bar">
                <div className="pr-reco-loading-fill" />
              </div>
            </div>
          ) : (
            <div className={`pr-reco-stage${recoState === 'locked' ? ' pr-reco-stage--locked' : ''}`}>
              <div className="pr-reco-cols">
                <div className="pr-reco-col">
                  <h3><i className="fa-solid fa-graduation-cap" />비교과 프로그램</h3>
                  {recoState === 'unlocked' && recommendations === null ? (
                    <p role="status">추천 프로그램을 불러오는 중입니다…</p>
                  ) : recoState === 'unlocked' && recommendations?.length === 0 ? (
                    <p role="status">현재 추천 가능한 프로그램이 없습니다</p>
                  ) : (
                    <ul>
                      {(recommendations ?? []).map(item => (
                        <li key={item.id}>
                          <div className="pr-reco-item-top">
                            <strong><Link to={`/program/${item.id}`}>{item.title}</Link></strong>
                            <span className="pr-reco-tag">{item.endDate ? `마감 ${item.endDate}` : '마감일 미정'}</span>
                          </div>
                          <p>{item.desc}</p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>

              {recoState === 'locked' && (
                <div className="pr-reco-lock-overlay">
                  <div className="pr-reco-lock-card">
                    <span className="pr-reco-lock-icon">
                      <i className="fa-solid fa-lock" />
                    </span>
                    <h4>AI 맞춤 추천이 잠겨 있어요</h4>
                    <p>내 학년과 CARE 7+ 진단유형에 맞는 비교과 프로그램을 확인해 보세요.</p>
                    <button type="button" className="pr-reco-cta" onClick={handleUnlock}>
                      <i className="fa-solid fa-wand-magic-sparkles" />
                      나에게 맞는 비교과 프로그램 보기
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
          {recoError && <p role="alert">{recoError} 다시 시도해 주세요.</p>}
        </section>

        <ProgramBrowser
          programs={showWishOnly ? programs.filter(p => wishlist.has(p.id)) : programs}
          onSelect={id => navigate(`/program/${id}`)}
          wished={wishlist}
          onToggleWish={toggleWish}
          audienceTabs
          actions={(
            <button
              type="button"
              className={`pa-wish-toggle${showWishOnly ? ' active' : ''}`}
              onClick={() => setShowWishOnly(prev => !prev)}
              aria-pressed={showWishOnly}
            >
              <i className={showWishOnly ? 'fa-solid fa-heart' : 'fa-regular fa-heart'} />
              찜 목록 보기
              {wishlist.size > 0 && <span className="pa-wish-count">{wishlist.size}</span>}
            </button>
          )}
          empty={(
            <div className="pa-empty">
              <i className="fa-solid fa-box-open" />
              <p>
                {showWishOnly
                  ? '찜한 공고가 없습니다. 하트 버튼으로 관심 공고를 저장해보세요.'
                  : '조건에 맞는 프로그램이 없습니다.'}
              </p>
            </div>
          )}
        />
      </div>
    </div>
  )
}
