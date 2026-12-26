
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

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return lang === 'ms' ? 'Tidak tersedia' : 'Not available';
  }

  return date.toLocaleString(lang === 'ms' ? 'ms-MY' : 'en-MY', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

export function formatShortDate(value, lang = 'en') {
  if (!value) return '—';

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';

  return date.toLocaleDateString(lang === 'ms' ? 'ms-MY' : 'en-MY', {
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

  return max === 1
    ? `${value.toFixed(3)} / 1.000`
    : `${value.toFixed(1)} / ${max}`;
}

export function getSnapshotState(complaint, snapshotMap) {
  const snapshot = snapshotMap?.[complaint?.complaint_id];

  if (!snapshot) {
    return { state: 'unanalysed', snapshot: null };
  }

  const recordTime = complaint?.updated_at
    ? Date.parse(complaint.updated_at)
    : NaN;

  const snapshotTime = snapshot?.record_updated_at
    ? Date.parse(snapshot.record_updated_at)
    : NaN;

  const outdated =
    Number.isFinite(recordTime) &&
    Number.isFinite(snapshotTime) &&
    recordTime !== snapshotTime;

  return {
    state: outdated ? 'outdated' : 'current',
    snapshot,
  };
}

export function isActiveStatus(status) {
  return [
    'submitted',
    'under_review',
    'awaiting_resident_response',
    'in_progress',
  ].includes(status);
}

export function isLiveComplaint(record) {
  return (
    record.data_origin === 'resident_submission' ||
    record.data_origin === 'municipal_record'
  );
}

export function hoursWaiting(createdAt) {
  if (!createdAt) return null;

  const milliseconds = Date.now() - Date.parse(createdAt);

  if (!Number.isFinite(milliseconds) || milliseconds < 0) return null;

  return milliseconds / 3600000;
}

export function formatDurationHours(hours, lang = 'en') {
  if (typeof hours !== 'number' || !Number.isFinite(hours)) return '—';

  if (hours < 24) {
    return `${hours.toFixed(1)} ${lang === 'ms' ? 'jam' : 'h'}`;
  }

  const days = hours / 24;

  return `${days.toFixed(1)} ${lang === 'ms' ? 'hari' : 'd'}`;
}
