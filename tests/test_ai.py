from fastapi.testclient import TestClient

from cue_sheet.app.assistant import generate_cue_draft
from cue_sheet.iface import web
from cue_sheet.iface.settings_store import SettingsStore
from cue_sheet.ports.model_client import ModelError

TEXT = """Q01 | 第一幕 | 序 | 开场灯 | 灯光 | 场记板落下 | 舞台前区 | 3
Q02 | 第一幕 | 序 | 主持人登场 | 主持 | 开场灯亮 | 上场口 | 5
Q03 | 第二幕 | 雷雨 | 雷声 | 音响 | 窗外闪电 | 调音台 | 6
Q04 | 第二幕 | 雷雨 | 顶光压暗 | 灯光 | 雷声落下 | 舞台中区 | 2"""


class FakeModel:
    def __init__(self, payload):
        self.payload = payload

    def propose_fields(self, text: str):
        assert text.strip()
        return self.payload

    def test_connection(self):
        return None


class FailingModel:
    def propose_fields(self, text: str):
        raise ModelError("timeout", "模型请求超过 20 秒")

    def test_connection(self):
        raise ModelError("http", "Key 无效或没有权限")


def _store(tmp_path):
    return SettingsStore(tmp_path / "settings.json")


def test_generate_draft_reads_cues_and_marks_missing():
    draft = generate_cue_draft(TEXT, FakeModel({"cues": [
        {"cue_no": "Q01", "act": "第一幕", "action": "开场灯", "role": "灯光", "trigger": "板落",
         "duration_sec": 3},
        {"cue_no": "Q02", "act": "第二幕", "action": "雷声", "role": "音响", "trigger": "闪电",
         "same_group": "雷雨"},
        {"cue_no": "Q03", "act": "第二幕", "action": "压暗", "role": "灯光", "trigger": "雷停",
         "same_group": "雷雨"},
        {"cue_no": "Q04", "action": "缺幕"},
    ]}), "fake-model")
    assert len(draft["cues"]) == 4
    assert draft["cues"][1]["sort_order"] == draft["cues"][2]["sort_order"]
    assert draft["cues"][0]["role_code"] == "LX"
    assert any("Q04 缺少幕" in item for item in draft["missing"])
    assert draft["field_proposals"][0]["status"] == "待确认"
    assert draft["needs_review"] is True


def test_generate_draft_rejects_duplicate_and_empty():
    try:
        generate_cue_draft("原文", FakeModel({"cues": [{"cue_no": "Q01"}, {"cue_no": "Q01"}]}))
    except ModelError as exc:
        assert "重复" in exc.message
    else:
        raise AssertionError("重复编号应失败")
    try:
        generate_cue_draft("   ", FakeModel({"cues": []}))
    except ModelError as exc:
        assert exc.code == "empty_input"
    else:
        raise AssertionError("空输入应失败")


def test_settings_save_encrypts_key_without_calling_model(tmp_path, monkeypatch):
    store = _store(tmp_path)
    monkeypatch.setattr(web, "settings_store", store)

    def should_not_call(config):
        raise AssertionError("保存配置不应请求模型")

    monkeypatch.setattr(web, "build_model_client", should_not_call)
    client = TestClient(web.app)
    response = client.post("/app/settings/ai", follow_redirects=False,
                           data={"base_url": "https://example.com/v1", "model": "fake-model",
                                 "api_key": "sk-test-1234"})
    assert response.status_code == 303
    raw = (tmp_path / "settings.json").read_text("utf-8")
    assert "sk-test-1234" not in raw
    assert store.ai_view()["key_mask"].endswith("1234")
    assert "••••1234" in client.get("/app/settings/ai").text


def test_assistant_requires_show_and_config_then_keeps_text_on_failure(tmp_path, monkeypatch):
    store = _store(tmp_path)
    monkeypatch.setattr(web, "settings_store", store)
    client = TestClient(web.app)
    no_show = client.post("/app/assistant", data={"text": TEXT})
    assert no_show.status_code == 400
    assert "先选择一个演出" in no_show.text

    no_config = client.post("/app/assistant", data={"show_id": "show-mist-harbor", "text": TEXT})
    assert no_config.status_code == 400
    assert "尚未保存完整" in no_config.text
    assert "Q01" in no_config.text

    store.save_ai("https://example.com/v1", "fake-model", "sk-test-1234")
    monkeypatch.setattr(web, "build_model_client", lambda config: FailingModel())
    failed = client.post("/app/assistant", data={"show_id": "show-mist-harbor", "text": TEXT})
    assert failed.status_code == 400
    assert "模型请求超过 20 秒" in failed.text
    assert "Q01" in failed.text


def test_assistant_draft_links_to_script_page_and_imports(tmp_path, monkeypatch):
    store = _store(tmp_path)
    store.save_ai("https://example.com/v1", "fake-model", "sk-test-1234")
    monkeypatch.setattr(web, "settings_store", store)
    payload = {"cues": [
        {"cue_no": "Q01", "act": "第一幕", "scene": "序", "action": "开场灯", "role": "灯光",
         "trigger": "场记板落下", "location": "舞台前区", "duration_sec": 3},
        {"cue_no": "Q02", "act": "第二幕", "scene": "雷雨", "action": "雷声", "role": "音响",
         "trigger": "窗外闪电", "location": "调音台", "duration_sec": 6},
    ]}
    monkeypatch.setattr(web, "build_model_client", lambda config: FakeModel(payload))
    client = TestClient(web.app)
    response = client.post("/app/assistant", data={"show_id": "show-mist-harbor", "text": TEXT})
    assert response.status_code == 200
    assert "待人工确认" in response.text
    assert "/app/shows/show-mist-harbor/script?draft=" in response.text
    draft_id = response.text.split("script?draft=")[1].split('"')[0]

    page = client.get(f"/app/shows/show-mist-harbor/script?draft={draft_id}")
    assert page.status_code == 200
    assert "Q01" in page.text and "Q02" in page.text

    imported = client.post("/app/shows/show-mist-harbor/script",
                           data={"text": TEXT, "label": "AI 候选导入", "action": "import"},
                           follow_redirects=False)
    assert imported.status_code == 303
    assert "/versions/" in imported.headers["location"]
