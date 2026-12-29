import React, { useCallback, useEffect, useState } from 'react';
import { LayoutDashboard } from 'lucide-react';
import PortalShell from '../../components/layout/PortalShell';
import { apiRequest } from '../../api';
import { useI18n } from '../../i18n';

const councils = ['MBPP', 'MBSP'];
const blank = { full_name: '', email: '', password: '', government_scope: 'MBPP' };

function CouncilSelect({ value, onChange, t, optional = false, disabled = false }) {
  return <select className="cp-select" value={value} onChange={e => onChange(e.target.value)} required disabled={disabled}>
    {optional && <option value="">{t('governance.select')}</option>}
    {councils.map(c => <option key={c}>{c}</option>)}
  </select>;
}

export default function AdminPage() {
  const { t, lang, formatCategory, formatRegion, formatStatus } = useI18n();
  const ms=lang==='ms';
  const [departments,setDepartments]=useState([]);
  const [departmentEdits,setDepartmentEdits]=useState({});
  const [routingCases,setRoutingCases]=useState([]);
  const [transfers,setTransfers]=useState({});
  const [overview, setOverview] = useState(null);
  const [officers, setOfficers] = useState([]);
  const [form, setForm] = useState(blank);
  const [edits, setEdits] = useState({});
  const [assignments, setAssignments] = useState({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const refresh = useCallback(async () => {
    const [data, accounts, depts, cases] = await Promise.all([apiRequest('/api/admin/overview'), apiRequest('/api/admin/officers'),apiRequest('/api/admin/departments'),apiRequest('/api/admin/routing-cases')]);
    setDepartments(depts);setRoutingCases(cases);setDepartmentEdits({});setTransfers({});
    setOverview(data); setOfficers(accounts); setEdits({}); setAssignments({});
  }, []);
  async function run(action) {
    setBusy(true); setError(''); setMessage('');
    try { await action(); await refresh(); setMessage(t('governance.success')); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  useEffect(() => { refresh().catch(e => setError(e.message)); }, [refresh]);
  return <PortalShell navItems={[{to:'/admin',label:t('governance.statePortal'),icon:LayoutDashboard,end:true}]}
    pageTitle={t('governance.stateTitle')} portalLabel={t('governance.statePortal')}
    onRefresh={() => run(async () => {})} refreshing={busy}>
    <div className="cp-stack-md">
      <p style={{color:'var(--text-secondary)'}}>{t('governance.privacy')}</p>
      {error && <div className="cp-card" role="alert" style={{color:'var(--color-critical)'}}>{error}</div>}
      {message && <div className="cp-card" role="status">{message}</div>}
      <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(180px,1fr))',gap:14}}>
        {['MBPP','MBSP','unassigned'].map(c => {
          const statuses = overview?.by_council?.[c] || {};
          const total = Object.values(statuses).reduce((a,b) => a+b,0);
          const active = ['submitted','under_review','in_progress'].reduce((sum,s)=>sum+(statuses[s]||0),0);
          return <section key={c} className="cp-card" style={{padding:20}}>
            <h2>{c === 'unassigned' ? t('common.unassigned') : c}</h2>
            <div style={{fontSize:36,fontWeight:700,margin:'8px 0'}}>{overview ? total : '—'}</div>
            <p>{t('governance.pending')}: {active} · {t('governance.resolved')}: {statuses.resolved || 0}</p>
          </section>;
        })}
      </div>
      <section className="cp-card" style={{padding:20}}>
        <h2>{t('governance.officers')}</h2>
        <form className="cp-stack-md" style={{margin:'16px 0 22px'}} onSubmit={e => {
          e.preventDefault(); run(async () => { await apiRequest('/api/admin/officers',{method:'POST',body:form}); setForm(blank); });
        }}>
          <div className="cp-grid-2">
            {['full_name','email','password'].map((key,i) => <label key={key}>{t('governance.'+['name','email','password'][i])}
              <input className="cp-input" required type={['text','email','password'][i]} autoComplete={key==='password'?'new-password':undefined}
                minLength={key==='password'?12:2} maxLength={key==='password'?128:255}
                value={form[key]} onChange={e=>setForm({...form,[key]:e.target.value})}/></label>)}
            <label>{t('governance.council')}<CouncilSelect value={form.government_scope} onChange={v=>setForm({...form,government_scope:v})} t={t}/></label>
          </div>
          <button className="cp-btn cp-btn-primary" type="submit" disabled={busy}>{t('governance.create')}</button>
        </form>
        <div style={{overflowX:'auto'}}>
          <table className="cp-table" style={{width:'100%'}}><thead><tr>
            {['account','council','status','action'].map(k=><th key={k}>{t('governance.'+k)}</th>)}
          </tr></thead><tbody>
          {officers.map(o => {
            const row=edits[o.user_id] || {government_scope:o.government_scope || '',is_active:o.is_active};
            const change = v => setEdits(prev=>({...prev,[o.user_id]:{...row,...v}}));
            return <tr key={o.user_id}><td><strong>{o.full_name}</strong><div>{o.email}</div></td>
              <td><CouncilSelect value={row.government_scope} onChange={v=>change({government_scope:v})} optional disabled={Boolean(o.government_scope)} t={t}/></td>
              <td><select className="cp-select" value={String(row.is_active)} onChange={e=>change({is_active:e.target.value==='true'})}>
                <option value="true">{t('governance.active')}</option><option value="false">{t('governance.disabled')}</option></select></td>
              <td><button className="cp-btn cp-btn-secondary" disabled={busy || !row.government_scope || !edits[o.user_id]}
                onClick={()=>run(()=>apiRequest('/api/admin/officers/'+o.user_id,{method:'PATCH',body:row}))}>{t('governance.save')}</button></td></tr>;
          })}
          </tbody></table>
        </div>
      </section>
      <section className="cp-card" style={{padding:20}}>
        <h2>{ms?'Jabatan':'Departments'}</h2>

        <div style={{overflowX:'auto'}}><table className="cp-table" style={{width:'100%'}}><thead><tr>
          <th>{t('governance.council')}</th><th>English</th><th>Bahasa Melayu</th><th>{ms?'Alamat Gmail':'Department Gmail'}</th><th>{ms?'Aktif / rujukan':'Active / referrals'}</th><th>{t('governance.action')}</th>
        </tr></thead><tbody>{departments.map(d=>{
          const key=d.council+'/'+d.code;
          const row=departmentEdits[key]||{name_en:d.name_en,name_ms:d.name_ms,capture_recipient:d.capture_recipient,gmail_recipient:d.gmail_recipient || '',active:d.active};
          const change=v=>setDepartmentEdits(prev=>({...prev,[key]:{...row,...v}}));
          return <tr key={key}><td>{d.council}<div>{d.code}</div></td>
            {['name_en','name_ms','gmail_recipient'].map(k=><td key={k}><input aria-label={k} className="cp-input" placeholder={k==='gmail_recipient'?'name@gmail.com':undefined} value={row[k]} onChange={e=>change({[k]:e.target.value})}/></td>)}
            <td>{d.active_workload} / {d.referral_count}<label><input type="checkbox" checked={row.active} onChange={e=>change({active:e.target.checked})}/>{t('governance.active')}</label></td>
            <td><button className="cp-btn cp-btn-secondary" disabled={busy || !departmentEdits[key]} onClick={()=>run(()=>apiRequest('/api/admin/departments/'+key,{method:'PATCH',body:row}))}>{t('governance.save')}</button></td></tr>;
        })}</tbody></table></div>
      </section>
      <section className="cp-card" style={{padding:20}}>
        <h2>{ms?'Pembetulan bidang kuasa':'Jurisdiction corrections'}</h2>
        <p>{ms?'Aduan aktif tanpa rujukan diluluskan sahaja.':'Active cases without an approved referral only. Transfer requires a reason; department and AI analysis must be reviewed again.'}</p>
        <div style={{overflowX:'auto'}}><table className="cp-table" style={{width:'100%'}}><thead><tr>
          <th>{t('governance.reference')}</th><th>{t('governance.category')}</th><th>{t('governance.area')}</th><th>{t('governance.council')}</th><th>{t('governance.action')}</th>
        </tr></thead><tbody>{routingCases.map(c=>{
          const destination=c.council==='MBPP'?'MBSP':'MBPP';
          return <tr key={c.complaint_id}><td title={c.complaint_id}>{c.complaint_id.slice(0,8)}</td><td>{formatCategory(c.category)}</td><td>{formatRegion(c.region)}<div>{c.latitude != null && c.longitude != null ? c.latitude+', '+c.longitude:'—'}</div></td><td>{c.council} → {destination}</td>
          <td><input className="cp-input" aria-label={ms?'Sebab pindah':'Transfer reason'} placeholder={ms?'Sebab pindah':'Transfer reason'} maxLength={500} value={transfers[c.complaint_id]||''} onChange={e=>setTransfers(prev=>({...prev,[c.complaint_id]:e.target.value}))}/>
          <button className="cp-btn cp-btn-secondary" disabled={busy || (transfers[c.complaint_id]||'').trim().length<5} onClick={()=>run(()=>apiRequest('/api/admin/complaints/'+c.complaint_id+'/transfer',{method:'PATCH',body:{council:destination,reason:transfers[c.complaint_id],updated_at:c.updated_at}}))}>{ms?'Pindah':'Transfer'}</button></td></tr>;
        })}</tbody></table></div>
      </section>
      <section className="cp-card" style={{padding:20}}>
        <h2>{t('governance.unassigned')}</h2>
        {overview && !overview.unassigned.length && <p>{t('governance.noAssignment')}</p>}
        <div style={{overflowX:'auto'}}>
          <table className="cp-table" style={{width:'100%'}}><thead><tr>
            {['reference','category','area','status','action'].map(k=><th key={k}>{t('governance.'+k)}</th>)}
          </tr></thead><tbody>{overview?.unassigned.map(c=><tr key={c.complaint_id}>
            <td title={c.complaint_id}>{c.complaint_id.slice(0,8)}</td><td>{formatCategory(c.category)}</td><td>{formatRegion(c.region)}<div>{c.latitude != null && c.longitude != null ? c.latitude+', '+c.longitude : '—'}</div></td><td>{formatStatus(c.status)}</td>
            <td><CouncilSelect value={assignments[c.complaint_id] || ''} onChange={v=>setAssignments(prev=>({...prev,[c.complaint_id]:v}))} optional t={t}/>
            <button className="cp-btn cp-btn-secondary" disabled={busy || !assignments[c.complaint_id]} onClick={()=>run(()=>apiRequest('/api/admin/complaints/'+c.complaint_id+'/assignment',{method:'PATCH',body:{council:assignments[c.complaint_id]}}))}>{t('governance.assign')}</button></td>
          </tr>)}</tbody></table>
        </div>
      </section>
    </div>
  </PortalShell>;
}
