"""字体支持：内置思源黑体登记、跨平台回退链、逐字符字形覆盖检查与 Vensim 字体诊断。

策略（详见 references/APPEARANCE.md 与 README「字体与中文显示」）：
- 默认字体是随技能分发的 Source Han Sans SC（思源黑体简体，SIL OFL 1.1），
  位于 assets/fonts/SourceHanSansSC-Regular.otf；它同时含拉丁字形，中西文同一字体、基线一致。
  系统字体只作后备。
- 任何文本在出图前逐字符核对字形（matplotlib FT2Font 字符表）。缺字时先按平台回退链换字体
  （Windows：Microsoft YaHei、SimHei、SimSun、DengXian；macOS：PingFang SC、Songti SC、
  STHeiti；Linux：Noto Sans CJK SC、Source Han Sans SC、WenQuanYi），仍缺字就明确列出缺的
  字符，由 audit、visual --strict 与导出清单/日志报警，不静默画方框。
"""

from __future__ import annotations

import os
import sys
import warnings
from functools import lru_cache
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
BUNDLED_FONT_DIR = SKILL_DIR / "assets/fonts"
BUNDLED_FONT_FILE = BUNDLED_FONT_DIR / "SourceHanSansSC-Regular.otf"
BUNDLED_LICENSE_FILE = BUNDLED_FONT_DIR / "LICENSE.txt"
BUNDLED_FAMILY = "Source Han Sans SC"
BUNDLED_RELATIVE = "assets/fonts/SourceHanSansSC-Regular.otf"

# 各平台回退链（内置字体排第一，找不到内置文件时才轮到系统字体）。
PLATFORM_CHAINS = {
    "windows": ["Source Han Sans SC", "Microsoft YaHei", "SimHei", "SimSun", "DengXian"],
    "macos": ["Source Han Sans SC", "PingFang SC", "Songti SC", "STHeiti"],
    "linux": [
        "Source Han Sans SC",
        "Noto Sans CJK SC",
        "WenQuanYi Zen Hei",
        "WenQuanYi Micro Hei",
    ],
}
# 其它常见 CJK 字体只在已安装时追加到回退链末尾（兼容各发行版自带字体）。
GENERIC_CJK_FONTS = [
    "Noto Sans CJK SC",
    "Noto Sans CJK JP",
    "Noto Sans CJK KR",
    "Noto Sans CJK TC",
    "Noto Serif CJK SC",
    "Noto Serif CJK JP",
    "Noto Serif CJK KR",
    "Source Han Serif SC",
    "Songti SC",
    "STSong",
    "FangSong",
    "SimSun",
    "Droid Sans Fallback",
    "Arial Unicode MS",
]
FONT_CONFIG_KEYS = (
    "DefaultFonts",
    "DefaultFont2",
    "DefaultVariableFace",
    "GraphFonts",
    "GraphLegendFonts",
    "PrintFonts",
)
CJK_NAME_HINTS = (
    "msyh",
    "simhei",
    "simsun",
    "deng",
    "simkai",
    "simfang",
    "pingfang",
    "songti",
    "stheit",
    "stsong",
    "notosanscjk",
    "notoserifcjk",
    "sourcehansans",
    "sourcehanserif",
    "wqy",
    "droidsansfallback",
    "arphic",
    "uming",
    "ukai",
)


def platform_name(platform: str | None = None) -> str:
    value = platform if platform is not None else sys.platform
    if value.startswith("win") or value == "nt":
        return "windows"
    if value == "darwin":
        return "macos"
    return "linux"


@lru_cache(maxsize=1)
def register_bundled_font() -> bool:
    """把内置字体登记进 matplotlib font_manager（幂等）；没有 matplotlib 或字体缺失时返回 False。"""
    if not BUNDLED_FONT_FILE.is_file():
        return False
    try:
        from matplotlib import font_manager
    except ImportError:
        return False
    try:
        # 同一个文件重复 addfont 会重复追加条目，先查已登记的路径。
        known = {Path(font.fname).resolve() for font in font_manager.fontManager.ttflist}
        if BUNDLED_FONT_FILE.resolve() in known:
            return True
        font_manager.fontManager.addfont(str(BUNDLED_FONT_FILE))
    except (OSError, RuntimeError):
        return False
    return True


def bundled_family() -> str | None:
    """返回内置字体在 matplotlib 里登记的实际家族名（读字体文件，不靠硬编码）。"""
    if not register_bundled_font():
        return None
    try:
        from matplotlib import font_manager
    except ImportError:
        return None
    for entry in font_manager.fontManager.ttflist:
        try:
            if Path(entry.fname).resolve() == BUNDLED_FONT_FILE.resolve():
                return entry.name
        except OSError:
            continue
    return None


def _family_files() -> dict[str, list[str]]:
    register_bundled_font()
    try:
        from matplotlib import font_manager
    except ImportError:
        return {}
    mapping: dict[str, list[str]] = {}
    for font in font_manager.fontManager.ttflist:
        mapping.setdefault(font.name, []).append(font.fname)
    for files in mapping.values():
        files.sort()
    return mapping


def available_families() -> set[str]:
    return set(_family_files())


def regular_families() -> set[str]:
    """有 Regular（字重 ≤ 400、直立）字面的家族，避免回退链里 500 字重引起 findfont 警告。"""
    register_bundled_font()
    try:
        from matplotlib import font_manager
    except ImportError:
        return set()
    names: set[str] = set()
    for font in font_manager.fontManager.ttflist:
        weight = font.weight if isinstance(font.weight, int) else 400
        if weight <= 400 and font.style == "normal":
            names.add(font.name)
    return names


@lru_cache(maxsize=128)
def family_charmap(family: str) -> frozenset[int]:
    """一个家族（可能多个文件）覆盖的码位集合；读不到字体文件时返回空集。"""
    try:
        from matplotlib.ft2font import FT2Font
    except ImportError:
        return frozenset()
    codepoints: set[int] = set()
    for path in _family_files().get(family, []):
        try:
            codepoints.update(FT2Font(path).get_charmap())
        except (OSError, RuntimeError):
            continue
    return frozenset(codepoints)


def fallback_chain(platform: str | None = None, available: set[str] | None = None) -> list[str]:
    available = available_families() if available is None else available
    names = [*PLATFORM_CHAINS[platform_name(platform)], *GENERIC_CJK_FONTS]
    return [name for name in dict.fromkeys(names) if name in available]


def coverage(families: list[str]) -> set[int]:
    codepoints: set[int] = set()
    for family in families:
        codepoints.update(family_charmap(family))
    return codepoints


def missing_glyphs(text: str, families: list[str]) -> list[str]:
    """逐字符检查字形，返回缺失字符（去重排序，忽略空白）。"""
    codepoints = coverage(families)
    return sorted({char for char in text if not char.isspace() and ord(char) not in codepoints})


# 占位/全码位覆盖字体：它们的字形只是占位方框或彩色 emoji，不算真正可读的文字字形。
PLACEHOLDER_FONT_HINTS = ("last resort", "lastresort", "unifont", "symbola", "emoji")


def _append_covering_fonts(text: str, families: list[str]) -> list[str]:
    """回退链仍缺字时，扫描已安装字体，为缺的字符补上第一个能覆盖它的正常字体。"""
    remaining = missing_glyphs(text, families)
    if not remaining:
        return families
    files = _family_files()
    extra: list[str] = []
    for char in remaining:
        for family in sorted(files):
            if family in families or family in extra:
                continue
            if any(hint in family.lower() for hint in PLACEHOLDER_FONT_HINTS):
                continue
            if ord(char) in family_charmap(family):
                extra.append(family)
                break
    return [*families, *extra]


def resolve_font_families(text: str, custom: list[str] | None = None):
    """返回 (family 列表, 缺失字符, 诊断信息)。

    custom（用户 font_family）排最前，内置字体与平台回退链跟随其后逐字回退；
    指定字体未安装时抛 ValueError。
    """
    register_bundled_font()
    available = available_families()
    custom = [name for name in (custom or []) if name]
    if not available:
        info = {
            "font_family": ["sans-serif"],
            "font_source": "system",
            "bundled_font": None,
            "bundled_family": None,
            "fallback_chain": [],
            "custom_fonts": custom,
            "missing_chars": [],
            "missing_count": 0,
            "glyph_check": "skipped: matplotlib/font_manager 不可用",
        }
        return list(info["font_family"]), [], info
    chain = fallback_chain(available=regular_families()) or fallback_chain(available=available)
    missing_fonts = [name for name in custom if name not in available]
    if missing_fonts:
        raise ValueError("指定字体未安装: " + ", ".join(missing_fonts))
    families = list(dict.fromkeys([*custom, *chain])) if custom else list(chain)
    if not families:
        families = ["DejaVu Sans"]
    families = _append_covering_fonts(text, families)
    missing = missing_glyphs(text, families)
    bundled = bundled_family()
    info = {
        "font_family": families,
        "font_source": "custom" if custom else ("bundled" if bundled else "system"),
        "bundled_font": BUNDLED_RELATIVE if bundled else None,
        "bundled_family": bundled,
        "fallback_chain": chain,
        "custom_fonts": custom,
        "missing_chars": missing,
        "missing_count": len(missing),
    }
    return families, missing, info


def missing_glyph_message(missing: list[str], where: str = "") -> str:
    shown = "".join(missing[:30])
    tail = f"…（共 {len(missing)} 个）" if len(missing) > 30 else ""
    prefix = f"{where}: " if where else ""
    return (
        f"{prefix}字体缺少以下字形，这些字符无法渲染: {shown}{tail}；"
        "请安装中文字体或检查文本，并在 font_family 中指定可用字体"
    )


def warn_missing_glyphs(missing: list[str], where: str = "") -> str | None:
    """缺字报警：发 Python warning 并写 stderr，返回消息文本。"""
    if not missing:
        return None
    message = missing_glyph_message(missing, where)
    warnings.warn(message, UserWarning, stacklevel=3)
    print(message, file=sys.stderr)
    return message


def resolve_plot_fonts(text: str, config: dict | None = None):
    """解析绘图字体并生成 matplotlib rc 参数；返回 (rc 字典, 字形覆盖信息)。"""
    custom = list((config or {}).get("font_family", []) or [])
    families, _missing, info = resolve_font_families(text, custom or None)
    rc = {
        "font.family": families,
        "font.sans-serif": families,
        "font.size": (config or {}).get("font_size", 10.5),
        "axes.unicode_minus": False,
        "pdf.fonttype": 42,
        "svg.fonttype": "path",
        "mathtext.fontset": "stix",
        "savefig.facecolor": "white",
    }
    return rc, info


def font_settings(text: str, config: dict | None = None) -> dict:
    """兼容旧接口：返回 matplotlib rc 参数字典；缺字时发出警告（不再抛异常）。"""
    rc, info = resolve_plot_fonts(text, config)
    if info["missing_chars"]:
        warn_missing_glyphs(info["missing_chars"], "绘图字体")
    return rc


def configure_matplotlib_defaults() -> list[str]:
    """把内置字体设成 matplotlib 全局默认字体（供未显式传 rc_context 的直接绘图调用）。"""
    rc, _ = resolve_plot_fonts("中文变量存量流率时间0123456789")
    from matplotlib import rcParams

    for key in (
        "font.family",
        "font.sans-serif",
        "axes.unicode_minus",
        "pdf.fonttype",
        "svg.fonttype",
        "mathtext.fontset",
        "savefig.facecolor",
    ):
        rcParams[key] = rc[key]
    return rc["font.family"]


def ensure_default_font() -> list[str] | None:
    """未配置过字体（matplotlib 默认 sans-serif/DejaVu）时设成内置字体；已配置时不覆盖。"""
    try:
        from matplotlib import rcParams
    except ImportError:
        return None
    family = rcParams.get("font.family")
    sans = rcParams.get("font.sans-serif") or []
    if family == ["sans-serif"] and (not sans or sans[0] in ("DejaVu Sans", "Bitstream Vera Sans")):
        return configure_matplotlib_defaults()
    return list(family) if isinstance(family, list) else [str(family)]


# ---------------------------------------------------------------------------
# 草图 / 模型文字的字形检查
# ---------------------------------------------------------------------------


def sketch_texts(lines: list[str], views) -> list[str]:
    """收集草图里所有会被画成文字的内容：视图名、变量名、影子名、注释文字。"""
    texts: list[str] = []
    for view in views:
        if view.name:
            texts.append(view.name)
        for obj in view.objects.values():
            kind = getattr(obj, "kind", None)
            if kind == 10 and getattr(obj, "name", ""):
                name = obj.name
                if getattr(obj, "is_shadow", False):
                    name = f"<{name}>"
                if name.strip():
                    texts.append(name)
            elif kind == 12 and getattr(obj, "bits", 0) & 4:
                index = obj.line_index + 1
                if index < len(lines):
                    comment = lines[index].strip()
                    if comment:
                        texts.append(comment)
    return texts


def sketch_glyph_report(lines: list[str], views) -> dict:
    """草图文案的字形覆盖报告（供 PNG/SVG/HTML 导出日志与 audit/visual 共用）。"""
    text = "".join(sketch_texts(lines, views))
    _families, _missing, info = resolve_font_families(text)
    info = {**info, "checked_chars": len({char for char in text if not char.isspace()})}
    return info


def model_glyph_report(path) -> dict:
    """按 MDL 文件计算字形覆盖报告（不依赖 matplotlib 之外的图形库）。"""
    from vensim_autolayout import load_mdl

    lines, views = load_mdl(Path(path))
    return sketch_glyph_report(lines, views)


# ---------------------------------------------------------------------------
# Vensim 字体诊断（只读）
# ---------------------------------------------------------------------------


def _parse_font_slots(value: str) -> list[dict]:
    slots = []
    for slot in (value or "").split(","):
        if not slot.strip():
            continue
        parts = slot.split("|")
        slots.append(
            {
                "face": parts[0] if len(parts) > 0 else "",
                "size": parts[1] if len(parts) > 1 else "",
                "attributes": parts[2] if len(parts) > 2 else "",
                "color": parts[3] if len(parts) > 3 else "",
            }
        )
    return slots


def _default_windows_fonts_dir() -> Path | None:
    windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot")
    if windir:
        return Path(windir) / "Fonts"
    if os.name == "nt":
        return Path(r"C:\Windows\Fonts")
    return None


def _font_files_in(folder: Path | None) -> list[Path]:
    if folder is None or not folder.is_dir():
        return []
    try:
        return sorted(
            item
            for item in folder.iterdir()
            if item.is_file() and item.suffix.lower() in {".ttf", ".otf", ".ttc", ".otc"}
        )
    except OSError:
        return []


def _system_cjk_font_dirs() -> list[Path]:
    if os.name == "nt":
        folder = _default_windows_fonts_dir()
        return [folder] if folder else []
    if sys.platform == "darwin":
        return [
            Path("/System/Library/Fonts"),
            Path("/Library/Fonts"),
            Path.home() / "Library/Fonts",
        ]
    return [
        Path("/usr/share/fonts"),
        Path("/usr/local/share/fonts"),
        Path.home() / ".fonts",
        Path.home() / ".local/share/fonts",
    ]


def _list_system_cjk_fonts(fonts_dir: Path | None = None) -> list[dict]:
    found: list[dict] = []
    seen: set[str] = set()
    folders = [*_system_cjk_font_dirs()]
    if fonts_dir is not None and fonts_dir not in folders:
        folders.insert(0, fonts_dir)
    for folder in folders:
        if folder is None or not folder.is_dir():
            continue
        if os.name == "nt" or folder == fonts_dir:
            files = _font_files_in(folder)
        else:
            # Linux/macOS 字体在子目录里，递归一层足够
            try:
                files = sorted(
                    item
                    for item in folder.rglob("*")
                    if item.is_file() and item.suffix.lower() in {".ttf", ".otf", ".ttc", ".otc"}
                )[:2000]
            except OSError:
                continue
        for path in files:
            lower = path.name.lower()
            if any(hint in lower for hint in CJK_NAME_HINTS) and path.name not in seen:
                seen.add(path.name)
                found.append({"file": path.name, "dir": str(path.parent)})
    return found


def _read_registry_value_names(root, subkey: str) -> dict[str, str] | None:
    try:
        import winreg
    except ImportError:
        return None
    try:
        key = winreg.OpenKey(root, subkey)
    except OSError:
        return None
    values: dict[str, str] = {}
    try:
        index = 0
        while True:
            try:
                name, value, _kind = winreg.EnumValue(key, index)
            except OSError:
                break
            values[str(name)] = str(value)
            index += 1
    finally:
        try:
            winreg.CloseKey(key)
        except OSError:
            pass
    return values


def wine_font_replacements() -> dict:
    """读取 Wine 的 HKCU\\Software\\Wine\\Fonts\\Replacements（只读；真实 Windows 没有此键）。"""
    if os.name != "nt":
        return {
            "checked": False,
            "is_wine": False,
            "reason": "非 Windows/Wine 环境，不读取注册表",
        }
    try:
        import winreg
    except ImportError:
        return {"checked": False, "is_wine": False, "reason": "winreg 不可用"}
    wine_key = _read_registry_value_names(winreg.HKEY_CURRENT_USER, r"Software\Wine")
    is_wine = wine_key is not None or bool(os.environ.get("WINEPREFIX"))
    mappings = _read_registry_value_names(
        winreg.HKEY_CURRENT_USER, r"Software\Wine\Fonts\Replacements"
    )
    if mappings is None:
        return {
            "checked": True,
            "is_wine": is_wine,
            "configured": False,
            "mappings": {},
            "reason": (
                "Wine 下未配置控件字体替换（Fonts\\Replacements）；Wine 的 MS Shell Dlg/Tahoma "
                "缺中文字形时 Select View 等控件会显示方块。真实 Windows 不需要此项。"
                if is_wine
                else "真实 Windows 或未检测到 Wine：界面控件使用系统字体，不需要 Wine 字体替换"
            ),
        }
    cjk_targets = {
        name: value
        for name, value in mappings.items()
        if any(
            hint in value.lower()
            for hint in (
                "vensim sans sc",
                "yahei",
                "simhei",
                "simsun",
                "noto sans cjk",
                "source han",
            )
        )
    }
    ui_ready = any(
        name in cjk_targets
        for name in ("MS Shell Dlg", "MS Shell Dlg 2", "Tahoma", "Microsoft Sans Serif")
    )
    return {
        "checked": True,
        "is_wine": is_wine,
        "configured": bool(cjk_targets),
        "ui_cjk_ready": ui_ready,
        "mappings": mappings,
        "cjk_targets": cjk_targets,
    }


def vensim_font_diagnostics(
    candidate: dict | None = None,
    venple_ini: dict | None = None,
    edition: str | None = None,
) -> dict:
    """只读汇总 Vensim 三类字体的来源与现状：草图文字、图表字体、界面控件字体。"""
    exe = (candidate or {}).get("exe") or ""
    fonts_dir = _default_windows_fonts_dir()
    vensim_fonts = []
    for path in _font_files_in(fonts_dir):
        if path.name.lower().startswith("vensim"):
            try:
                size = path.stat().st_size
            except OSError:
                size = None
            vensim_fonts.append({"file": path.name, "bytes": size})
    sections = (venple_ini or {}).get("sections", {})
    vensim_section = sections.get("vensim", {}) if isinstance(sections, dict) else {}
    font_keys = {}
    for key in FONT_CONFIG_KEYS:
        raw = vensim_section.get(key)
        if raw is not None:
            font_keys[key] = {"raw": raw, "slots": _parse_font_slots(raw)}
    default_fonts = font_keys.get("DefaultFonts", {}).get("slots", [])
    graph_fonts = font_keys.get("GraphFonts", {}).get("slots", [])
    report = {
        "vensim_exe": exe or None,
        "edition": edition,
        "fonts_dir": str(fonts_dir) if fonts_dir else None,
        "vensim_bundled_fonts": vensim_fonts,
        "system_cjk_fonts": _list_system_cjk_fonts(fonts_dir),
        "wine_font_replacements": wine_font_replacements(),
        "venple_ini": {
            "path": (venple_ini or {}).get("path"),
            "exists": (venple_ini or {}).get("exists", False),
            "font_keys": font_keys,
            "sketch_default_slot": default_fonts[1] if len(default_fonts) > 1 else None,
            "graph_title_slot": graph_fonts[0] if graph_fonts else None,
            "graph_tick_slot": graph_fonts[1] if len(graph_fonts) > 1 else None,
        },
        "skill_defaults": {
            "mdl_font_family": "Vensim Sans SC",
            "mdl_font_size": 12,
            "note": "build/layout 写 .mdl 时词对象默认 font=Vensim Sans SC|12（Sketch Object Detail 的 font 字段）",
        },
        "controllable_by_skill": [
            "MDL 草图词对象/箭头/注释的 font 字段（hasf 位决定是否覆盖默认；build 的 sketch.font_family/font_size）",
            "venple.ini 的字体键（DefaultFonts、DefaultFont2、DefaultVariableFace、GraphFonts、"
            "GraphLegendFonts、PrintFonts）由 Vensim 自己读写；skill 只读诊断，不代改",
            "图表字体：自定义图（.vgd）没有直接字体字段，必须在 Vensim Tools>Options 的 Fonts / Graphs 页设置（官方帮助 24165/24180）",
        ],
        "official_basis": [
            "Vensim.chm 24165.htm Fonts：Fonts 页设置 Equation Editor、Tools、Tiny、Fixed Pitch、"
            "General Text/Utility、Text Editor、Venapp 默认字体；Custom Graphs 没有直接字体字段，必须在此设置",
            "Vensim.chm 24180.htm Graphs：Fonts 选择图内默认字体",
            "Vensim.chm 23010.htm Variable Word Options：词对象 Font Selection（face/size/attributes/color）",
            "Vensim.chm 24305.htm Sketch Object Detail：词对象与箭头记录含 hasf/font 字段",
            "Vensim.chm 24555.htm SCREENFONT / 24715.htm Font：与应用界面字体语法 |font|size|attrs|rgb|",
        ],
        "wine_note": (
            "Wine 下 wxWidgets 控件（MS Shell Dlg/Tahoma 等）缺中文字形时，Select View 等控件显示方块；"
            "在 Wine 注册表 HKCU\\Software\\Wine\\Fonts\\Replacements 把 MS Shell Dlg、MS Shell Dlg 2、"
            "Tahoma、Microsoft Sans Serif、Arial、Segoe UI 映射到 Vensim Sans SC 可恢复。"
            "这是 Wine 前缀级设置（真实 Windows 不需要），skill 只读检测，不会自动改用户注册表。"
        ),
    }
    return report
