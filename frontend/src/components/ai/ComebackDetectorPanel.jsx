import React from 'react';
import { Link } from 'react-router-dom';
import { History, ExternalLink } from 'lucide-react';
import { Card, Alert, EmptyState } from '../ui/Card';
import { CategoryBadge } from '../ui/Badge';
import { useI18n } from '../../i18n';
import { formatDateTime, formatNumber, formatScore } from '../../utils/formatters';

export default function ComebackDetectorPanel({ data, complaintLookup = {} }) {
  const { t, lang, formatAiStatus } = useI18n();

  if (!data) {
    return (
      <Card title={t('ai.comebackTitle')}>
        <p style={{ color: 'var(--text-secondary)' }}>{t('officer.noAnalysisYet')}</p>
      </Card>
    );
  }

  const statusKey = data.recurrence_status || data.status || 'insufficient_evidence';
  const statusBadge =
    statusKey === 'potential_recurrence'
      ? 'cp-badge-high'
      : statusKey === 'possible_ongoing_or_reopened'
        ? 'cp-badge-warning'
        : statusKey === 'no_recurrence_detected'
          ? 'cp-badge-success'
          : 'cp-badge-neutral';

  const candidates = Array.isArray(data.previous_incident_candidates)
    ? data.previous_incident_candidates
    : [];
  const warnings = Array.isArray(data.warnings) ? data.warnings : [];
  const investigation = Array.isArray(data.recommended_investigation)
    ? data.recommended_investigation
    : [];

  return (
    <div className="cp-stack-md">
      <Card title={t('ai.comebackTitle')} subtitle={t('ai.recurrenceStatus')}>
        <div className="cp-stack-md">
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
            <span className={`cp-badge ${statusBadge}`}>
              {formatAiStatus(statusKey)}
            </span>
            {typeof data.threshold === 'number' && (
              <span className="cp-badge cp-badge-neutral">{t('ai.threshold')}: {data.threshold}</span>
            )}
            {data.reason && <span style={{ fontSize: 13, color: 'var(--text-secondary)' }}>{data.reason}</span>}
          </div>

          {candidates.length === 0 ? (
            <EmptyState title={formatAiStatus(statusKey)} description={warnings[0]} icon={History} />
          ) : (
            <div style={{ position: 'relative', paddingLeft: 20, borderLeft: '2px solid var(--border-strong)', display: 'grid', gap: 14 }}>
              {candidates.map((c, idx) => {
                const cid = c.representative_complaint_id;
                const linked = complaintLookup[cid];
                return (
                  <div
                    key={cid || idx}
                    className="cp-card-elevated"
                    style={{ position: 'relative' }}
                  >
                    <div
                      style={{
                        position: 'absolute',
                        left: -27,
                        top: 18,
                        width: 12,
                        height: 12,
                        borderRadius: '50%',
                        background: c.decision === 'potential_recurrence' ? 'var(--color-high)' : 'var(--accent-cyan)',
                        border: '2px solid var(--bg-main)',
                      }}
                    />

                    <div className="cp-flex-between" style={{ marginBottom: 8 }}>
                      <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                        <CategoryBadge category={c.category} />
                        <span className="cp-badge cp-badge-neutral" style={{ textTransform: 'capitalize' }}>
                          {formatAiStatus(c.decision)}
                        </span>
                      </div>
                      <span className="cp-badge cp-badge-teal cp-mono">{formatScore(c.matching_score)}</span>
                    </div>

                    {linked?.title && (
                      <div style={{ fontWeight: 600, marginBottom: 4 }}>{linked.title}</div>
                    )}
                    {linked?.description && (
                      <p style={{ fontSize: 13, color: 'var(--text-secondary)', marginBottom: 8 }}>
                        {linked.description}
                      </p>
                    )}

                    <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', fontSize: 12, color: 'var(--text-secondary)' }}>
                      <span>
                        <strong>{t('ai.closureDate')}:</strong> {formatDateTime(c.previous_resolution_time, lang)}
                      </span>
                      <span>
                        <strong>{t('ai.daysSinceClosure')}:</strong> {formatNumber(c.days_since_resolution, 1)} d
                      </span>
                      <span>
                        <strong>{t('ai.distanceM')}:</strong> {formatNumber(c.geographical_distance_m, 1)} m
                      </span>
                    </div>

                    {Array.isArray(c.supporting_factors) && c.supporting_factors.length > 0 && (
                      <ul style={{ margin: '8px 0 0', paddingLeft: 18, fontSize: 12, color: 'var(--text-muted)' }}>
                        {c.supporting_factors.map((f, i) => (
                          <li key={i}>{f}</li>
                        ))}
                      </ul>
                    )}

                    {cid && (
                      <div style={{ marginTop: 10 }}>
                        <Link
                          to={`/officer/complaints/${cid}?module=comeback`}
                          className="cp-btn cp-btn-secondary cp-btn-sm"
                          style={{ textDecoration: 'none' }}
                        >
                          <ExternalLink size={13} />
                          <span>{t('common.viewDetails')}</span>
                        </Link>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {investigation.length > 0 && (
            <div className="cp-card-elevated">
              <strong style={{ display: 'block', fontSize: 13, marginBottom: 6 }}>
                {t('ai.recommendedInvestigation')}
              </strong>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: 'var(--text-secondary)' }}>
                {investigation.map((step, i) => (
                  <li key={i}>{step}</li>
                ))}
              </ul>
            </div>
          )}

          {warnings.length > 0 && (
            <Alert variant="warning">
              <ul style={{ margin: 0, paddingLeft: 18 }}>
                {warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </Alert>
          )}

          <p className="cp-help">{t('ai.comebackCaveat')}</p>
        </div>
      </Card>
    </div>
  );
}
