# Points the tests at the course's Orbit data when ORBIT_DATA isn't set (releases/rN/<project>/ → datasets/orbit).
# Tests run offline unless you ask for the live tier (ATLAS_OFFLINE=0 plus OPENAI_API_KEY), and they keep
# their state (tracker, audit log, checkpoints) in a temporary folder, never in the project.
import os
import tempfile
from pathlib import Path

os.environ.setdefault("ORBIT_DATA", str(Path(__file__).resolve().parents[3] / "datasets" / "orbit"))
os.environ.setdefault("ATLAS_OFFLINE", "1")
os.environ.setdefault("ATLAS_STATE_DIR", tempfile.mkdtemp(prefix="atlas_r4_"))
