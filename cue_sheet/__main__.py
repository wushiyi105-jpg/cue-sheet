"""CLI：python -m cue_sheet web / demo / export / doctor。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import typer
import uvicorn

from cue_sheet.adapters.db import DB_PATH, init_db, seed_database, store
from cue_sheet.app.service import run_view, showcase_data, version_view
from cue_sheet.domain.exports import (
    combos_csv,
    role_csv,
    role_md,
    run_csv,
    run_md,
    version_csv,
    version_md,
)
from cue_sheet.iface.config import PRODUCT

app = typer.Typer(help="Cue Sheet：学校演出与小剧场的走台提示单")
ROOT = Path(__file__).resolve().parents[1]


@app.command()
def web(host: str = "127.0.0.1", port: int = 8000) -> None:
    """启动 Web 工作台。"""
    init_db()
    seed_database()
    uvicorn.run("cue_sheet.iface.web:app", host=host, port=port, reload=False)


@app.command()
def demo(json_out: bool = False) -> None:
    """用内置样例打印当前走台台面。"""
    init_db()
    seed_database()
    data = showcase_data()
    run_data = data.get("run_view")
    if json_out:
        typer.echo(json.dumps(run_data, ensure_ascii=False, indent=2, default=str))
        return
    if not run_data:
        typer.echo("没有进行中的走台。先锁定提示单版本。")
        return
    current = run_data.get("current")
    typer.echo(f"{run_data['show']['title']} · {run_data['run']['label']} · v{run_data['version']['version_no']}")
    typer.echo(f"当前：{current['cue_no']} {current['action']} / {current['role_name']} / 触发：{current['trigger_text']}" if current else "已全部标记")
    typer.echo(f"下一条：{run_data['next']['cue_no'] + ' ' + run_data['next']['action'] if run_data.get('next') else '—'}")
    typer.echo(f"进度：{run_data['progress']['done']} 执行 / {run_data['progress']['skipped']} 跳过 / {run_data['progress']['pending']} 未执行")


@app.command()
def export(out: Path = typer.Option(Path("examples"), "--out", "-o", help="输出目录")) -> None:
    """导出主样例的整版、岗位单和走台记录，附摘要清单。"""
    init_db()
    seed_database()
    out.mkdir(parents=True, exist_ok=True)
    show = store.show("show-mist-harbor")
    version = store.version("ver-mist-v1")
    version2 = store.version("ver-mist-v2")
    run = store.run("run-today-1130")
    if not (show and version and version2 and run):
        typer.echo("种子数据缺失", err=True)
        raise typer.Exit(code=1)
    view = version_view(version["id"])
    view2 = version_view(version2["id"])
    run_data = run_view(run["id"])
    files = {
        "cue-sheet-mist-v1.csv": version_csv(view["version"], view["cues"], view["roles"]),
        "cue-sheet-mist-v1.md": version_md(view["show"], view["version"], view["cues"], view["roles"]),
        "cue-sheet-mist-v2.csv": version_csv(view2["version"], view2["cues"], view2["roles"]),
        "cue-sheet-mist-v2.md": version_md(view2["show"], view2["version"], view2["cues"], view2["roles"]),
        "cue-sheet-mist-v1-run.csv": run_csv(run_data["run"], run_data["cues"], run_data["marks"], run_data["roles"]),
        "cue-sheet-mist-v1-run.md": run_md(run_data["show"], run_data["version"], run_data["run"], run_data["cues"], run_data["marks"], run_data["roles"]),
        "cue-sheet-roles.csv": combos_csv(view["show"], view["version"], view["roles"], view["cues"]),
        "cue-sheet-role-lx.csv": role_csv(view["role_stats"][0], [c for c in view["cues"] if c["role_code"] == "LX"]),
        "cue-sheet-role-lx.md": role_md(view["show"], view["version"], view["role_stats"][0], [c for c in view["cues"] if c["role_code"] == "LX"]),
    }
    hashes = {}
    for name, content in files.items():
        path = out / name
        path.write_text(content, encoding="utf-8", newline="\n")
        hashes[name] = hashlib.sha256(content.encode("utf-8")).hexdigest()
    manifest = {"show": show["id"], "versions": [version["id"], version2["id"]],
                "revision": version["revision"], "draft_revision": version2["revision"],
                "run": run["id"], "files": hashes}
    (out / "determinism.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    typer.echo(f"导出 {len(files)} 个文件到 {out.resolve()}")
    typer.echo(json.dumps(hashes, ensure_ascii=False, indent=2))


@app.command()
def doctor() -> None:
    """检查数据库、种子和版本。"""
    init_db()
    seed_database()
    typer.echo(f"db: {DB_PATH}")
    typer.echo(f"shows: {len(store.shows())}")
    typer.echo(f"runs: {len(store.runs(limit=100))}")
    typer.echo(f"active: {sum(1 for r in store.runs(limit=100) if r['status'] == 'active')}")
    typer.echo(f"version: {PRODUCT['version']}")


if __name__ == "__main__":
    app()
