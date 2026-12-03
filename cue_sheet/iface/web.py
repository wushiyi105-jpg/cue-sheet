"""FastAPI + Jinja 页面装配。路由只做参数装配，业务规则在 domain/app。"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from cue_sheet.adapters.db import init_db, seed_database, store
from cue_sheet.adapters.model_api import OpenAICompatibleClient
from cue_sheet.app import review_task
from cue_sheet.app.assistant import generate_cue_draft
from cue_sheet.app.review import review_markdown
from cue_sheet.app.service import (
    dashboard,
    role_view,
    run_view,
    show_cards,
    show_detail,
    showcase_data,
    version_view,
)
from cue_sheet.domain.errors import DomainError, RevisionConflict
from cue_sheet.domain.exports import role_csv, role_md, run_csv, run_md, version_csv, version_md
from cue_sheet.domain.script import parse_script
from cue_sheet.domain.sequence import normalize_cues
from cue_sheet.iface.config import PRODUCT
from cue_sheet.iface.settings_store import SettingsError, SettingsStore
from cue_sheet.ports.model_client import ModelClient, ModelError

ROOT = Path(__file__).resolve().parents[2]
SETTINGS_PATH = Path(os.getenv("CUE_SHEET_SETTINGS", str(ROOT / "data" / "settings.json")))
SLUG = PRODUCT["slug"]
settings_store = SettingsStore(SETTINGS_PATH, default_unit="条")
TEMPLATES = Jinja2Templates(directory=str(ROOT / "templates"))
TEMPLATES.env.globals["config_fingerprint"] = (
    lambda: review_task.config_fingerprint(settings_store.ai_config() or {})
)
TEMPLATES.env.globals["current_destination"] = lambda: review_task.destination_label(settings_store.ai_config() or {})
TEMPLATES.env.globals["current_model"] = lambda: (settings_store.ai_config() or {}).get("model", "")
TEMPLATES.env.globals["p"] = PRODUCT
try:
    _dist_version = __import__("importlib.metadata", fromlist=["version"]).version
    PRODUCT["version"] = _dist_version(PRODUCT.get("slug") or PRODUCT["name"].lower())
except Exception:
    pass


def _dt(value: Any) -> str:
    if not value:
        return ""
    return str(value)[:16].replace("T", " ")


TEMPLATES.env.filters["dt"] = _dt


def _role_color(code: str, roles: list[dict[str, Any]]) -> str:
    for role in roles or []:
        if str(role.get("code")) == str(code):
            return str(role.get("color") or PRODUCT["theme"]["accent"])
    return PRODUCT["theme"]["accent"]


TEMPLATES.env.filters["role_color"] = _role_color

app = FastAPI(title=PRODUCT["name"])
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")
init_db()
seed_database()


def page(request: Request, name: str, status_code: int = 200, **context: Any) -> HTMLResponse:
    return TEMPLATES.TemplateResponse(request, name, {"p": PRODUCT, **context}, status_code=status_code)


def _not_found(request: Request, message: str = "页面或对象不存在") -> HTMLResponse:
    return page(request, "not_found.html", message=message, status_code=404)


def _version_or_404(version_id: str) -> dict[str, Any]:
    version = store.version(version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="提示单版本不存在")
    return version


def _show_or_404(show_id: str) -> dict[str, Any]:
    show = store.show(show_id)
    if show is None:
        raise HTTPException(status_code=404, detail="演出不存在")
    return show


def _run_or_404(run_id: str) -> dict[str, Any]:
    run = store.run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="走台场次不存在")
    return run


def _review_view(request: Request, view: dict[str, Any] | None, review: dict[str, Any] | None,
                 error: str = "", saved: bool = False, status_code: int = 200) -> HTMLResponse:
    return TEMPLATES.TemplateResponse(request, "review.html", {
        "view": view, "review": review, "ai": settings_store.ai_view(),
        "error": error, "saved": saved,
        "destination": review_task.destination_label(settings_store.ai_config() or {}),
    }, status_code=status_code)


def _version_token(view: dict[str, Any]) -> str:
    return str(view.get("updated_at") or view.get("revision") or view.get("id") or "")


def _drive_task(state: dict[str, Any], view: dict[str, Any], config: dict[str, str]) -> dict[str, Any]:
    state = review_task.drive(state, view, build_model_client(config), config,
                              lambda st, expected: review_task.save_task(st, expected))
    expected = int(state["version"])
    state["version"] = expected + 1
    review_task.save_task(state, expected)
    return state


def load_settings() -> dict[str, Any]:
    return settings_store.read()


def build_model_client(config: dict[str, str]) -> ModelClient:
    return OpenAICompatibleClient(
        config["base_url"], config["model"], config["api_key"],
        ROOT / "prompts" / "cue-sheet_extract.md",
    )


def _cue_rows(form: Any, roles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    names = ["cue_no", "sort_order", "act", "scene", "action", "role_code",
             "trigger_text", "location", "duration_sec", "note"]
    columns = {name: form.getlist(name) for name in names}
    count = max((len(values) for values in columns.values()), default=0)
    rows: list[dict[str, Any]] = []
    for index in range(count):
        row = {name: (columns[name][index] if index < len(columns[name]) else "") for name in names}
        if not any(str(row[name]).strip() for name in ("cue_no", "act", "action", "trigger_text", "role_code")):
            continue
        rows.append(row)
    return normalize_cues(rows, roles)


def _safe_filename(name: str, suffix: str) -> str:
    cleaned = "".join(ch for ch in name if ch not in '\\/:*?"<>|\r\n')[:60].strip() or "cue-sheet"
    return f"{cleaned}{suffix}"


def _attachment(content: str, media_type: str, filename: str) -> Response:
    return Response(
        content=content.encode("utf-8"), media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@app.get("/", response_class=HTMLResponse)
def landing(request: Request):
    data = showcase_data()
    return page(request, "landing.html", **data)


@app.get("/app", response_class=HTMLResponse)
def workbench(request: Request, show: str = "", error: str = ""):
    data = dashboard(show or None)
    if data.get("run"):
        data["run_data"] = run_view(data["run"]["id"])
    elif data.get("version"):
        data["version_data"] = version_view(data["version"]["id"])
    return page(request, "workbench.html", error=error, **data)


@app.get("/app/shows", response_class=HTMLResponse)
def shows_page(request: Request):
    return page(request, "shows.html", shows=show_cards())


@app.get("/app/shows/new", response_class=HTMLResponse)
def show_new(request: Request):
    return page(request, "show_new.html", error="")


@app.post("/app/shows/new")
def show_create(request: Request, title: str = Form(""), venue: str = Form(""), note: str = Form("")):
    try:
        show_id = store.create_show(title, venue, note)
    except DomainError as exc:
        return page(request, "show_new.html", error=str(exc), title=title, venue=venue, note=note, status_code=400)
    return RedirectResponse(f"/app/shows/{show_id}?created=1", status_code=303)


@app.get("/app/shows/{show_id}", response_class=HTMLResponse)
def show_page(request: Request, show_id: str, created: int = 0):
    data = show_detail(show_id)
    return page(request, "show.html", created=bool(created), **data)


@app.get("/app/shows/{show_id}/script", response_class=HTMLResponse)
def script_page(request: Request, show_id: str, draft: str = "", demo: int = 0):
    show = _show_or_404(show_id)
    roles = store.roles(show_id)
    text = ""
    candidates: list[dict[str, Any]] = []
    draft_id = ""
    draft_row = None
    if draft:
        draft_row = store.assistant_draft(draft)
        if draft_row:
            draft_id = draft
            text = str(draft_row["payload"].get("script_text") or "")
            candidates = list(draft_row["payload"].get("cues") or [])
    if not text:
        scripts = store.scripts(show_id)
        text = scripts[0]["source_text"] if scripts else PRODUCT["sample_script"]
    if demo:
        text = PRODUCT["sample_script"]
    return page(request, "script.html", show=show, roles=roles, text=text, candidates=candidates,
                draft_id=draft_id, draft=draft_row, error="")


@app.post("/app/shows/{show_id}/script", response_class=HTMLResponse)
async def script_import(request: Request, show_id: str):
    show = _show_or_404(show_id)
    roles = store.roles(show_id)
    form = await request.form()
    text = str(form.get("text") or "")
    label = str(form.get("label") or "剧本导入")
    source_name = str(form.get("source_name") or "")
    action = str(form.get("action") or "import")
    draft_id = str(form.get("draft_id") or "")
    candidates: list[dict[str, Any]] = []
    draft_row = store.assistant_draft(draft_id) if draft_id else None
    try:
        candidates = parse_script(text)
        normalized = normalize_cues(candidates, roles)
    except DomainError as exc:
        return page(request, "script.html", show=show, roles=roles, text=text, candidates=candidates,
                    draft_id=draft_id, draft=draft_row, error=str(exc), label=label,
                    source_name=source_name, status_code=400)
    if action == "preview":
        return page(request, "script.html", show=show, roles=roles, text=text, candidates=normalized,
                    draft_id=draft_id, draft=draft_row, error="", label=label, source_name=source_name,
                    previewed=True)
    script_id = store.add_script(show_id, label, source_name, text,
                                 __import__("hashlib").sha256(text.encode("utf-8")).hexdigest())
    version_id = store.create_version(show_id, script_id, f"{label} · 提示单",
                                     normalized, note="从剧本标注导入，待人工核对岗位和顺序")
    return RedirectResponse(f"/app/shows/{show_id}/versions/{version_id}?created=1", status_code=303)


@app.get("/app/shows/{show_id}/versions/{version_id}.csv")
def version_csv_download(show_id: str, version_id: str):
    data = version_view(version_id)
    if data["version"]["show_id"] != show_id:
        raise HTTPException(status_code=404)
    content = version_csv(data["version"], data["cues"], data["roles"])
    return _attachment(content, "text/csv; charset=utf-8", _safe_filename(f"{data['show']['title']}-v{data['version']['version_no']}", ".csv"))


@app.get("/app/shows/{show_id}/versions/{version_id}.md")
def version_md_download(show_id: str, version_id: str):
    data = version_view(version_id)
    if data["version"]["show_id"] != show_id:
        raise HTTPException(status_code=404)
    return _attachment(version_md(data["show"], data["version"], data["cues"], data["roles"]),
                       "text/markdown; charset=utf-8",
                       _safe_filename(f"{data['show']['title']}-v{data['version']['version_no']}", ".md"))


@app.get("/app/shows/{show_id}/versions/{version_id}/roles/{code}.csv")
def role_csv_download(show_id: str, version_id: str, code: str):
    data = role_view(version_id, code)
    if data["version"]["show_id"] != show_id:
        raise HTTPException(status_code=404)
    return _attachment(role_csv(data["role"], data["role_cues"]), "text/csv; charset=utf-8",
                       _safe_filename(f"{data['show']['title']}-{data['role']['name']}-v{data['version']['version_no']}", ".csv"))


@app.get("/app/shows/{show_id}/versions/{version_id}/roles/{code}.md")
def role_md_download(show_id: str, version_id: str, code: str):
    data = role_view(version_id, code)
    if data["version"]["show_id"] != show_id:
        raise HTTPException(status_code=404)
    return _attachment(role_md(data["show"], data["version"], data["role"], data["role_cues"]),
                       "text/markdown; charset=utf-8",
                       _safe_filename(f"{data['show']['title']}-{data['role']['name']}-v{data['version']['version_no']}", ".md"))


@app.get("/app/runs/{run_id}.csv")
def run_csv_download(run_id: str):
    _run_or_404(run_id)
    data = run_view(run_id)
    content = run_csv(data["run"], data["cues"], data["marks"], data["roles"])
    return _attachment(content, "text/csv; charset=utf-8", _safe_filename(data["run"]["label"], ".csv"))


@app.get("/app/runs/{run_id}.md")
def run_md_download(run_id: str):
    _run_or_404(run_id)
    data = run_view(run_id)
    return _attachment(run_md(data["show"], data["version"], data["run"], data["cues"], data["marks"], data["roles"]),
                       "text/markdown; charset=utf-8", _safe_filename(data["run"]["label"], ".md"))


@app.get("/app/shows/{show_id}/versions/{version_id}", response_class=HTMLResponse)
def version_page(request: Request, show_id: str, version_id: str, created: int = 0, saved: int = 0, locked: int = 0):
    version = _version_or_404(version_id)
    if version["show_id"] != show_id:
        return _not_found(request, "版本不属于这个演出")
    data = version_view(version_id)
    return page(request, "version.html", created=bool(created), saved=bool(saved), locked=bool(locked),
                error="", conflict=False, base_revision=version["revision"], **data)


@app.post("/app/shows/{show_id}/versions/{version_id}", response_class=HTMLResponse)
async def version_save(request: Request, show_id: str, version_id: str):
    version = _version_or_404(version_id)
    if version["show_id"] != show_id:
        return _not_found(request, "版本不属于这个演出")
    roles = store.roles(show_id)
    form = await request.form()
    base_revision = int(str(form.get("base_revision") or version["revision"]))
    title = str(form.get("title") or version["title"])
    note = str(form.get("version_note") or form.get("note") or "")
    try:
        rows = _cue_rows(form, roles)
        store.save_version(version_id, title, note, rows, base_revision)
    except RevisionConflict as exc:
        data = version_view(version_id)
        return page(request, "version.html", created=False, saved=False, locked=False,
                    error=str(exc), conflict=True, base_revision=exc.current,
                    submitted_rows=rows if "rows" in locals() else [], **data, status_code=409)
    except DomainError as exc:
        data = version_view(version_id)
        return page(request, "version.html", created=False, saved=False, locked=False,
                    error=str(exc), conflict=False, base_revision=version["revision"], **data, status_code=400)
    return RedirectResponse(f"/app/shows/{show_id}/versions/{version_id}?saved=1", status_code=303)


@app.post("/app/shows/{show_id}/versions/{version_id}/lock", response_class=HTMLResponse)
def version_lock(request: Request, show_id: str, version_id: str, base_revision: int = Form(...)):
    version = _version_or_404(version_id)
    if version["show_id"] != show_id:
        return _not_found(request, "版本不属于这个演出")
    try:
        store.lock_version(version_id, base_revision)
    except RevisionConflict as exc:
        data = version_view(version_id)
        return page(request, "version.html", created=False, saved=False, locked=False,
                    error=str(exc), conflict=True, base_revision=exc.current, **data, status_code=409)
    except DomainError as exc:
        data = version_view(version_id)
        return page(request, "version.html", created=False, saved=False, locked=False,
                    error=str(exc), conflict=False, base_revision=version["revision"], **data, status_code=400)
    return RedirectResponse(f"/app/shows/{show_id}/versions/{version_id}?locked=1", status_code=303)


@app.post("/app/shows/{show_id}/versions/{version_id}/clone")
def version_clone(show_id: str, version_id: str):
    version = _version_or_404(version_id)
    if version["show_id"] != show_id:
        raise HTTPException(status_code=404, detail="版本不属于这个演出")
    try:
        new_id = store.clone_version(version_id)
    except DomainError as exc:
        return RedirectResponse(f"/app/shows/{show_id}/versions/{version_id}?error={quote(str(exc))}", status_code=303)
    return RedirectResponse(f"/app/shows/{show_id}/versions/{new_id}?created=1", status_code=303)


@app.post("/app/shows/{show_id}/versions/{version_id}/start", response_class=HTMLResponse)
def version_start(request: Request, show_id: str, version_id: str, label: str = Form("")):
    version = _version_or_404(version_id)
    if version["show_id"] != show_id:
        raise HTTPException(status_code=404, detail="版本不属于这个演出")
    try:
        run_id = store.start_run(show_id, version_id, label or "走台")
    except DomainError as exc:
        data = version_view(version_id)
        return page(request, "version.html", created=False, saved=False, locked=False,
                    error=str(exc), conflict=False, base_revision=version["revision"], **data, status_code=400)
    return RedirectResponse(f"/app/runs/{run_id}", status_code=303)


@app.get("/app/shows/{show_id}/versions/{version_id}/review", response_class=HTMLResponse)
def review_consent(request: Request, show_id: str, version_id: str):
    version = _version_or_404(version_id)
    if version["show_id"] != show_id:
        return _not_found(request, "版本不属于这个演出")
    view = version_view(version_id)
    return _review_view(request, view, None)


@app.post("/app/shows/{show_id}/versions/{version_id}/review")
def review_run(request: Request, show_id: str, version_id: str, confirm_send: str = Form(""), config_fingerprint: str = Form("")):
    version = _version_or_404(version_id)
    if version["show_id"] != show_id:
        return _not_found(request, "版本不属于这个演出")
    view = version_view(version_id)
    if confirm_send != "1":
        return _review_view(request, view, None, error="请先勾选确认发送范围，再让模型复核。", status_code=400)
    config = settings_store.ai_config()
    if config is None or config_fingerprint != review_task.config_fingerprint(config):
        return PlainTextResponse("确认页已过期；请重新打开确认页后再发送。", status_code=409)
    if config is None:
        return _review_view(
            request, view, None,
            error="尚未保存完整的 Base URL、模型名和 Key；请先到模型设置，或继续手工核对。",
        )
    view = version_view(version_id)
    token = str(version.get("revision") or "")
    state = review_task.new_task({"id": version_id, "created_at": token}, config,
                                 f"review:{version_id}:{token}", token)
    state, _created = review_task.create_task(state)
    if state["status"] == "done" and state.get("review_id"):
        return RedirectResponse(f"/app/reviews/{state['review_id']}", status_code=303)
    state = _drive_task(state, view, config)
    if state["status"] == "done":
        review_id = store.save_review(version_id, state["result"], f"review-{state['task_id']}")
        expected = int(state["version"])
        state["version"] = expected + 1
        state["review_id"] = review_id
        review_task.save_task(state, expected)
        return RedirectResponse(f"/app/reviews/{review_id}", status_code=303)
    return RedirectResponse(f"/app/review-tasks/{state['task_id']}", status_code=303)


@app.get("/app/review-tasks/{task_id}", response_class=HTMLResponse)
def review_task_page(request: Request, task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return _not_found(request, "找不到这个复核任务。")
    return TEMPLATES.TemplateResponse(request, "review_task.html", {
        "task": state, "view": version_view(str(state.get("run_id", ""))),
        "ai": settings_store.ai_view(), "error": "",
        "destination": state.get("destination", ""),
    })

@app.post("/app/review-tasks/{task_id}/advance")
def review_task_advance(request: Request, task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app", status_code=303)
    version = _version_or_404(str(state.get("run_id", "")))
    view = version_view(str(state.get("run_id", "")))
    config = settings_store.ai_config()
    if config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["status"] in ("done", "cancelled"):
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["source_version"] != _version_token(version):
        expected = int(state["version"])
        state["version"] = expected + 1
        state["status"] = "stale"
        state["last_error"] = "源版本在任务开始后发生变化；请重新发起复核"
        review_task.save_task(state, expected)
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["status"] in ("paused", "failed"):
        expected = int(state["version"])
        state["version"] = expected + 1
        state["status"] = "running"
        state["last_error"] = ""
        state["deadline_at"] = (datetime.now(timezone.utc) + review_task.TASK_TTL).isoformat()
        review_task.save_task(state, expected)
    state = _drive_task(state, view, config)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)

@app.post("/app/review-tasks/{task_id}/cancel")
def review_task_cancel(request: Request, task_id: str):
    state = review_task.get_task(task_id)
    if state is not None:
        try:
            review_task.cancel_task(state, int(state["version"]))
        except review_task.TaskConflict:
            pass
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)

@app.post("/app/review-tasks/{task_id}/resume")
def review_task_resume(request: Request, task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app", status_code=303)
    config = settings_store.ai_config()
    if config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if review_task.config_fingerprint(config) != state["config_fingerprint"]:
        return TEMPLATES.TemplateResponse(request, "review_task.html", {
            "task": state, "view": version_view(str(state.get("run_id", ""))),
            "ai": settings_store.ai_view(),
            "error": "模型目的地或模型名已改变；请确认新目的地后再继续。",
            "destination": state.get("destination", ""),
        }, status_code=409)
    expected = int(state["version"])
    state["version"] = expected + 1
    state["status"] = "running"
    state["last_error"] = ""
    state["deadline_at"] = (datetime.now(timezone.utc) + review_task.TASK_TTL).isoformat()
    review_task.save_task(state, expected)
    view = version_view(str(state.get("run_id", "")))
    if view is not None:
        state = _drive_task(state, view, config)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)

@app.post("/app/review-tasks/{task_id}/reconfirm")
def review_task_reconfirm(request: Request, task_id: str, config_fingerprint: str = Form("")):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app", status_code=303)
    config = settings_store.ai_config()
    if config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    state["config_fingerprint"] = review_task.config_fingerprint(config)
    state["destination"] = review_task.destination_label(config)
    state["model_label"] = config["model"]
    if state["status"] != "config_changed":
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if config_fingerprint != review_task.config_fingerprint(config):
        return PlainTextResponse("确认页已过期；请重新打开任务页后再确认。", status_code=409)
    expected = int(state["version"])
    state["version"] = expected + 1
    state["status"] = "running"
    state["last_error"] = ""
    state["deadline_at"] = (datetime.now(timezone.utc) + review_task.TASK_TTL).isoformat()
    review_task.save_task(state, expected)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.get("/app/reviews/{review_id}.md", response_class=PlainTextResponse)
def review_export_md(review_id: str):
    review = store.get_review(review_id)
    if review is None:
        return PlainTextResponse("AI 复核记录不存在", status_code=404)
    return PlainTextResponse(
        review_markdown(review), media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{review_id}.md"'})


@app.get("/app/reviews/{review_id}", response_class=HTMLResponse)
def review_detail(request: Request, review_id: str, saved: int = 0):
    review = store.get_review(review_id)
    if review is None:
        return PlainTextResponse("AI 复核记录不存在", status_code=404)
    version_id = str(review["result"].get("source_version_id", ""))
    view = version_view(version_id) if version_id else None
    return _review_view(request, view, review, saved=bool(saved))


@app.post("/app/reviews/{review_id}/memo")
def review_save_memo(request: Request, review_id: str,
                     memo_body: str = Form(""), expected_revision: int = Form(...)):
    review = store.get_review(review_id)
    if review is None:
        return PlainTextResponse("AI 复核记录不存在", status_code=404)
    body = memo_body.strip()
    if not body:
        return PlainTextResponse("处置备忘录不能为空", status_code=400)
    edited_at = datetime.now(timezone.utc).isoformat()
    try:
        store.update_review(review_id, body, expected_revision, edited_at)
    except RevisionConflict as exc:
        current = store.get_review(review_id)
        if current is None:
            return PlainTextResponse("AI 复核记录不存在", status_code=404)
        current["result"]["memo"]["body"] = body[:6000]
        version_id = str(current["result"].get("source_version_id", ""))
        view = version_view(version_id) if version_id else None
        return _review_view(
            request, view, current,
            error=f"{exc}；你刚才的编辑已保留，可直接再次保存。", status_code=409,
        )
    return RedirectResponse(f"/app/reviews/{review_id}?saved=1", status_code=303)


@app.get("/app/runs", response_class=HTMLResponse)
def runs_page(request: Request):
    runs = store.runs()
    enriched = []
    for run in runs:
        show = store.show(run["show_id"])
        version = store.version(run["version_id"])
        enriched.append({**run, "show_title": show["title"] if show else "", "version_no": version["version_no"] if version else ""})
    return page(request, "runs.html", runs=enriched)


@app.get("/app/runs/{run_id}", response_class=HTMLResponse)
def run_page(request: Request, run_id: str, error: str = ""):
    _run_or_404(run_id)
    data = run_view(run_id)
    return page(request, "run.html", error=error, data=data, conflict=False, **data)


@app.post("/app/runs/{run_id}/mark", response_class=HTMLResponse)
async def run_mark(request: Request, run_id: str):
    _run_or_404(run_id)
    form = await request.form()
    action = str(form.get("action") or "done")
    cue_id = str(form.get("cue_id") or "")
    note = str(form.get("note") or "")
    base_revision = int(str(form.get("revision") or "0"))
    try:
        store.mark_run(run_id, cue_id, action, note, base_revision)
    except RevisionConflict as exc:
        data = run_view(run_id)
        return page(request, "run.html", error=str(exc), conflict=True, data=data, **data, status_code=409)
    except DomainError as exc:
        data = run_view(run_id)
        return page(request, "run.html", error=str(exc), conflict=False, data=data, **data, status_code=400)
    return RedirectResponse(f"/app/runs/{run_id}", status_code=303)


@app.post("/app/runs/{run_id}/finish", response_class=HTMLResponse)
def run_finish(request: Request, run_id: str, revision: int = Form(...), allow_pending: str = Form("")):
    _run_or_404(run_id)
    try:
        store.finish_run(run_id, revision, allow_pending == "1")
    except RevisionConflict as exc:
        data = run_view(run_id)
        return page(request, "run.html", error=str(exc), conflict=True, data=data, **data, status_code=409)
    except DomainError as exc:
        data = run_view(run_id)
        return page(request, "run.html", error=str(exc), conflict=False, data=data, **data, status_code=400)
    return RedirectResponse(f"/app/runs/{run_id}", status_code=303)


@app.get("/app/shows/{show_id}/versions/{version_id}/roles", response_class=HTMLResponse)
def roles_page(request: Request, show_id: str, version_id: str):
    version = _version_or_404(version_id)
    if version["show_id"] != show_id:
        return _not_found(request, "版本不属于这个演出")
    return page(request, "roles.html", **version_view(version_id))


@app.get("/app/shows/{show_id}/versions/{version_id}/roles/{code}", response_class=HTMLResponse)
def role_page(request: Request, show_id: str, version_id: str, code: str):
    version = _version_or_404(version_id)
    if version["show_id"] != show_id:
        return _not_found(request, "版本不属于这个演出")
    try:
        return page(request, "role.html", **role_view(version_id, code))
    except DomainError as exc:
        return _not_found(request, str(exc))


@app.get("/app/assistant", response_class=HTMLResponse)
def assistant_page(request: Request, show: str = "", draft: str = ""):
    data = store.assistant_draft(draft) if draft else None
    selected = show or (store.shows(1)[0]["id"] if store.shows(1) else "")
    return page(request, "assistant.html", shows=show_cards(), selected_show=selected,
                text=str(data["payload"].get("script_text") if data else ""),
                draft=data, draft_id=draft, error="", ai=settings_store.ai_view())


@app.post("/app/assistant", response_class=HTMLResponse)
def assistant_run(request: Request, text: str = Form(""), show_id: str = Form("")):
    ai = settings_store.ai_view()
    shows = show_cards()
    try:
        if not show_id:
            raise DomainError("先选择一个演出")
        _show_or_404(show_id)
        config = settings_store.ai_config()
        if config is None:
            raise SettingsError("尚未保存完整的 Base URL、模型名和 Key")
        draft = generate_cue_draft(text, build_model_client(config), config["model"])
        payload = {**draft, "show_id": show_id, "model": config["model"]}
        draft_id = store.add_assistant_draft(show_id, payload)
    except (SettingsError, ModelError, DomainError) as exc:
        message = exc.message if isinstance(exc, ModelError) else str(exc)
        return page(request, "assistant.html", shows=shows, selected_show=show_id, text=text,
                    draft=None, draft_id="", error=message, ai=ai, status_code=400)
    return page(request, "assistant.html", shows=shows, selected_show=show_id, text=text,
                draft=payload, draft_id=draft_id, error="", ai=ai)


@app.get("/app/me", response_class=HTMLResponse)
def me(request: Request):
    return page(request, "me.html", settings=load_settings())


@app.get("/app/settings", response_class=HTMLResponse)
def settings_page(request: Request):
    return page(request, "settings.html", settings=load_settings(), ai=settings_store.ai_view())


@app.post("/app/settings")
def save_profile(display_name: str = Form("本机用户"), unit: str = Form("条")):
    settings_store.save_profile(display_name, unit)
    return RedirectResponse("/app/settings?saved=1", status_code=303)


@app.get("/app/settings/ai", response_class=HTMLResponse)
def ai_settings_page(request: Request, saved: int = 0):
    return page(request, "settings_ai.html", ai=settings_store.ai_view(), error="", saved=bool(saved))


@app.post("/app/settings/ai")
def save_ai(base_url: str = Form(""), model: str = Form(""), api_key: str = Form("")):
    settings_store.save_ai(base_url, model, api_key)
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.post("/app/settings/ai/test", response_class=HTMLResponse)
def test_ai(request: Request):
    config = settings_store.ai_config()
    if config is None:
        return page(request, "settings_ai.html", ai=settings_store.ai_view(),
                    error="先保存 Base URL、模型名和 Key，再测试", saved=False, status_code=400)
    try:
        build_model_client(config).test_connection()
    except (ModelError, SettingsError) as exc:
        message = exc.message if isinstance(exc, ModelError) else str(exc)
        settings_store.mark_test(False, message)
        return page(request, "settings_ai.html", ai=settings_store.ai_view(), error=message, saved=False, status_code=400)
    settings_store.mark_test(True)
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.post("/app/settings/ai/delete-key")
def delete_ai_key():
    settings_store.delete_key()
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.get("/app/records", response_class=HTMLResponse)
def legacy_list(request: Request):
    return page(request, "legacy_list.html", records=store.legacy_records())


@app.get("/app/records/{record_id}", response_class=HTMLResponse)
def legacy_detail(request: Request, record_id: str):
    record = store.legacy_record(record_id)
    if record is None:
        return _not_found(request, "旧记录不存在")
    return page(request, "legacy_record.html", rec=record)


@app.get("/help", response_class=HTMLResponse)
def help_page(request: Request):
    return page(request, "help.html")


@app.get("/health")
def health():
    return {"status": "ok", "version": PRODUCT["version"], "shows": len(store.shows()),
            "active_runs": sum(1 for run in store.runs(limit=1000) if run["status"] == "active")}


@app.exception_handler(404)
async def not_found_handler(request: Request, exc: HTTPException):
    return _not_found(request, str(exc.detail) if exc.detail else "页面不存在")


@app.exception_handler(500)
async def server_error_handler(request: Request, exc: Exception):
    return page(request, "error.html", message="服务暂时出错；数据没有被写入。请刷新或查看帮助页。", status_code=500)
