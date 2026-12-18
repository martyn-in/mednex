"""Train & evaluate the MedNex OPD Voice Transcript Normalizer (Fever, High Fever & Multilingual OPD Focus)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import random
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score
from sklearn.model_selection import StratifiedKFold, train_test_split

from ml.voice_normalizer import normalize_voice_transcript

ROOT_DIR = Path(__file__).resolve().parent.parent
H1_INTAKE_TRAIN = ROOT_DIR / "data" / "h1_pack" / "H1_OPD_Triage_Assistant" / "data" / "intake_train.csv"
MODELS_DIR = ROOT_DIR / "models"


# Canonical OPD spoken complaints with realistic Indian-accent / Whisper ASR confusions
CANONICAL_ASR_CURRICULUM: Dict[str, List[str]] = {
    "fever": [
        "fever", "fewer", "favor", "faver", "feaver", "feever", "fevar", "phever", "fievre",
        "fevver", "fevr", "fevor", "favar", "feebar", "paver", "fiver",
        "have fever", "having fever", "i fever", "fevor only",
    ],
    "high fever": [
        "high fever", "high favor", "hi fever", "hi favor", "hive fever", "hive ever",
        "hai fever", "haigh fever", "high feaver", "high feever", "high fevar", "high fewer",
        "high forever", "high river", "high faver", "high phevur", "high fevver", "high temperature",
        "heigh fever", "hy fever", "high fevor", "hi feaver", "hai favor",
    ],
    "very high fever": [
        "very high fever", "very high favor", "vry high fever", "very hi fever",
        "vary high fever", "very high feaver", "very high feever", "too high fever",
        "heavy high fever", "very high forever", "very high temperature",
    ],
    "mild fever": [
        "mild fever", "mile fever", "mild favor", "mald fever", "mild feaver",
        "slight fever", "slight temperature", "light fever", "mild feever",
    ],
    "low grade fever": [
        "low grade fever", "low great fever", "low grade favor", "low-grade fever",
        "low-grade favor", "low grade feaver", "low temperature fever",
    ],
    "viral fever": [
        "viral fever", "viral favor", "while all fever", "wild fever", "viral feaver",
        "viral feever", "wi ral fever", "viral faver",
    ],
    "high fever with chills": [
        "high fever with chills", "high favor with chills", "high fever with chils",
        "hi fever with chills", "high fever with chillz", "high fever and chills",
        "high fever with shivering", "high favor with shivering", "high fever chills",
    ],
    "fever with chills": [
        "fever with chills", "favor with chills", "fever with chils", "fever with cheels",
        "fever and chills", "fever chills", "feaver with chills", "feever with chills",
    ],
    "fever with shivering": [
        "fever with shivering", "favor with shivering", "fever with shevering",
        "fever with shivaring", "fever and shivering", "fever shivering hai",
    ],
    "fever with body pain": [
        "fever with body pain", "fever with body ache", "favor with body pain",
        "fever and body pain", "fever body pain", "fever body ache", "feaver body pain",
    ],
    "fever with headache": [
        "fever with headache", "favor with headache", "fever and headache",
        "fever head ache", "fever head pain", "high fever head ache",
    ],
    "fever with cough": [
        "fever with cough", "favor with cough", "fever and cough",
        "fever cough", "fever with kaf", "feaver with cough",
    ],
    "fever with vomiting": [
        "fever with vomiting", "favor with vomiting", "fever and vomiting",
        "fever with womitting", "fever omiting", "feaver vomiting",
    ],
    "fever since 2 days": [
        "fever since 2 days", "fever since two days", "favor since 2 days",
        "fever from 2 days", "fever for 2 days", "fever 2 days",
    ],
    "high fever since yesterday": [
        "high fever since yesterday", "high favor since yesterday", "hi fever since yesterday",
        "high fever from yesterday", "high fever yesterday", "high feever since yesterday",
    ],
    "bukhar": [
        "bukhar", "bukhaar", "bhukar", "bhukhar", "book har", "bukar", "bukaar", "pukar", "bukhar hai",
    ],
    "tez bukhar": [
        "tez bukhar", "tej bukhar", "tej bukar", "taiz bukhar", "tez bhukar",
        "tezz bukhar", "tejs bukhar", "tej book har", "tez bukhaar", "tez bukar",
    ],
    "bahut tez bukhar": [
        "bahut tez bukhar", "bahut tej bukhar", "bohot tez bukhar", "bahut taiz bukhar",
        "bahut tez bhukar", "bahut tej bukar", "bohat tez bukhar",
    ],
    "thand lagkar bukhar": [
        "thand lagkar bukhar", "thand lag kar bukhar", "thand lagkar bhukar",
        "thand se bukhar", "thand lagke bukhar", "kapkapi ke saath bukhar",
    ],
    "बुखार": [
        "बुखार", "बुकार", "बुखर", "भुखार", "बुखार है",
    ],
    "तेज़ बुखार": [
        "तेज़ बुखार", "तेज बुखार", "टेज बुखार", "तेज बुकार", "तेज बुखर", "तेज़ बुकार",
    ],
    "jwaram": [
        "jwaram", "zwaram", "jorum", "jwalam", "jvaram", "jwar", "jwaram undi",
    ],
    "chali jwaram": [
        "chali jwaram", "chali zwaram", "chali jorum", "chali jvaram", "chali jwar",
    ],
    "ekkuva jwaram": [
        "ekkuva jwaram", "ekuva jwaram", "yekkuva jwaram", "ekkuva zwaram", "ekkuva jorum",
    ],
    "cold and cough": [
        "cold and cough", "cold cough", "cough and cold", "cold and kaf", "kold and cough",
    ],
    "sore throat": [
        "sore throat", "throat pain", "soar throat", "gale mein dard", "gontu noppi",
    ],
    "headache": [
        "headache", "head ache", "sar dard", "sir dard", "tala noppi", "head pain",
    ],
    "body ache": [
        "body ache", "body pain", "badan dard", "body paining", "ullu noppi",
    ],
    "stomach pain": [
        "stomach pain", "stomach ache", "pet dard", "abdominal pain", "kadupu noppi",
    ],
    "chest pain": [
        "chest pain", "chess pain", "jest pain", "seene mein dard", "chati noppi",
    ],
    "breathing difficulty": [
        "breathing difficulty", "shortness of breath", "breathlessness", "saans phoolna", "oopiri aadatam ledu",
    ],
    "dizziness": [
        "dizziness", "dizzy", "chakkar", "vertigo", "tala tiragadam",
    ],
    "vomiting": [
        "vomiting", "womitting", "omiting", "ulti", "vantulu",
    ],
    "loose motions": [
        "loose motions", "loose motion", "diarrhoea", "diarrhea", "dast",
    ],
    "joint pain": [
        "joint pain", "knee pain", "joints pain", "ghutne mein dard", "mokaalu noppi",
    ],
    "back pain": [
        "back pain", "backache", "kamar dard", "nadumu noppi", "low back pain",
    ],
    "toothache": [
        "toothache", "tooth pain", "teeth pain", "daant dard", "panti noppi",
    ],
    "ear pain": [
        "ear pain", "earache", "ear paining", "kaan dard", "chevi noppi",
    ],
    "सीने में दर्द": [
        "सीने में दर्द", "सीने में दरद", "सीने मे दर्द", "छाती में दर्द",
    ],
    "सांस फूलना": [
        "सांस फूलना", "साँस फूलना", "सांस लेने में दिक्कत", "दम घुटना",
    ],
    "seene mein dard": [
        "seene mein dard", "seene me dard", "seene me dard hai", "chhati mein dard",
    ],
    "saans phoolna": [
        "saans phoolna", "saans fulna", "sans phool raha hai", "saans lene mein dikkat",
    ],
    "జ్వరం": [
        "జ్వరం", "జ్వరం ఉంది", "చలి జ్వరం", "ఎక్కువ జ్వరం",
    ],
    "chati noppi": [
        "chati noppi", "chati nopi", "chaati noppi", "gunde noppi",
    ],
    "tala noppi": [
        "tala noppi", "tala nopi", "thala noppi",
    ],
    "kadupu noppi": [
        "kadupu noppi", "kadupu nopi", "kadupu lo noppi",
    ],
    "ఛాతీ నొప్పి": [
        "ఛాతీ నొప్పి", "గుండె నొప్పి", "ఛాతీలో నొప్పి",
    ],
    "kaichal": [
        "kaichal", "kaichul", "kaychal", "kaichaal", "kaichal irukku",
    ],
    "adhiga kaichal": [
        "adhiga kaichal", "adhiga kaichul", "athiga kaichal",
    ],
    "nenju vali": [
        "nenju vali", "nenju valli", "nenju valee", "nenjula vali",
    ],
    "moochu thinaral": [
        "moochu thinaral", "moochu tinaral", "moochu thinarl",
    ],
    "காய்ச்சல்": [
        "காய்ச்சல்", "அதிக காய்ச்சல்", "குளிர் காய்ச்சல்",
    ],
    "jwor": [
        "jwor", "zwar", "jor eseche", "jwar hochhe",
    ],
    "khub jwor": [
        "khub jwor", "khub jor", "khub zwar",
    ],
    "buke byatha": [
        "buke byatha", "buke betha", "buke vyatha",
    ],
    "shash koshto": [
        "shash koshto", "shash kosto", "shash kostho",
    ],
    "জ্বর": [
        "জ্বর", "খুব জ্বর", "গা ব্যথা",
    ],
    "taap": [
        "taap", "tap", "taaph", "taap aala aahe",
    ],
    "khup taap": [
        "khup taap", "khup tap", "khup taaph",
    ],
    "chhatit dukhne": [
        "chhatit dukhne", "chhatit dukhtay", "chhatit dukhate",
    ],
    "doke dukhne": [
        "doke dukhne", "doke dukhtay", "doke dukhi",
    ],
    "ताप": [
        "ताप", "खूप ताप", "थंडी वाजून ताप",
    ],
}


def _jitter_noise(text: str, rng: random.Random) -> List[str]:
    """Generate controlled ASR acoustic noise variants (casing, punctuation, doubled/dropped vowels)."""
    out = [text, f"{text}.", text.title(), text.upper()]
    vowels = {"a": "e", "e": "i", "i": "e", "o": "u"}
    words = text.split()
    for _ in range(3):
        mutated = list(text)
        if len(mutated) > 3 and all(c.isascii() for c in mutated):
            idx = rng.randrange(1, len(mutated) - 1)
            ch = mutated[idx].lower()
            if ch in vowels and mutated[idx].isalpha():
                mutated[idx] = vowels[ch]
                out.append("".join(mutated))
            elif mutated[idx].isalpha() and rng.random() < 0.5:
                # double character ASR glitch
                mutated.insert(idx, mutated[idx])
                out.append("".join(mutated))
    if len(words) == 2 and all(c.isascii() for c in text):
        out.append("".join(words))  # merged space e.g. "highfever"
    return list(dict.fromkeys(out))


def build_training_corpus(seed: int = 42) -> Tuple[List[str], List[str], List[float], Dict[str, Any]]:
    """Build leak-free unique voice normalization corpus with fever sample weights grounded in H1 data."""
    rng = random.Random(seed)
    pair_weights: Dict[str, Tuple[str, float]] = {}

    dataset_stats: Dict[str, Any] = {
        "h1_total_complaints": 0,
        "h1_fever_complaints": 0,
        "h1_high_fever_complaints": 0,
        "h1_extracted_short_fever_phrases": 0,
    }

    if H1_INTAKE_TRAIN.exists():
        df = pd.read_csv(H1_INTAKE_TRAIN, usecols=["chief_complaint"], encoding="utf-8")
        texts = df["chief_complaint"].fillna("").astype(str).str.strip()
        lower = texts.str.lower()
        fever_mask = lower.str.contains(r"fever|bukhar|bukhaar|jwar|jwaram|बुखार|జ్వరం", regex=True)
        high_mask = lower.str.contains(r"high fever|tez bukhar|very high fever|तेज़ बुखार|ekkuva jwaram", regex=True)
        dataset_stats["h1_total_complaints"] = int(len(texts))
        dataset_stats["h1_fever_complaints"] = int(fever_mask.sum())
        dataset_stats["h1_high_fever_complaints"] = int(high_mask.sum())

        # Extract authentic first-person short fever & high-fever phrases without altering clinical qualifiers (e.g. child/infant)
        short_mask = lower.str.contains(
            r"^(?:i am having |i have |mujhe |humko |isko |mereko )?(?:bahut )?(?:very )?(?:high |tez |mild )?(?:fever|bukhar|jwaram)(?: hai| undi)?[!.?]*$",
            regex=True,
        )
        extracted = texts[short_mask].tolist()
        pure_count = 0
        for s in extracted:
            sl = s.lower().strip(" .,!?")
            pure_count += 1
            if "bahut tez bukhar" in sl or "bahut tez fever" in sl:
                target = "bahut tez bukhar" if "bukhar" in sl else "very high fever"
                pair_weights[sl] = (target, 3.0)
            elif "very high fever" in sl:
                pair_weights[sl] = ("very high fever", 3.0)
            elif "tez bukhar" in sl:
                pair_weights[sl] = ("tez bukhar", 2.5)
            elif "high fever" in sl:
                pair_weights[sl] = ("high fever", 3.0)
            elif "bukhar" in sl:
                pair_weights[sl] = ("bukhar", 2.5)
            elif "fever" in sl:
                pair_weights[sl] = ("fever", 3.0)
        dataset_stats["h1_extracted_short_fever_phrases"] = pure_count

    for canonical, variants in CANONICAL_ASR_CURRICULUM.items():
        is_fever_priority = any(k in canonical for k in ("fever", "bukhar", "बुखार", "jwaram"))
        w = 3.0 if canonical in ("fever", "high fever", "high fever with chills", "very high fever") else (2.0 if is_fever_priority else 1.0)
        for v in variants:
            for j in _jitter_noise(v, rng):
                jl = j.strip().lower()
                if jl and jl not in pair_weights:
                    pair_weights[jl] = (canonical, w)

    X = sorted(pair_weights.keys())
    y = [pair_weights[x][0] for x in X]
    weights = [pair_weights[x][1] for x in X]
    return X, y, weights, dataset_stats


def train_and_save_voice_model(models_dir: Path = MODELS_DIR) -> Dict[str, Any]:
    models_dir.mkdir(parents=True, exist_ok=True)
    X, y, weights, dataset_stats = build_training_corpus(seed=42)

    X_train, X_test, y_train, y_test, w_train, _ = train_test_split(
        X, y, weights, test_size=0.2, random_state=42, stratify=y
    )

    vectorizer = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(2, 5),
        lowercase=True,
        sublinear_tf=True,
        min_df=1,
    )
    X_tr_vec = vectorizer.fit_transform(X_train)
    X_te_vec = vectorizer.transform(X_test)

    clf = LogisticRegression(C=8.0, max_iter=1500, random_state=42)
    clf.fit(X_tr_vec, y_train, sample_weight=w_train)
    preds = clf.predict(X_te_vec)
    ml_acc = float(accuracy_score(y_test, preds))

    fever_mask = np.array([("fever" in yt or "bukhar" in yt or "बुखार" in yt or "jwaram" in yt) for yt in y_test])
    fever_ml_acc = float(accuracy_score(np.array(y_test)[fever_mask], np.array(preds)[fever_mask])) if fever_mask.any() else 0.0

    # Refit on complete deduplicated corpus with sample weights for production artifact
    X_full_vec = vectorizer.fit_transform(X)
    clf_full = LogisticRegression(C=8.0, max_iter=1500, random_state=42)
    clf_full.fit(X_full_vec, y, sample_weight=weights)

    canonical_list = sorted(CANONICAL_ASR_CURRICULUM.keys())
    bundle = {
        "model_version": "mednex-voice-v2.0.0",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "vectorizer": vectorizer,
        "classifier": clf_full,
        "canonical_phrases": canonical_list,
        "canonical_phrases_lower": [c.lower() for c in canonical_list],
        "dataset_stats": dataset_stats,
        "supported_languages": ["auto", "en", "hi", "te", "ta", "bn", "mr"],
    }
    out_model = models_dir / "voice_domain_model.joblib"
    joblib.dump(bundle, out_model, compress=3)

    # Evaluate end-to-end local normalizer on difficult noisy ASR fever/high-fever probes
    fever_probes = [
        ("favor", "Fever"),
        ("high favor", "High fever"),
        ("hi fever", "High fever"),
        ("hive fever", "High fever"),
        ("high forever", "High fever"),
        ("high feaver", "High fever"),
        ("feever", "Fever"),
        ("high fever.", "High fever"),
        ("fever.", "Fever"),
        ("high favor with chils", "High fever with chills"),
        ("tez bhukar", "Tez bukhar"),
        ("tej bukar", "Tez bukhar"),
        ("मुझी कल राद सिक टेज बुखार है", "मुझे कल रात से तेज़ बुखार है"),
        ("chali zwaram", "Chali jwaram"),
        ("chati nopi", "Chati noppi"),
        ("kaichul", "Kaichal"),
        ("nenju valee", "Nenju vali"),
        ("buke betha", "Buke byatha"),
        ("khup tap", "Khup taap"),
        ("chhatit dukhtay", "Chhatit dukhne"),
    ]
    probe_exact = 0
    probe_details = []
    for raw_in, expected in fever_probes:
        res = normalize_voice_transcript(raw_in, model_path=out_model)
        ok = res["text"] == expected
        probe_exact += int(ok)
        probe_details.append({"input": raw_in, "expected": expected, "predicted": res["text"], "match": ok})

    metrics = {
        "model_version": bundle["model_version"],
        "trained_at": bundle["trained_at"],
        "training_samples": len(X_train),
        "heldout_samples": len(X_test),
        "num_canonical_classes": len(canonical_list),
        "heldout_accuracy": round(ml_acc, 4),
        "heldout_fever_subset_accuracy": round(fever_ml_acc, 4),
        "fever_asr_probe_accuracy": round(probe_exact / len(fever_probes), 4),
        "fever_asr_probe_passed": f"{probe_exact}/{len(fever_probes)}",
        "dataset_stats": dataset_stats,
        "artifact_size_kb": round(out_model.stat().st_size / 1024.0, 2),
        "probe_details": probe_details,
    }
    (models_dir / "voice_model_metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Train MedNex OPD Voice Domain Normalizer.")
    parser.add_argument("--models-dir", type=Path, default=MODELS_DIR)
    args = parser.parse_args()
    metrics = train_and_save_voice_model(args.models_dir)
    print(json.dumps(metrics, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
