import mysql.connector
from flask import Blueprint, render_template, session, redirect, url_for, flash, request, Response
from database.db import get_connection
from triage.rules import LABELS

doctor_bp = Blueprint("doctor", __name__)


def is_doctor():
    if session.get("role") != "doctor":
        flash("Please log in as a doctor first.", "danger")
        return False
    return True


def get_doctor_id(cursor, user_id):
    cursor.execute("SELECT doctor_id FROM doctors WHERE user_id = %s", (user_id,))
    row = cursor.fetchone()
    if not row:
        return None
    if isinstance(row, dict):
        return row["doctor_id"]
    return row[0]


@doctor_bp.route("/doctor/dashboard")
def dashboard():
    if not is_doctor():
        return redirect(url_for("auth.doctor_login"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    submissions = []
    patients = []
    images_by_record = {}
    try:
        doctor_id = get_doctor_id(cursor, session["user_id"])
        if doctor_id:
            cursor.execute(
                """
                SELECT p.patient_id, u.full_name, s.record_id, s.created_at,
                       s.symptoms, s.change_since_last, t.urgency_level,
                       a.follow_up_date, da.advice_text
                FROM doctor_patient_assignments a
                JOIN patient_details p ON p.patient_id = a.patient_id
                JOIN users u ON u.user_id = p.user_id
                JOIN symptom_records s ON s.patient_id = p.patient_id
                JOIN triage_results t ON t.record_id = s.record_id
                LEFT JOIN doctor_advice da ON da.record_id = s.record_id
                WHERE a.doctor_id = %s
                ORDER BY FIELD(t.urgency_level, 'emergency', 'urgent', 'routine'), s.created_at DESC
                """,
                (doctor_id,),
            )
            submissions = cursor.fetchall()

            cursor.execute(
                """
                SELECT p.patient_id, u.full_name, a.follow_up_date
                FROM doctor_patient_assignments a
                JOIN patient_details p ON p.patient_id = a.patient_id
                JOIN users u ON u.user_id = p.user_id
                WHERE a.doctor_id = %s
                """,
                (doctor_id,),
            )
            patients = cursor.fetchall()

            cursor.execute(
                """
                SELECT i.image_id, i.record_id, i.description, i.created_at
                FROM patient_images i
                JOIN doctor_patient_assignments a ON a.patient_id = i.patient_id
                WHERE a.doctor_id = %s
                ORDER BY i.created_at ASC, i.image_id ASC
                """,
                (doctor_id,),
            )
            for img in cursor.fetchall():
                images_by_record.setdefault(img["record_id"], []).append(img)
    finally:
        cursor.close()
        conn.close()

    return render_template(
        "doctor_dashboard.html",
        submissions=submissions,
        patients=patients,
        images_by_record=images_by_record,
    )


@doctor_bp.route("/doctor/appointments")
def appointments():
    if not is_doctor():
        return redirect(url_for("auth.doctor_login"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    appointments = []
    try:
        doctor_id = get_doctor_id(cursor, session["user_id"])
        if not doctor_id:
            flash("Doctor profile not found. Please log in again.", "danger")
            return redirect(url_for("auth.doctor_login"))

        cursor.execute(
            """
            SELECT a.appointment_id, a.appointment_date, a.status,
                   p.patient_id, u.full_name AS patient_name
            FROM appointments a
            JOIN patient_details p ON p.patient_id = a.patient_id
            JOIN users u ON u.user_id = p.user_id
            WHERE a.doctor_id = %s
            ORDER BY a.appointment_date
            """,
            (doctor_id,),
        )
        appointments = cursor.fetchall()
    except mysql.connector.Error:
        flash("Could not load appointments. Please try again.", "danger")
    finally:
        cursor.close()
        conn.close()

    return render_template("doctor_appointments.html", appointments=appointments)


@doctor_bp.route("/doctor/appointments/<int:appointment_id>/complete", methods=["POST"])
def complete_appointment(appointment_id):
    if not is_doctor():
        return redirect(url_for("auth.doctor_login"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        doctor_id = get_doctor_id(cursor, session["user_id"])
        if not doctor_id:
            flash("Doctor profile not found. Please log in again.", "danger")
            return redirect(url_for("auth.doctor_login"))

        cursor.execute(
            """
            UPDATE appointments
            SET status = %s
            WHERE appointment_id = %s AND doctor_id = %s AND status = %s
            """,
            ("completed", appointment_id, doctor_id, "scheduled"),
        )
        conn.commit()
        if cursor.rowcount:
            flash("Appointment marked as completed.", "success")
        else:
            flash("Appointment not found, not assigned to you, or already completed.", "danger")
    except mysql.connector.Error:
        conn.rollback()
        flash("Could not update the appointment. Please try again.", "danger")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("doctor.appointments"))


@doctor_bp.route("/doctor/followup", methods=["POST"])
def set_followup():
    if not is_doctor():
        return redirect(url_for("auth.doctor_login"))

    patient_id = request.form.get("patient_id", "")
    follow_up_date = request.form.get("follow_up_date") or None

    if not patient_id.isdigit():
        flash("Please choose a patient.", "danger")
        return redirect(url_for("doctor.dashboard"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        doctor_id = get_doctor_id(cursor, session["user_id"])
        cursor.execute(
            """
            UPDATE doctor_patient_assignments
            SET follow_up_date = %s
            WHERE doctor_id = %s AND patient_id = %s
            """,
            (follow_up_date, doctor_id, int(patient_id)),
        )
        conn.commit()
        if cursor.rowcount:
            flash("Follow-up date saved.", "success")
        else:
            flash("That patient is not assigned to you.", "danger")
    except mysql.connector.Error:
        conn.rollback()
        flash("Could not save the follow-up date. Please try again.", "danger")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("doctor.dashboard"))


@doctor_bp.route("/doctor/advice", methods=["POST"])
def save_advice():
    if not is_doctor():
        return redirect(url_for("auth.doctor_login"))

    record_id = request.form.get("record_id", "")
    advice = request.form.get("advice", "").strip()

    if not record_id.isdigit() or not advice:
        flash("Please choose a submission and write the advice before saving.", "danger")
        return redirect(url_for("doctor.dashboard"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        doctor_id = get_doctor_id(cursor, session["user_id"])

        # Only allow advice for submissions from this doctor's assigned patients
        cursor.execute(
            """
            SELECT s.record_id
            FROM symptom_records s
            JOIN doctor_patient_assignments a ON a.patient_id = s.patient_id
            WHERE s.record_id = %s AND a.doctor_id = %s
            """,
            (int(record_id), doctor_id),
        )
        if not cursor.fetchone():
            flash("That submission does not belong to your patients.", "danger")
            return redirect(url_for("doctor.dashboard"))

        cursor.execute(
            """
            INSERT INTO doctor_advice (record_id, doctor_id, advice_text)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE advice_text = VALUES(advice_text), doctor_id = VALUES(doctor_id)
            """,
            (int(record_id), doctor_id, advice),
        )
        conn.commit()
        flash("Advice saved. The patient can now see it.", "success")
    except mysql.connector.Error:
        conn.rollback()
        flash("Could not save the advice. Please try again.", "danger")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("doctor.dashboard"))


def _get_doctor_consultation(cursor, record_id, doctor_id):
    """Fetch consultation details only if it belongs to this doctor and an assigned patient."""
    cursor.execute(
        """
        SELECT c.consultation_id, c.record_id, c.doctor_id, c.room_name, c.created_at,
               u.full_name AS patient_name, s.symptoms, s.duration, s.created_at AS submitted_at,
               t.urgency_level
        FROM consultations c
        JOIN symptom_records s ON s.record_id = c.record_id
        JOIN triage_results t ON t.record_id = s.record_id
        JOIN patient_details p ON p.patient_id = s.patient_id
        JOIN users u ON u.user_id = p.user_id
        JOIN doctor_patient_assignments a ON a.patient_id = p.patient_id AND a.doctor_id = c.doctor_id
        WHERE c.record_id = %s AND c.doctor_id = %s
        """,
        (record_id, doctor_id),
    )
    return cursor.fetchone()


@doctor_bp.route("/doctor/consult/<int:record_id>", methods=["POST"])
def start_consult(record_id):
    if not is_doctor():
        return redirect(url_for("auth.doctor_login"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        doctor_id = get_doctor_id(cursor, session["user_id"])
        if not doctor_id:
            flash("Doctor profile not found. Please log in again.", "danger")
            return redirect(url_for("auth.doctor_login"))

        # Check the submission belongs to one of this doctor's assigned patients
        cursor.execute(
            """
            SELECT s.record_id
            FROM symptom_records s
            JOIN doctor_patient_assignments a ON a.patient_id = s.patient_id
            WHERE s.record_id = %s AND a.doctor_id = %s
            """,
            (record_id, doctor_id),
        )
        if not cursor.fetchone():
            flash("That submission does not belong to your patients.", "danger")
            return redirect(url_for("doctor.dashboard"))

        # Check if a consultation already exists; if owned by another doctor, block access
        cursor.execute(
            "SELECT consultation_id, doctor_id FROM consultations WHERE record_id = %s",
            (record_id,),
        )
        existing = cursor.fetchone()
        if existing and existing["doctor_id"] != doctor_id:
            flash("You do not have permission to access this consultation.", "danger")
            return redirect(url_for("doctor.dashboard"))

        if not existing:
            room_name = f"telemed-consult-{record_id}"
            cursor.execute(
                """
                INSERT INTO consultations (record_id, doctor_id, room_name)
                VALUES (%s, %s, %s)
                ON DUPLICATE KEY UPDATE room_name = room_name
                """,
                (record_id, doctor_id, room_name),
            )
            conn.commit()
    except mysql.connector.Error:
        conn.rollback()
        flash("Could not start the video consultation. Please try again.", "danger")
        return redirect(url_for("doctor.dashboard"))
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("doctor.view_consult", record_id=record_id))


@doctor_bp.route("/doctor/consult/<int:record_id>", methods=["GET"])
def view_consult(record_id):
    if not is_doctor():
        return redirect(url_for("auth.doctor_login"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        doctor_id = get_doctor_id(cursor, session["user_id"])
        if not doctor_id:
            flash("Doctor profile not found. Please log in again.", "danger")
            return redirect(url_for("auth.doctor_login"))

        consultation = _get_doctor_consultation(cursor, record_id, doctor_id)
        if not consultation:
            flash("Consultation not found or you do not have permission to view it.", "danger")
            return redirect(url_for("doctor.dashboard"))

        cursor.execute(
            """
            SELECT prescription_id, medicine_name, dose, frequency, duration, instructions, created_at
            FROM prescription_notes
            WHERE consultation_id = %s
            ORDER BY created_at ASC, prescription_id ASC
            """,
            (consultation["consultation_id"],),
        )
        prescriptions = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    jitsi_url = f"https://meet.jit.si/{consultation['room_name']}"
    return render_template(
        "doctor_consult.html",
        consultation=consultation,
        jitsi_url=jitsi_url,
        prescriptions=prescriptions,
        labels=LABELS,
    )


@doctor_bp.route("/doctor/consult/<int:record_id>/prescription", methods=["POST"])
def add_prescription(record_id):
    if not is_doctor():
        return redirect(url_for("auth.doctor_login"))

    medicine_name = request.form.get("medicine_name", "").strip()
    dose = request.form.get("dose", "").strip()
    frequency = request.form.get("frequency", "").strip()
    duration = request.form.get("duration", "").strip()
    instructions = request.form.get("instructions", "").strip()

    if not medicine_name:
        flash("Please enter a medicine name.", "danger")
        return redirect(url_for("doctor.view_consult", record_id=record_id))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        doctor_id = get_doctor_id(cursor, session["user_id"])
        if not doctor_id:
            flash("Doctor profile not found. Please log in again.", "danger")
            return redirect(url_for("auth.doctor_login"))

        consultation = _get_doctor_consultation(cursor, record_id, doctor_id)
        if not consultation:
            flash("Consultation not found or you do not have permission to edit it.", "danger")
            return redirect(url_for("doctor.dashboard"))

        cursor.execute(
            """
            INSERT INTO prescription_notes (consultation_id, medicine_name, dose, frequency, duration, instructions)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                consultation["consultation_id"],
                medicine_name[:150],
                dose[:50] or None,
                frequency[:50] or None,
                duration[:50] or None,
                instructions or None,
            ),
        )
        conn.commit()
        flash("Medicine note saved (prototype only).", "success")
    except mysql.connector.Error:
        conn.rollback()
        flash("Could not save the medicine note. Please try again.", "danger")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("doctor.view_consult", record_id=record_id))


@doctor_bp.route("/doctor/image/<int:image_id>", methods=["GET"])
def view_image(image_id):
    if not is_doctor():
        return redirect(url_for("auth.doctor_login"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        doctor_id = get_doctor_id(cursor, session["user_id"])
        if not doctor_id:
            flash("Doctor profile not found. Please log in again.", "danger")
            return redirect(url_for("auth.doctor_login"))

        cursor.execute(
            """
            SELECT i.mime_type, i.image_data
            FROM patient_images i
            JOIN doctor_patient_assignments a ON a.patient_id = i.patient_id
            WHERE i.image_id = %s AND a.doctor_id = %s
            """,
            (image_id, doctor_id),
        )
        row = cursor.fetchone()
    finally:
        cursor.close()
        conn.close()

    if not row:
        flash("Image not found or that patient is not assigned to you.", "danger")
        return redirect(url_for("doctor.dashboard"))

    return Response(
        row["image_data"],
        mimetype=row["mime_type"],
        headers={"X-Content-Type-Options": "nosniff"},
    )