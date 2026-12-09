import { useCallback, useEffect, useRef, useState } from 'react'

/* 화면이 서버 목록·상세를 읽는 공통 훅과 오류 문구. 컴포넌트 파일(ui.tsx)과 분리해 두었다(fast refresh 규칙). */

export function errorText(error: unknown, fallback = '요청에 실패했습니다.') {
  return error instanceof Error ? error.message : fallback
}

/** 서버 목록·상세 로더. deps 가 바뀌면 다시 읽는다. 오류는 문구로 돌려준다(빈 화면으로 두지 않는다). */
export function useRemote<T>(load: () => Promise<T>, deps: unknown[]) {
  const [state, setState] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: true })
  const [tick, setTick] = useState(0)
  const loadRef = useRef(load)
  useEffect(() => { loadRef.current = load })
  useEffect(() => {
    let live = true
    loadRef.current()
      .then(data => { if (live) setState({ data, loading: false }) })
      .catch((error: unknown) => { if (live) setState({ error: errorText(error), loading: false }) })
    return () => { live = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick])
  const reload = useCallback(() => setTick(value => value + 1), [])
  return { ...state, reload }
}
