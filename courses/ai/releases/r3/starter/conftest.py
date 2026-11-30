# Points the tests at the course's Orbit data when ORBIT_DATA isn't set (releases/rN/<project>/ → datasets/orbit).
import os
from pathlib import Path

os.environ.setdefault("ORBIT_DATA", str(Path(__file__).resolve().parents[3] / "datasets" / "orbit"))
