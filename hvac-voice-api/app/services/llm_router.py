import base64
import logging
import os
import httpx

logger = logging.getLogger("uvicorn.error")


def _format_exc(exc: Exception) -> str:
    detail = repr(exc)
    if isinstance(exc, httpx.HTTPStatusError) and exc.response is not None:
        body = (exc.response.text or "").strip().replace("\n", " ")[:300]
        if body:
            detail = f"{detail} | response={body}"
    return detail


async def _call_gemini(
    messages: list[dict[str, str]],
    image_bytes: bytes | None = None,
    image_mime: str = "image/jpeg",
) -> str | None:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    system_chunks: list[str] = []
    contents: list[dict] = []

    for msg in messages:
        role = msg.get("role", "user")
        text = (msg.get("content") or "").strip()
        if not text:
            continue
        if role == "system":
            system_chunks.append(text)
        else:
            gemini_role = "model" if role == "assistant" else "user"
            contents.append({"role": gemini_role, "parts": [{"text": text}]})

    if image_bytes:
        b64 = base64.b64encode(image_bytes).decode("utf-8")
        image_part = {"inline_data": {"mime_type": image_mime, "data": b64}}
        if contents and contents[-1]["role"] == "user":
            contents[-1]["parts"].append(image_part)
        else:
            contents.append({"role": "user", "parts": [image_part]})

    payload: dict = {"contents": contents}
    if system_chunks:
        payload["system_instruction"] = {"parts": [{"text": "\n\n".join(system_chunks)}]}

    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(
                url,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                return None
            parts = candidates[0].get("content", {}).get("parts") or []
            text = "".join(p.get("text", "") for p in parts).strip()
            return text or None
    except Exception as exc:
        logger.warning("Gemini API fallback triggered: %s", _format_exc(exc))
        return None


async def _call_groq(messages: list[dict[str, str]]) -> str | None:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        return None

    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b").strip()
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": messages,
                    "temperature": 0.4,
                },
            )
            resp.raise_for_status()
            choices = resp.json().get("choices") or []
            if not choices:
                return None
            return (choices[0].get("message", {}).get("content") or "").strip() or None
    except Exception as exc:
        logger.warning("Groq API fallback triggered: %s", _format_exc(exc))
        return None


async def _call_ollama(
    messages: list[dict[str, str]],
    image_bytes: bytes | None = None,
) -> str | None:
    ollama_url = os.getenv("OLLAMA_BASE_URL", "").strip()
    if not ollama_url:
        return None

    model = (
        os.getenv("OLLAMA_VISION_MODEL", "qwen3-vl:4b").strip()
        if image_bytes
        else os.getenv("OLLAMA_MODEL", "llama3.2").strip()
    )

    payload_messages = [dict(m) for m in messages]
    if image_bytes:
        b64 = base64.b64encode(image_bytes).decode("utf-8")
        if payload_messages and payload_messages[-1]["role"] == "user":
            payload_messages[-1]["images"] = [b64]
        else:
            payload_messages.append({"role": "user", "content": "", "images": [b64]})

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{ollama_url.rstrip('/')}/api/chat",
                json={"model": model, "messages": payload_messages, "stream": False},
            )
            resp.raise_for_status()
            return (resp.json().get("message", {}).get("content") or "").strip() or None
    except Exception as exc:
        logger.warning("Ollama fallback triggered: %s", _format_exc(exc))
        return None


async def generate_ai_reply(
    messages: list[dict[str, str]],
    image_bytes: bytes | None = None,
    image_mime: str = "image/jpeg",
) -> str | None:
    """Try configured cloud/local providers in order."""
    order = [
        p.strip().lower()
        for p in os.getenv("LLM_PROVIDER_ORDER", "gemini,groq,ollama").split(",")
        if p.strip()
    ]

    for provider in order:
        if provider == "gemini":
            result = await _call_gemini(messages, image_bytes=image_bytes, image_mime=image_mime)
            if result:
                return result
        elif provider == "groq" and not image_bytes:
            result = await _call_groq(messages)
            if result:
                return result
        elif provider == "ollama":
            result = await _call_ollama(messages, image_bytes=image_bytes)
            if result:
                return result

    return None