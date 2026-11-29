import unittest
from triage.rules import assess


class TestTriageRules(unittest.TestCase):

    # General rules
    def test_emergency_sign_always_wins(self):
        result = assess(["chest_pain_severe", "cough"], "1 to 2 days")
        self.assertEqual(result["urgency"], "emergency")

    def test_urgent_symptom(self):
        result = assess(["high_fever"], "3 days or more")
        self.assertEqual(result["urgency"], "urgent")

    def test_routine_symptoms(self):
        result = assess(["cough", "runny_nose"], "Less than 1 day")
        self.assertEqual(result["urgency"], "routine")

    def test_routine_never_says_safe(self):
        result = assess(["cough"], "Less than 1 day")
        self.assertIn("not a guarantee", result["recommendation"])

    def test_unknown_codes_are_ignored(self):
        result = assess(["made_up_symptom"], "1 to 2 days")
        self.assertEqual(result["urgency"], "routine")

    def test_blue_lips_is_emergency(self):
        result = assess(["blue_lips"], "Less than 1 day")
        self.assertEqual(result["urgency"], "emergency")

    # Condition-aware rules
    def test_heart_disease_fainting_is_emergency(self):
        result = assess(["fainting"], "Less than 1 day", conditions=["Heart disease"])
        self.assertEqual(result["urgency"], "emergency")

    def test_fainting_without_heart_condition_is_not_emergency(self):
        result = assess(["fainting"], "Less than 1 day", conditions=[])
        self.assertNotEqual(result["urgency"], "emergency")

    def test_cancer_fever_is_urgent(self):
        result = assess(["fever_during_treatment"], "1 to 2 days", conditions=["Cancer treatment"])
        self.assertEqual(result["urgency"], "urgent")

    def test_cancer_follow_up_is_routine(self):
        result = assess(["cough"], "Less than 1 day", conditions=["Cancer treatment"])
        self.assertEqual(result["urgency"], "routine")

    def test_asthma_worse_breathing_is_urgent(self):
        result = assess(["worse_breathing"], "1 to 2 days", conditions=["Asthma or COPD"])
        self.assertEqual(result["urgency"], "urgent")


if __name__ == "__main__":
    unittest.main()