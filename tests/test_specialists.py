import unittest
from unittest.mock import Mock, patch

from app import app
from triage.specialists import suggested_specialist


class TestSpecialistAndRiskResult(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session["role"] = "patient"
            session["user_id"] = 1

    def _result_page(self, symptoms, urgency, has_special_condition=False):
        cursor = Mock()
        cursor.fetchone.return_value = {
            "record_id": 5,
            "symptoms": symptoms,
            "duration": "Less than 1 day",
            "additional_notes": None,
            "created_at": "2026-12-13",
            "urgency_level": urgency,
            "matched_rules": "test rule",
            "recommendation": "Test recommendation",
            "advice_text": None,
            "advice_updated": None,
            "consultation_id": None,
            "has_special_condition": has_special_condition,
        }
        cursor.fetchall.return_value = []
        connection = Mock()
        connection.cursor.return_value = cursor

        with patch("routes.patient.get_connection", return_value=connection):
            return self.client.get("/result/5")

    def test_chest_pain_suggests_cardiology_and_keeps_emergency_banner(self):
        response = self._result_page("chest_pain_severe", "emergency", True)

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Suggested specialist:</strong> Cardiology", response.data)
        self.assertIn(b"Possible emergency. Call 112 now.", response.data)
        self.assertIn(b"Risk level (for information only, your doctor decides):</strong> 5/5", response.data)

    def test_cough_without_conditions_has_risk_level_one(self):
        response = self._result_page("cough", "routine")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Suggested specialist:</strong> General Medicine", response.data)
        self.assertIn(b"Risk level (for information only, your doctor decides):</strong> 1/5", response.data)
        self.assertIn(b"Rest, drink fluids, and monitor your symptoms.", response.data)

    def test_special_condition_adds_one_risk_level_without_changing_urgency(self):
        response = self._result_page("cough", "urgent", True)

        self.assertIn(b"URGENT", response.data)
        self.assertIn(b"Risk level (for information only, your doctor decides):</strong> 4/5", response.data)

    def test_unmapped_symptom_defaults_to_general_medicine(self):
        self.assertEqual(suggested_specialist(["mild_headache"]), "General Medicine")


if __name__ == "__main__":
    unittest.main()
