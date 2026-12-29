import React, { useMemo } from 'react';
import { Link, useOutletContext } from 'react-router-dom';
import {
  Camera,
  Network,
  SearchCheck,
  History,
  Gauge,
  Radar,
  ArrowRight,
  ShieldAlert,
} from 'lucide-react';
import { Card, StatCard, EmptyState, Alert } from '../../components/ui/Card';
import { PriorityBadge, StatusBadge, AnalysisStateBadge } from '../../components/ui/Badge';
import { useI18n } from '../../i18n';
import { formatDateTime, getSnapshotState } from '../../utils/formatters';

export default function AiIntelligenceHubPage() {
  const { records, snapshots, snapshotMap, complaintLookup, loading, error } = useOutletContext();
  const { t, lang, formatAiStatus } = useI18n();

  const features = [
    {
      title: t('ai.photoTitle'),
      icon: Camera,
      desc: t('ai.photoSummary'),
      actionTo: '/officer/complaints?module=photo',
      actionLabel: t('ai.chooseComplaint'),
    },
    {
      title: t('ai.patternTitle'),
      icon: Network,
      desc: t('ai.patternSummary'),
      actionTo: '/officer/complaints?module=pattern',
      actionLabel: t('ai.chooseComplaint'),
    },
    {
      title: t('ai.rootCauseTitle'),
      icon: SearchCheck,
      desc: t('ai.rootSummary'),
      actionTo: '/officer/complaints?module=root_cause',
      actionLabel: t('ai.chooseComplaint'),
    },
    {
      title: t('ai.comebackTitle'),
      icon: History,
      desc: t('ai.comebackSummary'),
      actionTo: '/officer/complaints?module=comeback',
      actionLabel: t('ai.chooseComplaint'),
    },
    {
      title: t('ai.priorityTitle'),
      icon: Gauge,
      desc: t('ai.prioritySummary'),
      actionTo: '/officer/priority-queue',
      actionLabel: t('nav.priorityQueue'),
    },
    {
      title: t('ai.radarTitle'),
      icon: Radar,
      desc: t('ai.radarSummary'),
      actionTo: '/officer/radar',
      actionLabel: t('nav.civicRiskRadar'),
    },
  ];

  const stats = useMemo(() => {
    let current = 0;
    let outdated = 0;
    let unanalysed = 0;
    let reviewRequired = 0;
    records.forEach((r) => {
      if (r.status === 'rejected') return;
      const st = getSnapshotState(r, snapshotMap);
      if (st.state === 'current') current += 1;
      else if (st.state === 'outdated') outdated += 1;
      else unanalysed += 1;
      if (st.snapshot?.review_required) reviewRequired += 1;
    });
    return { current, outdated, unanalysed, reviewRequired };
  }, [records, snapshotMap]);

  return (
    <div className="cp-stack-lg">
      {error && <Alert variant="error">{error}</Alert>}

      <Card title={t('officer.aiHubTitle')} subtitle={t('officer.aiHubSubtitle')}>
        <div className="cp-kpi-grid">
          <StatCard label={t('officer.analysisStateCurrent')} value={stats.current} icon={SearchCheck} accentColor="#22c55e" />
          <StatCard label={t('officer.analysisStateOutdated')} value={stats.outdated} icon={History} accentColor="#f59e0b" />
          <StatCard label={t('officer.analysisStateUnanalysed')} value={stats.unanalysed} icon={Camera} />
          <StatCard label={t('officer.reviewRequiredTitle')} value={stats.reviewRequired} icon={ShieldAlert} accentColor="#22d3ee" />
        </div>
      </Card>

      <div className="cp-grid-3">
        {features.map((f) => {
          const Icon = f.icon;
          return (
            <Card key={f.title}>
              <div className="cp-stack-sm" style={{ height: '100%', justifyContent: 'space-between' }}>
                <div className="cp-stack-sm">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <span className="cp-kpi-icon">
                      <Icon size={18} />
                    </span>
                    <h3 style={{ fontSize: 16 }}>{f.title}</h3>
                  </div>
                  <p style={{ fontSize: 13, color: 'var(--text-secondary)', lineHeight: 1.55 }}>{f.desc}</p>
                </div>
                <div style={{ paddingTop: 6 }}>
                  <Link to={f.actionTo} className="cp-btn cp-btn-secondary cp-btn-sm" style={{ textDecoration: 'none' }}>
                    <span>{f.actionLabel}</span>
                    <ArrowRight size={13} />
                  </Link>
                </div>
              </div>
            </Card>
          );
        })}
      </div>

      <Card title={t('officer.recentSnapshotsTitle')}>
        {loading ? <p role="status">{t('common.loading')}</p> : snapshots.length === 0 ? (
          <EmptyState title={t('common.noData')} />
        ) : (
          <div className="cp-stack-sm">
            {snapshots.slice(0, 8).map((s) => {
              const rec = complaintLookup[s.complaint_id];
              if (!rec) return null;
              return (
                <Link
                  key={s.complaint_id}
                  to={`/officer/complaints/${s.complaint_id}`}
                  className="cp-card-elevated"
                  style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, textDecoration: 'none', color: 'inherit', flexWrap: 'wrap' }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontWeight: 600 }}>{rec.title}</div>
                    <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 3 }}>
                      {t('officer.snapshotSaved', { date: formatDateTime(s.saved_at, lang) })} · {t('ai.rootCauseTitle')}: {formatAiStatus(s.root_cause_status)} · {t('ai.comebackTitle')}: {formatAiStatus(s.comeback_status)}
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                    <StatusBadge status={rec.status} />
                    <PriorityBadge level={s.priority_level} score={s.priority_score} outdated={s.outdated} />
                    <AnalysisStateBadge state={s.outdated ? 'outdated' : 'current'} />
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </Card>
    </div>
  );
}
