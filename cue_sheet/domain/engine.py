"""演出提示顺序：重复编号、缺岗位、执行状态。"""
from __future__ import annotations

from typing import Any

from ._base import DomainError, finish, list_section, rows, table_section


def run(fields: dict[str, Any]) -> dict[str, Any]:
    cues = rows(str(fields.get("cues", "")), ("no", "act", "cue", "dept", "trigger"), "提示")
    marks = rows(str(fields.get("marks", "")), ("no", "status"), "排练标记")
    seen: set[str] = set()
    for c in cues:
        if c["no"] in seen:
            raise DomainError(f"提示编号重复：{c['no']}")
        seen.add(c["no"])
        if not c["dept"].strip():
            raise DomainError(f"提示 {c['no']} 缺少岗位")
    mark_map = {m["no"]: m["status"] for m in marks}
    out, issues = [], []
    for c in cues:
        status = mark_map.get(c["no"], "未执行")
        out.append([c["no"], c["act"], c["cue"], c["dept"], c["trigger"], status])
        if status not in {"执行", "跳过"}:
            issues.append(f"{c['no']} {c['cue']}：还没有排练标记")
    status = "partial" if issues else "ok"
    summary = f"{len(cues)} 条提示，{len([x for x in out if x[5] == '跳过'])} 条跳过，{len(issues)} 条未执行。"
    sections = [table_section("提示顺序", ["编号", "幕", "提示", "岗位", "触发句", "状态"], out),
                list_section("待标记", issues or ["全部已走台。"])]
    return finish(status, "走台提示单", summary,
                  [{"label": "提示", "value": str(len(cues))}, {"label": "跳过", "value": str(len([x for x in out if x[5] == '跳过']))},
                   {"label": "未执行", "value": str(len(issues)), "tone": "bad" if issues else "good"}],
                  sections, "提示单.csv", ["no", "act", "cue", "dept", "trigger", "status"], out)
