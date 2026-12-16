import asyncio
import base64
from datetime import datetime
from email import message_from_bytes
from email.header import decode_header
from email.message import EmailMessage
import html
import imaplib
import json
import logging
import os
import re
import smtplib
import threading
from urllib.parse import urljoin
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
from app.db import get_session_from_db, save_session_and_messages
from app.models import Advisor, CallRecord, SessionMessage
from app.services.triage import clean_email_reply
from app import store

logger = logging.getLogger("uvicorn.error")
_POLL_LOCK = threading.Lock()
_GALLERY_CACHE_LOCK = threading.Lock()
_LIVE_IMAGE_CACHE: dict[str, str] = {}

PROPERTY_GALLERY: dict[str, dict[str, str]] = {
    "platinum terraces": {
        "title": "Platinum Terraces — Ikate, Lekki",
        "page_url": "https://annuvahomes.com/properties/platinum-terraces/",
    },
    "kaz apartments": {
        "title": "KAZ Apartments — Eleganza, Lekki",
        "page_url": "https://annuvahomes.com/properties/kaz-apartments/",
    },
    "kaz mall": {
        "title": "KAZ Mall — Eleganza, Lekki",
        "page_url": "https://annuvahomes.com/properties/kaz-mall/",
    },
    "dreamcity mall": {
        "title": "Dreamcity Mall — Orchid Road, Lekki",
        "page_url": "https://annuvahomes.com/properties/dreamcity-mall/",
    },
    "galleria mall": {
        "title": "Galleria Mall — Orchid Road, Lekki",
        "page_url": "https://annuvahomes.com/properties/the-galleria/",
    },
    "galleria apartments": {
        "title": "Galleria Apartments — Orchid Road, Lekki",
        "page_url": "https://annuvahomes.com/properties/galleria-apartments/",
    },
    "farm villa": {
        "title": "Farm Villa Apartments — Chevron Drive, Lekki",
        "page_url": "https://annuvahomes.com/properties/farm-villa-apartments/",
    },
    "union square": {
        "title": "Union Square Mall — Ajah",
        "page_url": "https://annuvahomes.com/properties/union-square-mall/",
    },
}

_EXCLUDED_IMG_TOKENS = (
    "logo",
    "icon",
    "favicon",
    "avatar",
    "spinner",
    "placeholder",
    "cropped-",
    "-150x150",
    "-100x100",
    "-300x",
)


def _post_to_gmail_bridge(payload: dict) -> dict:
    bridge_url = os.getenv("GMAIL_BRIDGE_URL", "").strip()
    bridge_secret = os.getenv("GMAIL_BRIDGE_SECRET", "").strip()
    body = json.dumps({**payload, "secret": bridge_secret}).encode("utf-8")
    req = Request(
        bridge_url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(req, timeout=20) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    data = json.loads(raw)
    if not data.get("ok"):
        raise RuntimeError(f"Gmail bridge error: {data.get('error', 'unknown')}")
    return data


def _fetch_live_property_image(property_key: str, page_url: str) -> str | None:
    """Scrape and cache the main property image URL from annuvahomes.com."""
    with _GALLERY_CACHE_LOCK:
        if property_key in _LIVE_IMAGE_CACHE:
            return _LIVE_IMAGE_CACHE[property_key]

    try:
        req = Request(
            page_url,
            headers={"User-Agent": "Mozilla/5.0 (AnnuvaHomesReceptionist/1.0)"},
        )
        with urlopen(req, timeout=5) as resp:
            page_html = resp.read().decode("utf-8", errors="ignore")

        og_match = re.search(
            r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
            page_html,
            re.IGNORECASE,
        ) or re.search(
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
            page_html,
            re.IGNORECASE,
        )
        if og_match:
            og_url = urljoin(page_url, og_match.group(1).strip())
            if "/wp-content/uploads/" in og_url and not any(
                tok in og_url.lower() for tok in _EXCLUDED_IMG_TOKENS
            ):
                with _GALLERY_CACHE_LOCK:
                    _LIVE_IMAGE_CACHE[property_key] = og_url
                return og_url

        raw_urls = re.findall(
            r'["\'](https?://[^"\']*annuvahomes\.com/wp-content/uploads/[^"\']+\.(?:jpg|jpeg|png|webp))["\']',
            page_html,
            re.IGNORECASE,
        )
        for candidate in raw_urls:
            lower_cand = candidate.lower()
            if not any(tok in lower_cand for tok in _EXCLUDED_IMG_TOKENS):
                with _GALLERY_CACHE_LOCK:
                    _LIVE_IMAGE_CACHE[property_key] = candidate
                return candidate
    except Exception as exc:
        logger.warning("Could not fetch live image for %s: %s", property_key, exc)

    return None


def find_property_images(text: str) -> list[dict[str, str]]:
    """Return matching live property gallery entries from annuvahomes.com when visuals are requested."""
    lower = (text or "").lower()
    asks_for_visuals = any(
        k in lower
        for k in (
            "image",
            "images",
            "photo",
            "photos",
            "picture",
            "pictures",
            "show me",
            "view of",
            "gallery",
        )
    )
    if not asks_for_visuals:
        return []

    matched_keys = [key for key in PROPERTY_GALLERY if key in lower]
    if not matched_keys:
        matched_keys = ["platinum terraces", "kaz apartments", "kaz mall"]

    results: list[dict[str, str]] = []
    for key in matched_keys:
        info = PROPERTY_GALLERY[key]
        live_img_url = _fetch_live_property_image(key, info["page_url"])
        if live_img_url:
            results.append(
                {
                    "title": info["title"],
                    "image_url": live_img_url,
                    "page_url": info["page_url"],
                }
            )
    return results


def is_within_office_hours(now_dt: datetime | None = None) -> bool:
    """Return True if current time is inside Annuva Homes active office hours."""
    if os.getenv("FORCE_OFFICE_HOURS", "").strip().lower() in ("1", "true", "yes"):
        return True
    if os.getenv("FORCE_AFTER_HOURS", "").strip().lower() in ("1", "true", "yes"):
        return False

    tz_name = os.getenv("OFFICE_TIMEZONE", "Africa/Lagos").strip() or "Africa/Lagos"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")

    current = now_dt.astimezone(tz) if now_dt else datetime.now(tz)
    weekday = current.weekday()
    hour_float = current.hour + (current.minute / 60.0)

    if weekday <= 4:
        start_h = float(os.getenv("OFFICE_WEEKDAY_START", "8.0"))
        end_h = float(os.getenv("OFFICE_WEEKDAY_END", "18.0"))
        return start_h <= hour_float < end_h
    if weekday == 5:
        start_h = float(os.getenv("OFFICE_SAT_START", "9.0"))
        end_h = float(os.getenv("OFFICE_SAT_END", "16.0"))
        return start_h <= hour_float < end_h
    return False


def _resolve_recipient_email(advisor: Advisor) -> str:
    override = os.getenv("ADVISOR_TEST_EMAIL", "").strip()
    return override if override else advisor.email


def _urgency_badge_style(urgency: str) -> tuple[str, str, str]:
    level = (urgency or "routine").lower()
    if level == "emergency":
        return ("#fef2f2", "#dc2626", "EMERGENCY PRIORITY")
    if level == "urgent":
        return ("#fffbeb", "#d97706", "URGENT INQUIRY")
    return ("#f0fdf4", "#16a34a", "STANDARD INQUIRY")


def _render_conversation_bubbles(call: CallRecord) -> str:
    """Render prior messages as clean, scannable chat bubbles instead of raw transcript text."""
    prior_messages = call.messages[:-1] if len(call.messages) > 1 else []
    if not prior_messages:
        return "<div style='font-size:13px; color:#64748b;'>No prior messages before this request.</div>"

    rows: list[str] = []
    for msg in prior_messages:
        is_customer = msg.sender_type == "customer"
        label = html.escape(
            msg.sender_name or ("Customer" if is_customer else "Annuva AI")
        )
        content = html.escape(msg.content).replace("\n", "<br>")
        img_note = (
            f"<div style='margin-top:6px; font-size:11px; color:#2563eb;'>[Attached Image: {html.escape(msg.image_url)}]</div>"
            if msg.image_url
            else ""
        )

        if is_customer:
            rows.append(
                f"<div style='margin-bottom:10px; padding:10px 12px; background:#eff6ff; border-left:3px solid #2563eb; border-radius:6px;'>"
                f"<div style='font-size:11px; font-weight:700; color:#1d4ed8; margin-bottom:3px;'>{label} (Customer)</div>"
                f"<div style='font-size:13px; color:#0f172a; line-height:1.45;'>{content}</div>"
                f"{img_note}"
                f"</div>"
            )
        else:
            rows.append(
                f"<div style='margin-bottom:10px; padding:10px 12px; background:#f8fafc; border-left:3px solid #94a3b8; border-radius:6px;'>"
                f"<div style='font-size:11px; font-weight:700; color:#475569; margin-bottom:3px;'>{label}</div>"
                f"<div style='font-size:13px; color:#334155; line-height:1.45;'>{content}</div>"
                f"</div>"
            )
    return "".join(rows)


def send_advisor_handoff_email(
    call: CallRecord,
    advisor: Advisor,
    latest_customer_message: str,
    is_initial_handoff: bool | None = None,
    image_bytes: bytes | None = None,
    image_filename: str | None = None,
    image_mime: str | None = None,
    after_hours_note: bool = False,
) -> bool:
    """Send initial handoff, follow-up message, or after-hours forward via HTTPS Gmail bridge or SMTP."""
    bridge_url = os.getenv("GMAIL_BRIDGE_URL", "").strip()
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "465"))
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASS", "").strip()
    from_email = os.getenv("SMTP_FROM", "").strip() or smtp_user

    if not bridge_url and (not smtp_user or not smtp_pass):
        logger.warning(
            "Email transport missing; skipped sending email for session %s",
            call.id,
        )
        return False

    if is_initial_handoff is None:
        prior_human_or_handoff = any(
            m.sender_type == "human" or "Connecting you to" in m.content
            for m in call.messages[:-1]
        )
        is_initial_handoff = not prior_human_or_handoff

    recipient = _resolve_recipient_email(advisor)
    prefix = "[After-Hours Log] " if after_hours_note else ""
    subject = f"{prefix}[Annuva Chat #{call.id}] {call.caller_name} ({call.category})"
    thread_msg_id = f"<annuva-{call.id}@annuvahomes.com>"

    safe_advisor = html.escape(advisor.name)
    safe_caller = html.escape(call.caller_name)
    safe_phone = html.escape(call.caller_phone)
    safe_location = html.escape(call.service_address)
    safe_category = html.escape(call.category)
    safe_summary = html.escape(call.issue_summary or latest_customer_message)
    safe_latest = html.escape(latest_customer_message).replace("\n", "<br>")
    badge_bg, badge_fg, badge_text = (
        ("#f1f5f9", "#475569", "AFTER-HOURS LOGGED • AI ASSISTING")
        if after_hours_note
        else _urgency_badge_style(call.urgency)
    )

    attachment_plain = (
        f"\nAttached Image: {image_filename or 'uploaded-image'}\n"
        if image_bytes
        else ""
    )
    attachment_html = (
        f"<div style='margin-top:8px; font-size:12px; color:#1d4ed8; font-weight:600;'>"
        f"Image attached: {html.escape(image_filename or 'customer-upload.jpg')}"
        f"</div>"
        if image_bytes
        else ""
    )

    if is_initial_handoff or after_hours_note:
        prior_text_lines = [
            f"- {m.sender_name}: {m.content}" for m in call.messages[:-1]
        ]
        prior_plain = "\n".join(prior_text_lines) if prior_text_lines else "None"

        plain_body = (
            f"NEW CUSTOMER HANDOFF — {badge_text}\n"
            f"Assigned Rep: {advisor.name} ({call.category})\n\n"
            f"1. QUICK SUMMARY\n"
            f"Customer: {call.caller_name}\n"
            f"Phone/WhatsApp: {call.caller_phone}\n"
            f"Property/Location: {call.service_address}\n"
            f"Reason for Handoff: {call.issue_summary}\n\n"
            f"2. WHAT THEY JUST SAID\n"
            f"{call.caller_name}: {latest_customer_message}\n"
            f"{attachment_plain}\n"
            f"3. EARLIER CHAT MESSAGES\n"
            f"{prior_plain}\n\n"
            f"---\n"
            f"HOW TO RESPOND:\n"
            f"- Reply directly to this email to message {call.caller_name} live.\n"
            f"- Reply '#ai' when finished or unavailable to return them to the AI receptionist.\n"
        )

        bubbles_html = _render_conversation_bubbles(call)

        html_body = f"""
        <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif; max-width: 620px; margin: 0 auto; color: #0f172a; background: #ffffff; border: 1px solid #cbd5e1; border-radius: 12px; overflow: hidden;">
          <div style="background: #0f172a; color: #f8fafc; padding: 18px 24px;">
            <div style="margin-bottom: 8px;">
              <span style="display: inline-block; background: {badge_bg}; color: {badge_fg}; font-size: 11px; font-weight: 800; padding: 3px 9px; border-radius: 999px; letter-spacing: 0.04em;">{badge_text}</span>
              <span style="font-size: 12px; color: #94a3b8; margin-left: 8px;">Session #{html.escape(call.id)}</span>
            </div>
            <h2 style="margin: 0; font-size: 19px; font-weight: 700; color: #ffffff;">{safe_caller} needs help with {safe_category}</h2>
            <p style="margin: 4px 0 0; font-size: 13px; color: #cbd5e1;">Assigned to <strong>{safe_advisor}</strong></p>
          </div>

          <div style="padding: 22px 24px;">
            <div style="font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: #64748b; font-weight: 700; margin-bottom: 8px;">1. Customer Details &amp; Reason</div>
            <table style="width: 100%; border-collapse: collapse; background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; margin-bottom: 20px; font-size: 13px;">
              <tr>
                <td style="padding: 9px 14px; color: #64748b; width: 145px;"><strong>Customer Name</strong></td>
                <td style="padding: 9px 14px; color: #0f172a; font-weight: 600;">{safe_caller}</td>
              </tr>
              <tr>
                <td style="padding: 9px 14px; color: #64748b; border-top: 1px solid #e2e8f0;"><strong>Phone / WhatsApp</strong></td>
                <td style="padding: 9px 14px; color: #0f172a; border-top: 1px solid #e2e8f0;">{safe_phone}</td>
              </tr>
              <tr>
                <td style="padding: 9px 14px; color: #64748b; border-top: 1px solid #e2e8f0;"><strong>Property / Area</strong></td>
                <td style="padding: 9px 14px; color: #0f172a; border-top: 1px solid #e2e8f0;">{safe_location}</td>
              </tr>
              <tr>
                <td style="padding: 9px 14px; color: #64748b; border-top: 1px solid #e2e8f0;"><strong>Topic Summary</strong></td>
                <td style="padding: 9px 14px; color: #0f172a; border-top: 1px solid #e2e8f0;">{safe_summary}</td>
              </tr>
            </table>

            <div style="font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: #4f46e5; font-weight: 700; margin-bottom: 8px;">2. What {safe_caller} Just Asked</div>
            <div style="background: #eef2ff; border: 1px solid #c7d2fe; border-left: 4px solid #4f46e5; padding: 14px 16px; border-radius: 8px; margin-bottom: 20px;">
              <div style="font-size: 15px; font-weight: 500; color: #1e1b4b; line-height: 1.55;">&ldquo;{safe_latest}&rdquo;</div>
              {attachment_html}
            </div>

            <div style="font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: #64748b; font-weight: 700; margin-bottom: 8px;">3. Conversation So Far</div>
            <div style="margin-bottom: 20px;">
              {bubbles_html}
            </div>

            <div style="background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 8px; padding: 12px 16px; font-size: 13px; color: #166534; line-height: 1.5;">
              <strong>Reply directly to this email</strong> to send your answer straight into {safe_caller}&rsquo;s live chat window.<br>
              <span style="font-size: 12px; color: #15803d;">Finished or unavailable? Reply with <strong>#ai</strong> to hand the customer back to the AI receptionist.</span>
            </div>
          </div>
        </div>
        """
    else:
        plain_body = (
            f"{call.caller_name}: {latest_customer_message}\n"
            f"{attachment_plain}\n"
            f"---\n"
            f"Reply directly to respond in the chat, or reply '#ai' to hand back to the AI receptionist."
        )

        html_body = f"""
        <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif; max-width: 620px; margin: 0 auto; color: #0f172a; background: #ffffff; border: 1px solid #cbd5e1; border-radius: 12px; overflow: hidden;">
          <div style="background: #0f172a; color: #f8fafc; padding: 12px 20px;">
            <span style="font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; font-weight: 700; color: #38bdf8;">Annuva Chat #{html.escape(call.id)}</span>
            <span style="font-size: 12px; color: #cbd5e1;"> &bull; New message from {safe_caller}</span>
          </div>

          <div style="padding: 18px 20px;">
            <div style="background: #eef2ff; border-left: 4px solid #4f46e5; padding: 12px 16px; border-radius: 6px; margin-bottom: 14px;">
              <div style="font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; color: #4f46e5; font-weight: 700; margin-bottom: 4px;">{safe_caller}</div>
              <div style="font-size: 14px; color: #1e1b4b; line-height: 1.5;">{safe_latest}</div>
              {attachment_html}
            </div>

            <div style="font-size: 12px; color: #64748b;">
              Hit <em>Reply</em> to send your response into the chat (or reply <code>#ai</code> to return to AI).
            </div>
          </div>
        </div>
        """

    if bridge_url:
        try:
            payload: dict = {
                "action": "send",
                "to": recipient,
                "reply_to": smtp_user,
                "sender_name": "Annuva Homes Front Desk",
                "subject": subject,
                "plain_body": plain_body,
                "html_body": html_body,
            }
            if image_bytes:
                payload["image_base64"] = base64.b64encode(image_bytes).decode("ascii")
                payload["image_mime"] = image_mime or "image/jpeg"
                payload["image_filename"] = image_filename or "customer-upload.jpg"

            _post_to_gmail_bridge(payload)
            logger.info(
                "Sent Gmail HTTPS bridge %s email to %s for session %s (attached_image=%s)",
                "after-hours"
                if after_hours_note
                else ("initial handoff" if is_initial_handoff else "follow-up"),
                recipient,
                call.id,
                bool(image_bytes),
            )
            return True
        except Exception as exc:
            logger.error("Gmail HTTPS bridge send failed for session %s: %s", call.id, exc)
            return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_email
    msg["To"] = recipient
    msg["Reply-To"] = smtp_user
    msg["X-Annuva-Outbound"] = "1"
    if is_initial_handoff:
        msg["Message-ID"] = thread_msg_id
    else:
        msg["In-Reply-To"] = thread_msg_id
        msg["References"] = thread_msg_id
    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype="html")

    if image_bytes:
        mime_type = image_mime or "image/jpeg"
        maintype, subtype = (mime_type.split("/", 1) + ["octet-stream"])[:2]
        msg.add_attachment(
            image_bytes,
            maintype=maintype,
            subtype=subtype,
            filename=image_filename or "customer-upload.jpg",
        )

    try:
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15) as server:
                server.ehlo()
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)

        logger.info(
            "Sent Gmail %s email to %s for session %s (attached_image=%s)",
            "after-hours"
            if after_hours_note
            else ("initial handoff" if is_initial_handoff else "follow-up"),
            recipient,
            call.id,
            bool(image_bytes),
        )
        return True
    except (smtplib.SMTPException, OSError) as exc:
        logger.error("Gmail SMTP send failed for session %s: %s", call.id, exc)
        return False


def _decode_mime_header(value: str) -> str:
    parts = decode_header(value or "")
    decoded = []
    for part, enc in parts:
        if isinstance(part, bytes):
            decoded.append(part.decode(enc or "utf-8", errors="replace"))
        else:
            decoded.append(part)
    return "".join(decoded)


def _extract_plain_text(msg) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            disposition = str(part.get("Content-Disposition") or "")
            if content_type == "text/plain" and "attachment" not in disposition:
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    return payload.decode(charset, errors="replace")
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            return payload.decode(charset, errors="replace")
    return ""


def _is_outbound_gateway_email(email_msg, plain_body: str) -> bool:
    """Return True only for emails generated by this gateway so single-account replies still work."""
    if str(email_msg.get("X-Annuva-Outbound") or "").strip() == "1":
        return True
    if "NEW CUSTOMER HANDOFF" in plain_body:
        return True
    if "Annuva Chat #" in plain_body and "Reply directly to this email" in plain_body:
        return True
    return False


def _extract_session_id_from_email(email_msg, subject: str) -> str | None:
    for candidate in (
        subject,
        str(email_msg.get("In-Reply-To") or "") if email_msg else "",
        str(email_msg.get("References") or "") if email_msg else "",
    ):
        match = re.search(r"(sess_[a-zA-Z0-9]+)", candidate)
        if match:
            return match.group(1)
    return None


def _inject_email_reply_into_session(call_id: str, raw_body: str) -> bool:
    target_call = next((c for c in store.CALLS if c.id == call_id), None)
    if not target_call:
        target_call = get_session_from_db(call_id)
        if target_call:
            store.CALLS.insert(0, target_call)
    if not target_call:
        return False

    advisor = target_call.assigned_advisor or store.ADVISORS[0]
    cleaned_text = clean_email_reply(raw_body)
    if not cleaned_text:
        return False

    now = store.now_iso()

    if re.search(
        r"(#ai|#done|hand\s*back\s*to\s*ai|unavailable\s*now)",
        cleaned_text,
        re.IGNORECASE,
    ):
        without_tag = re.sub(
            r"(#ai|#done|hand\s*back\s*to\s*ai)",
            "",
            cleaned_text,
            flags=re.IGNORECASE,
        ).strip()
        if without_tag:
            target_call.messages.append(
                SessionMessage(
                    id=store.next_msg_id(),
                    sender_type="human",
                    sender_name=advisor.name,
                    content=without_tag,
                    timestamp=now,
                )
            )
            target_call.transcript += f"\n\n{advisor.name}: {without_tag}"

        target_call.handler = "ai"
        target_call.last_human_activity_at = now
        return_msg = f"{advisor.name} has stepped away, so I'm back with you now. How else may I help?"
        target_call.messages.append(
            SessionMessage(
                id=store.next_msg_id(),
                sender_type="ai",
                sender_name="Annuva AI Receptionist",
                content=return_msg,
                timestamp=now,
            )
        )
        target_call.transcript += f"\n\nReceptionist: {return_msg}"
        save_session_and_messages(target_call)
        return True

    target_call.handler = "human"
    target_call.assigned_advisor = advisor
    target_call.last_human_activity_at = now
    target_call.messages.append(
        SessionMessage(
            id=store.next_msg_id(),
            sender_type="human",
            sender_name=advisor.name,
            content=cleaned_text,
            timestamp=now,
        )
    )
    target_call.transcript += f"\n\n{advisor.name}: {cleaned_text}"
    save_session_and_messages(target_call)
    return True


def poll_gmail_replies_once() -> int:
    """Thread-safe check of Gmail for unread advisor replies matching '[Annuva Chat #sess_...]'."""
    if not _POLL_LOCK.acquire(blocking=False):
        return 0

    try:
        bridge_url = os.getenv("GMAIL_BRIDGE_URL", "").strip()
        if bridge_url:
            processed = 0
            try:
                data = _post_to_gmail_bridge({"action": "poll"})
                for item in data.get("replies", []):
                    subject = item.get("subject", "")
                    from_addr = item.get("from", "")
                    plain_body = item.get("plain_body", "")
                    session_id = _extract_session_id_from_email(None, subject)
                    if not session_id:
                        continue
                    if _inject_email_reply_into_session(session_id, plain_body):
                        processed += 1
                        logger.info(
                            "Injected Gmail bridge reply from %s into session %s",
                            from_addr,
                            session_id,
                        )
            except Exception as exc:
                logger.error("Gmail HTTPS bridge poll error: %s", exc)
            return processed

        imap_host = os.getenv("IMAP_HOST", "imap.gmail.com").strip()
        smtp_user = os.getenv("SMTP_USER", "").strip()
        smtp_pass = os.getenv("SMTP_PASS", "").strip()
        if not smtp_user or not smtp_pass:
            return 0

        processed = 0
        try:
            with imaplib.IMAP4_SSL(imap_host) as mail:
                mail.login(smtp_user, smtp_pass)
                mail.select('"[Gmail]/All Mail"')
                status, data = mail.search(None, '(UNSEEN SUBJECT "Annuva Chat #")')
                if status != "OK" or not data or not data[0]:
                    return 0

                for num in data[0].split():
                    res, msg_data = mail.fetch(num, "(RFC822)")
                    if res != "OK" or not msg_data:
                        continue
                    raw_bytes = msg_data[0][1]
                    email_msg = message_from_bytes(raw_bytes)
                    subject = _decode_mime_header(email_msg.get("Subject", ""))
                    from_addr = _decode_mime_header(email_msg.get("From", ""))
                    plain_body = _extract_plain_text(email_msg)

                    if _is_outbound_gateway_email(email_msg, plain_body):
                        mail.store(num, "+FLAGS", "\\Seen")
                        continue

                    session_id = _extract_session_id_from_email(email_msg, subject)
                    if not session_id:
                        continue

                    if _inject_email_reply_into_session(session_id, plain_body):
                        processed += 1
                        logger.info(
                            "Injected Gmail reply from %s into session %s",
                            from_addr,
                            session_id,
                        )
                    mail.store(num, "+FLAGS", "\\Seen")
        except Exception as exc:
            logger.error("Gmail IMAP poll error: %s", exc)

        return processed
    finally:
        _POLL_LOCK.release()


async def run_gmail_reply_poller() -> None:
    """Fast background loop checking Gmail for advisor replies."""
    interval = max(2, int(os.getenv("IMAP_POLL_SECONDS", "4")))
    while True:
        await asyncio.to_thread(poll_gmail_replies_once)
        await asyncio.sleep(interval)