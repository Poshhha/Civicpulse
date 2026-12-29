import { useAuth } from '../../context/AuthContext';
import React, { useEffect, useState } from 'react';
import { Download, BarChart3, Clock, FileCheck2, Info } from 'lucide-react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts';
import {
  fetchOfficerAnalytics,
  exportComplaintsCsv,
} from '../../api';
import { Card, StatCard, Alert, EmptyState, Skeleton } from '../../components/ui/Card';
import { useI18n } from '../../i18n';
import { useToast } from '../../context/ToastContext';
import { CATEGORY_KEYS, STATUS_KEYS, formatNumber } from '../../utils/formatters';

export default function AnalyticsReportsPage() {
  const { user } = useAuth();
  const { t, formatCategory, formatStatus, formatPriority, formatAiStatus } = useI18n();
  const { notify } = useToast();

  const [days, setDays] = useState('all');
  const [region, setRegion] = useState('all');
  const [council, setCouncil] = useState('all');
  const [category, setCategory] = useState('all');
  const [status, setStatus] = useState('all');

  const [analytics, setAnalytics] = useState(null);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError('');
    setAnalytics(null);
    const params = {
      days: days === 'all' ? undefined : Number(days),
      region,
      council,
      category,
      status,
    };
    fetchOfficerAnalytics(params, controller.signal)
      .then((ana) => {
        if (!controller.signal.aborted) setAnalytics(ana);
      })
      .catch((err) => {
        if (!controller.signal.aborted) setError(err.message || 'Analytics unavailable.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [days, region, council, category, status]);


  async function handleExport() {
    setExporting(true);
    try {
      const blob = await exportComplaintsCsv({
        days: days === 'all' ? undefined : Number(days),
        region,
        council,
        category,
        status,
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `civicpulse-penang-report-${new Date().toISOString().slice(0, 10)}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      notify(t('officer.csvDownloaded'), 'success');
    } catch (err) {
      notify(err.message || 'CSV export failed.', 'error');
    } finally {
      setExporting(false);
    }
  }

  const categoryData = analytics
    ? Object.entries(analytics.by_category || {}).map(([k, v]) => ({ name: formatCategory(k), count: v }))
    : [];
  const statusData = analytics
    ? Object.entries(analytics.by_status || {}).map(([k, v]) => ({ name: formatStatus(k), count: v }))
    : [];
  const priorityData = analytics
    ? Object.entries(analytics.priority_distribution || {}).map(([k, v]) => ({ name: formatPriority(k), count: v }))
    : [];
  const councilData = analytics
    ? Object.entries(analytics.by_council || {}).map(([k, v]) => ({ name: k, count: v }))
    : [];


  return (
    <div className="cp-stack-lg">
      {error && <Alert variant="error">{error}</Alert>}

      {/* Filters & Export */}
      <Card
        title={t('officer.analyticsTitle')}
        subtitle={t('officer.analyticsSubtitle')}
        action={
          <button
            type="button"
            className="cp-btn cp-btn-primary cp-btn-sm"
            onClick={handleExport}
            disabled={exporting}
          >
            <Download size={14} />
            <span>{exporting ? t('officer.exportingCsv') : t('officer.exportCsvBtn')}</span>
          </button>
        }
      >
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 12 }}>
          <div className="cp-field">
            <label className="cp-label" htmlFor="an-days">{t('officer.periodLabel')}</label>
            <select id="an-days" className="cp-select" value={days} onChange={(e) => setDays(e.target.value)}>
              <option value="all">{t('officer.allDates')}</option>
              <option value="7">{t('officer.lastDays', { count: 7 })}</option>
              <option value="30">{t('officer.lastDays', { count: 30 })}</option>
              <option value="90">{t('officer.lastDays', { count: 90 })}</option>
              <option value="365">{t('officer.lastDays', { count: 365 })}</option>
            </select>
          </div>
          <div className="cp-field">
            <label className="cp-label" htmlFor="an-reg">{t('officer.filterRegion')}</label>
            <select id="an-reg" className="cp-select" value={region} onChange={(e) => setRegion(e.target.value)}>
              <option value="all">{t('common.all')}</option>
              <option value="island">{t('regions.island')}</option>
              <option value="mainland">{t('regions.mainland')}</option>
            </select>
          </div>
          <div className="cp-field">
            <label className="cp-label" htmlFor="an-cn">{t('officer.filterCouncil')}</label>
            <select id="an-cn" className="cp-select" value={council} onChange={(e) => setCouncil(e.target.value)}>
              <option value="all">{t('common.all')}</option>
              <option value={user.government_scope}>{user.government_scope}</option>
            </select>
          </div>
          <div className="cp-field">
            <label className="cp-label" htmlFor="an-cat">{t('officer.filterCategory')}</label>
            <select id="an-cat" className="cp-select" value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="all">{t('common.all')}</option>
              {CATEGORY_KEYS.map((k) => <option key={k} value={k}>{t(`categories.${k}`)}</option>)}
            </select>
          </div>
          <div className="cp-field">
            <label className="cp-label" htmlFor="an-st">{t('officer.filterStatus')}</label>
            <select id="an-st" className="cp-select" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="all">{t('common.all')}</option>
              {STATUS_KEYS.map((k) => <option key={k} value={k}>{t(`statuses.${k}`)}</option>)}
            </select>
          </div>
        </div>
      </Card>

      {/* Penang Live Stats */}
      <div className="cp-stack-md">
        <h2 style={{ fontSize: 18 }}>{t('officer.penangMetricsSection')}</h2>

        <div className="cp-kpi-grid">
          <StatCard label={t('officer.kpiTotal')} value={analytics?.total_complaints ?? '—'} icon={BarChart3} />
          <StatCard label={t('officer.kpiActive')} value={analytics?.active_complaints ?? '—'} icon={Clock} accentColor="#22d3ee" />
          <StatCard label={t('officer.kpiResolved')} value={analytics?.resolved_complaints ?? '—'} icon={FileCheck2} accentColor="#22c55e" />
          <StatCard
            label={t('officer.resolutionStatsTitle')}
            value={
              loading
                ? '—'
                : analytics?.resolution_duration?.avg_hours != null
                  ? `${analytics.resolution_duration.avg_hours} h`
                  : t('common.notAvailable')
            }
            hint={analytics ? `${t('officer.resolutionEligibleCount')}: ${analytics.resolution_duration?.eligible_count ?? 0}` : undefined}
            icon={Clock}
            accentColor="#14b8a6"
          />
        </div>

        <div className="cp-grid-2">
          <Card title={t('officer.chartTrendTitle')}>
            {loading ? (
              <Skeleton height={220} />
            ) : !analytics?.timeline?.length ? (
              <EmptyState title={t('common.noData')} />
            ) : (
              <div style={{ width: '100%', height: 230 }}>
                <ResponsiveContainer>
                  <AreaChart data={analytics.timeline}>
                    <CartesianGrid stroke="var(--border-default)" strokeDasharray="3 3" />
                    <XAxis dataKey="date" stroke="var(--text-muted)" fontSize={11} />
                    <YAxis stroke="var(--text-muted)" fontSize={11} allowDecimals={false} />
                    <Tooltip contentStyle={{ background: 'var(--bg-card)', border: '1px solid #25364a', borderRadius: 8 }} />
                    <Area name={t('common.count')} type="monotone" dataKey="count" stroke="#22d3ee" fill="rgba(34,211,238,0.22)" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>

          <Card title={t('officer.chartCategoryTitle')}>
            {loading ? (
              <Skeleton height={220} />
            ) : categoryData.length === 0 ? (
              <EmptyState title={t('common.noData')} />
            ) : (
              <div style={{ width: '100%', height: 230 }}>
                <ResponsiveContainer>
                  <BarChart data={categoryData}>
                    <CartesianGrid stroke="var(--border-default)" strokeDasharray="3 3" />
                    <XAxis dataKey="name" stroke="var(--text-muted)" fontSize={11} />
                    <YAxis stroke="var(--text-muted)" fontSize={11} allowDecimals={false} />
                    <Tooltip contentStyle={{ background: 'var(--bg-card)', border: '1px solid #25364a', borderRadius: 8 }} />
                    <Bar name={t('common.count')} dataKey="count" fill="#14b8a6" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>

          <Card title={t('officer.chartStatusTitle')}>
            {loading ? (
              <Skeleton height={220} />
            ) : statusData.length === 0 ? (
              <EmptyState title={t('common.noData')} />
            ) : (
              <div style={{ width: '100%', height: 230 }}>
                <ResponsiveContainer>
                  <BarChart data={statusData}>
                    <CartesianGrid stroke="var(--border-default)" strokeDasharray="3 3" />
                    <XAxis dataKey="name" stroke="var(--text-muted)" fontSize={11} />
                    <YAxis stroke="var(--text-muted)" fontSize={11} allowDecimals={false} />
                    <Tooltip contentStyle={{ background: 'var(--bg-card)', border: '1px solid #25364a', borderRadius: 8 }} />
                    <Bar name={t('common.count')} dataKey="count" fill="#38bdf8" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>

          <Card title={t('officer.coverage')}>
            {loading ? (
              <Skeleton height={220} />
            ) : (
              <div style={{ width: '100%', height: 230 }}>
                <ResponsiveContainer>
                  <BarChart data={priorityData}>
                    <CartesianGrid stroke="var(--border-default)" strokeDasharray="3 3" />
                    <XAxis dataKey="name" stroke="var(--text-muted)" fontSize={11} />
                    <YAxis stroke="var(--text-muted)" fontSize={11} allowDecimals={false} />
                    <Tooltip contentStyle={{ background: 'var(--bg-card)', border: '1px solid #25364a', borderRadius: 8 }} />
                    <Bar name={t('common.count')} dataKey="count" fill="#f59e0b" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>
        </div>

        <div className="cp-grid-2">
          <Card title={t('officer.chartCouncilTitle')}>
            {councilData.length === 0 ? (
              <EmptyState title={t('common.noData')} />
            ) : (
              <div style={{ width: '100%', height: 210 }}>
                <ResponsiveContainer>
                  <BarChart data={councilData}>
                    <CartesianGrid stroke="var(--border-default)" strokeDasharray="3 3" />
                    <XAxis dataKey="name" stroke="var(--text-muted)" fontSize={12} />
                    <YAxis stroke="var(--text-muted)" fontSize={11} allowDecimals={false} />
                    <Tooltip contentStyle={{ background: 'var(--bg-card)', border: '1px solid #25364a', borderRadius: 8 }} />
                    <Bar name={t('common.count')} dataKey="count" fill="#22d3ee" radius={[6, 6, 0, 0]} barSize={54} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>

          <Card title={t('officer.recurrenceSummary')}>
            {Object.keys(analytics?.recurrence_distribution || {}).length === 0 ? (
              <EmptyState title={t('common.noData')} description={t('officer.noRecurrenceSnapshots')} />
            ) : (
              <div className="cp-stack-sm">
                {Object.entries(analytics.recurrence_distribution).map(([k, v]) => (
                  <div key={k} className="cp-card-elevated cp-flex-between">
                    <span style={{ textTransform: 'capitalize' }}>{formatAiStatus(k)}</span>
                    <span className="cp-badge cp-badge-cyan">{v}</span>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      </div>

    </div>
  );
}
