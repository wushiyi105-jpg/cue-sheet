from __future__ import annotations

import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

from cue_sheet.app.review import build_context, run_review
from cue_sheet.iface import web
from cue_sheet.iface.settings_store import SettingsStore


def _fp() -> str:
    from cue_sheet.iface import web
    return web.review_task.config_fingerprint(web.settings_store.ai_config() or {})

ROOT = Path(__file__).resolve().parents[1]


class FakeReviewModel:
    def plan_trace(self, context, history):
        last = history[-1]
        if last["tool"] == "version_context":
            return {
                "action": "issues" if context["counts"]["issue_count"] else "finish",
                "args": {},
                "reason": "按问题数量决定",
            }
        if last["tool"] == "issues":
            issue = context["issues"][0] if context["issues"] else None
            if issue and issue["cue_no"]:
                return {"action": "cue_context", "args": {"cue_no": issue["cue_no"]}, "reason": "读取第一条问题提示"}
            return {"action": "lock_basis", "args": {}, "reason": "读取锁定依据"}
        if last["tool"] == "cue_context":
            return {"action": "lock_basis", "args": {}, "reason": "读取锁定依据"}
        return {"action": "finish", "args": {}, "reason": "资料足够"}

    def judge_trace(self, context, history):
        return {
            "severity": "high",
            "categories": ["字段缺失"],
            "rationale": "本版本存在校验问题，未通过锁定前置检查。",
            "citations": [
                {"source": "metric:问题条数", "label": "问题条数"},
                {"source": "cue:Q01.action", "label": "提示操作"},
                {"source": "tool:2", "label": "问题工具"},
            ],
            "uncertainties": ["舞台硬件可用性待确认"],
        }

    def explain_trace(self, context, history, judgment):
        return {
            "summary": "提示条目没有全部通过校验，先补齐问题提示再重新校验。",
            "points": ["Q02 缺少幕和操作名。"],
            "citations": [
                {"source": "metric:问题条数", "label": "问题条数"},
                {"source": "issue:Q02:missing_act", "label": "问题提示"},
            ],
            "uncertainty": "",
        }

    def generate_memo(self, context, history, judgment, explanation):
        if context["counts"]["issue_count"]:
            body = (
                "一、复核对象：测试演出 v2 草稿。\n"
                "二、结果：2 条提示，2 个岗位，校验出 2 条问题。\n"
                "三、阻断：Q02 缺少幕和操作名，问题未清零前不要锁定版本。\n"
                "四、处置建议：补齐缺失字段后由领域层重新校验。"
            )
        else:
            body = "一、复核对象：测试演出。\n二、结果：1 条提示通过校验。\n三、建议：确认岗位与顺序后锁定。"
        return {
            "title": "提示单复核处置备忘录（草稿）",
            "body": body,
            "citations": [{"source": "metric:问题条数", "label": "问题条数"}],
        }

    def propose_fields(self, text):
        return {"fields": {}}

    def test_connection(self):
        return None


def _dirty_view() -> dict:
    return {
        "show": {"id": "show-x", "title": "测试演出", "venue": "", "note": ""},
        "version": {
            "id": "ver-x",
            "version_no": 2,
            "title": "草稿",
            "status": "draft",
            "revision": 1,
            "note": "待复核",
        },
        "roles": [{"code": "LX", "name": "灯光"}, {"code": "SND", "name": "音响"}],
        "cues": [
            {
                "cue_no": "Q01",
                "act": "第一幕",
                "scene": "序",
                "action": "开场灯",
                "role_code": "LX",
                "role_name": "灯光",
                "trigger_text": "场记板落下",
                "location": "舞台前区",
                "duration_sec": 3,
                "note": "",
            },
            {
                "cue_no": "Q02",
                "act": "",
                "scene": "",
                "action": "",
                "role_code": "",
                "role_name": "",
                "trigger_text": "",
                "location": "",
                "duration_sec": None,
                "note": "",
            },
        ],
        "issues": [
            {"code": "missing_act", "cue_no": "Q02", "message": "Q02 缺少幕"},
            {"code": "missing_action", "cue_no": "Q02", "message": "Q02 缺少操作名"},
        ],
        "role_stats": [{"code": "LX", "name": "灯光", "count": 1}, {"code": "SND", "name": "音响", "count": 0}],
    }


def _clean_view() -> dict:
    return {
        "show": {"id": "show-y", "title": "干净演出", "venue": "", "note": ""},
        "version": {"id": "ver-y", "version_no": 1, "title": "锁定版", "status": "locked", "revision": 1, "note": ""},
        "roles": [{"code": "LX", "name": "灯光"}],
        "cues": [
            {
                "cue_no": "N01",
                "act": "第一幕",
                "scene": "开场",
                "action": "开场灯",
                "role_code": "LX",
                "role_name": "灯光",
                "trigger_text": "场记板落下",
                "location": "舞台前区",
                "duration_sec": 3,
                "note": "",
            },
        ],
        "issues": [],
        "role_stats": [{"code": "LX", "name": "灯光", "count": 1}],
    }


def test_build_context_counts_and_excludes_script_text():
    context = build_context(_dirty_view())
    assert context["counts"] == {
        "cue_count": 2,
        "role_count": 2,
        "issue_count": 2,
        "by_code": {"missing_act": 1, "missing_action": 1},
    }
    dumped = json.dumps(context, ensure_ascii=False)
    assert "source_text" not in dumped
    assert "api_key" not in dumped


def test_run_review_uses_tool_results_and_injects_pending_notice():
    review = run_review(_dirty_view(), FakeReviewModel(), model_label="fake")
    assert review["counts"]["issue_count"] == 2
    assert [step["tool"] for step in review["tool_trace"]] == [
        "version_context",
        "issues",
        "cue_context",
        "lock_basis",
        "finish",
    ]
    assert review["judgment"]["severity"] == "high"
    assert any(item["source"] == "cue:Q01.action" for item in review["judgment"]["citations"])
    assert "待核实" in review["memo"]["body"]
    assert any("舞台硬件" in item for item in review["judgment"]["uncertainties"])


def test_clean_view_finishes_after_context_without_pending_notice():
    review = run_review(_clean_view(), FakeReviewModel(), model_label="fake")
    assert [step["tool"] for step in review["tool_trace"]] == ["version_context", "finish"]
    assert review["counts"]["issue_count"] == 0
    assert "待核实：" not in review["memo"]["body"]
    assert "复核边界" in review["memo"]["body"]


def test_review_page_save_conflict_and_markdown(tmp_path, monkeypatch):
    settings = SettingsStore(tmp_path / "settings.json")
    settings.save_ai("https://example.com/v1", "fake-model", "sk-test-1234")
    monkeypatch.setattr(web, "settings_store", settings)
    monkeypatch.setattr(web, "build_model_client", lambda config: FakeReviewModel())
    client = TestClient(web.app)

    consent = client.get("/app/shows/show-mist-harbor/versions/ver-mist-v1/review")
    assert consent.status_code == 200
    assert "复核前确认" in consent.text

    response = client.post(
        "/app/shows/show-mist-harbor/versions/ver-mist-v1/review",
        data={"confirm_send": "1", "config_fingerprint": _fp()},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"].startswith("/app/reviews/")
    review_id = response.headers["location"].rsplit("/", 1)[-1]

    page = client.get(f"/app/reviews/{review_id}")
    assert page.status_code == 200
    assert "工具轨迹" in page.text
    assert "复核处置备忘录" in page.text
    assert page.text.count('class="review-table trace"') == 1
    assert len(re.findall(r"<tr", page.text)) >= 2

    body = "人工复核：先补齐缺失字段，再重新校验锁定。"
    saved = client.post(
        f"/app/reviews/{review_id}/memo",
        data={
            "memo_body": body,
            "expected_revision": "1",
        },
        follow_redirects=False,
    )
    assert saved.status_code == 303
    page = client.get(f"/app/reviews/{review_id}?saved=1")
    assert "复核备忘录已保存" in page.text
    assert body in page.text

    stale = client.post(
        f"/app/reviews/{review_id}/memo",
        data={
            "memo_body": "旧页面这次编辑不能丢。",
            "expected_revision": "1",
        },
        follow_redirects=False,
    )
    assert stale.status_code == 409
    assert "旧页面这次编辑不能丢" in stale.text
    assert "可直接再次保存" in stale.text
    assert 'name="expected_revision" value="2"' in stale.text

    recovered = client.post(
        f"/app/reviews/{review_id}/memo",
        data={
            "memo_body": "旧页面这次编辑不能丢。",
            "expected_revision": "2",
        },
        follow_redirects=False,
    )
    assert recovered.status_code == 303

    exported = client.get(f"/app/reviews/{review_id}.md")
    assert exported.status_code == 200
    assert "旧页面这次编辑不能丢" in exported.text


class FeedbackModel(FakeReviewModel):
    """同一条任务里按上一步工具的真实返回值改选动作。"""

    def plan_trace(self, context, history):
        last = history[-1]
        if last["tool"] == "version_context":
            return {"action": "issues", "args": {}, "reason": "先读问题清单"}
        if last["tool"] == "issues":
            if last.get("error"):
                return {"action": "finish", "args": {}, "reason": "问题清单读取失败，停止并请人工确认"}
            items = last.get("result", {}).get("items") or []
            if items:
                return {
                    "action": "cue_context",
                    "args": {"cue_no": items[0]["cue_no"]},
                    "reason": "读到问题，继续看第一条提示",
                }
            return {"action": "finish", "args": {}, "reason": "工具返回没有问题，结束"}
        return {"action": "finish", "args": {}, "reason": "资料足够"}


def test_same_planner_branches_on_controlled_tool_result(monkeypatch):
    from cue_sheet.app import review as review_mod

    view = _dirty_view()
    real = review_mod.execute_tool
    mode = {"value": "dirty"}

    def controlled(name, args, context):
        if name == "issues":
            if mode["value"] == "error":
                raise review_mod.ReviewError("问题清单暂时不可读")
            if mode["value"] == "clean":
                return {"items": [], "count": 0, "by_code": {}, "summary": "领域层校验未发现问题。"}
        return real(name, args, context)

    monkeypatch.setattr(review_mod, "execute_tool", controlled)
    model = FeedbackModel()

    dirty = run_review(view, model, model_label="fake")
    assert dirty["tool_trace"][1]["tool"] == "issues"
    assert dirty["tool_trace"][2]["tool"] == "cue_context"
    assert dirty["tool_trace"][2]["args"]["cue_no"] == dirty["tool_trace"][1]["result"]["items"][0]["cue_no"]

    mode["value"] = "clean"
    clean = run_review(view, model, model_label="fake")
    assert clean["tool_trace"][1]["result"]["count"] == 0
    assert clean["tool_trace"][2]["tool"] == "finish"

    mode["value"] = "error"
    failed = run_review(view, model, model_label="fake")
    assert "不可读" in failed["tool_trace"][1]["error"]
    assert failed["tool_trace"][2]["tool"] == "finish"
    assert "读取失败" in failed["tool_trace"][2]["summary"]
