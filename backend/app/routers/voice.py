"""Voice-to-text patient chief complaint transcription via fast Groq Whisper & 7-language OPD voice normalizer."""

from __future__ import annotations

from contextlib import asynccontextmanager
import logging
from pathlib import Path
import re
import time
from typing import AsyncIterator, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
import httpx

logger = logging.getLogger(__name__)

from backend.app.auth import require_roles
from backend.app.config import settings
from backend.app.models import UserAccount
from ml.text_features import detect_complaint_languages
from ml.voice_normalizer import (
    _polish_complaint_casing,
    get_whisper_prompt,
    is_silence_hallucination,
    normalize_voice_transcript,
)

router = APIRouter(prefix="/api/voice", tags=["Voice Intake"])

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB safety limit
MIN_AUDIO_BYTES = 44  # Minimum valid container/header size (e.g., WAV header is 44 bytes)
UPLOAD_CHUNK_BYTES = 64 * 1024  # 64 KB bounded stream chunks
ALLOWED_VOICE_LANGS = {"auto", "en", "hi", "te", "ta", "bn", "mr"}
INDIC_ACCURACY_LANGS = {"te", "ta", "bn", "mr"}
ALLOWED_AUDIO_EXTENSIONS = {
    ".webm", ".m4a", ".mp4", ".mp3", ".mpeg", ".mpga", ".wav", ".ogg", ".oga", ".flac", ".aac"
}
ALLOWED_MIME_EXACT = {"video/webm", "video/mp4", "application/ogg"}

_ORIGINAL_ASYNC_CLIENT = httpx.AsyncClient
_POOLED_GROQ_CLIENT: Optional[httpx.AsyncClient] = None

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_AADHAAR_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d{1,3}[\s-]?)?(?:\d[\s-]?){10,12}(?!\d)")
_PID_RE = re.compile(r"\b(?:MNX|OPD|MRN)[-_]?[A-Z0-9-]{3,}\b", re.IGNORECASE)
_SPOKEN_NAME_RE = re.compile(
    r"\b(?:my name is|patient name is|mera naam)\s+[A-Za-z]+(?:\s+[A-Za-z]+){0,2}\b",
    re.IGNORECASE,
)
_THINK_TAG_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


@asynccontextmanager
async def _groq_client() -> AsyncIterator[httpx.AsyncClient]:
    """Reuse a persistent HTTP keep-alive client in production while respecting test monkeypatches."""
    global _POOLED_GROQ_CLIENT
    if httpx.AsyncClient is not _ORIGINAL_ASYNC_CLIENT:
        async with httpx.AsyncClient(timeout=20.0) as client:
            yield client
        return
    if _POOLED_GROQ_CLIENT is None or _POOLED_GROQ_CLIENT.is_closed:
        _POOLED_GROQ_CLIENT = httpx.AsyncClient(
            timeout=httpx.Timeout(20.0, connect=5.0),
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10, keepalive_expiry=60.0),
        )
    yield _POOLED_GROQ_CLIENT


def scrub_pii_for_llm(text: str) -> str:
    """Scrub direct personal identifiers (phone, email, IDs, spoken name) before outbound LLM call."""
    if not text:
        return ""
    scrubbed = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    scrubbed = _AADHAAR_RE.sub("[REDACTED_ID]", scrubbed)
    scrubbed = _PHONE_RE.sub("[REDACTED_PHONE]", scrubbed)
    scrubbed = _PID_RE.sub("[REDACTED_PID]", scrubbed)
    scrubbed = _SPOKEN_NAME_RE.sub("[REDACTED_NAME]", scrubbed)
    return re.sub(r"\s+", " ", scrubbed).strip()


def _validate_audio_upload(filename: str, content_type: str, raw_bytes: bytes) -> tuple[str, str]:
    clean_name = Path(filename or "complaint.webm").name or "complaint.webm"
    ext = Path(clean_name).suffix.lower()
    mime = (content_type or "").split(";", 1)[0].strip().lower()

    if ext and ext not in ALLOWED_AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported audio file extension '{ext}'. Upload webm, m4a, mp3, wav, ogg, or flac.",
        )

    mime_ok = (
        mime.startswith("audio/")
        or mime in ALLOWED_MIME_EXACT
        or (mime in ("", "application/octet-stream") and ext in ALLOWED_AUDIO_EXTENSIONS)
    )
    if not mime_ok:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid media type '{mime or 'unknown'}'. Expected an audio recording.",
        )

    if len(raw_bytes) < MIN_AUDIO_BYTES:
        raise HTTPException(status_code=422, detail="Audio file is empty or corrupt.")
    if len(raw_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio recording exceeds 10 MB limit.")

    return clean_name, (mime if mime else "audio/webm")


async def _read_audio_bounded(upload: UploadFile, max_bytes: int) -> bytes:
    """Read uploaded audio in 64 KB chunks and abort immediately with HTTP 413 on overflow."""
    buf = bytearray()
    while True:
        chunk = await upload.read(UPLOAD_CHUNK_BYTES)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > max_bytes:
            buf.clear()
            raise HTTPException(status_code=413, detail="Audio recording exceeds 10 MB limit.")
    return bytes(buf)


@router.post("/transcribe")
async def transcribe_chief_complaint(
    audio: UploadFile = File(...),
    language: str = Form("auto"),
    user: UserAccount = Depends(require_roles(["nurse", "doctor", "admin"])),
):
    """
    Fast, proficient multilingual voice-to-complaint transcription across English, Hindi,
    Hinglish, Telugu, Tamil, Bengali, and Marathi:
    - Language-aware Groq Whisper routing (`whisper-large-v3-turbo` / `whisper-large-v3`)
    - Pooled persistent HTTP keep-alive connection
    - Local v2 7-language OPD domain model + fast-path bypass (0ms LLM overhead on clean short phrases)
    - Fast `qwen/qwen3.8-27b` PII-scrubbed cleanup only on longer / mixed-script utterances
    """
    t0 = time.perf_counter()
    raw_bytes = await _read_audio_bounded(audio, MAX_AUDIO_BYTES)
    filename, content_type = _validate_audio_upload(audio.filename or "complaint.webm", audio.content_type or "", raw_bytes)

    if not settings.GROQ_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="Voice transcription service is not configured (missing GROQ_API_KEY on server).",
        )

    lang_code = (language or "auto").strip().lower()
    if lang_code not in ALLOWED_VOICE_LANGS:
        lang_code = "auto"

    primary_stt_model = (
        settings.GROQ_STT_INDIC_MODEL
        if lang_code in INDIC_ACCURACY_LANGS and settings.GROQ_STT_INDIC_MODEL
        else settings.GROQ_STT_MODEL
    )

    whisper_data = {
        "model": primary_stt_model,
        "temperature": "0",
        "prompt": get_whisper_prompt(lang_code),
    }
    if lang_code != "auto":
        whisper_data["language"] = lang_code

    stt_resp = None
    used_stt_model = primary_stt_model
    used_llm = False

    async with _groq_client() as client:
        try:
            stt_resp = await client.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                data=whisper_data,
                files={"file": (filename, raw_bytes, content_type)},
            )
            if stt_resp.status_code != 200 and primary_stt_model != settings.GROQ_STT_MODEL:
                fallback_data = {**whisper_data, "model": settings.GROQ_STT_MODEL}
                used_stt_model = settings.GROQ_STT_MODEL
                stt_resp = await client.post(
                    "https://api.groq.com/openai/v1/audio/transcriptions",
                    headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                    data=fallback_data,
                    files={"file": (filename, raw_bytes, content_type)},
                )
        except httpx.HTTPError as exc:
            logger.exception("Groq speech service request failed")
            raise HTTPException(
                status_code=502,
                detail="Voice transcription service is temporarily unreachable.",
            ) from exc

        if stt_resp.status_code != 200:
            logger.error("Groq speech transcription returned status %s", stt_resp.status_code)
            raise HTTPException(
                status_code=502,
                detail="Voice transcription service failed. Please retry.",
            )

        raw_transcript = (stt_resp.json().get("text") or "").strip()
        if not raw_transcript or is_silence_hallucination(raw_transcript):
            raise HTTPException(status_code=422, detail="No intelligible speech detected in recording.")

        # Stage 1: Trained 7-language local OPD voice domain model & phonetic normalizer
        local_norm = normalize_voice_transcript(raw_transcript, language=lang_code)
        local_text = local_norm["text"] or raw_transcript

        # F-07 Privacy Redaction: Scrub PII before sending text to external Groq LLM
        scrubbed_text = scrub_pii_for_llm(local_text)
        pii_scrubbed = scrubbed_text != local_text
        formatted_complaint = scrubbed_text or local_text

        # Stage 2: Fast LLM clinical typo polish only when local normalizer flags longer/mixed-script speech
        word_count = len(formatted_complaint.split())
        should_call_llm = bool(
            settings.GROQ_TEXT_MODEL
            and not local_norm.get("fast_path_ready", False)
            and word_count >= 3
        )
        if should_call_llm:
            try:
                chat_resp = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": settings.GROQ_TEXT_MODEL,
                        "messages": [
                            {
                                "role": "system",
                                "content": (
                                    "You are an Indian hospital OPD medical scribe. Clean ONLY ASR spelling/phonetic errors across "
                                    "English, Hindi, Hinglish, Telugu, Tamil, Bengali, and Marathi chief complaints (e.g. fever, high fever, "
                                    "chills, tez bukhar, बुखार, jwaram, జ్వరం, kaichal, காய்ச்சல், jwor, জ্বর, taap, ताप, chest pain, breathlessness). "
                                    "Preserve EVERY stated symptom, severity, duration, language script/choice, and negation faithfully. "
                                    "Never diagnose, prescribe, translate away user symptoms, or add unstated words. Reply ONLY with the cleaned text."
                                ),
                            },
                            {"role": "user", "content": formatted_complaint},
                        ],
                        "temperature": 0.0,
                        "max_completion_tokens": 140,
                    },
                )
                if chat_resp.status_code == 200:
                    used_llm = True
                    raw_cand = (
                        (chat_resp.json().get("choices") or [{}])[0]
                        .get("message", {})
                        .get("content", "")
                    )
                    candidate = _THINK_TAG_RE.sub("", raw_cand).strip()
                    candidate = re.sub(r'^["\']+|["\']+$', "", candidate).strip()
                    if candidate.endswith(".") and not candidate.endswith("..."):
                        candidate = candidate[:-1].strip()
                    if candidate and 2 <= len(candidate) <= max(len(formatted_complaint) * 2 + 40, 140):
                        if "high fever" in formatted_complaint.lower() and "fever" in candidate.lower() and "high" not in candidate.lower():
                            candidate = formatted_complaint
                        formatted_complaint = _polish_complaint_casing(candidate)
            except httpx.HTTPError:
                pass

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    return {
        "transcript": formatted_complaint,
        "raw_transcript": scrubbed_text if pii_scrubbed else raw_transcript,
        "local_normalized_transcript": formatted_complaint if pii_scrubbed else local_text,
        "pii_scrubbed": pii_scrubbed,
        "correction_applied": formatted_complaint.lower() != raw_transcript.rstrip(".").lower(),
        "voice_model_version": local_norm.get("voice_model_version"),
        "normalization_method": local_norm.get("method"),
        "detected_languages": detect_complaint_languages(formatted_complaint),
        "stt_model": used_stt_model,
        "text_model": settings.GROQ_TEXT_MODEL if used_llm else "local_fast_path",
        "used_llm": used_llm,
        "processing_ms": elapsed_ms,
        "language_hint": lang_code,
        "actor": user.username,
    }
