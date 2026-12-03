"""Registration, login, logout. Works with HTML forms and with JSON requests."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_user, logout_user
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash

from database.database import db
from models.database_models import User, UserPreferences

bp = Blueprint("auth", __name__)

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,30}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_DUMMY_HASH = "pbkdf2:sha256:600000$dummy$0000000000000000000000000000000000000000000000000000000000000000"


def _payload() -> dict:
    data = request.get_json(silent=True) if request.is_json else request.form
    return data if data is not None else {}


def _safe_next(target: str | None) -> str:
    """Only allow redirects to paths on this site (blocks open-redirect attacks)."""
    if target:
        parsed = urlparse(target)
        if not parsed.scheme and not parsed.netloc and target.startswith("/") and not target.startswith("//") and "\\" not in target:
            return target
    return url_for("user.dashboard")


def validate_registration(username: str, email: str, password: str, confirm: str | None) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not USERNAME_RE.match(username):
        errors["username"] = "Use 3-30 letters, numbers or underscores."
    if not EMAIL_RE.match(email) or len(email) > 120:
        errors["email"] = "Enter a valid email address."
    if len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        errors["password"] = "Use at least 8 characters, including a letter and a number."
    elif len(password) > 128:
        errors["password"] = "Use at most 128 characters."
    if confirm is not None and confirm != password:
        errors["confirm"] = "The passwords do not match."
    return errors


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        if current_user.is_authenticated:
            return redirect(url_for("user.dashboard"))
        return render_template("register.html", errors={}, form={})

    data = _payload()
    username = str(data.get("username", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    errors = validate_registration(username, email, password, data.get("confirm"))
    if not errors:
        if db.session.query(User.id).filter(func.lower(User.username) == username.lower()).first():
            errors["username"] = "That username is taken."
        if db.session.query(User.id).filter(User.email == email).first():
            errors["email"] = "An account with that email already exists."

    def failure():
        if request.is_json:
            return jsonify({"error": "Please fix the highlighted fields.", "fields": errors}), 400
        return render_template("register.html", errors=errors, form={"username": username, "email": email}), 400

    if errors:
        return failure()

    user = User(username=username, email=email)
    user.set_password(password)
    user.preferences = UserPreferences(favorite_genres=[])
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:  # two people registering the same name at the same moment
        db.session.rollback()
        errors["username"] = "That username or email is already registered."
        return failure()

    login_user(user)
    if request.is_json:
        return jsonify({"user": {"id": user.id, "username": user.username}}), 201
    flash("Welcome to CineMatch! Pick a few favourite genres to get started.", "success")
    return redirect(url_for("user.dashboard"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if current_user.is_authenticated:
            return redirect(_safe_next(request.args.get("next")))
        return render_template("login.html", error=None, next=request.args.get("next", ""))

    data = _payload()
    identifier = str(data.get("identifier", data.get("username", ""))).strip()
    password = str(data.get("password", ""))
    user = db.session.query(User).filter(
        (func.lower(User.username) == identifier.lower()) | (User.email == identifier.lower())
    ).first()
    # always run one hash check so timing does not reveal whether the account exists
    if user:
        valid = user.check_password(password)
    else:
        check_password_hash(_DUMMY_HASH, password)
        valid = False
    if not valid:
        message = "Incorrect username/email or password."
        if request.is_json:
            return jsonify({"error": message}), 401
        return render_template("login.html", error=message, next=data.get("next", "")), 401

    login_user(user, remember=str(data.get("remember", "")).lower() in ("1", "true", "on", "yes"))
    if request.is_json:
        return jsonify({"user": {"id": user.id, "username": user.username}})
    return redirect(_safe_next(data.get("next")))


@bp.route("/logout", methods=["POST"])
def logout():
    logout_user()
    if request.is_json:
        return jsonify({"ok": True})
    flash("You have been signed out.", "info")
    return redirect(url_for("movies_pages.index"))
