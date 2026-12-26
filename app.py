import io
import logging
import os
import re
import secrets
import uuid
from datetime import timedelta
from functools import wraps
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv
from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.exceptions import RequestEntityTooLarge

from services.supabase_api import SupabaseAPI, SupabaseError


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
logger = logging.getLogger("memory_palace")

RELATIONSHIPS = {"Family", "Friend", "Mentor", "Partner", "Teacher", "Other"}
EMOTIONS = {"Grounded", "Hopeful", "Comforted", "Inspired", "Grateful", "Nostalgic", "Loved", "Other"}
IMAGE_MIMES = {"image/jpeg", "image/png", "image/webp"}
PAGE_SIZE = 12
MAX_IMAGE_BYTES = 1_500_000
MAX_MEMORY_LENGTH = 5000


def create_app(test_config=None, api=None):
    vercel_runtime = bool(os.environ.get("VERCEL"))
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=None if vercel_runtime else str(BASE_DIR / "public" / "static"),
        static_url_path="/static",
    )
    hosted = bool(os.environ.get("WEBSITE_SITE_NAME") or os.environ.get("VERCEL"))
    secret_key = os.environ.get("SECRET_KEY")
    if hosted and not secret_key and not (test_config and test_config.get("TESTING")):
        raise RuntimeError("Set SECRET_KEY in the hosting platform environment before starting the app.")
    app.config.update(
        SECRET_KEY=secret_key or "local-only-change-this-secret",
        MAX_CONTENT_LENGTH=4 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "true" if hosted else "false").lower() == "true",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        AUTH_ACCESS_COOKIE="mp_access",
        AUTH_REFRESH_COOKIE="mp_refresh",
        AUTH_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "true" if hosted else "false").lower() == "true",
        SUPABASE_URL=os.environ.get("SUPABASE_URL", "").rstrip("/"),
        SUPABASE_PUBLISHABLE_KEY=os.environ.get("SUPABASE_PUBLISHABLE_KEY", ""),
        PUBLIC_BASE_URL=os.environ.get("PUBLIC_BASE_URL", "http://127.0.0.1:5000").rstrip("/"),
        SIGNED_IMAGE_TTL=300,
        RECOVERY_COOKIE="mp_recovery",
    )
    if test_config:
        app.config.update(test_config)
    app.extensions["supabase_api"] = api or SupabaseAPI(
        app.config["SUPABASE_URL"], app.config["SUPABASE_PUBLISHABLE_KEY"]
    )

    @app.before_request
    def load_signed_in_user():
        g.user = None
        g.auth_cookies = None
        g.clear_auth_cookies = False
        g.auth_service_error = False
        if request.endpoint == "static" or request.path in {"/healthz", "/favicon.ico"}:
            return None
        access = request.cookies.get(app.config["AUTH_ACCESS_COOKIE"])
        refresh = request.cookies.get(app.config["AUTH_REFRESH_COOKIE"])
        if not access and not refresh:
            return None
        client = app.extensions["supabase_api"]
        try:
            if access:
                g.user = client.user(access)
                return None
            tokens = client.refresh(refresh)
            _set_auth_cookies(tokens)
            g.user = tokens.get("user") or client.user(tokens["access_token"])
        except SupabaseError as exc:
            if exc.status == 401 and refresh:
                try:
                    tokens = client.refresh(refresh)
                    _set_auth_cookies(tokens)
                    g.user = tokens.get("user") or client.user(tokens["access_token"])
                except SupabaseError:
                    g.clear_auth_cookies = True
            elif exc.status == 401:
                g.clear_auth_cookies = True
            else:
                logger.warning("Auth service unavailable during session check (status=%s).", exc.status)
                g.auth_service_error = True
        return None

    @app.before_request
    def verify_csrf_for_mutations():
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            expected = session.get("_csrf_token", "")
            supplied = request.form.get("csrf_token", "") or request.headers.get("X-CSRF-Token", "")
            if not expected or not supplied or not secrets.compare_digest(expected, supplied):
                abort(400, description="This form expired. Reload the page and try again.")

    @app.after_request
    def set_security_headers_and_cookies(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        supabase_origin = app.config["SUPABASE_URL"]
        image_hosts = f" 'self' data: {supabase_origin}" if supabase_origin else " 'self' data:"
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src" + image_hosts + "; "
            "style-src 'self' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; "
            "form-action 'self'; frame-ancestors 'none'; base-uri 'self'; object-src 'none'",
        )
        tokens = getattr(g, "auth_cookies", None)
        if tokens:
            access_ttl = max(int(tokens.get("expires_in", 3600)), 60)
            cookie_args = {
                "httponly": True,
                "secure": app.config["AUTH_COOKIE_SECURE"],
                "samesite": "Lax",
                "path": "/",
            }
            response.set_cookie(app.config["AUTH_ACCESS_COOKIE"], tokens["access_token"], max_age=access_ttl, **cookie_args)
            response.set_cookie(app.config["AUTH_REFRESH_COOKIE"], tokens["refresh_token"], max_age=60 * 60 * 24 * 365, **cookie_args)
        if getattr(g, "clear_auth_cookies", False):
            response.delete_cookie(app.config["AUTH_ACCESS_COOKIE"], path="/", secure=app.config["AUTH_COOKIE_SECURE"], httponly=True, samesite="Lax")
            response.delete_cookie(app.config["AUTH_REFRESH_COOKIE"], path="/", secure=app.config["AUTH_COOKIE_SECURE"], httponly=True, samesite="Lax")
        recovery_token = getattr(g, "recovery_cookie", None)
        if recovery_token:
            response.set_cookie(
                app.config["RECOVERY_COOKIE"], recovery_token, max_age=900,
                httponly=True, secure=app.config["AUTH_COOKIE_SECURE"], samesite="Lax", path="/",
            )
        if getattr(g, "clear_recovery_cookie", False):
            response.delete_cookie(app.config["RECOVERY_COOKIE"], path="/", secure=app.config["AUTH_COOKIE_SECURE"], httponly=True, samesite="Lax")
        return response

    @app.context_processor
    def template_helpers():
        return {
            "csrf_token": csrf_token,
            "static_url": lambda filename: "/static/" + quote(filename, safe="/"),
            "signed_in": bool(getattr(g, "user", None)),
            "current_email": (g.user or {}).get("email", ""),
        }

    @app.route("/healthz")
    def healthz():
        return {"status": "ok", "version": os.environ.get("APP_VERSION", "dev")}, 200

    @app.route("/")
    def home():
        return redirect(url_for("dashboard" if g.user else "login"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            if not _valid_email(email) or not password:
                flash("Enter your email address and password.", "error")
            else:
                try:
                    tokens = app.extensions["supabase_api"].sign_in(email, password)
                    if not _valid_token_response(tokens):
                        flash("Your account needs email confirmation. Check your inbox, then sign in.", "info")
                    else:
                        _set_auth_cookies(tokens)
                        session.clear()
                        session.permanent = True
                        flash("Welcome back to your archive.", "success")
                        return redirect(url_for("dashboard"))
                except SupabaseError as exc:
                    if exc.status in {400, 401}:
                        flash("Email or password was not recognized.", "error")
                    else:
                        _service_error(exc)
        return render_template("login.html")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if g.user:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            if not _valid_email(email):
                flash("Enter a valid email address.", "error")
            elif len(password) < 12 or len(password) > 128:
                flash("Use a password between 12 and 128 characters.", "error")
            else:
                try:
                    tokens = app.extensions["supabase_api"].sign_up(email, password)
                    if _valid_token_response(tokens):
                        _set_auth_cookies(tokens)
                        session.clear()
                        session.permanent = True
                        return redirect(url_for("dashboard"))
                    flash("Check your email to confirm your account, then sign in.", "info")
                    return redirect(url_for("login"))
                except SupabaseError as exc:
                    if exc.status == 422:
                        flash("An account may already exist for this email. Try signing in.", "info")
                    else:
                        _service_error(exc)
        return render_template("register.html")

    @app.route("/forgot-password", methods=["GET", "POST"])
    def forgot_password():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            if not _valid_email(email):
                flash("Enter a valid email address.", "error")
            else:
                redirect_to = app.config["PUBLIC_BASE_URL"] + url_for("auth_recovery_callback")
                try:
                    app.extensions["supabase_api"].request_password_reset(email, redirect_to)
                    flash("If an account exists for that address, a password reset link has been sent.", "info")
                    return redirect(url_for("login"))
                except SupabaseError as exc:
                    _service_error(exc)
        return render_template("forgot_password.html")

    @app.route("/auth/recovery")
    def auth_recovery_callback():
        if request.args.get("type") not in {None, "recovery"}:
            flash("That recovery link is not valid.", "error")
            return redirect(url_for("forgot_password"))
        token_hash = request.args.get("token_hash", "")
        if not token_hash:
            flash("The recovery link is incomplete or expired. Request a new one.", "error")
            return redirect(url_for("forgot_password"))
        try:
            tokens = app.extensions["supabase_api"].verify_recovery_link(token_hash)
            if not tokens.get("access_token"):
                raise SupabaseError("Recovery link did not create a session.")
            g.recovery_cookie = tokens["access_token"]
            return redirect(url_for("reset_password"))
        except SupabaseError:
            flash("That recovery link has expired. Request a new one.", "error")
            return redirect(url_for("forgot_password"))

    @app.route("/reset-password", methods=["GET", "POST"])
    def reset_password():
        recovery_token = request.cookies.get(app.config["RECOVERY_COOKIE"])
        if not recovery_token:
            flash("Open the password reset link from your email to continue.", "error")
            return redirect(url_for("forgot_password"))
        if request.method == "POST":
            password = request.form.get("password", "")
            confirmation = request.form.get("password_confirmation", "")
            if len(password) < 12 or len(password) > 128:
                flash("Use a password between 12 and 128 characters.", "error")
            elif password != confirmation:
                flash("The passwords do not match.", "error")
            else:
                try:
                    app.extensions["supabase_api"].update_password(recovery_token, password)
                    g.clear_recovery_cookie = True
                    flash("Password changed. Sign in with your new password.", "success")
                    return redirect(url_for("login"))
                except SupabaseError as exc:
                    _service_error(exc)
        return render_template("reset_password.html")

    @app.route("/logout", methods=["POST"])
    def logout():
        access = request.cookies.get(app.config["AUTH_ACCESS_COOKIE"])
        if access:
            try:
                app.extensions["supabase_api"].sign_out(access)
            except SupabaseError:
                logger.info("Remote sign-out was unavailable; clearing local auth cookies.")
        session.clear()
        g.clear_auth_cookies = True
        flash("You have signed out.", "success")
        return redirect(url_for("login"))

    @app.route("/dashboard")
    @login_required
    def dashboard():
        cards, page, has_next = _cards_page()
        if not cards and page == 1 and not g.cards_load_failed:
            cards = _sample_cards()
        _attach_signed_images(cards)
        return render_template("dashboard.html", cards=cards, active="home", page=page, has_next=has_next)

    @app.route("/cards/new", methods=["GET", "POST"])
    @login_required
    def create_card():
        if request.method == "POST":
            values, errors = _validate_card_form(request.form)
            if errors:
                for message in errors:
                    flash(message, "error")
                return render_template("create_card.html", active="create", form=request.form), 400
            card_id = str(uuid.uuid4())
            uploaded = []
            try:
                values["portrait_path"] = _upload_form_image("portrait", card_id, uploaded)
                values["artwork_path"] = _upload_form_image("artwork", card_id, uploaded)
                values.update({"id": card_id, "user_id": g.user["id"]})
                saved = app.extensions["supabase_api"].create_card(_access_token(), values)
            except SupabaseError as exc:
                _cleanup_images(uploaded)
                _service_error(exc)
                return render_template("create_card.html", active="create", form=request.form), 503
            except ValueError as exc:
                _cleanup_images(uploaded)
                flash(str(exc), "error")
                return render_template("create_card.html", active="create", form=request.form), 400
            flash("Your memory has found a place in the palace.", "success")
            return redirect(url_for("card_detail", card_id=saved["id"]))
        return render_template("create_card.html", active="create", form={})

    @app.route("/cards/<uuid:card_id>")
    @login_required
    def card_detail(card_id):
        try:
            card = app.extensions["supabase_api"].get_card(_access_token(), g.user["id"], str(card_id))
        except SupabaseError as exc:
            _service_error(exc)
            return redirect(url_for("dashboard"))
        if not card:
            abort(404)
        _attach_signed_images([card])
        side = request.args.get("side", "front")
        if side not in {"front", "back"}:
            side = "front"
        return render_template("card_detail.html", card=card, side=side, active="vault", editing=False)

    @app.route("/cards/<uuid:card_id>/edit", methods=["GET", "POST"])
    @login_required
    def edit_card(card_id):
        client = app.extensions["supabase_api"]
        try:
            card = client.get_card(_access_token(), g.user["id"], str(card_id))
        except SupabaseError as exc:
            _service_error(exc)
            return redirect(url_for("dashboard"))
        if not card:
            abort(404)
        if request.method == "POST":
            values, errors = _validate_card_form(request.form)
            if errors:
                for message in errors:
                    flash(message, "error")
                return render_template("create_card.html", active="create", form=request.form, card=card), 400
            old_paths = []
            uploaded = []
            try:
                for field, column in (("portrait", "portrait_path"), ("artwork", "artwork_path")):
                    if request.form.get(f"remove_{field}") == "yes":
                        if card.get(column):
                            old_paths.append(card[column])
                        values[column] = None
                    else:
                        new_path = _upload_form_image(field, str(card_id), uploaded)
                        if new_path:
                            if card.get(column):
                                old_paths.append(card[column])
                            values[column] = new_path
                saved = client.update_card(_access_token(), g.user["id"], str(card_id), values)
            except (SupabaseError, ValueError) as exc:
                _cleanup_images(uploaded)
                if isinstance(exc, SupabaseError):
                    _service_error(exc)
                else:
                    flash(str(exc), "error")
                return render_template("create_card.html", active="create", form=request.form, card=card), 400
            if not saved:
                _cleanup_images(uploaded)
                abort(404)
            _cleanup_images(old_paths)
            flash("Your memory card has been updated.", "success")
            return redirect(url_for("card_detail", card_id=card_id))
        return render_template("create_card.html", active="create", form=card, card=card)

    @app.route("/cards/<uuid:card_id>/delete", methods=["POST"])
    @login_required
    def delete_card(card_id):
        client = app.extensions["supabase_api"]
        try:
            card = client.get_card(_access_token(), g.user["id"], str(card_id))
            if not card:
                abort(404)
            client.delete_card(_access_token(), g.user["id"], str(card_id))
            _cleanup_images([card.get("portrait_path"), card.get("artwork_path")])
        except SupabaseError as exc:
            _service_error(exc)
            return redirect(url_for("dashboard"))
        flash("Memory card removed from your palace.", "success")
        return redirect(url_for("dashboard"))

    @app.route("/timeline")
    @login_required
    def timeline():
        cards, page, has_next = _cards_page()
        _attach_signed_images(cards, use_artwork=True)
        return render_template("timeline.html", cards=cards, active="timeline", page=page, has_next=has_next)

    @app.route("/vault")
    @login_required
    def vault():
        cards, page, has_next = _cards_page()
        if not cards and page == 1 and not g.cards_load_failed:
            cards = _sample_cards()
        _attach_signed_images(cards, use_artwork=True)
        return render_template("vault.html", cards=cards, active="vault", page=page, has_next=has_next)

    @app.route("/search")
    @login_required
    def search():
        query = request.args.get("q", "").strip()[:100]
        page = _page_number()
        try:
            cards = app.extensions["supabase_api"].search_cards(
                _access_token(), g.user["id"], query, limit=PAGE_SIZE + 1,
                offset=(page - 1) * PAGE_SIZE,
            ) if query else []
        except SupabaseError as exc:
            _service_error(exc)
            cards = []
        has_next = len(cards) > PAGE_SIZE
        cards = cards[:PAGE_SIZE]
        _attach_signed_images(cards)
        return render_template("search.html", cards=cards, query=query, active="search", page=page, has_next=has_next)

    @app.errorhandler(400)
    def bad_request(error):
        return render_template("error.html", code=400, message=getattr(error, "description", "The request could not be processed.")), 400

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("not_found.html"), 404

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(_error):
        return render_template("error.html", code=413, message="That upload is too large. Choose smaller images and try again."), 413

    @app.errorhandler(503)
    def unavailable(_error):
        return render_template("error.html", code=503, message="The memory service is temporarily unavailable. Please try again."), 503

    return app


def csrf_token():
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_urlsafe(32)
    return session["_csrf_token"]


def _set_auth_cookies(tokens):
    if not _valid_token_response(tokens):
        raise SupabaseError("Authentication did not return a complete session.")
    g.auth_cookies = tokens


def _valid_token_response(tokens):
    return bool(tokens and tokens.get("access_token") and tokens.get("refresh_token") and tokens.get("user", {}).get("id"))


def _access_token():
    token = request.cookies.get(current_app_config().get("AUTH_ACCESS_COOKIE", "mp_access"))
    if not token:
        abort(401)
    return token


def current_app_config():
    from flask import current_app
    return current_app.config


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.get("auth_service_error"):
            abort(503)
        if not g.get("user"):
            return redirect(url_for("login", next=request.full_path if request.query_string else request.path))
        return view(*args, **kwargs)
    return wrapped


def _valid_email(value):
    return bool(value and len(value) <= 254 and re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value))


def _service_error(exc):
    detail = str(exc).replace("\\n", " ")[:220]
    logger.warning("Supabase operation failed (status=%s): %s", exc.status, detail)
    flash("The memory service could not complete that request. Please try again.", "error")


def _validate_card_form(form):
    fields = {
        "person_name": ("Person's name", 100),
        "relationship": ("Relationship", 30),
        "symbolic_title": ("Symbolic title", 120),
        "emotion": ("Emotional resonance", 30),
        "memory": ("Memory", MAX_MEMORY_LENGTH),
    }
    values = {key: form.get(key, "").strip() for key in fields}
    errors = []
    for key, (label, max_len) in fields.items():
        if not values[key]:
            errors.append(f"{label} is required.")
        elif len(values[key]) > max_len:
            errors.append(f"{label} must be {max_len} characters or fewer.")
    if values["relationship"] and values["relationship"] not in RELATIONSHIPS:
        errors.append("Choose a valid relationship.")
    if values["emotion"] and values["emotion"] not in EMOTIONS:
        errors.append("Choose a valid emotional resonance.")
    return values, errors


def _sanitize_image(file_storage, card_id, slot):
    if not file_storage or not file_storage.filename:
        return None
    if file_storage.mimetype not in IMAGE_MIMES:
        raise ValueError("Use a JPEG, PNG, or WEBP image.")
    raw = file_storage.stream.read(MAX_IMAGE_BYTES + 1)
    if len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("Each image must be 1.5 MB or smaller.")
    try:
        source = Image.open(io.BytesIO(raw))
        if source.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError("Use a JPEG, PNG, or WEBP image.")
        if source.width * source.height > 18_000_000:
            raise ValueError("Choose an image with fewer pixels.")
        source.verify()
        source = Image.open(io.BytesIO(raw))
        source = ImageOps.exif_transpose(source).convert("RGB")
        source.thumbnail((2000, 2000), Image.Resampling.LANCZOS)
        output = io.BytesIO()
        source.save(output, format="WEBP", quality=84, method=5)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("That image could not be opened. Choose another file.") from exc
    path = f"{g.user['id']}/{card_id}/{slot}-{uuid.uuid4().hex}.webp"
    return path, output.getvalue()


def _upload_form_image(field, card_id, uploaded):
    sanitized = _sanitize_image(request.files.get(field), card_id, field)
    if not sanitized:
        return None
    path, payload = sanitized
    app = _get_current_app()
    app.extensions["supabase_api"].upload_image(_access_token(), path, payload, "image/webp")
    uploaded.append(path)
    return path


def _cleanup_images(paths):
    client = _get_current_app().extensions["supabase_api"]
    token = request.cookies.get(current_app_config().get("AUTH_ACCESS_COOKIE", "mp_access"))
    if not token:
        return
    for path in filter(None, paths):
        try:
            client.delete_image(token, path)
        except SupabaseError:
            logger.warning("Could not remove orphaned private image; card operation already completed.")


def _get_current_app():
    from flask import current_app
    return current_app


def _page_number():
    try:
        return max(1, min(int(request.args.get("page", "1")), 10000))
    except (TypeError, ValueError):
        return 1


def _cards_page():
    page = _page_number()
    g.cards_load_failed = False
    try:
        rows = _get_current_app().extensions["supabase_api"].list_cards(
            _access_token(), g.user["id"], limit=PAGE_SIZE + 1, offset=(page - 1) * PAGE_SIZE
        ) or []
    except SupabaseError as exc:
        g.cards_load_failed = True
        _service_error(exc)
        rows = []
    return rows[:PAGE_SIZE], page, len(rows) > PAGE_SIZE


def _sample_cards():
    """Read-only examples backed by bundled assets; never persisted to Supabase."""
    return [
        {
            "sample": True, "demo_image": "images/quiet-anchor.jpeg",
            "person_name": "Eleanor Vance", "relationship": "Mentor",
            "symbolic_title": "The Quiet Anchor", "emotion": "Grounded",
            "memory": "A reminder to find the next small step.",
        },
        {
            "sample": True, "demo_image": "images/galaxy-stars.png",
            "person_name": "A remembered moment", "relationship": "Friend",
            "symbolic_title": "A Place Among the Stars", "emotion": "Hopeful",
            "memory": "The moments we choose to keep stay close.",
        },
    ]


def _attach_signed_images(cards, use_artwork=False):
    if not cards:
        return
    paths = []
    for card in cards:
        card["portrait_url"] = None
        card["artwork_url"] = None
        for column in ("portrait_path", "artwork_path"):
            if card.get(column):
                paths.append(card[column])
    if not paths:
        return
    client = _get_current_app().extensions["supabase_api"]
    try:
        urls = client.signed_image_urls(_access_token(), list(dict.fromkeys(paths)), expires_in=300)
    except SupabaseError:
        logger.warning("Private images could not be signed for this response.")
        urls = {}
    for card in cards:
        card["portrait_url"] = urls.get(card.get("portrait_path"))
        card["artwork_url"] = urls.get(card.get("artwork_path"))
        card["display_image_url"] = (card.get("artwork_url") or card.get("portrait_url")) if use_artwork else (card.get("portrait_url") or card.get("artwork_url"))


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
