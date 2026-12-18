import { useEffect, useState } from 'react'
import AdminModal from './AdminModal'
import { useAdminArea } from '../data/adminMode'
import { useAsyncAction } from '../../shared/useAsyncAction'
import {
  ackSourceSyncAlerts, FAILURE_LABEL, kst, loadSourceSyncAlerts, PLAN_LABEL, SOURCE_LABEL, staleLabel,
  type SourceSyncAlerts,
} from '../data/sourceSync'

/** 원천 자동 복제 실패·정체 팝업 — 시스템 관리자(admin)일 때만 진입 시 1회 조회한다(다른 역할은 요청 0).
 *  「확인」= 보이는 알림 전부 확인(전역, 다시 뜨지 않음). 닫기(X)는 확인이 아니다 — 다음 진입에 다시 뜬다. */
export default function SourceSyncAlert() {
  // 겸직자(상담사 + 시스템관리자)는 관리자 페이지에 있을 때만 띄운다(2026-12-18).
  const isAdmin = useAdminArea()
  const [alerts, setAlerts] = useState<SourceSyncAlerts | null>(null)
  const [open, setOpen] = useState(true)
  const { run, saving, error } = useAsyncAction()

  useEffect(() => {
    if (!isAdmin) return
    const controller = new AbortController()
    // 알림 조회 실패는 관리 화면 사용을 막지 않는다(다음 진입에 다시 조회).
    loadSourceSyncAlerts(controller.signal).then(setAlerts).catch(() => undefined)
    return () => controller.abort()
  }, [isAdmin])

  if (!isAdmin || !open || !alerts || alerts.items.length === 0) return null
  const failedShown = alerts.items.filter(item => item.kind === 'FAILED').length
  const confirm = () => run(async () => {
    await ackSourceSyncAlerts(alerts.items.map(item => item.alertKey))
    setOpen(false)
  })

  return (
    <AdminModal title="원천 데이터 자동 복제 알림" size="md" onClose={() => setOpen(false)}>
      <p>학사·이뤄드림 원천 복제에 확인이 필요한 항목이 있습니다. 실패한 실행은 반영되지 않았고 직전 사본이 그대로 쓰이고 있습니다.</p>
      <ul>
        {alerts.items.map(item => (
          <li key={item.alertKey}>
            <strong>{SOURCE_LABEL[item.source]} · {PLAN_LABEL[item.plan]}</strong>{' '}
            {item.kind === 'FAILED'
              ? <>{kst(item.startedAt)} — {item.failureCode ? FAILURE_LABEL[item.failureCode] : '실패'}{item.resolved && ' (이후 복구됨)'}</>
              : <>{staleLabel(item)} (마지막 실행: {kst(item.lastRunAt)})</>}
          </li>
        ))}
      </ul>
      {alerts.totalFailed > failedShown && <p className="admin-form-hint">외 실패 {alerts.totalFailed - failedShown}건</p>}
      {error && <p className="admin-form-hint admin-form-hint-warn" role="alert">{error}</p>}
      <div className="admin-form-actions">
        <button type="button" className="admin-btn admin-btn-primary" disabled={saving} onClick={confirm}>확인</button>
      </div>
    </AdminModal>
  )
}
