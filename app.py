import os
import sqlite3
from datetime import date, time

from flask import Flask, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash


app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "development-only-change-me")
app.config["DATABASE"] = os.path.join(app.root_path, "attendance.db")
SUBJECTS = ("CNS", "BDT", "CCT", "Digital Marketing")
SUBJECT_DETAILS = {
    "CNS": "Cryptography and Network Security",
    "BDT": "Big Data Technologies",
    "CCT": "Cloud Computing Technologies",
    "Digital Marketing": "Digital Marketing",
}


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'teacher', 'student'))
        );

        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            attendance_date TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('Present', 'Absent', 'Late')),
            marked_by INTEGER,
            subject TEXT NOT NULL DEFAULT 'General',
            attendance_time TEXT,
            FOREIGN KEY (student_id) REFERENCES users(id),
            FOREIGN KEY (marked_by) REFERENCES users(id),
            UNIQUE(student_id, attendance_date, subject)
        );
        """
    )

    attendance_columns = {
        row["name"] for row in db.execute("PRAGMA table_info(attendance)").fetchall()
    }
    if "subject" not in attendance_columns or "attendance_time" not in attendance_columns:
        old_subject = "subject" if "subject" in attendance_columns else "'General'"
        old_time = "attendance_time" if "attendance_time" in attendance_columns else "NULL"
        with db:
            db.execute("ALTER TABLE attendance RENAME TO attendance_legacy")
            db.execute(
                """
                CREATE TABLE attendance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_id INTEGER NOT NULL,
                    attendance_date TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('Present', 'Absent', 'Late')),
                    marked_by INTEGER,
                    subject TEXT NOT NULL DEFAULT 'General',
                    attendance_time TEXT,
                    FOREIGN KEY (student_id) REFERENCES users(id),
                    FOREIGN KEY (marked_by) REFERENCES users(id),
                    UNIQUE(student_id, attendance_date, subject)
                )
                """
            )
            db.execute(
                "INSERT INTO attendance "
                "(id, student_id, attendance_date, status, marked_by, subject, attendance_time) "
                "SELECT id, student_id, attendance_date, status, marked_by, "
                f"{old_subject}, {old_time} FROM attendance_legacy"
            )
            db.execute("DROP TABLE attendance_legacy")

    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        users = (
            ("Administrator", "admin@attendance.com", "admin123", "admin"),
            ("Alex Teacher", "teacher@attendance.com", "teacher123", "teacher"),
        )
        db.executemany(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            [(name, email, generate_password_hash(password), role) for name, email, password, role in users],
        )
        db.commit()


@app.before_request
def initialize_database():
    init_db()


@app.context_processor
def utility_processor():
    return {
        "current_user": session.get("user"),
        "today": date.today().isoformat(),
        "subjects": SUBJECTS,
        "subject_details": SUBJECT_DETAILS,
        "subject_filters": SUBJECTS,
    }


@app.route("/")
def home():
    if session.get("user"):
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user"):
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "")
        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE LOWER(email) = ? AND role = ?", (email, role)
        ).fetchone()

        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user"] = {
                "id": user["id"],
                "name": user["name"],
                "email": user["email"],
                "role": user["role"],
            }
            return redirect(url_for("dashboard"))

        flash("Invalid email, password, or role.", "error")

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user"):
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not name or not email or not password:
            flash("Name, email, and password are required.", "error")
        elif len(password) < 8:
            flash("Password must be at least 8 characters long.", "error")
        elif password != confirm_password:
            flash("Passwords do not match.", "error")
        else:
            db = get_db()
            try:
                db.execute(
                    "INSERT INTO users (name, email, password_hash, role) "
                    "VALUES (?, ?, ?, 'student')",
                    (name, email, generate_password_hash(password)),
                )
                db.commit()
            except sqlite3.IntegrityError:
                flash("An account with that email already exists.", "error")
            else:
                flash("Your student account is ready. Please sign in.", "success")
                return redirect(url_for("login"))

    return render_template(
        "register.html",
        name=request.form.get("name", "").strip(),
        email=request.form.get("email", "").strip().lower(),
    )


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


def login_required():
    if not session.get("user"):
        return redirect(url_for("login"))
    return None


@app.route("/dashboard")
def dashboard():
    redirected = login_required()
    if redirected:
        return redirected

    user = session["user"]
    db = get_db()
    students = db.execute(
        "SELECT id, name, email FROM users WHERE role = 'student' ORDER BY name"
    ).fetchall()
    today = date.today().isoformat()
    valid_statuses = ("Present", "Absent", "Late")

    if user["role"] == "student":
        student_profile = db.execute(
            "SELECT id, name, email FROM users WHERE id = ? AND role = 'student'",
            (user["id"],),
        ).fetchone()
        if not student_profile:
            session.clear()
            flash("Student account was not found. Please sign in again.", "error")
            return redirect(url_for("login"))

        selected_date = request.args.get("attendance_date", "").strip()
        selected_month = request.args.get("month", "").strip()
        selected_subject = request.args.get("subject", "").strip()
        selected_status = request.args.get("status", "").strip()
        view_mode = request.args.get("view", "daily").strip()

        if selected_date:
            try:
                date.fromisoformat(selected_date)
            except ValueError:
                flash("Choose a valid attendance date.", "error")
                return redirect(url_for("dashboard"))
        month_start = None
        month_end = None
        if selected_month:
            try:
                month_start = date.fromisoformat(f"{selected_month}-01")
            except ValueError:
                flash("Choose a valid attendance month.", "error")
                return redirect(url_for("dashboard"))
            if len(selected_month) != 7:
                flash("Choose a valid attendance month.", "error")
                return redirect(url_for("dashboard"))
            month_end = (
                date(month_start.year + 1, 1, 1)
                if month_start.month == 12
                else date(month_start.year, month_start.month + 1, 1)
            )
        if selected_subject and selected_subject not in SUBJECTS:
            flash("Choose a valid subject.", "error")
            return redirect(url_for("dashboard"))
        if selected_status and selected_status not in valid_statuses:
            flash("Choose a valid attendance status.", "error")
            return redirect(url_for("dashboard"))
        if view_mode not in ("daily", "subject"):
            flash("Choose a valid attendance view.", "error")
            return redirect(url_for("dashboard"))

        subject_placeholders = ", ".join("?" for _ in SUBJECTS)
        conditions = [
            "student_id = ?",
            f"subject IN ({subject_placeholders})",
        ]
        parameters = [student_profile["id"], *SUBJECTS]
        if selected_date:
            conditions.append("attendance_date = ?")
            parameters.append(selected_date)
        if month_start and month_end:
            conditions.append("attendance_date >= ? AND attendance_date < ?")
            parameters.extend((month_start.isoformat(), month_end.isoformat()))
        if selected_subject:
            conditions.append("subject = ?")
            parameters.append(selected_subject)
        if selected_status:
            conditions.append("status = ?")
            parameters.append(selected_status)
        order_by = (
            "subject, attendance_date DESC"
            if view_mode == "subject"
            else "attendance_date DESC, subject"
        )
        attendance_rows = db.execute(
            "SELECT attendance_date, subject, attendance_time, status FROM attendance "
            f"WHERE {' AND '.join(conditions)} ORDER BY {order_by}",
            parameters,
        ).fetchall()

        subject_totals = {
            subject: {"total": 0, "present": 0, "absent": 0, "late": 0}
            for subject in SUBJECTS
        }
        date_totals = {}
        stats = {"total": 0, "present": 0, "absent": 0, "late": 0}
        records = []
        for row in attendance_rows:
            record = dict(row)
            record_date = date.fromisoformat(row["attendance_date"])
            record["day_name"] = record_date.strftime("%A")
            record["display_date"] = record_date.strftime("%d-%m-%Y")
            records.append(record)
            stats["total"] += 1
            subject_totals[row["subject"]]["total"] += 1
            if row["status"] == "Present":
                stats["present"] += 1
                subject_totals[row["subject"]]["present"] += 1
            elif row["status"] == "Late":
                stats["late"] += 1
                subject_totals[row["subject"]]["late"] += 1
            else:
                stats["absent"] += 1
                subject_totals[row["subject"]]["absent"] += 1

            daily = date_totals.setdefault(
                row["attendance_date"], {"total": 0, "present": 0}
            )
            daily["total"] += 1
            daily["present"] += row["status"] == "Present"

        attendance_rate = (
            round(stats["present"] / stats["total"] * 100)
            if stats["total"]
            else None
        )
        subject_stats = []
        for subject in SUBJECTS:
            summary = subject_totals[subject]
            summary["subject"] = subject
            summary["description"] = SUBJECT_DETAILS[subject]
            summary["rate"] = (
                round(summary["present"] / summary["total"] * 100)
                if summary["total"]
                else None
            )
            subject_stats.append(summary)

        subject_rates = {
            summary["subject"]: summary["rate"] for summary in subject_stats
        }
        for record in records:
            record["subject_rate"] = subject_rates[record["subject"]]

        chart_data = {
            "subjectLabels": list(SUBJECTS),
            "subjectRates": [summary["rate"] for summary in subject_stats],
            "present": stats["present"],
            "notPresent": stats["absent"] + stats["late"],
            "dateLabels": sorted(date_totals),
            "dateRates": [
                round(date_totals[day]["present"] / date_totals[day]["total"] * 100)
                for day in sorted(date_totals)
            ],
        }
        return render_template(
            "student_dashboard.html",
            page="student",
            student_profile=student_profile,
            records=records,
            stats=stats,
            attendance_rate=attendance_rate,
            subject_stats=subject_stats,
            chart_data=chart_data,
            selected_date=selected_date,
            selected_month=selected_month,
            selected_subject=selected_subject,
            selected_status=selected_status,
            view_mode=view_mode,
        )

    search_date = request.args.get("search_date", "").strip()
    search_status = request.args.get("search_status", "").strip()
    search_subject = request.args.get("search_subject", "").strip()
    if search_status and search_status not in valid_statuses:
        flash("Choose a valid attendance status.", "error")
        return redirect(url_for("dashboard"))
    if search_subject and search_subject not in SUBJECTS:
        flash("Choose a valid subject.", "error")
        return redirect(url_for("dashboard"))

    student_search = request.args.get("student_search", "").strip()
    subject_placeholders = ", ".join("?" for _ in SUBJECTS)
    student_conditions = ["u.role = 'student'"]
    student_rate_parameters = list(SUBJECTS)
    if student_search:
        student_conditions.append("u.name LIKE ?")
        student_rate_parameters.append(f"%{student_search}%")
    student_rate_rows = db.execute(
        "SELECT u.id AS student_id, u.name AS student_name, a.subject, "
        "COUNT(a.id) AS total, "
        "SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS attended "
        "FROM users u "
        f"LEFT JOIN attendance a ON a.student_id = u.id AND a.subject IN ({subject_placeholders}) "
        f"WHERE {' AND '.join(student_conditions)} "
        "GROUP BY u.id, u.name, a.subject ORDER BY u.name, a.subject",
        student_rate_parameters,
    ).fetchall()
    student_rate_map = {}
    for row in student_rate_rows:
        student_rate = student_rate_map.setdefault(
            row["student_id"],
            {
                "name": row["student_name"],
                "rates": {subject: None for subject in SUBJECTS},
            },
        )
        if row["subject"] and row["total"]:
            student_rate["rates"][row["subject"]] = round(
                row["attended"] / row["total"] * 100
            )
    student_attendance = list(student_rate_map.values())

    conditions = [
        "u.role = 'student'",
        f"a.subject IN ({subject_placeholders})",
    ]
    parameters = list(SUBJECTS)
    if student_search:
        conditions.append("u.name LIKE ?")
        parameters.append(f"%{student_search}%")
    if search_date:
        conditions.append("a.attendance_date = ?")
        parameters.append(search_date)
    if search_status:
        conditions.append("a.status = ?")
        parameters.append(search_status)
    if search_subject:
        conditions.append("a.subject = ?")
        parameters.append(search_subject)
    records = db.execute(
        "SELECT a.id, a.attendance_date, a.subject, a.attendance_time, "
        "a.status, u.name AS student_name, "
        "(SELECT CAST(ROUND(100.0 * SUM("
        "CASE WHEN a2.status = 'Present' THEN 1 ELSE 0 END) / COUNT(*)) AS INTEGER) "
        "FROM attendance a2 WHERE a2.student_id = a.student_id AND a2.subject = a.subject) "
        "AS subject_rate "
        "FROM attendance a JOIN users u ON u.id = a.student_id "
        f"WHERE {' AND '.join(conditions)} "
        "ORDER BY a.attendance_date DESC, a.attendance_time, u.name, a.subject LIMIT 300",
        parameters,
    ).fetchall()
    records = [
        {
            **dict(row),
            "day_name": date.fromisoformat(row["attendance_date"]).strftime("%A"),
            "display_date": date.fromisoformat(row["attendance_date"]).strftime("%d-%m-%Y"),
        }
        for row in records
    ]
    today_records = db.execute(
        "SELECT status, COUNT(*) AS count FROM attendance "
        f"WHERE attendance_date = ? AND subject IN ({subject_placeholders}) GROUP BY status",
        (today, *SUBJECTS),
    ).fetchall()
    counts = {"Present": 0, "Absent": 0, "Late": 0}
    for row in today_records:
        counts[row["status"]] = row["count"]

    return render_template(
        "dashboard.html",
        page="management",
        students=students,
        records=records,
        total_students=len(students),
        today_counts=counts,
        selected_date=today,
        search_date=search_date,
        search_status=search_status,
        search_subject=search_subject,
        student_search=student_search,
        student_attendance=student_attendance,
    )


@app.route("/attendance", methods=["POST"])
def mark_attendance():
    redirected = login_required()
    if redirected:
        return redirected

    is_student = session["user"]["role"] == "student"
    student_id = (
        str(session["user"]["id"])
        if is_student
        else request.form.get("student_id")
    )
    attendance_date = request.form.get("attendance_date")
    status = request.form.get("status")
    subject = request.form.get("subject", "").strip()
    attendance_time = request.form.get("attendance_time", "").strip()
    valid_statuses = ("Present", "Absent") if is_student else ("Present", "Absent", "Late")
    if (
        not student_id
        or not attendance_date
        or status not in valid_statuses
        or subject not in SUBJECTS
        or not attendance_time
    ):
        flash("Please complete all attendance fields.", "error")
        return redirect(url_for("dashboard"))

    try:
        date.fromisoformat(attendance_date)
        attendance_time = time.fromisoformat(attendance_time).strftime("%H:%M")
    except ValueError:
        flash("Enter a valid attendance date and time.", "error")
        return redirect(url_for("dashboard"))

    db = get_db()
    student = db.execute(
        "SELECT id FROM users WHERE id = ? AND role = 'student'",
        (student_id,),
    ).fetchone()
    if not student:
        flash("Choose a valid student.", "error")
        return redirect(url_for("dashboard"))
    attendance_values = (
        student_id,
        attendance_date,
        subject,
        status,
        attendance_time,
        session["user"]["id"],
    )
    if is_student:
        try:
            db.execute(
                "INSERT INTO attendance "
                "(student_id, attendance_date, subject, status, attendance_time, marked_by) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                attendance_values,
            )
            db.commit()
        except sqlite3.IntegrityError:
            flash("Attendance for this subject and date is already recorded.", "error")
            return redirect(url_for("dashboard"))
    else:
        db.execute(
            "INSERT INTO attendance "
            "(student_id, attendance_date, subject, status, attendance_time, marked_by) "
            "VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(student_id, attendance_date, subject) "
            "DO UPDATE SET status = excluded.status, attendance_time = excluded.attendance_time, "
            "marked_by = excluded.marked_by",
            attendance_values,
        )
        db.commit()
    flash("Attendance saved successfully.", "success")
    return redirect(url_for("dashboard"))


@app.route("/students", methods=["POST"])
def add_student():
    redirected = login_required()
    if redirected:
        return redirected
    if session["user"]["role"] != "admin":
        flash("Only administrators can add students.", "error")
        return redirect(url_for("dashboard"))

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    if not name or not email or not password:
        flash("Name, email, and password are required.", "error")
        return redirect(url_for("dashboard"))

    db = get_db()
    try:
        db.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'student')",
            (name, email, generate_password_hash(password)),
        )
        db.commit()
        flash("Student added successfully.", "success")
    except sqlite3.IntegrityError:
        flash("A user with that email already exists.", "error")
    return redirect(url_for("dashboard"))


@app.errorhandler(404)
def not_found(_error):
    return render_template("login.html"), 404


if __name__ == "__main__":
    app.run(debug=True)
