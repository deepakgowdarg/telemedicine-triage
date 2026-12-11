import mysql.connector
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
from database.db import get_connection

facility_bp = Blueprint("facility", __name__)

FACILITY_TYPES = ("clinic", "hospital")


@facility_bp.route("/facility/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        facility_type = request.form.get("facility_type", "")
        license_number = request.form.get("license_number", "").strip()
        district = request.form.get("district", "").strip()
        address = request.form.get("address", "").strip() or None
        phone = request.form.get("phone", "").strip() or None
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not all([name, facility_type, license_number, district, email, password]):
            flash("Please fill in all the required fields.", "danger")
            return render_template("facility_register.html")
        if facility_type not in FACILITY_TYPES:
            flash("Please choose clinic or hospital.", "danger")
            return render_template("facility_register.html")
        if len(password) < 6:
            flash("Password must be at least 6 characters.", "danger")
            return render_template("facility_register.html")

        conn = get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT user_id FROM users WHERE email = %s", (email,))
            if cursor.fetchone():
                flash("This email is already registered.", "danger")
                return render_template("facility_register.html")

            cursor.execute(
                "INSERT INTO users (full_name, email, password_hash, role) VALUES (%s, %s, %s, 'facility')",
                (name, email, generate_password_hash(password)),
            )
            user_id = cursor.lastrowid
            cursor.execute(
                """
                INSERT INTO facilities (user_id, name, facility_type, license_number, district, address, phone)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (user_id, name, facility_type, license_number, district, address, phone),
            )
            conn.commit()
        except mysql.connector.IntegrityError:
            conn.rollback()
            flash("That licence number is already registered.", "danger")
            return render_template("facility_register.html")
        except mysql.connector.Error:
            conn.rollback()
            flash("Could not register right now. Please try again.", "danger")
            return render_template("facility_register.html")
        finally:
            cursor.close()
            conn.close()

        flash("Registration received. An administrator will verify it before you can use the system.", "success")
        return redirect(url_for("facility.login"))

    return render_template("facility_register.html")


@facility_bp.route("/facility/login", methods=["GET", "POST"])
def login():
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
            if user["role"] != "facility":
                flash("This is not a clinic or hospital account.", "danger")
                return render_template("facility_login.html")
            session.clear()
            session["user_id"] = user["user_id"]
            session["full_name"] = user["full_name"]
            session["role"] = "facility"
            return redirect(url_for("facility.dashboard"))

        flash("Invalid email or password.", "danger")

    return render_template("facility_login.html")


@facility_bp.route("/facility/dashboard")
def dashboard():
    if session.get("role") != "facility":
        flash("Please log in as a clinic or hospital first.", "danger")
        return redirect(url_for("facility.login"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT * FROM facilities WHERE user_id = %s", (session["user_id"],))
        facility = cursor.fetchone()
    finally:
        cursor.close()
        conn.close()

    if not facility:
        flash("Your clinic record was not found. Please register again.", "danger")
        return redirect(url_for("facility.register"))

    return render_template("facility_dashboard.html", facility=facility)

@facility_bp.route("/facility/doctors", methods=["GET", "POST"])
def doctors():
    if session.get("role") != "facility":
        flash("Please log in as a clinic or hospital first.", "danger")
        return redirect(url_for("facility.login"))

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT facility_id, status FROM facilities WHERE user_id = %s", (session["user_id"],))
        facility = cursor.fetchone()
        if not facility or facility["status"] != "approved":
            flash("Your clinic must be verified before you can add doctors.", "danger")
            return redirect(url_for("facility.dashboard"))

        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            specialization = request.form.get("specialization", "").strip() or None
            council_no = request.form.get("council_reg_number", "").strip()

            if not all([full_name, email, password, council_no]):
                flash("Please fill in name, email, password and council registration number.", "danger")
            elif len(password) < 6:
                flash("Password must be at least 6 characters.", "danger")
            else:
                cursor.execute("SELECT user_id FROM users WHERE email = %s", (email,))
                if cursor.fetchone():
                    flash("This email is already registered.", "danger")
                else:
                    cursor.execute(
                        "INSERT INTO users (full_name, email, password_hash, role) VALUES (%s, %s, %s, 'doctor')",
                        (full_name, email, generate_password_hash(password)),
                    )
                    doctor_user_id = cursor.lastrowid
                    cursor.execute(
                        """
                        INSERT INTO doctors (user_id, specialization, facility_id, council_reg_number, status)
                        VALUES (%s, %s, %s, %s, 'pending')
                        """,
                        (doctor_user_id, specialization, facility["facility_id"], council_no),
                    )
                    conn.commit()
                    flash("Doctor added. The administrator will verify the council registration.", "success")
                    return redirect(url_for("facility.doctors"))

        cursor.execute(
            """
            SELECT u.full_name, u.email, d.council_reg_number, d.status
            FROM doctors d JOIN users u ON u.user_id = d.user_id
            WHERE d.facility_id = %s
            ORDER BY u.full_name
            """,
            (facility["facility_id"],),
        )
        my_doctors = cursor.fetchall()
    except mysql.connector.Error:
        conn.rollback()
        flash("Could not save right now. Please try again.", "danger")
        my_doctors = []
    finally:
        cursor.close()
        conn.close()

    return render_template("facility_doctors.html", doctors=my_doctors)