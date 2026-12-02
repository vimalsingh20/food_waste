"""
database.py
-----------
Handles the SQLite database connection and creates the tables.

The database file is created automatically at data/database.db the first
time the application runs, so nothing has to be set up by hand.
"""

import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# The environment variable is only used by the automated tests so they can
# work on a temporary database. Normally the default path is used.
DB_PATH = os.environ.get("FOODWASTE_DB") or os.path.join(BASE_DIR, "data", "database.db")


def get_connection():
    """Open a connection to the SQLite database (creating the folder if needed)."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row          # lets us read columns by name
    conn.execute("PRAGMA foreign_keys = ON")  # enforce foreign keys
    return conn


def init_db():
    """Create the users and food_donations tables if they do not exist yet."""
    conn = get_connection()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                name          TEXT NOT NULL,
                email         TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role          TEXT NOT NULL CHECK (role IN ('donor', 'receiver', 'admin')),
                phone         TEXT,
                created_at    TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS food_donations (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                donor_id        INTEGER NOT NULL,
                title           TEXT NOT NULL,
                description     TEXT,
                food_category   TEXT NOT NULL,
                quantity        TEXT NOT NULL,
                servings        INTEGER NOT NULL,
                pickup_location TEXT NOT NULL,
                pickup_deadline TEXT NOT NULL,
                status          TEXT NOT NULL DEFAULT 'Available'
                                CHECK (status IN ('Available', 'Claimed', 'Completed')),
                claimed_by      INTEGER,
                created_at      TEXT NOT NULL,
                FOREIGN KEY (donor_id)   REFERENCES users (id),
                FOREIGN KEY (claimed_by) REFERENCES users (id)
            )
            """
        )
        conn.commit()
    finally:
        conn.close()
