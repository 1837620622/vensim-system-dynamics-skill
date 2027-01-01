import json
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "skills/vensim-skill/scripts"
sys.path.insert(0, str(TOOLS))

from mdl_document import MdlDocument  # noqa: E402
from sketch_geometry import circle_path, measure_view, path_hits_box  # noqa: E402
from vensim_autolayout import (  # noqa: E402
    command_layout,
    load_mdl,
    parse_stock_names,
    parse_views,
    update_arrow_line,
)


def sketch(nodes, arrows):
    return "\n".join(
        [
            r"\\\---/// Sketch information",
            "V300",
            "*View",
            "$192-192-192,0,Arial|12||0-0-0|0-0-0|0-0-150|-1--1--1|-1--1--1|96,96,100,0",
            *nodes,
            *arrows,
            "",
        ]
    )


def node(oid, name, x, y, bits=3):
    return f"10,{oid},{name},{x},{y},35,14,0,{bits},0,0,0,0,0,0"


def arrow(oid, source, target, control="(0,0)", shape=0):
    return f"1,{oid},{source},{target},{shape},0,43,0,0,65,0,-1--1--1,,1|{control}|"


def test_circle_uses_arc_instead_of_control_polygon():
    path = circle_path((0, 0), (50, 50), (100, 0))
    assert path[0] == (0, 0) and path[-1] == (100, 0)
    assert path_hits_box(path, (23, 41, 27, 45))
    assert not path_hits_box([(0, 0), (50, 50), (100, 0)], (23, 41, 27, 45))


def test_straight_arrow_ignores_dummy_handle():
    text = sketch(
        [node(1, "A", 100, 100), node(2, "B", 400, 100), node(3, "C", 250, 100)], [arrow(4, 1, 2)]
    )
    report = measure_view(parse_views(text.splitlines(keepends=True))[0])
    assert report["arrow_node_collisions"] == [{"arrow": 4, "object": 3}]


def test_native_name_aliases_cannot_hide_duplicate_defined_or_stock_identity():
    text = sketch([node(1, "Total Stock", 100, 100), node(2, "TOTAL_STOCK", 400, 100)], [])
    view = parse_views(text.splitlines(keepends=True), {"total_stock"})[0]
    assert all(obj.stock_like for obj in view.objects.values())
    assert measure_view(view)["duplicate_defined"] == [{"variable": "Total Stock", "ids": [1, 2]}]


def test_router_avoids_label_and_preserves_semantics(tmp_path):
    text = sketch(
        [node(1, "A", 100, 100), node(2, "B", 400, 100), node(3, "C", 250, 100)], [arrow(4, 1, 2)]
    )
    source, target = tmp_path / "source.mdl", tmp_path / "target.mdl"
    source.write_text(text)
    command_layout(source, target, mode="preserve")
    before, after = load_mdl(source)[1][0], load_mdl(target)[1][0]
    assert measure_view(after)["arrow_node_collisions"] == []
    assert after.arrows[0].fields[6] == "43"
    assert after.arrows[0].fields[9] == "65"
    assert before.objects == after.objects
    assert source.read_text() == text


def test_opposite_directions_do_not_share_same_arc(tmp_path):
    source, target = tmp_path / "source.mdl", tmp_path / "target.mdl"
    source.write_text(
        sketch([node(1, "A", 100, 100), node(2, "B", 400, 100)], [arrow(3, 1, 2), arrow(4, 2, 1)])
    )
    command_layout(source, target, mode="preserve")
    arrows = load_mdl(target)[1][0].arrows
    assert arrows[0].points != arrows[1].points
    assert not measure_view(load_mdl(target)[1][0])["arrow_crossings"]


@pytest.mark.parametrize(
    "encoding,bom,newline",
    [("utf-8", b"", "\n"), ("utf-8", b"\xef\xbb\xbf", "\r\n"), ("gb18030", b"", "\r\n")],
)
def test_layout_preserves_equation_bytes_and_encoding(tmp_path, encoding, bom, newline):
    text = "库存 = INTEG(\n  流量, 10)\n~ 件\n~ 注释\n|\n" + sketch(
        [node(1, "库存", 100, 100), node(2, "流量", 400, 100)], [arrow(3, 1, 2)]
    )
    raw = bom + text.replace("\n", newline).encode(encoding)
    source, target = tmp_path / "source.mdl", tmp_path / "target.mdl"
    source.write_bytes(raw)
    command_layout(source, target, mode="preserve")
    assert MdlDocument.read(target).equation_bytes == MdlDocument.read(source).equation_bytes
    assert MdlDocument.read(target).encoding == encoding
    assert b"\xef\xbf\xbd" not in target.read_bytes()


def test_continuation_inside_utf8_character_round_trips(tmp_path):
    raw = "库存 = INTEG(0, 10)\n~ 件\n|\n".encode()
    raw = raw[:1] + b"\\\r\n\t" + raw[1:]
    raw += sketch([node(1, "库存", 100, 100)], []).encode()
    source, target = tmp_path / "source.mdl", tmp_path / "target.mdl"
    source.write_bytes(raw)
    command_layout(source, target, mode="preserve")
    assert target.read_bytes() == raw
    assert parse_stock_names(MdlDocument.read(source).semantic_text) == {"库存"}


def test_font_pipes_and_tooltip_suffix_survive():
    line = "1,3,1,2,1,2,45,2,63,65,0,0-0-0,Arial|12|B|0-0-0,1|(200,50)|tooltip\r\n"
    result = update_arrow_line(line, (220, 80))
    assert "1,2,45,2,63,65" in result
    assert "Arial|12|B|0-0-0,1|(220,80)|tooltip\r\n" in result


def test_duplicate_ids_fail_and_numeric_comment_is_not_parsed():
    with pytest.raises(ValueError, match="重复"):
        parse_views(sketch([node(1, "A", 100, 100), node(1, "B", 200, 100)], []).splitlines(True))
    text = sketch(["12,1,0,100,100,10,10,0,4,0,0,0", node(1, "comment text", 0, 0)], [])
    assert len(parse_views(text.splitlines(True))[0].objects) == 1


@pytest.mark.parametrize("mode", ["refine", "natural"])
def test_unsupported_arrows_and_endpoints_are_unchanged(tmp_path, mode):
    source, target = tmp_path / "source.mdl", tmp_path / "target.mdl"
    raw = sketch([node(1, "A", 100, 100), node(2, "B", 400, 100)], [arrow(3, 1, 2, shape=4)])
    source.write_text(raw)
    command_layout(source, target, mode=mode, style="preserve")
    # 无法改写为单控制点圆弧的箭头：记录与两端坐标都保持原样。
    assert source.read_bytes() == target.read_bytes()
    report = json.loads(target.with_suffix(".mdl.layout_report.json").read_text())
    assert report["equations_preserved"] and report["topology_preserved"]


def test_overlapping_shadow_instances_are_separated_without_merging(tmp_path):
    source, target = tmp_path / "shadow.mdl", tmp_path / "fixed.mdl"
    source.write_text(
        sketch(
            [
                node(1, "Same", 120, 100, bits=2),
                node(2, "Same", 120, 100, bits=2),
                node(3, "Same", 120, 100),
                node(4, "Target A", 400, 60),
                node(5, "Target B", 400, 260),
            ],
            [arrow(6, 1, 4), arrow(7, 2, 5)],
        )
    )
    before = load_mdl(source)[1][0]
    assert measure_view(before)["shadow_overlaps"]
    command_layout(source, target, mode="refine")
    after = load_mdl(target)[1][0]
    assert not measure_view(after)["shadow_overlaps"]
    assert [(obj.obj_id, obj.name, obj.bits) for obj in before.objects.values()] == [
        (obj.obj_id, obj.name, obj.bits) for obj in after.objects.values()
    ]
    assert [(a.from_id, a.to_id) for a in before.arrows] == [
        (a.from_id, a.to_id) for a in after.arrows
    ]


def test_shadow_of_stock_can_move_but_stock_stays_locked(tmp_path):
    source, target = tmp_path / "shadow.mdl", tmp_path / "fixed.mdl"
    source.write_text(
        "Stock=INTEG(0,1)~Unit~|\n"
        + sketch([node(1, "Stock", 150, 150), node(2, "Stock", 150, 150, bits=2)], [])
    )
    command_layout(source, target, mode="refine")
    objects = load_mdl(target)[1][0].objects
    assert (objects[1].x, objects[1].y) == (150, 150)
    assert (objects[2].x, objects[2].y) != (150, 150)
    assert objects[2].is_shadow


def test_orphan_shadow_uses_native_hide_depth_without_changing_topology(tmp_path):
    source, target = tmp_path / "shadow.mdl", tmp_path / "hidden.mdl"
    source.write_text(
        "A=1~Unit~|\n" + sketch([node(1, "A", 150, 150), node(2, "A", 300, 150, bits=2)], [])
    )
    # 默认已改为 preserve（影子变量一律显示）；这里显式用 orphan 策略验证隐藏深度语义
    config = tmp_path / "layout.json"
    config.write_text('{"layout_mode":"preserve","shadow_visibility":"orphan"}')
    command_layout(source, target, config)
    before = load_mdl(source)[1][0]
    after = load_mdl(target)[1][0]
    assert before.objects[2].is_shadow and after.objects[2].is_shadow
    assert before.objects[2].raw_fields[9] == "0"
    assert int(after.objects[2].raw_fields[9]) >= 1
    metrics = measure_view(after)
    assert metrics["shadow_objects"] == [{"id": 2, "variable": "A", "hidden": True}]
    assert metrics["hidden_shadow_objects"] == [{"id": 2, "variable": "A"}]
    assert [(a.from_id, a.to_id, a.fields[6], a.fields[9]) for a in before.arrows] == [
        (a.from_id, a.to_id, a.fields[6], a.fields[9]) for a in after.arrows
    ]


def test_hiding_connected_shadows_requires_explicit_all_and_hides_incident_arrows(tmp_path):
    source, target = tmp_path / "shadow.mdl", tmp_path / "hidden.mdl"
    source.write_text(
        "A=1~Unit~|\nB=A~Unit~|\n"
        + sketch(
            [node(1, "A", 150, 150), node(2, "A", 150, 150, bits=2), node(3, "B", 450, 150)],
            [arrow(4, 2, 3)],
        )
    )
    config = tmp_path / "layout.json"
    config.write_text('{"layout_mode":"preserve","shadow_visibility":"all"}')
    command_layout(source, target, config)
    after = load_mdl(target)[1][0]
    assert int(after.objects[2].raw_fields[9]) >= 1
    assert int(after.arrows[0].fields[5]) >= 1
    assert [(a.from_id, a.to_id) for a in after.arrows] == [(2, 3)]


def test_style_defaults_and_pure_blue():
    from vensim_autolayout import split_arrow_record

    line = arrow(3, 1, 2)
    assert split_arrow_record(update_arrow_line(line, (100, 30)))[0][11] == "-1--1--1"
    black = split_arrow_record(update_arrow_line(line, (100, 30), {"style": "monochrome"}))[0]
    blue = split_arrow_record(update_arrow_line(line, (100, 30), {"style": "native-blue"}))[0]
    assert black[11] == "0-0-0" and blue[11] == "0-0-255"
    assert int(black[8]) & 1 and int(blue[8]) & 1


def test_explicit_style_cannot_be_overridden_by_decorative_color():
    from vensim_autolayout import validate_config

    for config in (
        {"style": "monochrome", "information_arrow_color": "0-0-150"},
        {"style": "native-blue", "information_arrow_color": "0-0-0"},
        {"style": "preserve", "information_arrow_color": "0-0-255"},
    ):
        with pytest.raises(ValueError, match="未知"):
            validate_config(config)
    assert validate_config({"style": "native-blue"})


@pytest.mark.parametrize("thickness,physical", [(20, False), (21, True), (22, True)])
def test_native_double_line_thickness_boundary(thickness, physical):
    record = arrow(3, 1, 2).split(",")
    record[7] = str(thickness)
    view = parse_views(
        sketch([node(1, "A", 100, 100), node(2, "B", 400, 100)], [",".join(record)]).splitlines(
            True
        )
    )[0]
    assert view.arrows[0].is_physical_flow is physical


def test_duplicate_defined_is_reported_without_merging():
    from sketch_geometry import quality_pass

    view = parse_views(
        sketch([node(1, "Same", 100, 100), node(2, "Same", 300, 100)], []).splitlines(True)
    )[0]
    metrics = measure_view(view)
    assert metrics["duplicate_defined"] == [{"variable": "Same", "ids": [1, 2]}]
    assert not quality_pass(metrics)
    assert len(view.objects) == 2


def test_color_only_change_preserves_unknown_arrow_geometry(tmp_path):
    source, output = tmp_path / "source.mdl", tmp_path / "styled.mdl"
    source.write_text(
        sketch([node(1, "A", 100, 100), node(2, "B", 400, 100)], [arrow(3, 1, 2, shape=4)])
    )
    before = load_mdl(source)[1][0].arrows[0]
    command_layout(source, output, style="native-blue")
    after = load_mdl(output)[1][0].arrows[0]
    assert after.shape == before.shape
    assert after.points == before.points
    assert after.fields[11] == "0-0-255"


def test_output_cannot_alias_input_by_symlink(tmp_path):
    source, target = tmp_path / "source.mdl", tmp_path / "alias.mdl"
    source.write_text(sketch([node(1, "A", 100, 100)], []))
    try:
        target.symlink_to(source)
    except OSError:
        pytest.skip("此环境不允许创建符号链接")
    with pytest.raises(ValueError):
        command_layout(source, target)


def test_explicit_anchor_is_used_and_unknown_anchor_rejected(tmp_path):
    source, target, config = (
        tmp_path / "source.mdl",
        tmp_path / "target.mdl",
        tmp_path / "layout.json",
    )
    source.write_text(sketch([node(1, "A", 100, 100), node(2, "B", 400, 100)], [arrow(3, 1, 2)]))
    config.write_text(json.dumps({"node_positions": {"A": [150, 200]}}))
    command_layout(source, target, config)
    obj = load_mdl(target)[1][0].objects[1]
    assert (obj.x, obj.y) == (150, 200)
    config.write_text(json.dumps({"node_positions": {"Typo": [150, 200]}}))
    with pytest.raises(ValueError, match="锚点"):
        command_layout(source, target, config)


def test_layout_route_preserves_polarity_and_enables_arrow_color():
    line = "1,9,1,2,0,0,43,2,1,64,0,31-41-55,,,1|(0,0)|\n"
    output = update_arrow_line(line, (80, 40), {"style": "monochrome"})
    fields = output.split("|", 1)[0].rstrip("\n").split(",")
    assert fields[4:9] == ["1", "0", "43", "2", "1"]
    assert fields[11] == "0-0-0"
    assert fields[-1] == "1"
    assert "|(80,40)|" in output


def test_arcs_meeting_at_a_shared_interior_point_count_as_crossing():
    from sketch_geometry import paths_cross

    # 两条弧的控制点相同，必在该点相交；采样点重合时也不能放过
    first = circle_path((240, 100), (214, 154), (160, 180))
    second = circle_path((140, 110), (214, 154), (300, 160))
    assert paths_cross(first, second)
    # 首尾端点相接（两条箭头指向同一变量）不算交叉
    assert not paths_cross([(0, 0), (50, 50)], [(100, 0), (50, 50)])


def test_arc_polyline_roundtrip_and_legacy_detection(tmp_path):
    """默认输出 shape=3 圆弧采样折线（Vensim 11 默认渲染器不炸线），解析归一化回圆弧。"""
    from vensim_autolayout import update_arrow_line

    source, output = tmp_path / "source.mdl", tmp_path / "out.mdl"
    line = (
        "10,1,A,100,100,35,14,0,3,0,0,0,0,0,0\n"
        "10,2,B,400,100,35,14,0,3,0,0,0,0,0,0\n"
        "1,3,1,2,1,0,43,0,1,64,0,0-0-0,,1|(250,50)|\n"
    )
    source.write_text(sketch([], []).replace("V300\n*View\n", "V300\n*View\n") + line)
    # 先确认旧式单点圆弧会被 audit 的 legacy_arc_arrows 标出
    legacy = load_mdl(source)[1][0]
    assert legacy.arrows[0].source_shape == 1
    assert measure_view(legacy)["legacy_arc_arrows"] == [3]
    # 用默认 polyline 编码改写：shape=3、4~16 个中间点，全部落在两端文字框之外
    view = legacy
    rewritten = update_arrow_line(
        line.splitlines(True)[2],
        (250, 50),
        {"style": "monochrome"},
        view.objects[1],
        view.objects[2],
    )
    fields, tail = __import__("vensim_autolayout").split_arrow_record(rewritten.strip())
    assert fields[4] == "3"
    assert 4 <= int(fields[-1]) <= 16
    pts = __import__("vensim_autolayout").parse_points(tail)
    assert len(pts) == int(fields[-1])
    from sketch_geometry import box, inside

    assert all(not inside(point, box(view.objects[1])) for point in pts)
    assert all(not inside(point, box(view.objects[2])) for point in pts)
    # 写成文件再读回：自动归一化成单控制点圆弧，不再触发 Vensim 11 风险提示
    text = sketch([node(1, "A", 100, 100), node(2, "B", 400, 100)], [rewritten.strip()])
    output.write_text(text)
    parsed = load_mdl(output)[1][0]
    assert parsed.arrows[0].shape == 1 and len(parsed.arrows[0].points) == 1
    assert parsed.arrows[0].source_shape == 3
    assert measure_view(parsed)["legacy_arc_arrows"] == []
    # 显式 --arrow-encoding arc 保留旧式单点圆弧写法
    arc_line = update_arrow_line(
        line.splitlines(True)[2],
        (250, 50),
        {"style": "monochrome", "arrow_encoding": "arc"},
        view.objects[1],
        view.objects[2],
    )
    assert __import__("vensim_autolayout").split_arrow_record(arc_line.strip())[0][4] == "1"


def test_layout_default_polyline_and_arrow_encoding_config(tmp_path):
    from vensim_autolayout import validate_config

    source = tmp_path / "source.mdl"
    source.write_text(
        sketch([node(1, "A", 100, 100), node(2, "B", 400, 100)], [arrow(3, 1, 2, shape=1)])
    )
    target = tmp_path / "poly.mdl"
    command_layout(source, target, mode="preserve")
    raw = target.read_text().splitlines()
    record = next(line.split(",") for line in raw if line.startswith("1,"))
    assert record[4] == "3"
    assert measure_view(load_mdl(target)[1][0])["legacy_arc_arrows"] == []

    target2 = tmp_path / "arc.mdl"
    config = tmp_path / "layout.json"
    config.write_text(json.dumps({"layout_mode": "preserve", "arrow_encoding": "arc"}))
    command_layout(source, target2, config)
    record2 = next(
        line.split(",") for line in target2.read_text().splitlines() if line.startswith("1,")
    )
    assert record2[4] == "1"
    with pytest.raises(ValueError, match="arrow_encoding"):
        validate_config({"arrow_encoding": "svg"})


# ---------------------------------------------------------------------------
# 直 / 弯箭头的自然路由规则
# ---------------------------------------------------------------------------


def _route(text):
    from arc_routing import route_arcs
    from vensim_autolayout import _is_information_arrow

    view = parse_views(text.splitlines(keepends=True))[0]
    routeable = [a for a in view.arrows if _is_information_arrow(a, view.objects)]
    return view, route_arcs(view, routeable)


def test_free_short_arrow_stays_straight():
    text = sketch(
        [node(1, "A", 100, 100), node(2, "B", 330, 100)],
        ["1,3,1,2,0,0,43,0,0,65,0,-1--1--1,,1|(0,0)|"],
    )
    _view, chosen = _route(text)
    assert chosen[3][1] == 0.0
    control = chosen[3][0]
    assert control == (215, 100)  # 直线中点在两端连线上


def test_obstacle_in_straight_path_is_avoided_by_minimal_curve():
    from arc_routing import arc_ratio

    text = sketch(
        [node(1, "A", 100, 100), node(2, "B", 330, 100), node(3, "挡", 215, 100)],
        ["1,4,1,2,0,0,43,0,0,65,0,-1--1--1,,1|(0,0)|"],
    )
    view, chosen = _route(text)
    control, k = chosen[4]
    assert k != 0.0
    assert 0.04 <= abs(k) <= 0.18
    from sketch_geometry import arrow_path, box, path_hits_box

    path = arrow_path(view, view.arrows[0], control)
    assert not path_hits_box(path, box(view.objects[3]))
    assert abs(arc_ratio(view.objects[1], view.objects[2], control)) <= 0.18


def test_bidirectional_parallel_arrows_bow_to_opposite_sides():
    from sketch_geometry import arrow_path, paths_cross

    text = sketch(
        [node(1, "A", 100, 100), node(2, "B", 330, 100)],
        [
            "1,3,1,2,0,0,43,0,0,65,0,-1--1--1,,1|(0,0)|",
            "1,4,2,1,0,0,45,0,0,65,0,-1--1--1,,1|(0,0)|",
        ],
    )
    view, chosen = _route(text)
    (c1, k1), (c2, k2) = chosen[3], chosen[4]
    assert k1 != 0.0 and k2 != 0.0
    # 两个控制点分别在中线两侧
    assert (c1[1] - 100) * (c2[1] - 100) < 0
    assert not paths_cross(
        arrow_path(view, view.arrows[0], c1), arrow_path(view, view.arrows[1], c2)
    )


def test_long_cross_region_connection_gets_only_a_slight_capped_arc():
    text = sketch(
        [node(1, "A", 100, 100), node(2, "B", 600, 100)],
        ["1,3,1,2,0,0,43,0,0,65,0,-1--1--1,,1|(0,0)|"],
    )
    _view, chosen = _route(text)
    control, k = chosen[3]
    assert 0.0 < abs(k) <= 0.08
    sagitta = abs(control[1] - 100)
    assert sagitta <= 30  # 拱高封顶，不画夸张大弧


def test_straight_arrow_written_as_official_shape0_and_vensim_saves_same(tmp_path):
    from vensim_autolayout import split_arrow_record, update_arrow_line

    text = sketch(
        [node(1, "A", 100, 100), node(2, "B", 300, 100)],
        ["1,3,1,2,1,0,43,0,0,65,0,-1--1--1,,1|(200,60)|"],
    )
    view = parse_views(text.splitlines(keepends=True))[0]
    line = next(ln for ln in text.splitlines(True) if ln.startswith("1,"))
    straight = update_arrow_line(
        line, (200, 100), {"style": "monochrome"}, view.objects[1], view.objects[2]
    )
    fields, tail = split_arrow_record(straight.strip())
    assert fields[4] == "0" and fields[-1] == "1"
    assert tail == "(0,0)|"  # 官方直线箭头记录；Vensim 另存写回同一形式
    # 读回后仍是直线（路径不因占位点 (0,0) 弯折）
    from sketch_geometry import arrow_path

    parsed = parse_views(
        sketch([node(1, "A", 100, 100), node(2, "B", 300, 100)], [straight.strip()]).splitlines(
            keepends=True
        )
    )[0]
    assert parsed.arrows[0].shape == 0
    path = arrow_path(parsed, parsed.arrows[0])
    assert path == [(135.0, 100.0), (265.0, 100.0)]


def test_polarity_conflicts_report_crowded_signs_and_clean_layout_has_none():
    crowded = sketch(
        [node(1, "A", 100, 80), node(2, "B", 100, 120), node(3, "T", 300, 100)],
        [
            "1,5,1,3,0,0,43,0,0,65,0,-1--1--1,,1|(0,0)|",
            "1,6,2,3,0,0,43,0,0,65,0,-1--1--1,,1|(0,0)|",
        ],
    )
    metrics = measure_view(parse_views(crowded.splitlines(keepends=True))[0])
    assert len(metrics["polarity_marks"]) == 2
    kinds = {row["kind"] for row in metrics["polarity_conflicts"]}
    assert "gap" in kinds
    from sketch_geometry import quality_key, quality_pass

    assert not quality_pass(metrics)
    assert quality_key(metrics)[4] == len(metrics["polarity_conflicts"])

    clear = sketch(
        [node(1, "A", 100, 40), node(2, "B", 100, 160), node(3, "T", 300, 100)],
        [
            "1,5,1,3,0,0,43,0,0,65,0,-1--1--1,,1|(0,0)|",
            "1,6,2,3,0,0,43,0,0,65,0,-1--1--1,,1|(0,0)|",
        ],
    )
    assert measure_view(parse_views(clear.splitlines(keepends=True))[0])["polarity_conflicts"] == []


def test_attached_flow_label_box_uses_real_text_width():
    from sketch_geometry import box

    # 官方 health_model 的 Rate C1 to C2：记录半宽 20，单行 14 字符按 font 10 约 77px 宽
    label = "10,13,Rate C1 to C2,400,320,20,13,40,131,0,8,-1,0,0,0,-1--1--1,0-0-0,|10||0-0-0"
    view = parse_views(sketch([label], []).splitlines(keepends=True))[0]
    obj = view.objects[13]
    assert obj.font == 10
    rect = box(obj)
    assert rect[2] - rect[0] >= 70
    # 中文短流量名（2 字 24px）不超过记录半宽 30，框不变
    short = sketch(["10,4,补货,130,100,30,12,40,131,0,0,-1,0,0,0"], [])
    cn = parse_views(short.splitlines(keepends=True))[0].objects[4]
    assert box(cn) == (100.0, 88.0, 160.0, 112.0)
