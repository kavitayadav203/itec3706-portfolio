# Talent Directory — ITEC3706 F02 (26F), Release 3

A small talent-and-project directory built by Kavita Yadav (student
5145667) for ITEC3706 Software Engineering Project Management.
Visitors can find people by name or skill, filter by availability,
and open a profile to see the projects that person worked on. Two
synthetic owner accounts can sign in and manage their own profile.

The people and projects are the synthetic records from the course's
Release 1 data package (`data/`). Ten profiles were supplied; eight
are public and two (p09, p10) are unpublished and never appear in
any public response.

## Tech

- Python 3.12, Flask 3.1 (see `requirements.txt`)
- SQLite, one file (`talent.db`) at the project root — outside the
  `static/` folder, one absolute path, seeded once and never wiped
  on restart or redeploy
- Server-rendered templates (Jinja2 autoescaping; user text is
  rendered as text, never markup), session auth with Werkzeug
  password hashing

## Run locally

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# First time only: create the database and the two owner accounts.
# Passwords come from the environment and are never written to a file.
OWNER_A_PASSWORD='<owner-a password>' \
OWNER_B_PASSWORD='<owner-b password>' \
.venv/bin/python seed.py

.venv/bin/python app.py
# Open http://127.0.0.1:5000/
```

Re-running `seed.py` is safe: if profiles already exist it leaves
the data alone, so saved edits, publication state and availability
survive a restart.

## Release 3 migration

Release 3 adds an `availability` column (internship / full-time /
contract / not specified, default "not specified"):

```bash
.venv/bin/python migrate.py
```

It only adds the column where it is missing and never touches
existing rows. The app also runs this check on startup, so deploying
the new code applies the upgrade automatically. The setup states
verified after the migration: profile p01 keeps its saved biography
marker, and profile p02 stays unpublished.

## Owner accounts (usernames only — passwords are not in this repo)

| Username | Profile | Role |
|----------|---------|------|
| `owner-a` | p01 — Alex Morgan | owner of p01 |
| `owner-b` | p02 — Sam Rivera | owner of p02 |

Sign in at `/login`. Each owner reaches only their own profile:
cross-owner edits and signed-out writes are denied (403). An owner
can edit headline, biography, skills, public contact address and
availability; name, project records and contributor relationships
are fixed and never editable. Saving validates the headline (not
blank), the contact address (email-shaped) and skills (allowed set
only); invalid submissions never overwrite saved values. Edits to a
published profile go public on Save; edits to an unpublished profile
stay private as a draft, which the owner can preview privately,
publish, and later unpublish without deleting the record.

## Availability filter

The public directory filters by availability (Any, Internship,
Full-time, Contract) and combines it with text search and the skill
filter using AND. "Not specified" matches Any only. Private profiles
stay out of every public filter, including the availability filter.

## Health check

`GET /health` returns JSON with the application and database status
plus profile/project counts (`503` if the database is unreachable).

## Failure simulation (test method)

There is no public control that disables the service. To simulate a
data-service failure, set the `DATA_FAILURE` environment variable
before starting the app:

- `DATA_FAILURE=read` — the directory list and `/api/directory`
  report the service as unavailable (the page shows the failure
  state with a retry; the API answers 503). Single profile/project
  pages still work.
- `DATA_FAILURE=write` — owner saves, publishes and unpublishes
  are refused with an error and nothing is written. A failed save
  keeps the owner's entered values on the form so they can retry.

Unset the variable and restart for normal service.

## Deploying (PythonAnywhere, free tier)

1. Create a free PythonAnywhere account and a new web app
   (Python 3.12, Flask). Note the app's address.
2. Upload this project (or `git clone` it) into your home folder,
   e.g. `~/itec3706-portfolio/`.
3. In the Web tab, set the **source code** directory to that folder
   and the **WSGI configuration file** to use this project. A
   minimal WSGI entry point (`wsgi.py`):
   ```python
   import os, sys
   sys.path.insert(0, os.path.expanduser("~/itec3706-portfolio"))
   os.environ.setdefault("SECRET_KEY", "<a long random value>")
   from app import app as application
   ```
4. In a Bash console on the host, create a virtualenv, install the
   requirements, then seed once:
   ```bash
   cd ~/itec3706-portfolio
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   OWNER_A_PASSWORD='...' OWNER_B_PASSWORD='...' .venv/bin/python seed.py
   ```
   If you already have a local `talent.db` with the saved setup
   states (p01 biography marker, p02 unpublished), upload that file
   instead of re-seeding and skip the seed step — then redo the two
   owner steps below on the hosted copy if you seeded fresh.
5. Set the virtualenv path in the Web tab to
   `/home/<username>/itec3706-portfolio/.venv`, then **Reload**.
6. Open the app address in a private window, signed out, and check
   the public directory, a profile and a project. Check `/health`.
7. As `owner-a`, save the p01 biography marker; as `owner-b`, leave
   p02 unpublished (see "Setup states" below). The free app sleeps
   and its web-app link expires after a period of inactivity —
   extend it from the Web tab before marking so the address stays
   live for the instructor.
8. Share the **private** repository with the instructor's GitHub
   account `ffp03` before submitting, and submit the deployed URL,
   repository URL, commit SHA and release tag in Moodle.

Never submit hosting-dashboard credentials or real-person passwords.
The database file (`talent.db`) and `.env` are gitignored; keep them
out of the repository.

## Setup states in the shipped database

- p01 (Alex Morgan, owner-a): published. Biography contains the
  marker sentence: "Builds accessible tools. On Saturdays, Alex runs
  a small Python club for new coders at the neighbourhood library."
  Availability: full-time.
- p02 (Sam Rivera, owner-b): unpublished. The public directory shows
  7 profiles and project j02's public page omits p02.

## Files

- `app.py` — Flask app (public pages, owner workflow, API, health)
- `db.py` — SQLite path, schema, queries, R3 migration helper
- `seed.py` — one-time seed from `data/` + owner accounts
- `migrate.py` — Release 3 availability migration
- `data/` — Release 1 data package (profiles, projects, skills, README)
- `templates/` — server-rendered pages (shared layout)
- `static/style.css` — styling, responsive to 390px
- `wsgi.py` — WSGI entry point for PythonAnywhere
