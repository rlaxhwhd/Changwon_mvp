import { api, queryString } from './api'
import { streamAi, type ChatReply } from './chatbotApi'

/** onDelta 는 생성 중인 코멘트 초안 조각을 받는다(null = 초안 버림) — 저장된 코멘트를 쓰면 호출되지 않는다. */
export async function ensureDiagnosisComment(studentId: string, testId: string, attemptNo: number,
  progress: (message: string) => void, onDelta?: (text: string | null) => void) {
  const body = { studentId, kind: 'diagnosis', testId, attemptNo }
  const stored = await api<{ comment: ChatReply | null }>(`/ai/comments?${queryString(body)}`)
  if (stored.comment && !stored.comment.stale) return stored.comment
  return streamAi('/ai/comments', body, new AbortController().signal, progress, onDelta)
}
