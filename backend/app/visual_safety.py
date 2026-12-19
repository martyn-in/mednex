"""Shared visual-observation allowlist, existing red-flag mapping, and anti-diagnosis sanitizer."""

from __future__ import annotations

import re
from typing import Dict, Optional, TypedDict


class AllowedVisualSign(TypedDict):
    label: str
    red_flag_code: str
    override_level: int
    department: str
    rule_id: str


# Every allowed sign maps strictly to an EXISTING official H1 red-flag code (no invented codes).
ALLOWED_VISUAL_SIGNS: Dict[str, AllowedVisualSign] = {
    "heavy_visible_bleeding": {
        "label": "Heavy visible bleeding",
        "red_flag_code": "RF_SEVERE_BLEEDING",
        "override_level": 2,
        "department": "Emergency/Casualty",
        "rule_id": "VISUAL-RF_SEVERE_BLEEDING",
    },
    "large_burns": {
        "label": "Large visible burn area",
        "red_flag_code": "RF_BURNS_MAJOR",
        "override_level": 2,
        "department": "Emergency/Casualty",
        "rule_id": "VISUAL-RF_BURNS_MAJOR",
    },
    "blue_lips_or_face": {
        "label": "Blue discoloration of lips or face",
        "red_flag_code": "RF_RESP_DISTRESS",
        "override_level": 1,
        "department": "Emergency/Casualty",
        "rule_id": "VISUAL-RF_BLUE_LIPS",
    },
    "visible_breathing_difficulty": {
        "label": "Visible breathing difficulty",
        "red_flag_code": "RF_RESP_DISTRESS",
        "override_level": 2,
        "department": "Emergency/Casualty",
        "rule_id": "VISUAL-RF_RESP_DISTRESS",
    },
    "appears_unresponsive": {
        "label": "Patient appears unresponsive",
        "red_flag_code": "RF_ALTERED_SENSORIUM",
        "override_level": 1,
        "department": "Emergency/Casualty",
        "rule_id": "VISUAL-RF_ALTERED_SENSORIUM",
    },
    "major_injury_or_deformity": {
        "label": "Obvious major injury or limb deformity",
        "red_flag_code": "RF_TRAUMA_MAJOR",
        "override_level": 2,
        "department": "Emergency/Casualty",
        "rule_id": "VISUAL-RF_TRAUMA_MAJOR",
    },
    "facial_swelling": {
        "label": "Visible facial or lip swelling",
        "red_flag_code": "RF_ANAPHYLAXIS",
        "override_level": 2,
        "department": "Emergency/Casualty",
        "rule_id": "VISUAL-FACIAL-SWELLING",
    },
    "eye_injury": {
        "label": "Visible eye injury or redness with trauma",
        "red_flag_code": "RF_EYE_EMERGENCY",
        "override_level": 2,
        "department": "Emergency/Casualty",
        "rule_id": "VISUAL-RF_EYE_EMERGENCY",
    },
}

# Strict blocklist stripping diagnoses, disease labels, medications, and treatment advice.
_FORBIDDEN_CLINICAL_TERMS = (
    # Diagnoses / disease names
    r"diagnosis", r"diagnosed", r"diagnose", r"differential", r"consistent with",
    r"indicative of", r"suggestive of", r"likely has", r"likely", r"appears to have",
    r"stroke", r"cerebrovascular", r"heart attack", r"myocardial infarction", r"cardiac arrest",
    r"sepsis", r"septic", r"pneumonia", r"asthma", r"copd", r"emphysema", r"bronchitis",
    r"diabetes", r"diabetic", r"dengue", r"malaria", r"typhoid", r"tuberculosis", r"covid(?:-?19)?",
    r"meningitis", r"appendicitis", r"cellulitis", r"fracture[sd]?", r"broken bone", r"concussion",
    r"anaphylaxis", r"anaphylactic", r"allergic reaction", r"cancer", r"tumor", r"tumour",
    r"hemorrhagic shock", r"infection", r"infected", r"necrosis", r"gangrene", r"cyanosis",
    r"hypoxia", r"hypoxic", r"ischemia", r"disease", r"syndrome", r"condition", r"disorder",
    r"second[- ]degree", r"third[- ]degree", r"first[- ]degree",
    # Medications / treatments / dosages
    r"prescribe[sd]?", r"prescription", r"medication[s]?", r"medicine[s]?", r"drug[s]?",
    r"treat(?:ed|ment|ing)?", r"therapy", r"administer", r"inject(?:ion|ed)?", r"dosage", r"dose",
    r"antibiotic[s]?", r"steroid[s]?", r"insulin", r"epinephrine", r"adrenaline", r"epipen",
    r"paracetamol", r"acetaminophen", r"ibuprofen", r"aspirin", r"morphine", r"amoxicillin",
    r"salbutamol", r"albuterol", r"antihistamine[s]?", r"oxygen therapy", r"give oxygen",
    r"iv fluids?", r"saline", r"suture[sd]?", r"stitch(?:es)?", r"surgery", r"surgical",
    r"intubat(?:e|ion)", r"cpr", r"splint", r"tourniquet", r"bandage", r"apply cream",
    r"ointment", r"\b\d+\s?(?:mg|ml|mcg|iu)\b",
)

_FORBIDDEN_RE = re.compile(
    r"\b(?:" + "|".join(_FORBIDDEN_CLINICAL_TERMS) + r")\b",
    re.IGNORECASE,
)
_WHITESPACE_RE = re.compile(r"\s+")
_PUNCT_CLEAN_RE = re.compile(r"\s+([,.;:])")
_DUP_PUNCT_RE = re.compile(r"([,.;:]){2,}")
_MAX_EVIDENCE_LEN = 180


def sanitize_visual_evidence(text: Optional[str], sign_key: Optional[str] = None) -> tuple[str, bool]:
    """
    Remove diagnosis, disease, medication, and treatment words from a visual observation line.
    Returns (sanitized_text, was_redacted).
    """
    fallback = (
        f"Visible {ALLOWED_VISUAL_SIGNS[sign_key]['label'].lower()} observed; clinician confirmation required."
        if sign_key and sign_key in ALLOWED_VISUAL_SIGNS
        else "Observable visual sign noted; clinician confirmation required."
    )
    if not text:
        return fallback, False

    raw = str(text).strip()
    redacted = bool(_FORBIDDEN_RE.search(raw))
    cleaned = _FORBIDDEN_RE.sub("", raw)
    cleaned = _PUNCT_CLEAN_RE.sub(r"\1", cleaned)
    cleaned = _DUP_PUNCT_RE.sub(r"\1", cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip(" ,.;:-")

    # Reject dangling fragments after aggressive redaction
    if len(cleaned) < 8:
        return fallback, True

    if len(cleaned) > _MAX_EVIDENCE_LEN:
        cleaned = cleaned[:_MAX_EVIDENCE_LEN].rsplit(" ", 1)[0].strip(" ,.;:-") + "."
    return cleaned, redacted


def contains_forbidden_clinical_term(text: str) -> bool:
    """Return True if text contains any diagnosis, disease, medication, or treatment term."""
    return bool(_FORBIDDEN_RE.search(text or ""))
