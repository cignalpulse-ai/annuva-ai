from fastapi import APIRouter, HTTPException
from app.db import get_session_from_db, save_session_and_messages
from app.models import CallRecord, CallStatusUpdate, InboundCallInput
from app.services.triage import classify_category, classify_urgency
from app.store import CALLS, next_call_id, now_iso

router = APIRouter(prefix="/api/calls", tags=["calls"])


def _find_call(call_id: str) -> CallRecord | None:
    existing = next((c for c in CALLS if c.id == call_id), None)
    if existing:
        return existing
    loaded = get_session_from_db(call_id)
    if loaded:
        CALLS.insert(0, loaded)
    return loaded


@router.get("", response_model=list[CallRecord])
def list_calls() -> list[CallRecord]:
    return CALLS


@router.post("", response_model=CallRecord, status_code=201)
def create_call(payload: InboundCallInput) -> CallRecord:
    urgency = payload.urgency or classify_urgency(payload.issue_summary)
    category = payload.category or classify_category(payload.issue_summary)
    transcript = payload.transcript or (
        f"Receptionist: Thank you for calling. How may I assist you today?\n\n"
        f"Caller ({payload.caller_name}): {payload.issue_summary}\n\n"
        f"Receptionist: Thank you, {payload.caller_name}. I have logged your {category.lower()} request for {payload.service_address}."
    )
    record = CallRecord(
        id=next_call_id(),
        caller_name=payload.caller_name,
        caller_phone=payload.caller_phone,
        service_address=payload.service_address,
        issue_summary=payload.issue_summary,
        category=category,
        urgency=urgency,
        status="new",
        transcript=transcript,
        created_at=now_iso(),
    )
    CALLS.insert(0, record)
    save_session_and_messages(record)
    return record


@router.patch("/{call_id}/status", response_model=CallRecord)
def update_status(call_id: str, body: CallStatusUpdate) -> CallRecord:
    call = _find_call(call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    call.status = body.status
    save_session_and_messages(call)
    return call