"""出图质量验收：布局留白、比例与视角、配色一致性、标签/图例避让、结构图文本与视图一览。

阈值依据（与 references/RESULT_PLOTS.md 第 6 节一致）：
- 单幅结果图（折线/分位带）与相位图：非背景像素包围盒 ≥ 画布宽 90%、高 85%，面积占比 ≥ 75%；
- 小多图：宽 ≥ 90%、高 ≥ 85%、面积 ≥ 78%；
- 结构图（固定像素尺寸时保持真实长宽比，允许一个方向留白）：面积 ≥ 0.55，且单视图/一览默认按内容收紧；
- 单栏宽 3.5 in（1/4 页宽）时最小有效字号 ≥ 6.0 pt。
"""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/vensim-skill"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

from result_plotting import (  # noqa: E402
    MIN_EFFECTIVE_POINT,
    OKABE_ITO,
    effective_font_points,
    export_figures,
    lines_figure,
    load_plot_config,
    parse_limits,
    parse_palette,
)

EV_MODEL = SKILL / "assets/examples/ev_adoption_zh.mdl"
HEALTH_MODEL = SKILL / "assets/reference_models/health_model.mdL".replace("mdL", "mdl")
INVENTORY_MOLECULE = "inventory_control"


def model_results(scenarios=3):
    times = list(range(0, 61))
    results = []
    for i in range(scenarios):
        stock, flow = [], []
        for t in times:
            stock.append(100 + 100 * (1 - 2.718281828 ** (-t / 8)) + 3 * i)
            flow.append(20 + 1.5 * i + 4 * (t % 5) * 0.3)
        results.append(
            (
                f"情景 {i + 1}",
                SimpleNamespace(
                    times=times,
                    series={"库存": stock, "补货": flow},
                    metadata={
                        "time_unit": "Month",
                        "variable_units": {"库存": "件", "补货": "件/Month"},
                    },
                ),
            )
        )
    return results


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
        "box": box,
        "width_ratio": bw / width,
        "height_ratio": bh / height,
        "area_ratio": bw * bh / (width * height),
    }


def bbox_intersects(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def curve_display_points(axis, results, variable, factor=4):
    import numpy as np

    points = []
    for _, result in results:
        xs = [float(v) for v in result.times]
        ys = [float(v) for v in result.series[variable]]
        dx, dy = [], []
        for i in range(len(xs) - 1):
            for k in range(factor):
                t = k / factor
                dx.append(xs[i] + (xs[i + 1] - xs[i]) * t)
                dy.append(ys[i] + (ys[i + 1] - ys[i]) * t)
        dx.append(xs[-1])
        dy.append(ys[-1])
        points.append(axis.transData.transform(np.column_stack([dx, dy])))
    return points


def all_visible_texts(figure):
    from matplotlib.text import Text

    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    skip = set()
    for axis in figure.axes:
        for ticks, limits in (
            (axis.xaxis.get_major_ticks(), axis.get_xlim()),
            (axis.yaxis.get_major_ticks(), axis.get_ylim()),
        ):
            for tick in ticks:
                loc = tick.get_loc()
                if loc is None or not (limits[0] <= loc <= limits[1]):
                    # 坐标范围之外的刻度文本不会被绘制，不计入裁切检查
                    skip.add(id(tick.label1))
                    skip.add(id(tick.label2))
    output = []
    for artist in figure.findobj(Text):
        if id(artist) in skip:
            continue
        if not artist.get_visible() or not artist.get_text().strip():
            continue
        output.append((artist, artist.get_window_extent(renderer)))
    return output


# ---------------------------------------------------------------------------
# 配色
# ---------------------------------------------------------------------------


def test_palettes_are_colorblind_safe_and_palette_option_overrides(tmp_path):
    default = load_plot_config()
    report = load_plot_config(theme="report")
    plain = load_plot_config(theme="plain")
    assert default["colors"] == OKABE_ITO and default["palette"] == "okabe-ito"
    assert report["colors"] == OKABE_ITO
    assert plain["colors"] == ["#000000"]
    colors, name = parse_palette("okabe-ito")
    assert colors == OKABE_ITO and name == "okabe-ito"
    custom = tmp_path / "palette.json"
    custom.write_text(json.dumps(["#111111", "#EE6677", "#228833"]), encoding="utf-8")
    colors, name = parse_palette(str(custom))
    assert colors == ["#111111", "#EE6677", "#228833"] and name == str(custom)
    loaded = load_plot_config(theme="report", palette=str(custom))
    assert loaded["colors"] == colors and loaded["palette"] == str(custom)
    with pytest.raises(ValueError, match="palette"):
        parse_palette("not-a-palette")
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(["red"]), encoding="utf-8")
    with pytest.raises(ValueError, match="RRGGBB"):
        parse_palette(str(bad))


def test_same_series_keeps_same_colors_across_plot_types_and_sizes(tmp_path):
    pytest.importorskip("matplotlib")
    results = model_results()
    outputs = [
        ("lines_default.png", dict(theme="default", size="1080p")),
        ("lines_report.png", dict(theme="report", size="4k")),
        ("grid_default.png", dict(theme="default", style="grid", size="1080p")),
        ("phase_report.png", dict(theme="report", style="phase", x_variable="补货", size="1080p")),
    ]
    for name, options in outputs:
        export_figures(results, ["库存"], tmp_path / name, **options)
    manifests = [
        json.loads((tmp_path / name).with_suffix(".plot.json").read_text(encoding="utf-8"))
        for name, _ in outputs
    ]
    assert {tuple(m["plot_config"]["colors"]) for m in manifests} == {tuple(OKABE_ITO)}
    assert {tuple(run["name"] for run in m["runs"]) for m in manifests} == {
        ("情景 1", "情景 2", "情景 3")
    }
    assert all(m["palette"] == "okabe-ito" for m in manifests)


# ---------------------------------------------------------------------------
# 曲线编号、图例与文字
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("theme", ["default", "plain"])
def test_curve_labels_appear_once_per_curve_and_never_overlap(tmp_path, theme):
    pytest.importorskip("matplotlib")
    results = model_results()
    config = {**load_plot_config(theme=theme)}
    figure = lines_figure(results, "库存", "Time (Month)", config=config)
    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    axis = figure.axes[0]
    labels = [
        text for text in axis.texts if text.get_gid() and text.get_gid().startswith("curve-label-")
    ]
    assert 1 <= len(labels) <= len(results)
    texts = [text.get_text() for text in labels]
    assert len(set(texts)) == len(texts)  # 每条曲线最多标一次
    boxes = [tuple(text.get_window_extent(renderer).extents) for text in labels]
    axes_box = tuple(axis.get_window_extent(renderer).extents)
    legend = axis.get_legend()
    legend_box = tuple(legend.get_window_extent(renderer).extents) if legend is not None else None
    for i, box in enumerate(boxes):
        assert box[0] >= axes_box[0] and box[2] <= axes_box[2]
        assert box[1] >= axes_box[1] and box[3] <= axes_box[3]
        if legend_box is not None:
            assert not bbox_intersects(box, legend_box)
        for other in boxes[i + 1 :]:
            assert not bbox_intersects(box, other)
    import matplotlib.pyplot as plt

    plt.close(figure)


def test_legend_sits_in_blank_area_not_touching_curves():
    pytest.importorskip("matplotlib")
    import matplotlib.pyplot as plt

    results = model_results()
    for style in ("lines", "band"):
        config = load_plot_config(theme="default")
        from result_plotting import band_figure

        if style == "lines":
            figure = lines_figure(results, "库存", "Time (Month)", config=config)
        else:
            figure = band_figure(results, "库存", "Time (Month)", config=config)
        figure.canvas.draw()
        renderer = figure.canvas.get_renderer()
        axis = figure.axes[0]
        legend = axis.get_legend()
        assert legend is not None
        box = tuple(legend.get_window_extent(renderer).extents)
        for arr in curve_display_points(axis, results, "库存"):
            inside = (
                (arr[:, 0] >= box[0] + 1)
                & (arr[:, 0] <= box[2] - 1)
                & (arr[:, 1] >= box[1] + 1)
                & (arr[:, 1] <= box[3] - 1)
            )
            assert not inside.any(), f"{style} 图例与曲线相交"
        plt.close(figure)


def test_all_text_stays_inside_canvas_for_lines_phase_and_grid():
    pytest.importorskip("matplotlib")
    import matplotlib.pyplot as plt
    from result_plotting import grid_figure, phase_figure

    results = model_results()
    config = load_plot_config(theme="report")
    config["panel_labels"] = True
    figures = [
        lines_figure(results, "库存", "Time (Month)", config=config),
        phase_figure(results, "库存", "补货", "补货 (件/Month)", config=config),
        grid_figure(results, ["库存", "补货"], "Time (Month)", config=config),
    ]
    for figure in figures:
        canvas = tuple(figure.bbox.extents)
        for artist, extent in all_visible_texts(figure):
            box = tuple(extent.extents)
            assert box[0] >= canvas[0] - 1 and box[1] >= canvas[1] - 1, artist.get_text()
            assert box[2] <= canvas[2] + 1 and box[3] <= canvas[3] + 1, artist.get_text()
        plt.close(figure)


# ---------------------------------------------------------------------------
# 布局留白、坐标范围与比例
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("theme", ["default", "plain", "report"])
@pytest.mark.parametrize("size", [None, "1080p", "4k"])
def test_lines_figures_fill_canvas_without_large_blank_margins(tmp_path, theme, size):
    pytest.importorskip("matplotlib")
    name = f"lines_{theme}_{size or 'base'}.png"
    export_figures(model_results(), ["库存"], tmp_path / name, theme=theme, size=size)
    ratios = ink_ratios(tmp_path / name)
    if size == "1080p":
        assert ratios["size"] == (1920, 1080)
    elif size == "4k":
        assert ratios["size"] == (3840, 2160)
    else:
        assert ratios["size"] == (1890, 1140)
    assert ratios["width_ratio"] >= 0.90, ratios
    assert ratios["height_ratio"] >= 0.85, ratios
    assert ratios["area_ratio"] >= 0.78, ratios


def test_phase_and_grid_fill_canvas_without_large_blank_margins(tmp_path):
    pytest.importorskip("matplotlib")
    results = model_results()
    export_figures(
        results, ["库存"], tmp_path / "phase.png", style="phase", x_variable="补货", size="1080p"
    )
    export_figures(results, ["库存", "补货"], tmp_path / "grid.png", style="grid", size="1080p")
    phase = ink_ratios(tmp_path / "phase.png")
    assert phase["width_ratio"] >= 0.90 and phase["height_ratio"] >= 0.85, phase
    assert phase["area_ratio"] >= 0.75, phase
    grid = ink_ratios(tmp_path / "grid.png")
    assert grid["width_ratio"] >= 0.90 and grid["height_ratio"] >= 0.85, grid
    assert grid["area_ratio"] >= 0.78, grid


def test_axis_limits_cover_data_with_rounded_ends_and_no_excess_padding():
    pytest.importorskip("matplotlib")
    import matplotlib.pyplot as plt

    results = model_results()
    figure = lines_figure(results, "库存", "Time (Month)", config=load_plot_config())
    axis = figure.axes[0]
    times = results[0][1].times
    values = [v for _, result in results for v in result.series["库存"]]
    low, high = min(values), max(values)
    span = high - low
    x_lo, x_hi = axis.get_xlim()
    y_lo, y_hi = axis.get_ylim()
    # 横轴正好是模型全程，不截断也不外扩
    assert x_lo == pytest.approx(min(times)) and x_hi == pytest.approx(max(times))
    # 纵轴覆盖全部数据，两端取整且总留白不超过数据跨度的 40%
    assert y_lo <= low and y_hi >= high
    assert (y_hi - y_lo) - span <= 0.4 * span + 1e-9
    ticks = sorted(set(float(t) for t in axis.get_yticks()))
    steps = {round(b - a, 9) for a, b in zip(ticks, ticks[1:], strict=False) if b > a}
    step = min(steps)
    assert all(
        abs(value / step - round(value / step)) < 1e-6 for value in ticks
    )  # 刻度落在整步长上
    plt.close(figure)


def test_phase_has_equal_aspect_start_marker_and_bounded_arrows():
    pytest.importorskip("matplotlib")
    import matplotlib.pyplot as plt
    from result_plotting import phase_figure

    results = model_results()
    config = load_plot_config(theme="report")
    # 库存(件) 与 补货(件/Month) 量纲不同：不强制等比例，改自适应填满并标注量纲提示。
    figure = phase_figure(results, "库存", "补货", "补货 (件/Month)", config=config)
    figure.canvas.draw()
    axis = figure.axes[0]
    assert axis.get_aspect() == "auto"
    x_lo, x_hi = axis.get_xlim()
    y_lo, y_hi = axis.get_ylim()
    xs = [v for _, r in results for v in r.series["补货"]]
    ys = [v for _, r in results for v in r.series["库存"]]
    assert x_lo <= min(xs) and x_hi >= max(xs)
    assert y_lo <= min(ys) and y_hi >= max(ys)
    assert any("Units differ" in text.get_text() for text in axis.texts)
    # 起点：每条曲线一个空心圆标记
    starts = [
        line for line in axis.lines if line.get_linestyle() == "None" and line.get_marker() == "o"
    ]
    assert len(starts) == len(results)
    assert all(
        line.get_markerfacecolor() in ("white", "#ffffff", (1.0, 1.0, 1.0, 1.0)) for line in starts
    )
    # 方向箭头：受控数量（每曲线 phase_arrows 个），不堆砌
    arrows = [text for text in axis.texts if getattr(text, "arrow_patch", None) is not None]
    assert 0 < len(arrows) <= config["phase_arrows"] * len(results)
    plt.close(figure)

    # 同量纲（两轴都标为件）仍保持等比例；指定范围时严格使用给定上下限。
    same = []
    for label, result in results:
        meta = {**result.metadata, "variable_units": {"库存": "件", "补货": "件"}}
        same.append(
            (label, SimpleNamespace(times=result.times, series=result.series, metadata=meta))
        )
    figure = phase_figure(same, "库存", "补货", "补货 (件)", config=config)
    axis = figure.axes[0]
    assert axis.get_aspect() == 1.0
    assert not any("Units differ" in text.get_text() for text in axis.texts)
    plt.close(figure)
    figure = phase_figure(
        same, "库存", "补货", "补货 (件)", config=config, xlim=(10, 25), ylim=(90, 220)
    )
    axis = figure.axes[0]
    assert axis.get_aspect() == 1.0
    assert axis.get_xlim() == pytest.approx((10, 25))
    assert axis.get_ylim() == pytest.approx((90, 220))
    plt.close(figure)


def test_grid_odd_panel_spans_both_columns_and_panel_labels():
    pytest.importorskip("matplotlib")
    import matplotlib.pyplot as plt
    from result_plotting import grid_figure

    results = model_results()
    for _, result in results:
        result.series["流量"] = result.series["补货"]
        result.metadata["variable_units"]["流量"] = "件/Month"
    config = load_plot_config(theme="report")
    config["panel_labels"] = True
    figure = grid_figure(results, ["库存", "补货", "流量"], "Time (Month)", config=config)
    figure.canvas.draw()
    axes = figure.axes
    assert len(axes) == 3
    positions = [axis.get_position() for axis in axes]
    # 2 列网格：前两个并排，第三个横跨两列，没有半个空格
    assert positions[0].width < 0.6 and positions[1].width < 0.6
    assert positions[2].width > positions[0].width * 1.6
    assert positions[2].x0 == pytest.approx(positions[0].x0, abs=0.02)
    # 面板编号 (a)(b)(c)
    labels = [axis.texts[0].get_text() for axis in axes]
    assert labels == ["(a)", "(b)", "(c)"]
    # 各子图共用同一横轴范围
    xlims = [axis.get_xlim() for axis in axes]
    assert all(xlim == pytest.approx(xlims[0]) for xlim in xlims)
    # 底部图例不与任何坐标轴标题、刻度文字相交，且完整落在画布内
    renderer = figure.canvas.get_renderer()
    assert figure.legends
    legend_box = tuple(figure.legends[0].get_window_extent(renderer).extents)
    canvas = tuple(figure.bbox.extents)
    assert legend_box[0] >= canvas[0] and legend_box[2] <= canvas[2]
    assert legend_box[1] >= canvas[1] and legend_box[3] <= canvas[3]
    for artist, extent in all_visible_texts(figure):
        if artist in figure.legends[0].get_texts():
            continue
        assert not bbox_intersects(legend_box, tuple(extent.extents)), artist.get_text()
    plt.close(figure)


def test_effective_font_size_readable_at_quarter_page_width():
    for theme in ("default", "plain", "report"):
        config = load_plot_config(theme=theme)
        sizes = effective_font_points(config)
        assert min(sizes.values()) >= MIN_EFFECTIVE_POINT, (theme, sizes)
    # 4K 等比例放大后，折算到 3.5 in 栏宽的有效字号不变
    config = load_plot_config(theme="report")
    zoom = 3840 / 300 / 6.3
    scaled = {key: value * zoom for key, value in config.items() if isinstance(value, float)}
    assert scaled["width_inches"] == pytest.approx(12.8)
    assert config["font_size"] * config["width_inches"] == pytest.approx(12 * 6.3)


# ---------------------------------------------------------------------------
# 轴标题覆盖与范围参数（导出 + CLI）
# ---------------------------------------------------------------------------


def test_axis_label_limits_and_palette_are_recorded_and_applied(tmp_path):
    pytest.importorskip("matplotlib")
    from PIL import Image

    results = model_results()
    output = tmp_path / "custom.png"
    export_figures(
        results,
        ["库存"],
        output,
        theme="report",
        size="1080p",
        xlabel="月",
        ylabel="库存量（件）",
        xlim="0,40",
        ylim="90,210",
        palette="okabe-ito",
    )
    with Image.open(output) as image:
        assert image.size == (1920, 1080)
    manifest = json.loads(output.with_suffix(".plot.json").read_text(encoding="utf-8"))
    assert manifest["labels"] == {"x": "月", "y": "库存量（件）", "title": ""}
    assert manifest["limits"] == {"xlim": [0.0, 40.0], "ylim": [90.0, 210.0]}
    assert manifest["palette"] == "okabe-ito"
    assert min(manifest["effective_font_points"].values()) >= MIN_EFFECTIVE_POINT
    for bad in ("40,10", "a,b", "1"):
        with pytest.raises(ValueError):
            parse_limits(bad)
    assert parse_limits("0,60") == (0.0, 60.0)
    assert parse_limits("-1.5..2.5") == (-1.5, 2.5)


def test_cli_parses_new_plot_options():
    import experiments
    import vensim_engine

    parser = vensim_engine.build_parser()
    args = parser.parse_args(
        [
            "graph",
            "model.mdl",
            "--var",
            "库存",
            "--output",
            "out.png",
            "--xlabel",
            "月",
            "--ylabel",
            "库存（件）",
            "--xlim",
            "0,60",
            "--ylim",
            "90,210",
            "--palette",
            "okabe-ito",
            "--panel-labels",
        ]
    )
    assert args.xlabel == "月" and args.ylabel == "库存（件）"
    assert args.xlim == "0,60" and args.ylim == "90,210"
    assert args.palette == "okabe-ito" and args.panel_labels is True
    exp = experiments.build_parser() if hasattr(experiments, "build_parser") else None
    if exp is not None:
        args = exp.parse_args(
            [
                "experiment",
                "model.mdl",
                "--spec",
                "spec.json",
                "--output-dir",
                "runs",
                "--xlabel",
                "月",
                "--ylim",
                "0,10",
                "--title",
                "情景对比",
            ]
        )
        assert args.xlabel == "月" and args.ylim == "0,10" and args.title == "情景对比"


# ---------------------------------------------------------------------------
# 目标驱动：同一次 goal 流程的图用同一套配色与情景顺序
# ---------------------------------------------------------------------------


def test_goal_outputs_share_palette_and_series_order(tmp_path):
    pytest.importorskip("matplotlib")
    from goal import run_goal

    goal_path = tmp_path / "goal.json"
    goal_path.write_text(
        json.dumps(
            {
                "title": "库存调节多图一致性",
                "model": {"molecule": "inventory_control"},
                "study": {
                    "mode": "scenarios",
                    "variables": ["库存"],
                    "scenarios": [
                        {"name": "基准", "params": {}},
                        {"name": "快速调整", "params": {"调整时间": 2}},
                    ],
                },
                "outputs": {
                    "variables": ["库存", "补货"],
                    "formats": ["png"],
                    "sizes": ["1080p"],
                    "styles": ["default", "report"],
                    "plots": ["lines", "grid"],
                },
                "acceptance": {"strict_check": False, "strict_visual": False},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    out = tmp_path / "goal_out"
    summary = run_goal(goal_path, out, log=lambda *_: None)
    assert summary["status"] == "passed", json.dumps(summary["stages"], ensure_ascii=False)[:1500]
    manifests = sorted((out / "stages/study").rglob("*.plot.json"))
    assert manifests
    colors, run_orders = set(), set()
    for path in manifests:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        colors.add(tuple(manifest["plot_config"]["colors"]))
        run_orders.add(tuple(run["name"] for run in manifest["runs"]))
        assert manifest["palette"] == "okabe-ito"
    assert colors == {tuple(OKABE_ITO)}
    assert len(run_orders) == 1


# ---------------------------------------------------------------------------
# 结构图：文本空格、几何一致性、视图一览
# ---------------------------------------------------------------------------


def test_shadow_labels_have_no_inner_spaces_and_render_text_is_clean(monkeypatch, tmp_path):
    pytest.importorskip("matplotlib")
    from sketch_geometry import wrap_label
    from sketch_preview import measure_view, render_preview
    from vensim_autolayout import load_mdl

    assert wrap_label("<充电桩数量>", 0, 12) == ["<充电桩数量>"]
    assert wrap_label("<充电桩数量>", 100, 12) == ["<充电桩数量>"]
    lines, views = load_mdl(EV_MODEL)
    for view in views:
        for obj in view.objects.values():
            if obj.is_shadow:
                rows = wrap_label(f"<{obj.name}>", abs(obj.w) + 6, obj.font)
                assert all("< " not in row and " >" not in row for row in rows)
    metrics = measure_view(views[0])
    assert not metrics["node_overlaps"] and not metrics["arrow_node_collisions"]
    assert not metrics["short_arrows"]

    import matplotlib.axes

    recorded = []
    original_text = matplotlib.axes.Axes.text

    def spy(self, x, y, s, *args, **kwargs):
        recorded.append(str(s))
        return original_text(self, x, y, s, *args, **kwargs)

    monkeypatch.setattr(matplotlib.axes.Axes, "text", spy)
    render_preview(EV_MODEL, tmp_path / "ev_1080.png", size="1080p")
    assert recorded
    assert not [text for text in recorded if "< " in text or " >" in text]
    assert any(text.startswith("<") and text.endswith(">") for text in recorded)


def test_overview_png_lists_all_views_and_fills_canvas(tmp_path):
    pytest.importorskip("matplotlib")
    from sketch_preview import render_preview

    out = tmp_path / "health_all.png"
    report = render_preview(HEALTH_MODEL, out, view_name="all")
    assert report["views"] == ["Demographic Model", "Delivery Model", "GP Supply Model"]
    ratios = ink_ratios(out)
    assert ratios["size"] == (report["width_px"], report["height_px"])
    assert ratios["area_ratio"] >= 0.75
    # 指定 --size 时各视图裁到内容包围盒、共用同一比例尺与边距，像素严格且内容铺满画布
    sized = tmp_path / "health_all_sized.png"
    sized_report = render_preview(HEALTH_MODEL, sized, view_name="all", size="2160x3840")
    assert (sized_report["width_px"], sized_report["height_px"]) == (2160, 3840)
    assert ink_ratios(sized)["area_ratio"] >= 0.85
    # 单视图按名称导出，像素由 --size 严格决定
    single = tmp_path / "health_view.png"
    info = render_preview(HEALTH_MODEL, single, view_name="Delivery Model", size="4k")
    assert info["width_px"] == 3840 and info["height_px"] == 2160
    assert ink_ratios(single)["area_ratio"] >= 0.55
    with pytest.raises(ValueError, match="view"):
        render_preview(HEALTH_MODEL, tmp_path / "bad.png")
