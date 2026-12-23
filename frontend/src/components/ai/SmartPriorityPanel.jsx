import React from 'react';
import { Gauge, AlertTriangle, Clock } from 'lucide-react';
import { Card, Alert } from '../ui/Card';
import { PriorityBadge } from '../ui/Badge';
import { useI18n } from '../../i18n';
import { formatDateTime, formatDurationHours, hoursWaiting, isActiveStatus, formatNumber } from '../../utils/formatters';

const LEVEL_COLORS = {
  low: 'var(--accent-teal)',
  medium: 'var(--color-warning)',
  high: 'var(--color-high)',
  critical: 'var(--color-critical)',
};

export default function SmartPriorityPanel({ data, record }) {
  const { t, lang, formatAiStatus } = useI18n();

  if (!data) {
    return (
      <Card title={t('ai.priorityTitle')}>
        <p style={{ color: 'var(--text-secondary)' }}>{t('officer.noAnalysisYet')}</p>
      </Card>
    );
  }

  if (data.status !== 'review_required' || !data.level) {
    return (
      <Card title={t('ai.priorityTitle')}>
        <Alert variant="info">
          <strong>{formatAiStatus(data.status)}</strong>
          {data.reason ? ` — ${data.reason}` : ''}
        </Alert>
      </Card>
    );
  }

  const score = typeof data.score === 'number' ? data.score : 0;
  const components = Object.entries(data.score_components || {});
  const safetySignals = Array.isArray(data.reported_safety_signals) ? data.reported_safety_signals : [];
  const impactSignals = Array.isArray(data.reported_impact_signals) ? data.reported_impact_signals : [];
  const limitations = Array.isArray(data.limitations) ? data.limitations : [];

  return (
    <div className="cp-stack-md">
      <Card title={t('ai.priorityTitle')} subtitle={t('ai.priorityCaveat')}>
        <div className="cp-stack-md">
          {/* Score Header */}
          <div className="cp-card-elevated cp-stack-sm">
            <div className="cp-flex-between">
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <Gauge size={22} style={{ color: LEVEL_COLORS[data.level] || 'var(--accent-cyan)' }} />
                <div>
                  <div style={{ fontSize: 12, color: 'var(--text-secondary)' }}>{t('ai.savedScore')}</div>
                  <div style={{ fontSize: 28, fontWeight: 800 }}>
                    {score.toFixed(1)} <span style={{ fontSize: 14, color: 'var(--text-muted)' }}>/ 100</span>
                  </div>
                </div>
              </div>
              <PriorityBadge level={data.level} score={score} />
            </div>

            <div className="cp-bar-track" style={{ height: 10 }}>
              <div
                className="cp-bar-fill"
                style={{
                  width: `${Math.min(100, Math.max(0, score))}%`,
                  background: LEVEL_COLORS[data.level] || 'var(--accent-cyan)',
                }}
              />
            </div>

            <div style={{ display: 'flex', gap: 20, flexWrap: 'wrap', fontSize: 12.5, color: 'var(--text-secondary)' }}>
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                <Clock size={14} />
                <strong>{t('ai.waitingHours')}:</strong> {formatNumber(data.waiting_hours, 1)} h
              </span>
              {isActiveStatus(record.status) && (
                <span><strong>{t('ai.liveWait')}</strong> {formatDurationHours(hoursWaiting(record.created_at), lang)}</span>
              )}
              {data.as_of && (
                <span>
                  {t('common.asOf', { date: formatDateTime(data.as_of, lang) })}
                </span>
              )}
            </div>
          </div>

          {data.recommendation && (
            <Alert variant={data.level === 'critical' ? 'error' : data.level === 'high' ? 'warning' : 'info'}>
              <strong>{t('ai.recommendedAction')}:</strong> {data.recommendation}
            </Alert>
          )}

          <div className="cp-grid-2">
            <div className="cp-card-elevated">
              <h4 style={{ fontSize: 13, marginBottom: 8, display: 'flex', alignItems: 'center', gap: 6 }}>
                <AlertTriangle size={14} style={{ color: 'var(--color-high)' }} />
                <span>{t('ai.safetySignals')}</span>
              </h4>
              {safetySignals.length > 0 ? (
                <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: 'var(--text-secondary)' }}>
                  {safetySignals.map((s, i) => (
                    <li key={i}>{s}</li>
                  ))}
                </ul>
              ) : (
                <p className="cp-help">{t('ai.noSignals')}</p>
              )}
            </div>

            <div className="cp-card-elevated">
              <h4 style={{ fontSize: 13, marginBottom: 8 }}>{t('ai.impactSignals')}</h4>
              {impactSignals.length > 0 ? (
                <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: 'var(--text-secondary)' }}>
                  {impactSignals.map((s, i) => (
                    <li key={i}>{s}</li>
                  ))}
                </ul>
              ) : (
                <p className="cp-help">{t('ai.noSignals')}</p>
              )}
            </div>
          </div>

          {data.benchmark && (
            <Alert variant="info">
              <strong>{t('officer.nycSectionTitle')}:</strong>{' '}
              {t('ai.waitingBenchmark', {
                median: formatNumber(data.benchmark.p50_hours, 1),
                p90: formatNumber(data.benchmark.p90_hours, 1),
                count: data.benchmark.n,
              })}
            </Alert>
          )}

          <details className="cp-card-elevated">
            <summary style={{ cursor: 'pointer', fontWeight: 600, fontSize: 13.5 }}>
              {t('ai.scoreBreakdown')}
            </summary>
            <div style={{ marginTop: 12, display: 'grid', gap: 8 }}>
              {components.map(([k, v]) => (
                <div key={k} className="cp-flex-between" style={{ fontSize: 13 }}>
                  <span style={{ textTransform: 'capitalize', color: 'var(--text-secondary)' }}>
                    {k.replaceAll('_', ' ')}
                  </span>
                  <span className="cp-mono">{formatNumber(v, 2)} pts</span>
                </div>
              ))}
              {limitations.length > 0 && (
                <ul style={{ margin: '8px 0 0', paddingLeft: 18, fontSize: 12, color: 'var(--text-muted)' }}>
                  {limitations.map((l, i) => (
                    <li key={i}>{l}</li>
                  ))}
                </ul>
              )}
            </div>
          </details>
        </div>
      </Card>
    </div>
  );
}
