import { streamAi } from '../../shared/chatbotApi'

/** 상담 진행 화면의 AI 추천질문 — 서버가 학생 자료로 만들고 저장하지 않는다. */
export interface CounselQuestion {
  question: string
  /** 상담사용 설명 — 왜 이 질문인지 */
  why: string
}

// 상담 건마다 한 번만 만든다. 같은 화면을 다시 열거나 동시에 불러도 요청 하나를 나눠 쓰고, 실패하면 비워 다시 시도한다.
const cache = new Map<string, Promise<CounselQuestion[]>>()

export function loadCounselQuestions(requestId: string): Promise<CounselQuestion[]> {
  let pending = cache.get(requestId)
  if (!pending) {
    pending = streamAi('/ai/counsel-questions', { requestId }, new AbortController().signal, () => undefined)
      .then(reply => (reply as unknown as { questions: CounselQuestion[] }).questions)
    cache.set(requestId, pending)
    pending.catch(() => cache.delete(requestId))
  }
  return pending
}
