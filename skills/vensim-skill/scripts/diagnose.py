"""Vensim 模型系统化诊断：静态检查、量纲一致性、数值行为与运行期错误定位。

命令：

    diagnose model.mdl [--output report.json] [--set 常量=数值] [--dt-check] [--strict]

报告是结构化 JSON，issue 含 code、severity（error/warning/info）、message、variable
与 suggestion（对应的修复命令）。检查项：

1. 解析：MDL 能否读取、方程能否解析与编译（语法/未知函数/未知名字）。
2. 参考：未定义变量、循环依赖、缺失的时间控制变量与时间设置校验。
3. 单位：缺失单位；可判定的量纲不一致（加减两端单位不同、INTEG 流率×时间 ≠ 存量单位）。
4. 极性：未标号箭头数量（列出对象 ID，指向 fix --apply-polarity）。
5. 草图：断开的箭头、非原生云代码。
6. 数值：基准运行能否完成、非有限值、数量级异常（|值| > 1e12）、存量变负。
7. 步长：`--dt-check` 时用 dt、dt/2、dt/4 检查步长收敛性。
8. 真机核对：不在此命令里跑；在装有 Vensim 的 Windows 上运行 `manual` / `vensim-selftest`
   可把 Check Model / Units Check 结果窗口截图留存（报告 native_vensim 字段给出提示）。
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
from pathlib import Path

from mdl_document import MdlDocument, atomic_write, preflight_outputs
from vensim_engine import (
    HELPER_TOKENS,
    _compile_expr,
    _to_python_expr,
    _validate_time_settings,
    get_time_bounds,
    load_mdl_text,
    parse_equations,
    topological_sort,
    use_flags,
)

CONTROL_NAMES = ("INITIAL TIME", "FINAL TIME", "TIME STEP", "SAVEPER")
TIME_UNIT_NAMES = {"time", "time step", "saveper"}
DIMENSIONLESS = {"", "dmnl", "dimensionless", "1", "fraction", "ratio"}


def parse_unit(text: str) -> dict[str, float] | None:
    """把 '件/Month' 这类单位字符串解析成 {量纲: 指数}；无法解析返回 None。"""
    if text is None:
        return None
    value = text.strip()
    if value.lower() in DIMENSIONLESS:
        return {}
    if (
        not value
        or any(char in value for char in "()[]{}0123456789")
        and value.lower() not in DIMENSIONLESS
    ):
        # 含数字（如 1/Month）时单独处理
        pass
    tokens = []
    index = 0
    sign = 1
    while index < len(value):
        char = value[index]
        if char in "*×· ":
            index += 1
            continue
        if char == "/":
            sign = -1
            index += 1
            continue
        if char == "(" or char == ")":
            index += 1
            continue
        match_start = index
        while index < len(value) and value[index] not in "*/×· ()":
            index += 1
        token = value[match_start:index].strip()
        if not token:
            continue
        if token == "1":  # nosec B105 - 单位字符串里的数字 1，不是密码
            continue
        if not all(char.isalnum() or char in "_−-" or ord(char) > 0x2E7F for char in token):
            return None
        exponent = 1
        if token.startswith("(") or token.endswith(")"):
            return None
        tokens.append((token, sign * exponent))
        sign = 1
    result: dict[str, float] = {}
    for token, exponent in tokens:
        result[token] = result.get(token, 0) + exponent
    return {key: value for key, value in result.items() if value != 0}


def combine_units(left: dict | None, right: dict | None, factor: int) -> dict | None:
    if left is None or right is None:
        return None
    result = dict(left)
    for key, value in right.items():
        result[key] = result.get(key, 0) + factor * value
    return {key: value for key, value in result.items() if value != 0}


def units_equal(left: dict, right: dict) -> bool:
    keys = set(left) | set(right)
    return all(abs(left.get(key, 0) - right.get(key, 0)) < 1e-9 for key in keys)


def format_unit(unit: dict) -> str:
    if not unit:
        return "Dmnl"
    parts = [f"{key}^{value:g}" if value != 1 else key for key, value in sorted(unit.items())]
    return "·".join(parts)


def dimensional_issues(equations, time_unit_name: str = "") -> list[dict]:
    """保守的量纲检查：只报告可以确定的矛盾（加减两端不同、INTEG 流率×时间 ≠ 存量单位）。

    纯数字字面量按 Vensim 惯例视作与上下文同量纲的通配（如 MAX(0, 库存 - 目标)），
    未知函数（查表等）返回 None 并跳过其所在方程的判定，不制造假警报。
    """
    issues: list[dict] = []
    units = {name: parse_unit(eq.unit) for name, eq in equations.items()}
    time_unit = parse_unit(time_unit_name) or {}
    names = list(equations)
    name_map = {name: f"_v{i}" for i, name in enumerate(names)}
    reverse = {token: name for name, token in name_map.items()}
    literal = object()

    def power(unit, exponent):
        if unit is literal or unit is None or exponent is None:
            return unit
        return {key: value * exponent for key, value in unit.items() if value * exponent}

    def mul(left, right, factor):
        if left is literal and right is literal:
            return literal
        if left is literal:
            return power(right, factor)
        if right is literal:
            return left
        return combine_units(left, right, factor)

    def merge(first, second, where: str):
        if first is literal:
            return second
        if second is literal:
            return first
        if first is not None and second is not None and not units_equal(first, second):
            raise ValueError(f"{where}两端单位不同: {format_unit(first)} vs {format_unit(second)}")
        return first if first is not None else second

    def visit(node):
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant):
            return (
                literal
                if isinstance(node.value, (int, float)) and not isinstance(node.value, bool)
                else None
            )
        if isinstance(node, ast.Name):
            if node.id == "Time":
                return time_unit
            original = reverse.get(node.id)
            if original is None:
                return None
            return units.get(original)
        if isinstance(node, ast.UnaryOp):
            return visit(node.operand)
        if isinstance(node, ast.BinOp):
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, (ast.Add, ast.Sub)):
                return merge(left, right, "加减")
            if isinstance(node.op, ast.Mult):
                return mul(left, right, 1)
            if isinstance(node.op, ast.Div):
                return mul(left, right, -1)
            if isinstance(node.op, ast.Pow):
                if isinstance(node.right, ast.Constant) and isinstance(
                    node.right.value, (int, float)
                ):
                    return power(left, float(node.right.value))
                return None
            return None
        if isinstance(node, ast.IfExp):
            return merge(visit(node.body), visit(node.orelse), "IF THEN ELSE 分支")
        if isinstance(node, (ast.Compare, ast.BoolOp)):
            return {}
        if isinstance(node, ast.Call):
            func = node.func.id if isinstance(node.func, ast.Name) else ""
            args = node.args
            if func in {"_sd_abs", "_sd_quantum", "_sd_modulo", "_step"}:
                return visit(args[0]) if args else None
            if func in {"_sd_min", "_sd_max"}:
                result = literal
                for arg in args:
                    result = merge(result, visit(arg), func)
                return result
            if func == "_sd_sqrt":
                return power(visit(args[0]) if args else None, 0.5)
            if func == "_sd_power":
                if len(args) == 2 and isinstance(args[1], ast.Constant):
                    return power(visit(args[0]), float(args[1].value))
                return None
            if func == "_ramp":
                return mul(visit(args[0]) if args else None, time_unit, 1)
            if func == "_delay_fixed":
                return visit(args[1]) if len(args) >= 2 else None
            if func == "_sample_if_true":
                return visit(args[2]) if len(args) >= 3 else None
            if func == "_sd_initial":
                return visit(args[1]) if len(args) >= 2 else None
            if func in {
                "_sd_exp",
                "_sd_log",
                "_sd_logb",
                "_sd_sin",
                "_sd_cos",
                "_sd_tan",
                "_sd_asin",
                "_sd_acos",
                "_sd_atan",
                "_sd_sinh",
                "_sd_cosh",
                "_sd_tanh",
                "_pulse",
                "_pulse_train",
                "_sd_int",
            }:
                return {}
            return None
        return None

    for name, eq in equations.items():
        if eq.is_lookup or name in CONTROL_NAMES:
            continue
        unit = units.get(name)
        if unit is None:
            continue
        try:
            if eq.integ_flow is not None:
                flow_unit = visit(ast.parse(_to_python_expr(eq.integ_flow, name_map), mode="eval"))
                expected = mul(flow_unit, time_unit, 1)
                if expected is literal:
                    expected = None
                if expected is not None and not units_equal(expected, unit):
                    issues.append(
                        {
                            "code": "unit_integ_mismatch",
                            "severity": "warning",
                            "variable": name,
                            "message": (
                                f"{name}: 存量单位 {format_unit(unit)} 与流率×时间 "
                                f"{format_unit(expected)} 不一致"
                            ),
                            "suggestion": "检查 INTEG 流率和单位，必要时用 fix --units-map 补正",
                        }
                    )
            else:
                expected = visit(ast.parse(_to_python_expr(eq.rhs, name_map), mode="eval"))
                if expected is literal:
                    expected = None
                if expected is not None and not units_equal(expected, unit):
                    issues.append(
                        {
                            "code": "unit_expr_mismatch",
                            "severity": "warning",
                            "variable": name,
                            "message": (
                                f"{name}: 方程右侧单位 {format_unit(expected)} 与声明单位 "
                                f"{format_unit(unit)} 不一致"
                            ),
                            "suggestion": "核对单位声明或方程，必要时用 fix --units-map 补正",
                        }
                    )
        except (ValueError, SyntaxError) as exc:
            issues.append(
                {
                    "code": "unit_add_mismatch",
                    "severity": "warning",
                    "variable": name,
                    "message": f"{name}: {exc}",
                    "suggestion": "核对加减或条件分支两端的单位声明",
                }
            )
    return issues


def _issue(code: str, severity: str, message: str, **extra) -> dict:
    row = {"code": code, "severity": severity, "message": message}
    row.update({key: value for key, value in extra.items() if value is not None})
    return row


def diagnose_model(path: Path, params=None, dt_check=False, tolerance=0.005) -> dict:
    path = Path(path)
    issues: list[dict] = []
    sections: dict = {}
    raw = path.read_bytes()
    fingerprint = hashlib.sha256(raw).hexdigest()
    try:
        text = load_mdl_text(path)
        document = MdlDocument.read(path)
        _ = document.semantic_text
    except Exception as exc:  # noqa: BLE001
        issues.append(
            _issue(
                "parse_error",
                "error",
                f"无法读取模型: {exc}",
                suggestion="检查文件编码和格式；MDL 通常是 UTF-8 或 GB18030",
            )
        )
        return {
            "model": str(path),
            "model_sha256": fingerprint,
            "status": "fail",
            "issues": issues,
            "sections": sections,
            "native_vensim": _native_hint(),
        }
    try:
        equations = parse_equations(text, expand=False)
    except Exception as exc:  # noqa: BLE001
        issues.append(_issue("parse_error", "error", f"方程解析失败: {exc}"))
        return {
            "model": str(path),
            "model_sha256": fingerprint,
            "status": "fail",
            "issues": issues,
            "sections": sections,
            "native_vensim": _native_hint(),
        }
    line_of = {name: eq.line_index + 1 for name, eq in equations.items()}
    sections["parse"] = {"variables": len(equations)}

    # ---- 引用与编译（语法、未知函数、未知名字） ----
    name_map = {name: f"_v{i}" for i, name in enumerate(equations)}
    allowed = set(name_map.values()) | set(HELPER_TOKENS) | {"Time", "True", "False"}
    references = {"undefined": [], "compile_errors": []}
    for name, eq in equations.items():
        if eq.is_lookup:
            continue
        parts = (eq.integ_flow, eq.integ_init_expr) if eq.integ_flow is not None else (eq.rhs,)
        for expr in parts:
            if not expr:
                continue
            try:
                tree = ast.parse(_to_python_expr(expr, name_map), mode="eval")
            except (SyntaxError, ValueError) as exc:
                references["compile_errors"].append(f"{name}: {exc}")
                issues.append(
                    _issue(
                        "syntax_error",
                        "error",
                        f"{name}: 表达式无法解析或含未知函数: {exc}",
                        variable=name,
                        line=line_of.get(name),
                        suggestion="对照 SIMULATION.md 支持函数表；不支持的函数改用 PySD/Vensim 后端",
                    )
                )
                continue
            funcs = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
            for bad in sorted(
                {
                    node.id
                    for node in ast.walk(tree)
                    if isinstance(node, ast.Name)
                    and id(node) not in funcs
                    and node.id not in allowed
                }
            ):
                references["undefined"].append({"variable": name, "name": bad})
                issues.append(
                    _issue(
                        "undefined_variable",
                        "error",
                        f"{name}: 引用未定义变量 '{bad}'",
                        variable=name,
                        line=line_of.get(name),
                        suggestion="补写该变量的方程，或改正拼写（变量名不区分大小写，空格与下划线等价）",
                    )
                )
        try:
            _compile_expr(parts[0] if len(parts) == 1 else eq.rhs, name_map)
        except Exception as exc:  # noqa: BLE001
            references["compile_errors"].append(f"{name}: {exc}")
            issues.append(
                _issue(
                    "compile_error",
                    "error",
                    f"{name}: 表达式编译失败: {exc}",
                    variable=name,
                    line=line_of.get(name),
                    suggestion="检查括号、函数参数个数和运算符",
                )
            )
    sections["references"] = references

    # ---- 循环依赖 ----
    try:
        topological_sort(equations)
        sections["cycles"] = {"ok": True}
    except ValueError as exc:
        sections["cycles"] = {"ok": False, "message": str(exc)}
        issues.append(
            _issue(
                "cycle",
                "error",
                f"循环依赖: {exc}",
                suggestion="辅助变量之间不能成环；存量反馈要经过 INTEG；定性 CLD 文件不能仿真，属正常现象",
            )
        )

    # ---- 时间设置 ----
    missing_controls = [name for name in CONTROL_NAMES[:3] if name not in equations]
    for name in missing_controls:
        issues.append(_issue("missing_control", "error", f"缺失控制变量 {name}"))
    if not missing_controls:
        try:
            bounds = get_time_bounds(equations)
            _validate_time_settings(*bounds)
            sections["time"] = {
                "ok": True,
                "initial": bounds[0],
                "final": bounds[1],
                "step": bounds[2],
                "saveper": bounds[3],
            }
        except ValueError as exc:
            sections["time"] = {"ok": False, "message": str(exc)}
            issues.append(
                _issue(
                    "time_settings",
                    "error",
                    f"时间设置无效: {exc}",
                    suggestion="检查 INITIAL TIME、FINAL TIME、TIME STEP、SAVEPER",
                )
            )

    # ---- 单位 ----
    missing_units = [
        name for name, eq in equations.items() if name not in CONTROL_NAMES and not eq.unit
    ]
    for name in missing_units:
        issues.append(
            _issue(
                "missing_unit",
                "warning",
                f"{name}: 缺失单位",
                variable=name,
                line=line_of.get(name),
                suggestion="用 fix --units-map units.json 补写单位，或在 Vensim 的 Units Check 中核对",
            )
        )
    try:
        expanded = parse_equations(text, expand=True)
    except Exception:  # noqa: BLE001
        expanded = equations
    time_unit_name = equations["INITIAL TIME"].unit if "INITIAL TIME" in equations else ""
    dim_issues = dimensional_issues(expanded, time_unit_name)
    for row in dim_issues:
        row["line"] = line_of.get(row.get("variable"))
    issues.extend(dim_issues)
    sections["units"] = {"missing": missing_units, "dimensional_issues": len(dim_issues)}

    # ---- 使用检查（USE FLAG） ----
    try:
        not_used, misused = use_flags(parse_equations(text, expand=False))
    except Exception:  # noqa: BLE001
        not_used, misused = [], []
    for name in not_used:
        issues.append(
            _issue(
                "use_flag",
                "warning",
                f"{name}: 没有被任何方程使用（Vensim 报 USE FLAG）",
                variable=name,
                line=line_of.get(name),
                suggestion="是输出指标就用 fix --mark-supplementary 标记，否则删掉",
            )
        )
    for name in misused:
        issues.append(
            _issue(
                "misused_supplementary",
                "warning",
                f"{name}: 标了 Supplementary 却被其他方程使用",
                variable=name,
                line=line_of.get(name),
                suggestion="去掉该变量的 Supplementary 标记",
            )
        )
    sections["use_flags"] = {"unused": not_used, "misused": misused}

    # ---- 草图：断裂箭头、非原生云、未标极性 ----
    sketch = {"broken_arrows": [], "invisible_clouds": [], "unsigned_arrows": []}
    try:
        from sketch_geometry import invisible_clouds, shown
        from vensim_autolayout import load_mdl

        _, views = load_mdl(path)
        for view in views:
            ids = set(view.objects)
            ordered = sorted(view.objects.values(), key=lambda obj: obj.line_index)
            valve_label = {
                prev.obj_id: obj
                for prev, obj in zip(ordered, ordered[1:], strict=False)
                if prev.kind == 11 and obj.kind == 10 and obj.attached_to_valve
            }
            for arrow in view.arrows:
                if arrow.from_id not in ids or arrow.to_id not in ids:
                    sketch["broken_arrows"].append(
                        {"view": view.name, "arrow": arrow.obj_id, "line": arrow.line_index + 1}
                    )
                    issues.append(
                        _issue(
                            "broken_arrow",
                            "error",
                            f"草图 {view.name}: 箭头 {arrow.obj_id} 断裂引用",
                            line=arrow.line_index + 1,
                            suggestion="用 fix --drop-broken-arrows 删除断裂箭头",
                        )
                    )
                    continue
                if arrow.is_physical_flow or not shown(view, arrow):
                    continue
                ends = [view.objects[arrow.from_id], view.objects[arrow.to_id]]
                ends = [valve_label.get(obj.obj_id, obj) for obj in ends]
                if all(obj.kind == 10 for obj in ends) and (
                    arrow.fields[6].strip() if len(arrow.fields) > 6 else "0"
                ) not in {"43", "45", "83", "79", "115", "111"}:
                    sketch["unsigned_arrows"].append(
                        {
                            "view": view.name,
                            "arrow": arrow.obj_id,
                            "source": ends[0].name,
                            "target": ends[1].name,
                            "line": arrow.line_index + 1,
                        }
                    )
                    issues.append(
                        _issue(
                            "unsigned_arrow",
                            "warning",
                            f"草图 {view.name}: 箭头 {arrow.obj_id} {ends[0].name} → {ends[1].name} 没有标极性",
                            line=arrow.line_index + 1,
                            suggestion="已有 MDL 用 fix --apply-polarity 补写推得出的符号",
                        )
                    )
            for obj_id in invisible_clouds(view):
                cloud = view.objects.get(obj_id)
                sketch["invisible_clouds"].append(
                    {
                        "view": view.name,
                        "object": obj_id,
                        "line": (cloud.line_index + 1) if cloud else None,
                    }
                )
                issues.append(
                    _issue(
                        "non_native_cloud",
                        "warning",
                        f"草图 {view.name}: 源汇对象 {obj_id} 不是原生云代码 48，Vensim 不显示云图标",
                        line=(cloud.line_index + 1) if cloud else None,
                        suggestion="在 Vensim 中重画该云，或把对象名改为 48",
                    )
                )
    except Exception:  # noqa: BLE001 - 没有草图区或草图解析失败不阻塞其它诊断
        sketch["skipped"] = True
    sections["sketch"] = sketch

    # ---- 数值诊断 ----
    numeric: dict = {"ran": False}
    from simulation_runner import run_model

    try:
        variables = [
            name for name, eq in equations.items() if name not in CONTROL_NAMES and not eq.is_lookup
        ]
        result = run_model(path, variables, params=params or {})
        numeric["ran"] = True
        numeric["saved_points"] = len(result.times)
        numeric["status"] = result.metadata.get("status")
        bad = []
        for name in variables:
            values = result.series[name]
            if any(not math.isfinite(value) for value in values):
                bad.append((name, "含非有限值（NaN/Inf）"))
                continue
            peak = max((abs(value) for value in values), default=0.0)
            if peak > 1e12:
                bad.append((name, f"数量级异常（峰值 {peak:.3g}）"))
        for name, message in bad:
            issues.append(
                _issue(
                    "numeric_extreme",
                    "warning",
                    f"{name}: {message}",
                    variable=name,
                    line=line_of.get(name),
                    suggestion="检查是否有指数爆炸、除零或过大的系数；用 convergence 检查步长",
                )
            )
        stocks = [name for name, eq in equations.items() if eq.integ_flow is not None]
        negative = [name for name in stocks if min(result.series[name]) < -1e-9]
        for name in negative:
            issues.append(
                _issue(
                    "negative_stock",
                    "warning",
                    f"{name}: 存量降到负值（最小 {min(result.series[name]):.4g}）",
                    variable=name,
                    line=line_of.get(name),
                    suggestion="核对流出方程；如模型允许负值可忽略",
                )
            )
        numeric["extreme_variables"] = [name for name, _ in bad]
        numeric["negative_stocks"] = negative
        if result.eval_warnings:
            issues.append(
                _issue(
                    "eval_warning",
                    "warning",
                    f"基准运行有 {len(result.eval_warnings)} 条求值警告",
                    suggestion="查看 .run.json 的 warnings 字段",
                )
            )
    except Exception as exc:  # noqa: BLE001 - 诊断要原样报告运行期错误
        numeric["error"] = f"{type(exc).__name__}: {exc}"
        issues.append(
            _issue(
                "runtime_error",
                "error",
                f"基准运行失败: {exc}",
                suggestion="按报错里的变量名检查方程；语法问题看 syntax_error，未定义变量看 undefined_variable",
            )
        )
    sections["numeric"] = numeric

    # ---- 步长收敛（可选） ----
    if dt_check:
        from experiments import convergence

        dt_issues = []
        try:
            report = convergence(path, variables[:40], path.with_suffix(".dt.json"), tolerance)
            Path(path.with_suffix(".dt.json")).unlink(missing_ok=True)
            for row in report["variables"]:
                if not row["pass"]:
                    dt_issues.append(row)
                    issues.append(
                        _issue(
                            "dt_not_converged",
                            "warning",
                            f"{row['variable']}: 步长收敛误差 {row['normalized_error']:.4g} 超过 {tolerance}",
                            variable=row["variable"],
                            line=line_of.get(row["variable"]),
                            suggestion="减小 TIME STEP 或增大 SAVEPER；Euler 方法一阶精度",
                        )
                    )
            sections["dt_convergence"] = {"pass": report["pass"], "tolerance": tolerance}
        except Exception as exc:  # noqa: BLE001
            sections["dt_convergence"] = {"error": str(exc)}
            issues.append(_issue("dt_check_failed", "warning", f"步长收敛检查失败: {exc}"))

    errors = sum(1 for item in issues if item["severity"] == "error")
    warnings = sum(1 for item in issues if item["severity"] == "warning")
    return {
        "model": str(path),
        "model_sha256": fingerprint,
        "status": "fail" if errors else ("warnings" if warnings else "pass"),
        "summary": {"errors": errors, "warnings": warnings, "info": 0},
        "issues": issues,
        "sections": sections,
        "native_vensim": _native_hint(),
    }


def _native_hint() -> dict:
    return {
        "run": False,
        "required_checks": ["Check Model", "Units Check"],
        "note": (
            "本命令不做 Vensim 原生检查；在装有 Vensim 的 Windows 上运行 "
            "`vensim-selftest` 或 `manual assets/procedures/quickstart_inventory_zh.json` "
            "可执行 Check Model / Units Check 并把结果窗口截图留存。"
        ),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="skill.sh diagnose", description=__doc__.splitlines()[0])
    parser.add_argument("model", type=Path)
    parser.add_argument("--output", type=Path, help="把 JSON 报告写到文件")
    parser.add_argument(
        "--set", action="append", default=[], dest="parameters", help="参数覆盖 名称=数值"
    )
    parser.add_argument("--dt-check", action="store_true", help="运行 dt、dt/2、dt/4 步长收敛检查")
    parser.add_argument("--tolerance", type=float, default=0.005)
    parser.add_argument("--strict", action="store_true", help="警告也算失败")
    args = parser.parse_args(argv)
    from simulation_runner import parse_overrides

    if args.output:
        preflight_outputs([args.output], [args.model])
    report = diagnose_model(
        args.model,
        params=parse_overrides(args.parameters),
        dt_check=args.dt_check,
        tolerance=args.tolerance,
    )
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        atomic_write(args.output, (text + "\n").encode("utf-8"))
    print(text)
    if report["status"] == "fail":
        return 1
    if args.strict and report["summary"]["warnings"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
