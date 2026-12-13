import unittest
from unittest.mock import Mock, patch

from app import app
from triage.followup import MAX_QUESTIONS, QUESTION_BANK, next_question


class TestFollowUpQuestions(unittest.TestCase):
    def test_red_flag_questions_are_prioritized(self):
        question = next_question(["cough", "chest_pain_severe"], {})
        self.assertEqual(question["id"], "chest_pain_spreading")

    def test_unrelated_symptoms_have_no_questions(self):
        self.assertIsNone(next_question(["fatigue", "runny_nose"], {}))

    def test_total_questions_never_exceeds_four(self):
        symptoms = {
            code
            for question in QUESTION_BANK
            for code in question["symptom_codes"]
        }
        answers = {}
        asked = []

        question = next_question(symptoms, answers)
        while question is not None:
            asked.append(question["id"])
            answers[question["id"]] = "Yes"
            question = next_question(symptoms, answers)

        self.assertEqual(len(asked), MAX_QUESTIONS)
        self.assertIsNone(next_question(symptoms, answers))


class TestFollowUpRoute(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session["role"] = "patient"
            session["user_id"] = 1

    def _answer_question(self, question_id, answer, previous_answers=""):
        return self.client.post(
            "/symptoms",
            data={
                "symptoms": ["cough", "chest_pain_severe"],
                "duration": "Less than 1 day",
                "additional_notes": "",
                "followup_answers": previous_answers,
                "current_question_id": question_id,
                "followup_answer": answer,
            },
        )

    def test_questions_are_presented_one_at_a_time_and_red_flag_does_not_block(self):
        response = self.client.post(
            "/symptoms",
            data={
                "symptoms": ["cough", "chest_pain_severe"],
                "duration": "Less than 1 day",
            },
        )
        self.assertIn(b"Is the chest pain spreading", response.data)
        self.assertIn(b'href="/first-aid"', response.data)

        response = self._answer_question("chest_pain_spreading", "Yes")
        self.assertIn(b"call 112 now", response.data)
        self.assertIn(b"Have you noticed blood", response.data)
        self.assertNotIn(b"How long have you had the cough?", response.data)

        previous_answers = "Follow-up: chest_pain_spreading = Yes"
        response = self._answer_question("blood_present", "No", previous_answers)
        self.assertIn(b"How long have you had the cough?", response.data)
        self.assertIn(b"Follow-up: chest_pain_spreading = Yes", response.data)

    def test_follow_up_answers_are_saved_in_additional_notes(self):
        cursor = Mock()
        cursor.fetchone.return_value = {"patient_id": 17}
        cursor.fetchall.return_value = []
        cursor.lastrowid = 23
        connection = Mock()
        connection.cursor.return_value = cursor
        answers = "\n".join(
            (
                "Follow-up: chest_pain_spreading = Yes",
                "Follow-up: blood_present = No",
                "Follow-up: cough_duration = 2 days",
                "Follow-up: cough_breathlessness = No",
            )
        )

        with patch("routes.patient.get_connection", return_value=connection):
            response = self.client.post(
                "/symptoms",
                data={
                    "symptoms": ["cough", "chest_pain_severe"],
                    "duration": "Less than 1 day",
                    "additional_notes": "Patient notes",
                    "followup_answers": answers,
                    "followup_complete": "1",
                },
            )

        self.assertEqual(response.status_code, 302)
        symptom_insert = next(
            call.args[1]
            for call in cursor.execute.call_args_list
            if "INSERT INTO symptom_records" in call.args[0]
        )
        self.assertEqual(
            symptom_insert[3],
            "Patient notes\n" + answers,
        )
        connection.commit.assert_called_once()


if __name__ == "__main__":
    unittest.main()
