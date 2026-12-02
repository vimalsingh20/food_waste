"""
food_management.py
------------------
All food donation logic: add, list, claim, complete, delete and admin reports.

Every function checks the acting user's id/role, so one user can never
change another user's records even if the UI is bypassed.
Functions that change data return (True/False, message).
"""

import sqlite3
from contextlib import closing
from datetime import datetime

from database import get_connection

CATEGORIES = [
    "Cooked Meals",
    "Bakery Items",
    "Fruits and Vegetables",
    "Packaged Food",
    "Dairy Products",
    "Beverages",
    "Other",
]

AVAILABLE = "Available"
CLAIMED = "Claimed"
COMPLETED = "Completed"

DATETIME_FORMAT = "%Y-%m-%d %H:%M"


def _now_text():
    return datetime.now().strftime(DATETIME_FORMAT)


def _has_role(conn, user_id, role):
    row = conn.execute("SELECT 1 FROM users WHERE id = ? AND role = ?", (user_id, role)).fetchone()
    return row is not None


def _mark_expired(rows):
    """Add a 'display_status' so expired, unclaimed food is clearly shown."""
    now = _now_text()
    for row in rows:
        if row["status"] == AVAILABLE and row["pickup_deadline"] < now:
            row["display_status"] = "Available (deadline passed)"
        else:
            row["display_status"] = row["status"]
    return rows


# ----------------------------------------------------------------------
# Donor functions
# ----------------------------------------------------------------------
def add_donation(donor_id, title, description, category, quantity, servings, location, deadline):
    """Validate the form data and save a new food donation."""
    title = (title or "").strip()
    description = (description or "").strip()
    quantity = (quantity or "").strip()
    location = (location or "").strip()

    if not title:
        return False, "Food name is required."
    if len(title) > 100:
        return False, "Food name must be 100 characters or less."
    if len(description) > 500:
        return False, "Description must be 500 characters or less."
    if category not in CATEGORIES:
        return False, "Please select a valid food category."
    if not quantity:
        return False, "Food quantity is required (for example: 5 kg or 20 packets)."
    if len(quantity) > 50:
        return False, "Quantity must be 50 characters or less."
    try:
        servings = int(servings)
    except (TypeError, ValueError):
        return False, "Servings must be a whole number."
    if servings < 1 or servings > 10000:
        return False, "Servings must be between 1 and 10000."
    if not location:
        return False, "Pickup location is required."
    if len(location) > 200:
        return False, "Pickup location must be 200 characters or less."
    if not isinstance(deadline, datetime) or deadline <= datetime.now():
        return False, "Pickup deadline must be a future date and time."

    try:
        with closing(get_connection()) as conn, conn:
            if not _has_role(conn, donor_id, "donor"):
                return False, "Only donors can add food donations."
            conn.execute(
                "INSERT INTO food_donations (donor_id, title, description, food_category, quantity, "
                "servings, pickup_location, pickup_deadline, status, claimed_by, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Available', NULL, ?)",
                (donor_id, title, description, category, quantity, servings, location,
                 deadline.strftime(DATETIME_FORMAT), _now_text()),
            )
        return True, "Food donation added successfully! Receivers can now see it."
    except sqlite3.Error as error:
        return False, "Database error: " + str(error)


def get_donor_donations(donor_id):
    """All donations of one donor (newest first), with receiver details if claimed."""
    with closing(get_connection()) as conn:
        rows = conn.execute(
            "SELECT d.*, r.name AS receiver_name, r.phone AS receiver_phone "
            "FROM food_donations d LEFT JOIN users r ON r.id = d.claimed_by "
            "WHERE d.donor_id = ? ORDER BY d.id DESC",
            (donor_id,),
        ).fetchall()
    return _mark_expired([dict(r) for r in rows])


def get_donor_stats(donor_id):
    """Counts of a donor's listings by status, plus total servings."""
    with closing(get_connection()) as conn:
        rows = conn.execute(
            "SELECT status, COUNT(*) AS total, COALESCE(SUM(servings), 0) AS servings "
            "FROM food_donations WHERE donor_id = ? GROUP BY status",
            (donor_id,),
        ).fetchall()
    stats = {"total": 0, AVAILABLE: 0, CLAIMED: 0, COMPLETED: 0, "servings": 0}
    for row in rows:
        stats[row["status"]] = row["total"]
        stats["total"] += row["total"]
        stats["servings"] += row["servings"]
    return stats


def delete_donation(donation_id, donor_id):
    """A donor may delete only their own listing, and only while it is unclaimed."""
    try:
        with closing(get_connection()) as conn, conn:
            cursor = conn.execute(
                "DELETE FROM food_donations WHERE id = ? AND donor_id = ? AND status = 'Available'",
                (donation_id, donor_id),
            )
            if cursor.rowcount == 1:
                return True, "Food listing deleted."
            row = conn.execute(
                "SELECT donor_id, status FROM food_donations WHERE id = ?", (donation_id,)
            ).fetchone()
        if row is None:
            return False, "This listing no longer exists."
        if row["donor_id"] != donor_id:
            return False, "You can only delete your own listings."
        return False, "This listing has already been claimed and cannot be deleted."
    except sqlite3.Error as error:
        return False, "Database error: " + str(error)


# ----------------------------------------------------------------------
# Receiver functions
# ----------------------------------------------------------------------
def get_available_donations(search_text="", category="All"):
    """Unclaimed food whose pickup deadline has not passed (soonest deadline first)."""
    query = (
        "SELECT d.*, u.name AS donor_name, u.phone AS donor_phone "
        "FROM food_donations d JOIN users u ON u.id = d.donor_id "
        "WHERE d.status = 'Available' AND d.pickup_deadline >= ?"
    )
    params = [_now_text()]
    search_text = (search_text or "").strip().lower()
    if search_text:
        query += " AND LOWER(d.title) LIKE ?"
        params.append("%" + search_text + "%")
    if category and category != "All":
        query += " AND d.food_category = ?"
        params.append(category)
    query += " ORDER BY d.pickup_deadline ASC"

    with closing(get_connection()) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def claim_donation(donation_id, receiver_id):
    """
    Claim a donation. The single UPDATE only succeeds while the status is still
    'Available', so two receivers can never claim the same food.
    """
    try:
        with closing(get_connection()) as conn, conn:
            if not _has_role(conn, receiver_id, "receiver"):
                return False, "Only receivers can claim food."
            cursor = conn.execute(
                "UPDATE food_donations SET status = 'Claimed', claimed_by = ? "
                "WHERE id = ? AND status = 'Available' AND pickup_deadline >= ?",
                (receiver_id, donation_id, _now_text()),
            )
            if cursor.rowcount == 1:
                return True, "Food claimed successfully! Please collect it before the deadline."
            row = conn.execute(
                "SELECT status FROM food_donations WHERE id = ?", (donation_id,)
            ).fetchone()
        if row is None:
            return False, "This listing no longer exists."
        if row["status"] != AVAILABLE:
            return False, "Sorry, this food has already been claimed by someone else."
        return False, "The pickup deadline for this food has passed."
    except sqlite3.Error as error:
        return False, "Database error: " + str(error)


def get_receiver_claims(receiver_id):
    """All donations claimed by one receiver (newest first) with donor contact details."""
    with closing(get_connection()) as conn:
        rows = conn.execute(
            "SELECT d.*, u.name AS donor_name, u.phone AS donor_phone "
            "FROM food_donations d JOIN users u ON u.id = d.donor_id "
            "WHERE d.claimed_by = ? ORDER BY d.id DESC",
            (receiver_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def complete_donation(donation_id, receiver_id):
    """Only the receiver who claimed the food can mark it as collected (Completed)."""
    try:
        with closing(get_connection()) as conn, conn:
            cursor = conn.execute(
                "UPDATE food_donations SET status = 'Completed' "
                "WHERE id = ? AND claimed_by = ? AND status = 'Claimed'",
                (donation_id, receiver_id),
            )
            if cursor.rowcount == 1:
                return True, "Marked as collected. Thank you for reducing food waste!"
            row = conn.execute(
                "SELECT claimed_by, status FROM food_donations WHERE id = ?", (donation_id,)
            ).fetchone()
        if row is None:
            return False, "This donation no longer exists."
        if row["claimed_by"] != receiver_id:
            return False, "Only the receiver who claimed this food can mark it as collected."
        return False, "This donation is already completed."
    except sqlite3.Error as error:
        return False, "Database error: " + str(error)


def get_receiver_stats(receiver_id):
    """Dashboard numbers for a receiver."""
    with closing(get_connection()) as conn:
        available = conn.execute(
            "SELECT COUNT(*) FROM food_donations WHERE status = 'Available' AND pickup_deadline >= ?",
            (_now_text(),),
        ).fetchone()[0]
        claimed = conn.execute(
            "SELECT COUNT(*) FROM food_donations WHERE claimed_by = ? AND status = 'Claimed'",
            (receiver_id,),
        ).fetchone()[0]
        completed = conn.execute(
            "SELECT COUNT(*) FROM food_donations WHERE claimed_by = ? AND status = 'Completed'",
            (receiver_id,),
        ).fetchone()[0]
    return {"available": available, "claimed": claimed, "completed": completed}


# ----------------------------------------------------------------------
# Admin functions
# ----------------------------------------------------------------------
def get_stats():
    """Platform-wide numbers (used by the admin dashboard and the home page)."""
    with closing(get_connection()) as conn:
        users = conn.execute("SELECT COUNT(*) FROM users WHERE role != 'admin'").fetchone()[0]
        total = conn.execute("SELECT COUNT(*) FROM food_donations").fetchone()[0]
        counts = {AVAILABLE: 0, CLAIMED: 0, COMPLETED: 0}
        for row in conn.execute("SELECT status, COUNT(*) AS n FROM food_donations GROUP BY status"):
            counts[row["status"]] = row["n"]
    return {
        "users": users,
        "donations": total,
        "available": counts[AVAILABLE],
        "claimed": counts[CLAIMED],
        "completed": counts[COMPLETED],
    }


def get_all_users(admin_id):
    """List of all users (never includes password hashes). Admin only."""
    with closing(get_connection()) as conn:
        if not _has_role(conn, admin_id, "admin"):
            return []
        rows = conn.execute(
            "SELECT id, name, email, role, phone, created_at FROM users ORDER BY id"
        ).fetchall()
    return [dict(r) for r in rows]


def get_all_donations(admin_id):
    """List of every food listing with donor and receiver names. Admin only."""
    with closing(get_connection()) as conn:
        if not _has_role(conn, admin_id, "admin"):
            return []
        rows = conn.execute(
            "SELECT d.*, du.name AS donor_name, r.name AS receiver_name "
            "FROM food_donations d "
            "JOIN users du ON du.id = d.donor_id "
            "LEFT JOIN users r ON r.id = d.claimed_by "
            "ORDER BY d.id DESC"
        ).fetchall()
    return _mark_expired([dict(r) for r in rows])


def admin_delete_donation(donation_id, admin_id):
    """Admin can remove any inappropriate listing."""
    try:
        with closing(get_connection()) as conn, conn:
            if not _has_role(conn, admin_id, "admin"):
                return False, "Only the administrator can do this."
            cursor = conn.execute("DELETE FROM food_donations WHERE id = ?", (donation_id,))
        if cursor.rowcount == 1:
            return True, "Listing deleted by administrator."
        return False, "This listing no longer exists."
    except sqlite3.Error as error:
        return False, "Database error: " + str(error)
