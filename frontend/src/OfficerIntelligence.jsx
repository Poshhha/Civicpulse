import React, { useEffect, useState, useRef } from 'react';
import { fetchComplaintIntelligence, fetchCivicHotspots, fetchSavedComplaintIntelligence } from './api';
import './officer-intelligence.css';

const asList = value => Array.isArray(value) ? value : [];
const label = value => typeof value === 'string' && value ? value.replaceAll('_', ' ') : 'Not available';
const number = (value, digits = 1) => typeof value === 'number' && Number.isFinite(value) ? value.toFixed(digits) : 'Not available';
const score = (value, max = 1) => typeof value === 'number' && Number.isFinite(value) ? `${value.toFixed(max === 1 ? 3 : 1)}/${max}` : 'Not available';
const formatTime = value => value && !Number.isNaN(new Date(value).getTime()) ? new Date(value).toLocaleString() : 'Not available';
function Notes({ values }) {
  const notes = asList(values).filter(v => typeof v === 'string' && v);
  return notes.length ? <ul className="cp-ai-notes">{notes.map((v,i) => <li key={i}>{v}</li>)}</ul> : null;
}
function Advice({ title, value }) {
  if (typeof value === 'string' && value) return <p><b>{title}: </b>{value}</p>;
  if (Array.isArray(value) && value.length) return <><b>{title}</b><Notes values={value}/></>;
  return null;
}
function Status({ value, reason }) {
  return <><span className="cp-ai-status">{label(value)}</span>{typeof reason === 'string' && <p>{reason}</p>}</>;
}
function Panel({ title, children }) {
  return <section className="cp-ai-panel"><h4>{title}</h4>{children}</section>;
}
// Abort in-flight reads on unmount. Never persist officer-only results in browser storage.
function useAnalysis(request) {
  const [state, setState] = useState({ data: null, loading: false, error: '' });
  const controller = useRef(null);
  useEffect(() => () => controller.current?.abort(), []);
  async function run(...args) {
    controller.current?.abort();
    const active = new AbortController();
    controller.current = active;
    setState({ data: null, loading: true, error: '' });
    try {
      const data = await request(...args, active.signal);
      if (!active.signal.aborted) setState({ data, loading: false, error: '' });
    } catch (error) {
      if (!active.signal.aborted) setState({ data: null, loading: false, error: error.message || 'Analysis unavailable.' });
    }
  }
  return { ...state, run };
}
function Pattern({ data }) {
  if (!data) return <Panel title="Complaint Pattern Finder"><p>No result returned.</p></Panel>;
  const matches = asList(data.related_complaints);
  return <Panel title="Complaint Pattern Finder">
    <Status value={data.status} reason={data.reason}/>
    {matches.length ? <><p>{matches.length} potential related report(s). Scores are not probabilities.</p><div className="cp-ai-list">{matches.map((m,i) => <div className="cp-ai-item" key={m.complaint?.complaint_id || i}>
      <b>{label(m.complaint?.category)}</b><p>{m.complaint?.description || 'Description unavailable'}</p>
      <div className="cp-ai-metrics"><span>Match: {score(m.matching_score)}</span><span>Distance: {number(m.matching_factors?.distance_m)} m</span><span>Gap: {number(m.matching_factors?.hours_apart)} h</span></div>
      <small>Reference: {m.complaint?.complaint_id || 'Not available'}</small><Notes values={m.explanation}/>
    </div>)}</div></> : <p>No potential matches returned. This does not rule out a relationship.</p>}
    <Notes values={data.warnings}/>
  </Panel>;
}
function RootCause({ data }) {
  if (!data) return <Panel title="Root-Cause Detective"><p>No result returned.</p></Panel>;
  const hypotheses = asList(data.hypotheses);
  return <Panel title="Root-Cause Detective">
    <Status value={data.status} reason={data.reason}/>
    <p>Possible causes only — officer inspection required.</p>
    {hypotheses.length ? <div className="cp-ai-list">{hypotheses.map((h,i) => <div className="cp-ai-item" key={h.scenario_id || i}>
      <div className="cp-ai-row"><b>{i+1}. {h.root_cause || 'Possible cause'}</b><span className="cp-ai-score">{score(h.matching_score,100)}</span></div>
      <Advice title="Recommended investigation" value={h.recommended_investigation}/><Advice title="Recommended actions" value={h.recommended_actions}/>
      <Advice title="Department to verify" value={h.responsible_department}/>
      <Advice title="Inspection evidence still needed" value={h.missing_evidence?.inspection_not_verified}/>
      <Advice title="Severity indicators to check" value={h.severity_indicators_to_check}/>
    </div>)}</div> : <p>No ranked hypotheses returned.</p>}
    <Notes values={data.warnings}/><Advice title="Next step" value={data.next_step}/>
  </Panel>;
}
function Comeback({ data }) {
  if (!data) return <Panel title="Problem Comeback Detector"><p>No result returned.</p></Panel>;
  const candidates = asList(data.previous_incident_candidates);
  return <Panel title="Problem Comeback Detector">
    <Status value={data.recurrence_status || data.status} reason={data.reason}/>
    {candidates.length ? <div className="cp-ai-list">{candidates.map((m,i) => <div className="cp-ai-item" key={m.representative_complaint_id || i}>
      <div className="cp-ai-row"><b>{label(m.category)}</b><span className="cp-ai-score">{score(m.matching_score)}</span></div>
      <p>{label(m.decision)}</p><p>Recorded closure: {formatTime(m.previous_resolution_time)}</p>
      <div className="cp-ai-metrics"><span>Days since closure: {number(m.days_since_resolution)}</span><span>Distance: {number(m.geographical_distance_m)} m</span></div>
      <small>Reference: {m.representative_complaint_id || 'Not available'}</small><Notes values={m.supporting_factors}/>
    </div>)}</div> : <p>No previous incident candidates returned.</p>}
    <Advice title="Recommended investigation" value={data.recommended_investigation}/><Notes values={data.warnings}/>
    <p>Potential recurrence is not proof of a failed repair.</p>
  </Panel>;
}
function SmartPriority({ data }) {
  if (!data) return <Panel title="Smart Priority Assistant"><p>No priority result returned.</p></Panel>;
  if (data.status !== 'review_required' || !data.level) return <Panel title="Smart Priority Assistant"><Status value={data.status} reason={data.reason}/></Panel>;
  const colours = {critical:'#991b1b',high:'#9a3412',medium:'#854d0e',low:'#176b68'};
  return <Panel title="Smart Priority Assistant">
    <div className="cp-ai-row"><b style={{color:colours[data.level] || '#18313b',textTransform:'uppercase'}}>{data.level} priority</b><span className="cp-ai-score">{score(data.score,100)}</span></div>
    <p>{data.recommendation}</p><p>Waiting: {number(data.waiting_hours)} hours</p>
    {data.benchmark && <p>NYC historical closure reference: median {number(data.benchmark.p50_hours)} h · 90th percentile {number(data.benchmark.p90_hours)} h ({data.benchmark.n} closed records). Not a Penang service deadline.</p>}
    <Advice title="Reported safety signals" value={data.reported_safety_signals}/><Advice title="Reported impact signals" value={data.reported_impact_signals}/>
    <details><summary>Score breakdown and limitations</summary><ul>{Object.entries(data.score_components || {}).map(([k,v]) => <li key={k}>{label(k)}: {number(v,2)} points</li>)}</ul><Notes values={data.limitations}/></details>
    <p>Officer verification required. Score is not a probability.</p>
  </Panel>;
}

function PhotoIdentifier({data, record}) {
  return <Panel title="AI Photo Identifier">
    {!data ? <p>Not included in this saved analysis. Analyse again.</p> : <>
      <Status value={data.status} reason={data.reason}/>
      {data.status === 'review_required' && <>
        <p>Reported category: {label(record.category)}</p>
        <p>AI suggested category: {label(data.category)}</p>
        <p>Decision: {data.accepted ? 'Suggested category available' : 'AI abstained'}; officer review required.</p>
        <p>Image prediction: {label(data.image_prediction?.category)} ({score(data.image_prediction?.matching_score)})</p>
        <p>Text prediction: {label(data.text_prediction?.category)} ({score(data.text_prediction?.matching_score)})</p>
        <p>Decision method: {label(data.decision_method)}</p>
        {data.image_out_of_scope && <p>Image outside supported scope; visual evidence excluded.</p>}
        <Notes values={data.review_reasons}/>
        <h5>Visual evidence</h5>
        {asList(data.visual_evidence).length ? <ul>{asList(data.visual_evidence).map((v,i)=><li key={i}>{label(v.label)}: {label(v.state)} ({score(v.score)})</li>)}</ul> : <p>No visual evidence available.</p>}
        <p>Matching scores are not calibrated probabilities. No automatic category or status change.</p>
      </>}
    </>}
  </Panel>;
}

export function ComplaintIntelligence({ record, onSaved }) {
  const { data, loading, error, run } = useAnalysis(async (id, saved, signal) => {
    const result = saved ? await fetchSavedComplaintIntelligence(id, signal) : await fetchComplaintIntelligence(id, signal);
    if (!saved && !signal.aborted && result._snapshot) onSaved?.();
    return result;
  });
  const live = ['resident_submission','municipal_record','synthetic'].includes(record.data_origin);
  const hasLocation = record.latitude != null && record.longitude != null;
  if (!live || record.status === 'rejected') return null;
  return <div className="cp-ai-wrap">
    {record.data_origin === 'synthetic' && (
      <p className="cp-snapshot-note" role="status">
        <strong>Synthetic / Demo Complaint:</strong> Isolated from live operational statistics and genuine complaint pools. External council referrals are blocked.
      </p>
    )}
    <div className="cp-ai-row"><div><h3>Complaint intelligence</h3><p>AI decision support · officer verification required</p></div><div className="cp-snapshot-actions"><button type="button" className="cp-ai-button" disabled={loading} onClick={() => run(record.complaint_id, false)}>{loading ? 'Working…' : data ? 'Analyse again' : 'Analyse Complaint'}</button><button type="button" className="nav-button" disabled={loading} onClick={() => run(record.complaint_id, true)}>Load saved analysis</button></div></div>
    {!hasLocation && <p className="cp-ai-notice">Location is missing. Pattern and recurrence matching require coordinates.</p>}
    {loading && <p role="status">Running the AI modules. First analysis may need to load the models.</p>}
    {error && <p role="alert" className="cp-ai-error">{error} Try again or check the backend terminal.</p>}
    {data?._snapshot && <p className="cp-snapshot-note">Saved {formatTime(data._snapshot.saved_at)} · {data._snapshot.record_changed ? "Complaint changed since analysis; run again." : "Historical snapshot; waiting time and other reports may have changed."}</p>}
    {data && (data.status === 'not_applicable' ? <p>{data.reason}</p> : <>
      <div className="cp-ai-grid"><PhotoIdentifier data={data.photo_identifier} record={record}/><Pattern data={data.pattern_finder}/><RootCause data={data.root_cause}/><Comeback data={data.comeback_detector}/><SmartPriority data={data.smart_priority}/></div>
      <Notes values={data.limitations}/>
    </>)}
  </div>;
}
export function CivicRiskRadar() {
  const [days, setDays] = useState(30);
  const { data, loading, error, run } = useAnalysis(fetchCivicHotspots);
  const hotspots = asList(data?.hotspots);
  return <section className="cp-ai-wrap cp-ai-radar">
    <div className="cp-ai-row"><div><h3>Civic Risk Radar</h3><p>Observed complaint concentrations · DBSCAN</p></div><div className="cp-ai-controls"><label>Window <select value={days} disabled={loading} onChange={e => setDays(Number(e.target.value))}>{[7,30,90,365].map(n => <option key={n} value={n}>{n} days</option>)}</select></label><button type="button" className="cp-ai-button" disabled={loading} onClick={() => run(days)}>{loading ? 'Scanning…' : 'Scan Hotspots'}</button></div></div>
    {!data && !loading && !error && <p>Scan live complaint records for geographical hotspots. Synthetic demonstration records are excluded.</p>}
    {loading && <p role="status">Scanning complaint locations…</p>}
    {error && <p role="alert" className="cp-ai-error">{error}</p>}
    {data && <>
      <p>Results for {data.window_days} days · as of {formatTime(data.as_of)}{data.window_days !== days ? ' (scan again to apply selected window)' : ''}</p>
      <div className="cp-ai-summary">{[['Eligible reports', data.eligible_reports], ['Hotspots',data.hotspot_count], ['Isolated reports',data.isolated_reports], ['Invalid / missing data',data.excluded?.invalid_or_missing_fields ?? 0]].map(([name,value]) => <div key={name}><strong>{value ?? '—'}</strong><span>{name}</span></div>)}</div>
      {!hotspots.length && <p>No hotspots found in this scan. At least {data.min_samples ?? 3} nearby eligible reports are required; missing locations are excluded.</p>}
      <div className="cp-ai-grid">{hotspots.map(h => <div key={h.hotspot_id} className="cp-ai-item"><div className="cp-ai-row"><b>{h.region === 'island' ? 'Penang Island' : h.region === 'mainland' ? 'Penang Mainland' : 'Unassigned region'}</b><span className="cp-ai-score">{score(h.attention_score,100)} · {label(h.attention_level)}</span></div>
        <p>{h.report_count} reports · {h.active_count} active · {h.recent_count} recent</p><p>Dominant: {asList(h.dominant_categories).map(label).join(', ') || 'Not available'}</p>
        <p>Center: {number(h.center?.latitude,5)}, {number(h.center?.longitude,5)}</p><small>Source: {label(h.data_origin)} · {h.hotspot_id}</small>
        <details><summary>Complaint references and category counts</summary><ul>{Object.entries(h.category_counts || {}).map(([k,v]) => <li key={k}>{label(k)}: {v}</li>)}</ul><ul>{asList(h.complaint_ids).map(id => <li key={id}>{id}</li>)}</ul></details>
      </div>)}</div>
      <Notes values={data.limitations}/>
    </>}
  </section>;
}
