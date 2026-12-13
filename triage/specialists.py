# This is a suggestion only, not a diagnosis.
SPECIALTY_BY_SYMPTOM = {
    "severe_bleeding": "Emergency Medicine",
    "unresponsive": "Emergency Medicine",
    "stroke_signs": "Neurology",
    "chest_pain_severe": "Cardiology",
    "breathing_severe": "Pulmonology",
    "cannot_speak_sentences": "Pulmonology",
    "blue_lips": "Pulmonology",
    "cough": "General Medicine",
}


def suggested_specialist(symptoms):
    """Return a suggestion based on the first matching symptom code."""
    selected = set(symptoms)
    for code, specialty in SPECIALTY_BY_SYMPTOM.items():
        if code in selected:
            return specialty
    return "General Medicine"
