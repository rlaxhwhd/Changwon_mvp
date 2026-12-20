import { useEffect, useState } from 'react'

/** 사이트 내부 파일 API(/api/v1/…)는 사용자 인증 헤더가 필요한데 <img>는 헤더를 붙이지 못한다.
 *  그래서 blob으로 읽어 객체 URL을 넘긴다. data:·외부 주소는 그대로 돌려준다.
 *  url 이 null 이면 아직 읽는 중이거나 src 가 없다. */
export function useProtectedImage(src: string | null | undefined) {
  const [loaded, setLoaded] = useState<{ src: string; url: string } | null>(null)
  const [failed, setFailed] = useState<string | null>(null)
  const protectedFile = !!src && src.startsWith('/api/v1/')
  useEffect(() => {
    if (!src || !protectedFile) return
    const controller = new AbortController()
    let objectUrl: string | undefined
    const admin = location.pathname.startsWith('/admin')
    const identity = localStorage.getItem(admin ? 'dc_active_staff' : 'dc_active_student')
    const headers = new Headers({ 'X-DC-Portal': admin ? 'admin' : 'student' })
    if (identity) headers.set('X-DC-Identity', identity)
    void fetch(src, { headers, signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error('이미지를 불러오지 못했습니다.')
      const blob = await response.blob()
      if (controller.signal.aborted) return
      objectUrl = URL.createObjectURL(blob)
      setLoaded({ src, url: objectUrl })
    }).catch(() => { if (!controller.signal.aborted) setFailed(src) })
    return () => { controller.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl) }
  }, [src, protectedFile])
  const url = !src ? null : protectedFile ? loaded?.src === src ? loaded.url : null : src
  return { url, failed: !!src && failed === src, markFailed: () => { if (src) setFailed(src) } }
}
