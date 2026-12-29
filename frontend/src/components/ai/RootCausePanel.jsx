import React, { useState } from 'react';
import { ChevronDown, ChevronUp, SearchCheck } from 'lucide-react';
import { Card, Alert, EmptyState } from '../ui/Card';
import { CategoryBadge } from '../ui/Badge';
import { useI18n } from '../../i18n';
import { formatScore } from '../../utils/formatters';

function EvidenceItems({ items }) {
  if (typeof items === 'string') items = [items];
  const { t, formatCategory } = useI18n();
  if (!Array.isArray(items) || items.length === 0) return null;
  return (
    <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, color: 'var(--text-secondary)', display: 'grid', gap: 4 }}>
      {items.map((item, idx) => {
        if (typeof item === 'string') return <li key={idx}>{item}</li>;
        if (item.type === 'visual') {
          return (
            <li key={idx}>
              {t('ai.visualCue')} <strong>{String(item.label).replaceAll('_', ' ')}</strong> ({item.model_score})
            </li>
          );
        }
        if (item.type === 'text_similarity') {
          return (
            <li key={idx}>
              {t('ai.textMatch')} ({item.similarity}): &ldquo;{item.resident_excerpt}&rdquo; &harr; &ldquo;{item.matched_cue}&rdquo;
            </li>
          );
        }
        if (item.type === 'nearby_category') {
          return (
            <li key={idx}>
              {t('ai.nearbySignal')} {formatCategory(item.category)} ({item.context_weight})
            </li>
          );
        }
        return <li key={idx}>{item.observation || item.complaint_id || t('common.notAvailable')}</li>;
      })}
    </ul>
  );
}

export default function RootCausePanel({ data }) {
  const { t, formatAiStatus } = useI18n();
  const [expandedIndex, setExpandedIndex] = useState(0);

  if (!data) {
    return (
      <Card title={t('ai.rootCauseTitle')}>
        <p style={{ color: 'var(--text-secondary)' }}>{t('officer.noAnalysisYet')}</p>
      </Card>
    );
  }

  const hypotheses = Array.isArray(data.hypotheses) ? data.hypotheses : [];
  const warnings = Array.isArray(data.warnings) ? data.warnings : [];

  return (
    <div className="cp-stack-md">
      <Card title={t('ai.rootCauseTitle')} subtitle={t('ai.hypothesesSubtitle')}>
        <div className="cp-stack-md">
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
            <span className="cp-badge cp-badge-cyan" style={{ textTransform: 'capitalize' }}>
              {formatAiStatus(data.status)}
            </span>
            {data.similarity_backend && (
              <span className="cp-badge cp-badge-neutral cp-mono">{data.similarity_backend}</span>
            )}
          </div>

          {data.reason && <Alert variant="warning">{data.reason}</Alert>}
          {data.additional_candidates_for_review?.map(candidate => (
            <details key={candidate.scenario_id} className="cp-card-elevated">
              <summary>{t('ai.contradictions')} - {candidate.root_cause}</summary>
              <EvidenceItems items={candidate.contradicting_evidence} />
              <EvidenceItems items={candidate.weakening_evidence} />
            </details>
          ))}
          {warnings.length > 0 && (
            <Alert variant="warning">
              <ul style={{ margin: 0, paddingLeft: 18 }}>
                {warnings.map((w, idx) => (
                  <li key={idx}>{w}</li>
                ))}
              </ul>
            </Alert>
          )}

          {data.status === 'unavailable' ? null : hypotheses.length === 0 ? (
            <EmptyState title={t('ai.noHypotheses')} description={data.next_step} icon={SearchCheck} />
          ) : (
            <div className="cp-stack-sm">
              {hypotheses.map((h, idx) => {
                const isOpen = expandedIndex === idx;
                const isTop = idx === 0;
                return (
                  <div
                    key={h.scenario_id || idx}
                    className="cp-card-elevated"
                    style={{
                      borderColor: isTop ? 'rgba(34, 211, 238, 0.45)' : 'var(--border-default)',
                      padding: 16,
                    }}
                  >
                    <button
                      type="button"
                      onClick={() => setExpandedIndex(isOpen ? -1 : idx)}
                      style={{
                        width: '100%',
                        background: 'transparent',
                        border: 0,
                        padding: 0,
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 12,
                        textAlign: 'left',
                        cursor: 'pointer',
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                        <span className={`cp-badge ${isTop ? 'cp-badge-cyan' : 'cp-badge-neutral'}`}>
                          #{idx + 1} · {h.scenario_id}
                        </span>
                        <strong style={{ fontSize: 15, color: 'var(--text-primary)' }}>
                          {h.root_cause}
                        </strong>
                        <CategoryBadge category={h.category} />
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexShrink: 0 }}>
                        <span className="cp-badge cp-badge-teal cp-mono">{formatScore(h.matching_score, 100)}</span>
                        {isOpen ? <ChevronUp size={17} /> : <ChevronDown size={17} />}
                      </div>
                    </button>

                    {isOpen && (
                      <div
                        style={{
                          marginTop: 14,
                          paddingTop: 14,
                          borderTop: '1px solid var(--border-subtle)',
                          display: 'grid',
                          gap: 14,
                        }}
                      >
                        <div className="cp-grid-2">
                          <div>
                            <h4 style={{ fontSize: 12.5, color: 'var(--accent-cyan)', marginBottom: 6 }}>
                              {t('ai.supportingEvidence')}
                            </h4>
                            <EvidenceItems items={h.supporting_evidence} />
                            <h4>{t('ai.contradictions')}</h4>
                            {h.contradicting_evidence?.length || h.weakening_evidence?.length
                              ? <EvidenceItems items={[...(h.contradicting_evidence || []), ...(h.weakening_evidence || [])]} />
                              : <p className="cp-help">{t('ai.noneRecorded')}</p>}
                          </div>
                          <div>
                            <h4 style={{ fontSize: 12.5, color: 'var(--color-warning)', marginBottom: 6 }}>
                              {t('ai.missingInspection')}
                            </h4>
                            <EvidenceItems items={h.missing_evidence?.inspection_not_verified} />
                          </div>
                        </div>

                        <div className="cp-grid-2">
                          <div>
                            <h4 style={{ fontSize: 12.5, color: 'var(--text-primary)', marginBottom: 6 }}>
                              {t('ai.recommendedInvestigation')}
                            </h4>
                            <EvidenceItems items={h.recommended_investigation} />
                          </div>
                          <div>
                            <h4 style={{ fontSize: 12.5, color: 'var(--text-primary)', marginBottom: 6 }}>
                              {t('ai.recommendedActions')}
                            </h4>
                            <EvidenceItems items={h.recommended_actions} />
                          </div>
                        </div>

                        <div className="cp-grid-2">
                          <div>
                            <h4 style={{ fontSize: 12.5, color: 'var(--text-primary)', marginBottom: 6 }}>
                              {t('ai.severityIndicators')}
                            </h4>
                            <EvidenceItems items={h.severity_indicators_to_check} />
                          </div>
                          <div>
                            <h4 style={{ fontSize: 12.5, color: 'var(--text-primary)', marginBottom: 6 }}>
                              {t('ai.suggestedDepartment')}
                            </h4>
                            <p style={{ fontSize: 13, color: 'var(--text-secondary)' }}>
                              {h.responsible_department || t('common.notAvailable')}
                            </p>
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {hypotheses.length > 0 && data.next_step && <Alert variant="info">{data.next_step}</Alert>}
        </div>
      </Card>
    </div>
  );
}
