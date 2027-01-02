"""2.8.0：4K/尺寸预设、风格预设、相位图/小多图、结构图 PNG、JSON/长表导出、
Vensim 版本门控、manual/capture/selftest 过程编排（假驱动）、diagnose 诊断与打包脚本。"""

import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/vensim-skill"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

import skill_cli  # noqa: E402
import vensim_driver  # noqa: E402
import vensim_editions  # noqa: E402
import vensim_manual  # noqa: E402
from diagnose import diagnose_model, dimensional_issues  # noqa: E402
from result_plotting import (  # noqa: E402
    _render_config,
    export_figures,
    load_plot_config,
    parse_size,
)

MODEL = SKILL / "assets/examples/inventory_zh.mdl"
EV_MODEL = SKILL / "assets/examples/ev_adoption_zh.mdl"
QUICKSTART = SKILL / "assets/procedures/quickstart_inventory_zh.json"


def trajectories(count=3):
    return [
        (
            f"scenario {i}",
            SimpleNamespace(
                times=[0, 1, 2, 3],
                series={
                    "库存": [10, 12 + i, 15 + i, 18 + i],
                    "销售": [1, 2 + i, 3 + i, 4 + i],
                },
                metadata={
                    "time_unit": "Month",
                    "variable_units": {"库存": "件", "销售": "件/Month"},
                },
            ),
        )
        for i in range(count)
    ]


def tiny_png(path, width=80, height=60, offset=0):
    """只用标准库写一张非纯色 PNG（假驱动的截图）。"""

    def chunk(kind, data):
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    rows = []
    for y in range(height):
        gray = (y * 5 + offset * 37) % 256
        rows.append(b"\x00" + bytes([gray]) * width)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"".join(rows)))
        + chunk(b"IEND", b"")
    )
    Path(path).write_bytes(png)


class FakeDriver(vensim_driver.BaseDriver):
    def __init__(self, fail_on=None, dismiss_missing=(), message_texts=()):
        self.calls = []
        self.fail_on = fail_on
        self.window = 4242
        self.dialog_hwnd = 4243
        self.dismiss_missing = set(dismiss_missing)
        self.message_texts = list(message_texts) or ["Model is OK.", "Units are OK"]
        self.model_path = None
        self.shot_count = 0

    def _log(self, name, **payload):
        self.calls.append({"call": name, **payload})
        if self.fail_on == name:
            raise vensim_driver.WindowNotFound(f"模拟失败: {name}")

    def launch(self, exe, args=()):
        self._log("launch", exe=str(exe), args=list(args))
        if args and str(args[0]).lower().endswith(".mdl"):
            self.model_path = str(args[0])

    def wait_window(self, pattern, timeout=30.0):
        self._log("wait_window", pattern=pattern)
        return self.window

    def focus(self, window):
        self._log("focus", window=window)

    def hotkey(self, keys):
        self._log("hotkey", keys=keys)
        if keys == "ctrl+r" and self.model_path:
            target = Path(self.model_path).parent / "current.vdfx"
            target.write_bytes(b"fake vdfx " + str(self.shot_count).encode())
            self.result_file = target

    def type_text(self, text):
        self._log("type_text", text=text)
        if str(text).lower().endswith(".mdl"):
            self.model_path = str(text)

    def click_button(self, window_pattern, label):
        self._log("click_button", window=window_pattern, label=label)

    def dismiss_dialog(self, button_label, window_pattern=None, timeout=10.0):
        self._log("dismiss_dialog", button=button_label, window=window_pattern, timeout=timeout)
        if button_label in self.dismiss_missing:
            return None
        return {"hwnd": self.dialog_hwnd, "title": "模拟对话框", "button": button_label}

    def wait_message_dialog(self, timeout=8.0):
        self._log("wait_message_dialog", timeout=timeout)
        text = self.message_texts.pop(0) if self.message_texts else "Model is OK."
        return {"hwnd": self.dialog_hwnd, "title": "Message from Vensim", "texts": [text]}

    def window_title(self, window):
        return "Vensim PLE : inventory_zh.mdl : Workbench Variable : 库存"

    def close_window(self, window, timeout=3.0):
        self._log("close_window", window=window)
        return True

    def click_at(self, x, y):
        self._log("click_at", x=x, y=y)

    def screenshot(self, path, window=None):
        self._log("screenshot", path=str(path), window=window)
        self.shot_count += 1
        tiny_png(path, offset=self.shot_count)
        return {
            "path": str(path),
            "width": 80,
            "height": 60,
            "backend": "fake",
            "attempts": [{"backend": "fake", "ok": True, "reason": "模拟图像"}],
            "within_screen": True,
            "screen": [1920, 1080],
        }

    def wait(self, seconds):
        self._log("wait", seconds=seconds)

    def close(self):
        self._log("close")


# ---------------------------------------------------------------------------
# 尺寸预设与风格预设
# ---------------------------------------------------------------------------


def test_size_presets_and_custom_values():
    assert parse_size("1080p") == (1920, 1080)
    assert parse_size("2k") == (2560, 1440)
    assert parse_size("4K") == (3840, 2160)
    assert parse_size("1600x1000") == (1600, 1000)
    assert parse_size("1600×1000") == (1600, 1000)
    assert parse_size(None) is None
    for bad in ("8k", "100x100", "99999x10", "abc"):
        with pytest.raises(ValueError):
            parse_size(bad)


def test_style_presets_and_theme_validation(tmp_path):
    default = load_plot_config()
    plain = load_plot_config(theme="plain")
    report = load_plot_config(theme="report")
    assert plain["colors"] == ["#000000"]
    # default 与 report 都用 Okabe–Ito 色盲安全配色；default 保留 Vensim 编号，report 关闭编号
    assert default["colors"][0] == "#0072B2" and default["number_lines"] is True
    assert report["colors"][0] == "#0072B2" and report["number_lines"] is False
    assert default["font_size"] == 12 and default["legend_font_size"] == 11
    with pytest.raises(ValueError):
        load_plot_config(theme="neon")
    override = tmp_path / "plot.json"
    override.write_text(json.dumps({"line_width": 2.0}))
    merged = load_plot_config(override, "report")
    assert merged["line_width"] == 2.0 and merged["number_lines"] is False


def test_render_config_scales_typography_with_canvas_width():
    config = load_plot_config()
    base, scale = _render_config(config, 300, None)
    assert base["font_size"] == pytest.approx(12.0) and scale == pytest.approx(1.0)
    big, scale4k = _render_config(config, 300, (3840, 2160))
    assert scale4k == pytest.approx(3840 / 300 / 6.3, rel=1e-6)
    assert big["font_size"] == pytest.approx(12.0 * scale4k)
    assert big["line_width"] == pytest.approx(1.3 * scale4k)
    assert big["width_inches"] == pytest.approx(12.8)
    assert big["_fixed_canvas"] is True


def test_export_4k_and_1080p_pixels_and_manifest(tmp_path):
    pytest.importorskip("matplotlib")
    from PIL import Image

    out4k = tmp_path / "plot_4k.png"
    export_figures(trajectories(), ["库存"], out4k, size="4k", theme="report", formats="svg")
    with Image.open(out4k) as image:
        assert image.size == (3840, 2160)
    manifest = json.loads(out4k.with_suffix(".plot.json").read_text())
    assert manifest["size"]["width_px"] == 3840 and manifest["size"]["height_px"] == 2160
    assert manifest["theme"] == "report"
    assert manifest["size"]["scale"] > 2.0
    assert (tmp_path / "plot_4k.svg").read_text().startswith("<?xml")
    out1080 = tmp_path / "plot_1080.png"
    export_figures(trajectories(), ["库存"], out1080, size="1080p", theme="plain")
    with Image.open(out1080) as image:
        assert image.size == (1920, 1080)
    # 默认输出尺寸仍与 2.7.x 一致
    out_default = tmp_path / "plot_default.png"
    export_figures(trajectories(), ["库存"], out_default)
    with Image.open(out_default) as image:
        assert image.size == (1890, 1140)


def test_phase_plot_and_grid_small_multiples(tmp_path):
    pytest.importorskip("matplotlib")
    from PIL import Image

    phase = tmp_path / "phase.png"
    with pytest.raises(ValueError, match="x-var"):
        export_figures(trajectories(), ["库存"], phase, style="phase")
    report = export_figures(
        trajectories(), ["库存"], phase, style="phase", x_variable="销售", size="1080p"
    )
    assert report["figures"] == [str(phase)]
    assert report["manifest"]
    assert json.loads(phase.with_suffix(".plot.json").read_text())["x_variable"] == "销售"
    with Image.open(phase) as image:
        assert image.size == (1920, 1080)

    grid = tmp_path / "grid.png"
    report = export_figures(trajectories(), ["库存", "销售"], grid, style="grid")
    assert len(report["figures"]) == 1
    manifest = json.loads(grid.with_suffix(".plot.json").read_text())
    assert manifest["figures"][0]["variables"] == ["库存", "销售"]
    with Image.open(grid) as image:
        assert image.size == (1890, 1140)  # 2 个变量 1×2 网格
    grid3 = tmp_path / "grid3.png"
    results = trajectories()
    for _, result in results:
        result.series["流量"] = result.series["库存"]
    export_figures(results, ["库存", "销售", "流量"], grid3, style="grid")
    with Image.open(grid3) as image:
        assert image.width == 1890 and image.height > 1140  # 3 个变量 2 行


# ---------------------------------------------------------------------------
# 结构图 PNG 渲染
# ---------------------------------------------------------------------------


def test_preview_png_renderer_1080p_and_4k(tmp_path):
    pytest.importorskip("matplotlib")
    from PIL import Image
    from sketch_preview import render_preview

    out = tmp_path / "ev_4k.png"
    report = render_preview(EV_MODEL, out, size="4k", dpi=150)
    assert report["width_px"] == 3840 and report["height_px"] == 2160
    with Image.open(out) as image:
        assert image.size == (3840, 2160)
        gray = image.convert("L")
        low, high = gray.getextrema()
        assert low < 100 < high  # 有文字和线条，不是空白
        # 复杂示例（20 多个变量、4 个回路）的墨迹占比与边界留白：有内容且没有被裁切
        width, height = gray.size
        pixels = gray.load()
        sampled = [pixels[x, y] for y in range(0, height, 2) for x in range(0, width, 2)]
        dark = sum(1 for value in sampled if value < 200) / len(sampled)
        assert 0.005 < dark < 0.2
        assert min(pixels[x, 0] for x in range(width)) == 255
        assert min(pixels[x, height - 1] for x in range(width)) == 255
        assert min(pixels[0, y] for y in range(height)) == 255
        assert min(pixels[width - 1, y] for y in range(height)) == 255
    assert skill_cli.main(["visual", str(EV_MODEL), "--strict"]) == 0
    out2 = tmp_path / "inv_1080.png"
    render_preview(MODEL, out2, size="1080p")
    with Image.open(out2) as image:
        assert image.size == (1920, 1080)


def test_preview_png_requires_view_for_multiview_model(tmp_path):
    pytest.importorskip("matplotlib")
    from sketch_preview import render_preview

    multi = SKILL / "assets/reference_models/health_model.mdl"
    with pytest.raises(ValueError, match="--view"):
        render_preview(multi, tmp_path / "x.png")
    info = render_preview(multi, tmp_path / "y.png", view_name="GP Supply Model", size="1080p")
    assert info["width_px"] == 1920


# ---------------------------------------------------------------------------
# 数据导出完整性
# ---------------------------------------------------------------------------


def test_simulate_json_and_long_csv_roundtrip(tmp_path, capsys):
    out_json = tmp_path / "res.json"
    assert (
        skill_cli.main(
            ["simulate", str(MODEL), "--var", "库存", "--output", str(out_json), "--format", "json"]
        )
        == 0
    )
    capsys.readouterr()
    payload = json.loads(out_json.read_text(encoding="utf-8"))
    assert payload["variables"]["库存"]["unit"] == "件"
    assert len(payload["time"]) == len(payload["variables"]["库存"]["values"]) == 61
    meta = payload["metadata"]
    assert meta["skill_version"] == skill_cli.__version__
    assert meta["model_constants"]["调整时间"]["value"] == 4
    assert meta["stock_initials"]["库存"]["initial"]
    assert meta["export_format"] == "json"

    out_long = tmp_path / "long.csv"
    assert (
        skill_cli.main(
            [
                "simulate",
                str(MODEL),
                "--var",
                "库存",
                "--var",
                "销售",
                "--output",
                str(out_long),
                "--long",
            ]
        )
        == 0
    )
    capsys.readouterr()
    header = out_long.read_text(encoding="utf-8-sig").splitlines()[0]
    assert header == "Scenario,Time,Variable,Value"
    from result_plotting import read_result_csv

    results, variables = read_result_csv(out_long, time_unit="Month")
    assert variables == ["库存", "销售"]
    assert results[0][0] == "current" and len(results[0][1].times) == 61
    assert results[0][1].metadata["provenance_verified"] is True


# ---------------------------------------------------------------------------
# 版本矩阵与门控
# ---------------------------------------------------------------------------


def test_official_feature_matrix_and_edition_detection():
    assert vensim_editions.edition_from_text("Vensim PLE") == "ple"
    assert vensim_editions.edition_from_text("Vensim PLE Plus") == "ple+"
    assert vensim_editions.edition_from_text("Vensim Professional") == "pro"
    assert vensim_editions.edition_from_text("VensimDSS.exe") == "dss"
    assert vensim_editions.edition_from_text("Vensim Model Reader") == "reader"
    assert vensim_editions.feature_supported("command_script", "dss")
    assert not vensim_editions.feature_supported("command_script", "ple")
    assert not vensim_editions.feature_supported("command_script", "pro")
    assert vensim_editions.feature_supported("cin_changes_file", "pro")
    assert not vensim_editions.feature_supported("cin_changes_file", "ple")
    assert not vensim_editions.feature_supported("sensitivity_monte_carlo", "ple")
    with pytest.raises(vensim_editions.EditionError, match="命令脚本"):
        vensim_editions.require_features("ple", ["command_script"])
    with pytest.raises(vensim_editions.EditionError):
        vensim_editions.require_min_edition("ple+", "dss")
    vensim_editions.require_min_edition("dss", "pro")


def test_vensim_info_detection_and_override(monkeypatch, capsys):
    fake_info = {
        "platform": "win32",
        "supported": True,
        "candidates": [
            {
                "exe": "C:/Program Files (x86)/Vensim/vensim.exe",
                "install_dir": "C:/Program Files (x86)/Vensim",
                "version": "11.1.0",
                "edition": "ple",
                "edition_source": "version_resource",
            }
        ],
    }
    monkeypatch.setattr(vensim_editions, "detect_installed", lambda: fake_info)
    monkeypatch.setattr(vensim_manual, "detect_installed", lambda: fake_info)
    assert skill_cli.main(["vensim-info"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["edition"] == "ple" and report["edition_name"] == "Vensim PLE"
    assert "command_script" in report["missing_features"]
    assert "simulate" in report["capabilities"]
    assert skill_cli.main(["vensim-info", "--edition", "dss"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["edition_source"] == "override" and "command_script" in report["capabilities"]


def test_vensim_info_linux_reports_no_install(capsys):
    if sys.platform == "win32":
        pytest.skip("只在非 Windows 上检查空检测提示")
    assert skill_cli.main(["vensim-info"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["candidates"] == [] and report["edition"] == "unknown"
    assert "未在本机找到 Vensim" in report["note"]


# ---------------------------------------------------------------------------
# 过程文件、门控与手册组装（假驱动）
# ---------------------------------------------------------------------------


def _procedure(tmp_path, requires=(), steps=None):
    model = tmp_path / "model_copy.mdl"
    if not model.exists():
        model.write_bytes(MODEL.read_bytes())
    data = {
        "schema": 1,
        "title": "测试手册",
        "model": str(model),
        "requires": list(requires),
        "steps": steps
        or [
            {"id": "launch", "title": "启动", "action": {"type": "launch"}, "instruction": "启动"},
            {
                "id": "open",
                "title": "打开模型",
                "action": {"type": "open_model", "path": str(tmp_path / "model_copy.mdl")},
                "expect": "看到存量流量图",
            },
            {"id": "run", "title": "运行", "action": {"type": "run_simulation"}},
            {"id": "quit", "title": "退出", "action": {"type": "quit"}, "screenshot": False},
        ],
    }
    path = tmp_path / "proc.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_procedure_validation_rejects_bad_shapes(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"title": "x", "steps": []}), encoding="utf-8")
    with pytest.raises(vensim_manual.ProcedureError, match="steps"):
        vensim_manual.load_procedure(bad)
    bad.write_text(
        json.dumps({"title": "x", "steps": [{"action": {"type": "teleport"}}]}), encoding="utf-8"
    )
    with pytest.raises(vensim_manual.ProcedureError, match="动作类型"):
        vensim_manual.load_procedure(bad)
    bad.write_text(
        json.dumps({"title": "x", "requires": ["warp"], "steps": [{"action": {"type": "quit"}}]}),
        encoding="utf-8",
    )
    with pytest.raises(vensim_manual.ProcedureError, match="未知功能"):
        vensim_manual.load_procedure(bad)


def test_bundled_procedures_are_valid_and_ple_compatible(tmp_path, capsys):
    for path in (SKILL / "assets/procedures/selftest.json", QUICKSTART):
        procedure = vensim_manual.load_procedure(path)
        assert procedure["steps"]
        problems = vensim_manual.check_procedure_edition(procedure, "ple")
        assert problems == [], (path, problems)
    assert skill_cli.main(["manual", str(QUICKSTART), "--check", "--edition", "ple"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["compatible"] is True
    quickstart = vensim_manual.load_procedure(QUICKSTART)
    selftest = vensim_manual.load_procedure(SKILL / "assets/procedures/selftest.json")
    assert report["steps"] == len(quickstart["steps"]) == 13
    assert len(selftest["steps"]) == 11
    for procedure in (quickstart, selftest):
        kinds = [step["action"]["type"] for step in procedure["steps"]]
        assert "command_script" not in kinds  # PLE 不支持命令脚本
        assert kinds.count("dismiss") >= 4  # 启动对话框：更新检查、About、自动备份、结果框
    assert quickstart["steps"][0]["action"]["args"] == ["{model}"]
    assert any(step["action"]["type"] == "click_at" for step in quickstart["steps"])


def test_manual_check_gates_dss_only_steps(tmp_path, capsys):
    path = _procedure(
        tmp_path,
        steps=[
            {
                "id": "script",
                "title": "运行命令脚本",
                "action": {"type": "command_script", "path": "run_all.cmd"},
                "requires": ["command_script"],
            }
        ],
    )
    assert skill_cli.main(["manual", str(path), "--check", "--edition", "ple"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["compatible"] is False
    assert "DSS" in " ".join(report["problems"])
    assert skill_cli.main(["manual", str(path), "--check", "--edition", "dss"]) == 0
    assert json.loads(capsys.readouterr().out)["compatible"] is True


def test_manual_runs_steps_with_fake_driver_and_writes_files(tmp_path):
    procedure = vensim_manual.load_procedure(_procedure(tmp_path))
    driver = FakeDriver()
    out = tmp_path / "manual_out"
    report = vensim_manual.run_procedure(
        procedure,
        tmp_path / "proc.json",
        out,
        driver,
        model_path=tmp_path / "model_copy.mdl",
        edition="ple",
        exe="C:/fake/vensim.exe",
        log=lambda *_: None,
    )
    assert report["ok"] is True and report["steps"] == 4 and len(report["screenshots"]) == 3
    for name in ("manual.md", "manual.html", "manual.json"):
        assert (out / name).is_file()
    markdown = (out / "manual.md").read_text(encoding="utf-8")
    assert "# 测试手册" in markdown and "## 模型参数" in markdown
    assert "调整时间" in markdown and "images/01_launch.png" in markdown
    html_text = (out / "manual.html").read_text(encoding="utf-8")
    assert "<!doctype html>" in html_text and "images/02_open.png" in html_text
    manual = json.loads((out / "manual.json").read_text(encoding="utf-8"))
    assert [step["index"] for step in manual["steps"]] == [1, 2, 3, 4]
    first_shot = manual["steps"][0]["screenshot"]
    assert first_shot["width"] == 80 and first_shot["height"] == 60
    assert (
        first_shot["sha256"] == hashlib.sha256((out / first_shot["file"]).read_bytes()).hexdigest()
    )
    assert manual["model"]["constants"]["调整时间"]["value"] == 4
    assert manual["environment"]["skill_version"] == skill_cli.__version__
    hotkeys = [c["keys"] for c in driver.calls if c["call"] == "hotkey"]
    assert "ctrl+o" in hotkeys and "ctrl+r" in hotkeys
    # 输出已存在时拒绝覆盖
    with pytest.raises(ValueError, match="已存在"):
        vensim_manual.run_procedure(
            procedure,
            tmp_path / "proc.json",
            out,
            driver,
            model_path=tmp_path / "model_copy.mdl",
            edition="ple",
            log=lambda *_: None,
        )


def test_manual_step_failure_is_recorded_honestly(tmp_path):
    procedure = vensim_manual.load_procedure(_procedure(tmp_path))
    driver = FakeDriver(fail_on="hotkey")
    out = tmp_path / "failed"
    report = vensim_manual.run_procedure(
        procedure,
        tmp_path / "proc.json",
        out,
        driver,
        model_path=tmp_path / "model_copy.mdl",
        edition="ple",
        exe="C:/fake/vensim.exe",
        log=lambda *_: None,
    )
    # 失败步骤如实写进手册（状态 failed + 原因），后续步骤标为 skipped，绝不写 OK
    assert report["ok"] is False and report["failed_step"] == 2
    manual = json.loads((out / "manual.json").read_text(encoding="utf-8"))
    assert manual["ok"] is False and manual["failed_step"] == 2
    steps = {step["id"]: step for step in manual["steps"]}
    assert steps["open"]["status"] == "failed"
    assert "WindowNotFound" in steps["open"]["error"] and "hotkey" in steps["open"]["error"]
    assert steps["run"]["status"] == "skipped" and steps["quit"]["status"] == "skipped"
    markdown = (out / "manual.md").read_text(encoding="utf-8")
    assert "失败" in markdown and "本手册有失败步骤" in markdown


def test_capture_and_selftest_with_fake_driver(tmp_path, monkeypatch, capsys):
    # 非 Windows 上真实驱动给出明确不可用错误
    if sys.platform != "win32":
        with pytest.raises(vensim_driver.DriverUnavailable, match="Windows"):
            vensim_driver.WindowsDriver()
        # 统一退出码：运行时不可用 → 4
        assert skill_cli.main(["capture", "--output", str(tmp_path / "x.png")]) == 4
        assert "Windows" in capsys.readouterr().err
    monkeypatch.setattr(vensim_driver, "WindowsDriver", lambda *a, **k: FakeDriver())
    out = tmp_path / "selftest"
    assert (
        skill_cli.main(
            [
                "vensim-selftest",
                "--output-dir",
                str(out),
                "--edition",
                "ple",
                "--vensim-exe",
                str(tmp_path / "vensim.exe"),
            ]
        )
        == 0
    )
    report = json.loads((out / "selftest_report.json").read_text(encoding="utf-8"))
    assert report["pass"] is True and report["edition"] == "ple"
    assert report["result_file"] and report["result_file"].endswith("current.vdfx")
    assert (out / "manual.md").is_file()
    manual = json.loads((out / "manual.json").read_text(encoding="utf-8"))
    assert manual["ok"] is True
    shots = [step["screenshot"] for step in manual["steps"] if step["screenshot"]]
    assert len(shots) >= 6
    assert all(shot["backend"] == "fake" for shot in shots)
    assert all(shot["usable"] in (True, None) for shot in shots)  # 无 Pillow 时 None
    # 截图 + 全部 11 步（v2.12.0 起 checks 覆盖每一步，不只 launch/run/quit）
    assert len(report["checks"]) == len(shots) + 11
    assert report["summary"]["steps_total"] == 11
    assert report["summary"]["steps_passed"] == 11
    assert all(item["status"] == "PASS" for item in report["checks"])
    capsys.readouterr()


# ---------------------------------------------------------------------------
# diagnose 诊断
# ---------------------------------------------------------------------------


def test_diagnose_clean_example_passes():
    report = diagnose_model(MODEL)
    assert report["status"] == "pass", report["issues"]
    assert report["sections"]["time"]["ok"] is True
    assert report["sections"]["numeric"]["ran"] is True
    assert report["sections"]["units"]["missing"] == []
    assert report["native_vensim"]["run"] is False


def test_diagnose_finds_static_unit_and_runtime_problems(tmp_path):
    body = (
        "{UTF-8}\n"
        "库存 = INTEG(流入 - 流出, 10)\n\t~ 件\n\t~\n\t|\n"
        "流入 = 库存 / 2 + 未知量\n\t~ 件/Month\n\t~\n\t|\n"
        "流出 = 目标 * Time\n\t~ 件\n\t~\n\t|\n"
        "目标 = 5\n\t~ 件/Month\n\t~\n\t|\n"
        "INITIAL TIME = 0\n\t~ Month\n\t~|\n"
        "FINAL TIME = 4\n\t~ Month\n\t~|\n"
        "TIME STEP = 1\n\t~ Month\n\t~|\n"
        "SAVEPER = TIME STEP\n\t~ Month\n\t~|\n"
    )
    path = tmp_path / "broken.mdl"
    path.write_text(body, encoding="utf-8")
    report = diagnose_model(path)
    codes = {issue["code"] for issue in report["issues"]}
    assert report["status"] == "fail"
    assert "undefined_variable" in codes
    assert "unit_integ_mismatch" in codes or "unit_add_mismatch" in codes
    assert all(issue.get("suggestion") for issue in report["issues"])
    # 位置精确到 MDL 行号：未知量“未知量”在流入方程所在行，单位矛盾同样指向该变量行
    undefined = [
        issue
        for issue in report["issues"]
        if issue["code"] == "undefined_variable" and issue.get("variable") == "流入"
    ]
    assert undefined and undefined[0]["line"] == 6
    inflow_unit = [
        issue
        for issue in report["issues"]
        if issue.get("variable") == "流入" and issue["code"].startswith("unit_")
    ]
    assert inflow_unit and inflow_unit[0]["line"] == 6
    # 库存方程里“流入 - 流出”两端单位不同（流出误写为 件），定位到第 2 行
    add_issue = [issue for issue in report["issues"] if issue["code"] == "unit_add_mismatch"]
    assert add_issue and add_issue[0]["line"] == 2


def test_diagnose_cli_writes_report(tmp_path, capsys):
    out = tmp_path / "diag.json"
    assert skill_cli.main(["diagnose", str(MODEL), "--output", str(out)]) == 0
    capsys.readouterr()
    assert json.loads(out.read_text(encoding="utf-8"))["status"] == "pass"
    assert skill_cli.main(["debug", str(MODEL)]) == 0
    capsys.readouterr()


def test_dimensional_issues_reports_definite_mismatch():
    from vensim_engine import parse_equations

    text = "a = 1\n\t~ 件\n\t~|\nc = 1\n\t~ Month\n\t~|\nb = a + c\n\t~ Month\n\t~|\n"
    issues = dimensional_issues(parse_equations(text, expand=False), "Month")
    assert any(issue["code"] == "unit_add_mismatch" for issue in issues)


# ---------------------------------------------------------------------------
# 打包脚本与版本一致性
# ---------------------------------------------------------------------------


def test_package_release_script_builds_zip_and_sums(tmp_path):
    sys.path.insert(0, str(ROOT / "tools"))
    import package_release

    assert package_release.version_mismatches(package_release.declared_version()) == []
    archive, sums, count = package_release.build_zip("9.9.9", tmp_path)
    assert archive.is_file() and count > 20
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert sums.read_text(encoding="utf-8").strip() == f"{digest}  vensim-skill-v9.9.9.zip"
    import zipfile

    with zipfile.ZipFile(archive) as zf:
        names = zf.namelist()
    assert all(name.startswith("vensim-skill/") for name in names)
    assert "vensim-skill/SKILL.md" in names and "vensim-skill/scripts/skill_cli.py" in names
    assert not any("__pycache__" in name or name.endswith(".pyc") for name in names)
    # 同一份源码重复打包 SHA-256 相同
    archive2, _, _ = package_release.build_zip("9.9.9", tmp_path / "again")
    assert hashlib.sha256(archive2.read_bytes()).hexdigest() == digest
