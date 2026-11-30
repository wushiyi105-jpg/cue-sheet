from cue_sheet.app.service import run_view, version_view
from cue_sheet.domain.exports import role_csv, role_md, run_csv, run_md, version_csv, version_md


def test_version_csv_md_share_same_order_and_counts():
    data = version_view("ver-mist-v2")
    csv_text = version_csv(data["version"], data["cues"], data["roles"])
    md_text = version_md(data["show"], data["version"], data["cues"], data["roles"])
    lines = csv_text.strip().splitlines()
    assert lines[0].startswith("顺序,编号,幕,场,操作,岗位")
    assert len(lines) == 13
    assert "Q06,第一幕,码头,换景,舞台" in csv_text
    assert "Q06" in md_text and "12 条" in md_text
    assert "v2" in md_text and "draft" in md_text


def test_role_csv_and_md_only_contain_that_role():
    data = version_view("ver-mist-v1")
    lx = next(role for role in data["role_stats"] if role["code"] == "LX")
    cues = [cue for cue in data["cues"] if cue["role_code"] == "LX"]
    csv_text = role_csv(lx, cues)
    md_text = role_md(data["show"], data["version"], lx, cues)
    assert "Q01" in csv_text
    assert "Q02" not in csv_text
    assert "灯光提示单" in md_text
    assert "5 条" in md_text


def test_run_csv_md_marks_done_skip_and_pending():
    data = run_view("run-dress-1129")
    csv_text = run_csv(data["run"], data["cues"], data["marks"], data["roles"])
    md_text = run_md(data["show"], data["version"], data["run"], data["cues"], data["marks"], data["roles"])
    assert "已跳过" in csv_text
    assert "10 执行 / 2 跳过" in md_text
    assert "Q05" in md_text and "Q06" in md_text
