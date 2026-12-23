import React, {useEffect, useState} from 'react';
import { apiRequest } from '../../api';
import { useI18n } from '../../i18n';
import { Card, Alert } from './Card';

export default function MailSettings() {
  const {lang} = useI18n();
  const ms = lang === 'ms';
  const [status,setStatus] = useState(null);
  const [message,setMessage] = useState('');
  const [error,setError] = useState('');
  const [busy,setBusy] = useState(false);
  useEffect(() => {
    const ctrl = new AbortController();
    apiRequest('/api/review/mail/settings/status',{signal:ctrl.signal})
      .then(setStatus).catch(e => { if (!ctrl.signal.aborted) setError(e.message); });
    return () => ctrl.abort();
  },[]);
  async function test() {
    setBusy(true); setError(''); setMessage('');
    try {
      const data = await apiRequest('/api/review/mail/settings/test',{method:'POST'});
      if (data.authenticated && !data.email_sent)
        setMessage(ms?'Pengesahan Gmail berjaya. Tiada e-mel dihantar.':'Gmail authentication succeeded. No email was sent.');
    } catch(e) { setError(e.message); } finally { setBusy(false); }
  }
  return <Card title={ms?'Integrasi Gmail':'Gmail integration'}>
    <div className="cp-stack-md">
      {!status ? <p>{ms?'Memuatkan tetapan…':'Loading settings…'}</p> : <>
        <div className="cp-flex-between">
          <strong>Gmail SMTP</strong>
          <span className={'cp-badge '+(status.configured?'cp-badge-cyan':'cp-badge-neutral')}>
            {status.configured?(ms?'Dikonfigurasi':'Configured — not tested'):(ms?'Belum dikonfigurasi':'Not configured')}
          </span>
        </div>
        {status.sender && <p>{status.sender}</p>}
        <p>{status.mode === 'smtp' && status.live_approved && !status.demo
          ? (ms?'Mod SMTP sebenar; semak kelulusan majlis.':'SMTP mode; council approval checks still apply.')
          : (ms?'Mod selamat. Tiada penghantaran ke majlis.':'Safe mode. No council mail will be sent.')}</p>
        <p>{ms?'Tetapkan akaun Gmail dan kata laluan aplikasi dalam fail .env pada pelayan.':'Set the dedicated Gmail address and app password in the backend .env file.'}</p>
        <button className="cp-btn cp-btn-secondary" onClick={test} disabled={busy || !status.configured || status.demo}>
          {busy?(ms?'Menguji…':'Testing…'):(ms?'Uji sambungan (tanpa e-mel)':'Test connection (no email)')}
        </button>
      </>}
      {message && <Alert variant="success">{message}</Alert>}
      {error && <Alert variant="error">{error}</Alert>}
    </div>
  </Card>;
}
