"""WSGI entry point for PythonAnywhere (and any WSGI host).

Point the host's WSGI configuration at this file. The database is
created/seeded separately (see README.md); the app applies the
Release 3 migration check on import.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import app as application  # noqa: E402,F401
