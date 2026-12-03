"""AI 提示单复核：判断、解释、处置备忘录，以及读取工具结果的有限规划。

模型只读应用层整理过的版本摘要、提示条目、岗位和领域层校验问题。剧本原文、
附件、Key 和设置不进模型；工具不接受任意编号、岗位、网络地址或未登记动作。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field, ValidationError

from cue_sheet.ports.model_client import ModelClient, ModelError

MAX_STEPS = 5
MAX_TEXT = 6000
LIMITS = (
    "只核验本版本提示条目的编号、幕/场景、操作、岗位、触发句与顺序；不验证演员状态、舞台硬件可用性、票务或彩排排期。"
)
ALLOWED_TOOLS = {
    "version_context": "读取本次复核版本的演出、版本状态、岗位分布和提示/问题指标；无参数。",
    "issues": "读取领域层校验出的问题清单（编号、问题码、说明）；无参数。",
    "cue_context": "读取一条提示条目的幕/场景/操作/岗位/触发句/位置/时长和关联问题；参数只能是本次表中的 cue_no。",
    "lock_basis": "按领域层结果汇总阻断问题与锁定前置条件；无参数。",
}


class ReviewError(ValueError):
    """用户可读的复核失败；页面保留原版本并给重试/手工处理入口。"""


class Citation(BaseModel):
    source: str = Field(default="", max_length=120)
    label: str = Field(default="", max_length=160)
    value: str = Field(default="", max_length=240)


class Judgment(BaseModel):
    severity: Literal["none", "low", "medium", "high"]
    categories: list[str] = Field(default_factory=list, max_length=8)
    rationale: str = Field(min_length=1, max_length=2000)
    citations: list[Citation] = Field(default_factory=list, max_length=12)
    uncertainties: list[str] = Field(default_factory=list, max_length=8)


class Explanation(BaseModel):
    summary: str = Field(min_length=1, max_length=2000)
    points: list[str] = Field(default_factory=list, max_length=8)
    citations: list[Citation] = Field(default_factory=list, max_length=12)
    uncertainty: str = Field(default="", max_length=600)


class Memo(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=MAX_TEXT)
    citations: list[Citation] = Field(default_factory=list, max_length=12)


class PlanDecision(BaseModel):
    action: str = Field(min_length=1, max_length=40)
    args: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(default="", max_length=600)


def _text(value: Any, limit: int = 240) -> str:
    return str(value if value is not None else "")[:limit]


def build_context(view: dict[str, Any]) -> dict[str, Any]:
    """只发送复核所需的业务字段；剧本原文、附件、Key 和设置不进模型。"""
    show = view.get("show") or {}
    version = view.get("version") or {}
    roles = view.get("roles") or []
    cues = view.get("cues") or []
    issues = view.get("issues") or []
    role_stats = view.get("role_stats") or []
    cues_clean = [
        {
            "cue_no": _text(cue.get("cue_no"), 40),
            "act": _text(cue.get("act"), 40),
            "scene": _text(cue.get("scene"), 80),
            "action": _text(cue.get("action"), 200),
            "role_code": _text(cue.get("role_code"), 16),
            "role_name": _text(cue.get("role_name")),
            "trigger_text": _text(cue.get("trigger_text"), 300),
            "location": _text(cue.get("location"), 120),
            "duration_sec": cue.get("duration_sec"),
            "note": _text(cue.get("note"), 300),
        }
        for cue in cues
    ]
    issues_clean = [
        {
            "code": _text(item.get("code"), 30),
            "cue_no": _text(item.get("cue_no"), 40),
            "message": _text(item.get("message"), 300),
        }
        for item in issues
    ]
    by_code: dict[str, int] = {}
    for item in issues_clean:
        by_code[item["code"]] = by_code.get(item["code"], 0) + 1
    counts = {
        "cue_count": len(cues_clean),
        "role_count": len(roles),
        "issue_count": len(issues_clean),
        "by_code": by_code,
    }
    metrics = [
        {"label": "提示条数", "value": str(counts["cue_count"])},
        {"label": "岗位数", "value": str(counts["role_count"])},
        {"label": "问题条数", "value": str(counts["issue_count"])},
    ]
    return {
        "version_id": _text(version.get("id"), 40),
        "title": f"{_text(show.get('title'), 120)} · v{_text(version.get('version_no'), 8)}",
        "status": _text(version.get("status"), 20),
        "status_label": "有问题待处理" if issues_clean else "校验通过",
        "summary": _text(version.get("note"), 500),
        "source": {
            "show": _text(show.get("title"), 240),
            "version": f"v{_text(version.get('version_no'), 8)}",
        },
        "version_meta": {
            "id": _text(version.get("id"), 40),
            "title": _text(version.get("title"), 160),
            "status": _text(version.get("status"), 20),
            "revision": int(version.get("revision") or 1),
        },
        "roles": [{"code": _text(r.get("code"), 16), "name": _text(r.get("name"), 40)} for r in roles],
        "cues": cues_clean,
        "issues": issues_clean,
        "role_stats": [
            {"code": _text(r.get("code"), 16), "name": _text(r.get("name"), 40), "count": int(r.get("count") or 0)}
            for r in role_stats
        ],
        "metrics": metrics,
        "counts": counts,
        "allowed_tools": ALLOWED_TOOLS,
        "limits": LIMITS,
    }


def _tool_version_context(context: dict[str, Any]) -> dict[str, Any]:
    counts = context["counts"]
    return {
        "summary": context["summary"],
        "status": context["status"],
        "status_label": context["status_label"],
        "source": context["source"],
        "version_meta": context["version_meta"],
        "counts": counts,
        "metrics": context["metrics"],
        "role_stats": context["role_stats"],
        "scope": LIMITS,
        "quick_summary": (
            f"本次复核 {context['source']['show']} {context['source']['version']}："
            f"共 {counts['cue_count']} 条提示，{counts['role_count']} 个岗位，"
            f"领域层校验出 {counts['issue_count']} 条问题。"
        ),
    }


def _tool_issues(context: dict[str, Any]) -> dict[str, Any]:
    items = context["issues"]
    return {
        "items": items,
        "count": len(items),
        "by_code": context["counts"]["by_code"],
        "summary": f"{len(items)} 条待处理问题" if items else "领域层校验未发现问题。",
    }


def _tool_cue_context(context: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    if set(args) - {"cue_no"}:
        raise ReviewError("cue_context 只接受 cue_no 参数")
    cue_no = _text(args.get("cue_no"), 40).strip()
    if not cue_no:
        raise ReviewError("cue_context 需要本次表中的 cue_no")
    item = next((row for row in context["cues"] if row["cue_no"] == cue_no), None)
    if item is None:
        raise ReviewError("提示编号不在本次版本表中，不能读取任意条目")
    related = [issue for issue in context["issues"] if issue["cue_no"] == cue_no]
    return {
        **item,
        "issues": related,
        "summary": f"{cue_no}：{item['action'] or '（无操作名）'}，岗位 {item['role_name'] or item['role_code']}",
    }


def _tool_lock_basis(context: dict[str, Any]) -> dict[str, Any]:
    counts = context["counts"]
    blocking = context["issues"]
    actions: list[str] = []
    if blocking:
        actions.append("先补齐或修正列出的问题提示，再重新校验；问题未清零前不要锁定版本。")
        actions.append("修正后由领域层重新校验编号、幕/场景、操作、岗位和触发句。")
    else:
        actions.append("提示条目通过领域层校验；可由负责人确认岗位与顺序后锁定版本。")
    return {
        "safe_to_lock": counts["issue_count"] == 0,
        "blocking_issues": blocking,
        "actions": actions,
        "limits": LIMITS,
        "summary": (
            f"未通过锁定前置检查：{counts['issue_count']} 条问题，未确认前不要锁定版本。"
            if blocking
            else f"本版本 {counts['cue_count']} 条提示校验通过，可进入锁定流程。"
        ),
        "note": "编号、岗位、缺失项等由领域层按本版本条目计算；模型只解释和起草建议。",
    }


def execute_tool(name: str, args: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    if name not in ALLOWED_TOOLS:
        raise ReviewError(f"未登记的工具：{name}")
    if not isinstance(args, dict):
        raise ReviewError("工具参数必须是对象")
    if name != "cue_context" and args:
        raise ReviewError(f"{name} 不接受参数")
    if name == "version_context":
        return _tool_version_context(context)
    if name == "issues":
        return _tool_issues(context)
    if name == "cue_context":
        return _tool_cue_context(context, args)
    if name == "lock_basis":
        return _tool_lock_basis(context)
    raise ReviewError(f"未登记的工具：{name}")


def _resolve_source(
    context: dict[str, Any],
    history: list[dict[str, Any]],
    source: str,
) -> tuple[str, str] | None:
    source = source.strip()
    if source == "summary":
        return "版本备注", context["summary"]
    if source.startswith("metric:"):
        label = source.split(":", 1)[1]
        metric = next((item for item in context["metrics"] if item["label"] == label), None)
        if metric is None:
            return None
        return f"指标 · {label}", metric["value"]
    if source.startswith("cue:"):
        rest = source.split(":", 1)[1]
        if "." not in rest:
            return None
        cue_no, field = rest.rsplit(".", 1)
        item = next((row for row in context["cues"] if row["cue_no"] == cue_no), None)
        if item is None or field not in item:
            return None
        return f"提示 {cue_no} · {field}", str(item[field])
    if source.startswith("issue:"):
        rest = source.split(":", 1)[1]
        parts = rest.split(":", 1)
        cue_no, code = (parts + [""])[:2]
        item = next((i for i in context["issues"] if i["cue_no"] == cue_no and i["code"] == code), None)
        if item is None:
            return None
        return f"问题 {cue_no} · {code}", item["message"]
    if source.startswith("tool:"):
        try:
            step_no = int(source.split(":", 1)[1])
        except ValueError:
            return None
        step = next((item for item in history if int(item.get("step", 0)) == step_no), None)
        if step is None or step.get("error"):
            return None
        return f"工具 {step['tool']} 第 {step_no} 步", str(step.get("summary") or "")[:200]
    return None


def _normalize_citations(
    context: dict[str, Any],
    history: list[dict[str, Any]],
    raw: list[Citation],
) -> tuple[list[dict[str, str]], list[str]]:
    citations: list[dict[str, str]] = []
    dropped: list[str] = []
    seen: set[str] = set()
    for citation in raw:
        source = citation.source.strip()
        if not source or source in seen:
            continue
        resolved = _resolve_source(context, history, source)
        if resolved is None:
            dropped.append(source)
            continue
        label, value = resolved
        citations.append({"source": source, "label": label, "value": value})
        seen.add(source)
    return citations, dropped


SEVERITY_RANK = {"none": 0, "low": 1, "medium": 2, "high": 3}


def _parse_judgment(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        judgment = Judgment.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型判断字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, judgment.citations)
    counts = context["counts"]
    floor = "high" if counts["issue_count"] else "none"
    severity: str = judgment.severity
    if counts["issue_count"] and SEVERITY_RANK[severity] < SEVERITY_RANK[floor]:
        severity = floor
    uncertainties = [str(item)[:400] for item in judgment.uncertainties] + [f"来源未定位：{item}" for item in dropped]
    if counts["issue_count"]:
        note = f"本版本仍有 {counts['issue_count']} 条校验问题，未通过锁定前置检查"
        if not any("问题" in item for item in uncertainties):
            uncertainties.append(note)
    if not any("舞台硬件" in item or "彩排排期" in item for item in uncertainties):
        uncertainties.append(LIMITS)
    return {
        "severity": severity,
        "categories": [str(item)[:60] for item in judgment.categories],
        "rationale": judgment.rationale,
        "citations": citations,
        "uncertainties": uncertainties,
    }


def _parse_explanation(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        explanation = Explanation.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型解释字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, explanation.citations)
    counts = context["counts"]
    fact = (
        f"领域层结果：共 {counts['cue_count']} 条提示，{counts['role_count']} 个岗位，"
        f"校验出 {counts['issue_count']} 条问题。"
    )
    points = [fact] + [str(item)[:500] for item in explanation.points]
    uncertainty = explanation.uncertainty
    if dropped:
        uncertainty = (uncertainty + "；" if uncertainty else "") + f"来源未定位：{', '.join(dropped)}"
    if not uncertainty:
        uncertainty = LIMITS
    return {
        "summary": explanation.summary,
        "points": points,
        "citations": citations,
        "uncertainty": uncertainty,
    }


def _parse_memo(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        memo = Memo.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型生成字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, memo.citations)
    body = memo.body.strip()
    if not body:
        raise ReviewError("模型没有生成可保存的处置备忘录")
    counts = context["counts"]
    pending_notice = ""
    if counts["issue_count"]:
        pending_notice = f"待核实：本版本仍有 {counts['issue_count']} 条校验问题；未清零前不要锁定或进入走台。"
        if pending_notice not in body:
            body = (body[: MAX_TEXT - len(pending_notice) - 2].rstrip() + "\n\n" + pending_notice).strip()
    boundary = f"复核边界：{LIMITS}"
    if boundary not in body:
        body = (body[: MAX_TEXT - len(boundary) - 2].rstrip() + "\n\n" + boundary).strip()
    return {
        "title": memo.title,
        "body": body,
        "citations": citations,
        "dropped_sources": dropped,
        "pending_notice": pending_notice,
        "saved_at": "",
        "edited_at": "",
    }


def run_review(
    view: dict[str, Any], client: ModelClient, model_label: str = "", tool_executor: Callable[..., Any] | None = None
) -> dict[str, Any]:
    tool_call = tool_executor or execute_tool

    context = build_context(view)
    first = tool_call("version_context", {}, context)
    history: list[dict[str, Any]] = [
        {
            "step": 1,
            "tool": "version_context",
            "args": {},
            "summary": first["quick_summary"],
            "result": first,
        }
    ]
    stop_reason = "step_limit"
    for step_no in range(2, MAX_STEPS + 1):
        try:
            raw = client.plan_trace(context, history)
            decision = PlanDecision.model_validate(raw)
        except ModelError:
            raise
        except ValidationError:
            stop_reason = "invalid_action"
            break
        if decision.action == "finish":
            stop_reason = "finished"
            history.append(
                {
                    "step": step_no,
                    "tool": "finish",
                    "args": {},
                    "summary": decision.reason or "模型判断资料已足够，结束规划",
                    "result": {},
                }
            )
            break
        key = (decision.action, json.dumps(decision.args, ensure_ascii=False, sort_keys=True))
        if any(
            item["tool"] == decision.action
            and json.dumps(item.get("args", {}), ensure_ascii=False, sort_keys=True) == key[1]
            for item in history
        ):
            stop_reason = "duplicate_action"
            history.append(
                {
                    "step": step_no,
                    "tool": decision.action,
                    "args": decision.args,
                    "error": "重复调用同一工具和参数，已停止",
                    "summary": "重复动作，已停止",
                }
            )
            break
        try:
            tool_result = tool_call(decision.action, decision.args, context)
        except ReviewError as exc:
            stop_reason = "tool_error"
            history.append(
                {
                    "step": step_no,
                    "tool": decision.action,
                    "args": decision.args,
                    "error": str(exc),
                    "summary": f"工具失败：{exc}",
                }
            )
            continue
        history.append(
            {
                "step": step_no,
                "tool": decision.action,
                "args": decision.args,
                "summary": str(tool_result.get("summary") or "工具返回结果"),
                "result": tool_result,
            }
        )
        stop_reason = "max_steps"
    if stop_reason == "step_limit":
        stop_reason = "max_steps"

    judgment = _parse_judgment(client.judge_trace(context, history), context, history)
    explanation = _parse_explanation(client.explain_trace(context, history, judgment), context, history)
    memo = _parse_memo(client.generate_memo(context, history, judgment, explanation), context, history)
    severity_label = {
        "none": "无风险",
        "low": "低风险",
        "medium": "中风险",
        "high": "高风险",
    }.get(judgment["severity"], judgment["severity"])
    counts = context["counts"]
    return {
        "mode": "cue-review",
        "source_version_id": context["version_id"],
        "source": context["source"],
        "title": f"提示单复核 · {context['title']}",
        "status": context["status"],
        "status_label": context["status_label"],
        "revision": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model_label": model_label,
        "sent_scope": {
            "fields": "版本 ID、演出与版本号、版本备注、岗位分布、提示条目字段、领域层校验问题和工具返回",
            "excluded": "剧本原文、附件、模型 Key、设置和原始表单",
        },
        "judgment": judgment,
        "explanation": explanation,
        "memo": memo,
        "tool_trace": history,
        "stop_reason": stop_reason,
        "severity_label": severity_label,
        "counts": counts,
        "summary": f"{severity_label} · {judgment['rationale'][:80]}",
    }


def review_markdown(review: dict[str, Any]) -> str:
    result = review.get("result") or review
    memo = result.get("memo") or {}
    judgment = result.get("judgment") or {}
    explanation = result.get("explanation") or {}
    lines = [
        f"# {memo.get('title', '提示单复核处置备忘录')}",
        "",
        f"- 源版本：{result.get('source_version_id', '')}",
        f"- 演出：{(result.get('source') or {}).get('show', '')}",
        f"- 判断：{result.get('severity_label', '')}",
        f"- 校验状态：{result.get('status_label', '')}",
        "",
        "## 判断",
        "",
        str(judgment.get("rationale", "")),
        "",
    ]
    for item in judgment.get("uncertainties", []):
        lines.append(f"- 待核实：{item}")
    lines += ["", "### 判断引用", ""]
    for item in judgment.get("citations", []):
        lines.append(f"- `{item['source']}` · {item['label']}：{item['value']}")
    lines += ["", "## 解释", "", str(explanation.get("summary", "")), ""]
    for item in explanation.get("points", []):
        lines.append(f"- {item}")
    if explanation.get("uncertainty"):
        lines += ["", f"待核实：{explanation['uncertainty']}"]
    lines += ["", "## 工具轨迹", "", "| 步 | 工具 | 返回摘要 | 错误 |", "| --- | --- | --- | --- |"]
    for step in result.get("tool_trace", []):
        lines.append(
            f"| {step.get('step', '')} | `{step.get('tool', '')}` | "
            f"{str(step.get('summary', '')).replace('|', '/')} | {str(step.get('error', '') or '').replace('|', '/')} |"
        )
    lines += ["", "## 复核处置备忘录", "", str(memo.get("body", "")), ""]
    if memo.get("edited_at"):
        lines.append(f"最后编辑：{memo['edited_at']}")
    return "\n".join(lines).rstrip() + "\n"


__all__ = [
    "ALLOWED_TOOLS",
    "Citation",
    "Explanation",
    "Judgment",
    "Memo",
    "PlanDecision",
    "ReviewError",
    "build_context",
    "execute_tool",
    "review_markdown",
    "run_review",
]
