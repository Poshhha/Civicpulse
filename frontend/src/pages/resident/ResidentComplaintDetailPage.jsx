
import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, MapPin, CheckCircle2 } from 'lucide-react';
import { fetchComplaint } from '../../api';
import { Card, Alert, Skeleton } from '../../components/ui/Card';
import { StatusBadge, CategoryBadge } from '../../components/ui/Badge';
import PhotoViewer from '../../components/ui/PhotoViewer';
import ComplaintMiniMap from '../../components/maps/ComplaintMiniMap';
import ComplaintStatusTimeline from '../../components/complaints/ComplaintStatusTimeline';
import ComplaintCommunication from '../../components/complaints/ComplaintCommunication';
import ResidentFeedback from '../../components/complaints/ResidentFeedback';
import { useI18n } from '../../i18n';
import { formatDateTime } from '../../utils/formatters';

export default function ResidentComplaintDetailPage() {
  const { complaintId } = useParams();
  const { t, lang, formatRegion } = useI18n();

  const [complaint, setComplaint] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadComplaint = useCallback(async (signal) => {
    const data = await fetchComplaint(complaintId, signal);

    if (!signal?.aborted) {
      setComplaint(data);
    }
  }, [complaintId]);

  useEffect(() => {
    const controller = new AbortController();

    setLoading(true);
    setError('');

    loadComplaint(controller.signal)
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(err.message || 'Unable to load complaint.');
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => controller.abort();
  }, [loadComplaint]);

  const handleMessageSent = () => {
    const controller = new AbortController();

    loadComplaint(controller.signal).catch((err) => {
      console.error('Unable to refresh complaint:', err);
    });
  };

  if (loading) {
    return (
      <div className="cp-stack-md">
        <Skeleton height={42} width={220} />
        <Skeleton height={240} />
      </div>
    );
  }

  if (error || !complaint) {
    return (
      <div className="cp-stack-md">
        <Link
          to="/resident/complaints"
          className="cp-btn cp-btn-secondary cp-btn-sm"
          style={{
            width: 'fit-content',
            textDecoration: 'none',
          }}
        >
          <ArrowLeft size={14} />
          <span>{t('common.back')}</span>
        </Link>

        <Alert variant="error">
          {error || t('common.notAvailable')}
        </Alert>
      </div>
    );
  }

  return (
    <div className="cp-stack-lg">
      <div className="cp-flex-between">
        <Link
          to="/resident/complaints"
          className="cp-btn cp-btn-secondary cp-btn-sm"
          style={{ textDecoration: 'none' }}
        >
          <ArrowLeft size={14} />
          <span>{t('nav.myComplaints')}</span>
        </Link>

        <span
          className="cp-mono"
          style={{ color: 'var(--text-secondary)' }}
        >
          {t('resident.referenceId')}: {complaint.complaint_id}
        </span>
      </div>

      <Card>
        <div
          className="cp-flex-between"
          style={{ marginBottom: 14 }}
        >
          <div className="cp-stack-sm" style={{ gap: 8 }}>
            <h2 style={{ fontSize: 22 }}>{complaint.title}</h2>

            <div
              style={{
                display: 'flex',
                gap: 8,
                flexWrap: 'wrap',
                alignItems: 'center',
              }}
            >
              <CategoryBadge category={complaint.category} />
              <StatusBadge status={complaint.status} />

              <span className="cp-badge cp-badge-neutral">
                {formatRegion(complaint.region)}
                {complaint.council ? ` · ${complaint.council}` : ''}
              </span>
            </div>
          </div>
        </div>

        <p
          style={{
            fontSize: 14.5,
            color: 'var(--text-primary)',
            lineHeight: 1.65,
          }}
        >
          {complaint.description}
        </p>

        <div
          style={{
            marginTop: 18,
            paddingTop: 14,
            borderTop: '1px solid var(--border-subtle)',
            display: 'flex',
            gap: 24,
            flexWrap: 'wrap',
            fontSize: 12.5,
            color: 'var(--text-secondary)',
          }}
        >
          <span>
            <strong>{t('resident.submittedOn')}:</strong>{' '}
            {formatDateTime(complaint.created_at, lang)}
          </span>

          <span>
            <strong>{t('resident.lastUpdated')}:</strong>{' '}
            {formatDateTime(complaint.updated_at, lang)}
          </span>

          {complaint.resolved_at && (
            <span>
              <strong>{t('resident.resolvedOn')}:</strong>{' '}
              {formatDateTime(complaint.resolved_at, lang)}
            </span>
          )}
        </div>
      </Card>

      <div className="cp-grid-2" style={{ alignItems: 'start' }}>
        <Card title={t('resident.submittedPhoto')}>
          <PhotoViewer
            complaintId={complaint.complaint_id}
            hasPhoto={Boolean(complaint.image_path)}
            mode="resident"
            alt={complaint.title}
          />
        </Card>

        <Card title={t('resident.locationMap')}>
          <div className="cp-stack-sm">
            {complaint.address && (
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 8,
                  fontSize: 13.5,
                }}
              >
                <MapPin
                  size={15}
                  style={{
                    color: 'var(--accent-cyan)',
                    flexShrink: 0,
                  }}
                />
                <span>{complaint.address}</span>
              </div>
            )}

            {complaint.latitude != null &&
            complaint.longitude != null ? (
              <>
                <ComplaintMiniMap
                  latitude={complaint.latitude}
                  longitude={complaint.longitude}
                  title={complaint.title}
                />

                <span
                  className="cp-mono"
                  style={{ color: 'var(--text-muted)' }}
                >
                  {complaint.latitude}, {complaint.longitude}
                </span>
              </>
            ) : (
              <p className="cp-help">
                {t('common.notAvailable')}
              </p>
            )}
          </div>
        </Card>
      </div>

      <div className="cp-grid-2" style={{ alignItems: 'start' }}>
        <ComplaintStatusTimeline
          key={complaint.complaint_id}
          complaintId={complaint.complaint_id}
          currentStatus={complaint.status}
        />

        <Card title={t('resident.resolutionInfo')}>
          {complaint.resolved_at ? (
            <Alert variant="success">
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 8,
                }}
              >
                <CheckCircle2 size={16} />
                <span>
                  {t('resident.resolvedNotice')}{' '}
                  {formatDateTime(complaint.resolved_at, lang)}.
                </span>
              </div>
            </Alert>
          ) : (
            <Alert variant="info">
              {t('resident.notResolvedYet')}
            </Alert>
          )}
        </Card>
      </div>

      {complaint.status === 'resolved' && (
        <ResidentFeedback
          complaintId={complaint.complaint_id}
        />
      )}

      <ComplaintCommunication
        complaintId={complaint.complaint_id}
        role="resident"
        onMessageSent={handleMessageSent}
      />
    </div>
  );
}
