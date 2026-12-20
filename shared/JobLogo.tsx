import { useProtectedImage } from './useProtectedImage'

/** 파일 API는 사용자 인증 헤더가 필요하므로 blob으로 읽어 이미지에 전달한다. */
export default function JobLogo({ src, alt }: { src: string; alt: string }) {
  const { url, failed, markFailed } = useProtectedImage(src)
  if (failed) return <span role="img" aria-label={alt || '기업 로고'}>로고 확인 필요</span>
  return url ? <img src={url} alt={alt} onError={markFailed} /> : <span role="status">로고 로딩 중</span>
}
