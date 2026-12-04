from typer.testing import CliRunner

from cue_sheet.__main__ import app

runner = CliRunner()


def test_demo_and_doctor():
    demo = runner.invoke(app, ["demo"])
    assert demo.exit_code == 0, demo.output
    assert "Q05" in demo.output
    doctor = runner.invoke(app, ["doctor"])
    assert doctor.exit_code == 0, doctor.output
    assert "version: 0.1.10" in doctor.output


def test_export_creates_real_files(tmp_path):
    out = tmp_path / "examples"
    result = runner.invoke(app, ["export", "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert (out / "determinism.json").exists()
    assert "Q06,第一幕,码头,换景,舞台" in (out / "cue-sheet-mist-v2.csv").read_text(encoding="utf-8")
    assert "已跳过" in (out / "cue-sheet-mist-v1-run.csv").read_text(encoding="utf-8")
    assert (out / "cue-sheet-role-lx.md").read_text(encoding="utf-8").count("Q01") >= 1
