export const CATEGORY_KEYS = [
  'blocked_drain',
  'flooding',
  'pothole',
  'illegal_dumping',
  'streetlight_out',
  'bad_odour',
];

export const STATUS_KEYS = [
  'submitted',
  'under_review',
  'awaiting_resident_response',
  'in_progress',
  'resolved',
  'rejected',
];

export function formatDateTime(value, lang = 'en') {
  if (!value) return lang === 'ms' ? 'Tidak tersedia' : 'Not available';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return lang === 'ms' ? 'Tidak tersedia' : 'Not available';
  return d.toLocaleString(lang === 'ms' ? 'ms-MY' : 'en-MY', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

export function formatShortDate(value, lang = 'en') {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString(lang === 'ms' ? 'ms-MY' : 'en-MY', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });
}

export function formatNumber(value, digits = 1) {
  return typeof value === 'number' && Number.isFinite(value)
    ? value.toFixed(digits)
    : '—';
}

export function formatScore(value, max = 1) {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '—';
  return max === 1 ? `${value.toFixed(3)} / 1.000` : `${value.toFixed(1)} / ${max}`;
}

export function getSnapshotState(complaint, snapshotMap) {
  const snap = snapshotMap?.[complaint?.complaint_id];
  if (!snap) return { state: 'unanalysed', snapshot: null };
  const recordTime = complaint?.updated_at ? Date.parse(complaint.updated_at) : NaN;
  const snapTime = snap?.record_updated_at ? Date.parse(snap.record_updated_at) : NaN;
  const expired = isActiveStatus(complaint.status) && hoursWaiting(snap.saved_at) >= 24;
  const outdated = snap.outdated || snap.record_changed || expired || !Number.isFinite(recordTime)
    || !Number.isFinite(snapTime) || recordTime !== snapTime;
  return {
    state: outdated ? 'outdated' : 'current',
    snapshot: snap,
  };
}

export function isActiveStatus(status) {
  return ['submitted', 'under_review', 'awaiting_resident_response', 'in_progress'].includes(status);
}

export function isLiveComplaint(record) {
  return record.data_origin === 'resident_submission' || record.data_origin === 'municipal_record' || record.data_origin === 'synthetic';
}

export function hoursWaiting(createdAt) {
  if (!createdAt) return null;
  const ms = Date.now() - Date.parse(createdAt);
  if (!Number.isFinite(ms) || ms < 0) return null;
  return ms / 3600000;
}

export function formatDurationHours(hours, lang = 'en') {
  if (typeof hours !== 'number' || !Number.isFinite(hours)) return '—';
  if (hours < 24) {
    return `${hours.toFixed(1)} ${lang === 'ms' ? 'jam' : 'h'}`;
  }
  const days = hours / 24;
  return `${days.toFixed(1)} ${lang === 'ms' ? 'hari' : 'd'}`;
}
