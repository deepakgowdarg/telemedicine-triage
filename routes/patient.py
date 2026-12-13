import os
from datetime import datetime
import mysql.connector
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, Response
from database.db import get_connection
from triage.rules import SYMPTOMS, LABELS, CODES, DURATIONS, PRELIMINARY_ADVICE, assess
from triage.followup import MAX_QUESTIONS, QUESTION_BY_ID, next_question
from triage.nlp import find_symptoms
from triage.specialists import suggested_specialist

patient_bp = Blueprint("patient", __name__)

MAX_IMAGE_BYTES = 1024 * 1024
MAX_FOLLOWUP_ANSWER_LENGTH = 200


def _validate_image_upload(photo):
    """Validate JPG/PNG extension, MIME type, size (<= 1 MB), and magic bytes."""
    if not photo or not photo.filename:
        return None, None, "Please choose a JPG or PNG image to upload."

    ext = os.path.splitext(photo.filename)[1].lower()
    mimetype = (photo.mimetype or "").lower()
    if ext not in {".jpg", ".jpeg", ".png"} or mimetype not in {
        "image/jpeg",
        "image/jpg",
        "image/pjpeg",
        "image/png",
    }:
        return None, None, "Only JPG, JPEG, and PNG images are allowed."

    data = photo.read(MAX_IMAGE_BYTES + 1)
    if not data:
        return None, None, "The uploaded file is empty."
    if len(data) > MAX_IMAGE_BYTES:
        return None, None, "Photo is too large. Maximum allowed size is 1 MB."

    if data.startswith(b"\xff\xd8") and ext in {".jpg", ".jpeg"} and mimetype in {
        "image/jpeg",
        "image/jpg",
        "image/pjpeg",
    }:
        return data, "image/jpeg", None

    if data.startswith(b"\x89PNG") and ext == ".png" and mimetype == "image/png":
        return data, "image/png", None

    return None, None, "Invalid image file. Only JPG, JPEG, and PNG images are allowed."


def is_patient():
    if session.get("role") != "patient":
        flash("Please log in as a patient first.", "danger")
        return False
    return True


def get_patient_id(cursor, user_id):
    cursor.execute("SELECT patient_id FROM patient_details WHERE user_id = %s", (user_id,))
    row = cursor.fetchone()
    if not row:
        return None
    # Works whether the cursor returns a dictionary or a tuple
    if isinstance(row, dict):
        return row["patient_id"]
    return row[0]


@patient_bp.route("/dashboard")
def dashboard():
    if not is_patient():
        return redirect(url_for("auth.login"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    records = []
    follow_up_date = None
    try:
        patient_id = get_patient_id(cursor, session["user_id"])
        if patient_id:
            cursor.execute(
                """
                SELECT s.record_id, s.created_at, t.urgency_level
                FROM symptom_records s
                JOIN triage_results t ON t.record_id = s.record_id
                WHERE s.patient_id = %s
                ORDER BY s.created_at DESC
                """,
                (patient_id,),
            )
            records = cursor.fetchall()

            # Show the latest follow-up date from any assigned doctor.
            # fetchall() reads every row, so no result is left unread.
            cursor.execute(
                """
                SELECT follow_up_date
                FROM doctor_patient_assignments
                WHERE patient_id = %s AND follow_up_date IS NOT NULL
                ORDER BY follow_up_date DESC
                LIMIT 1
                """,
                (patient_id,),
            )
            rows = cursor.fetchall()
            if rows:
                follow_up_date = rows[0]["follow_up_date"]
    finally:
        cursor.close()
        conn.close()

    return render_template(
        "patient_dashboard.html",
        records=records,
        follow_up_date=follow_up_date,
    )


def _approved_doctors_for_patient(cursor, user_id):
    cursor.execute(
        """
        SELECT d.doctor_id, u.full_name, d.specialization
        FROM patient_details p
        JOIN doctors d ON d.facility_id = p.facility_id
        JOIN users u ON u.user_id = d.user_id
        WHERE p.user_id = %s AND d.status = %s
        ORDER BY u.full_name
        """,
        (user_id, "approved"),
    )
    return cursor.fetchall()


def _render_appointment_booking(doctors, doctor_id="", appointment_date=""):
    return render_template(
        "appointment_booking.html",
        doctors=doctors,
        doctor_id=doctor_id,
        appointment_date=appointment_date,
        minimum_datetime=datetime.now().strftime("%Y-%m-%dT%H:%M"),
    )


@patient_bp.route("/appointments/book", methods=["GET", "POST"])
def book_appointment():
    if not is_patient():
        return redirect(url_for("auth.login"))

    doctor_id = request.form.get("doctor_id", "")
    appointment_date = request.form.get("appointment_date", "")
    doctors = []
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        patient_id = get_patient_id(cursor, session["user_id"])
        if patient_id is None:
            flash("Your patient profile was not found. Please register again.", "danger")
            return redirect(url_for("auth.register"))

        doctors = _approved_doctors_for_patient(cursor, session["user_id"])
        if request.method == "GET":
            return _render_appointment_booking(doctors)

        if not doctor_id.isdigit():
            flash("Please choose an approved doctor at your clinic.", "danger")
            return _render_appointment_booking(doctors, doctor_id, appointment_date)

        selected_doctor = next(
            (doctor for doctor in doctors if doctor["doctor_id"] == int(doctor_id)),
            None,
        )
        if selected_doctor is None:
            flash("Please choose an approved doctor at your clinic.", "danger")
            return _render_appointment_booking(doctors, doctor_id, appointment_date)

        try:
            scheduled_at = datetime.strptime(appointment_date, "%Y-%m-%dT%H:%M")
        except ValueError:
            flash("Please choose a valid appointment date and time.", "danger")
            return _render_appointment_booking(doctors, doctor_id, appointment_date)

        if scheduled_at < datetime.now().replace(second=0, microsecond=0):
            flash("Appointment date and time cannot be in the past.", "danger")
            return _render_appointment_booking(doctors, doctor_id, appointment_date)

        cursor.execute(
            """
            INSERT INTO appointments (patient_id, doctor_id, appointment_date, status)
            VALUES (%s, %s, %s, %s)
            """,
            (patient_id, selected_doctor["doctor_id"], scheduled_at, "scheduled"),
        )
        conn.commit()
        flash("Appointment booked.", "success")
        return redirect(url_for("patient.appointments"))
    except mysql.connector.Error:
        conn.rollback()
        flash("Could not book the appointment. Please try again.", "danger")
        return _render_appointment_booking(doctors, doctor_id, appointment_date)
    finally:
        cursor.close()
        conn.close()


@patient_bp.route("/appointments")
def appointments():
    if not is_patient():
        return redirect(url_for("auth.login"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        patient_id = get_patient_id(cursor, session["user_id"])
        if patient_id is None:
            flash("Your patient profile was not found. Please register again.", "danger")
            return redirect(url_for("auth.register"))

        cursor.execute(
            """
            SELECT a.appointment_id, a.appointment_date, a.status,
                   u.full_name AS doctor_name, d.specialization
            FROM appointments a
            JOIN doctors d ON d.doctor_id = a.doctor_id
            JOIN users u ON u.user_id = d.user_id
            WHERE a.patient_id = %s
            ORDER BY a.appointment_date DESC
            """,
            (patient_id,),
        )
        appointments = cursor.fetchall()
    except mysql.connector.Error:
        flash("Could not load your appointments. Please try again.", "danger")
        appointments = []
    finally:
        cursor.close()
        conn.close()

    return render_template("appointments.html", appointments=appointments)


def _parse_followup_answers(raw_answers):
    answers = {}
    for line in raw_answers.splitlines():
        if not line.startswith("Follow-up: "):
            continue
        question_id, separator, answer = line[len("Follow-up: ") :].partition(" = ")
        question = QUESTION_BY_ID.get(question_id)
        answer = answer.strip()
        if not separator or not question or not answer or question_id in answers:
            continue
        if question["answer_type"] == "yes_no" and answer not in {"Yes", "No", "Skipped"}:
            continue
        if question["answer_type"] == "short_text" and len(answer) > MAX_FOLLOWUP_ANSWER_LENGTH:
            continue
        if len(answers) >= MAX_QUESTIONS:
            break
        answers[question_id] = answer
    return answers


def _format_followup_answers(answers):
    return "\n".join(
        f"Follow-up: {question_id} = {answer}"
        for question_id, answer in answers.items()
    )


def _render_symptom_form(
    selected=(),
    duration="",
    change="",
    notes="",
    suggestions=(),
    notes_reviewed="",
    followup_answers="",
    current_question=None,
    followup_complete=False,
    followup_answer="",
    red_flag_alert=False,
):
    return render_template(
        "symptom_form.html",
        symptoms=SYMPTOMS,
        durations=DURATIONS,
        labels=LABELS,
        selected=selected,
        duration=duration,
        change_since_last=change,
        additional_notes=notes,
        suggestions=suggestions,
        notes_reviewed=notes_reviewed,
        followup_answers=followup_answers,
        current_question=current_question,
        followup_complete=followup_complete,
        followup_answer=followup_answer,
        red_flag_alert=red_flag_alert,
    )


@patient_bp.route("/symptoms", methods=["GET", "POST"])
def symptoms():
    if not is_patient():
        return redirect(url_for("auth.login"))

    if request.method == "GET":
        return _render_symptom_form()

    # Keep only codes that exist in our list
    selected = [s for s in request.form.getlist("symptoms") if s in CODES]
    duration = request.form.get("duration", "")
    notes = request.form.get("additional_notes", "").strip()
    answers = _parse_followup_answers(request.form.get("followup_answers", ""))
    change = request.form.get("change_since_last", "")
    if change not in ("", "better", "worse", "same"):
        change = ""
    notes_reviewed = request.form.get("notes_reviewed", "")
    current_question_id = request.form.get("current_question_id", "")
    current_question = QUESTION_BY_ID.get(current_question_id)
    followup_answer = request.form.get("followup_answer", "").strip()
    skip_followup = request.form.get("skip_followup") == "1"
    answered_current_question = False
    red_flag_alert = False

    if current_question and set(current_question["symptom_codes"]).intersection(selected):
        if current_question_id not in answers and len(answers) < MAX_QUESTIONS:
            if skip_followup:
                answers[current_question_id] = "Skipped"
                answered_current_question = True
            elif current_question["answer_type"] == "yes_no" and followup_answer in {"Yes", "No"}:
                answers[current_question_id] = followup_answer
                answered_current_question = True
                red_flag_alert = current_question["red_flag"] and followup_answer == "Yes"
            elif (
                current_question["answer_type"] == "short_text"
                and len(followup_answer) > MAX_FOLLOWUP_ANSWER_LENGTH
            ):
                flash("Please keep your answer to 200 characters or fewer.", "danger")
                return _render_symptom_form(
                    selected=selected,
                    duration=duration,
                    change=change,
                    notes=notes,
                    notes_reviewed=notes_reviewed,
                    followup_answers=_format_followup_answers(answers),
                    current_question=current_question,
                    followup_answer=followup_answer,
                )
            elif current_question["answer_type"] == "short_text" and followup_answer:
                answers[current_question_id] = " ".join(followup_answer.splitlines())
                answered_current_question = True
            else:
                flash("Please answer or skip this follow-up question.", "danger")
                return _render_symptom_form(
                    selected=selected,
                    duration=duration,
                    change=change,
                    notes=notes,
                    notes_reviewed=notes_reviewed,
                    followup_answers=_format_followup_answers(answers),
                    current_question=current_question,
                    followup_answer=followup_answer,
                )

    detected = find_symptoms(notes)
    suggestions = [code for code in detected if code not in selected]
    if suggestions and notes_reviewed != notes:
        return _render_symptom_form(
            selected=selected,
            duration=duration,
            change=change,
            notes=notes,
            suggestions=suggestions,
            notes_reviewed=notes,
            followup_answers=_format_followup_answers(answers),
            red_flag_alert=red_flag_alert,
        )

    if not selected:
        flash("Please select at least one symptom. If someone may be in danger, call 112 now.", "danger")
        return _render_symptom_form(
            selected=selected,
            duration=duration,
            change=change,
            notes=notes,
            notes_reviewed=notes_reviewed,
            followup_answers=_format_followup_answers(answers),
            red_flag_alert=red_flag_alert,
        )

    if duration not in DURATIONS:
        flash("Please choose how long you have had these symptoms.", "danger")
        return _render_symptom_form(
            selected=selected,
            duration=duration,
            change=change,
            notes=notes,
            notes_reviewed=notes_reviewed,
            followup_answers=_format_followup_answers(answers),
            red_flag_alert=red_flag_alert,
        )

    followup_answers_text = _format_followup_answers(answers)
    question = next_question(selected, answers)
    if question:
        return _render_symptom_form(
            selected=selected,
            duration=duration,
            change=change,
            notes=notes,
            notes_reviewed=notes_reviewed,
            followup_answers=followup_answers_text,
            current_question=question,
            red_flag_alert=red_flag_alert,
        )

    followup_complete = request.form.get("followup_complete") == "1"
    if answered_current_question or (answers and not followup_complete):
        return _render_symptom_form(
            selected=selected,
            duration=duration,
            change=change,
            notes=notes,
            notes_reviewed=notes_reviewed,
            followup_answers=followup_answers_text,
            followup_complete=True,
            red_flag_alert=red_flag_alert,
        )

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        patient_id = get_patient_id(cursor, session["user_id"])
        if patient_id is None:
            flash("Your patient profile was not found. Please register again.", "danger")
            return redirect(url_for("auth.register"))

        # Read the conditions saved on this patient's profile
        cursor.execute(
            """
            SELECT sc.name
            FROM patient_conditions pc
            JOIN special_conditions sc ON sc.condition_id = pc.condition_id
            WHERE pc.patient_id = %s
            """,
            (patient_id,),
        )
        conditions = [row["name"] for row in cursor.fetchall()]

        result = assess(selected, duration, conditions=conditions)

        additional_notes = "\n".join(
            value for value in (notes, followup_answers_text) if value
        )
        cursor.execute(
            """
            INSERT INTO symptom_records (patient_id, symptoms, duration, additional_notes, change_since_last)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (patient_id, ",".join(selected), duration, additional_notes or None, change or None),
        )
        record_id = cursor.lastrowid

        cursor.execute(
            """
            INSERT INTO triage_results (record_id, urgency_level, matched_rules, recommendation)
            VALUES (%s, %s, %s, %s)
            """,
            (record_id, result["urgency"], "; ".join(result["matched_rules"]), result["recommendation"]),
        )
        conn.commit()
    except mysql.connector.Error:
        conn.rollback()
        flash("Could not save your submission. Please try again.", "danger")
        return _render_symptom_form(
            selected=selected,
            duration=duration,
            change=change,
            notes=notes,
            notes_reviewed=notes_reviewed,
            followup_answers=followup_answers_text,
            followup_complete=True,
            red_flag_alert=red_flag_alert,
        )
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("patient.result", record_id=record_id))


@patient_bp.route("/result/<int:record_id>")
def result(record_id):
    if not is_patient():
        return redirect(url_for("auth.login"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        # The JOIN checks that this record belongs to the logged-in user
        cursor.execute(
            """
            SELECT s.record_id, s.symptoms, s.duration, s.additional_notes, s.created_at,
                   t.urgency_level, t.matched_rules, t.recommendation,
                   da.advice_text, da.updated_at AS advice_updated,
                   c.consultation_id,
                   EXISTS (
                       SELECT 1
                       FROM patient_conditions pc
                       WHERE pc.patient_id = p.patient_id
                   ) AS has_special_condition
            FROM symptom_records s
            JOIN triage_results t ON t.record_id = s.record_id
            JOIN patient_details p ON p.patient_id = s.patient_id
            LEFT JOIN doctor_advice da ON da.record_id = s.record_id
            LEFT JOIN consultations c ON c.record_id = s.record_id
            WHERE s.record_id = %s AND p.user_id = %s
            """,
            (record_id, session["user_id"]),
        )
        row = cursor.fetchone()
        images = []
        if row:
            cursor.execute(
                """
                SELECT image_id, description, created_at
                FROM patient_images
                WHERE record_id = %s
                ORDER BY created_at ASC, image_id ASC
                """,
                (record_id,),
            )
            images = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    if not row:
        flash("That record was not found.", "danger")
        return redirect(url_for("patient.dashboard"))

    preliminary_advice = PRELIMINARY_ADVICE.get(row["urgency_level"], "")
    risk_level = {"emergency": 5, "urgent": 3, "routine": 1}[row["urgency_level"]]
    if row["has_special_condition"]:
        risk_level = min(5, risk_level + 1)

    return render_template(
        "triage_result.html",
        r=row,
        labels=LABELS,
        preliminary_advice=preliminary_advice,
        suggested_specialist=suggested_specialist(row["symptoms"].split(",")),
        risk_level=risk_level,
        images=images,
    )


@patient_bp.route("/result/<int:record_id>/image", methods=["POST"])
def upload_image(record_id):
    if not is_patient():
        return redirect(url_for("auth.login"))

    if not request.form.get("consent"):
        flash("Please tick the consent checkbox before uploading a photo.", "danger")
        return redirect(url_for("patient.result", record_id=record_id))

    data, mime_type, error = _validate_image_upload(request.files.get("photo"))
    if error:
        flash(error, "danger")
        return redirect(url_for("patient.result", record_id=record_id))

    description = request.form.get("description", "").strip()

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT s.record_id, s.patient_id
            FROM symptom_records s
            JOIN patient_details p ON p.patient_id = s.patient_id
            WHERE s.record_id = %s AND p.user_id = %s
            """,
            (record_id, session["user_id"]),
        )
        record = cursor.fetchone()
        if not record:
            flash("That record was not found or does not belong to you.", "danger")
            return redirect(url_for("patient.dashboard"))

        cursor.execute(
            """
            INSERT INTO patient_images (record_id, patient_id, mime_type, image_data, description)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (record_id, record["patient_id"], mime_type, data, description or None),
        )
        conn.commit()
        flash("Photo uploaded for your doctor to review.", "success")
    except mysql.connector.Error:
        conn.rollback()
        flash("Could not upload the photo. Please try again.", "danger")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("patient.result", record_id=record_id))


@patient_bp.route("/image/<int:image_id>", methods=["GET"])
def view_image(image_id):
    if session.get("role") == "doctor":
        return redirect(url_for("doctor.view_image", image_id=image_id))
    if not is_patient():
        return redirect(url_for("auth.login"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT i.mime_type, i.image_data
            FROM patient_images i
            JOIN patient_details p ON p.patient_id = i.patient_id
            WHERE i.image_id = %s AND p.user_id = %s
            """,
            (image_id, session["user_id"]),
        )
        row = cursor.fetchone()
    finally:
        cursor.close()
        conn.close()

    if not row:
        flash("Image not found or you do not have access to it.", "danger")
        return redirect(url_for("patient.dashboard"))

    return Response(
        row["image_data"],
        mimetype=row["mime_type"],
        headers={"X-Content-Type-Options": "nosniff"},
    )


@patient_bp.route("/consult/<int:record_id>", methods=["GET"])
def consult(record_id):
    if not is_patient():
        return redirect(url_for("auth.login"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT c.consultation_id, c.record_id, c.room_name, c.created_at,
                   s.symptoms, s.duration, s.created_at AS submitted_at,
                   t.urgency_level, u_doc.full_name AS doctor_name
            FROM consultations c
            JOIN symptom_records s ON s.record_id = c.record_id
            JOIN triage_results t ON t.record_id = s.record_id
            JOIN patient_details p ON p.patient_id = s.patient_id
            LEFT JOIN doctors d ON d.doctor_id = c.doctor_id
            LEFT JOIN users u_doc ON u_doc.user_id = d.user_id
            WHERE c.record_id = %s AND p.user_id = %s
            """,
            (record_id, session["user_id"]),
        )
        consultation = cursor.fetchone()
        if not consultation:
            flash("Video consultation not found or you do not have access to it.", "danger")
            return redirect(url_for("patient.dashboard"))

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
        "patient_consult.html",
        consultation=consultation,
        jitsi_url=jitsi_url,
        prescriptions=prescriptions,
        labels=LABELS,
    )


@patient_bp.route("/conditions", methods=["GET", "POST"])
def conditions():
    if not is_patient():
        return redirect(url_for("auth.login"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        patient_id = get_patient_id(cursor, session["user_id"])
        if patient_id is None:
            flash("Your patient profile was not found. Please register again.", "danger")
            return redirect(url_for("auth.register"))

        if request.method == "POST":
            condition_id = request.form.get("condition_id", "")
            diagnosis_date = request.form.get("diagnosis_date") or None
            treating_doctor = request.form.get("treating_doctor", "").strip() or None

            if not condition_id.isdigit():
                flash("Please choose a condition.", "danger")
            else:
                cursor.execute(
                    """
                    INSERT IGNORE INTO patient_conditions
                        (patient_id, condition_id, diagnosis_date, treating_doctor)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (patient_id, int(condition_id), diagnosis_date, treating_doctor),
                )
                conn.commit()
                if cursor.rowcount:
                    flash("Condition added.", "success")
                else:
                    flash("You have already added this condition.", "info")
            return redirect(url_for("patient.conditions"))

        cursor.execute("SELECT condition_id, name FROM special_conditions ORDER BY name")
        all_conditions = cursor.fetchall()

        cursor.execute(
            """
            SELECT sc.name, pc.diagnosis_date, pc.treating_doctor
            FROM patient_conditions pc
            JOIN special_conditions sc ON sc.condition_id = pc.condition_id
            WHERE pc.patient_id = %s
            ORDER BY sc.name
            """,
            (patient_id,),
        )
        my_conditions = cursor.fetchall()
    except mysql.connector.Error:
        conn.rollback()
        flash("Could not save right now. Please try again.", "danger")
        return redirect(url_for("patient.dashboard"))
    finally:
        cursor.close()
        conn.close()

    return render_template(
        "conditions.html",
        all_conditions=all_conditions,
        my_conditions=my_conditions,
    )