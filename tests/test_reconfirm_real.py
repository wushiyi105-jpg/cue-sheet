"""Cue Sheet D3：用真实持久化的提示单版本走重新确认页。

页面不能靠手工拼上下文字典成立；必须从 seed 库里的 show/version 进入，
并且 409 时零模型请求、合法确认后请求目标就是新配置 B。
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from test_review import FakeReviewModel

from cue_sheet.adapters import db as dbmod
from cue_sheet.app import review_task
from cue_sheet.iface import web
from cue_sheet.iface.settings_store import SettingsStore

CFG_B = {"base_url": "https://b.example.com/v1", "model": "model-b", "api_key": "sk-b"}
CFG_C = {"base_url": "https://c.example.com/v1", "model": "model-c", "api_key": "sk-c"}


def _settings(tmp_path, config: dict[str, str]) -> SettingsStore:
    store = SettingsStore(tmp_path / "settings.json")
    store.save_ai(config["base_url"], config["model"], config["api_key"])
    return store


def _real_version() -> dict:
    versions = dbmod.store.versions("show-mist-harbor")
    assert versions, "seed 库没有提示单版本"
    return versions[0]


def _config_changed_task(version: dict) -> dict:
    token = str(version.get("updated_at") or version.get("revision") or version.get("id") or "")
    config = CFG_B
    state = review_task.new_task({"id": version["id"], "created_at": token}, config, "reconfirm-real", token)
    state, _ = review_task.create_task(state)
    expected = int(state["version"])
    state["status"] = "config_changed"
    state["last_error"] = "模型目的地已变化，需重新确认"
    state["version"] = expected + 1
    review_task.save_task(state, expected)
    return review_task.get_task(state["task_id"]) or state


def test_real_version_reconfirm_rejects_stale_fingerprint_without_model(tmp_path, monkeypatch):
    version = _real_version()
    task = _config_changed_task(version)
    monkeypatch.setattr(web, "settings_store", _settings(tmp_path, CFG_C))
    client = TestClient(web.app)

    page = client.get(f"/app/review-tasks/{task['task_id']}")
    assert page.status_code == 200
    assert "原目的地" in page.text
    assert "b.example.com" in page.text
    assert "待确认新目的地" in page.text
    assert "c.example.com" in page.text
    assert web.review_task.config_fingerprint(CFG_C) in page.text

    called: list[dict] = []

    def should_not_build(config):
        called.append(config)
        raise AssertionError("409 时不应构建模型客户端")

    monkeypatch.setattr(web, "build_model_client", should_not_build)
    stale = client.post(
        f"/app/review-tasks/{task['task_id']}/reconfirm",
        data={"config_fingerprint": web.review_task.config_fingerprint(CFG_B)},
    )
    assert stale.status_code == 409
    assert "确认页已过期" in stale.text
    assert called == []
    saved = review_task.get_task(task["task_id"])
    assert saved is not None and saved["status"] == "config_changed"
    assert saved["config_fingerprint"] == web.review_task.config_fingerprint(CFG_B)


def test_real_version_reconfirm_accepts_b_then_advance_targets_b(tmp_path, monkeypatch):
    version = _real_version()
    task = _config_changed_task(version)
    monkeypatch.setattr(web, "settings_store", _settings(tmp_path, CFG_B))
    client = TestClient(web.app)

    page = client.get(f"/app/review-tasks/{task['task_id']}")
    assert page.status_code == 200
    assert web.review_task.config_fingerprint(CFG_B) in page.text

    seen: list[dict] = []

    def build(config):
        seen.append(dict(config))
        return FakeReviewModel()

    monkeypatch.setattr(web, "build_model_client", build)
    accepted = client.post(
        f"/app/review-tasks/{task['task_id']}/reconfirm",
        data={"config_fingerprint": web.review_task.config_fingerprint(CFG_B)},
        follow_redirects=False,
    )
    assert accepted.status_code == 303
    assert seen == []
    resumed = review_task.get_task(task["task_id"])
    assert resumed is not None and resumed["status"] == "running"
    assert resumed["config_fingerprint"] == web.review_task.config_fingerprint(CFG_B)
    assert resumed["destination"] == "https://b.example.com/v1"

    advanced = client.post(f"/app/review-tasks/{task['task_id']}/advance", follow_redirects=False)
    assert advanced.status_code == 303
    after = review_task.get_task(task["task_id"])
    assert after is not None
    assert seen, f"未构建模型客户端：status={after['status']} error={after.get('last_error')}"
    assert seen[0]["model"] == CFG_B["model"]
