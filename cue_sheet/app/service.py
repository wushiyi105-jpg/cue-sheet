"""应用用例：把演出、版本、走台和岗位单组装成页面可直接使用的数据。"""
from __future__ import annotations

from collections import Counter
from typing import Any

from cue_sheet.adapters.db import store
from cue_sheet.domain.errors import DomainError
from cue_sheet.domain.sequence import group_label, role_name, simultaneous_groups, validate_sheet


def _show_or_error(show_id: str) -> dict[str, Any]:
    show = store.show(show_id)
    if show is None:
        raise DomainError("演出不存在")
    return show


def current_show(show_id: str | None = None) -> dict[str, Any] | None:
    shows = store.shows()
    if not shows:
        return None
    if show_id:
        for show in shows:
            if show["id"] == show_id:
                return show
    for show in shows:
        if store.active_run(show["id"]):
            return show
    return shows[0]


def show_cards() -> list[dict[str, Any]]:
    cards = []
    for show in store.shows():
        active = store.active_run(show["id"])
        versions = store.versions(show["id"])
        locked = [v for v in versions if v["status"] == "locked"]
        draft = [v for v in versions if v["status"] == "draft"]
        cards.append({
            **show,
            "active_run": active,
            "versions": len(versions),
            "locked": len(locked),
            "drafts": len(draft),
            "latest_version": versions[0] if versions else None,
        })
    return cards


def dashboard(show_id: str | None = None) -> dict[str, Any]:
    shows = show_cards()
    show = current_show(show_id)
    if show is None:
        return {"shows": shows, "show": None, "run": None, "version": None, "cues": [], "roles": []}
    active = store.active_run(show["id"])
    versions = store.versions(show["id"])
    version = None
    if active:
        version = store.version(active["version_id"])
    if version is None:
        version = next((v for v in versions if v["status"] == "locked"), versions[0] if versions else None)
    cues = store.cues(version["id"]) if version else []
    roles = store.roles(show["id"])
    return {"shows": shows, "show": show, "run": active, "version": version, "cues": cues, "roles": roles,
            "progress": _progress(cues, store.marks(active["id"]) if active else [])}


def show_detail(show_id: str) -> dict[str, Any]:
    show = _show_or_error(show_id)
    versions = []
    for version in store.versions(show_id):
        cues = store.cues(version["id"])
        versions.append({**version, "cue_count": len(cues), "issues": validate_sheet(cues, store.roles(show_id))})
    return {
        "show": show,
        "roles": store.roles(show_id),
        "versions": versions,
        "scripts": store.scripts(show_id),
        "runs": store.runs(show_id),
        "active_run": store.active_run(show_id),
    }


def _progress(cues: list[dict[str, Any]], marks: list[dict[str, Any]]) -> dict[str, Any]:
    done = sum(1 for mark in marks if mark["state"] == "done")
    skipped = sum(1 for mark in marks if mark["state"] == "skipped")
    total = len(cues)
    marked = done + skipped
    return {"total": total, "done": done, "skipped": skipped, "marked": marked,
            "pending": max(total - marked, 0), "percent": round(marked / total * 100) if total else 0}


def version_view(version_id: str) -> dict[str, Any]:
    version = store.version(version_id)
    if version is None:
        raise DomainError("提示单版本不存在")
    show = _show_or_error(version["show_id"])
    roles = store.roles(show["id"])
    cues = store.cues(version_id)
    issues = validate_sheet(cues, roles)
    grouped = simultaneous_groups(cues)
    for cue in cues:
        cue["role_name"] = role_name(str(cue["role_code"]), roles)
        cue["simultaneous"] = " / ".join(grouped.get(int(cue["sort_order"]), []))
    role_stats = []
    for role in roles:
        own = [cue for cue in cues if cue["role_code"] == role["code"]]
        role_stats.append({**role, "count": len(own), "cue_nos": [cue["cue_no"] for cue in own]})
    return {"show": show, "version": version, "roles": roles, "cues": cues,
            "issues": issues, "role_stats": role_stats,
            "runs": [run for run in store.runs(show["id"]) if run["version_id"] == version_id],
            "script": store.script(version["script_revision_id"]) if version["script_revision_id"] else None,
            "simultaneous": grouped}


def role_view(version_id: str, code: str) -> dict[str, Any]:
    data = version_view(version_id)
    role = next((r for r in data["roles"] if r["code"] == code), None)
    if role is None:
        raise DomainError("岗位不存在")
    cues = [cue for cue in data["cues"] if cue["role_code"] == code]
    return {**data, "role": role, "role_cues": cues}


def _mark_maps(run_id: str) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    marks = store.marks(run_id)
    mark_map: dict[str, dict[str, Any]] = {}
    for mark in marks:
        mark = {**mark, "state_label": "已执行" if mark["state"] == "done" else "已跳过"}
        mark_map[mark["cue_id"]] = mark
    return mark_map, marks


def run_view(run_id: str) -> dict[str, Any]:
    run = store.run(run_id)
    if run is None:
        raise DomainError("走台场次不存在")
    show = _show_or_error(run["show_id"])
    version = store.version(run["version_id"])
    if version is None:
        raise DomainError("走台绑定的版本不存在")
    roles = store.roles(show["id"])
    cues = store.cues(version["id"])
    mark_map, marks = _mark_maps(run_id)
    for cue in cues:
        cue["role_name"] = role_name(str(cue["role_code"]), roles)
        cue["mark"] = mark_map.get(cue["id"])
        cue["simultaneous"] = group_label(cues, cue)
    cursor = int(run["cursor"])
    current = cues[cursor] if run["status"] == "active" and cursor < len(cues) else None
    previous = cues[cursor - 1] if cursor > 0 and cursor - 1 < len(cues) else None
    next_cue = cues[cursor + 1] if cursor + 1 < len(cues) else None
    events = store.events(run_id, 24)
    event_rows = []
    for event in events:
        event_cue: dict[str, Any] | None = None
        for candidate in cues:
            if candidate["id"] == event["cue_id"]:
                event_cue = candidate
                break
        event_rows.append({**event, "cue_no": event_cue["cue_no"] if event_cue else "",
                           "action_label": {"start": "开始", "done": "执行", "skip": "跳过",
                                            "note": "补记", "finish": "结束"}.get(event["action"], event["action"])})
    progress = _progress(cues, marks)
    role_counts = Counter(cue["role_code"] for cue in cues)
    role_stats = [{**role, "count": role_counts.get(role["code"], 0)} for role in roles]
    return {
        "show": show, "version": version, "run": run, "roles": roles, "cues": cues,
        "marks": mark_map, "mark_list": marks, "events": event_rows,
        "current": current, "previous": previous, "next": next_cue,
        "current_same": [c for c in cues if current and c["sort_order"] == current["sort_order"]],
        "progress": progress, "role_stats": role_stats,
        "status_label": "进行中" if run["status"] == "active" else "已结束",
        "queue": [c for c in cues[cursor:] if not c["mark"]][:5] if run["status"] == "active" else [],
    }


def role_for_code(version_id: str, code: str) -> dict[str, Any]:
    return role_view(version_id, code)


def validate_rows(rows: list[dict[str, Any]], roles: list[dict[str, Any]]) -> list[dict[str, str]]:
    return validate_sheet(rows, roles)


def showcase_data() -> dict[str, Any]:
    """落地页使用主样例的锁定版本和进行中场次，保证展示真实数据。"""
    dashboard_data = dashboard("show-mist-harbor")
    run = dashboard_data.get("run")
    return {**dashboard_data, "run_view": run_view(run["id"]) if run else None}
