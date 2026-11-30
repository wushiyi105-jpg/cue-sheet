import pytest

from cue_sheet.domain.errors import DomainError
from cue_sheet.domain.sequence import (
    ROLE_DEFAULTS,
    group_label,
    normalize_cues,
    role_code,
    simultaneous_groups,
    validate_sheet,
)

ROLES = [dict(role) for role in ROLE_DEFAULTS]


def _cue(no="Q01", order=10, **overrides):
    row = {"cue_no": no, "sort_order": order, "act": "第一幕", "scene": "序",
           "action": "开场灯", "role_code": "LX", "trigger_text": "场记板落下",
           "location": "舞台前区", "duration_sec": 3, "note": ""}
    row.update(overrides)
    return row


def test_alias_and_unknown_role():
    assert role_code("灯光", ROLES) == "LX"
    assert role_code("sound", ROLES) == "SND"
    assert role_code("司仪", ROLES) == "HOST"
    assert role_code("特效", ROLES) == "特效"


def test_normalize_sorts_and_keeps_same_order():
    rows = [_cue("Q02", 80, action="顶光压暗"), _cue("Q01", 80, action="雨声渐入"), _cue("Q03", 20)]
    cues = normalize_cues(rows, ROLES)
    assert [c["cue_no"] for c in cues] == ["Q03", "Q01", "Q02"]
    assert simultaneous_groups(cues) == {80: ["Q01", "Q02"]}
    assert group_label(cues, cues[1]) == "Q01 / Q02"


def test_normalize_rejects_negative_order_and_bad_duration():
    with pytest.raises(DomainError, match="不能为负数"):
        normalize_cues([_cue(order=-1)], ROLES)
    with pytest.raises(DomainError, match="0–3600"):
        normalize_cues([_cue(duration_sec=3601)], ROLES)


def test_validate_sheet_collects_duplicate_missing_and_unknown():
    cues = [
        _cue("Q01", 10),
        _cue("Q01", 20, action=""),
        _cue("Q02", 30, act="", trigger_text="", role_code=""),
        _cue("Q03", 40, role_code="XX"),
    ]
    codes = [issue["code"] for issue in validate_sheet(cues, ROLES)]
    assert "duplicate_no" in codes
    assert "missing_action" in codes
    assert "missing_act" in codes
    assert "missing_trigger" in codes
    assert "missing_role" in codes
    assert "unknown_role" in codes


def test_empty_sheet_has_one_clear_issue():
    issues = validate_sheet([], ROLES)
    assert issues == [{"code": "empty", "cue_no": "", "message": "提示单还是空的"}]
