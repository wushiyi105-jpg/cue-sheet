"""产品配置：文案、样例和主题。"""
from __future__ import annotations

from typing import Any

PRODUCT: dict[str, Any] = {
    "name": "Cue Sheet",
    "scope": "local",
    "slug": "cue-sheet",
    "pkg": "cue_sheet",
    "version": "0.1.10",
    "cn": "演出提示单",
    "kicker": "舞台走台与岗位提示",
    "headline": "下一声灯，下一句台词，谁按。",
    "deck": "把剧本标注整理成按幕、按岗位的提示单；锁定版本后进入走台，只突出当前和下一条。",
    "action": "导入剧本并生成草稿",
    "steps": ["导入剧本标注", "接线岗位与顺序", "锁定版本走台"],
    "fields": [
        {"name": "script_text", "label": "带提示标注的剧本", "rows": 18},
    ],
    "sample_script": """# 《雾港》校园版 · 围读标注
Q01 | 第一幕 | 序 | 开场灯 | 灯光 | 场记板落下 | 舞台前区 | 3
Q02 | 第一幕 | 序 | 主持人登场 | 主持 | 开场灯亮 | 上场口 | 5
Q03 | 第一幕 | 雾起 | 主角上场 | 舞台 | 主持人报幕结束 | 上场口 | 4
Q04 | 第一幕 | 雾起 | 音乐起 | 音响 | 主角站定 | 调音台 | 12
Q05 | 第一幕 | 码头 | 追光 | 灯光 | 第一句独白 | 舞台中区 | 20
Q06 | 第一幕 | 码头 | 换景 | 舞台 | 台词：我们走吧 | 舞台后区 | 15
Q07 | 第二幕 | 雷雨 | 雷声 | 音响 | 窗外闪电 | 调音台 | 6
Q08 | 第二幕 | 雷雨 | 雨声渐入 | 音响 | 雷声落下 | 调音台 | 18 | 雷雨同刻
Q09 | 第二幕 | 雷雨 | 顶光压暗 | 灯光 | 雷声落下 | 舞台中区 | 2 | 雷雨同刻
Q10 | 第二幕 | 灯塔 | 终场独白追光 | 灯光 | 最后一段独白 | 舞台前区 | 45
Q11 | 第二幕 | 谢幕 | 谢幕音乐 | 音响 | 演员鞠躬 | 调音台 | 30
Q12 | 第二幕 | 谢幕 | 散场灯 | 灯光 | 幕落 | 观众席 | 3
""",
    "theme": {
        "bg": "#111316",
        "surface": "#1b1e23",
        "surface2": "#22262d",
        "ink": "#f4efe4",
        "muted": "#aaa69c",
        "line": "#3a3e46",
        "accent": "#e6ad45",
        "accent2": "#8db8d8",
        "danger": "#e17a63",
        "good": "#8bc9a2",
        "radius": "6px",
        "font": '"Segoe UI", system-ui, sans-serif',
        "display": 'Georgia, "Times New Roman", serif',
    },
    "layout": "console",
}
