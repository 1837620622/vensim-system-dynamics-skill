"""Vensim 版本/版本类型检测与官方功能矩阵（PLE / PLE+ / Professional / DSS / Model Reader）。

功能矩阵逐行取自 Ventana Systems 官方 Comparison Chart（查阅日期 2027-01-01），
命令脚本、.cin 变更文件与 .vgd 图集的版本边界另取自以下官方页面：

- Comparison Chart: https://vensim.com/comparison-chart-for-vensim-configurations/
- DSS Supplement (Command Scripts 列为 DSS 许可功能): https://vensim.com/documentation/dss_supplement.html
- Constant Input Files 标题注明 "Not PLE or PLE Plus": https://www.vensim.com/documentation/cin_files.html
- Custom Graph Control Panel 的 Graphset Control 注明 "Not PLE or PLE Plus":
  https://www.vensim.com/documentation/customgraphcontrol.html
- Model Menu（PLE / PLE Plus 没有 Simulation Control 对话框）: https://www.vensim.com/documentation/24070.html
- Using models with Vensim PLE（单视图限制、不支持下标）:
  https://www.vensim.com/documentation/usr19_using_models_with_vensim_ple.html

检测到的安装信息只来自本机可读的公开位置：Windows 卸载注册表键里的 DisplayName /
DisplayVersion / InstallLocation、可执行文件的版本资源（version.dll）、Program Files 下的
Vensim* 目录；macOS 上的 /Applications/*Vensim*.app 的 Info.plist。
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

CHECKED = "2027-01-01"
SOURCES = {
    "comparison": "https://vensim.com/comparison-chart-for-vensim-configurations/",
    "dss_supplement": "https://vensim.com/documentation/dss_supplement.html",
    "cin_files": "https://www.vensim.com/documentation/cin_files.html",
    "custom_graph_control": "https://www.vensim.com/documentation/customgraphcontrol.html",
    "model_menu": "https://www.vensim.com/documentation/24070.html",
    "ple_models": "https://www.vensim.com/documentation/usr19_using_models_with_vensim_ple.html",
    "shortcuts": "https://vensim.com/documentation/shortcuts.html",
    "supported_commands": "https://www.vensim.com/documentation/ref_cmd_supported.html",
}

EDITIONS = ("ple", "ple+", "pro", "dss", "reader", "unknown")
EDITION_NAMES = {
    "ple": "Vensim PLE",
    "ple+": "Vensim PLE Plus",
    "pro": "Vensim Professional",
    "dss": "Vensim DSS",
    "reader": "Vensim Model Reader",
    "unknown": "未知版本",
}
EDITION_ORDER = ("ple", "ple+", "pro", "dss")

# feature key -> (中文标签, 支持的版本集合, 官方依据)
_ALL = {"ple", "ple+", "pro", "dss", "reader"}
_EDIT = {"ple", "ple+", "pro", "dss"}
FEATURES = {
    "simulate": ("仿真", _ALL, "comparison"),
    "synthesim": ("SyntheSim", _ALL, "comparison"),
    "sketch_editor": ("草图编辑器", _EDIT, "comparison"),
    "cld": ("因果回路图", _ALL, "comparison"),
    "stock_flow": ("存量流量图", _ALL, "comparison"),
    "tree_diagram": ("树状图", _ALL, "comparison"),
    "document_tool": ("Document Tool", _ALL, "comparison"),
    "loop_identification": ("回路识别", _ALL, "comparison"),
    "equation_editor": ("方程编辑器", _EDIT, "comparison"),
    "builtin_functions": ("内置函数", _EDIT, "comparison"),
    "units_check": ("Units Check", _EDIT, "comparison"),
    "check_model": ("Model > Check Model", _EDIT, "comparison"),
    "causal_tracing": ("Causal Tracing", _ALL, "comparison"),
    "reality_check": ("Reality Check", _ALL, "comparison"),
    "graphs": ("图形输出", _ALL, "comparison"),
    "tables": ("表格输出", _ALL, "comparison"),
    "run_compare": ("两次运行对比", _ALL, "comparison"),
    "multiple_views_view": ("多视图显示", _ALL, "comparison"),
    "io_sketch_objects": ("输入/输出草图对象", _ALL, "comparison"),
    "gaming": ("Gaming", {"ple+", "pro", "dss", "reader"}, "comparison"),
    "sensitivity_monte_carlo": (
        "敏感性/Monte Carlo 仿真",
        {"ple+", "pro", "dss", "reader"},
        "comparison",
    ),
    "external_data": ("外部数据导入导出", {"ple+", "pro", "dss", "reader"}, "comparison"),
    "live_data": ("实时数据连接", {"ple+", "pro", "dss", "reader"}, "comparison"),
    "discrete_event_functions": ("离散事件函数", {"pro", "dss", "reader"}, "comparison"),
    "editable_sketch_toolsets": ("可编辑草图画具", {"pro", "dss"}, "comparison"),
    "hide_sketch": ("隐藏草图元素", {"ple+", "pro", "dss", "reader"}, "comparison"),
    "simulation_control_dialog": ("Simulation Control 对话框", {"pro", "dss"}, "model_menu"),
    "partial_model_simulation": ("部分模型仿真", {"pro", "dss"}, "comparison"),
    "histograms": ("直方图", {"pro", "dss", "reader"}, "comparison"),
    "calibration": ("模型校准（优化）", {"pro", "dss", "reader"}, "comparison"),
    "policy_optimization": ("政策优化", {"pro", "dss", "reader"}, "comparison"),
    "subscripts": ("下标数组（最多 8 维）", {"pro", "dss", "reader"}, "comparison"),
    "bar_graphs": ("柱状图", {"pro", "dss", "reader"}, "comparison"),
    "summary_statistics": ("汇总统计", {"pro", "dss", "reader"}, "comparison"),
    "text_editor": ("文本编辑器", {"pro", "dss"}, "comparison"),
    "macros": ("用户宏", {"pro", "dss", "reader"}, "comparison"),
    "sub_models": ("子模型", {"pro", "dss"}, "comparison"),
    "multicore_sensitivity": ("多核敏感性/优化", {"dss"}, "comparison"),
    "run_configuration_manager": ("运行配置管理器", {"dss"}, "comparison"),
    "venapp_builder": ("图形化 Venapp 构建器", {"dss"}, "comparison"),
    "dde": ("动态数据交换 DDE", {"dss"}, "comparison"),
    "publish_web": ("发布到网页", {"dss"}, "comparison"),
    "dll_configuration": ("DLL 配置", {"dss", "reader"}, "comparison"),
    # 以下来自专题官方页面的明确版本标注
    "command_script": ("命令脚本 (.cmd)", {"dss"}, "dss_supplement"),
    "cin_changes_file": ("变更文件 (.cin)", {"pro", "dss"}, "cin_files"),
    "vgd_graphset_load": ("独立 .vgd 图集载入", {"ple+", "pro", "dss"}, "custom_graph_control"),
    "dll_interface": ("Vensim DLL 调用", {"dss", "reader"}, "dss_supplement"),
}

# 各功能的中文说明（缺功能时的报错用）
FEATURE_HINTS = {
    "command_script": "命令脚本只在 Vensim DSS 中执行（Ventana DSS Supplement；官方论坛确认其他版本不支持）",
    "cin_changes_file": ".cin 变更文件在官方文档里标注 Not PLE or PLE Plus",
    "vgd_graphset_load": "独立 .vgd 图集的控制面板载入官方注明 Not PLE or PLE Plus",
    "sensitivity_monte_carlo": "官方对照表：敏感性/Monte Carlo 仿真不在 PLE 中",
    "calibration": "官方对照表：模型校准（优化）不在 PLE / PLE Plus 中",
    "policy_optimization": "官方对照表：政策优化不在 PLE / PLE Plus 中",
    "subscripts": "官方文档：带下标的模型在 PLE 中能打开结构但不能仿真，PLE 也不支持建立下标",
    "external_data": "官方对照表：外部数据导入导出不在 PLE 中",
    "hide_sketch": "官方对照表：隐藏草图元素不在 PLE 中",
}


class EditionError(RuntimeError):
    """当前 Vensim 版本不支持所要求的操作。"""


def edition_from_text(text: str) -> str:
    """从窗口标题、安装名、可执行文件名等猜版本类型（最具体的优先）。"""
    value = (text or "").lower()
    if "reader" in value:
        return "reader"
    if "dss" in value:
        return "dss"
    if "professional" in value or re.search(r"\bpro\b", value) or "vensimpro" in value:
        return "pro"
    if "ple plus" in value or "pleplus" in value or "ple+" in value or "ple_plus" in value:
        return "ple+"
    if re.search(r"\bple\b", value) or "personal learning" in value or "vensimple" in value:
        return "ple"
    return "unknown"


def feature_supported(feature: str, edition: str) -> bool:
    if feature not in FEATURES:
        raise KeyError(f"未知功能: {feature}")
    return edition in FEATURES[feature][1]


def capabilities(edition: str) -> list[str]:
    return [key for key, (_, supported, _) in FEATURES.items() if edition in supported]


def missing_features(edition: str, required) -> list[str]:
    return [item for item in required if not feature_supported(item, edition)]


def describe_missing(edition: str, missing) -> str:
    parts = []
    for item in missing:
        label, _, source = FEATURES[item]
        hint = FEATURE_HINTS.get(item, "")
        line = f"{label}（{item}）不被 {EDITION_NAMES.get(edition, edition)} 支持"
        if hint:
            line += f"：{hint}"
        line += f"；依据 {SOURCES[source]}（查阅 {CHECKED}）"
        parts.append(line)
    return "；".join(parts)


def require_features(edition: str, required) -> None:
    """版本门控：缺少任一功能时抛出 EditionError，消息带官方依据。"""
    missing = missing_features(edition, required)
    if missing:
        raise EditionError(describe_missing(edition, missing))


def edition_index(edition: str) -> int | None:
    return EDITION_ORDER.index(edition) if edition in EDITION_ORDER else None


def require_min_edition(edition: str, minimum: str) -> None:
    """按 PLE < PLE+ < Pro < DSS 的顺序检查最低版本；Reader / unknown 一律不通过。"""
    current = edition_index(edition)
    needed = edition_index(minimum)
    if needed is None:
        raise ValueError(f"未知的最低版本: {minimum}")
    if current is None or current < needed:
        raise EditionError(
            f"该过程要求至少 {EDITION_NAMES[minimum]}，检测到的是 "
            f"{EDITION_NAMES.get(edition, edition)}"
        )


# ---------------------------------------------------------------------------
# 本机检测
# ---------------------------------------------------------------------------


def _version_from_filename(exe: Path) -> dict:
    """Windows 可执行文件版本资源（version.dll，只读）。非 Windows 或失败时返回空。"""
    info = {}
    if os.name != "nt":
        return info
    try:
        import ctypes
        from ctypes import wintypes

        version_dll = ctypes.WinDLL("version", use_last_error=True)
        path = str(exe)
        size = version_dll.GetFileVersionInfoSizeW(path, None)
        if not size:
            return info
        buffer = ctypes.create_string_buffer(size)
        if not version_dll.GetFileVersionInfoW(path, 0, size, buffer):
            return info

        class VS_FIXEDFILEINFO(ctypes.Structure):
            _fields_ = [
                ("dwSignature", wintypes.DWORD),
                ("dwStrucVersion", wintypes.DWORD),
                ("dwFileVersionMS", wintypes.DWORD),
                ("dwFileVersionLS", wintypes.DWORD),
                ("dwProductVersionMS", wintypes.DWORD),
                ("dwProductVersionLS", wintypes.DWORD),
                ("dwFileFlagsMask", wintypes.DWORD),
                ("dwFileFlags", wintypes.DWORD),
                ("dwFileOS", wintypes.DWORD),
                ("dwFileType", wintypes.DWORD),
                ("dwFileSubtype", wintypes.DWORD),
                ("dwFileDateMS", wintypes.DWORD),
                ("dwFileDateLS", wintypes.DWORD),
            ]

        pointer = ctypes.c_void_p()
        length = wintypes.UINT()
        if version_dll.VerQueryValueW(buffer, "\\", ctypes.byref(pointer), ctypes.byref(length)):
            fixed = ctypes.cast(pointer, ctypes.POINTER(VS_FIXEDFILEINFO)).contents
            file_version = (
                f"{fixed.dwFileVersionMS >> 16}.{fixed.dwFileVersionMS & 0xFFFF}."
                f"{fixed.dwFileVersionLS >> 16}.{fixed.dwFileVersionLS & 0xFFFF}"
            )
            info["file_version"] = file_version

        def query(language: str, key: str):
            sub_block = f"\\StringFileInfo\\{language}\\{key}"
            value_ptr = ctypes.c_void_p()
            value_len = wintypes.UINT()
            if version_dll.VerQueryValueW(
                buffer, sub_block, ctypes.byref(value_ptr), ctypes.byref(value_len)
            ):
                if value_ptr.value:
                    return ctypes.wstring_at(value_ptr.value, value_len.value).rstrip("\x00")
            return None

        for language in ("040904b0", "040904e4", "04090000", "00000000"):
            product = query(language, "ProductName")
            if product:
                info["product_name"] = product
                info["version"] = query(language, "ProductVersion") or info.get("file_version")
                break
    except Exception:  # noqa: BLE001 - 版本资源读取失败不影响文件发现
        return info
    return info


def _windows_registry_entries() -> list[dict]:
    """读取 Inno Setup 写入的卸载注册表键（DisplayName / DisplayVersion / InstallLocation）。"""
    entries = []
    if os.name != "nt":
        return entries
    try:
        import winreg
    except ImportError:
        return entries
    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
        ),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for root, path in roots:
        try:
            with winreg.OpenKey(root, path) as key:
                index = 0
                while True:
                    try:
                        sub_name = winreg.EnumKey(key, index)
                    except OSError:
                        break
                    index += 1
                    try:
                        with winreg.OpenKey(key, sub_name) as sub:
                            values = {}
                            for name in ("DisplayName", "DisplayVersion", "InstallLocation"):
                                try:
                                    values[name] = str(winreg.QueryValueEx(sub, name)[0])
                                except OSError:
                                    continue
                            display = values.get("DisplayName", "")
                            if "vensim" in display.lower():
                                entries.append(
                                    {
                                        "registry_key": f"{path}\\{sub_name}",
                                        **values,
                                    }
                                )
                    except OSError:
                        continue
        except OSError:
            continue
    return entries


def _find_exe_in_dir(folder: Path) -> list[Path]:
    candidates = []
    if folder.is_dir():
        candidates.extend(sorted(folder.glob("vensim*.exe")))
        candidates.extend(sorted(folder.glob("Vensim*.exe")))
    seen, unique = set(), []
    for item in candidates:
        if item.resolve() not in seen:
            seen.add(item.resolve())
            unique.append(item)
    return unique


def _windows_candidates() -> list[dict]:
    candidates = []
    seen_exe = set()
    for entry in _windows_registry_entries():
        location = entry.get("InstallLocation") or ""
        folder = Path(location) if location else None
        exes = _find_exe_in_dir(folder) if folder else []
        if not exes and entry.get("DisplayIcon"):
            icon = entry["DisplayIcon"].split(",")[0].strip().strip('"')
            if icon:
                exes = [Path(icon)]
        for exe in exes:
            if not exe.is_file() or exe.resolve() in seen_exe:
                continue
            seen_exe.add(exe.resolve())
            candidates.append(
                {
                    "exe": str(exe),
                    "install_dir": str(exe.parent),
                    "registry": entry,
                    "source": "registry",
                }
            )
    for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if not root:
            continue
        for folder in sorted(Path(root).glob("Vensim*")):
            for exe in _find_exe_in_dir(folder):
                if exe.resolve() in seen_exe:
                    continue
                seen_exe.add(exe.resolve())
                candidates.append(
                    {
                        "exe": str(exe),
                        "install_dir": str(folder),
                        "registry": None,
                        "source": "program_files",
                    }
                )
    return candidates


def _macos_candidates() -> list[dict]:
    import plistlib

    candidates = []
    for root in (Path("/Applications"), Path.home() / "Applications"):
        for app in sorted(root.glob("*Vensim*.app")):
            info = app / "Contents/Info.plist"
            version = None
            if info.is_file():
                try:
                    meta = plistlib.loads(info.read_bytes())
                    version = meta.get("CFBundleShortVersionString") or meta.get("CFBundleVersion")
                except Exception:  # noqa: BLE001 - plist 损坏时保留路径
                    version = None
            candidates.append(
                {
                    "exe": str(app),
                    "install_dir": str(app.parent),
                    "registry": None,
                    "source": "applications",
                    "version": version,
                }
            )
    return candidates


def detect_installed() -> dict:
    """列出本机检测到的 Vensim 安装（不改动系统，只读）。"""
    platform_name = sys.platform
    candidates = []
    if os.name == "nt":
        raw = _windows_candidates()
        for item in raw:
            resource = _version_from_filename(Path(item["exe"]))
            display = ""
            if item.get("registry"):
                display = " ".join(
                    str(item["registry"].get(key, ""))
                    for key in ("DisplayName", "DisplayVersion", "InstallLocation")
                )
            folder_name = Path(item["exe"]).parent.name + " " + Path(item["exe"]).name
            edition = edition_from_text(
                " ".join([resource.get("product_name", ""), display, folder_name])
            )
            source = "version_resource" if resource.get("product_name") else "name"
            version = (
                resource.get("version")
                or (item.get("registry") or {}).get("DisplayVersion")
                or resource.get("file_version")
            )
            candidates.append(
                {
                    **item,
                    "version": version,
                    "file_version": resource.get("file_version"),
                    "product_name": resource.get("product_name"),
                    "edition": edition,
                    "edition_source": source,
                }
            )
    elif platform_name == "darwin":
        for item in _macos_candidates():
            edition = edition_from_text(Path(item["exe"]).name)
            candidates.append({**item, "edition": edition, "edition_source": "app_name"})
    return {
        "platform": platform_name,
        "supported": os.name == "nt" or platform_name == "darwin",
        "candidates": candidates,
        "sources": SOURCES,
        "checked": CHECKED,
    }


def select_edition(info: dict, override: str | None = None, exe: str | None = None):
    """返回 (edition, candidate)，override 优先；未检测到返回 ("unknown", None)。"""
    if override:
        if override not in EDITIONS or override == "unknown":
            raise ValueError("edition 只能是 ple、ple+、pro、dss 或 reader")
        candidate = None
        for item in info.get("candidates", []):
            if exe and Path(item["exe"]).resolve() == Path(exe).resolve():
                candidate = item
                break
        return override, candidate
    candidates = info.get("candidates", [])
    if exe:
        for item in candidates:
            if Path(item["exe"]).resolve() == Path(exe).resolve():
                return item.get("edition", "unknown"), item
        raise ValueError(f"检测到的 Vensim 安装里没有这个可执行文件: {exe}")
    for wanted in ("dss", "pro", "ple+", "ple"):
        for item in candidates:
            if item.get("edition") == wanted:
                return wanted, item
    if candidates:
        return candidates[0].get("edition", "unknown"), candidates[0]
    return "unknown", None


def format_info(info: dict, edition: str | None = None, candidate: dict | None = None) -> dict:
    """在检测结果上补充选中版本的能力表，供 vensim-info 输出。"""
    report = dict(info)
    if edition is None:
        edition, candidate = select_edition(info)
    report["edition"] = edition
    report["edition_name"] = EDITION_NAMES.get(edition, edition)
    report["selected"] = candidate
    report["capabilities"] = capabilities(edition) if edition != "unknown" else []
    report["missing_features"] = [
        key for key in FEATURES if edition != "unknown" and key not in capabilities(edition)
    ]
    if not info.get("candidates"):
        report["note"] = (
            "未在本机找到 Vensim 安装：Windows 上查找卸载注册表键的 DisplayName 含 Vensim 的项"
            "（HKLM/HKCU 的 Microsoft\\Windows\\CurrentVersion\\Uninstall 及 WOW6432Node）"
            "和 Program Files 下的 Vensim* 目录；macOS 上查找 /Applications/*Vensim*.app。"
            "可以用 --edition 或 --vensim-exe 显式指定。"
        )
    return report
