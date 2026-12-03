"""SQLite 适配器：演出、剧本版本、提示单版本、走台记录与旧记录兼容。"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint, create_engine, event, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from cue_sheet.domain.errors import DomainError, RevisionConflict
from cue_sheet.domain.sequence import ROLE_DEFAULTS, validate_sheet

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = Path(os.getenv("CUE_SHEET_DB", str(ROOT / "data" / "cue-sheet.db")))


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _db_now() -> str:
    return _utcnow().isoformat(sep=" ")


class Base(DeclarativeBase):
    pass


class Show(Base):
    __tablename__ = "shows"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    title: Mapped[str] = mapped_column(String(160))
    venue: Mapped[str] = mapped_column(String(120), default="")
    note: Mapped[str] = mapped_column(String(400), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = (UniqueConstraint("show_id", "code", name="uq_role_show_code"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    show_id: Mapped[str] = mapped_column(ForeignKey("shows.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(40))
    color: Mapped[str] = mapped_column(String(16), default="#e2a93b")
    sort_order: Mapped[int] = mapped_column(Integer, default=10)


class ScriptRevision(Base):
    __tablename__ = "script_revisions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    show_id: Mapped[str] = mapped_column(ForeignKey("shows.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(120))
    source_name: Mapped[str] = mapped_column(String(160), default="")
    source_text: Mapped[str] = mapped_column(String)
    content_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class CueSheetVersion(Base):
    __tablename__ = "cue_sheet_versions"
    __table_args__ = (UniqueConstraint("show_id", "version_no", name="uq_version_show_no"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    show_id: Mapped[str] = mapped_column(ForeignKey("shows.id", ondelete="CASCADE"), index=True)
    script_revision_id: Mapped[str | None] = mapped_column(ForeignKey("script_revisions.id", ondelete="SET NULL"), nullable=True)
    version_no: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(16), default="draft")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    note: Mapped[str] = mapped_column(String(500), default="")
    based_on_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Cue(Base):
    __tablename__ = "cues"
    __table_args__ = (UniqueConstraint("version_id", "cue_no", name="uq_cue_version_no"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    version_id: Mapped[str] = mapped_column(ForeignKey("cue_sheet_versions.id", ondelete="CASCADE"), index=True)
    cue_no: Mapped[str] = mapped_column(String(40))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    act: Mapped[str] = mapped_column(String(40))
    scene: Mapped[str] = mapped_column(String(80), default="")
    action: Mapped[str] = mapped_column(String(200))
    role_code: Mapped[str] = mapped_column(String(16))
    trigger_text: Mapped[str] = mapped_column(String(300))
    location: Mapped[str] = mapped_column(String(120), default="")
    duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    note: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class RunSession(Base):
    __tablename__ = "run_sessions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    show_id: Mapped[str] = mapped_column(ForeignKey("shows.id", ondelete="CASCADE"), index=True)
    version_id: Mapped[str] = mapped_column(ForeignKey("cue_sheet_versions.id", ondelete="RESTRICT"), index=True)
    label: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(16), default="active")
    cursor: Mapped[int] = mapped_column(Integer, default=0)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    note: Mapped[str] = mapped_column(String(500), default="")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class RunMark(Base):
    __tablename__ = "run_marks"
    __table_args__ = (UniqueConstraint("session_id", "cue_id", name="uq_mark_session_cue"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("run_sessions.id", ondelete="CASCADE"), index=True)
    cue_id: Mapped[str] = mapped_column(ForeignKey("cues.id", ondelete="CASCADE"), index=True)
    state: Mapped[str] = mapped_column(String(16))
    note: Mapped[str] = mapped_column(String(300), default="")
    marked_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class RunEvent(Base):
    __tablename__ = "run_events"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("run_sessions.id", ondelete="CASCADE"), index=True)
    cue_id: Mapped[str | None] = mapped_column(ForeignKey("cues.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(16))
    note: Mapped[str] = mapped_column(String(400), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class AssistantDraft(Base):
    __tablename__ = "assistant_drafts"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    show_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class Record(Base):
    """v0.1.1 旧记录表；保留读取，避免升级后旧记录消失。"""

    __tablename__ = "records"
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    kind: Mapped[str] = mapped_column(String(48), index=True)
    status: Mapped[str] = mapped_column(String(16), default="ok")
    fields: Mapped[dict[str, Any]] = mapped_column(JSON)
    result: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


DB_PATH.parent.mkdir(parents=True, exist_ok=True)
engine = create_engine(f"sqlite:///{DB_PATH}", future=True, connect_args={"timeout": 12})


@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=12000")
    cursor.close()


SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, class_=Session)


def init_db() -> None:
    """空库走 Alembic；旧 v0.1.1 的 records 库先 stamp 0001 再升级。"""
    conn = sqlite3.connect(str(DB_PATH), timeout=12)
    try:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "alembic_version" in tables:
            return
    finally:
        conn.close()
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{DB_PATH}")
    if "records" in tables:
        command.stamp(cfg, "0001")
    command.upgrade(cfg, "head")


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=12, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=12000")
    return conn


def _iso(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return value.isoformat()


def _show(row: Show) -> dict[str, Any]:
    return {"id": row.id, "title": row.title, "venue": row.venue, "note": row.note,
            "created_at": _iso(row.created_at), "updated_at": _iso(row.updated_at)}


def _role(row: Role) -> dict[str, Any]:
    return {"id": row.id, "show_id": row.show_id, "code": row.code, "name": row.name,
            "color": row.color, "sort_order": row.sort_order}


def _version(row: CueSheetVersion) -> dict[str, Any]:
    return {"id": row.id, "show_id": row.show_id, "script_revision_id": row.script_revision_id,
            "version_no": row.version_no, "title": row.title, "status": row.status,
            "revision": row.revision, "note": row.note, "based_on_id": row.based_on_id,
            "created_at": _iso(row.created_at), "updated_at": _iso(row.updated_at),
            "locked_at": _iso(row.locked_at)}


def _script(row: ScriptRevision) -> dict[str, Any]:
    return {"id": row.id, "show_id": row.show_id, "label": row.label, "source_name": row.source_name,
            "source_text": row.source_text, "content_hash": row.content_hash,
            "created_at": _iso(row.created_at)}


def _cue(row: Cue) -> dict[str, Any]:
    return {"id": row.id, "version_id": row.version_id, "cue_no": row.cue_no,
            "sort_order": row.sort_order, "act": row.act, "scene": row.scene,
            "action": row.action, "role_code": row.role_code, "trigger_text": row.trigger_text,
            "location": row.location, "duration_sec": row.duration_sec, "note": row.note}


def _run(row: RunSession) -> dict[str, Any]:
    return {"id": row.id, "show_id": row.show_id, "version_id": row.version_id, "label": row.label,
            "status": row.status, "cursor": row.cursor, "revision": row.revision, "note": row.note,
            "started_at": _iso(row.started_at), "ended_at": _iso(row.ended_at)}


class SqlStore:
    # ---- read ----
    def shows(self, limit: int = 50) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            rows = db.scalars(select(Show).order_by(Show.updated_at.desc()).limit(limit)).all()
            return [_show(row) for row in rows]

    def show(self, show_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.get(Show, show_id)
            return _show(row) if row else None

    def roles(self, show_id: str) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            rows = db.scalars(select(Role).where(Role.show_id == show_id).order_by(Role.sort_order, Role.code)).all()
            return [_role(row) for row in rows]

    def scripts(self, show_id: str) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            rows = db.scalars(select(ScriptRevision).where(ScriptRevision.show_id == show_id)
                              .order_by(ScriptRevision.created_at.desc())).all()
            return [_script(row) for row in rows]

    def script(self, script_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.get(ScriptRevision, script_id)
            return _script(row) if row else None

    def versions(self, show_id: str) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            rows = db.scalars(select(CueSheetVersion).where(CueSheetVersion.show_id == show_id)
                              .order_by(CueSheetVersion.version_no.desc())).all()
            return [_version(row) for row in rows]

    def version(self, version_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.get(CueSheetVersion, version_id)
            return _version(row) if row else None

    def cues(self, version_id: str) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            rows = db.scalars(select(Cue).where(Cue.version_id == version_id)
                              .order_by(Cue.sort_order, Cue.cue_no)).all()
            return [_cue(row) for row in rows]

    def cue(self, cue_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.get(Cue, cue_id)
            return _cue(row) if row else None

    def runs(self, show_id: str | None = None, limit: int = 40) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            statement = select(RunSession).order_by(RunSession.started_at.desc()).limit(limit)
            if show_id:
                statement = statement.where(RunSession.show_id == show_id)
            rows = db.scalars(statement).all()
            return [_run(row) for row in rows]

    def run(self, run_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.get(RunSession, run_id)
            return _run(row) if row else None

    def active_run(self, show_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.scalars(select(RunSession).where(RunSession.show_id == show_id, RunSession.status == "active")
                             .order_by(RunSession.started_at.desc()).limit(1)).first()
            return _run(row) if row else None

    def marks(self, run_id: str) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            rows = db.scalars(select(RunMark).where(RunMark.session_id == run_id)
                              .order_by(RunMark.marked_at)).all()
            return [{"id": row.id, "session_id": row.session_id, "cue_id": row.cue_id,
                     "state": row.state, "note": row.note, "marked_at": _iso(row.marked_at)} for row in rows]

    def events(self, run_id: str, limit: int = 40) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            rows = db.scalars(select(RunEvent).where(RunEvent.session_id == run_id)
                              .order_by(RunEvent.created_at.desc()).limit(limit)).all()
            return [{"id": row.id, "session_id": row.session_id, "cue_id": row.cue_id,
                     "action": row.action, "note": row.note, "created_at": _iso(row.created_at)} for row in rows]

    # ---- write ----
    def create_show(self, title: str, venue: str = "", note: str = "") -> str:
        title = title.strip()
        if not title:
            raise DomainError("演出名称不能为空")
        show_id = uuid4().hex[:12]
        with SessionLocal.begin() as db:
            db.add(Show(id=show_id, title=title[:160], venue=venue.strip()[:120], note=note.strip()[:400]))
            db.flush()
            for role in ROLE_DEFAULTS:
                db.add(Role(id=f"{show_id}-{role['code']}", show_id=show_id, code=role["code"],
                            name=role["name"], color=role["color"], sort_order=role["sort_order"]))
        return show_id

    def add_script(self, show_id: str, label: str, source_name: str, text: str, content_hash: str) -> str:
        script_id = uuid4().hex[:12]
        with SessionLocal.begin() as db:
            db.add(ScriptRevision(id=script_id, show_id=show_id, label=label.strip()[:120] or "未命名剧本",
                                  source_name=source_name.strip()[:160], source_text=text,
                                  content_hash=content_hash))
        return script_id

    def create_version(self, show_id: str, script_id: str | None, title: str,
                       cues: list[dict[str, Any]], note: str = "", based_on_id: str | None = None) -> str:
        version_id = uuid4().hex[:12]
        with SessionLocal.begin() as db:
            latest = db.scalars(select(CueSheetVersion).where(CueSheetVersion.show_id == show_id)
                                .order_by(CueSheetVersion.version_no.desc()).limit(1)).first()
            version_no = (latest.version_no + 1) if latest else 1
            db.add(CueSheetVersion(id=version_id, show_id=show_id, script_revision_id=script_id,
                                   version_no=version_no, title=title.strip()[:160] or f"提示单 v{version_no}",
                                   status="draft", revision=1, note=note.strip()[:500], based_on_id=based_on_id))
            db.flush()
            for cue in cues:
                db.add(Cue(id=uuid4().hex[:16], version_id=version_id,
                           cue_no=str(cue["cue_no"])[:40], sort_order=int(cue["sort_order"]),
                           act=str(cue["act"])[:40], scene=str(cue.get("scene") or "")[:80],
                           action=str(cue["action"])[:200], role_code=str(cue["role_code"])[:16],
                           trigger_text=str(cue["trigger_text"])[:300],
                           location=str(cue.get("location") or "")[:120],
                           duration_sec=cue.get("duration_sec"),
                           note=str(cue.get("note") or "")[:300]))
        return version_id

    def clone_version(self, version_id: str, title: str = "", note: str = "") -> str:
        version = self.version(version_id)
        if version is None:
            raise DomainError("提示单版本不存在")
        cues = self.cues(version_id)
        clone = [{k: cue[k] for k in ("cue_no", "sort_order", "act", "scene", "action", "role_code",
                                       "trigger_text", "location", "duration_sec", "note")} for cue in cues]
        return self.create_version(version["show_id"], version["script_revision_id"],
                                   title or f"{version['title']} · 新草稿", clone,
                                   note or f"从 v{version['version_no']} 复制", based_on_id=version_id)

    def save_version(self, version_id: str, title: str, note: str,
                     cues: list[dict[str, Any]], base_revision: int) -> int:
        conn = _connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM cue_sheet_versions WHERE id = ?", (version_id,)).fetchone()
            if row is None:
                conn.rollback()
                raise DomainError("提示单版本不存在")
            if row["status"] != "draft":
                conn.rollback()
                raise DomainError("已锁定的提示单不能直接编辑；请先复制成新草稿")
            if int(row["revision"]) != int(base_revision):
                conn.rollback()
                raise RevisionConflict(int(row["revision"]))
            conn.execute("DELETE FROM cues WHERE version_id = ?", (version_id,))
            for cue in cues:
                conn.execute(
                    "INSERT INTO cues (id, version_id, cue_no, sort_order, act, scene, action, role_code, "
                    "trigger_text, location, duration_sec, note, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (uuid4().hex[:16], version_id, str(cue["cue_no"])[:40], int(cue["sort_order"]),
                     str(cue["act"])[:40], str(cue.get("scene") or "")[:80], str(cue["action"])[:200],
                     str(cue["role_code"])[:16], str(cue["trigger_text"])[:300],
                     str(cue.get("location") or "")[:120], cue.get("duration_sec"),
                     str(cue.get("note") or "")[:300], _db_now()),
                )
            new_revision = int(row["revision"]) + 1
            conn.execute("UPDATE cue_sheet_versions SET title=?, note=?, revision=?, updated_at=? WHERE id=?",
                         (title.strip()[:160] or row["title"], note.strip()[:500], new_revision, _db_now(), version_id))
            conn.commit()
            return new_revision
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def lock_version(self, version_id: str, base_revision: int) -> int:
        conn = _connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM cue_sheet_versions WHERE id = ?", (version_id,)).fetchone()
            if row is None:
                conn.rollback()
                raise DomainError("提示单版本不存在")
            if row["status"] != "draft":
                conn.rollback()
                raise DomainError("这个版本已经锁定")
            if int(row["revision"]) != int(base_revision):
                conn.rollback()
                raise RevisionConflict(int(row["revision"]))
            cue_rows = [dict(item) for item in conn.execute(
                "SELECT * FROM cues WHERE version_id = ? ORDER BY sort_order, cue_no", (version_id,)
            ).fetchall()]
            roles = [dict(item) for item in conn.execute(
                "SELECT * FROM roles WHERE show_id = ? ORDER BY sort_order", (row["show_id"],)
            ).fetchall()]
            issues = validate_sheet(cue_rows, roles)
            if issues:
                conn.rollback()
                raise DomainError("；".join(issue["message"] for issue in issues[:4]))
            new_revision = int(row["revision"]) + 1
            conn.execute("UPDATE cue_sheet_versions SET status='locked', revision=?, locked_at=?, updated_at=? WHERE id=?",
                         (new_revision, _db_now(), _db_now(), version_id))
            conn.commit()
            return new_revision
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def start_run(self, show_id: str, version_id: str, label: str) -> str:
        version = self.version(version_id)
        if version is None or version["show_id"] != show_id:
            raise DomainError("提示单版本不属于这个演出")
        if version["status"] != "locked":
            raise DomainError("只有已锁定的提示单才能开始走台；请先锁定版本")
        run_id = uuid4().hex[:12]
        with SessionLocal.begin() as db:
            db.add(RunSession(id=run_id, show_id=show_id, version_id=version_id,
                              label=label.strip()[:160] or "走台", status="active", cursor=0, revision=1))
            db.flush()
            db.add(RunEvent(id=uuid4().hex[:16], session_id=run_id, action="start",
                            note=f"使用 v{version['version_no']} 开始走台"))
        return run_id

    def mark_run(self, run_id: str, cue_id: str, action: str, note: str, base_revision: int) -> int:
        if action not in {"done", "skip", "note", "undo"}:
            raise DomainError("不支持的走台操作")
        conn = _connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            run = conn.execute("SELECT * FROM run_sessions WHERE id = ?", (run_id,)).fetchone()
            if run is None:
                conn.rollback()
                raise DomainError("走台场次不存在")
            if run["status"] != "active":
                conn.rollback()
                raise DomainError("这场走台已经结束，不能再标记")
            if int(run["revision"]) != int(base_revision):
                conn.rollback()
                raise RevisionConflict(int(run["revision"]))
            version = conn.execute("SELECT * FROM cue_sheet_versions WHERE id = ?", (run["version_id"],)).fetchone()
            if version is None or version["status"] != "locked":
                conn.rollback()
                raise DomainError("走台绑定的提示单版本已不可用")
            cues = conn.execute("SELECT * FROM cues WHERE version_id = ? ORDER BY sort_order, cue_no",
                                (run["version_id"],)).fetchall()
            if not cues:
                conn.rollback()
                raise DomainError("这个版本没有提示")
            if action == "undo":
                last = conn.execute("SELECT * FROM run_events WHERE session_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
                                    (run_id,)).fetchone()
                if last is None or last["action"] in {"start", "finish"}:
                    conn.rollback()
                    raise DomainError("没有可以撤销的走台操作")
                conn.execute("DELETE FROM run_events WHERE id = ?", (last["id"],))
                cursor = int(run["cursor"])
                if last["cue_id"] and last["action"] in {"done", "skip"}:
                    conn.execute("DELETE FROM run_marks WHERE session_id = ? AND cue_id = ?", (run_id, last["cue_id"]))
                    for index, cue in enumerate(cues):
                        if cue["id"] == last["cue_id"]:
                            cursor = index
                            break
                new_revision = int(run["revision"]) + 1
                conn.execute("UPDATE run_sessions SET cursor=?, revision=? WHERE id=?", (cursor, new_revision, run_id))
                conn.commit()
                return new_revision
            cursor = int(run["cursor"])
            if action in {"done", "skip"}:
                if cursor >= len(cues):
                    conn.rollback()
                    raise DomainError("所有提示都已标记；可以结束这场走台")
                current = cues[cursor]
                if current["id"] != cue_id:
                    conn.rollback()
                    raise DomainError("页面上的当前提示已经变化，请刷新后再标记")
                state = "done" if action == "done" else "skipped"
                existing = conn.execute("SELECT id FROM run_marks WHERE session_id=? AND cue_id=?",
                                        (run_id, cue_id)).fetchone()
                if existing:
                    conn.execute("UPDATE run_marks SET state=?, note=?, marked_at=? WHERE id=?",
                                 (state, note.strip()[:300], _db_now(), existing["id"]))
                else:
                    conn.execute("INSERT INTO run_marks (id, session_id, cue_id, state, note, marked_at) VALUES (?,?,?,?,?,?)",
                                 (uuid4().hex[:16], run_id, cue_id, state, note.strip()[:300], _db_now()))
                conn.execute("INSERT INTO run_events (id, session_id, cue_id, action, note, created_at) VALUES (?,?,?,?,?,?)",
                             (uuid4().hex[:16], run_id, cue_id, action, note.strip()[:400], _db_now()))
                marked = {row["cue_id"] for row in conn.execute("SELECT cue_id FROM run_marks WHERE session_id=?",
                                                                (run_id,)).fetchall()}
                next_cursor = cursor + 1
                while next_cursor < len(cues) and cues[next_cursor]["id"] in marked:
                    next_cursor += 1
                new_revision = int(run["revision"]) + 1
                conn.execute("UPDATE run_sessions SET cursor=?, revision=? WHERE id=?", (next_cursor, new_revision, run_id))
                conn.commit()
                return new_revision
            current = cues[cursor] if cursor < len(cues) else None
            conn.execute("INSERT INTO run_events (id, session_id, cue_id, action, note, created_at) VALUES (?,?,?,?,?,?)",
                         (uuid4().hex[:16], run_id, cue_id or (current["id"] if current else None),
                          "note", note.strip()[:400], _db_now()))
            new_revision = int(run["revision"]) + 1
            conn.execute("UPDATE run_sessions SET revision=? WHERE id=?", (new_revision, run_id))
            conn.commit()
            return new_revision
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def finish_run(self, run_id: str, base_revision: int, allow_pending: bool = True) -> int:
        conn = _connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            run = conn.execute("SELECT * FROM run_sessions WHERE id=?", (run_id,)).fetchone()
            if run is None:
                conn.rollback()
                raise DomainError("走台场次不存在")
            if run["status"] != "active":
                conn.rollback()
                raise DomainError("这场走台已经结束")
            if int(run["revision"]) != int(base_revision):
                conn.rollback()
                raise RevisionConflict(int(run["revision"]))
            total = conn.execute("SELECT COUNT(*) FROM cues WHERE version_id=?", (run["version_id"],)).fetchone()[0]
            marked = conn.execute("SELECT COUNT(*) FROM run_marks WHERE session_id=?", (run_id,)).fetchone()[0]
            if marked < total and not allow_pending:
                conn.rollback()
                raise DomainError(f"还有 {total - marked} 条提示未执行；确认保留未执行项后才能结束")
            new_revision = int(run["revision"]) + 1
            conn.execute("UPDATE run_sessions SET status='completed', ended_at=?, cursor=?, revision=? WHERE id=?",
                         (_db_now(), total, new_revision, run_id))
            conn.execute("INSERT INTO run_events (id, session_id, action, note, created_at) VALUES (?,?,?,?,?)",
                         (uuid4().hex[:16], run_id, "finish", f"结束，共 {total} 条，已标记 {marked} 条", _db_now()))
            conn.commit()
            return new_revision
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def add_assistant_draft(self, show_id: str | None, payload: dict[str, Any]) -> str:
        draft_id = uuid4().hex[:12]
        with SessionLocal.begin() as db:
            db.add(AssistantDraft(id=draft_id, show_id=show_id, payload=payload))
        return draft_id

    def assistant_draft(self, draft_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.get(AssistantDraft, draft_id)
            if row is None:
                return None
            return {"id": row.id, "show_id": row.show_id, "payload": row.payload, "created_at": _iso(row.created_at)}

    def legacy_records(self, limit: int = 30) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            rows = db.scalars(select(Record).order_by(Record.created_at.desc()).limit(limit)).all()
            return [{"id": r.id, "kind": r.kind, "status": r.status, "summary": r.result.get("summary", ""),
                     "created_at": _iso(r.created_at)} for r in rows]

    def legacy_record(self, record_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.get(Record, record_id)
            if row is None:
                return None
            return {"id": row.id, "kind": row.kind, "status": row.status, "fields": row.fields,
                    "result": row.result, "created_at": _iso(row.created_at)}

    # ---- AI 复核草稿 ----
    def save_review(self, version_id: str, result: dict[str, Any], review_id: str = "") -> str:
        review_id = review_id or uuid4().hex[:12]
        with SessionLocal() as db:
            if db.get(Record, review_id) is not None:
                return review_id
        fields = {"source_version_id": version_id, "revision": 1}
        with SessionLocal.begin() as db:
            db.add(Record(id=review_id, kind="cue-review", status="draft",
                          fields=fields, result=result))
        return review_id

    def get_review(self, review_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.get(Record, review_id)
            if row is None or row.kind != "cue-review":
                return None
            return {"id": row.id, "kind": row.kind, "status": row.status,
                    "fields": row.fields, "result": row.result,
                    "created_at": _iso(row.created_at)}

    def update_review(self, review_id: str, body: str, expected_revision: int, edited_at: str) -> int:
        conn = _connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT fields, result FROM records WHERE id = ?", (review_id,)).fetchone()
            if row is None:
                conn.rollback()
                raise DomainError("复核记录不存在")
            fields = dict(json.loads(row["fields"]))
            result = dict(json.loads(row["result"]))
            current = int(fields.get("revision", 1))
            if current != int(expected_revision):
                conn.rollback()
                raise RevisionConflict(current)
            result.setdefault("memo", {})["body"] = body[:6000]
            result["memo"]["edited_at"] = edited_at
            result["revision"] = current + 1
            fields["revision"] = current + 1
            conn.execute(
                "UPDATE records SET status='draft', fields=?, result=? WHERE id=?",
                (json.dumps(fields, ensure_ascii=False),
                 json.dumps(result, ensure_ascii=False), review_id),
            )
            conn.commit()
            return current + 1
        except Exception:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()


store = SqlStore()


def seed_database() -> None:
    """幂等种子：两场演出、12 条主样例、一个已结束场次和一个进行中场次。"""
    if store.shows(1):
        return
    show_id = "show-mist-harbor"
    script_text = """# 《雾港》校园版 · 围读标注
Q01 | 第一幕 | 序 | 开场灯 | 灯光 | 场记板落下 | 舞台前区 | 3
Q02 | 第一幕 | 序 | 主持人登场 | 主持 | 开场灯亮 | 上场口 | 5
Q03 | 第一幕 | 雾起 | 主角上场 | 舞台 | 主持人报幕结束 | 上场口 | 4
Q04 | 第一幕 | 雾起 | 音乐起 | 音响 | 主角站定 | 调音台 | 12
Q05 | 第一幕 | 码头 | 追光 | 灯光 | 第一句独白 | 舞台中区 | 20
Q06 | 第一幕 | 码头 | 换景 | 舞台 | 台词：我们走吧 | 舞台后区 | 15
Q07 | 第二幕 | 雷雨 | 雷声 | 音响 | 窗外闪电 | 调音台 | 6
Q08 | 第二幕 | 雷雨 | 雨声渐入 | 音响 | 雷声落下 | 调音台 | 18 | 雷雨同刻
Q09 | 第二幕 | 雷雨 | 顶光压暗 | 灯光 | 雷声落下 | 舞台中区 | 2 | 雷雨同刻
Q10 | 第二幕 | 灯塔 | 终场独白追光 | 灯光 | 最后一段独白 | 舞台前区 | 45
Q11 | 第二幕 | 谢幕 | 谢幕音乐 | 音响 | 演员鞠躬 | 调音台 | 30
Q12 | 第二幕 | 谢幕 | 散场灯 | 灯光 | 幕落 | 观众席 | 3
"""
    with SessionLocal.begin() as db:
        db.add(Show(id=show_id, title="《雾港》校园版", venue="黑匣子剧场",
                    note="两幕校园演出；11 月 30 日走台。"))
        db.flush()
        for role in ROLE_DEFAULTS:
            db.add(Role(id=f"{show_id}-{role['code']}", show_id=show_id, code=role["code"],
                        name=role["name"], color=role["color"], sort_order=role["sort_order"]))
        db.add(ScriptRevision(id="script-mist-v1", show_id=show_id, label="围读本 v1",
                              source_name="雾港_围读标注.txt", source_text=script_text,
                              content_hash=hashlib.sha256(script_text.encode()).hexdigest()))
        db.flush()
        db.add(CueSheetVersion(id="ver-mist-v1", show_id=show_id, script_revision_id="script-mist-v1",
                               version_no=1, title="首演走台版", status="locked", revision=3,
                               note="11 月 29 日带妆联排使用的锁定版本。", locked_at=_utcnow()))
        db.flush()
        cues: list[tuple[str, int, str, str, str, str, str, str, int, str]] = [
            ("Q01", 10, "第一幕", "序", "开场灯", "LX", "场记板落下", "舞台前区", 3, ""),
            ("Q02", 20, "第一幕", "序", "主持人登场", "HOST", "开场灯亮", "上场口", 5, ""),
            ("Q03", 30, "第一幕", "雾起", "主角上场", "STG", "主持人报幕结束", "上场口", 4, ""),
            ("Q04", 40, "第一幕", "雾起", "音乐起", "SND", "主角站定", "调音台", 12, ""),
            ("Q05", 50, "第一幕", "码头", "追光", "LX", "第一句独白", "舞台中区", 20, ""),
            ("Q06", 60, "第一幕", "码头", "换景", "STG", "台词：我们走吧", "舞台后区", 15, ""),
            ("Q07", 70, "第二幕", "雷雨", "雷声", "SND", "窗外闪电", "调音台", 6, ""),
            ("Q08", 80, "第二幕", "雷雨", "雨声渐入", "SND", "雷声落下", "调音台", 18, "与 Q09 同刻"),
            ("Q09", 80, "第二幕", "雷雨", "顶光压暗", "LX", "雷声落下", "舞台中区", 2, "与 Q08 同刻"),
            ("Q10", 90, "第二幕", "灯塔", "终场独白追光", "LX", "最后一段独白", "舞台前区", 45, ""),
            ("Q11", 100, "第二幕", "谢幕", "谢幕音乐", "SND", "演员鞠躬", "调音台", 30, ""),
            ("Q12", 110, "第二幕", "谢幕", "散场灯", "LX", "幕落", "观众席", 3, ""),
        ]
        for no, order, act, scene, action, cue_role, trigger, location, duration, note in cues:
            db.add(Cue(id=f"cue-v1-{no.lower()}", version_id="ver-mist-v1", cue_no=no, sort_order=order,
                       act=act, scene=scene, action=action, role_code=cue_role, trigger_text=trigger,
                       location=location, duration_sec=duration, note=note))
        db.add(CueSheetVersion(id="ver-mist-v2", show_id=show_id, script_revision_id="script-mist-v1",
                               version_no=2, title="换景前置草稿", status="draft", revision=2,
                               note="把 Q06 换景提到 Q05 追光之前；尚未锁定，不影响已结束的联排。",
                               based_on_id="ver-mist-v1"))
        db.flush()
        for no, order, act, scene, action, cue_role, trigger, location, duration, note in cues:
            if no == "Q05":
                order = 60
            elif no == "Q06":
                order = 50
            db.add(Cue(id=f"cue-v2-{no.lower()}", version_id="ver-mist-v2", cue_no=no, sort_order=order,
                       act=act, scene=scene, action=action, role_code=cue_role, trigger_text=trigger,
                       location=location, duration_sec=duration, note=note))
        db.add(RunSession(id="run-dress-1129", show_id=show_id, version_id="ver-mist-v1",
                          label="带妆联排 · 11/29", status="completed", cursor=12, revision=13,
                          note="联排已结束，绑定 v1 锁定版本。", started_at=datetime(2026, 11, 29, 18, 30),
                          ended_at=datetime(2026, 11, 29, 20, 12)))
        db.flush()
        for index, (no, _, _, _, _, _, _, _, _, _) in enumerate(cues):
            state = "skipped" if no in {"Q05", "Q06"} else "done"
            db.add(RunMark(id=f"mark-dress-{no.lower()}", session_id="run-dress-1129",
                           cue_id=f"cue-v1-{no.lower()}", state=state,
                           note="换景时间不够，跳过" if no == "Q06" else ("追光位置待修" if no == "Q05" else ""),
                           marked_at=datetime(2026, 11, 29, 18, 31 + index)))
        db.add(RunEvent(id="evt-dress-start", session_id="run-dress-1129", action="start",
                        note="使用 v1 首演走台版", created_at=datetime(2026, 11, 29, 18, 30)))
        db.add(RunEvent(id="evt-dress-finish", session_id="run-dress-1129", action="finish",
                        note="联排结束：10 执行，2 跳过", created_at=datetime(2026, 11, 29, 20, 12)))
        db.add(RunSession(id="run-today-1130", show_id=show_id, version_id="ver-mist-v1",
                          label="今日走台 · 11/30", status="active", cursor=4, revision=6,
                          note="从 Q05 追光继续。", started_at=datetime(2026, 11, 30, 9, 10)))
        db.flush()
        for index, (no, _, _, _, _, _, _, _, _, _) in enumerate(cues[:4]):
            state = "skipped" if no == "Q03" else "done"
            db.add(RunMark(id=f"mark-today-{no.lower()}", session_id="run-today-1130",
                           cue_id=f"cue-v1-{no.lower()}", state=state,
                           note="演员未就位，跳过" if no == "Q03" else "",
                           marked_at=datetime(2026, 11, 30, 9, 11 + index)))
        db.add(RunEvent(id="evt-today-start", session_id="run-today-1130", action="start",
                        note="使用 v1 首演走台版", created_at=datetime(2026, 11, 30, 9, 10)))
        for index, no in enumerate(("Q01", "Q02", "Q03", "Q04")):
            db.add(RunEvent(id=f"evt-today-{no.lower()}", session_id="run-today-1130",
                            cue_id=f"cue-v1-{no.lower()}", action="skip" if no == "Q03" else "done",
                            note="演员未就位，跳过" if no == "Q03" else "",
                            created_at=datetime(2026, 11, 30, 9, 11 + index)))

        show2 = "show-night-flight"
        script2 = """# 《夜航》读剧会
N01 | 第一幕 | 开场 | 开场灯 | 灯光 | 场记板落下 | 黑匣子中央 | 3
N02 | 第一幕 | 读剧 | 读剧人上场 | 舞台 | 主持人报幕 | 上场口 | 4
N03 | 第一幕 | 读剧 | 环境声 | 音响 | 读剧人坐下 | 调音台 | 10
N04 | 第二幕 | 独白 | 追光 | 灯光 | 独白开始 | 舞台前区 | 20
N05 | 第二幕 | 谢幕 | 谢幕音乐 | 音响 | 演员鞠躬 | 调音台 | 20
N06 | 第二幕 | 谢幕 | 散场灯 | 灯光 | 幕落 | 观众席 | 3
"""
        db.add(Show(id=show2, title="《夜航》读剧会", venue="小剧场",
                    note="六条提示的读剧会，用于多演出切换。"))
        db.flush()
        for role in ROLE_DEFAULTS:
            db.add(Role(id=f"{show2}-{role['code']}", show_id=show2, code=role["code"],
                        name=role["name"], color=role["color"], sort_order=role["sort_order"]))
        db.add(ScriptRevision(id="script-night-v1", show_id=show2, label="读剧会标注",
                              source_name="夜航_标注.txt", source_text=script2,
                              content_hash=hashlib.sha256(script2.encode()).hexdigest()))
        db.flush()
        db.add(CueSheetVersion(id="ver-night-v1", show_id=show2, script_revision_id="script-night-v1",
                               version_no=1, title="读剧会提示单", status="locked", revision=1,
                               note="读剧会锁定版。", locked_at=_utcnow()))
        db.flush()
        cues2: list[tuple[str, int, str, str, str, str, str, str, int]] = [
            ("N01", 10, "第一幕", "开场", "开场灯", "LX", "场记板落下", "黑匣子中央", 3),
            ("N02", 20, "第一幕", "读剧", "读剧人上场", "STG", "主持人报幕", "上场口", 4),
            ("N03", 30, "第一幕", "读剧", "环境声", "SND", "读剧人坐下", "调音台", 10),
            ("N04", 40, "第二幕", "独白", "追光", "LX", "独白开始", "舞台前区", 20),
            ("N05", 50, "第二幕", "谢幕", "谢幕音乐", "SND", "演员鞠躬", "调音台", 20),
            ("N06", 60, "第二幕", "谢幕", "散场灯", "LX", "幕落", "观众席", 3),
        ]
        for no, order, act, scene, action, cue_role, trigger, location, duration in cues2:
            db.add(Cue(id=f"cue-night-{no.lower()}", version_id="ver-night-v1", cue_no=no, sort_order=order,
                       act=act, scene=scene, action=action, role_code=cue_role, trigger_text=trigger,
                       location=location, duration_sec=duration))
