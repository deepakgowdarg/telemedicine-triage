# Questions reviewed for prototype use only. Must be checked by a clinician.
QUESTION_BANK = (
    {
        "id": "breathing_difficulty_now",
        "text": "Are you struggling to breathe, unable to speak full sentences, or noticing blue or grey lips?",
        "symptom_codes": ("breathing_severe", "cannot_speak_sentences", "blue_lips"),
        "answer_type": "yes_no",
        "red_flag": True,
    },
    {
        "id": "fainting_now",
        "text": "Have you fainted or become unresponsive during this episode?",
        "symptom_codes": ("fainting", "unresponsive"),
        "answer_type": "yes_no",
        "red_flag": True,
    },
    {
        "id": "chest_pain_spreading",
        "text": "Is the chest pain spreading to your arm, jaw, back, or shoulder?",
        "symptom_codes": ("chest_pain_severe",),
        "answer_type": "yes_no",
        "red_flag": True,
    },
    {
        "id": "blood_present",
        "text": "Have you noticed blood in your cough or vomit, or bleeding that will not stop?",
        "symptom_codes": ("cough", "persistent_vomiting", "severe_bleeding"),
        "answer_type": "yes_no",
        "red_flag": True,
    },
    {
        "id": "cough_duration",
        "text": "How long have you had the cough?",
        "symptom_codes": ("cough",),
        "answer_type": "short_text",
        "red_flag": False,
    },
    {
        "id": "cough_breathlessness",
        "text": "Does the cough make you short of breath?",
        "symptom_codes": ("cough",),
        "answer_type": "yes_no",
        "red_flag": False,
    },
    {
        "id": "fever_duration",
        "text": "How long have you had the fever?",
        "symptom_codes": ("high_fever",),
        "answer_type": "short_text",
        "red_flag": False,
    },
    {
        "id": "fever_chills",
        "text": "Have you also had chills?",
        "symptom_codes": ("high_fever",),
        "answer_type": "yes_no",
        "red_flag": False,
    },
    {
        "id": "headache_sudden",
        "text": "Did the headache start suddenly?",
        "symptom_codes": ("mild_headache",),
        "answer_type": "yes_no",
        "red_flag": False,
    },
    {
        "id": "headache_duration",
        "text": "How long have you had the headache?",
        "symptom_codes": ("mild_headache",),
        "answer_type": "short_text",
        "red_flag": False,
    },
    {
        "id": "pain_location",
        "text": "Where are you feeling the pain?",
        "symptom_codes": ("moderate_pain",),
        "answer_type": "short_text",
        "red_flag": False,
    },
    {
        "id": "pain_worsening",
        "text": "Has the pain been getting worse?",
        "symptom_codes": ("moderate_pain",),
        "answer_type": "yes_no",
        "red_flag": False,
    },
    {
        "id": "bleeding_amount",
        "text": "Where is the bleeding, and when did it start?",
        "symptom_codes": ("severe_bleeding",),
        "answer_type": "short_text",
        "red_flag": False,
    },
    {
        "id": "fainting_repeated",
        "text": "Has this happened more than once?",
        "symptom_codes": ("fainting",),
        "answer_type": "yes_no",
        "red_flag": False,
    },
    {
        "id": "nausea_fluids",
        "text": "Are you able to keep fluids down?",
        "symptom_codes": ("persistent_vomiting",),
        "answer_type": "yes_no",
        "red_flag": False,
    },
    {
        "id": "nausea_duration",
        "text": "How long have you felt nauseated or been vomiting?",
        "symptom_codes": ("persistent_vomiting",),
        "answer_type": "short_text",
        "red_flag": False,
    },
)

QUESTION_BY_ID = {question["id"]: question for question in QUESTION_BANK}
MAX_QUESTIONS = 4


def next_question(symptoms, answers):
    """Return the next unanswered applicable prompt, with red flags first."""
    selected = set(symptoms)
    answered = {
        question_id
        for question_id, answer in answers.items()
        if question_id in QUESTION_BY_ID and str(answer).strip()
    }
    if len(answered) >= MAX_QUESTIONS:
        return None

    ordered_questions = sorted(QUESTION_BANK, key=lambda question: not question["red_flag"])
    for question in ordered_questions:
        if (
            question["id"] not in answered
            and selected.intersection(question["symptom_codes"])
        ):
            return question
    return None
