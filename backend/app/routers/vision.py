"""In-memory visual observation check for patient intake via Groq multimodal vision API.

Privacy & Safety guarantees:
- Requires explicit patient/guardian consent before processing; records text-only consent audit log.
- Images are processed strictly in memory and discarded immediately (never saved to SQLite, Convex, Blob, or logs).
- No face recognition or identity matching. Patient name and code are never accepted or sent to Groq.
- Outputs only clinician-reviewable observable signs from a fixed allowlist mapped to existing red-flag codes.
- Enforces anti-diagnosis / anti-medication rules in BOTH the system prompt and server-side sanitizer.
"""

from __future__ import annotations

import base64
from contextlib import asynccontextmanager
import json
from pathlib import Path
import re
import time
from typing import AsyncIterator, List, Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
import httpx
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from backend.app.auth import require_roles
from backend.app.config import settings
from backend.app.database import get_db
from backend.app.models import AuditLog, UserAccount
from backend.app.visual_safety import ALLOWED_VISUAL_SIGNS, sanitize_visual_evidence

router = APIRouter(prefix="/api/vision", tags=["Visual Check"])

MAX_IMAGES = 4
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB per image
MIN_IMAGE_BYTES = 16
UPLOAD_CHUNK_BYTES = 64 * 1024  # 64 KB bounded stream chunks

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_IMAGE_MIMES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}

_ORIGINAL_ASYNC_CLIENT = httpx.AsyncClient
_POOLED_VISION_CLIENT: Optional[httpx.AsyncClient] = None
_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)

_ALLOWED_SIGNS_LIST = ", ".join(ALLOWED_VISUAL_SIGNS.keys())
_SYSTEM_PROMPT = (
    "You are a hospital OPD visual observation helper assisting a triage clinician. "
    "Examine the provided intake photo(s) or video frame(s) and report ONLY clearly VISIBLE physical signs "
    "from this fixed allowlist: "
    f"[{_ALLOWED_SIGNS_LIST}]. "
    "HARD RULES:\n"
    "1. NEVER output any diagnosis, disease name, injury name like fracture/stroke/sepsis, medication, dosage, or treatment.\n"
    "2. Report ONLY what is directly visible in plain neutral language (max 15 words per evidence line).\n"
    "3. Do NOT identify the person or describe identity/race/face recognition features.\n"
    "4. If the image is blurry, too dark, obstructed, or does not clearly show a person, set image_quality to "
    "\"poor\" or \"no_person\" and return an empty observations array [].\n"
    "5. If unsure, omit the sign rather than guessing.\n"
    "6. Also include a short neutral 'visible_summary' (max 18 words) describing the main visible reason/appearance "
    "in plain non-diagnostic words if image_quality is 'good' (leave empty string '' if blurry, dark, or no_person).\n"
    "7. Reply ONLY with strict valid JSON in this exact format:\n"
    '{"observations":[{"sign":"<one allowlisted key>","confidence":0.0,"evidence":"<short visible description>"}],'
    '"visible_summary":"<short neutral visible appearance or empty string>","image_quality":"good|poor|no_person"}'
)


class _RawObservation(BaseModel):
    sign: str = Field(..., min_length=1, max_length=64)
    confidence: float = Field(..., ge=0.0, le=1.0)
    evidence: str = Field(default="", max_length=300)


class _RawVisionPayload(BaseModel):
    observations: List[_RawObservation] = Field(default_factory=list, max_length=20)
    visible_summary: str = Field(default="", max_length=260)
    image_quality: Literal["good", "poor", "no_person"] = "poor"


@asynccontextmanager
async def _groq_client() -> AsyncIterator[httpx.AsyncClient]:
    """Reuse a persistent HTTP keep-alive client in production while respecting test monkeypatches."""
    global _POOLED_VISION_CLIENT
    if httpx.AsyncClient is not _ORIGINAL_ASYNC_CLIENT:
        async with httpx.AsyncClient(timeout=25.0) as client:
            yield client
        return
    if _POOLED_VISION_CLIENT is None or _POOLED_VISION_CLIENT.is_closed:
        _POOLED_VISION_CLIENT = httpx.AsyncClient(
            timeout=httpx.Timeout(25.0, connect=5.0),
            limits=httpx.Limits(max_connections=16, max_keepalive_connections=8, keepalive_expiry=60.0),
        )
    yield _POOLED_VISION_CLIENT


def _detect_verified_image_mime(raw_bytes: bytes) -> Optional[str]:
    """Inspect magic bytes to confirm actual JPEG, PNG, or WebP image payload."""
    if raw_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP":
        return "image/webp"
    return None


def _validate_image_upload(filename: str, content_type: str, raw_bytes: bytes) -> str:
    if len(raw_bytes) < MIN_IMAGE_BYTES:
        raise HTTPException(status_code=422, detail="Uploaded image file is empty or corrupt.")
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Each image must be 5 MB or smaller.")

    clean_name = Path(filename or "frame.jpg").name
    ext = Path(clean_name).suffix.lower()
    mime = (content_type or "").split(";", 1)[0].strip().lower()

    if ext and ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported image extension '{ext}'. Upload JPEG, PNG, or WebP images only (no raw video).",
        )
    if mime and mime not in ALLOWED_IMAGE_MIMES and mime != "application/octet-stream":
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported media type '{mime}'. Expected JPEG, PNG, or WebP image.",
        )

    verified_mime = _detect_verified_image_mime(raw_bytes)
    if not verified_mime:
        raise HTTPException(
            status_code=422,
            detail="Uploaded file bytes are not a valid JPEG, PNG, or WebP image.",
        )
    return verified_mime


def _parse_model_json(raw_text: str) -> _RawVisionPayload:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE | re.DOTALL).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        match = _JSON_BLOCK_RE.search(text)
        if not match:
            raise HTTPException(status_code=503, detail="Visual check model returned unreadable output.")
        try:
            parsed = json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=503, detail="Visual check model returned unreadable output.") from exc

    try:
        return _RawVisionPayload.model_validate(parsed)
    except ValidationError as exc:
        raise HTTPException(status_code=503, detail="Visual check model returned an unexpected schema.") from exc


async def _read_upload_bounded(upload: UploadFile, max_bytes: int) -> bytes:
    """Read an upload stream in 64 KB chunks and abort immediately with HTTP 413 on overflow."""
    buf = bytearray()
    while True:
        chunk = await upload.read(UPLOAD_CHUNK_BYTES)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > max_bytes:
            buf.clear()
            raise HTTPException(status_code=413, detail="Each image must be 5 MB or smaller.")
    return bytes(buf)


@router.post("/assess")
async def assess_visual_check(
    images: List[UploadFile] = File(...),
    consent_confirmed: bool = Form(False),
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["nurse", "doctor"])),
):
    """
    Analyze 1–4 in-memory intake images (or browser-extracted video frames) for observable urgency signs.
    No patient identifiers are accepted or sent to Groq; no images are stored or logged.
    """
    t0 = time.perf_counter()

    if not consent_confirmed:
        raise HTTPException(
            status_code=422,
            detail="Patient (or guardian) consent must be confirmed before running visual check.",
        )
    if not images:
        raise HTTPException(status_code=422, detail="At least one image is required.")
    if len(images) > MAX_IMAGES:
        raise HTTPException(status_code=422, detail=f"A maximum of {MAX_IMAGES} images can be checked at once.")

    verified_frames: List[tuple[str, str]] = []
    for upload in images:
        raw_bytes = await _read_upload_bounded(upload, MAX_IMAGE_BYTES)
        try:
            verified_mime = _validate_image_upload(
                upload.filename or "frame.jpg",
                upload.content_type or "",
                raw_bytes,
            )
            encoded = base64.b64encode(raw_bytes).decode("ascii")
            verified_frames.append((verified_mime, encoded))
        finally:
            raw_bytes = b""

    if not settings.GEMINI_API_KEY and not settings.GROQ_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="Visual check service is not configured (missing GEMINI_API_KEY / GROQ_API_KEY on server). You can continue intake normally.",
        )

    raw_content = ""
    used_provider = "gemini" if settings.GEMINI_API_KEY else "groq"

    async def _call_groq(client: httpx.AsyncClient) -> str:
        user_content: List[dict] = [
            {
                "type": "text",
                "text": (
                    f"Review these {len(verified_frames)} anonymized intake image(s) for visible urgency signs only. "
                    "Return strict JSON."
                ),
            }
        ]
        for mime, b64 in verified_frames:
            user_content.append({
                "type": "image_url",
                "image_url": {"url": f"data:{mime};base64,{b64}"},
            })
        try:
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.GROQ_VISION_MODEL,
                    "messages": [
                        {"role": "system", "content": _SYSTEM_PROMPT},
                        {"role": "user", "content": user_content},
                    ],
                    "temperature": 0.0,
                    "max_completion_tokens": 350,
                    "response_format": {"type": "json_object"},
                },
            )
        finally:
            user_content.clear()
        if resp.status_code != 200:
            raise HTTPException(
                status_code=503,
                detail="Visual check service unavailable. Continue intake normally.",
            )
        return (
            (resp.json().get("choices") or [{}])[0]
            .get("message", {})
            .get("content", "")
        )

    async with _groq_client() as client:
        try:
            if settings.GEMINI_API_KEY:
                parts: List[dict] = [
                    {
                        "text": (
                            f"Review these {len(verified_frames)} anonymized intake image(s) for visible urgency signs only. "
                            "Return strict JSON."
                        )
                    }
                ]
                for mime, b64 in verified_frames:
                    parts.append({"inlineData": {"mimeType": mime, "data": b64}})

                gemini_failed = False
                try:
                    resp = await client.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_VISION_MODEL}:generateContent",
                        headers={
                            "x-goog-api-key": settings.GEMINI_API_KEY,
                            "Content-Type": "application/json",
                        },
                        json={
                            "systemInstruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
                            "contents": [{"parts": parts}],
                            "generationConfig": {
                                "temperature": 0.0,
                                "maxOutputTokens": 450,
                                "responseMimeType": "application/json",
                            },
                        },
                    )
                    if resp.status_code != 200:
                        gemini_failed = True
                    else:
                        candidates = resp.json().get("candidates") or []
                        content_parts = (candidates[0].get("content") or {}).get("parts") or [] if candidates else []
                        raw_content = "".join(str(p.get("text") or "") for p in content_parts)
                except (httpx.HTTPError, TimeoutError):
                    gemini_failed = True
                finally:
                    parts.clear()

                if gemini_failed:
                    if settings.GROQ_API_KEY:
                        used_provider = "groq"
                        raw_content = await _call_groq(client)
                    else:
                        raise HTTPException(
                            status_code=503,
                            detail="Visual check service unavailable. Continue intake normally.",
                        )
            else:
                raw_content = await _call_groq(client)
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=503,
                detail="Visual check service is temporarily unreachable. Continue intake normally.",
            ) from exc
        finally:
            # Drop base64 payloads from memory as soon as request completes
            verified_frames.clear()

    parsed = _parse_model_json(raw_content)

    # Filter strictly against allowlist + sanitize diagnosis/medication terms
    observations = []
    seen_signs = set()
    any_redacted = False
    if parsed.image_quality == "good":
        for obs in parsed.observations:
            sign_key = obs.sign.strip().lower()
            if sign_key not in ALLOWED_VISUAL_SIGNS or sign_key in seen_signs:
                continue
            seen_signs.add(sign_key)
            spec = ALLOWED_VISUAL_SIGNS[sign_key]
            clean_ev, was_redacted = sanitize_visual_evidence(obs.evidence, sign_key=sign_key)
            any_redacted = any_redacted or was_redacted
            observations.append({
                "sign": sign_key,
                "label": spec["label"],
                "red_flag_code": spec["red_flag_code"],
                "confidence": round(float(obs.confidence), 4),
                "evidence": clean_ev,
                "sanitized": was_redacted,
            })

    complaint_suggestion = ""
    if parsed.image_quality == "good":
        if observations:
            complaint_suggestion = "; ".join(
                dict.fromkeys(o["evidence"].rstrip(".") for o in observations if o["evidence"])
            )
        elif parsed.visible_summary.strip():
            clean_sum, sum_redacted = sanitize_visual_evidence(parsed.visible_summary, sign_key=None)
            any_redacted = any_redacted or sum_redacted
            # Only use sanitized summary when it wasn't reduced to the generic fallback
            if clean_sum and "clinician confirmation required" not in clean_sum.lower():
                complaint_suggestion = clean_sum

    no_reliable = parsed.image_quality != "good" or len(observations) == 0
    message = (
        "No reliable observation — image was blurry, dark, or did not clearly show a person."
        if parsed.image_quality != "good"
        else (
            "No reliable observation — no allowlisted urgency signs were clearly visible."
            if not observations
            else "Visual observations only, not a diagnosis. Confirm before use."
        )
    )

    # Record consent & summary ONLY (zero image bytes, zero base64, zero patient identifiers)
    db.add(
        AuditLog(
            actor_username=user.username,
            actor_role=user.role,
            action="visual_check_consent",
            entity_type="visual_check",
            entity_id="intake",
            after_state={
                "consent_confirmed": True,
                "image_count": len(images),
                "image_quality": parsed.image_quality,
                "candidate_signs": [o["sign"] for o in observations],
                "redacted_terms": any_redacted,
            },
            details=(
                f"Patient/guardian visual check consent recorded by {user.username}; "
                f"processed {len(images)} in-memory image(s) (quality={parsed.image_quality}, "
                f"candidates={len(observations)}). Images discarded immediately."
            ),
        )
    )
    db.commit()

    return {
        "banner": "Visual observations only, not a diagnosis. Confirm before use.",
        "image_quality": parsed.image_quality,
        "no_reliable_observation": no_reliable,
        "message": message,
        "observations": observations,
        "complaint_suggestion": complaint_suggestion,
        "sanitized": any_redacted,
        "images_retained": False,
        "provider": used_provider,
        "processing_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }
