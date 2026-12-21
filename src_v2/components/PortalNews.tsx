import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../shared/api'
import { getMainBanners } from '../data/popups'
import './PortalNews.css'

type News = { items: { id: string; title: string; body: string }[]; totalCount: number }
type Kind = 'board' | 'promotion'

function Posts({ kind }: { kind: Kind }) {
  const [page, setPage] = useState(1)
  const [data, setData] = useState<News>()
  const [error, setError] = useState('')
  const [retry, refresh] = useState(0)
  useEffect(() => {
    let current = true
    setError('')
    setData(undefined)
    api<News>('/portal-posts/' + kind + '?page=' + page)
      .then(result => { if (current) setData(result) })
      .catch(e => { if (current) setError(e.message) })
    return () => { current = false }
  }, [kind, page, retry])
  if (error) return <p role="alert">{error} <button onClick={() => refresh(n => n + 1)}>다시 조회</button></p>
  if (!data) return <p role="status">불러오는 중…</p>
  if (!data.items.length) return <p>현재 게시된 글이 없습니다.</p>
  return <div>
    {data.items.map(post => <details key={post.id}><summary>{post.title}</summary><p>{post.body}</p></details>)}
    {data.totalCount > 20 && <div>
      <button disabled={page === 1} onClick={() => setPage(page - 1)}>이전</button>
      {page} / {Math.ceil(data.totalCount / 20)}
      <button disabled={page * 20 >= data.totalCount} onClick={() => setPage(page + 1)}>다음</button>
    </div>}
  </div>
}

export default function PortalNews() {
  const [kind, open] = useState<Kind>()
  const banners = getMainBanners()
  return <section className="span-12 student-portal-news" aria-label="학교 소식">
    {banners.map(b => <Link to={b.href} key={b.id}><img loading="lazy" alt={b.alt} src={b.image} /></Link>)}
    <div className="news-tabs">
      <strong>학교 소식</strong>
      <button aria-expanded={kind === 'board'} onClick={() => open(kind === 'board' ? undefined : 'board')}>게시판</button>
      <button aria-expanded={kind === 'promotion'} onClick={() => open(kind === 'promotion' ? undefined : 'promotion')}>홍보게시판</button>
    </div>
    {kind && <Posts key={kind} kind={kind} />}
  </section>
}
