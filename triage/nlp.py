import difflib
import re
from triage.rules import CODES

# Synonym entries (~44 entries) mapping common words and phrases to triage/rules.py codes:
#   chest pain, chest pressure, tight chest -> chest_pain_severe
#   breathless, cant breathe, difficulty breathing, shortness of breath -> breathing_severe
#   cannot speak -> cannot_speak_sentences
#   blue lips, grey lips -> blue_lips
#   collapsed, unresponsive, not responding -> unresponsive
#   face drooping, arm weakness, slurred speech -> stroke_signs
#   bleeding, heavy bleeding -> severe_bleeding
#   faint, fainting, passed out, dizzy -> fainting
#   confused, confusion, drowsy -> confusion
#   worse breathing, wheezing -> worse_breathing
#   chemo fever -> fever_during_treatment
#   fever, high fever, temperature, hot body -> high_fever
#   vomiting, throwing up -> persistent_vomiting
#   pain, body ache -> moderate_pain
#   cough, coughing -> cough
#   runny nose, sore throat -> runny_nose
#   headache -> mild_headache
#   tired, fatigue, weakness -> fatigue
SYNONYMS = {
    "chest pain": "chest_pain_severe",
    "chest pressure": "chest_pain_severe",
    "tight chest": "chest_pain_severe",
    "breathless": "breathing_severe",
    "cant breathe": "breathing_severe",
    "difficulty breathing": "breathing_severe",
    "shortness of breath": "breathing_severe",
    "cannot speak": "cannot_speak_sentences",
    "blue lips": "blue_lips",
    "grey lips": "blue_lips",
    "collapsed": "unresponsive",
    "unresponsive": "unresponsive",
    "not responding": "unresponsive",
    "face drooping": "stroke_signs",
    "arm weakness": "stroke_signs",
    "slurred speech": "stroke_signs",
    "bleeding": "severe_bleeding",
    "heavy bleeding": "severe_bleeding",
    "faint": "fainting",
    "fainting": "fainting",
    "passed out": "fainting",
    "dizzy": "fainting",
    "confused": "confusion",
    "confusion": "confusion",
    "drowsy": "confusion",
    "worse breathing": "worse_breathing",
    "wheezing": "worse_breathing",
    "chemo fever": "fever_during_treatment",
    "fever": "high_fever",
    "high fever": "high_fever",
    "temperature": "high_fever",
    "hot body": "high_fever",
    "vomiting": "persistent_vomiting",
    "throwing up": "persistent_vomiting",
    "pain": "moderate_pain",
    "body ache": "moderate_pain",
    "cough": "cough",
    "coughing": "cough",
    "runny nose": "runny_nose",
    "sore throat": "runny_nose",
    "headache": "mild_headache",
    "tired": "fatigue",
    "fatigue": "fatigue",
    "weakness": "fatigue",
}

NEGATION_WORDS = {"no", "not", "without"}
SKIP_SPELLCHECK_WORDS = NEGATION_WORDS | {"dont", "have"}

_PHRASE_KEYS_DESC = sorted(
    (tuple(k.split()), k) for k in SYNONYMS if " " in k
)
_PHRASE_KEYS_DESC.sort(key=lambda item: len(item[0]), reverse=True)


def _normalize_text(text):
    """Lowercase text and remove punctuation (keeping contractions joined)."""
    if not text:
        return ""
    cleaned = text.lower().replace("'", "").replace("\u2019", "")
    cleaned = re.sub(r"[^a-z0-9\s]", " ", cleaned)
    return " ".join(cleaned.split())


def correct_spelling(word):
    """Return the closest synonym key for a word, or the normalized word if none match."""
    norm = _normalize_text(word)
    if not norm or " " in norm:
        return norm
    if norm in SYNONYMS:
        return norm
    if len(norm) < 3 or norm in SKIP_SPELLCHECK_WORDS:
        return norm
    matches = difflib.get_close_matches(norm, SYNONYMS.keys(), n=1, cutoff=0.8)
    return matches[0] if matches else norm


def _is_negated(tokens, index):
    """Return True if index is preceded within 3 words by no, not, without, or don't have."""
    window_start = max(0, index - 3)
    preceding = tokens[window_start:index]
    if any(w in NEGATION_WORDS for w in preceding):
        return True

    # Check for "don't have" (normalized to ["dont", "have"]) ending within 3 words before index
    phrase_start = max(0, index - 4)
    for pos in range(phrase_start, max(0, index - 1)):
        if tokens[pos] == "dont" and pos + 1 < index and tokens[pos + 1] == "have":
            return True

    return False


def find_symptoms(text):
    """Return unique symptom codes found in text, ignoring negated symptoms."""
    norm = _normalize_text(text)
    if not norm:
        return []

    tokens = norm.split()
    found = []
    i = 0

    while i < len(tokens):
        matched_phrase = None
        matched_len = 0

        for phrase_tokens, key in _PHRASE_KEYS_DESC:
            plen = len(phrase_tokens)
            if i + plen <= len(tokens) and tuple(tokens[i : i + plen]) == phrase_tokens:
                matched_phrase = key
                matched_len = plen
                break

        if matched_phrase:
            code = SYNONYMS[matched_phrase]
            if not _is_negated(tokens, i) and code in CODES and code not in found:
                found.append(code)
            i += matched_len
            continue

        word = tokens[i]
        candidate = word if word in SYNONYMS else correct_spelling(word)
        if candidate in SYNONYMS:
            code = SYNONYMS[candidate]
            if not _is_negated(tokens, i) and code in CODES and code not in found:
                found.append(code)

        i += 1

    return found
