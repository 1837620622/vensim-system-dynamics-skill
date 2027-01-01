"""仿真结果曲线图：折线或分位带，数据原样绘制，不加标题和水印。"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
from pathlib import Path
from types import SimpleNamespace

from mdl_document import atomic_write, preflight_outputs

FORMATS = {"png", "pdf", "svg"}
CONFIG_TEMPLATE = Path(__file__).resolve().parents[1] / "assets/templates/plot_config.json"

# 像素尺寸预设（宽, 高）。1080p = 1920×1080，2k = 2560×1440，4k = 3840×2160（UHD）。
SIZE_PRESETS = {
    "1080p": (1920, 1080),
    "fhd": (1920, 1080),
    "2k": (2560, 1440),
    "1440p": (2560, 1440),
    "qhd": (2560, 1440),
    "4k": (3840, 2160),
    "uhd": (3840, 2160),
}
SIZE_MIN_SIDE = 320
SIZE_MAX_SIDE = 8000
MAX_PIXELS = 100_000_000
BASE_WIDTH_INCHES = 6.3

# 视觉风格预设：default = Vensim DSS 风格（2.7.x 及以前的输出）；plain = 黑白印刷；
# report = 期刊报告（Okabe-Ito 色盲安全配色，停用曲线编号）。
STYLE_PRESETS = {
    "default": {},
    "plain": {
        "colors": ["#000000"],
        "line_styles": ["-", "--", "-.", ":"],
        "number_lines": True,
    },
    "report": {
        "colors": [
            "#0072B2",
            "#D55E00",
            "#009E73",
            "#CC79A7",
            "#E69F00",
            "#56B4E9",
            "#000000",
            "#999999",
        ],
        "line_width": 1.6,
        "number_lines": False,
        "marker_size": 6,
        "legend_font_size": 9.5,
    },
}
PLOT_STYLES = ("auto", "lines", "band", "phase", "grid")

# ---------------------------------------------------------------------------
# 命令行选项与样式配置
# ---------------------------------------------------------------------------


def parse_size(spec):
    """解析 --size：预设 1080p/2k/4k 或 宽x高（如 1600x1000），返回 (宽, 高) 像素。"""
    if spec is None:
        return None
    if isinstance(spec, (tuple, list)) and len(spec) == 2:
        width, height = spec
    else:
        text = str(spec).strip().lower()
        if text in SIZE_PRESETS:
            return SIZE_PRESETS[text]
        match = re.fullmatch(r"(\d{3,5})\s*[x×*]\s*(\d{3,5})", text)
        if not match:
            raise ValueError("--size 只接受 1080p、2k、4k 或 宽x高（如 1600x1000）")
        width, height = int(match[1]), int(match[2])
    if (
        isinstance(width, bool)
        or isinstance(height, bool)
        or not all(isinstance(v, int) for v in (width, height))
    ):
        raise ValueError("--size 的宽和高必须是整数")
    if not (SIZE_MIN_SIDE <= width <= SIZE_MAX_SIDE and SIZE_MIN_SIDE <= height <= SIZE_MAX_SIDE):
        raise ValueError(f"--size 宽高必须在 {SIZE_MIN_SIDE} 到 {SIZE_MAX_SIDE} 像素之间")
    if width * height > MAX_PIXELS:
        raise ValueError("图片像素过大，请减小 --size 或 DPI")
    return width, height


def plot_options(parser, style=False):
    parser.add_argument("--dpi", type=int, default=300, help="PNG 分辨率，72–1200，默认 300")
    parser.add_argument(
        "--size",
        help="输出像素尺寸：1080p（1920×1080）、2k（2560×1440）、4k（3840×2160）或 宽x高",
    )
    parser.add_argument(
        "--style",
        dest="theme",
        choices=list(STYLE_PRESETS),
        default="default",
        help="绘图风格预设：default（Vensim DSS 风格，默认）、plain（黑白印刷）、report（期刊报告）",
    )
    parser.add_argument("--formats", help="额外导出格式，逗号分隔，如 png,pdf,svg")
    parser.add_argument("--plot-config", type=Path, help="样式 JSON，字段见 plot_config.json")
    if style:
        parser.add_argument("--plot-style", choices=list(PLOT_STYLES), default="auto")
        parser.add_argument("--x-var", help="相位图的横轴变量（配合 --plot-style phase 使用）")


def _number(value, low, high, integer=False):
    if isinstance(value, bool) or not isinstance(value, int if integer else (int, float)):
        return False
    return math.isfinite(value) and low <= value <= high


def load_plot_config(path=None, theme="default"):
    """读取默认样式，叠加风格预设，再按用户 JSON 覆盖；未知字段和越界数值直接报错。"""
    if theme not in STYLE_PRESETS:
        raise ValueError("style 只能是 default、plain 或 report")
    config = json.loads(CONFIG_TEMPLATE.read_text(encoding="utf-8"))
    config.update(STYLE_PRESETS[theme])
    if path:
        overrides = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        if not isinstance(overrides, dict) or set(overrides) - set(config):
            raise ValueError("plot-config 含未知字段，可用字段见 plot_config.json")
        config.update(overrides)
    ranges = {
        "width_inches": (3, 14),
        "height_inches": (2, 10),
        "font_size": (6, 24),
        "legend_font_size": (6, 20),
        "line_width": (0.2, 4),
        "marker_size": (3, 15),
    }
    for key, (low, high) in ranges.items():
        if not _number(config[key], low, high):
            raise ValueError(f"{key} 必须在 {low} 到 {high} 之间")
    for key, low, high in (("marker_repeats", 1, 20), ("max_lines", 1, 30)):
        if not _number(config[key], low, high, integer=True):
            raise ValueError(f"{key} 必须为 {low} 到 {high} 的整数")
    for key in ("band_outer_alpha", "band_inner_alpha"):
        if not _number(config[key], 0.01, 1):
            raise ValueError(f"{key} 必须在 0.01 到 1 之间")
    if not isinstance(config["x_label"], str) or len(config["x_label"]) > 80:
        raise ValueError("x_label 必须是 80 字以内的字符串，空串表示 Time (单位)")
    for key in ("number_lines", "show_grid", "integer_time_ticks"):
        if not isinstance(config[key], bool):
            raise ValueError(f"{key} 必须为布尔值")
    if not isinstance(config["font_family"], list) or not all(
        isinstance(name, str) and name for name in config["font_family"]
    ):
        raise ValueError("font_family 必须为字体名列表，空列表表示自动选择")
    styles = config["line_styles"]
    if (
        not isinstance(styles, list)
        or not styles
        or any(s not in ("-", "--", "-.", ":") for s in styles)
    ):
        raise ValueError("line_styles 必须是非空列表，只能取 -、--、-.、:")
    colors = config["colors"]
    hex_color = re.compile(r"#[0-9a-fA-F]{6}")
    if (
        not isinstance(colors, list)
        or not colors
        or not all(
            isinstance(c, str) and hex_color.fullmatch(c)
            for c in [*colors, config["grid_color"], config["border_color"]]
        )
    ):
        raise ValueError("颜色必须写成 #RRGGBB，colors 至少一种")
    return config


def output_paths(output, variables, formats=None, combined=False):
    output = Path(output)
    extension = output.suffix.lower().lstrip(".")
    extensions = list(dict.fromkeys([extension, *(formats.split(",") if formats else [])]))
    if any(ext not in FORMATS for ext in extensions):
        raise ValueError("结果图只接受 .png、.pdf、.svg；--formats 使用 png,pdf,svg")
    if not variables or len(set(variables)) != len(variables):
        raise ValueError("绘图变量必须非空且不重复")
    paths = []
    if combined or len(variables) == 1:
        # 小多图把全部变量画进一张图，文件名不带序号
        return [
            (
                variables[0] if len(variables) == 1 else "__grid__",
                output.with_name(f"{output.stem}.{extension}"),
            )
            for extension in extensions
        ], output.with_suffix(".plot.json")
    for index, variable in enumerate(variables):
        # 多变量独立出图；变量名不参与文件路径，兼容 Windows 保留字符。
        stem = f"{output.stem}_{index + 1:02d}"
        paths.extend(
            (variable, output.with_name(f"{stem}.{extension}")) for extension in extensions
        )
    return paths, output.with_suffix(".plot.json")


def validate_results(results, variables):
    if not results or len(results) > 200:
        raise ValueError("绘图需要 1 到 200 个完整情景")
    labels = [label for label, _ in results]
    if len(set(labels)) != len(labels) or any(
        not isinstance(label, str) or not label.strip() for label in labels
    ):
        raise ValueError("情景标签必须非空且不重复")
    for _, result in results:
        if not result.times or any(not math.isfinite(t) for t in result.times):
            raise ValueError("Time 必须为有限数值且非空")
        if any(b <= a for a, b in zip(result.times, result.times[1:], strict=False)):
            raise ValueError("Time 必须严格递增，不能重复或乱序")
        if getattr(result, "metadata", {}).get("status") == "diagnostic_only":
            raise ValueError("该结果是 --keep-going 生成的诊断结果，含求值失败，不能出图")
        for variable in variables:
            values = result.series.get(variable, [])
            if len(values) != len(result.times) or any(
                not math.isfinite(value) for value in values
            ):
                raise ValueError(f"{variable}: 序列缺失、长度不匹配或含非有限数值")
    for variable in variables:
        units = {
            getattr(result, "metadata", {}).get("variable_units", {}).get(variable)
            for _, result in results
        }
        if len(units - {None, ""}) > 1:
            raise ValueError(f"{variable}: 情景的变量单位不同，不能直接比较")


def font_settings(text, config=None):
    """选择西文 + 中文字体组合，并逐字检查实际字形，缺字时报错。"""
    from matplotlib import font_manager
    from matplotlib.ft2font import FT2Font

    available = {font.name for font in font_manager.fontManager.ttflist}

    def regular(font):
        weight = font.weight if isinstance(font.weight, int) else 400
        return weight <= 500 and font.style == "normal"

    # TTC 字体只登记第一个字面，macOS 的 Songti.ttc 首个字面是粗体，跳过粗体字面
    upright = {font.name for font in font_manager.fontManager.ttflist if regular(font)}
    cjk_candidates = (
        "SimSun",
        "Songti SC",
        "Noto Serif CJK SC",
        "Noto Serif CJK JP",
        "Noto Serif CJK KR",
        "Noto Serif CJK TC",
        "Source Han Serif SC",
        "STSong",
        "FangSong",
        "Microsoft YaHei",
        "PingFang SC",
        "STHeiti",
        "Noto Sans CJK SC",
        "Noto Sans CJK JP",
        "Noto Sans CJK KR",
        "Noto Sans CJK TC",
        "Source Han Sans SC",
        "WenQuanYi Zen Hei",
        "WenQuanYi Micro Hei",
        "Droid Sans Fallback",
        "Arial Unicode MS",
    )
    cjk = next((name for name in cjk_candidates if name in upright), None)
    if cjk is None:
        # 兜底：只在文本确实含中文字符时，扫描已安装的常规字体，取第一个覆盖该汉字的
        # （兼容各发行版自带字体）；不拿非汉字字符探测，避免误选 GNU Unifont 这类覆盖全码位的字体。
        probe = next(
            (
                ord(char)
                for char in text
                if 0x3400 <= ord(char) <= 0x9FFF or 0xF900 <= ord(char) <= 0xFAFF
            ),
            None,
        )
        if probe is not None:
            for font in sorted(font_manager.fontManager.ttflist, key=lambda f: f.name):
                if not regular(font):
                    continue
                try:
                    if probe in FT2Font(font.fname).get_charmap():
                        cjk = font.name
                        break
                except (OSError, RuntimeError):
                    continue
    latin = "Times New Roman" if "Times New Roman" in available else "DejaVu Serif"
    custom = (config or {}).get("font_family", [])
    missing_fonts = [name for name in custom if name not in available]
    if missing_fonts:
        raise ValueError("指定字体未安装: " + ", ".join(missing_fonts))
    families = list(dict.fromkeys([*(custom or [latin]), *([cjk] if cjk else [])]))
    coverage = set()
    for family in families:
        path = font_manager.findfont(
            font_manager.FontProperties(family=[family]), fallback_to_default=False
        )
        coverage.update(FT2Font(path).get_charmap())
    missing = sorted({char for char in text if not char.isspace() and ord(char) not in coverage})
    if missing:
        raise RuntimeError(
            "字体缺少以下字形: " + "".join(missing[:30]) + "，请安装字体并在 font_family 中指定"
        )
    return {
        "font.family": families,
        "font.size": (config or {}).get("font_size", 10.5),
        "axes.unicode_minus": False,
        "pdf.fonttype": 42,
        "svg.fonttype": "path",
        "mathtext.fontset": "stix",
        "savefig.facecolor": "white",
    }


# ---------------------------------------------------------------------------
# 图形
# ---------------------------------------------------------------------------


def _ylabel(results, variable):
    units = {
        getattr(result, "metadata", {}).get("variable_units", {}).get(variable)
        for _, result in results
    } - {None, ""}
    return f"{variable} ({units.pop()})" if len(units) == 1 else variable


def _integer_ticks(axis, times):
    """时间是整数（年份等）时横轴只用整数刻度，不用科学计数和偏移量。"""
    from matplotlib.ticker import MaxNLocator, StrMethodFormatter

    if times and all(float(t).is_integer() for t in times[:: max(1, len(times) // 50)]):
        axis.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=8))
        axis.xaxis.set_major_formatter(StrMethodFormatter("{x:.0f}"))


def style_axis(axis, xlabel, ylabel="", title="", config=None, times=None):
    """四边黑色细框、刻度朝内、默认无网格，接近 Vensim DSS 和期刊插图。"""
    config = config or load_plot_config()
    scale = config.get("_scale", 1.0)
    axis.set_xlabel(config.get("x_label") or xlabel)
    if ylabel:
        axis.set_ylabel(ylabel)
    if config["show_grid"]:
        axis.grid(True, color=config["grid_color"], linewidth=0.5 * scale)
    else:
        axis.grid(False)
    axis.set_axisbelow(True)
    for spine in axis.spines.values():
        spine.set_color(config["border_color"])
        spine.set_linewidth(0.8 * scale)
    axis.tick_params(
        direction="in",
        length=3.5 * scale,
        width=0.8 * scale,
        top=True,
        right=True,
        pad=4 * scale,
    )
    axis.margins(x=0, y=0.06)
    axis.ticklabel_format(axis="y", useOffset=False, style="plain")
    if config.get("integer_time_ticks", True) and times is not None:
        _integer_ticks(axis, list(times))
    if title:
        axis.set_title(title, fontsize=config["font_size"] + 1)


def _legend(axis, count, config):
    if count < 2:
        return
    options = {"frameon": False, "fontsize": config["legend_font_size"], "handlelength": 2.8}
    if count <= 6:
        axis.legend(loc="best", **options)
    else:
        # 曲线较多时图例放到坐标区下方，避免压住曲线
        axis.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2, **options)


def lines_figure(results, variable, xlabel, title="", config=None):
    """每个情景一条曲线；颜色与线型同时区分，黑白打印也能分辨。"""
    import matplotlib.pyplot as plt
    import numpy as np

    config = config or load_plot_config()
    count = len(results)
    if count > config["max_lines"]:
        raise ValueError("曲线数超过 max_lines，请分组出图或改用 --plot-style band")
    colors, styles = config["colors"], config["line_styles"]
    scale = config.get("_scale", 1.0)
    extra = 0.0
    if count > 6 and not config.get("_fixed_canvas"):
        extra = 0.25 * math.ceil(count / 2) * scale
    figure, axis = plt.subplots(figsize=(config["width_inches"], config["height_inches"] + extra))
    for i, (label, result) in enumerate(results):
        values = result.series[variable]
        (line,) = axis.plot(
            result.times,
            values,
            color=colors[i % len(colors)],
            linestyle=styles[i % len(styles)],
            linewidth=config["line_width"],
            label=label,
        )
        if config["number_lines"] and len(values) > 1:
            # Vensim 式编号：只标在真实采样点上，各曲线按间隔的 i/count 错开
            last = len(values) - 1
            gap = 0.92 * last / config["marker_repeats"]
            spots = 0.03 * last + gap * (np.arange(config["marker_repeats"]) + i / count)
            line.set_marker(f"${i + 1}$")
            line.set_markersize(config["marker_size"])
            line.set_markeredgewidth(0.3)
            line.set_markevery(sorted({int(round(s)) for s in spots}))
    style_axis(axis, xlabel, _ylabel(results, variable), title, config, results[0][1].times)
    _legend(axis, count, config)
    figure.tight_layout()
    return figure


def band_figure(results, variable, xlabel, title="", config=None):
    """蒙特卡洛样本的 5–95% 与 25–75% 分位带加中位数线。"""
    import matplotlib.pyplot as plt
    import numpy as np

    config = config or load_plot_config()
    times = results[0][1].times
    if any(result.times != times for _, result in results):
        raise ValueError("分位带要求所有样本使用相同的时间网格")
    data = np.asarray([result.series[variable] for _, result in results])
    q05, q25, q50, q75, q95 = np.quantile(data, [0.05, 0.25, 0.5, 0.75, 0.95], axis=0)
    figure, axis = plt.subplots(figsize=(config["width_inches"], config["height_inches"]))
    color = config["colors"][0]
    axis.fill_between(
        times, q05, q95, color=color, alpha=config["band_outer_alpha"], lw=0, label="5–95%"
    )
    axis.fill_between(
        times, q25, q75, color=color, alpha=config["band_inner_alpha"], lw=0, label="25–75%"
    )
    axis.plot(times, q50, color=color, linewidth=config["line_width"], label="Median")
    style_axis(axis, xlabel, _ylabel(results, variable), title, config, times)
    axis.legend(loc="best", frameon=False, fontsize=config["legend_font_size"])
    figure.tight_layout()
    return figure


def _number_positions(length, count, index, repeats):
    import numpy as np

    last = length - 1
    gap = 0.92 * last / repeats
    spots = 0.03 * last + gap * (np.arange(repeats) + index / count)
    return sorted({int(round(s)) for s in spots})


def phase_figure(results, variable, x_variable, xlabel, title="", config=None):
    """相位图（x–y 图）：横轴是另一个变量，每条曲线是一个情景的相轨迹。"""
    import matplotlib.pyplot as plt

    config = config or load_plot_config()
    count = len(results)
    if count > config["max_lines"]:
        raise ValueError("曲线数超过 max_lines，请分组出图或改用 --plot-style band")
    colors, styles = config["colors"], config["line_styles"]
    figure, axis = plt.subplots(figsize=(config["width_inches"], config["height_inches"]))
    for i, (label, result) in enumerate(results):
        xs, ys = result.series[x_variable], result.series[variable]
        (line,) = axis.plot(
            xs,
            ys,
            color=colors[i % len(colors)],
            linestyle=styles[i % len(styles)],
            linewidth=config["line_width"],
            label=label,
        )
        if config["number_lines"] and len(ys) > 1:
            line.set_marker(f"${i + 1}$")
            line.set_markersize(config["marker_size"])
            line.set_markeredgewidth(0.3)
            line.set_markevery(_number_positions(len(ys), count, i, config["marker_repeats"]))
    style_axis(axis, xlabel, _ylabel(results, variable), title, config, None)
    _legend(axis, count, config)
    figure.tight_layout()
    return figure


def grid_figure(results, variables, xlabel, title="", config=None):
    """小多图：每个变量一个小图，共用横轴，最多 2 列。“"""
    import matplotlib.pyplot as plt

    config = config or load_plot_config()
    count = len(results)
    if count > config["max_lines"]:
        raise ValueError("曲线数超过 max_lines，请分组出图或改用 --plot-style band")
    if not 1 <= len(variables) <= 6:
        raise ValueError("小多图（--plot-style grid）支持 1 到 6 个变量，更多的请分组出图")
    ncols = 1 if len(variables) == 1 else 2
    nrows = math.ceil(len(variables) / ncols)
    base_width, base_height = config["width_inches"], config["height_inches"]
    if config.get("_fixed_canvas"):
        figure_width, figure_height = base_width, base_height
    else:
        figure_width = base_width
        figure_height = base_height * (nrows if nrows == 1 else 0.95 * nrows)
    figure, axes = plt.subplots(nrows, ncols, figsize=(figure_width, figure_height), squeeze=False)
    colors, styles = config["colors"], config["line_styles"]
    for index, variable in enumerate(variables):
        axis = axes[index // ncols][index % ncols]
        for i, (label, result) in enumerate(results):
            (line,) = axis.plot(
                result.times,
                result.series[variable],
                color=colors[i % len(colors)],
                linestyle=styles[i % len(styles)],
                linewidth=config["line_width"],
                label=label,
            )
            if config["number_lines"] and len(result.times) > 1:
                line.set_marker(f"${i + 1}$")
                line.set_markersize(config["marker_size"])
                line.set_markeredgewidth(0.3)
                line.set_markevery(
                    _number_positions(len(result.times), count, i, config["marker_repeats"])
                )
        style_axis(axis, xlabel, _ylabel(results, variable), "", config, results[0][1].times)
    for index in range(len(variables), nrows * ncols):
        axes[index // ncols][index % ncols].set_visible(False)
    if count >= 2:
        handles, labels = axes[0][0].get_legend_handles_labels()
        figure.legend(
            handles,
            labels,
            loc="lower center",
            ncol=min(count, 4),
            frameon=False,
            fontsize=config["legend_font_size"],
            handlelength=2.8,
        )
        figure.tight_layout(rect=(0, 0.06, 1, 0.97 if title else 1))
    else:
        figure.tight_layout(rect=(0, 0, 1, 0.97 if title else 1))
    if title:
        figure.suptitle(title, fontsize=config["font_size"] + 1)
    return figure


# ---------------------------------------------------------------------------
# 导出
# ---------------------------------------------------------------------------


def _render_config(config, dpi, pixel_size):
    """把像素尺寸与分辨率换算成画布，并按画布宽度缩放排字、线宽和标记。

    默认 6.3 in 的画布缩放系数为 1，与 2.7.x 的输出一致；4K（3840×2160）@300dpi
    画布宽 12.8 in，系数约 2.03，字高、线宽和编号在像素上相应放大。
    """
    resolved = dict(config)
    if pixel_size:
        resolved["width_inches"] = pixel_size[0] / dpi
        resolved["height_inches"] = pixel_size[1] / dpi
    scale = min(4.0, max(0.6, resolved["width_inches"] / BASE_WIDTH_INCHES))
    render = dict(resolved)
    render["_scale"] = scale
    render["_fixed_canvas"] = bool(pixel_size)
    for key in ("font_size", "legend_font_size", "line_width", "marker_size"):
        render[key] = resolved[key] * scale
    return render, scale


def export_figures(
    results,
    variables,
    output,
    dpi=300,
    formats=None,
    style="auto",
    title="",
    inputs=(),
    overwrite=False,
    plot_config=None,
    theme="default",
    size=None,
    x_variable=None,
):
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not 72 <= dpi <= 1200:
        raise ValueError("DPI 必须为 72 到 1200 的整数")
    if style not in PLOT_STYLES:
        raise ValueError("plot-style 只能是 auto、lines、band、phase 或 grid")
    pixel_size = parse_size(size)
    validate_results(results, variables)
    config = load_plot_config(plot_config, theme)
    if style == "auto":
        style = "lines"
        if len(results) > config["max_lines"]:
            # 只有明确标记为蒙特卡洛抽样的结果才自动合并为分位带
            if not all(
                getattr(result, "metadata", {}).get("experiment_mode") == "monte-carlo"
                for _, result in results
            ):
                raise ValueError("命名情景过多，请分组出图；分位带只用于蒙特卡洛抽样结果")
            style = "band"
    if style == "phase":
        if not x_variable:
            raise ValueError("相位图（--plot-style phase）需要 --x-var 指定横轴变量")
        if x_variable in variables:
            raise ValueError("--x-var 不能同时出现在 --var 里")
        validate_results(results, [x_variable])
    combined = style == "grid"
    paths, manifest_path = output_paths(output, variables, formats, combined=combined)
    preflight_outputs(
        [path for _, path in paths] + [manifest_path],
        [*inputs, *([plot_config] if plot_config else [])],
        overwrite=overwrite,
    )
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    render, scale = _render_config(config, dpi, pixel_size)
    width_px = round(render["width_inches"] * dpi)
    height_px = round(render["height_inches"] * dpi)
    if width_px * height_px > MAX_PIXELS:
        raise ValueError("图片像素过大，请减小尺寸或 DPI")
    units = {getattr(result, "metadata", {}).get("time_unit", "") for _, result in results}
    if len(units) != 1:
        raise ValueError("各情景的时间单位不同，不能画在同一张图上")
    unit = next(iter(units))
    xlabel = f"Time ({unit})" if unit else "Time"
    phase_xlabel = _ylabel(results, x_variable) if style == "phase" else ""
    report = {
        "style": style,
        "theme": theme,
        "dpi": dpi,
        "size": {
            "requested": str(size) if size is not None else None,
            "width_px": width_px,
            "height_px": height_px,
            "scale": round(scale, 4),
        },
        "title": title,
        "time_unit": unit,
        "figures": [],
        "plot_config": config,
        "runs": [{"name": label, **getattr(result, "metadata", {})} for label, result in results],
    }
    if style == "phase":
        report["x_variable"] = x_variable
    units_text = "".join(
        str(getattr(result, "metadata", {}).get("variable_units", {}).get(name, ""))
        for _, result in results
        for name in ([*variables, x_variable] if style == "phase" else variables)
    )
    fonts = font_settings(
        "".join(variables)
        + "".join(label for label, _ in results)
        + title
        + xlabel
        + phase_xlabel
        + units_text
        + "0123456789−–%",
        render,
    )
    report["resolved_font_families"] = fonts["font.family"]
    # 全部渲染成功后再写文件，中途出错不会留下半套图片
    rendered = []
    with plt.rc_context(fonts):
        if style == "grid":
            figure = grid_figure(results, variables, xlabel, title, render)
            try:
                for _, path in paths:
                    content = _save_figure_stream(figure, path, dpi)
                    rendered.append((path, content))
                    report["figures"].append(
                        {
                            "variables": list(variables),
                            "file": path.name,
                            "sha256": hashlib.sha256(content).hexdigest(),
                        }
                    )
            finally:
                plt.close(figure)
        else:
            for variable in variables:
                if style == "lines":
                    figure = lines_figure(results, variable, xlabel, title, render)
                elif style == "band":
                    figure = band_figure(results, variable, xlabel, title, render)
                else:
                    figure = phase_figure(
                        results, variable, x_variable, phase_xlabel, title, render
                    )
                try:
                    for _, path in (item for item in paths if item[0] == variable):
                        content = _save_figure_stream(figure, path, dpi)
                        rendered.append((path, content))
                        report["figures"].append(
                            {
                                "variable": variable,
                                "file": path.name,
                                "sha256": hashlib.sha256(content).hexdigest(),
                            }
                        )
                finally:
                    plt.close(figure)
    for path, content in rendered:
        atomic_write(path, content, overwrite=overwrite)
    atomic_write(
        manifest_path,
        json.dumps(report, ensure_ascii=False, indent=2).encode(),
        overwrite=overwrite,
    )
    return {"figures": [str(path) for path, _ in rendered], "manifest": str(manifest_path)}


def _save_figure_stream(figure, path, dpi):
    """把图写成目标格式的字节；PDF/SVG 去掉生成时间，同一数据重复导出得到相同文件。"""
    stream = io.BytesIO()
    extension = path.suffix[1:].lower()
    metadata = {
        "pdf": {"CreationDate": None, "ModDate": None},
        "svg": {"Date": None},
    }
    figure.savefig(stream, format=extension, dpi=dpi, metadata=metadata.get(extension))
    return stream.getvalue()


def csv_provenance(path, fingerprint):
    """读取 CSV 旁边的运行清单，带回模型哈希、时间单位与诊断状态。"""
    candidates = [(path.with_suffix(path.suffix + ".run.json"), "run")]
    if path.name == "series.csv":
        candidates.append((path.parent / "experiment.json", "experiment"))
    if path.name in {"baseline.csv", "best.csv", "comparison.csv"}:
        candidates.append((path.parent / "optimization.json", "optimization"))
    for sidecar, kind in candidates:
        if not sidecar.exists() and not sidecar.is_symlink():
            continue
        if not sidecar.resolve().is_relative_to(path.parent.resolve()):
            raise ValueError("相邻运行清单指向结果目录之外，请将真实清单放在结果目录内")
        report = json.loads(sidecar.read_text(encoding="utf-8-sig"))
        if not isinstance(report, dict) or not isinstance(report.get("result_files", {}), dict):
            raise ValueError("运行清单及 result_files 必须是 JSON 对象")
        recorded = (
            report.get("source_csv_sha256")
            if kind == "run"
            else report.get("result_files", {}).get(path.name)
        )
        if recorded is not None and recorded != fingerprint:
            raise ValueError("CSV 内容与运行清单记录的哈希不一致，文件可能被改动过")
        if kind == "run":
            rows = [("current", report)]
        elif kind == "experiment":
            runs = report.get("runs", [])
            if not isinstance(runs, list) or any(not isinstance(row, dict) for row in runs):
                raise ValueError("实验清单 runs 必须是对象列表")
            rows = [(row.get("name"), row) for row in runs]
        else:
            rows = [("baseline", report.get("run", {}))]
            best = report.get("best")
            if best is not None and not isinstance(best, dict):
                raise ValueError("搜索清单 best 必须是对象或 null")
            if best:
                rows.append(("best", best.get("run", {})))
            if report.get("observations"):
                rows.append(("observed", report["observations"]))
            if path.name != "comparison.csv":
                selected = "baseline" if path.name == "baseline.csv" else "best"
                rows = [("current", row) for label, row in rows if label == selected]
        if not rows or any(
            not isinstance(label, str) or not isinstance(row, dict) for label, row in rows
        ):
            raise ValueError("运行清单缺少有效的情景名称或运行对象")
        if any(row.get("status") == "diagnostic_only" or row.get("warnings") for _, row in rows):
            raise ValueError("运行清单标记为诊断结果，不能出图")
        return {
            label: {
                **row,
                "provenance_manifest": sidecar.name,
                "provenance_verified": recorded is not None,
            }
            for label, row in rows
        }
    return {}


def read_result_csv(path, variables=None, time_unit="", encoding="utf-8-sig"):
    path = Path(path)
    raw = path.read_bytes()
    fingerprint = hashlib.sha256(raw).hexdigest()
    provenance = csv_provenance(path, fingerprint)
    reader = csv.DictReader(io.StringIO(raw.decode(encoding), newline=""))
    columns = reader.fieldnames or []
    if len(columns) != len(set(columns)) or "Time" not in columns:
        raise ValueError("CSV 需要唯一列名和 Time 列；支持宽表或 Scenario,Time,Variable,Value 长表")
    long_form = set(columns) == {"Scenario", "Time", "Variable", "Value"}
    rows = list(reader)
    if (
        not rows
        or len(rows) > 2_000_000
        or any(None in row or any(value is None for value in row.values()) for row in rows)
    ):
        raise ValueError("CSV 为空、行数超限或字段数量不一致")
    available = (
        list(dict.fromkeys(row["Variable"] for row in rows))
        if long_form
        else [name for name in columns if name != "Time"]
    )
    variables = variables or available
    if any(name not in available for name in variables):
        raise ValueError("请求的变量不在 CSV 中")
    groups = {}
    if long_form:
        for row in rows:
            if row["Variable"] in variables:
                key = (row["Scenario"], row["Variable"])
                groups.setdefault(key, []).append((float(row["Time"]), float(row["Value"])))
    else:
        for variable in variables:
            groups[("current", variable)] = [
                (float(row["Time"]), float(row[variable])) for row in rows
            ]
    labels = list(dict.fromkeys(label for label, _ in groups))
    results = []
    for label in labels:
        series, times = {}, None
        for variable in variables:
            pairs = groups.get((label, variable))
            if not pairs:
                raise ValueError(f"{label}: 缺少变量 {variable}")
            current_times, values = map(list, zip(*pairs, strict=False))
            if times is not None and current_times != times:
                raise ValueError("同一情景的变量时间网格不一致")
            times, series[variable] = current_times, values
        metadata = provenance.get(label, {})
        recorded_unit = metadata.get("time_unit", "")
        if time_unit and recorded_unit and time_unit != recorded_unit:
            raise ValueError("--time-unit 与运行清单记录的时间单位不一致")
        results.append(
            (
                label,
                SimpleNamespace(
                    times=times,
                    series=series,
                    metadata={
                        **metadata,
                        "source_csv_sha256": fingerprint,
                        "time_unit": time_unit or recorded_unit,
                        "status": metadata.get("status", "imported"),
                        "provenance_verified": metadata.get("provenance_verified", False),
                    },
                ),
            )
        )
    validate_results(results, variables)
    return results, variables


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--var", action="append")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--time-unit", default="", help="时间单位，如 Year、Month")
    parser.add_argument(
        "--encoding", default="utf-8-sig", help="默认 UTF-8/BOM；旧中文 CSV 可用 gb18030"
    )
    plot_options(parser, style=True)
    args = parser.parse_args(argv)
    x_var = args.x_var
    if args.plot_style == "phase" and not x_var:
        raise ValueError("相位图（--plot-style phase）需要 --x-var 指定横轴变量")
    if x_var and args.plot_style != "phase":
        raise ValueError("--x-var 只能和 --plot-style phase 一起使用")
    columns = list(args.var) if args.var else None
    if x_var and columns is not None and x_var not in columns:
        columns.append(x_var)
    results, variables = read_result_csv(args.csv, columns, args.time_unit, args.encoding)
    if x_var:
        variables = [name for name in variables if name != x_var]
        if not variables:
            raise ValueError("除 --x-var 外还需要至少一个 --var 作为纵轴变量")
    report = export_figures(
        results,
        variables,
        args.output,
        args.dpi,
        args.formats,
        args.plot_style,
        inputs=[args.csv],
        plot_config=args.plot_config,
        theme=args.theme,
        size=args.size,
        x_variable=x_var,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
