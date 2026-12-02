"""
auth.py
-------
Registration, login and password hashing.

Passwords are never stored as plain text. We store a random salt plus a
PBKDF2-SHA256 hash of the password (both from Python's standard library).
"""

import hashlib
import hmac
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime

from database import get_connection

# ---- Demo accounts created automatically on first run ----
ADMIN_EMAIL = "admin@foodwaste.com"
ADMIN_PASSWORD = "Admin@123"
DEMO_DONOR_EMAIL = "donor@demo.com"
DEMO_DONOR_PASSWORD = "Donor@123"
DEMO_RECEIVER_EMAIL = "receiver@demo.com"
DEMO_RECEIVER_PASSWORD = "Receiver@123"

HASH_ITERATIONS = 100_000
EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_PATTERN = re.compile(r"^\d{10}$")


def hash_password(password):
    """Return 'salt$hash' (both in hex) for the given password."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, HASH_ITERATIONS)
    return salt.hex() + "$" + digest.hex()


def verify_password(password, stored_hash):
    """Check a plain password against a stored 'salt$hash' value."""
    try:
        salt_hex, digest_hex = stored_hash.split("$")
        salt = bytes.fromhex(salt_hex)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, HASH_ITERATIONS)
    return hmac.compare_digest(digest.hex(), digest_hex)


def _now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _insert_user(conn, name, email, password, role, phone):
    conn.execute(
        "INSERT INTO users (name, email, password_hash, role, phone, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (name, email, hash_password(password), role, phone, _now_text()),
    )


def register_user(name, email, password, confirm_password, role, phone):
    """
    Validate the input and create a new donor or receiver account.
    Returns (True/False, message).
    """
    name = (name or "").strip()
    email = (email or "").strip().lower()
    phone = (phone or "").strip()
    password = password or ""

    if len(name) < 2 or len(name) > 60:
        return False, "Name must be between 2 and 60 characters."
    if not EMAIL_PATTERN.match(email):
        return False, "Please enter a valid email address."
    if not PHONE_PATTERN.match(phone):
        return False, "Phone number must contain exactly 10 digits."
    if role not in ("donor", "receiver"):
        return False, "Please choose a valid role (Donor or Receiver)."
    if len(password) < 6:
        return False, "Password must be at least 6 characters long."
    if password != confirm_password:
        return False, "Password and confirm password do not match."

    try:
        with closing(get_connection()) as conn, conn:
            _insert_user(conn, name, email, password, role, phone)
        return True, "Registration successful! Please go to the Login page."
    except sqlite3.IntegrityError:
        return False, "An account with this email already exists."
    except sqlite3.Error as error:
        return False, "Database error: " + str(error)


def login_user(email, password):
    """
    Check the email and password.
    Returns (user_dict, message). user_dict is None when login fails.
    """
    email = (email or "").strip().lower()
    if not email or not password:
        return None, "Please enter both email and password."

    try:
        with closing(get_connection()) as conn:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    except sqlite3.Error as error:
        return None, "Database error: " + str(error)

    if row is None or not verify_password(password, row["password_hash"]):
        return None, "Invalid email or password."

    # Never keep the password hash in the session.
    user = {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "role": row["role"],
        "phone": row["phone"],
    }
    return user, "Welcome back, " + row["name"] + "!"


def ensure_default_users():
    """Create the default admin account and two demo accounts if missing."""
    defaults = [
        ("Administrator", ADMIN_EMAIL, ADMIN_PASSWORD, "admin", "9000000000"),
        ("Demo Donor (Green Bites Restaurant)", DEMO_DONOR_EMAIL, DEMO_DONOR_PASSWORD, "donor", "9000000001"),
        ("Demo Receiver (Helping Hands NGO)", DEMO_RECEIVER_EMAIL, DEMO_RECEIVER_PASSWORD, "receiver", "9000000002"),
    ]
    try:
        with closing(get_connection()) as conn, conn:
            for name, email, password, role, phone in defaults:
                exists = conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone()
                if exists is None:
                    _insert_user(conn, name, email, password, role, phone)
    except sqlite3.Error as error:
        raise RuntimeError("Could not create default accounts: " + str(error))
