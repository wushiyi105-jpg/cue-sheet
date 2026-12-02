"""Local OpenAI-compatible test double for Cue Sheet UI evidence only.

It is NOT a language model. It exercises the real HTTP adapter, tool planning,
judgment, explanation, memo save and revision-conflict paths without a key.
"""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def _review_response(system: str, payload: dict) -> dict | None:
    if "Cue Sheet 提示单复核规划器" in system:
        history = payload.get("history") or []
        context = payload.get("context") or {}
        last = history[-1] if history else {}
        if last.get("tool") == "version_context":
            issues = int((context.get("counts") or {}).get("issue_count", 0))
            action = "issues" if issues else "finish"
        elif last.get("tool") == "issues":
            issues = context.get("issues") or []
            first = next((item for item in issues if item.get("cue_no")), None)
            action = "cue_context" if first else "lock_basis"
        elif last.get("tool") == "cue_context":
            action = "lock_basis"
        else:
            action = "finish"
        args: dict[str, object] = {}
        if action == "cue_context":
            issues = context.get("issues") or []
            first = next((item for item in issues if item.get("cue_no")), None)
            args = {"cue_no": first["cue_no"]} if first else {}
        return {"action": action, "args": args, "reason": f"根据 {last.get('tool')} 的真实返回继续"}

    if "Cue Sheet 提示单影响判断" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        issues = context.get("issues") or []
        first = issues[0] if issues else {}
        source = f"issue:{first.get('cue_no', '')}:{first.get('code', '')}" if first else "metric:问题条数"
        return {
            "severity": "high" if counts.get("issue_count") else "low",
            "categories": ["字段缺失" if counts.get("issue_count") else "完整"],
            "rationale": (
                f"共 {counts.get('cue_count', 0)} 条提示，{counts.get('role_count', 0)} 个岗位，"
                f"校验出 {counts.get('issue_count', 0)} 条问题；"
                + ("问题未清零前不要锁定版本。" if counts.get("issue_count") else "条目通过领域层校验。")
            ),
            "citations": [
                {"source": "metric:问题条数", "label": "问题条数"},
                {"source": source, "label": "问题提示"},
                {"source": "tool:2", "label": "问题工具"},
            ],
            "uncertainties": ["舞台硬件与演员就位状态本次未核验"],
        }

    if "Cue Sheet 提示单结果解释" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        issues = context.get("issues") or []
        first = issues[0] if issues else {}
        return {
            "summary": "提示单条目按领域层规则完成复核，问题提示需补齐后再校验。",
            "points": [
                f"共 {counts.get('cue_count', 0)} 条提示，{counts.get('role_count', 0)} 个岗位，"
                f"校验出 {counts.get('issue_count', 0)} 条问题。",
                (f"问题提示 {first.get('cue_no', '')}：{first.get('message', '')}。" if first
                 else "未发现缺编号、缺幕、缺操作、缺触发句或未知岗位的问题。"),
            ],
            "citations": [
                {"source": "metric:问题条数", "label": "问题条数"},
                {"source": "tool:3", "label": "单条提示工具"},
            ],
            "uncertainty": "",
        }

    if "Cue Sheet 复核处置备忘录" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        source = context.get("source") or {}
        return {
            "title": "提示单复核处置备忘录（草稿）",
            "body": (
                f"一、复核对象：{source.get('show', '')} {source.get('version', '')}。\n"
                f"二、结果：共 {counts.get('cue_count', 0)} 条提示，{counts.get('role_count', 0)} 个岗位，"
                f"校验出 {counts.get('issue_count', 0)} 条问题。\n"
                "三、阻断：列出问题提示与问题码，未清零前不要锁定版本或进入走台。\n"
                "四、处置建议：补齐缺失字段，核对岗位与顺序，再由领域层重新校验。\n"
                "五、待核实：演员就位、舞台硬件与彩排排期本次未核验。"
            ),
            "citations": [{"source": "metric:问题条数", "label": "问题条数"}],
        }
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = "CueSheetLocalStub/0.0"
    log_path: Path | None = None

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
            messages = payload.get("messages") or []
            system = next((m.get("content", "") for m in messages if m.get("role") == "system"), "")
            user = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")
        except (json.JSONDecodeError, AttributeError):
            self.send_error(400, "bad json")
            return
        if "只回复 ok" in user:
            content = "ok"
        else:
            try:
                review = _review_response(system, json.loads(user))
            except (json.JSONDecodeError, AttributeError):
                review = None
            content = json.dumps(
                review if review is not None else {"fields": {}, "missing": [], "notes": []},
                ensure_ascii=False,
            )
        body = json.dumps({"choices": [{"message": {"content": content}}]}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        if self.log_path:
            with self.log_path.open("a", encoding="utf-8") as out:
                out.write(json.dumps({"user": user, "returned": json.loads(content)}, ensure_ascii=False) + "\n")

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8799)
    parser.add_argument("--log", default="")
    args = parser.parse_args()
    Handler.log_path = Path(args.log) if args.log else None
    if Handler.log_path:
        Handler.log_path.parent.mkdir(parents=True, exist_ok=True)
        Handler.log_path.write_text("", encoding="utf-8")
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
