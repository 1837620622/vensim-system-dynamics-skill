#!/usr/bin/env python3
"""Vensim skill 命令行入口，skill.sh 与 skill.cmd 都转发到这里。"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import plistlib
import re
import sys
from collections.abc import Callable
from pathlib import Path

if sys.version_info < (3, 10):  # noqa: UP036 - 旧解释器上给出可读的报错
    raise SystemExit("ERROR: Vensim skill 需要 Python 3.10 或更新版本")
sys.dont_write_bytecode = True

TOOLS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TOOLS_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import console  # noqa: E402
import model_builder  # noqa: E402
import vensim_autolayout  # noqa: E402
import vensim_engine  # noqa: E402
from version import __version__  # noqa: E402

# ---------------------------------------------------------------------------
# 子命令转发
# ---------------------------------------------------------------------------


def _default_output(model: str, suffix: str) -> str:
    path = Path(model)
    return str(path.with_name(f"{path.stem}{suffix}"))


def _has_option(args: list[str], option: str) -> bool:
    """argparse 接受唯一前缀（--out、--outp），按前缀判断，避免默认值覆盖用户的输出。"""
    for arg in args:
        head = arg.lower().split("=", 1)[0]
        if len(head) > 2 and head.startswith("--") and option.startswith(head):
            return True
    return False


def _invoke(module_main: Callable[[], int], argv: list[str], prog: str = "skill.sh") -> int:
    """以给定参数调用各模块的 main，把常见异常转成一行错误信息。

    prog 让子命令帮助的 usage 显示 ``skill.sh 命令`` 而不是脚本文件名。
    """
    old_argv = sys.argv[:]
    sys.argv = [prog, *argv]
    try:
        return int(module_main() or 0)
    except SystemExit as exc:
        return int(exc.code or 0)
    except (
        ValueError,
        RuntimeError,
        OSError,
        ImportError,
        TypeError,
        AttributeError,
        KeyError,
        json.JSONDecodeError,
    ) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    finally:
        sys.argv = old_argv


# ---------------------------------------------------------------------------
# doctor：解释器、可选包、原生 Vensim 与绘图字体
# ---------------------------------------------------------------------------


def dependency_constraints():
    """把已安装版本与 requirements/constraints.txt 的下限逐项比较。"""
    rows = []
    text = (ROOT_DIR / "requirements/constraints.txt").read_text(encoding="utf-8")
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(r"([\w.-]+)>=(\d+(?:\.\d+)*)(?:,<(\d+(?:\.\d+)*))?", line.strip())
        if not match:
            raise ValueError(f"无法识别的依赖约束: {line}")
        name, minimum, maximum = match.groups()
        try:
            installed = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            installed = None
        row = {"package": name, "required": line.strip(), "installed": installed}
        if installed is None:
            row["status"] = "not_installed"
            rows.append(row)
            continue
        # 只比较纯数字版本；rc、dev 等预发布版本标记为需人工查看
        release = re.fullmatch(r"(\d+(?:\.\d+)*)(?:\.post\d+)?(?:\+[\w.-]+)?", installed)
        if release is None:
            row["status"] = "version_needs_review"
            rows.append(row)
            continue
        parts = [tuple(map(int, v.split("."))) for v in (release[1], minimum, maximum or "") if v]
        width = max(len(p) for p in parts)
        value, lower, *upper = (p + (0,) * (width - len(p)) for p in parts)
        valid = value >= lower and (not upper or value < upper[0])
        row["status"] = "satisfies_constraints" if valid else "upgrade_required"
        rows.append(row)
    return rows


def _native_vensim():
    found = []
    if sys.platform == "darwin":
        for root in (Path("/Applications"), Path.home() / "Applications"):
            for app in root.glob("*Vensim*.app"):
                info = app / "Contents/Info.plist"
                if info.is_file():
                    meta = plistlib.loads(info.read_bytes())
                    found.append(
                        {"path": str(app), "version": meta.get("CFBundleShortVersionString")}
                    )
    elif os.name == "nt":
        for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
            if root:
                found.extend({"path": str(p)} for p in Path(root).glob("Vensim*/vensim*.exe"))
    return found


def doctor_report():
    packages = {}
    for name in ("matplotlib", "pysd", "scipy", "networkx"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    fonts = {"status": "未安装 matplotlib，跳过字体检查"}
    if packages["matplotlib"]:
        import font_support

        probe = "中文变量存量流率时间−–±%0123456789"
        try:
            families, missing, info = font_support.resolve_font_families(probe)
            fonts = {
                "status": "ok" if not missing else "缺字",
                "families": families,
                "font_source": info["font_source"],
                "bundled_font": info["bundled_font"],
                "fallback_chain": info["fallback_chain"],
                "missing_chars": missing,
            }
            if info["bundled_font"]:
                fonts["bundled_font_bytes"] = font_support.BUNDLED_FONT_FILE.stat().st_size
        except (RuntimeError, ValueError) as exc:
            fonts = {"status": "缺字", "detail": str(exc)}
    return {
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "optional_packages": packages,
        "dependency_constraints": dependency_constraints(),
        "native_vensim": _native_vensim(),
        "plot_fonts": fonts,
    }


# ---------------------------------------------------------------------------
# crosscheck：内置 Euler 与 PySD 逐点比较
# ---------------------------------------------------------------------------


def _crosscheck() -> int:
    from mdl_document import atomic_write, preflight_outputs
    from simulation_runner import compare_backends, parse_overrides

    parser = argparse.ArgumentParser(description="逐点比较内置 Euler 与 PySD")
    parser.add_argument("model", type=Path)
    parser.add_argument("--var", action="append", required=True, dest="variables")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--set", action="append", default=[], dest="overrides")
    parser.add_argument("--time-step", type=float)
    parser.add_argument("--final-time", type=float)
    parser.add_argument("--saveper", type=float)
    parser.add_argument("--tolerance", type=float, default=1e-10)
    args = parser.parse_args()
    preflight_outputs([args.output], [args.model])
    report = compare_backends(
        args.model,
        args.variables,
        params=parse_overrides(args.overrides),
        time_step=args.time_step,
        final_time=args.final_time,
        saveper=args.saveper,
        tolerance=args.tolerance,
    )
    text = json.dumps(report, ensure_ascii=False, indent=2)
    atomic_write(args.output, (text + "\n").encode("utf-8"))
    print(text)
    return 0 if report["pass"] else 1


# ---------------------------------------------------------------------------
# 帮助与分发
# ---------------------------------------------------------------------------

HELP = """Vensim System Dynamics Skill
用法: ./skill.sh <命令> [参数]   Windows: skill.cmd <命令> [参数]

建模与排版
  doctor                              检查 Python、可选包、原生 Vensim 与字体
  build spec.json --output m.mdl      按存量、流向和方程生成 MDL（默认 natural 排版）
  cld spec.json --output m_cld.mdl    子系统因果回路图（每个视图一张）和总体因果回路图
  inspect | audit | check m.mdl       列对象、查草图引用、查方程与时间设置
  units m.mdl                         列出缺失单位（不做量纲推导）
  fix m.mdl --output fixed.mdl        按显式选项修复，见 fix --help
  feedback m.mdl [--spec model.json]  核对箭头正负与指定回路的 R/B
  fix m.mdl --apply-polarity --output signed.mdl
                                      已有模型给未标号箭头补写推得出的 +/-
  layout m.mdl --output out.mdl [--mode auto|natural|refine|preserve]（默认 auto）
         [--config layout.json] [--style monochrome|native-blue|preserve]
         [--arrow-encoding polyline|arc]（默认 polyline，兼容 Vensim 11 默认草图渲染器）
         [--split-shadows] [--preview p.html]
  visual m.mdl [--strict]             交叉、穿字、重叠、过短箭头与 <Time> 预留区检查
  preview m.mdl --output p.html|.svg|.png [--size 4k] [--view 名称]
                                      草图预览；PNG 按 MDL 几何渲染，可出 1080p/2k/4k

诊断与质量
  diagnose m.mdl [--output report.json] [--dt-check] [--strict]
                                      静态/单位/极性/草图/数值/步长诊断（debug 同义），逐条给修复建议
  crosscheck m.mdl --var 变量 --output check.json   内置 Euler 与 PySD 逐点比较

仿真与图表
  simulate m.mdl [--var 变量] [--output r.csv|.json] [--format csv|json] [--long]
         [--size 1080p|2k|4k|宽x高] [--style default|plain|report] [--dpi 300]
  graph m.mdl --var 变量 --output r.png [--size 4k] [--style report]
  compare base.mdl --scenario policy.mdl --var 变量 --output c.png
  plot-data series.csv --output r.png [--plot-style lines|band|phase|grid] [--x-var 变量]
  vensim-script m.mdl --spec scenarios.json [--var 变量] --output-dir dss [--vensim-11] [--headless]
                                      生成 .cin/.vgd/.cmd，在 Vensim DSS 里出原生结果图；11.1 可加
                                      SPECIAL>CONTINUEONERROR|2 与 -headless 批处理说明
  experiment m.mdl --spec experiment.json --output-dir results [--plot figures/runs.png --size 4k]
  convergence m.mdl --var 变量 --output convergence.json
  calibrate m.mdl --spec calibration.json --data observed.csv --output-dir fit
  optimize m.mdl --spec policy.json --output-dir policy

Vensim 真机与手册（Windows）
  vensim-info [--edition ple|ple+|pro|dss]    检测本机 Vensim 安装、版本与功能矩阵/门控
  capture --output shot.png [--window Vensim] 截取当前 Vensim 窗口为无损 PNG
  manual procedure.json --output-dir out [--check]
                                      按过程文件逐步驱动 Vensim、截图并生成 manual.md/html/json
  vensim-selftest --output-dir out     真机自检：打开示例→Check→Units→仿真→截图→小手册

目标驱动流程
  goal run goal.json --output-dir results/goal [--resume] [--check]   （别名 vensim-goal）
                                      按目标规格跑完整条链：建模型→诊断/检验→校准→情景/图表→导出→报告（可选真机手册）

各命令加 --help 查看完整参数；--version 显示版本。排版只改草图坐标与连线形状，不改方程。
build、cld 有箭头缺极性时退出码为 1，与 check --strict 一致。
环境变量 VENSIM_SKILL_WORKERS 并行进程数，VENSIM_SKILL_LAYOUT_SECONDS 单个视图排版时间上限（秒）。
源码公开（source-available），商业使用须付费授权（chuankangkk1@gmail.com 或 GitHub 1837620622）。作者 传康KK（万能程序员）。"""


def main(argv: list[str] | None = None) -> int:
    console.configure_stdio()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0].lower() in {"help", "-h", "--help"}:
        print(HELP)
        return 0
    if args[0].lower() in {"--version", "-v", "version"}:
        print(f"vensim-system-dynamics-skill {__version__}")
        return 0
    cmd, rest = args[0].lower(), args[1:]
    args[0] = cmd

    if cmd == "doctor":
        print(json.dumps(doctor_report(), ensure_ascii=False, indent=2))
        return 0
    if cmd == "build":
        return _invoke(model_builder.main, rest, "skill.sh build")
    if cmd == "cld":
        from cld_builder import main as cld_main

        return _invoke(cld_main, rest, "skill.sh cld")
    if cmd in {"inspect", "audit", "visual", "preview", "layout"}:
        if cmd == "layout" and rest and not _has_option(args, "--output"):
            args.extend(["--output", _default_output(rest[0], "_layout.mdl")])
        return _invoke(vensim_autolayout.main, args)
    if cmd in {"simulate", "graph"} and rest and not _has_option(args, "--output"):
        args.extend(
            [
                "--output",
                _default_output(rest[0], "_sim.csv" if cmd == "simulate" else "_graph.png"),
            ]
        )
    if cmd in {"simulate", "graph", "compare", "units", "check", "fix"}:
        return _invoke(vensim_engine.main, args)
    if cmd == "feedback":
        from feedback_audit import main as feedback_main

        return _invoke(feedback_main, rest, "skill.sh feedback")
    if cmd in {"experiment", "convergence"}:
        import experiments

        return _invoke(experiments.main, args)
    if cmd in {"calibrate", "optimize"}:
        from optimization import main as optimization_main

        return _invoke(optimization_main, args)
    if cmd == "plot-data":
        from result_plotting import main as plot_main

        return _invoke(plot_main, rest, "skill.sh plot-data")
    if cmd == "vensim-script":
        from vensim_dss import main as dss_main

        return _invoke(dss_main, rest, "skill.sh vensim-script")
    if cmd == "crosscheck":
        return _invoke(_crosscheck, rest, "skill.sh crosscheck")
    if cmd in {"diagnose", "debug"}:
        import diagnose

        return _invoke(diagnose.main, rest, f"skill.sh {cmd}")
    if cmd == "vensim-info":
        import vensim_manual

        return _invoke(vensim_manual.main_info, rest, "skill.sh vensim-info")
    if cmd == "capture":
        import vensim_manual

        return _invoke(vensim_manual.main_capture, rest, "skill.sh capture")
    if cmd == "manual":
        import vensim_manual

        return _invoke(vensim_manual.main_manual, rest, "skill.sh manual")
    if cmd == "vensim-selftest":
        import vensim_manual

        return _invoke(vensim_manual.main_selftest, rest, "skill.sh vensim-selftest")
    if cmd in {"goal", "vensim-goal"}:
        import goal

        return _invoke(goal.main, rest, f"skill.sh {cmd}")
    print(f"ERROR: 未知命令 {cmd}，运行 --help 查看用法", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
