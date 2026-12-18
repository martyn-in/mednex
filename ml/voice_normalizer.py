"""OPD Voice Transcript Normalization & Domain ASR Correction Engine (Fever & Multilingual Focus)."""

from __future__ import annotations

from difflib import SequenceMatcher
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

import joblib

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_VOICE_MODEL_PATH = ROOT_DIR / "models" / "voice_domain_model.joblib"

# Curated Whisper decoder domain prompts keyed by selected language hint
OPD_WHISPER_PROMPTS: Dict[str, str] = {
    "auto": (
        "Indian government hospital OPD patient chief complaint. "
        "Common symptoms: fever, high fever, mild fever, high fever with chills, viral fever, "
        "typhoid, dengue fever, fever since 2 days, body ache, headache, cold, cough, sore throat, "
        "vomiting, loose motions, chest pain, breathlessness, dizziness, stomach pain. "
        "Hindi/Hinglish: bukhar, tez bukhar, thand lagkar bukhar, badan dard, khansi, ulti, बुखार, तेज़ बुखार. "
        "Telugu: jwaram, chali jwaram, ekkuva jwaram, kadupu noppi, chati noppi."
    ),
    "en": (
        "Indian English OPD hospital patient chief complaint. "
        "Fever, high fever, very high fever, mild fever, low grade fever, viral fever, "
        "high fever with chills and shivering, fever since yesterday, fever since 2 days, "
        "body ache, headache, cold and cough, sore throat, vomiting, loose motions, chest pain, breathlessness."
    ),
    "hi": (
        "अस्पताल ओपीडी रोगी की मुख्य शिकायत: मुझे कल रात से तेज़ बुखार है, "
        "हल्का बुखार, ठंड लगकर बुखार, बदन दर्द, सिर दर्द, खांसी, जुकाम, गले में दर्द, "
        "उल्टी, दस्त, पेट दर्द, सीने में दर्द, सांस फूलना, चक्कर आना, कमजोरी।"
    ),
    "te": (
        "ఆసుపత్రి ఓపీడీ రోగి ఫిర్యాదు: జ్వరం, ఎక్కువ జ్వరం, చలి జ్వరం, ఒళ్ళు నొప్పి, "
        "తలనొప్పి, దగ్గు, జలుబు, గొంతు నొప్పి, వాంతులు, విరేచనాలు, కడుపు నొప్పి, ఛాతీ నొప్పి, శ్వాస ఇబ్బంది."
    ),
    "ta": (
        "மருத்துவமனை நோயாளி புகார்: காய்ச்சல், அதிக காய்ச்சல், குளிர் காய்ச்சல், "
        "உடல் வலி, தலைவலி, இருமல், சளி, தொண்டை வலி, வாந்தி, வயிற்று வலி, நெஞ்சு வலி, மூச்சுத் திணறல்."
    ),
}
OPD_WHISPER_PROMPT = OPD_WHISPER_PROMPTS["auto"]


def get_whisper_prompt(language: str = "auto") -> str:
    return OPD_WHISPER_PROMPTS.get((language or "auto").strip().lower(), OPD_WHISPER_PROMPT)

# High-precision phonetic regex patterns for common Indian-accent / noisy-mic ASR slips.
# Ordered longest-match first so multi-word fever phrases normalize cleanly without altering unrelated words.
PHONETIC_REPLACEMENTS: List[Tuple[re.Pattern[str], str]] = [
    # English / Indian-accent high fever & fever confusions
    (re.compile(r"\b(?:very\s+)?(?:high|hi|hive|hai)\s+(?:fever|favor|feaver|feever|fevar|faver|fewer|forever|river)\b", re.I), lambda m: "very high fever" if "very" in m.group(0).lower() else "high fever"),  # type: ignore[arg-type]
    (re.compile(r"\bhigh[\-\s]+grade\s+(?:fever|favor|feaver|feever)\b", re.I), "high grade fever"),
    (re.compile(r"\b(?:mild|mile|mald)\s+(?:fever|favor|feaver|feever)\b", re.I), "mild fever"),
    (re.compile(r"\blow[\-\s]+(?:grade|great)\s+(?:fever|favor|feaver)\b", re.I), "low grade fever"),
    (re.compile(r"\b(?:intermittent|in terminal)\s+(?:fever|favor)\b", re.I), "intermittent fever"),
    (re.compile(r"\b(?:viral|while all|wild)\s+(?:fever|favor)\b", re.I), "viral fever"),
    (re.compile(r"\b(?:favor|feaver|feever|fevar|faver|phever|fievre)\b", re.I), "fever"),
    (re.compile(r"\b(?:shevering|shivaring|cheevering)\b", re.I), "shivering"),
    (re.compile(r"\b(?:chils|chillz|cheels)\b", re.I), "chills"),
    (re.compile(r"\b(?:sp\s*o\s*2|spo\s*2)\b", re.I), "SpO2"),
    (re.compile(r"\bchess\s+pain\b", re.I), "chest pain"),
    (re.compile(r"\bwomitting\b|\bomiting\b", re.I), "vomiting"),
    # Hinglish fever confusions
    (re.compile(r"\b(?:te+z|tai+z|tej)\s+(?:bhuk+ar|bukh+a+r|buch+a+r|buka+r|pukar|book\s+har)\b", re.I), "tez bukhar"),
    (re.compile(r"\bbahut\s+(?:te+z|tai+z|tej)\s+(?:bhuk+ar|bukh+a+r|buch+a+r|buka+r|fever|favor)\b", re.I), "bahut tez bukhar"),
    (re.compile(r"\b(?:bhuk+ar|bukh+a+r|buch+a+r|bhuk+har|book\s+har|buka+r)\b", re.I), "bukhar"),
    (re.compile(r"\bthand\s+lag\s*kar\b", re.I), "thand lagkar"),
    # Devanagari Hindi common Whisper acoustic slips around fever & onset
    (re.compile(r"मुझी"), "मुझे"),
    (re.compile(r"(?:कल\s+)?(?:राद|राथ|राट)\s*(?:सिक|से|सी)"), lambda m: ("कल " if "कल" in m.group(0) else "") + "रात से"),  # type: ignore[arg-type]
    (re.compile(r"(?:टेज|तेज)\s+(?:बुखार|बुकार|बुखर|भुखार)"), "तेज़ बुखार"),
    (re.compile(r"(?:बुकार|बुखर|भुखार)"), "बुखार"),
    # Telugu Romanized ASR slips
    (re.compile(r"\b(?:zwaram|jorum|jwalam|jvaram)\b", re.I), "jwaram"),
    (re.compile(r"\bchali\s+(?:zwaram|jorum|jwar|jvaram)\b", re.I), "chali jwaram"),
    (re.compile(r"\b(?:ekuva|yekkuva|ekkuva)\s+(?:zwaram|jorum|jwar|jwaram)\b", re.I), "ekkuva jwaram"),
]

_CACHED_VOICE_BUNDLE: Optional[Dict[str, Any]] = None


def load_voice_model(model_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """Load trained local voice transcript domain model from disk with in-memory caching."""
    global _CACHED_VOICE_BUNDLE
    path = model_path or DEFAULT_VOICE_MODEL_PATH
    if _CACHED_VOICE_BUNDLE is not None and model_path is None:
        return _CACHED_VOICE_BUNDLE
    if not path.exists():
        return None
    try:
        bundle = joblib.load(path)
        if model_path is None:
            _CACHED_VOICE_BUNDLE = bundle
        return bundle
    except Exception:
        return None


def _apply_phonetic_rules(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    for pattern, repl in PHONETIC_REPLACEMENTS:
        cleaned = pattern.sub(repl, cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _polish_complaint_casing(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    # Remove single trailing period Whisper adds to short phrases ("Fever." -> "Fever", "High fever." -> "High fever")
    if cleaned.endswith(".") and not cleaned.endswith("..."):
        cleaned = cleaned[:-1].strip()
    if not cleaned:
        return ""
    # Uppercase first ASCII letter when phrase starts lowercase while preserving acronyms like SpO2 / BP
    if cleaned[0].isascii() and cleaned[0].islower():
        cleaned = cleaned[0].upper() + cleaned[1:]
    return cleaned


def _phonetic_similarity(a: str, b: str) -> float:
    na = re.sub(r"[^a-z0-9\u0900-\u0dff\s]", "", a.lower()).strip()
    nb = re.sub(r"[^a-z0-9\u0900-\u0dff\s]", "", b.lower()).strip()
    if not na or not nb:
        return 0.0
    return SequenceMatcher(None, na, nb).ratio()


def normalize_voice_transcript(
    raw_text: str,
    model_path: Optional[Path] = None,
    confidence_threshold: float = 0.72,
    similarity_threshold: float = 0.62,
) -> Dict[str, Any]:
    """
    Normalize a raw Whisper transcript using phonetic OPD rules + our trained char-ngram model.
    Conservatively applies ML canonicalization only on short unclear phrases that pass both
    calibrated ML probability AND character similarity thresholds so valid phrases are never distorted.
    """
    original = (raw_text or "").strip()
    if not original:
        return {
            "text": "",
            "raw_text": original,
            "correction_applied": False,
            "method": "empty",
            "ml_confidence": None,
            "voice_model_version": None,
        }

    step1 = _apply_phonetic_rules(original)
    final_text = step1
    method = "phonetic_rules" if step1.lower() != re.sub(r"[.]+$", "", original).strip().lower() else "passthrough"
    ml_conf: Optional[float] = None
    model_version: Optional[str] = None

    bundle = load_voice_model(model_path)
    if bundle is not None:
        model_version = str(bundle.get("model_version", "mednex-voice-v1.0.0"))
        canonical_set = set(bundle.get("canonical_phrases_lower", []))
        words = step1.split()
        step1_no_punct = re.sub(r"[.,!?]+$", "", step1).strip().lower()

        # Only invoke the phrase classifier when short utterance is NOT already a known clean phrase
        if 1 <= len(words) <= 4 and step1_no_punct and step1_no_punct not in canonical_set:
            vec = bundle["vectorizer"]
            clf = bundle["classifier"]
            probs = clf.predict_proba(vec.transform([step1_no_punct]))[0]
            best_idx = int(probs.argmax())
            ml_conf = round(float(probs[best_idx]), 4)
            candidate = str(clf.classes_[best_idx])
            sim = _phonetic_similarity(step1_no_punct, candidate)
            if ml_conf >= confidence_threshold and sim >= similarity_threshold:
                final_text = candidate
                method = "ml_char_ngram_correction"

    polished = _polish_complaint_casing(final_text)
    changed = polished.lower() != re.sub(r"[.]+$", "", original).strip().lower()
    return {
        "text": polished,
        "raw_text": original,
        "correction_applied": changed,
        "method": method,
        "ml_confidence": ml_conf,
        "voice_model_version": model_version,
    }
