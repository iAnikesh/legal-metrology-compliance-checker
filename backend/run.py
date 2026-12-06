#!/usr/bin/env python
"""
Convenience entry point to start the backend server.
Run from `backend/` (`python run.py`) or repository root (`python backend/run.py`).
"""
import os
import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _BACKEND_DIR.parent

if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

_existing_pp = os.environ.get("PYTHONPATH", "")
if str(_REPO_ROOT) not in _existing_pp.split(os.pathsep):
    os.environ["PYTHONPATH"] = (
        f"{_REPO_ROOT}{os.pathsep}{_existing_pp}" if _existing_pp else str(_REPO_ROOT)
    )

# Ensure relative sqlite/upload/.env paths resolve inside backend/ consistently
os.chdir(_BACKEND_DIR)

import uvicorn  # noqa: E402
from backend.app.core.config import settings  # noqa: E402

if __name__ == "__main__":
    uvicorn.run(
        "backend.app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level="debug" if settings.DEBUG else "info",
    )
