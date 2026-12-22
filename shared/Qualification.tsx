import { useEffect, useRef, useState, type ReactNode } from 'react'
import { apiResponse } from './api'
import './qualification.css'

export type Kind = 'CERTIFICATE' | 'LANGUAGE'
export const statuses = { PENDING: '심사 중', APPROVED: '인증 완료', REJECTED: '반려', REVOKED: '승인 취소' }
export type Status = keyof typeof statuses
export interface Catalog {
  id?: string; kind: Kind; label: string; issuer: string; tier: string | null; grades: string[]
  months: number | null; active: boolean; version: number; source_type?: string
}
export interface Proof {
  id: string; kind: Kind; label: string; issuer: string; serial: string; score: string; acquired: string
  expires: string | null; status: Status; reason: string; qualification_id: string | null
  canonical: string | null; tier: string | null; submitted: string; name: string; student_no: string; major_label: string
}
export type Listing = { catalog: Catalog[]; rows: Proof[] }
export const endpoint = '/qualifications'
export function Badge({ row }: {row: Proof}) {
  const expired = row.status === 'APPROVED' && row.expires && row.expires < new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Seoul'})
  return <span className={'qa-badge '+(expired?'REVOKED':row.status)}>{expired?'기간 만료':statuses[row.status]}</span>
}

export function Modal({ title, close, children, wide=false }: {title:string;close:()=>void;children:ReactNode;wide?:boolean}) {
  const ref=useRef<HTMLDialogElement>(null)
  useEffect(()=>{
    const el=ref.current!
    el.showModal()
    return ()=>el.close()
  },[])
  return <dialog ref={ref} className={'qa qa-modal'+(wide?' qa-wide':'')} onCancel={e=>{e.preventDefault();close()}}>
    <header><h2>{title}</h2><button type="button" aria-label="닫기" onClick={close}>✕</button></header>
    {children}
  </dialog>
}

export function Preview({ id, admin=false }: {id:string;admin?:boolean}) {
  const [file,setFile]=useState<{url:string;pdf:boolean}>()
  const [error,setError]=useState('')
  useEffect(()=>{
    let url=''
    let current=true
    apiResponse(endpoint+(admin?'/admin':'')+'/'+id+'/proof').then(r=>r.blob()).then(b=>{
      if(current){url=URL.createObjectURL(b);setFile({url,pdf:b.type==='application/pdf'})}
    }).catch(e=>{if(current)setError(e.message)})
    return ()=>{current=false;if(url)URL.revokeObjectURL(url)}
  },[id,admin])
  return <section className="qa-preview">{file ? <>
    {file.pdf?<iframe title="증빙 PDF" src={file.url}/>:<img alt="제출한 증빙" src={file.url}/>}
    <a href={file.url} target="_blank" rel="noreferrer">원본 크게 보기 ↗</a>
  </>:error||'증빙을 불러오는 중입니다.'}</section>
}
