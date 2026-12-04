"""Authentication blueprint: login, signup, logout."""

import hmac
from datetime import datetime
from functools import wraps

from flask import (
    Blueprint, render_template, request, redirect, url_for, session, flash,
)
from werkzeug.security import generate_password_hash, check_password_hash

from app.database import get_connection

auth_bp = Blueprint("auth", __name__)

# pbkdf2 works on every Python build (scrypt needs OpenSSL 1.1+).
HASH_METHOD = "pbkdf2:sha256"
VEHICLES = {"GreenPath Car", "GreenPath Bike", "GreenPath Van", "GreenPath Truck"}


def hash_password(password):
    return generate_password_hash(password, method=HASH_METHOD)


def verify_password(stored, password):
    """
    Check a password against the stored value.
    Returns (ok, needs_rehash). Accounts created before hashing was added
    still hold the plain password; those match once and are then upgraded.
    """
    if stored.startswith(("pbkdf2:", "scrypt:")):
        return check_password_hash(stored, password), False
    return hmac.compare_digest(stored.encode(), password.encode()), True


def login_required(f):
    @wraps(f)
    def wrap(*args, **kwargs):
        if "user" not in session:
            if request.path.startswith("/api/"):
                return {"error": "Not logged in"}, 401
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return wrap


@auth_bp.route("/")
def home():
    return redirect(url_for("auth.dashboard" if "user" in session else "auth.login"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        action   = request.form.get("action")
        phone    = request.form.get("phone", "").strip()
        password = request.form.get("password", "")

        if action == "signup":
            name    = request.form.get("name", "").strip()
            vehicle = request.form.get("vehicle", "")

            if len(name) < 2 or not phone or vehicle not in VEHICLES or len(password) < 8:
                flash("Please fill all fields correctly. Password min 8 chars.", "error")
                return render_template("login.html")

            conn = get_connection()
            existing = conn.execute(
                "SELECT phone FROM users WHERE phone = ?", (phone,)
            ).fetchone()

            if existing:
                conn.close()
                flash("Phone number already registered. Please log in.", "error")
                return render_template("login.html")

            with conn:
                conn.execute("""
                    INSERT INTO users (phone, name, password, vehicle, created_at)
                    VALUES (?, ?, ?, ?, ?)
                """, (phone, name, hash_password(password), vehicle,
                      datetime.now().strftime("%Y-%m-%dT%H:%M:%S")))
            conn.close()

            session.clear()
            session["user"] = {"name": name, "phone": phone, "vehicle": vehicle}
            flash(f"Welcome {name}! Account created.", "success")
            return redirect(url_for("auth.dashboard"))

        elif action == "login":
            conn = get_connection()
            user = conn.execute(
                "SELECT * FROM users WHERE phone = ?", (phone,)
            ).fetchone()

            ok, needs_rehash = verify_password(user["password"], password) if user else (False, False)
            if ok and needs_rehash:
                with conn:
                    conn.execute("UPDATE users SET password = ? WHERE phone = ?",
                                 (hash_password(password), phone))
            conn.close()

            if ok:
                session.clear()
                session["user"] = {
                    "name":    user["name"],
                    "phone":   user["phone"],
                    "vehicle": user["vehicle"],
                }
                flash(f'Welcome back, {user["name"]}!', "success")
                return redirect(url_for("auth.dashboard"))
            flash("Invalid phone or password.", "error")

    return render_template("login.html")


@auth_bp.route("/dashboard")
@login_required
def dashboard():
    return render_template("index.html")


@auth_bp.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("auth.login"))
