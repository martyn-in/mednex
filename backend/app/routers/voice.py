"""Voice-to-text patient chief complaint transcription via Groq Whisper & optional cleanup."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
import httpx

from backend.app.auth import require_roles
from backend.app.config import settings
from backend.app.models import UserAccount
from ml.text_features import detect_complaint_languages

router = APIRouter(prefix="/api/voice", tags=["Voice Intake"])

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB safety limit


@router.post("/transcribe")
async def transcribe_chief_complaint(
    audio: UploadFile = File(...),
    user: UserAccount = Depends(require_roles(["nurse", "doctor", "admin"])),
):
    """
    Transcribe patient speech (English, Hindi, Telugu, Tamil, Bengali, Marathi, Hinglish)
    using Groq Whisper API without diagnosing or prescribing.
    """
    if not settings.GROQ_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="Voice transcription service is not configured (missing GROQ_API_KEY on server).",
        )

    raw_bytes = await audio.read()
    if not raw_bytes:
        raise HTTPException(status_code=422, detail="Recorded audio file is empty.")
    if len(raw_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio recording exceeds 10 MB limit.")

    filename = audio.filename or "complaint.webm"
    content_type = audio.content_type or "audio/webm"

    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            stt_resp = await client.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                data={
                    "model": settings.GROQ_STT_MODEL,
                    "prompt": "OPD hospital patient chief complaint in English, Hindi, Hinglish, Telugu, Tamil, Bengali, or Marathi.",
                },
                files={"file": (filename, raw_bytes, content_type)},
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Groq speech service unreachable: {exc}") from exc

    if stt_resp.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail=f"Groq speech transcription failed ({stt_resp.status_code}).",
        )

    raw_transcript = (stt_resp.json().get("text") or "").strip()
    if not raw_transcript:
        raise HTTPException(status_code=422, detail="No intelligible speech detected in recording.")

    formatted_complaint = raw_transcript
    if settings.GROQ_TEXT_MODEL and len(raw_transcript.split()) >= 4:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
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
                                    "You clean spoken hospital OPD patient speech into a single concise chief complaint line "
                                    "(preserve exact symptoms, severity, duration, and original medical terms without diagnosing, "
                                    "prescribing, or adding unstated symptoms). Reply with ONLY the chief complaint text."
                                ),
                            },
                            {"role": "user", "content": raw_transcript},
                        ],
                        "temperature": 0.1,
                        "max_completion_tokens": 220,
                    },
                )
            if chat_resp.status_code == 200:
                candidate = (
                    (chat_resp.json().get("choices") or [{}])[0]
                    .get("message", {})
                    .get("content", "")
                    .strip()
                )
                if candidate and len(candidate) >= 3:
                    formatted_complaint = candidate
        except httpx.HTTPError:
            pass

    return {
        "transcript": formatted_complaint,
        "raw_transcript": raw_transcript,
        "detected_languages": detect_complaint_languages(formatted_complaint),
        "stt_model": settings.GROQ_STT_MODEL,
        "text_model": settings.GROQ_TEXT_MODEL,
        "actor": user.username,
    }
