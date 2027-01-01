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

# 色盲安全默认配色（Okabe & Ito 2008）：default、report 与 --palette okabe-ito 共用；
# plain 全黑靠线型区分，供黑白打印使用。
OKABE_ITO = [
    "#0072B2",
    "#D55E00",
    "#009E73",
    "#CC79A7",
    "#E69F00",
    "#56B4E9",
    "#000000",
    "#999999",
]
PALETTE_NAMES = {"okabe-ito": OKABE_ITO, "okabe": OKABE_ITO, "colorblind": OKABE_ITO}

# 单栏（A4 双栏期刊的一栏，约 3.5 in，即 1/4 页宽）下的最小有效字号要求：
# 默认画布 6.3 in、正文字号 12 pt、刻度 0.9 倍、图例/曲线编号 11 pt，缩到 3.5 in 后约 6.0 pt。
COLUMN_WIDTH_INCHES = 3.5
MIN_EFFECTIVE_POINT = 6.0

STYLE_PRESETS = {
    "default": {"colors": OKABE_ITO, "legend_font_size": 11},
    "plain": {
        "colors": ["#000000"],
        "line_styles": ["-", "--", "-.", ":"],
        "number_lines": True,
    },
    "report": {
        "colors": OKABE_ITO,
        "line_width": 1.6,
        "number_lines": False,
        "marker_size": 6,
        "legend_font_size": 11,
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


def parse_limits(spec):
    """解析 --xlim / --ylim：形如 '0,60' 或 '-1..5'，返回 (下限, 上限)。"""
    if spec is None:
        return None
    if isinstance(spec, (tuple, list)) and len(spec) == 2:
        low, high = spec
    else:
        text = str(spec).strip()
        match = re.fullmatch(
            r"\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*(?:,|\.\.|;)\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*",
            text,
        )
        if not match:
            raise ValueError("--xlim/--ylim 写成 下限,上限（如 --xlim 0,60）")
        low, high = float(match[1]), float(match[2])
    if (
        isinstance(low, bool)
        or isinstance(high, bool)
        or not isinstance(low, (int, float))
        or not isinstance(high, (int, float))
    ):
        raise ValueError("--xlim/--ylim 的上下限必须是数值")
    low, high = float(low), float(high)
    if not (math.isfinite(low) and math.isfinite(high)) or low >= high:
        raise ValueError("--xlim/--ylim 的上下限必须是有限数值且下限小于上限")
    return low, high


def parse_palette(spec):
    """解析 --palette：内置色盲安全配色名，或含 #RRGGBB 列表的 JSON 文件。返回 (colors, name)。"""
    if spec is None:
        return None
    text = str(spec).strip()
    if text.lower() in PALETTE_NAMES:
        return list(PALETTE_NAMES[text.lower()]), text.lower()
    path = Path(text)
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"--palette 文件不是有效 JSON: {exc}") from exc
        colors = data.get("colors") if isinstance(data, dict) else data
        hex_color = re.compile(r"#[0-9a-fA-F]{6}")
        if (
            not isinstance(colors, list)
            or not colors
            or not all(isinstance(c, str) and hex_color.fullmatch(c) for c in colors)
        ):
            raise ValueError("--palette 文件需要 #RRGGBB 颜色列表（或含 colors 字段的对象）")
        return colors, str(path)
    raise ValueError(
        "--palette 只接受 okabe-ito（okabe/colorblind 同义）或包含颜色列表的 JSON 文件"
    )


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
        help="绘图风格预设：default（Vensim DSS 风格 + 色盲安全配色，默认）、plain（黑白印刷）、report（期刊报告）",
    )
    parser.add_argument("--formats", help="额外导出格式，逗号分隔，如 png,pdf,svg")
    parser.add_argument("--plot-config", type=Path, help="样式 JSON，字段见 plot_config.json")
    parser.add_argument(
        "--xlabel", default=None, help="横轴标题（默认 Time (单位)；相位图为横轴变量名 (单位)）"
    )
    parser.add_argument("--ylabel", default=None, help="纵轴标题（默认 变量名 (单位)）")
    parser.add_argument("--xlim", default=None, help="横轴显示范围 下限,上限（默认取数据全程）")
    parser.add_argument("--ylim", default=None, help="纵轴显示范围 下限,上限（默认按数据范围取整）")
    parser.add_argument(
        "--palette",
        default=None,
        help="配色：okabe-ito（色盲安全）或 JSON 颜色列表文件；默认随 --style",
    )
    if style:
        parser.add_argument("--plot-style", choices=list(PLOT_STYLES), default="auto")
        parser.add_argument("--x-var", help="相位图的横轴变量（配合 --plot-style phase 使用）")
        parser.add_argument(
            "--panel-labels",
            action="store_true",
            default=None,
            help="小多图（--plot-style grid）每个子图加 (a)(b)(c) 面板编号",
        )


def _number(value, low, high, integer=False):
    if isinstance(value, bool) or not isinstance(value, int if integer else (int, float)):
        return False
    return math.isfinite(value) and low <= value <= high


def load_plot_config(path=None, theme="default", palette=None):
    """读取默认样式，叠加风格预设，再按用户 JSON 与 --palette 覆盖；未知字段和越界数值直接报错。"""
    if theme not in STYLE_PRESETS:
        raise ValueError("style 只能是 default、plain 或 report")
    config = json.loads(CONFIG_TEMPLATE.read_text(encoding="utf-8"))
    config.update(STYLE_PRESETS[theme])
    config["palette"] = "okabe-ito" if theme in {"default", "report"} else "black"
    if path:
        overrides = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        if not isinstance(overrides, dict) or set(overrides) - set(config):
            raise ValueError("plot-config 含未知字段，可用字段见 plot_config.json")
        config.update(overrides)
    if palette is not None:
        colors, name = parse_palette(palette)
        config["colors"] = colors
        config["palette"] = name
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
    for key, low, high in (("marker_repeats", 1, 20), ("max_lines", 1, 30), ("phase_arrows", 0, 4)):
        if not _number(config[key], low, high, integer=True):
            raise ValueError(f"{key} 必须为 {low} 到 {high} 的整数")
    for key in ("band_outer_alpha", "band_inner_alpha"):
        if not _number(config[key], 0.01, 1):
            raise ValueError(f"{key} 必须在 0.01 到 1 之间")
    if not isinstance(config["x_label"], str) or len(config["x_label"]) > 80:
        raise ValueError("x_label 必须是 80 字以内的字符串，空串表示 Time (单位)")
    for key in ("number_lines", "show_grid", "integer_time_ticks", "panel_labels"):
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


def effective_font_points(config, width_inches=None):
    """按单栏宽（1/4 页宽 3.5 in）估算各类文字的有效字号（pt），用于可读性核验。"""
    width = width_inches or config["width_inches"]
    factor = COLUMN_WIDTH_INCHES / width
    font = config["font_size"]
    legend = config["legend_font_size"]
    return {
        "tick": round(font * 0.9 * factor, 3),
        "axis": round(font * factor, 3),
        "legend": round(legend * factor, 3),
        "curve_label": round(legend * factor, 3),
    }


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


def _nice_limits(lo, hi, nbins=6):
    """坐标轴范围取整：覆盖全部数据，端点落在整齐刻度上，且留白不超过数据跨度的 40%。"""
    from matplotlib.ticker import MaxNLocator

    lo, hi = float(min(lo, hi)), float(max(lo, hi))
    if not (math.isfinite(lo) and math.isfinite(hi)):
        raise ValueError("坐标轴数据范围必须是有限数值")
    if hi - lo <= 0:
        delta = max(abs(lo), 1.0) * 0.05
        lo, hi = lo - delta, hi + delta
    span = hi - lo
    ticks = [
        float(v) for v in MaxNLocator(nbins=nbins, steps=[1, 2, 2.5, 5, 10]).tick_values(lo, hi)
    ]
    diffs = sorted(
        {round(b - a, 12) for a, b in zip(ticks, ticks[1:], strict=False) if b - a > 1e-12}
    )
    step = diffs[0] if diffs else span / nbins
    new_lo = math.floor(lo / step + 1e-9) * step
    new_hi = math.ceil(hi / step - 1e-9) * step
    if new_lo > lo:
        new_lo -= step
    if new_hi < hi:
        new_hi += step
    if new_hi - new_lo > 1.4 * span:
        pad = 0.04 * span
        new_lo, new_hi = lo - pad, hi + pad
    return new_lo, new_hi


def style_axis(
    axis,
    xlabel,
    ylabel="",
    title="",
    config=None,
    times=None,
    xlim=None,
    ylim=None,
    equal_aspect=False,
    panel_label=None,
    aspect_adjustable=None,
):
    """四边细框、刻度朝内、默认无网格；字号随画布缩放，轴标题可被覆盖。"""
    config = config or load_plot_config()
    scale = config.get("_scale", 1.0)
    font = config["font_size"]
    axis.set_xlabel(xlabel, fontsize=font)
    if ylabel:
        axis.set_ylabel(ylabel, fontsize=font)
    axis.tick_params(axis="both", labelsize=font * 0.9)
    if title:
        axis.set_title(title, fontsize=font + 1)
    if panel_label:
        axis.text(
            0.015,
            0.975,
            panel_label,
            transform=axis.transAxes,
            ha="left",
            va="top",
            fontsize=font * 0.95,
            zorder=9,
        )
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
    axis.margins(x=0, y=0)
    axis.ticklabel_format(axis="y", useOffset=False, style="plain")
    if xlim is not None:
        axis.set_xlim(float(xlim[0]), float(xlim[1]))
    elif times:
        axis.set_xlim(min(times), max(times))
    if ylim is not None:
        axis.set_ylim(float(ylim[0]), float(ylim[1]))
    if config.get("integer_time_ticks", True) and times is not None and not equal_aspect:
        _integer_ticks(axis, list(times))
    if equal_aspect:
        adjustable = aspect_adjustable or (
            "box" if (xlim is not None or ylim is not None) else "datalim"
        )
        axis.set_aspect("equal", adjustable=adjustable)


# ---------------------------- 图例与曲线编号的避让 ----------------------------


def _rects_intersect(a, b, pad=0.0):
    return (
        a[0] - pad < b[2] + pad
        and b[0] - pad < a[2] + pad
        and a[1] - pad < b[3] + pad
        and b[1] - pad < a[3] + pad
    )


def _dense_display_points(axis, curves, factor=4):
    """把每条曲线插值加密后换算到显示坐标，用于碰撞检查。"""
    import numpy as np

    result = []
    for xs, ys in curves:
        xs = [float(v) for v in xs]
        ys = [float(v) for v in ys]
        if not xs:
            result.append(np.empty((0, 2)))
            continue
        dx, dy = [], []
        for i in range(len(xs) - 1):
            for k in range(factor):
                t = k / factor
                dx.append(xs[i] + (xs[i + 1] - xs[i]) * t)
                dy.append(ys[i] + (ys[i + 1] - ys[i]) * t)
        dx.append(xs[-1])
        dy.append(ys[-1])
        result.append(axis.transData.transform(np.column_stack([dx, dy])))
    return result


def _rect_hits_points(rect, point_sets, pad=0.0):
    x0, y0, x1, y1 = rect[0] - pad, rect[1] - pad, rect[2] + pad, rect[3] + pad
    for arr in point_sets:
        if len(arr) == 0:
            continue
        if ((arr[:, 0] >= x0) & (arr[:, 0] <= x1) & (arr[:, 1] >= y0) & (arr[:, 1] <= y1)).any():
            return True
    return False


def _fit_outside_legend(figure, axis):
    """图例放在坐标区右侧时，把坐标区右边界收进来，保证图例完整落在画布内。"""
    legend = axis.get_legend()
    if legend is None:
        return
    for _ in range(4):
        figure.canvas.draw()
        renderer = figure.canvas.get_renderer()
        box = legend.get_window_extent(renderer)
        overflow = box.x1 - (figure.bbox.width - 4)
        if overflow <= 0:
            return
        position = axis.get_position()
        new_right = position.x1 - (overflow / figure.bbox.width) * 1.15 - 0.01
        if new_right < 0.35:
            new_right = 0.35
        figure.subplots_adjust(right=new_right)


def _place_legend(figure, axis, count, config, curves):
    """图例优先放在坐标区内真正不与曲线相交的角落；放不下时移到坐标区右侧外。"""
    if count < 2:
        return None, "none"
    options = {"frameon": False, "fontsize": config["legend_font_size"], "handlelength": 2.8}
    if count > 6:
        legend = axis.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2, **options)
        return legend, "below"
    dense = _dense_display_points(axis, curves, factor=4)
    for loc in (
        "best",
        "upper right",
        "upper left",
        "lower right",
        "lower left",
        "upper center",
        "lower center",
        "center right",
        "center left",
    ):
        legend = axis.legend(loc=loc, **options)
        figure.canvas.draw()
        renderer = figure.canvas.get_renderer()
        box = legend.get_window_extent(renderer)
        axes_box = axis.get_window_extent(renderer)
        rect = (box.x0, box.y0, box.x1, box.y1)
        inside = (
            rect[0] >= axes_box.x0
            and rect[2] <= axes_box.x1
            and rect[1] >= axes_box.y0
            and rect[3] <= axes_box.y1
        )
        if inside and not _rect_hits_points(rect, dense, pad=3.0):
            return legend, "inside"
        legend.remove()
    legend = axis.legend(loc="center left", bbox_to_anchor=(1.02, 0.5), **options)
    return legend, "outside_right"


def _label_color(axis, index, config):
    color = axis.lines[index].get_color() if index < len(axis.lines) else config["colors"][0]
    if isinstance(color, str) and color.upper() == "#FFFFFF":
        return "#000000"
    return color


def _place_curve_labels(figure, axis, curves, config):
    """每条曲线只写一次编号（1、2、3…）：从曲线末端向回找不压图例、不压其它曲线、不出边框的位置。"""
    if not config.get("number_lines"):
        return []
    import numpy as np
    from matplotlib.font_manager import FontProperties

    count = len(curves)
    if count < 1:
        return []
    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    axes_box = axis.get_window_extent(renderer)
    legend = axis.get_legend()
    legend_box = None
    if legend is not None:
        ext = legend.get_window_extent(renderer)
        legend_box = (ext.x0, ext.y0, ext.x1, ext.y1)
    font_pt = config["legend_font_size"]
    prop = FontProperties(size=font_pt)
    dense = _dense_display_points(axis, curves, factor=3)
    placed = []
    labels = []
    for index, (xs, ys) in enumerate(curves):
        if len(xs) < 2:
            continue
        text = str(index + 1)
        width, height, _ = renderer.get_text_width_height_descent(text, prop, ismath=False)
        pts = axis.transData.transform(
            np.column_stack([np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)])
        )
        others = [dense[j] for j in range(count) if j != index and j < len(dense)]
        chosen = None
        for fraction in (1.0, 0.93, 0.84, 0.72, 0.58, 0.44, 0.30, 0.16):
            position = min(len(pts) - 1, max(0, int(round(fraction * (len(pts) - 1)))))
            px, py = float(pts[position][0]), float(pts[position][1])
            for dx, dy in (
                (4, 4),
                (4, -height - 4),
                (-width - 4, 4),
                (-width - 4, -height - 4),
                (4, -height / 2),
                (-width - 4, -height / 2),
            ):
                rect = (px + dx, py + dy, px + dx + width, py + dy + height)
                if (
                    rect[0] < axes_box.x0 + 1
                    or rect[2] > axes_box.x1 - 1
                    or rect[1] < axes_box.y0 + 1
                    or rect[3] > axes_box.y1 - 1
                ):
                    continue
                if legend_box is not None and _rects_intersect(rect, legend_box, pad=2.0):
                    continue
                if any(_rects_intersect(rect, other, pad=2.5) for other in placed):
                    continue
                if _rect_hits_points(rect, others, pad=2.5):
                    continue
                chosen = rect
                break
            if chosen is not None:
                break
        if chosen is None:
            # 曲线全程被遮挡或重合时只在图例中区分，不再重复标注
            continue
        placed.append(chosen)
        inverse = axis.transData.inverted()
        x_data, y_data = inverse.transform((chosen[0], chosen[1]))
        label = axis.text(
            x_data,
            y_data,
            text,
            fontsize=font_pt,
            color=_label_color(axis, index, config),
            ha="left",
            va="bottom",
            zorder=8,
        )
        label.set_gid(f"curve-label-{index}")
        labels.append(label)
    return labels


def _resolve_limits(curves, axis_index, config, override):
    if override is not None:
        return float(override[0]), float(override[1])
    values = [value for curve in curves for value in curve[axis_index]]
    return _nice_limits(min(values), max(values))


def lines_figure(
    results, variable, xlabel, title="", config=None, ylabel=None, xlim=None, ylim=None
):
    """每个情景一条曲线；颜色与线型同时区分，黑白打印也能分辨。"""
    import matplotlib.pyplot as plt

    config = config or load_plot_config()
    count = len(results)
    if count > config["max_lines"]:
        raise ValueError("曲线数超过 max_lines，请分组出图或改用 --plot-style band")
    colors, styles = config["colors"], config["line_styles"]
    figure, axis = plt.subplots(figsize=(config["width_inches"], config["height_inches"]))
    curves = []
    for i, (label, result) in enumerate(results):
        values = result.series[variable]
        axis.plot(
            result.times,
            values,
            color=colors[i % len(colors)],
            linestyle=styles[i % len(styles)],
            linewidth=config["line_width"],
            label=label,
        )
        curves.append((result.times, values))
    times = results[0][1].times
    y_limits = _resolve_limits(curves, 1, config, ylim)
    x_limits = (float(xlim[0]), float(xlim[1])) if xlim is not None else (min(times), max(times))
    style_axis(
        axis,
        xlabel,
        ylabel if ylabel is not None else _ylabel(results, variable),
        title,
        config,
        times,
        xlim=x_limits,
        ylim=y_limits,
    )
    figure.tight_layout(pad=0.4)
    _, mode = _place_legend(figure, axis, count, config, curves)
    if mode == "outside_right":
        _fit_outside_legend(figure, axis)
    _place_curve_labels(figure, axis, curves, config)
    return figure


def band_figure(
    results, variable, xlabel, title="", config=None, ylabel=None, xlim=None, ylim=None
):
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
    curves = [(times, q95), (times, q50), (times, q05)]
    y_lo = min(ylim[0] if ylim else float(q05.min()), float(q05.min()))
    y_hi = max(ylim[1] if ylim else float(q95.max()), float(q95.max()))
    y_limits = (
        (y_lo, y_hi) if ylim is not None else _nice_limits(float(q05.min()), float(q95.max()))
    )
    x_limits = (float(xlim[0]), float(xlim[1])) if xlim is not None else (min(times), max(times))
    style_axis(
        axis,
        xlabel,
        ylabel if ylabel is not None else _ylabel(results, variable),
        title,
        config,
        times,
        xlim=x_limits,
        ylim=y_limits,
    )
    figure.tight_layout(pad=0.4)
    _, mode = _place_legend(figure, axis, 3, config, curves)
    if mode == "outside_right":
        _fit_outside_legend(figure, axis)
    return figure


def _variable_units(results, variable):
    """收集各情景元数据里某变量的单位（去空白）；空字符串表示未标注。"""
    found = set()
    for _, result in results:
        value = getattr(result, "metadata", {}).get("variable_units", {}).get(variable)
        found.add(str(value).strip() if value not in (None, "") else "")
    return found


def _phase_units_relation(results, x_variable, variable):
    x_units = _variable_units(results, x_variable)
    y_units = _variable_units(results, variable)
    if len(x_units) == 1 and len(y_units) == 1:
        x_unit, y_unit = next(iter(x_units)), next(iter(y_units))
        if x_unit and x_unit == y_unit:
            return True, x_unit, y_unit, ""
        if x_unit or y_unit:
            note = f"Units differ (x: {x_unit or '?'}, y: {y_unit or '?'}); axes not equal-scaled"
        else:
            note = "Units unknown; axes not equal-scaled"
        return False, x_unit, y_unit, note
    return False, "", "", "Units differ across scenarios; axes not equal-scaled"


def phase_figure(
    results,
    variable,
    x_variable,
    xlabel,
    title="",
    config=None,
    ylabel=None,
    xlim=None,
    ylim=None,
    equal_aspect=None,
):
    """相位图（x–y 图）：标出起点（空心圆）与少量方向箭头。

    只有两轴量纲相同（或调用方显式 equal_aspect=True）时才强制等比例坐标；
    量纲不同或未标注时用自适应坐标填满画布，并在图内标注量纲提示，避免
    件 vs 件/Month 这类数据被压成一条斜线和一片空白。
    """
    import matplotlib.pyplot as plt

    config = config or load_plot_config()
    count = len(results)
    if count > config["max_lines"]:
        raise ValueError("曲线数超过 max_lines，请分组出图或改用 --plot-style band")
    colors, styles = config["colors"], config["line_styles"]
    figure_width, figure_height = config["width_inches"], config["height_inches"]
    auto_equal, x_unit, y_unit, phase_note = _phase_units_relation(results, x_variable, variable)
    if equal_aspect is None:
        equal_aspect = auto_equal
    if not config.get("_fixed_canvas") and equal_aspect:
        raw_x = [v for _, result in results for v in result.series[x_variable]]
        raw_y = [v for _, result in results for v in result.series[variable]]
        x_span = max(raw_x) - min(raw_x)
        y_span = max(raw_y) - min(raw_y)
        if x_span > 0 and y_span > 0:
            # 默认画布按数据长宽比收紧，避免等比例相位图在宽画布上留出大片空
            figure_width = min(
                max(config["width_inches"] * 0.55, figure_height * x_span / y_span),
                config["width_inches"] * 1.6,
            )
    figure, axis = plt.subplots(figsize=(figure_width, figure_height))
    curves = []
    for i, (label, result) in enumerate(results):
        xs, ys = result.series[x_variable], result.series[variable]
        color = colors[i % len(colors)]
        axis.plot(
            xs,
            ys,
            color=color,
            linestyle=styles[i % len(styles)],
            linewidth=config["line_width"],
            label=label,
        )
        curves.append((xs, ys))
        axis.plot(
            [xs[0]],
            [ys[0]],
            marker="o",
            markersize=config["marker_size"] * 0.8,
            markerfacecolor="white",
            markeredgecolor=color,
            markeredgewidth=max(0.8, 0.9 * config.get("_scale", 1.0)),
            linestyle="none",
            label="_nolegend_",
            zorder=5,
        )
        arrow_count = config.get("phase_arrows", 2)
        if arrow_count and len(xs) >= 4:
            fractions = [0.3, 0.65, 0.48, 0.82][:arrow_count]
            spots = sorted(
                {max(1, min(len(xs) - 2, int(round(f * (len(xs) - 1))))) for f in fractions}
            )
            for spot in spots:
                axis.annotate(
                    "",
                    xy=(xs[spot + 1], ys[spot + 1]),
                    xytext=(xs[spot - 1], ys[spot - 1]),
                    arrowprops={
                        "arrowstyle": "-|>,head_length=0.45,head_width=0.2",
                        "color": color,
                        "lw": config["line_width"],
                        "shrinkA": 0,
                        "shrinkB": 0,
                    },
                    zorder=4,
                )
    x_limits = _resolve_limits(curves, 0, config, xlim)
    y_limits = _resolve_limits(curves, 1, config, ylim)
    style_axis(
        axis,
        xlabel,
        ylabel if ylabel is not None else _ylabel(results, variable),
        title,
        config,
        None,
        xlim=x_limits,
        ylim=y_limits,
    )
    figure.tight_layout(pad=0.4)
    _, mode = _place_legend(figure, axis, count, config, curves)
    if mode == "outside_right":
        _fit_outside_legend(figure, axis)
    if equal_aspect:
        _equalize_phase_axis(axis, figure, x_fixed=xlim is not None, y_fixed=ylim is not None)
        axis.set_aspect("equal", adjustable="box")
        axis._phase_aspect_mode = "equal"
    else:
        axis.set_aspect("auto")
        axis._phase_aspect_mode = "auto"
        note = (
            phase_note
            or f"Units differ (x: {x_unit or '?'}, y: {y_unit or '?'}); axes not equal-scaled"
        )
        axis._phase_note = note
        axis.text(
            0.992,
            0.985,
            note,
            transform=axis.transAxes,
            ha="right",
            va="top",
            fontsize=max(7.0, 7.2 * config.get("_scale", 1.0)),
            color="#555555",
            zorder=7,
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.72, "pad": 1.5},
        )
    axis._phase_units = (x_unit, y_unit)
    return figure


def _equalize_phase_axis(axis, figure, x_fixed=False, y_fixed=False):
    """让相位图两轴单位长度相同：按坐标区实际宽高比扩大较窄方向的范围（只扩大、不缩小）。

    两个方向都被 --xlim/--ylim 固定时不动范围，交给等比例坐标框自动缩短边。
    """
    if x_fixed and y_fixed:
        return
    position = axis.get_position()
    width_in, height_in = figure.get_size_inches()
    box_w = position.width * width_in
    box_h = position.height * height_in
    if box_w <= 0 or box_h <= 0:
        return
    x0, x1 = axis.get_xlim()
    y0, y1 = axis.get_ylim()
    scale_x = (x1 - x0) / box_w
    scale_y = (y1 - y0) / box_h
    if not x_fixed and not y_fixed:
        step = max(scale_x, scale_y)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        half_x, half_y = step * box_w / 2, step * box_h / 2
        axis.set_xlim(cx - half_x, cx + half_x)
        axis.set_ylim(cy - half_y, cy + half_y)
    elif not y_fixed:
        half_y = scale_x * box_h / 2
        cy = (y0 + y1) / 2
        axis.set_ylim(cy - half_y, cy + half_y)
    else:
        half_x = scale_y * box_w / 2
        cx = (x0 + x1) / 2
        axis.set_xlim(cx - half_x, cx + half_x)


def grid_figure(
    results,
    variables,
    xlabel,
    title="",
    config=None,
    ylabel=None,
    xlim=None,
    panel_labels=None,
):
    """小多图：每个变量一个子图、最多 2 列，共用横轴；奇数个变量时最后一个子图横跨两列。"""
    import matplotlib.pyplot as plt
    from matplotlib.gridspec import GridSpec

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
        figure_height = base_height * (1.0 if nrows == 1 else 0.95 * nrows)
    figure = plt.figure(figsize=(figure_width, figure_height))
    grid = GridSpec(nrows, ncols, figure=figure)
    axes_list = []
    for index in range(len(variables)):
        row, column = divmod(index, ncols)
        if index == len(variables) - 1 and nrows > 1 and ncols == 2 and len(variables) % 2 == 1:
            axis = figure.add_subplot(grid[row, :])
        else:
            axis = figure.add_subplot(grid[row, column])
        axes_list.append(axis)
    colors, styles = config["colors"], config["line_styles"]
    times = results[0][1].times
    x_limits = (float(xlim[0]), float(xlim[1])) if xlim is not None else (min(times), max(times))
    panels = []
    use_panels = config["panel_labels"] if panel_labels is None else bool(panel_labels)
    for index, variable in enumerate(variables):
        axis = axes_list[index]
        curves = []
        for i, (label, result) in enumerate(results):
            axis.plot(
                result.times,
                result.series[variable],
                color=colors[i % len(colors)],
                linestyle=styles[i % len(styles)],
                linewidth=config["line_width"],
                label=label,
            )
            curves.append((result.times, result.series[variable]))
        y_limits = _resolve_limits(curves, 1, config, None)
        panel_label = f"({chr(ord('a') + index)})" if use_panels else None
        y_label = ylabel if ylabel is not None else _ylabel(results, variable)
        bottom_row = index >= len(variables) - ncols
        style_axis(
            axis,
            xlabel if bottom_row else "",
            y_label,
            "",
            config,
            times,
            xlim=x_limits,
            ylim=y_limits,
            panel_label=panel_label,
        )
        panels.append((axis, curves))
    top = 0.95 if title else 1.0
    figure.tight_layout(pad=0.4, rect=(0, 0, 1, top))
    if title:
        figure.suptitle(title, fontsize=config["font_size"] + 1)
    if count >= 2:
        handles, labels = axes_list[0].get_legend_handles_labels()
        legend = figure.legend(
            handles,
            labels,
            loc="lower center",
            bbox_to_anchor=(0.5, 0.005),
            ncol=min(count, 4),
            frameon=False,
            fontsize=config["legend_font_size"],
            handlelength=2.8,
        )
        band = 0.0
        for _ in range(4):
            figure.canvas.draw()
            renderer = figure.canvas.get_renderer()
            legend_box = legend.get_window_extent(renderer)
            lowest = min(axis.get_tightbbox(renderer).y0 for axis, _ in panels)
            if lowest >= legend_box.y1 + 6:
                break
            band += (legend_box.y1 + 8 - lowest) / figure.bbox.height + 0.008
            if band > 0.35:
                break
            figure.tight_layout(pad=0.4, rect=(0, band, 1, top))
    for axis, curves in panels:
        _place_curve_labels(figure, axis, curves, config)
    return figure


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
    xlabel=None,
    ylabel=None,
    xlim=None,
    ylim=None,
    palette=None,
    panel_labels=None,
):
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not 72 <= dpi <= 1200:
        raise ValueError("DPI 必须为 72 到 1200 的整数")
    if style not in PLOT_STYLES:
        raise ValueError("plot-style 只能是 auto、lines、band、phase 或 grid")
    pixel_size = parse_size(size)
    xlim = parse_limits(xlim)
    ylim = parse_limits(ylim)
    for label, value in (("--xlabel", xlabel), ("--ylabel", ylabel), ("title", title)):
        if value is not None and (not isinstance(value, str) or len(value) > 120):
            raise ValueError(f"{label} 必须是 120 字以内的字符串")
    validate_results(results, variables)
    config = load_plot_config(plot_config, theme, palette)
    if panel_labels is not None:
        config["panel_labels"] = bool(panel_labels)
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
    default_xlabel = f"Time ({unit})" if unit else "Time"
    phase_xlabel = _ylabel(results, x_variable) if style == "phase" else ""
    resolved_xlabel = (
        xlabel
        if xlabel is not None
        else (config.get("x_label") or (phase_xlabel if style == "phase" else default_xlabel))
    )
    report = {
        "style": style,
        "theme": theme,
        "palette": config.get("palette", theme),
        "dpi": dpi,
        "size": {
            "requested": str(size) if size is not None else None,
            "width_px": width_px,
            "height_px": height_px,
            "scale": round(scale, 4),
        },
        "title": title,
        "labels": {"x": resolved_xlabel, "y": ylabel, "title": title},
        "limits": {"xlim": list(xlim) if xlim else None, "ylim": list(ylim) if ylim else None},
        "time_unit": unit,
        "figures": [],
        "plot_config": config,
        "effective_font_points": effective_font_points(render),
        "runs": [{"name": label, **getattr(result, "metadata", {})} for label, result in results],
    }
    if style == "phase":
        report["x_variable"] = x_variable
        equal_phase, x_unit, y_unit, phase_note = _phase_units_relation(
            results, x_variable, variables[0]
        )
        report["phase_aspect"] = "equal" if equal_phase else "auto"
        report["phase_units"] = {"x": x_unit, "y": y_unit}
        report["phase_note"] = (
            ""
            if equal_phase
            else (
                phase_note
                or f"Units differ (x: {x_unit or '?'}, y: {y_unit or '?'}); axes not equal-scaled"
            )
        )
    units_text = "".join(
        str(getattr(result, "metadata", {}).get("variable_units", {}).get(name, ""))
        for _, result in results
        for name in ([*variables, x_variable] if style == "phase" else variables)
    )
    ylabels_text = "".join(
        ylabel if ylabel is not None else _ylabel(results, name) for name in variables
    )
    corpus = (
        report.get("phase_note", "")
        + "".join(variables)
        + "".join(label for label, _ in results)
        + title
        + resolved_xlabel
        + phase_xlabel
        + ylabels_text
        + units_text
        + "0123456789−–%(), abcdef"
        + ("Medians" if style == "band" else "")
    )
    fonts = font_settings(corpus, render)
    report["resolved_font_families"] = fonts["font.family"]
    # 全部渲染成功后再写文件，中途出错不会留下半套图片
    rendered = []
    with plt.rc_context(fonts):
        if style == "grid":
            figure = grid_figure(
                results,
                variables,
                resolved_xlabel,
                title,
                render,
                ylabel=ylabel,
                xlim=xlim,
                panel_labels=panel_labels,
            )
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
                    figure = lines_figure(
                        results,
                        variable,
                        resolved_xlabel,
                        title,
                        render,
                        ylabel=ylabel,
                        xlim=xlim,
                        ylim=ylim,
                    )
                elif style == "band":
                    figure = band_figure(
                        results,
                        variable,
                        resolved_xlabel,
                        title,
                        render,
                        ylabel=ylabel,
                        xlim=xlim,
                        ylim=ylim,
                    )
                else:
                    figure = phase_figure(
                        results,
                        variable,
                        x_variable,
                        resolved_xlabel,
                        title,
                        render,
                        ylabel=ylabel,
                        xlim=xlim,
                        ylim=ylim,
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
    parser.add_argument("--title", default="")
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
        title=args.title,
        inputs=[args.csv],
        plot_config=args.plot_config,
        theme=args.theme,
        size=args.size,
        x_variable=x_var,
        xlabel=args.xlabel,
        ylabel=args.ylabel,
        xlim=args.xlim,
        ylim=args.ylim,
        palette=args.palette,
        panel_labels=args.panel_labels,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
