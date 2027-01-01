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
    "wine_observed": "本地便携 Wine 11.23 前缀内真实 Vensim PLE 11.1.0 x64 实测（2027-01-01，见 VENSIM_EDITIONS.md 第 4 节）",
}

# 真实 Vensim PLE 11.1.0（Wine 11.23 便携前缀）上观察到的登记/功能/启动对话框事实，供检测与门控参考。
WINE_OBSERVED = {
    "checked": "2027-01-01",
    "environment": (
        "Wine 11.23 + Xvfb 下真实 Vensim PLE 11.1.0 x64（Build TK-2026-11-20.561，"
        "Serial Number 9999，Registered To: Academic Use Only，Company: Chuankang）"
    ),
    "about_enabled": [
        "SyntheSim",
        "Causal Tracing",
        "Reality Check",
        "AI companion",
        "Sens2All",
        "XMILE",
    ],
    "about_disabled": [
        "Loop analysis",
        "Sim replay",
        "Gaming",
        "Subscripts/Arrays",
        "Sensitivity",
        "External data",
        "Optimisation",
        "MCMC",
        "Heart of the System",
        "Kalman filtering",
        "Multi-core",
        "User interfaces",
        "Publish to web",
        "DLL",
        "External functions",
        "ODBC",
    ],
    "differences_from_chart": [
        "SyntheSim / Causal Tracing / Reality Check：官方对照表 PLE 标可用，About 也亮，一致。",
        "Loop Identification vs Loop analysis：官方对照表把 Loop Identification 列为 PLE 可用，但 PLE 11.1.0 About 里 Loop analysis 置灰；"
        "两者是否同一功能未核实，矩阵保留 loop_identification 并单列 loop_analysis（PLE 不可用，其它版本未核实）。",
        "Sens2All、XMILE、AI companion：About 在 PLE 里亮起，但官方对照表未列或把敏感性列为 PLE+ 以上；"
        "sens2all 门控仍按官方表（sensitivity_monte_carlo 需要 PLE+），xmile/ai_companion 仅如实展示，其它版本未核实。",
        "Sim replay、Heart of the System、User interfaces、External functions、ODBC、Kalman filtering 在 About 置灰，"
        "矩阵补记这些键（除 Kalman 官方列 Pro/DSS 外，其它版本归属未核实）。",
        "MCMC、Multi-core、Optimisation、DLL、External data、Publish to web、Gaming、Subscripts/Arrays 置灰，与官方表一致。",
    ],
    "startup_dialogs": (
        "每次启动约 6–9 秒内先后出现顶层窗口：#32770「Check for updates」（Static 问题句 + Button &Yes/&No）、"
        "wxWindowNR「Vensim Splash」（About：Check Now / Close / Check for updates on startup）与主窗；"
        "Wine 下主窗最大化 GetWindowRect=[-4,-4,1924,1084]（1928×1088）。模型目录有 *.3vmfx 自动备份时"
        "打开模型前还会询问是否打开备份；目录里已有 current.vdfx 时 Ctrl+R 会弹「Question from Vensim」"
        "（Dataset current.vdf already exists，Yes/No/Cancel）。"
    ),
    "confirmed_actions": (
        "命令行 venPLE64.exe <model.mdl> 直接打开模型；Ctrl+T →「Message from Vensim」对话框 Static「Model is OK.」；"
        "Ctrl+U →「Units are OK」或错误计数；Ctrl+R 运行在模型同目录生成 current.vdfx（6,603 B）与 <model>.3vmfx；"
        "点草图变量后点左侧 Causes Strip 出堆叠结果图；图窗口 Ctrl+S 保存 PNG（226×467，中文标题正常）；"
        "PrintWindow(hwnd, hdc, 2) 在 Wine 下可用（1928×1088，与整屏抓取裁 4px 边框逐像素相等）；"
        "focus 时 ShowWindow(SW_RESTORE) 会把最大化窗口缩回 800×600；quit 的 Alt+F4 在 Wine 下不可靠。"
    ),
    "verified_scope": "以上在 Wine 11.23 + Xvfb 下真实 Vensim PLE 11.1.0 上验证；真实 Windows 桌面环境尚未验证。",
    "sketch_renderer": {
        "finding": (
            "Vensim 11.1.0 默认草图渲染器（Windows 草图绘制重写）在 Wine 11.23 下把 shape=1 "
            "单控制点圆弧箭头续画成横穿画布的长直线（官方 reference_models 的 teacup.mdl、"
            "health_model.mdl 与旧式示例同样复现）；直线箭头、双线管道与 shape=3 多点折线不受影响。"
            "真实 Windows 桌面是否同样表现未验证。"
        ),
        "compatible_graphics": (
            "View 菜单 → Compatible graphics（会话内切换）可立即恢复正常圆弧；venple.ini [vensim] "
            "Renderer=1 实测等效（0=默认，1=兼容图形）。"
        ),
        "workaround": (
            "本技能 build/layout 默认把圆弧箭头写成官方 Sketch Object 的 shape=3 Polyline Arrow"
            "（中间点 4~16 个，沿裁剪后的圆弧取样）：在 Vensim 11.1.0 默认与 Compatible graphics "
            "渲染器下均正常显示（已实测），且沿用 V300 规范的 Vensim 9/10 按官方文档同样支持该写法"
            "（本环境没有 9/10 可执行文件，未实跑）。"
        ),
        "zoom_and_dpi": (
            "草图头 $ 行的 ppix,ppiy 写 96（当前环境 DPI）；写 72 的官方 teacup.mdl 在 11.1.0 里"
            "默认打开为 Zoom Level 6%。zoom 写 5 表示 fit to screen（实测 inventory 填满窗口，394%）。"
        ),
        "wine_ui_font": (
            "Wine 下 Vensim 的 wx 界面控件字体（MS Shell Dlg/Tahoma）缺中文字形，Select View、"
            "标题栏等显示为方块；注册表 HKCU\\Software\\Wine\\Fonts\\Replacements 把 "
            "MS Shell Dlg / MS Shell Dlg 2 / Tahoma / Microsoft Sans Serif / Arial / Segoe UI "
            "映射到 Vensim Sans SC 后中文正常。真实 Windows 不需要此步。"
        ),
    },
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
    # 以下键来自真实 Vensim PLE 11.1.0 About 对话框图标（2027-01-01 实测）；官方对照表没有逐项列出，
    # 除 PLE 的可见状态外，其它版本的归属未核实，只在矩阵与 vensim-info 中如实展示。
    "xmile": ("XMILE 导入导出", _ALL, "wine_observed"),
    "ai_companion": ("AI companion", _ALL, "wine_observed"),
    "sens2all": ("Sens2All", _ALL, "wine_observed"),
    "loop_analysis": ("Loop analysis（About 图标）", {"pro", "dss"}, "wine_observed"),
    "sim_replay": ("Sim replay", {"pro", "dss"}, "wine_observed"),
    "heart_of_system": ("Heart of the System", {"pro", "dss"}, "wine_observed"),
    "kalman_filtering": ("Kalman filtering", {"pro", "dss", "reader"}, "wine_observed"),
    "user_interfaces": ("User interfaces", {"pro", "dss"}, "wine_observed"),
    "external_functions": ("External functions", {"dss"}, "wine_observed"),
    "odbc": ("ODBC", {"dss"}, "wine_observed"),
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
    "loop_analysis": "Vensim PLE 11.1.0 的 About 里 Loop analysis 置灰；官方对照表只列 Loop Identification 在 PLE 可用，两者是否同一功能未核实，按实测单独记此键",
    "sens2all": "Vensim PLE 11.1.0 的 About 里 Sens2All 亮起，但官方对照表把敏感性/Monte Carlo 列为 PLE+ 以上；门控仍按官方表，不用它给 PLE 放行敏感性/校准",
    "xmile": "Vensim PLE 11.1.0 的 About 里 XMILE 亮起；官方对照表未列该项，其它版本未核实",
    "ai_companion": "Vensim PLE 11.1.0 的 About 里 AI companion 亮起；官方对照表未列该项，其它版本未核实",
    "sim_replay": "Vensim PLE 11.1.0 的 About 里 Sim replay 置灰；其它版本未核实",
    "heart_of_system": "Vensim PLE 11.1.0 的 About 里 Heart of the System 置灰；其它版本未核实",
    "kalman_filtering": "Vensim PLE 11.1.0 的 About 里 Kalman filtering 置灰；官方对照表列为 Pro/DSS 功能",
    "user_interfaces": "Vensim PLE 11.1.0 的 About 里 User interfaces 置灰；其它版本未核实",
    "external_functions": "Vensim PLE 11.1.0 的 About 里 External functions 置灰",
    "odbc": "Vensim PLE 11.1.0 的 About 里 ODBC 置灰",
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
    if (
        "venple" in value
        or re.search(r"\bple\b", value)
        or "personal learning" in value
        or "vensimple" in value
    ):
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


def normalize_version_text(value: str) -> str:
    """把版本资源里的逗号分隔版本（如 "11,1,0,0"）规范成点分 "11.1.0.0"。"""
    return re.sub(r"\s*,\s*", ".", (value or "").strip())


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
                raw_version = query(language, "ProductVersion")
                info["version"] = (
                    normalize_version_text(raw_version) if raw_version else info.get("file_version")
                )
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
                            for name in (
                                "DisplayName",
                                "DisplayVersion",
                                "InstallLocation",
                                "DisplayIcon",
                            ):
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
        for pattern in (
            "vensim*.exe",
            "Vensim*.exe",
            "ven*.exe",
            "Ven*.exe",
            "VEN*.exe",
        ):
            candidates.extend(sorted(folder.glob(pattern)))
    seen, unique = set(), []
    for item in candidates:
        if item.resolve() not in seen:
            seen.add(item.resolve())
            unique.append(item)
    return unique


# ---------------------------------------------------------------------------
# 登记文件（vrf）与配置文件（venple.ini）：不依赖注册表的回退来源
# ---------------------------------------------------------------------------

VRF_PRODUCT_LABELS = {0x270F: "Academic Use Only", 0x63: "Limited Time Evaluation"}
VRF_PLE_MAGIC = 0xBA4C14C5
VRF_TEXT_OFFSET = 0x26


def vrf_checksum(block: bytes) -> int:
    """Vensim vrf 登记块的校验值（venPLE64.exe 0x5aa9f0 使用的 Fletcher 式哈希）。"""
    value = 0
    for byte in block:
        value = ((value << 4) + byte) & 0xFFFFFFFF
        top = value & 0xF0000000
        if top:
            sar = (top - 0x100000000) >> 24 if top & 0x80000000 else top >> 24
            value ^= (sar & 0xFFFFFFFF) ^ top
        value &= 0xFFFFFFFF
    return value


def _decode_vrf_text(raw: bytes) -> str:
    decoded = bytes((byte - VRF_TEXT_OFFSET) & 0xFF for byte in raw).split(b"\x00")[0]
    for encoding in ("utf-8", "gb18030", "latin-1"):
        try:
            return decoded.decode(encoding)
        except UnicodeDecodeError:
            continue
    return decoded.decode("latin-1", errors="replace")


def _vrf_version_from_name(name: str) -> str | None:
    match = re.fullmatch(r"[a-z]{2}(\d{2})(\d{2})(\d{2})(\d{2})\.vrf", name.lower())
    if not match:
        return None
    major, minor, patch = int(match[1]), int(match[2]), int(match[3])
    return f"{major}.{minor}.{patch}"


def parse_vrf(path) -> dict:
    """解析 Vensim 登记文件 vrf（只读）：产品代码/序列号、用户名、登记名、校验值与版本号。

    登记块位于偏移 0x3C 起的 0x64 字节：0..4 产品代码 LE32（0x270f=9999 学术用途 PLE，
    0x63=99 限时评估），4..0x32 与 0x32..0x60 为逐字节 -0x26 加密的用户名与登记名，
    0x60..0x64 为前 0x60 字节的校验值。0xA0 起为产品 magic（PLE 为 0xba4c14c5）。
    """
    path = Path(path)
    data = path.read_bytes()
    result = {
        "path": str(path),
        "file_size": len(data),
        "version_from_name": _vrf_version_from_name(path.name),
    }
    if len(data) < 0x3C + 0x64:
        result.update({"valid": False, "reason": "文件太短，不是 Vensim 登记文件"})
        return result
    block = data[0x3C : 0x3C + 0x64]
    product = int.from_bytes(block[0:4], "little")
    stored = int.from_bytes(block[0x60:0x64], "little")
    calculated = vrf_checksum(block[:0x60])
    hash_valid = calculated == stored
    result.update(
        {
            "product_code": product,
            "product_hex": hex(product),
            "serial": str(product),
            "product_label": VRF_PRODUCT_LABELS.get(product),
            "checksum_stored": hex(stored),
            "checksum_calculated": hex(calculated),
            "hash_valid": hash_valid,
            "user_name": _decode_vrf_text(block[4:0x32]) if hash_valid else None,
            "registered_to": _decode_vrf_text(block[0x32:0x60]) if hash_valid else None,
            "known_product": product in VRF_PRODUCT_LABELS,
        }
    )
    if len(data) >= 0xAC:
        magic = int.from_bytes(data[0xA0:0xA4], "little")
        result["magic"] = hex(magic)
        result["ple_magic_match"] = magic == VRF_PLE_MAGIC
    if len(data) >= 0xAC + 0x32:
        result["unlock_code_present"] = any(
            byte not in (0, 0xFF) for byte in data[0xAC : 0xAC + 0x32]
        )
    result["valid"] = bool(hash_valid and result["known_product"])
    return result


def _vrf_dirs() -> list[Path]:
    dirs = []
    for env_name in ("PUBLIC", "PUBLIC_DIR"):
        value = os.environ.get(env_name)
        if value:
            dirs.append(Path(value) / "Vensim" / "PLE")
    dirs.append(Path("C:/Users/Public/Vensim/PLE"))
    return dirs


def find_vrfs(directory=None) -> list[Path]:
    r"""列出 Vensim 登记文件（默认 %PUBLIC%\Vensim\PLE\*.vrf）。"""
    directories = [Path(directory)] if directory else _vrf_dirs()
    found = []
    for folder in directories:
        try:
            if folder.is_dir():
                found.extend(sorted(folder.glob("*.vrf")))
        except OSError:
            continue
    seen, unique = set(), []
    for item in found:
        key = str(item).lower()
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def _venple_ini_path() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "Vensim" / "venple.ini"
    return Path.home() / "AppData" / "Roaming" / "Vensim" / "venple.ini"


def read_venple_ini(path=None) -> dict:
    r"""读取 %APPDATA%\Vensim\venple.ini（只读，不改动）。实测该文件只有 [vensim] 段。"""
    path = Path(path) if path else _venple_ini_path()
    result = {"path": str(path), "exists": path.is_file(), "sections": {}}
    if not result["exists"]:
        return result
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        result["error"] = str(exc)
        return result
    section = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith((";", "#")):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            result["sections"].setdefault(section, {})
            continue
        if "=" in line:
            key, _, value = line.partition("=")
            result["sections"].setdefault(section or "", {})[key.strip()] = value.strip()
    renderer = result["sections"].get("vensim", {}).get("Renderer", "")
    renderer_value = renderer.split(",")[0].strip()
    if renderer_value == "1":
        result["sketch_renderer"] = "compatible"
    elif renderer_value == "0":
        result["sketch_renderer"] = "default"
    elif renderer_value:
        result["sketch_renderer"] = renderer_value
    return result


def build_windows_report(exes: list[dict], vrfs: list[dict], ini: dict | None) -> dict:
    """组合 Windows 检测结果（可执行文件候选 + vrf 登记 + venple.ini），不依赖系统调用，便于离线测试。"""
    primary_vrf = next((item for item in vrfs if item.get("valid")), vrfs[0] if vrfs else None)
    candidates = []
    for item in exes:
        resource = item.get("resource") or {}
        exe_path = Path(item["exe"])
        folder_name = exe_path.parent.name + " " + exe_path.name
        registry = item.get("registry") or {}
        display = " ".join(
            str(registry.get(key, ""))
            for key in ("DisplayName", "DisplayVersion", "InstallLocation")
        )
        edition = edition_from_text(
            " ".join([resource.get("product_name", ""), display, folder_name])
        )
        edition_source = "version_resource" if resource.get("product_name") else "name"
        if edition == "unknown" and primary_vrf and primary_vrf.get("valid"):
            # 学术用途（0x270f）与限时评估（0x63）都是 PLE 的产品代码
            edition = "ple"
            edition_source = "vrf_product_code"
        version = (
            resource.get("version")
            or registry.get("DisplayVersion")
            or resource.get("file_version")
            or (primary_vrf or {}).get("version_from_name")
        )
        record = {
            **{key: value for key, value in item.items() if key != "resource"},
            "version": version,
            "file_version": resource.get("file_version"),
            "product_name": resource.get("product_name"),
            "edition": edition,
            "edition_source": edition_source,
        }
        if primary_vrf:
            record["registration"] = {
                "registered_to": primary_vrf.get("registered_to"),
                "user_name": primary_vrf.get("user_name"),
                "serial": primary_vrf.get("serial"),
                "product_label": primary_vrf.get("product_label"),
                "vrf": primary_vrf.get("path"),
                "hash_valid": primary_vrf.get("hash_valid"),
            }
        candidates.append(record)
    report = {
        "platform": sys.platform,
        "supported": os.name == "nt" or sys.platform == "darwin",
        "candidates": candidates,
        "vrfs": vrfs,
        "venple_ini": ini or {},
        "sources": SOURCES,
        "checked": CHECKED,
        "observed_on_real_vensim": WINE_OBSERVED,
    }
    if not candidates:
        hints = []
        if vrfs:
            hints.append(f"发现登记文件 {len(vrfs)} 个（vrf），但没有找到可执行文件")
        if ini and ini.get("exists"):
            hints.append(f"发现配置文件 {ini.get('path')}")
        report["note"] = (
            "未在本机找到 Vensim 可执行文件。Windows 上依次检查：卸载注册表键（DisplayName 含 Vensim，"
            "缺失不报错）、Program Files / Program Files (x86) / %LOCALAPPDATA%\\Programs 下的 "
            "Vensim* 目录（含 venPLE64.exe 等）、%PUBLIC%\\Vensim\\PLE\\*.vrf 登记文件与 "
            "%APPDATA%\\Vensim\\venple.ini（安装包有时不写注册表键，只靠这些文件）。"
            + ("；".join(hints) + "。" if hints else "")
            + "可以用 --edition 或 --vensim-exe 显式指定。"
        )
    return report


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
    roots = []
    for value in (
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
        os.environ.get("LOCALAPPDATA"),
        "C:/Program Files",
        "C:/Program Files (x86)",
        "C:/Program Files (x86)/Vensim",
    ):
        if value:
            candidate = Path(value)
            if os.environ.get("LOCALAPPDATA") and value == os.environ.get("LOCALAPPDATA"):
                candidate = candidate / "Programs"
            roots.append(candidate)
    for root in dict.fromkeys(roots):
        try:
            folders = sorted(root.glob("Vensim*"))
        except OSError:
            continue
        for folder in folders:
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
    """列出本机检测到的 Vensim 安装（只读）。"""
    platform_name = sys.platform
    if os.name == "nt":
        raw = _windows_candidates()
        for item in raw:
            item["resource"] = _version_from_filename(Path(item["exe"]))
        vrfs = []
        for path in find_vrfs():
            try:
                vrfs.append(parse_vrf(path))
            except OSError:
                continue
        ini = read_venple_ini()
        return build_windows_report(raw, vrfs, ini)
    candidates = []
    if platform_name == "darwin":
        for item in _macos_candidates():
            edition = edition_from_text(Path(item["exe"]).name)
            candidates.append({**item, "edition": edition, "edition_source": "app_name"})
    return {
        "platform": platform_name,
        "supported": os.name == "nt" or platform_name == "darwin",
        "candidates": candidates,
        "vrfs": [],
        "venple_ini": {},
        "sources": SOURCES,
        "checked": CHECKED,
        "observed_on_real_vensim": WINE_OBSERVED,
        "note": (
            "未在本机找到 Vensim 安装。Windows 上检查卸载注册表键、Program Files 下的 Vensim* 目录"
            "（venPLE64.exe 等）、C:\\Users\\Public\\Vensim\\PLE\\*.vrf 登记文件与 "
            "%APPDATA%\\Vensim\\venple.ini；macOS 上查找 /Applications/*Vensim*.app。"
            "可以用 --edition 或 --vensim-exe 显式指定。"
        ),
    }


def _explicit_candidate(exe: str) -> dict:
    """把 --vensim-exe 指定的路径构造成候选（读版本资源与文件名判版本类型）。"""
    path = Path(exe)
    resource = _version_from_filename(path) if os.name == "nt" else {}
    folder_name = path.parent.name + " " + path.name
    edition = edition_from_text(" ".join([resource.get("product_name", ""), folder_name]))
    source = "version_resource" if resource.get("product_name") else "name"
    if edition == "unknown":
        edition = "unknown"
    return {
        "exe": str(exe),
        "install_dir": str(path.parent),
        "registry": None,
        "source": "explicit",
        "version": resource.get("version") or resource.get("file_version"),
        "file_version": resource.get("file_version"),
        "product_name": resource.get("product_name"),
        "edition": edition,
        "edition_source": source,
    }


def select_edition(info: dict, override: str | None = None, exe: str | None = None):
    """返回 (edition, candidate)，override 优先；--vensim-exe 指向的路径即使不在自动检测列表里也会成为候选。"""
    if override and (override not in EDITIONS or override == "unknown"):
        raise ValueError("edition 只能是 ple、ple+、pro、dss 或 reader")
    candidates = list(info.get("candidates", []))
    explicit = None
    if exe:
        for item in candidates:
            if Path(item["exe"]).resolve() == Path(exe).resolve():
                explicit = item
                break
        if explicit is None:
            explicit = _explicit_candidate(exe)
    if override:
        return override, explicit
    if exe:
        if explicit.get("edition", "unknown") == "unknown":
            raise ValueError(
                f"无法从 {exe} 判断版本类型：请同时给出 --edition ple|ple+|pro|dss|reader"
            )
        return explicit["edition"], explicit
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
    candidates = list(report.get("candidates", []))
    if candidate is not None and not any(
        Path(item["exe"]).resolve() == Path(candidate["exe"]).resolve()
        for item in candidates
        if item.get("exe")
    ):
        candidates.append(candidate)
    report["candidates"] = candidates
    if candidates:
        report.pop("note", None)
    if not candidates and "note" not in report:
        report["note"] = (
            "未在本机找到 Vensim 安装：Windows 上检查卸载注册表键、Program Files 下的 Vensim* 目录"
            "（含 venPLE64.exe）、%PUBLIC%\\Vensim\\PLE\\*.vrf 登记文件与 venple.ini；"
            "macOS 上查找 /Applications/*Vensim*.app。可以用 --edition 或 --vensim-exe 显式指定。"
        )
    try:
        import font_support

        report["font_diagnostics"] = font_support.vensim_font_diagnostics(
            candidate=candidate, venple_ini=report.get("venple_ini"), edition=edition
        )
    except Exception as exc:  # noqa: BLE001 - 诊断失败不能影响 vensim-info 主结果
        report["font_diagnostics"] = {"error": f"{type(exc).__name__}: {exc}"}
    return report
