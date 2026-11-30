import pytest

from cue_sheet.domain.errors import DomainError
from cue_sheet.domain.script import parse_script, script_hash
from cue_sheet.iface.config import PRODUCT


def test_sample_script_has_two_acts_twelve_cues_and_one_simultaneous_pair():
    cues = parse_script(PRODUCT["sample_script"])
    assert len(cues) == 12
    assert {cue["act"] for cue in cues} == {"第一幕", "第二幕"}
    groups = {}
    for cue in cues:
        if cue["same_group"]:
            groups.setdefault(cue["same_group"], []).append(cue["cue_no"])
    assert groups == {"雷雨同刻": ["Q08", "Q09"]}
    by_no = {cue["cue_no"]: cue for cue in cues}
    assert by_no["Q08"]["sort_order"] == by_no["Q09"]["sort_order"]
    assert by_no["Q01"]["role_code"] == "LX"
    assert by_no["Q02"]["role_code"] == "HOST"


def test_short_six_column_form_and_comment_lines():
    text = """
    # 标题
    // 备注
    编号 | 幕 | 动作 | 岗位 | 触发句 | 位置
    [L01] | 第一幕 | 开场 | 灯光 | 场记板 | 前区
    """
    cues = parse_script(text)
    assert cues[0]["cue_no"] == "L01"
    assert cues[0]["scene"] == ""
    assert cues[0]["location"] == "前区"


def test_duplicate_number_is_rejected():
    text = "Q01 | 第一幕 | 序 | 开场 | 灯光 | 板落\nQ01 | 第一幕 | 序 | 再开 | 灯光 | 板落"
    with pytest.raises(DomainError, match="重复"):
        parse_script(text)


def test_missing_fields_and_bad_duration_are_rejected():
    with pytest.raises(DomainError, match="字段不足"):
        parse_script("Q01 | 第一幕 | 开场")
    with pytest.raises(DomainError, match="时长不是整数"):
        parse_script("Q01 | 第一幕 | 序 | 开场 | 灯光 | 板落 | 前区 | abc")


def test_hash_is_stable():
    text = "Q01 | 第一幕 | 序 | 开场 | 灯光 | 板落"
    assert script_hash(text) == script_hash(text)
    assert len(script_hash(text)) == 64
