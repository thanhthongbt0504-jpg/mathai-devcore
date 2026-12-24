import csv
import hashlib
import hmac
import io
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import Flask, Response, render_template, request, redirect, url_for, session, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from werkzeug.security import check_password_hash

from services.ai_pipeline import AIProviderError, create_development_plan, review_development_plan
from services.pr_pipeline import PipelineError, build_draft_pull_request
from services.orchestration import Actor, RunPolicyError, RunState, idempotency_key_hash, next_attempt, safe_event_summary, transition
from sqlalchemy import or_, text

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "")
if not app.config["SECRET_KEY"]:
    raise RuntimeError("SECRET_KEY environment variable is required.")

def resolve_database_url():
    """Require a real database outside explicit local development mode."""
    database_url = os.environ.get("DATABASE_URL", "").strip()
    app_env = os.environ.get("APP_ENV", "production").strip().lower()

    if not database_url:
        if app_env == "development":
            return "sqlite:///devcore_local.db"
        raise RuntimeError(
            "DATABASE_URL is required outside APP_ENV=development; refusing an implicit SQLite fallback."
        )

    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)
    return database_url


CURRENT_PHASE = "11-autonomous-orchestration"
CURRENT_HEALTH_SERVICE = "mathai-devcore-phase11"

database_url = resolve_database_url()

app.config.update(
    SQLALCHEMY_DATABASE_URI=database_url,
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "true").lower() == "true",
    PERMANENT_SESSION_LIFETIME=60 * 60 * 8,
    MAX_CONTENT_LENGTH=1 * 1024 * 1024,
)
db = SQLAlchemy(app)
migrate = Migrate(app, db, compare_type=True)


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    if request.is_secure or app.config["SESSION_COOKIE_SECURE"]:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if session.get("admin_authenticated"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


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


class CodeProposal(db.Model):
    """One draft PR proposal per task."""
    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False, unique=True)
    branch = db.Column(db.String(180), nullable=False, default="")
    pr_url = db.Column(db.String(500), nullable=False, default="")
    pr_number = db.Column(db.Integer, nullable=True)
    status = db.Column(db.String(24), nullable=False, default="created")
    error_message = db.Column(db.String(500), nullable=False, default="")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class WebhookEvent(db.Model):
    """Verified GitHub webhook receipt; raw payloads and secrets are never stored."""
    id = db.Column(db.Integer, primary_key=True)
    delivery_id = db.Column(db.String(120), nullable=False, unique=True, index=True)
    event_name = db.Column(db.String(100), nullable=False)
    action = db.Column(db.String(100), nullable=False, default="")
    payload_sha256 = db.Column(db.String(64), nullable=False)
    received_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class AIReviewRun(db.Model):
    """One bounded AI planning/review attempt per task; no code execution."""
    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False, unique=True)
    status = db.Column(db.String(24), nullable=False, default="running")
    plan_text = db.Column(db.Text, nullable=False, default="")
    review_text = db.Column(db.Text, nullable=False, default="")
    openai_model = db.Column(db.String(100), nullable=False, default="")
    gemini_model = db.Column(db.String(100), nullable=False, default="")
    error_message = db.Column(db.String(300), nullable=False, default="")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class DevelopmentRun(db.Model):
    """Durable orchestration run; idempotency is enforced by a unique digest."""
    id = db.Column(db.String(36), primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False, index=True)
    state = db.Column(db.String(32), nullable=False, default="QUEUED", index=True)
    idempotency_key_hash = db.Column(db.String(64), nullable=False, unique=True)
    attempt_count = db.Column(db.Integer, nullable=False, default=0)
    safe_error_code = db.Column(db.String(64), nullable=False, default="")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    started_at = db.Column(db.DateTime(timezone=True), nullable=True)
    finished_at = db.Column(db.DateTime(timezone=True), nullable=True)
    events = db.relationship("RunEvent", order_by="RunEvent.id", lazy="select")


class RunEvent(db.Model):
    """Append-only event record; never stores prompts, provider payloads, or secrets."""
    id = db.Column(db.Integer, primary_key=True)
    run_id = db.Column(db.String(36), db.ForeignKey("development_run.id"), nullable=False, index=True)
    event_type = db.Column(db.String(32), nullable=False)
    from_state = db.Column(db.String(32), nullable=False, default="")
    to_state = db.Column(db.String(32), nullable=False)
    actor_type = db.Column(db.String(16), nullable=False)
    redacted_summary = db.Column(db.String(180), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)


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
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_urlsafe(32)
    return {"current_year": datetime.now().year, "csrf_token": session["_csrf_token"]}


def valid_csrf():
    supplied = request.form.get("csrf_token", "")
    expected = session.get("_csrf_token", "")
    return bool(expected and supplied and secrets.compare_digest(supplied, expected))


@app.route("/")
def index():
    if session.get("admin_authenticated"):
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if not valid_csrf():
            flash("Phiên biểu mẫu không hợp lệ. Hãy tải lại trang rồi thử lại.", "error")
            return render_template("login.html"), 400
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
            audit("admin_login_failed", "Login attempt rejected")
            flash("Thông tin đăng nhập không chính xác.", "error")
    return render_template("login.html")


@app.post("/logout")
@admin_required
def logout():
    if not valid_csrf():
        return jsonify(error="Invalid request token. Refresh the page and try again."), 400
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@admin_required
def dashboard():
    search_query = request.args.get("q", "").strip()[:100]
    status_filter = request.args.get("status", "").strip().lower()
    allowed_statuses = {"queued", "running", "completed", "failed"}
    if status_filter not in allowed_statuses:
        status_filter = ""

    query = Task.query
    if search_query:
        pattern = f"%{search_query}%"
        query = query.filter(or_(Task.title.ilike(pattern), Task.instruction.ilike(pattern)))
    if status_filter:
        query = query.filter_by(status=status_filter)

    total_filtered = query.count()
    per_page = 20
    try:
        page = max(1, int(request.args.get("page", "1")))
    except (TypeError, ValueError):
        page = 1
    pages = max(1, (total_filtered + per_page - 1) // per_page)
    page = min(page, pages)
    tasks = query.order_by(Task.created_at.desc(), Task.id.desc()).offset((page - 1) * per_page).limit(per_page).all()

    total = Task.query.count()
    queued = Task.query.filter_by(status="queued").count()
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(10).all()
    return render_template(
        "dashboard.html",
        tasks=tasks,
        total=total,
        queued=queued,
        logs=logs,
        search_query=search_query,
        status_filter=status_filter,
        page=page,
        pages=pages,
        total_filtered=total_filtered,
    )


@app.route("/tasks/new", methods=["GET", "POST"])
@admin_required
def new_task():
    if request.method == "POST":
        if not valid_csrf():
            return jsonify(error="Invalid request token. Refresh the page and try again."), 400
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
            flash(f"Đã lưu nhiệm vụ #{task.id}. Nhiệm vụ đã được ghi vào cơ sở dữ liệu.", "success")
            return redirect(url_for("dashboard"))
    return render_template("new_task.html")


@app.route("/tasks/<int:task_id>")
@admin_required
def task_detail(task_id):
    task = db.get_or_404(Task, task_id)
    ai_run = AIReviewRun.query.filter_by(task_id=task.id).first()
    proposal = CodeProposal.query.filter_by(task_id=task.id).first()
    next_statuses = {
        "queued": ["running"],
        "running": ["completed", "failed"],
        "failed": ["queued"],
        "completed": [],
    }.get(task.status, [])
    return render_template(
        "task_detail.html", task=task, ai_run=ai_run, proposal=proposal,
        next_statuses=next_statuses,
    )


@app.post("/tasks/<int:task_id>/status")
@admin_required
def update_task_status(task_id):
    if not valid_csrf():
        return jsonify(error="Invalid request token. Refresh the page and try again."), 400

    task = db.get_or_404(Task, task_id)
    requested_status = request.form.get("status", "").strip().lower()
    transitions = {
        "queued": {"running"},
        "running": {"completed", "failed"},
        "failed": {"queued"},
        "completed": set(),
    }
    if requested_status not in transitions.get(task.status, set()):
        flash("Chuyển trạng thái không hợp lệ. Hãy tải lại nhiệm vụ và thử lại.", "error")
        return redirect(url_for("task_detail", task_id=task.id))

    previous_status = task.status
    task.status = requested_status
    db.session.commit()
    audit(
        "task_status_changed",
        f"Task #{task.id}: {previous_status} -> {requested_status} (Admin action)",
    )
    flash(
        f"Đã đổi trạng thái nhiệm vụ #{task.id}: {previous_status} → {requested_status}. Không có mã nguồn nào được thực thi.",
        "success",
    )
    return redirect(url_for("task_detail", task_id=task.id))


@app.post("/tasks/<int:task_id>/analyze")
@admin_required
def analyze_task(task_id):
    if os.environ.get("AI_ENABLED", "false").lower() != "true":
        flash("AI đang tắt an toàn. Chỉ bật AI_ENABLED=true sau khi Admin xác nhận ngân sách API.", "error")
        return redirect(url_for("task_detail", task_id=task_id))

    if not valid_csrf():
        return jsonify(error="Invalid request token. Refresh the page and try again."), 400

    task = db.get_or_404(Task, task_id)
    existing = AIReviewRun.query.filter_by(task_id=task.id).first()
    if existing:
        flash("Nhiệm vụ này đã có một lượt AI xử lý. Không gọi API lần nữa để tránh phát sinh phí.", "error")
        return redirect(url_for("task_detail", task_id=task.id))

    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    recent_runs = AIReviewRun.query.filter(AIReviewRun.created_at >= cutoff).count()
    try:
        configured_limit = int(os.environ.get("AI_DAILY_TASK_LIMIT", "3"))
    except ValueError:
        configured_limit = 3
    daily_limit = max(1, min(configured_limit, 5))
    if recent_runs >= daily_limit:
        flash(f"Đã đạt giới hạn {daily_limit} nhiệm vụ AI trong 24 giờ.", "error")
        return redirect(url_for("task_detail", task_id=task.id))

    run = AIReviewRun(task_id=task.id, status="running")
    db.session.add(run)
    db.session.commit()
    try:
        plan, openai_model = create_development_plan(task.title, task.instruction)
        run.plan_text = plan
        run.openai_model = openai_model
        db.session.commit()

        review, gemini_model = review_development_plan(task.title, task.instruction, plan)
        run.review_text = review
        run.gemini_model = gemini_model
        run.status = "completed"
        audit("ai_plan_review_completed", f"AI plan/review completed for task #{task.id}")
    except AIProviderError as exc:
        run.status = "failed"
        run.error_message = str(exc)[:300]
        db.session.commit()
        audit("ai_plan_review_failed", f"AI plan/review failed for task #{task.id}")
        flash("AI chưa xử lý được nhiệm vụ. Kiểm tra cấu hình API trên Render; lượt này đã được ghi nhận và không tự chạy lại.", "error")
    except Exception:
        db.session.rollback()
        run = AIReviewRun.query.filter_by(task_id=task.id).first()
        if run:
            run.status = "failed"
            run.error_message = "Unexpected internal error."
            db.session.commit()
        flash("Có lỗi nội bộ. Không tự động thử lại để tránh gọi API ngoài ý muốn.", "error")
    else:
        flash("Đã tạo kế hoạch và đánh giá AI. Chưa có mã nguồn nào bị sửa.", "success")
    return redirect(url_for("task_detail", task_id=task.id))


@app.post("/tasks/<int:task_id>/build-pr")
@admin_required
def build_pr(task_id):
    if os.environ.get("AI_ENABLED", "false").lower() != "true":
        flash("AI đang tắt an toàn. Chưa có API nào được gọi.", "error")
        return redirect(url_for("task_detail", task_id=task_id))
    if not valid_csrf():
        return jsonify(error="Invalid request token. Refresh the page and try again."), 400

    task = db.get_or_404(Task, task_id)
    existing = CodeProposal.query.filter_by(task_id=task.id).first()
    if existing:
        flash("Nhiệm vụ này đã có đề xuất PR. Không tự tạo thêm.", "error")
        return redirect(url_for("task_detail", task_id=task.id))

    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    recent = CodeProposal.query.filter(CodeProposal.created_at >= cutoff).count()
    try:
        configured_limit = int(os.environ.get("AI_DAILY_TASK_LIMIT", "3"))
    except ValueError:
        configured_limit = 3
    daily_limit = max(1, min(configured_limit, 5))
    if recent >= daily_limit:
        flash(f"Đã đạt giới hạn {daily_limit} đề xuất PR trong 24 giờ.", "error")
        return redirect(url_for("task_detail", task_id=task.id))

    proposal = CodeProposal(task_id=task.id, status="running")
    db.session.add(proposal)
    db.session.commit()
    try:
        result = build_draft_pull_request(task.title, task.instruction, task.id)
        proposal.branch = result["branch"]
        proposal.pr_url = result["pr_url"]
        proposal.pr_number = result["pr_number"]
        proposal.status = "draft_pr_created"
        db.session.commit()
        audit("draft_pr_created", f"Draft PR #{proposal.pr_number} created for task #{task.id}")
        flash("Đã tạo Draft Pull Request. Chưa merge và chưa triển khai.", "success")
    except PipelineError as exc:
        proposal.status = "failed"
        proposal.error_message = str(exc)[:500]
        db.session.commit()
        audit("draft_pr_failed", f"Draft PR proposal failed for task #{task.id}")
        flash(f"Chưa tạo được PR: {proposal.error_message}", "error")
    except Exception:
        db.session.rollback()
        proposal = CodeProposal.query.filter_by(task_id=task.id).first()
        if proposal:
            proposal.status = "failed"
            proposal.error_message = "Unexpected internal error. Check Render logs; no automatic retry."
            db.session.commit()
        flash("Lỗi nội bộ. Không tự thử lại để tránh gọi API ngoài ý muốn.", "error")
    return redirect(url_for("task_detail", task_id=task.id))


@app.post("/webhooks/github")
def github_webhook():
    """Verify GitHub HMAC signatures and record metadata only; never execute payload instructions."""
    webhook_secret = os.environ.get("GITHUB_WEBHOOK_SECRET", "")
    if not webhook_secret:
        return jsonify(error="Webhook integration is not configured."), 503

    raw_body = request.get_data(cache=True, as_text=False)
    supplied_signature = request.headers.get("X-Hub-Signature-256", "")
    if not supplied_signature.startswith("sha256="):
        return jsonify(error="Invalid webhook signature."), 403

    expected_signature = "sha256=" + hmac.new(
        webhook_secret.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected_signature, supplied_signature):
        return jsonify(error="Invalid webhook signature."), 403

    delivery_id = request.headers.get("X-GitHub-Delivery", "").strip()
    event_name = request.headers.get("X-GitHub-Event", "").strip()
    payload = request.get_json(silent=True)
    if not delivery_id or len(delivery_id) > 120 or not event_name or len(event_name) > 100 or not isinstance(payload, dict):
        return jsonify(error="Invalid webhook metadata or JSON payload."), 400

    existing = WebhookEvent.query.filter_by(delivery_id=delivery_id).first()
    if existing:
        return jsonify(ok=True, duplicate=True), 202

    event = WebhookEvent(
        delivery_id=delivery_id,
        event_name=event_name,
        action=str(payload.get("action", ""))[:100],
        payload_sha256=hashlib.sha256(raw_body).hexdigest(),
    )
    db.session.add(event)
    db.session.commit()
    audit("github_webhook_received", f"Verified GitHub event {event_name}; delivery {delivery_id}")
    return jsonify(ok=True, duplicate=False, recorded=True), 202


@app.get("/admin/export/tasks.csv")
@admin_required
def export_tasks_csv():
    """Export task records for Admin-controlled backup and portability."""
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["id", "title", "instruction", "status", "created_at"])

    def safe_cell(value):
        text_value = "" if value is None else str(value)
        if text_value.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
            return "'" + text_value
        return text_value

    tasks = Task.query.order_by(Task.id.asc()).all()
    for task in tasks:
        writer.writerow([
            task.id,
            safe_cell(task.title),
            safe_cell(task.instruction),
            safe_cell(task.status),
            task.created_at.isoformat() if task.created_at else "",
        ])

    audit("tasks_exported", f"Admin exported {len(tasks)} task records as CSV")
    response = Response("\ufeff" + output.getvalue(), mimetype="text/csv; charset=utf-8")
    response.headers["Content-Disposition"] = "attachment; filename=mathai-tasks-export.csv"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/version")
def api_version():
    """Expose non-sensitive release metadata for deployment smoke checks."""
    return jsonify(
        service="MATHAI DEVCORE",
        version=os.environ.get("APP_VERSION", "1.0.0-rc.1"),
        release_channel="candidate",
        phase=CURRENT_PHASE,
        approval_mode="manual",
        automatic_code_execution=False,
        automatic_merge=False,
        automatic_deployment=False,
    )


@app.get("/health")
def health():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify(status="ok", database="connected", service=CURRENT_HEALTH_SERVICE), 200
    except Exception:
        return jsonify(status="degraded", database="unavailable"), 503


@app.get("/api/diagnostics")
@admin_required
def api_diagnostics():
    """Return safe configuration readiness without exposing secret values."""
    checks = {
        "secret_key": bool(os.environ.get("SECRET_KEY")),
        "admin_username": bool(os.environ.get("ADMIN_USERNAME")),
        "admin_password_hash": bool(os.environ.get("ADMIN_PASSWORD_HASH")),
        "database_url": bool(os.environ.get("DATABASE_URL")),
        "github_token": bool(os.environ.get("GITHUB_TOKEN")),
        "github_repository": bool(os.environ.get("GITHUB_REPOSITORY")),
        "github_base_branch": bool(os.environ.get("GITHUB_BASE_BRANCH")),
        "openai_api_key": bool(os.environ.get("OPENAI_API_KEY")),
        "gemini_api_key": bool(os.environ.get("GEMINI_API_KEY")),
    }
    try:
        db.session.execute(text("SELECT 1"))
        database_status = "connected"
    except Exception:
        db.session.rollback()
        database_status = "unavailable"
    return jsonify(
        phase=CURRENT_PHASE,
        database=database_status,
        ai_enabled=os.environ.get("AI_ENABLED", "false").lower() == "true",
        configuration=checks,
        configured_count=sum(checks.values()),
        configuration_count=len(checks),
        secrets_exposed=False,
    )


@app.get("/api/status")
@admin_required
def api_status():
    return jsonify(
        service="MATHAI DEVCORE",
        phase=CURRENT_PHASE,
        tasks_total=Task.query.count(),
        tasks_queued=Task.query.filter_by(status="queued").count(),
        ai_integrations="openai_plan_gemini_review",
        deployment_approval="manual",
    )



@app.get("/admin/orchestration")
@admin_required
def orchestration_console():
    tasks = Task.query.order_by(Task.created_at.desc(), Task.id.desc()).limit(50).all()
    runs = DevelopmentRun.query.order_by(DevelopmentRun.created_at.desc()).limit(100).all()
    return render_template(
        "orchestration.html",
        tasks=tasks,
        runs=runs,
        idempotency_keys={task.id: secrets.token_urlsafe(24) for task in tasks},
    )


@app.get("/api/runs")
@admin_required
def list_development_runs():
    runs = DevelopmentRun.query.order_by(DevelopmentRun.created_at.desc()).limit(100).all()
    return jsonify(runs=[{
        "id": run.id, "task_id": run.task_id, "state": run.state,
        "attempt_count": run.attempt_count, "safe_error_code": run.safe_error_code,
        "created_at": run.created_at.isoformat(), "updated_at": run.updated_at.isoformat(),
    } for run in runs])


@app.get("/api/runs/<run_id>")
@admin_required
def get_development_run(run_id):
    run = db.session.get(DevelopmentRun, run_id)
    if run is None:
        return jsonify(error="Run not found."), 404
    events = RunEvent.query.filter_by(run_id=run.id).order_by(RunEvent.id.asc()).all()
    return jsonify(
        run={
            "id": run.id, "task_id": run.task_id, "state": run.state,
            "attempt_count": run.attempt_count, "safe_error_code": run.safe_error_code,
            "created_at": run.created_at.isoformat(), "updated_at": run.updated_at.isoformat(),
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        },
        events=[{
            "event_type": event.event_type, "from_state": event.from_state,
            "to_state": event.to_state, "actor_type": event.actor_type,
            "summary": event.redacted_summary, "created_at": event.created_at.isoformat(),
        } for event in events],
    )


@app.post("/api/tasks/<int:task_id>/runs")
@admin_required
def create_development_run(task_id):
    if not valid_csrf():
        return jsonify(error="Invalid request token."), 400
    task = db.session.get(Task, task_id)
    if task is None:
        return jsonify(error="Task not found."), 404
    raw_key = request.form.get("idempotency_key", "")
    try:
        key_hash = idempotency_key_hash(raw_key)
    except RunPolicyError:
        return jsonify(error="A valid idempotency key is required (1–256 characters)."), 400

    existing = DevelopmentRun.query.filter_by(idempotency_key_hash=key_hash).first()
    if existing:
        return jsonify(run_id=existing.id, state=existing.state, duplicate=True), 200

    run = DevelopmentRun(
        id=str(uuid.uuid4()), task_id=task.id,
        state=RunState.QUEUED.value, idempotency_key_hash=key_hash,
    )
    event = RunEvent(
        run_id=run.id, event_type="STATE_CHANGED", from_state="",
        to_state=RunState.QUEUED.value, actor_type=Actor.ADMIN.value,
        redacted_summary="STATE_CHANGED: NONE -> QUEUED",
    )
    try:
        db.session.add(run)
        db.session.add(event)
        db.session.commit()
    except Exception:
        db.session.rollback()
        # Unique constraint is the concurrency-safe idempotency boundary.
        existing = DevelopmentRun.query.filter_by(idempotency_key_hash=key_hash).first()
        if existing:
            return jsonify(run_id=existing.id, state=existing.state, duplicate=True), 200
        return jsonify(error="Could not create run safely; no retry was attempted."), 409
    return jsonify(run_id=run.id, state=run.state, duplicate=False), 201


@app.post("/api/runs/<run_id>/actions")
@admin_required
def act_on_development_run(run_id):
    if not valid_csrf():
        return jsonify(error="Invalid request token."), 400
    run = db.session.execute(
        db.select(DevelopmentRun).where(DevelopmentRun.id == run_id).with_for_update()
    ).scalar_one_or_none()
    if run is None:
        return jsonify(error="Run not found."), 404
    action = request.form.get("action", "").strip().lower()
    previous = run.state
    now = datetime.now(timezone.utc)

    try:
        if action == "cancel":
            result = transition(run.state, RunState.CANCELLED, Actor.ADMIN)
            run.state = result.current.value
            run.safe_error_code = "CANCELLED_BY_ADMIN"
            run.finished_at = now
            event_type = "CANCEL_REQUESTED"
        elif action == "retry":
            if run.state != RunState.FAILED.value:
                raise RunPolicyError("Only failed runs can be retried.")
            run.attempt_count = next_attempt(run.attempt_count, Actor.ADMIN)
            result = transition(run.state, RunState.QUEUED, Actor.ADMIN)
            run.state = result.current.value
            run.safe_error_code = ""
            run.finished_at = None
            event_type = "RETRY_REQUESTED"
        else:
            raise RunPolicyError("Action is not allowed.")
        run.updated_at = now
        summary = safe_event_summary(event_type, previous, run.state)
        db.session.add(RunEvent(
            run_id=run.id, event_type=event_type, from_state=previous,
            to_state=run.state, actor_type=Actor.ADMIN.value,
            redacted_summary=summary,
        ))
        db.session.commit()
    except RunPolicyError as exc:
        db.session.rollback()
        return jsonify(error=str(exc)), 409
    except Exception:
        db.session.rollback()
        return jsonify(error="Could not update run safely."), 409
    return jsonify(run_id=run.id, state=run.state, attempt_count=run.attempt_count), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
