
from flask import Flask, render_template, request, redirect, url_for, session, flash
from db import get_connection
from werkzeug.security import check_password_hash
import re
import csv
import io
from datetime import datetime
from flask import Response

app = Flask(__name__)
app.secret_key = "gatelog_secret_key"


# ---------------- LOGIN ----------------

@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        connection = get_connection()

        if connection is None:
            flash("Database connection failed.", "danger")
            return render_template("login.html")

        cursor = None

        try:
            cursor = connection.cursor(dictionary=True)

            cursor.execute(
                "SELECT * FROM users WHERE username = %s",
                (username,)
            )

            user = cursor.fetchone()

            if user and check_password_hash(user["password_hash"], password):

                session["user_id"] = user["user_id"]
                session["username"] = user["username"]

                flash("Login successful!", "success")
                return redirect(url_for("dashboard"))

            flash("Invalid username or password.", "danger")

        except Exception:
            app.logger.exception("Login error")
            flash("Unable to process login.", "danger")

        finally:
            if cursor is not None:
                cursor.close()
            connection.close()

    return render_template("login.html")


# ---------------- DASHBOARD ----------------

@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return render_template(
            "dashboard.html",
            username=session.get("username"),
            visitors_today=0,
            visitors_inside=0
        )

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        # Visitors registered today
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM visitors
            WHERE entry_time >= CURDATE()
              AND entry_time < CURDATE() + INTERVAL 1 DAY
        """)

        visitors_today = cursor.fetchone()["total"]

        # Visitors currently inside
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM visitors
            WHERE status = 'Inside'
              AND exit_time IS NULL
        """)

        visitors_inside = cursor.fetchone()["total"]

        return render_template(
            "dashboard.html",
            username=session.get("username"),
            visitors_today=visitors_today,
            visitors_inside=visitors_inside
        )

    except Exception:
        app.logger.exception("Dashboard error")
        flash("Unable to load dashboard.", "danger")

        return render_template(
            "dashboard.html",
            username=session.get("username"),
            visitors_today=0,
            visitors_inside=0
        )

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


# ---------------- ADD VISITOR ----------------

@app.route("/visitor/add", methods=["GET", "POST"])
def add_visitor():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        mobile = request.form.get("mobile", "").strip()
        purpose = request.form.get("purpose", "").strip()
        person_to_meet = request.form.get("person_to_meet", "").strip()
        id_proof_type = request.form.get("id_proof_type", "").strip()
        vehicle_no = request.form.get("vehicle_no", "").strip().upper()

        allowed_purposes = [
            "Admission", "Meeting", "Delivery", "Interview", "Other"
        ]

        allowed_id_proofs = [
            "Aadhaar", "PAN", "Driving Licence", "Other"
        ]

        # Validation
        if not re.fullmatch(r"[A-Za-z ]+", name):
            flash("Name must contain only letters and spaces.", "danger")
            return render_template("visitor_form.html")

        if not re.fullmatch(r"[0-9]{10}", mobile):
            flash("Mobile number must contain exactly 10 digits.", "danger")
            return render_template("visitor_form.html")

        if purpose not in allowed_purposes:
            flash("Please select a valid purpose.", "danger")
            return render_template("visitor_form.html")

        if not person_to_meet:
            flash("Person to meet is required.", "danger")
            return render_template("visitor_form.html")

        if id_proof_type not in allowed_id_proofs:
            flash("Please select a valid ID proof.", "danger")
            return render_template("visitor_form.html")

        if vehicle_no and not re.fullmatch(
            r"[A-Z]{2}[0-9]{2}[A-Z]{2}[0-9]{4}",
            vehicle_no
        ):
            flash("Invalid vehicle number format.", "danger")
            return render_template("visitor_form.html")

        connection = get_connection()

        if connection is None:
            flash("Database connection failed.", "danger")
            return render_template("visitor_form.html")

        cursor = None

        try:
            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO visitors (
                    name,
                    mobile,
                    purpose,
                    person_to_meet,
                    id_proof_type,
                    vehicle_no
                )
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (
                name,
                mobile,
                purpose,
                person_to_meet,
                id_proof_type,
                vehicle_no if vehicle_no else None
            ))

            connection.commit()

            flash("Visitor registered successfully!", "success")
            return redirect(url_for("visitors"))

        except Exception:
            connection.rollback()
            app.logger.exception("Add visitor error")
            flash("Unable to register visitor.", "danger")

        finally:
            if cursor is not None:
                cursor.close()
            connection.close()

    return render_template("visitor_form.html")


# ---------------- VIEW VISITORS ----------------

@app.route("/visitors")
def visitors():

    if "user_id" not in session:
        return redirect(url_for("login"))

    search = request.args.get("search", "").strip()
    visit_date = request.args.get("date", "").strip()
    status = request.args.get("status", "").strip()

    connection = get_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("dashboard"))

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        sql = """
            SELECT *,
                CASE
                    WHEN exit_time IS NOT NULL
                    THEN TIMESTAMPDIFF(MINUTE, entry_time, exit_time)
                    ELSE NULL
                END AS duration_minutes
            FROM visitors
            WHERE 1=1
        """

        params = []

        # Search by name or mobile
        if search:
            sql += " AND (name LIKE %s OR mobile LIKE %s)"
            params.extend([f"%{search}%", f"%{search}%"])

        # Filter by date
        if visit_date:
            sql += " AND DATE(entry_time) = %s"
            params.append(visit_date)

        # Filter by status
        if status in ["Inside", "Exited"]:
            sql += " AND status = %s"
            params.append(status)

        sql += " ORDER BY entry_time DESC"

        cursor.execute(sql, params)
        visitors_list = cursor.fetchall()

        return render_template(
            "visitors.html",
            visitors=visitors_list,
            search=search,
            visit_date=visit_date,
            status=status
        )

    except Exception:
        app.logger.exception("View visitors error")
        flash("Unable to load visitor records.", "danger")
        return redirect(url_for("dashboard"))

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


# ---------------- MARK VISITOR EXIT ----------------

@app.route("/visitor/<int:visitor_id>/exit", methods=["POST"])
def mark_exit(visitor_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("visitors"))

    cursor = None

    try:
        cursor = connection.cursor()

        # Only allow exit once
        cursor.execute("""
            UPDATE visitors
            SET exit_time = NOW(),
                status = 'Exited'
            WHERE visitor_id = %s
              AND status = 'Inside'
              AND exit_time IS NULL
        """, (visitor_id,))

        if cursor.rowcount == 1:
            connection.commit()
            flash("Visitor exit recorded successfully!", "success")

        else:
            connection.rollback()
            flash("Visitor already exited or record not found.", "warning")

    except Exception:
        connection.rollback()
        app.logger.exception("Mark exit error")
        flash("Unable to record visitor exit.", "danger")

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()

    return redirect(url_for("visitors"))


# ---------------- LOGOUT ----------------


# ---------------- EXPORT VISITORS ----------------

@app.route("/visitors/export")
def export_visitors():

    if "user_id" not in session:
        return redirect(url_for("login"))

    search = request.args.get("search", "").strip()
    visit_date = request.args.get("date", "").strip()
    status = request.args.get("status", "").strip()

    connection = get_connection()

    if connection is None:
        flash("Database connection failed.", "danger")
        return redirect(url_for("visitors"))

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        sql = """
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
                status,
                CASE
                    WHEN exit_time IS NOT NULL
                    THEN TIMESTAMPDIFF(MINUTE, entry_time, exit_time)
                    ELSE NULL
                END AS duration_minutes
            FROM visitors
            WHERE 1=1
        """

        params = []

        if search:
            sql += " AND (name LIKE %s OR mobile LIKE %s)"
            params.extend([f"%{search}%", f"%{search}%"])

        if visit_date:
            sql += " AND DATE(entry_time) = %s"
            params.append(visit_date)

        if status in ["Inside", "Exited"]:
            sql += " AND status = %s"
            params.append(status)

        sql += " ORDER BY entry_time DESC"

        cursor.execute(sql, params)
        records = cursor.fetchall()

        output = io.StringIO()
        writer = csv.writer(output)

        # Report heading
        writer.writerow([
            "Visitor ID",
            "Visitor Name",
            "Mobile",
            "Purpose",
            "Person to Meet",
            "ID Proof",
            "Vehicle Number",
            "Entry Time",
            "Exit Time",
            "Duration",
            "Status"
        ])

        # Report records
        for visitor in records:

            duration = ""

            if visitor["duration_minutes"] is not None:
                total_minutes = visitor["duration_minutes"]
                duration = f"{total_minutes // 60}h {total_minutes % 60}m"

            writer.writerow([
                visitor["visitor_id"],
                visitor["name"],
                visitor["mobile"],
                visitor["purpose"],
                visitor["person_to_meet"],
                visitor["id_proof_type"],
                visitor["vehicle_no"] or "",
                visitor["entry_time"],
                visitor["exit_time"] or "",
                duration,
                visitor["status"]
            ])

        csv_data = "\ufeff" + output.getvalue()

        filename = "GateLog_Visitors_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".csv"

        return Response(
            csv_data,
            mimetype="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"'
            }
        )

    except Exception:
        app.logger.exception("Export visitors error")
        flash("Unable to export visitor records.", "danger")
        return redirect(url_for("visitors"))

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


@app.route("/logout")
def logout():

    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


# ---------------- RUN APPLICATION ----------------

if __name__ == "__main__":
    app.run(debug=True)
