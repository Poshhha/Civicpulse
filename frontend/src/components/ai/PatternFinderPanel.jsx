import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { Network, Table2, ExternalLink } from 'lucide-react';
import { Card, Alert, EmptyState } from '../ui/Card';
import { CategoryBadge } from '../ui/Badge';
import { useI18n } from '../../i18n';
import { formatDateTime, formatNumber, formatScore } from '../../utils/formatters';

function RelationshipGraph({ record, matches, titleMap, formatCategory, t }) {
  const width = 620;
  const height = 340;
  const cx = width / 2;
  const cy = height / 2;
  const radius = Math.min(125, 85 + matches.length * 6);

  return (
    <div
      className="cp-card-elevated"
      style={{ overflowX: 'auto', padding: 12, background: '#070e18' }}
    >
      <svg
        viewBox={`0 0 ${width} ${height}`}
        style={{ width: '100%', maxWidth: 680, height: 'auto', display: 'block', margin: '0 auto' }}
        role="img"
        aria-label={t('ai.graphView')}
      >
        {/* Edges from center to actual matched complaints */}
        {matches.map((m, idx) => {
          const angle = (2 * Math.PI * idx) / matches.length - Math.PI / 2;
          const nx = cx + radius * Math.cos(angle);
          const ny = cy + radius * Math.sin(angle);
          const score = typeof m.matching_score === 'number' ? m.matching_score : 0;
          return (
            <g key={`edge-${m.complaint?.complaint_id || idx}`}>
              <line
                x1={cx}
                y1={cy}
                x2={nx}
                y2={ny}
                stroke="#22D3EE"
                strokeOpacity={0.35 + 0.55 * score}
                strokeWidth={1.5 + score * 2}
              />
              <rect
                x={(cx + nx) / 2 - 22}
                y={(cy + ny) / 2 - 10}
                width="44"
                height="20"
                rx="6"
                fill="#111E2E"
                stroke="#25364A"
              />
              <text
                x={(cx + nx) / 2}
                y={(cy + ny) / 2 + 4}
                textAnchor="middle"
                fill="#22D3EE"
                fontSize="10.5"
                fontWeight="700"
              >
                {score.toFixed(2)}
              </text>
            </g>
          );
        })}

        {/* Central Selected Complaint Node */}
        <circle cx={cx} cy={cy} r="28" fill="#172638" stroke="#22D3EE" strokeWidth="2.5" />
        <text x={cx} y={cy - 2} textAnchor="middle" fill="#F1F5F9" fontSize="10" fontWeight="700">
          {t('ai.selectedNode')}
        </text>
        <text x={cx} y={cy + 12} textAnchor="middle" fill="#14B8A6" fontSize="9.5" fontWeight="600">
          {formatCategory(record.category)}
        </text>

        {/* Related Nodes */}
        {matches.map((m, idx) => {
          const angle = (2 * Math.PI * idx) / matches.length - Math.PI / 2;
          const nx = cx + radius * Math.cos(angle);
          const ny = cy + radius * Math.sin(angle);
          const cid = m.complaint?.complaint_id;
          const shortTitle = titleMap?.[cid]?.title || formatCategory(m.complaint?.category);
          const label = shortTitle.length > 22 ? `${shortTitle.slice(0, 20)}…` : shortTitle;
          return (
            <g key={`node-${cid || idx}`}>
              <circle cx={nx} cy={ny} r="20" fill="#111E2E" stroke="#14B8A6" strokeWidth="2" />
              <text x={nx} y={ny + 3.5} textAnchor="middle" fill="#F1F5F9" fontSize="10" fontWeight="700">
                #{idx + 1}
              </text>
              <text
                x={nx}
                y={ny + (Math.sin(angle) >= 0 ? 34 : -26)}
                textAnchor="middle"
                fill="#CBD5E1"
                fontSize="10.5"
                fontWeight="600"
              >
                {label}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export default function PatternFinderPanel({ data, record, complaintLookup = {} }) {
  const { t, lang, formatCategory, formatAiStatus } = useI18n();
  const [view, setView] = useState('graph');

  if (!data) {
    return (
      <Card title={t('ai.patternTitle')}>
        <p style={{ color: 'var(--text-secondary)' }}>{t('officer.noAnalysisYet')}</p>
      </Card>
    );
  }

  const matches = Array.isArray(data.related_complaints) ? data.related_complaints : [];
  const warnings = Array.isArray(data.warnings) ? data.warnings : [];

  return (
    <div className="cp-stack-md">
      <Card
        title={t('ai.patternTitle')}
        subtitle={
          matches.length > 0
            ? t('ai.relatedCount', {
                count: matches.length,
                threshold: typeof data.threshold === 'number' ? data.threshold.toFixed(4) : t('common.notAvailable'),
              })
            : formatAiStatus(data.status)
        }
        action={
          matches.length > 0 && (
            <div style={{ display: 'flex', gap: 6 }}>
              <button
                type="button"
                className={`cp-btn cp-btn-sm ${view === 'graph' ? 'cp-btn-primary' : 'cp-btn-secondary'}`}
                onClick={() => setView('graph')}
              >
                <Network size={14} />
                <span>{t('ai.graphView')}</span>
              </button>
              <button
                type="button"
                className={`cp-btn cp-btn-sm ${view === 'table' ? 'cp-btn-primary' : 'cp-btn-secondary'}`}
                onClick={() => setView('table')}
              >
                <Table2 size={14} />
                <span>{t('ai.tableView')}</span>
              </button>
            </div>
          )
        }
      >
        <div className="cp-stack-md">
          {data.status && (
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
              <span className="cp-badge cp-badge-cyan" style={{ textTransform: 'capitalize' }}>
                {formatAiStatus(data.status)}
              </span>
              {typeof data.eligible_count === 'number' && (
                <span className="cp-badge cp-badge-neutral">
                  {t('ai.eligibleCandidates')}: {data.eligible_count}
                </span>
              )}
              {data.reason && <span style={{ fontSize: 13, color: 'var(--text-secondary)' }}>{data.reason}</span>}
            </div>
          )}

          {matches.length === 0 ? (
            data.reason ? null : <EmptyState title={t('ai.noRelated')} icon={Network} />
          ) : (
            <>
              {view === 'graph' && (
                <RelationshipGraph
                  record={record}
                  matches={matches}
                  titleMap={complaintLookup}
                  formatCategory={formatCategory}
                  t={t}
                />
              )}

              <div className="cp-table-wrap">
                <table className="cp-table">
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>{t('resident.complaintTitle')}</th>
                      <th>{t('officer.filterCategory')}</th>
                      <th>{t('ai.matchingScore')}</th>
                      <th>{t('ai.distanceM')}</th>
                      <th>{t('ai.hoursApart')}</th>
                      <th>{t('common.viewDetails')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {matches.map((m, idx) => {
                      const cid = m.complaint?.complaint_id;
                      const linked = complaintLookup[cid];
                      return (
                        <tr key={cid || idx}>
                          <td>{idx + 1}</td>
                          <td>
                            <div style={{ fontWeight: 600 }}>{linked?.title || formatCategory(m.complaint?.category)}</div>
                            <div style={{ fontSize: 12, color: 'var(--text-secondary)', maxWidth: 320 }}>
                              <Link to={`/officer/complaints/${cid}?module=pattern`}>{formatDateTime(m.complaint?.created_at, lang)}</Link>
                              <p>{m.complaint?.description}</p>
                            </div>
                            {Array.isArray(m.explanation) && m.explanation.length > 0 && (
                              <details><summary>{t('ai.matchingScore')}</summary>
                              <ul style={{ margin: '6px 0 0', paddingLeft: 16, fontSize: 11.5, color: 'var(--text-muted)' }}>
                                {m.explanation.map((ex, i) => (
                                  <li key={i}>{ex}</li>
                                ))}
                              </ul></details>
                            )}
                          </td>
                          <td>
                            <CategoryBadge category={m.complaint?.category} />
                          </td>
                          <td className="cp-mono">{formatScore(m.matching_score)}</td>
                          <td className="cp-mono">{formatNumber(m.matching_factors?.distance_m, 1)} m</td>
                          <td className="cp-mono">{formatNumber(m.matching_factors?.hours_apart, 1)} h</td>
                          <td>
                            {cid ? (
                              <Link
                                to={`/officer/complaints/${cid}?module=pattern`}
                                className="cp-btn cp-btn-secondary cp-btn-sm"
                                style={{ textDecoration: 'none' }}
                              >
                                <ExternalLink size={13} />
                                <span>{t('common.viewDetails')}</span>
                              </Link>
                            ) : (
                              '—'
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </>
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

          <p className="cp-help">{t('ai.patternCaveat')}</p>
        </div>
      </Card>
    </div>
  );
}
