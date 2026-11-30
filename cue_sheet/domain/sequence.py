"""提示单的顺序、岗位、重复编号和同刻规则。纯函数，无 Web/数据库依赖。"""
from __future__ import annotations

from collections import Counter
from typing import Any

from .errors import DomainError

ROLE_DEFAULTS: tuple[dict[str, Any], ...] = (
    {"code": "LX", "name": "灯光", "color": "#e2a93b", "sort_order": 10},
    {"code": "SND", "name": "音响", "color": "#8fb6d9", "sort_order": 20},
    {"code": "STG", "name": "舞台", "color": "#c9a6d8", "sort_order": 30},
    {"code": "HOST", "name": "主持", "color": "#e58c78", "sort_order": 40},
    {"code": "SM", "name": "场务", "color": "#91c7a4", "sort_order": 50},
)

ROLE_ALIASES = {
    "灯光": "LX", "灯控": "LX", "lx": "LX", "light": "LX", "lighting": "LX",
    "音响": "SND", "音效": "SND", "声音": "SND", "snd": "SND", "sound": "SND",
    "舞台": "STG", "舞监": "STG", "道具": "STG", "stg": "STG", "stage": "STG",
    "主持": "HOST", "司仪": "HOST", "host": "HOST",
    "场务": "SM", "舞台监督": "SM", "sm": "SM", "stage manager": "SM",
}


def role_code(value: str, roles: list[dict[str, Any]] | None = None) -> str:
    raw = (value or "").strip()
    known = {str(r["code"]).upper(): str(r["code"]) for r in (roles or ROLE_DEFAULTS)}
    if raw.upper() in known:
        return known[raw.upper()]
    alias = ROLE_ALIASES.get(raw) or ROLE_ALIASES.get(raw.lower())
    return alias or raw.upper()


def role_name(code: str, roles: list[dict[str, Any]]) -> str:
    for role in roles:
        if str(role["code"]) == code:
            return str(role["name"])
    return code


def _int(value: Any, label: str, cue_no: str, default: int | None = None) -> int | None:
    text = str(value if value is not None else "").strip()
    if not text:
        return default
    try:
        return int(text)
    except ValueError as exc:
        raise DomainError(f"{cue_no or '提示'} 的{label}必须是整数") from exc


def normalize_cues(rows: list[dict[str, Any]], roles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """清理输入并保留稳定的排序。允许同一 sort_order 表示同刻发生。"""
    codes = {str(r["code"]) for r in roles}
    out: list[dict[str, Any]] = []
    for index, row in enumerate(rows, start=1):
        cue_no = str(row.get("cue_no") or "").strip()
        act = str(row.get("act") or "").strip()
        scene = str(row.get("scene") or "").strip()
        action = str(row.get("action") or "").strip()
        code = role_code(str(row.get("role_code") or ""), roles)
        trigger = str(row.get("trigger_text") or "").strip()
        location = str(row.get("location") or "").strip()
        note = str(row.get("note") or "").strip()
        order = _int(row.get("sort_order"), "顺序", cue_no, (index - 1) * 10)
        duration = _int(row.get("duration_sec"), "时长", cue_no, None)
        if order is None or order < 0:
            raise DomainError(f"{cue_no or '提示'} 的顺序不能为负数")
        if duration is not None and not 0 <= duration <= 3600:
            raise DomainError(f"{cue_no or '提示'} 的时长必须在 0–3600 秒之间")
        if code and code not in codes:
            raise DomainError(f"{cue_no or '提示'} 的岗位 {code} 不在本演出的岗位表里")
        out.append({
            "cue_no": cue_no,
            "sort_order": order,
            "act": act,
            "scene": scene,
            "action": action,
            "role_code": code,
            "trigger_text": trigger,
            "location": location,
            "duration_sec": duration,
            "note": note,
        })
    out.sort(key=lambda cue: (int(cue["sort_order"]), str(cue["cue_no"])))
    return out


def validate_sheet(cues: list[dict[str, Any]], roles: list[dict[str, Any]]) -> list[dict[str, str]]:
    """返回可解释的问题。没有问题才允许锁定。"""
    issues: list[dict[str, str]] = []
    codes = {str(r["code"]) for r in roles}
    if not cues:
        issues.append({"code": "empty", "cue_no": "", "message": "提示单还是空的"})
        return issues
    numbers = Counter(str(c["cue_no"]) for c in cues if str(c["cue_no"]).strip())
    for number, count in numbers.items():
        if count > 1:
            issues.append({"code": "duplicate_no", "cue_no": number, "message": f"提示编号重复：{number}"})
    for cue in cues:
        number = str(cue.get("cue_no") or "").strip()
        if not number:
            issues.append({"code": "missing_no", "cue_no": "", "message": "存在没有编号的提示"})
        if not str(cue.get("act") or "").strip():
            issues.append({"code": "missing_act", "cue_no": number, "message": f"{number or '提示'} 缺少幕"})
        if not str(cue.get("action") or "").strip():
            issues.append({"code": "missing_action", "cue_no": number, "message": f"{number or '提示'} 缺少操作名"})
        if not str(cue.get("trigger_text") or "").strip():
            issues.append({"code": "missing_trigger", "cue_no": number, "message": f"{number or '提示'} 缺少触发句"})
        if not str(cue.get("role_code") or "").strip():
            issues.append({"code": "missing_role", "cue_no": number, "message": f"{number or '提示'} 缺少岗位"})
        elif str(cue["role_code"]) not in codes:
            issues.append({"code": "unknown_role", "cue_no": number, "message": f"{number or '提示'} 的岗位不存在"})
    return issues


def simultaneous_groups(cues: list[dict[str, Any]]) -> dict[int, list[str]]:
    groups: dict[int, list[str]] = {}
    for cue in cues:
        groups.setdefault(int(cue["sort_order"]), []).append(str(cue["cue_no"]))
    return {order: numbers for order, numbers in groups.items() if len(numbers) > 1}


def group_label(cues: list[dict[str, Any]], cue: dict[str, Any]) -> str:
    same = simultaneous_groups(cues).get(int(cue["sort_order"]), [])
    return " / ".join(same) if len(same) > 1 else ""


def cue_rows(cues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "cue_no": c["cue_no"],
            "act": c["act"],
            "scene": c["scene"],
            "action": c["action"],
            "role_code": c["role_code"],
            "trigger_text": c["trigger_text"],
            "location": c["location"],
            "duration_sec": c["duration_sec"],
            "sort_order": c["sort_order"],
            "note": c["note"],
        }
        for c in cues
    ]
