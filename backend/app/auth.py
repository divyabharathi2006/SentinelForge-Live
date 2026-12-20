import os
import secrets
import time
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from . import store

hasher = PasswordHasher()
SESSION_IDLE_TIMEOUT_SECONDS = 15 * 60
login_attempts = {}


def bootstrap_admin():
    password = os.getenv("ADMIN_INITIAL_PASSWORD", "")
    if not password:
        return {"configured": False, "message": "Set ADMIN_INITIAL_PASSWORD to bootstrap the administrator account."}

    existing = store.get_user_by_username("admindivya")
    if existing:
        return {"configured": True, "must_change_password": bool(existing["must_change_password"])}

    store.create_user(
        username="admindivya",
        password_hash=hasher.hash(password),
        role="Super Administrator",
        must_change_password=True,
    )
    store.audit("system", "bootstrap_admin", "Administrator account initialized")
    return {"configured": True, "must_change_password": True}


def login(username, password, ip="unknown"):
    key = f"{ip}:{username.lower()}"
    now = time.time()
    attempts = [t for t in login_attempts.get(key, []) if now - t < 15 * 60]
    if len(attempts) >= 5:
        store.audit(username, "login_denied", "Login attempts temporarily rate limited")
        raise PermissionError("Too many login attempts. Try again later.")

    user = store.get_user_by_username(username)
    if not user or not user["active"]:
        login_attempts[key] = attempts + [now]
        store.audit(username, "login_failed", "Unknown or inactive account")
        raise PermissionError("Invalid username or password")

    try:
        hasher.verify(user["password_hash"], password)
    except VerifyMismatchError:
        login_attempts[key] = attempts + [now]
        store.audit(username, "login_failed", "Invalid password")
        raise PermissionError("Invalid username or password")

    login_attempts.pop(key, None)
    token = secrets.token_urlsafe(48)
    store.create_session(token, user["id"], ip)
    store.audit(username, "login_succeeded", "Secure session created")
    return {"token": token, "user": public_user(user)}


def logout(token):
    if token:
        store.revoke_session(token)


def session_user(token):
    if not token:
        return None
    user = store.get_session_user(token, SESSION_IDLE_TIMEOUT_SECONDS)
    return public_user(user) if user else None


def refresh_session(token):
    if not token or not store.touch_session(token, SESSION_IDLE_TIMEOUT_SECONDS):
        return None
    return session_user(token)


def public_user(user):
    if not user:
        return None
    return {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "active": bool(user["active"]),
        "must_change_password": bool(user["must_change_password"]),
    }


def change_password(token, current_password, new_password):
    if len(new_password) < 12:
        raise ValueError("The new password must contain at least 12 characters")
    user = store.get_session_user(token, SESSION_IDLE_TIMEOUT_SECONDS)
    if not user:
        raise PermissionError("Session expired")
    try:
        hasher.verify(user["password_hash"], current_password)
    except VerifyMismatchError:
        raise PermissionError("Current password is incorrect")
    store.update_password(user["id"], hasher.hash(new_password), False)
    store.revoke_user_sessions(user["id"], token)
    store.audit(user["username"], "password_changed", "Password changed and other sessions revoked")
