
import React, { useEffect, useRef, useState } from 'react';
import { Link, useOutletContext, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  BrainCircuit,
  Download,
  RefreshCw,
  MapPin,
  Radar,
  Camera,
  Network,
  SearchCheck,
  History,
  Gauge,
} from 'lucide-react';

import {
  fetchComplaint,
  fetchComplaintIntelligence,
  fetchSavedComplaintIntelligence,
  updateComplaintStatus,
} from '../../api';

import { Card, Alert, Skeleton } from '../../components/ui/Card';
import {
  StatusBadge,
  CategoryBadge,
  PriorityBadge,
} from '../../components/ui/Badge';

import PhotoViewer from '../../components/ui/PhotoViewer';
import ComplaintMiniMap from '../../components/maps/ComplaintMiniMap';
import ComplaintStatusTimeline from '../../components/complaints/ComplaintStatusTimeline';
import InvestigationNotes from '../../components/complaints/InvestigationNotes';
import ComplaintCommunication from '../../components/complaints/ComplaintCommunication';
import OfficerResidentFeedback from '../../components/complaints/OfficerResidentFeedback';

import PhotoIdentifierPanel from '../../components/ai/PhotoIdentifierPanel';
import PatternFinderPanel from '../../components/ai/PatternFinderPanel';
import RootCausePanel from '../../components/ai/RootCausePanel';
import ComebackDetectorPanel from '../../components/ai/ComebackDetectorPanel';
import SmartPriorityPanel from '../../components/ai/SmartPriorityPanel';

import { useI18n } from '../../i18n';
import { useToast } from '../../context/ToastContext';
import { STATUS_KEYS, formatDateTime } from '../../utils/formatters';

const STATUS_FALLBACK_LABELS = {
  submitted: 'Submitted',
  under_review: 'Under Review',
  awaiting_resident_response: 'Awaiting Resident Response',
  in_progress: 'In Progress',
  resolved: 'Resolved',
  rejected: 'Rejected',
};

export default function OfficerComplaintDetailPage() {
  const { complaintId } = useParams();

  return (
    <OfficerComplaintDetail
      key={complaintId}
      complaintId={complaintId}
    />
  );
}

function OfficerComplaintDetail({ complaintId }) {
  const {
    complaintLookup,
    refresh: refreshWorkspace,
  } = useOutletContext();

  const { t, lang, formatRegion } = useI18n();
  const { notify } = useToast();

  const [record, setRecord] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [selectedStatus, setSelectedStatus] = useState('');
  const [updatingStatus, setUpdatingStatus] = useState(false);
  const [historyRevision, setHistoryRevision] = useState(0);

  const [aiData, setAiData] = useState(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiError, setAiError] = useState('');
  const [activeTab, setActiveTab] = useState('photo');

  const aiController = useRef(null);

  useEffect(() => {
    const controller = new AbortController();

    setLoading(true);
    setError('');
    setAiData(null);
    setAiError('');
    setAiLoading(false);

    fetchComplaint(complaintId, controller.signal)
      .then((data) => {
        if (controller.signal.aborted) return;

        setRecord(data);
        setSelectedStatus(data.status);

        // Load the saved AI snapshot without running new inference.
        return fetchSavedComplaintIntelligence(
          complaintId,
          controller.signal
        )
          .then((saved) => {
            if (!controller.signal.aborted) {
              setAiData(saved);
            }
          })
          .catch((err) => {
            if (!controller.signal.aborted && err.status !== 404) {
              setAiError(err.message);
            }
          });
      })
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

    return () => {
      controller.abort();
      aiController.current?.abort();
    };
  }, [complaintId]);

  async function refreshComplaintRecord() {
    if (!record) return;

    try {
      const updated = await fetchComplaint(record.complaint_id);

      setRecord(updated);
      setSelectedStatus(updated.status);
      setHistoryRevision((revision) => revision + 1);

      await refreshWorkspace();
    } catch (refreshError) {
      notify(
        refreshError.message || 'Unable to refresh complaint information.',
        'error'
      );
    }
  }

  async function handleStatusUpdate() {
    if (
      !record ||
      !selectedStatus ||
      selectedStatus === record.status
    ) {
      return;
    }

    setUpdatingStatus(true);

    try {
      const response = await updateComplaintStatus(
        record.complaint_id,
        selectedStatus
      );

      setRecord(response.complaint);
      setSelectedStatus(response.complaint.status);
      setHistoryRevision((revision) => revision + 1);

      notify(
        t(
          response.changed === false
            ? 'activity.statusUnchanged'
            : 'officer.statusUpdatedMsg'
        ),
        'success'
      );

      await refreshWorkspace();
    } catch {
      notify(t('activity.statusUpdateError'), 'error');
    } finally {
      setUpdatingStatus(false);
    }
  }

  async function handleAiRun(loadSavedOnly = false) {
    if (!record) return;

    aiController.current?.abort();

    const active = new AbortController();
    aiController.current = active;

    setAiLoading(true);
    setAiError('');

    try {
      const response = loadSavedOnly
        ? await fetchSavedComplaintIntelligence(
            record.complaint_id,
            active.signal
          )
        : await fetchComplaintIntelligence(
            record.complaint_id,
            active.signal
          );

      if (!active.signal.aborted) {
        setAiData(response);

        if (!loadSavedOnly) {
          await refreshWorkspace();
        }
      }
    } catch (err) {
      if (!active.signal.aborted) {
        setAiError(err.message || 'AI analysis unavailable.');
      }
    } finally {
      if (!active.signal.aborted) {
        setAiLoading(false);
      }
    }
  }

  if (loading) {
    return (
      <div className="cp-stack-md">
        <Skeleton height={48} width={220} />
        <Skeleton height={240} />
        <Skeleton height={340} />
      </div>
    );
  }

  if (error || !record) {
    return (
      <div className="cp-stack-md">
        <Link
          to="/officer/complaints"
          className="cp-btn cp-btn-secondary cp-btn-sm"
          style={{
            width: 'fit-content',
            textDecoration: 'none',
          }}
        >
          <ArrowLeft size={14} />
          <span>{t('nav.complaintManagement')}</span>
        </Link>

        <Alert variant="error">
          {error || t('common.notAvailable')}
        </Alert>
      </div>
    );
  }

  const live = [
    'resident_submission',
    'municipal_record',
  ].includes(record.data_origin);

  const canAnalyse = live && record.status !== 'rejected';
  const savedPriority = aiData?.smart_priority;
  const isStale = Boolean(aiData?._snapshot?.record_changed);

  const tabs = [
    {
      id: 'photo',
      label: t('ai.photoTitle'),
      icon: Camera,
    },
    {
      id: 'pattern',
      label: t('ai.patternTitle'),
      icon: Network,
    },
    {
      id: 'root_cause',
      label: t('ai.rootCauseTitle'),
      icon: SearchCheck,
    },
    {
      id: 'comeback',
      label: t('ai.comebackTitle'),
      icon: History,
    },
    {
      id: 'priority',
      label: t('ai.priorityTitle'),
      icon: Gauge,
    },
  ];

  return (
    <div className="cp-stack-lg">
      {/* Top Breadcrumb */}
      <div className="cp-flex-between">
        <Link
          to="/officer/complaints"
          className="cp-btn cp-btn-secondary cp-btn-sm"
          style={{ textDecoration: 'none' }}
        >
          <ArrowLeft size={14} />
          <span>{t('nav.complaintManagement')}</span>
        </Link>

        <div
          style={{
            display: 'flex',
            gap: 10,
            alignItems: 'center',
            flexWrap: 'wrap',
          }}
        >
          <Link
            to="/officer/radar"
            className="cp-btn cp-btn-secondary cp-btn-sm"
            style={{ textDecoration: 'none' }}
          >
            <Radar size={14} />
            <span>{t('nav.civicRiskRadar')}</span>
          </Link>

          <span
            className="cp-mono"
            style={{ color: 'var(--text-secondary)' }}
          >
            {record.complaint_id}
          </span>
        </div>
      </div>

      {/* Complaint Header */}
      <Card>
        <div
          className="cp-flex-between"
          style={{ marginBottom: 12 }}
        >
          <div className="cp-stack-sm" style={{ gap: 8 }}>
            <h2 style={{ fontSize: 22 }}>
              {record.title}
            </h2>

            <div
              style={{
                display: 'flex',
                gap: 8,
                flexWrap: 'wrap',
                alignItems: 'center',
              }}
            >
              <CategoryBadge category={record.category} />

              <StatusBadge status={record.status} />

              <PriorityBadge
                level={
                  savedPriority?.status === 'review_required'
                    ? savedPriority.level
                    : null
                }
                score={
                  savedPriority?.status === 'review_required'
                    ? savedPriority.score
                    : null
                }
                outdated={isStale}
              />

              <span className="cp-badge cp-badge-neutral">
                {formatRegion(record.region)}
                {record.council ? ` · ${record.council}` : ''}
              </span>
            </div>
          </div>
        </div>

        <p
          style={{
            fontSize: 14.5,
            lineHeight: 1.65,
            color: 'var(--text-primary)',
          }}
        >
          {record.description}
        </p>

        <div
          style={{
            marginTop: 16,
            paddingTop: 12,
            borderTop: '1px solid var(--border-subtle)',
            display: 'flex',
            gap: 22,
            flexWrap: 'wrap',
            fontSize: 12.5,
            color: 'var(--text-secondary)',
          }}
        >
          <span>
            <strong>{t('resident.submittedOn')}:</strong>{' '}
            {formatDateTime(record.created_at, lang)}
          </span>

          <span>
            <strong>{t('resident.lastUpdated')}:</strong>{' '}
            {formatDateTime(record.updated_at, lang)}
          </span>

          {record.resolved_at && (
            <span>
              <strong>{t('resident.resolvedOn')}:</strong>{' '}
              {formatDateTime(record.resolved_at, lang)}
            </span>
          )}

          <span>
            <strong>{t('officer.origin')}:</strong>{' '}
            {record.data_origin}
          </span>
        </div>
      </Card>

      {/* Evidence + Officer Actions Grid */}
      <div
        className="cp-grid-2"
        style={{ alignItems: 'start' }}
      >
        <Card title={t('officer.evidencePhotoTitle')}>
          <PhotoViewer
            complaintId={record.complaint_id}
            hasPhoto={Boolean(record.image_path)}
            mode="officer"
            maxHeight={310}
            alt={record.title}
          />
        </Card>

        <div className="cp-stack-md">
          <Card title={t('officer.evidenceLocationTitle')}>
            <div className="cp-stack-sm">
              {record.address && (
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
                  <span>{record.address}</span>
                </div>
              )}

              {record.latitude != null &&
              record.longitude != null ? (
                <>
                  <ComplaintMiniMap
                    latitude={record.latitude}
                    longitude={record.longitude}
                    title={record.title}
                    height={210}
                  />

                  <span
                    className="cp-mono"
                    style={{ color: 'var(--text-muted)' }}
                  >
                    {record.latitude}, {record.longitude}
                  </span>
                </>
              ) : (
                <Alert variant="warning">
                  {t('officer.coordsUnavailable')}
                </Alert>
              )}
            </div>
          </Card>

          <Card title={t('officer.statusControlTitle')}>
            <div
              style={{
                display: 'flex',
                gap: 10,
                flexWrap: 'wrap',
              }}
            >
              <select
                className="cp-select"
                style={{
                  flex: 1,
                  minWidth: 180,
                }}
                value={selectedStatus}
                onChange={(event) =>
                  setSelectedStatus(event.target.value)
                }
                disabled={updatingStatus}
                aria-label={t('officer.statusControlTitle')}
              >
                {STATUS_KEYS.map((status) => {
                  const translation = t(`statuses.${status}`);
                  const label =
                    translation === `statuses.${status}`
                      ? STATUS_FALLBACK_LABELS[status] || status
                      : translation;

                  return (
                    <option key={status} value={status}>
                      {label}
                    </option>
                  );
                })}
              </select>

              <button
                type="button"
                className="cp-btn cp-btn-primary"
                disabled={
                  updatingStatus ||
                  selectedStatus === record.status
                }
                onClick={handleStatusUpdate}
              >
                {updatingStatus
                  ? t('officer.updatingStatusBtn')
                  : t('officer.updateStatusBtn')}
              </button>
            </div>
          </Card>
        </div>
      </div>

      {/* Resident-Officer Communication */}
      <ComplaintCommunication
        complaintId={record.complaint_id}
        role="officer"
        onMessageSent={refreshComplaintRecord}
      />

      {/* Resident Satisfaction Feedback */}
      <OfficerResidentFeedback
        complaintId={record.complaint_id}
      />

      {/* Existing Officer Notes and Status Timeline */}
      <div
        className="cp-grid-2"
        style={{ alignItems: 'start' }}
      >
        <InvestigationNotes
          complaintId={record.complaint_id}
        />

        <ComplaintStatusTimeline
          complaintId={record.complaint_id}
          currentStatus={record.status}
          revision={historyRevision}
        />
      </div>

      {/* Unified AI Intelligence Workspace */}
      <Card
        title={t('officer.aiControlsTitle')}
        subtitle={t('common.disclaimerAiAdvisory')}
        action={
          canAnalyse && (
            <div
              style={{
                display: 'flex',
                gap: 8,
                flexWrap: 'wrap',
              }}
            >
              <button
                type="button"
                className="cp-btn cp-btn-primary cp-btn-sm"
                disabled={aiLoading}
                onClick={() => handleAiRun(false)}
              >
                <BrainCircuit size={15} />
                <span>
                  {aiLoading
                    ? t('common.loading')
                    : aiData
                      ? t('officer.reanalyseBtn')
                      : t('officer.runAiBtn')}
                </span>
              </button>

              <button
                type="button"
                className="cp-btn cp-btn-secondary cp-btn-sm"
                disabled={aiLoading}
                onClick={() => handleAiRun(true)}
              >
                <Download size={14} />
                <span>{t('officer.loadSavedBtn')}</span>
              </button>
            </div>
          )
        }
      >
        <div className="cp-stack-md">
          {!canAnalyse && (
            <Alert variant="warning">
              {t('officer.rejectedNoAi')}
            </Alert>
          )}

          {aiLoading && (
            <Alert variant="info">
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 8,
                }}
              >
                <RefreshCw
                  size={15}
                  className="cp-spin"
                />
                <span>{t('officer.runningAi')}</span>
              </div>
            </Alert>
          )}

          {aiError && (
            <Alert variant="error">{aiError}</Alert>
          )}

          {aiData?._snapshot && (
            <Alert variant={isStale ? 'warning' : 'info'}>
              <strong>{t('officer.snapshotSavedLabel')}</strong>{' '}
              {formatDateTime(aiData._snapshot.saved_at, lang)} —{' '}
              {isStale
                ? t('officer.snapshotStaleWarning')
                : t('officer.snapshotFreshNote')}
            </Alert>
          )}

          {canAnalyse &&
            !aiData &&
            !aiLoading &&
            !aiError && (
              <p
                style={{
                  color: 'var(--text-secondary)',
                  fontSize: 13.5,
                }}
              >
                {t('officer.noAnalysisYet')}
              </p>
            )}

          {aiData && (
            <>
              <div
                className="cp-tabs"
                role="tablist"
                aria-label={t('ai.modules')}
              >
                {tabs.map((tab) => {
                  const Icon = tab.icon;

                  return (
                    <button
                      key={tab.id}
                      type="button"
                      role="tab"
                      aria-selected={activeTab === tab.id}
                      className={`cp-tab ${
                        activeTab === tab.id ? 'active' : ''
                      }`}
                      onClick={() => setActiveTab(tab.id)}
                    >
                      <Icon size={15} />
                      <span>{tab.label}</span>
                    </button>
                  );
                })}
              </div>

              <div>
                {activeTab === 'photo' && (
                  <PhotoIdentifierPanel
                    data={aiData.photo_identifier}
                    record={record}
                  />
                )}

                {activeTab === 'pattern' && (
                  <PatternFinderPanel
                    data={aiData.pattern_finder}
                    record={record}
                    complaintLookup={complaintLookup}
                  />
                )}

                {activeTab === 'root_cause' && (
                  <RootCausePanel
                    data={aiData.root_cause}
                  />
                )}

                {activeTab === 'comeback' && (
                  <ComebackDetectorPanel
                    data={aiData.comeback_detector}
                    complaintLookup={complaintLookup}
                  />
                )}

                {activeTab === 'priority' && (
                  <SmartPriorityPanel
                    data={aiData.smart_priority}
                  />
                )}
              </div>

              {Array.isArray(aiData.limitations) &&
                aiData.limitations.length > 0 && (
                  <div className="cp-card-elevated">
                    <strong
                      style={{
                        fontSize: 12.5,
                        display: 'block',
                        marginBottom: 6,
                      }}
                    >
                      System Limitations
                    </strong>

                    <ul
                      style={{
                        margin: 0,
                        paddingLeft: 18,
                        fontSize: 12,
                        color: 'var(--text-muted)',
                      }}
                    >
                      {aiData.limitations.map((limitation, index) => (
                        <li key={index}>{limitation}</li>
                      ))}
                    </ul>
                  </div>
                )}
            </>
          )}
        </div>
      </Card>
    </div>
  );
}
