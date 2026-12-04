"""Talent directory web app — ITEC3706 F02, Release 3 (solo: Kavita Yadav).

Public directory of people and shared projects, backed by a
persistent SQLite database (see db.py). Two synthetic owner
accounts (owner-a -> p01, owner-b -> p02) can sign in and manage
their own profile: save a private draft, preview it, publish it,
and unpublish it. Ownership and sign-in are enforced server-side
for every write. Private profiles never appear in public responses.

Run locally:
    .venv/bin/python app.py
Then open http://127.0.0.1:5000/
"""

import os
import re
import sqlite3

from flask import (
    Flask,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from markupsafe import Markup, escape
from werkzeug.security import check_password_hash

import db

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-me")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Release 3: the availability column is added by the migration
# (migrate.py) and applied here on startup so a redeploy keeps
# every saved edit, publication state and association.
try:
    _migration_conn = db.connect()
    db.init_db()
    db.ensure_r3_schema(_migration_conn)
    _migration_conn.close()
except Exception:
    # If the database cannot be reached at import time, /health
    # reports it and the app still starts; see README.
    pass


# ------------------------------------------------------------------ setup

@app.before_request
def _open_db():
    g.db = db.connect()


@app.teardown_appcontext
def _close_db(exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def data_failure():
    """Documented failure simulation (see README). Set the
    DATA_FAILURE environment variable to 'read' or 'write' to
    simulate a data-service failure. Never a public control."""
    value = os.environ.get("DATA_FAILURE")
    return value if value in ("read", "write") else None


@app.template_filter("nl2br")
def nl2br_filter(text):
    """Render user text as text, keeping line breaks (never markup)."""
    return Markup("<br>".join(escape(str(text or "")).split("\n")))


# ------------------------------------------------------------------- auth

def current_owner():
    username = session.get("owner_username")
    if not username:
        return None
    return db.get_owner_by_username(g.db, username)


def login_required(view):
    from functools import wraps

    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_owner() is None:
            flash("Please sign in to do that.")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def require_owner(profile_id):
    """Abort 403 unless the signed-in owner owns this profile."""
    owner = current_owner()
    if owner is None or owner["profile_id"] != profile_id:
        abort(403)


@app.context_processor
def inject_owner():
    return {"current_owner": current_owner()}


# ------------------------------------------------------------------ public

@app.get("/")
def directory():
    q = (request.args.get("q") or "").strip()
    skill = (request.args.get("skill") or "").strip() or None
    availability = (request.args.get("availability") or "").strip() or None
    if availability not in ("internship", "full-time", "contract"):
        availability = None
    failure = data_failure() == "read"
    skills = db.get_skills(g.db)
    if skill and skill not in {s["id"] for s in skills}:
        skill = None
    profiles = (
        [] if failure
        else db.list_public_profiles(
            g.db, q=q, skill=skill, availability=availability
        )
    )
    labels = {s["id"]: s["label"] for s in skills}
    return render_template(
        "index.html",
        profiles=profiles,
        skills=skills,
        labels=labels,
        availability_labels=db.AVAILABILITY_LABELS,
        q=q,
        skill=skill,
        availability=availability,
        failure=failure,
    )


@app.get("/api/directory")
def api_directory():
    if data_failure() == "read":
        return jsonify({"error": "The directory service is unavailable right now."}), 503
    q = (request.args.get("q") or "").strip()
    skill = (request.args.get("skill") or "").strip() or None
    availability = (request.args.get("availability") or "").strip() or None
    if availability not in ("internship", "full-time", "contract"):
        availability = None
    skills = db.get_skills(g.db)
    labels = {s["id"]: s["label"] for s in skills}
    if skill and skill not in labels:
        skill = None
    profiles = db.list_public_profiles(
        g.db, q=q, skill=skill, availability=availability
    )
    return jsonify(
        {
            "count": len(profiles),
            "profiles": [
                {
                    "id": p["id"],
                    "name": p["name"],
                    "headline": p["headline"],
                    "biography": p["biography"],
                    "skill_ids": p["skill_ids"],
                    "skills": [labels.get(s, s) for s in p["skill_ids"]],
                    "contact_email": p["contact_email"],
                    "availability": p["availability"],
                    "availability_label": db.AVAILABILITY_LABELS.get(
                        p["availability"], "Not specified"
                    ),
                    "url": url_for("profile_page", profile_id=p["id"]),
                }
                for p in profiles
            ],
        }
    )


@app.get("/profile/<profile_id>")
def profile_page(profile_id):
    profile = db.get_public_profile(g.db, profile_id)
    if profile is None:
        abort(404)
    skills = {s["id"]: s["label"] for s in db.get_skills(g.db)}
    projects = db.projects_for_profile(g.db, profile_id)
    return render_template(
        "profile.html", profile=profile, skills=skills, projects=projects
    )


@app.get("/project/<project_id>")
def project_page(project_id):
    project = db.get_project(g.db, project_id)
    if project is None:
        abort(404)
    contributors = db.project_contributors_public(g.db, project_id)
    return render_template(
        "project.html", project=project, contributors=contributors
    )


@app.get("/health")
def health():
    try:
        conn = g.db
        total = db.count_rows(conn, "profiles")
        published = conn.execute(
            "SELECT COUNT(*) FROM profiles WHERE published = 1"
        ).fetchone()[0]
        projects = db.count_rows(conn, "projects")
        return jsonify(
            {
                "status": "ok",
                "app": "ok",
                "database": "ok",
                "profiles": total,
                "published_profiles": published,
                "projects": projects,
            }
        )
    except sqlite3.Error as exc:  # pragma: no cover - defensive
        return (
            jsonify(
                {
                    "status": "error",
                    "app": "ok",
                    "database": "error",
                    "detail": str(exc),
                }
            ),
            503,
        )


# ------------------------------------------------------------------- login

@app.get("/login")
def login():
    if current_owner() is not None:
        return redirect(url_for("owner_dashboard"))
    return render_template("login.html")


@app.post("/login")
def login_post():
    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    owner = db.get_owner_by_username(g.db, username) if username else None
    if owner is None or not check_password_hash(owner["password_hash"], password):
        flash("That username and password don't match. Please try again.")
        return render_template("login.html"), 401
    session.clear()
    session["owner_username"] = owner["username"]
    session["owner_profile_id"] = owner["profile_id"]
    flash("Signed in as %s." % owner["username"])
    target = request.args.get("next") or url_for("owner_dashboard")
    return redirect(target)


@app.route("/logout", methods=["GET", "POST"])
def logout():
    session.clear()
    flash("Signed out.")
    return redirect(url_for("directory"))


# ------------------------------------------------------------------- owner

@app.get("/owner/")
@login_required
def owner_dashboard():
    owner = current_owner()
    profile = db.get_profile(g.db, owner["profile_id"])
    draft = db.get_draft(g.db, owner["profile_id"])
    projects = db.projects_for_profile(g.db, owner["profile_id"])
    return render_template(
        "owner_dashboard.html",
        owner=owner,
        profile=profile,
        draft=draft,
        projects=projects,
    )


def _edit_values_from_form(form, skills):
    availability = (form.get("availability") or "not specified").strip()
    return {
        "headline": (form.get("headline") or "").strip(),
        "biography": (form.get("biography") or "").strip(),
        "skill_ids": [s for s in form.getlist("skills")],
        "contact_email": (form.get("contact_email") or "").strip(),
        "availability": availability,
    }


def _validate(values, skills):
    errors = []
    if not values["headline"]:
        errors.append("Headline can't be blank — please write a short headline.")
    if not EMAIL_RE.match(values["contact_email"]):
        errors.append(
            "Contact address must look like an email address, "
            "for example name@example.invalid."
        )
    allowed = {s["id"] for s in skills}
    unknown = [s for s in values["skill_ids"] if s not in allowed]
    if unknown:
        errors.append("Unknown skill selected: %s." % ", ".join(unknown))
    if values.get("availability", "not specified") not in db.ALLOWED_AVAILABILITY:
        errors.append(
            "Availability must be Internship, Full-time, Contract, "
            "or Not specified."
        )
    return errors


@app.get("/owner/profile/<profile_id>/edit")
@login_required
def edit_form(profile_id):
    require_owner(profile_id)
    profile = db.get_profile(g.db, profile_id)
    if profile is None:
        abort(404)
    draft = db.get_draft(g.db, profile_id)
    values = draft if draft else profile
    skills = db.get_skills(g.db)
    return render_template(
        "edit.html", profile=profile, values=values, skills=skills,
        draft=draft, errors=[],
    )


@app.post("/owner/profile/<profile_id>/edit")
@login_required
def edit_save(profile_id):
    require_owner(profile_id)
    profile = db.get_profile(g.db, profile_id)
    if profile is None:
        abort(404)
    skills = db.get_skills(g.db)
    values = _edit_values_from_form(request.form, skills)

    # Simulated write failure: report the failure, keep the owner's
    # entered values on the form, write nothing.
    if data_failure() == "write":
        return (
            render_template(
                "edit.html", profile=profile, values=values, skills=skills,
                draft=db.get_draft(g.db, profile_id),
                errors=[
                    "We couldn't save your changes — the data service "
                    "is unavailable. Your entries are still on this form; "
                    "please try saving again."
                ],
            ),
            503,
        )

    errors = _validate(values, skills)
    if errors:
        # Invalid submissions never overwrite saved values.
        return (
            render_template(
                "edit.html", profile=profile, values=values, skills=skills,
                draft=db.get_draft(g.db, profile_id), errors=errors,
            ),
            400,
        )

    if profile["published"]:
        # Edits to a published profile go public on Save.
        db.update_public_profile(g.db, profile_id, values)
        db.delete_draft(g.db, profile_id)
        flash("Saved — your public profile now shows these changes.")
    else:
        # An unpublished profile's edits stay private as a draft.
        db.save_draft(g.db, profile_id, values)
        flash("Draft saved — your profile is still private.")
    return redirect(url_for("owner_dashboard"))


@app.get("/owner/profile/<profile_id>/preview")
@login_required
def preview(profile_id):
    require_owner(profile_id)
    profile = db.get_profile(g.db, profile_id)
    if profile is None:
        abort(404)
    draft = db.get_draft(g.db, profile_id)
    values = draft if draft else profile
    skills = {s["id"]: s["label"] for s in db.get_skills(g.db)}
    projects = db.projects_for_profile(g.db, profile_id)
    return render_template(
        "preview.html",
        profile=profile,
        values=values,
        draft=draft,
        skills=skills,
        projects=projects,
    )


@app.post("/owner/profile/<profile_id>/publish")
@login_required
def publish(profile_id):
    require_owner(profile_id)
    profile = db.get_profile(g.db, profile_id)
    if profile is None:
        abort(404)
    if data_failure() == "write":
        flash(
            "We couldn't publish — the data service is unavailable. "
            "Nothing changed; please try again."
        )
        return redirect(url_for("preview", profile_id=profile_id))
    draft = db.get_draft(g.db, profile_id)
    values = draft if draft else profile
    db.update_public_profile(g.db, profile_id, values)
    db.set_published(g.db, profile_id, True)
    db.delete_draft(g.db, profile_id)
    flash("Published — your profile is now public.")
    return redirect(url_for("owner_dashboard"))


@app.post("/owner/profile/<profile_id>/unpublish")
@login_required
def unpublish(profile_id):
    require_owner(profile_id)
    profile = db.get_profile(g.db, profile_id)
    if profile is None:
        abort(404)
    if data_failure() == "write":
        flash(
            "We couldn't unpublish — the data service is unavailable. "
            "Nothing changed; please try again."
        )
        return redirect(url_for("owner_dashboard"))
    # Unpublishing hides the public profile and the public contributor
    # identity/links, but keeps the editable content and associations.
    db.set_published(g.db, profile_id, False)
    flash("Unpublished — your profile is hidden from the public directory.")
    return redirect(url_for("owner_dashboard"))


# ------------------------------------------------------------------- errors

@app.errorhandler(404)
def not_found(error):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Not found."}), 404
    return render_template("error.html", code=404, message="That page doesn't exist."), 404


@app.errorhandler(403)
def forbidden(error):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Not allowed."}), 403
    return (
        render_template(
            "error.html",
            code=403,
            message="You don't have access to that. Owners can only manage their own profile.",
        ),
        403,
    )


if __name__ == "__main__":
    db.init_db()
    # Dev-server convenience: record our PID so test scripts can
    # stop this exact process (kill "$(cat /tmp/itec3706-app.pid)").
    with open("/tmp/itec3706-app.pid", "w") as _pid_file:
        _pid_file.write(str(os.getpid()))
    app.run(host="127.0.0.1", port=5000, debug=False)
