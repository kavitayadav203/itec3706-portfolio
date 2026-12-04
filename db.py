"""Database layer for the ITEC3706 talent directory.

The SQLite file lives at one absolute path (DB_PATH) at the project
root, outside the public/static folders. It is created once by
seed.py and never wiped on restart or redeploy, so saved edits,
publication state, availability and project associations survive.

Release 2 schema (created by seed.py) has no availability column.
The Release 3 migration in ensure_r3_schema() adds it (default
"not specified") and is applied by migrate.py and by the app on
startup. It is idempotent: running it twice changes nothing.
"""

import json
import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("TALENT_DB") or os.path.join(BASE_DIR, "talent.db")

ALLOWED_AVAILABILITY = ("internship", "full-time", "contract", "not specified")
AVAILABILITY_LABELS = {
    "internship": "Internship",
    "full-time": "Full-time",
    "contract": "Contract",
    "not specified": "Not specified",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS skills (
    id TEXT PRIMARY KEY,
    label TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS profiles (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    headline TEXT NOT NULL DEFAULT '',
    biography TEXT NOT NULL DEFAULT '',
    skill_ids TEXT NOT NULL DEFAULT '[]',
    contact_email TEXT NOT NULL DEFAULT '',
    published INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    evidence_links TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS project_contributors (
    project_id TEXT NOT NULL,
    profile_id TEXT NOT NULL,
    role TEXT NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (project_id, profile_id),
    FOREIGN KEY (project_id) REFERENCES projects(id),
    FOREIGN KEY (profile_id) REFERENCES profiles(id)
);
CREATE TABLE IF NOT EXISTS owners (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    profile_id TEXT NOT NULL UNIQUE,
    FOREIGN KEY (profile_id) REFERENCES profiles(id)
);
CREATE TABLE IF NOT EXISTS drafts (
    profile_id TEXT PRIMARY KEY,
    headline TEXT NOT NULL,
    biography TEXT NOT NULL,
    skill_ids TEXT NOT NULL,
    contact_email TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (profile_id) REFERENCES profiles(id)
);
"""


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def has_column(conn, table, column):
    rows = conn.execute("PRAGMA table_info(%s)" % table).fetchall()
    return any(r["name"] == column for r in rows)


def ensure_r3_schema(conn):
    """Release 3 migration: add the availability column (default
    'not specified') to profiles and drafts if it is missing.
    Existing rows keep their fields and publication state."""
    if not has_column(conn, "profiles", "availability"):
        conn.execute(
            "ALTER TABLE profiles ADD COLUMN availability "
            "TEXT NOT NULL DEFAULT 'not specified'"
        )
    if not has_column(conn, "drafts", "availability"):
        conn.execute(
            "ALTER TABLE drafts ADD COLUMN availability "
            "TEXT NOT NULL DEFAULT 'not specified'"
        )
    conn.commit()


def has_availability(conn):
    return has_column(conn, "profiles", "availability")


# ---------------------------------------------------------------- helpers

def _profile_dict(row, with_availability):
    d = {
        "id": row["id"],
        "name": row["name"],
        "headline": row["headline"],
        "biography": row["biography"],
        "skill_ids": json.loads(row["skill_ids"] or "[]"),
        "contact_email": row["contact_email"],
        "published": bool(row["published"]),
    }
    if with_availability:
        d["availability"] = row["availability"] or "not specified"
    else:
        d["availability"] = "not specified"
    return d


def get_skills(conn):
    rows = conn.execute("SELECT id, label FROM skills ORDER BY label").fetchall()
    return [{"id": r["id"], "label": r["label"]} for r in rows]


def list_public_profiles(conn, q=None, skill=None, availability=None):
    """Published profiles only, filtered by text (name/headline/
    biography), skill and availability combined with AND. Private
    profiles (including unpublished ones) never appear here."""
    with_avail = has_availability(conn)
    sql = "SELECT * FROM profiles WHERE published = 1"
    params = []
    if q:
        sql += " AND (name LIKE ? OR headline LIKE ? OR biography LIKE ?)"
        like = "%" + q + "%"
        params += [like, like, like]
    sql += " ORDER BY name"
    rows = conn.execute(sql, params).fetchall()
    out = []
    for r in rows:
        p = _profile_dict(r, with_avail)
        if skill and skill not in p["skill_ids"]:
            continue
        if availability and p["availability"] != availability:
            continue
        out.append(p)
    return out


def get_profile(conn, profile_id):
    row = conn.execute(
        "SELECT * FROM profiles WHERE id = ?", (profile_id,)
    ).fetchone()
    if row is None:
        return None
    return _profile_dict(row, has_availability(conn))


def get_public_profile(conn, profile_id):
    row = conn.execute(
        "SELECT * FROM profiles WHERE id = ? AND published = 1", (profile_id,)
    ).fetchone()
    if row is None:
        return None
    return _profile_dict(row, has_availability(conn))


def get_project(conn, project_id):
    row = conn.execute(
        "SELECT * FROM projects WHERE id = ?", (project_id,)
    ).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "title": row["title"],
        "description": row["description"],
        "evidence_links": json.loads(row["evidence_links"] or "[]"),
    }


def list_projects(conn):
    rows = conn.execute("SELECT * FROM projects ORDER BY id").fetchall()
    return [
        {
            "id": r["id"],
            "title": r["title"],
            "description": r["description"],
            "evidence_links": json.loads(r["evidence_links"] or "[]"),
        }
        for r in rows
    ]


def project_contributors_public(conn, project_id):
    """Contributors to a project, restricted to published profiles.
    Unpublished contributors are omitted entirely (no name, no link)."""
    rows = conn.execute(
        "SELECT pc.profile_id, pc.role, p.name, p.headline, p.published "
        "FROM project_contributors pc "
        "JOIN profiles p ON p.id = pc.profile_id "
        "WHERE pc.project_id = ? AND p.published = 1 "
        "ORDER BY pc.position",
        (project_id,),
    ).fetchall()
    return [
        {
            "profile_id": r["profile_id"],
            "role": r["role"],
            "name": r["name"],
            "headline": r["headline"],
        }
        for r in rows
    ]


def projects_for_profile(conn, profile_id):
    """Projects whose contributor list contains this profile."""
    rows = conn.execute(
        "SELECT pr.id, pr.title, pr.description, pc.role "
        "FROM project_contributors pc "
        "JOIN projects pr ON pr.id = pc.project_id "
        "WHERE pc.profile_id = ? ORDER BY pr.id",
        (profile_id,),
    ).fetchall()
    return [
        {"id": r["id"], "title": r["title"],
         "description": r["description"], "role": r["role"]}
        for r in rows
    ]


def get_owner_by_username(conn, username):
    row = conn.execute(
        "SELECT * FROM owners WHERE username = ?", (username,)
    ).fetchone()
    return dict(row) if row else None


def get_draft(conn, profile_id):
    row = conn.execute(
        "SELECT * FROM drafts WHERE profile_id = ?", (profile_id,)
    ).fetchone()
    if row is None:
        return None
    d = {
        "profile_id": row["profile_id"],
        "headline": row["headline"],
        "biography": row["biography"],
        "skill_ids": json.loads(row["skill_ids"] or "[]"),
        "contact_email": row["contact_email"],
        "updated_at": row["updated_at"],
    }
    if has_column(conn, "drafts", "availability"):
        d["availability"] = row["availability"] or "not specified"
    else:
        d["availability"] = "not specified"
    return d


def save_draft(conn, profile_id, values):
    with_avail = has_column(conn, "drafts", "availability")
    if with_avail:
        conn.execute(
            "INSERT INTO drafts (profile_id, headline, biography, skill_ids,"
            " contact_email, availability, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, datetime('now'))"
            " ON CONFLICT(profile_id) DO UPDATE SET"
            " headline=excluded.headline, biography=excluded.biography,"
            " skill_ids=excluded.skill_ids,"
            " contact_email=excluded.contact_email,"
            " availability=excluded.availability,"
            " updated_at=excluded.updated_at",
            (
                profile_id,
                values["headline"],
                values["biography"],
                json.dumps(values["skill_ids"]),
                values["contact_email"],
                values.get("availability", "not specified"),
            ),
        )
    else:
        conn.execute(
            "INSERT INTO drafts (profile_id, headline, biography, skill_ids,"
            " contact_email, updated_at)"
            " VALUES (?, ?, ?, ?, ?, datetime('now'))"
            " ON CONFLICT(profile_id) DO UPDATE SET"
            " headline=excluded.headline, biography=excluded.biography,"
            " skill_ids=excluded.skill_ids,"
            " contact_email=excluded.contact_email,"
            " updated_at=excluded.updated_at",
            (
                profile_id,
                values["headline"],
                values["biography"],
                json.dumps(values["skill_ids"]),
                values["contact_email"],
            ),
        )
    conn.commit()


def delete_draft(conn, profile_id):
    conn.execute("DELETE FROM drafts WHERE profile_id = ?", (profile_id,))
    conn.commit()


def update_public_profile(conn, profile_id, values):
    with_avail = has_availability(conn)
    if with_avail:
        conn.execute(
            "UPDATE profiles SET headline=?, biography=?, skill_ids=?,"
            " contact_email=?, availability=? WHERE id=?",
            (
                values["headline"],
                values["biography"],
                json.dumps(values["skill_ids"]),
                values["contact_email"],
                values.get("availability", "not specified"),
                profile_id,
            ),
        )
    else:
        conn.execute(
            "UPDATE profiles SET headline=?, biography=?, skill_ids=?,"
            " contact_email=? WHERE id=?",
            (
                values["headline"],
                values["biography"],
                json.dumps(values["skill_ids"]),
                values["contact_email"],
                profile_id,
            ),
        )
    conn.commit()


def set_published(conn, profile_id, published):
    conn.execute(
        "UPDATE profiles SET published=? WHERE id=?",
        (1 if published else 0, profile_id),
    )
    conn.commit()


def count_rows(conn, table):
    return conn.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]
