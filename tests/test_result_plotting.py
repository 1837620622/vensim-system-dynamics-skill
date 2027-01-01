import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "skills/vensim-skill/scripts"
sys.path.insert(0, str(TOOLS))

from experiments import experiment_runs  # noqa: E402
from result_plotting import (  # noqa: E402
    band_figure,
    export_figures,
    font_settings,
    lines_figure,
    load_plot_config,
    read_result_csv,
    validate_results,
)


def trajectories():
    return [
        (
            f"policy {i}",
            SimpleNamespace(
                times=[0, 1, 2, 3],
                series={"Stock": [10, 12 + i, 15 + i, 18 + i]},
                metadata={"time_unit": "Month"},
            ),
        )
        for i in range(5)
    ]


def test_perturb_uses_original_constant_and_one_parameter_at_a_time():
    runs = experiment_runs(
        {"mode": "perturb", "parameters": ["Rate", "Cost"], "changes": [-0.2, -0.1, 0.2, 0.1]},
        {"Rate": 10, "Cost": 20},
    )
    assert len(runs) == 9
    assert [run["params"]["Rate"] for run in runs[:4]] == [8, 9, 12, 11]
    assert all(len(run["params"]) == 1 for run in runs[:-1])
    assert runs[-1] == {"name": "current", "params": {}}
    with pytest.raises(ValueError, match="零基准"):
        experiment_runs({"mode": "perturb", "parameters": ["Rate"], "changes": [0.3]}, {"Rate": 0})
    with pytest.raises(ValueError, match="数值常量"):
        experiment_runs(
            {"mode": "perturb", "parameters": ["Feedback"], "changes": [0.3]}, {"Rate": 10}
        )


def test_csv_long_and_wide_preserve_exact_data(tmp_path):
    wide = tmp_path / "wide.csv"
    wide.write_text("Time,Stock\n0,100\n1,101.5\n", encoding="utf-8-sig")
    result, variables = read_result_csv(wide, time_unit="Year")
    assert variables == ["Stock"]
    assert result[0][1].series["Stock"] == [100, 101.5]
    long = tmp_path / "long.csv"
    long.write_text(
        "Scenario,Time,Variable,Value\nbase,0,库存,1\nbase,1,库存,2\n", encoding="gb18030"
    )
    result, variables = read_result_csv(long, encoding="gb18030")
    assert variables == ["库存"]
    assert result[0][1].times == [0, 1]
    assert result[0][1].series["库存"] == [1, 2]
    assert result[0][1].metadata["source_csv_sha256"]


@pytest.mark.parametrize(
    "csv",
    [
        "Time,Stock\n0,1\n0,2\n",
        "Time,Stock\n0,1\n1,nan\n",
        "Time,Stock,Stock\n0,1,2\n",
        "Time,Stock\n0,1,2\n",
    ],
)
def test_invalid_csv_is_not_silently_repaired(tmp_path, csv):
    source = tmp_path / "bad.csv"
    source.write_text(csv)
    with pytest.raises(ValueError):
        read_result_csv(source)


def test_diagnostic_results_cannot_be_published_as_figures():
    results = trajectories()
    results[0][1].metadata["status"] = "diagnostic_only"
    with pytest.raises(ValueError, match="诊断"):
        validate_results(results, ["Stock"])


def test_style_configuration_is_overridable_and_checked(tmp_path):
    path = tmp_path / "plot.json"
    path.write_text(json.dumps({"width_inches": 9, "number_lines": False, "colors": ["#000000"]}))
    config = load_plot_config(path)
    assert config["width_inches"] == 9
    assert not config["number_lines"]
    path.write_text('{"width_inches": -2}')
    with pytest.raises(ValueError, match="width_inches"):
        load_plot_config(path)
    path.write_text('{"unknown_option": true}')
    with pytest.raises(ValueError, match="未知"):
        load_plot_config(path)


def test_font_checks_actual_glyphs_instead_of_only_font_name():
    pytest.importorskip("matplotlib")
    assert font_settings("Stock Time 0123456789")["font.family"][0] == "Source Han Sans SC"
    # 缺字不再静默画方框：明确列出缺的字符并报警（见 tests/test_fonts.py 的逐字符回归）
    with pytest.warns(UserWarning, match="缺少以下字形"):
        assert font_settings("unassigned \U0010ffff")["font.family"]
    with pytest.raises(ValueError, match="未安装"):
        font_settings("Stock", {"font_family": ["Missing Font For Vensim Regression"]})


def test_lines_keep_data_and_use_color_plus_line_style():
    pytest.importorskip("matplotlib")
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    results = trajectories()
    fig = lines_figure(results, "Stock", "Time (Month)")
    (axis,) = fig.axes
    assert axis.get_title() == "" and fig._suptitle is None
    assert len(axis.lines) == 5
    for i, line in enumerate(axis.lines):
        assert list(line.get_ydata()) == results[i][1].series["Stock"]
    # 曲线线宽/线型区分，默认使用 Okabe–Ito 色盲安全配色
    assert [line.get_color() for line in axis.lines] == [
        "#0072B2",
        "#D55E00",
        "#009E73",
        "#CC79A7",
        "#E69F00",
    ]
    assert len({line.get_linestyle() for line in axis.lines}) == 4
    legend = axis.get_legend()
    assert [text.get_text() for text in legend.get_texts()] == [label for label, _ in results]
    assert all(spine.get_visible() for spine in axis.spines.values())
    assert axis.get_ylabel() == "Stock"
    # 曲线编号是每条曲线最多一次的文本标注（gid=curve-label-i），不再是沿线重复的标记
    labels = [
        text for text in axis.texts if text.get_gid() and text.get_gid().startswith("curve-label-")
    ]
    assert len(labels) <= len(results)
    assert len({label.get_text() for label in labels}) == len(labels)
    plt.close(fig)


def test_export_dpi_vector_and_provenance(tmp_path):
    pytest.importorskip("matplotlib")
    from PIL import Image

    output = tmp_path / "results.png"
    report = export_figures(trajectories(), ["Stock"], output, formats="pdf,svg")
    assert len(report["figures"]) == 3
    with Image.open(output) as image:
        assert image.size == (1890, 1140)
        assert image.info["dpi"][0] == pytest.approx(300, abs=0.02)
    assert output.with_suffix(".pdf").read_bytes().startswith(b"%PDF")
    assert "<svg" in output.with_suffix(".svg").read_text()
    manifest = json.loads(output.with_suffix(".plot.json").read_text())
    assert manifest["title"] == ""
    assert manifest["time_unit"] == "Month"
    assert len(manifest["runs"]) == 5


def test_multi_variable_outputs_cannot_overwrite_any_input(tmp_path):
    pytest.importorskip("matplotlib")
    source = tmp_path / "out_02.svg"
    source.write_text("original")
    results = trajectories()
    for _, result in results:
        result.series["Flow"] = result.series["Stock"]
    with pytest.raises(ValueError):
        export_figures(
            results, ["Stock", "Flow"], tmp_path / "out.png", formats="svg", inputs=[source]
        )
    assert source.read_text() == "original"
    assert not (tmp_path / "out_01.png").exists()


def test_quantile_band_uses_sample_quantiles_and_rejects_different_time_grid():
    pytest.importorskip("matplotlib")
    import matplotlib.pyplot as plt

    results = trajectories()
    fig = band_figure(results, "Stock", "Time")
    assert list(fig.axes[0].lines[0].get_ydata()) == [10, 14, 17, 20]
    assert len(fig.axes[0].collections) == 2
    plt.close(fig)
    results[1][1].times = [0, 1, 2, 4]
    with pytest.raises(ValueError, match="时间网格"):
        band_figure(results, "Stock", "Time")
    results[1][1].times = [0, 1, 2, math.inf]
    with pytest.raises(ValueError, match="Time"):
        validate_results(results, ["Stock"])


def test_number_lines_option_places_at_most_one_label_per_curve():
    pytest.importorskip("matplotlib")
    import matplotlib.pyplot as plt

    config = {**load_plot_config(), "number_lines": True}
    results = trajectories()
    fig = lines_figure(results, "Stock", "Time", config=config)
    axis = fig.axes[0]
    for i, line in enumerate(axis.lines):
        assert list(line.get_ydata()) == results[i][1].series["Stock"]
    labels = [
        text for text in axis.texts if text.get_gid() and text.get_gid().startswith("curve-label-")
    ]
    assert 1 <= len(labels) <= len(results)
    assert len({label.get_text() for label in labels}) == len(labels)
    assert not any(line.get_visible() for line in [*axis.get_xgridlines(), *axis.get_ygridlines()])
    plt.close(fig)


@pytest.mark.parametrize(
    "value",
    [
        {"show_grid": "false"},
        {"line_styles": []},
        {"line_styles": ["invalid"]},
        {"band_outer_alpha": True},
        {"band_inner_alpha": 1.1},
    ],
)
def test_invalid_line_styles_are_rejected(tmp_path, value):
    path = tmp_path / "plot.json"
    path.write_text(json.dumps(value))
    with pytest.raises(ValueError):
        load_plot_config(path)


def test_named_scenarios_are_not_silently_replaced_with_quantiles(tmp_path):
    pytest.importorskip("matplotlib")
    results = [(str(i), trajectories()[0][1]) for i in range(9)]
    with pytest.raises(ValueError, match="命名情景"):
        export_figures(results, ["Stock"], tmp_path / "unsafe.svg")
    assert not (tmp_path / "unsafe.svg").exists()
    assert not (tmp_path / "unsafe.plot.json").exists()
    for _, result in results:
        result.metadata["experiment_mode"] = "monte-carlo"
    export_figures(results, ["Stock"], tmp_path / "samples.svg")
    report = json.loads((tmp_path / "samples.plot.json").read_text())
    assert report["style"] == "band"


def test_single_curve_and_quantile_bands_are_colored_by_default():
    pytest.importorskip("matplotlib")
    import matplotlib.pyplot as plt
    from matplotlib.colors import to_rgb

    for fig in (
        lines_figure(trajectories()[:1], "Stock", "Time"),
        band_figure(trajectories(), "Stock", "Time"),
    ):
        axis = fig.axes[0]
        assert len(set(to_rgb(axis.lines[0].get_color()))) > 1
        for band in axis.collections:
            assert len(set(band.get_facecolor()[0][:3])) > 1
        plt.close(fig)


def test_coincident_curves_keep_data_and_do_not_stack_labels():
    pytest.importorskip("matplotlib")
    import matplotlib.pyplot as plt

    results = [
        (str(i), SimpleNamespace(times=list(range(60)), series={"Stock": [1] * 60}))
        for i in range(6)
    ]
    fig = lines_figure(
        results, "Stock", "Time", config={**load_plot_config(), "number_lines": True}
    )
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    labels = [
        text
        for text in fig.axes[0].texts
        if text.get_gid() and text.get_gid().startswith("curve-label-")
    ]
    boxes = [tuple(text.get_window_extent(renderer).extents) for text in labels]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1 :]:
            assert not (a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3])
    # 六条曲线完全重合时编号互相错开（每条至多一个，且彼此不重叠）；放不下时退回仅用图例
    assert len(labels) <= 6
    axes_box = fig.axes[0].get_window_extent(renderer).extents
    for box in boxes:
        assert (
            box[0] >= axes_box[0]
            and box[2] <= axes_box[2]
            and box[1] >= axes_box[1]
            and box[3] <= axes_box[3]
        )
    assert all(list(line.get_ydata()) == [1] * 60 for line in fig.axes[0].lines)
    plt.close(fig)
