from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# Vercel serverless filesystem is read-only outside /tmp.
if os.environ.get("VERCEL"):
    os.environ.setdefault("STATE_DB_PATH", "/tmp/sentinelsql_state.db")
    os.environ.setdefault("DEMO_DB_PATH", "/tmp/sentinelsql_demo.db")

from app.main import app  # noqa: E402, F401
