"""AI 提示候选：模型只提出逐条候选，导入仍走剧本页面的人工确认。"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, ValidationError

from cue_sheet.domain.errors import DomainError
from cue_sheet.domain.script import script_hash
from cue_sheet.domain.sequence import role_code
from cue_sheet.ports.model_client import ModelClient, ModelError


class CueProposal(BaseModel):
    cue_no: str = ""
    act: str = ""
    scene: str = ""
    action: str = ""
    role: str = ""
    trigger: str = ""
    location: str = ""
    duration_sec: int | None = None
    same_group: str = ""


class Extraction(BaseModel):
    cues: list[CueProposal] = Field(default_factory=list)
    missing: list[Any] = Field(default_factory=list)
    notes: list[Any] = Field(default_factory=list)


def _text(item: Any) -> str:
    if isinstance(item, dict):
        field = str(item.get("field") or "").strip()
        reason = str(item.get("reason") or "模型未提供").strip()
        return f"{field}：{reason}" if field else reason
    return str(item).strip()


def generate_cue_draft(text: str, client: ModelClient, model_label: str = "") -> dict[str, Any]:
    if not text.strip():
        raise ModelError("empty_input", "请先粘贴带提示标注的剧本")
    payload = client.propose_fields(text.strip())
    raw = payload.get("cues")
    if raw is None and isinstance(payload.get("fields"), dict):
        raw = payload["fields"].get("cues")
    if not isinstance(raw, list) or not raw:
        raise ModelError("schema", "模型没有返回提示候选；请确认剧本里有 [Q01] 或 Q01 | … 标注")
    if len(raw) > 100:
        raise ModelError("too_many", "单次最多接收 100 条提示候选")
    try:
        extraction = Extraction.model_validate({"cues": raw, "missing": payload.get("missing", []),
                                                "notes": payload.get("notes", [])})
    except ValidationError as exc:
        raise ModelError("schema", f"模型候选字段不合法：{exc.errors()[0].get('msg', '格式错误')}") from exc
    cues: list[dict[str, Any]] = []
    seen: set[str] = set()
    group_orders: dict[str, int] = {}
    order = 0
    for index, item in enumerate(extraction.cues, start=1):
        no = (item.cue_no or f"Q{index:02d}").strip()
        if no in seen:
            raise ModelError("duplicate", f"模型候选编号重复：{no}")
        seen.add(no)
        same = item.same_group.strip()
        if same and same in group_orders:
            cue_order = group_orders[same]
        else:
            order += 10
            cue_order = order
            if same:
                group_orders[same] = order
        cues.append({
            "cue_no": no,
            "act": item.act.strip(),
            "scene": item.scene.strip(),
            "action": item.action.strip(),
            "role_code": role_code(item.role),
            "trigger_text": item.trigger.strip(),
            "location": item.location.strip(),
            "duration_sec": item.duration_sec,
            "sort_order": cue_order,
            "note": "",
            "source_line": 0,
        })
    missing = [_text(item) for item in extraction.missing if _text(item)]
    for cue in cues:
        for field, label in (("act", "幕"), ("action", "操作"), ("role_code", "岗位"), ("trigger_text", "触发句")):
            if not cue[field]:
                missing.append(f"{cue['cue_no']} 缺少{label}，导入后需补")
    return {
        "cues": cues,
        "script_text": text.strip(),
        "script_hash": script_hash(text.strip()),
        "field_proposals": [
            {"field": f"cues[{index}]", "label": f"{cue['cue_no']} {cue['action'] or '待补操作'}",
             "value": f"{cue['act']} · {cue['role_code']} · {cue['trigger_text']}", "status": "待确认",
             "source": model_label or "模型输出"}
            for index, cue in enumerate(cues, start=1)
        ],
        "missing": missing,
        "notes": [str(n) for n in extraction.notes],
        "summary": f"识别 {len(cues)} 条提示候选；{len(missing)} 项需要人工补齐。",
        "ready": bool(cues),
        "needs_review": True,
        "model_label": model_label,
    }


def validate_candidates(cues: list[dict[str, Any]]) -> None:
    """候选在导入前必须至少具备编号、操作和触发句；岗位可在编辑页补。"""
    if not cues:
        raise DomainError("没有可导入的提示候选")
    seen: set[str] = set()
    for cue in cues:
        no = str(cue.get("cue_no") or "").strip()
        if not no:
            raise DomainError("提示候选缺少编号")
        if no in seen:
            raise DomainError(f"提示候选编号重复：{no}")
        seen.add(no)
        if not str(cue.get("action") or "").strip():
            raise DomainError(f"提示 {no} 缺少操作名")
        if not str(cue.get("trigger_text") or "").strip():
            raise DomainError(f"提示 {no} 缺少触发句")


__all__ = ["generate_cue_draft", "validate_candidates", "Extraction", "CueProposal"]
