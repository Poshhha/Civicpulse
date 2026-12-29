const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '');
const TOKEN_KEY = 'civicpulse_access_token';
export const SESSION_ENDED = 'civicpulse:session-ended';

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

function saveToken(token) {
  localStorage.setItem(TOKEN_KEY, token);
}

export function logout() {
  localStorage.removeItem(TOKEN_KEY);
  window.dispatchEvent(new Event(SESSION_ENDED));
}

function requestError(response, detail) {
  const message = Array.isArray(detail) ? detail.map((entry) => entry.msg).filter(Boolean).join(' ') : detail;
  return Object.assign(new Error(message || `Request failed with status ${response.status}.`), { status: response.status });
}

function clearExpiredSession(response, token) {
  if (response.status === 401 && token && getToken() === token) logout();
}

export async function apiRequest(endpoint, options = {}, authenticated = true) {
  const headers = {
    ...(options.headers || {}),
  };

  const token = authenticated ? getToken() : null;
  if (token) headers.Authorization = `Bearer ${token}`;

  let body = options.body;
  if (body && !(body instanceof FormData) && typeof body === 'object') {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(body);
  }

  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    cache: 'no-store',
    body,
    headers,
  });

  if (response.ok && endpoint.endsWith('.pdf')) return response.blob();
  const result = await response.json().catch(() => ({}));

  if (!response.ok) {
    clearExpiredSession(response, token);
    throw requestError(response, result.detail);
  }

  return result;
}

export async function fetchHealth(signal) {
  return apiRequest('/api/health', { signal }, false);
}

// AUTHENTICATION
export async function registerResident(fullName, email, password) {
  const result = await apiRequest(
    '/api/auth/register',
    {
      method: 'POST',
      body: { full_name: fullName, email, password },
    },
    false
  );
  if (result.access_token) saveToken(result.access_token);
  return result;
}

export async function login(email, password) {
  const result = await apiRequest(
    '/api/auth/login',
    {
      method: 'POST',
      body: { email, password },
    },
    false
  );
  if (result.access_token) saveToken(result.access_token);
  return result;
}

export async function fetchCurrentUser(signal) {
  return apiRequest('/api/auth/me', { signal });
}

// COMPLAINTS
export async function submitComplaint(formData) {
  return apiRequest('/api/complaints', {
    method: 'POST',
    body: formData,
  });
}

export async function fetchComplaints(signal) {
  return apiRequest('/api/complaints', { signal });
}

export async function fetchComplaint(complaintId, signal) {
  return apiRequest(`/api/complaints/${encodeURIComponent(complaintId)}`, { signal });
}

export function fetchComplaintStatusHistory(complaintId, signal) {
  return apiRequest(`/api/complaints/${encodeURIComponent(complaintId)}/status-history`, { signal, cache: 'no-store' });
}

export function fetchInvestigationNotes(complaintId, signal) {
  return apiRequest(`/api/complaints/${encodeURIComponent(complaintId)}/notes`, { signal, cache: 'no-store' });
}

export function addInvestigationNote(complaintId, noteText) {
  return apiRequest(`/api/complaints/${encodeURIComponent(complaintId)}/notes`, {
    method: 'POST',
    body: { note_text: noteText },
  });
}

export async function updateComplaintStatus(complaintId, status) {
  return apiRequest(`/api/complaints/${encodeURIComponent(complaintId)}/status`, {
    method: 'PATCH',
    body: { status },
  });
}

export async function fetchAuthorizedComplaintPhoto(complaintId, signal) {
  const token = getToken();
  if (!token) throw new Error('Authentication required to view photographs.');
  const response = await fetch(
    `${API_BASE_URL}/api/complaints/${encodeURIComponent(complaintId)}/photo`,
    {
      headers: { Authorization: `Bearer ${token}` },
      signal,
      cache: 'no-store',
    }
  );
  if (!response.ok) {
    clearExpiredSession(response, token);
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Photo request failed (${response.status}).`);
  }
  return response.blob();
}

// OFFICER INTELLIGENCE & WORKSPACE
export async function fetchComplaintIntelligence(complaintId, signal) {
  return apiRequest(
    `/api/officer-workspace/complaints/${encodeURIComponent(complaintId)}/analysis`,
    { method: 'POST', signal }
  );
}

export async function fetchSavedComplaintIntelligence(complaintId, signal) {
  return apiRequest(
    `/api/officer-workspace/complaints/${encodeURIComponent(complaintId)}/analysis`,
    { signal }
  );
}

export async function fetchSavedPriorityQueue(signal) {
  return apiRequest('/api/officer-workspace/priority-queue', { signal });
}

export async function fetchSnapshotSummaries(signal) {
  return apiRequest('/api/officer-workspace/snapshots', { signal });
}

export async function fetchCivicHotspots(windowDays = 30, signal) {
  return apiRequest(
    `/api/intelligence/hotspots?window_days=${encodeURIComponent(windowDays)}`,
    { signal }
  );
}

export async function fetchOfficerPhoto(complaintId, signal) {
  const token = getToken();
  if (!token) throw new Error('Please log in as an officer.');
  const response = await fetch(
    `${API_BASE_URL}/api/officer-workspace/complaints/${encodeURIComponent(complaintId)}/photo`,
    {
      headers: { Authorization: `Bearer ${token}` },
      signal,
      cache: 'no-store',
    }
  );
  if (!response.ok) {
    clearExpiredSession(response, token);
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Photo request failed (${response.status}).`);
  }
  return response.blob();
}

export async function fetchOfficerAnalytics(params = {}, signal) {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '' && v !== 'all') {
      qs.set(k, String(v));
    }
  });
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return apiRequest(`/api/officer-workspace/analytics${suffix}`, { signal });
}

export async function fetchNycReferenceStats(signal) {
  return apiRequest('/api/officer-workspace/nyc-reference', { signal });
}

export async function exportComplaintsCsv(params = {}, signal) {
  const token = getToken();
  if (!token) throw new Error('Officer authentication required.');
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '' && v !== 'all') {
      qs.set(k, String(v));
    }
  });
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  const response = await fetch(`${API_BASE_URL}/api/officer-workspace/export.csv${suffix}`, {
    headers: { Authorization: `Bearer ${token}` },
    signal,
  });
  if (!response.ok) {
    clearExpiredSession(response, token);
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `CSV export failed (${response.status}).`);
  }
  return response.blob();
}


// PHASE 3: ANONYMOUS GUEST REPORTING & STATUS TRACKING
export async function submitAnonymousComplaint(formData) {
  return apiRequest(
    '/api/complaints/anonymous',
    {
      method: 'POST',
      body: formData,
    },
    false
  );
}

export async function lookupAnonymousComplaint(trackingToken, referenceCode) {
  return apiRequest(
    '/api/complaints/anonymous/lookup',
    {
      method: 'POST',
      body: { tracking_token: trackingToken, reference_code: referenceCode },
    },
    false
  );
}

export async function fetchAnonymousPhoto(trackingToken, referenceCode) {
  const response = await fetch(`${API_BASE_URL}/api/complaints/anonymous/photo`, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({tracking_token:trackingToken, reference_code:referenceCode}), cache:'no-store'});
  if (!response.ok) throw new Error('Photo unavailable');
  return response.blob();
}

export async function fetchResidentFeedback(complaintId, signal) {
  return apiRequest(
    `/api/resident/feedback/${encodeURIComponent(complaintId)}`,
    { signal, cache: 'no-store' }
  );
}

export async function submitResidentFeedback(
  complaintId,
  { rating, feedbackText = '' }
) {
  return apiRequest(
    `/api/resident/feedback/${encodeURIComponent(complaintId)}`,
    {
      method: 'POST',
      body: {
        rating,
        feedback_text: feedbackText.trim() || null,
      },
    }
  );
}

// OFFICER: READ RESIDENT FEEDBACK
export async function fetchOfficerFeedback(complaintId, signal) {
  return apiRequest(
    `/api/officer/feedback/${encodeURIComponent(complaintId)}`,
    { signal, cache: 'no-store' }
  );
}

// COMPLAINT COMMUNICATION
export async function fetchComplaintMessages(complaintId, signal) {
  return apiRequest(
    `/api/complaints/${encodeURIComponent(complaintId)}/messages`,
    { signal, cache: 'no-store' }
  );
}

export async function sendComplaintMessage(
  complaintId,
  { messageText = '', messageType = 'general', attachment = null } = {}
) {
  const formData = new FormData();

  if (messageText.trim()) {
    formData.append('message_text', messageText.trim());
  }

  formData.append('message_type', messageType);

  if (attachment) {
    formData.append('attachment', attachment);
  }

  return apiRequest(
    `/api/complaints/${encodeURIComponent(complaintId)}/messages`,
    {
      method: 'POST',
      body: formData,
    }
  );
}

export async function fetchComplaintMessageAttachment(
  complaintId,
  messageId,
  signal
) {
  const token = getToken();

  if (!token) {
    throw new Error('Authentication required to view this attachment.');
  }

  const response = await fetch(
    `${API_BASE_URL}/api/complaints/${encodeURIComponent(complaintId)}/messages/${encodeURIComponent(messageId)}/attachment`,
    {
      headers: { Authorization: `Bearer ${token}` },
      signal,
      cache: 'no-store',
    }
  );

  if (!response.ok) {
    clearExpiredSession(response, token);
    const body = await response.json().catch(() => ({}));
    throw new Error(
      body.detail || `Attachment request failed (${response.status}).`
    );
  }

  return response.blob();
}

// IN-APP NOTIFICATIONS
export async function fetchNotifications(limit = 50, signal) {
  return apiRequest(
    `/api/notifications/?limit=${encodeURIComponent(limit)}`,
    { signal, cache: 'no-store' }
  );
}

export async function fetchUnreadNotificationCount(signal) {
  return apiRequest(
    '/api/notifications/unread-count',
    { signal, cache: 'no-store' }
  );
}

export async function markNotificationRead(notificationId) {
  return apiRequest(
    `/api/notifications/${encodeURIComponent(notificationId)}/read`,
    {
      method: 'PATCH',
      cache: 'no-store',
    }
  );
}

export async function markAllNotificationsRead() {
  return apiRequest('/api/notifications/read-all', {
    method: 'POST',
    cache: 'no-store',
  });
}

