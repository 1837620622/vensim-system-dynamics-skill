"""把 MDL 草图画成 SVG/HTML 预览，用于检查几何；最终结构图仍以 Vensim 导出为准。"""

from __future__ import annotations

import io
import math
from html import escape
from pathlib import Path

import font_support
from mdl_document import atomic_write, separate_output
from sketch_geometry import (
    LINE_HEIGHT,
    NATIVE_CLOUD_CODE,
    arc_svg_data,
    arrow_path,
    bounds,
    box,
    is_cloud_candidate,
    measure_view,
    pipe_endpoint_ids,
    polarity_spot,
    shown,
    time_label_box,
    time_label_owners,
    visible,
    wrap_label,
)


def _color(value, default="#000000"):
    parts = value.split("-")
    if len(parts) == 3 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
        return "#" + "".join(f"{int(p):02x}" for p in parts)
    return default


def _polarity_spot(path, boxes, back=16.0, offset=9.0, pipes=()):
    """极性符号的位置；实现在 sketch_geometry，供预览与布局检查共用。"""
    return polarity_spot(path, boxes, pipes=pipes, back=back, offset=offset)


def _cloud_points(x, y, w, h):
    """近似原生云图标的波浪轮廓。"""
    return " ".join(
        f"{x + max(w, 12) * (1 + 0.15 * math.sin(6 * t)) * math.cos(t):.2f},"
        f"{y + max(h, 9) * (1 + 0.15 * math.sin(6 * t)) * math.sin(t):.2f}"
        for t in [i * math.tau / 48 for i in range(49)]
    )


def _loop_symbol(x, y, radius, clockwise):
    """Vensim 回路标记的圆形箭头：圆周留约 50° 缺口，箭头指向回路走向。"""
    gap = math.radians(50)
    start = -math.pi / 2 + (gap / 2 if clockwise else -gap / 2)
    end = start + (math.tau - gap) * (1 if clockwise else -1)
    sx, sy = x + radius * math.cos(start), y + radius * math.sin(start)
    ex, ey = x + radius * math.cos(end), y + radius * math.sin(end)
    return (
        f'<path d="M{sx:.2f},{sy:.2f} A{radius:g},{radius:g} 0 1 {1 if clockwise else 0} '
        f'{ex:.2f},{ey:.2f}" fill="none" stroke="#222" stroke-width="1.1" '
        'marker-end="url(#head)"/>'
    )


def _pipe_is_downstream(view, arrow):
    """管道段是否通向下游端（箭头头部所在端）；规则与 natural 骨架识别一致。"""
    source, target = view.objects.get(arrow.from_id), view.objects.get(arrow.to_id)
    if source is None or target is None:
        return True
    if source.kind == 11 and target.kind != 11:
        return not bool(arrow.shape & 64)
    return False


def view_svg(view, lines, show_ids=False):
    """把一个视图画成调试 SVG：柔和圆弧、原生双线管道、云、阀门与 <Time> 预留区。"""
    paths = {arrow.obj_id: arrow_path(view, arrow) for arrow in view.arrows if shown(view, arrow)}
    points = [point for path in paths.values() for point in path]
    owners = time_label_owners(view)
    for obj in view.objects.values():
        if visible(obj):
            points.extend(((obj.x - obj.w, obj.y - obj.h), (obj.x + obj.w, obj.y + obj.h)))
    for owner in owners:
        rect = time_label_box(owner)
        points.extend(((rect[0], rect[1]), (rect[2], rect[3])))
    xmin, ymin, xmax, ymax = bounds(points)
    width, height = max(300, xmax - xmin + 80), max(160, ymax - ymin + 80)
    pipe_ends = pipe_endpoint_ids(view)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{xmin - 40:g} {ymin - 40:g} {width:g} {height:g}" role="img" aria-label="{escape(view.name, quote=True)}">',
        '<defs><marker id="head" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L8,4 L0,8 z" fill="context-stroke"/></marker>'
        '<marker id="pipehead" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="3.2" markerHeight="3.2" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#222"/></marker></defs>',
        '<style>text{font-family:"Source Han Sans SC","Noto Sans CJK SC","PingFang SC","Microsoft YaHei","SimHei",sans-serif;fill:#161616} .id{font-size:9px;fill:#777} .time{font-size:10px;fill:#8a8a8a}</style>',
    ]
    # ---- 管道：双线，只在下游端画箭头头部 ----
    for arrow in view.arrows:
        path = paths.get(arrow.obj_id, [])
        if not path or not arrow.is_physical_flow:
            continue
        data = "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in path)
        head = ' marker-end="url(#pipehead)"' if _pipe_is_downstream(view, arrow) else ""
        parts.append(f'<path d="{data}" fill="none" stroke="#222222" stroke-width="5"{head}/>')
        parts.append(f'<path d="{data}" fill="none" stroke="white" stroke-width="2.4"/>')
    # ---- 信息箭头：原生单控制点圆弧 ----
    label_boxes = [box(obj, 2) for obj in view.objects.values() if visible(obj)]
    pipe_segments = [
        (path[i], path[i + 1])
        for arrow in view.arrows
        if arrow.is_physical_flow
        for path in [paths.get(arrow.obj_id, [])]
        for i in range(len(path) - 1)
    ]
    for arrow in view.arrows:
        path = paths.get(arrow.obj_id, [])
        if not path or arrow.is_physical_flow:
            continue
        data = arc_svg_data(view, arrow, path)
        color = _color(arrow.fields[11])
        parts.append(
            f'<path d="{data}" fill="none" stroke="{color}" stroke-width="1.3" '
            'stroke-linecap="round" stroke-linejoin="round" marker-end="url(#head)"/>'
        )
        polarity = int(arrow.fields[6] or 0)
        if 32 <= polarity <= 126:
            px, py = _polarity_spot(path, label_boxes, pipes=pipe_segments)
            parts.append(
                f'<text x="{px:.2f}" y="{py:.2f}" font-size="13" text-anchor="middle" dominant-baseline="central">{escape(chr(polarity))}</text>'
            )
        # dtype 的原值保留在模型中；预览只标注有意义的低位延迟标记。
        if int(arrow.fields[9] or 0) & 3:
            mid = path[len(path) // 2]
            parts.append(f'<text x="{mid[0]:.2f}" y="{mid[1] - 5:.2f}" font-size="12">||</text>')
    # ---- 原生自动 <Time> 标签的预留区（虚线框，仅供调试） ----
    for owner in owners:
        x0, y0, x1, y1 = time_label_box(owner)
        parts.append(
            f'<rect x="{x0:g}" y="{y0:g}" width="{x1 - x0:g}" height="{y1 - y0:g}" fill="none" stroke="#b0b0b0" stroke-dasharray="3 2"/>'
        )
        parts.append(
            f'<text class="time" x="{(x0 + x1) / 2:g}" y="{(y0 + y1) / 2:g}" text-anchor="middle" dominant-baseline="central">&lt;Time&gt;</text>'
        )
    # ---- 对象 ----
    for obj in view.objects.values():
        if not visible(obj):
            continue
        x, y, w, h = obj.x, obj.y, abs(obj.w), abs(obj.h)
        label = ""
        if obj.kind == 10:
            if obj.shape & 31 == 3 and not obj.is_shadow:
                parts.append(
                    f'<rect x="{x - w:g}" y="{y - h:g}" width="{2 * w:g}" height="{2 * h:g}" fill="white" stroke="#222" stroke-width="1.4"/>'
                )
            label = f"<{obj.name}>" if obj.is_shadow else obj.name
        elif obj.kind == 11:
            parts.append(
                f'<path d="M{x - w:g},{y - h:g} L{x + w:g},{y + h:g} L{x + w:g},{y - h:g} L{x - w:g},{y + h:g} Z" fill="white" stroke="#222"/>'
            )
        elif is_cloud_candidate(obj, pipe_ends):
            if obj.name.strip() == NATIVE_CLOUD_CODE:
                parts.append(
                    f'<polygon points="{_cloud_points(x, y, w, h)}" fill="white" stroke="#222"/>'
                )
            else:
                # 非 48 代码：原生 Vensim 不显示云，预览用红色虚线提示需要修复。
                parts.append(
                    f'<polygon points="{_cloud_points(x, y, w, h)}" fill="none" stroke="#c0392b" stroke-dasharray="3 2"><title>非原生云代码 {escape(obj.name)}：Vensim 不会显示云图标</title></polygon>'
                )
        elif obj.kind == 12 and obj.bits & 4:
            label = lines[obj.line_index + 1].strip() if obj.line_index + 1 < len(lines) else ""
            if obj.shape & 31 in (4, 5):
                parts.append(_loop_symbol(x, y, max(w, h, 10), obj.shape & 31 == 4))
        else:
            label = f"[object {obj.obj_id}]"
        if label:
            font = obj.font
            # 影子的尖括号另占约 6px 半宽，与 sketch_geometry.box 的留白一致；存量框内
            # 左右各留 8px（按字号缩放），与排版时的存量尺寸口径一致
            boxed = obj.kind == 10 and obj.shape & 31 == 3 and not obj.is_shadow
            wrap_width = w + (6 if obj.is_shadow else 0) - (8 * font / 12 if boxed else 0)
            rows = wrap_label(
                label, wrap_width if obj.kind == 10 and not obj.attached_to_valve else 0, font
            )
            first = -(len(rows) - 1) / 2 * font * LINE_HEIGHT
            spans = "".join(
                f'<tspan x="{x:g}" dy="{(first if i == 0 else font * LINE_HEIGHT):g}">{escape(row)}</tspan>'
                for i, row in enumerate(rows)
            )
            parts.append(
                f'<text class="label" x="{x:g}" y="{y:g}" font-size="{font}" text-anchor="middle" dominant-baseline="central">{spans}</text>'
            )
        if show_ids:
            parts.append(f'<text class="id" x="{x + w + 4:g}" y="{y - h:g}">{obj.obj_id}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def _cloud_polygon(x, y, w, h):
    points = _cloud_points(x, y, w, h)
    pairs = [tuple(map(float, item.split(","))) for item in points.split()]
    del pairs[-1]  # 最后一个点与起点重合，铺画多边形时可省略
    return pairs


def _arrowhead(tip, tail, length, width):
    """返回以 tip 为尖端、方向从 tail 到 tip 的三角形顶点。"""
    dx, dy = tip[0] - tail[0], tip[1] - tail[1]
    norm = math.hypot(dx, dy) or 1.0
    ux, uy = dx / norm, dy / norm
    bx, by = tip[0] - ux * length, tip[1] - uy * length
    px, py = -uy * width / 2, ux * width / 2
    return [(tip[0], tip[1]), (bx + px, by + py), (bx - px, by - py)]


def _loop_arc_points(x, y, radius, clockwise, steps=48):
    gap = math.radians(50)
    start = -math.pi / 2 + (gap / 2 if clockwise else -gap / 2)
    sweep = (math.tau - gap) * (1 if clockwise else -1)
    return [
        (
            x + radius * math.cos(start + sweep * i / steps),
            y + radius * math.sin(start + sweep * i / steps),
        )
        for i in range(steps + 1)
    ]


def render_view_png(view, lines, output, size=None, dpi=150, show_ids=False):
    """把一个视图按 MDL 草图几何渲染成 PNG（可用于 4K 结构图样张）。

    与 SVG 预览使用同一套几何（单控制点圆弧、双线管道、阀门、云、R/B 环标）；
    matplotlib 缺失时报错并提示安装 requirements/plots.txt。字号、线宽随像素尺寸缩放，
    指定 --size 时画布像素尺寸与给定值完全一致（画幅比例不同时居中留白，不拉伸）。
    """
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import Polygon, Rectangle
    except ImportError as exc:  # pragma: no cover - 依赖可选
        raise RuntimeError(
            "导出 PNG 预览需要可选依赖 matplotlib（requirements/plots.txt）"
        ) from exc
    from result_plotting import SIZE_MIN_SIDE, parse_size

    pixel_size = parse_size(size)
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not 72 <= dpi <= 1200:
        raise ValueError("DPI 必须为 72 到 1200 的整数")
    paths = {arrow.obj_id: arrow_path(view, arrow) for arrow in view.arrows if shown(view, arrow)}
    points = [point for path in paths.values() for point in path]
    owners = time_label_owners(view)
    for obj in view.objects.values():
        if visible(obj):
            points.extend(((obj.x - obj.w, obj.y - obj.h), (obj.x + obj.w, obj.y + obj.h)))
    for owner in owners:
        rect = time_label_box(owner)
        points.extend(((rect[0], rect[1]), (rect[2], rect[3])))
    xmin, ymin, xmax, ymax = bounds(points)
    pad = 24.0
    data_width = max(120.0, xmax - xmin + 2 * pad)
    data_height = max(80.0, ymax - ymin + 2 * pad)
    if pixel_size is None:
        # 默认每单位 2 像素，接近 2x 预览分辨率
        pixel_size = (
            max(SIZE_MIN_SIDE, round(data_width * 2)),
            max(SIZE_MIN_SIDE, round(data_height * 2)),
        )
    px_w, px_h = pixel_size

    # 先收集全部文字，逐字核对字形后再排版（避免缺字变成方块）
    pipe_ends = pipe_endpoint_ids(view)
    label_boxes = [box(obj, 2) for obj in view.objects.values() if visible(obj)]
    pipe_segments = [
        (path[i], path[i + 1])
        for arrow in view.arrows
        if arrow.is_physical_flow
        for path in [paths.get(arrow.obj_id, [])]
        for i in range(len(path) - 1)
    ]
    corpus = ["<Time>", "0123456789"]
    object_rows = {}
    for obj in view.objects.values():
        if not visible(obj):
            continue
        if obj.kind == 10:
            label = f"<{obj.name}>" if obj.is_shadow else obj.name
        elif obj.kind == 12 and obj.bits & 4:
            label = lines[obj.line_index + 1].strip() if obj.line_index + 1 < len(lines) else ""
        elif obj.kind in (10, 11) or is_cloud_candidate(obj, pipe_ends):
            label = ""
        else:
            label = f"[object {obj.obj_id}]"
        if label:
            font = obj.font
            boxed = obj.kind == 10 and obj.shape & 31 == 3 and not obj.is_shadow
            wrap_width = abs(obj.w) + (6 if obj.is_shadow else 0) - (8 * font / 12 if boxed else 0)
            rows = wrap_label(
                label, wrap_width if obj.kind == 10 and not obj.attached_to_valve else 0, font
            )
            object_rows[obj.obj_id] = rows
            corpus.extend(rows)
    polarity_marks = {}
    for arrow in view.arrows:
        path = paths.get(arrow.obj_id, [])
        if not path or arrow.is_physical_flow:
            continue
        polarity = int(arrow.fields[6] or 0)
        if 32 <= polarity <= 126:
            spot = _polarity_spot(path, label_boxes, pipes=pipe_segments)
            polarity_marks[arrow.obj_id] = (chr(polarity), spot)
            corpus.append(chr(polarity))
    fonts, font_info = font_support.resolve_plot_fonts("".join(corpus), None)
    if font_info["missing_chars"]:
        font_info["warning"] = font_support.warn_missing_glyphs(
            font_info["missing_chars"], "草图 PNG 导出"
        )

    # 加 0.01px 避免浮点截断少一像素
    with plt.rc_context(fonts):
        fig = plt.figure(figsize=((px_w + 0.01) / dpi, (px_h + 0.01) / dpi), dpi=dpi)
        fig.patch.set_facecolor("white")
        ax = fig.add_axes((0, 0, 1, 1))
        ax.set_xlim(xmin - pad, xmin - pad + data_width)
        ax.set_ylim(ymin - pad + data_height, ymin - pad)
        ax.set_aspect("equal", adjustable="box", anchor="C")
        ax.axis("off")
        scale_px = min(px_w / data_width, px_h / data_height)
        px_to_pt = scale_px * 72.0 / dpi

        def pt(px):
            return max(0.2, px * px_to_pt)

        def text(x, y, value, font_px, color="#161616", ha="center"):
            ax.text(
                x,
                y,
                value,
                fontsize=pt(font_px),
                color=color,
                ha=ha,
                va="center",
                linespacing=1.15,
                zorder=6,
            )

        # ---- 管道：双线，只在下游端画箭头 ----
        for arrow in view.arrows:
            path = paths.get(arrow.obj_id, [])
            if not path or not arrow.is_physical_flow:
                continue
            xs, ys = zip(*path, strict=False)
            ax.plot(xs, ys, color="#222222", linewidth=pt(5.0), solid_capstyle="butt", zorder=2)
            ax.plot(xs, ys, color="white", linewidth=pt(2.4), solid_capstyle="butt", zorder=3)
            if _pipe_is_downstream(view, arrow) and len(path) >= 2:
                head = _arrowhead(path[-1], path[-2], 12.0, 8.0)
                ax.add_patch(
                    Polygon(head, closed=True, facecolor="#222222", edgecolor="none", zorder=4)
                )
        # ---- 信息箭头 ----
        for arrow in view.arrows:
            path = paths.get(arrow.obj_id, [])
            if not path or arrow.is_physical_flow:
                continue
            color = _color(arrow.fields[11])
            xs, ys = zip(*path, strict=False)
            ax.plot(
                xs,
                ys,
                color=color,
                linewidth=pt(1.3),
                solid_capstyle="round",
                solid_joinstyle="round",
                zorder=3,
            )
            if len(path) >= 2:
                head = _arrowhead(path[-1], path[-2], 9.0, 5.5)
                ax.add_patch(
                    Polygon(head, closed=True, facecolor=color, edgecolor="none", zorder=4)
                )
            if arrow.obj_id in polarity_marks:
                mark, (px, py) = polarity_marks[arrow.obj_id]
                text(px, py, mark, 13.0)
            if int(arrow.fields[9] or 0) & 3:
                mid = path[len(path) // 2]
                ax.text(
                    mid[0],
                    mid[1] - 5,
                    "||",
                    fontsize=pt(12.0),
                    color="#161616",
                    ha="center",
                    va="center",
                    zorder=5,
                )
        # ---- <Time> 预留区 ----
        for owner in owners:
            x0, y0, x1, y1 = time_label_box(owner)
            ax.add_patch(
                Rectangle(
                    (x0, y0),
                    x1 - x0,
                    y1 - y0,
                    fill=False,
                    edgecolor="#b0b0b0",
                    linewidth=pt(0.8),
                    linestyle=(0, (3, 2)),
                    zorder=1,
                )
            )
            text((x0 + x1) / 2, (y0 + y1) / 2, "<Time>", 10.0, color="#8a8a8a")
        # ---- 对象 ----
        for obj in view.objects.values():
            if not visible(obj):
                continue
            x, y, w, h = obj.x, obj.y, abs(obj.w), abs(obj.h)
            if obj.kind == 10:
                if obj.shape & 31 == 3 and not obj.is_shadow:
                    ax.add_patch(
                        Rectangle(
                            (x - w, y - h),
                            2 * w,
                            2 * h,
                            facecolor="white",
                            edgecolor="#222222",
                            linewidth=pt(1.4),
                            zorder=2,
                        )
                    )
            elif obj.kind == 11:
                # 阀门：两个尖端相对的三角形
                ax.add_patch(
                    Polygon(
                        [(x - w, y - h), (x - w, y + h), (x, y)],
                        closed=True,
                        facecolor="white",
                        edgecolor="#222222",
                        linewidth=pt(1.2),
                        zorder=2,
                    )
                )
                ax.add_patch(
                    Polygon(
                        [(x + w, y - h), (x + w, y + h), (x, y)],
                        closed=True,
                        facecolor="white",
                        edgecolor="#222222",
                        linewidth=pt(1.2),
                        zorder=2,
                    )
                )
            elif is_cloud_candidate(obj, pipe_ends):
                cloud = _cloud_polygon(x, y, w, h)
                if obj.name.strip() == NATIVE_CLOUD_CODE:
                    ax.add_patch(
                        Polygon(
                            cloud,
                            closed=True,
                            facecolor="white",
                            edgecolor="#222222",
                            linewidth=pt(1.1),
                            zorder=2,
                        )
                    )
                else:
                    # 非 48 代码：原生 Vensim 不显示云，预览用红色虚线提示需要修复
                    ax.add_patch(
                        Polygon(
                            cloud,
                            closed=True,
                            fill=False,
                            edgecolor="#c0392b",
                            linewidth=pt(1.1),
                            linestyle=(0, (3, 2)),
                            zorder=2,
                        )
                    )
            elif obj.kind == 12 and obj.bits & 4 and obj.shape & 31 in (4, 5):
                radius = max(w, h, 10)
                arc = _loop_arc_points(x, y, radius, obj.shape & 31 == 4)
                xs, ys = zip(*arc, strict=False)
                ax.plot(
                    xs, ys, color="#222222", linewidth=pt(1.1), solid_capstyle="round", zorder=4
                )
                head = _arrowhead(arc[-1], arc[-2], 4.5 * radius / 12.0, 3.2 * radius / 12.0)
                ax.add_patch(
                    Polygon(head, closed=True, facecolor="#222222", edgecolor="none", zorder=5)
                )
            if obj.obj_id in object_rows:
                text(x, y, "\n".join(object_rows[obj.obj_id]), obj.font)
            if show_ids:
                text(x + w + 4, y - h, str(obj.obj_id), 9.0, color="#777777", ha="left")
        fig.savefig(output, dpi=dpi, facecolor="white")
        plt.close(fig)
    return {
        "preview": str(output),
        "width_px": pixel_size[0],
        "height_px": pixel_size[1],
        "dpi": dpi,
        "content_bounds": [xmin, ymin, xmax, ymax],
        "resolved_font_families": fonts["font.family"],
        "glyph_coverage": font_info,
    }


def render_overview_png(views, lines, output, size=None, dpi=150):
    """全部视图一览：每个视图按内容包围盒裁紧，统一比例尺与边距纵向排列并标出视图名。

    每个视图先按自身几何渲染，再裁到非背景像素包围盒（不裁内容），所有视图共用同一
    px/单位 比例尺（字号与线宽跨视图一致）和同一外边距；指定 --size 时严格按像素尺寸，
    比例尺取能同时放下最宽视图与全部视图高度的最大值，余下空间均分到边距与视图间距。
    """
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.image as mpimg
        import matplotlib.pyplot as plt
        import numpy as np
    except ImportError as exc:  # pragma: no cover - 依赖可选
        raise RuntimeError(
            "导出 PNG 预览需要可选依赖 matplotlib（requirements/plots.txt）"
        ) from exc
    import tempfile

    from result_plotting import SIZE_MIN_SIDE, parse_size

    pixel_size = parse_size(size)
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not 72 <= dpi <= 1200:
        raise ValueError("DPI 必须为 72 到 1200 的整数")
    names = [view.name for view in views]
    panels = []
    with tempfile.TemporaryDirectory() as folder:
        for index, view in enumerate(views):
            target = Path(folder) / f"view_{index}.png"
            info = render_view_png(view, lines, target, size=None, dpi=150)
            image = mpimg.imread(io.BytesIO(target.read_bytes()), format="png")
            ink = (image[..., :3] < 0.97).any(axis=2)
            rows, cols = np.flatnonzero(ink.any(axis=1)), np.flatnonzero(ink.any(axis=0))
            crop = image[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1] if rows.size else image
            # 单视图面板按内容包围盒加两侧 24 单位留白渲染；按此换算面板的 px/单位 比例
            xmin, ymin, xmax, ymax = info["content_bounds"]
            data_w, data_h = max(120.0, xmax - xmin + 48.0), max(80.0, ymax - ymin + 48.0)
            px_per_unit = min(info["width_px"] / data_w, info["height_px"] / data_h)
            panels.append(
                (view.name, crop, crop.shape[1] / px_per_unit, crop.shape[0] / px_per_unit)
            )
    margin = 30.0
    gap = 26.0
    label_units = 19.0
    widest = max(panel[2] for panel in panels)
    total_h = sum(panel[3] for panel in panels)
    count = len(panels)
    if pixel_size is None:
        width_px = max(SIZE_MIN_SIDE, round(widest * 2 + 2 * margin))
        height_px = max(
            SIZE_MIN_SIDE,
            round((total_h + label_units * count) * 2 + gap * (count - 1) + 2 * margin),
        )
    else:
        width_px, height_px = pixel_size
    content_w = width_px - 2 * margin
    content_h = height_px - 2 * margin - gap * (count - 1)
    scale = min(content_w / widest, content_h / (total_h + label_units * count))
    label_px = label_units * scale
    used_h = (total_h + label_units * count) * scale + gap * (count - 1)
    slot_extra = max(0.0, (height_px - 2 * margin - used_h) / (count + 1))
    fonts, font_info = font_support.resolve_plot_fonts("".join(names) + "0123456789/", None)
    if font_info["missing_chars"]:
        font_info["warning"] = font_support.warn_missing_glyphs(
            font_info["missing_chars"], "草图 PNG 总览导出"
        )
    with plt.rc_context(fonts):
        fig = plt.figure(figsize=((width_px + 0.01) / dpi, (height_px + 0.01) / dpi), dpi=dpi)
        fig.patch.set_facecolor("white")
        ax = fig.add_axes((0, 0, 1, 1))
        ax.set_xlim(0, width_px)
        ax.set_ylim(height_px, 0)
        ax.axis("off")
        px_to_pt = 72.0 / dpi
        cursor = margin + slot_extra
        for name, crop, width_units, height_units in panels:
            block_w, block_h = width_units * scale, height_units * scale
            x0 = (width_px - block_w) / 2
            ax.text(
                x0,
                cursor + label_px * 0.62,
                name,
                fontsize=max(6.0, 13.0 * scale * px_to_pt),
                color="#161616",
                ha="left",
                va="center",
            )
            cursor += label_px
            ax.imshow(crop, extent=(x0, x0 + block_w, cursor + block_h, cursor), zorder=2)
            cursor += block_h + gap + slot_extra
        fig.savefig(output, dpi=dpi, facecolor="white")
        plt.close(fig)
    return {
        "preview": str(output),
        "width_px": width_px,
        "height_px": height_px,
        "dpi": dpi,
        "views": names,
        "resolved_font_families": fonts["font.family"],
        "glyph_coverage": font_info,
    }


def render_preview(
    path: Path,
    output: Path,
    compare_with: Path | None = None,
    show_ids=False,
    size=None,
    dpi=150,
    view_name=None,
):
    from vensim_autolayout import load_mdl

    separate_output(output, [path, *([compare_with] if compare_with else [])])
    models = [compare_with, path] if compare_with else [path]
    documents = [load_mdl(model) for model in models]
    if output.suffix.lower() == ".png":
        if compare_with:
            raise ValueError("前后比较请输出 .html；PNG 只导出单个模型")
        lines, views = documents[0]
        if view_name == "all":
            return render_overview_png(views, lines, output, size=size, dpi=dpi)
        if len(views) != 1 and not view_name:
            raise ValueError(
                "多视图导出 PNG 请用 --view 指定视图名，或用 --view all 导出全部视图一览"
            )
        if view_name:
            matches = [v for v in views if v.name == view_name]
            if not matches:
                raise ValueError(
                    f"模型中没有视图: {view_name}（可用: {', '.join(v.name for v in views)}）"
                )
            view = matches[0]
        else:
            view = views[0]
        return render_view_png(view, lines, output, size=size, dpi=dpi, show_ids=show_ids)
    if output.suffix.lower() == ".svg":
        if compare_with or len(documents[0][1]) != 1:
            raise ValueError("多视图或前后比较请输出 .html；单视图可输出 .svg")
        result = view_svg(documents[0][1][0], documents[0][0], show_ids)
    elif output.suffix.lower() == ".html":
        sections = []
        for column, (model, (lines, views)) in enumerate(zip(models, documents, strict=False)):
            title = ("Before" if column == 0 else "After") if compare_with else model.stem
            sections.append(f"<section><h1>{escape(title)}</h1>")
            for view in views:
                metrics = measure_view(view)
                sections.append(
                    f"<h2>{escape(view.name)}</h2><p>Node overlaps: {len(metrics['node_overlaps'])} · "
                    f"Line–label collisions: {len(metrics['arrow_node_collisions'])} · "
                    f"Crossings: {len(metrics['arrow_crossings']) + len(metrics['flow_crossings'])} · "
                    f"Short arrows: {len(metrics['short_arrows'])} · "
                    f"&lt;Time&gt; conflicts: {len(metrics['time_label_conflicts'])} · "
                    f"Non-native clouds: {len(metrics['invisible_clouds'])}</p>"
                )
                svg = (
                    view_svg(view, lines, show_ids)
                    .replace('id="head"', f'id="head-{column}-{view.index}"')
                    .replace("url(#head)", f"url(#head-{column}-{view.index})")
                )
                sections.append(svg)
            sections.append("</section>")
        result = (
            '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Vensim sketch review</title><style>body{margin:24px;color:#222;background:white;font:14px "Source Han Sans SC","Noto Sans CJK SC","PingFang SC","Microsoft YaHei","SimHei",Arial,sans-serif}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:32px}h1{font-size:20px}h2{font-size:15px;margin-top:28px}p{font-size:12px;color:#666}svg{width:100%;border-top:1px solid #ddd}footer{margin-top:24px;font-size:12px;color:#555}</style><main>'
            + "".join(sections)
            + "</main><footer>Geometry preview only. Check fonts and shapes in Vensim.</footer></html>"
        )
    else:
        raise ValueError("预览输出必须是 .html、.svg 或 .png")
    texts = []
    for lines, views in documents:
        texts.extend(font_support.sketch_texts(lines, views))
    _families, _missing, glyph_info = font_support.resolve_font_families("".join(texts))
    glyph_info = {
        **glyph_info,
        "checked_chars": len({char for char in "".join(texts) if not char.isspace()}),
    }
    if glyph_info["missing_chars"]:
        glyph_info["warning"] = font_support.warn_missing_glyphs(
            glyph_info["missing_chars"], "草图预览导出"
        )
    atomic_write(output, result.encode("utf-8"))
    return {"preview": str(output), "glyph_coverage": glyph_info}
