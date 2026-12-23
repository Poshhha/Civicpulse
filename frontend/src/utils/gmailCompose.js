export const DEDICATED_GMAIL_ACCOUNT = 'civicpulse49@gmail.com';
const MAX_COMPOSE_URL_LEN = 7500;

export const COUNCIL_PORTALS = {
  MBPP: 'https://aduan.mbpp.gov.my/support/register',
  MBSP: 'https://www.mbsp.gov.my/index.php/en/faq-eng?id=185&view=category',
};

const DOCUMENTED_COUNCIL_EMAILS = {
  // Documented in docs/REVIEW.md (mbsp.gov.my FAQ); backend env verification overrides this.
  MBSP: 'aduan@mbsp.gov.my',
};

const CATEGORY_LABELS = {
  blocked_drain: 'Blocked Drain',
  flooding: 'Flooding',
  pothole: 'Pothole',
  illegal_dumping: 'Illegal Dumping',
  streetlight_out: 'Streetlight Failure',
  bad_odour: 'Bad Odour',
};

function isPlaceholderRecipient(email) {
  if (!email) return true;
  const cleaned = String(email).trim().toLowerCase();
  return cleaned.endsWith('.invalid') || cleaned.endsWith('@capture.local');
}

function validCouncilEmail(council, candidate) {
  if (!candidate || (council !== 'MBPP' && council !== 'MBSP')) return '';
  const cleaned = String(candidate).trim();
  if (isPlaceholderRecipient(cleaned)) return '';
  const re = new RegExp(`^[\\w.+-]+@${council.toLowerCase()}\\.gov\\.my$`, 'i');
  return re.test(cleaned) ? cleaned : '';
}

export function extractConsentedContact(preview) {
  const text = String(preview?.body || '');
  const marker = 'Resident contact (shared with consent):';
  const idx = text.indexOf(marker);
  if (idx === -1) return null;
  const after = text
    .slice(idx + marker.length)
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  if (after.length >= 2 && after[1].includes('@') && !isPlaceholderRecipient(after[1])) {
    return { fullName: after[0], email: after[1] };
  }
  return null;
}

export function resolveSafeRecipient({
  complaint,
  preview,
  recipientConfig = null,
  testRecipient,
}) {
  const account = recipientConfig?.account || DEDICATED_GMAIL_ACCOUNT;
  const isSynthetic =
    Boolean(complaint?.is_demo) ||
    String(complaint?.data_origin || '').toLowerCase() === 'synthetic';
  const council = String(complaint?.council || '').toUpperCase().trim();
  const portalUrl = COUNCIL_PORTALS[council] || '';

  if (isSynthetic) {
    const safeTest = String(testRecipient ?? account).trim();
    if (safeTest && !isPlaceholderRecipient(safeTest) && !safeTest.toLowerCase().endsWith('.gov.my')) {
      return {
        to: safeTest,
        status: 'demo_test_recipient',
        note: `Synthetic/demo: routed to ${safeTest}; council email blocked.`,
        portalUrl,
        isSynthetic: true,
        consentMissing: false,
      };
    }
    return {
      to: '',
      status: 'blocked_synthetic',
      note: 'Synthetic/demo: recipient left blank; council email blocked.',
      portalUrl,
      isSynthetic: true,
      consentMissing: false,
    };
  }

  if (!complaint?.sharing_consent_at) {
    return {
      to: '',
      status: 'consent_missing',
      note: 'No sharing consent recorded: recipient left blank and resident contact omitted.',
      portalUrl,
      isSynthetic: false,
      consentMissing: true,
    };
  }

  const envVerified = validCouncilEmail(council, recipientConfig?.verified?.[council]);
  if (envVerified) {
    return {
      to: envVerified,
      status: 'verified_env',
      note: `Verified ${council} recipient from backend config.`,
      portalUrl,
      isSynthetic: false,
      consentMissing: false,
    };
  }

  const previewVerified = validCouncilEmail(council, preview?.recipient);
  if (previewVerified) {
    return {
      to: previewVerified,
      status: 'verified_preview',
      note: `Verified ${council} recipient from referral preview.`,
      portalUrl,
      isSynthetic: false,
      consentMissing: false,
    };
  }

  const documented =
    recipientConfig?.documented?.[council]?.email || DOCUMENTED_COUNCIL_EMAILS[council] || '';
  const validDoc = validCouncilEmail(council, documented);
  if (validDoc) {
    return {
      to: validDoc,
      status: 'documented_confirm',
      note: `${council} email from project docs (mbsp.gov.my FAQ); confirm before sending.`,
      portalUrl,
      isSynthetic: false,
      consentMissing: false,
    };
  }

  if (council === 'MBPP') {
    return {
      to: '',
      status: 'unverified_or_missing',
      note: 'MBPP email is unverified and left blank. Check the official MBPP portal.',
      portalUrl,
      isSynthetic: false,
      consentMissing: false,
    };
  }

  return {
    to: '',
    status: 'unverified_or_missing',
    note: 'Council not confirmed or verified; recipient left blank.',
    portalUrl,
    isSynthetic: false,
    consentMissing: false,
  };
}

export function buildMapsUrl(lat, lon) {
  const nLat = Number(lat);
  const nLon = Number(lon);
  if (!Number.isFinite(nLat) || !Number.isFinite(nLon)) return '';
  if (nLat < -90 || nLat > 90 || nLon < -180 || nLon > 180) return '';
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${nLat},${nLon}`)}`;
}

function wrapAccountChooser(targetUrl, account = DEDICATED_GMAIL_ACCOUNT) {
  return `https://accounts.google.com/AccountChooser?Email=${encodeURIComponent(account)}&continue=${encodeURIComponent(targetUrl)}`;
}

function buildComposeUrl(account, to, subject, body) {
  const parts = [`authuser=${encodeURIComponent(account)}`, 'view=cm'];
  if (to) parts.push(`to=${encodeURIComponent(to)}`);
  if (subject) parts.push(`su=${encodeURIComponent(subject)}`);
  if (body) parts.push(`body=${encodeURIComponent(body)}`);
  const target = `https://mail.google.com/mail/?${parts.join('&')}`;
  return wrapAccountChooser(target, account);
}

function fitComposeUrl(account, to, subject, body) {
  let url = buildComposeUrl(account, to, subject, body);
  if (url.length <= MAX_COMPOSE_URL_LEN) {
    return { composeUrl: url, bodyTruncatedForUrl: false };
  }
  const notice = '\n\n[Note: Shortened to fit browser URL limits. Use Copy Email in CivicPulse for the full text.]';
  const lines = body.split('\n');
  while (lines.length > 8) {
    lines.pop();
    const candidate = lines.join('\n').trimEnd() + notice;
    url = buildComposeUrl(account, to, subject, candidate);
    if (url.length <= MAX_COMPOSE_URL_LEN) {
      return { composeUrl: url, bodyTruncatedForUrl: true };
    }
  }
  let cut = Math.max(200, Math.floor(body.length / 3));
  while (cut >= 0) {
    const candidate = cut > 0 ? body.slice(0, cut).trimEnd() + notice : notice.trim();
    url = buildComposeUrl(account, to, subject, candidate);
    if (url.length <= MAX_COMPOSE_URL_LEN) {
      return { composeUrl: url, bodyTruncatedForUrl: true };
    }
    cut -= 150;
  }
  return { composeUrl: buildComposeUrl(account, to, subject, notice.trim()), bodyTruncatedForUrl: true };
}

function asList(value, limit) {
  if (!value) return [];
  const arr = Array.isArray(value) ? value : [value];
  return arr.map((x) => String(x || '').trim()).filter(Boolean).slice(0, limit);
}

function formatTitle(value) {
  return String(value || '')
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export function buildGmailDraft({
  complaint,
  preview = null,
  aiData = null,
  fresh = false,
  hasPhoto = false,
  recipientConfig = null,
  testRecipient,
}) {
  const account = recipientConfig?.account || DEDICATED_GMAIL_ACCOUNT;
  const resolved = resolveSafeRecipient({ complaint, preview, recipientConfig, testRecipient });
  const { to, status: recipientStatus, note: recipientNote, portalUrl, isSynthetic, consentMissing } = resolved;

  const cid = String(complaint?.complaint_id || '');
  const shortRef = cid.slice(0, 8) || 'REF';
  const categoryKey = String(complaint?.category || 'unknown');
  const categoryLabel = CATEGORY_LABELS[categoryKey] || formatTitle(categoryKey);
  const council = String(complaint?.council || '').toUpperCase().trim();
  const councilLabel = council || 'Relevant Municipal Authority';
  const statusLabel = formatTitle(complaint?.status || '');
  const mapsUrl = buildMapsUrl(complaint?.latitude, complaint?.longitude);

  const summary = aiData?.summary || null;
  const hasRealFindings = Boolean(
    summary &&
      (summary.priority ||
        (Array.isArray(summary.hypotheses) && summary.hypotheses.length > 0) ||
        asList(summary.inspect, 1).length > 0 ||
        asList(summary.actions, 1).length > 0 ||
        (summary.related !== null && summary.related !== undefined))
  );
  const needsAnalysis = !fresh || !hasRealFindings;

  const prefix = isSynthetic ? '[DEMO - DO NOT FORWARD] ' : '';
  const subject = `${prefix}Civic Complaint Referral: ${categoryLabel} (${shortRef}) - ${councilLabel}`;

  const lines = [];
  if (isSynthetic) {
    lines.push('ACADEMIC DEMO RECORD — DO NOT FORWARD TO ANY MUNICIPAL COUNCIL.', '');
  }

  lines.push(
    council ? `Dear ${councilLabel} Complaints Team,` : 'Dear Municipal Complaints Team,',
    '',
    `We are writing to refer a civic complaint submitted through CivicPulse AI regarding a reported ${categoryLabel.toLowerCase()} issue. The summary below is provided for your review and field verification.`,
    '',
    'Complaint Summary',
    `- Reference ID: ${cid}`,
    `- Title: ${String(complaint?.title || 'Civic Infrastructure Issue').trim()}`,
    `- Category: ${categoryLabel}`,
    ...(statusLabel ? [`- Current Status: ${statusLabel}`] : []),
    `- Location: ${String(complaint?.address || 'Location pending confirmation').trim()}`,
    ...(mapsUrl ? [`- Map Link: ${mapsUrl}`] : []),
    '',
    'Reported Details',
    String(complaint?.description || '').trim() || 'Photograph submitted without additional text.'
  );

  if (!needsAnalysis && summary) {
    lines.push('', 'Assessment Findings (AI-Assisted, Requires Field Verification)');
    if (summary.priority) {
      lines.push(`- Priority Assessment: ${formatTitle(summary.priority)}`);
    }
    if (summary.related !== null && summary.related !== undefined) {
      lines.push(`- Related Reports Nearby: ${summary.related}`);
    }
    const recurrence = String(summary.recurrence || '').trim();
    if (recurrence && recurrence.toLowerCase() !== 'unavailable') {
      lines.push(`- Recurrence Status: ${formatTitle(recurrence)}`);
    }
    if (summary.hotspot && summary.hotspot.report_count !== undefined) {
      lines.push(
        `- 30-Day Hotspot Summary: ${summary.hotspot.report_count} reports, ${summary.hotspot.active_count ?? 0} active`
      );
    }
    const hypotheses = asList(summary.hypotheses, 2);
    hypotheses.forEach((h, i) => {
      lines.push(`- ${i === 0 ? 'Possible Cause (Hypothesis)' : 'Alternative Hypothesis'}: ${h}`);
    });
    const inspectItems = asList(summary.inspect, 2);
    if (inspectItems.length) {
      lines.push('- Recommended Investigation:');
      inspectItems.forEach((item) => lines.push(`  * ${item}`));
    }
    const actionItems = asList(summary.actions, 2);
    if (actionItems.length) {
      lines.push('- Recommended Action After Verification:');
      actionItems.forEach((item) => lines.push(`  * ${item}`));
    }
    const missingItems = asList(summary.missing, 3);
    if (missingItems.length) {
      lines.push('- Items Requiring On-Site Verification:');
      missingItems.forEach((item) => lines.push(`  * ${item}`));
    }
  }

  lines.push(
    '',
    'Attachments',
    hasPhoto
      ? 'The CivicPulse investigation report (PDF) and submitted photograph can be attached for your reference.'
      : 'The CivicPulse investigation report (PDF) can be attached for your reference.'
  );

  const owner = !isSynthetic && complaint?.sharing_consent_at ? extractConsentedContact(preview) : null;
  if (owner) {
    lines.push(
      '',
      'Resident Contact (Shared with Consent)',
      `- Name: ${owner.fullName}`,
      `- Email: ${owner.email}`
    );
  }

  lines.push(
    '',
    'Thank you for your attention and assistance. Please provide an acknowledgement or reference number for follow-up.',
    '',
    'Yours sincerely,',
    'CivicPulse AI Officer Review Team',
    'Universiti Sains Malaysia (Academic Prototype)'
  );

  const body = lines.join('\n');
  const copyText = `To: ${to}\nSubject: ${subject}\n\n${body}`;
  const inboxTarget = `https://mail.google.com/mail/?authuser=${encodeURIComponent(account)}`;
  const inboxUrl = wrapAccountChooser(inboxTarget, account);
  const { composeUrl, bodyTruncatedForUrl } = fitComposeUrl(account, to, subject, body);

  return {
    account,
    to,
    subject,
    body,
    copyText,
    composeUrl,
    inboxUrl,
    recipientStatus,
    recipientNote,
    portalUrl,
    residentContactIncluded: Boolean(owner),
    isSynthetic,
    needsAnalysis,
    consentMissing,
    bodyTruncatedForUrl,
  };
}

export function triggerBlobDownload(blob, filename) {
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = objectUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(objectUrl), 1500);
}
