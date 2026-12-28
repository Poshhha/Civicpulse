
import React from 'react';
import { Link, useOutletContext } from 'react-router-dom';
import {
  FileText,
  Clock,
  Wrench,
  CheckCircle2,
  XCircle,
  PlusCircle,
  ArrowRight,
  Info,
  Heart,
  ShieldCheck,
} from 'lucide-react';
import {
  Card,
  StatCard,
  EmptyState,
  Skeleton,
  Alert,
} from '../../components/ui/Card';
import { StatusBadge, CategoryBadge } from '../../components/ui/Badge';
import { useI18n } from '../../i18n';
import { formatDateTime } from '../../utils/formatters';

export default function ResidentDashboard() {
  const { records = [], loading, error } = useOutletContext();
  const { t, lang, formatRegion } = useI18n();

  const total = records.length;

  const active = records.filter((r) =>
    [
      'submitted',
      'under_review',
      'awaiting_resident_response',
      'in_progress',
    ].includes(r.status)
  ).length;

  const underReview = records.filter(
    (r) => r.status === 'under_review'
  ).length;

  const inProgress = records.filter(
    (r) => r.status === 'in_progress'
  ).length;

  const resolved = records.filter(
    (r) => r.status === 'resolved'
  ).length;

  const rejected = records.filter(
    (r) => r.status === 'rejected'
  ).length;

  // Only explicitly verified contributions are counted.
  const verified = records.filter(
    (r) => r.is_verified === true || r.verified === true
  ).length;

  const recent = records.slice(0, 5);
  const tips = t('resident.reportingGuideItems');

  return (
    <div className="cp-stack-lg">
      {/* Header Banner */}
      <div
        className="cp-card cp-flex-between"
        style={{
          background:
            'linear-gradient(135deg, rgba(34,211,238,0.09), rgba(20,184,166,0.08))',
          borderColor: 'var(--border-strong)',
        }}
      >
        <div>
          <h2 style={{ fontSize: 21, marginBottom: 4 }}>
            {t('resident.dashboardTitle')}
          </h2>
          <p style={{ color: 'var(--text-secondary)', fontSize: 13.5 }}>
            {t('resident.dashboardSubtitle')}
          </p>
        </div>

        <Link
          to="/resident/report"
          className="cp-btn cp-btn-primary"
          style={{ textDecoration: 'none' }}
        >
          <PlusCircle size={17} />
          <span>{t('resident.reportNewBtn')}</span>
        </Link>
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      {/* My Civic Impact */}
      <Card
        title="My Civic Impact"
        subtitle="See how your reports are helping improve your community."
      >
        {loading ? (
          <div className="cp-stack-sm">
            <Skeleton height={75} />
            <Skeleton height={75} />
          </div>
        ) : (
          <div className="cp-stack-md">
            <div className="cp-kpi-grid">
              <StatCard
                label="Total complaints submitted"
                value={total}
                icon={FileText}
                accentColor="#06b6d4"
              />

              <StatCard
                label="Active complaints"
                value={active}
                icon={Clock}
                accentColor="#f59e0b"
              />

              <StatCard
                label="Resolved complaints"
                value={resolved}
                icon={CheckCircle2}
                accentColor="#22c55e"
              />

              <StatCard
                label="Verified civic contributions"
                value={verified}
                icon={ShieldCheck}
                accentColor="#8b5cf6"
              />
            </div>

            <p className="cp-help">
              Verified contributions only include complaints explicitly
              marked as verified by the platform. Submissions and
              resolutions are not automatically counted as verified.
            </p>
          </div>
        )}
      </Card>

      {/* Resident Appreciation Messages */}
      {!loading && total > 0 && (
        <Card title="A Thank You From CivicPulse">
          <div className="cp-stack-sm">
            {/* First complaint appreciation */}
            <div
              style={{
                display: 'flex',
                alignItems: 'flex-start',
                gap: 10,
                padding: '13px 14px',
                borderRadius: 'var(--radius-md)',
                background: 'var(--bg-secondary)',
                border: '1px solid var(--border-subtle)',
              }}
            >
              <Heart
                size={19}
                style={{ color: '#ec4899', flexShrink: 0 }}
              />
              <span style={{ fontSize: 13.5 }}>
                Thank you for submitting your first civic complaint.
              </span>
            </div>

            {/* Community contribution appreciation */}
            <div
              style={{
                display: 'flex',
                alignItems: 'flex-start',
                gap: 10,
                padding: '13px 14px',
                borderRadius: 'var(--radius-md)',
                background: 'var(--bg-secondary)',
                border: '1px solid var(--border-subtle)',
              }}
            >
              <Heart
                size={19}
                style={{ color: '#ec4899', flexShrink: 0 }}
              />
              <span style={{ fontSize: 13.5 }}>
                Thank you for contributing to a better community.
              </span>
            </div>

            {/* Resolution appreciation */}
            {resolved > 0 && (
              <div
                style={{
                  display: 'flex',
                  alignItems: 'flex-start',
                  gap: 10,
                  padding: '13px 14px',
                  borderRadius: 'var(--radius-md)',
                  background: 'var(--bg-secondary)',
                  border: '1px solid var(--border-subtle)',
                }}
              >
                <CheckCircle2
                  size={19}
                  style={{ color: '#22c55e', flexShrink: 0 }}
                />
                <span style={{ fontSize: 13.5 }}>
                  Your reported issue has been successfully resolved.
                </span>
              </div>
            )}
          </div>
        </Card>
      )}

      {/* Existing KPI Cards */}
      <div className="cp-kpi-grid">
        <StatCard
          label={t('resident.totalSubmitted')}
          value={loading ? '—' : total}
          icon={FileText}
        />

        <StatCard
          label={t('resident.underReview')}
          value={loading ? '—' : underReview}
          icon={Clock}
          accentColor="#f59e0b"
        />

        <StatCard
          label={t('resident.inProgress')}
          value={loading ? '—' : inProgress}
          icon={Wrench}
          accentColor="#14b8a6"
        />

        <StatCard
          label={t('resident.resolved')}
          value={loading ? '—' : resolved}
          icon={CheckCircle2}
          accentColor="#22c55e"
        />

        {rejected > 0 && (
          <StatCard
            label={t('resident.rejected')}
            value={rejected}
            icon={XCircle}
            accentColor="#ef4444"
          />
        )}
      </div>

      <div className="cp-grid-2" style={{ alignItems: 'start' }}>
        {/* Recent Complaints */}
        <Card
          title={t('resident.recentActivity')}
          action={
            records.length > 0 && (
              <Link
                to="/resident/complaints"
                className="cp-btn cp-btn-ghost cp-btn-sm"
                style={{ textDecoration: 'none' }}
              >
                <span>{t('nav.myComplaints')}</span>
                <ArrowRight size={14} />
              </Link>
            )
          }
        >
          {loading ? (
            <div className="cp-stack-sm">
              <Skeleton height={64} />
              <Skeleton height={64} />
              <Skeleton height={64} />
            </div>
          ) : recent.length === 0 ? (
            <EmptyState
              title={t('resident.noComplaintsYet')}
              action={
                <Link
                  to="/resident/report"
                  className="cp-btn cp-btn-primary cp-btn-sm"
                  style={{ textDecoration: 'none' }}
                >
                  <PlusCircle size={14} />
                  <span>{t('resident.reportNewBtn')}</span>
                </Link>
              }
            />
          ) : (
            <div className="cp-stack-sm">
              {recent.map((item) => (
                <Link
                  key={item.complaint_id}
                  to={`/resident/complaints/${item.complaint_id}`}
                  style={{
                    display: 'block',
                    padding: '12px 14px',
                    borderRadius: 'var(--radius-md)',
                    background: 'var(--bg-secondary)',
                    border: '1px solid var(--border-subtle)',
                    textDecoration: 'none',
                    color: 'inherit',
                  }}
                >
                  <div
                    className="cp-flex-between"
                    style={{ marginBottom: 6 }}
                  >
                    <strong
                      style={{
                        fontSize: 14,
                        color: 'var(--text-primary)',
                      }}
                    >
                      {item.title}
                    </strong>
                    <StatusBadge status={item.status} />
                  </div>

                  <div
                    style={{
                      display: 'flex',
                      gap: 10,
                      flexWrap: 'wrap',
                      alignItems: 'center',
                      fontSize: 12,
                      color: 'var(--text-secondary)',
                    }}
                  >
                    <CategoryBadge category={item.category} />
                    <span>{formatRegion(item.region)}</span>
                    <span>{formatDateTime(item.created_at, lang)}</span>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </Card>

        {/* Quick Reporting Guide */}
        <Card title={t('resident.reportingGuideTitle')}>
          <div className="cp-stack-sm">
            {Array.isArray(tips) &&
              tips.map((tip, i) => (
                <div
                  key={i}
                  style={{
                    display: 'flex',
                    alignItems: 'flex-start',
                    gap: 10,
                    padding: '12px 14px',
                    borderRadius: 'var(--radius-md)',
                    background: 'var(--bg-secondary)',
                    border: '1px solid var(--border-subtle)',
                    fontSize: 13.5,
                    color: 'var(--text-secondary)',
                  }}
                >
                  <Info
                    size={16}
                    style={{
                      color: 'var(--accent-cyan)',
                      flexShrink: 0,
                      marginTop: 2,
                    }}
                  />
                  <span>{tip}</span>
                </div>
              ))}
          </div>
        </Card>
      </div>
    </div>
  );
}