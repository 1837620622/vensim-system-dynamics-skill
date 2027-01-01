"""目标驱动流程（goal）：给定目标规格 JSON，按确定性阶段跑完整条链并写报告。

    skill.sh goal run goal.json --output-dir results/goal [--resume] [--check]

阶段：plan → model → validate → (calibrate) → study → export → report → (manual)
- plan：校验目标规格，记录计划与输入哈希；
- model：从建模 JSON / 结构模板（assets/molecules）或已有 MDL 得到工作模型 model.mdl；
- validate：diagnose（静态/单位/极性/草图/数值）、`check --strict`、`visual --strict`、
  可选 dt 收敛与 PySD crosscheck，按目标规格的 acceptance 判通过；
- calibrate（可选）：有 calibration 时调用 calibrate（优化需要 SciPy；无优化能力的 Vensim 版本见文档）；
- study：运行 study 实验（scenarios/perturb/grid/monte-carlo），按 outputs 的尺寸/风格/格式出图；
- export：写出参数表（时间设置、存量初值、数值常量）、基准运行数据与清单；
- report：生成 report.md 与 report.html；
- manual（可选）：在 Windows + Vensim 上按过程文件截图生成手册；本机不可用时如实记为 blocked/skipped。

失败即停（后续阶段标记 skipped），已完成的阶段产物保留，`--resume` 可在输入未变时复用。
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import hashlib
import io
import json
import re
import sys
import time
from pathlib import Path

from mdl_document import atomic_write

SKILL_ROOT = Path(__file__).resolve().parents[1]
MOLECULE_DIR = SKILL_ROOT / "assets/molecules"
GOAL_KEYS = {
    "schema",
    "title",
    "description",
    "model",
    "time",
    "study",
    "calibration",
    "outputs",
    "acceptance",
    "manual",
}
STAGES = ("plan", "model", "validate", "calibrate", "study", "export", "manual", "report")


class GoalError(ValueError):
    """目标规格或阶段输入不合法。"""


# ---------------------------------------------------------------------------
# 规格校验与结构模板
# ---------------------------------------------------------------------------


def _resolve(base: Path, value: str) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    first = base / path
    if first.exists():
        return first
    return SKILL_ROOT / path


def load_goal(path: Path) -> dict:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise GoalError(f"目标规格不是有效 JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise GoalError("目标规格顶层必须是 JSON 对象")
    unknown = set(data) - GOAL_KEYS
    if unknown:
        raise GoalError(f"目标规格含未知字段: {sorted(unknown)}")
    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        raise GoalError("目标规格缺少 title")
    model = data.get("model")
    if not isinstance(model, dict):
        raise GoalError("目标规格缺少 model 对象（spec / mdl / molecule 三选一）")
    forms = [key for key in ("spec", "mdl", "molecule") if key in model]
    if len(forms) != 1:
        raise GoalError("model 必须且只能包含 spec、mdl、molecule 之一")
    if model.get(forms[0]) is None or not isinstance(model[forms[0]], str):
        raise GoalError(f"model.{forms[0]} 必须是路径或模板名字符串")
    for key in ("study", "calibration", "outputs", "acceptance", "manual"):
        if key in data and not isinstance(data[key], dict):
            raise GoalError(f"{key} 必须是对象")
    if "time" in data and (
        not isinstance(data["time"], dict)
        or set(data["time"]) - {"initial", "final", "step", "saveper", "unit"}
    ):
        raise GoalError("time 只接受 initial、final、step、saveper、unit")
    return data


def load_molecule(name_or_path: str) -> dict:
    path = Path(name_or_path)
    if not path.is_file():
        candidate = MOLECULE_DIR / f"{name_or_path}.json"
        if not candidate.is_file():
            raise GoalError(f"找不到结构模板: {name_or_path}（可用: 见 assets/molecules）")
        path = candidate
    molecule = json.loads(path.read_text(encoding="utf-8-sig"))
    if "model" not in molecule or "parameters" not in molecule:
        raise GoalError(f"结构模板格式不正确: {path}")
    return molecule


def _substitute(value, params: dict):
    if isinstance(value, str):

        def replace(match):
            key = match.group(1)
            if key not in params:
                raise GoalError(f"模板参数未提供: {key}")
            return str(params[key]["value"])

        return re.sub(r"\{\{\s*([^{}]+?)\s*\}\}", replace, value)
    if isinstance(value, list):
        return [_substitute(item, params) for item in value]
    if isinstance(value, dict):
        return {key: _substitute(item, params) for key, item in value.items()}
    return value


def instantiate_molecule(molecule: dict, overrides=None, time_override=None, name=None) -> dict:
    parameters = copy.deepcopy(molecule["parameters"])
    for key, value in (overrides or {}).items():
        if key not in parameters:
            raise GoalError(
                f"模板 {molecule.get('name')} 没有参数: {key}（可用: {', '.join(parameters)}）"
            )
        parameters[key] = {**parameters[key], "value": value}
    spec = copy.deepcopy(molecule["model"])
    spec["time"] = dict(molecule.get("time", {}))
    if time_override:
        for key, value in time_override.items():
            if key not in {"initial", "final", "step", "saveper", "unit"}:
                raise GoalError(f"无效的时间字段: {key}")
            spec["time"][key] = value
    spec = _substitute(spec, parameters)
    if name:
        spec["name"] = name
    spec.setdefault("language", "zh")
    return spec


# ---------------------------------------------------------------------------
# 阶段工具
# ---------------------------------------------------------------------------


def _run_cli(argv: list[str]) -> dict:
    """在进程内跑 skill_cli.main 并捕获输出；返回 {returncode, stdout, stderr}。"""
    import skill_cli

    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = int(skill_cli.main([str(item) for item in argv]) or 0)
        except SystemExit as exc:  # pragma: no cover - argparse 错误路径
            code = int(exc.code or 0)
        except Exception as exc:  # noqa: BLE001 - 阶段报告要保留失败原文
            return {
                "returncode": 2,
                "stdout": out.getvalue(),
                "stderr": f"{type(exc).__name__}: {exc}",
            }
    return {"returncode": code, "stdout": out.getvalue(), "stderr": err.getvalue()}


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _stage_record(status: str, artifacts=None, detail=None, checks=None):
    return {
        "status": status,
        "artifacts": [str(item) for item in (artifacts or [])],
        "detail": detail or {},
        "checks": checks or [],
    }


def _write_json(path: Path, payload, overwrite=False) -> None:
    atomic_write(
        path,
        (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
        overwrite=overwrite,
    )


# ---------------------------------------------------------------------------
# 各阶段
# ---------------------------------------------------------------------------


def stage_plan(goal: dict, goal_path: Path, out: Path) -> tuple[dict, dict]:
    model = goal["model"]
    plan = {
        "title": goal["title"],
        "description": goal.get("description", ""),
        "goal_path": str(goal_path),
        "goal_sha256": _sha256(goal_path),
        "model_source": {key: model[key] for key in ("spec", "mdl", "molecule") if key in model},
        "has_calibration": bool(goal.get("calibration")),
        "has_study": bool(goal.get("study")),
        "outputs": goal.get("outputs", {}),
        "acceptance": goal.get("acceptance", {}),
        "stages": list(STAGES),
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    folder = out / "stages/plan"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "plan.json").write_text(
        json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    context = {"model_source": plan["model_source"], "model_spec": None}
    return plan, context


def stage_model(goal: dict, goal_path: Path, out: Path, context: dict, invoke) -> dict:
    base = goal_path.resolve().parent
    folder = out / "stages/model"
    folder.mkdir(parents=True, exist_ok=True)
    model_path = folder / "model.mdl"
    source = goal["model"]
    if "mdl" in source:
        source_path = _resolve(base, source["mdl"])
        if not source_path.is_file():
            return _stage_record("failed", detail={"error": f"模型文件不存在: {source['mdl']}"})
        atomic_write(model_path, source_path.read_bytes())
        context["model_path"] = model_path
        return _stage_record(
            "passed", [model_path], detail={"source": "mdl", "from": str(source_path)}
        )
    if "spec" in source:
        spec_path = _resolve(base, source["spec"])
        if not spec_path.is_file():
            return _stage_record("failed", detail={"error": f"建模 JSON 不存在: {source['spec']}"})
        spec = json.loads(spec_path.read_text(encoding="utf-8-sig"))
        if goal.get("time"):
            spec["time"] = {**spec.get("time", {}), **goal["time"]}
        spec_path = folder / "model_spec.json"
        _write_json(spec_path, spec)
    else:
        molecule = load_molecule(source["molecule"])
        spec = instantiate_molecule(
            molecule,
            overrides=source.get("parameters"),
            time_override=goal.get("time"),
            name=source.get("name"),
        )
        if source.get("language"):
            spec["language"] = source["language"]
        spec_path = folder / "model_spec.json"
        _write_json(spec_path, spec)
    result = invoke(["build", str(spec_path), "--output", str(model_path)])
    allow_unsigned = bool(source.get("allow_unsigned", False))
    ok = result["returncode"] == 0 or (allow_unsigned and model_path.is_file())
    if not ok:
        return _stage_record(
            "failed",
            detail={
                "returncode": result["returncode"],
                "stdout": result["stdout"][-2000:],
                "stderr": result["stderr"][-2000:],
            },
        )
    context["model_path"] = model_path
    context["model_spec"] = spec
    return _stage_record(
        "passed",
        [model_path, spec_path],
        detail={
            "returncode": result["returncode"],
            "source": "spec" if "spec" in source else "molecule",
        },
    )


def stage_validate(goal: dict, out: Path, context: dict, invoke) -> tuple[dict, dict]:
    from diagnose import diagnose_model
    from experiments import convergence
    from vensim_manual import model_facts

    model_path = context["model_path"]
    folder = out / "stages/validate"
    folder.mkdir(parents=True, exist_ok=True)
    acceptance = goal.get("acceptance", {})
    artifacts = []
    checks = []
    detail = {}
    diagnosis = diagnose_model(model_path)
    diagnose_path = folder / "diagnose.json"
    _write_json(diagnose_path, diagnosis)
    artifacts.append(diagnose_path)
    errors = diagnosis["summary"]["errors"]
    warnings = diagnosis["summary"]["warnings"]
    max_errors = acceptance.get("diagnose_errors", 0)
    checks.append(
        {
            "name": "diagnose errors ≤ 限值",
            "ok": errors <= max_errors,
            "value": errors,
            "limit": max_errors,
        }
    )
    if "diagnose_warnings_max" in acceptance:
        limit = acceptance["diagnose_warnings_max"]
        checks.append(
            {
                "name": "diagnose warnings ≤ 限值",
                "ok": warnings <= limit,
                "value": warnings,
                "limit": limit,
            }
        )
    facts = model_facts(model_path)
    context["model_facts"] = facts
    if acceptance.get("strict_check", True):
        result = invoke(["check", str(model_path), "--strict"])
        check_log = folder / "check.txt"
        atomic_write(check_log, (result["stdout"] + result["stderr"]).encode("utf-8"))
        artifacts.append(check_log)
        checks.append(
            {
                "name": "check --strict",
                "ok": result["returncode"] == 0,
                "returncode": result["returncode"],
            }
        )
    if acceptance.get("strict_visual", True):
        result = invoke(["visual", str(model_path), "--strict"])
        visual_log = folder / "visual.json"
        atomic_write(visual_log, (result["stdout"] + result["stderr"]).encode("utf-8"))
        artifacts.append(visual_log)
        checks.append(
            {
                "name": "visual --strict",
                "ok": result["returncode"] == 0,
                "returncode": result["returncode"],
            }
        )
    tolerance = acceptance.get("dt_tolerance")
    if acceptance.get("dt_check") or tolerance is not None:
        tolerance = 0.005 if tolerance is None else float(tolerance)
        variables = list(
            goal.get("outputs", {}).get("variables") or goal.get("study", {}).get("variables") or []
        )
        if not variables:
            variables = (
                sorted(facts.get("constants", {}))[:1] or sorted(facts.get("stocks", {}))[:1]
            )
        conv_path = folder / "convergence.json"
        try:
            report = convergence(model_path, variables, conv_path, tolerance)
            artifacts.append(conv_path)
            checks.append(
                {
                    "name": "dt 收敛（dt、dt/2、dt/4）",
                    "ok": bool(report["pass"]),
                    "value": report["variables"],
                    "limit": tolerance,
                }
            )
            detail["convergence"] = report
        except Exception as exc:  # noqa: BLE001
            checks.append({"name": "dt 收敛（dt、dt/2、dt/4）", "ok": False, "error": str(exc)})
    if acceptance.get("crosscheck"):
        try:
            import pysd  # noqa: F401
        except ImportError:
            checks.append(
                {
                    "name": "PySD crosscheck",
                    "ok": not acceptance.get("require_crosscheck", False),
                    "skipped": True,
                    "reason": "未安装 PySD（requirements/pysd.txt）",
                }
            )
        else:
            variables = list(
                goal.get("outputs", {}).get("variables")
                or goal.get("study", {}).get("variables")
                or []
            )
            if not variables:
                variables = (
                    sorted(facts.get("stocks", {})) or sorted(facts.get("constants", {}))[:1]
                )
            result = invoke(
                [
                    "crosscheck",
                    str(model_path),
                    *[arg for var in variables for arg in ("--var", var)],
                    "--output",
                    str(folder / "crosscheck.json"),
                    "--tolerance",
                    str(acceptance.get("crosscheck_tolerance", 1e-10)),
                ]
            )
            artifacts.append(folder / "crosscheck.json")
            checks.append(
                {
                    "name": "PySD crosscheck",
                    "ok": result["returncode"] == 0,
                    "returncode": result["returncode"],
                }
            )
    passed = all(item["ok"] for item in checks)
    return _stage_record("passed" if passed else "failed", artifacts, detail, checks), diagnosis


def stage_calibrate(goal: dict, goal_path: Path, out: Path, context: dict, invoke) -> dict:
    spec_cfg = goal.get("calibration")
    if not spec_cfg:
        return _stage_record("skipped", detail={"reason": "目标规格未包含 calibration"})
    base = goal_path.resolve().parent
    folder = out / "stages/calibrate"
    folder.mkdir(parents=True, exist_ok=True)
    data_path = _resolve(base, spec_cfg["data"])
    if not data_path.is_file():
        return _stage_record("failed", detail={"error": f"校准数据不存在: {spec_cfg['data']}"})
    spec_path = folder / "calibration_spec.json"
    _write_json(spec_path, spec_cfg["spec"])
    result = invoke(
        [
            "calibrate",
            str(context["model_path"]),
            "--spec",
            str(spec_path),
            "--data",
            str(data_path),
            "--output-dir",
            str(folder),
        ]
    )
    report_path = folder / "optimization.json"
    if result["returncode"] != 0 or not (folder / "best.csv").is_file():
        return _stage_record(
            "failed",
            detail={
                "returncode": result["returncode"],
                "stdout": result["stdout"][-2000:],
                "stderr": result["stderr"][-2000:],
            },
        )
    report = json.loads(report_path.read_text(encoding="utf-8"))
    context["calibration_best"] = report.get("best", {}).get("parameters")
    return _stage_record(
        "passed",
        [report_path, folder / "best.csv", folder / "comparison.csv"],
        detail={
            "best_parameters": context["calibration_best"],
            "evaluations": report.get("evaluations"),
            "termination": report.get("termination"),
        },
        checks=[{"name": "找到可行解并写出 best.csv", "ok": True}],
    )


def stage_study(goal: dict, out: Path, context: dict, invoke) -> dict:
    from result_plotting import export_figures, read_result_csv
    from vensim_manual import png_dimensions

    model_path = context["model_path"]
    outputs = goal.get("outputs", {})
    study = goal.get("study")
    folder = out / "stages/study"
    folder.mkdir(parents=True, exist_ok=True)
    variables = list(outputs.get("variables") or (study or {}).get("variables") or [])
    if not variables:
        facts = context.get("model_facts") or {}
        variables = sorted(facts.get("stocks", {}))[:2] or sorted(facts.get("constants", {}))[:1]
        if not variables:
            return _stage_record(
                "failed", detail={"error": "没有可导出的变量（在 outputs.variables 指定）"}
            )
    formats = ",".join(outputs.get("formats", ["png"]))
    # 默认按 4K（3840×2160）与研究/报告风格出图；用户可在 outputs.sizes / styles 覆盖
    sizes = outputs.get("sizes", ["4k"])
    styles = outputs.get("styles", ["report"])
    plot_types = outputs.get("plots", ["lines"])
    artifacts, checks, figures = [], [], []
    if not study:
        # 无实验：只跑基准仿真与出图
        base_csv = folder / "series.csv"
        run = invoke(
            [
                "simulate",
                str(model_path),
                *[arg for var in variables for arg in ("--var", var)],
                "--output",
                str(base_csv),
                "--long",
            ]
        )
        if run["returncode"] != 0:
            return _stage_record(
                "failed", detail={"returncode": run["returncode"], "stderr": run["stderr"][-2000:]}
            )
        artifacts.append(base_csv)
        results, variables = read_result_csv(base_csv, time_unit="")
        results = [("current", results[0][1])]
        primary_done = False
    else:
        spec_path = folder / "study_spec.json"
        spec = dict(study)
        spec["variables"] = variables
        _write_json(spec_path, spec)
        primary_plot = folder / "figures" / f"primary.{formats.split(',')[0]}"
        style0 = styles[0] if plot_types[0] in ("lines", "band") else styles[0]
        result = invoke(
            [
                "experiment",
                str(model_path),
                "--spec",
                str(spec_path),
                "--output-dir",
                str(folder),
                "--plot",
                str(primary_plot),
                "--plot-style",
                plot_types[0],
                "--formats",
                formats,
                "--size",
                str(sizes[0]),
                "--style",
                style0,
            ]
        )
        if result["returncode"] != 0:
            return _stage_record(
                "failed",
                detail={
                    "returncode": result["returncode"],
                    "stdout": result["stdout"][-2000:],
                    "stderr": result["stderr"][-2000:],
                },
            )
        artifacts.extend(
            [folder / "series.csv", folder / "summary.csv", folder / "experiment.json"]
        )
        results, variables = read_result_csv(folder / "series.csv")
        primary_done = True
    # 其余尺寸/风格/图型组合（无 study 时包含主组合）
    for plot_type in plot_types:
        for size in sizes:
            for style in styles:
                if (
                    primary_done
                    and plot_type == plot_types[0]
                    and size == sizes[0]
                    and style == style0
                ):
                    continue
                target = folder / "figures" / f"{plot_type}_{size}_{style}.{formats.split(',')[0]}"
                try:
                    report = export_figures(
                        results,
                        variables,
                        target,
                        dpi=300,
                        formats=formats,
                        style=plot_type,
                        theme=style,
                        size=size,
                    )
                    figures.extend(report["figures"])
                except Exception as exc:  # noqa: BLE001
                    checks.append(
                        {
                            "name": f"出图 {plot_type}/{size}/{style}",
                            "ok": False,
                            "error": str(exc),
                        }
                    )
                    continue
    figures_dir = folder / "figures"
    pngs = sorted(figures_dir.glob("*.png")) if figures_dir.is_dir() else []
    if pngs:
        figures = []
        for path in pngs:
            width, height = png_dimensions(path)
            figures.append({"file": str(path), "width": width, "height": height})
    else:
        for index, item in enumerate(figures):
            if isinstance(item, str):
                path = Path(item)
                if path.is_file():
                    width, height = png_dimensions(path)
                    figures[index] = {"file": str(path), "width": width, "height": height}
        figures = [item for item in figures if isinstance(item, dict)]
    if not figures:
        return _stage_record(
            "failed", artifacts, detail={"error": "study 阶段没有生成图件"}, checks=checks
        )
    missing = [
        item
        for item in figures
        if not Path(item["file"]).is_file() or Path(item["file"]).stat().st_size == 0
    ]
    checks.append({"name": "图件存在且可读回像素尺寸", "ok": not missing, "count": len(figures)})
    context["study"] = {
        "variables": variables,
        "figures": figures,
        "summary_csv": str(folder / "summary.csv") if (folder / "summary.csv").is_file() else None,
        "experiment_json": str(folder / "experiment.json")
        if (folder / "experiment.json").is_file()
        else None,
    }
    artifacts.extend(Path(item["file"]) for item in figures)
    return _stage_record(
        "passed" if not missing else "failed", artifacts, detail={"figures": figures}, checks=checks
    )


def stage_export(goal: dict, out: Path, context: dict, invoke) -> dict:
    from experiments import csv_bytes
    from simulation_runner import run_model

    model_path = context["model_path"]
    folder = out / "stages/export"
    folder.mkdir(parents=True, exist_ok=True)
    facts = context.get("model_facts") or {}
    outputs = goal.get("outputs", {})
    variables = list(context.get("study", {}).get("variables") or outputs.get("variables") or [])
    artifacts = []
    _write_json(folder / "parameters.json", facts)
    artifacts.append(folder / "parameters.json")
    checks = [{"name": "参数表已导出（时间设置/存量初值/数值常量）", "ok": bool(facts)}]
    try:
        result = run_model(model_path, variables or None)
        names = list(result.series)
        rows = [
            [t, *[result.series[name][index] for name in names]]
            for index, t in enumerate(result.times)
        ]
        content = csv_bytes(["Time", *names], rows)
        result.metadata["source_csv_sha256"] = hashlib.sha256(content).hexdigest()
        atomic_write(folder / "base.csv", content)
        _write_json(folder / "base.csv.run.json", result.metadata)
        _write_json(
            folder / "run_settings.json",
            {
                "experiment": json.loads(
                    (out / "stages/study/experiment.json").read_text(encoding="utf-8")
                )
                if (out / "stages/study/experiment.json").is_file()
                else None,
                "calibration": {
                    "best_parameters": context.get("calibration_best"),
                }
                if context.get("calibration_best")
                else None,
                "outputs": outputs,
                "acceptance": goal.get("acceptance", {}),
            },
        )
        artifacts.extend(
            [folder / "base.csv", folder / "base.csv.run.json", folder / "run_settings.json"]
        )
        checks.append({"name": "基准运行数据与清单已导出", "ok": True})
    except Exception as exc:  # noqa: BLE001
        checks.append({"name": "基准运行数据与清单已导出", "ok": False, "error": str(exc)})
    passed = all(item["ok"] for item in checks)
    return _stage_record("passed" if passed else "failed", artifacts, checks=checks)


def stage_report(goal: dict, out: Path, context: dict, stages: dict) -> dict:
    from version import __version__

    folder = out / "stages/report"
    folder.mkdir(parents=True, exist_ok=True)
    facts = context.get("model_facts") or {}
    study = context.get("study") or {}
    lines = [f"# {goal['title']}"]
    if goal.get("description"):
        lines += ["", goal["description"].strip()]
    lines += [
        "",
        f"生成时间：{time.strftime('%Y-%m-%d %H:%M:%S')}  ",
        f"生成工具：vensim-skill {__version__}（goal 流程）  ",
        f"模型：`{Path(context['model_path']).name}`（{facts.get('variable_count', '?')} 个变量，SHA-256 `{str(facts.get('sha256', ''))[:16]}…`）",
        "",
        "## 阶段结果",
        "",
        "| 阶段 | 状态 | 检查 |",
        "| --- | --- | --- |",
    ]
    status_text = {"passed": "通过", "failed": "失败", "skipped": "跳过", "blocked": "受阻"}
    for name in STAGES:
        row = stages.get(name)
        if not row:
            continue
        checks = "; ".join(
            f"{'✓' if item['ok'] else '×'} {item['name']}"
            + (f" ({item.get('error')})" if item.get("error") else "")
            for item in row.get("checks", [])
        )
        lines.append(
            f"| {name} | {status_text.get(row['status'], row['status'])} | {checks or '-'} |"
        )
    lines += ["", "## 模型参数", ""]
    if facts.get("time_settings"):
        lines += ["### 时间设置", "", "| 变量 | 值 | 单位 |", "| --- | --- | --- |"]
        for key, value in facts["time_settings"].items():
            lines.append(f"| {key} | {value['value']} | {value['unit']} |")
        lines.append("")
    if facts.get("stocks"):
        lines += ["### 存量与初值", "", "| 存量 | 初值表达式 | 单位 |", "| --- | --- | --- |"]
        for key, value in facts["stocks"].items():
            lines.append(f"| {key} | {value['initial']} | {value['unit']} |")
        lines.append("")
    if facts.get("constants"):
        lines += ["### 数值常量", "", "| 常量 | 值 | 单位 |", "| --- | --- | --- |"]
        for key, value in facts["constants"].items():
            lines.append(f"| {key} | {value['value']:g} | {value['unit']} |")
        lines.append("")
    if context.get("calibration_best"):
        lines += ["## 校准结果", "", "| 参数 | 最佳值 |", "| --- | --- |"]
        for key, value in context["calibration_best"].items():
            lines.append(f"| {key} | {value:g} |")
        lines.append("")
    if study.get("figures"):
        lines += ["## 图件", ""]
        for item in study["figures"]:
            relative = Path(item["file"]).resolve().relative_to(out.resolve()).as_posix()
            lines.append(
                f"![{Path(item['file']).name}]({relative})  \n<sub>{Path(item['file']).name} · {item['width']}×{item['height']} 像素</sub>"
            )
            lines.append("")
    lines += [
        "## 文件",
        "",
        "- 模型：`stages/model/model.mdl`",
        "- 诊断：`stages/validate/diagnose.json`、`stages/validate/check.txt`、`stages/validate/visual.json`",
        "- 实验/图件：`stages/study/`",
        "- 参数与数据：`stages/export/parameters.json`、`stages/export/base.csv`、`stages/export/base.csv.run.json`",
        "- 机器可读摘要：`goal_summary.json`",
        "",
        "## 边界",
        "",
        "- 本报告由内置引擎和 PySD（如启用）生成；没有在 Vensim 中打开核对之前，不能声称已通过 Vensim 的 Check Model / Units Check。",
        "- 需要真实 Vensim 的操作手册时，在 Windows + Vensim 机器上把目标规格的 manual.procedure 交给 `manual` 命令执行并生成截图。",
        "",
    ]
    markdown = "\n".join(lines) + "\n"
    md_path = out / "report.md"
    atomic_write(md_path, markdown.encode("utf-8"))
    rows_html = []
    for name in STAGES:
        row = stages.get(name)
        if not row:
            continue
        checks_html = "<br>".join(
            f"{'✓' if item['ok'] else '×'} {_escape(item['name'])}"
            for item in row.get("checks", [])
        )
        rows_html.append(
            f"<tr><td>{_escape(name)}</td><td>{_escape(status_text.get(row['status'], row['status']))}</td>"
            f"<td>{checks_html or '-'}</td></tr>"
        )
    figs_html = []
    for item in study.get("figures", []):
        relative = Path(item["file"]).resolve().relative_to(out.resolve()).as_posix()
        figs_html.append(
            f'<figure><img src="{_escape(relative)}" alt="{_escape(Path(item["file"]).name)}">'
            f"<figcaption>{_escape(Path(item['file']).name)} · {item['width']}×{item['height']} 像素</figcaption></figure>"
        )
    html_text = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_escape(goal["title"])}</title>
<style>body{{max-width:960px;margin:32px auto;padding:0 20px;color:#1a1a1a;background:#fff;font:16px/1.65 -apple-system,'Segoe UI','PingFang SC','Microsoft YaHei',sans-serif}}
h1{{font-size:28px;border-bottom:2px solid #222;padding-bottom:8px}}h2{{font-size:22px;margin-top:32px;border-bottom:1px solid #ccc}}
table{{border-collapse:collapse;width:100%;margin:12px 0;font-size:14px}}th,td{{border:1px solid #ccc;padding:6px 10px;text-align:left}}th{{background:#f5f5f5}}
figure{{margin:16px 0}}figure img{{max-width:100%;border:1px solid #ddd}}figcaption{{font-size:13px;color:#555}}code{{background:#f2f2f2;padding:1px 4px}}</style>
</head><body>
<h1>{_escape(goal["title"])}</h1>
<p>{_escape(goal.get("description", ""))}</p>
<p class="meta">生成时间：{_escape(time.strftime("%Y-%m-%d %H:%M:%S"))} · vensim-skill {_escape(__version__)}（goal 流程）</p>
<h2>阶段结果</h2><table><tr><th>阶段</th><th>状态</th><th>检查</th></tr>{"".join(rows_html)}</table>
<h2>图件</h2>{"".join(figs_html)}
<h2>边界</h2><p>本报告由内置引擎和 PySD（如启用）生成；没有在 Vensim 中打开核对之前，不能声称已通过 Vensim 的 Check Model / Units Check。需要真实 Vensim 操作手册时，在 Windows + Vensim 机器上运行 manual 命令生成截图。</p>
</body></html>
"""
    html_path = out / "report.html"
    atomic_write(html_path, html_text.encode("utf-8"))
    return _stage_record("passed", [md_path, html_path])


def _escape(text) -> str:
    import html

    return html.escape(str(text), quote=True)


def stage_manual(goal: dict, goal_path: Path, out: Path, context: dict, invoke) -> dict:
    cfg = goal.get("manual") or {}
    if not cfg.get("enabled"):
        return _stage_record("skipped", detail={"reason": "目标规格未启用 manual 阶段"})
    import vensim_manual

    procedure_value = cfg.get("procedure")
    if not procedure_value:
        return _stage_record(
            "failed", detail={"error": "manual.enabled 为 true 但未给出 manual.procedure"}
        )
    procedure_path = _resolve(goal_path.resolve().parent, procedure_value)
    if not procedure_path.is_file():
        return _stage_record("failed", detail={"error": f"过程文件不存在: {procedure_value}"})
    info = vensim_manual.detect_installed()
    edition, candidate = vensim_manual.select_edition(
        info, cfg.get("edition"), cfg.get("vensim_exe")
    )
    reason = None
    if sys.platform != "win32":
        reason = f"非 Windows 平台（{sys.platform}）无法驱动 Vensim 窗口"
    elif edition in ("unknown", "reader"):
        reason = "未检测到可驱动的 Vensim 安装"
    if reason:
        status = "failed" if cfg.get("required") else "blocked"
        return _stage_record(
            status, detail={"reason": reason}, checks=[{"name": "真机 manual", "ok": False}]
        )
    folder = out / "stages/manual"
    folder.mkdir(parents=True, exist_ok=True)
    args = ["manual", str(procedure_path), "--output-dir", str(folder), "--edition", edition]
    if candidate and candidate.get("exe"):
        args += ["--vensim-exe", candidate["exe"]]
    result = invoke(args)
    ok = result["returncode"] == 0
    return _stage_record(
        "passed" if ok else "failed",
        [folder / "manual.md", folder / "manual.html"],
        detail={"returncode": result["returncode"], "stderr": result["stderr"][-1000:]},
        checks=[{"name": "manual 命令完成并写出手册", "ok": ok}],
    )


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------


def run_goal(
    goal_path: Path, output_dir: Path, resume: bool = False, invoke=None, log=print
) -> dict:
    goal_path = Path(goal_path)
    out = Path(output_dir)
    goal = load_goal(goal_path)
    invoke = invoke or _run_cli
    state_path = out / "goal_state.json"
    if out.exists() and state_path.exists() and not resume:
        raise GoalError(f"输出目录已有 goal 运行: {out}；用 --resume 继续或换目录")
    if out.exists() and not state_path.exists() and any(out.iterdir()):
        raise GoalError(f"输出目录非空且不是 goal 运行目录: {out}")
    out.mkdir(parents=True, exist_ok=True)
    previous = {}
    if resume and state_path.is_file():
        old = json.loads(state_path.read_text(encoding="utf-8"))
        if old.get("goal_sha256") == _sha256(goal_path):
            previous = old.get("stages", {})
    plan, context = stage_plan(goal, goal_path, out)
    stages: dict = {}
    order = list(STAGES)
    failed = False
    for name in order:
        if failed:
            stages[name] = _stage_record("skipped", detail={"reason": "前序阶段失败"})
            continue
        prev = previous.get(name)
        if (
            resume
            and prev
            and prev.get("status") == "passed"
            and all(
                Path(item).exists()
                for item in prev.get("artifacts", [])
                if item.endswith((".mdl", ".json", ".csv", ".md", ".html"))
            )
        ):
            stages[name] = prev
            log(f"[goal] {name}: 复用上次通过的结果")
            # 复用后补齐后续阶段需要的上下文
            if name == "model":
                context["model_path"] = out / "stages/model/model.mdl"
            if name == "validate":
                from vensim_manual import model_facts

                context["model_facts"] = model_facts(context["model_path"])
                diag_path = out / "stages/validate/diagnose.json"
                if diag_path.is_file():
                    context["diagnosis"] = json.loads(diag_path.read_text(encoding="utf-8"))
            if name == "calibrate":
                report_path = out / "stages/calibrate/optimization.json"
                if report_path.is_file():
                    context["calibration_best"] = (
                        json.loads(report_path.read_text(encoding="utf-8"))
                        .get("best", {})
                        .get("parameters")
                    )
            if name == "study":
                figures = [str(p) for p in sorted((out / "stages/study/figures").glob("*.png"))]
                from vensim_manual import png_dimensions

                context["study"] = {
                    "variables": list(
                        goal.get("outputs", {}).get("variables")
                        or goal.get("study", {}).get("variables")
                        or []
                    ),
                    "figures": [
                        {
                            "file": path,
                            "width": png_dimensions(Path(path))[0],
                            "height": png_dimensions(Path(path))[1],
                        }
                        for path in figures
                    ],
                }
            continue
        log(f"[goal] {name} ...")
        if name == "plan":
            stages["plan"] = _stage_record(
                "passed", [out / "stages/plan/plan.json"], detail={"stages": list(order)}
            )
        elif name == "model":
            stages["model"] = stage_model(goal, goal_path, out, context, invoke)
        elif name == "validate":
            stages["validate"], diagnosis = stage_validate(goal, out, context, invoke)
            context["diagnosis"] = diagnosis
        elif name == "calibrate":
            stages["calibrate"] = stage_calibrate(goal, goal_path, out, context, invoke)
        elif name == "study":
            stages["study"] = stage_study(goal, out, context, invoke)
        elif name == "export":
            stages["export"] = stage_export(goal, out, context, invoke)
        elif name == "report":
            stages["report"] = stage_report(goal, out, context, stages)
        elif name == "manual":
            stages["manual"] = stage_manual(goal, goal_path, out, context, invoke)
        log(f"[goal] {name}: {stages[name]['status']}")
        if stages[name]["status"] in ("failed",):
            failed = True
        if stages[name]["status"] == "blocked" and (goal.get("manual") or {}).get("required"):
            failed = True
    required_failed = any(
        row["status"] == "failed"
        for name, row in stages.items()
        if name != "manual" or (goal.get("manual") or {}).get("required")
    )
    blocked = [name for name, row in stages.items() if row["status"] == "blocked"]
    status = "failed" if required_failed else "passed"
    summary = {
        "title": goal["title"],
        "status": status,
        "goal_sha256": _sha256(goal_path),
        "blocked_optional": blocked,
        "stages": stages,
        "report_markdown": str(out / "report.md") if (out / "report.md").is_file() else None,
        "report_html": str(out / "report.html") if (out / "report.html").is_file() else None,
    }
    _write_json(state_path, summary, overwrite=True)
    _write_json(out / "goal_summary.json", summary, overwrite=True)
    return summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="skill.sh goal", description="目标驱动的完整流程：goal run goal.json"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="按目标规格跑完整条链")
    run.add_argument("goal", type=Path)
    run.add_argument("--output-dir", type=Path)
    run.add_argument("--resume", action="store_true", help="复用上次通过的阶段")
    run.add_argument("--check", action="store_true", help="只校验目标规格格式")
    args = parser.parse_args(argv)
    goal = load_goal(args.goal)
    if args.check:
        print(
            json.dumps(
                {
                    "valid": True,
                    "title": goal["title"],
                    "model_forms": [
                        key for key in ("spec", "mdl", "molecule") if key in goal["model"]
                    ],
                    "has_calibration": bool(goal.get("calibration")),
                    "has_study": bool(goal.get("study")),
                    "stages": list(STAGES),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    if args.output_dir is None:
        parser.error("--output-dir 必填（--check 只校验时可不写）")
    summary = run_goal(args.goal, args.output_dir, resume=args.resume)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
