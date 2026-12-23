import React from 'react';
import { Camera, CheckCircle2, AlertTriangle, HelpCircle, ShieldAlert } from 'lucide-react';
import { Alert, Card } from '../ui/Card';
import { CategoryBadge } from '../ui/Badge';
import { useI18n } from '../../i18n';
import { formatScore } from '../../utils/formatters';

export default function PhotoIdentifierPanel({ data, record }) {
  const { t, formatCategory, formatAiStatus } = useI18n();

  if (!data) {
    return (
      <Card title={t('ai.photoTitle')}>
        <p style={{ color: 'var(--text-secondary)' }}>{t('officer.noAnalysisYet')}</p>
      </Card>
    );
  }

  if (data.status !== 'review_required') {
    return (
      <Card title={t('ai.photoTitle')}>
        <Alert variant="warning">
          <strong>{formatAiStatus(data.status)}</strong>
          {data.reason ? ` — ${data.reason}` : ''}
        </Alert>
      </Card>
    );
  }

  const imagePred = data.image_prediction;
  const textPred = data.text_prediction;
  const evidence = Array.isArray(data.visual_evidence) ? data.visual_evidence : [];
  const reviewReasons = Array.isArray(data.review_reasons) ? data.review_reasons : [];
  const agreed =
    !data.image_out_of_scope && !data.text_out_of_scope && imagePred?.category && textPred?.category
      ? imagePred.category === textPred.category
      : null;

  return (
    <div className="cp-stack-md">
      {data.image_out_of_scope && (
        <Alert variant="warning">{t('ai.outOfScopeBanner')}</Alert>
      )}

      {!data.accepted && (
        <Alert variant="error">
          <strong>{t('ai.abstained')}</strong>
          {data.decision_method ? ` (${String(data.decision_method).replaceAll('_', ' ')})` : ''}
        </Alert>
      )}

      <div>
        <Card title={t('ai.photoTitle')} subtitle={t('ai.scoreDisclaimer')}>
          <div className="cp-stack-sm">
            <div className="cp-card-elevated cp-flex-between">
              <span style={{ color: 'var(--text-secondary)', fontSize: 13 }}>{t('ai.reportedCategory')}</span>
              <CategoryBadge category={record.category} />
            </div>

            <div className="cp-card-elevated cp-flex-between">
              <span style={{ color: 'var(--text-secondary)', fontSize: 13 }}>{t('ai.aiSuggestedCategory')}</span>
              {data.accepted && data.category ? (
                <span className="cp-badge cp-badge-cyan">{formatCategory(data.category)}</span>
              ) : (
                <span className="cp-badge cp-badge-warning">{t('ai.abstained')}</span>
              )}
            </div>

            <div className="cp-card-elevated cp-stack-sm" style={{ gap: 8 }}>
              <div className="cp-flex-between">
                <span style={{ fontSize: 13, color: 'var(--text-secondary)' }}>{t('ai.imagePrediction')}</span>
                <span style={{ fontWeight: 600 }}>
                  {imagePred ? `${formatCategory(imagePred.category)} (${formatScore(imagePred.matching_score)})` : t('common.notAvailable')}
                </span>
              </div>
              {imagePred && (
                <div className="cp-bar-track">
                  <div className="cp-bar-fill" style={{ width: `${Math.min(100, Math.max(0, (imagePred.matching_score || 0) * 100))}%` }} />
                </div>
              )}

              <div className="cp-flex-between" style={{ marginTop: 4 }}>
                <span style={{ fontSize: 13, color: 'var(--text-secondary)' }}>{t('ai.textPrediction')}</span>
                <span style={{ fontWeight: 600 }}>
                  {textPred ? `${formatCategory(textPred.category)} (${formatScore(textPred.matching_score)})` : t('common.notAvailable')}
                </span>
              </div>
              {textPred && (
                <div className="cp-bar-track">
                  <div className="cp-bar-fill" style={{ width: `${Math.min(100, Math.max(0, (textPred.matching_score || 0) * 100))}%` }} />
                </div>
              )}
            </div>

            <div className="cp-card-elevated cp-flex-between">
              <span style={{ fontSize: 13, color: 'var(--text-secondary)' }}>{t('ai.agreement')}</span>
              {agreed === true ? (
                <span className="cp-badge cp-badge-success">
                  <CheckCircle2 size={12} />
                  <span>{t('ai.agreed')}</span>
                </span>
              ) : agreed === false ? (
                <span className="cp-badge cp-badge-warning">
                  <AlertTriangle size={12} />
                  <span>{t('ai.disagreed')}</span>
                </span>
              ) : (
                <span className="cp-badge cp-badge-neutral">{t('common.notAvailable')}</span>
              )}
            </div>

            <div className="cp-card-elevated cp-flex-between">
              <span style={{ fontSize: 13, color: 'var(--text-secondary)' }}>{t('ai.decisionMethod')}</span>
              <span style={{ fontSize: 13, fontWeight: 600, textTransform: 'capitalize' }}>
                {String(data.decision_method || '').replaceAll('_', ' ') || t('common.notAvailable')}
              </span>
            </div>
          </div>
        </Card>
      </div>

      {/* Visual Evidence */}
      <Card title={t('ai.visualEvidenceTitle')} subtitle={t('ai.unverified')}>
        <details>
          <summary>{t('ai.observations')} ({evidence.length})</summary>
        {evidence.length === 0 ? (
          <p style={{ color: 'var(--text-secondary)', fontSize: 13 }}>{t('common.noData')}</p>
        ) : (
          <div className="cp-grid-2">
            {evidence.map((item, idx) => {
              const isPresent = item.state === 'present';
              return (
                <div key={item.label || idx} className="cp-card-elevated cp-stack-sm" style={{ gap: 8 }}>
                  <div className="cp-flex-between">
                    <strong style={{ textTransform: 'capitalize', fontSize: 13.5 }}>
                      {String(item.label || '').replaceAll('_', ' ')}
                    </strong>
                    <span className={`cp-badge ${isPresent ? 'cp-badge-cyan' : 'cp-badge-neutral'}`}>
                      {isPresent ? <Camera size={11} /> : <HelpCircle size={11} />}
                      <span>{isPresent ? t('ai.presentEvidence') : t('ai.uncertainEvidence')}</span>
                    </span>
                  </div>
                  <div className="cp-bar-track">
                    <div
                      className="cp-bar-fill"
                      style={{
                        width: `${Math.min(100, Math.max(0, (item.score || 0) * 100))}%`,
                        background: isPresent ? undefined : 'var(--text-muted)',
                      }}
                    />
                  </div>
                  <div className="cp-flex-between" style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                    <span>{item.source || 'clip_zero_shot'}</span>
                    <span className="cp-mono">{formatScore(item.score)}</span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
        </details>
      </Card>

      {reviewReasons.length > 0 && (
        <Alert variant="warning">
          <strong style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 4 }}>
            <ShieldAlert size={15} />
            <span>{t('ai.reviewReasonsTitle')}</span>
          </strong>
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            {reviewReasons.map((r, idx) => (
              <li key={idx}>{r}</li>
            ))}
          </ul>
        </Alert>
      )}

      <p className="cp-help">{t('common.disclaimerAiAdvisory')}</p>
    </div>
  );
}
