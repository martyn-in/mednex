"""Synthetic 30,000-record multilingual government hospital OPD dataset generator.

Explicitly labelled synthetic demonstration data — never represented as clinical trial data
or an official organizer dataset.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple
import numpy as np
import pandas as pd


COMPLAINT_TEMPLATES: Dict[Tuple[str, int], List[str]] = {
    ("Emergency Medicine", 1): [
        "Patient brought unconscious with gasping breath and low oxygen",
        "Severe accident trauma with active bleeding and dizziness",
        "बेहोश हालत में लाए गए, सांस बहुत कम चल रही है",
        "behosh ho gaye hain aur saans nahi aa rahi hai",
        "స్పృహ కోల్పోయారు ఊపిరి ఆడటం లేదు తీవ్రమైన పరిస్థితి",
        "spruha ledu oopiri aadatam ledu accident debbalu",
        "Sudden collapse at bus stand, unresponsive for 10 minutes",
    ],
    ("Emergency Medicine", 2): [
        "Acute severe trauma after road fall with suspected hypotension",
        "High blood pressure with severe dizziness and sweating",
        "गंभीर चोट और बहुत कमजोरी, चक्कर आ रहे हैं",
        "chot lagne ke baad bahut chakkar aur paseena aa raha hai",
        "తీవ్రమైన దెబ్బ మరియు అధిక రక్తపోటు కళ్ళు తిరుగుతున్నాయి",
        "teevramaina debba kallu tirugutunnayi BP ekkuva undi",
    ],
    ("Cardiology", 1): [
        "Crushing central chest pain radiating to left arm with cold sweats",
        "सीने में तेज दर्द बाएं हाथ तक जा रहा है और पसीना आ रहा है",
        "seene mein tez dard aur paseena, dil tez dhadak raha hai",
        "ఛాతీలో తీవ్రమైన నొప్పి ఎడమ చేతికి పాకుతోంది చెమటలు",
        "chati noppi left arm ki vastondi gunde dada ekkuva undi",
    ],
    ("Cardiology", 2): [
        "Chest heaviness and palpitations since 2 hours on exertion",
        "छाती में भारीपन और दिल की धड़कन तेज है",
        "chhati mein bharipan aur saans phool rahi hai chalne par",
        "గుండె దడ మరియు ఛాతీలో బిగుతుగా ఉంది",
        "gunde noppi konchem aayasam ga undi 2 hours nundi",
    ],
    ("Cardiology", 3): [
        "Intermittent chest discomfort and known hypertension review",
        "हल्का सीने में खिंचाव और बीपी की जांच करानी है",
        "BP high rehta hai aur kabhi kabhi dil tez dhadakta hai",
        "బీపీ ఎక్కువగా ఉంది గుండె దడ అప్పుడప్పుడు వస్తోంది",
        "BP checkup kosam vacharu appudappudu gunde dada",
    ],
    ("Pulmonology", 1): [
        "Severe breathlessness unable to speak full sentences, bluish lips",
        "सांस बिल्कुल नहीं आ रही, दम घुट रहा है",
        "saans lene mein bahut takleef, dam ghut raha hai",
        "ఊపిరి అస్సలు ఆడటం లేదు దమ్ము చాలా ఎక్కువైంది",
        "oopiri asalu aadatam ledu chala dammu ga undi",
    ],
    ("Pulmonology", 2): [
        "Acute asthma wheezing and shortness of breath since morning",
        "तेज खांसी और सांस फूल रही है सुबह से",
        "subah se saans phoolna aur seeti jaisi awaz aa rahi hai",
        "ఉదయం నుండి ఊపిరి ఆడటం కష్టంగా ఉంది దగ్గు ఎక్కువ",
        "udayam nundi swasa kashtam ga undi wheezing ekkuva",
    ],
    ("Pulmonology", 3): [
        "Persistent productive cough with mild fever for 5 days",
        "पांच दिन से खांसी और बलगम आ रहा है",
        "5 din se khansi aur halka saans phoolta hai",
        "ఐదు రోజులుగా దగ్గు కఫం మరియు స్వల్ప ఆయాసం",
        "5 days nundi daggu kapham konchem aayasam",
    ],
    ("Pulmonology", 4): [
        "Dry cough and seasonal wheeze for 1 week, stable",
        "एक हफ्ते से सूखी खांसी है",
        "ek hafte se sukhi khansi hai raat mein",
        "ఒక వారం నుండి పొడి దగ్గు ఉంది",
        "one week nundi podi daggu night ekkuva",
    ],
    ("Neurology", 1): [
        "Ongoing generalized seizure convulsions and unresponsiveness",
        "लगातार दौरा पड़ रहा है और होश नहीं है",
        "daura pad raha hai aur hosh mein nahi hain",
        "మూర్ఛ వచ్చింది ఇంకా స్పృహ రాలేదు",
        "fits vachayi inka spruha loki raledu",
    ],
    ("Neurology", 2): [
        "Sudden right sided weakness, facial droop and slurred speech",
        "अचानक एक तरफ कमजोरी और बोलने में दिक्कत, मुंह टेढ़ा",
        "achanak ek taraf lakwa aur bolne mein dikkat ho rahi hai",
        "అకస్మాత్తుగా ఒక వైపు బలహీనత మాట తడబడుతోంది",
        "sudden ga cheyyi kaalu panicheyatam ledu maata tadabatam",
    ],
    ("Neurology", 3): [
        "Severe throbbing migraine headache with nausea and photophobia",
        "तेज सिर दर्द और चक्कर के साथ उल्टी का मन",
        "tez sir dard aur chakkar aa raha hai subah se",
        "తీవ్రమైన తలనొప్పి మరియు తల తిరుగుతోంది",
        "teevramaina tala noppi kallu tirugutunnayi",
    ],
    ("Neurology", 4): [
        "Frequent tension headache and mild tingling in hands for 10 days",
        "दस दिन से सिर में हल्का दर्द रहता है",
        "10 din se sar dard aur thoda chakkar lagta hai",
        "పది రోజులుగా తలనొప్పిగా ఉంది",
        "10 days nundi tala noppi evening time lo",
    ],
    ("Orthopedics", 2): [
        "Fall from stairs with visible wrist deformity and severe pain",
        "सीढ़ी से गिरने के बाद हाथ की हड्डी में तेज दर्द और सूजन",
        "seedhi se gir gaye, pair mein tez dard aur sujan hai",
        "మెట్ల మీద నుండి పడిపోయారు కాలు కదపలేకపోతున్నారు",
        "metla meeda nundi padipoyaru emuka viriginatlu undi",
    ],
    ("Orthopedics", 3): [
        "Ankle sprain after twisting foot yesterday, unable to bear weight",
        "कल पैर मुड़ गया था, टखने में सूजन और दर्द है",
        "kal pair mud gaya, sujan aur chalne mein dard hai",
        "నిన్న కాలు బెణికింది వాపు మరియు నొప్పి ఉంది",
        "ninna kaalu benikindi vaapu noppi ekkuva undi",
    ],
    ("Orthopedics", 4): [
        "Chronic knee pain while climbing stairs for 3 months",
        "तीन महीने से घुटने में दर्द है चलने में",
        "3 mahine se ghutne aur kamar mein dard rehta hai",
        "మూడు నెలలుగా మోకాలు నొప్పిగా ఉంది",
        "3 months nundi mokaalu noppi nadumu noppi",
    ],
    ("Orthopedics", 5): [
        "Mild lower back stiffness follow-up for physiotherapy review",
        "कमर में हल्का खिंचाव, पुरानी रिपोर्ट दिखानी है",
        "halka kamar dard hai routine checkup",
        "స్వల్ప నడుము నొప్పి రొటీన్ చెకప్",
        "chinna nadumu noppi routine follow up",
    ],
    ("Pediatrics", 2): [
        "3 year old child with high fever, lethargy and fast breathing",
        "छोटे बच्चे को तेज बुखार और सांस तेज चल रही है",
        "chote bacche ko tez bukhar hai aur kuch kha nahi raha",
        "చిన్న పాపకు అధిక జ్వరం మరియు నీరసంగా ఉంది",
        "chinna babu ki ekkuva jwaram oopiri vegam ga undi",
    ],
    ("Pediatrics", 3): [
        "Child with fever and multiple episodes of vomiting since yesterday",
        "बच्चे को कल से बुखार और उल्टी हो रही है",
        "bacche ko bukhar aur ulti ho rahi hai kal se",
        "పిల్లవాడికి నిన్నటి నుండి జ్వరం వాంతులు",
        "pilladu ki jwaram vantulu ninna nundi",
    ],
    ("Pediatrics", 4): [
        "Child with mild fever and runny nose for 2 days, active",
        "बच्चे को दो दिन से हल्का बुखार और जुकाम है",
        "bacche ko halka bukhar aur sardi hai",
        "బాబుకు రెండు రోజులుగా జలుబు స్వల్ప జ్వరం",
        "papa ki 2 days nundi jalubu chinna jwaram",
    ],
    ("Pediatrics", 5): [
        "Pediatric routine growth and immunization schedule review",
        "बच्चे के टीकाकरण और रूटीन जांच के लिए आए हैं",
        "bacche ka vaccination aur routine checkup",
        "పిల్లల టీకా మరియు సాధారణ తనిఖీ",
        "pillala teeka kosam routine checkup",
    ],
    ("ENT", 3): [
        "Acute severe ear pain with fever and reduced hearing for 2 days",
        "दो दिन से कान में तेज दर्द और बुखार है",
        "kaan mein tez dard aur gale mein sujan hai",
        "రెండు రోజులుగా చెవిలో తీవ్రమైన నొప్పి మరియు జ్వరం",
        "2 days nundi chevi lo chala noppi jwaram",
    ],
    ("ENT", 4): [
        "Sore throat, tonsil discomfort and nasal congestion for 4 days",
        "चार दिन से गले में खराश और नाक बंद है",
        "4 din se gala kharab aur naak band hai",
        "నాలుగు రోజులుగా గొంతు నొప్పి ముక్కు దిబ్బడ",
        "4 days nundi gontu noppi mukku block",
    ],
    ("ENT", 5): [
        "Mild ear itching and wax sensation for 2 weeks",
        "कान में हल्की खुजली और भारीपन है",
        "kaan mein halka bharipan hai routine safai",
        "చెవిలో స్వల్ప దురద ఉంది",
        "chevi lo chinna durada routine checkup",
    ],
    ("General Medicine", 2): [
        "High fever 40C with severe chills, hypotension risk and vomiting",
        "तेज बुखार और बहुत कमजोरी के साथ लगातार उल्टी",
        "tez bukhar, thand aur bahut kamzori lag rahi hai",
        "తీవ్రమైన జ్వరం చలి మరియు వాంతులు నీరసం",
        "ekkuva jwaram chali vantulu chala neerasam ga undi",
    ],
    ("General Medicine", 3): [
        "Moderate fever, body ache and abdominal pain for 3 days",
        "तीन दिन से बुखार, बदन दर्द और पेट दर्द है",
        "3 din se bukhar, badan dard aur pet mein dard hai",
        "మూడు రోజులుగా జ్వరం ఒళ్ళు నొప్పులు కడుపు నొప్పి",
        "3 days nundi jwaram ullu noppi kadupu noppi",
    ],
    ("General Medicine", 4): [
        "Mild viral fever, fatigue and sore throat for 2 days",
        "दो दिन से हल्का बुखार और कमजोरी है",
        "2 din se halka bukhar aur kamzori hai",
        "రెండు రోజులుగా స్వల్ప జ్వరం నీరసం",
        "2 days nundi chinna jwaram neerasam",
    ],
    ("General Medicine", 5): [
        "Routine diabetes and hypertension medication refill checkup",
        "शुगर और बीपी की नियमित दवा लिखवाने आए हैं",
        "sugar BP ki regular dawai aur checkup ke liye",
        "షుగర్ మరియు బీపీ మందుల కోసం రొటీన్ చెకప్",
        "sugar BP tablets refill kosam routine visit",
    ],
}

KNOWN_CONDITIONS_POOL = [
    "None",
    "Hypertension",
    "Type 2 Diabetes",
    "Asthma",
    "Coronary Artery Disease",
    "Hypertension, Type 2 Diabetes",
    "COPD",
    "Migraine",
    "Osteoarthritis",
    "Hypothyroidism",
]

MEDICATIONS_POOL = [
    "None",
    "Metformin 500mg",
    "Amlodipine 5mg",
    "Salbutamol inhaler",
    "Aspirin 75mg, Atorvastatin 20mg",
    "Paracetamol PRN",
    "Telmisartan 40mg",
    "Levothyroxine 50mcg",
]


def generate_synthetic_dataset(
    n_records: int = 30000,
    seed: int = 42,
    output_path: Path | None = None,
) -> pd.DataFrame:
    """Generate n_records realistic, noisy, multilingual synthetic government hospital OPD records."""
    rng = np.random.default_rng(seed)

    # Realistic overloaded government hospital OPD mix across (department, triage_level)
    bucket_weights: List[Tuple[str, int, float]] = [
        ("Emergency Medicine", 1, 0.025),
        ("Emergency Medicine", 2, 0.035),
        ("Cardiology", 1, 0.015),
        ("Cardiology", 2, 0.035),
        ("Cardiology", 3, 0.040),
        ("Pulmonology", 1, 0.010),
        ("Pulmonology", 2, 0.030),
        ("Pulmonology", 3, 0.055),
        ("Pulmonology", 4, 0.035),
        ("Neurology", 1, 0.008),
        ("Neurology", 2, 0.022),
        ("Neurology", 3, 0.045),
        ("Neurology", 4, 0.035),
        ("Orthopedics", 2, 0.015),
        ("Orthopedics", 3, 0.055),
        ("Orthopedics", 4, 0.065),
        ("Orthopedics", 5, 0.035),
        ("Pediatrics", 2, 0.020),
        ("Pediatrics", 3, 0.045),
        ("Pediatrics", 4, 0.055),
        ("Pediatrics", 5, 0.030),
        ("ENT", 3, 0.030),
        ("ENT", 4, 0.050),
        ("ENT", 5, 0.030),
        ("General Medicine", 2, 0.020),
        ("General Medicine", 3, 0.070),
        ("General Medicine", 4, 0.085),
        ("General Medicine", 5, 0.015 + 0.000),
    ]
    # Rebalance General Medicine 5 so total sums cleanly & matches typical routine OPD load
    bucket_weights[-1] = ("General Medicine", 5, 0.115)
    probs = np.array([w for _, _, w in bucket_weights], dtype=np.float64)
    probs /= probs.sum()

    chosen_idx = rng.choice(len(bucket_weights), size=n_records, p=probs)

    rows: List[Dict] = []
    sex_choices = ["male", "female", "other"]
    sex_probs = [0.51, 0.48, 0.01]

    for i in range(n_records):
        dept, lvl = bucket_weights[chosen_idx[i]][0], bucket_weights[chosen_idx[i]][1]
        templates = COMPLAINT_TEMPLATES[(dept, lvl)]
        complaint = templates[int(rng.integers(0, len(templates)))]

        # Add realistic clinical ambiguity / multi-symptom overlap (~12% of records)
        # so the synthetic benchmark mirrors real noisy OPD intake rather than trivial templates
        if rng.random() < 0.08:
            ambiguous_phrases = [
                "general uneasiness and feeling unwell since yesterday",
                "thakan aur tabiyat theek nahi lag rahi hai",
                "konchem ibbandi ga undi neerasam",
                "weakness with mild discomfort and poor appetite",
                "अच्छा महसूस नहीं हो रहा, कमजोरी है",
                "ఒళ్ళు నలతగా ఉంది",
            ]
            complaint = ambiguous_phrases[int(rng.integers(0, len(ambiguous_phrases)))]

        if dept == "Pediatrics":
            age = int(rng.integers(0, 15))
        elif dept == "Cardiology" and lvl <= 3:
            age = int(np.clip(rng.normal(56, 14), 24, 92))
        else:
            age = int(np.clip(rng.normal(39, 19), 15, 92))

        sex = sex_choices[int(rng.choice(3, p=sex_probs))]

        # Simulate realistic vital distributions with natural overlap & clinical noise
        if lvl == 1:
            sbp = float(np.clip(rng.normal(92, 22), 55, 195))
            dbp = float(np.clip(sbp * rng.uniform(0.55, 0.72), 35, 120))
            pulse = float(np.clip(rng.normal(120, 24), 38, 175))
            spo2 = float(np.clip(rng.normal(88, 6.0), 68, 99))
            temp_c = float(np.clip(rng.normal(37.8, 1.4), 35.0, 41.2))
            dur_hours = float(np.clip(rng.exponential(5.0), 0.2, 48))
        elif lvl == 2:
            sbp = float(np.clip(rng.normal(144 if dept == "Cardiology" else 132, 30), 78, 210))
            dbp = float(np.clip(sbp * rng.uniform(0.58, 0.70), 48, 130))
            pulse = float(np.clip(rng.normal(108, 20), 44, 155))
            spo2 = float(np.clip(rng.normal(93.5, 3.5), 84, 100))
            temp_c = float(np.clip(rng.normal(38.3, 1.2), 36.0, 40.8))
            dur_hours = float(np.clip(rng.exponential(14.0), 0.5, 96))
        elif lvl == 3:
            sbp = float(np.clip(rng.normal(128, 20), 90, 180))
            dbp = float(np.clip(sbp * rng.uniform(0.58, 0.68), 58, 108))
            pulse = float(np.clip(rng.normal(92, 15), 56, 132))
            spo2 = float(np.clip(rng.normal(96.5, 2.2), 90, 100))
            temp_c = float(np.clip(rng.normal(37.9, 1.0), 36.2, 40.0))
            dur_hours = float(np.clip(rng.exponential(48.0), 2, 240))
        elif lvl == 4:
            sbp = float(np.clip(rng.normal(123, 15), 95, 162))
            dbp = float(np.clip(sbp * rng.uniform(0.60, 0.68), 60, 98))
            pulse = float(np.clip(rng.normal(82, 12), 56, 114))
            spo2 = float(np.clip(rng.normal(97.8, 1.4), 93, 100))
            temp_c = float(np.clip(rng.normal(37.3, 0.75), 36.2, 39.2))
            dur_hours = float(np.clip(rng.exponential(96.0), 6, 720))
        else:
            sbp = float(np.clip(rng.normal(121, 14), 98, 155))
            dbp = float(np.clip(sbp * rng.uniform(0.60, 0.67), 62, 94))
            pulse = float(np.clip(rng.normal(77, 10), 56, 104))
            spo2 = float(np.clip(rng.normal(98.4, 1.0), 95, 100))
            temp_c = float(np.clip(rng.normal(36.9, 0.45), 36.0, 38.2))
            dur_hours = float(np.clip(rng.exponential(240.0), 12, 2400))

        # Simulate borderline clinician re-grading (~6% adjacent priority overlap)
        if rng.random() < 0.06:
            if lvl == 3:
                lvl = int(rng.choice([2, 4]))
            elif lvl == 4:
                lvl = int(rng.choice([3, 5]))
            elif lvl == 5:
                lvl = 4

        # Randomly record temperature in Fahrenheit ~45% of the time (as in Indian OPDs)
        if rng.random() < 0.45:
            temp_val = round(temp_c * 9.0 / 5.0 + 32.0, 1)
            temp_unit = "F"
        else:
            temp_val = round(temp_c, 1)
            temp_unit = "C"

        # Inject realistic missing vitals (~10% chance per vital)
        sbp_out = None if rng.random() < 0.08 else round(sbp)
        dbp_out = None if (sbp_out is None or rng.random() < 0.03) else round(dbp)
        pulse_out = None if rng.random() < 0.06 else round(pulse)
        spo2_out = None if rng.random() < 0.09 else round(spo2)
        if rng.random() < 0.06:
            temp_val = None
            temp_unit = ""
        # Inject rare ~1.5% unit entry error (e.g. Fahrenheit number tagged as C) to train robustness
        elif rng.random() < 0.015:
            temp_val = round(temp_c * 9.0 / 5.0 + 32.0, 1)
            temp_unit = "C"

        known_cond = KNOWN_CONDITIONS_POOL[int(rng.integers(0, len(KNOWN_CONDITIONS_POOL)))]
        if lvl == 5 and "routine" in complaint.lower():
            known_cond = "Hypertension, Type 2 Diabetes"
        med = MEDICATIONS_POOL[int(rng.integers(0, len(MEDICATIONS_POOL)))]

        rows.append(
            {
                "synthetic_record_id": f"SYN-TRN-{i + 1:06d}",
                "age": age,
                "sex": sex,
                "chief_complaint": complaint,
                "symptom_duration_hours": round(dur_hours, 1),
                "systolic_bp": sbp_out,
                "diastolic_bp": dbp_out,
                "pulse_rate": pulse_out,
                "temperature": temp_val,
                "temperature_unit": temp_unit,
                "spo2": spo2_out,
                "known_conditions": known_cond,
                "current_medications": med,
                "additional_observations": "Synthetic OPD intake record",
                "triage_level": lvl,
                "department": dept,
                "record_origin": "synthetic_demo_generator",
            }
        )

    df = pd.DataFrame(rows)
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(output_path, index=False)
    return df
