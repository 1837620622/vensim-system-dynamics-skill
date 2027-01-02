#!/usr/bin/env python3
"""Vensim skill 命令行入口，skill.sh 与 skill.cmd 都转发到这里。"""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import os
import plistlib
import re
import shutil
import subprocess  # nosec B404 # 转交 runtime/wine-run.sh（固定脚本路径，列表参数）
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


# ---------------------------------------------------------------------------
# 统一退出码（CLI/MCP 契约，写进 references/RUNTIME_WINE.md）
#   0 成功/通过；1 检查或步骤失败；2 用法/参数/前置条件错误；3 未检测到 Vensim 或版本门控不满足；
#   4 运行时不可用（非 Windows/Wine、无 DISPLAY、无 Pillow、wine 启动失败）；5 超时；130 被信号中断。
# ---------------------------------------------------------------------------

EXIT_CODES = {
    "success": 0,
    "failed": 1,
    "usage": 2,
    "no_vensim": 3,
    "runtime_unavailable": 4,
    "timeout": 5,
    "interrupted": 130,
}

_EXIT_BY_CLASS = {
    "EditionError": EXIT_CODES["no_vensim"],
    "DriverUnavailable": EXIT_CODES["runtime_unavailable"],
    "ProcedureTimeout": EXIT_CODES["timeout"],
    "TimeoutError": EXIT_CODES["timeout"],
    "StepFailed": EXIT_CODES["failed"],
    "WindowNotFound": EXIT_CODES["failed"],
    "DriverError": EXIT_CODES["failed"],
    "ProcedureError": EXIT_CODES["usage"],
    "ValueError": EXIT_CODES["usage"],
    "RuntimeError": EXIT_CODES["usage"],
    "OSError": EXIT_CODES["usage"],
    "ImportError": EXIT_CODES["usage"],
    "TypeError": EXIT_CODES["usage"],
    "AttributeError": EXIT_CODES["usage"],
    "KeyError": EXIT_CODES["usage"],
    "JSONDecodeError": EXIT_CODES["usage"],
}


def exit_code_for_exception(exc: BaseException) -> int:
    """把异常映射到统一退出码（按类名沿 MRO 查找，不依赖懒加载模块的导入顺序）。"""
    if isinstance(exc, KeyboardInterrupt):
        return EXIT_CODES["interrupted"]
    for cls in type(exc).__mro__:
        code = _EXIT_BY_CLASS.get(cls.__name__)
        if code is not None:
            return code
    return EXIT_CODES["usage"]


def _invoke(module_main: Callable[[], int], argv: list[str], prog: str = "skill.sh") -> int:
    """以给定参数调用各模块的 main，按统一退出码把异常转成一行错误信息。

    prog 让子命令帮助的 usage 显示 ``skill.sh 命令`` 而不是脚本文件名。
    """
    old_argv = sys.argv[:]
    sys.argv = [prog, *argv]
    try:
        return int(module_main() or 0)
    except SystemExit as exc:
        return int(exc.code or 0)
    except KeyboardInterrupt:
        print("ERROR: 被中断（KeyboardInterrupt），已清理", file=sys.stderr)
        return EXIT_CODES["interrupted"]
    except Exception as exc:  # noqa: BLE001 - 统一转成退出码与一行 stderr 说明
        print(f"ERROR: {exc}", file=sys.stderr)
        return exit_code_for_exception(exc)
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


def _native_vensim(platform_name: str | None = None):
    """列出本机原生 Vensim 可执行文件；Windows 复用 vensim_editions 的检测（含 venPLE64.exe）。"""
    found = []
    target = platform_name or os.name
    if sys.platform == "darwin" and target != "nt":
        for root in (Path("/Applications"), Path.home() / "Applications"):
            for app in root.glob("*Vensim*.app"):
                info = app / "Contents/Info.plist"
                if info.is_file():
                    meta = plistlib.loads(info.read_bytes())
                    found.append(
                        {"path": str(app), "version": meta.get("CFBundleShortVersionString")}
                    )
    elif target == "nt":
        import vensim_editions

        for candidate in vensim_editions._windows_candidates():
            found.append(
                {
                    "path": candidate["exe"],
                    "source": candidate.get("source"),
                    "install_dir": candidate.get("install_dir"),
                }
            )
    return found


def runtime_report(include_vensim: bool = False) -> dict:
    """只读运行时体检（委托 runtime/probe.py）：架构、页大小、ntsync、显示、Wine/模拟器 DLL。"""
    probe_path = ROOT_DIR / "runtime" / "probe.py"
    if not probe_path.is_file():
        return {"error": f"缺少 {probe_path}"}
    try:
        spec = importlib.util.spec_from_file_location("vensim_runtime_probe", probe_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.probe_runtime(include_vensim=include_vensim)
    except Exception as exc:  # noqa: BLE001 - 体检失败不应阻断 doctor
        return {"error": f"{type(exc).__name__}: {exc}"}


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
        "runtime": runtime_report(),
    }


# ---------------------------------------------------------------------------
# runtime：跨架构运行时体检 / 冒烟 / BYO 安装清单
# ---------------------------------------------------------------------------


def _runtime_module():
    probe_path = ROOT_DIR / "runtime" / "probe.py"
    if not probe_path.is_file():
        raise RuntimeError(f"缺少运行时探测脚本: {probe_path}")
    spec = importlib.util.spec_from_file_location("vensim_runtime_probe", probe_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _runtime_cmd(argv: list[str]) -> int:
    """skill.sh runtime probe|check|install-plan。"""
    sub = (argv[0] if argv else "probe").lower()
    rest = argv[1:] if argv else []
    if sub == "probe":
        return int(_runtime_module().main(["--probe", *rest]) or 0)
    if sub == "install-plan":
        return int(_runtime_module().main(["--install-plan", *rest]) or 0)
    if sub == "check":
        script = ROOT_DIR / "runtime" / "wine-run.sh"
        bash = shutil.which("bash")
        if os.name == "nt" or not script.is_file() or not bash:
            report = {
                "ok": False,
                "reason": (
                    "runtime check（Wine + Xvfb 冒烟）只在 Linux/macOS 上有意义；"
                    "Windows 上直接运行 vensim-selftest"
                ),
                "exit_code": EXIT_CODES["runtime_unavailable"],
            }
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return EXIT_CODES["runtime_unavailable"]
        result = subprocess.run(  # nosec B603 # 绝对路径 + 列表参数
            [bash, str(script), "--check", *rest], check=False
        )
        return int(result.returncode)
    print(f"ERROR: 未知 runtime 子命令 {sub}，可用：probe、check、install-plan", file=sys.stderr)
    return EXIT_CODES["usage"]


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

跨架构运行时（x86_64 / ARM64、Wine）
  runtime probe [--compact]           探测架构/页大小/ntsync/显示/Wine 与模拟器 DLL，给出推荐与回落链
  runtime check [--json]              无头冒烟：Xvfb + wineserver -p + Wine 与 Windows Python 探测
  runtime install-plan                打印 BYO 安装清单（官方 URL、大小、SHA-256；仓库不带闭源二进制）

目标驱动流程
  goal run goal.json --output-dir results/goal [--resume] [--check]   （别名 vensim-goal）
                                      按目标规格跑完整条链：建模型→诊断/检验→校准→情景/图表→导出→报告（可选真机手册）

各命令加 --help 查看完整参数；--version 显示版本。排版只改草图坐标与连线形状，不改方程。
build、cld 有箭头缺极性时退出码为 1，与 check --strict 一致。
vensim-info / capture / manual / vensim-selftest 的 stdout 只输出一个 JSON 对象（进度日志走 stderr），
可用 --out-json 落盘、--quiet 静音、manual/selftest 用 --timeout 控制整体超时。
统一退出码：0 成功/通过；1 检查或步骤失败；2 用法/参数/前置条件错误；3 未检测到 Vensim 或版本门控不满足；
4 运行时不可用（非 Windows/Wine、无 DISPLAY、无 Pillow、wine 启动失败）；5 超时；130 被信号中断。
环境变量 VENSIM_SKILL_WORKERS 并行进程数，VENSIM_SKILL_LAYOUT_SECONDS 单个视图排版时间上限（秒），
VENSIM_SKILL_DRIVE_SETTLE 窗口驱动动作后的固定等待（秒，默认 0.25）。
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
    if cmd == "runtime":
        return _invoke(lambda: _runtime_cmd(rest), rest, "skill.sh runtime")
    if cmd in {"goal", "vensim-goal"}:
        import goal

        return _invoke(goal.main, rest, f"skill.sh {cmd}")
    print(f"ERROR: 未知命令 {cmd}，运行 --help 查看用法", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
