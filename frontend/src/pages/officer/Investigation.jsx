import React, { useState, useEffect, useRef } from 'react';
import { Mail, Inbox, Copy, Check, FileText, Image as ImageIcon } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useI18n } from '../../i18n';
import { apiRequest, fetchOfficerPhoto } from '../../api';
import { fitComposeUrl, buildGmailDraft, triggerBlobDownload, DEDICATED_GMAIL_ACCOUNT } from '../../utils/gmailCompose';
import { CATEGORY_KEYS, formatDateTime } from '../../utils/formatters';
import { Card, Alert } from '../../components/ui/Card';
import { deliveryLabel } from './CouncilReferralsPage';

export function Findings({data, lookup}) {
  const {lang,formatCategory,formatAiStatus,t} = useI18n();
  const ms = lang==='ms';
  const f = data.summary;
  if (!f) return <Alert variant="warning">{t('officer.reanalyseBtn')}</Alert>;
  const related = data.pattern_finder?.related_complaints?.map(m=>m.complaint?.complaint_id) || [];
  const references = (ids)=>ids.filter(id=>id && lookup[id]).map(id=>
    <Link key={id} to={'/officer/complaints/'+id}>{lookup[id].title}</Link>);
  return <div className="review cp-stack-md">
    <div className="review-grid">
      <div><strong>{ms?'Cadangan AI':'AI suggestion'}</strong>{formatCategory(data.photo_identifier?.category)}</div>
      <div><strong>{ms?'Aduan berkaitan':'Related reports'} · {f.related ?? '—'}</strong>{references(related.slice(0,3))}</div>
      <div><strong>{ms?'Kejadian berulang':'Recurrence'}</strong>{formatAiStatus(f.recurrence)}{references(f.previous)}</div>
      <div><strong>{t('nav.civicRiskRadar')} · 30 {ms?'hari':'days'}</strong>
        {f.hotspot ? f.hotspot.report_count+(ms?' aduan, ':' reports, ')+f.hotspot.active_count+(ms?' aktif':' active') :
          f.radar_status==='no_cluster' ? (ms?'Tiada kelompok':'No cluster') : (ms?'Data tidak cukup':'Insufficient data')}</div>
    </div>
    {data.photo_identifier?.review_required && <Alert variant="warning">{ms?'Semak kategori dan bukti asal.':'Verify the category against the original evidence.'}</Alert>}
  </div>;
}

export async function downloadReport(id) {
  const blob=await apiRequest('/api/review/'+id+'/report.pdf');
  const url=URL.createObjectURL(blob);
  const link=document.createElement('a');
  link.href=url;
  link.download='CivicPulse-'+id+'.pdf';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
}

export function Review({record, aiData = null, fresh, onChange}) {
  const { t,lang,formatCategory } = useI18n();
  const ms=lang==='ms';
  const id=record.complaint_id;
  const base='/api/review/'+id;
  const [history,setHistory]=useState(null);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [category,setCategory]=useState(record.category_state==='review'?'':record.category || '');
  const [council,setCouncil]=useState(record.council || '');
  const [note,setNote]=useState('');
  const [preview,setPreview]=useState(null);
  const [approved,setApproved]=useState(false);
  const [copied,setCopied]=useState(false);
  const [reference,setReference]=useState('');
  const [ack,setAck]=useState(false);
  const [emailCopied,setEmailCopied]=useState(false);
  const [routing,setRouting]=useState(null);
  const [department,setDepartment]=useState(record.department_code || '');
  const copyTimer=useRef(null);
  const job=history?.referral;
  const replaceable=job?.mode==='capture' && ['queued','failed','captured'].includes(job.delivery);
  const cancellable=job && (replaceable || (job.delivery==='queued' && job.attempts===0));
  const recipient=routing?.departments.find(d=>d.code===department)?.gmail_recipient;
  const pending=job && ['queued','sending','failed'].includes(job.delivery) && job.attempts<3;
  useEffect(()=>{
    const ctrl=new AbortController();
    const load=()=>apiRequest(base+'/history',{signal:ctrl.signal}).then(setHistory)
      .catch(e=>{if(!ctrl.signal.aborted)setError(e.message);});
    load();
    const timer=pending && setInterval(load,4000);
    return ()=>{ctrl.abort(); clearInterval(timer);};
  },[base,pending,record.updated_at]);
  useEffect(()=>{setPreview(null); setApproved(false);},[fresh,record.updated_at]);
  useEffect(()=>{
    const ctrl=new AbortController();
    apiRequest(base+'/routing',{signal:ctrl.signal}).then(data=>{
      if(!ctrl.signal.aborted){setRouting(data);setDepartment(record.department_code || data.recommended_department || '');}
    }).catch(e=>{if(!ctrl.signal.aborted)setError(e.message);});
    return ()=>{ctrl.abort();clearTimeout(copyTimer.current);};
  },[base,record.updated_at]);
  async function act(action,body) {
    setBusy(true);
    setError('');
    setApproved(false);
    try {
      if(action==='preview' || action==='smtp-preview') {
        setCopied(false);
        setPreview(await apiRequest(base+(action==='preview'?'/gmail-preview':'/preview')));
        return;
      }
      const result=action==='approve' ?
        await apiRequest('/api/complaints/'+id+'/status',{method:'PATCH',body:{
          status:'in_progress',report_reviewed:true,approval:preview.approval,referral_note:note}}) :
        await apiRequest(base+'/'+action,{method:'POST',body});
      setPreview(null);
      setNote('');
      setAck(false);
      setReference('');
      if (action==='approve' || action==='confirm') await onChange(result.complaint || result);
      setHistory(await apiRequest(base+'/history'));
    } catch(e){ setPreview(null); setError(e.message); }
    finally {setBusy(false);}
  }
  const confirmed=record.category_state==='confirmed' && record.council_confirmed && Boolean(record.department_code) && routing?.departments.some(d=>d.code===record.department_code && d.active);
  const changed=category!==record.category || council!==record.council || department!==(record.department_code || '');
  const active=['submitted','under_review','awaiting_resident_response','in_progress'].includes(record.status);
  return <Card title={t('nav.referrals')}>
    <div className="cp-stack-md review">
      {error && <Alert variant="error">{error}</Alert>}
      {!history && !error && t('common.loading')}

      <div className="review-line">
        <button className="cp-btn cp-btn-secondary" disabled={busy || !fresh} onClick={async()=>{try{await downloadReport(id);}catch(e){setError(e.message);}}}><FileText size={14}/>{ms?'Muat turun PDF':'Download PDF'}</button>
        {record.image_path && <button className="cp-btn cp-btn-secondary" onClick={async()=>{try{const blob=await fetchOfficerPhoto(id);triggerBlobDownload(blob,'CivicPulse-photo-'+id+(blob.type==='image/png'?'.png':blob.type==='image/webp'?'.webp':'.jpg'));}catch(e){setError(e.message);}}}><ImageIcon size={14}/>{ms?'Muat turun Foto':'Download photo'}</button>}
        <button className="cp-btn cp-btn-secondary" onClick={()=>window.open('https://mail.google.com/mail/?authuser='+encodeURIComponent(DEDICATED_GMAIL_ACCOUNT),'_blank','noopener,noreferrer')}><Inbox size={14}/>{ms?'Peti masuk Gmail':'Gmail inbox (not a draft)'}</button>
        {record.data_origin==='synthetic' && fresh && <button className="cp-btn cp-btn-secondary" onClick={()=>{
          const draft=buildGmailDraft({complaint:record,aiData,fresh,hasPhoto:false,recipientConfig:null});
          window.open(draft.composeUrl,'_blank','noopener,noreferrer');
        }}><Mail size={14}/>{ms?'Draf Gmail ujian':'Synthetic Gmail test draft'}</button>}
      </div>
      {history && <>
        <div className="cp-grid-2">
          <label>{ms?'Kategori':'Category'} · {record.category_state==='confirmed' ? (ms?'Disahkan':'Confirmed') :
            record.category_state==='disputed' ? (ms?'Dipertikaikan':'Disputed') : (ms?'Perlu semakan':'Needs review')}
            <select className="cp-select" value={category} onChange={e=>{setCategory(e.target.value); setDepartment(({blocked_drain:'drainage',flooding:'engineering',pothole:'roads',illegal_dumping:'waste',streetlight_out:'lighting',bad_odour:'environment'})[e.target.value] || '');setPreview(null);}}>
              <option value="">{formatCategory(null)}</option>
              {CATEGORY_KEYS.map(c=><option key={c} value={c}>{formatCategory(c)}</option>)}
            </select>
          </label>
          <label>{ms?'Majlis':'Council'} · {record.council_confirmed ? (ms?'Disahkan':'Confirmed') : (ms?'Syor lokasi':'Location estimate')}
            <select className="cp-select" value={council} onChange={e=>{setCouncil(e.target.value); setPreview(null);}}>
              <option value={record.council}>{record.council}</option>
            </select>
          </label>
        </div>
        <label>{ms?'Jabatan':'Department'} · {record.department_code ? (ms?'Ditetapkan':'Assigned') : (ms?'Cadangan':'Suggested')}
          <select className="cp-select" value={department} onChange={e=>{setDepartment(e.target.value);setPreview(null);}}>
            <option value="">{ms?'Pilih jabatan':'Choose department'}</option>
            {routing?.departments.filter(d=>d.active).map(d=><option key={d.code} value={d.code}>{ms?d.name_ms:d.name_en}</option>)}
          </select>
        </label>
        {routing?.departments.find(d=>d.code===department) && <p>{ms?'Penerima Gmail':'Department Gmail'}: {routing.departments.find(d=>d.code===department).gmail_recipient || '—'}</p>}
        <label>{ms?'Nota dalaman':'Internal review note'}<input className="cp-input" maxLength={1000} value={note} onChange={e=>setNote(e.target.value)}/></label>
        <div className="review-line">
          {(!confirmed || changed) && <button className="cp-btn cp-btn-secondary" disabled={busy || !category || !council || !department || !routing?.departments.some(d=>d.active && d.code===department)}
            onClick={()=>act('confirm',{category:category||null,council:council||null,department_code:department,note,updated_at:record.updated_at})}>
            {ms?'Sahkan pilihan':'Confirm selections'}</button>}
          {record.data_origin==='synthetic' ? (ms?'Rujukan sintetik disekat':'Synthetic referrals blocked') : !record.sharing_consent_at && !['identity_protected','anonymous'].includes(record.reporting_mode) ? (ms?'Tiada persetujuan perkongsian':'No sharing consent') :
            job && !replaceable ? (ms?'Rujukan sudah wujud':'Referral already exists') : !active ? (ms?'Aduan ditutup':'Complaint closed') :
            !confirmed || changed ? (ms?'Sahkan kategori dan majlis dahulu':'Confirm category, council and department first') :
            !fresh ? (ms?'Jalankan analisis sebelum merujuk':'Run analysis before referral') :
            !recipient ? (ms?'Tetapkan Gmail jabatan dalam pentadbiran negeri.':'Set the department Gmail in State Administration.') :
            <><button className="cp-btn cp-btn-primary" disabled={busy} onClick={()=>act('preview')}>{ms?'Pratonton Gmail':'Preview Gmail draft'}</button><button className="cp-btn cp-btn-secondary" disabled={busy} onClick={()=>act('smtp-preview')}>{ms?'Pratonton SMTP':'Preview SMTP email'}</button></>}
        </div>
        {preview && <div className="cp-stack-md cp-card-elevated">
          <strong>{ms?'Pratonton e-mel':'Email preview'}</strong>
          <span>{preview.sender} → {preview.recipient} · PDF {preview.photograph && (ms?'+ Foto':'+ Photo')}</span>
          <strong>{preview.subject}</strong><pre>{preview.body}</pre>
          <button className="cp-btn cp-btn-secondary" onClick={async()=>{try {
            await navigator.clipboard.writeText(preview.subject+'\n\n'+preview.body);
            setCopied(true);
          } catch {setError(ms?'Salin teks secara manual.':'Copy the text manually.');}}}>
            {copied?(ms?'Disalin':'Copied'):(ms?'Salin draf':'Copy draft')}
          </button>
          <label className="review-check"><input type="checkbox" checked={approved} onChange={e=>setApproved(e.target.checked)}/>
            {ms?'Saya telah menyemak laporan, lampiran dan penerima. Saya meluluskan rujukan.':'I reviewed the report, attachments and recipient and approve this referral.'}</label>
          <div className="review-line">
            {preview.mode==='smtp' && <button className="cp-btn cp-btn-primary" disabled={!approved || busy || !fresh} onClick={()=>act('approve')}>
              {ms?'Hantar e-mel':'Send email (SMTP)'}</button>}
            {preview.mode==='gmail' && <button className="cp-btn cp-btn-secondary" disabled={!approved || busy || !fresh} onClick={async()=>{
              const tab=window.open('about:blank','_blank');
              if(!tab){setError('Allow pop-ups to compose Gmail.');return;}
              tab.opener=null;
              try {
              if(preview.mode==='gmail') await apiRequest(base+'/gmail-compose',{method:'POST',body:{approval:preview.approval}});
              const { composeUrl: url } = fitComposeUrl(
                DEDICATED_GMAIL_ACCOUNT,
                preview.recipient || '',
                preview.subject || '',
                preview.body || ''
              );
              tab.location.replace(url);
              }catch(e){tab.close();setError(e.message);}
            }}>{ms?'Karang e-mel':'Compose email'}</button>}
            <button className="cp-btn cp-btn-secondary" onClick={()=>setPreview(null)}>{ms?'Tutup':'Close'}</button>
          </div>
        </div>}
      </>}
      {job && <>
        <strong>{job.council} · {job.department_name || (ms?'Rujukan lama':'Legacy referral')} · {deliveryLabel(job.delivery,lang)} · {formatDateTime(job.delivered_at || job.approved_at, lang)}</strong>
        {cancellable && <button className="cp-btn cp-btn-secondary" disabled={busy} onClick={()=>{if(window.confirm(ms?'Batalkan rujukan lama?':'Cancel this unsent or locally captured referral?'))act('cancel');}}>{ms?'Batalkan rujukan':'Cancel pending referral'}</button>}
        {job.last_error && <Alert variant="error">{job.last_error} · {job.attempts}/3</Alert>}
        {job.mode==='smtp' && job.department_code && job.delivery==='failed' && job.attempts<3 && <button className="cp-btn cp-btn-secondary" disabled={busy} onClick={()=>act('retry')}>{ms?'Cuba lagi':'Retry'}</button>}
        {['captured','sent'].includes(job.delivery) && <>
          <p>{job.mode==='capture' && (ms?'Simulasi sahaja · ':'Simulation only · ')}{job.external_reference || '—'} · {job.acknowledged_at ?
            formatDateTime(job.acknowledged_at,lang) : (ms?'Belum diakui':'No acknowledgement')}</p>
          <label>{ms?'Rujukan majlis':'Council reference'}<input className="cp-input" maxLength={150} value={reference} onChange={e=>setReference(e.target.value)}/></label>
          <label>{ms?'Nota susulan':'Follow-up note'}<input className="cp-input" maxLength={1000} value={note} onChange={e=>setNote(e.target.value)}/></label>
          {!job.acknowledged_at && <label className="review-check"><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>
            {ms?'Penerimaan diakui oleh majlis':'Council acknowledged receipt'}</label>}
          <button className="cp-btn cp-btn-secondary" disabled={busy || !(ack || note.trim() || reference.trim())}
            onClick={()=>act('tracking',{reference:reference.trim()||null,note,acknowledged:ack})}>{ms?'Simpan':'Save tracking'}</button>
        </>}
      </>}
      {history?.events.length>0 && <details><summary>{ms?'Sejarah semakan':'Review history'} ({history.events.length})</summary>
        {history.events.map((event,i)=><p key={i}>{formatDateTime(event.occurred_at,lang)} · {event.actor} · {event.event} · {
          Object.values(event.details).filter(v=>typeof v==='string' && v).join(' · ')}</p>)}</details>}
    </div>
  </Card>;
}
