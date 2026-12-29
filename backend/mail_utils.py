"""Small, dependency-free referral formatting and Gmail SMTP helper."""
import os
import math
import smtplib
import ssl
from urllib.parse import urlencode
from email.parser import BytesParser
from email.policy import default


def maps_link(latitude, longitude):
    try:
        lat, lon = float(latitude), float(longitude)
    except (ValueError, TypeError, OverflowError):
        return None
    if not (math.isfinite(lat) and math.isfinite(lon)
            and -90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return "https://www.google.com/maps/search/?" + urlencode({"api": 1, "query": f"{lat},{lon}"})


def referral_body(row, facts, owner, *, photo=False):
    location = row.get("address") or "Address not provided"
    link = maps_link(row.get("latitude"), row.get("longitude"))
    lines = [
        f"Dear {row['council']} Complaints Team,",
        "A public issue has been reported through CivicPulse AI and reviewed for referral.",
        f"Reference: {row['complaint_id']}",
        f"Category: {str(row['category']).replace('_', ' ').title()}",
        f"Location: {location}",
    ]
    if link:
        lines.append("Map: " + link)
    lines += [
        "",
        "Reported issue:",
        row.get("description") or row.get("title") or "Photograph submitted.",
        "",
        "AI-assisted findings (not verified):",
        "Priority recommendation: " + str(facts.get("priority") or "Requires review"),
    ]
    if facts.get("hypotheses"):
        lines.append("Possible cause: " + str(facts["hypotheses"][0]))
    if facts.get("related") is not None:
        lines.append(f"Potentially related reports: {facts['related']}")
    actions = facts.get("inspect") or facts.get("actions") or ["Inspect the location and verify responsibility."]
    if isinstance(actions, str):
        actions = [actions]
    lines += ["", "Recommended next steps:"] + ["- " + str(x) for x in actions[:2]]
    lines += [
        "", ("Resident identity withheld:" if owner["email"] == "Not disclosed" else "Resident contact (shared with consent):"),
        str(owner["full_name"]), str(owner["email"]),
        "", "Attachments: Investigation report (PDF)" + (" and submitted photograph." if photo else "."),
        "Please provide a reference for follow-up. All AI findings require field verification.",
        "", "Regards,", "CivicPulse AI | Academic prototype",
    ]
    return "\n".join(lines)


def smtp_config():
    # Fixed Gmail defaults; credentials are read server-side, never returned.
    user = os.getenv("CP_SMTP_USER", "").strip()
    sender = os.getenv("CP_SMTP_FROM", user).strip()
    password = "".join(os.getenv("CP_SMTP_PASSWORD", "").split())
    host = os.getenv("CP_SMTP_HOST", "smtp.gmail.com").strip()
    port = int(os.getenv("CP_SMTP_PORT", "587"))
    if not user or not password or sender.casefold() != user.casefold():
        raise ValueError("Configure a matching SMTP sender, username and app password.")
    if host != "smtp.gmail.com" or port != 587:
        raise ValueError("This Gmail integration requires smtp.gmail.com:587.")
    return host, port, user, password, sender


def open_gmail():
    host, port, user, password, _ = smtp_config()
    client = smtplib.SMTP(host, port, timeout=15)
    try:
        client.ehlo()
        client.starttls(context=ssl.create_default_context())
        client.ehlo()
        client.login(user, password)
        return client
    except Exception:
        close_safely(client)
        raise


def close_safely(client):
    try:
        client.close()
    except OSError:
        pass


def authenticate_only():
    client = open_gmail()
    close_safely(client)


def check_frozen_sender(message, sender):
    actual = BytesParser(policy=default).parsebytes(bytes(message))["From"]
    addresses = getattr(actual, "addresses", ())
    if len(addresses) != 1 or addresses[0].addr_spec.casefold() != sender.casefold():
        raise ValueError("Approved sender no longer matches the configured sender.")
