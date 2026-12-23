import React, { useState, useEffect, useRef } from 'react';
import { Mail, Inbox, Copy, Check, FileText, Image as ImageIcon } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useI18n } from '../../i18n';
import { apiRequest, fetchOfficerPhoto } from '../../api';
import { buildGmailDraft, triggerBlobDownload, DEDICATED_GMAIL_ACCOUNT } from '../../utils/gmailCompose';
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
  const groups = [
    [ms?'Punca yang mungkin':'Possible causes',f.hypotheses],
    [ms?'Siasatan disyorkan':'Investigate',f.inspect],
    [ms?'Tindakan selepas pengesahan':'Actions after verification',f.actions],
    [ms?'Perlu disahkan':'Verify on site',f.missing],
  ];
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
    <div className="cp-grid-2">
      {groups.map(([title,items])=><div key={title}><strong>{title}</strong>
        {items.length ? <ul>{[items].flat().slice(0,3).map(item=><li key={item}>{item}</li>)}</ul> :
          <p>{ms?'Bukti tidak mencukupi. Periksa lokasi.':'Insufficient evidence. Inspect the site.'}</p>}</div>)}
    </div>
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
  const [recipientConfig,setRecipientConfig]=useState(null);
  const copyTimer=useRef(null);
  const job=history?.referral;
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
    apiRequest('/api/review/gmail-recipients',{signal:ctrl.signal})
      .then(cfg=>{if(!ctrl.signal.aborted)setRecipientConfig(cfg);})
      .catch(()=>{/* Keep safe local defaults if backend route is unavailable */});
    return ()=>{ctrl.abort(); clearTimeout(copyTimer.current);};
  },[id]);
  async function act(action,body) {
    setBusy(true);
    setError('');
    setApproved(false);
    try {
      if(action==='preview') {
        setCopied(false);
        setPreview(await apiRequest(base+'/preview'));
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
  const confirmed=record.category_state==='confirmed' && record.council_confirmed;
  const changed=category!==record.category || council!==record.council;
  const active=['submitted','under_review','in_progress'].includes(record.status);
  return <Card title={t('nav.referrals')}>
    <div className="cp-stack-md review">
      {error && <Alert variant="error">{error}</Alert>}
      {!history && !error && t('common.loading')}
      {(() => {
        const hasPhoto = Boolean(record.image_path || preview?.photograph);
        const hasAnalysis = Boolean(aiData?.summary);
        const draft = buildGmailDraft({
          complaint: record,
          preview,
          aiData,
          fresh,
          hasPhoto,
          recipientConfig,
        });
        const badgeLabel = draft.needsAnalysis
          ? (ms?'Analisis diperlukan':'Analysis required')
          : draft.isSynthetic
            ? (ms?'Ujian sintetik':'Synthetic test')
            : draft.consentMissing
              ? (ms?'Perlu persetujuan':'Consent required')
              : draft.recipientStatus==='verified_env' || draft.recipientStatus==='verified_preview'
                ? draft.to
                : draft.recipientStatus==='documented_confirm'
                  ? `${draft.to} · ${ms?'sahkan':'confirm'}`
                  : (ms?'Penerima kosong':'Recipient blank');
        const noteText = draft.needsAnalysis
          ? (ms?'Jalankan atau kemas kini analisis AI sebelum mengarang e-mel.':'Run or update AI analysis before composing this email.')
          : draft.recipientNote + (draft.bodyTruncatedForUrl ? (ms?' (Dipendekkan untuk URL — guna Salin E-mel untuk teks penuh.)':' (Shortened for URL — use Copy Email for full text.)') : '');
        const openPopup = (url) => {
          const win = window.open(url, '_blank', 'noopener,noreferrer');
          if (!win) {
            setError(ms?'Tetingkap disekat oleh pelayar. Benarkan popup atau guna Salin E-mel.':'Popup blocked by browser. Allow popups or use Copy Email.');
          } else {
            setError('');
          }
        };
        return <div style={{
          padding:'12px',
          borderRadius:'10px',
          background:'var(--bg-secondary)',
          border:'1px solid var(--border-subtle)',
          display:'grid',
          gap:'8px',
        }}>
          <div style={{display:'flex',justifyContent:'space-between',alignItems:'center',gap:'8px',flexWrap:'wrap',fontSize:'12.5px'}}>
            <strong style={{color:'var(--text-primary)'}}>
              {ms?'Draf Gmail':'Gmail Draft'} · <span className="cp-mono" style={{fontWeight:500,color:'var(--text-secondary)'}}>{draft.account || DEDICATED_GMAIL_ACCOUNT}</span>
            </strong>
            <span className={`cp-badge ${draft.isSynthetic || draft.needsAnalysis || !draft.to ? 'cp-badge-warning' : 'cp-badge-teal'}`} style={{fontSize:'11.5px'}}>
              {badgeLabel}
            </span>
          </div>
          <div className="review-line" style={{gap:'8px'}}>
            <button type="button" className="cp-btn cp-btn-primary cp-btn-sm" disabled={draft.needsAnalysis}
              onClick={()=>openPopup(draft.composeUrl)}>
              <Mail size={14} /><span>{ms?'Karang E-mel':'Compose Email'}</span>
            </button>
            <button type="button" className="cp-btn cp-btn-secondary cp-btn-sm"
              onClick={()=>openPopup(draft.inboxUrl)}>
              <Inbox size={14} /><span>{ms?'Buka Peti Masuk':'Open Gmail Inbox'}</span>
            </button>
            <button type="button" className="cp-btn cp-btn-secondary cp-btn-sm" disabled={draft.needsAnalysis}
              onClick={async()=>{
                try {
                  await navigator.clipboard.writeText(draft.copyText);
                  setEmailCopied(true);
                  setError('');
                  clearTimeout(copyTimer.current);
                  copyTimer.current = setTimeout(()=>setEmailCopied(false), 2500);
                } catch {
                  setError(ms?'Salin teks e-mel secara manual.':'Copy the email text manually.');
                }
              }}>
              {emailCopied ? <Check size={14} /> : <Copy size={14} />}
              <span>{emailCopied?(ms?'Disalin':'Copied'):(ms?'Salin E-mel':'Copy Email')}</span>
            </button>
            <button type="button" className="cp-btn cp-btn-secondary cp-btn-sm" disabled={busy || !hasAnalysis}
              title={!hasAnalysis ? (ms?'Jalankan analisis AI dahulu':'Run AI analysis first') : undefined}
              onClick={async()=>{
                setBusy(true); setError('');
                try { await downloadReport(id); } catch(e){ setError(e.message); } finally { setBusy(false); }
              }}>
              <FileText size={14} /><span>{ms?'Muat turun PDF':'Download PDF'}</span>
            </button>
            <button type="button" className="cp-btn cp-btn-secondary cp-btn-sm" disabled={busy || !hasPhoto}
              onClick={async()=>{
                setBusy(true); setError('');
                try {
                  const blob = await fetchOfficerPhoto(id);
                  const ext = blob.type === 'image/png' ? 'png' : blob.type === 'image/webp' ? 'webp' : 'jpg';
                  triggerBlobDownload(blob, 'CivicPulse-photo-'+id+'.'+ext);
                } catch(e){ setError(e.message); } finally { setBusy(false); }
              }}>
              <ImageIcon size={14} /><span>{hasPhoto?(ms?'Muat turun Foto':'Download Photo'):(ms?'Tiada Foto':'No Photo')}</span>
            </button>
          </div>
          <div style={{fontSize:'12px',color:'var(--text-muted)',display:'flex',gap:'10px',flexWrap:'wrap',alignItems:'center'}}>
            <span>{noteText}</span>
            {draft.portalUrl && !draft.isSynthetic && (
              <a href={draft.portalUrl} target="_blank" rel="noopener noreferrer" style={{display:'inline',fontSize:'12px'}}>
                {record.council} {ms?'portal rasmi':'official portal'} ↗
              </a>
            )}
          </div>
        </div>;
      })()}
      {history && !job && <>
        <p>{ms?'Semak kategori dan pemilik aset. Status dalaman sahaja tidak menghantar e-mel.':
          'Check the category and asset owner. An internal status change alone sends no email.'}</p>
        <div className="cp-grid-2">
          <label>{ms?'Kategori':'Category'} · {record.category_state==='confirmed' ? (ms?'Disahkan':'Confirmed') :
            record.category_state==='disputed' ? (ms?'Dipertikaikan':'Disputed') : (ms?'Perlu semakan':'Needs review')}
            <select className="cp-select" value={category} onChange={e=>{setCategory(e.target.value); setPreview(null);}}>
              <option value="">{formatCategory(null)}</option>
              {CATEGORY_KEYS.map(c=><option key={c} value={c}>{formatCategory(c)}</option>)}
            </select>
          </label>
          <label>{ms?'Majlis':'Council'} · {record.council_confirmed ? (ms?'Disahkan':'Confirmed') : (ms?'Syor lokasi':'Location estimate')}
            <select className="cp-select" value={council} onChange={e=>{setCouncil(e.target.value); setPreview(null);}}>
              <option value="">{t('common.unassigned')}</option><option>MBPP</option><option>MBSP</option>
            </select>
          </label>
        </div>
        <label>{ms?'Nota dalaman':'Internal review note'}<input className="cp-input" maxLength={1000} value={note} onChange={e=>setNote(e.target.value)}/></label>
        <div className="review-line">
          {(!confirmed || changed) && <button className="cp-btn cp-btn-secondary" disabled={busy || (!category && !council)}
            onClick={()=>act('confirm',{category:category||null,council:council||null,note,updated_at:record.updated_at})}>
            {ms?'Sahkan pilihan':'Confirm selections'}</button>}
          {!record.sharing_consent_at ? (ms?'Tiada persetujuan perkongsian':'No sharing consent') :
            !active ? (ms?'Aduan ditutup':'Complaint closed') :
            !confirmed || changed ? (ms?'Sahkan kategori dan majlis dahulu':'Confirm category and council first') :
            !fresh ? (ms?'Jalankan analisis sebelum merujuk':'Run analysis before referral') :
            <button className="cp-btn cp-btn-primary" disabled={busy} onClick={()=>act('preview')}>{ms?'Pratonton e-mel':'Preview email'}</button>}
        </div>
        {preview && <div className="cp-stack-md cp-card-elevated">
          <strong>{preview.mode==='capture' ? (ms?'Simulasi setempat':'Local capture only') : (ms?'Penghantaran sebenar':'Live delivery')}</strong>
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
            <button className="cp-btn cp-btn-primary" disabled={!approved || busy || !fresh} onClick={()=>act('approve')}>
              {ms?'Dalam proses dan bariskan e-mel':'Set In Progress and queue email'}</button>
            <button className="cp-btn cp-btn-secondary" onClick={()=>setPreview(null)}>{ms?'Tutup':'Close'}</button>
          </div>
        </div>}
      </>}
      {job && <>
        <strong>{job.council} · {deliveryLabel(job.delivery,lang)} · {formatDateTime(job.delivered_at || job.approved_at, lang)}</strong>
        {job.last_error && <Alert variant="error">{job.last_error} · {job.attempts}/3</Alert>}
        {job.delivery==='failed' && job.attempts<3 && <button className="cp-btn cp-btn-secondary" disabled={busy} onClick={()=>act('retry')}>{ms?'Cuba lagi':'Retry'}</button>}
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
