import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import PublicNavbar from '../../components/layout/PublicNavbar';
import { lookupAnonymousComplaint, fetchAnonymousPhoto } from '../../api';

import {useI18n} from '../../i18n';
export default function AnonymousTrackPage() {
  const {t}=useI18n();
  const [reference,setReference]=useState('');
  const [photo,setPhoto]=useState(null);
  const [credentials,setCredentials]=useState(null);
  useEffect(()=>()=>{if(photo)URL.revokeObjectURL(photo);},[photo]);
  const [token, setToken] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    setResult(null); setPhoto(null); setCredentials(null);
    const trimmed = token.trim();
    if (trimmed.length < 16) {
      setError('Enter the tracking token issued when you submitted your anonymous report.');
      return;
    }
    setLoading(true);
    try {
      const data = await lookupAnonymousComplaint(trimmed, reference.trim());
      setResult(data); setCredentials([trimmed, reference.trim()]);
    } catch (err) {
      setError(err.message || 'Unable to find a matching anonymous report.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={{ minHeight: '100vh', background: 'var(--bg-main)' }}>
      <PublicNavbar />
      <main style={{ maxWidth: 680, margin: '48px auto', padding: '0 20px' }}>
        <div className="cp-card" style={{ padding: 28 }}>
          <h1 style={{ fontSize: 24, marginBottom: 8 }}>{t('privacy.track')}</h1>
          <p style={{ color: 'var(--text-secondary)', marginBottom: 20 }}>
            Enter your one-time tracking token to view status updates without signing in.
            Tokens are sent securely in the request body and never placed in the URL.
          </p>

          <form onSubmit={handleSubmit} style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <input className="cp-input" required value={reference} onChange={e=>setReference(e.target.value)} placeholder={t('privacy.reference')} aria-label={t('privacy.reference')}/>
            <input
              type="password"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="Paste your tracking token"
              aria-label="Tracking token"
              autoComplete="off"
              style={{
                flex: 1,
                minWidth: 240,
                padding: '10px 12px',
                borderRadius: 8,
                border: '1px solid var(--border-color, #cbd5e1)',
              }}
            />
            <button type="submit" className="cp-btn cp-btn-primary" disabled={loading}>
              {loading ? 'Checking...' : 'Check Status'}
            </button>
          </form>

          {error && (
            <div role="alert" style={{ marginTop: 16, color: '#b91c1c', fontWeight: 500 }}>
              {error}
            </div>
          )}

          {result?.complaint && (
            <div style={{ marginTop: 24, borderTop: '1px solid var(--border-color, #e2e8f0)', paddingTop: 20 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
                <h2 style={{ fontSize: 18, margin: 0 }}>{result.complaint.title}</h2>
                <span className="cp-badge">{result.complaint.status.replace('_', ' ')}</span>
              </div>
              <p style={{ color: 'var(--text-secondary)', marginTop: 8 }}>
                Council: {result.complaint.council || 'Pending verification'} &bull;{' '}
                Category: {result.complaint.category ? result.complaint.category.replace('_', ' ') : 'Under review'}
              </p>

              <button className="cp-btn" onClick={async()=>{try{setPhoto(URL.createObjectURL(await fetchAnonymousPhoto(...credentials)));}catch{setError(t('privacy.photoError'));}}}>{t('privacy.photo')}</button>{photo&&<img src={photo} alt={t('privacy.photo')} style={{maxWidth:'100%'}}/>}
              <h3 style={{ fontSize: 15, marginTop: 20, marginBottom: 8 }}>Status History</h3>
              {result.status_history?.length ? (
                <ul style={{ paddingLeft: 18, margin: 0 }}>
                  {result.status_history.map((item, idx) => (
                    <li key={idx} style={{ marginBottom: 6 }}>
                      <strong>{item.new_status.replace('_', ' ')}</strong>{' '}
                      <span style={{ color: 'var(--text-secondary)' }}>
                        ({new Date(item.changed_at).toLocaleString()})
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p style={{ color: 'var(--text-secondary)' }}>No status changes recorded yet.</p>
              )}
            </div>
          )}

          <div style={{ marginTop: 24 }}>
            <Link to="/" style={{ color: 'var(--accent, #087a84)', textDecoration: 'none' }}>
              &larr; Back to home
            </Link>
          </div>
        </div>
      </main>
    </div>
  );
}
