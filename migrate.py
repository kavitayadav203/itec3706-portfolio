"""Release 3 migration: add the availability column.

Usage:
    python migrate.py

Adds `availability` (TEXT, default 'not specified') to the profiles
and drafts tables if it is missing. Existing rows keep every field
and their publication state; the new column simply defaults to
'not specified'. Safe to run more than once — a second run changes
nothing. The app also runs this check on startup, so deploying the
new code applies the upgrade automatically.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import db


def main():
    conn = db.connect()
    try:
        before_profiles = db.has_column(conn, "profiles", "availability")
        before_drafts = db.has_column(conn, "drafts", "availability")
        db.ensure_r3_schema(conn)
        after_profiles = db.has_column(conn, "profiles", "availability")
        after_drafts = db.has_column(conn, "drafts", "availability")
        if not before_profiles or not before_drafts:
            print("Migration applied: availability column added.")
        else:
            print("Migration already applied: nothing to change.")
        print(
            "profiles.availability: %s, drafts.availability: %s"
            % (after_profiles, after_drafts)
        )
        print(
            "Profiles: %d, published: %d"
            % (
                db.count_rows(conn, "profiles"),
                conn.execute(
                    "SELECT COUNT(*) FROM profiles WHERE published = 1"
                ).fetchone()[0],
            )
        )
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
