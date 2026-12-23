import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useOutletContext } from 'react-router-dom';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { Radar, RotateCcw, RefreshCw, ExternalLink } from 'lucide-react';
import { fetchCivicHotspots } from '../../api';
import { Card, StatCard, Alert, EmptyState, Skeleton } from '../../components/ui/Card';
import { StatusBadge, CategoryBadge } from '../../components/ui/Badge';
import { useI18n } from '../../i18n';
import { CATEGORY_KEYS, STATUS_KEYS, formatDateTime, formatNumber } from '../../utils/formatters';

const PENANG_CENTER = [5.36, 100.36];
const ATTENTION_COLORS = {
  high: '#ef4444',
  moderate: '#f59e0b',
  low: '#14b8a6',
};

export default function CivicRiskRadarPage() {
  const { records, complaintLookup, refresh } = useOutletContext();
  const { t, lang, formatCategory, formatRegion, formatStatus } = useI18n();

  const [windowDays, setWindowDays] = useState(30);
  const [regionFilter, setRegionFilter] = useState('all');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [attentionFilter, setAttentionFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [showRadii, setShowRadii] = useState(true);

  const [radarData, setRadarData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selectedHotspot, setSelectedHotspot] = useState(null);
  const [scan, setScan] = useState(0);

  const mapContainerRef = useRef(null);
  const mapRef = useRef(null);
  const layerGroupRef = useRef(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError('');
    setRadarData(null);
    setSelectedHotspot(null);
    fetchCivicHotspots(windowDays, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) setRadarData(res);
      })
      .catch((err) => {
        if (!controller.signal.aborted) setError(err.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [windowDays, scan]);

  const displayedHotspots = useMemo(() => {
    const list = Array.isArray(radarData?.hotspots) ? radarData.hotspots : [];
    return list.filter((h) => {
      if (regionFilter !== 'all' && h.region !== regionFilter) return false;
      if (attentionFilter !== 'all' && h.attention_level !== attentionFilter) return false;
      if (categoryFilter !== 'all' || statusFilter !== 'all') {
        return h.complaint_ids.some((id) => {
          const member = complaintLookup[id];
          return member && (categoryFilter === 'all' || member.category === categoryFilter)
            && (statusFilter === 'all' || member.status === statusFilter);
        });
      }
      return true;
    });
  }, [radarData, regionFilter, attentionFilter, categoryFilter, statusFilter, complaintLookup]);

  useEffect(() => {
    if (selectedHotspot && !displayedHotspots.includes(selectedHotspot)) setSelectedHotspot(null);
  }, [displayedHotspots, selectedHotspot]);

  const displayedComplaints = useMemo(() => {
    if (!radarData) return [];
    const start = Date.parse(radarData.window_start);
    const end = Date.parse(radarData.as_of);
    const members = new Set(displayedHotspots.flatMap(h => h.complaint_ids));
    return records.filter((r) => {
      if (attentionFilter !== 'all' && !members.has(r.complaint_id)) return false;
      if (r.latitude == null || r.longitude == null || r.status === 'rejected') return false;
      const created = Date.parse(r.created_at);
      if (!(created >= start && created <= end)) return false;
      if (regionFilter !== 'all' && (r.region || 'unknown') !== regionFilter) return false;
      if (categoryFilter !== 'all' && r.category !== categoryFilter) return false;
      if (statusFilter !== 'all' && r.status !== statusFilter) return false;
      return true;
    });
  }, [records, radarData, regionFilter, categoryFilter, statusFilter, displayedHotspots, attentionFilter]);

  useEffect(() => {
    if (!mapContainerRef.current) return undefined;
    const map = L.map(mapContainerRef.current, { minZoom: 10 }).setView(PENANG_CENTER, 11);
    mapRef.current = map;

    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);

    layerGroupRef.current = L.layerGroup().addTo(map);

    const observer = new ResizeObserver(() => map.invalidateSize({ pan: false }));
    observer.observe(mapContainerRef.current);
    return () => {
      observer.disconnect();
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const layer = layerGroupRef.current;
    if (!layer) return;
    layer.clearLayers();

    const clusterMemberIds = new Set();
    displayedHotspots.forEach((h) => {
      (h.complaint_ids || []).forEach((id) => clusterMemberIds.add(id));
    });

    // Plot complaint markers
    displayedComplaints.forEach((r) => {
      const inHotspot = clusterMemberIds.has(r.complaint_id);
      const marker = L.circleMarker([r.latitude, r.longitude], {
        radius: inHotspot ? 6 : 5,
        color: inHotspot ? '#22d3ee' : '#94a3b8',
        fillColor: inHotspot ? '#22d3ee' : '#64748b',
        fillOpacity: 0.8,
        weight: 1.5,
      });
      const popup = document.createElement('div');
      popup.style.minWidth = '180px';
      const title = document.createElement('strong');
      title.textContent = r.title;
      const details = document.createElement('small');
      details.textContent = `${formatCategory(r.category)} · ${formatStatus(r.status)}`;
      const link = document.createElement('a');
      link.href = `/officer/complaints/${encodeURIComponent(r.complaint_id)}`;
      link.textContent = t('officer.openWorkspace');
      popup.append(title, document.createElement('br'), details, document.createElement('br'), link);
      marker.bindPopup(popup);
      marker.addTo(layer);
    });

    // Plot hotspot centers and optional 250m reference radius circles
    displayedHotspots.forEach((h) => {
      const color = ATTENTION_COLORS[h.attention_level] || '#14b8a6';
      const center = [h.center.latitude, h.center.longitude];

      if (showRadii) {
        L.circle(center, {
          interactive: false,
          radius: radarData.eps_m,
          color,
          fillColor: color,
          fillOpacity: 0.12,
          weight: 1.5,
          dashArray: '5 4',
        }).addTo(layer);
      }

      const centerMarker = L.circleMarker(center, {
        radius: 10,
        color: '#080f19',
        fillColor: color,
        fillOpacity: 0.95,
        weight: 2.5,
      });
      centerMarker.on('click', () => setSelectedHotspot(h));
      centerMarker.bindTooltip(`${h.hotspot_id} · ${t('officer.radarReportCount', { count: h.report_count })} (${h.attention_score}/100)`);
      centerMarker.addTo(layer);
    });
  }, [displayedComplaints, displayedHotspots, showRadii, radarData, formatCategory, formatStatus, t]);

  const showHotspotDetails = Boolean(selectedHotspot);
  useEffect(() => {
    mapRef.current?.invalidateSize();
  }, [showHotspotDetails]);

  function resetView() {
    mapRef.current?.setView(PENANG_CENTER, 11);
  }

  return (
    <div className="cp-stack-lg">
      {error && <Alert variant="error">{error}</Alert>}

      {/* Controls */}
      <Card
        title={t('officer.radarTitle')}
        subtitle={t('officer.radarSubtitle')}
        action={
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button
              type="button"
              className="cp-btn cp-btn-primary cp-btn-sm"
              disabled={loading}
              onClick={() => { refresh(true); setScan((current) => current + 1); }}
            >
              <RefreshCw size={14} />
              <span>{t('officer.radarRescan')}</span>
            </button>
            <button type="button" className="cp-btn cp-btn-secondary cp-btn-sm" onClick={resetView}>
              <RotateCcw size={14} />
              <span>{t('officer.radarResetView')}</span>
            </button>
          </div>
        }
      >
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 12 }}>
          <div className="cp-field">
            <label className="cp-label" htmlFor="rad-win">{t('officer.radarWindow')}</label>
            <select id="rad-win" className="cp-select" value={windowDays} onChange={(e) => setWindowDays(Number(e.target.value))}>
              {[7, 30, 90, 180, 365].map((d) => (
                <option key={d} value={d}>{t('common.days', { count: d })}</option>
              ))}
            </select>
          </div>
          <div className="cp-field">
            <label className="cp-label" htmlFor="rad-reg">{t('officer.radarRegionFilter')}</label>
            <select id="rad-reg" className="cp-select" value={regionFilter} onChange={(e) => setRegionFilter(e.target.value)}>
              <option value="all">{t('common.all')}</option>
              <option value="island">{t('regions.island')}</option>
              <option value="mainland">{t('regions.mainland')}</option>
              <option value="unknown">{t('regions.unknown')}</option>
            </select>
          </div>
          <div className="cp-field">
            <label className="cp-label" htmlFor="rad-cat">{t('officer.radarCategoryFilter')}</label>
            <select id="rad-cat" className="cp-select" value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)}>
              <option value="all">{t('common.all')}</option>
              {CATEGORY_KEYS.map((k) => <option key={k} value={k}>{t(`categories.${k}`)}</option>)}
            </select>
          </div>
          <div className="cp-field">
            <label className="cp-label" htmlFor="rad-att">{t('officer.radarAttentionFilter')}</label>
            <select id="rad-att" className="cp-select" value={attentionFilter} onChange={(e) => setAttentionFilter(e.target.value)}>
              <option value="all">{t('common.all')}</option>
              <option value="high">{t('priorities.high')}</option>
              <option value="moderate">{t('officer.radarModerate')}</option>
              <option value="low">{t('priorities.low')}</option>
            </select>
          </div>
          <div className="cp-field">
            <label className="cp-label" htmlFor="rad-st">{t('officer.radarStatusFilter')}</label>
            <select id="rad-st" className="cp-select" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="all">{t('common.all')}</option>
              {STATUS_KEYS.filter((s) => s !== 'rejected').map((k) => (
                <option key={k} value={k}>{t(`statuses.${k}`)}</option>
              ))}
            </select>
          </div>
        </div>

        <div className="cp-flex-between" style={{ marginTop: 12 }}>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: 8, fontSize: 13, cursor: 'pointer' }}>
            <input type="checkbox" checked={showRadii} onChange={(e) => setShowRadii(e.target.checked)} />
            <span>{t('officer.radarShowRadii')}</span>
          </label>
          <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
            {t('officer.radarClusterRecomputeNote')}
          </span>
        </div>
      </Card>

      {/* Summary KPIs */}
      <div className="cp-kpi-grid">
        <StatCard label={t('officer.radarEligible')} value={radarData?.eligible_reports ?? '—'} icon={Radar} />
        <StatCard label={t('officer.radarDetected')} value={radarData ? displayedHotspots.length : '—'} icon={Radar} accentColor="#ef4444" />
        <StatCard label={t('officer.radarIsolated')} value={radarData?.isolated_reports ?? '—'} icon={Radar} accentColor="#94a3b8" />
        <StatCard label={t('officer.radarMissing')} value={radarData ? radarData.excluded?.invalid_or_missing_fields ?? 0 : '—'} icon={Radar} accentColor="#f59e0b" />
      </div>

      {/* Full-Width Map + Optional Selected Hotspot Drawer */}
      <div className="cp-radar-grid" style={{ display: 'grid', gridTemplateColumns: selectedHotspot ? 'minmax(0, 2fr) minmax(290px, 1fr)' : '1fr', gap: 18, alignItems: 'start' }}>
        <Card>
          <div
            ref={mapContainerRef}
            className="cp-map-dark"
            style={{
              height: 480,
              width: '100%',
              borderRadius: 'var(--radius-md)',
              border: '1px solid var(--border-default)',
              zIndex: 0,
            }}
          />
          <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', marginTop: 12, fontSize: 12, color: 'var(--text-secondary)' }}>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
              <span style={{ width: 10, height: 10, borderRadius: '50%', background: '#ef4444' }} /> {t('officer.radarHighLegend')}
            </span>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
              <span style={{ width: 10, height: 10, borderRadius: '50%', background: '#f59e0b' }} /> {t('officer.radarModerateLegend')}
            </span>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
              <span style={{ width: 10, height: 10, borderRadius: '50%', background: '#14b8a6' }} /> {t('officer.radarLowLegend')}
            </span>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
              <span style={{ width: 10, height: 10, borderRadius: '50%', background: '#22d3ee' }} /> {t('officer.radarMember')}
            </span>
          </div>
          {showRadii && <p className="cp-help" style={{ marginTop: 8 }}>{t('officer.radarRadiiNote')}</p>}
        </Card>

        {selectedHotspot && (
          <Card
            title={t('officer.radarHotspot', { id: selectedHotspot.hotspot_id })}
            subtitle={`${formatRegion(selectedHotspot.region)} · ${selectedHotspot.attention_score}/100 (${selectedHotspot.attention_level === 'moderate' ? t('officer.radarModerate') : t(`priorities.${selectedHotspot.attention_level}`)})`}
            action={
              <button type="button" className="cp-btn cp-btn-ghost cp-btn-sm" onClick={() => setSelectedHotspot(null)}>
                {t('common.close')}
              </button>
            }
          >
            <div className="cp-stack-sm">
              <div className="cp-card-elevated" style={{ fontSize: 13 }}>
                <div>{t('officer.radarCounts', { count: selectedHotspot.report_count, active: selectedHotspot.active_count, recent: selectedHotspot.recent_count })}</div>
                <div className="cp-mono" style={{ marginTop: 4, color: 'var(--text-muted)' }}>
                  {t('officer.radarCenter')}: {formatNumber(selectedHotspot.center.latitude, 5)}, {formatNumber(selectedHotspot.center.longitude, 5)}
                </div>
              </div>

              <div>
                <strong style={{ fontSize: 12.5, display: 'block', marginBottom: 6 }}>{t('officer.radarBreakdown')}</strong>
                <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                  {Object.entries(selectedHotspot.category_counts || {}).map(([cat, count]) => (
                    <span key={cat} className="cp-badge cp-badge-neutral">
                      {formatCategory(cat)}: {count}
                    </span>
                  ))}
                </div>
              </div>

              <div>
                <strong style={{ fontSize: 12.5, display: 'block', marginBottom: 6 }}>{t('officer.radarMembers')}</strong>
                <div className="cp-stack-sm" style={{ maxHeight: 240, overflowY: 'auto' }}>
                  {(selectedHotspot.complaint_ids || []).map((id) => {
                    const rec = complaintLookup[id];
                    return (
                      <Link
                        key={id}
                        to={`/officer/complaints/${id}`}
                        className="cp-card-elevated"
                        style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, textDecoration: 'none', color: 'inherit' }}
                      >
                        <div style={{ minWidth: 0 }}>
                          <div style={{ fontSize: 13, fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {rec?.title || id}
                          </div>
                          {rec && <StatusBadge status={rec.status} />}
                        </div>
                        <ExternalLink size={14} />
                      </Link>
                    );
                  })}
                </div>
              </div>
            </div>
          </Card>
        )}
      </div>

      {/* Hotspot List */}
      <Card title={t('officer.radarDetected')} subtitle={radarData?.as_of ? t('common.asOf', { date: formatDateTime(radarData.as_of, lang) }) : undefined}>
        {error ? null : loading ? (
          <Skeleton height={120} />
        ) : displayedHotspots.length === 0 ? (
          <EmptyState title={t('officer.radarNoHotspots')} icon={Radar} />
        ) : (
          <div className="cp-grid-3">
            {displayedHotspots.map((h) => (
              <div
                key={h.hotspot_id}
                className="cp-card-elevated cp-stack-sm"
                style={{ cursor: 'pointer', borderColor: selectedHotspot?.hotspot_id === h.hotspot_id ? 'var(--accent-cyan)' : undefined }}
                onClick={() => {
                  setSelectedHotspot(h);
                  mapRef.current?.setView([h.center.latitude, h.center.longitude], 15);
                }}
              >
                <div className="cp-flex-between">
                  <strong>{formatRegion(h.region)}</strong>
                  <span className={`cp-badge ${h.attention_level === 'high' ? 'cp-badge-critical' : h.attention_level === 'moderate' ? 'cp-badge-warning' : 'cp-badge-teal'}`}>
                    {h.attention_score}/100 · {h.attention_level === 'moderate' ? t('officer.radarModerate') : t(`priorities.${h.attention_level}`)}
                  </span>
                </div>
                <div style={{ fontSize: 13, color: 'var(--text-secondary)' }}>
                  {t('officer.radarCounts', { count: h.report_count, active: h.active_count, recent: h.recent_count })}
                </div>
                <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                  {(h.dominant_categories || []).map((c) => <CategoryBadge key={c} category={c} />)}
                </div>
                <span className="cp-mono" style={{ color: 'var(--text-muted)' }}>{h.hotspot_id}</span>
              </div>
            ))}
          </div>
        )}
      </Card>

      {Array.isArray(radarData?.limitations) && (
        <Alert variant="info">
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            {radarData.limitations.map((l, i) => <li key={i}>{l}</li>)}
          </ul>
        </Alert>
      )}
    </div>
  );
}
