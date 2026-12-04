"""Seed the talent directory database once from the Release 1 data package.

Usage:
    OWNER_A_PASSWORD=... OWNER_B_PASSWORD=... python seed.py

Reads data/profiles.json, data/projects.json and data/skills.json
(copied from the course's Release 1 data package), creates the
Release 2 schema (no availability column — that comes later via
migrate.py) and inserts the records with their supplied IDs and
relationships unchanged. Creates the two synthetic owner accounts:
owner-a linked to p01 and owner-b linked to p02.

The seed is idempotent: if profiles already exist it does nothing
(except making sure the two owner accounts exist), so restarting or
re-seeding never wipes saved edits, publication state or availability.
The database file itself is gitignored; owner passwords come from
the environment and are never written to a file.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import db
from werkzeug.security import generate_password_hash

DATA_DIR = os.path.join(db.BASE_DIR, "data")


def load_json(name):
    with open(os.path.join(DATA_DIR, name), encoding="utf-8") as f:
        return json.load(f)


def main():
    password_a = os.environ.get("OWNER_A_PASSWORD")
    password_b = os.environ.get("OWNER_B_PASSWORD")
    if not password_a or not password_b:
        print(
            "seed.py needs OWNER_A_PASSWORD and OWNER_B_PASSWORD "
            "in the environment.",
            file=sys.stderr,
        )
        return 2

    db.init_db()
    conn = db.connect()
    try:
        already = db.count_rows(conn, "profiles")
        if already:
            print("Database already seeded (%d profiles); leaving data as is." % already)
        else:
            skills = load_json("skills.json")
            profiles = load_json("profiles.json")
            projects = load_json("projects.json")
            for s in skills:
                conn.execute(
                    "INSERT INTO skills (id, label) VALUES (?, ?)",
                    (s["id"], s["label"]),
                )
            for p in profiles:
                conn.execute(
                    "INSERT INTO profiles (id, name, headline, biography,"
                    " skill_ids, contact_email, published)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        p["id"],
                        p["name"],
                        p["headline"],
                        p["biography"],
                        json.dumps(p["skill_ids"]),
                        p["contact_email"],
                        1 if p["published"] else 0,
                    ),
                )
            for j in projects:
                conn.execute(
                    "INSERT INTO projects (id, title, description,"
                    " evidence_links) VALUES (?, ?, ?, ?)",
                    (
                        j["id"],
                        j["title"],
                        j["description"],
                        json.dumps(j["evidence_links"]),
                    ),
                )
                for pos, c in enumerate(j["contributors"]):
                    conn.execute(
                        "INSERT INTO project_contributors"
                        " (project_id, profile_id, role, position)"
                        " VALUES (?, ?, ?, ?)",
                        (j["id"], c["profile_id"], c["role"], pos),
                    )
            conn.commit()
            print(
                "Seeded %d skills, %d profiles, %d projects."
                % (len(skills), len(profiles), len(projects))
            )

        # Owner accounts (created if missing; passwords from env only).
        owners = [
            ("owner-a", password_a, "p01"),
            ("owner-b", password_b, "p02"),
        ]
        for username, password, profile_id in owners:
            row = db.get_owner_by_username(conn, username)
            if row is None:
                conn.execute(
                    "INSERT INTO owners (username, password_hash, profile_id)"
                    " VALUES (?, ?, ?)",
                    (
                        username,
                        generate_password_hash(password),
                        profile_id,
                    ),
                )
                print("Created owner account %s (profile %s)." % (username, profile_id))
        conn.commit()
        print("Seed complete. Database: %s" % db.DB_PATH)
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
