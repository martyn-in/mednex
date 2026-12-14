"""Multilingual complaint text feature extraction for English, Hindi, Telugu, and transliterated text."""

from __future__ import annotations

import re
from typing import Dict, Iterable, List
import numpy as np
from scipy import sparse
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.feature_extraction.text import TfidfVectorizer

# Multilingual clinical domain lexicons (English, Devanagari Hindi, Hinglish, Telugu script, Tenglish)
MULTILINGUAL_CONCEPT_LEXICONS: Dict[str, List[str]] = {
    "cardiac_chest": [
        "chest pain", "chest tightness", "chest heaviness", "palpitations", "left arm", "heart racing",
        "angina", "sweating with chest",
        "सीने में दर्द", "छाती में दर्द", "दिल की धड़कन", "दिल में दर्द",
        "seene mein dard", "chhati mein dard", "chati me dard", "dil tez", "dil mein dard",
        "ఛాతీ నొప్పి", "గుండె నొప్పి", "గుండె దడ",
        "chati noppi", "chaati noppi", "gunde noppi", "gunde dada", "gundelo noppi",
    ],
    "respiratory": [
        "breath", "breathless", "breathing", "shortness of breath", "wheezing", "cough", "asthma", "phlegm", "suffocating",
        "सांस", "सांस फूलना", "खांसी", "दम", "घबराहट",
        "saans", "saans phoolna", "saans lene mein takleef", "khansi", "dam", "dam ghut",
        "శ్వాస", "ఊపిరి", "దగ్గు", "దమ్ము",
        "swasa", "oopiri", "oopiri aadadam ledu", "daggu", "dammu",
    ],
    "neurological": [
        "unconscious", "seizure", "convulsion", "stroke", "paralysis", "slurred", "facial droop", "dizzy", "dizziness",
        "vertigo", "migraine", "headache", "numbness", "fainted", "confusion",
        "बेहोश", "चक्कर", "सिर दर्द", "लकवा", "दौरा", "मुंह टेढ़ा",
        "behosh", "chakkar", "sir dard", "sar dard", "lakwa", "daura", "muh tedha",
        "స్పృహ", "తలనొప్పి", "తల తిరగడం", "పక్షవాతం", "మూర్ఛ",
        "spruha", "tala noppi", "tala tiragadam", "pakshavatam", "moorcha", "fits",
    ],
    "trauma_ortho": [
        "fracture", "broken", "sprain", "fall", "accident", "trauma", "joint pain", "knee pain", "back pain",
        "swelling", "bleeding", "cut", "wound", "burn", "bone",
        "हड्डी", "चोट", "गिर", "दर्द", "सूजन", "खून", "घुटने", "कमर",
        "haddi", "chot", "gir gaya", "ghutne", "kamar dard", "khoon", "sujan",
        "ఎముక", "దెబ్బ", "నొప్పి", "వాపు", "రక్తం", "మోకాలు", "నడుము",
        "emuka", "debba", "kaalu noppi", "mokaalu noppi", "nadumu noppi", "vaapu", "raktam",
    ],
    "fever_infection": [
        "fever", "chills", "rigors", "high temperature", "typhoid", "dengue", "malaria", "viral", "vomiting",
        "diarrhea", "loose motion", "weakness", "body ache", "abdominal pain", "stomach pain",
        "बुखार", "ठंड", "उल्टी", "दस्त", "पेट दर्द", "कमजोरी", "बदन दर्द",
        "bukhar", "thand", "ulti", "dast", "pet dard", "kamzori", "badan dard",
        "జ్వరం", "చలి", "వాంతులు", "విరేచనాలు", "కడుపు నొప్పి", "నీరసం",
        "jwaram", "chali", "vantulu", "kadupu noppi", "neerasam", "ullu noppi",
    ],
    "pediatric_terms": [
        "child", "infant", "baby", "toddler", "pediatric", "newborn", "school child", "crying inconsolably",
        "बच्चा", "बच्चे", "शिशु", "नवजात",
        "baccha", "bacche", "bacha", "chota baccha",
        "పిల్ల", "బాబు", "పాప", "చిన్నపిల్ల",
        "pilladu", "chinna pilladu", "papa", "babu",
    ],
    "ent_terms": [
        "ear pain", "earache", "ear discharge", "sore throat", "throat pain", "tonsil", "sinus", "nose bleed",
        "blocked nose", "hearing loss", "hoarse",
        "कान दर्द", "गले में दर्द", "गले में खराश", "नाक बंद",
        "kaan dard", "kaan mein dard", "gale mein dard", "gala kharab", "naak band",
        "చెవి నొప్పి", "గొంతు నొప్పి", "ముక్కు",
        "chevi noppi", "gontu noppi", "mukku",
    ],
    "severity_red_flag": [
        "severe", "sudden", "acute", "unbearable", "emergency", "critical", "worsening", "cannot", "unable",
        "तेज", "अचानक", "गंभीर", "बहुत ज्यादा",
        "tez", "achanak", "gambhir", "bahut zyada",
        "తీవ్రమైన", "అకస్మాత్తుగా", "చాలా ఎక్కువ",
        "teevramaina", "chala ekkuva", "asalu aagatam ledu",
    ],
}

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
TELUGU_RE = re.compile(r"[\u0C00-\u0C7F]")
LATIN_RE = re.compile(r"[A-Za-z]")


def detect_complaint_languages(text: str) -> List[str]:
    """Identify scripts / probable transliterated languages present in complaint text."""
    if not text or not text.strip():
        return []
    langs: List[str] = []
    if DEVANAGARI_RE.search(text):
        langs.append("hi-Deva")
    if TELUGU_RE.search(text):
        langs.append("te-Telu")
    lower = text.lower()
    if any(tok in lower for tok in ("seene", "bukhar", "saans", "dard", "chakkar", "behosh", "ulti", "khansi", "kaan")):
        langs.append("hi-Latn")
    if any(tok in lower for tok in ("noppi", "jwaram", "oopiri", "swasa", "vantulu", "chevi", "gontu", "gunde", "neerasam")):
        langs.append("te-Latn")
    if LATIN_RE.search(text) and "hi-Latn" not in langs and "te-Latn" not in langs:
        langs.append("en")
    elif LATIN_RE.search(text) and any(w in lower for w in ("pain", "fever", "cough", "days", "since", "hours", "mild", "severe")):
        if "en" not in langs:
            langs.append("en")
    return langs


def extract_concept_vector(text: str) -> np.ndarray:
    """Return fixed-order concept + script indicator vector for a single complaint string."""
    cleaned = (text or "").lower().strip()
    feats: List[float] = []
    for key in MULTILINGUAL_CONCEPT_LEXICONS:
        hits = sum(1.0 for kw in MULTILINGUAL_CONCEPT_LEXICONS[key] if kw in cleaned)
        feats.append(min(hits, 4.0))
    feats.append(1.0 if DEVANAGARI_RE.search(text or "") else 0.0)
    feats.append(1.0 if TELUGU_RE.search(text or "") else 0.0)
    feats.append(float(min(len(cleaned), 500)) / 500.0)
    feats.append(1.0 if not cleaned else 0.0)
    return np.asarray(feats, dtype=np.float32)


class MultilingualComplaintVectorizer(BaseEstimator, TransformerMixin):
    """Combines word-level TF-IDF, char-wb TF-IDF, and multilingual clinical lexicon features."""

    def __init__(self, max_word_features: int = 1800, max_char_features: int = 1800):
        self.max_word_features = max_word_features
        self.max_char_features = max_char_features

    def fit(self, X: Iterable[str], y=None):
        texts = self._prepare_texts(X)
        self.word_tfidf_ = TfidfVectorizer(
            max_features=self.max_word_features,
            ngram_range=(1, 2),
            token_pattern=r"(?u)\b\w+\b",
            sublinear_tf=True,
            min_df=2,
        )
        self.char_tfidf_ = TfidfVectorizer(
            max_features=self.max_char_features,
            analyzer="char_wb",
            ngram_range=(3, 5),
            sublinear_tf=True,
            min_df=3,
        )
        self.word_tfidf_.fit(texts)
        self.char_tfidf_.fit(texts)
        return self

    def transform(self, X: Iterable[str]):
        texts = self._prepare_texts(X)
        word_mat = self.word_tfidf_.transform(texts)
        char_mat = self.char_tfidf_.transform(texts)
        concept_mat = sparse.csr_matrix(np.vstack([extract_concept_vector(t) for t in texts]))
        return sparse.hstack([word_mat, char_mat, concept_mat], format="csr")

    @staticmethod
    def _prepare_texts(X) -> List[str]:
        if hasattr(X, "tolist"):
            items = X.tolist()
        else:
            items = list(X)
        return ["" if v is None else str(v).strip() for v in items]
