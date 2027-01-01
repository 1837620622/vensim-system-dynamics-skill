"""单 MDL 多视图（3 个视图 + 跨视图影子变量）的建模、诊断与逐视图 4K 预览。"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/vensim-skill"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

import diagnose  # noqa: E402
from model_builder import build_model  # noqa: E402
from sketch_geometry import visible  # noqa: E402
from vensim_autolayout import load_mdl  # noqa: E402


def _three_view_spec() -> dict:
    return {
        "name": "三视图库存模型",
        "language": "zh",
        "time": {"initial": 0, "final": 24, "step": 1, "saveper": 1, "unit": "Month"},
        "variables": [
            # View 1 主库：库存与两条流量
            {
                "name": "库存",
                "kind": "stock",
                "view": "主库",
                "initial": "100",
                "unit": "件",
                "equation": "INTEG(流入 - 流出, 100)",
            },
            {
                "name": "流入",
                "kind": "flow",
                "view": "主库",
                "unit": "件/Month",
                "from": None,
                "to": "库存",
                "equation": "补货需求",
            },
            {
                "name": "流出",
                "kind": "flow",
                "view": "主库",
                "unit": "件/Month",
                "from": "库存",
                "to": None,
                "equation": "销售",
            },
            # View 2 需求：需求与销售
            {
                "name": "需求",
                "kind": "constant",
                "view": "需求",
                "unit": "件/Month",
                "equation": "10",
            },
            {
                "name": "销售",
                "kind": "aux",
                "view": "需求",
                "unit": "件/Month",
                "equation": "需求",
            },
            # View 3 供给：补货时间与补货需求（跨视图引用 库存）
            {
                "name": "补货时间",
                "kind": "constant",
                "view": "供给",
                "unit": "Month",
                "equation": "4",
            },
            {
                "name": "补货需求",
                "kind": "aux",
                "view": "供给",
                "unit": "件/Month",
                "equation": "库存 / 补货时间",
            },
        ],
    }


def test_three_view_model_builds_diagnoses_and_previews(tmp_path, monkeypatch):
    pytest.importorskip("matplotlib")
    pytest.importorskip("PIL")
    from matplotlib.axes import Axes
    from PIL import Image
    from sketch_preview import render_preview

    spec_path = tmp_path / "three_views.json"
    spec_path.write_text(json.dumps(_three_view_spec(), ensure_ascii=False), encoding="utf-8")
    model_path = tmp_path / "three_views.mdl"
    text = build_model(_three_view_spec())
    model_path.write_text(text, encoding="utf-8")

    # MDL 语法可读，3 个视图，影子变量默认可见
    _, views = load_mdl(model_path)
    assert [view.name for view in views] == ["主库", "需求", "供给"]
    shadows_by_view = {
        view.name: [obj for obj in view.objects.values() if obj.kind == 10 and obj.is_shadow]
        for view in views
    }
    assert all(visible(obj) for objects in shadows_by_view.values() for obj in objects), (
        "默认应显示影子变量，不得隐藏"
    )
    shadow_names = {obj.name.strip() for objects in shadows_by_view.values() for obj in objects}
    assert {"补货需求", "销售", "库存"} & shadow_names, "跨视图引用应生成 <变量名> 影子变量"

    # diagnose：通过且列出跨视图接口、无孤立/碎视图/隐藏影子问题
    report = diagnose.diagnose_model(model_path)
    assert report["status"] == "pass", report["issues"]
    view_section = report["sections"]["views"]
    assert view_section["count"] == 3
    assert all(item["defined"] >= 1 for item in view_section["per_view"])
    interfaces = {item["variable"]: item for item in view_section["interfaces"]}
    assert "库存" in interfaces and interfaces["库存"]["defined_in"] == "主库"
    assert "供给" in interfaces["库存"]["referenced_in"]
    assert "销售" in interfaces and interfaces["销售"]["defined_in"] == "需求"
    codes = {issue["code"] for issue in report["issues"]}
    assert not codes & {"hidden_shadow", "orphan_shadow", "shadow_inward_arrow", "empty_view"}

    # 逐视图 4K PNG + 总览 PNG，渲染文本没有「< 」「 >」内侧空格
    recorded = []
    original_text = Axes.text

    def spy(self, x, y, s, *args, **kwargs):
        recorded.append(str(s))
        return original_text(self, x, y, s, *args, **kwargs)

    monkeypatch.setattr(Axes, "text", spy)
    for view in views:
        out = tmp_path / f"view_{view.index}.png"
        info = render_preview(model_path, out, size="4k", view_name=view.name)
        assert info["width_px"] == 3840 and info["height_px"] == 2160
        with Image.open(out) as image:
            assert image.size == (3840, 2160)
    overview = tmp_path / "overview.png"
    info = render_preview(model_path, overview, size="4k", view_name="all")
    with Image.open(overview) as image:
        assert max(image.size) >= 3840
    assert info["views"] == ["主库", "需求", "供给"]
    assert not [label for label in recorded if "< " in label or " >" in label]
    assert any(label.startswith("<") and label.endswith(">") for label in recorded)


def test_diagnose_warns_on_hidden_shadow_and_reports_disconnected_components(tmp_path):
    text = build_model(_three_view_spec())
    model_path = tmp_path / "three_views.mdl"
    model_path.write_text(text, encoding="utf-8")
    _, views = load_mdl(model_path)
    shadow = next(
        obj for view in views for obj in view.objects.values() if obj.kind == 10 and obj.is_shadow
    )
    lines = text.splitlines(keepends=True)
    raw = lines[shadow.line_index]
    ending = ""
    body = raw
    for candidate in ("\r\n", "\n"):
        if body.endswith(candidate):
            ending = candidate
            body = body[: -len(candidate)]
            break
    fields = body.split(",")
    fields[9] = "1"  # 隐藏深度 1 → 被隐藏的影子
    lines[shadow.line_index] = ",".join(fields) + ending
    hidden_path = tmp_path / "hidden_shadow.mdl"
    hidden_path.write_text("".join(lines), encoding="utf-8")
    report = diagnose.diagnose_model(hidden_path)
    hidden_issues = [issue for issue in report["issues"] if issue["code"] == "hidden_shadow"]
    assert hidden_issues and hidden_issues[0]["severity"] == "warning"

    # 互不耦合的两个分量 → info 建议拆为独立 .mdl
    disconnected = tmp_path / "disconnected.mdl"

    def eq(name, rhs, unit):
        return f"{name} = {rhs}\n\t~ {unit}\n\t~\n\t|\n"

    disconnected.write_text(
        "{UTF-8}\n"
        + eq("A", "INTEG(B, 1)", "件")
        + eq("B", "0.1", "件/Month")
        + eq("X", "INTEG(Y, 1)", "件")
        + eq("Y", "0.2", "件/Month")
        + eq("INITIAL TIME", "0", "Month")
        + eq("FINAL TIME", "24", "Month")
        + eq("TIME STEP", "1", "Month")
        + eq("SAVEPER", "1", "Month"),
        encoding="utf-8",
    )
    report2 = diagnose.diagnose_model(disconnected)
    component_issues = [
        issue for issue in report2["issues"] if issue["code"] == "disconnected_components"
    ]
    assert component_issues and component_issues[0]["severity"] == "info"
    assert "拆为独立" in component_issues[0]["message"]
