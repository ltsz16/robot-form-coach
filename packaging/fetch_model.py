"""Downloads the default pose model into packaging/models so it ships inside the app."""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from formcoach.pose import ensure_model  # noqa: E402

dest = ROOT / "packaging" / "models"
dest.mkdir(parents=True, exist_ok=True)
print("saved", shutil.copy(ensure_model("full"), dest))
