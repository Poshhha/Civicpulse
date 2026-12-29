import ComplaintCommunication from '../../components/complaints/ComplaintCommunication';
import OfficerResidentFeedback from '../../components/complaints/OfficerResidentFeedback';
import { Findings, Review, downloadReport } from './Investigation';
import React, { useEffect, useRef, useState } from 'react';
import { Link, useOutletContext, useParams, useSearchParams } from 'react-router-dom';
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
import { StatusBadge, CategoryBadge, PriorityBadge } from '../../components/ui/Badge';
import PhotoViewer from '../../components/ui/PhotoViewer';
import ComplaintMiniMap from '../../components/maps/ComplaintMiniMap';
import ComplaintStatusTimeline from '../../components/complaints/ComplaintStatusTimeline';
import InvestigationNotes from '../../components/complaints/InvestigationNotes';
import PhotoIdentifierPanel from '../../components/ai/PhotoIdentifierPanel';
import PatternFinderPanel from '../../components/ai/PatternFinderPanel';
import RootCausePanel from '../../components/ai/RootCausePanel';
import ComebackDetectorPanel from '../../components/ai/ComebackDetectorPanel';
import SmartPriorityPanel from '../../components/ai/SmartPriorityPanel';
import { useI18n } from '../../i18n';
import { useToast } from '../../context/ToastContext';
import { STATUS_KEYS, formatDateTime } from '../../utils/formatters';

export default function OfficerComplaintDetailPage() {
  const { complaintId } = useParams();
  return <OfficerComplaintDetail key={complaintId} complaintId={complaintId} />;
}

function OfficerComplaintDetail({ complaintId }) {
  const { complaintLookup, snapshotMap, refresh: refreshWorkspace } = useOutletContext();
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
  const [params, setParams] = useSearchParams();
  const requested = params.get('module');
  const activeTab = ['pattern', 'root_cause', 'comeback', 'priority', 'radar'].includes(requested) ? requested : 'photo';
  const analysisRef = useRef(null);

  useEffect(() => {
    if (requested && !loading) analysisRef.current?.scrollIntoView({ block: 'start' });
  }, [requested, loading]);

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
        // Automatically check for an existing saved snapshot without running inference
        return fetchSavedComplaintIntelligence(complaintId, controller.signal)
          .then((saved) => {
            if (!controller.signal.aborted) setAiData(saved);
          })
          .catch((err) => {
            if (!controller.signal.aborted && err.status !== 404) setAiError(err.message);
          });
      })
      .catch((err) => {
        if (!controller.signal.aborted) setError(err.message || 'Unable to load complaint.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => {
      controller.abort();
      aiController.current?.abort();
    };
  }, [complaintId]);

  async function handleStatusUpdate() {
    if (!record || !selectedStatus || selectedStatus === record.status) return;
    setUpdatingStatus(true);
    try {
      const res = await updateComplaintStatus(record.complaint_id, selectedStatus);
      setRecord(res.complaint);
      setSelectedStatus(res.complaint.status);
      setHistoryRevision((revision) => revision + 1);
      notify(t(res.changed === false ? 'activity.statusUnchanged' : 'officer.statusUpdatedMsg'), 'success');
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
      const res = loadSavedOnly
        ? await fetchSavedComplaintIntelligence(record.complaint_id, active.signal)
        : await fetchComplaintIntelligence(record.complaint_id, active.signal);
      if (!active.signal.aborted) {
        setAiData(res);
        if (!loadSavedOnly) {
          await refreshWorkspace();
        }
      }
    } catch (err) {
      if (!active.signal.aborted) {
        setAiError(err.message || 'AI analysis unavailable.');
      }
    } finally {
      if (!active.signal.aborted) setAiLoading(false);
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
        <Link to="/officer/complaints" className="cp-btn cp-btn-secondary cp-btn-sm" style={{ width: 'fit-content', textDecoration: 'none' }}>
          <ArrowLeft size={14} />
          <span>{t('nav.complaintManagement')}</span>
        </Link>
        <Alert variant="error">{error || t('common.notAvailable')}</Alert>
      </div>
    );
  }

  const live = ['resident_submission', 'municipal_record', 'synthetic'].includes(record.data_origin);
  const canAnalyse = live && record.status !== 'rejected';
  const savedPriority = aiData?.smart_priority;
  const meta = aiData?._snapshot;
  const summary = snapshotMap[complaintId];
  const isStale = Boolean(meta && (meta.outdated || meta.record_changed
    || record.updated_at !== meta.record_updated_at
    || (summary && (summary.outdated || Date.parse(summary.saved_at) > Date.parse(meta.saved_at)))
    || (complaintLookup[complaintId] && Date.parse(complaintLookup[complaintId].updated_at) > Date.parse(meta.record_updated_at))
    || (record.status !== 'resolved' && Date.now() - Date.parse(meta.saved_at) >= 86400000)));

  const tabs = [
    { id: 'photo', label: t('ai.photoTitle'), icon: Camera },
    { id: 'pattern', label: t('ai.patternTitle'), icon: Network },
    { id: 'root_cause', label: t('ai.rootCauseTitle'), icon: SearchCheck },
    { id: 'comeback', label: t('ai.comebackTitle'), icon: History },
    { id: 'radar', label: t('nav.civicRiskRadar'), icon: Radar },
    { id: 'priority', label: t('ai.priorityTitle'), icon: Gauge },
  ];

  return (
    <div className="cp-stack-lg">
      {/* Top Breadcrumb */}
      <div className="cp-flex-between">
        <Link to="/officer/complaints" className="cp-btn cp-btn-secondary cp-btn-sm" style={{ textDecoration: 'none' }}>
          <ArrowLeft size={14} />
          <span>{t('nav.complaintManagement')}</span>
        </Link>

        <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
          <Link to="/officer/radar" className="cp-btn cp-btn-secondary cp-btn-sm" style={{ textDecoration: 'none' }}>
            <Radar size={14} />
            <span>{t('nav.civicRiskRadar')}</span>
          </Link>
          <span className="cp-mono" style={{ color: 'var(--text-secondary)' }}>
            {record.complaint_id}
          </span>
        </div>
      </div>

      {/* Complaint Header */}
      <Card>
        <div className="cp-flex-between" style={{ marginBottom: 12 }}>
          <div className="cp-stack-sm" style={{ gap: 8 }}>
            <h2 style={{ fontSize: 22 }}>{record.title}</h2> {['anonymous','identity_protected'].includes(record.reporting_mode) && <span className="cp-badge">{t(record.reporting_mode === 'anonymous' ? 'privacy.anonymous' : 'privacy.protected')}</span>}
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
              <CategoryBadge category={record.category} />
              <StatusBadge status={record.status} />
              <PriorityBadge
                level={savedPriority?.status === 'review_required' ? savedPriority.level : null}
                score={null}
                outdated={isStale}
              />
              <span className="cp-badge cp-badge-neutral">
                {formatRegion(record.region)} {record.council ? `· ${record.council}` : ''}
              </span>
            </div>
          </div>
        </div>

        <p style={{ fontSize: 14.5, lineHeight: 1.65, color: 'var(--text-primary)' }}>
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
          <span><strong>{t('resident.submittedOn')}:</strong> {formatDateTime(record.created_at, lang)}</span>
          <span><strong>{t('resident.lastUpdated')}:</strong> {formatDateTime(record.updated_at, lang)}</span>
          {record.resolved_at && (
            <span><strong>{t('resident.resolvedOn')}:</strong> {formatDateTime(record.resolved_at, lang)}</span>
          )}

        </div>
      </Card>

      {/* Evidence + Officer Actions Grid */}
      <div className="cp-grid-2" style={{ alignItems: 'start' }}>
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
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13.5 }}>
                  <MapPin size={15} style={{ color: 'var(--accent-cyan)', flexShrink: 0 }} />
                  <span>{record.address}</span>
                </div>
              )}
              {record.latitude != null && record.longitude != null ? (
                <>
                  <ComplaintMiniMap latitude={record.latitude} longitude={record.longitude} title={record.title} height={210} />
                  <span className="cp-mono" style={{ color: 'var(--text-muted)' }}>
                    {record.latitude}, {record.longitude}
                  </span>
                </>
              ) : (
                <Alert variant="warning">{t('officer.coordsUnavailable')}</Alert>
              )}
            </div>
          </Card>

          <Card title={t('officer.statusControlTitle')}>
            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
              <select
                className="cp-select"
                style={{ flex: 1, minWidth: 180 }}
                value={selectedStatus}
                onChange={(e) => setSelectedStatus(e.target.value)}
                disabled={updatingStatus}
                aria-label={t('officer.statusControlTitle')}
              >
                {STATUS_KEYS.map((k) => (
                  <option key={k} value={k}>{t(`statuses.${k}`)}</option>
                ))}
              </select>
              <button
                type="button"
                className="cp-btn cp-btn-primary"
                disabled={aiLoading || updatingStatus || selectedStatus === record.status}
                onClick={handleStatusUpdate}
              >
                {updatingStatus ? t('officer.updatingStatusBtn') : t('officer.updateStatusBtn')}
              </button>
            </div>
          </Card>

        </div>
      </div>

      {record.data_origin === 'synthetic' && (
        <Alert variant="warning">
          <strong>Synthetic / Demo Record:</strong> This complaint is excluded from live operational statistics and genuine complaint candidate pools. External council referrals are disabled.
        </Alert>
      )}
      <div ref={analysisRef} style={{ scrollMarginTop: 84 }} />
      <Card
        title={lang==='ms'?'Laporan siasatan':'Investigation report'}
        subtitle={t('common.disclaimerAiAdvisory')}
        action={
          canAnalyse && (
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <button
                type="button"
                className="cp-btn cp-btn-primary cp-btn-sm"
                disabled={aiLoading || updatingStatus}
                onClick={() => handleAiRun(false)}
              >
                <BrainCircuit size={15} />
                <span>{aiLoading ? t('common.loading') : aiData ? t('officer.reanalyseBtn') : t('officer.runAiBtn')}</span>
              </button>
              <button
                type="button"
                className="cp-btn cp-btn-secondary cp-btn-sm"
                disabled={aiLoading || updatingStatus}
                hidden={!aiData}
                onClick={() => downloadReport(complaintId).catch(e=>setAiError(e.message))}
              >
                <Download size={14} />
                <span>PDF</span>
              </button>
            </div>
          )
        }
      >
        <div className="cp-stack-md">
          {!canAnalyse && <Alert variant="warning">{t('officer.rejectedNoAi')}</Alert>}

          {aiLoading && (
            <Alert variant="info">
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <RefreshCw size={15} className="cp-spin" />
                <span>{t('officer.runningAi')}</span>
              </div>
            </Alert>
          )}

          {aiError && <Alert variant="error">{aiError}</Alert>}

          {aiData?._snapshot && isStale && (
            <Alert variant={isStale ? 'warning' : 'info'}>
              {t('officer.snapshotStaleWarning')}
            </Alert>
          )}

          {requested && !aiData && <strong>{tabs.find(tab => tab.id === activeTab)?.label}</strong>}
          {canAnalyse && !aiData && !aiLoading && !aiError && (
            <p style={{ color: 'var(--text-secondary)', fontSize: 13.5 }}>{t('officer.noAnalysisYet')}</p>
          )}

          {aiData && (
            <>
              <Findings data={aiData} lookup={complaintLookup}/>
              <details className="review" open={!!requested || undefined}>
                <summary className="cp-btn cp-btn-secondary">{lang==='ms'?'Lihat laporan AI terperinci':'View Detailed AI Report'}</summary>
              <div className="cp-tabs"  role="tablist" aria-label={t('ai.modules')}>
                {tabs.map((tab) => {
                  const Icon = tab.icon;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      role="tab"
                      aria-selected={activeTab === tab.id}
                      className={`cp-tab ${activeTab === tab.id ? 'active' : ''}`}
                      onClick={() => setParams({ module: tab.id }, { replace: true })}
                    >
                      <Icon size={15} />
                      <span>{tab.label}</span>
                    </button>
                  );
                })}
              </div>

              <div>
                {activeTab === 'radar' && <><Link to="/officer/radar">{t('nav.civicRiskRadar')}</Link>
                  <pre>{JSON.stringify(aiData.risk_radar,null,2)}</pre></>}
                {activeTab === 'photo' && <PhotoIdentifierPanel data={aiData.photo_identifier} record={record} />}
                {activeTab === 'pattern' && (
                  <PatternFinderPanel
                    data={aiData.pattern_finder}
                    record={record}
                    complaintLookup={complaintLookup}
                  />
                )}
                {activeTab === 'root_cause' && <RootCausePanel data={aiData.root_cause} />}
                {activeTab === 'comeback' && (
                  <ComebackDetectorPanel data={aiData.comeback_detector} complaintLookup={complaintLookup} />
                )}
                {activeTab === 'priority' && <SmartPriorityPanel record={record} data={aiData.smart_priority} />}
              </div>

              {Array.isArray(aiData.limitations) && aiData.limitations.length > 0 && (
                <details className="cp-card-elevated">
                  <summary>{t('ai.limitations')}</summary>
                  <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12, color: 'var(--text-muted)' }}>
                    {aiData.limitations.map((l, i) => (
                      <li key={i}>{l}</li>
                    ))}
                  </ul>
                </details>
              )}
              </details>
            </>
          )}
        </div>
      </Card>
      {canAnalyse && <Review record={record} aiData={aiData} fresh={!!meta && !isStale && !aiLoading}
        onChange={async row=>{
          setRecord(row);
          setSelectedStatus(row.status);
          setHistoryRevision(v=>v+1);
          await refreshWorkspace();
        }}/>}

      {record.data_origin !== 'synthetic' && record.reporting_mode !== 'anonymous' && !record.is_anonymous && (
        <>
          <ComplaintCommunication key={record.complaint_id} complaintId={record.complaint_id} role="officer"
            onMessageSent={async () => {
              const updated = await fetchComplaint(record.complaint_id);
              setRecord(updated);
              setSelectedStatus(updated.status);
              setHistoryRevision(v => v + 1);
              await refreshWorkspace();
            }} />
          <OfficerResidentFeedback complaintId={record.complaint_id} />
        </>
      )}
      <div className="cp-grid-2" style={{ alignItems: 'start' }}>
        <InvestigationNotes complaintId={record.complaint_id} />
        <ComplaintStatusTimeline complaintId={record.complaint_id} currentStatus={record.status} revision={historyRevision} />
      </div>

    </div>
  );
}
