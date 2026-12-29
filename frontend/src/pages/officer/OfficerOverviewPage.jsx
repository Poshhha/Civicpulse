import React, { useEffect, useMemo, useState } from 'react';
import { Link, useOutletContext } from 'react-router-dom';
import {
  FileText,
  Clock,
  CheckCircle2,
  AlertTriangle,
  Flame,
  Radar,
  ArrowRight,
  ScanSearch,
} from 'lucide-react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts';
import { Card, StatCard, Alert, EmptyState, Skeleton } from '../../components/ui/Card';
import { StatusBadge, PriorityBadge, CategoryBadge } from '../../components/ui/Badge';
import { fetchCivicHotspots } from '../../api';
import { useI18n } from '../../i18n';
import { formatDateTime, getSnapshotState, isActiveStatus } from '../../utils/formatters';

const CHART_COLORS = ['#22d3ee', '#14b8a6', '#38bdf8', '#f59e0b', '#f97316', '#a855f7'];

export default function OfficerOverviewPage() {
  const { records: allRecords, snapshotMap, loading, error } = useOutletContext();
  const records = useMemo(() => allRecords.filter(r=>r.data_origin !== 'synthetic'), [allRecords]);
  const { t, lang, formatCategory, formatStatus, formatRegion } = useI18n();

  const [radarData, setRadarData] = useState(null);
  const [radarLoading, setRadarLoading] = useState(false);
  const [radarError, setRadarError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    setRadarLoading(true);
    fetchCivicHotspots(30, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) setRadarData(res);
      })
      .catch((err) => {
        if (!controller.signal.aborted) setRadarError(err.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setRadarLoading(false);
      });
    return () => controller.abort();
  }, [records]);

  const metrics = useMemo(() => {
    let active = 0;
    let resolved = 0;
    let high = 0;
    let critical = 0;
    let unanalysedActive = 0;
    let outdated = 0;
    const priorityRows = [];

    const byCat = {};
    const byStatus = {};
    const byCouncil = { MBPP: 0, MBSP: 0, Unassigned: 0 };
    const byDay = {};

    records.forEach((r) => {
      const isAct = isActiveStatus(r.status);
      if (isAct) active += 1;
      if (r.status === 'resolved') resolved += 1;

      byCat[r.category] = (byCat[r.category] || 0) + 1;
      byStatus[r.status] = (byStatus[r.status] || 0) + 1;
      if (r.council === 'MBPP') byCouncil.MBPP += 1;
      else if (r.council === 'MBSP') byCouncil.MBSP += 1;
      else byCouncil.Unassigned += 1;

      if (r.created_at) {
        const day = r.created_at.slice(0, 10);
        byDay[day] = (byDay[day] || 0) + 1;
      }

      const snapState = getSnapshotState(r, snapshotMap);
      if (snapState.state === 'unanalysed' && isAct) {
        unanalysedActive += 1;
      } else if (snapState.state === 'outdated') {
        outdated += 1;
      } else if (snapState.state === 'current' && isAct) {
        const lvl = snapState.snapshot?.priority_level;
        if (lvl === 'high') high += 1;
        if (lvl === 'critical') critical += 1;
        if (typeof snapState.snapshot?.priority_score === 'number') {
          priorityRows.push({ record: r, snapshot: snapState.snapshot });
        }
      }
    });

    priorityRows.sort((a, b) => b.snapshot.priority_score - a.snapshot.priority_score);

    return {
      total: records.length,
      active,
      resolved,
      high,
      critical,
      unanalysedActive,
      outdated,
      topPriority: priorityRows.slice(0, 5),
      categoryChart: Object.entries(byCat).map(([k, v]) => ({ name: formatCategory(k), value: v })),
      statusChart: Object.entries(byStatus).map(([k, v]) => ({ name: formatStatus(k), value: v })),
      councilChart: [
        { name: 'MBPP', count: byCouncil.MBPP },
        { name: 'MBSP', count: byCouncil.MBSP },
        ...(byCouncil.Unassigned > 0 ? [{ name: t('common.unassigned'), count: byCouncil.Unassigned }] : []),
      ],
      trendChart: Object.entries(byDay)
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([date, count]) => ({ date, count })),
    };
  }, [records, snapshotMap, formatCategory, formatStatus, t]);

  return (
    <div className="cp-stack-lg">
      {error && <Alert variant="error">{error}</Alert>}

      {/* Primary KPIs */}
      <div className="cp-kpi-grid">
        <StatCard label={t('officer.kpiTotal')} value={loading ? '—' : metrics.total} icon={FileText} />
        <StatCard label={t('officer.kpiActive')} value={loading ? '—' : metrics.active} icon={Clock} accentColor="#22d3ee" />
        <StatCard label={t('officer.kpiResolved')} value={loading ? '—' : metrics.resolved} icon={CheckCircle2} accentColor="#22c55e" />
        <StatCard
          label={t('officer.kpiHigh')}
          value={loading ? '—' : metrics.high}
          hint={`${metrics.unanalysedActive} ${t('officer.kpiUnanalysed').toLowerCase()}`}
          icon={AlertTriangle}
          accentColor="#f97316"
        />
        <StatCard
          label={t('officer.kpiCritical')}
          value={loading ? '—' : metrics.critical}
          hint={`${metrics.outdated} ${t('officer.kpiOutdated').toLowerCase()}`}
          icon={Flame}
          accentColor="#ef4444"
        />
        <StatCard
          label={t('officer.kpiHotspots')}
          value={radarLoading ? '…' : radarData ? radarData.hotspot_count : '—'}
          hint={radarData ? t('officer.radarEligibleWindow', { count: radarData.eligible_reports, days: radarData.window_days }) : undefined}
          icon={Radar}
          accentColor="#14b8a6"
        />
      </div>

      {/* Priority Preview + Recent Submissions */}
      <div className="cp-grid-2" style={{ alignItems: 'start' }}>
        <Card
          title={t('officer.priorityPreviewTitle')}
          action={
            <Link to="/officer/priority-queue" className="cp-btn cp-btn-ghost cp-btn-sm" style={{ textDecoration: 'none' }}>
              <span>{t('officer.viewPriorityQueue')}</span>
              <ArrowRight size={14} />
            </Link>
          }
        >
          {metrics.topPriority.length === 0 ? (
            <EmptyState
              title={t('priorities.unanalysed')}
              description={`${metrics.unanalysedActive} ${t('officer.kpiUnanalysed').toLowerCase()}.`}
              icon={ScanSearch}
            />
          ) : (
            <div className="cp-stack-sm">
              {metrics.topPriority.map(({ record, snapshot }) => (
                <Link
                  key={record.complaint_id}
                  to={`/officer/complaints/${record.complaint_id}?module=priority`}
                  className="cp-card-elevated"
                  style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, textDecoration: 'none', color: 'inherit' }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontWeight: 600, fontSize: 13.5, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {record.title}
                    </div>
                    <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 2 }}>
                      {formatCategory(record.category)} · {record.council || t('common.unassigned')}
                    </div>
                  </div>
                  <PriorityBadge level={snapshot.priority_level} score={snapshot.priority_score} />
                </Link>
              ))}
            </div>
          )}
        </Card>

        <Card
          title={t('officer.recentComplaintsTitle')}
          action={
            <Link to="/officer/complaints" className="cp-btn cp-btn-ghost cp-btn-sm" style={{ textDecoration: 'none' }}>
              <span>{t('officer.viewAllComplaints')}</span>
              <ArrowRight size={14} />
            </Link>
          }
        >
          {records.length === 0 ? (
            <EmptyState title={t('common.noData')} />
          ) : (
            <div className="cp-stack-sm">
              {records.slice(0, 5).map((r) => (
                <Link
                  key={r.complaint_id}
                  to={`/officer/complaints/${r.complaint_id}`}
                  className="cp-card-elevated"
                  style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, textDecoration: 'none', color: 'inherit' }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontWeight: 600, fontSize: 13.5, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {r.title}
                    </div>
                    <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginTop: 4 }}>
                      <CategoryBadge category={r.category} />
                      <span style={{ fontSize: 11.5, color: 'var(--text-muted)' }}>
                        {formatDateTime(r.created_at, lang)}
                      </span>
                    </div>
                  </div>
                  <StatusBadge status={r.status} />
                </Link>
              ))}
            </div>
          )}
        </Card>
      </div>

      <details className="cp-stack-md"><summary className="cp-btn cp-btn-secondary">{t("nav.analyticsReports")}</summary>
      {/* Charts Row 1 */}
      <div className="cp-grid-2">
        <Card title={t('officer.chartTrendTitle')}>
          {loading ? (
            <Skeleton height={230} />
          ) : metrics.trendChart.length === 0 ? (
            <EmptyState title={t('common.noData')} />
          ) : (
            <div style={{ width: '100%', height: 240 }}>
              <ResponsiveContainer>
                <AreaChart data={metrics.trendChart}>
                  <CartesianGrid stroke="var(--border-default)" strokeDasharray="3 3" />
                  <XAxis dataKey="date" stroke="var(--text-muted)" fontSize={11} />
                  <YAxis stroke="var(--text-muted)" fontSize={11} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{
                      background: 'var(--bg-card)',
                      border: '1px solid #25364a',
                      borderRadius: 8,
                      color: 'var(--text-primary)',
                    }}
                  />
                  <Area type="monotone" dataKey="count" stroke="#22d3ee" fill="rgba(34,211,238,0.2)" strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card title={t('officer.chartCategoryTitle')}>
          {loading ? (
            <Skeleton height={230} />
          ) : metrics.categoryChart.length === 0 ? (
            <EmptyState title={t('common.noData')} />
          ) : (
            <div style={{ width: '100%', height: 240 }}>
              <ResponsiveContainer>
                <BarChart data={metrics.categoryChart} layout="vertical" margin={{ left: 20 }}>
                  <CartesianGrid stroke="var(--border-default)" strokeDasharray="3 3" />
                  <XAxis type="number" stroke="var(--text-muted)" fontSize={11} allowDecimals={false} />
                  <YAxis type="category" dataKey="name" stroke="var(--text-muted)" fontSize={11} width={125} />
                  <Tooltip
                    contentStyle={{
                      background: 'var(--bg-card)',
                      border: '1px solid #25364a',
                      borderRadius: 8,
                      color: 'var(--text-primary)',
                    }}
                  />
                  <Bar dataKey="value" fill="#14b8a6" radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      {/* Charts Row 2 */}
      <div className="cp-grid-2">
        <Card title={t('officer.chartStatusTitle')}>
          {loading ? (
            <Skeleton height={220} />
          ) : metrics.statusChart.length === 0 ? (
            <EmptyState title={t('common.noData')} />
          ) : (
            <div style={{ width: '100%', height: 220 }}>
              <ResponsiveContainer>
                <PieChart>
                  <Pie
                    data={metrics.statusChart}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={52}
                    outerRadius={82}
                    paddingAngle={3}
                  >
                    {metrics.statusChart.map((entry, idx) => (
                      <Cell key={entry.name} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      background: 'var(--bg-card)',
                      border: '1px solid #25364a',
                      borderRadius: 8,
                      color: 'var(--text-primary)',
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card title={t('officer.chartCouncilTitle')}>
          {loading ? (
            <Skeleton height={220} />
          ) : (
            <div style={{ width: '100%', height: 220 }}>
              <ResponsiveContainer>
                <BarChart data={metrics.councilChart}>
                  <CartesianGrid stroke="var(--border-default)" strokeDasharray="3 3" />
                  <XAxis dataKey="name" stroke="var(--text-muted)" fontSize={12} />
                  <YAxis stroke="var(--text-muted)" fontSize={11} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{
                      background: 'var(--bg-card)',
                      border: '1px solid #25364a',
                      borderRadius: 8,
                      color: 'var(--text-primary)',
                    }}
                  />
                  <Bar dataKey="count" fill="#22d3ee" radius={[6, 6, 0, 0]} barSize={56} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      </details>
      {/* Hotspot Preview */}
      <Card
        title={t('officer.hotspotPreviewTitle')}
        action={
          <Link to="/officer/radar" className="cp-btn cp-btn-secondary cp-btn-sm" style={{ textDecoration: 'none' }}>
            <Radar size={14} />
            <span>{t('officer.viewRiskRadar')}</span>
          </Link>
        }
      >
        {radarError ? (
          <Alert variant="warning">{radarError}</Alert>
        ) : radarLoading ? (
          <Skeleton height={90} />
        ) : !radarData || radarData.hotspot_count === 0 ? (
          <EmptyState title={t('officer.radarNoHotspots')} icon={Radar} />
        ) : (
          <div className="cp-grid-3">
            {radarData.hotspots.slice(0, 3).map((h) => (
              <div key={h.hotspot_id} className="cp-card-elevated cp-stack-sm" style={{ gap: 6 }}>
                <div className="cp-flex-between">
                  <strong>{formatRegion(h.region)}</strong>
                  <span className={`cp-badge ${h.attention_level === 'high' ? 'cp-badge-critical' : h.attention_level === 'moderate' ? 'cp-badge-warning' : 'cp-badge-teal'}`}>
                    {h.attention_score}/100
                  </span>
                </div>
                <span style={{ fontSize: 13, color: 'var(--text-secondary)' }}>
                  {t('officer.radarCounts', { count: h.report_count, active: h.active_count, recent: h.recent_count })}
                </span>
                <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                  {(h.dominant_categories || []).map(formatCategory).join(', ')}
                </span>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
