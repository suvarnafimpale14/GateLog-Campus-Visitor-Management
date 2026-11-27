
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash
)


import re
from datetime import datetime

from werkzeug.security import check_password_hash
from db import get_connection

import os


app = Flask(__name__)

app.config["SECRET_KEY"] = os.environ.get(
    "GATELOG_SECRET_KEY",
    "development-key-change-before-deployment"
)


@app.route("/")
def home():
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form.get(
            "username", ""
        ).strip()

        password = request.form.get(
            "password", ""
        )

        connection = get_connection()

        if connection is None:
            flash("Unable to connect to the database.")
            return render_template("login.html")

        cursor = None

        try:
            cursor = connection.cursor(dictionary=True)

            sql = """
                SELECT user_id, username, password_hash
                FROM users
                WHERE username = %s
            """

            cursor.execute(sql, (username,))
            user = cursor.fetchone()

            if user and check_password_hash(
                user["password_hash"], password
            ):
                session.clear()
                session["user_id"] = user["user_id"]
                session["username"] = user["username"]

                return redirect(url_for("dashboard"))

            flash("Invalid username or password.")

        except Exception:
            app.logger.exception("Login database operation failed")
            flash("A login error occurred. Please try again.")

        finally:
            if cursor is not None:
                cursor.close()

            connection.close()

    return render_template("login.html")



@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_connection()

    if connection is None:
        flash("Database connection failed.")
        return render_template(
            "dashboard.html",
            username=session["username"],
            visitors_today=0,
            visitors_inside=0
        )

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        # Count visitors who entered today
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM visitors
            WHERE entry_time >= CURDATE()
              AND entry_time < CURDATE() + INTERVAL 1 DAY
        """)

        visitors_today = cursor.fetchone()["total"]

        # Count visitors currently inside
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM visitors
            WHERE status = 'Inside'
              AND exit_time IS NULL
        """)

        visitors_inside = cursor.fetchone()["total"]

        return render_template(
            "dashboard.html",
            username=session["username"],
            visitors_today=visitors_today,
            visitors_inside=visitors_inside
        )

    finally:
        if cursor is not None:
            cursor.close()

        connection.close()

        
@app.route("/visitor/add", methods=["GET", "POST"])
def add_visitor():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        mobile = request.form.get("mobile", "").strip()
        purpose = request.form.get("purpose", "")
        person_to_meet = request.form.get(
            "person_to_meet", ""
        ).strip()
        id_proof_type = request.form.get("id_proof_type", "")
        vehicle_no = request.form.get("vehicle_no", "").strip().upper()

        # Validate visitor name
        if not name or not re.fullmatch(r"[A-Za-z ]+", name):
            flash("Name must contain letters and spaces only.")
            return redirect(url_for("add_visitor"))

        # Validate mobile
        if not re.fullmatch(r"[0-9]{10}", mobile):
            flash("Mobile number must contain exactly 10 digits.")
            return redirect(url_for("add_visitor"))

        # Validate purpose
        allowed_purposes = [
            "Admission", "Meeting", "Delivery",
            "Interview", "Other"
        ]

        if purpose not in allowed_purposes:
            flash("Please select a valid purpose.")
            return redirect(url_for("add_visitor"))

        # Validate person to meet
        if not person_to_meet:
            flash("Person to meet is required.")
            return redirect(url_for("add_visitor"))

        # Validate ID proof
        allowed_id_types = [
            "Aadhaar", "PAN", "Driving Licence", "Other"
        ]

        if id_proof_type not in allowed_id_types:
            flash("Please select a valid ID proof type.")
            return redirect(url_for("add_visitor"))

        # Validate optional vehicle number
        if vehicle_no and not re.fullmatch(
            r"[A-Z]{2}[0-9]{2}[A-Z]{2}[0-9]{4}",
            vehicle_no
        ):
            flash("Vehicle number must look like MH15AB1234.")
            return redirect(url_for("add_visitor"))

        connection = get_connection()

        if connection is None:
            flash("Database connection failed.")
            return redirect(url_for("add_visitor"))

        cursor = None

        try:
            cursor = connection.cursor()

            cursor.execute(
                """
                INSERT INTO visitors (
                    name, mobile, purpose, person_to_meet,
                    id_proof_type, vehicle_no
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    name, mobile, purpose, person_to_meet,
                    id_proof_type, vehicle_no or None
                )
            )

            connection.commit()
            flash("Visitor entry recorded successfully!")
            return redirect(url_for("visitors"))

        except Exception:
            connection.rollback()
            app.logger.exception("Failed to add visitor")
            flash("Unable to save visitor. Please try again.")

        finally:
            if cursor is not None:
                cursor.close()
            connection.close()

    return render_template("visitor_form.html")


@app.route("/visitors")
def visitors():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_connection()

    if connection is None:
        flash("Database connection failed.")
        return redirect(url_for("dashboard"))

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                visitor_id,
                name,
                mobile,
                purpose,
                person_to_meet,
                id_proof_type,
                vehicle_no,
                entry_time,
                exit_time,
                status
            FROM visitors
            ORDER BY entry_time DESC
        """)

        visitor_records = cursor.fetchall()

        return render_template(
            "visitors.html",
            visitors=visitor_records
        )

    finally:
        if cursor is not None:
            cursor.close()

        connection.close()





@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=True)
