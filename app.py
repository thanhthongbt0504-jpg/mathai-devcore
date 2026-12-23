import os
from datetime import datetime, timezone
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash
from sqlalchemy import text

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "")
if not app.config["SECRET_KEY"]:
    raise RuntimeError("SECRET_KEY environment variable is required.")

database_url = os.environ.get("DATABASE_URL", "sqlite:///devcore_local.db")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)

app.config.update(
    SQLALCHEMY_DATABASE_URI=database_url,
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "true").lower() == "true",
    PERMANENT_SESSION_LIFETIME=60 * 60 * 8,
)
db = SQLAlchemy(app)


class Task(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    instruction = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(32), nullable=False, default="queued")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    event = db.Column(db.String(120), nullable=False)
    detail = db.Column(db.String(500), nullable=False, default="")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin_authenticated"):
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapper


def audit(event, detail=""):
    db.session.add(AuditLog(event=event, detail=detail[:500]))
    db.session.commit()


@app.context_processor
def inject_globals():
    return {"current_year": datetime.now().year}


@app.route("/")
def index():
    if session.get("admin_authenticated"):
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        expected_user = os.environ.get("ADMIN_USERNAME", "")
        password_hash = os.environ.get("ADMIN_PASSWORD_HASH", "")
        if not expected_user or not password_hash:
            flash("Admin chưa được cấu hình trên Render. Hãy thiết lập biến môi trường.", "error")
        elif username == expected_user and check_password_hash(password_hash, password):
            session.clear()
            session["admin_authenticated"] = True
            session.permanent = True
            audit("admin_login", "Đăng nhập Admin thành công")
            return redirect(url_for("dashboard"))
        else:
            flash("Thông tin đăng nhập không chính xác.", "error")
    return render_template("login.html")


@app.post("/logout")
@admin_required
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@admin_required
def dashboard():
    tasks = Task.query.order_by(Task.created_at.desc()).limit(30).all()
    total = Task.query.count()
    queued = Task.query.filter_by(status="queued").count()
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(10).all()
    return render_template("dashboard.html", tasks=tasks, total=total, queued=queued, logs=logs)


@app.route("/tasks/new", methods=["GET", "POST"])
@admin_required
def new_task():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        instruction = request.form.get("instruction", "").strip()
        if not title or not instruction:
            flash("Vui lòng nhập tên và nội dung nhiệm vụ.", "error")
        elif len(title) > 160 or len(instruction) > 10000:
            flash("Tên tối đa 160 ký tự; nội dung tối đa 10.000 ký tự.", "error")
        else:
            task = Task(title=title, instruction=instruction, status="queued")
            db.session.add(task)
            db.session.commit()
            audit("task_created", f"Đã tạo nhiệm vụ #{task.id}: {title}")
            flash(f"Đã lưu nhiệm vụ #{task.id}. Worker AI sẽ được bổ sung ở Phase 02–03.", "success")
            return redirect(url_for("dashboard"))
    return render_template("new_task.html")


@app.route("/tasks/<int:task_id>")
@admin_required
def task_detail(task_id):
    task = db.get_or_404(Task, task_id)
    return render_template("task_detail.html", task=task)


@app.get("/health")
def health():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify(status="ok", database="connected", service="mathai-devcore-phase01"), 200
    except Exception:
        return jsonify(status="degraded", database="unavailable"), 503


@app.get("/api/status")
@admin_required
def api_status():
    return jsonify(
        service="MATHAI DEVCORE",
        phase="01",
        tasks_total=Task.query.count(),
        tasks_queued=Task.query.filter_by(status="queued").count(),
        ai_integrations="planned",
        deployment_approval="manual",
    )


with app.app_context():
    db.create_all()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
