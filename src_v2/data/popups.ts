// ─────────────────────────────────────────────────────────────────────────
// 학생 팝업 — 정본은 서버 dc.main_popup(GET /popups). 부팅 때 적재하고
// 화면은 getMainPopups() 동기 셀렉터만 구독한다. 이미지는 정적 파일 또는 게시 중인 업로드 경로다.
// 팝업과 배너는 각각 /admin/system/popups, /admin/system/banners에서 관리한다.
// ─────────────────────────────────────────────────────────────────────────
import { api } from '../../shared/api'

export interface MainPopup extends Partial<import('../../shared/PopupStage').Position> {
  id: string
  /** public/ 기준 절대 경로 */
  image: string
  /** 이미지 대체 텍스트 — 팝업 내용을 그대로 읽어 준다 */
  alt: string
  /** 슬라이드를 눌렀을 때 갈 곳 (v2 라우터 경로) */
  href: string
}

let banners: MainPopup[] = []
export function getMainBanners() { return banners }

let popups: MainPopup[] = []

/** 부팅 적재 — 서버가 노출 기간·활성 여부를 걸러 순서대로 준다. */
export async function loadMainPopups(): Promise<void> {
  const data = await api<{ items: MainPopup[]; banners?: MainPopup[] }>('/popups?placement=true')
  popups = data.items
  banners = data.banners ?? []
}

/** 노출할 팝업 목록. 뒤에 오는 항목이 위에 표시된다. */
export function getMainPopups(): MainPopup[] {
  return popups
}

const key = 'dreamcatch-popup-dismissed-date'
function today() { return new Date(Date.now() + 9 * 3600000).toISOString().slice(0, 10) }
function dismissalKey(id?: string) {
  return id === undefined ? key : key + ':' + id
}
export function dismissed(id?: string) {
  try { return localStorage.getItem(dismissalKey(id)) === today() } catch { return false }
}
export function dismissPopupToday(id?: string) {
  try { localStorage.setItem(dismissalKey(id), today()) } catch { /* storage unavailable */ }
}
