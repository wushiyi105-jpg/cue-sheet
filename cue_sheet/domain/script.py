"""从带标注的剧本抽取提示候选。只做确定性解析，模型候选另行确认。"""
from __future__ import annotations

import hashlib
import re
from typing import Any

from .errors import DomainError
from .sequence import role_code

LINE_RE = re.compile(r"^\s*(?:[-*]\s*)?\[?([A-Za-z0-9][A-Za-z0-9_-]*)\]?\s*[|｜\t]\s*(.*)$")


def script_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _split(line: str) -> list[str]:
    if "\t" in line and "|" not in line and "｜" not in line:
        return [part.strip() for part in line.split("\t")]
    normalized = line.replace("｜", "|")
    return [part.strip() for part in normalized.split("|")]


def parse_script(text: str) -> list[dict[str, Any]]:
    """解析每行：编号 | 幕 | 场 | 动作 | 岗位 | 触发句 | 位置 | 时长 | 同刻组。

    允许省略场、位置、时长、同刻组；表头行和 Markdown 标题会跳过。
    """
    cues: list[dict[str, Any]] = []
    seen: dict[str, int] = {}
    group_orders: dict[str, int] = {}
    order = 0
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        head = [part.strip() for part in re.split(r"[|｜\t]", line) if part.strip()]
        if head and head[0] in {"编号", "no", "cue", "cue_no"}:
            continue
        match = LINE_RE.match(line)
        if not match:
            continue
        cue_no, rest = match.group(1).strip(), match.group(2)
        parts = _split(rest)
        if len(parts) < 4:
            raise DomainError(
                f"第 {line_no} 行“{line}”字段不足。至少写：编号 | 幕 | 动作 | 岗位 | 触发句"
            )
        # 8 列：幕, 场, 动作, 岗位, 触发句, 位置, 时长, 同刻组
        # 6 列（无场）：幕, 动作, 岗位, 触发句, 位置, 时长
        if len(parts) >= 8:
            act, scene, action, dept, trigger, location, duration, same = parts[:8]
        elif len(parts) == 7:
            act, scene, action, dept, trigger, location, duration = parts[:7]
            same = ""
        else:
            act = parts[0]
            scene = ""
            action = parts[1]
            dept = parts[2]
            trigger = parts[3]
            location = parts[4] if len(parts) > 4 else ""
            duration = parts[5] if len(parts) > 5 else ""
            same = parts[6] if len(parts) > 6 else ""
        if cue_no in seen:
            raise DomainError(f"第 {line_no} 行提示编号 {cue_no} 与第 {seen[cue_no]} 行重复")
        seen[cue_no] = line_no
        same = same.strip()
        if same and same in group_orders:
            cue_order = group_orders[same]
        else:
            order += 10
            cue_order = order
            if same:
                group_orders[same] = order
        duration_value: int | None = None
        if duration.strip():
            try:
                duration_value = int(duration)
            except ValueError as exc:
                raise DomainError(f"第 {line_no} 行提示 {cue_no} 的时长不是整数") from exc
            if not 0 <= duration_value <= 3600:
                raise DomainError(f"第 {line_no} 行提示 {cue_no} 的时长必须在 0–3600 秒之间")
        cues.append({
            "cue_no": cue_no,
            "act": act,
            "scene": scene,
            "action": action,
            "role_code": role_code(dept),
            "trigger_text": trigger,
            "location": location,
            "duration_sec": duration_value,
            "sort_order": cue_order,
            "note": "",
            "source_line": line_no,
            "same_group": same,
        })
    if not cues:
        raise DomainError(
            "没有识别到提示行。每行写成：编号 | 幕 | 场 | 动作 | 岗位 | 触发句 | 位置 | 时长"
        )
    return cues
