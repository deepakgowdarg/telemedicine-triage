import mysql.connector
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
from database.db import get_connection

auth_bp = Blueprint("auth", __name__)


def _load_clinics():
    """Approved clinics and hospitals, for the patient's dropdown."""
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT facility_id, name, district FROM facilities WHERE status = 'approved' ORDER BY name"
        )
        return cursor.fetchall()
    finally:
        cursor.close()
        conn.close()


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        age = request.form.get("age", "").strip()
        phone = request.form.get("phone", "").strip()

        # Chosen clinic: a number, or None if the patient chose "Choose later"
        facility_raw = request.form.get("facility_id", "")
        facility_id = int(facility_raw) if facility_raw.isdigit() else None

        if not full_name or not email or not password:
            flash("Please fill in your name, email and password.", "danger")
            return render_template("register.html", clinics=_load_clinics())

        if len(password) < 6:
            flash("Password must be at least 6 characters.", "danger")
            return render_template("register.html", clinics=_load_clinics())

        conn = get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT user_id FROM users WHERE email = %s", (email,))
            if cursor.fetchone():
                flash("This email is already registered. Please log in.", "danger")
                return render_template("register.html", clinics=_load_clinics())

            password_hash = generate_password_hash(password)

            cursor.execute(
                "INSERT INTO users (full_name, email, password_hash, role) VALUES (%s, %s, %s, 'patient')",
                (full_name, email, password_hash),
            )
            user_id = cursor.lastrowid

            cursor.execute(
                """
                INSERT INTO patient_details (user_id, age, phone, facility_id)
                VALUES (%s, %s, %s, %s)
                """,
                (user_id, int(age) if age.isdigit() else None, phone or None, facility_id),
            )
            patient_id = cursor.lastrowid

                        # Assign the new patient to an approved doctor at the chosen clinic
            if facility_id:
                cursor.execute(
                    "SELECT doctor_id FROM doctors WHERE facility_id = %s AND status = 'approved' ORDER BY doctor_id LIMIT 1",
                    (facility_id,),
                )
                doctor_row = cursor.fetchone()
                if doctor_row:
                    cursor.execute(
                        "INSERT IGNORE INTO doctor_patient_assignments (doctor_id, patient_id) VALUES (%s, %s)",
                        (doctor_row[0], patient_id),
                    )
            conn.commit()
        except mysql.connector.Error:
            conn.rollback()
            flash("Could not register right now. Please try again.", "danger")
            return render_template("register.html", clinics=_load_clinics())
        finally:
            cursor.close()
            conn.close()

        flash("Registration successful. Please log in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("register.html", clinics=_load_clinics())


def _login_view(expected_role, template, dashboard_endpoint):
    """Shared login logic. Each login page accepts only its own role."""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT user_id, full_name, password_hash, role FROM users WHERE email = %s",
            (email,),
        )
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            if user["role"] != expected_role:
                if expected_role == "doctor":
                    flash("This is a patient account. Please use the patient login.", "danger")
                else:
                    flash("This is a doctor account. Please use the doctor login.", "danger")
                return render_template(template)

            # Doctors must be approved by the administrator before they can log in
            if user["role"] == "doctor":
                conn = get_connection()
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT status FROM doctors WHERE user_id = %s", (user["user_id"],))
                doctor = cursor.fetchone()
                cursor.close()
                conn.close()
                if not doctor or doctor["status"] != "approved":
                    flash("Your account is waiting for verification by the administrator.", "danger")
                    return render_template(template)

            session.clear()
            session["user_id"] = user["user_id"]
            session["full_name"] = user["full_name"]
            session["role"] = user["role"]
            flash(f"Welcome, {user['full_name']}.", "success")
            return redirect(url_for(dashboard_endpoint))

        # Same message for wrong email or wrong password
        flash("Invalid email or password.", "danger")

    return render_template(template)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    return _login_view("patient", "login.html", "patient.dashboard")


@auth_bp.route("/doctor/login", methods=["GET", "POST"])
def doctor_login():
    return _login_view("doctor", "doctor_login.html", "doctor.dashboard")


@auth_bp.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))