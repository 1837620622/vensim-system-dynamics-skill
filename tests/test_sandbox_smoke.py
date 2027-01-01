"""沙箱冒烟（默认 CI 必跑；纯 Linux 无显示环境，零 GUI 依赖）。

端到端走一遍日常主路径：
goal（建模 → 诊断 → 实验 → 出图 → 报告）→ diagnose CLI → simulate（JSON + 长表）→
Python 出图（1080p 三风格、4K、相位、小多图）→ 结构图 PNG；
并用像素/几何读回断言：空白占比、图例不压曲线、每条曲线单个编号、相位等比例、配色一致、
结构图渲染文本没有「< 」「 >」空格。
"""

import contextlib
import io
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/vensim-skill"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

import skill_cli  # noqa: E402
from result_plotting import (  # noqa: E402
    OKABE_ITO,
    export_figures,
    lines_figure,
    load_plot_config,
    phase_figure,
    read_result_csv,
)

INVENTORY = SKILL / "assets/examples/inventory_zh.mdl"
EV_MODEL = SKILL / "assets/examples/ev_adoption_zh.mdl"


def run_cli(argv):
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
        return skill_cli.main([str(item) for item in argv])


def ink_ratios(path):
    from PIL import Image, ImageChops

    with Image.open(path) as image:
        gray = image.convert("L")
        width, height = gray.size
        mask = ImageChops.invert(gray).point(lambda value: 255 if value > 8 else 0)
        box = mask.getbbox()
    assert box is not None
    bw, bh = box[2] - box[0], box[3] - box[1]
    return {
        "size": (width, height),
        "width_ratio": bw / width,
        "height_ratio": bh / height,
        "area_ratio": bw * bh / (width * height),
    }


def test_sandbox_smoke_full_python_pipeline(tmp_path, monkeypatch):
    pytest.importorskip("matplotlib")
    pytest.importorskip("PIL")

    # 1. 目标驱动：建模（标准结构模板）→ 诊断 → 扰动实验 → 出图 → 导出 → 报告
    goal_path = tmp_path / "goal.json"
    goal_path.write_text(
        json.dumps(
            {
                "title": "沙箱冒烟：一阶衰减",
                "model": {"molecule": "first_order_decay"},
                "study": {
                    "mode": "perturb",
                    "variables": ["库存"],
                    "parameters": ["衰减时间"],
                    "changes": [-0.2, 0.2],
                },
                "outputs": {
                    "variables": ["库存"],
                    "formats": ["png"],
                    "sizes": ["1080p"],
                    "styles": ["default", "report"],
                    "plots": ["lines"],
                },
                "acceptance": {
                    "diagnose_errors": 0,
                    "diagnose_warnings_max": 0,
                    "strict_check": True,
                    "strict_visual": True,
                    "dt_check": True,
                    "dt_tolerance": 0.01,
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    goal_out = tmp_path / "goal_out"
    assert run_cli(["goal", "run", goal_path, "--output-dir", goal_out]) == 0
    summary = json.loads((goal_out / "goal_summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "passed"
    for stage in ("model", "validate", "study", "export", "report"):
        assert summary["stages"][stage]["status"] == "passed", stage
    assert (goal_out / "stages/model/model.mdl").is_file()
    assert (goal_out / "stages/validate/diagnose.json").is_file()
    assert (goal_out / "report.md").is_file() and (goal_out / "report.html").is_file()

    # 2. diagnose CLI（自带示例应无问题）
    diag_path = tmp_path / "diagnose.json"
    assert run_cli(["diagnose", INVENTORY, "--output", diag_path]) == 0
    assert json.loads(diag_path.read_text(encoding="utf-8"))["status"] == "pass"

    # 3. simulate：JSON 结构化 + CSV 长表
    json_out = tmp_path / "base.json"
    assert (
        run_cli(
            [
                "simulate",
                INVENTORY,
                "--var",
                "库存",
                "--var",
                "补货",
                "--output",
                json_out,
                "--format",
                "json",
            ]
        )
        == 0
    )
    payload = json.loads(json_out.read_text(encoding="utf-8"))
    assert payload["metadata"]["export_format"] == "json"
    assert set(payload["variables"]) == {"库存", "补货"}
    assert payload["metadata"]["model_constants"]
    long_out = tmp_path / "long.csv"
    assert (
        run_cli(
            [
                "simulate",
                INVENTORY,
                "--var",
                "库存",
                "--var",
                "补货",
                "--output",
                long_out,
                "--long",
            ]
        )
        == 0
    )
    results, variables = read_result_csv(long_out)
    assert set(variables) == {"库存", "补货"}

    # 4. Python 出图：1080p 三风格、4K、相位、小多图（全部无显示环境生成）
    manifests = []
    for style in ("default", "plain", "report"):
        path = tmp_path / f"lines_{style}.png"
        export_figures(results, ["库存"], path, theme=style, size="1080p")
        ratios = ink_ratios(path)
        assert ratios["size"] == (1920, 1080)
        assert ratios["width_ratio"] >= 0.90 and ratios["height_ratio"] >= 0.85
        assert ratios["area_ratio"] >= 0.78
        manifests.append(path.with_suffix(".plot.json"))
    big = tmp_path / "lines_4k.png"
    export_figures(results, ["库存"], big, theme="report", size="4k")
    assert ink_ratios(big)["size"] == (3840, 2160)
    assert ink_ratios(big)["area_ratio"] >= 0.78
    manifests.append(big.with_suffix(".plot.json"))
    phase = tmp_path / "phase.png"
    export_figures(
        results, ["库存"], phase, style="phase", x_variable="补货", theme="report", size="4k"
    )
    phase_ratios = ink_ratios(phase)
    assert phase_ratios["size"] == (3840, 2160)
    assert phase_ratios["width_ratio"] >= 0.90 and phase_ratios["area_ratio"] >= 0.75
    grid = tmp_path / "grid.png"
    export_figures(
        results,
        ["库存", "补货"],
        grid,
        style="grid",
        theme="report",
        size="4k",
        panel_labels=True,
    )
    grid_ratios = ink_ratios(grid)
    assert grid_ratios["size"] == (3840, 2160) and grid_ratios["area_ratio"] >= 0.78
    # 配色一致性：default/report 统一用 Okabe–Ito 色盲安全配色，plain 全黑
    for manifest_path in manifests:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest_path.name == "lines_plain.plot.json":
            assert manifest["plot_config"]["colors"] == ["#000000"]
            assert manifest["palette"] == "black"
        else:
            assert manifest["plot_config"]["colors"] == OKABE_ITO
            assert manifest["palette"] == "okabe-ito"

    # 5. 多条曲线的 plain 图：每条曲线只标一次编号，图例不压曲线；相位图两轴等比例
    goal_series = goal_out / "stages/study/series.csv"
    multi, _ = read_result_csv(goal_series)
    figure = lines_figure(multi, "库存", "Time (Month)", config=load_plot_config(theme="plain"))
    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    axis = figure.axes[0]
    labels = [text for text in axis.texts if (text.get_gid() or "").startswith("curve-label-")]
    assert 1 <= len(labels) <= len(multi)
    assert len({label.get_text() for label in labels}) == len(labels)
    legend = axis.get_legend()
    legend_box = legend.get_window_extent(renderer).extents
    for line in axis.lines:
        import numpy as np

        xs = np.asarray(line.get_xdata(), dtype=float)
        ys = np.asarray(line.get_ydata(), dtype=float)
        points = axis.transData.transform(np.column_stack([xs, ys]))
        inside = (
            (points[:, 0] > legend_box[0] + 1)
            & (points[:, 0] < legend_box[2] - 1)
            & (points[:, 1] > legend_box[1] + 1)
            & (points[:, 1] < legend_box[3] - 1)
        )
        assert not inside.any()
    phase_demo = phase_figure(
        results, "库存", "补货", "补货 (件/Month)", config=load_plot_config(theme="report")
    )
    # 库存(件) vs 补货(件/Month) 量纲不同：自适应坐标并给出量纲提示。
    assert phase_demo.axes[0].get_aspect() == "auto"
    assert any("Units differ" in text.get_text() for text in phase_demo.axes[0].texts)

    # 6. 结构图 PNG（复杂示例 4K）：像素尺寸、留白，渲染文本没有「< 」「 >」多余空格
    from matplotlib.axes import Axes
    from sketch_preview import render_preview

    recorded = []
    original_text = Axes.text

    def spy(self, x, y, s, *args, **kwargs):
        recorded.append(str(s))
        return original_text(self, x, y, s, *args, **kwargs)

    monkeypatch.setattr(Axes, "text", spy)
    sketch = tmp_path / "sketch_ev_4k.png"
    report = render_preview(EV_MODEL, sketch, size="4k")
    assert report["width_px"] == 3840 and report["height_px"] == 2160
    sketch_ratios = ink_ratios(sketch)
    assert sketch_ratios["size"] == (3840, 2160) and sketch_ratios["area_ratio"] >= 0.55
    assert recorded
    assert not [text for text in recorded if "< " in text or " >" in text]
    assert any(text.startswith("<") and text.endswith(">") for text in recorded)
