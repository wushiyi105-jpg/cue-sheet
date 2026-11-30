"""提示单与走台记录的 CSV/Markdown 产物。页面和下载共用同一份数据。"""
from __future__ import annotations

import csv
import io
from typing import Any

from .sequence import role_name


def _csv(header: list[str], rows: list[list[Any]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return out.getvalue()


def _md_cell(value: Any) -> str:
    return str(value if value is not None else "").replace("|", "\\|").replace("\n", " ")


def _md_table(header: list[str], rows: list[list[Any]]) -> list[str]:
    lines = ["| " + " | ".join(_md_cell(x) for x in header) + " |",
             "| " + " | ".join("---" for _ in header) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(_md_cell(x) for x in row) + " |")
    return lines


def version_rows(version: dict[str, Any], cues: list[dict[str, Any]], roles: list[dict[str, Any]]) -> list[list[Any]]:
    return [
        [c["sort_order"], c["cue_no"], c["act"], c["scene"], c["action"],
         role_name(str(c["role_code"]), roles), c["trigger_text"], c["location"],
         c["duration_sec"] if c["duration_sec"] is not None else "", c["note"]]
        for c in cues
    ]


def version_csv(version: dict[str, Any], cues: list[dict[str, Any]], roles: list[dict[str, Any]]) -> str:
    header = ["顺序", "编号", "幕", "场", "操作", "岗位", "触发句", "位置", "时长秒", "备注"]
    return _csv(header, version_rows(version, cues, roles))


def version_md(show: dict[str, Any], version: dict[str, Any], cues: list[dict[str, Any]], roles: list[dict[str, Any]]) -> str:
    header = ["顺序", "编号", "幕", "场", "操作", "岗位", "触发句", "位置", "时长秒", "备注"]
    lines = [
        f"# {show['title']} · {version['title']}",
        "",
        f"- 版本：v{version['version_no']}（{version['status']}）",
        f"- 提示：{len(cues)} 条；岗位：{len(roles)} 个",
        f"- 数据版本：revision {version['revision']}",
        "",
        "## 提示顺序",
        "",
    ]
    lines += _md_table(header, version_rows(version, cues, roles))
    return "\n".join(lines) + "\n"


def role_cues(version_id: str, cues: list[dict[str, Any]], role_code: str) -> list[dict[str, Any]]:
    return [c for c in cues if str(c["role_code"]) == role_code]


def role_rows(cues: list[dict[str, Any]]) -> list[list[Any]]:
    return [
        [c["sort_order"], c["cue_no"], c["act"], c["scene"], c["action"],
         c["trigger_text"], c["location"], c["duration_sec"] if c["duration_sec"] is not None else "", c["note"]]
        for c in cues
    ]


def role_csv(role: dict[str, Any], cues: list[dict[str, Any]]) -> str:
    header = ["顺序", "编号", "幕", "场", "操作", "触发句", "位置", "时长秒", "备注"]
    return _csv(header, role_rows(cues))


def role_md(show: dict[str, Any], version: dict[str, Any], role: dict[str, Any], cues: list[dict[str, Any]]) -> str:
    header = ["顺序", "编号", "幕", "场", "操作", "触发句", "位置", "时长秒", "备注"]
    lines = [
        f"# {show['title']} · {role['name']}提示单",
        "",
        f"- 版本：v{version['version_no']} {version['title']}（{version['status']}）",
        f"- 岗位：{role['name']}（{role['code']}）",
        f"- 本岗位提示：{len(cues)} 条",
        "",
    ]
    lines += _md_table(header, role_rows(cues))
    return "\n".join(lines) + "\n"


def run_rows(run: dict[str, Any], cues: list[dict[str, Any]], marks: dict[str, dict[str, Any]], roles: list[dict[str, Any]]) -> list[list[Any]]:
    rows: list[list[Any]] = []
    for cue in cues:
        mark = marks.get(str(cue["id"]), {})
        rows.append([
            cue["sort_order"], cue["cue_no"], cue["act"], cue["action"],
            role_name(str(cue["role_code"]), roles), cue["trigger_text"],
            mark.get("state_label", "未执行"), mark.get("note", ""),
            mark.get("marked_at", "")[:19].replace("T", " ") if mark.get("marked_at") else "",
        ])
    return rows


def run_csv(run: dict[str, Any], cues: list[dict[str, Any]], marks: dict[str, dict[str, Any]], roles: list[dict[str, Any]]) -> str:
    header = ["顺序", "编号", "幕", "操作", "岗位", "触发句", "走台状态", "补记", "标记时间"]
    return _csv(header, run_rows(run, cues, marks, roles))


def run_md(show: dict[str, Any], version: dict[str, Any], run: dict[str, Any],
           cues: list[dict[str, Any]], marks: dict[str, dict[str, Any]], roles: list[dict[str, Any]]) -> str:
    header = ["顺序", "编号", "幕", "操作", "岗位", "触发句", "走台状态", "补记", "标记时间"]
    done = sum(1 for c in cues if marks.get(str(c["id"]), {}).get("state") == "done")
    skipped = sum(1 for c in cues if marks.get(str(c["id"]), {}).get("state") == "skipped")
    lines = [
        f"# {show['title']} · {run['label']}",
        "",
        f"- 提示单版本：v{version['version_no']} {version['title']}（revision {version['revision']}）",
        f"- 场次：{run['label']}；状态：{'进行中' if run['status'] == 'active' else '已结束'}",
        f"- 走台进度：{done} 执行 / {skipped} 跳过 / {len(cues) - done - skipped} 未执行",
        f"- 开始：{run['started_at'][:19].replace('T', ' ')}；结束：{(run.get('ended_at') or '进行中')[:19].replace('T', ' ')}",
        "",
        "## 走台结果",
        "",
    ]
    lines += _md_table(header, run_rows(run, cues, marks, roles))
    return "\n".join(lines) + "\n"


def combos_csv(show: dict[str, Any], version: dict[str, Any], roles: list[dict[str, Any]],
               cues: list[dict[str, Any]]) -> str:
    header = ["岗位", "岗位名", "提示数", "编号", "操作"]
    rows: list[list[Any]] = []
    for role in roles:
        own = role_cues(str(version["id"]), cues, str(role["code"]))
        rows.append([role["code"], role["name"], len(own), " / ".join(str(c["cue_no"]) for c in own), ""])
    return _csv(header, rows)
