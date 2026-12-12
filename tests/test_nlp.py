import unittest
from triage.nlp import correct_spelling, find_symptoms


class TestSymptomNlp(unittest.TestCase):

    def test_misspelling(self):
        self.assertEqual(correct_spelling("feverr"), "fever")
        self.assertEqual(find_symptoms("I have a feverr!"), ["high_fever"])

    def test_synonym(self):
        self.assertEqual(find_symptoms("Feeling breathless since morning"), ["breathing_severe"])

    def test_negation_no_fever_returns_nothing(self):
        self.assertEqual(find_symptoms("no fever"), [])

    def test_other_negations_within_three_words(self):
        self.assertEqual(find_symptoms("not having any fever today"), [])
        self.assertEqual(find_symptoms("breathing fine without cough"), [])
        self.assertEqual(find_symptoms("I don't have chest pain"), [])

    def test_text_with_no_symptoms(self):
        self.assertEqual(find_symptoms("Feeling okay, just checking in."), [])
        self.assertEqual(find_symptoms(""), [])


if __name__ == "__main__":
    unittest.main()
