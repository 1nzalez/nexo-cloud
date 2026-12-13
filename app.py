from __future__ import annotations

import csv
import io
import os
import re
import secrets
from datetime import datetime, timezone
from functools import wraps
from urllib.parse import urlparse

from flask import Flask, jsonify, redirect, render_template, request, Response, session, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func, or_
from werkzeug.security import check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def database_url() -> str:
    value = os.getenv("DATABASE_URL", "")
    if not value:
        raise RuntimeError("Falta DATABASE_URL. Configura una base PostgreSQL en el proveedor cloud.")
    if value.startswith("postgres://"):
        value = value.replace("postgres://", "postgresql+psycopg://", 1)
    elif value.startswith("postgresql://"):
        value = value.replace("postgresql://", "postgresql+psycopg://", 1)
    return value


app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
app.config.update(
    SECRET_KEY=os.getenv("SECRET_KEY", ""),
    SQLALCHEMY_DATABASE_URI=database_url(),
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True},
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=os.getenv("APP_ENV", "production") == "production",
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
)
if len(app.config["SECRET_KEY"]) < 32:
    raise RuntimeError("SECRET_KEY debe tener al menos 32 caracteres aleatorios.")

ADMIN_USERNAME = os.getenv("APP_USERNAME", "admin")
ADMIN_PASSWORD_HASH = os.getenv("APP_PASSWORD_HASH", "")
if not ADMIN_PASSWORD_HASH:
    raise RuntimeError("Falta APP_PASSWORD_HASH. Genera el hash siguiendo README.md.")

# No OAuth de Instagram ni automatización de seguimientos. Esta app gestiona una cola
# personal de contactos y registra acciones que una persona realiza manualmente.
db = SQLAlchemy(app)

STATUSES = {
    "new": "Pendiente",
    "opened": "Perfil revisado",
    "followed": "Ya lo sigues",
    "reciprocated": "Te sigue de vuelta",
    "skipped": "Omitido",
}
SOURCES = {
    "own_reel": "Comentario en mi Reel",
    "csv": "Importación CSV",
    "manual": "Añadido manualmente",
    "referral": "Recomendación",
}
USERNAME_RE = re.compile(r"^[A-Za-z0-9._]{1,30}$")


class Lead(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(30), unique=True, nullable=False, index=True)
    source = db.Column(db.String(20), nullable=False, default="manual")
    status = db.Column(db.String(20), nullable=False, default="new", index=True)
    notes = db.Column(db.String(500), nullable=False, default="")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    @property
    def profile_url(self) -> str:
        return f"https://www.instagram.com/{self.username}/"

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "username": self.username,
            "profile_url": self.profile_url,
            "source": self.source,
            "source_label": SOURCES.get(self.source, self.source),
            "status": self.status,
            "status_label": STATUSES.get(self.status, self.status),
            "notes": self.notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


def clean_username(raw: str) -> str | None:
    value = (raw or "").strip()
    if not value:
        return None
    # Accept @handle or a normal Instagram profile URL.
    if "instagram.com" in value.lower():
        parsed = urlparse(value if "://" in value else "https://" + value)
        if parsed.netloc.lower().split(":")[0] not in {"instagram.com", "www.instagram.com"}:
            return None
        parts = [p for p in parsed.path.split("/") if p]
        if not parts or parts[0].lower() in {"p", "reel", "reels", "stories", "explore", "accounts"}:
            return None
        value = parts[0]
    value = value.removeprefix("@").strip()
    if not USERNAME_RE.fullmatch(value):
        return None
    return value.lower()


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("authenticated"):
            if request.path.startswith("/api/"):
                return jsonify({"error": "No autorizado"}), 401
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper


def csrf_protect(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        expected = session.get("csrf_token", "")
        supplied = request.headers.get("X-CSRF-Token", "")
        if not expected or not secrets.compare_digest(expected, supplied):
            return jsonify({"error": "Solicitud no válida. Recarga la aplicación e inténtalo de nuevo."}), 400
        return fn(*args, **kwargs)
    return wrapper


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com data:; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    return response


@app.get("/health")
def health():
    return {"status": "ok"}


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        if secrets.compare_digest(username, ADMIN_USERNAME) and check_password_hash(ADMIN_PASSWORD_HASH, password):
            session.clear()
            session["authenticated"] = True
            session["csrf_token"] = secrets.token_urlsafe(32)
            return redirect(url_for("index"))
        error = "Usuario o contraseña incorrectos."
    return render_template("login.html", error=error)


@app.post("/logout")
@login_required
def logout():
    token = request.form.get("csrf_token", "")
    if not secrets.compare_digest(session.get("csrf_token", ""), token):
        return "Solicitud no válida", 400
    session.clear()
    return redirect(url_for("login"))


@app.get("/")
@login_required
def index():
    if not session.get("csrf_token"):
        session["csrf_token"] = secrets.token_urlsafe(32)
    return render_template("index.html", csrf_token=session["csrf_token"])


@app.get("/api/leads")
@login_required
def list_leads():
    query = Lead.query
    status = request.args.get("status", "all")
    search = request.args.get("q", "").strip()[:80]
    if status in STATUSES:
        query = query.filter(Lead.status == status)
    if search:
        query = query.filter(or_(Lead.username.ilike(f"%{search}%"), Lead.notes.ilike(f"%{search}%")))
    leads = query.order_by(Lead.updated_at.desc(), Lead.id.desc()).limit(500).all()
    return jsonify({"items": [item.as_dict() for item in leads], "total_returned": len(leads)})


@app.get("/api/stats")
@login_required
def stats():
    total = db.session.query(func.count(Lead.id)).scalar() or 0
    counts = {key: db.session.query(func.count(Lead.id)).filter(Lead.status == key).scalar() or 0 for key in STATUSES}
    return jsonify({"total": total, "statuses": counts, "sources": SOURCES, "status_labels": STATUSES})


@app.post("/api/leads")
@login_required
@csrf_protect
def add_lead():
    data = request.get_json(silent=True) or {}
    username = clean_username(data.get("username", ""))
    if not username:
        return jsonify({"error": "Escribe un @usuario o enlace de perfil válido."}), 400
    existing = Lead.query.filter_by(username=username).first()
    if existing:
        return jsonify({"error": f"@{username} ya está en tu lista."}), 409
    source = data.get("source", "manual")
    if source not in SOURCES:
        source = "manual"
    notes = str(data.get("notes", ""))[:500]
    lead = Lead(username=username, source=source, notes=notes)
    db.session.add(lead)
    db.session.commit()
    return jsonify({"item": lead.as_dict()}), 201


@app.patch("/api/leads/<int:lead_id>")
@login_required
@csrf_protect
def update_lead(lead_id: int):
    lead = db.session.get(Lead, lead_id)
    if not lead:
        return jsonify({"error": "Perfil no encontrado."}), 404
    data = request.get_json(silent=True) or {}
    status = data.get("status")
    if status not in STATUSES:
        return jsonify({"error": "Estado no válido."}), 400
    if "notes" in data:
        lead.notes = str(data.get("notes", ""))[:500]
    lead.status = status
    lead.updated_at = utcnow()
    db.session.commit()
    return jsonify({"item": lead.as_dict()})


@app.delete("/api/leads/<int:lead_id>")
@login_required
@csrf_protect
def delete_lead(lead_id: int):
    lead = db.session.get(Lead, lead_id)
    if not lead:
        return jsonify({"error": "Perfil no encontrado."}), 404
    db.session.delete(lead)
    db.session.commit()
    return jsonify({"ok": True})


@app.post("/api/import")
@login_required
@csrf_protect
def import_csv():
    upload = request.files.get("file")
    if not upload or not upload.filename.lower().endswith(".csv"):
        return jsonify({"error": "Selecciona un archivo .csv."}), 400
    try:
        text = upload.stream.read(1_500_001).decode("utf-8-sig")
    except UnicodeDecodeError:
        return jsonify({"error": "El CSV debe estar codificado en UTF-8."}), 400
    if len(text) > 1_500_000:
        return jsonify({"error": "El archivo supera el tamaño permitido."}), 400
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return jsonify({"error": "El CSV está vacío o no tiene encabezados."}), 400
    fields = {name.strip().lower(): name for name in reader.fieldnames if name}
    username_field = next((fields[k] for k in ("username", "usuario", "user", "instagram", "perfil", "url") if k in fields), None)
    if not username_field:
        return jsonify({"error": "El CSV debe tener una columna llamada username, usuario, instagram o perfil."}), 400
    created, duplicates, invalid = 0, 0, 0
    for row in reader:
        username = clean_username(row.get(username_field, ""))
        if not username:
            invalid += 1
            continue
        if Lead.query.filter_by(username=username).first():
            duplicates += 1
            continue
        db.session.add(Lead(username=username, source="csv", notes=""))
        created += 1
        if created >= 500:
            break
    db.session.commit()
    return jsonify({"created": created, "duplicates": duplicates, "invalid": invalid, "message": f"Importación terminada: {created} perfiles añadidos."})


@app.get("/api/export.csv")
@login_required
def export_csv():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["username", "profile_url", "source", "status", "notes", "created_at"])
    for lead in Lead.query.order_by(Lead.created_at.asc()).all():
        writer.writerow([lead.username, lead.profile_url, SOURCES.get(lead.source, lead.source), STATUSES.get(lead.status, lead.status), lead.notes, lead.created_at.isoformat() if lead.created_at else ""])
    return Response("\ufeff" + output.getvalue(), mimetype="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=nexo-contactos.csv"})


with app.app_context():
    db.create_all()


if __name__ == "__main__":
    # Desarrollo únicamente. En la nube, ejecutar con gunicorn según el Dockerfile.
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "8000")), debug=False)
