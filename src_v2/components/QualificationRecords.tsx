import { useEffect, useImperativeHandle, useRef, useState, type FormEvent, type Ref } from 'react'
import { api, apiResponse } from '../../shared/api'
import { Badge, endpoint, Modal, Preview, type Listing, type Proof, type Kind } from '../../shared/Qualification'
import { validateUpload } from '../../shared/uploadPolicy'

const PROOF_ACCEPT = '.pdf,.jpg,.jpeg,.png'
const PROOF_MAX = 5 * 1024 * 1024
const sizeLabel = (bytes: number) => `${Math.max(1, Math.round(bytes / 1024)).toLocaleString()} KB`

/** 신청 창은 카드 머리의 「기록 등록」 한 곳에서만 연다(2026-12-23) — 이 컴포넌트는 버튼을 따로 두지 않는다. */
export interface QualificationRecordsHandle { open: () => void }

export default function QualificationRecords({ initialLabel='', onSaved, ref }: {initialLabel?:string;onSaved?:()=>void;ref?:Ref<QualificationRecordsHandle>}) {
 const [data,setData]=useState<Listing>({catalog:[],rows:[]})
 const [open,setOpen]=useState(false),[preview,setPreview]=useState<Proof>()
 const [error,setError]=useState(''),[loading,setLoading]=useState(true),[busy,setBusy]=useState(false)
 const [kind,setKind]=useState<Kind>('CERTIFICATE'),[label,setLabel]=useState(initialLabel)
 const [retry,setRetry]=useState<Proof>()
 const [file,setFile]=useState<File|null>(null)
 const fileRef=useRef<HTMLInputElement>(null)
 const [listOpen,setListOpen]=useState(false),[hasExpiry,setHasExpiry]=useState(false)
 const typed=label.replace(/\s/g,'').toLowerCase()
 const names=!listOpen?[]:data.catalog.filter(c=>c.kind===kind&&c.label.replace(/\s/g,'').toLowerCase().includes(typed)&&c.label!==label)
 const load=()=>{setLoading(true);api<Listing>(endpoint).then(setData).catch(e=>setError(e.message)).finally(()=>setLoading(false))}
 useEffect(load,[])
 const show=(r?:Proof)=>{setRetry(r);setKind(r?.kind??'CERTIFICATE');setLabel(r?.label??initialLabel);setHasExpiry(!!r?.expires);setFile(null);setError('');setOpen(true)}
 useImperativeHandle(ref,()=>({open:()=>show()}))
 // 형식·크기는 고르는 순간 알려 준다. 실제 바이트·이름·MIME 대조는 서버가 다시 한다(qualifications.check_declared).
 const pick=(picked?:File)=>{
   if(!picked)return
   try{validateUpload(picked,PROOF_ACCEPT);if(picked.size>PROOF_MAX)throw new Error('증빙파일은 5 MB 이하만 올릴 수 있습니다.')}
   catch(e){setError(`${picked.name}: ${(e as Error).message}`);return}
   setError('');setFile(picked)
 }
 const submit=async(e:FormEvent<HTMLFormElement>)=>{
   e.preventDefault();const f=new FormData(e.currentTarget)
   if(!file){setError('증빙파일을 선택하세요.');return}
   setBusy(true);setError('')
   try{
     await apiResponse(endpoint,{method:'POST',headers:{'Content-Type':file.type||'application/octet-stream','X-Qualification':encodeURIComponent(JSON.stringify({
       kind,label,issuer:f.get('issuer')||'',serial:f.get('serial')||'',score:f.get('score')||'',acquired:f.get('acquired'),expires:f.get('expires')||null,name:file.name
     }))},body:file})
     setOpen(false);setFile(null);load();onSaved?.()
   }catch(e){setError((e as Error).message)}finally{setBusy(false)}
 }
 return <section className="qa">
   <div className="qa-header"><p>증빙 승인 후 로드맵과 퀘스트에 반영됩니다.</p></div>
   {!open&&error&&<p role="alert" className="qa-error">{error} <button onClick={load}>다시 조회</button></p>}
   {loading?<p>인증 내역을 불러오는 중입니다.</p>:data.rows.map(r=><div className="qa-record" key={r.id}>
    <div><strong>{r.canonical||r.label}</strong> <Badge row={r}/><small>{r.tier&&r.tier+' · '}{r.score&&r.score+' · '}{r.acquired}{r.expires&&' · 만료 '+r.expires}</small>{r.reason&&<small>심사 사유 · {r.reason}</small>}</div>
    <div className="qa-actions"><button onClick={()=>setPreview(r)}>증빙 보기</button>{['REJECTED','REVOKED'].includes(r.status)&&<button onClick={()=>show(r)}>재신청</button>}</div>
   </div>)}
   {open&&<Modal title={retry?'증빙 다시 제출':'자격·어학 인증 신청'} close={()=>{if(!busy)setOpen(false)}}>
    <form onSubmit={submit}><div className="qa-grid">
     <label>구분<select value={kind} onChange={e=>{setKind(e.target.value as Kind);setLabel('')}}><option value="CERTIFICATE">자격증</option><option value="LANGUAGE">어학성적</option></select></label>
     {/* 브라우저 datalist 는 입력칸 오른쪽으로 펼쳐져서(2026-12-23) 입력칸 바로 아래로 여는 목록을 직접 그린다. */}
     <label>자격·시험명<div className="qa-combo">
      <input role="combobox" aria-autocomplete="list" aria-expanded={names.length>0} aria-controls="qualification-names" autoComplete="off" required maxLength={200} value={label}
       onChange={e=>{setLabel(e.target.value);setListOpen(true)}} onClick={()=>setListOpen(true)} onBlur={()=>setListOpen(false)}
       onKeyDown={e=>{if(e.key==='ArrowDown')setListOpen(true);else if(e.key==='Escape'&&names.length){e.preventDefault();setListOpen(false)}}} autoFocus/>
      {names.length>0&&<ul id="qualification-names" role="listbox" className="qa-combo-list">{names.map(c=><li key={c.id} role="option" aria-selected={c.label===label}
        onMouseDown={e=>{e.preventDefault();setLabel(c.label);setListOpen(false)}}><span>{c.label}</span><small>{c.tier||'어학시험'}</small></li>)}</ul>}
     </div><small>목록에 없으면 정확한 명칭을 입력하세요.</small></label>
     <label>발급기관<input name="issuer" maxLength={150} required={kind==='CERTIFICATE'} defaultValue={retry?.issuer}/></label>
     <label>취득일·응시일<input type="date" name="acquired" required defaultValue={retry?.acquired} max={new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Seoul'})}/></label>
     {kind==='CERTIFICATE'?<label className="qa-span">자격번호 · 선택<input name="serial" maxLength={100} defaultValue={retry?.serial}/></label>:<>
     <label>점수·등급<input name="score" required maxLength={32} placeholder="예 850, IH, N2" defaultValue={retry?.score}/></label>
     {/* 만료일이 없는 시험도 있어 「있음」을 체크했을 때만 날짜 칸을 연다(2026-12-23). 체크 해제면 expires 는 보내지 않는다(null). */}
     {/* 날짜 칸은 점수·등급 옆(같은 행), 체크박스는 그 아래 한 줄 — 증빙파일 앞. 한 칸으로 쌓이는 모바일은 CSS order 로 체크박스 → 날짜 순. */}
     {hasExpiry&&<label className="qa-expires">유효기간 만료일<input type="date" name="expires" required defaultValue={retry?.expires||''}/></label>}
     <label className="qa-span qa-check"><input type="checkbox" checked={hasExpiry} onChange={e=>setHasExpiry(e.target.checked)}/>유효기간 만료일 있음</label></>}
     {/* 첨부파일 업로드 칸 — 채용 지원 「추가 서류」와 같은 모양(+ 파일선택 → 목록 한 줄·빼기). */}
     <section className="qa-span qa-file" aria-label="증빙파일">
      <div className="qa-file-head">
       <span><strong>증빙파일</strong><small>PDF · JPG · PNG, 최대 5 MB · 이름·자격명·취득일이 보이는 파일</small></span>
       <button type="button" className="qa-file-pick" disabled={busy} onClick={()=>fileRef.current?.click()}><i className="fa-solid fa-plus" aria-hidden="true"/> 파일선택</button>
      </div>
      <input ref={fileRef} type="file" hidden accept={PROOF_ACCEPT} onChange={e=>{pick(e.target.files?.[0]);e.target.value=''}}/>
      {file?<ul className="qa-file-list"><li>
        <span className="qa-file-name" title={file.name}>{file.name} ({sizeLabel(file.size)})</span>
        <small>{busy?'업로드 중…':'업로드 준비'}</small>
        <button type="button" className="qa-file-remove" disabled={busy} aria-label={`${file.name} 빼기`} onClick={()=>setFile(null)}><i className="fa-solid fa-xmark" aria-hidden="true"/></button>
       </li></ul>:<p className="qa-file-empty">선택한 증빙파일이 없습니다.</p>}
     </section>
    </div>{error&&<p className="qa-error" role="alert">{error}</p>}
    <div className="qa-actions" style={{marginTop:22}}><button type="button" disabled={busy} onClick={()=>setOpen(false)}>취소</button><button className="qa-primary" disabled={busy||!file}>{busy?'제출 중…':'인증 신청'}</button></div>
    </form></Modal>}
   {preview&&<Modal title={preview.label} close={()=>setPreview(undefined)}><Preview id={preview.id}/></Modal>}
 </section>
}
