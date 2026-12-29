import React, { useMemo, useState } from 'react';
import { Link, useOutletContext } from 'react-router-dom';
import { ExternalLink, Flame, Clock } from 'lucide-react';
import { Card, EmptyState, Skeleton, Alert } from '../../components/ui/Card';
import { StatusBadge, PriorityBadge, CategoryBadge, AnalysisStateBadge } from '../../components/ui/Badge';
import { useI18n } from '../../i18n';
import {
  CATEGORY_KEYS,
  formatDateTime,
  formatDurationHours,
  getSnapshotState,
  hoursWaiting,
  isActiveStatus,
} from '../../utils/formatters';

export default function PriorityQueuePage() {
  const { records: allRecords, snapshotMap, loading, error } = useOutletContext();
  const records = useMemo(() => allRecords.filter(r=>r.data_origin !== 'synthetic'), [allRecords]);
  const { t, lang, formatRegion } = useI18n();

  const [levelFilter, setLevelFilter] = useState('all');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [regionFilter, setRegionFilter] = useState('all');

  const { ranked, pendingOrOutdated, totalActive } = useMemo(() => {
    const activeRecords = records.filter((r) => isActiveStatus(r.status));
    const filtered = activeRecords.filter((r) => {
      if (categoryFilter !== 'all' && r.category !== categoryFilter) return false;
      if (statusFilter !== 'all' && r.status !== statusFilter) return false;
      if (regionFilter !== 'all' && (r.region || '') !== regionFilter) return false;
      return true;
    });

    const scored = [];
    const others = [];

    filtered.forEach((r) => {
      const snapInfo = getSnapshotState(r, snapshotMap);
      if (
        snapInfo.state === 'current' &&
        typeof snapInfo.snapshot?.priority_score === 'number' &&
        snapInfo.snapshot?.priority_level
      ) {
        if (levelFilter === 'all' || snapInfo.snapshot.priority_level === levelFilter) {
          scored.push({ record: r, snapInfo });
        }
      } else if (levelFilter === 'all') {
        others.push({ record: r, snapInfo });
      }
    });

    scored.sort((a, b) => b.snapInfo.snapshot.priority_score - a.snapInfo.snapshot.priority_score
      || Date.parse(b.snapInfo.snapshot.saved_at) - Date.parse(a.snapInfo.snapshot.saved_at));
    return {
      ranked: scored,
      pendingOrOutdated: others,
      totalActive: activeRecords.length,
    };
  }, [records, snapshotMap, levelFilter, categoryFilter, statusFilter, regionFilter]);

  return (
    <div className="cp-stack-lg">
      {error && <Alert variant="error">{error}</Alert>}

      <Card
        title={t('officer.priorityQueueTitle')}
        subtitle={t('officer.priorityQueueSubtitle')}
        action={
          <span className="cp-badge cp-badge-cyan">
            {t('officer.priorityAnalysedCount', {
              analysed: records.filter((r) => isActiveStatus(r.status) && getSnapshotState(r, snapshotMap).state === 'current' && typeof snapshotMap[r.complaint_id]?.priority_score === 'number').length,
              total: totalActive,
            })}
          </span>
        }
      >
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 12 }}>
          <div className="cp-field">
            <label className="cp-label" htmlFor="pq-level">{t('officer.filterPriority')}</label>
            <select id="pq-level" className="cp-select" value={levelFilter} onChange={(e) => setLevelFilter(e.target.value)}>
              <option value="all">{t('common.all')}</option>
              <option value="critical">{t('priorities.critical')}</option>
              <option value="high">{t('priorities.high')}</option>
              <option value="medium">{t('priorities.medium')}</option>
              <option value="low">{t('priorities.low')}</option>
            </select>
          </div>
          <div className="cp-field">
            <label className="cp-label" htmlFor="pq-cat">{t('officer.filterCategory')}</label>
            <select id="pq-cat" className="cp-select" value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)}>
              <option value="all">{t('common.all')}</option>
              {CATEGORY_KEYS.map((k) => <option key={k} value={k}>{t(`categories.${k}`)}</option>)}
            </select>
          </div>
          <div className="cp-field">
            <label className="cp-label" htmlFor="pq-st">{t('officer.filterStatus')}</label>
            <select id="pq-st" className="cp-select" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="all">{t('common.all')}</option>
              <option value="submitted">{t('statuses.submitted')}</option>
              <option value="under_review">{t('statuses.under_review')}</option>
              <option value="awaiting_resident_response">{t('statuses.awaiting_resident_response')}</option>
              <option value="in_progress">{t('statuses.in_progress')}</option>
            </select>
          </div>
          <div className="cp-field">
            <label className="cp-label" htmlFor="pq-reg">{t('officer.filterRegion')}</label>
            <select id="pq-reg" className="cp-select" value={regionFilter} onChange={(e) => setRegionFilter(e.target.value)}>
              <option value="all">{t('common.all')}</option>
              <option value="island">{t('regions.island')}</option>
              <option value="mainland">{t('regions.mainland')}</option>
            </select>
          </div>
        </div>
      </Card>

      <Alert variant="info">{t('ai.priorityCaveat')}</Alert>

      {loading ? (
        <Skeleton height={220} />
      ) : ranked.length === 0 ? (
        <EmptyState title={t('common.noData')} icon={Flame} />
      ) : (
        <div className="cp-table-wrap">
          <table className="cp-table cp-queue">
            <thead>
              <tr>
                <th>#</th>
                <th>{t('resident.complaintTitle')}</th>
                <th>{t('ai.savedScore')}</th>
                <th>{t('officer.filterStatus')}</th>
                <th>{t('ai.liveWait')}</th>
                <th>{t('officer.filterRegion')}</th>
                <th>{t('officer.filterAnalysis')}</th>
                <th>{t('common.viewDetails')}</th>
              </tr>
            </thead>
            <tbody>
              {ranked.map(({ record: r, snapInfo }, idx) => (
                <tr key={r.complaint_id}>
                  <td>{idx + 1}</td>
                  <td>
                    <div style={{ fontWeight: 600 }}>{r.title}</div>
                    <div style={{ display: 'flex', gap: 6, marginTop: 4, alignItems: 'center' }}>
                      <CategoryBadge category={r.category} />
                      <span className="cp-mono" style={{ color: 'var(--text-muted)' }}>
                        {String(r.complaint_id).slice(0, 8)}…
                      </span>
                    </div>
                  </td>
                  <td>
                    <PriorityBadge level={snapInfo.snapshot.priority_level} score={snapInfo.snapshot.priority_score} />
                  </td>
                  <td><StatusBadge status={r.status} /></td>
                  <td style={{ fontSize: 12.5 }}>
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                      <Clock size={13} />
                      {formatDurationHours(hoursWaiting(r.created_at), lang)}
                    </span>
                  </td>
                  <td style={{ fontSize: 12.5 }}>{formatRegion(r.region)}</td>
                  <td style={{ fontSize: 12 }}>
                    <AnalysisStateBadge state={snapInfo.state} />
                    <div style={{ color: 'var(--text-muted)', marginTop: 3 }}>
                      {formatDateTime(snapInfo.snapshot.saved_at, lang)}
                    </div>
                  </td>
                  <td>
                    <Link
                      to={`/officer/complaints/${r.complaint_id}?module=priority`}
                      className="cp-btn cp-btn-primary cp-btn-sm"
                      style={{ textDecoration: 'none' }}
                    >
                      <ExternalLink size={13} />
                      <span>{t('common.viewDetails')}</span>
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {pendingOrOutdated.length > 0 && (
        <Card title={t('officer.priorityUnanalysedSection')}>
          <div className="cp-stack-sm">
            {pendingOrOutdated.map(({ record: r, snapInfo }) => (
              <div key={r.complaint_id} className="cp-card-elevated cp-flex-between">
                <div>
                  <div style={{ fontWeight: 600, fontSize: 14 }}>{r.title}</div>
                  <div style={{ display: 'flex', gap: 8, marginTop: 4, flexWrap: 'wrap', alignItems: 'center' }}>
                    <CategoryBadge category={r.category} />
                    <StatusBadge status={r.status} />
                    <AnalysisStateBadge state={snapInfo.state} />
                    <span>{t('ai.liveWait')} {formatDurationHours(hoursWaiting(r.created_at), lang)}</span>
                    {snapInfo.snapshot && <span>{t('ai.savedScore')} {snapInfo.snapshot.priority_score ?? '-'} ({formatDateTime(snapInfo.snapshot.saved_at, lang)})</span>}
                  </div>
                </div>
                <Link
                  to={`/officer/complaints/${r.complaint_id}?module=priority`}
                  className="cp-btn cp-btn-secondary cp-btn-sm"
                  style={{ textDecoration: 'none' }}
                >
                  <span>{t('officer.reanalyseAction')}</span>
                </Link>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
