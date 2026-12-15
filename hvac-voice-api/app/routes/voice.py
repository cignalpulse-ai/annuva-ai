import asyncio
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import re
import uuid
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from app.db import (
    close_session_in_db,
    get_session_from_db,
    save_session_and_messages,
)
from app.models import (
    Advisor,
    AdvisorEmailReplyInput,
    CallRecord,
    InboundCallInput,
    ReceptionistChatRequest,
    ReceptionistChatResponse,
    SessionMessage,
)
from app.services.email_bridge import (
    find_property_images,
    is_within_office_hours,
    poll_gmail_replies_once,
    send_advisor_handoff_email,
)
from app.services.llm_router import generate_ai_reply
from app.services.triage import (
    classify_category,
    classify_urgency,
    clean_email_reply,
    should_handoff_to_human,
)
from app import store

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/voice", tags=["voice"])
UPLOAD_DIR = Path("/app/uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

_SESSION_LOCKS: dict[str, asyncio.Lock] = {}

_PROPERTY_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("platinum terraces", "Platinum Terraces, Ikate, Lekki"),
    ("kaz apartments", "KAZ Apartments, Eleganza, Lekki"),
    ("kaz mall", "KAZ Mall, Eleganza, Lekki"),
    ("dreamcity mall", "Dreamcity Mall, Orchid Road, Lekki"),
    ("galleria mall", "Galleria Mall, Orchid Road, Lekki"),
    ("galleria apartments", "Galleria Apartments, Orchid Road, Lekki"),
    ("farm villa", "Farm Villa Apartments, Chevron Drive, Lekki"),
    ("union square", "Union Square Mall, Ajah"),
    ("iberekodo", "Iberekodo, Lagos"),
    ("lafiaji", "Lafiaji, Lekki"),
    ("chevron", "Chevron Drive, Lekki"),
)

_EXPLICIT_HUMAN_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(speak|talk|chat)\s+(to|with)\s+(a|an|the)?\s*(human|rep|representative|advisor|agent|person|specialist)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(human\s+advisor|live\s+agent|real\s+person|connect\s+me\s+(to|with))\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(book|schedule|arrange)\s+(a\s+)?(site\s+)?(visit|viewing|inspection)\b",
        re.IGNORECASE,
    ),
)


def _get_session_lock(call_id: str) -> asyncio.Lock:
    lock = _SESSION_LOCKS.get(call_id)
    if lock is None:
        lock = asyncio.Lock()
        _SESSION_LOCKS[call_id] = lock
    return lock


def _find_or_load_session(call_id: str) -> CallRecord | None:
    """Find session in memory or hydrate it from Neon PostgreSQL if missing."""
    existing = next((c for c in store.CALLS if c.id == call_id), None)
    if existing:
        return existing

    loaded = get_session_from_db(call_id)
    if loaded:
        store.CALLS.insert(0, loaded)
    return loaded


def _persist_session(call: CallRecord) -> None:
    """Keep store.CALLS synced and persist session + messages to Neon."""
    if all(c.id != call.id for c in store.CALLS):
        store.CALLS.insert(0, call)
    save_session_and_messages(call)


def _pick_advisor(category: str) -> Advisor:
    for adv in store.ADVISORS:
        if adv.available and adv.specialty == category:
            return adv
    for adv in store.ADVISORS:
        if adv.available:
            return adv
    return store.ADVISORS[0]


def _is_placeholder_caller(name: str | None) -> bool:
    cleaned = (name or "").strip().lower()
    return (
        not cleaned
        or cleaned in {"visitor", "guest", "prospect", "caller", "anonymous", "unknown"}
        or cleaned.startswith("visitor ")
        or cleaned.startswith("guest ")
    )


def _update_lead_details_from_message(call: CallRecord, text: str) -> None:
    """Naturally extract and save caller name, phone/WhatsApp, or property interest when shared in chat."""
    if not text or not text.strip():
        return

    phone_match = re.search(r"(\+?\d[\d\s\-()]{7,16}\d)", text)
    if phone_match:
        candidate_phone = re.sub(r"\s+", " ", phone_match.group(1)).strip()
        if not call.caller_phone or call.caller_phone.strip().lower() in {"n/a", "unknown", "none"}:
            call.caller_phone = candidate_phone

    if _is_placeholder_caller(call.caller_name):
        name_match = re.search(
            r"(?:my name is|i am|i'm|im|this is|call me)\s+([A-Z][a-zA-Z'-]{1,25}(?:\s+[A-Z][a-zA-Z'-]{1,25})?)",
            text,
        )
        if name_match:
            candidate_name = name_match.group(1).strip()
            blocked = {"interested", "looking", "buying", "calling", "from", "here", "diaspora"}
            if candidate_name.lower() not in blocked:
                call.caller_name = candidate_name

    lower = text.lower()
    for token, label in _PROPERTY_KEYWORDS:
        if token in lower:
            if not call.service_address or call.service_address.strip().lower() in {
                "lekki, lagos",
                "website visitor",
                "general inquiry",
                "unknown",
            }:
                call.service_address = label
            elif label.lower() not in call.service_address.lower():
                call.service_address = f"{call.service_address} ({label})"
            break


def _has_handoff_marker(text: str) -> bool:
    """Return True if model output contains HANDOFF or [HANDOFF] as a marker."""
    if not text:
        return False
    return bool(re.search(r"(?<!\w)\[?\s*HANDOFF\s*\]?(?!\w)", text, flags=re.IGNORECASE))


def _strip_handoff_markers(text: str) -> str:
    """Strip [HANDOFF...] or standalone HANDOFF tokens from model output."""
    if not text:
        return ""
    cleaned = re.sub(r"\[?\s*HANDOFF[^\]]*\]?", "", text, flags=re.IGNORECASE)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def _wants_human_advisor(message: str) -> bool:
    if should_handoff_to_human(message):
        return True
    return any(pattern.search(message) for pattern in _EXPLICIT_HUMAN_PATTERNS)


def _check_human_timeout(call: CallRecord) -> bool:
    """If human advisor has been inactive past timeout, return session to AI."""
    if call.handler != "human":
        return False
    ref_iso = call.last_human_activity_at or call.handoff_started_at
    if not ref_iso:
        return False
    try:
        ref_dt = datetime.fromisoformat(ref_iso.replace("Z", "+00:00"))
        elapsed_minutes = (datetime.now(timezone.utc) - ref_dt).total_seconds() / 60.0
        if elapsed_minutes >= store.CONFIG.human_timeout_minutes:
            advisor_name = call.assigned_advisor.name if call.assigned_advisor else "Our advisor"
            call.handler = "ai"
            notice = (
                f"{advisor_name} is currently unavailable, so I'm stepping back in to assist you."
            )
            call.messages.append(
                SessionMessage(
                    id=store.next_msg_id(),
                    sender_type="ai",
                    sender_name="Annuva AI Receptionist",
                    content=notice,
                    timestamp=store.now_iso(),
                )
            )
            call.transcript += f"\n\nReceptionist: {notice}"
            _persist_session(call)
            return True
    except Exception:
        return False
    return False


def _get_latest_uploaded_image(
    call: CallRecord,
) -> tuple[bytes | None, str | None, str | None]:
    """Return the most recently uploaded customer image in /app/uploads so it can be attached on handoff."""
    for msg in reversed(call.messages):
        if msg.sender_type == "customer" and msg.image_url and "/uploads/" in msg.image_url:
            filename = msg.image_url.rsplit("/uploads/", 1)[-1].split("?", 1)[0]
            disk_path = UPLOAD_DIR / filename
            if disk_path.exists() and disk_path.is_file():
                ext = disk_path.suffix.lower()
                mime_map = {
                    ".jpg": "image/jpeg",
                    ".jpeg": "image/jpeg",
                    ".png": "image/png",
                    ".webp": "image/webp",
                    ".gif": "image/gif",
                }
                return (
                    disk_path.read_bytes(),
                    filename,
                    mime_map.get(ext, "image/jpeg"),
                )
    return None, None, None


def _has_uploaded_image_in_session(call: CallRecord) -> bool:
    return any(
        msg.sender_type == "customer" and bool(msg.image_url) for msg in call.messages
    )


def _dispatch_after_hours_log_email(
    target_call: CallRecord,
    advisor: Advisor,
    customer_message: str,
) -> None:
    """Send an after-hours email log (with latest uploaded image if present) so the rep sees it on reopen."""
    image_bytes, image_filename, image_mime = _get_latest_uploaded_image(target_call)
    has_prior_after_hours = any(
        m.sender_type == "ai" and "after-hours" in m.content.lower()
        for m in target_call.messages
    )
    asyncio.create_task(
        asyncio.to_thread(
            send_advisor_handoff_email,
            target_call,
            advisor,
            customer_message,
            not has_prior_after_hours,
            image_bytes,
            image_filename,
            image_mime,
            True,
        )
    )


async def _inspect_image_with_vision_router(
    raw_bytes: bytes,
    image_mime: str,
    caption: str,
    caller_name: str,
    service_address: str,
) -> tuple[str | None, str]:
    """Inspect an uploaded image using the configured multi-provider router (Gemini -> Ollama)."""
    prompt = (
        f"You are the AI Front-Desk Receptionist for Annuva Homes (Lekki, Lagos real estate & facility management). "
        f"Customer {caller_name} (location/interest: {service_address}) uploaded an image"
        f"{f' with caption: \"{caption}\"' if caption else ''}. "
        "1) In 1 short sentence, describe what is visible in the image (property exterior/interior, floor plan, receipt/document, or HVAC/facility item/issue). "
        "2) Ask 1-2 brief clarifying questions to help them and naturally learn their name or WhatsApp/phone if helpful before connecting to an advisor. "
        "Keep the whole response concise and warm (2-3 sentences total)."
    )

    content = await generate_ai_reply(
        messages=[{"role": "user", "content": prompt}],
        image_bytes=raw_bytes,
        image_mime=image_mime,
    )
    if content:
        cleaned = content.strip()
        return cleaned, cleaned

    if caption:
        fallback = (
            f"I've received your image along with your note about \"{caption}\". "
            f"Are you looking for property pricing/payment plans, booking a viewing, "
            f"diaspora buying guidance, or a facility/AC check—and what name and WhatsApp/phone should our team note for you?"
        )
    else:
        fallback = (
            "I've received your image in our chat. What would you like help with regarding this image—"
            "property pricing or payment plans, scheduling a viewing, diaspora buying steps, "
            "or a facility/AC check—and may I have your name and WhatsApp/phone in case an advisor follows up?"
        )
    return None, fallback


def _activate_human_handoff(
    target_call: CallRecord,
    advisor: Advisor,
    customer_message: str,
    now: str,
    image_bytes: bytes | None = None,
    image_filename: str | None = None,
    image_mime: str | None = None,
) -> str:
    """Activate human advisor handoff during office hours and dispatch email (with latest image if present)."""
    was_already_human = target_call.handler == "human"
    target_call.handler = "human"
    target_call.assigned_advisor = advisor
    target_call.handoff_started_at = target_call.handoff_started_at or now
    target_call.last_human_activity_at = now

    if image_bytes is None:
        image_bytes, image_filename, image_mime = _get_latest_uploaded_image(target_call)

    handoff_reply = f"Connecting you to {advisor.name}..."
    target_call.messages.append(
        SessionMessage(
            id=store.next_msg_id(),
            sender_type="ai",
            sender_name="Annuva AI Receptionist",
            content=handoff_reply,
            timestamp=now,
        )
    )
    target_call.transcript += f"\n\nReceptionist: {handoff_reply}"
    _persist_session(target_call)

    logger.info(
        "Activating human handoff for session %s to advisor %s (%s)",
        target_call.id,
        advisor.name,
        advisor.email,
    )

    asyncio.create_task(
        asyncio.to_thread(
            send_advisor_handoff_email,
            target_call,
            advisor,
            customer_message,
            not was_already_human,
            image_bytes,
            image_filename,
            image_mime,
            False,
        )
    )
    return handoff_reply


@router.get("/advisors", response_model=list[Advisor])
def list_advisors() -> list[Advisor]:
    return store.ADVISORS


@router.get("/session/{call_id}", response_model=CallRecord)
def get_widget_session(call_id: str) -> CallRecord:
    """Fetch a single session by ID from memory or Neon DB so returning visitors resume their thread."""
    record = _find_or_load_session(call_id)
    if not record:
        raise HTTPException(status_code=404, detail="Session not found")
    return record


@router.post("/{call_id}/end-session", response_model=CallRecord)
def end_widget_session(call_id: str) -> CallRecord:
    """Explicitly end/resolve a session when the visitor chooses to finish the conversation."""
    target_call = _find_or_load_session(call_id)
    if not target_call:
        raise HTTPException(status_code=404, detail="Session not found")

    target_call.status = "resolved"
    target_call.handler = "ai"
    _persist_session(target_call)
    close_session_in_db(call_id)
    return target_call


@router.post("/sync-replies")
async def sync_email_replies() -> dict[str, int]:
    """Force an immediate IMAP check for new advisor email replies."""
    injected = await asyncio.to_thread(poll_gmail_replies_once)
    return {"synced": injected}


@router.get("/{call_id}/stream")
async def stream_session_updates(call_id: str) -> StreamingResponse:
    """Stream live session state over SSE whenever messages or handler status change."""
    target_call = _find_or_load_session(call_id)
    if not target_call:
        raise HTTPException(status_code=404, detail="Session not found")

    async def event_generator():
        last_sig = (
            len(target_call.messages),
            target_call.handler,
            target_call.status,
            target_call.messages[-1].id if target_call.messages else "",
        )
        yield f"data: {json.dumps(target_call.model_dump())}\n\n"

        while True:
            await asyncio.sleep(1.0)
            current_call = next((c for c in store.CALLS if c.id == call_id), None)
            if not current_call:
                break

            sig = (
                len(current_call.messages),
                current_call.handler,
                current_call.status,
                current_call.messages[-1].id if current_call.messages else "",
            )
            if sig != last_sig:
                last_sig = sig
                yield f"data: {json.dumps(current_call.model_dump())}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/upload-image", response_model=ReceptionistChatResponse)
async def upload_customer_image(
    call_id: str = Form(...),
    caption: str = Form(""),
    file: UploadFile = File(...),
) -> ReceptionistChatResponse:
    """Save image, inspect it with the multi-provider router, and ask clarifying questions."""
    target_call = _find_or_load_session(call_id)
    if not target_call:
        raise HTTPException(status_code=404, detail="Session not found")

    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Only image files are supported")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded image file is empty")

    ext = Path(file.filename or "upload.jpg").suffix.lower() or ".jpg"
    safe_name = f"{call_id}_{uuid.uuid4().hex[:10]}{ext}"
    saved_path = UPLOAD_DIR / safe_name
    saved_path.write_bytes(raw_bytes)
    base_url = os.getenv("PUBLIC_API_BASE_URL", "http://localhost:8000").rstrip("/")
    public_url = f"{base_url}/uploads/{safe_name}"

    cleaned_caption = caption.strip()
    if cleaned_caption:
        _update_lead_details_from_message(target_call, cleaned_caption)

    visual_note, ai_reply = await _inspect_image_with_vision_router(
        raw_bytes=raw_bytes,
        image_mime=file.content_type,
        caption=cleaned_caption,
        caller_name=target_call.caller_name,
        service_address=target_call.service_address,
    )

    now = store.now_iso()
    customer_text = cleaned_caption or f"Shared an image ({file.filename or 'photo'})"

    async with _get_session_lock(call_id):
        if target_call.status == "resolved":
            target_call.status = "open"

        target_call.messages.append(
            SessionMessage(
                id=store.next_msg_id(),
                sender_type="customer",
                sender_name=target_call.caller_name,
                content=customer_text,
                timestamp=now,
                image_url=public_url,
            )
        )
        target_call.transcript += (
            f"\n\nCaller ({target_call.caller_name}) [Image: {public_url}]: {customer_text}"
        )
        if visual_note:
            target_call.transcript += f"\n[AI Image Inspection]: {visual_note}"

        detected_category = classify_category(f"{customer_text} {visual_note or ''}")
        if detected_category != "General":
            target_call.category = detected_category
        advisor = target_call.assigned_advisor or _pick_advisor(target_call.category)
        target_call.assigned_advisor = advisor

        target_call.handler = "ai"
        target_call.messages.append(
            SessionMessage(
                id=store.next_msg_id(),
                sender_type="ai",
                sender_name="Annuva AI Receptionist",
                content=ai_reply,
                timestamp=now,
            )
        )
        target_call.transcript += f"\n\nReceptionist: {ai_reply}"
        _persist_session(target_call)

        if not is_within_office_hours():
            _dispatch_after_hours_log_email(target_call, advisor, customer_text)

        return ReceptionistChatResponse(reply=ai_reply, call=target_call)


@router.post("/start-widget-session", response_model=CallRecord, status_code=201)
def start_widget_session() -> CallRecord:
    """Create a clean, zero-form visitor chat session for the website widget."""
    ts = store.now_iso()
    greeting = (
        "Welcome to Annuva Homes! I'm your virtual front-desk assistant. "
        "Ask me about our Lekki properties, payment plans, diaspora buying, "
        "viewing bookings, or facility support."
    )

    record = CallRecord(
        id=store.next_call_id(),
        caller_name="Website Visitor",
        caller_phone="",
        service_address="Lekki, Lagos",
        issue_summary="Website widget inquiry",
        category="General",
        urgency="routine",
        status="new",
        transcript=f"Receptionist: {greeting}",
        created_at=ts,
        handler="ai",
        messages=[
            SessionMessage(
                id=store.next_msg_id(),
                sender_type="ai",
                sender_name="Annuva AI Receptionist",
                content=greeting,
                timestamp=ts,
            )
        ],
    )
    store.CALLS.insert(0, record)
    _persist_session(record)
    return record


@router.post("/simulate-call", response_model=CallRecord, status_code=201)
def simulate_inbound_call(payload: InboundCallInput) -> CallRecord:
    urgency = payload.urgency or classify_urgency(payload.issue_summary)
    category = payload.category or classify_category(payload.issue_summary)
    ts = store.now_iso()

    greeting = store.CONFIG.greeting_message
    ai_ack = (
        f"Thank you, {payload.caller_name}. I have noted your {category.lower()} inquiry "
        f"regarding {payload.service_address}. How would you like to proceed?"
    )

    messages = [
        SessionMessage(
            id=store.next_msg_id(),
            sender_type="ai",
            sender_name="Annuva AI Receptionist",
            content=greeting,
            timestamp=ts,
        ),
        SessionMessage(
            id=store.next_msg_id(),
            sender_type="customer",
            sender_name=payload.caller_name,
            content=payload.issue_summary,
            timestamp=ts,
        ),
        SessionMessage(
            id=store.next_msg_id(),
            sender_type="ai",
            sender_name="Annuva AI Receptionist",
            content=ai_ack,
            timestamp=ts,
        ),
    ]

    transcript = payload.transcript or (
        f"Receptionist: {greeting}\n\n"
        f"Caller ({payload.caller_name}): {payload.issue_summary}\n\n"
        f"Receptionist: {ai_ack}"
    )

    record = CallRecord(
        id=store.next_call_id(),
        caller_name=payload.caller_name,
        caller_phone=payload.caller_phone,
        service_address=payload.service_address,
        issue_summary=payload.issue_summary,
        category=category,
        urgency=urgency,
        status="new",
        transcript=transcript,
        created_at=ts,
        handler="ai",
        messages=messages,
    )
    store.CALLS.insert(0, record)
    _persist_session(record)
    return record


@router.post("/chat", response_model=ReceptionistChatResponse)
async def chat_with_receptionist(
    payload: ReceptionistChatRequest,
) -> ReceptionistChatResponse:
    target_call = _find_or_load_session(payload.call_id)
    if not target_call:
        raise HTTPException(status_code=404, detail="Session not found")

    async with _get_session_lock(payload.call_id):
        _check_human_timeout(target_call)

        if target_call.status == "resolved":
            target_call.status = "open"

        now = store.now_iso()
        cleaned_msg = payload.message.strip()

        if target_call.messages:
            last_msg = target_call.messages[-1]
            if (
                last_msg.sender_type == "customer"
                and last_msg.content.strip() == cleaned_msg
            ):
                try:
                    last_dt = datetime.fromisoformat(last_msg.timestamp.replace("Z", "+00:00"))
                    cur_dt = datetime.fromisoformat(now.replace("Z", "+00:00"))
                    if (cur_dt - last_dt).total_seconds() < 4.0:
                        last_ai_reply = next(
                            (
                                m.content
                                for m in reversed(target_call.messages)
                                if m.sender_type == "ai"
                            ),
                            "",
                        )
                        return ReceptionistChatResponse(reply=last_ai_reply, call=target_call)
                except Exception:
                    pass

        _update_lead_details_from_message(target_call, cleaned_msg)

        if target_call.handler == "human" and target_call.assigned_advisor:
            target_call.messages.append(
                SessionMessage(
                    id=store.next_msg_id(),
                    sender_type="customer",
                    sender_name=target_call.caller_name,
                    content=payload.message,
                    timestamp=now,
                )
            )
            target_call.transcript += f"\n\nCaller ({target_call.caller_name}): {payload.message}"
            _persist_session(target_call)
            advisor = target_call.assigned_advisor
            asyncio.create_task(
                asyncio.to_thread(
                    send_advisor_handoff_email,
                    target_call,
                    advisor,
                    payload.message,
                    False,
                )
            )
            system_note = f"Message delivered to {advisor.name}'s inbox. Waiting for their reply..."
            return ReceptionistChatResponse(reply=system_note, call=target_call)

        wants_human = _wants_human_advisor(payload.message)
        in_hours = is_within_office_hours()

        if wants_human and in_hours:
            target_call.messages.append(
                SessionMessage(
                    id=store.next_msg_id(),
                    sender_type="customer",
                    sender_name=target_call.caller_name,
                    content=payload.message,
                    timestamp=now,
                )
            )
            target_call.transcript += f"\n\nCaller ({target_call.caller_name}): {payload.message}"
            detected_category = classify_category(payload.message)
            if detected_category != "General":
                target_call.category = detected_category
            advisor = _pick_advisor(target_call.category)
            handoff_reply = _activate_human_handoff(
                target_call, advisor, payload.message, now
            )
            return ReceptionistChatResponse(reply=handoff_reply, call=target_call)

        cfg = store.CONFIG
        advisors_list = ", ".join(f"{a.name} ({a.specialty})" for a in store.ADVISORS)
        has_image_context = _has_uploaded_image_in_session(target_call)

        missing_contact_bits: list[str] = []
        if _is_placeholder_caller(target_call.caller_name):
            missing_contact_bits.append("their name")
        if not target_call.caller_phone or target_call.caller_phone.strip().lower() in {
            "n/a",
            "unknown",
            "none",
        }:
            missing_contact_bits.append("their WhatsApp/phone number")

        lead_capture_instruction = (
            f"Naturally ask for {', '.join(missing_contact_bits)} when appropriate so our team knows who to follow up with, without sounding like a rigid form. "
            if missing_contact_bits
            else ""
        )

        image_instruction = (
            "The customer shared an image in this session. Use the transcript (including any [AI Image Inspection] notes) "
            "to keep context on what the image shows, ask clarifying questions if their intent is still unclear, "
            "and only output [HANDOFF] when they ask for a human rep/specialist, want to book a viewing/negotiate pricing, "
            "or clearly need specialist follow-up. "
            if has_image_context
            else ""
        )

        after_hours_instruction = (
            ""
            if in_hours
            else (
                "The office is currently OUTSIDE active business hours. Do NOT say you are transferring to a human advisor "
                "or return [HANDOFF]; step in fully yourself, let them know an after-hours log is being sent to our team "
                "for follow-up during office hours (Mon-Fri 8am-6pm, Sat 9am-4pm WAT), and answer their inquiry thoroughly. "
            )
        )

        system_prompt = (
            f"You are the warm, knowledgeable AI Front-Desk Receptionist for {cfg.company_name} "
            f"(Annuva Mall, Orchid Road, Lekki, Lagos; Phone: +2349030008910 / +2348039589703; "
            f"Email: info@annuvahomes.com; Hours: {cfg.business_hours}). "
            "Featured developments: KAZ Mall (Eleganza, Lekki - commercial), KAZ Apartments (Eleganza, Lekki - residential), "
            "Dreamcity Mall (Orchid Road, Lekki - commercial), Platinum Terraces (Ikate, Lekki - luxury residential), "
            "and land investments at Iberekodo, Lafiaji, and Chevron Drive. "
            "Annuva Homes serves local buyers, investors, and diaspora buyers (UK, US, Canada) with documented remote buying and mortgage financing. "
            "When property preview images are attached by the UI, never say you cannot share images. "
            f"Available team advisors: {advisors_list}. "
            f"You are speaking with {target_call.caller_name} ({target_call.caller_phone}) regarding {target_call.service_address}. "
            f"{lead_capture_instruction}{image_instruction}{after_hours_instruction}"
            "Keep replies natural, polite, and concise (1-3 sentences). "
            "If during office hours the user asks to speak with an advisor, book a viewing, negotiate pricing, or needs a human specialist, "
            "reply ONLY with: [HANDOFF]"
        )

        messages = [{"role": "system", "content": system_prompt}]
        if has_image_context and target_call.transcript:
            recent_transcript = target_call.transcript[-1500:]
            messages.append(
                {
                    "role": "system",
                    "content": f"Recent session transcript & image notes:\n{recent_transcript}",
                }
            )
        for m in target_call.messages[-9:]:
            role = "user" if m.sender_type == "customer" else "assistant"
            messages.append({"role": role, "content": m.content})
        messages.append({"role": "user", "content": payload.message})

        detected_category = classify_category(payload.message)
        if detected_category != "General":
            target_call.category = detected_category
        advisor = target_call.assigned_advisor or _pick_advisor(target_call.category)
        target_call.assigned_advisor = advisor

        provider_reply = await generate_ai_reply(messages=messages)
        llm_failed = provider_reply is None
        if provider_reply:
            reply = provider_reply.strip()
        else:
            reply = (
                f"I'm having a brief connection hiccup with my AI engine right now, so I've logged your message "
                f"for {advisor.name} ({advisor.specialty}) at Annuva Homes. Please share any preferred contact "
                f"time or details and we'll follow up right away."
            )

        target_call.messages.append(
            SessionMessage(
                id=store.next_msg_id(),
                sender_type="customer",
                sender_name=target_call.caller_name,
                content=payload.message,
                timestamp=now,
            )
        )
        target_call.transcript += f"\n\nCaller ({target_call.caller_name}): {payload.message}"

        if not llm_failed and _has_handoff_marker(reply) and in_hours:
            handoff_reply = _activate_human_handoff(
                target_call, advisor, payload.message, now
            )
            return ReceptionistChatResponse(reply=handoff_reply, call=target_call)

        reply = _strip_handoff_markers(reply)
        if not reply or (not llm_failed and not in_hours and wants_human):
            reply = (
                f"Our advisors are currently outside office hours (Mon–Fri 8:00 AM – 6:00 PM, Sat 9:00 AM – 4:00 PM WAT), "
                f"so I'm stepping in to assist you directly and sending an after-hours log to {advisor.name}—how can I help you next?"
            )

        matched_images = await asyncio.to_thread(find_property_images, payload.message)
        attached_img_url = matched_images[0]["image_url"] if matched_images else None
        if matched_images:
            titles = ", ".join(item["title"] for item in matched_images)
            reply = f"{reply}\n\nShowing preview for: {titles}."

        target_call.messages.append(
            SessionMessage(
                id=store.next_msg_id(),
                sender_type="ai",
                sender_name="Annuva AI Receptionist",
                content=reply,
                timestamp=now,
                image_url=attached_img_url,
            )
        )
        target_call.transcript += f"\n\nReceptionist: {reply}"
        _persist_session(target_call)

        if not in_hours:
            _dispatch_after_hours_log_email(target_call, advisor, payload.message)

        return ReceptionistChatResponse(reply=reply, call=target_call)


@router.post("/email-reply", response_model=CallRecord)
def receive_advisor_email_reply(payload: AdvisorEmailReplyInput) -> CallRecord:
    """Webhook / relay endpoint when an Annuva Homes advisor replies from email."""
    target_call = _find_or_load_session(payload.call_id)
    if not target_call:
        raise HTTPException(status_code=404, detail="Session not found")

    advisor = target_call.assigned_advisor or _pick_advisor(target_call.category)
    cleaned_text = clean_email_reply(payload.raw_email_body)
    now = store.now_iso()

    if re.search(r"(#ai|#done|hand\s*back\s*to\s*ai|unavailable\s*now)", cleaned_text, re.IGNORECASE):
        cleaned_without_tag = re.sub(
            r"(#ai|#done|hand\s*back\s*to\s*ai)", "", cleaned_text, flags=re.IGNORECASE
        ).strip()
        if cleaned_without_tag:
            target_call.messages.append(
                SessionMessage(
                    id=store.next_msg_id(),
                    sender_type="human",
                    sender_name=advisor.name,
                    content=cleaned_without_tag,
                    timestamp=now,
                )
            )
            target_call.transcript += f"\n\n{advisor.name}: {cleaned_without_tag}"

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
        _persist_session(target_call)
        return target_call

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
    _persist_session(target_call)
    return target_call


@router.post("/{call_id}/return-to-ai", response_model=CallRecord)
def return_session_to_ai(call_id: str) -> CallRecord:
    """Explicitly return control from human advisor back to the AI receptionist."""
    target_call = _find_or_load_session(call_id)
    if not target_call:
        raise HTTPException(status_code=404, detail="Session not found")

    advisor_name = (
        target_call.assigned_advisor.name
        if target_call.assigned_advisor
        else "Our advisor"
    )
    target_call.handler = "ai"
    now = store.now_iso()
    return_msg = (
        f"{advisor_name} is currently unavailable, so I'm stepping back in to continue helping you."
    )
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
    _persist_session(target_call)
    return target_call