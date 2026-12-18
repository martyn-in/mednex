"""OPD Voice Transcript Normalization & Multilingual Domain ASR Correction Engine (7 Languages)."""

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
        "Indian hospital OPD patient chief complaint in English, Hindi, Hinglish, Telugu, Tamil, Bengali, or Marathi. "
        "Symptoms: fever, high fever, mild fever, high fever with chills, viral fever, headache, body ache, "
        "cough, cold, sore throat, breathing difficulty, chest pain, dizziness, vomiting, loose motions, stomach pain. "
        "Hindi/Hinglish: bukhar, tez bukhar, thand lagkar bukhar, badan dard, saans phoolna, seene mein dard, बुखार, तेज़ बुखार. "
        "Telugu: jwaram, ekkuva jwaram, chali jwaram, chati noppi, జ్వరం. "
        "Tamil: kaichal, nenju vali, காய்ச்சல். Bengali: jwor, buke byatha, জ্বর. Marathi: taap, chhatit dukhne, ताप."
    ),
    "en": (
        "Indian English OPD hospital patient chief complaint. "
        "Fever, high fever, very high fever, mild fever, low grade fever, viral fever, "
        "high fever with chills and shivering, fever since yesterday, fever since 2 days, "
        "body ache, headache, cold and cough, sore throat, vomiting, loose motions, chest pain, breathlessness, dizziness."
    ),
    "hi": (
        "अस्पताल ओपीडी रोगी की मुख्य शिकायत (Hindi / Hinglish): मुझे कल रात से तेज़ बुखार है, "
        "हल्का बुखार, ठंड लगकर बुखार, बदन दर्द, सिर दर्द, खांसी, जुकाम, गले में दर्द, "
        "उल्टी, दस्त, पेट दर्द, सीने में दर्द, सांस फूलना, चक्कर आना, कमजोरी, tez bukhar, badan dard, saans phoolna."
    ),
    "te": (
        "ఆసుపత్రి ఓపీడీ రోగి ఫిర్యాదు (Telugu / Tenglish): జ్వరం, ఎక్కువ జ్వరం, చలి జ్వరం, ఒళ్ళు నొప్పి, "
        "తలనొప్పి, దగ్గు, జలుబు, గొంతు నొప్పి, వాంతులు, విరేచనాలు, కడుపు నొప్పి, ఛాతీ నొప్పి, శ్వాస ఇబ్బంది, కళ్ళు తిరగడం. "
        "jwaram, ekkuva jwaram, chali jwaram, tala noppi, chati noppi, kadupu noppi."
    ),
    "ta": (
        "மருத்துவமனை நோயாளி புகார் (Tamil / Tanglish): காய்ச்சல், அதிக காய்ச்சல், குளிர் காய்ச்சல், "
        "உடல் வலி, தலைவலி, இருமல், சளி, தொண்டை வலி, வாந்தி, வயிற்று வலி, நெஞ்சு வலி, மூச்சுத் திணறல், மயக்கம். "
        "kaichal, adhiga kaichal, nenju vali, moochu thinaral, thalaivali."
    ),
    "bn": (
        "হাসপাতাল ওপিডি রোগীর অভিযোগ (Bengali / Banglish): জ্বর, খুব জ্বর, কাঁপুনি দিয়ে জ্বর, "
        "গা ব্যথা, মাথা ব্যথা, কাশি, সর্দি, গলা ব্যথা, বমি, পেট ব্যথা, বুকে ব্যথা, শ্বাসকষ্ট, মাথা ঘোরা। "
        "jwor, khub jwor, buke byatha, shash koshto, matha byatha, pet byatha."
    ),
    "mr": (
        "रुग्णालय ओपीडी रुग्णाची तक्रार (Marathi / Hinglish): ताप, खूप ताप, थंडी वाजून ताप, "
        "अंगदुखी, डोकेदुखी, खोकला, सर्दी, घसा दुखणे, उलट्या, जुलाब, पोटदुखी, छातीत दुखणे, श्वास लागणे, चक्कर येणे. "
        "taap, khup taap, chhatit dukhne, doke dukhne, potat dukhne, dam lagto."
    ),
}
OPD_WHISPER_PROMPT = OPD_WHISPER_PROMPTS["auto"]

MULTILINGUAL_SILENCE_HALLUCINATIONS = {
    "",
    "...",
    "thank you",
    "thank you.",
    "thanks for watching",
    "thanks for watching.",
    "please subscribe",
    "subscribe",
    "you",
    "धन्यवाद",
    "धन्यवाद।",
    "शुक्रिया",
    "ధన్యవాదాలు",
    "నమస్కారం",
    "நன்றி",
    "வணக்கம்",
    "ধন্যবাদ",
    "নমস্কার",
    "आभार",
    "[music]",
    "[inaudible]",
    "[silence]",
}


def get_whisper_prompt(language: str = "auto") -> str:
    return OPD_WHISPER_PROMPTS.get((language or "auto").strip().lower(), OPD_WHISPER_PROMPT)


# High-precision phonetic regex patterns for common Indian-accent / noisy-mic ASR slips across all 7 languages.
# Ordered longest-match first so multi-word phrases normalize cleanly without altering unrelated words.
PHONETIC_REPLACEMENTS: List[Tuple[re.Pattern[str], Any]] = [
    # English / Indian-accent high fever & fever confusions
    (re.compile(r"\b(?:very\s+)?(?:high|hi|hive|hai|haigh|heigh|hy)\s+(?:fever|favor|feaver|feever|fevar|faver|fewer|forever|river|fevver|fevor|phever)\b", re.I), lambda m: "very high fever" if "very" in m.group(0).lower() else "high fever"),
    (re.compile(r"\bhigh[\-\s]+grade\s+(?:fever|favor|feaver|feever)\b", re.I), "high grade fever"),
    (re.compile(r"\b(?:mild|mile|mald)\s+(?:fever|favor|feaver|feever)\b", re.I), "mild fever"),
    (re.compile(r"\blow[\-\s]+(?:grade|great)\s+(?:fever|favor|feaver)\b", re.I), "low grade fever"),
    (re.compile(r"\b(?:intermittent|in terminal)\s+(?:fever|favor)\b", re.I), "intermittent fever"),
    (re.compile(r"\b(?:viral|while all|wild)\s+(?:fever|favor)\b", re.I), "viral fever"),
    (re.compile(r"\b(?:favor|feaver|feever|fevar|faver|phever|fievre|fevver|fevor|fewer)\b", re.I), "fever"),
    (re.compile(r"\b(?:shevering|shivaring|cheevering)\b", re.I), "shivering"),
    (re.compile(r"\b(?:chils|chillz|cheels)\b", re.I), "chills"),
    (re.compile(r"\b(?:sp\s*o\s*2|spo\s*2)\b", re.I), "SpO2"),
    (re.compile(r"\b(?:chess|jest)\s+pain\b", re.I), "chest pain"),
    (re.compile(r"\bwomitting\b|\bomiting\b", re.I), "vomiting"),
    (re.compile(r"\bbreath\s*les\s*nes+\b", re.I), "breathlessness"),
    # Hinglish fever & chest/breath confusions
    (re.compile(r"\bbahut\s+(?:te+z|tai+z|tej)\s+(?:bhuk+ar|bukh+a+r|buch+a+r|buka+r|fever|favor)\b", re.I), "bahut tez bukhar"),
    (re.compile(r"\b(?:te+z|tai+z|tej)\s+(?:bhuk+ar|bukh+a+r|buch+a+r|buka+r|pukar|book\s+har)\b", re.I), "tez bukhar"),
    (re.compile(r"\b(?:bhuk+ar|bukh+a+r|buch+a+r|bhuk+har|book\s+har|buka+r)\b", re.I), "bukhar"),
    (re.compile(r"\bthand\s+lag\s*kar\b", re.I), "thand lagkar"),
    (re.compile(r"\bseene\s+me(?:in)?\s+dar+d\b", re.I), "seene mein dard"),
    (re.compile(r"\bsa+ns\s+(?:phool|ful|phul)[a-z]*\b", re.I), "saans phoolna"),
    # Devanagari Hindi common Whisper acoustic slips around fever & onset
    (re.compile(r"मुझी"), "मुझे"),
    (re.compile(r"(?:कल\s+)?(?:राद|राथ|राट)\s*(?:सिक|से|सी)"), lambda m: ("कल " if "कल" in m.group(0) else "") + "रात से"),
    (re.compile(r"(?:टेज|तेज)\s+(?:बुखार|बुकार|बुखर|भुखार)"), "तेज़ बुखार"),
    (re.compile(r"(?:बुकार|बुखर|भुखार)"), "बुखार"),
    # Telugu Romanized & Script ASR slips
    (re.compile(r"\bchali\s+(?:zwaram|jorum|jwar|jvaram|jwaram)\b", re.I), "chali jwaram"),
    (re.compile(r"\b(?:ekuva|yekkuva|ekkuva)\s+(?:zwaram|jorum|jwar|jvaram|jwaram)\b", re.I), "ekkuva jwaram"),
    (re.compile(r"\b(?:zwaram|jorum|jwalam|jvaram)\b", re.I), "jwaram"),
    (re.compile(r"\bchati\s+(?:nopi|nopy|noppi)\b", re.I), "chati noppi"),
    (re.compile(r"\btala\s+(?:nopi|nopy)\b", re.I), "tala noppi"),
    (re.compile(r"\bkadupu\s+(?:nopi|nopy)\b", re.I), "kadupu noppi"),
    # Tamil Romanized ASR slips
    (re.compile(r"\badhiga\s+(?:kaichal|kaichal|kaichul|kaychal)\b", re.I), "adhiga kaichal"),
    (re.compile(r"\b(?:kaichul|kaychal|kaichaal)\b", re.I), "kaichal"),
    (re.compile(r"\bnenju\s+(?:vali|valli|valee)\b", re.I), "nenju vali"),
    (re.compile(r"\bmoochu\s+(?:thinaral|tinaral|thinarl)\b", re.I), "moochu thinaral"),
    # Bengali Romanized ASR slips
    (re.compile(r"\bkhub\s+(?:jwor|jor|zwar|jwar)\b", re.I), "khub jwor"),
    (re.compile(r"\bbuke\s+(?:byatha|betha|vyatha)\b", re.I), "buke byatha"),
    (re.compile(r"\bshash\s+(?:koshto|kosto|kostho)\b", re.I), "shash koshto"),
    # Marathi Romanized ASR slips
    (re.compile(r"\bkhup\s+(?:taap|tap|taaph)\b", re.I), "khup taap"),
    (re.compile(r"\bchhatit\s+(?:dukhne|dukhtay|dukhate)\b", re.I), "chhatit dukhne"),
    (re.compile(r"\bdoke\s+(?:dukhne|dukhtay|dukhi)\b", re.I), "doke dukhne"),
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
    if cleaned.endswith(".") and not cleaned.endswith("..."):
        cleaned = cleaned[:-1].strip()
    if not cleaned:
        return ""
    if cleaned[0].isascii() and cleaned[0].islower():
        cleaned = cleaned[0].upper() + cleaned[1:]
    return cleaned


def _phonetic_similarity(a: str, b: str) -> float:
    na = re.sub(r"[^a-z0-9\u0900-\u0dff\s]", "", a.lower()).strip()
    nb = re.sub(r"[^a-z0-9\u0900-\u0dff\s]", "", b.lower()).strip()
    if not na or not nb:
        return 0.0
    return SequenceMatcher(None, na, nb).ratio()


def is_silence_hallucination(text: str) -> bool:
    t = re.sub(r"\s+", " ", (text or "").strip().lower())
    return t in MULTILINGUAL_SILENCE_HALLUCINATIONS


def normalize_voice_transcript(
    raw_text: str,
    model_path: Optional[Path] = None,
    confidence_threshold: float = 0.72,
    similarity_threshold: float = 0.62,
    language: str = "auto",
) -> Dict[str, Any]:
    """
    Normalize a raw Whisper transcript using multilingual phonetic OPD rules + trained char-ngram model.
    Returns fast-path confidence signal (`fast_path_ready`) so clean single/short symptoms bypass slow LLM calls.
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
            "fast_path_ready": True,
            "language_hint": language,
        }

    step1 = _apply_phonetic_rules(original)
    final_text = step1
    phonetic_changed = step1.lower() != re.sub(r"[.]+$", "", original).strip().lower()
    method = "phonetic_rules" if phonetic_changed else "passthrough"
    ml_conf: Optional[float] = None
    model_version: Optional[str] = None
    exact_canonical_hit = False

    bundle = load_voice_model(model_path)
    if bundle is not None:
        model_version = str(bundle.get("model_version", "mednex-voice-v2.0.0"))
        canonical_set = set(bundle.get("canonical_phrases_lower", []))
        words = step1.split()
        step1_no_punct = re.sub(r"[.,!?।]+$", "", step1).strip().lower()

        if step1_no_punct in canonical_set:
            exact_canonical_hit = True
        elif 1 <= len(words) <= 5 and step1_no_punct:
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
                exact_canonical_hit = True

    polished = _polish_complaint_casing(final_text)
    changed = polished.lower() != re.sub(r"[.]+$", "", original).strip().lower()
    word_count = len(polished.split())

    # Skip slow remote LLM call when the transcript is already an exact canonical complaint,
    # a confident ML-normalized short symptom, or a short 1-2 word single-script phrase.
    fast_path_ready = bool(
        exact_canonical_hit
        or (word_count <= 2 and not changed)
        or (ml_conf is not None and ml_conf >= 0.86)
    )

    return {
        "text": polished,
        "raw_text": original,
        "correction_applied": changed,
        "method": method,
        "ml_confidence": ml_conf,
        "voice_model_version": model_version,
        "fast_path_ready": fast_path_ready,
        "language_hint": language,
    }
