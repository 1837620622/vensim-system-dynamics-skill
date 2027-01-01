"""信息箭头的自然路由：默认直线，必要时用单控制点圆弧并在写出时转成 shape=3 折线。

工程习惯（Ventana 官方示例与 Sterman 教材）：
- 普通单向因果输入、两端距离近或布局紧密的短连接一律直线；
- 反馈回路（闭环）上的信息线顺着回路方向向圈外微弯，一眼能读出 R/B 环；
- 双向/平行边向两侧对称微弯错开，避免两条线叠在一起；
- 直线会穿过变量框、文字、管道或另一条箭头时，选弯度最小且不交叉的一侧绕开；
- 跨区域的长连线（弦长不小于 LONG_CHORD）只加很轻的平滑弧度，并限制最大拱高，
  避免跨过中间节点时擦碰，也不画夸张的大弧。

每条箭头在候选 k（带符号矢高/弦长）里按上述规则打分；k=0 即直线，写出时用
官方 shape=0 的直线箭头记录（Vensim 11.1.0 默认渲染器与另存均实测干净）。弯曲
的箭头仍写成官方 shape=3 多点折线，兼容 Vensim 11.1.0 默认渲染器（无飞线）。
"""

from __future__ import annotations

import math

from sketch_geometry import (
    LAYOUT_CLEARANCE,
    MIN_POLARITY_GAP,
    MIN_VISIBLE_ARROW,
    POLARITY_LINE_CLEARANCE,
    POLARITY_PIPE_CLEARANCE,
    PREFERRED_ARROW,
    arrow_path,
    bounds,
    box,
    inside,
    path_hits_box,
    path_length,
    path_point_distance,
    paths_cross,
    point_segment_distance,
    polarity_spot,
    shown,
    time_label_box,
    time_label_owners,
    trim_path,
    visible,
)

# ---------------------------------------------------------------------------
# 圆弧参数
# ---------------------------------------------------------------------------

# 弧度 k = 矢高 / 弦长，带符号（正为行进方向左侧）。Vensim 官方示例模型中信息线
# 弧度的中位数约 0.14（四分位 0.08–0.22）；回路和避障取略缓的 0.12 为目标。
ARC_RATIOS = (0.06, 0.12, 0.18)
TARGET_RATIO = 0.12
MAX_ARC_RATIO = 0.18
PARALLEL_RATIOS = (0.06, 0.10, 0.14)
PARALLEL_TARGET = 0.10
LONG_CHORD = 260.0  # 超过此弦长视为跨区域长连线，允许轻微平滑弯曲
LONG_TARGET = 0.05
LONG_MAX_SAGITTA = 26.0  # 长连线拱高上限（像素）
SPREAD_ANGLE = math.radians(28)

# 代价权重：硬约束（穿字/穿管/交叉）远大于造型偏好。
HARD = 1e4
LOOP_STRAIGHT = 700.0  # 回路箭头不弯（直线）的代价
PARALLEL_STRAIGHT = 700.0
WRONG_SIDE = 1800.0  # 回路/平行边弯向内侧的代价
LONG_STRAIGHT = 260.0
FREE_CURVE = 700.0  # 无理由弯曲普通直线的代价
MAG_WEIGHT = 3000.0  # 偏离目标弧度的代价（每单位 k）
POLARITY_BAD = 3000.0
POLARITY_GAP_PENALTY = 2500.0
POLARITY_LINE_PENALTY = 1500.0
SHAPE_POLARITY = 6
CLEAR_CAP = 40.0


def target_ratio(chord: float) -> float:
    """圆弧目标弧度；长连线的拱高另按 LONG_MAX_SAGITTA 封顶。"""
    if chord >= LONG_CHORD:
        return min(LONG_TARGET, LONG_MAX_SAGITTA / max(chord, 1.0))
    return TARGET_RATIO


def control_point(source, target, ratio: float) -> tuple[int, int]:
    """控制点取整到像素，评价与回写使用同一个整数点。"""
    dx, dy = target.x - source.x, target.y - source.y
    return (
        int(round((source.x + target.x) / 2 + ratio * dy)),
        int(round((source.y + target.y) / 2 - ratio * dx)),
    )


def arc_ratio(source, target, control) -> float:
    """由已有控制点反求带符号的 k（矢高/弦长），用于报告与回归测试。"""
    dx, dy = target.x - source.x, target.y - source.y
    chord2 = dx * dx + dy * dy
    if chord2 < 1e-9:
        return 0.0
    mx, my = (source.x + target.x) / 2, (source.y + target.y) / 2
    # 控制点相对中点的位移投影到左法向量 (dy, −dx) 上。
    return ((control[0] - mx) * dy - (control[1] - my) * dx) / chord2


def _tangent(path, at_start: bool):
    if len(path) < 2:
        return None
    a, b = (path[0], path[1]) if at_start else (path[-1], path[-2])
    return math.atan2(b[1] - a[1], b[0] - a[0])


def _angle_gap(a, b):
    return abs((a - b + math.pi) % math.tau - math.pi)


def _samples(path, count=12):
    """沿折线等弧长取 count 个内部采样点（不含两端），供距离判断。"""
    if len(path) < 2:
        return []
    cumulative = [0.0]
    for a, b in zip(path, path[1:], strict=False):
        cumulative.append(cumulative[-1] + math.dist(a, b))
    total = cumulative[-1]
    if total < 1e-9:
        return []
    out = []
    cursor = 0
    for index in range(1, count + 1):
        goal = total * index / (count + 1)
        while cursor + 1 < len(cumulative) - 1 and cumulative[cursor + 1] < goal:
            cursor += 1
        a, b = path[cursor], path[cursor + 1]
        span = cumulative[cursor + 1] - cumulative[cursor] or 1.0
        t = (goal - cumulative[cursor]) / span
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


# ---------------------------------------------------------------------------
# 回路与平行边识别
# ---------------------------------------------------------------------------


def _loop_context(view):
    """当前视图的反馈回路（合并影子与流量名后的简单回路）及合并表。"""
    import dataclasses

    import natural_layout

    visible_objects = {oid: obj for oid, obj in view.objects.items() if visible(obj)}
    visible_arrows = [a for a in view.arrows if shown(view, a)]
    sub = dataclasses.replace(view, objects=visible_objects, arrows=visible_arrows)
    flows = natural_layout.extract_flows(sub)
    cycles, merge = natural_layout._feedback_cycles(sub, visible_objects, flows)
    return cycles, merge, visible_objects, sub


def _cycle_interior(cycle, coords, physical):
    """回路内部参考点：三个以上节点取中心平均；两节点回路取连接管道的路。

    两节点回路（存量与自己的流量）没有多边形，箭头通常指向阀门旁附着的
    流量名（偏离管道），而管道本身位于两个节点中心之间；取两节点中点
    （管道线段的中点）作为圈内参考点即可判断箭头该往哪一侧外凸。
    """
    points = [coords[node] for node in cycle if node in coords]
    if not points:
        return None
    if len(points) <= 2:
        # 优先用两节点间物理管道的中点；找不到时退回节点中心平均。
        if len(cycle) == 2:
            a, b = cycle
            best = None
            for arrow, path in physical:
                ends = {arrow.from_id, arrow.to_id}
                if ends == {a, b} and len(path) >= 2:
                    best = path[len(path) // 2]
                    break
            if best is not None:
                return best
        return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))
    return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))


def _classify(routeable, view, physical):
    """为每条可重布线箭头确定类别、期望符号与目标弧度。"""
    intents = {}
    # --- 平行 / 双向边 ---
    groups = {}
    for arrow in routeable:
        key = tuple(sorted((arrow.from_id, arrow.to_id)))
        groups.setdefault(key, []).append(arrow)
    parallel_sign = {}
    for members in groups.values():
        if len(members) < 2:
            continue
        first = members[0]
        d0 = (
            view.objects[first.to_id].x - view.objects[first.from_id].x,
            view.objects[first.to_id].y - view.objects[first.from_id].y,
        )
        for index, arrow in enumerate(sorted(members, key=lambda a: a.obj_id)):
            d = (
                view.objects[arrow.to_id].x - view.objects[arrow.from_id].x,
                view.objects[arrow.to_id].y - view.objects[arrow.from_id].y,
            )
            same = (d[0] * d0[0] + d[1] * d0[1]) >= 0
            # 物理侧依次交替：第 0 条左侧、第 1 条右侧……方向相反的箭头法向量反向，
            # 所以同一符号恰好让它偏到物理相反的一侧。
            side = 1 if index % 2 == 0 else -1
            parallel_sign[arrow.obj_id] = side if same else -side

    # --- 反馈回路 ---
    cycles, merge, objects, sub = _loop_context(view)
    coords = {oid: (obj.x, obj.y) for oid, obj in objects.items()}
    merged_edge_cycles = {}
    for cycle in cycles:
        for index, node in enumerate(cycle):
            nxt = cycle[(index + 1) % len(cycle)]
            merged_edge_cycles.setdefault((node, nxt), []).append(cycle)

    for arrow in routeable:
        source = view.objects[arrow.from_id]
        target = view.objects[arrow.to_id]
        chord = math.dist((source.x, source.y), (target.x, target.y))
        if arrow.obj_id in parallel_sign:
            intents[arrow.obj_id] = {
                "kind": "parallel",
                "sign": parallel_sign[arrow.obj_id],
                "target": PARALLEL_TARGET,
                "ratios": PARALLEL_RATIOS,
            }
            continue
        a = merge.get(arrow.from_id, arrow.from_id)
        b = merge.get(arrow.to_id, arrow.to_id)
        found = merged_edge_cycles.get((a, b), [])
        if found:
            # 优先面积最小（节点最少）的回路决定外凸方向。
            dx, dy = target.x - source.x, target.y - source.y
            mx, my = (source.x + target.x) / 2, (source.y + target.y) / 2
            weight = 0.0
            for cycle in sorted(found, key=len):
                interior = _cycle_interior(cycle, coords, physical)
                if interior is None:
                    continue
                # 左法向 (dy, −dx)：控制点 k>0 时沿此方向移动。
                dot = (mx - interior[0]) * dy - (my - interior[1]) * dx
                if abs(dot) < 1e-6:
                    continue
                weight += (1.0 if dot > 0 else -1.0) / len(cycle)
            sign = 1 if weight > 0 else (-1 if weight < 0 else 0)
            intents[arrow.obj_id] = {
                "kind": "loop",
                "sign": sign,
                "target": TARGET_RATIO,
                "ratios": ARC_RATIOS,
            }
            continue
        if chord >= LONG_CHORD:
            goal = target_ratio(chord)
            intents[arrow.obj_id] = {
                "kind": "long",
                "sign": 0,
                "target": goal,
                "ratios": (0.7 * goal, goal, 1.45 * goal),
            }
            continue
        intents[arrow.obj_id] = {
            "kind": "free",
            "sign": 0,
            "target": 0.0,
            "ratios": ARC_RATIOS,
        }
    return intents


def _shape_cost(intent, k: float) -> float:
    kind = intent["kind"]
    if kind in {"loop", "parallel"}:
        if k == 0.0:
            return LOOP_STRAIGHT if kind == "loop" else PARALLEL_STRAIGHT
        if intent["sign"] and k * intent["sign"] < 0:
            return WRONG_SIDE + MAG_WEIGHT * 0.5 * abs(k)
        return MAG_WEIGHT * abs(abs(k) - intent["target"])
    if kind == "long":
        if k == 0.0:
            return LONG_STRAIGHT
        return MAG_WEIGHT * 0.5 * abs(abs(k) - intent["target"])
    # free：直线优先，弯曲只是避障手段，弯度越小越好。
    if k == 0.0:
        return 0.0
    return FREE_CURVE + 2500.0 * abs(k)


# ---------------------------------------------------------------------------
# 逐条选择
# ---------------------------------------------------------------------------


def route_arcs(view, routeable, clearance: float = LAYOUT_CLEARANCE, passes: int = 5, ratios=None):
    """为 routeable 中的信息箭头选择控制点，返回 {arrow_id: (control, k)}。"""
    routeable = [a for a in routeable if shown(view, a)]
    if not routeable:
        return {}
    route_ids = {a.obj_id for a in routeable}
    objects = [obj for obj in view.objects.values() if visible(obj)]
    padded = {obj.obj_id: box(obj, clearance) for obj in objects}
    plain = {obj.obj_id: box(obj) for obj in objects}
    text_boxes = [box(obj, 2) for obj in objects]
    time_boxes = [time_label_box(owner) for owner in time_label_owners(view)]
    # 不参与重布线的信息线是固定障碍，路径与外接矩形只算一次
    fixed = [
        (path, bounds(path))
        for path in (
            arrow_path(view, a)
            for a in view.arrows
            if shown(view, a) and (a.is_physical_flow or a.obj_id not in route_ids)
        )
        if path
    ]
    physical = [
        (a, arrow_path(view, a)) for a in view.arrows if shown(view, a) and a.is_physical_flow
    ]
    physical = [(a, path) for a, path in physical if len(path) >= 2]
    pipe_segments = [(p, q) for _a, path in physical for p, q in zip(path, path[1:], strict=False)]
    has_polarity = any(len(a.fields) > 6 and 32 <= int(a.fields[6] or 0) <= 126 for a in routeable)
    intents = _classify(routeable, view, physical)

    table = {}
    for arrow in routeable:
        source, target = view.objects[arrow.from_id], view.objects[arrow.to_id]
        intent = intents[arrow.obj_id]
        kind = intent["kind"]
        if ratios is not None:
            magnitudes = tuple(ratios)
        else:
            magnitudes = intent["ratios"]
        ks = [0.0]
        if kind == "loop":
            signs = (intent["sign"],) if intent["sign"] else (1, -1)
            ks += [sign * value for value in magnitudes for sign in signs]
            if intent["sign"]:
                ks += [-intent["sign"] * value for value in (0.06, 0.12)]
        elif kind == "parallel":
            signs = (intent["sign"],) if intent["sign"] else (1, -1)
            ks += [sign * value for value in magnitudes for sign in signs]
            if intent["sign"]:
                ks += [-intent["sign"] * 0.06]
        elif kind == "long":
            ks += [sign * value for value in magnitudes for sign in (1, -1)]
        else:
            ks += [sign * value for value in magnitudes for sign in (1, -1)]
        # 去重并保持确定顺序（k=0 在首位）
        seen_k = []
        for k in ks:
            rounded = round(k, 6)
            if rounded not in seen_k:
                seen_k.append(rounded)

        rows = []
        src_box, dst_box = box(source, 3), box(target, 3)
        pol_char = (
            chr(int(arrow.fields[6]))
            if len(arrow.fields) > 6 and 32 <= int(arrow.fields[6] or 0) <= 126
            else None
        )
        for k in seen_k:
            control = control_point(source, target, k)
            if k == 0.0:
                path = trim_path([(source.x, source.y), (target.x, target.y)], source, target)
            else:
                path = arrow_path(view, arrow, control)
            extent = bounds(path)
            ends = (arrow.from_id, arrow.to_id)
            bad = 0
            short_pen = 0.0
            if len(path) < 2:
                bad += 1
            else:
                length = path_length(path)
                if length < MIN_VISIBLE_ARROW:
                    bad += 1
                # 比期望长度略短只轻微扣分：短连接宁可保持直线，不为了拉长而硬弯。
                short_pen = 15.0 * max(0.0, PREFERRED_ARROW - length)
                if k and (inside(control, src_box) or inside(control, dst_box)):
                    bad += 1
                bad += sum(
                    path_hits_box(path, rect, extent)
                    for oid, rect in padded.items()
                    if oid not in ends
                )
                bad += sum(path_hits_box(path, rect, extent) for rect in time_boxes)
                bad += sum(paths_cross(path, other, extent, ob) for other, ob in fixed)
            # 远离文字：路径中段到非端点文字框的最小距离，封顶 40px
            clear = CLEAR_CAP
            near = [
                rect
                for oid, rect in plain.items()
                if oid not in ends
                and rect[0] - CLEAR_CAP < extent[2]
                and rect[2] + CLEAR_CAP > extent[0]
                and rect[1] - CLEAR_CAP < extent[3]
                and rect[3] + CLEAR_CAP > extent[1]
            ]
            if near:
                for point in _samples(path):
                    for rect in near:
                        gap = math.hypot(
                            max(rect[0] - point[0], 0, point[0] - rect[2]),
                            max(rect[1] - point[1], 0, point[1] - rect[3]),
                        )
                        clear = min(clear, gap)
            spot = None
            pol_bad = 0
            if has_polarity and pol_char and len(path) >= 2:
                spot = polarity_spot(path, text_boxes, pipes=pipe_segments)
                for oid, rect in plain.items():
                    if oid not in ends and inside(spot, rect):
                        pol_bad += 1
                for p, q in pipe_segments:
                    if point_segment_distance(spot, p, q) < POLARITY_PIPE_CLEARANCE:
                        pol_bad += 1
            rows.append(
                {
                    "k": k,
                    "control": control,
                    "path": path,
                    "bounds": extent,
                    "spot": spot,
                    "static": HARD * bad
                    + POLARITY_BAD * pol_bad
                    + short_pen
                    + _shape_cost(intent, k)
                    - 1.5 * clear,
                    "start": _tangent(path, True),
                    "end": _tangent(path, False),
                }
            )
        table[arrow.obj_id] = rows

    # 初始选择：静态代价最小者。
    choice = {
        aid: min(range(len(rows)), key=lambda i, r=rows: r[i]["static"])
        for aid, rows in table.items()
    }
    by_id = {a.obj_id: a for a in routeable}
    cross_cache: dict = {}

    def crosses(aid, i, bid, j):
        key = (aid, i, bid, j) if aid < bid else (bid, j, aid, i)
        if key not in cross_cache:
            left, right = table[aid][i], table[bid][j]
            cross_cache[key] = paths_cross(
                left["path"], right["path"], left["bounds"], right["bounds"]
            )
        return cross_cache[key]

    def dynamic(aid, i):
        arrow, row = by_id[aid], table[aid][i]
        kind = intents[aid]["kind"]
        bad = 0
        for bid, j in choice.items():
            if bid != aid and crosses(aid, i, bid, j):
                bad += 1
        penalty = 0.0
        # 普通直线箭头不为了挤开的极性符号而弯曲（那由节点排版解决）；已决定要弯的
        # 回路/平行边/长连线则在候选弧之间顺便避开符号和线。
        if has_polarity and kind != "free":
            spot = row["spot"]
            path = row["path"]
            for bid, j in choice.items():
                if bid == aid:
                    continue
                other = table[bid][j]
                other_spot = other["spot"]
                if spot is not None and other_spot is not None:
                    gap = math.dist(spot, other_spot)
                    if gap < MIN_POLARITY_GAP:
                        penalty += POLARITY_GAP_PENALTY + 150.0 * (MIN_POLARITY_GAP - gap)
                if spot is not None and len(other["path"]) >= 2:
                    if path_point_distance(spot, other["path"]) < POLARITY_LINE_CLEARANCE:
                        penalty += POLARITY_LINE_PENALTY
                if (
                    other_spot is not None
                    and len(path) >= 2
                    and path_point_distance(other_spot, path) < POLARITY_LINE_CLEARANCE
                ):
                    penalty += POLARITY_LINE_PENALTY
        spread = 0.0
        for node, angle in ((arrow.from_id, row["start"]), (arrow.to_id, row["end"])):
            if angle is None:
                continue
            for bid, j in choice.items():
                if bid == aid:
                    continue
                other = by_id[bid]
                if node == other.from_id:
                    other_angle = table[bid][j]["start"]
                elif node == other.to_id:
                    other_angle = table[bid][j]["end"]
                else:
                    continue
                if other_angle is None:
                    continue
                gap = _angle_gap(angle, other_angle)
                if gap < SPREAD_ANGLE:
                    spread += (SPREAD_ANGLE - gap) * 60
        return HARD * bad + penalty + spread

    order = sorted(
        routeable, key=lambda a: (-path_length(table[a.obj_id][choice[a.obj_id]]["path"]), a.obj_id)
    )
    for _ in range(passes):
        changed = False
        for arrow in order:
            aid = arrow.obj_id
            rows = table[aid]
            current = choice[aid]
            best_i, best_cost = current, rows[current]["static"] + dynamic(aid, current)
            for i, row in enumerate(rows):
                if i == current:
                    continue
                cost = row["static"] + dynamic(aid, i)
                if cost < best_cost - 1e-6:
                    best_i, best_cost = i, cost
            if best_i != current:
                choice[aid] = best_i
                changed = True
        if not changed:
            break
    return {aid: (table[aid][i]["control"], table[aid][i]["k"]) for aid, i in choice.items()}
