"""FoodScan backend package initializer."""
import sys
from pathlib import Path

# Allow importing `backend.app.*` even when launched from inside `backend/`.
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
