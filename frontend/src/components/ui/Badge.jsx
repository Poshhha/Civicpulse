import React from 'react';
import { useI18n } from '../../i18n';

const STATUS_CLASS = {
  submitted: 'cp-badge-cyan',
  under_review: 'cp-badge-warning',
  awaiting_resident_response: 'cp-badge-warning',
  in_progress: 'cp-badge-teal',
  resolved: 'cp-badge-success',
  rejected: 'cp-badge-critical',
};

const PRIORITY_CLASS = {
  low: 'cp-badge-teal',
  medium: 'cp-badge-warning',
  high: 'cp-badge-high',
  critical: 'cp-badge-critical',
  unanalysed: 'cp-badge-neutral',
  outdated: 'cp-badge-warning',
};

export function StatusBadge({ status }) {
  const { formatStatus } = useI18n();
  return <span className={`cp-badge ${STATUS_CLASS[status] || 'cp-badge-neutral'}`}>{formatStatus(status)}</span>;
}

export function PriorityBadge({ level, score, outdated = false }) {
  const { formatPriority, t } = useI18n();
  if (!level) {
    return <span className="cp-badge cp-badge-neutral">{t('priorities.unanalysed')}</span>;
  }
  const cls = PRIORITY_CLASS[level] || 'cp-badge-neutral';
  return (
    <span className={`cp-badge ${cls}`}>
      {formatPriority(level)}
      {typeof score === 'number' && Number.isFinite(score) ? ` · ${score.toFixed(0)}/100` : ''}
      {outdated ? ` (${t('priorities.outdated')})` : ''}
    </span>
  );
}

export function CategoryBadge({ category }) {
  const { formatCategory } = useI18n();
  return <span className="cp-badge cp-badge-neutral">{formatCategory(category)}</span>;
}

export function AnalysisStateBadge({ state }) {
  const { t } = useI18n();
  if (state === 'current') {
    return <span className="cp-badge cp-badge-success">{t('officer.analysisStateCurrent')}</span>;
  }
  if (state === 'outdated') {
    return <span className="cp-badge cp-badge-warning">{t('officer.analysisStateOutdated')}</span>;
  }
  return <span className="cp-badge cp-badge-neutral">{t('officer.analysisStateUnanalysed')}</span>;
}
