"""Multilingual complaint text & official H1 red-flag feature extraction (EN, HI, Hinglish, TE, TA, BN, MR)."""

from __future__ import annotations

import re
from typing import Dict, Iterable, List
import numpy as np
from scipy import sparse
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.feature_extraction.text import TfidfVectorizer

# Multilingual clinical domain lexicons (English, Devanagari Hindi, Hinglish, Telugu, Tamil, Bengali, Marathi)
MULTILINGUAL_CONCEPT_LEXICONS: Dict[str, List[str]] = {
    "cardiac_chest": [
        "chest pain", "chest tightness", "chest heaviness", "chest pressure", "palpitations", "left arm", "heart racing",
        "angina", "sweating with chest", "ghabrahat", "khatti dakaar", "acidity with sweat", "kangaru",
        "सीने में दर्द", "छाती में दर्द", "दिल की धड़कन", "दिल में दर्द", "घबराहट", "पसीना",
        "seene mein dard", "chhati mein dard", "chati me dard", "dil tez", "dil mein dard", "seene me",
        "ఛాతీ నొప్పి", "గుండె నొప్పి", "గుండె దడ", "ఛాతీ",
        "chati noppi", "chaati noppi", "gunde noppi", "gunde dada", "gundelo noppi",
        "nenju vali", "buke byatha", "chhatit dukh", "viyarvi",
    ],
    "respiratory": [
        "breath", "breathless", "breathing", "shortness of breath", "wheezing", "cough", "asthma", "phlegm", "suffocating",
        "cannot speak", "gasping", "struggling to breathe", "chest indrawing", "choking",
        "सांस", "सांस फूलना", "खांसी", "दम", "घबराहट", "पसली चल",
        "saans", "saans phoolna", "saans lene mein takleef", "saans nahi", "pasli chal", "khansi", "dam", "dam ghut",
        "శ్వాస", "ఊపిరి", "దగ్గు", "దమ్ము",
        "swasa", "oopiri", "oopiri aadadam ledu", "daggu", "dammu",
        "shash", "koshto", "moochu", "shnai",
    ],
    "neurological": [
        "unconscious", "unresponsive", "seizure", "convulsion", "stroke", "paralysis", "slurred", "facial droop", "dizzy",
        "dizziness", "vertigo", "migraine", "headache", "numbness", "fainted", "confusion", "drowsy", "lethargic",
        "not recognising", "worst headache", "blackout", "face deviated", "mouth tilted",
        "बेहोश", "चक्कर", "सिर दर्द", "लकवा", "दौरा", "मुंह टेढ़ा", "झटके", "होश नहीं",
        "behosh", "hosh nahi", "chakkar", "sir dard", "sar dard", "sar phat", "lakwa", "daura", "muh tedha", "munh tedha", "jhatke", "mirgi",
        "స్పృహ", "తలనొప్పి", "తల తిరగడం", "పక్షవాతం", "మూర్ఛ",
        "spruha", "tala noppi", "tala tiragadam", "pakshavatam", "moorcha", "fits",
    ],
    "trauma_ortho": [
        "fracture", "broken", "sprain", "fall", "accident", "trauma", "joint pain", "knee pain", "back pain",
        "swelling", "bleeding", "cut", "wound", "burn", "bone", "hit by truck", "hit by bus", "fell from roof", "fell from tree",
        "हड्डी", "चोट", "गिर", "दर्द", "सूजन", "खून", "घुटने", "कमर",
        "haddi", "haddi toot", "chot", "gir gaya", "chhat se gir", "ped se gir", "ghutne", "kamar dard", "khoon", "sujan", "moch",
        "ఎముక", "దెబ్బ", "నొప్పి", "వాపు", "రక్తం", "మోకాలు", "నడుము",
        "emuka", "debba", "kaalu noppi", "mokaalu noppi", "nadumu noppi", "vaapu", "raktam",
    ],
    "fever_infection": [
        "fever", "chills", "rigors", "high temperature", "typhoid", "dengue", "malaria", "viral", "vomiting",
        "diarrhea", "diarrhoea", "loose motion", "weakness", "body ache", "abdominal pain", "stomach pain", "jaundice",
        "unable to drink", "sunken eyes", "no urine", "very little urine", "bleeding gums", "black stool",
        "बुखार", "ठंड", "उल्टी", "दस्त", "पेट दर्द", "कमजोरी", "बदन दर्द", "पीलिया",
        "bukhar", "bukhaar", "thand", "ulti", "dast", "pet dard", "kamzori", "badan dard", "peeliya", "peshab",
        "జ్వరం", "చలి", "వాంతులు", "విరేచనాలు", "కడుపు నొప్పి", "నీరసం",
        "jwaram", "chali", "vantulu", "vaanthulu", "kadupu noppi", "neerasam", "ullu noppi",
    ],
    "pediatric_terms": [
        "child", "infant", "baby", "toddler", "pediatric", "newborn", "school child", "crying inconsolably", "breastfeed",
        "बच्चा", "बच्चे", "शिशु", "नवजात", "दूध नहीं पी",
        "baccha", "bacche", "bacha", "chota baccha", "doodh nahi", "beta", "beti", "bache",
        "పిల్ల", "బాబు", "పాప", "చిన్నపిల్ల",
        "pilladu", "chinna pilladu", "papa", "babu",
    ],
    "ent_terms": [
        "ear pain", "earache", "ear discharge", "sore throat", "throat pain", "tonsil", "sinus", "nose bleed",
        "blocked nose", "hearing loss", "hoarse", "wax",
        "कान दर्द", "गले में दर्द", "गले में खराश", "नाक बंद",
        "kaan", "kaan dard", "kaan mein dard", "gale mein dard", "gala kharab", "naak band", "naak",
        "చెవి నొప్పి", "గొంతు నొప్పి", "ముక్కు",
        "chevi", "chevi noppi", "gontu", "gontu noppi", "mukku",
    ],
    "severity_red_flag": [
        "severe", "sudden", "acute", "unbearable", "emergency", "critical", "worsening", "cannot", "unable",
        "snake", "saanp", "scorpion", "bichhu", "poison", "pesticide", "zeher", "suicide", "acid", "tezaab", "chuna",
        "तेज", "अचानक", "गंभीर", "बहुत ज्यादा", "साँप", "ज़हर", "बिच्छू", "कीटनाशक", "मरने",
        "tez", "achanak", "gambhir", "bahut zyada", "taratari",
        "తీవ్రమైన", "అకస్మాత్తుగా", "చాలా ఎక్కువ",
        "teevramaina", "chala ekkuva", "asalu aagatam ledu",
    ],
}

# Official 30 H1 Red Flag multilingual keyword detectors (complemented by calibrated ML models)
OFFICIAL_RF_KEYWORDS: Dict[str, List[str]] = {
    "RF_CHEST_PAIN_CARDIAC": [
        "chest pain", "chest mein dard", "seene mein dard", "seene me dard", "chhati mein dard", "chati me dard",
        "chest heaviness", "pressure in chest", "chest tightness", "सीने में दर्द", "छाती", "buke byatha",
        "nenju vali", "chaati noppi", "chati noppi", "gunde noppi", "chhatit dukh", "left arm", "left hand heavy",
        "radiating to arm", "heart pain", "dil mein dard",
    ],
    "RF_STROKE_SIGNS": [
        "face deviated", "facial droop", "mouth tilted", "muh tedha", "munh tedha", "slurred", "zubaan", "paralysis",
        "one side", "ek side", "ek taraf", "lakwa", "pakshavatam", "मुँह टेढ़ा", "लकवा", "arm weak", "leg weak",
        "cannot move one", "not able to speak", "speech gone", "bolne mein dikkat", "maata tadabatu",
    ],
    "RF_RESP_DISTRESS": [
        "cannot breathe", "gasping", "saans nahi le", "saans bilkul", "saans ukhad", "pasli chal", "chest indrawing",
        "cannot speak full", "struggling to breathe", "blue lips", "choking", "साँस नहीं", "saans phool",
        "shash nite khub koshto", "oopiri aadatam ledu", "moochu", "dam ghut", "severe breathing",
    ],
    "RF_ALTERED_SENSORIUM": [
        "unconscious", "not responding", "unresponsive", "behosh", "hosh nahi", "confused", "confusion",
        "pehchaan nahi", "not recognising", "drowsy", "very sleepy", "kuch yaad nahi", "बेहोश", "होश नहीं",
        "spruha ledu", "spruha kolpoyaru", "sust", "not waking",
    ],
    "RF_SEIZURE": [
        "fits", "jhatke", "convuls", "seizure", "mirgi", "daura", "झटके", "दौरा", "moorcha", "shaking all over",
        "upward rolling eyes", "bit tongue", "jerking",
    ],
    "RF_SEVERE_BLEEDING": [
        "vomiting blood", "blood in vomit", "khoon ki ulti", "black stool", "kaali tatti", "tarry stool",
        "coughing up blood", "coughing blood", "khoon band nahi", "bleeding a lot", "lot of blood", "heavy bleeding",
        "khoon beh", "खून की उल्टी", "खून बंद नहीं",
    ],
    "RF_PREGNANCY_BLEEDING": [
        "bleeding in pregnancy", "pregnancy mein bleeding", "garbh mein khoon", "after delivery", "prasav ke baad",
        "प्रसव के बाद", "khoon aa raha", "vaginal bleeding", "spotting in pregnancy", "delivery ke baad",
    ],
    "RF_ECLAMPSIA_SIGNS": [
        "blurred vision", "dhundhla dikh", "face swelling", "hand swelling", "swollen face", "pre-eclampsia",
        "eclampsia", "pregnant with headache", "pregnancy headache", "sar dard aur dhundhla",
    ],
    "RF_REDUCED_FETAL_MOVEMENT": [
        "baby movements less", "baby movement less", "fetal movement", "baccha hil nahi", "baccha kam hil",
        "child not moving in womb", "pet mein baccha", "movements reduced", "no baby movement", "baby stopped moving",
    ],
    "RF_POISONING": [
        "poison", "pesticide", "insecticide", "rat poison", "chuha maar", "zeher", "keede maarne", "keetnashak",
        "kerosene", "mitti ka tel", "goliyan kha", "overdose", "many tablets", "tablets swallowed", "spraying",
        "ज़हर", "कीटनाशक", "allout", "harpic", "phenyl",
    ],
    "RF_SNAKEBITE": [
        "snake", "snakebite", "saanp", "saap", "paamu", "paambu", "shaap", "साँप", "kobra", "cobra", "viper", "krait",
    ],
    "RF_SCORPION_STING": [
        "scorpion", "bichhu", "bichhoo", "vinchu", "बिच्छू", "thelu", "vrishchik",
    ],
    "RF_SEVERE_DEHYDRATION": [
        "sunken eyes", "aankhein dhansi", "unable to drink", "paani bhi nahi pee", "not drinking", "very little urine",
        "no urine", "peshab band", "peshab nahi", "extremely weak", "skin pinch", "fainting with diarrhoea",
    ],
    "RF_HIGH_FEVER_INFANT": [
        "newborn fever", "infant fever", "2 month fever", "1 month fever",
    ],
    "RF_CHILD_DANGER_SIGNS": [
        "not breastfeed", "doodh nahi pee", "unable to drink", "paani nahi pee", "vomiting everything",
        "kuch bhi khaye ulti", "sab ulti kar", "child lethargic", "baccha sust",
    ],
    "RF_SEPSIS_SIGNS": [
        "cold limbs", "cold clammy", "haath pair thande", "peshab bahut kam", "chemotherapy", "chemo", "cancer",
        "shivering rigors", "sepsis",
    ],
    "RF_MENINGITIS_SIGNS": [
        "neck stiffness", "stiff neck", "gardan akad", "gardan tight", "neck pain with fever", "photophobia",
    ],
    "RF_DENGUE_WARNING": [
        "bleeding gums", "gums se bleeding", "nose bleeding", "naak se khoon", "masoodo se khoon",
        "persistent vomiting", "jo bhi khaye ulti", "dengue warning", "platelet",
    ],
    "RF_SUICIDAL": [
        "suicide", "suicidal", "end life", "ending life", "marne ka", "marne ke", "मरने", "self harm", "self-harm",
        "cut wrist", "nas kaat", "does not want to live", "jeena nahi", "after quarrel", "jhagde ke baad",
    ],
    "RF_ACUTE_PSYCHOSIS_AGITATION": [
        "hearing voices", "violent", "aggressive", "threatening", "breaking things", "tod phod", "maar peet",
        "attacking", "hallucinat", "tie him", "danger to others",
    ],
    "RF_TRAUMA_MAJOR": [
        "hit by truck", "hit by bus", "thrown off", "fell from roof", "fell from tree", "chhat se gir", "ped se gir",
        "first floor", "high speed", "many injuries", "multiple injuries", "head injury", "sar mein chot",
        "sir mein chot", "road accident", "rta", "highway accident", "cannot get up",
    ],
    "RF_ANAPHYLAXIS": [
        "lips and face swollen", "lips swollen", "tongue swollen", "hont aur", "chehra sooj", "hont sooj",
        "throat closing", "gala band", "allergic reaction", "anaphylaxis",
    ],
    "RF_DKA_SIGNS": [
        "very high sugar", "sugar 400", "sugar 500", "hi on glucometer", "deep fast breathing", "ketone", "dka",
    ],
    "RF_HYPOGLYCAEMIA": [
        "sugar low", "low sugar", "hypoglyc", "sugar kam", "sugar down", "kaanp rahi", "kaanp raha",
        "trembling", "sweating after insulin", "insulin ke baad",
    ],
    "RF_HEAT_STROKE": [
        "heat stroke", "loo lag", "sunstroke", "worked in sun", "dhoop mein", "hot skin",
    ],
    "RF_ACUTE_ABDOMEN": [
        "hard belly", "distended belly", "pet phool", "pet patthar", "no stool or gas", "no gas passing",
        "stuck hernia", "hernia painful", "missed period", "period miss", "ectopic",
    ],
    "RF_THUNDERCLAP_HEADACHE": [
        "worst headache", "worst-ever headache", "sar phat", "sir phat", "thunderclap", "sudden severe headache",
    ],
    "RF_TESTICULAR_TORSION": [
        "testicular", "testicle", "scrotum", "scrotal", "goli mein dard", "andkosh",
    ],
    "RF_EYE_EMERGENCY": [
        "chuna", "lime in eye", "chemical in eye", "acid in eye", "tezaab", "sudden loss of vision",
        "vision gone", "aankh se dikhna band", "lost vision", "cannot see suddenly", "chemical splash",
    ],
    "RF_BURNS_MAJOR": [
        "large burn", "major burn", "face burn", "chest burn", "burn on face", "burnt body", "jal gay",
        "fire burn", "boiling water", "stove burst", "cylinder",
    ],
}

UNINFORMATIVE_TEXTS = {
    "", "-", "--", "---", ".", "..", "...", "....", "?", "??", "???", "na", "n/a", "nan", "none", "nil",
    "opd", "opd ticket", "same", "check", "checkup", "xx", "xxx", "asdf", "dikhana hai",
    "dr ko dikhana hai", "doctor ko dikhana hai", "doctor se milna hai", "pt lang not understood",
    "patient not able to explain", "not able to explain", "cant explain", "can't explain", "unknown",
}

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
TELUGU_RE = re.compile(r"[\u0C00-\u0C7F]")
TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]")
BENGALI_RE = re.compile(r"[\u0980-\u09FF]")
LATIN_RE = re.compile(r"[A-Za-z]")


def is_uninformative_complaint(text: str) -> bool:
    cleaned = re.sub(r"\s+", " ", (text or "").strip().lower())
    if cleaned in UNINFORMATIVE_TEXTS:
        return True
    stripped = re.sub(r"[^a-z0-9\u0900-\u0dff]+", "", cleaned)
    return len(stripped) <= 1


def detect_complaint_languages(text: str) -> List[str]:
    """Identify scripts / probable transliterated languages present in complaint text."""
    if not text or not text.strip():
        return []
    langs: List[str] = []
    if DEVANAGARI_RE.search(text):
        langs.append("hi-Deva")
    if TELUGU_RE.search(text):
        langs.append("te-Telu")
    if TAMIL_RE.search(text):
        langs.append("ta-Taml")
    if BENGALI_RE.search(text):
        langs.append("bn-Beng")
    lower = text.lower()
    if any(tok in lower for tok in ("seene", "bukhar", "saans", "dard", "chakkar", "behosh", "ulti", "khansi", "kaan", "pet", "khoon")):
        langs.append("hi-Latn")
    if any(tok in lower for tok in ("noppi", "jwaram", "oopiri", "swasa", "vantulu", "vaanthulu", "chevi", "gontu", "gunde", "neerasam")):
        langs.append("te-Latn")
    if any(tok in lower for tok in ("nenju", "viyarvi", "vaandhi", "irukku", "vali", "moochu")):
        langs.append("ta-Latn")
    if any(tok in lower for tok in ("buke", "byatha", "shash", "koshto", "hochhe", "korchhe")):
        langs.append("bn-Latn")
    if LATIN_RE.search(text) and not any(x.endswith("-Latn") for x in langs):
        langs.append("en")
    elif LATIN_RE.search(text) and any(w in lower for w in ("pain", "fever", "cough", "days", "since", "hours", "mild", "severe", "chest", "baby")):
        if "en" not in langs:
            langs.append("en")
    return langs


def extract_concept_vector(text: str) -> np.ndarray:
    """Return fixed-order concept, red-flag keyword, + script indicator vector for a single complaint string."""
    cleaned = (text or "").lower().strip()
    feats: List[float] = []
    for key in MULTILINGUAL_CONCEPT_LEXICONS:
        hits = sum(1.0 for kw in MULTILINGUAL_CONCEPT_LEXICONS[key] if kw in cleaned)
        feats.append(min(hits, 4.0))
    for rf_code in OFFICIAL_RF_KEYWORDS:
        hit = 1.0 if any(kw in cleaned for kw in OFFICIAL_RF_KEYWORDS[rf_code]) else 0.0
        feats.append(hit)
    feats.append(1.0 if DEVANAGARI_RE.search(text or "") else 0.0)
    feats.append(1.0 if TELUGU_RE.search(text or "") else 0.0)
    feats.append(1.0 if TAMIL_RE.search(text or "") else 0.0)
    feats.append(1.0 if BENGALI_RE.search(text or "") else 0.0)
    feats.append(float(min(len(cleaned), 500)) / 500.0)
    feats.append(1.0 if is_uninformative_complaint(cleaned) else 0.0)
    return np.asarray(feats, dtype=np.float32)


class MultilingualComplaintVectorizer(BaseEstimator, TransformerMixin):
    """Combines word-level TF-IDF, char-wb TF-IDF, and multilingual clinical lexicon features."""

    def __init__(self, max_word_features: int = 5000, max_char_features: int = 6500):
        self.max_word_features = max_word_features
        self.max_char_features = max_char_features

    def fit(self, X: Iterable[str], y=None):
        texts = self._prepare_texts(X)
        self.word_tfidf_ = TfidfVectorizer(
            max_features=self.max_word_features,
            ngram_range=(1, 3),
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
        return ["" if v is None or (isinstance(v, float) and np.isnan(v)) else str(v).strip() for v in items]
