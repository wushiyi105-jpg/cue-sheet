import os
import sqlite3
import tempfile
from pathlib import Path

import pytest

os.environ["CUE_SHEET_DB"] = str(Path(tempfile.mkdtemp(prefix="cue-sheet-test-")) / "test.db")
os.environ["CUE_SHEET_SETTINGS"] = str(Path(tempfile.mkdtemp(prefix="cue-sheet-settings-")) / "settings.json")

from cue_sheet.adapters import db as dbmod  # noqa: E402

TABLES = [
    "run_events", "run_marks", "run_sessions", "cues", "cue_sheet_versions",
    "script_revisions", "roles", "shows", "assistant_drafts", "records",
]


@pytest.fixture(scope="session", autouse=True)
def _schema():
    dbmod.init_db()
    dbmod.seed_database()


@pytest.fixture(autouse=True)
def _fresh_data():
    conn = sqlite3.connect(str(dbmod.DB_PATH))
    try:
        for table in TABLES:
            conn.execute(f"DELETE FROM {table}")
        conn.commit()
    finally:
        conn.close()
    dbmod.seed_database()
    yield
