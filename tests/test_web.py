from fastapi.testclient import TestClient

from cue_sheet.adapters.db import store
from cue_sheet.iface.web import app

client = TestClient(app)


def _pages():
    return [
        "/", "/app", "/app/shows", "/app/shows/show-mist-harbor",
        "/app/shows/show-mist-harbor/versions/ver-mist-v1",
        "/app/shows/show-mist-harbor/versions/ver-mist-v2",
        "/app/runs", "/app/runs/run-today-1130", "/app/runs/run-dress-1129",
        "/app/shows/show-mist-harbor/versions/ver-mist-v1/roles",
        "/app/shows/show-mist-harbor/versions/ver-mist-v1/roles/LX",
        "/app/assistant", "/app/settings", "/app/settings/ai", "/app/me", "/help", "/health",
    ]


def test_all_pages_render():
    for path in _pages():
        response = client.get(path)
        assert response.status_code == 200, (path, response.status_code, response.text[:400])


def test_landing_shows_real_sample_numbers():
    response = client.get("/")
    assert "Cue Sheet" in response.text
    assert "12" in response.text
    assert "《雾港》校园版" in response.text


def test_active_run_shows_current_previous_next_and_same_time():
    response = client.get("/app/runs/run-today-1130")
    assert "Q05" in response.text
    assert "追光" in response.text
    assert "上一条" in response.text and "下一条" in response.text
    assert "Q06" in response.text
    response = client.get("/app/runs/run-dress-1129")
    assert "已跳过" in response.text
    assert "同刻" in client.get("/app/shows/show-mist-harbor/versions/ver-mist-v1").text


def test_version_save_reorder_then_conflict_and_lock():
    rows = [
        ("Q01", 10, "第一幕", "序", "开场灯", "LX", "场记板落下", "舞台前区", "3"),
        ("Q02", 20, "第一幕", "序", "主持人登场", "HOST", "开场灯亮", "上场口", "5"),
        ("Q03", 30, "第一幕", "雾起", "主角上场", "STG", "主持人报幕结束", "上场口", "4"),
        ("Q04", 40, "第一幕", "雾起", "音乐起", "SND", "主角站定", "调音台", "12"),
        ("Q06", 50, "第一幕", "码头", "换景", "STG", "台词：我们走吧", "舞台后区", "15"),
        ("Q05", 60, "第一幕", "码头", "追光", "LX", "第一句独白", "舞台中区", "20"),
        ("Q07", 70, "第二幕", "雷雨", "雷声", "SND", "窗外闪电", "调音台", "6"),
        ("Q08", 80, "第二幕", "雷雨", "雨声渐入", "SND", "雷声落下", "调音台", "18"),
        ("Q09", 80, "第二幕", "雷雨", "顶光压暗", "LX", "雷声落下", "舞台中区", "2"),
        ("Q10", 90, "第二幕", "灯塔", "终场独白追光", "LX", "最后一段独白", "舞台前区", "45"),
        ("Q11", 100, "第二幕", "谢幕", "谢幕音乐", "SND", "演员鞠躬", "调音台", "30"),
        ("Q12", 110, "第二幕", "谢幕", "散场灯", "LX", "幕落", "观众席", "3"),
    ]
    form = {
        "base_revision": "2", "title": "换景前置草稿", "version_note": "把 Q06 换景提到 Q05 追光之前",
        "cue_no": [row[0] for row in rows], "sort_order": [str(row[1]) for row in rows],
        "act": [row[2] for row in rows], "scene": [row[3] for row in rows],
        "action": [row[4] for row in rows], "role_code": [row[5] for row in rows],
        "trigger_text": [row[6] for row in rows], "location": [row[7] for row in rows],
        "duration_sec": [row[8] for row in rows],
        "note": ["", "", "", "", "换景提前", "", "", "", "", "", "", ""],
    }
    response = client.post("/app/shows/show-mist-harbor/versions/ver-mist-v2", data=form, follow_redirects=False)
    assert response.status_code == 303, response.text
    version = store.version("ver-mist-v2")
    assert version["revision"] == 3
    cues = store.cues("ver-mist-v2")
    assert [cue["cue_no"] for cue in cues][4:6] == ["Q06", "Q05"]
    assert next(cue for cue in cues if cue["cue_no"] == "Q06")["note"] == "换景提前"

    stale = client.post("/app/shows/show-mist-harbor/versions/ver-mist-v2", data=form, follow_redirects=False)
    assert stale.status_code == 409
    assert "刷新" in stale.text or "过期" in stale.text

    locked = client.post("/app/shows/show-mist-harbor/versions/ver-mist-v2/lock",
                         data={"base_revision": "3"}, follow_redirects=False)
    assert locked.status_code == 303
    assert store.version("ver-mist-v2")["status"] == "locked"
    assert store.version("ver-mist-v2")["revision"] == 4

    after_lock = client.post("/app/shows/show-mist-harbor/versions/ver-mist-v2", data=form, follow_redirects=False)
    assert after_lock.status_code == 400
    assert "已锁定" in after_lock.text


def test_lock_rejects_incomplete_sheet():
    show_id = store.create_show("缺字段测试", "黑匣子")
    version_id = store.create_version(show_id, None, "空表", [])
    response = client.post(f"/app/shows/{show_id}/versions/{version_id}/lock",
                           data={"base_revision": "1"}, follow_redirects=False)
    assert response.status_code == 400
    assert "空的" in response.text


def test_clone_locked_version_and_draft_cannot_start():
    response = client.post("/app/shows/show-mist-harbor/versions/ver-mist-v1/clone", follow_redirects=False)
    assert response.status_code == 303
    location = response.headers["location"]
    new_id = location.rstrip("/").split("/")[-1].split("?")[0]
    clone = store.version(new_id)
    assert clone["based_on_id"] == "ver-mist-v1"
    assert clone["status"] == "draft"
    assert len(store.cues(new_id)) == 12

    start = client.post(f"/app/shows/show-mist-harbor/versions/{new_id}/start",
                        data={"label": "新草稿不能直接走台"}, follow_redirects=False)
    assert start.status_code == 400
    assert "锁定" in start.text


def test_run_mark_note_undo_finish_and_conflict():
    response = client.post("/app/runs/run-today-1130/mark",
                           data={"action": "done", "cue_id": "cue-v1-q05", "revision": "6", "note": "追光位置已修"},
                           follow_redirects=False)
    assert response.status_code == 303
    run = store.run("run-today-1130")
    assert run["cursor"] == 5 and run["revision"] == 7
    assert store.marks("run-today-1130")[4]["state"] == "done"

    stale = client.post("/app/runs/run-today-1130/mark",
                        data={"action": "done", "cue_id": "cue-v1-q05", "revision": "6"},
                        follow_redirects=False)
    assert stale.status_code == 409

    noted = client.post("/app/runs/run-today-1130/mark",
                        data={"action": "note", "cue_id": "cue-v1-q06", "revision": "7", "note": "换景慢，补记"},
                        follow_redirects=False)
    assert noted.status_code == 303
    assert store.run("run-today-1130")["cursor"] == 5
    assert "换景慢，补记" in [event["note"] for event in store.events("run-today-1130")]

    undo = client.post("/app/runs/run-today-1130/mark",
                       data={"action": "undo", "cue_id": "", "revision": "8"}, follow_redirects=False)
    assert undo.status_code == 303
    assert store.run("run-today-1130")["cursor"] == 5
    undo2 = client.post("/app/runs/run-today-1130/mark",
                        data={"action": "undo", "cue_id": "", "revision": "9"}, follow_redirects=False)
    assert undo2.status_code == 303
    assert store.run("run-today-1130")["cursor"] == 4
    assert all(mark["cue_id"] != "cue-v1-q05" for mark in store.marks("run-today-1130"))

    denied = client.post("/app/runs/run-today-1130/finish",
                         data={"revision": "10"}, follow_redirects=False)
    assert denied.status_code == 400
    assert "未执行" in denied.text
    finished = client.post("/app/runs/run-today-1130/finish",
                           data={"revision": "10", "allow_pending": "1"}, follow_redirects=False)
    assert finished.status_code == 303
    run = store.run("run-today-1130")
    assert run["status"] == "completed"
    assert run["cursor"] == 12
    assert len(store.marks("run-today-1130")) == 4


def test_csv_and_markdown_downloads():
    for path in [
        "/app/shows/show-mist-harbor/versions/ver-mist-v1.csv",
        "/app/shows/show-mist-harbor/versions/ver-mist-v1.md",
        "/app/shows/show-mist-harbor/versions/ver-mist-v1/roles/LX.csv",
        "/app/shows/show-mist-harbor/versions/ver-mist-v1/roles/LX.md",
        "/app/runs/run-dress-1129.csv",
        "/app/runs/run-dress-1129.md",
    ]:
        response = client.get(path)
        assert response.status_code == 200, path
        assert "attachment" in response.headers["content-disposition"]
        assert response.text.strip()
    assert "Q01" in client.get("/app/shows/show-mist-harbor/versions/ver-mist-v1.csv").text
    assert "已跳过" in client.get("/app/runs/run-dress-1129.csv").text
    assert "灯光提示单" in client.get("/app/shows/show-mist-harbor/versions/ver-mist-v1/roles/LX.md").text


def test_wrong_show_version_and_missing_run_are_404():
    assert client.get("/app/shows/show-mist-harbor/versions/not-exist").status_code == 404
    assert client.get("/app/runs/not-exist").status_code == 404
    assert client.get("/app/shows/show-mist-harbor/versions/ver-night-v1").status_code == 404


def test_create_show_seeds_roles():
    response = client.post("/app/shows/new", data={"title": "新演出", "venue": "排练厅", "note": "测试"},
                           follow_redirects=False)
    assert response.status_code == 303
    show_id = response.headers["location"].split("/app/shows/")[1].split("?")[0]
    assert len(store.roles(show_id)) == 5


def test_settings_save_banner_and_refresh(tmp_path, monkeypatch):
    from cue_sheet.iface import web
    from cue_sheet.iface.settings_store import SettingsStore

    store = SettingsStore(tmp_path / "settings.json", default_unit="条")
    monkeypatch.setattr(web, "settings_store", store)
    c = TestClient(web.app)
    response = c.post(
        "/app/settings",
        data={"display_name": "罗师傅", "unit": "条"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/app/settings?saved=1"

    saved = c.get("/app/settings?saved=1")
    assert 'role="status"' in saved.text
    assert "设置已保存。" in saved.text
    assert 'value="罗师傅"' in saved.text
    assert 'value="条"' in saved.text

    refreshed = c.get("/app/settings")
    assert "设置已保存。" not in refreshed.text
    assert 'value="罗师傅"' in refreshed.text
    assert 'value="条"' in refreshed.text
