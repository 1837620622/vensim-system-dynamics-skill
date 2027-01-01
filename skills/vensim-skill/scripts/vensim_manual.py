"""按过程文件（procedure JSON）驱动真实 Vensim 软件逐步操作，逐步截图并生成操作手册。

命令：

    vensim-info [--edition ...] [--vensim-exe ...]      检测本机 Vensim 版本/版本类型与功能门控
    capture --output shot.png [--window Vensim]          截取一个 Vensim 窗口（Windows）
    manual procedure.json --output-dir out [--check]     按步骤驱动 Vensim、截图并生成 manual.md/html/json
    vensim-selftest --output-dir out                     真机自检：打开自带示例、Check、Units、仿真、截图、小手册

边界：真实窗口驱动只在 Windows 上可用（vensim_driver.WindowsDriver，ctypes + Pillow）；
本仓库的测试环境没有 Vensim 与 Windows 桌面，真机路径未在本仓库执行过，首次使用请运行
`vensim-selftest` 逐项核对。非 Windows 平台运行 manual/capture/vensim-selftest 会报明确错误，
`manual --check`、`vensim-info` 可以在任何平台做静态校验与门控检查。
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import struct
import sys
import time
from pathlib import Path

from mdl_document import MdlDocument, atomic_write, preflight_outputs
from vensim_driver import StepFailed
from vensim_editions import (
    CHECKED,
    EDITION_NAMES,
    FEATURES,
    SOURCES,
    EditionError,
    describe_missing,
    detect_installed,
    format_info,
    missing_features,
    require_min_edition,
    select_edition,
)
from vensim_engine import parse_equations

SKILL_ROOT = Path(__file__).resolve().parents[1]
PROCEDURE_DIR = SKILL_ROOT / "assets/procedures"

ACTION_KEYS = {
    "launch": {"type", "exe", "args", "window", "timeout"},
    "open_model": {"type", "path", "window", "timeout"},
    "hotkey": {"type", "keys"},
    "type": {"type", "text"},
    "click": {"type", "window", "button"},
    "wait_window": {"type", "window", "timeout"},
    "wait_seconds": {"type", "seconds"},
    "screenshot": {"type", "window"},
    "check_model": {"type", "window"},
    "units_check": {"type", "window"},
    "run_simulation": {"type", "window"},
    "simulation_setup": {"type", "window"},
    "switch_view": {"type", "direction"},
    "command_script": {"type", "path", "window", "timeout"},
    "dismiss": {"type", "button", "window", "timeout", "optional"},
    "click_at": {"type", "x", "y"},
    "quit": {"type", "window"},
}
# 每类动作执行后的默认等待（秒）
ACTION_SETTLE = {
    "launch": 1.5,
    "open_model": 1.5,
    "hotkey": 0.4,
    "type": 0.3,
    "click": 0.8,
    "wait_window": 0.3,
    "wait_seconds": 0.0,
    "screenshot": 0.0,
    "check_model": 1.5,
    "units_check": 1.5,
    "run_simulation": 2.5,
    "simulation_setup": 0.8,
    "switch_view": 0.6,
    "command_script": 3.0,
    "dismiss": 0.8,
    "click_at": 1.0,
    "quit": 0.8,
}
STEP_KEYS = {
    "id",
    "title",
    "instruction",
    "expect",
    "action",
    "requires",
    "screenshot",
    "settle_seconds",
    "window",
    "notes",
}
PROCEDURE_KEYS = {
    "schema",
    "title",
    "subtitle",
    "author",
    "description",
    "model",
    "requires",
    "edition_required",
    "steps",
    "notes",
    "variables",
}
ACTION_TEXT = {
    "launch": "启动 Vensim",
    "open_model": "打开模型",
    "hotkey": "按下快捷键",
    "type": "输入文字",
    "click": "点击按钮",
    "wait_window": "等待窗口出现",
    "wait_seconds": "等待",
    "screenshot": "截图",
    "check_model": "Model > Check Model（Ctrl+T）",
    "units_check": "Model > Units Check（Ctrl+U）",
    "run_simulation": "Simulate（Ctrl+R）",
    "simulation_setup": "进入 Simulation Setup（Ctrl+E）",
    "switch_view": "切换视图",
    "command_script": "打开并运行命令脚本（仅 Vensim DSS）",
    "dismiss": "处理对话框（点击按钮）",
    "click_at": "在屏幕坐标单击",
    "quit": "退出 Vensim",
}


class ProcedureError(ValueError):
    """过程文件不符合格式。"""


# ---------------------------------------------------------------------------
# 过程文件校验
# ---------------------------------------------------------------------------


def validate_procedure(data: dict, source: str = "procedure") -> dict:
    if not isinstance(data, dict):
        raise ProcedureError(f"{source}: 顶层必须是 JSON 对象")
    unknown = set(data) - PROCEDURE_KEYS
    if unknown:
        raise ProcedureError(f"{source}: 未知字段 {sorted(unknown)}")
    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ProcedureError(f"{source}: 缺少 title")
    edition_required = data.get("edition_required")
    if edition_required is not None and edition_required not in {
        "ple",
        "ple+",
        "pro",
        "dss",
    }:
        raise ProcedureError(f"{source}: edition_required 只能是 ple、ple+、pro 或 dss")
    procedure_requires = data.get("requires", [])
    _validate_requires(procedure_requires, f"{source}.requires")
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ProcedureError(f"{source}: steps 必须是非空列表")
    normalized_steps = []
    seen_ids = set()
    all_requires = list(procedure_requires)
    for index, step in enumerate(steps, 1):
        if not isinstance(step, dict):
            raise ProcedureError(f"{source}: 第 {index} 步必须是对象")
        unknown = set(step) - STEP_KEYS
        if unknown:
            raise ProcedureError(f"{source}: 第 {index} 步含未知字段 {sorted(unknown)}")
        action = step.get("action")
        if not isinstance(action, dict) or "type" not in action:
            raise ProcedureError(f"{source}: 第 {index} 步缺少 action.type")
        kind = action["type"]
        if kind not in ACTION_KEYS:
            raise ProcedureError(f"{source}: 第 {index} 步动作类型未知: {kind}")
        extra = set(action) - ACTION_KEYS[kind]
        if extra:
            raise ProcedureError(f"{source}: 第 {index} 步 {kind} 含多余参数 {sorted(extra)}")
        _check_action_params(action, f"{source}: 第 {index} 步")
        step_requires = step.get("requires", [])
        _validate_requires(step_requires, f"{source}: 第 {index} 步 requires")
        all_requires.extend(step_requires)
        settle = step.get("settle_seconds")
        if settle is not None and (
            isinstance(settle, bool) or not isinstance(settle, (int, float)) or settle < 0
        ):
            raise ProcedureError(f"{source}: 第 {index} 步 settle_seconds 必须是非负数")
        if "screenshot" in step and not isinstance(step["screenshot"], bool):
            raise ProcedureError(f"{source}: 第 {index} 步 screenshot 必须是布尔值")
        step_id = step.get("id") or f"{index:02d}"
        if not isinstance(step_id, str) or not step_id.strip():
            raise ProcedureError(f"{source}: 第 {index} 步 id 必须是非空字符串")
        if step_id in seen_ids:
            raise ProcedureError(f"{source}: 步骤 id 重复: {step_id}")
        seen_ids.add(step_id)
        normalized_steps.append(
            {
                **step,
                "id": step_id,
                "title": step.get("title") or ACTION_TEXT[kind],
                "instruction": step.get("instruction", ""),
                "expect": step.get("expect", ""),
                "requires": list(step_requires),
                "index": index,
                "action": action,
            }
        )
    return {
        **data,
        "title": title,
        "subtitle": data.get("subtitle", ""),
        "author": data.get("author", ""),
        "steps": normalized_steps,
        "requires": sorted(set(all_requires)),
    }


def _validate_requires(items, where):
    if not isinstance(items, list) or any(not isinstance(item, str) for item in items):
        raise ProcedureError(f"{where}: requires 必须是字符串列表")
    unknown = [item for item in items if item not in FEATURES]
    if unknown:
        raise ProcedureError(f"{where}: 未知功能 {unknown}，可用功能见 VENSIM_EDITIONS.md")


def _check_action_params(action: dict, where: str) -> None:
    kind = action["type"]
    if (
        kind == "launch"
        and "args" in action
        and (
            not isinstance(action["args"], list)
            or any(not isinstance(a, str) for a in action["args"])
        )
    ):
        raise ProcedureError(f"{where}: launch.args 必须是字符串列表")
    if kind == "hotkey" and (not isinstance(action.get("keys"), str) or not action["keys"].strip()):
        raise ProcedureError(f"{where}: hotkey 需要 keys（如 ctrl+o）")
    if kind == "type" and not isinstance(action.get("text"), str):
        raise ProcedureError(f"{where}: type 需要 text 字符串")
    if kind == "open_model" and not isinstance(action.get("path"), str):
        raise ProcedureError(f"{where}: open_model 需要 path")
    if kind == "command_script" and not isinstance(action.get("path"), str):
        raise ProcedureError(f"{where}: command_script 需要 path")
    if kind == "click" and (
        not isinstance(action.get("window"), str) or not isinstance(action.get("button"), str)
    ):
        raise ProcedureError(f"{where}: click 需要 window 与 button")
    if kind == "wait_seconds" and (
        isinstance(action.get("seconds"), bool)
        or not isinstance(action.get("seconds"), (int, float))
        or action["seconds"] < 0
    ):
        raise ProcedureError(f"{where}: wait_seconds 需要非负的 seconds")
    if kind == "switch_view" and action.get("direction") not in {"next", "prev"}:
        raise ProcedureError(f"{where}: switch_view.direction 只能是 next 或 prev")
    if kind == "dismiss":
        if not isinstance(action.get("button"), str) or not action["button"].strip():
            raise ProcedureError(f"{where}: dismiss 需要 button（按钮文字，如 No、Close、OK）")
        if "window" in action and not isinstance(action["window"], str):
            raise ProcedureError(f"{where}: dismiss.window 必须是正则字符串")
        if "optional" in action and not isinstance(action["optional"], bool):
            raise ProcedureError(f"{where}: dismiss.optional 必须是布尔值")
    if kind == "click_at":
        for key in ("x", "y"):
            value = action.get(key)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ProcedureError(f"{where}: click_at 需要整数 {key}（屏幕像素坐标）")
    if kind in {"wait_window", "open_model", "launch", "command_script", "click", "dismiss"} and (
        "timeout" in action
        and (
            isinstance(action["timeout"], bool)
            or not isinstance(action["timeout"], (int, float))
            or action["timeout"] <= 0
        )
    ):
        raise ProcedureError(f"{where}: timeout 必须是正数")


def load_procedure(path: Path) -> dict:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ProcedureError(f"过程文件不是有效 JSON: {exc}") from exc
    return validate_procedure(data, str(path))


def check_procedure_edition(procedure: dict, edition: str) -> list[str]:
    """返回门控问题列表；空列表表示该版本可以执行整个过程。"""
    problems = []
    if procedure.get("edition_required"):
        try:
            require_min_edition(edition, procedure["edition_required"])
        except EditionError as exc:
            problems.append(str(exc))
    missing = missing_features(edition, procedure.get("requires", []))
    if missing:
        problems.append(describe_missing(edition, missing))
    return problems


# ---------------------------------------------------------------------------
# PNG 尺寸读回（不依赖 Pillow）
# ---------------------------------------------------------------------------


def png_dimensions(path: Path) -> tuple[int, int]:
    data = Path(path).read_bytes()
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ProcedureError(f"不是有效的 PNG 文件: {path}")
    width, height = struct.unpack(">II", data[16:24])
    return int(width), int(height)


def _screenshot_quality(path: Path):
    """有 Pillow 时检查截图是否全黑/全同色；没有时返回 None（未检查）。"""
    try:
        from vensim_driver import image_is_uniform
    except ImportError:  # pragma: no cover
        return None
    try:
        usable, message = image_is_uniform(path)
    except Exception:  # noqa: BLE001 - Pillow 未安装
        return None
    return {"usable": bool(usable), "message": message}


# ---------------------------------------------------------------------------
# 执行动作
# ---------------------------------------------------------------------------


def _resolve(base_dir: Path, value: str) -> Path:
    """相对路径先看过程文件所在目录，不存在时再看 skill 根目录（仓库自带示例/模板）。"""
    path = Path(value)
    if path.is_absolute():
        return path
    first = base_dir / path
    if first.exists():
        return first
    second = SKILL_ROOT / path
    if second.exists():
        return second
    return first


def execute_action(driver, action: dict, state: dict, base_dir: Path) -> str:
    """执行一个动作并返回给手册看的“动作说明”。"""
    kind = action["type"]
    window = action.get("window", "Vensim")
    if kind == "launch":
        exe = action.get("exe") or state.get("exe")
        if not exe:
            raise ProcedureError(
                "launch 步骤没有可用的 Vensim 可执行文件（用 vensim-info 检测或 --vensim-exe 指定）"
            )
        args = []
        for item in action.get("args", []):
            text = str(item)
            if "{model}" in text:
                model = state.get("model_path")
                if not model:
                    raise ProcedureError("launch.args 使用了 {model}，但没有模型路径")
                text = text.replace("{model}", str(model))
            args.append(text)
        driver.launch(str(exe), args)
        state["window"] = driver.wait_window(window, timeout=float(action.get("timeout", 45.0)))
        return f"启动 `{Path(exe).name}`" + (f"，参数 {args}" if args else "")
    if kind == "wait_seconds":
        driver.wait(float(action["seconds"]))
        return f"等待 {action['seconds']:g} 秒"
    if kind == "screenshot":
        return "截取当前窗口"
    if kind == "dismiss":
        timeout = float(action.get("timeout", 10.0))
        result = driver.dismiss_dialog(action["button"], action.get("window"), timeout)
        if result is None:
            if action.get("optional"):
                return f"未出现含「{action['button']}」按钮的对话框（可选步骤，跳过）"
            raise StepFailed(f"等待含「{action['button']}」按钮的对话框超时（{timeout:g} 秒）")
        state["dialog_window"] = result.get("hwnd")
        state.setdefault("dismissed", []).append(result)
        return f"对话框「{result.get('title', '')}」点击「{action['button']}」"
    if kind == "click_at":
        driver.click_at(int(action["x"]), int(action["y"]))
        return f"在屏幕坐标 ({action['x']}, {action['y']}) 单击"
    if kind == "wait_window":
        state["window"] = driver.wait_window(window, timeout=float(action.get("timeout", 30.0)))
        return f"等待窗口标题匹配 `{window}`"
    if state.get("window") is None:
        state["window"] = driver.wait_window(window, timeout=float(action.get("timeout", 10.0)))
    driver.focus(state["window"])
    if kind == "open_model":
        path = _resolve(base_dir, action["path"])
        driver.hotkey("ctrl+o")
        driver.wait(0.8)
        driver.type_text(str(path))
        driver.hotkey("enter")
        driver.wait(0.8)
        state["window"] = driver.wait_window(window, timeout=float(action.get("timeout", 25.0)))
        return f"Ctrl+O 打开模型 `{path}`"
    if kind == "hotkey":
        driver.hotkey(action["keys"])
        return f"快捷键 `{action['keys']}`"
    if kind == "type":
        driver.type_text(action["text"])
        return f"输入 `{action['text']}`"
    if kind == "click":
        driver.click_button(action["window"], action["button"])
        return f"点击窗口 /{action['window']}/ 的按钮 “{action['button']}”"
    if kind == "check_model":
        driver.hotkey("ctrl+t")
        driver.wait(0.4)
        return "Ctrl+T 执行 Model > Check Model"
    if kind == "units_check":
        driver.hotkey("ctrl+u")
        driver.wait(0.4)
        return "Ctrl+U 执行 Model > Units Check"
    if kind == "simulation_setup":
        driver.hotkey("ctrl+e")
        return "Ctrl+E 进入 Simulation Setup（可修改常量/查找表）"
    if kind == "run_simulation":
        driver.hotkey("ctrl+r")
        return "Ctrl+R 运行仿真（工具栏 Run 的快捷键）"
    if kind == "switch_view":
        driver.hotkey("pagedown" if action["direction"] == "next" else "pageup")
        return f"Page {'Down' if action['direction'] == 'next' else 'Up'} 切换视图"
    if kind == "command_script":
        path = _resolve(base_dir, action["path"])
        if not path.is_file():
            raise ProcedureError(f"命令脚本不存在: {path}")
        driver.hotkey("ctrl+o")
        driver.wait(0.8)
        driver.type_text(str(path))
        driver.hotkey("enter")
        driver.wait(1.0)
        state["window"] = driver.wait_window(window, timeout=float(action.get("timeout", 30.0)))
        return f"打开并运行命令脚本 `{path}`（Vensim DSS）"
    if kind == "quit":
        driver.hotkey("alt+f4")
        driver.wait(0.5)
        state["window"] = None
        return "Alt+F4 退出 Vensim"
    raise ProcedureError(f"未实现的动作: {kind}")


# ---------------------------------------------------------------------------
# 模型参数与运行环境
# ---------------------------------------------------------------------------


def model_facts(model_path: Path | None) -> dict:
    if model_path is None:
        return {}
    model_path = Path(model_path)
    document = MdlDocument.read(model_path)
    equations = parse_equations(document.semantic_text, expand=False)
    constants, stocks, controls = {}, {}, {}
    for name, eq in equations.items():
        if name in {"INITIAL TIME", "FINAL TIME", "TIME STEP", "SAVEPER"}:
            controls[name] = {"value": eq.rhs, "unit": eq.unit or ""}
            continue
        if eq.is_lookup:
            continue
        if eq.integ_flow is not None:
            stocks[name] = {"initial": eq.integ_init_expr, "unit": eq.unit or ""}
            continue
        try:
            value = float(eq.rhs)
        except (TypeError, ValueError):
            continue
        constants[name] = {"value": value, "unit": eq.unit or ""}
    return {
        "path": str(model_path),
        "sha256": hashlib.sha256(document.raw).hexdigest(),
        "variable_count": len(equations),
        "time_settings": controls,
        "stocks": stocks,
        "constants": constants,
    }


def _environment(edition: str, candidate: dict | None, exe: str | None) -> dict:
    from version import __version__

    vensim = {"edition": edition, "edition_name": EDITION_NAMES.get(edition, edition)}
    if candidate:
        vensim.update(
            {
                "exe": candidate.get("exe"),
                "version": candidate.get("version"),
                "install_dir": candidate.get("install_dir"),
            }
        )
    elif exe:
        vensim["exe"] = exe
    return {
        "skill_version": __version__,
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "vensim": vensim,
        "official_sources": SOURCES,
        "checked": CHECKED,
    }


# ---------------------------------------------------------------------------
# 手册组装
# ---------------------------------------------------------------------------


def _anchor(title: str, index: int) -> str:
    slug = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", str(title)).strip("-").lower()
    return f"{index:02d}-{slug}" if slug else f"{index:02d}"


def render_markdown(manual: dict) -> str:
    env = manual["environment"]
    vensim = env["vensim"]
    lines = [f"# {manual['title']}"]
    if manual.get("subtitle"):
        lines.append(f"\n{manual['subtitle']}")
    lines.append("")
    if manual.get("author"):
        lines.append(f"作者：{manual['author']}  ")
    lines.append(f"生成时间：{env['generated_at']}  ")
    vensim_line = vensim.get("edition_name", vensim.get("edition", "未指定"))
    if vensim.get("version"):
        vensim_line += f" {vensim['version']}"
    if vensim.get("exe"):
        vensim_line += f"（`{vensim['exe']}`）"
    lines.append(f"Vensim：{vensim_line}  ")
    lines.append(f"生成工具：vensim-skill {env['skill_version']}  ")
    if manual.get("model"):
        model = manual["model"]
        lines.append(
            f"模型：`{Path(model['path']).name}`（{model['variable_count']} 个变量，"
            f"SHA-256 `{model['sha256'][:16]}…`）  "
        )
    lines.append("")
    if manual.get("description"):
        lines.append(manual["description"].strip())
        lines.append("")
    lines.append(
        "> 截图由本机 Vensim 窗口按步骤截取，保存在 `images/` 目录；没有在真机运行过的步骤不会出现在本手册里。"
    )
    lines.append("")
    lines.append("## 目录")
    lines.append("")
    for step in manual["steps"]:
        lines.append(
            f"- [{step['index']:02d} {step['title']}](#{_anchor(step['title'], step['index'])})"
        )
    lines.append("")
    lines.append("## 操作步骤")
    lines.append("")
    for step in manual["steps"]:
        lines.append(f"### {step['index']:02d} {step['title']}")
        lines.append("")
        if step.get("instruction"):
            lines.append(f"**操作**：{step['instruction']}")
            lines.append("")
        if step.get("action_text"):
            lines.append(f"**软件动作**：{step['action_text']}")
            lines.append("")
        if step.get("expect"):
            lines.append(f"**预期结果**：{step['expect']}")
            lines.append("")
        if step.get("requires"):
            lines.append(f"**版本要求**：{', '.join(step['requires'])}")
            lines.append("")
        shot = step.get("screenshot")
        if shot:
            lines.append(f"![{step['index']:02d} {step['title']}]({shot['file']})")
            lines.append("")
            lines.append(
                f"<sub>截图：{shot['file']}，{shot['width']}×{shot['height']} 像素，SHA-256 `{shot['sha256'][:16]}…`</sub>"
            )
            lines.append("")
        if step.get("notes"):
            lines.append(f"> {step['notes']}")
            lines.append("")
    if manual.get("model"):
        _markdown_model_tables(manual["model"], lines)
    lines.append("## 运行环境")
    lines.append("")
    lines.append("| 项目 | 值 |")
    lines.append("| --- | --- |")
    lines.append(f"| 生成工具 | vensim-skill {env['skill_version']} |")
    lines.append(f"| Python | {env['python']} |")
    lines.append(f"| 平台 | {env['platform']} |")
    lines.append(f"| Vensim 版本 | {vensim_line} |")
    lines.append(f"| 生成时间 | {env['generated_at']} |")
    lines.append("")
    return "\n".join(lines)


def _markdown_model_tables(model: dict, lines: list[str]) -> None:
    lines.append("## 模型参数")
    lines.append("")
    lines.append("### 时间设置")
    lines.append("")
    lines.append("| 变量 | 值 | 单位 |")
    lines.append("| --- | --- | --- |")
    for name, row in model.get("time_settings", {}).items():
        lines.append(f"| {name} | {row['value']} | {row['unit']} |")
    lines.append("")
    if model.get("stocks"):
        lines.append("### 存量与初值")
        lines.append("")
        lines.append("| 存量 | 初值表达式 | 单位 |")
        lines.append("| --- | --- | --- |")
        for name, row in model["stocks"].items():
            lines.append(f"| {name} | {row['initial']} | {row['unit']} |")
        lines.append("")
    if model.get("constants"):
        lines.append("### 数值常量")
        lines.append("")
        lines.append("| 常量 | 值 | 单位 |")
        lines.append("| --- | --- | --- |")
        for name, row in model["constants"].items():
            lines.append(f"| {name} | {row['value']:g} | {row['unit']} |")
        lines.append("")


def render_html(manual: dict) -> str:
    def esc(value) -> str:
        return html.escape(str(value), quote=True)

    env = manual["environment"]
    vensim = env["vensim"]
    parts = [
        "<!doctype html>",
        '<html lang="zh-CN"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{esc(manual['title'])}</title>",
        "<style>",
        "body{max-width:960px;margin:32px auto;padding:0 20px;color:#1a1a1a;background:#fff;"
        'font:16px/1.65 -apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}',
        "h1{font-size:28px;border-bottom:2px solid #222;padding-bottom:8px}",
        "h2{font-size:22px;margin-top:36px;border-bottom:1px solid #ccc;padding-bottom:4px}",
        "h3{font-size:18px;margin-top:28px}",
        "figure{margin:16px 0}figure img{max-width:100%;border:1px solid #ddd}",
        "figcaption{font-size:13px;color:#555}",
        "table{border-collapse:collapse;width:100%;margin:12px 0;font-size:14px}",
        "th,td{border:1px solid #ccc;padding:6px 10px;text-align:left}",
        "th{background:#f5f5f5}",
        "code{background:#f2f2f2;padding:1px 4px;border-radius:3px}",
        ".meta{color:#555;font-size:14px}",
        "</style></head><body>",
        f"<h1>{esc(manual['title'])}</h1>",
    ]
    if manual.get("subtitle"):
        parts.append(f"<p><strong>{esc(manual['subtitle'])}</strong></p>")
    vensim_line = vensim.get("edition_name", vensim.get("edition", "未指定"))
    if vensim.get("version"):
        vensim_line += f" {vensim['version']}"
    if vensim.get("exe"):
        vensim_line += f"（{vensim['exe']}）"
    meta_rows = [
        ("生成时间", env["generated_at"]),
        ("Vensim", vensim_line),
        ("生成工具", f"vensim-skill {env['skill_version']}"),
    ]
    if manual.get("model"):
        model = manual["model"]
        meta_rows.append(
            ("模型", f"{Path(model['path']).name}（{model['variable_count']} 个变量）")
        )
        meta_rows.append(("模型 SHA-256", model["sha256"]))
    parts.append(
        '<p class="meta">' + "<br>".join(f"{esc(k)}：{esc(v)}" for k, v in meta_rows) + "</p>"
    )
    if manual.get("description"):
        parts.append(f"<p>{esc(manual['description'])}</p>")
    parts.append(
        "<p>截图由本机 Vensim 窗口按步骤截取，保存在 <code>images/</code> 目录；"
        "没有在真机运行过的步骤不会出现在本手册里。</p>"
    )
    parts.append("<h2>操作步骤</h2>")
    for step in manual["steps"]:
        parts.append(f"<h3>{step['index']:02d} {esc(step['title'])}</h3>")
        if step.get("instruction"):
            parts.append(f"<p><strong>操作</strong>：{esc(step['instruction'])}</p>")
        if step.get("action_text"):
            parts.append(f"<p><strong>软件动作</strong>：{esc(step['action_text'])}</p>")
        if step.get("expect"):
            parts.append(f"<p><strong>预期结果</strong>：{esc(step['expect'])}</p>")
        shot = step.get("screenshot")
        if shot:
            parts.append(
                f'<figure><img src="{esc(shot["file"])}" alt="{esc(step["title"])}">'
                f"<figcaption>{esc(shot['file'])}，{shot['width']}×{shot['height']} 像素，"
                f"SHA-256 {esc(shot['sha256'][:16])}…</figcaption></figure>"
            )
        if step.get("notes"):
            parts.append(f"<blockquote>{esc(step['notes'])}</blockquote>")
    if manual.get("model"):
        model = manual["model"]
        parts.append("<h2>模型参数</h2>")
        for heading, key, columns in (
            ("时间设置", "time_settings", ("变量", "值", "单位")),
            ("存量与初值", "stocks", ("存量", "初值表达式", "单位")),
            ("数值常量", "constants", ("常量", "值", "单位")),
        ):
            rows = model.get(key, {})
            if not rows:
                continue
            parts.append(f"<h3>{esc(heading)}</h3><table><tr>")
            parts.extend(f"<th>{esc(col)}</th>" for col in columns)
            parts.append("</tr>")
            for name, row in rows.items():
                value = row["initial"] if key == "stocks" else row["value"]
                if isinstance(value, float):
                    value = f"{value:g}"
                parts.append(
                    f"<tr><td>{esc(name)}</td><td>{esc(value)}</td><td>{esc(row['unit'])}</td></tr>"
                )
            parts.append("</table>")
    parts.append("<h2>运行环境</h2><table>")
    for key, value in (
        ("生成工具", f"vensim-skill {env['skill_version']}"),
        ("Python", env["python"]),
        ("平台", env["platform"]),
        ("Vensim", vensim_line),
        ("生成时间", env["generated_at"]),
    ):
        parts.append(f"<tr><th>{esc(key)}</th><td>{esc(value)}</td></tr>")
    parts.append("</table>")
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


# ---------------------------------------------------------------------------
# 执行过程并写手册
# ---------------------------------------------------------------------------


def run_procedure(
    procedure: dict,
    procedure_path: Path,
    output_dir: Path,
    driver,
    *,
    model_path: Path | None = None,
    edition: str = "unknown",
    candidate: dict | None = None,
    exe: str | None = None,
    log=print,
) -> dict:
    procedure_path = Path(procedure_path)
    output_dir = Path(output_dir)
    base_dir = procedure_path.resolve().parent
    problems = check_procedure_edition(procedure, edition)
    if problems:
        raise EditionError("；".join(problems))
    outputs = [output_dir / "manual.md", output_dir / "manual.html", output_dir / "manual.json"]
    inputs = [procedure_path, *([model_path] if model_path else [])]
    preflight_outputs(outputs, inputs)
    images_dir = output_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    state = {"window": None, "exe": exe, "model_path": str(model_path) if model_path else None}
    environment = _environment(edition, candidate, exe)
    manual = {
        "title": procedure["title"],
        "subtitle": procedure.get("subtitle", ""),
        "author": procedure.get("author", ""),
        "description": procedure.get("description", ""),
        "environment": environment,
        "model": model_facts(model_path),
        "procedure": str(procedure_path),
        "steps": [],
    }
    for step in procedure["steps"]:
        action = step["action"]
        kind = action["type"]
        log(f"[{step['index']:02d}] {step['title']} ...")
        action_text = execute_action(driver, action, state, base_dir)
        settle = step.get("settle_seconds", ACTION_SETTLE[kind])
        if settle:
            driver.wait(float(settle))
        shot_record = None
        want_shot = step.get("screenshot", kind != "wait_seconds")
        if want_shot:
            window_handle = state.pop("dialog_window", None)
            if window_handle is None:
                window_handle = state.get("window")
                if window_handle is None:
                    window_handle = driver.wait_window(action.get("window", "Vensim"), timeout=10.0)
                    state["window"] = window_handle
            safe_id = re.sub(r"[^\w-]+", "_", step["id"])[:40].strip("_") or "step"
            filename = f"{step['index']:02d}_{safe_id}.png"
            image_path = images_dir / filename
            info = driver.screenshot(image_path, window=window_handle) or {}
            if not image_path.is_file():
                raise ProcedureError(f"第 {step['index']:02d} 步没有生成截图文件: {image_path}")
            width, height = png_dimensions(image_path)
            quality = _screenshot_quality(image_path)
            if quality is not None and quality["usable"] is False:
                # 全黑或全同色的截图不能当成功结果：直接判这一步失败
                raise StepFailed(
                    f"第 {step['index']:02d} 步截图不可用：{quality['message']}；"
                    "全黑或全同色的截图不能当成成功结果"
                )
            shot_record = {
                "file": f"images/{filename}",
                "width": width,
                "height": height,
                "sha256": hashlib.sha256(image_path.read_bytes()).hexdigest(),
                "backend": info.get("backend"),
                "attempts": info.get("attempts"),
                "usable": quality["usable"] if quality else None,
                "quality_note": quality["message"] if quality else "未安装 Pillow，未检查是否全黑",
            }
            if info.get("width") not in (None, width) or info.get("height") not in (None, height):
                raise ProcedureError(
                    f"第 {step['index']:02d} 步截图尺寸不一致: 驱动报告 {info.get('width')}×{info.get('height')}，"
                    f"PNG 文件实际 {width}×{height}"
                )
        manual["steps"].append(
            {
                "index": step["index"],
                "id": step["id"],
                "title": step["title"],
                "instruction": step.get("instruction", ""),
                "expect": step.get("expect", ""),
                "notes": step.get("notes", ""),
                "requires": step.get("requires", []),
                "action": action,
                "action_text": action_text,
                "screenshot": shot_record,
            }
        )
        log(
            f"[{step['index']:02d}] OK  {action_text}"
            + (
                f"  → {shot_record['file']} ({shot_record['width']}×{shot_record['height']})"
                if shot_record
                else ""
            )
        )
    markdown = render_markdown(manual)
    html_text = render_html(manual)
    manual["files"] = {"markdown": "manual.md", "html": "manual.html", "json": "manual.json"}
    atomic_write(output_dir / "manual.md", markdown.encode("utf-8"))
    atomic_write(output_dir / "manual.html", html_text.encode("utf-8"))
    atomic_write(
        output_dir / "manual.json",
        (json.dumps(manual, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
    )
    return {
        "manual": str(output_dir / "manual.json"),
        "markdown": str(output_dir / "manual.md"),
        "html": str(output_dir / "manual.html"),
        "steps": len(manual["steps"]),
        "screenshots": [step["screenshot"] for step in manual["steps"] if step["screenshot"]],
    }


# ---------------------------------------------------------------------------
# 命令行
# ---------------------------------------------------------------------------


def command_vensim_info(edition_override=None, exe=None) -> int:
    info = detect_installed()
    try:
        edition, candidate = select_edition(info, edition_override, exe)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    report = format_info(info, edition, candidate)
    if edition_override:
        report["edition_source"] = "override"
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def _resolve_driver_inputs(args, procedure=None):
    """返回 (edition, candidate, exe)。"""
    info = detect_installed()
    edition, candidate = select_edition(
        info, getattr(args, "edition", None), getattr(args, "vensim_exe", None)
    )
    exe = getattr(args, "vensim_exe", None) or (candidate or {}).get("exe")
    return edition, candidate, exe


def command_manual(args) -> int:
    procedure = load_procedure(args.procedure)
    base_dir = Path(args.procedure).resolve().parent
    model_value = args.model or procedure.get("model")
    model_path = None
    if model_value:
        model_path = Path(model_value)
        if not model_path.is_absolute():
            candidate = base_dir / model_path
            model_path = candidate if candidate.exists() else SKILL_ROOT / model_path
        if not model_path.is_file():
            raise ProcedureError(f"模型文件不存在: {model_value}")
    edition, candidate, exe = _resolve_driver_inputs(args, procedure)
    problems = check_procedure_edition(procedure, edition)
    if args.check:
        report = {
            "procedure": str(args.procedure),
            "title": procedure["title"],
            "steps": len(procedure["steps"]),
            "requires": procedure["requires"],
            "edition_required": procedure.get("edition_required"),
            "edition": edition,
            "edition_name": EDITION_NAMES.get(edition, edition),
            "compatible": not problems,
            "problems": problems,
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if not problems else 1
    if edition in ("unknown", "reader"):
        raise EditionError(
            "未检测到可用于驱动操作的 Vensim 安装；请确认已安装 Vensim，或用 --edition ple|ple+|pro|dss "
            "与 --vensim-exe 指定。非 Windows 平台只能运行 manual --check。"
        )
    if problems:
        raise EditionError("；".join(problems))
    from vensim_driver import WindowsDriver

    driver = WindowsDriver()
    try:
        report = run_procedure(
            procedure,
            args.procedure,
            args.output_dir,
            driver,
            model_path=model_path,
            edition=edition,
            candidate=candidate,
            exe=exe,
        )
    finally:
        driver.close()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def command_capture(args) -> int:
    from vensim_driver import WindowsDriver

    driver = WindowsDriver()
    try:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        hwnd = driver.wait_window(args.window, timeout=args.timeout)
        info = driver.screenshot(output, window=hwnd)
        width, height = png_dimensions(output)
        quality = _screenshot_quality(output)
        report = {
            "path": str(output),
            "width": width,
            "height": height,
            "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "window": args.window,
            "backend": info.get("backend"),
            "attempts": info.get("attempts"),
            "usable": quality["usable"] if quality else None,
            "note": quality["message"] if quality else "未安装 Pillow，未检查是否全黑",
        }
        if info.get("width") not in (None, width) or info.get("height") not in (None, height):
            raise ProcedureError("截图尺寸与驱动报告不一致")
    finally:
        driver.close()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def selftest_procedure() -> dict:
    """内置真机自检过程（键盘/工具路线，PLE 可用）：打开示例 → 关启动对话框 → Check → Units → 仿真 → 退出。"""
    return validate_procedure(
        {
            "schema": 1,
            "title": "Vensim 自检（vensim-skill）",
            "subtitle": "启动并打开示例 → 关闭启动对话框 → Check Model → Units Check → 仿真 → 退出",
            "description": (
                "由 vensim-selftest 生成的真机冒烟手册。按真实 Vensim PLE 11.1.0 上实测的操作顺序编写："
                "命令行带模型路径直接打开；每次启动先关更新检查提示（No）与 About（Close）；"
                "Ctrl+T / Ctrl+U / Ctrl+R。只用到键盘操作，PLE 就能跑（命令脚本仅 DSS，不在此过程里）。"
            ),
            "author": "vensim-skill",
            "model": "assets/examples/inventory_zh.mdl",
            "steps": [
                {
                    "id": "launch",
                    "title": "启动 Vensim 并打开示例模型",
                    "action": {"type": "launch", "args": ["{model}"]},
                    "instruction": "启动本机 Vensim；命令行参数直接带上示例模型路径（实测 venPLE64.exe <model.mdl> 可直接打开）。",
                    "expect": "出现 Vensim 主窗口；约 4–8 秒后弹出更新检查提示与 About 窗口。",
                },
                {
                    "id": "dismiss_updates",
                    "title": "关闭更新检查提示",
                    "action": {
                        "type": "dismiss",
                        "button": "No",
                        "window": ".*",
                        "timeout": 15,
                        "optional": True,
                    },
                    "instruction": "每次启动固定弹出「Would you like to check for updates every time Vensim starts?」，点 No。",
                    "expect": "提示消失；若该偏好已关闭则不出现。",
                },
                {
                    "id": "dismiss_about",
                    "title": "关闭 About 窗口",
                    "action": {
                        "type": "dismiss",
                        "button": "Close",
                        "window": ".*",
                        "timeout": 15,
                        "optional": True,
                    },
                    "instruction": "在 About 对话框点 Close。",
                    "expect": "About 关闭，露出主窗口。",
                },
                {
                    "id": "dismiss_autosave",
                    "title": "处理自动备份提示（如有）",
                    "action": {
                        "type": "dismiss",
                        "button": "No",
                        "window": ".*",
                        "timeout": 3,
                        "optional": True,
                    },
                    "instruction": "模型目录有 *.3vmfx 自动备份时 Vensim 会问是否打开备份，选 No；没有该提示时跳过。",
                    "expect": "无自动备份提示，或已选 No。",
                },
                {
                    "id": "main",
                    "title": "等待主窗口可操作",
                    "action": {"type": "wait_window", "window": "Vensim.*:.*:", "timeout": 30},
                    "instruction": "等待主窗口标题变成「Vensim … : 模型名 : Workbench Variable : 变量」。",
                    "expect": "主窗口标题含模型名与 Workbench Variable。",
                    "screenshot": True,
                },
                {
                    "id": "check",
                    "title": "Check Model",
                    "action": {"type": "check_model"},
                    "instruction": "按 Ctrl+T（Model > Check Model）。",
                    "expect": "弹出「Model is OK.」对话框。",
                },
                {
                    "id": "dismiss_check",
                    "title": "关闭 Check Model 结果框",
                    "action": {
                        "type": "dismiss",
                        "button": "OK",
                        "window": ".*",
                        "timeout": 8,
                        "optional": True,
                    },
                    "instruction": "Check Model 结果对话框点 OK。",
                    "expect": "结果框关闭。",
                },
                {
                    "id": "units",
                    "title": "Units Check",
                    "action": {"type": "units_check"},
                    "instruction": "按 Ctrl+U（Model > Units Check）。",
                    "expect": "弹出「Units are OK」或单位错误列表。",
                },
                {
                    "id": "dismiss_units",
                    "title": "关闭 Units Check 结果框",
                    "action": {
                        "type": "dismiss",
                        "button": "OK",
                        "window": ".*",
                        "timeout": 8,
                        "optional": True,
                    },
                    "instruction": "Units Check 结果对话框点 OK。",
                    "expect": "结果框关闭。",
                },
                {
                    "id": "run",
                    "title": "运行仿真",
                    "action": {"type": "run_simulation"},
                    "instruction": "按 Ctrl+R（工具栏 Run）。",
                    "expect": "生成运行结果（current.vdfx / Current 数据集）。",
                },
                {
                    "id": "quit",
                    "title": "退出 Vensim",
                    "action": {"type": "quit"},
                    "instruction": "按 Alt+F4 关闭主窗口。",
                    "expect": "Vensim 进程退出。",
                    "screenshot": False,
                },
            ],
        }
    )


def command_selftest(args) -> int:
    edition, candidate, exe = _resolve_driver_inputs(args)
    if edition in ("unknown", "reader"):
        raise EditionError(
            "未检测到 Vensim 安装；请在装有 Vensim 的 Windows 上用 --vensim-exe 指定可执行文件，"
            "或用 --edition ple|ple+|pro|dss 说明版本。"
        )
    procedure = selftest_procedure()
    procedure["steps"][0]["action"].update({"exe": exe} if exe else {})
    from vensim_driver import WindowsDriver

    model_path = SKILL_ROOT / "assets/examples/inventory_zh.mdl"
    driver = WindowsDriver()
    checks = []
    error = None
    try:
        report = run_procedure(
            procedure,
            PROCEDURE_DIR / "selftest.json",
            args.output_dir,
            driver,
            model_path=model_path,
            edition=edition,
            candidate=candidate,
            exe=exe,
        )
        for step in report["screenshots"]:
            usable = step["usable"]
            status = "PASS" if step["file"] and usable is not False else "WARN"
            checks.append(
                {
                    "name": f"step screenshot {step['file']}",
                    "status": status,
                    "detail": f"{step['width']}×{step['height']}；{step['quality_note']}",
                }
            )
    except Exception as exc:  # noqa: BLE001 - 自检要把失败原因原样报告给用户
        error = f"{type(exc).__name__}: {exc}"
    finally:
        if hasattr(driver, "close"):
            driver.close()
    passed = error is None and all(item["status"] == "PASS" for item in checks)
    selftest = {
        "pass": passed,
        "error": error,
        "edition": edition,
        "edition_name": EDITION_NAMES.get(edition, edition),
        "exe": exe,
        "output_dir": str(args.output_dir),
        "checks": checks,
        "model": str(model_path),
    }
    output_dir = Path(args.output_dir)
    if output_dir.exists():
        atomic_write(
            output_dir / "selftest_report.json",
            (json.dumps(selftest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
            overwrite=True,
        )
    print(json.dumps(selftest, ensure_ascii=False, indent=2))
    for item in checks:
        print(f"[{item['status']}] {item['name']}: {item['detail']}")
    if error:
        print(f"[FAIL] {error}", file=sys.stderr)
    return 0 if passed else 1


def main_info(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="skill.sh vensim-info", description="检测本机 Vensim 版本与功能门控"
    )
    parser.add_argument("--edition", choices=["ple", "ple+", "pro", "dss", "reader"])
    parser.add_argument("--vensim-exe", help="指定 Vensim 可执行文件路径")
    args = parser.parse_args(argv)
    return command_vensim_info(args.edition, args.vensim_exe)


def main_capture(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="skill.sh capture", description="截取当前 Vensim 窗口为 PNG（Windows）"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--window", default="Vensim", help="窗口标题正则，默认 Vensim")
    parser.add_argument("--timeout", type=float, default=10.0)
    return command_capture(parser.parse_args(argv))


def main_manual(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="skill.sh manual", description="按过程文件驱动 Vensim 并生成操作手册"
    )
    parser.add_argument("procedure", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--model", help="覆盖过程文件里的 model 路径")
    parser.add_argument("--edition", choices=["ple", "ple+", "pro", "dss", "reader"])
    parser.add_argument("--vensim-exe", help="Vensim 可执行文件路径")
    parser.add_argument(
        "--check", action="store_true", help="只做格式和版本门控校验，不启动 Vensim"
    )
    args = parser.parse_args(argv)
    if not args.check and args.output_dir is None:
        parser.error("--output-dir 必填（或用 --check 只做校验）")
    return command_manual(args)


def main_selftest(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="skill.sh vensim-selftest", description="真实 Vensim 真机自检并生成小手册"
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--edition", choices=["ple", "ple+", "pro", "dss", "reader"])
    parser.add_argument("--vensim-exe", help="Vensim 可执行文件路径")
    return command_selftest(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(0)
