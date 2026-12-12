# Each symptom has a short code (saved in the database) and a label (shown to the user)
SYMPTOMS = [
    # General emergency warning signs (always checked)
    ("chest_pain_severe", "Severe chest pain or pressure"),
    ("breathing_severe", "Severe difficulty breathing"),
    ("cannot_speak_sentences", "Cannot speak full sentences because of breathlessness"),
    ("blue_lips", "Blue or grey lips or face"),
    ("unresponsive", "Collapsed or not responding"),
    ("stroke_signs", "Face drooping, arm weakness or slurred speech"),
    ("severe_bleeding", "Bleeding that will not stop"),

    # Condition-related signs (only matter if the condition is on the profile)
    ("fainting", "Fainting or nearly fainting"),
    ("confusion", "New confusion or unusual drowsiness"),
    ("worse_breathing", "Breathing getting worse than usual"),
    ("fever_during_treatment", "Fever during cancer treatment"),

    # General urgent symptoms
    ("high_fever", "High fever"),
    ("persistent_vomiting", "Vomiting that will not stop"),
    ("moderate_pain", "Moderate pain that is getting worse"),

    # Routine symptoms
    ("cough", "Cough"),
    ("runny_nose", "Runny nose or sore throat"),
    ("mild_headache", "Mild headache"),
    ("fatigue", "Tiredness"),
]

LABELS = dict(SYMPTOMS)
CODES = set(LABELS)

DURATIONS = ["Less than 1 day", "1 to 2 days", "3 days or more"]

EMERGENCY_SYMPTOMS = {
    "chest_pain_severe",
    "breathing_severe",
    "cannot_speak_sentences",
    "blue_lips",
    "unresponsive",
    "stroke_signs",
    "severe_bleeding",
}

URGENT_SYMPTOMS = {
    "high_fever",
    "persistent_vomiting",
    "moderate_pain",
}

# Warning signs checked only when the patient has that condition on their profile.
# Condition names must match the names in the special_conditions table exactly.
CONDITION_RULES = {
    "Heart disease": {
        "emergency": {"fainting"},
        "urgent": set(),
    },
    "Cancer treatment": {
        "emergency": set(),
        "urgent": {"fever_during_treatment", "confusion"},
    },
    "Asthma or COPD": {
        "emergency": set(),
        "urgent": {"worse_breathing"},
    },
    "Stroke recovery": {
        "emergency": {"confusion"},
        "urgent": set(),
    },
}

EMERGENCY_TEXT = "Possible emergency warning signs. Call 112 now. Do not wait to finish this form."
URGENT_TEXT = "A doctor should review this soon, ideally today. If symptoms get worse, call 112."
ROUTINE_TEXT = (
    "Routine review is suggested. This is not a guarantee that you are safe. "
    "Seek care sooner if symptoms get worse or new warning signs appear."
)

PRELIMINARY_ADVICE = {
    "emergency": "Call 112 now.",
    "urgent": "Please contact a doctor today.",
    "routine": "Rest, drink fluids, and monitor your symptoms. See a doctor if they get worse.",
}


def _result(urgency, rules, recommendation):
    return {
        "urgency": urgency,
        "matched_rules": rules,
        "recommendation": recommendation,
    }


def assess(selected, duration, conditions=()):
    """Return the urgency, the rules that fired, and a recommendation.

    selected:   list of symptom codes the patient ticked
    duration:   how long the symptoms have lasted (kept for the record)
    conditions: condition names saved on the patient's profile
    """
    selected = {s for s in selected if s in CODES}
    conditions = [c for c in conditions if c in CONDITION_RULES]

    # R1: general emergency warning signs always win
    hits = sorted(selected & EMERGENCY_SYMPTOMS)
    if hits:
        return _result("emergency", [f"R1: emergency warning sign ({', '.join(hits)})"], EMERGENCY_TEXT)

    # R2: emergency signs linked to a condition on the profile
    rules = []
    for cond in conditions:
        hits = sorted(selected & CONDITION_RULES[cond]["emergency"])
        if hits:
            rules.append(f"R2: {cond} emergency sign ({', '.join(hits)})")
    if rules:
        return _result("emergency", rules, EMERGENCY_TEXT)

    # R3: general urgent symptoms
    hits = sorted(selected & URGENT_SYMPTOMS)
    if hits:
        return _result("urgent", [f"R3: urgent symptom ({', '.join(hits)})"], URGENT_TEXT)

    # R4: urgent signs linked to a condition on the profile
    rules = []
    for cond in conditions:
        hits = sorted(selected & CONDITION_RULES[cond]["urgent"])
        if hits:
            rules.append(f"R4: {cond} urgent sign ({', '.join(hits)})")
    if rules:
        return _result("urgent", rules, URGENT_TEXT)

    # R5: everything else is routine, never described as 'safe'
    listed = ", ".join(sorted(selected)) or "none"
    rules = [f"R5: no emergency or urgent sign ({listed})"]
    if conditions:
           rules = [f"R5: no emergency or urgent sign ({listed})"]
    for cond in conditions:
        rules.append(f"Checked {cond} warning signs: none reported")
    return _result("routine", rules, ROUTINE_TEXT)