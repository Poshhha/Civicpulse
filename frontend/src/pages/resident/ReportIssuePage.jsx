
import React, { useEffect, useRef, useState } from 'react';
import { useNavigate, useOutletContext } from 'react-router-dom';
import { Upload, Trash2, CheckCircle2, Camera, Images } from 'lucide-react';
import LocationPicker from '../../components/maps/LocationPicker';
import { Card, Alert } from '../../components/ui/Card';
import { submitComplaint } from '../../api';
import { useI18n } from '../../i18n';
import { useToast } from '../../context/ToastContext';
import { CATEGORY_KEYS } from '../../utils/formatters';

const ALLOWED_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
const MAX_SIZE = 5 * 1024 * 1024;

export default function ReportIssuePage() {
  const { refresh } = useOutletContext();
  const { t } = useI18n();
  const { notify } = useToast();
  const navigate = useNavigate();

  const cameraInputRef = useRef(null);
  const galleryInputRef = useRef(null);

  const [form, setForm] = useState({ title: '', category: '', description: '' });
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

  function clearPhoto() {
    setPhoto(null);

    if (cameraInputRef.current) {
      cameraInputRef.current.value = '';
    }

    if (galleryInputRef.current) {
      galleryInputRef.current.value = '';
    }
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    setCreatedId('');

    if (!form.title.trim() || !form.category || !form.description.trim()) {
      setError(t('resident.validationRequired'));
      return;
    }

    if (!photo) {
      setError(t('resident.validationPhoto'));
      return;
    }

    if (
      !location ||
      location.latitude == null ||
      location.longitude == null ||
      !location.region ||
      !location.council ||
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
      fd.append('category', form.category);
      fd.append('image', photo);
      fd.append('latitude', String(location.latitude));
      fd.append('longitude', String(location.longitude));
      fd.append('address', location.address.trim());
      fd.append('region', location.region);
      fd.append('council', location.council);

      const res = await submitComplaint(fd);
      const id = res?.complaint?.complaint_id || '';

      setCreatedId(id);
      notify(`${t('resident.submitSuccess')} ${id}`, 'success');

      setForm({ title: '', category: '', description: '' });
      clearPhoto();
      setLocation(null);

      await refresh();

      if (id) {
        navigate(`/resident/complaints/${id}`);
      }
    } catch (err) {
      console.error('COMPLAINT SUBMISSION ERROR:', err);
      console.error('ERROR STATUS:', err.status);
      console.error('ERROR MESSAGE:', err.message);

      setError(`${err.status || 'Unknown'}: ${err.message || 'Unknown error'}`);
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
                {t('resident.submitSuccess')}{' '}
                <span className="cp-mono">{createdId}</span>
              </span>
            </div>
          </Alert>
        )}

        <form className="cp-form" onSubmit={handleSubmit}>
          <div className="cp-grid-2">
            <div className="cp-field">
              <label className="cp-label" htmlFor="cp-title">
                {t('resident.complaintTitle')} *
              </label>
              <input
                id="cp-title"
                className="cp-input"
                type="text"
                maxLength={120}
                placeholder={t('resident.complaintTitlePlaceholder')}
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                required
              />
            </div>

            <div className="cp-field">
              <label className="cp-label" htmlFor="cp-category">
                {t('resident.categoryLabel')} *
              </label>
              <select
                id="cp-category"
                className="cp-select"
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
                required
              >
                <option value="">{t('resident.selectCategory')}</option>
                {CATEGORY_KEYS.map((key) => (
                  <option key={key} value={key}>
                    {t(`categories.${key}`)}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="cp-field">
            <label className="cp-label" htmlFor="cp-description">
              {t('resident.descriptionLabel')} *
            </label>
            <textarea
              id="cp-description"
              className="cp-textarea"
              rows={4}
              maxLength={1000}
              placeholder={t('resident.descriptionPlaceholder')}
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              required
            />
            <span className="cp-help">{form.description.length}/1000</span>
          </div>

          {/* Camera and Gallery Photo Upload */}
          <div className="cp-field">
            <label className="cp-label">
              {t('resident.photoLabel')} *
            </label>

            <div
              style={{
                padding: 18,
                border: '1px dashed var(--border-strong)',
                borderRadius: 'var(--radius-md)',
                background: 'var(--bg-secondary)',
              }}
            >
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 10,
                  marginBottom: 14,
                }}
              >
                <Upload size={18} style={{ color: 'var(--accent-cyan)' }} />
                <span style={{ fontSize: 13, color: 'var(--text-secondary)' }}>
                  Take a new photograph or choose an existing image.
                </span>
              </div>

              {/* Hidden camera input */}
              <input
                ref={cameraInputRef}
                id="cp-camera-input"
                type="file"
                accept="image/*"
                capture="environment"
                onChange={handlePhotoChange}
                style={{ display: 'none' }}
              />

              {/* Hidden gallery input */}
              <input
                ref={galleryInputRef}
                id="cp-photo-input"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={handlePhotoChange}
                style={{ display: 'none' }}
              />

              <div
                style={{
                  display: 'flex',
                  gap: 10,
                  flexWrap: 'wrap',
                }}
              >
                <button
                  type="button"
                  className="cp-btn cp-btn-primary"
                  onClick={() => cameraInputRef.current?.click()}
                  style={{ flex: '1 1 150px', justifyContent: 'center' }}
                >
                  <Camera size={17} />
                  <span>Take Photo</span>
                </button>

                <button
                  type="button"
                  className="cp-btn cp-btn-secondary"
                  onClick={() => galleryInputRef.current?.click()}
                  style={{ flex: '1 1 150px', justifyContent: 'center' }}
                >
                  <Images size={17} />
                  <span>Choose from Gallery</span>
                </button>
              </div>

              <p
                style={{
                  fontSize: 12,
                  color: 'var(--text-muted)',
                  marginTop: 12,
                  marginBottom: 0,
                }}
              >
                Supported formats: JPG, PNG and WEBP. Maximum size: 5 MB.
              </p>
            </div>

            {photoPreview && (
              <div
                className="cp-card-elevated"
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 16,
                  flexWrap: 'wrap',
                  marginTop: 8,
                }}
              >
                <img
                  src={photoPreview}
                  alt={t('resident.photoPreview')}
                  style={{
                    width: 120,
                    height: 90,
                    objectFit: 'cover',
                    borderRadius: 8,
                  }}
                />

                <div style={{ flex: 1, minWidth: 160 }}>
                  <div
                    style={{
                      fontWeight: 600,
                      fontSize: 13.5,
                      overflowWrap: 'anywhere',
                    }}
                  >
                    {photo?.name}
                  </div>

                  <div
                    style={{
                      fontSize: 12,
                      color: 'var(--text-muted)',
                      marginTop: 2,
                    }}
                  >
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

          <div
            style={{
              display: 'flex',
              justifyContent: 'flex-end',
              gap: 12,
            }}
          >
            <button
              type="submit"
              className="cp-btn cp-btn-primary cp-btn-lg"
              disabled={submitting}
            >
              {submitting ? t('resident.submittingBtn') : t('resident.submitBtn')}
            </button>
          </div>
        </form>
      </Card>
    </div>
  );
}
