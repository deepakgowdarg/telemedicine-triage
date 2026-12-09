import mysql.connector
from flask import Blueprint, render_template, session, redirect, url_for, flash, request
from database.db import get_connection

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
    finally:
        cursor.close()
        conn.close()

    return render_template("doctor_dashboard.html", submissions=submissions, patients=patients)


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