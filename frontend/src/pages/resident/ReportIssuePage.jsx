import React, { useEffect, useRef, useState } from 'react';
import { useNavigate, useOutletContext } from 'react-router-dom';
import { Upload, Trash2, CheckCircle2, Camera, Images } from 'lucide-react';
import LocationPicker from '../../components/maps/LocationPicker';
import { Card, Alert } from '../../components/ui/Card';
import { submitComplaint } from '../../api';
import { useI18n } from '../../i18n';
import { useToast } from '../../context/ToastContext';


const ALLOWED_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
const MAX_SIZE = 5 * 1024 * 1024;

export default function ReportIssuePage() {
  const { refresh } = useOutletContext();
  const { t, lang } = useI18n();
  const { notify } = useToast();
  const navigate = useNavigate();

  const cameraInputRef = useRef(null);
  const galleryInputRef = useRef(null);
  function clearPhoto() {
    setPhoto(null);
    if (cameraInputRef.current) cameraInputRef.current.value = '';
    if (galleryInputRef.current) galleryInputRef.current.value = '';
  }
  const [form, setForm] = useState({ title: '', consent: false, description: '' });
  const [mode, setMode] = useState('normal');
  const [photo, setPhoto] = useState(null);
  const [photoPreview, setPhotoPreview] = useState('');
  const [location, setLocation] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [createdId, setCreatedId] = useState('');

  useEffect(() => {
    if (!photo) {
      setPhotoPreview('');
      return undefined;
    }
    const url = URL.createObjectURL(photo);
    setPhotoPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [photo]);

  function handlePhotoChange(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!ALLOWED_TYPES.includes(file.type)) {
      setError(t('resident.validationPhotoType'));
      e.target.value = '';
      return;
    }
    if (file.size > MAX_SIZE) {
      setError(t('resident.validationPhotoSize'));
      e.target.value = '';
      return;
    }
    setError('');
    setPhoto(file);
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    setCreatedId('');

    const genericTitles = new Set(['photo report', 'report', 'issue', 'complaint', 'untitled', 'no title']);
    const cleanTitle = form.title.trim();
    const meaningfulTitle = genericTitles.has(cleanTitle.toLowerCase()) ? '' : cleanTitle;
    if (!photo && !form.description.trim() && !meaningfulTitle) {
      setError(t('resident.validationRequired'));
      return;
    }
    if (
      !location ||
      location.latitude == null ||
      location.longitude == null ||
      !location.region ||
      (location.region !== 'unknown' && !location.council) ||
      !location.address?.trim()
    ) {
      setError(t('resident.validationLocation'));
      return;
    }

    setSubmitting(true);
    try {
      const fd = new FormData();
      fd.append('title', form.title.trim());
      fd.append('description', form.description.trim());
      fd.append('reporting_mode', mode);
      fd.append('sharing_consent', String(mode === 'normal' && form.consent));
      if (photo) fd.append('image', photo);
      fd.append('latitude', String(location.latitude));
      fd.append('longitude', String(location.longitude));
      fd.append('address', location.address.trim());
      if (location.region !== 'unknown') {
        fd.append('region', location.region);
        fd.append('council', location.council);
      }

      const res = await submitComplaint(fd);
      const id = res?.complaint?.complaint_id || '';
      setCreatedId(id);
      notify(`${t('resident.submitSuccess')} ${id}`, 'success');

      setForm({ title: '', consent: false, description: '' });
      clearPhoto();
      setLocation(null);

      await refresh();
      if (id) {
        navigate(`/resident/complaints/${id}`);
      }
    } catch (err) {
      setError(err.message || 'Complaint submission failed.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="cp-stack-lg" style={{ maxWidth: 940 }}>
      <Card title={t('resident.formTitle')} subtitle={t('resident.formSubtitle')}>
        {error && (
          <Alert variant="error" style={{ marginBottom: 18 }}>
            {error}
          </Alert>
        )}

        {createdId && (
          <Alert variant="success" style={{ marginBottom: 18 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <CheckCircle2 size={16} />
              <span>
                {t('resident.submitSuccess')} <span className="cp-mono">{createdId}</span>
              </span>
            </div>
          </Alert>
        )}

        <form className="cp-form" onSubmit={handleSubmit}>
          <label className="cp-label">{t('privacy.mode')}
            <select className="cp-input" value={mode} onChange={e=>{setMode(e.target.value);setForm(f=>({...f,consent:false}));}}>
              <option value="normal">{t('privacy.normal')}</option>
              <option value="identity_protected">{t('privacy.protected')}</option>
            </select>
          </label>
          {mode === 'identity_protected' && <p>{t('privacy.notice')}</p>}
          <div className="cp-stack-sm">
            <div className="cp-field">
              <label className="cp-label" htmlFor="cp-title">
                {t('resident.complaintTitle')}
              </label>
              <input
                id="cp-title"
                className="cp-input"
                type="text"
                maxLength={120}
                placeholder={t('resident.complaintTitlePlaceholder')}
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
              />
            </div>
          </div>

          <div className="cp-field">
            <label className="cp-label" htmlFor="cp-description">
              {t('resident.descriptionLabel')}
            </label>
            <textarea
              id="cp-description"
              className="cp-textarea"
              rows={4}
              maxLength={1000}
              placeholder={t('resident.descriptionPlaceholder')}
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
            />
            <span className="cp-help">{form.description.length}/1000</span>
          </div>

          {/* Photo Upload */}
          <div className="cp-field">
            <label className="cp-label" htmlFor="cp-photo-input">
              {t('resident.photoLabel')}
            </label>
            <div
              style={{
                padding: 18,
                border: '1px dashed var(--border-strong)',
                borderRadius: 'var(--radius-md)',
                background: 'var(--bg-secondary)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 14,
                flexWrap: 'wrap',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <Upload size={18} style={{ color: 'var(--accent-cyan)' }} />
                <span style={{ fontSize: 13, color: 'var(--text-secondary)' }}>{t('resident.photoChoose')}</span>
              </div>
              <div style={{display:'flex', gap:8, flexWrap:'wrap'}}>
                <input ref={cameraInputRef} type="file" accept="image/jpeg,image/png,image/webp" capture="environment" onChange={handlePhotoChange} hidden />
                <input id="cp-photo-input" ref={galleryInputRef} type="file" accept="image/jpeg,image/png,image/webp" onChange={handlePhotoChange} hidden />
                <button type="button" className="cp-btn cp-btn-secondary" onClick={() => cameraInputRef.current?.click()}><Camera size={16}/>{lang === 'ms' ? 'Kamera' : 'Camera'}</button>
                <button type="button" className="cp-btn cp-btn-secondary" onClick={() => galleryInputRef.current?.click()}><Images size={16}/>{lang === 'ms' ? 'Galeri' : 'Gallery'}</button>
              </div>
            </div>

            {photoPreview && (
              <div
                className="cp-card-elevated"
                style={{ display: 'flex', alignItems: 'center', gap: 16, flexWrap: 'wrap', marginTop: 8 }}
              >
                <img
                  src={photoPreview}
                  alt={t('resident.photoPreview')}
                  style={{ width: 120, height: 90, objectFit: 'cover', borderRadius: 8 }}
                />
                <div style={{ flex: 1, minWidth: 160 }}>
                  <div style={{ fontWeight: 600, fontSize: 13.5, overflowWrap: 'anywhere' }}>{photo?.name}</div>
                  <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 2 }}>
                    {((photo?.size || 0) / (1024 * 1024)).toFixed(2)} MB
                  </div>
                </div>
                <button
                  type="button"
                  className="cp-btn cp-btn-danger cp-btn-sm"
                  onClick={clearPhoto}
                >
                  <Trash2 size={14} />
                  <span>{t('resident.removePhoto')}</span>
                </button>
              </div>
            )}
          </div>

          <LocationPicker value={location} onChange={setLocation} />

          <label className="review-check">
            <input type="checkbox" disabled={mode !== 'normal'} checked={form.consent} onChange={e=>setForm({...form,consent:e.target.checked})} />
            {lang==='ms' ? 'Saya benarkan nama, e-mel, aduan, lokasi, foto dan laporan siasatan dikongsi dengan majlis berkaitan. Pilihan ini diperlukan untuk rujukan sahaja.' :
              'I agree to share my name, email, report, location, photo and investigation findings with the relevant council. Required only for referral.'}
          </label>
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 12 }}>
            <button type="submit" className="cp-btn cp-btn-primary cp-btn-lg" disabled={submitting}>
              {submitting ? t('resident.submittingBtn') : t('resident.submitBtn')}
            </button>
          </div>
        </form>
      </Card>
    </div>
  );
}
