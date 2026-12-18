"""Voice-to-text patient chief complaint transcription via Groq Whisper & trained OPD voice normalizer."""

from __future__ import annotations

import re
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
import httpx

from backend.app.auth import require_roles
from backend.app.config import settings
from backend.app.models import UserAccount
from ml.text_features import detect_complaint_languages
from ml.voice_normalizer import OPD_WHISPER_PROMPT, _polish_complaint_casing, get_whisper_prompt, normalize_voice_transcript

router = APIRouter(prefix="/api/voice", tags=["Voice Intake"])

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB safety limit
ALLOWED_VOICE_LANGS = {"auto", "en", "hi", "te", "ta", "bn", "mr"}
SILENCE_HALLUCINATIONS = {
    "thank you",
    "thank you.",
    "thanks for watching",
    "thanks for watching.",
    "subscribe",
    "you",
    "...",
}


@router.post("/transcribe")
async def transcribe_chief_complaint(
    audio: UploadFile = File(...),
    language: str = Form("auto"),
    user: UserAccount = Depends(require_roles(["nurse", "doctor", "admin"])),
):
    """
    Transcribe patient speech (English, Hindi, Hinglish, Telugu, Tamil, Bengali, Marathi)
    using Groq Whisper conditioned on OPD vocabulary, our trained OPD voice domain model,
    and clinical-safe normalization without diagnosing or prescribing.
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

    lang_code = (language or "auto").strip().lower()
    if lang_code not in ALLOWED_VOICE_LANGS:
        lang_code = "auto"

    filename = audio.filename or "complaint.webm"
    content_type = audio.content_type or "audio/webm"

    whisper_data = {
        "model": settings.GROQ_STT_MODEL,
        "temperature": "0",
        "prompt": get_whisper_prompt(lang_code),
    }
    if lang_code != "auto":
        whisper_data["language"] = lang_code

    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            stt_resp = await client.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                data=whisper_data,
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
    if not raw_transcript or raw_transcript.lower() in SILENCE_HALLUCINATIONS:
        raise HTTPException(status_code=422, detail="No intelligible speech detected in recording.")

    # Stage 1: Trained local OPD voice domain model & phonetic fever/multilingual normalizer
    local_norm = normalize_voice_transcript(raw_transcript)
    local_text = local_norm["text"] or raw_transcript
    formatted_complaint = local_text

    # Stage 2: Groq LLM clinical transcription cleanup on multi-word phrases while preserving exact symptoms
    word_count = len(local_text.split())
    if settings.GROQ_TEXT_MODEL and (word_count >= 2 or local_norm["correction_applied"]):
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
                                    "You are an Indian OPD medical scribe cleaning raw voice-to-text transcripts into exact, concise chief complaint text. "
                                    "Focus on accurate Indian-accented English, Hindi, Hinglish, and Telugu symptom phrasing (especially fever, high fever, chills, "
                                    "body ache, bukhar, tez bukhar, बुखार, तेज़ बुखार, jwaram, chest pain, breathing difficulty). "
                                    "Preserve EVERY stated symptom, severity ('high fever' vs 'fever'), duration ('since yesterday', 'for 3 days'), and negation without dropping time phrases, diagnosing, prescribing, or inventing unstated symptoms. "
                                    "If the input is already a short clean complaint like 'Fever' or 'High fever', return it cleanly without trailing periods. "
                                    "Reply with ONLY the cleaned chief complaint text."
                                ),
                            },
                            {"role": "user", "content": local_text},
                        ],
                        "temperature": 0.05,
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
                # Strip accidental markdown quotes or trailing single period
                candidate = re.sub(r'^["\']+|["\']+$', "", candidate).strip()
                if candidate.endswith(".") and not candidate.endswith("..."):
                    candidate = candidate[:-1].strip()
                # Guard against hallucinated long text or dropped fever severity
                if candidate and 2 <= len(candidate) <= max(len(local_text) * 2 + 40, 120):
                    if "high fever" in local_text.lower() and "fever" in candidate.lower() and "high" not in candidate.lower():
                        candidate = local_text
                    formatted_complaint = _polish_complaint_casing(candidate)
        except httpx.HTTPError:
            pass

    return {
        "transcript": formatted_complaint,
        "raw_transcript": raw_transcript,
        "local_normalized_transcript": local_text,
        "correction_applied": formatted_complaint.lower() != raw_transcript.rstrip(".").lower(),
        "voice_model_version": local_norm.get("voice_model_version"),
        "normalization_method": local_norm.get("method"),
        "detected_languages": detect_complaint_languages(formatted_complaint),
        "stt_model": settings.GROQ_STT_MODEL,
        "text_model": settings.GROQ_TEXT_MODEL,
        "language_hint": lang_code,
        "actor": user.username,
    }
