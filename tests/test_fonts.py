"""字体工作流验收：内置思源黑体、回退链、逐字符缺字报警、导出嵌入与排版规范。"""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/vensim-skill"
SCRIPTS = SKILL / "scripts"
FONT_DIR = SKILL / "assets/fonts"
FONT_FILE = FONT_DIR / "SourceHanSansSC-Regular.otf"
sys.path.insert(0, str(SCRIPTS))

import font_support  # noqa: E402

BUNDLED_SHA256 = "f1d8611151880c6c336aabeac4640ef434fa13cbfbf1ffe82d0a71b2a5637256"
RELEASE_ASSET_SHA256 = "ef7364f7ac2564be1ae9c1d74276de2653fe38b73449070398c4fc0b7e032ff1"
RARE_CHAR = "\U0010ffff"  # 非字符码位，任何正常字体都没有字形（Linux CI 环境也能稳定复现缺字）


@pytest.fixture(scope="module")
def bundled_charmap():
    pytest.importorskip("matplotlib")
    assert font_support.register_bundled_font()
    return font_support.family_charmap("Source Han Sans SC")


def test_bundled_font_and_license_are_pinned():
    assert FONT_FILE.is_file() and (FONT_DIR / "LICENSE.txt").is_file()
    assert (FONT_DIR / "README.md").is_file()
    assert hashlib.sha256(FONT_FILE.read_bytes()).hexdigest() == BUNDLED_SHA256
    license_text = (FONT_DIR / "LICENSE.txt").read_text(encoding="utf-8")
    assert "SIL OPEN FONT LICENSE Version 1.1" in license_text
    manifest = (FONT_DIR / "README.md").read_text(encoding="utf-8")
    assert RELEASE_ASSET_SHA256 in manifest and BUNDLED_SHA256 in manifest
    assert "09_SourceHanSansSC.zip" in manifest and "2.005R" in manifest


def test_bundled_font_registers_as_default_family():
    pytest.importorskip("matplotlib")
    assert font_support.bundled_family() == "Source Han Sans SC"
    families, missing, info = font_support.resolve_font_families("库存 补货 Time 0123456789")
    assert families[0] == "Source Han Sans SC"
    assert missing == []
    assert info["font_source"] == "bundled"
    assert info["bundled_font"] == "assets/fonts/SourceHanSansSC-Regular.otf"


def test_bundled_font_covers_gb2312_and_all_builtin_text(bundled_charmap):
    hanzi = [
        bytes([hi, lo]).decode("gb2312")
        for hi in range(0xB0, 0xF8)
        for lo in range(0xA1, 0xFF)
        if bytes([hi, lo]).decode("gb2312", errors="ignore")
    ]
    assert len(hanzi) == 6763
    assert [char for char in hanzi if ord(char) not in bundled_charmap] == []
    for code in range(32, 127):
        assert code in bundled_charmap
    for char in "−–—±×÷≥≤°％‰·…“”‘’（）【】《》、。，；：？！￥√✓":
        assert ord(char) in bundled_charmap, char
    # 技能自带文案（脚本、模板、过程、模型、参考文档）全部被内置字体覆盖（忽略控制字符）
    missing = set()
    for path in SKILL.rglob("*"):
        if not path.is_file() or path.suffix.lower() in {".otf", ".ttf", ".ttc", ".png", ".pyc"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for char in text:
            if char.isspace() or ord(char) < 0x20 or ord(char) == 0x7F:
                continue
            if ord(char) not in bundled_charmap:
                missing.add(char)
    assert missing == set(), "".join(sorted(missing))


def test_fallback_chain_matches_platform_rules():
    available = {
        "Source Han Sans SC",
        "Microsoft YaHei",
        "SimHei",
        "SimSun",
        "DengXian",
        "PingFang SC",
        "Songti SC",
        "STHeiti",
        "Noto Sans CJK SC",
        "WenQuanYi Zen Hei",
    }
    windows = font_support.fallback_chain("win32", available)
    assert windows[:5] == ["Source Han Sans SC", "Microsoft YaHei", "SimHei", "SimSun", "DengXian"]
    macos = font_support.fallback_chain("darwin", available)
    assert macos[:4] == ["Source Han Sans SC", "PingFang SC", "Songti SC", "STHeiti"]
    linux = font_support.fallback_chain("linux", available)
    assert linux[:4] == [
        "Source Han Sans SC",
        "Noto Sans CJK SC",
        "WenQuanYi Zen Hei",
        "Songti SC",
    ]


def test_missing_glyph_lists_characters_and_falls_back():
    pytest.importorskip("matplotlib")
    # 自定义拉丁字体不含中文：仍按回退链补上内置中文字体，不缺字。
    families, missing, info = font_support.resolve_font_families(
        "库存 补货", custom=["DejaVu Sans"]
    )
    assert families[0] == "DejaVu Sans"
    assert "Source Han Sans SC" in families
    assert missing == []
    assert info["font_source"] == "custom"
    # 真缺字：明确列出缺的字符，并在 font_settings 报警（不再静默画方框）
    families, missing, info = font_support.resolve_font_families("库存 " + RARE_CHAR)
    assert missing == [RARE_CHAR]
    assert info["missing_count"] == 1
    from result_plotting import font_settings

    with pytest.warns(UserWarning, match="缺少以下字形"):
        rc = font_settings("库存 " + RARE_CHAR)
    assert rc["font.family"][0] == "Source Han Sans SC"
    with pytest.raises(ValueError, match="未安装"):
        font_support.resolve_font_families("库存", custom=["Missing Font For Vensim Regression"])


def _results(values=None):
    times = list(range(0, 11))
    series = values if values is not None else [100 + 3 * t for t in times]
    return [
        (
            "情景 1",
            SimpleNamespace(
                times=times,
                series={"库存": series},
                metadata={"time_unit": "Month", "variable_units": {"库存": "件"}},
            ),
        )
    ]


def test_exports_embed_glyphs_and_record_glyph_coverage(tmp_path):
    pytest.importorskip("matplotlib")
    from PIL import Image
    from result_plotting import export_figures

    result = export_figures(
        _results(), ["库存"], tmp_path / "plot.png", formats="svg,pdf", size="1080p"
    )
    assert result["figures"]
    svg = (tmp_path / "plot.svg").read_bytes()
    pdf = (tmp_path / "plot.pdf").read_bytes()
    # SVG 文字转路径（无 <text>），PDF 嵌入字体（Type0/CIDFontType2/FontFile），离线打开不乱码
    assert b"<text" not in svg
    assert b"<path" in svg
    assert b"FontFile" in pdf and b"CIDFontType2" in pdf
    with Image.open(tmp_path / "plot.png") as image:
        assert image.size == (1920, 1080)
        dpi = image.info.get("dpi", (0, 0))
        assert abs(dpi[0] - 300) < 1
    manifest = json.loads((tmp_path / "plot.plot.json").read_text(encoding="utf-8"))
    coverage = manifest["glyph_coverage"]
    assert coverage["missing_chars"] == []
    assert coverage["font_source"] == "bundled"
    assert manifest["resolved_font_families"][0] == "Source Han Sans SC"
    assert (
        manifest["typography"]["sizes_pt"]["title"]
        > manifest["typography"]["sizes_pt"]["axis_title"]
    )


def test_export_warns_and_logs_missing_glyphs(tmp_path):
    pytest.importorskip("matplotlib")
    from result_plotting import export_figures

    variable = f"库存{RARE_CHAR}"
    results = [
        (
            "情景 1",
            SimpleNamespace(
                times=list(range(0, 11)),
                series={variable: list(range(10, 21))},
                metadata={"time_unit": "Month", "variable_units": {variable: "件"}},
            ),
        )
    ]
    with pytest.warns(UserWarning, match="缺少以下字形"):
        export_figures(results, [variable], tmp_path / "bad.png", size="1080p")
    manifest = json.loads((tmp_path / "bad.plot.json").read_text(encoding="utf-8"))
    coverage = manifest["glyph_coverage"]
    assert coverage["missing_chars"] == [RARE_CHAR]
    assert "warning" in coverage


def test_typography_spec_is_consistent_across_themes_and_sizes():
    from result_plotting import effective_font_points, load_plot_config, typography_spec

    scales = {}
    for theme in ("default", "plain", "report"):
        config = load_plot_config(theme=theme)
        for size in ("1080p", "2k", "4k"):
            spec = typography_spec(config, size, 300, theme=theme)
            sizes = spec["sizes_pt"]
            assert sizes["title"] > sizes["axis_title"] > sizes["tick"]
            assert sizes["legend"] == sizes["curve_label"]
            assert set(spec["weights"].values()) == {"regular"}
            assert spec["line_spacing"] == 1.25
            assert spec["margins"]["tight_layout_pad_in"] == 0.4
            assert all(value >= 6.0 for value in spec["effective_font_points"].values())
            scales[(theme, size)] = spec["scale"]
    for theme in ("default", "plain", "report"):
        assert scales[(theme, "1080p")] < scales[(theme, "2k")] < scales[(theme, "4k")]
    config = load_plot_config(theme="report")
    assert effective_font_points(config)["axis"] >= 6.0


def _rare_model(tmp_path):
    """把示例里的变量名换成一个内置字体没有的 CJK 扩展字，构造真实的缺字模型。"""
    source = SKILL / "assets/examples/inventory_zh.mdl"
    text = source.read_text(encoding="utf-8").replace("库存", f"库存{RARE_CHAR}")
    output = tmp_path / "rare.mdl"
    output.write_text(text, encoding="utf-8")
    return output


def test_audit_warns_and_visual_strict_fails_on_missing_glyphs(tmp_path):
    pytest.importorskip("matplotlib")
    model = _rare_model(tmp_path)
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    audit = subprocess.run(
        [sys.executable, str(SCRIPTS / "skill_cli.py"), "audit", str(model)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=120,
    )
    assert audit.returncode == 0
    assert "缺少以下字形" in audit.stdout and RARE_CHAR in audit.stdout
    visual = subprocess.run(
        [sys.executable, str(SCRIPTS / "skill_cli.py"), "visual", str(model), "--strict"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=120,
    )
    assert visual.returncode == 1
    report = json.loads(visual.stdout)
    assert report["pass"] is False
    assert report["font_coverage"]["missing_chars"] == [RARE_CHAR]
    assert all(view["glyph_missing"] == [RARE_CHAR] for view in report["views"])


def test_sketch_preview_png_and_svg_use_bundled_font_and_report_glyphs(tmp_path):
    pytest.importorskip("matplotlib")
    from sketch_preview import render_preview

    model = SKILL / "assets/examples/inventory_zh.mdl"
    png = render_preview(model, tmp_path / "preview.png", size="1080p")
    assert png["resolved_font_families"][0] == "Source Han Sans SC"
    assert png["glyph_coverage"]["missing_chars"] == []
    svg = render_preview(model, tmp_path / "preview.svg")
    assert "Source Han Sans SC" in (tmp_path / "preview.svg").read_text(encoding="utf-8")
    assert svg["glyph_coverage"]["missing_chars"] == []


def test_vensim_info_font_diagnostics(tmp_path, monkeypatch):
    import vensim_editions

    fonts_dir = tmp_path / "Fonts"
    fonts_dir.mkdir()
    (fonts_dir / "VensimSansSC-Regular.otf").write_bytes(b"stub")
    (fonts_dir / "msyh.ttc").write_bytes(b"stub")
    (fonts_dir / "unrelated.ttf").write_bytes(b"stub")
    monkeypatch.setenv("WINDIR", str(tmp_path))
    monkeypatch.setattr(font_support, "_default_windows_fonts_dir", lambda: fonts_dir)
    ini = {
        "path": "venple.ini",
        "exists": True,
        "sections": {
            "vensim": {
                "DefaultFonts": "Courier New|10||0-0-0,Vensim Sans|12||0-0-0,",
                "GraphFonts": "Vensim Sans|48||0-0-0,Vensim Sans|16||0-0-0,",
                "GraphLegendFonts": "Vensim Sans|12||0-0-0,",
                "DefaultVariableFace": "Vensim Sans,,,",
            }
        },
    }
    diagnostics = font_support.vensim_font_diagnostics(
        candidate={"exe": r"C:\Program Files\Vensim PLE x64\venPLE64.exe"},
        venple_ini=ini,
        edition="ple",
    )
    assert [item["file"] for item in diagnostics["vensim_bundled_fonts"]] == [
        "VensimSansSC-Regular.otf"
    ]
    assert "msyh.ttc" in [item["file"] for item in diagnostics["system_cjk_fonts"]]
    keys = diagnostics["venple_ini"]["font_keys"]
    assert keys["DefaultFonts"]["slots"][1]["face"] == "Vensim Sans"
    assert diagnostics["venple_ini"]["graph_title_slot"]["size"] == "48"
    if os.name == "nt":
        # Windows CI 读注册表：没有 Wine 键时如实报告 checked=True、is_wine=False
        wine = diagnostics["wine_font_replacements"]
        assert wine["checked"] is True and isinstance(wine["mappings"], dict)
    else:
        assert diagnostics["wine_font_replacements"]["checked"] is False  # 非 Windows 不读注册表
    assert diagnostics["official_basis"]
    # format_info 把字体诊断带进 vensim-info 输出
    info = {"candidates": [], "vrfs": [], "venple_ini": ini, "platform": "win32"}
    report = vensim_editions.format_info(info, "ple", {"exe": r"C:\venPLE64.exe", "edition": "ple"})
    assert "font_diagnostics" in report and "error" not in report["font_diagnostics"]


def test_manual_html_font_stack_and_coverage(tmp_path):
    from vensim_manual import render_html

    manual = {
        "title": "测试手册",
        "subtitle": "中文标题",
        "description": "包含中文的说明",
        "environment": {
            "generated_at": "2027-01-02T00:00:00+08:00",
            "skill_version": "test",
            "python": "3.12",
            "platform": "test",
            "vensim": {"edition_name": "PLE", "version": "11.1.0"},
        },
        "steps": [],
    }
    html = render_html(manual)
    assert '<meta charset="utf-8">' in html
    assert "Source Han Sans SC" in html and "Microsoft YaHei" in html
    assert "测试手册" in html


def test_release_package_includes_bundled_font():
    sys.path.insert(0, str(ROOT / "tools"))
    import package_release

    relative = {path.relative_to(SKILL).as_posix() for path in package_release.release_files()}
    assert "assets/fonts/SourceHanSansSC-Regular.otf" in relative
    assert "assets/fonts/LICENSE.txt" in relative
    assert "assets/fonts/README.md" in relative
