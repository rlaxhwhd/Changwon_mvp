import { useEffect, useState, type FormEvent } from 'react'
import { api, apiResponse } from '../../shared/api'
import { Badge, endpoint, Modal, Preview, type Listing, type Proof, type Kind } from '../../shared/Qualification'

export default function QualificationRecords({ initialLabel='', triggerLabel='증빙 등록', onSaved }: {initialLabel?:string;triggerLabel?:string;onSaved?:()=>void}) {
 const [data,setData]=useState<Listing>({catalog:[],rows:[]})
 const [open,setOpen]=useState(false),[preview,setPreview]=useState<Proof>()
 const [error,setError]=useState(''),[loading,setLoading]=useState(true),[busy,setBusy]=useState(false)
 const [kind,setKind]=useState<Kind>('CERTIFICATE'),[label,setLabel]=useState(initialLabel)
 const [retry,setRetry]=useState<Proof>()
 const load=()=>{setLoading(true);api<Listing>(endpoint).then(setData).catch(e=>setError(e.message)).finally(()=>setLoading(false))}
 useEffect(load,[])
 const show=(r?:Proof)=>{setRetry(r);setKind(r?.kind??'CERTIFICATE');setLabel(r?.label??initialLabel);setError('');setOpen(true)}
 const submit=async(e:FormEvent<HTMLFormElement>)=>{
   e.preventDefault();const form=e.currentTarget;const f=new FormData(form)
   const file=f.get('file') as File
   if(!file.size||file.size>5*1024*1024){setError('5 MB 이하의 증빙파일을 선택하세요.');return}
   setBusy(true);setError('')
   try{
     await apiResponse(endpoint,{method:'POST',headers:{'Content-Type':'application/octet-stream','X-Qualification':encodeURIComponent(JSON.stringify({
       kind,label,issuer:f.get('issuer')||'',serial:f.get('serial')||'',score:f.get('score')||'',acquired:f.get('acquired'),expires:f.get('expires')||null
     }))},body:file})
     setOpen(false);load();onSaved?.()
   }catch(e){setError((e as Error).message)}finally{setBusy(false)}
 }
 return <section className="qa">
   <div className="qa-header"><p>증빙 승인 후 로드맵과 퀘스트에 반영됩니다.</p><button className="qa-primary" onClick={()=>show()}>{triggerLabel}</button></div>
   {!open&&error&&<p role="alert" className="qa-error">{error} <button onClick={load}>다시 조회</button></p>}
   {loading?<p>인증 내역을 불러오는 중입니다.</p>:!data.rows.length?<p className="qa-empty">신청한 인증이 없습니다. 취득한 자격과 성적을 증빙해주세요.</p>:data.rows.map(r=><div className="qa-record" key={r.id}>
    <div><strong>{r.canonical||r.label}</strong> <Badge row={r}/><small>{r.tier&&r.tier+' · '}{r.score&&r.score+' · '}{r.acquired}{r.expires&&' · 만료 '+r.expires}</small>{r.reason&&<small>심사 사유 · {r.reason}</small>}</div>
    <div className="qa-actions"><button onClick={()=>setPreview(r)}>증빙 보기</button>{['REJECTED','REVOKED'].includes(r.status)&&<button onClick={()=>show(r)}>재신청</button>}</div>
   </div>)}
   {open&&<Modal title={retry?'증빙 다시 제출':'자격·어학 인증 신청'} close={()=>{if(!busy)setOpen(false)}}>
    <form onSubmit={submit}><div className="qa-grid">
     <label>구분<select value={kind} onChange={e=>{setKind(e.target.value as Kind);setLabel('')}}><option value="CERTIFICATE">자격증</option><option value="LANGUAGE">어학성적</option></select></label>
     <label>자격·시험명<input list="qualification-names" required maxLength={200} value={label} onChange={e=>setLabel(e.target.value)} autoFocus/><datalist id="qualification-names">{data.catalog.filter(c=>c.kind===kind).map(c=><option key={c.id} value={c.label}>{c.tier||'어학시험'}</option>)}</datalist><small>목록에 없으면 정확한 명칭을 입력하세요.</small></label>
     <label>발급기관<input name="issuer" maxLength={150} required={kind==='CERTIFICATE'} defaultValue={retry?.issuer}/></label>
     <label>취득일·응시일<input type="date" name="acquired" required defaultValue={retry?.acquired} max={new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Seoul'})}/></label>
     {kind==='CERTIFICATE'?<label className="qa-span">자격번호 · 선택<input name="serial" maxLength={100} defaultValue={retry?.serial}/></label>:<>
     <label>점수·등급<input name="score" required maxLength={32} placeholder="예 850, IH, N2" defaultValue={retry?.score}/></label>
     <label>유효기간 만료일 · 선택<input type="date" name="expires" defaultValue={retry?.expires||''}/></label></>}
     <label className="qa-span">증빙파일<input name="file" type="file" accept=".pdf,.jpg,.jpeg,.png" required/><small>PDF, JPG, PNG · 최대 5 MB. 이름·자격명·취득일을 확인할 수 있는 파일을 제출하세요.</small></label>
    </div>{error&&<p className="qa-error" role="alert">{error}</p>}
    <div className="qa-actions" style={{marginTop:22}}><button type="button" disabled={busy} onClick={()=>setOpen(false)}>취소</button><button className="qa-primary" disabled={busy}>{busy?'제출 중…':'인증 신청'}</button></div>
    </form></Modal>}
   {preview&&<Modal title={preview.label} close={()=>setPreview(undefined)}><Preview id={preview.id}/></Modal>}
 </section>
}

