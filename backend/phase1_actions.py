"""Phase 1 Gmail V3 helpers: account routing, prefilled compose + inbox fallback, safe recipients, and formal email body."""
from __future__ import annotations

from dataclasses import dataclass
import os
import re
from typing import Any, Mapping
from urllib.parse import quote, urlencode

from backend.mail_utils import maps_link

DEDICATED_GMAIL_ACCOUNT = "civicpulse49@gmail.com"
MAX_COMPOSE_URL_LEN = 7500

COUNCIL_PORTALS: dict[str, str] = {
    "MBPP": "https://aduan.mbpp.gov.my/support/register",
    "MBSP": "https://www.mbsp.gov.my/index.php/en/faq-eng?id=185&view=category",
}

# Documented in docs/REVIEW.md (not re-verified live in this session; env vars take precedence).
DOCUMENTED_COUNCIL_EMAILS: dict[str, str] = {
    "MBSP": "aduan@mbsp.gov.my",
}

CATEGORY_LABELS: dict[str, str] = {
    "blocked_drain": "Blocked Drain",
    "flooding": "Flooding",
    "pothole": "Pothole",
    "illegal_dumping": "Illegal Dumping",
    "streetlight_out": "Streetlight Failure",
    "bad_odour": "Bad Odour",
}


@dataclass(frozen=True)
class GmailComposePayload:
    to: str
    subject: str
    body: str
    copy_text: str
    url: str
    compose_url: str
    inbox_url: str
    recipient_status: str
    recipient_note: str
    portal_url: str
    resident_contact_included: bool
    is_synthetic: bool
    needs_analysis: bool
    consent_missing: bool
    body_truncated_for_url: bool


def _is_placeholder_recipient(email: str | None) -> bool:
    if not email:
        return True
    cleaned = email.strip().lower()
    return cleaned.endswith(".invalid") or cleaned.endswith("@capture.local")


def _valid_council_email(council: str, candidate: str | None) -> str | None:
    if not candidate or council not in ("MBPP", "MBSP"):
        return None
    cleaned = candidate.strip()
    if _is_placeholder_recipient(cleaned):
        return None
    pattern = rf"[\w.+-]+@{council.lower()}\.gov\.my"
    return cleaned if re.fullmatch(pattern, cleaned, flags=re.IGNORECASE) else None


def get_verified_env_recipient(council: str) -> str | None:
    council_upper = council.upper().strip()
    if council_upper not in ("MBPP", "MBSP"):
        return None
    if os.getenv(f"CP_{council_upper}_VERIFIED", "").strip().lower() != "yes":
        return None
    return _valid_council_email(council_upper, os.getenv(f"CP_{council_upper}_TO", ""))


def get_gmail_account() -> str:
    configured = os.getenv("CP_GMAIL_ACCOUNT", "").strip()
    if configured and re.fullmatch(r"[\w.+-]+@[\w.-]+", configured):
        return configured
    return DEDICATED_GMAIL_ACCOUNT


def get_gmail_recipient_config() -> dict[str, Any]:
    return {
        "account": get_gmail_account(),
        "verified": {
            "MBPP": get_verified_env_recipient("MBPP"),
            "MBSP": get_verified_env_recipient("MBSP"),
        },
        "documented": {
            "MBSP": {
                "email": DOCUMENTED_COUNCIL_EMAILS["MBSP"],
                "source_url": COUNCIL_PORTALS["MBSP"],
                "verified_live": False,
            },
            "MBPP": {
                "email": "",
                "source_url": COUNCIL_PORTALS["MBPP"],
                "verified_live": False,
            },
        },
        "smtp_live": os.getenv("CP_MAIL_MODE", "capture") == "smtp",
    }


def resolve_gmail_recipient(
    complaint: Mapping[str, Any],
    preview_recipient: str | None = None,
    test_recipient: str | None = None,
) -> tuple[str, str, str, bool]:
    is_demo = (
        bool(complaint.get("is_demo"))
        or str(complaint.get("data_origin", "")).lower() == "synthetic"
    )
    council = str(complaint.get("council") or "").upper().strip()
    account = get_gmail_account()

    if is_demo:
        safe_test = (test_recipient if test_recipient is not None else account).strip()
        if safe_test and not _is_placeholder_recipient(safe_test) and not safe_test.lower().endswith(".gov.my"):
            return (
                safe_test,
                "demo_test_recipient",
                "Synthetic/demo complaint: prefilled with CivicPulse test account; real council email blocked.",
                True,
            )
        return (
            "",
            "blocked_synthetic",
            "Synthetic/demo complaint: recipient left blank to prevent real council email.",
            True,
        )

    if not complaint.get("sharing_consent_at"):
        return (
            "",
            "consent_missing",
            "No sharing consent recorded: recipient left blank and resident contact omitted.",
            False,
        )

    env_verified = get_verified_env_recipient(council)
    if env_verified:
        return (
            env_verified,
            "verified_env",
            f"Using verified {council} recipient from backend configuration.",
            False,
        )

    preview_valid = _valid_council_email(council, preview_recipient)
    if preview_valid:
        return (
            preview_valid,
            "verified_preview",
            f"Using verified {council} recipient from referral preview.",
            False,
        )

    if council in DOCUMENTED_COUNCIL_EMAILS:
        return (
            DOCUMENTED_COUNCIL_EMAILS[council],
            "documented_confirm",
            f"Using {council} email documented in project docs (mbsp.gov.my FAQ); confirm before sending.",
            False,
        )

    if council == "MBPP":
        return (
            "",
            "unverified_or_missing",
            "MBPP email is unverified and left blank. Check the official MBPP portal or set CP_MBPP_TO + CP_MBPP_VERIFIED=yes.",
            False,
        )

    return (
        "",
        "unverified_or_missing",
        "Council not assigned or verified; recipient left blank.",
        False,
    )


def build_gmail_account_url(target_url: str, email: str | None = None) -> str:
    """Route through Google AccountChooser so the dedicated account is targeted without hardcoding /u/0/."""
    acct = (email or get_gmail_account()).strip()
    return (
        "https://accounts.google.com/AccountChooser"
        f"?Email={quote(acct, safe='')}&continue={quote(target_url, safe='')}"
    )


def _build_compose_url(account: str, to: str, subject: str, body: str) -> str:
    params: dict[str, str] = {"authuser": account, "view": "cm"}
    if to:
        params["to"] = to
    if subject:
        params["su"] = subject
    if body:
        params["body"] = body
    compose_target = "https://mail.google.com/mail/?" + urlencode(params, quote_via=quote)
    return build_gmail_account_url(compose_target, account)


def _fit_compose_url(account: str, to: str, subject: str, body: str) -> tuple[str, bool]:
    url = _build_compose_url(account, to, subject, body)
    if len(url) <= MAX_COMPOSE_URL_LEN:
        return url, False
    notice = "\n\n[Note: Shortened to fit browser URL limits. Use Copy Email in CivicPulse for the full text.]"
    lines = body.splitlines()
    while len(lines) > 8:
        lines.pop()
        candidate = "\n".join(lines).rstrip() + notice
        url = _build_compose_url(account, to, subject, candidate)
        if len(url) <= MAX_COMPOSE_URL_LEN:
            return url, True
    cut = max(200, len(body) // 3)
    while cut >= 0:
        candidate = (body[:cut].rstrip() + notice) if cut else notice.strip()
        url = _build_compose_url(account, to, subject, candidate)
        if len(url) <= MAX_COMPOSE_URL_LEN:
            return url, True
        cut -= 150
    return _build_compose_url(account, to, subject, notice.strip()), True


def _as_list(value: Any, limit: int) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    return [str(item).strip() for item in value if str(item).strip()][:limit]


def build_gmail_compose_payload(
    complaint: Mapping[str, Any],
    facts: Mapping[str, Any] | None = None,
    owner: Mapping[str, Any] | None = None,
    has_photo: bool = False,
    preview_recipient: str | None = None,
    test_recipient: str | None = None,
    is_analysis_fresh: bool = True,
) -> GmailComposePayload:
    account = get_gmail_account()
    facts = facts or {}
    owner = owner or {}

    cid = str(complaint.get("complaint_id") or "")
    short_ref = cid[:8] if cid else "REF"
    title = str(complaint.get("title") or "Civic Infrastructure Issue").strip()
    category_raw = str(complaint.get("category") or "unknown").strip()
    category_label = CATEGORY_LABELS.get(category_raw, category_raw.replace("_", " ").title())
    council = str(complaint.get("council") or "").upper().strip()
    council_label = council if council else "Relevant Municipal Authority"
    portal_url = COUNCIL_PORTALS.get(council, "")
    address = str(complaint.get("address") or "Location pending confirmation").strip()
    link = maps_link(complaint.get("latitude"), complaint.get("longitude"))
    description = (str(complaint.get("description") or "").strip()) or "Photograph submitted without additional text."
    status_label = str(complaint.get("status") or "").replace("_", " ").title()

    is_synthetic = (
        bool(complaint.get("is_demo"))
        or str(complaint.get("data_origin", "")).lower() == "synthetic"
    )
    consent_missing = (not is_synthetic) and (not bool(complaint.get("sharing_consent_at")))
    consent_granted = bool(complaint.get("sharing_consent_at")) and not is_synthetic

    to, status, note, _ = resolve_gmail_recipient(
        complaint,
        preview_recipient=preview_recipient,
        test_recipient=test_recipient,
    )

    has_real_facts = bool(
        facts.get("priority")
        or facts.get("hypotheses")
        or facts.get("inspect")
        or facts.get("actions")
        or facts.get("related") is not None
    )
    needs_analysis = (not is_analysis_fresh) or (not has_real_facts)

    prefix = "[DEMO - DO NOT FORWARD] " if is_synthetic else ""
    subject = f"{prefix}Civic Complaint Referral: {category_label} ({short_ref}) - {council_label}"

    paragraphs: list[str] = []
    if is_synthetic:
        paragraphs.extend([
            "ACADEMIC DEMO RECORD — DO NOT FORWARD TO ANY MUNICIPAL COUNCIL.",
            "",
        ])

    paragraphs.extend([
        f"Dear {council_label} Complaints Team," if council else "Dear Municipal Complaints Team,",
        "",
        (
            f"We are writing to refer a civic complaint submitted through CivicPulse AI regarding a reported "
            f"{category_label.lower()} issue. The summary below is provided for your review and field verification."
        ),
        "",
        "Complaint Summary",
        f"- Reference ID: {cid}",
        f"- Title: {title}",
        f"- Category: {category_label}",
    ])
    if status_label:
        paragraphs.append(f"- Current Status: {status_label}")
    paragraphs.append(f"- Location: {address}")
    if link:
        paragraphs.append(f"- Map Link: {link}")

    paragraphs.extend([
        "",
        "Reported Details",
        description,
    ])

    if not needs_analysis:
        paragraphs.extend([
            "",
            "Assessment Findings (AI-Assisted, Requires Field Verification)",
        ])
        if facts.get("priority"):
            paragraphs.append(f"- Priority Assessment: {str(facts['priority']).replace('_', ' ').title()}")
        if facts.get("related") is not None:
            paragraphs.append(f"- Related Reports Nearby: {facts['related']}")
        recurrence = str(facts.get("recurrence") or "").strip()
        if recurrence and recurrence.lower() != "unavailable":
            paragraphs.append(f"- Recurrence Status: {recurrence.replace('_', ' ').title()}")
        hotspot = facts.get("hotspot")
        if isinstance(hotspot, Mapping) and hotspot.get("report_count") is not None:
            paragraphs.append(
                f"- 30-Day Hotspot Summary: {hotspot['report_count']} reports, "
                f"{hotspot.get('active_count', 0)} active"
            )
        for idx, hyp in enumerate(_as_list(facts.get("hypotheses"), 2), start=1):
            label = "Possible Cause (Hypothesis)" if idx == 1 else "Alternative Hypothesis"
            paragraphs.append(f"- {label}: {hyp}")
        inspect_items = _as_list(facts.get("inspect"), 2)
        if inspect_items:
            paragraphs.append("- Recommended Investigation:")
            paragraphs.extend(f"  * {item}" for item in inspect_items)
        action_items = _as_list(facts.get("actions"), 2)
        if action_items:
            paragraphs.append("- Recommended Action After Verification:")
            paragraphs.extend(f"  * {item}" for item in action_items)
        missing_items = _as_list(facts.get("missing"), 3)
        if missing_items:
            paragraphs.append("- Items Requiring On-Site Verification:")
            paragraphs.extend(f"  * {item}" for item in missing_items)

    paragraphs.extend([
        "",
        "Attachments",
        (
            "The CivicPulse investigation report (PDF) and submitted photograph can be attached for your reference."
            if has_photo
            else "The CivicPulse investigation report (PDF) can be attached for your reference."
        ),
    ])

    resident_included = False
    if consent_granted and owner.get("email"):
        paragraphs.extend([
            "",
            "Resident Contact (Shared with Consent)",
            f"- Name: {owner.get('full_name') or 'Resident'}",
            f"- Email: {owner['email']}",
        ])
        resident_included = True

    paragraphs.extend([
        "",
        "Thank you for your attention and assistance. Please provide an acknowledgement or reference number for follow-up.",
        "",
        "Yours sincerely,",
        "CivicPulse AI Officer Review Team",
        "Universiti Sains Malaysia (Academic Prototype)",
    ])

    body = "\n".join(paragraphs)
    copy_text = f"To: {to}\nSubject: {subject}\n\n{body}"

    inbox_target = f"https://mail.google.com/mail/?authuser={quote(account, safe='')}"
    inbox_url = build_gmail_account_url(inbox_target, account)
    compose_url, truncated = _fit_compose_url(account, to, subject, body)

    return GmailComposePayload(
        to=to,
        subject=subject,
        body=body,
        copy_text=copy_text,
        url=compose_url,
        compose_url=compose_url,
        inbox_url=inbox_url,
        recipient_status=status,
        recipient_note=note,
        portal_url=portal_url,
        resident_contact_included=resident_included,
        is_synthetic=is_synthetic,
        needs_analysis=needs_analysis,
        consent_missing=consent_missing,
        body_truncated_for_url=truncated,
    )
