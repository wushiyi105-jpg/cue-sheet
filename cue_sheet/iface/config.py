"""产品配置：文案、字段、样例和主题只在这里改。"""

PRODUCT = {
  "name": "Cue Sheet",
  "scope": "local",
  "slug": "cue-sheet",
  "pkg": "cue_sheet",
  "cn": "演出提示单",
  "kicker": "按顺序确认的走台提示",
  "headline": "下一声灯，下一句台词，谁按。",
  "deck": "按幕整理提示顺序、岗位和触发句；重复编号和缺岗位先挡住，排练时逐条标记执行。",
  "action": "锁定提示单",
  "steps": [
    "录入剧本提示",
    "校验顺序与岗位",
    "导出台本"
  ],
  "fields": [
    {
      "name": "cues",
      "label": "提示（no,act,cue,dept,trigger）",
      "rows": 14
    },
    {
      "name": "marks",
      "label": "排练标记（no,status）",
      "rows": 10
    }
  ],
  "sample": {
    "cues": "no,act,cue,dept,trigger\n1,一,开场灯,灯光,场记板\n2,一,主角上场,舞台,门开\n3,一,音乐起,音响,主角站定\n4,一,换景,舞台,台词“走吧”\n5,二,追光,灯光,主角独白\n6,二,音效,音响,雷声\n7,二,闭幕,舞台,最后一句\n8,二,谢幕,主持,幕落\n9,二,返场,主持,掌声\n10,二,散场,场务,返场结束",
    "marks": "no,status\n1,执行\n2,执行\n3,执行\n4,跳过\n5,执行"
  },
  "theme": {
    "bg": "#16181d",
    "surface": "#23262d",
    "ink": "#f2eee5",
    "muted": "#a7a49c",
    "line": "#3b3f47",
    "accent": "#e2a93b",
    "accent2": "#8fb6d9",
    "radius": "4px",
    "font": "system-ui, sans-serif",
    "serif": "Georgia, serif"
  },
  "layout": "queue"
}
