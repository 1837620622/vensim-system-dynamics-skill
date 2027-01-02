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

from console import configure_stdio
from mdl_document import MdlDocument, atomic_write, preflight_outputs
from vensim_driver import DriverError, StepFailed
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
    "wait_window": {"type", "window", "timeout", "expect_title"},
    "wait_seconds": {"type", "seconds"},
    "screenshot": {"type", "window"},
    "check_model": {"type", "window", "timeout", "expect_text"},
    "units_check": {"type", "window", "timeout", "expect_text"},
    "run_simulation": {"type", "window", "timeout"},
    "simulation_setup": {"type", "window"},
    "switch_view": {"type", "direction"},
    "command_script": {"type", "path", "window", "timeout"},
    "dismiss": {"type", "button", "window", "timeout", "optional"},
    "click_at": {"type", "x", "y"},
    "quit": {"type", "window"},
}
# 每类动作执行后的默认等待（秒）。v2.12.0 起事件驱动（wait_ready / wait_message_dialog / 截图重试），
# 固定的 12.1 s 睡眠降为 0.1–0.3 s；可用过程步骤的 settle_seconds 单独覆盖。
ACTION_SETTLE = {
    "launch": 0.3,
    "open_model": 0.3,
    "hotkey": 0.1,
    "type": 0.1,
    "click": 0.2,
    "wait_window": 0.1,
    "wait_seconds": 0.0,
    "screenshot": 0.0,
    "check_model": 0.3,
    "units_check": 0.3,
    "run_simulation": 0.3,
    "simulation_setup": 0.2,
    "switch_view": 0.2,
    "command_script": 0.5,
    "dismiss": 0.15,
    "click_at": 0.3,
    "quit": 0.1,
}
# 截图质量不足（全黑/被模态框遮挡/尚未绘完）时的自动重试：最多 5 次，每次间隔 0.2 s
SCREENSHOT_MAX_ATTEMPTS = 5
SCREENSHOT_RETRY_WAIT = 0.2
# 「Question from Vensim」覆盖询问的非阻塞探测时长（旧版 1.2 s 阻塞白等）
OVERWRITE_PROBE_SECONDS = 0.3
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


class ProcedureTimeout(StepFailed):
    """整体 --timeout 到期，过程没有跑完（退出码 5）。"""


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
    if (
        kind == "wait_window"
        and "expect_title" in action
        and not isinstance(action["expect_title"], str)
    ):
        raise ProcedureError(f"{where}: wait_window.expect_title 必须是字符串")
    if (
        kind in {"check_model", "units_check"}
        and "expect_text" in action
        and not isinstance(action["expect_text"], str)
    ):
        raise ProcedureError(f"{where}: {kind}.expect_text 必须是字符串")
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
    if kind in {
        "wait_window",
        "open_model",
        "launch",
        "command_script",
        "click",
        "dismiss",
        "check_model",
        "units_check",
        "run_simulation",
    } and (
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
    """截图强校验（需 Pillow；没有 Pillow 时返回 None 表示无法验证）。

    检查：文件是 PNG 且尺寸合理（32–30000 像素）、PNG 完整可被 Pillow 重新打开并读回全部像素、
    图像不是全黑或全同色。返回 {"usable", "message", "width", "height"}。
    """
    try:
        from PIL import Image
    except ImportError:  # pragma: no cover - 取决于可选依赖
        return None
    try:
        width, height = png_dimensions(path)
    except ProcedureError as exc:
        return {"usable": False, "message": str(exc), "width": None, "height": None}
    if width < 32 or height < 32 or width > 30000 or height > 30000:
        return {
            "usable": False,
            "message": f"截图尺寸不合理（{width}×{height}）",
            "width": width,
            "height": height,
        }
    try:
        with Image.open(path) as image:
            image.verify()  # 校验 PNG 结构完整（CRC 等）
        with Image.open(path) as image:
            image.load()  # 重新打开并读回全部像素
            gray = image.convert("L")
            low, high = gray.getextrema()
            read_width, read_height = image.size
    except Exception as exc:  # noqa: BLE001 - 损坏的 PNG 不能当成功截图
        return {
            "usable": False,
            "message": f"PNG 无法被 Pillow 读回: {type(exc).__name__}: {exc}",
            "width": width,
            "height": height,
        }
    if (read_width, read_height) != (width, height):
        return {
            "usable": False,
            "message": f"PNG 头与实际像素尺寸不一致（{width}×{height} vs {read_width}×{read_height}）",
            "width": width,
            "height": height,
        }
    if low == high:
        return {
            "usable": False,
            "message": f"截图全部是同一灰度值 {low}（{width}×{height}）",
            "width": width,
            "height": height,
        }
    if high - low <= 3 and high <= 8:
        return {
            "usable": False,
            "message": f"截图接近全黑（灰度 {low}–{high}，{width}×{height}）",
            "width": width,
            "height": height,
        }
    return {
        "usable": True,
        "message": f"截图有内容（灰度 {low}–{high}，{width}×{height}）",
        "width": width,
        "height": height,
    }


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


def _normalize_text(value: str) -> str:
    return " ".join((value or "").lower().split())


def _result_files(model_path: str | None) -> list[Path]:
    """模型目录里的 Vensim 运行结果文件（current.vdfx / *.vdfx / *.vdf）。"""
    if not model_path:
        return []
    folder = Path(model_path).resolve().parent
    files = []
    for pattern in ("current.vdfx", "current.vdf", "*.vdfx", "*.vdf"):
        files.extend(sorted(folder.glob(pattern)))
    seen, unique = set(), []
    for item in files:
        if item.is_file() and item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


def _wait_result_file(model_path: str | None, since: float, timeout: float) -> Path | None:
    deadline = time.monotonic() + max(0.0, timeout)
    while True:
        for item in _result_files(model_path):
            try:
                if item.stat().st_mtime >= since - 2.0:
                    return item
            except OSError:
                continue
        if time.monotonic() >= deadline:
            return None
        time.sleep(0.3)


def execute_action(driver, action: dict, state: dict, base_dir: Path) -> str:
    """执行一个动作并返回给手册看的“动作说明”；动作没真正生效时抛 StepFailed。"""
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
        # 事件驱动就绪：看到更新检查/About/自动备份对话框就点掉，主窗含 Workbench Variable 即走
        model_name = Path(state["model_path"]).name if state.get("model_path") else None
        ready = driver.wait_ready(
            model_name=model_name, timeout=min(float(action.get("timeout", 45.0)), 30.0)
        )
        if isinstance(ready, dict) and ready.get("main_hwnd"):
            state["window"] = ready["main_hwnd"]
            state["window_title"] = ready.get("title") or ""
            if ready.get("dismissed"):
                state.setdefault("dismissed", []).extend(ready["dismissed"])
            state["ready"] = ready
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
                state["dismiss_skipped"] = True
                return f"未出现含「{action['button']}」按钮的对话框（可选步骤，跳过）"
            raise StepFailed(f"等待含「{action['button']}」按钮的对话框超时（{timeout:g} 秒）")
        if result.get("dismissed", True) is False:
            raise StepFailed(
                f"对话框「{result.get('title', '')}」点击「{action['button']}」后仍未关闭："
                f"{result.get('reason', '窗口仍在')}"
            )
        state.setdefault("dismissed", []).append(result)
        return f"对话框「{result.get('title', '')}」点击「{action['button']}」（已关闭）"
    if kind == "click_at":
        driver.click_at(int(action["x"]), int(action["y"]))
        return f"在屏幕坐标 ({action['x']}, {action['y']}) 单击"
    if kind == "wait_window":
        hwnd = driver.wait_window(window, timeout=float(action.get("timeout", 30.0)))
        state["window"] = hwnd
        title = driver.window_title(hwnd) if hasattr(driver, "window_title") else ""
        state["window_title"] = title
        expect_title = action.get("expect_title")
        if expect_title and expect_title.lower() not in (title or "").lower():
            raise StepFailed(
                f"窗口标题不含「{expect_title}」：实际标题为「{title or '（读不到标题）'}」"
            )
        return f"等待窗口标题匹配 `{window}`" + (f" 且含「{expect_title}」" if expect_title else "")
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
    if kind in {"check_model", "units_check"}:
        key = "ctrl+t" if kind == "check_model" else "ctrl+u"
        action_name = "Model > Check Model" if kind == "check_model" else "Model > Units Check"
        expect = action.get("expect_text")
        if expect is None:
            expect = "Model is OK" if kind == "check_model" else "Units are OK"
        timeout = float(action.get("timeout", 8.0))
        driver.hotkey(key)
        dialog = driver.wait_message_dialog(timeout=timeout)
        if dialog is None:
            raise StepFailed(
                f"按 Ctrl+{key[-1].upper()}（{action_name}）后 {timeout:g} 秒内没有出现结果对话框"
            )
        texts = " | ".join(dialog.get("texts", []))
        state["dialog_window"] = dialog.get("hwnd")
        state["last_dialog_text"] = texts
        if _normalize_text(expect) not in _normalize_text(texts):
            raise StepFailed(
                f"{action_name} 结果对话框内容不是预期的「{expect}」：实际「{texts or dialog.get('title', '')}」"
            )
        return f"Ctrl+{key[-1].upper()} 执行 {action_name}，结果对话框显示「{expect}」"
    if kind == "simulation_setup":
        edition = state.get("edition", "unknown")
        if edition in {"ple", "ple+", "reader"}:
            raise StepFailed(
                f"Vensim {EDITION_NAMES.get(edition, edition)} 没有 Simulation Setup（Ctrl+E）对话框"
                "（官方 Model Menu：Pro / DSS 才有）；PLE 上请改用工具栏 Set 或直接改方程"
            )
        driver.hotkey("ctrl+e")
        return "Ctrl+E 进入 Simulation Setup（可修改常量/查找表）"
    if kind == "run_simulation":
        started = time.time()
        driver.hotkey("ctrl+r")
        driver.wait(0.3)
        # 目录里已有 current.vdfx 时会弹 Question from Vensim（覆盖确认），自动点 Yes。
        # 只探测 0.3 s（旧版阻塞 1.2 s）；干净目录永远不弹框。
        if hasattr(driver, "dismiss_dialog"):
            try:
                prompt = driver.dismiss_dialog(
                    "Yes", r"Question from Vensim", OVERWRITE_PROBE_SECONDS
                )
            except Exception:  # noqa: BLE001 - 没有覆盖询问时忽略
                prompt = None
            if prompt:
                if prompt.get("dismissed", True) is False:
                    raise StepFailed(
                        f"覆盖询问对话框「{prompt.get('title', '')}」点击 Yes 后仍未关闭："
                        f"{prompt.get('reason', '窗口仍在')}"
                    )
                state.setdefault("dismissed", []).append(prompt)
        timeout = float(action.get("timeout", 15.0))
        result_file = _wait_result_file(state.get("model_path"), started, timeout)
        if result_file is None:
            folder = (
                Path(state["model_path"]).resolve().parent
                if state.get("model_path")
                else "（未指定模型目录）"
            )
            raise StepFailed(
                f"Ctrl+R 后 {timeout:g} 秒内模型目录 {folder} 没有出现新的 .vdfx/.vdf 结果文件"
            )
        state["result_file"] = str(result_file)
        return f"Ctrl+R 运行仿真，生成结果文件 `{result_file.name}`"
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
        hwnd = state.get("window")
        closed = False
        if hasattr(driver, "close_window"):
            try:
                closed = bool(driver.close_window(hwnd, timeout=3.0))
            except Exception:  # noqa: BLE001 - 退回终止进程
                closed = False
        driver.close()
        driver.wait(0.3)
        state["window"] = None
        if closed:
            return "发送 WM_CLOSE 关闭主窗口并结束进程"
        return "结束 Vensim 进程（WM_CLOSE 未确认关闭）"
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
    if not manual.get("ok", True):
        lines.append(
            f"> **本手册有失败步骤**：第 {manual.get('failed_step')} 步失败——{manual.get('error')}。"
        )
        lines.append("")
    for step in manual["steps"]:
        status = step.get("status", "ok")
        marker = {"ok": "通过", "failed": "失败", "skipped": "未执行（前序失败）"}.get(
            status, status
        )
        lines.append(f"### {step['index']:02d} {step['title']}（{marker}）")
        lines.append("")
        if step.get("error"):
            lines.append(f"**失败原因**：{step['error']}")
            lines.append("")
        if step.get("dialog_text"):
            lines.append(f"**对话框文本**：{step['dialog_text']}")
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
        'font:16px/1.65 "Source Han Sans SC","Noto Sans CJK SC",-apple-system,"Segoe UI",'
        '"PingFang SC","Microsoft YaHei","SimHei",sans-serif}',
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
    total_timeout: float | None = None,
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
    deadline = time.monotonic() + total_timeout if total_timeout else None
    images_dir = output_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    state = {
        "window": None,
        "exe": exe,
        "model_path": str(model_path) if model_path else None,
        "edition": edition,
    }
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
        "ok": True,
        "failed_step": None,
        "error": None,
        "result_file": None,
        "timed_out": False,
    }
    failure: Exception | None = None
    previous_sha: str | None = None
    for step in procedure["steps"]:
        action = step["action"]
        kind = action["type"]
        record = {
            "index": step["index"],
            "id": step["id"],
            "title": step["title"],
            "instruction": step.get("instruction", ""),
            "expect": step.get("expect", ""),
            "notes": step.get("notes", ""),
            "requires": step.get("requires", []),
            "action": action,
            "action_text": "",
            "status": "ok",
            "error": None,
            "window_title_after": "",
            "dialog_text": None,
            "screenshot": None,
        }
        if failure is not None:
            record["status"] = "skipped"
            record["error"] = "前序步骤失败，未执行"
            manual["steps"].append(record)
            continue
        if deadline is not None and time.monotonic() >= deadline:
            timeout_error = ProcedureTimeout(f"整体超时（{total_timeout:g} 秒）")
            failure = timeout_error
            manual["ok"] = False
            manual["timed_out"] = True
            manual["failed_step"] = step["index"]
            manual["error"] = f"ProcedureTimeout: {timeout_error}"
            record["status"] = "failed"
            record["error"] = manual["error"]
            log(f"[{step['index']:02d}] FAIL  {record['error']}")
            manual["steps"].append(record)
            continue
        state.pop("dialog_window", None)
        state.pop("dismiss_skipped", None)
        state.pop("last_dialog_text", None)
        try:
            log(f"[{step['index']:02d}] {step['title']} ...")
            action_text = execute_action(driver, action, state, base_dir)
            record["action_text"] = action_text
            settle = step.get("settle_seconds", ACTION_SETTLE[kind])
            if settle:
                driver.wait(float(settle))
            want_shot = step.get("screenshot", kind != "wait_seconds")
            if kind == "dismiss" and state.get("dismiss_skipped"):
                want_shot = False  # 可选对话框没出现时不重复截主窗口
            shot_record = None
            if want_shot:
                window_handle = state.pop("dialog_window", None)
                if window_handle is None:
                    window_handle = state.get("window")
                    if window_handle is None:
                        window_handle = driver.wait_window(
                            action.get("window", "Vensim"), timeout=10.0
                        )
                        state["window"] = window_handle
                safe_id = re.sub(r"[^\w-]+", "_", step["id"])[:40].strip("_") or "step"
                filename = f"{step['index']:02d}_{safe_id}.png"
                image_path = images_dir / filename
                # 截图质量不足（全黑/被模态框遮挡/尚未绘完）时自动重试：≤5 次 × 0.2 s
                info = None
                width = height = None
                quality = None
                for attempt in range(1, SCREENSHOT_MAX_ATTEMPTS + 1):
                    try:
                        info = driver.screenshot(image_path, window=window_handle) or {}
                        if not image_path.is_file():
                            raise ProcedureError(
                                f"第 {step['index']:02d} 步没有生成截图文件: {image_path}"
                            )
                        width, height = png_dimensions(image_path)
                        quality = _screenshot_quality(image_path)
                        if quality is not None and quality["usable"] is False:
                            raise StepFailed(
                                f"第 {step['index']:02d} 步截图不可用：{quality['message']}；"
                                "全黑或全同色的截图不能当成成功结果"
                            )
                        info["screenshot_attempts"] = attempt
                        break
                    except DriverError as exc:
                        if attempt >= SCREENSHOT_MAX_ATTEMPTS:
                            raise
                        log(
                            f"[{step['index']:02d}] 截图不合格（第 {attempt} 次）：{exc}；"
                            f"{SCREENSHOT_RETRY_WAIT:g} 秒后重试"
                        )
                        driver.wait(SCREENSHOT_RETRY_WAIT)
                if info.get("within_screen") is False:
                    raise StepFailed(
                        f"第 {step['index']:02d} 步截图越界：窗口矩形超出屏幕范围"
                        f"（screen={info.get('screen')}）"
                    )
                shot_sha = hashlib.sha256(image_path.read_bytes()).hexdigest()
                if previous_sha == shot_sha:
                    raise StepFailed(
                        f"第 {step['index']:02d} 步截图与上一步内容完全相同（SHA 相同），"
                        "窗口没有变化，上一步很可能没有真正生效"
                    )
                shot_record = {
                    "file": f"images/{filename}",
                    "width": width,
                    "height": height,
                    "sha256": shot_sha,
                    "backend": info.get("backend"),
                    "attempts": info.get("attempts"),
                    "screenshot_attempts": info.get("screenshot_attempts"),
                    "title": info.get("title"),
                    "within_screen": info.get("within_screen"),
                    "usable": quality["usable"] if quality else None,
                    "quality_note": quality["message"] if quality else "未安装 Pillow，未检查内容",
                }
                if info.get("width") not in (None, width) or info.get("height") not in (
                    None,
                    height,
                ):
                    raise ProcedureError(
                        f"第 {step['index']:02d} 步截图尺寸不一致: 驱动报告 "
                        f"{info.get('width')}×{info.get('height')}，PNG 文件实际 {width}×{height}"
                    )
                previous_sha = shot_sha
            record["screenshot"] = shot_record
            record["dialog_text"] = state.get("last_dialog_text")
            record["window_title_after"] = state.get("window_title") or ""
            log(
                f"[{step['index']:02d}] OK  {action_text}"
                + (
                    f"  → {shot_record['file']} ({shot_record['width']}×{shot_record['height']})"
                    if shot_record
                    else ""
                )
            )
        except Exception as exc:  # noqa: BLE001 - 失败要如实记进手册，不能静默跳过
            failure = exc
            record["status"] = "failed"
            record["error"] = f"{type(exc).__name__}: {exc}"
            record["dialog_text"] = state.get("last_dialog_text")
            record["window_title_after"] = state.get("window_title") or ""
            manual["ok"] = False
            manual["failed_step"] = step["index"]
            manual["error"] = record["error"]
            log(f"[{step['index']:02d}] FAIL  {record['error']}")
        manual["steps"].append(record)
    manual["result_file"] = state.get("result_file")
    import font_support

    manual_text = json.dumps(manual, ensure_ascii=False)
    _families, _missing, glyph_info = font_support.resolve_font_families(manual_text)
    glyph_info["checked_chars"] = len({char for char in manual_text if not char.isspace()})
    if glyph_info["missing_chars"]:
        glyph_info["warning"] = font_support.warn_missing_glyphs(
            glyph_info["missing_chars"], "操作手册"
        )
    manual["font_coverage"] = glyph_info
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
        "ok": manual["ok"],
        "failed_step": manual["failed_step"],
        "error": manual["error"],
        "timed_out": bool(manual.get("timed_out")),
        "result_file": manual["result_file"],
        "manual": str(output_dir / "manual.json"),
        "markdown": str(output_dir / "manual.md"),
        "html": str(output_dir / "manual.html"),
        "steps": len(manual["steps"]),
        "screenshots": [step["screenshot"] for step in manual["steps"] if step["screenshot"]],
    }


# ---------------------------------------------------------------------------
# 命令行
# ---------------------------------------------------------------------------


def _emit_json(payload: dict, out_json: str | Path | None = None) -> None:
    """stdout 只写一个 JSON 对象；给了 --out-json 时同时落盘（同一份内容）。"""
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if out_json:
        target = Path(out_json)
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(target, (text + "\n").encode("utf-8"), overwrite=True)
    print(text)


def _stderr_logger(quiet: bool):
    """进度日志一律进 stderr（--quiet 时不打），stdout 只留给 JSON。"""
    if quiet:
        return lambda *_args, **_kwargs: None

    def _log(message: str) -> None:
        print(message, file=sys.stderr)

    return _log


def command_vensim_info(edition_override=None, exe=None, out_json=None, quiet=False) -> int:
    info = detect_installed()
    try:
        edition, candidate = select_edition(info, edition_override, exe)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    report = format_info(info, edition, candidate)
    if edition_override:
        report["edition_source"] = "override"
    _emit_json(report, out_json)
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
        _emit_json(report, getattr(args, "out_json", None))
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
            log=_stderr_logger(bool(getattr(args, "quiet", False))),
            total_timeout=float(getattr(args, "timeout", 300.0) or 0) or None,
        )
    finally:
        driver.close()
    _emit_json(report, getattr(args, "out_json", None))
    if report.get("ok", True):
        return 0
    return 5 if report.get("timed_out") else 1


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
        if info.get("within_screen") is False:
            raise StepFailed(f"截图越界：窗口矩形超出屏幕范围（screen={info.get('screen')}）")
        if quality is None:
            raise ProcedureError("截图需要 Pillow 做完整性检查（requirements/constraints.txt）")
        if not quality["usable"]:
            raise StepFailed(f"截图不可用：{quality['message']}")
        report = {
            "path": str(output),
            "width": width,
            "height": height,
            "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "window": args.window,
            "backend": info.get("backend"),
            "attempts": info.get("attempts"),
            "within_screen": info.get("within_screen"),
            "usable": quality["usable"],
            "note": quality["message"],
        }
        if info.get("width") not in (None, width) or info.get("height") not in (None, height):
            raise ProcedureError("截图尺寸与驱动报告不一致")
    finally:
        driver.close()
    _emit_json(report, getattr(args, "out_json", None))
    return 0


def selftest_procedure() -> dict:
    """内置真机自检过程（键盘/工具路线，PLE 可用）：打开示例 → 关启动对话框 → Check → Units → 仿真 → 退出。

    每一步都有硬性校验：窗口标题含 Workbench Variable、结果对话框文本匹配、运行后生成 .vdfx、
    相邻截图 SHA 不得相同、截图内容质量检查（黑像素 > 50%、全同色、尺寸异常均判失败）。
    """
    return validate_procedure(
        {
            "schema": 1,
            "title": "Vensim 自检（vensim-skill）",
            "subtitle": "启动并打开示例 → 关闭启动对话框 → Check Model → Units Check → 仿真 → 退出",
            "description": (
                "由 vensim-selftest 生成的真机冒烟手册。按真实 Vensim PLE 11.1.0（Wine 实测）的操作顺序编写："
                "命令行带模型路径直接打开；每次启动先关更新检查提示（No）与 About（Close）、自动备份提示（如有）；"
                "Ctrl+T 后读取结果框文本「Model is OK.」；Ctrl+U 同理；Ctrl+R 后核对模型目录生成新的 .vdfx；"
                "只用到键盘操作，PLE 就能跑（命令脚本仅 DSS，不在此过程里）。"
            ),
            "author": "vensim-skill",
            "model": "assets/examples/inventory_zh.mdl",
            "steps": [
                {
                    "id": "launch",
                    "title": "启动 Vensim 并打开示例模型",
                    "action": {
                        "type": "launch",
                        "window": "Vensim.*:.*:",
                        "timeout": 50,
                        "args": ["{model}"],
                    },
                    "instruction": "启动本机 Vensim，命令行参数直接带上示例模型路径（实测 venPLE64.exe <model.mdl> 可直接打开；主窗标题变成「Vensim … : 模型名 : Workbench Variable : 变量」）。",
                    "expect": "出现标题含模型名与 Workbench Variable 的主窗口；约 6–9 秒内弹出更新检查提示与 About 窗口。",
                    "screenshot": False,
                },
                {
                    "id": "dismiss_updates",
                    "title": "关闭更新检查提示",
                    "action": {
                        "type": "dismiss",
                        "button": "No",
                        "window": ".*",
                        "timeout": 0.5,
                        "optional": True,
                    },
                    "instruction": "每次启动弹出「Check for updates」对话框（问题句 + Yes/No 按钮），点 No。",
                    "expect": "更新检查提示消失；若该偏好已关闭则不出现。",
                },
                {
                    "id": "dismiss_about",
                    "title": "关闭 About 窗口",
                    "action": {
                        "type": "dismiss",
                        "button": "Close",
                        "window": ".*",
                        "timeout": 0.5,
                        "optional": True,
                    },
                    "instruction": "在「Vensim Splash」About 窗口点 Close（窗口里有版本、序列号和功能图标）。",
                    "expect": "About 关闭，露出主窗口。",
                },
                {
                    "id": "dismiss_autosave",
                    "title": "处理自动备份提示（如有）",
                    "action": {
                        "type": "dismiss",
                        "button": "No",
                        "window": ".*",
                        "timeout": 0.5,
                        "optional": True,
                    },
                    "instruction": "模型目录有 *.3vmfx 自动备份时 Vensim 会问是否打开备份，选 No；没有该提示时跳过（该步不截图）。",
                    "expect": "无自动备份提示，或已选 No。",
                },
                {
                    "id": "main",
                    "title": "确认主窗口就绪",
                    "action": {
                        "type": "wait_window",
                        "window": "Vensim.*:.*:",
                        "expect_title": "Workbench Variable",
                        "timeout": 30,
                    },
                    "instruction": "确认主窗口标题为「Vensim … : 模型名 : Workbench Variable : 变量」。",
                    "expect": "主窗口标题含 Workbench Variable。",
                    "screenshot": False,
                },
                {
                    "id": "check",
                    "title": "Check Model",
                    "action": {"type": "check_model", "timeout": 10},
                    "instruction": "按 Ctrl+T（Model > Check Model），等待「Message from Vensim」结果框。",
                    "expect": "结果对话框文本含「Model is OK.」。",
                },
                {
                    "id": "dismiss_check",
                    "title": "关闭 Check Model 结果框",
                    "action": {
                        "type": "dismiss",
                        "button": "OK",
                        "window": ".*",
                        "timeout": 0.5,
                        "optional": True,
                    },
                    "instruction": "结果对话框点 OK（按钮文字匹配，不会误点 Static 文本）。",
                    "expect": "结果框关闭。",
                },
                {
                    "id": "units",
                    "title": "Units Check",
                    "action": {"type": "units_check", "timeout": 10},
                    "instruction": "按 Ctrl+U（Model > Units Check），等待结果框。",
                    "expect": "结果对话框文本含「Units are OK」。",
                },
                {
                    "id": "dismiss_units",
                    "title": "关闭 Units Check 结果框",
                    "action": {
                        "type": "dismiss",
                        "button": "OK",
                        "window": ".*",
                        "timeout": 0.5,
                        "optional": True,
                    },
                    "instruction": "结果对话框点 OK。",
                    "expect": "结果框关闭。",
                },
                {
                    "id": "run",
                    "title": "运行仿真",
                    "action": {"type": "run_simulation", "timeout": 15},
                    "instruction": "按 Ctrl+R（工具栏 Run）。目录里已有 current.vdfx 时会弹覆盖询问，驱动自动点 Yes。",
                    "expect": "模型目录出现新的 current.vdfx / *.vdfx。",
                    "screenshot": False,
                },
                {
                    "id": "quit",
                    "title": "退出 Vensim",
                    "action": {"type": "quit"},
                    "instruction": "发送 WM_CLOSE 并结束 Vensim 进程（Wine 下 Alt+F4 不可靠）。",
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
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    # 在输出目录里放一份干净的示例模型副本：避免把 current.vdfx / *.3vmfx 写进仓库，也避免旧结果触发覆盖询问
    work_model = output_dir / "model" / "inventory_zh.mdl"
    work_model.parent.mkdir(parents=True, exist_ok=True)
    source_model = SKILL_ROOT / "assets/examples/inventory_zh.mdl"
    work_model.write_bytes(source_model.read_bytes())
    for leftover in work_model.parent.glob("current.vdf*"):
        leftover.unlink(missing_ok=True)
    for leftover in work_model.parent.glob("*.3vmfx"):
        leftover.unlink(missing_ok=True)
    procedure = selftest_procedure()
    procedure["steps"][0]["action"].update({"exe": exe} if exe else {})
    from vensim_driver import WindowsDriver

    driver = WindowsDriver()
    checks = []
    error = None
    report = None
    manual_doc = None
    progress = _stderr_logger(bool(getattr(args, "quiet", False)))
    try:
        report = run_procedure(
            procedure,
            PROCEDURE_DIR / "selftest.json",
            output_dir,
            driver,
            model_path=work_model,
            edition=edition,
            candidate=candidate,
            exe=exe,
            log=progress,
            total_timeout=float(getattr(args, "timeout", 300.0) or 0) or None,
        )
        manual_doc = json.loads(Path(report["manual"]).read_text(encoding="utf-8"))
        for step in manual_doc["steps"]:
            checks.append(
                {
                    "name": f"step {step['index']:02d} {step['title']}",
                    "status": "PASS" if step["status"] == "ok" else "FAIL",
                    "detail": step.get("action_text") or step.get("error") or "",
                }
            )
        for step in report["screenshots"]:
            usable = step["usable"]
            # 真实截图链路（WindowsDriver）必须有 Pillow，usable 不会是 None；
            # None 只出现在无 Pillow 的单元测试假驱动里，这时不当作失败。
            status = "PASS" if step["file"] and usable is not False else "FAIL"
            checks.append(
                {
                    "name": f"step screenshot {step['file']}",
                    "status": status,
                    "detail": (
                        f"{step['width']}×{step['height']}；后端 {step.get('backend')}；"
                        f"{step['quality_note']}"
                    ),
                }
            )
    except Exception as exc:  # noqa: BLE001 - 自检要把失败原因原样报告给用户
        error = f"{type(exc).__name__}: {exc}"
    finally:
        if hasattr(driver, "close"):
            driver.close()
    result_file = report.get("result_file") if report else None
    if report is not None and not report.get("ok", False):
        error = error or f"{report.get('error')}"
    steps_total = len(manual_doc["steps"]) if manual_doc else 0
    steps_passed = (
        sum(1 for item in manual_doc["steps"] if item["status"] == "ok") if manual_doc else 0
    )
    passed = (
        error is None
        and report is not None
        and report.get("ok", False)
        and not report.get("timed_out")
        and bool(result_file)
        and bool(checks)
        and all(item["status"] == "PASS" for item in checks)
    )
    selftest = {
        "pass": passed,
        "error": error,
        "edition": edition,
        "edition_name": EDITION_NAMES.get(edition, edition),
        "exe": exe,
        "output_dir": str(args.output_dir),
        "result_file": result_file,
        "timed_out": bool(report.get("timed_out")) if report else False,
        "summary": {
            "steps_total": steps_total,
            "steps_passed": steps_passed,
            "screenshots": len(report["screenshots"]) if report else 0,
            "checks_passed": sum(1 for item in checks if item["status"] == "PASS"),
            "checks_total": len(checks),
        },
        "checks": checks,
        "model": str(work_model),
    }
    if output_dir.exists():
        atomic_write(
            output_dir / "selftest_report.json",
            (json.dumps(selftest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
            overwrite=True,
        )
    # stdout 只输出这一个 JSON 对象（可直接 json.loads）；人类可读的明细走 stderr
    _emit_json(selftest, getattr(args, "out_json", None))
    if not getattr(args, "quiet", False):
        for item in checks:
            print(f"[{item['status']}] {item['name']}: {item['detail']}", file=sys.stderr)
    if error:
        print(f"[FAIL] {error}", file=sys.stderr)
    if passed:
        return 0
    return 5 if selftest["timed_out"] else 1


def main_info(argv=None) -> int:
    configure_stdio()
    parser = argparse.ArgumentParser(
        prog="skill.sh vensim-info", description="检测本机 Vensim 版本与功能门控"
    )
    parser.add_argument("--edition", choices=["ple", "ple+", "pro", "dss", "reader"])
    parser.add_argument("--vensim-exe", help="指定 Vensim 可执行文件路径")
    parser.add_argument("--out-json", help="把同一份 JSON 同时写到该文件")
    parser.add_argument("--quiet", action="store_true", help="只保留 stdout 的 JSON")
    args = parser.parse_args(argv)
    return command_vensim_info(args.edition, args.vensim_exe, args.out_json, args.quiet)


def main_capture(argv=None) -> int:
    configure_stdio()
    parser = argparse.ArgumentParser(
        prog="skill.sh capture", description="截取当前 Vensim 窗口为 PNG（Windows）"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--window", default="Vensim", help="窗口标题正则，默认 Vensim")
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--out-json", help="把同一份 JSON 同时写到该文件")
    args = parser.parse_args(argv)
    return command_capture(args)


def main_manual(argv=None) -> int:
    configure_stdio()
    parser = argparse.ArgumentParser(
        prog="skill.sh manual", description="按过程文件驱动 Vensim 并生成操作手册"
    )
    parser.add_argument("procedure", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--model", help="覆盖过程文件里的 model 路径")
    parser.add_argument("--edition", choices=["ple", "ple+", "pro", "dss", "reader"])
    parser.add_argument("--vensim-exe", help="Vensim 可执行文件路径")
    parser.add_argument("--out-json", help="把同一份 JSON 同时写到该文件")
    parser.add_argument(
        "--quiet", action="store_true", help="不输出进度日志（只留 stdout 的 JSON）"
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=300.0,
        help="整个过程的超时（秒），默认 300；超时退出码 5",
    )
    parser.add_argument(
        "--check", action="store_true", help="只做格式和版本门控校验，不启动 Vensim"
    )
    args = parser.parse_args(argv)
    if not args.check and args.output_dir is None:
        parser.error("--output-dir 必填（或用 --check 只做校验）")
    return command_manual(args)


def main_selftest(argv=None) -> int:
    configure_stdio()
    parser = argparse.ArgumentParser(
        prog="skill.sh vensim-selftest", description="真实 Vensim 真机自检并生成小手册"
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--edition", choices=["ple", "ple+", "pro", "dss", "reader"])
    parser.add_argument("--vensim-exe", help="Vensim 可执行文件路径")
    parser.add_argument("--out-json", help="把结果 JSON 同时写到该文件")
    parser.add_argument(
        "--quiet", action="store_true", help="不输出进度与明细（只留 stdout 的 JSON）"
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=300.0,
        help="整体超时（秒），默认 300；超时退出码 5",
    )
    return command_selftest(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(0)
