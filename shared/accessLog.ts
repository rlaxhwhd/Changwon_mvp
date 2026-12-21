// 접속·업무접근 기록(2026-12-18, 현행 시스템관리 「사용자 접속이력」·「업무접근 현황」 계승, 213).
// 기록은 감사용 배경 요청이다 — 실패해도 화면을 막지 않는다. 중복 판정(30분·60초)은 서버가 한다.
import { api } from './api'

/** 브라우저 탭에서 그 사람이 처음 부팅할 때 한 번 남긴다. 실패하면 다음 부팅 때 다시 시도한다. */
export function recordAccess(portal: 'admin' | 'student', identity: string) {
  const key = `dc_access_logged:${portal}:${identity}`
  try {
    if (sessionStorage.getItem(key)) return
    sessionStorage.setItem(key, '1')
  } catch { /* 저장소를 못 쓰면 서버 중복 판정에 맡긴다 */ }
  void api('/access-log', { method: 'POST', body: JSON.stringify({ portal, referrer: document.referrer.slice(0, 2000) }) })
    .catch(() => { try { sessionStorage.removeItem(key) } catch { /* ignore */ } })
}

/** 교직원이 화면을 열 때마다. 쿼리스트링은 보내지 않는다.
 * 학생 상세(페이지·모달·상담 진행)의 조회 대상은 서버가 상세 API 에서 남긴다(2026-12-21) — 여기서 또 보내면 열람횟수가 두 번 센다.
 * 학생 상세를 거치지 않는 로드맵 편집(/roadmap/:studentId, 현행 「진로설계 상세」)만 여기서 대상을 붙인다. */
export function recordWorkAccess(path: string) {
  const match = /^\/roadmap\/([^/]+)/.exec(path)
  const targetUid = match && !['create', 'requests', 'progress'].includes(match[1]) ? decodeURIComponent(match[1]) : undefined
  void api('/work-access', { method: 'POST', body: JSON.stringify({ path, ...(targetUid ? { targetUid } : {}) }) }).catch(() => {})
}
