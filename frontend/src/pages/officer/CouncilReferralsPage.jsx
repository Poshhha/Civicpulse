import React, { useEffect, useState } from 'react';
import { Link, useOutletContext } from 'react-router-dom';
import { apiRequest } from '../../api';
import { useI18n } from '../../i18n';
import { Card, Alert } from '../../components/ui/Card';

const councils = {
  MBPP: ['Majlis Bandaraya Pulau Pinang', 'https://aduan.mbpp.gov.my/support/register'],
  MBSP: ['Majlis Bandaraya Seberang Perai', 'https://www.mbsp.gov.my/index.php/en/faq-eng?id=185&view=category'],
};

export function deliveryLabel(state, lang) {
  const labels = {
    captured:['Captured locally','Disimpan setempat'], queued:['Queued','Dalam baris gilir'],
    failed:['Failed','Gagal'], sending:['Sending','Sedang dihantar'], sent:['Sent','Dihantar'],
    uncertain:['Check delivery','Semak penghantaran'], none:['No referral','Belum dirujuk'],
  };
  return labels[state || 'none']?.[lang === 'ms' ? 1 : 0] || state;
}

export default function CouncilReferralsPage() {
  const { records, loading, error } = useOutletContext();
  const { t, lang, formatStatus, formatCategory } = useI18n();
  const ms = lang === 'ms';
  const [filter, setFilter] = useState('MBPP');
  const [mail, setMail] = useState({});
  const [failure, setFailure] = useState('');
  useEffect(() => {
    const ctrl = new AbortController();
    function load() {
      apiRequest('/api/review/referrals',{signal:ctrl.signal}).then(rows=>{
        setMail(Object.fromEntries(rows.map(row=>[row.complaint_id,row])));
        setFailure('');
      }).catch(e=>{ if (!ctrl.signal.aborted) setFailure(e.message); });
    }
    load();
    const timer = setInterval(load,15000);
    return ()=>{ ctrl.abort(); clearInterval(timer); };
  },[records]);
  const group = code=>records.filter(row=>(row.council || '')===code);
  const rows = group(filter);
  const jobs = rows.map(row=>mail[row.complaint_id]).filter(Boolean);
  return <Card title={t('nav.referrals')}>
    <div className="cp-stack-md review">
      <div className="review-line">
        {['MBPP','MBSP',''].map(code=><button key={code} aria-pressed={filter===code}
          className={'cp-btn '+(filter===code?'cp-btn-primary':'cp-btn-secondary')} onClick={()=>setFilter(code)}>
          {code || t('common.unassigned')} ({group(code).length})
        </button>)}
      </div>
      {filter && <a href={councils[filter][1]} target="_blank" rel="noreferrer">{councils[filter][0]} ↗</a>}
      <p>{ms?'Sahkan pemilik aset dan bidang kuasa sebelum merujuk. Status dalaman berasingan daripada penerimaan majlis.':
        'Verify jurisdiction and asset ownership before referral. Internal progress is separate from council acknowledgement.'}</p>
      {(error || failure) ? <Alert variant="error">{error || failure}</Alert> :
        loading ? t('common.loading') : <>
        <strong>{jobs.length} {ms?'rujukan':'referrals'} · {jobs.filter(j=>j.delivery==='failed').length} {ms?'gagal':'failed'} · {jobs.filter(j=>j.acknowledged_at).length} {ms?'diakui':'acknowledged'}</strong>
        {!rows.length && t('common.noData')}
        {rows.map(row=>{
          const job=mail[row.complaint_id];
          return <Link key={row.complaint_id} className="referral-row" to={'/officer/complaints/'+row.complaint_id}>
            <span><strong>{row.title}</strong><br/>{formatCategory(row.category)} · {formatStatus(row.status)}</span>
            <span>{row.council_confirmed ? (ms?'Disahkan':'Confirmed') : (ms?'Semak bidang kuasa':'Verify jurisdiction')}</span>
            <span>{deliveryLabel(job?.delivery,lang)} {job?.external_reference} {job?.acknowledged_at && (ms?' · Diakui':' · Acknowledged')}</span>
          </Link>;
        })}
      </>}
    </div>
  </Card>;
}
