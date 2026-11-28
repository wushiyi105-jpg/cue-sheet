import os
import tempfile
from pathlib import Path

os.environ.setdefault("CUE_SHEET_DB", str(Path(tempfile.mkdtemp()) / "test.db"))
