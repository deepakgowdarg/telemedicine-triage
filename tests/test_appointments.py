import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from app import app


class FakeCursor:
    def __init__(self):
        self.queries = []
        self.rowcount = 1

    def execute(self, query, params=()):
        self.queries.append((query, params))

    def fetchone(self):
        query = self.queries[-1][0]
        if "SELECT patient_id FROM patient_details" in query:
            return {"patient_id": 17}
        if "SELECT doctor_id FROM doctors" in query:
            return {"doctor_id": 8}
        return None

    def fetchall(self):
        query = self.queries[-1][0]
        if "FROM patient_details p" in query and "d.status" in query:
            return [{"doctor_id": 8, "full_name": "Dr Example", "specialization": "Family medicine"}]
        return []

    def close(self):
        pass


class FakeConnection:
    def __init__(self):
        self.fake_cursor = FakeCursor()
        self.committed = False

    def cursor(self, dictionary=False):
        return self.fake_cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        pass

    def close(self):
        pass


class TestAppointments(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def _login(self, role, user_id):
        with self.client.session_transaction() as session:
            session["role"] = role
            session["user_id"] = user_id

    def test_booking_form_lists_approved_doctors_at_patient_clinic(self):
        self._login("patient", 4)
        connection = FakeConnection()

        with patch("routes.patient.get_connection", return_value=connection):
            response = self.client.get("/appointments/book")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Dr Example", response.data)
        query, params = connection.fake_cursor.queries[-1]
        self.assertIn("d.facility_id = p.facility_id", query)
        self.assertIn("d.status = %s", query)
        self.assertEqual(params, (4, "approved"))

    def test_past_appointment_is_rejected_without_insert(self):
        self._login("patient", 4)
        connection = FakeConnection()
        past = (datetime.now() - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M")

        with patch("routes.patient.get_connection", return_value=connection):
            response = self.client.post(
                "/appointments/book",
                data={"doctor_id": "8", "appointment_date": past},
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"cannot be in the past", response.data)
        self.assertFalse(any("INSERT INTO appointments" in query for query, _ in connection.fake_cursor.queries))
        self.assertFalse(connection.committed)

    def test_booking_inserts_selected_doctor_and_scheduled_status(self):
        self._login("patient", 4)
        connection = FakeConnection()
        future = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")

        with patch("routes.patient.get_connection", return_value=connection):
            response = self.client.post(
                "/appointments/book",
                data={"doctor_id": "8", "appointment_date": future},
            )

        self.assertEqual(response.status_code, 302)
        insert_query, params = next(
            (query, params)
            for query, params in connection.fake_cursor.queries
            if query.lstrip().startswith("INSERT INTO appointments")
        )
        self.assertIn("VALUES (%s, %s, %s, %s)", insert_query)
        self.assertEqual(params, (17, 8, datetime.strptime(future, "%Y-%m-%dT%H:%M"), "scheduled"))
        self.assertTrue(connection.committed)

    def test_patient_appointment_list_is_scoped_to_patient(self):
        self._login("patient", 4)
        connection = FakeConnection()

        with patch("routes.patient.get_connection", return_value=connection):
            response = self.client.get("/appointments")

        self.assertEqual(response.status_code, 200)
        query, params = connection.fake_cursor.queries[-1]
        self.assertIn("WHERE a.patient_id = %s", query)
        self.assertEqual(params, (17,))

    def test_doctor_appointment_list_is_scoped_to_doctor(self):
        self._login("doctor", 9)
        connection = FakeConnection()

        with patch("routes.doctor.get_connection", return_value=connection):
            response = self.client.get("/doctor/appointments")

        self.assertEqual(response.status_code, 200)
        query, params = connection.fake_cursor.queries[-1]
        self.assertIn("WHERE a.doctor_id = %s", query)
        self.assertEqual(params, (8,))

    def test_doctor_completion_update_is_scoped_to_that_doctor(self):
        self._login("doctor", 9)
        connection = FakeConnection()

        with patch("routes.doctor.get_connection", return_value=connection):
            response = self.client.post("/doctor/appointments/42/complete")

        self.assertEqual(response.status_code, 302)
        update_query, params = next(
            (query, params)
            for query, params in connection.fake_cursor.queries
            if query.lstrip().startswith("UPDATE appointments")
        )
        self.assertIn("appointment_id = %s AND doctor_id = %s", update_query)
        self.assertEqual(params, ("completed", 42, 8, "scheduled"))
        self.assertTrue(connection.committed)


if __name__ == "__main__":
    unittest.main()
