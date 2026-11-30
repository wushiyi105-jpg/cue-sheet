"""在临时目录验证：空库升级到 head；v0.1.1 的 records 库先 stamp 0001 再升级，旧记录仍可读。"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _alembic(db: Path, *args: str) -> None:
    env = {**os.environ, "CUE_SHEET_DB": str(db)}
    result = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=ROOT, env=env,
                            text=True, capture_output=True)
    if result.returncode != 0:
        raise SystemExit(f"alembic {' '.join(args)} 失败\n{result.stdout}\n{result.stderr}")


def _tables(db: Path) -> set[str]:
    conn = sqlite3.connect(str(db))
    try:
        return {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        conn.close()


def _version(db: Path) -> str:
    conn = sqlite3.connect(str(db))
    try:
        row = conn.execute("SELECT version_num FROM alembic_version").fetchone()
        return row[0] if row else ""
    finally:
        conn.close()


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="cue-sheet-mig-") as tmp:
        fresh = Path(tmp) / "fresh.db"
        _alembic(fresh, "upgrade", "head")
        expected = {"shows", "roles", "script_revisions", "cue_sheet_versions", "cues",
                    "run_sessions", "run_marks", "run_events", "assistant_drafts", "records"}
        missing = expected - _tables(fresh)
        assert not missing, f"空库缺表: {missing}"
        assert _version(fresh) == "0002", _version(fresh)

        legacy = Path(tmp) / "legacy.db"
        _alembic(legacy, "upgrade", "0001")
        conn = sqlite3.connect(str(legacy))
        try:
            conn.execute(
                "INSERT INTO records (id, kind, status, fields, result, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?)",
                ("old-0001", "cue", "ok", json.dumps({"note": "旧记录"}), json.dumps({"summary": "旧结果"}),
                 "2026-11-28 10:00:00", "2026-11-28 10:00:00"),
            )
            conn.commit()
        finally:
            conn.close()
        _alembic(legacy, "upgrade", "head")
        conn = sqlite3.connect(str(legacy))
        try:
            row = conn.execute("SELECT kind, status, result FROM records WHERE id='old-0001'").fetchone()
        finally:
            conn.close()
        assert row and row[0] == "cue" and row[1] == "ok" and json.loads(row[2]).get("summary") == "旧结果", row
        assert _version(legacy) == "0002"
        print("migrations ok: fresh head=0002; legacy records preserved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
