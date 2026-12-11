from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from database.db import get_connection
from config import ADMIN_KEY

admin_bp = Blueprint("admin", __name__)


def _is_admin():
    return session.get("is_admin") is True


@admin_bp.route("/admin", methods=["GET", "POST"])
def admin_home():
    if not _is_admin():
        if request.method == "POST":
            if ADMIN_KEY and request.form.get("admin_key") == ADMIN_KEY:
                session["is_admin"] = True
            else:
                flash("Wrong admin key.", "danger")
                return render_template("admin.html", authorised=False, facilities=[], pending_doctors=[])
        if not _is_admin():
            return render_template("admin.html", authorised=False, facilities=[], pending_doctors=[])

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT facility_id, name, facility_type, license_number, district, phone, status
            FROM facilities
            ORDER BY FIELD(status, 'pending', 'approved', 'rejected'), created_at DESC
            """
        )
        facilities = cursor.fetchall()

        cursor.execute(
            """
            SELECT d.doctor_id, u.full_name, u.email, d.council_reg_number, d.status, f.name AS clinic
            FROM doctors d
            JOIN users u ON u.user_id = d.user_id
            LEFT JOIN facilities f ON f.facility_id = d.facility_id
            WHERE d.status = 'pending'
            """
        )
        pending_doctors = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    return render_template("admin.html", authorised=True, facilities=facilities, pending_doctors=pending_doctors)


@admin_bp.route("/admin/facility/<int:facility_id>/<action>", methods=["POST"])
def set_status(facility_id, action):
    if not _is_admin():
        return redirect(url_for("admin.admin_home"))

    new_status = {"approve": "approved", "reject": "rejected"}.get(action)
    if not new_status:
        flash("Unknown action.", "danger")
        return redirect(url_for("admin.admin_home"))

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("UPDATE facilities SET status = %s WHERE facility_id = %s", (new_status, facility_id))
        conn.commit()
    finally:
        cursor.close()
        conn.close()

    flash(f"Clinic or hospital {new_status}.", "success")
    return redirect(url_for("admin.admin_home"))


@admin_bp.route("/admin/doctor/<int:doctor_id>/<action>", methods=["POST"])
def set_doctor_status(doctor_id, action):
    if not _is_admin():
        return redirect(url_for("admin.admin_home"))

    new_status = {"approve": "approved", "reject": "rejected"}.get(action)
    if not new_status:
        flash("Unknown action.", "danger")
        return redirect(url_for("admin.admin_home"))

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("UPDATE doctors SET status = %s WHERE doctor_id = %s", (new_status, doctor_id))
        conn.commit()
    finally:
        cursor.close()
        conn.close()

    flash(f"Doctor {new_status}.", "success")
    return redirect(url_for("admin.admin_home"))


@admin_bp.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    flash("Left the administrator page.", "info")
    return redirect(url_for("index"))