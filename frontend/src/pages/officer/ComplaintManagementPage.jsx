import { useAuth } from '../../context/AuthContext';
import React, { useMemo, useState } from 'react';
import { Link, useOutletContext, useSearchParams } from 'react-router-dom';
import { Search, ExternalLink, ChevronLeft, ChevronRight } from 'lucide-react';
import { Card, EmptyState, Skeleton, Alert } from '../../components/ui/Card';
import { StatusBadge, PriorityBadge, CategoryBadge, AnalysisStateBadge } from '../../components/ui/Badge';
import { useI18n } from '../../i18n';
import { CATEGORY_KEYS, STATUS_KEYS, formatShortDate, getSnapshotState } from '../../utils/formatters';

const PAGE_SIZE = 10;

export default function ComplaintManagementPage() {
  const { user } = useAuth();
  const { records, snapshotMap, loading, error } = useOutletContext();
  const { t, lang, formatRegion } = useI18n();

  const [params] = useSearchParams();
  const moduleId = params.get('module');
  const moduleTitle = { photo: 'photoTitle', pattern: 'patternTitle', root_cause: 'rootCauseTitle', comeback: 'comebackTitle' }[moduleId];
  const target = typeof moduleTitle === 'string' ? '?module=' + moduleId : '';
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [regionFilter, setRegionFilter] = useState('all');
  const [councilFilter, setCouncilFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [priorityFilter, setPriorityFilter] = useState('all');
  const [analysisFilter, setAnalysisFilter] = useState('all');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [sortBy, setSortBy] = useState('newest');
  const [page, setPage] = useState(1);

  const enriched = useMemo(() => {
    return records.map((r) => {
      const snapInfo = getSnapshotState(r, snapshotMap);
      return { record: r, snapInfo };
    });
  }, [records, snapshotMap]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const fromMs = dateFrom ? Date.parse(`${dateFrom}T00:00:00Z`) : null;
    const toMs = dateTo ? Date.parse(`${dateTo}T23:59:59Z`) : null;

    const list = enriched.filter(({ record: r, snapInfo }) => {
      if (target && r.status === 'rejected') return false;
      if (categoryFilter !== 'all' && r.category !== categoryFilter) return false;
      if (regionFilter !== 'all' && (r.region || '') !== regionFilter) return false;
      if (councilFilter !== 'all' && (r.council || '') !== councilFilter) return false;
      if (statusFilter !== 'all' && r.status !== statusFilter) return false;
      if (analysisFilter !== 'all' && snapInfo.state !== analysisFilter) return false;

      if (priorityFilter !== 'all') {
        if (priorityFilter === 'unanalysed') {
          if (snapInfo.state !== 'unanalysed') return false;
        } else if (snapInfo.state !== 'current' || snapInfo.snapshot?.priority_level !== priorityFilter) {
          return false;
        }
      }

      if (fromMs !== null || toMs !== null) {
        const created = r.created_at ? Date.parse(r.created_at) : NaN;
        if (Number.isNaN(created)) return false;
        if (fromMs !== null && created < fromMs) return false;
        if (toMs !== null && created > toMs) return false;
      }

      if (!q) return true;
      return [r.title, r.description, r.address, r.complaint_id].some((v) =>
        String(v || '').toLowerCase().includes(q)
      );
    });

    list.sort((a, b) => {
      if (sortBy === 'oldest') {
        return Date.parse(a.record.created_at || 0) - Date.parse(b.record.created_at || 0);
      }
      if (sortBy === 'updated') {
        return Date.parse(b.record.updated_at || 0) - Date.parse(a.record.updated_at || 0);
      }
      if (sortBy === 'priority_high') {
        const sa = a.snapInfo.state === 'current' ? (a.snapInfo.snapshot?.priority_score ?? -1) : -1;
        const sb = b.snapInfo.state === 'current' ? (b.snapInfo.snapshot?.priority_score ?? -1) : -1;
        return sb - sa;
      }
      if (sortBy === 'priority_low') {
        const sa = a.snapInfo.state === 'current' ? (a.snapInfo.snapshot?.priority_score ?? 999) : 999;
        const sb = b.snapInfo.state === 'current' ? (b.snapInfo.snapshot?.priority_score ?? 999) : 999;
        return sa - sb;
      }
      return Date.parse(b.record.created_at || 0) - Date.parse(a.record.created_at || 0);
    });

    return list;
  }, [
    enriched, target,
    search,
    categoryFilter,
    regionFilter,
    councilFilter,
    statusFilter,
    priorityFilter,
    analysisFilter,
    dateFrom,
    dateTo,
    sortBy,
  ]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pageItems = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  function resetAll() {
    setSearch('');
    setCategoryFilter('all');
    setRegionFilter('all');
    setCouncilFilter('all');
    setStatusFilter('all');
    setPriorityFilter('all');
    setAnalysisFilter('all');
    setDateFrom('');
    setDateTo('');
    setSortBy('newest');
    setPage(1);
  }

  return (
    <div className="cp-stack-lg">
      {error && <Alert variant="error">{error}</Alert>}

      {target && <Alert variant="info">{t('ai.chooseComplaint')} - {t('ai.' + moduleTitle)}</Alert>}
      <Card title={t('officer.managementTitle')} subtitle={t('officer.managementSubtitle')}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: 12 }}>
          <div className="cp-field" style={{ gridColumn: "1 / -1" }}>
            <label className="cp-label" htmlFor="off-search">{t('common.search')}</label>
            <div style={{ position: 'relative' }}>
              <Search size={15} style={{ position: 'absolute', left: 11, top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)' }} />
              <input
                id="off-search"
                type="search"
                className="cp-input"
                style={{ paddingLeft: 34 }}
                placeholder={t('officer.filterSearch')}
                value={search}
                onChange={(e) => { setSearch(e.target.value); setPage(1); }}
              />
            </div>
          </div>

          <div className="cp-field">
            <label className="cp-label" htmlFor="off-cat">{t('officer.filterCategory')}</label>
            <select id="off-cat" className="cp-select" value={categoryFilter} onChange={(e) => { setCategoryFilter(e.target.value); setPage(1); }}>
              <option value="all">{t('common.all')}</option>
              {CATEGORY_KEYS.map((k) => <option key={k} value={k}>{t(`categories.${k}`)}</option>)}
            </select>
          </div>

          <div className="cp-field">
            <label className="cp-label" htmlFor="off-reg">{t('officer.filterRegion')}</label>
            <select id="off-reg" className="cp-select" value={regionFilter} onChange={(e) => { setRegionFilter(e.target.value); setPage(1); }}>
              <option value="all">{t('common.all')}</option>
              <option value="island">{t('regions.island')}</option>
              <option value="mainland">{t('regions.mainland')}</option>
            </select>
          </div>

          <div className="cp-field">
            <label className="cp-label" htmlFor="off-cn">{t('officer.filterCouncil')}</label>
            <select id="off-cn" className="cp-select" value={councilFilter} onChange={(e) => { setCouncilFilter(e.target.value); setPage(1); }}>
              <option value="all">{t('common.all')}</option>
              <option value={user.government_scope}>{user.government_scope}</option>
            </select>
          </div>

          <div className="cp-field">
            <label className="cp-label" htmlFor="off-st">{t('officer.filterStatus')}</label>
            <select id="off-st" className="cp-select" value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}>
              <option value="all">{t('common.all')}</option>
              {STATUS_KEYS.map((k) => <option key={k} value={k}>{t(`statuses.${k}`)}</option>)}
            </select>
          </div>

          <div className="cp-field">
            <label className="cp-label" htmlFor="off-pri">{t('officer.filterPriority')}</label>
            <select id="off-pri" className="cp-select" value={priorityFilter} onChange={(e) => { setPriorityFilter(e.target.value); setPage(1); }}>
              <option value="all">{t('common.all')}</option>
              <option value="critical">{t('priorities.critical')}</option>
              <option value="high">{t('priorities.high')}</option>
              <option value="medium">{t('priorities.medium')}</option>
              <option value="low">{t('priorities.low')}</option>
              <option value="unanalysed">{t('priorities.unanalysed')}</option>
            </select>
          </div>

          <div className="cp-field">
            <label className="cp-label" htmlFor="off-ana">{t('officer.filterAnalysis')}</label>
            <select id="off-ana" className="cp-select" value={analysisFilter} onChange={(e) => { setAnalysisFilter(e.target.value); setPage(1); }}>
              <option value="all">{t('common.all')}</option>
              <option value="current">{t('officer.analysisStateCurrent')}</option>
              <option value="outdated">{t('officer.analysisStateOutdated')}</option>
              <option value="unanalysed">{t('officer.analysisStateUnanalysed')}</option>
            </select>
          </div>

          <div className="cp-field">
            <label className="cp-label" htmlFor="off-from">{t('common.from')}</label>
            <input id="off-from" type="date" className="cp-input" value={dateFrom} onChange={(e) => { setDateFrom(e.target.value); setPage(1); }} />
          </div>

          <div className="cp-field">
            <label className="cp-label" htmlFor="off-to">{t('common.to')}</label>
            <input id="off-to" type="date" className="cp-input" value={dateTo} onChange={(e) => { setDateTo(e.target.value); setPage(1); }} />
          </div>

          <div className="cp-field">
            <label className="cp-label" htmlFor="off-sort">{t('officer.sortBy')}</label>
            <select id="off-sort" className="cp-select" value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
              <option value="newest">{t('officer.sortNewest')}</option>
              <option value="oldest">{t('officer.sortOldest')}</option>
              <option value="priority_high">{t('officer.sortPriorityHigh')}</option>
              <option value="priority_low">{t('officer.sortPriorityLow')}</option>
              <option value="updated">{t('officer.sortUpdated')}</option>
            </select>
          </div>
        </div>

        <div className="cp-flex-between" style={{ marginTop: 14 }}>
          <span style={{ fontSize: 13, color: 'var(--text-secondary)' }}>
            {filtered.length === 0
              ? '0 / 0'
              : t('officer.showingRange', {
                  from: (safePage - 1) * PAGE_SIZE + 1,
                  to: Math.min(safePage * PAGE_SIZE, filtered.length),
                  total: filtered.length,
                })}
          </span>
          <button type="button" className="cp-btn cp-btn-ghost cp-btn-sm" onClick={resetAll}>
            {t('common.resetFilters')}
          </button>
        </div>
      </Card>

      {loading ? (
        <Skeleton height={300} />
      ) : pageItems.length === 0 ? (
        <EmptyState title={t('resident.noFilteredComplaints')} />
      ) : (
        <div className="cp-table-wrap">
          <table className="cp-table">
            <thead>
              <tr>
                <th>{t('resident.referenceId')}</th>
                <th>{t('resident.complaintTitle')}</th>
                <th>{t('officer.filterCategory')}</th>
                <th>{t('officer.filterRegion')} / {t('officer.filterCouncil')}</th>
                <th>{t('officer.filterStatus')}</th>
                <th>{t('officer.filterPriority')}</th>
                <th>{t('officer.filterAnalysis')}</th>
                <th>{t('resident.submittedOn')}</th>
                <th>{t('common.viewDetails')}</th>
              </tr>
            </thead>
            <tbody>
              {pageItems.map(({ record: r, snapInfo }) => (
                <tr key={r.complaint_id}>
                  <td className="cp-mono">{String(r.complaint_id).slice(0, 8)}…</td>
                  <td>
                    <Link to={`/officer/complaints/${r.complaint_id}${target}`} style={{ fontWeight: 600, color: 'var(--text-primary)' }}>
                      {r.title} {['anonymous','identity_protected'].includes(r.reporting_mode) && <span className="cp-badge">{t(r.reporting_mode === 'anonymous' ? 'privacy.anonymous' : 'privacy.protected')}</span>}
                    </Link>
                    {r.address && (
                      <div style={{ fontSize: 11.5, color: 'var(--text-muted)', maxWidth: 220, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {r.address}
                      </div>
                    )}
                  </td>
                  <td><CategoryBadge category={r.category} /></td>
                  <td style={{ fontSize: 12.5 }}>
                    <div>{formatRegion(r.region)}</div>
                    <div style={{ color: 'var(--text-muted)' }}>{r.council || t('common.unassigned')}</div>
                  </td>
                  <td><StatusBadge status={r.status} /></td>
                  <td>
                    <PriorityBadge
                      level={snapInfo.snapshot?.priority_level}
                      score={snapInfo.snapshot?.priority_score}
                      outdated={snapInfo.state === 'outdated'}
                    />
                  </td>
                  <td><AnalysisStateBadge state={snapInfo.state} /></td>
                  <td style={{ fontSize: 12.5, whiteSpace: 'nowrap' }}>{formatShortDate(r.created_at, lang)}</td>
                  <td>
                    <Link
                      to={`/officer/complaints/${r.complaint_id}${target}`}
                      className="cp-btn cp-btn-secondary cp-btn-sm"
                      style={{ textDecoration: 'none' }}
                    >
                      <ExternalLink size={13} />
                      <span>{t('officer.openWorkspace')}</span>
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {totalPages > 1 && (
        <div className="cp-flex-between">
          <button
            type="button"
            className="cp-btn cp-btn-secondary cp-btn-sm"
            disabled={safePage <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
          >
            <ChevronLeft size={15} />
            <span>{t('common.previous')}</span>
          </button>
          <span style={{ fontSize: 13, color: 'var(--text-secondary)' }}>
            Page {safePage} / {totalPages}
          </span>
          <button
            type="button"
            className="cp-btn cp-btn-secondary cp-btn-sm"
            disabled={safePage >= totalPages}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
          >
            <span>{t('common.next')}</span>
            <ChevronRight size={15} />
          </button>
        </div>
      )}
    </div>
  );
}
