import { useEffect, useState } from 'react'
import { api } from '../../shared/api'
import { Badge, Modal, Preview, statuses, endpoint, type Catalog, type Proof, type Status, type Listing } from '../../shared/Qualification'
import AdminPager from '../components/AdminPager'
import { PageTitle } from '../components/PageCrumb'
import './QualificationManagement.css'

const blank=(kind:Catalog['kind']):Catalog=>({kind,label:'',issuer:'',tier:kind==='CERTIFICATE'?'2군':null,grades:[],months:null,active:true,version:0})
function Fields({value:c,onChange}:{value:Catalog;onChange:(c:Catalog)=>void}) {
 const set=(key:keyof Catalog,value:unknown)=>onChange({...c,[key]:value})
 return <div className="qa-grid">
 <label className="qa-span">명칭<input value={c.label} required disabled={!!c.id} maxLength={200} onChange={e=>set('label',e.target.value)}/></label>
 <label className="qa-span">발급기관<input value={c.issuer} required={c.kind==='CERTIFICATE'} maxLength={150} onChange={e=>set('issuer',e.target.value)}/></label>
 {c.kind==='CERTIFICATE'?<label>분류 그룹<select value={c.tier||''} required disabled={!!c.source_type} onChange={e=>set('tier',e.target.value)}><option value="">선택</option><option>1군</option><option>2군</option></select></label>:<>
 <label className="qa-span">인정 등급 · 낮은 순서부터<input value={c.grades.join(',')} placeholder="점수형 시험은 비워두세요" onChange={e=>set('grades',e.target.value?e.target.value.split(','):[])}/></label>
 <label>유효기간 · 개월<input type="number" min={1} max={600} value={c.months??''} onChange={e=>set('months',e.target.value?Number(e.target.value):null)}/></label></>}
 <label>사용 여부<select value={c.active?'true':'false'} onChange={e=>set('active',e.target.value==='true')}><option value="true">사용</option><option value="false">중지</option></select></label>
 </div>
}
const payload=(c:Catalog)=>({id:c.id,kind:c.kind,label:c.label,issuer:c.issuer,tier:c.tier,grades:c.grades,months:c.months,active:c.active,version:c.version})
export default function QualificationManagement(){
 const [data,setData]=useState<Listing&{counts:{status:Status;n:number;today:number}[]}>({rows:[],catalog:[],counts:[]})
 const [tab,setTab]=useState('review'),[status,setStatus]=useState<Status>('PENDING'),[page,setPage]=useState(1)
 const [search,setSearch]=useState(''),[kind,setKind]=useState<Catalog['kind']>('CERTIFICATE')
 const [selected,setSelected]=useState<Proof>(),[catalog,setCatalog]=useState<Catalog>()
 const [editing,setEditing]=useState(false),[reason,setReason]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false),[loading,setLoading]=useState(true)
 const load=()=>{setLoading(true);api<typeof data>(endpoint+'/admin?status='+status+'&page='+page).then(setData).catch(e=>setError(e.message)).finally(()=>setLoading(false))}
 useEffect(load,[status,page])
 const open=(r:Proof)=>{setSelected(r);setReason('');setError('');setCatalog(data.catalog.find(c=>c.id===r.qualification_id)||{...blank(r.kind),label:r.label,issuer:r.issuer})}
 const save=async(action?:Status)=>{
  setBusy(true);setError('')
  try{
   await api(endpoint+(action?'/admin/'+selected!.id:'/admin/catalog'),{method:'POST',body:JSON.stringify(action?{action,reason,catalog:action==='APPROVED'&&catalog?payload(catalog):null}:payload(catalog!))})
   setSelected(undefined);setEditing(false);load()
  }catch(e){setError((e as Error).message)}finally{setBusy(false)}
 }
 const list=data.catalog.filter(c=>c.kind===kind&&c.label.toLowerCase().includes(search.toLowerCase()))
 return <div className="admin-page qa"><header className="admin-page-head"><div><PageTitle>자격·어학 인증 관리</PageTitle><p className="admin-page-meta">학생 증빙을 심사하고 인증 기준정보를 관리합니다.</p></div><button onClick={load} disabled={loading}>새로고침</button></header>
 <div className="qa-stats">{(['PENDING','APPROVED','REJECTED','REVOKED'] as Status[]).map(s=><div key={s}>{statuses[s]}<strong>{data.counts.find(c=>c.status===s)?.n??0}</strong></div>)}</div>
 <div className="qa-tabs" role="tablist">{[['review','인증 심사'],['CERTIFICATE','자격증 기준정보'],['LANGUAGE','어학 기준정보']].map(([t,label])=><button role="tab" aria-selected={tab===t} key={t} onClick={()=>{setTab(t);setSearch('');if(t!=='review')setKind(t as Catalog['kind'])}}>{label}</button>)}</div>
 {error&&!selected&&!editing&&<p className="qa-error" role="alert">{error}</p>}
 <section className="qa-panel">
 {tab==='review'?<>
 <div className="qa-tools"><h2>신청 내역</h2><div className="qa-tabs">{(Object.keys(statuses) as Status[]).map(s=><button key={s} aria-selected={status===s} onClick={()=>{setStatus(s);setPage(1)}}>{statuses[s]}</button>)}</div></div>
 <div className="qa-table-wrap"><table><thead><tr><th style={{width:'20%'}}>학생</th><th style={{width:'32%'}}>자격·시험</th><th>취득·응시일</th><th>상태</th><th>관리</th></tr></thead><tbody>
 {data.rows.map(r=><tr key={r.id}><td><strong>{r.name}</strong><small>{r.student_no} · {r.major_label}</small></td><td><strong>{r.canonical||r.label}</strong><small>{r.kind==='LANGUAGE'?'어학 · '+r.score:(r.tier||'분류 확인 필요')}</small></td><td className="qa-date">{r.acquired}</td><td><Badge row={r}/></td><td><button onClick={()=>open(r)}>{r.status==='PENDING'?'심사':'상세'}</button></td></tr>)}
 </tbody></table></div>{!data.rows.length&&<p className="qa-empty">{loading?'불러오는 중입니다.':'해당 상태의 신청이 없습니다.'}</p>}
 <AdminPager page={page} total={data.counts.find(c=>c.status===status)?.n??0} pageSize={25} onChange={setPage} disabled={loading}/>
 </>:<>
 <div className="qa-tools"><input aria-label="기준정보 검색" placeholder="자격·시험명 검색" value={search} onChange={e=>setSearch(e.target.value)}/><span>{list.length}개</span><button className="qa-primary" onClick={()=>{setError('');setCatalog(blank(kind));setEditing(true)}}>기준정보 등록</button></div>
 <div className="qa-table-wrap"><table><thead><tr><th style={{width:'37%'}}>명칭</th><th>발급기관·유형</th><th>{kind==='CERTIFICATE'?'분류 그룹':'인정 기준'}</th><th>사용</th><th>관리</th></tr></thead><tbody>{list.map(c=><tr key={c.id}><td><strong>{c.label}</strong></td><td>{c.issuer||c.source_type||'미지정'}</td><td>{kind==='CERTIFICATE'?c.tier:(c.grades.join(', ')||'점수형')}</td><td>{c.active?'사용':'중지'}</td><td><button onClick={()=>{setError('');setCatalog(c);setEditing(true)}}>수정</button></td></tr>)}</tbody></table></div>
 {!list.length&&<p className="qa-empty">검색 결과가 없습니다.</p>}
 </>}
 </section>
 {selected&&<Modal title="자격·어학 인증 심사" wide close={()=>{if(!busy)setSelected(undefined)}}>
 <div className="qa-review"><Preview id={selected.id} admin/><div>
 <h2>{selected.name} <Badge row={selected}/></h2><p>{selected.student_no} · {selected.major_label}</p>
 <div className="qa-panel"><strong>{selected.label}</strong><small>{selected.issuer} · {selected.acquired}</small><small>{selected.score||selected.serial}{selected.expires&&' · 만료 '+selected.expires}</small></div>
 {selected.status==='PENDING'&&catalog&&<>
 <label>기존 목록 연결<select value={catalog.id||''} onChange={e=>setCatalog(data.catalog.find(c=>c.id===e.target.value)||{...blank(selected.kind),label:selected.label,issuer:selected.issuer})}><option value="">새 기준정보 등록</option>{data.catalog.filter(c=>c.kind===selected.kind&&c.active).map(c=><option key={c.id} value={c.id}>{c.label} {c.tier}</option>)}</select></label>
 <Fields value={catalog} onChange={setCatalog}/>
 </>}
 <label>심사 사유<textarea value={reason} maxLength={500} onChange={e=>setReason(e.target.value)} placeholder={selected.reason||'반려·승인 취소 시 사유를 입력하세요'}/></label>
 {error&&<p className="qa-error" role="alert">{error}</p>}
 <div className="qa-actions" style={{marginTop:18}}>{selected.status==='PENDING'?<><button disabled={busy} onClick={()=>save('REJECTED')}>반려</button><button className="qa-primary" disabled={busy} onClick={()=>save('APPROVED')}>{busy?'처리 중…':'인증 승인'}</button></>:selected.status==='APPROVED'?<button disabled={busy} onClick={()=>save('REVOKED')}>승인 취소</button>:<p>{selected.reason}</p>}</div>
 </div></div></Modal>}
 {editing&&catalog&&<Modal title="기준정보 관리" close={()=>{if(!busy)setEditing(false)}}><form onSubmit={e=>{e.preventDefault();save()}}><Fields value={catalog} onChange={setCatalog}/>{error&&<p role="alert" className="qa-error">{error}</p>}<div className="qa-actions" style={{marginTop:20}}><button type="button" onClick={()=>setEditing(false)}>취소</button><button className="qa-primary" disabled={busy}>저장</button></div></form></Modal>}
 </div>
}

