"""批量情景、参数扰动、网格与蒙特卡洛实验，以及时间步长收敛检查。"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import itertools
import json
import math
import random
from pathlib import Path

from mdl_document import MdlDocument, atomic_write, preflight_outputs, separate_output
from simulation_runner import run_model, validate_parameter_time_dependencies
from vensim_engine import get_time_bounds, parse_equations

MAX_RUNS = 200
MAX_EXPERIMENT_VALUES = 2_000_000  # 一次实验最多保存的数值个数，防止输出文件过大

# ---------------------------------------------------------------------------
# 实验定义
# ---------------------------------------------------------------------------


def _check_model_identity(model, fingerprint, result=None):
    """实验过程中模型文件被改动时中止，避免一组结果混入两个版本的模型。"""
    if hashlib.sha256(model.read_bytes()).hexdigest() != fingerprint or (
        result is not None and result.metadata.get("model_sha256") != fingerprint
    ):
        raise ValueError("实验期间源模型发生变化，整组结果已拒绝发布")


def _csv_cell(value):
    """以 = + - @ 开头的文字在 Excel 中会被当成公式执行，前面加单引号；数值原样保留。"""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        try:
            float(value)
        except ValueError:
            return "'" + value
    return value


def csv_bytes(header, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow([_csv_cell(cell) for cell in header])
    writer.writerows([_csv_cell(cell) for cell in row] for row in rows)
    return stream.getvalue().encode("utf-8-sig")


def experiment_runs(spec, baseline=None):
    if not isinstance(spec, dict):
        raise ValueError("实验规范必须为对象")
    mode = spec.get("mode", "scenarios")
    if mode == "scenarios":
        runs = spec.get("scenarios", [])
        if (
            not isinstance(runs, list)
            or not runs
            or any(not isinstance(item, dict) or "name" not in item for item in runs)
        ):
            raise ValueError("scenarios 不能为空")
        runs = [{"name": item["name"], "params": item.get("params", {})} for item in runs]
    elif mode == "perturb":
        names = spec.get("parameters", [])
        changes = spec.get("changes")
        if (
            not isinstance(names, list)
            or not names
            or any(not isinstance(name, str) for name in names)
            or len(set(names)) != len(names)
        ):
            raise ValueError("perturb 的 parameters 必须为不重复的参数名列表")
        if (
            not isinstance(changes, list)
            or not changes
            or any(
                isinstance(v, bool)
                or not isinstance(v, (int, float))
                or not math.isfinite(v)
                or v == 0
                for v in changes
            )
            or len(set(changes)) != len(changes)
        ):
            raise ValueError(
                "changes 必须为非零、不重复的有限相对变化列表，例如 [-0.2, -0.1, 0.2, 0.1]"
            )
        if baseline is None or any(name not in baseline for name in names):
            raise ValueError("扰动参数必须是模型中的数值常量")
        if any(baseline[name] == 0 for name in names):
            raise ValueError("零基准值不能做百分比扰动，请改用 scenarios 指定绝对参数值")
        runs = [
            {
                "name": f"{name} {change:+.8g}%",
                "params": {name: baseline[name] * (1 + change / 100)},
            }
            for name in names
            for change in (fraction * 100 for fraction in changes)
        ]
        runs.append({"name": "current", "params": {}})
    elif mode in {"grid", "monte-carlo"}:
        parameters = spec.get("parameters", {})
        if not isinstance(parameters, dict) or not parameters:
            raise ValueError("parameters 不能为空")
        names = list(parameters)
        if mode == "grid":
            if any(not isinstance(values, list) or not values for values in parameters.values()):
                raise ValueError("grid 的每个参数需要非空数值列表")
            if math.prod(len(values) for values in parameters.values()) > MAX_RUNS:
                raise ValueError(f"参数组合超过 {MAX_RUNS} 次")
            rows = itertools.product(*parameters.values())
        else:
            count = spec.get("samples")
            if type(count) is not int or not 1 <= count <= MAX_RUNS:
                raise ValueError(f"必须显式提供 samples，取 1 到 {MAX_RUNS} 的整数")
            seed = spec.get("seed")
            if type(seed) is not int:
                raise ValueError("蒙特卡洛实验需要整数 seed，以便复现抽样")
            # 抽样只用于实验设计，不涉及密码学
            rng = random.Random(seed)  # nosec B311
            for limits in parameters.values():
                if (
                    not isinstance(limits, list)
                    or len(limits) != 2
                    or not all(
                        not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v)
                        for v in limits
                    )
                    or limits[0] > limits[1]
                ):
                    raise ValueError("Monte Carlo 参数必须是 [下限, 上限]，使用独立均匀分布")
            rows = [[rng.uniform(*parameters[name]) for name in names] for _ in range(count)]
        runs = [
            {"name": f"run_{index + 1:03d}", "params": dict(zip(names, row, strict=False))}
            for index, row in enumerate(rows)
        ]
    else:
        raise ValueError("mode 必须是 scenarios、perturb、grid 或 monte-carlo")
    if not 1 <= len(runs) <= MAX_RUNS:
        raise ValueError(f"运行次数必须为 1 到 {MAX_RUNS}")
    labels = [run["name"] for run in runs]
    if any(not isinstance(label, str) or not label.strip() for label in labels) or len(
        set(labels)
    ) != len(labels):
        raise ValueError("情景名必须非空且不重复")
    for run in runs:
        if not isinstance(run["params"], dict) or any(
            isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
            for v in run["params"].values()
        ):
            raise ValueError("参数必须为变量名到有限数值的映射")
    return runs


# ---------------------------------------------------------------------------
# 批量运行
# ---------------------------------------------------------------------------


def execute_experiment(
    model,
    spec,
    output,
    backend="builtin",
    plot=None,
    dpi=300,
    formats=None,
    plot_style="auto",
    protected=(),
    plot_config=None,
    theme="default",
    size=None,
    x_variable=None,
    title=None,
    xlabel=None,
    ylabel=None,
    xlim=None,
    ylim=None,
    palette=None,
    panel_labels=None,
):
    from result_plotting import output_paths

    protected = [*protected, *([plot_config] if plot_config else [])]
    if plot and plot_style == "phase":
        if not x_variable:
            raise ValueError("相位图（--plot-style phase）需要 --x-var 指定横轴变量")
        if x_variable in (spec.get("variables") or []):
            raise ValueError("--x-var 不能同时出现在实验的 variables 里")
    document = MdlDocument.read(model)
    fingerprint = hashlib.sha256(document.raw).hexdigest()
    equations = parse_equations(document.semantic_text, expand=False)
    baseline = {}
    for name, equation in equations.items():
        try:
            baseline[name] = float(equation.rhs)
        except ValueError:
            continue
    runs = experiment_runs(spec, baseline)
    variables = spec.get("variables", [])
    if (
        not isinstance(variables, list)
        or not variables
        or any(not isinstance(v, str) for v in variables)
        or len(set(variables)) != len(variables)
    ):
        raise ValueError("请在 variables 中列出要输出的变量")
    outputs = [output / "series.csv", output / "summary.csv", output / "experiment.json"]
    plot_paths, plot_manifest = (
        output_paths(plot, variables, formats, combined=plot_style == "grid")
        if plot
        else ([], None)
    )
    plots = [path for _, path in plot_paths] + ([plot_manifest] if plot_manifest else [])
    preflight_outputs(outputs + plots, [model, *protected])
    time = spec.get("time", {})
    if not isinstance(time, dict) or set(time) - {"time_step", "final_time", "saveper"}:
        raise ValueError("time 只接受 time_step、final_time、saveper")
    for name, value in time.items():
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or (name != "final_time" and value <= 0)
        ):
            raise ValueError(f"无效的时间设置: {name}")
    settings = get_time_bounds(equations)
    for run in runs:
        validate_parameter_time_dependencies(equations, run["params"], time)
    effective_final = time.get("final_time", settings[1])
    effective_saveper = time.get("saveper", settings[3])
    if effective_final < settings[0]:
        raise ValueError("FINAL TIME 不能早于 INITIAL TIME")
    points = math.floor((effective_final - settings[0]) / effective_saveper + 1e-9) + 1
    if points * len(runs) * len(variables) > MAX_EXPERIMENT_VALUES:
        raise ValueError("实验输出过大，请缩短仿真区间、增大保存间隔或减少参数组合")
    series, summary, manifest, results = [], [], [], []
    run_variables = list(variables)
    if plot and plot_style == "phase" and x_variable not in run_variables:
        run_variables.append(x_variable)
    for run in runs:
        _check_model_identity(model, fingerprint)
        result = run_model(model, run_variables, backend=backend, params=run["params"], **time)
        _check_model_identity(model, fingerprint, result)
        # 按后端实际返回的保存点数再核一次输出规模（PySD 的时间网格可能与估算不同）
        actual_values = len(result.times) * len(runs) * len(variables)
        if actual_values > MAX_EXPERIMENT_VALUES:
            raise ValueError(
                f"实验实际输出过大（{actual_values} > {MAX_EXPERIMENT_VALUES}），"
                "请缩短仿真区间、增大保存间隔或减少参数组合"
            )
        if not result.times or not math.isclose(
            result.times[-1], result.metadata["final_time"], rel_tol=0, abs_tol=1e-9
        ):
            raise ValueError("保存点没有落在 FINAL TIME 上，请调整 SAVEPER 使终值被保存")
        result.metadata["experiment_mode"] = spec.get("mode", "scenarios")
        manifest.append({"name": run["name"], **result.metadata})
        results.append((run["name"], result))
        for name in variables:
            values = result.series[name]
            peak = max(range(len(values)), key=lambda index: values[index])
            summary.append(
                [
                    run["name"],
                    name,
                    values[0],
                    values[-1],
                    min(values),
                    max(values),
                    result.times[peak],
                ]
            )
            series.extend(
                [run["name"], timestamp, name, value]
                for timestamp, value in zip(result.times, values, strict=False)
            )
    report = {
        "spec": spec,
        "runs": manifest,
        "run_count": len(runs),
        "model_sha256": fingerprint,
    }
    contents = {
        outputs[0]: csv_bytes(["Scenario", "Time", "Variable", "Value"], series),
        outputs[1]: csv_bytes(
            ["Scenario", "Variable", "Initial", "Final", "Min", "Max", "Peak time"], summary
        ),
    }
    report["result_files"] = {
        path.name: hashlib.sha256(content).hexdigest() for path, content in contents.items()
    }
    # 先完成全部仿真与绘图，再写结果文件；实验清单最后写出
    figure_report = (
        plot_experiment(
            results,
            variables,
            plot,
            dpi=dpi,
            formats=formats,
            style=plot_style,
            inputs=[model, *protected, *outputs],
            overwrite=False,
            plot_config=plot_config,
            theme=theme,
            size=size,
            x_variable=x_variable,
            title=title,
            xlabel=xlabel,
            ylabel=ylabel,
            xlim=xlim,
            ylim=ylim,
            palette=palette,
            panel_labels=panel_labels,
        )
        if plot
        else None
    )
    _check_model_identity(model, fingerprint)
    for path, content in contents.items():
        atomic_write(path, content)
    atomic_write(outputs[2], json.dumps(report, ensure_ascii=False, indent=2).encode())
    return {"run_count": len(runs), "output": str(output), "plot": figure_report}


# ---------------------------------------------------------------------------
# 绘图与步长检查
# ---------------------------------------------------------------------------


def plot_experiment(results, variables, output, title=None, **options):
    from result_plotting import export_figures

    return export_figures(results, variables, output, title=title or "", **options)


def convergence(model, variables, output, tolerance=0.01):
    preflight_outputs([output], [model])
    if isinstance(tolerance, bool) or not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError("tolerance 必须为有限正数")
    document = MdlDocument.read(model)
    fingerprint = hashlib.sha256(document.raw).hexdigest()
    _, _, dt, sp = get_time_bounds(parse_equations(document.semantic_text))
    runs = []
    for factor in (1, 2, 4):
        _check_model_identity(model, fingerprint)
        result = run_model(model, variables, time_step=dt / factor, saveper=sp)
        _check_model_identity(model, fingerprint, result)
        if runs and result.times != runs[0].times:
            raise ValueError("不同步长的保存时刻不一致，无法比较")
        runs.append(result)
    records = []
    for variable in variables:
        refined = runs[-1].series[variable]
        scale = max(max(abs(value) for value in refined), 1e-12)
        coarse_error = max(
            abs(a - b) for a, b in zip(runs[0].series[variable], refined, strict=False)
        )
        fine_error = max(
            abs(a - b) for a, b in zip(runs[1].series[variable], refined, strict=False)
        )
        records.append(
            {
                "variable": variable,
                "max_absolute_error": coarse_error,
                "normalized_error": coarse_error / scale,
                "half_step_error": fine_error / scale,
                "pass": coarse_error / scale <= tolerance,
            }
        )
    report = {
        "time_steps": [dt, dt / 2, dt / 4],
        "saveper": sp,
        "tolerance": tolerance,
        "normalization": "maximum absolute value of the finest trajectory",
        "variables": records,
        "pass": all(item["pass"] for item in records),
        "model_sha256": fingerprint,
    }
    _check_model_identity(model, fingerprint)
    atomic_write(output, json.dumps(report, ensure_ascii=False, indent=2).encode())
    return report


# ---------------------------------------------------------------------------
# 命令行
# ---------------------------------------------------------------------------


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    experiment = sub.add_parser("experiment")
    experiment.add_argument("model", type=Path)
    experiment.add_argument("--spec", type=Path, required=True)
    experiment.add_argument("--output-dir", type=Path, required=True)
    experiment.add_argument("--backend", choices=["builtin", "pysd"], default="builtin")
    experiment.add_argument("--plot", type=Path)
    experiment.add_argument("--title", default=None)
    from result_plotting import plot_options

    plot_options(experiment, style=True)
    check = sub.add_parser("convergence")
    check.add_argument("model", type=Path)
    check.add_argument("--var", action="append", required=True)
    check.add_argument("--output", type=Path, required=True)
    check.add_argument("--tolerance", type=float, default=0.01)
    args = parser.parse_args(argv)
    if args.command == "experiment":
        spec = json.loads(args.spec.read_text(encoding="utf-8-sig"))
        for target in [
            args.output_dir / name for name in ("series.csv", "summary.csv", "experiment.json")
        ]:
            separate_output(target, [args.model, args.spec])
        if args.plot:
            separate_output(
                args.plot,
                [
                    args.spec,
                    *(
                        args.output_dir / name
                        for name in ("series.csv", "summary.csv", "experiment.json")
                    ),
                ],
            )
        report = execute_experiment(
            args.model,
            spec,
            args.output_dir,
            args.backend,
            args.plot,
            args.dpi,
            args.formats,
            args.plot_style,
            protected=[args.spec],
            plot_config=args.plot_config,
            theme=args.theme,
            size=args.size,
            x_variable=args.x_var,
            title=args.title,
            xlabel=args.xlabel,
            ylabel=args.ylabel,
            xlim=args.xlim,
            ylim=args.ylim,
            palette=args.palette,
            panel_labels=args.panel_labels,
        )
    else:
        report = convergence(args.model, args.var, args.output, args.tolerance)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report.get("pass") is False else 0


if __name__ == "__main__":
    raise SystemExit(main())
