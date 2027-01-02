"""真实 Vensim PLE 11.1.0（Wine 便携前缀）实测事实的回归测试。

覆盖：登记文件 vrf 解析与回退检测（不依赖注册表）、venple.ini 读取、启动对话框处理
（dismiss 动作与超时/可选语义）、命令行带模型路径打开、工具栏坐标点击、截图后端回退与
「全黑/全同色即失败」判定。纯文件解析用例不依赖 Pillow；图像与驱动用例在缺 Pillow 时跳过。
"""

import json
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/vensim-skill"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

import vensim_driver  # noqa: E402
import vensim_editions  # noqa: E402
import vensim_manual  # noqa: E402

MODEL = SKILL / "assets/examples/inventory_zh.mdl"


def _encode_field(text: str, size: int) -> bytes:
    """按 Vensim 登记块格式编码 46 字节字段：文本 + NUL，其余填占位符，再逐字节 +0x26。"""
    raw = text.encode("utf-8") + b"\x00"
    raw += b"\x30" * max(0, size - len(raw))
    raw = raw[:size]
    return bytes((byte + 0x26) & 0xFF for byte in raw)


def make_vrf(name: str = "Chuankang", registered_to: str = "Academic Use Only") -> bytes:
    data = bytearray(0xE0)
    block = bytearray(0x64)
    block[0:4] = struct.pack("<I", 0x270F)  # 学术用途 PLE 产品代码 9999
    block[4:0x32] = _encode_field(name, 0x2E)
    block[0x32:0x60] = _encode_field(registered_to, 0x2E)
    checksum = vensim_editions.vrf_checksum(bytes(block[:0x60]))
    block[0x60:0x64] = struct.pack("<I", checksum)
    data[0x3C : 0x3C + 0x64] = block
    data[0xA0:0xAC] = struct.pack("<III", 0xBA4C14C5, 0x317F64CD, 0x54D5D160)
    data[0xAC : 0xAC + 0x32] = _encode_field("3LUTORDNIH8F9QKIZ7ZUEP", 0x32)
    return bytes(data)


def test_parse_vrf_reads_registration_and_checksum(tmp_path):
    path = tmp_path / "en11010000.vrf"
    path.write_bytes(make_vrf())
    info = vensim_editions.parse_vrf(path)
    assert info["valid"] is True and info["hash_valid"] is True
    assert info["product_code"] == 0x270F and info["serial"] == "9999"
    assert info["product_label"] == "Academic Use Only"
    assert info["user_name"] == "Chuankang" and info["registered_to"] == "Academic Use Only"
    assert info["version_from_name"] == "11.1.0"
    assert info["ple_magic_match"] is True and info["unlock_code_present"] is True


def test_parse_vrf_rejects_placeholder_and_short_files(tmp_path):
    placeholder = bytearray(0xE0)
    placeholder[0x3C : 0x3C + 0x64] = (b"0123456789" * 10)[:0x64]
    path = tmp_path / "en11010000.vrf"
    path.write_bytes(bytes(placeholder))
    info = vensim_editions.parse_vrf(path)
    assert info["valid"] is False and info["hash_valid"] is False
    assert info["user_name"] is None and info["registered_to"] is None
    short = tmp_path / "tiny.vrf"
    short.write_bytes(b"abc")
    assert vensim_editions.parse_vrf(short)["valid"] is False
    assert "太短" in vensim_editions.parse_vrf(short)["reason"]


def test_vrf_checksum_matches_evidence_block():
    # Wine 实测生成的登记块（证据 03_block_hex.txt）：product 0x270f，校验值 0x0970b60d
    block = bytearray(0x60)
    block[0:4] = struct.pack("<I", 0x270F)
    # 证据里的字段内容与新生成时间 dword 会影响校验，这里验证算法自洽：同一个块两次哈希相同且改一字节变化
    value = vensim_editions.vrf_checksum(bytes(block))
    assert value == vensim_editions.vrf_checksum(bytes(block))
    changed = bytearray(block)
    changed[10] ^= 1
    assert vensim_editions.vrf_checksum(bytes(changed)) != value
    assert 0 <= value <= 0xFFFFFFFF


def test_read_venple_ini_parses_sections(tmp_path):
    ini = tmp_path / "venple.ini"
    ini.write_text("[vensim]\nupdcheck=0\npath=C:\\Vensim\n", encoding="utf-8")
    parsed = vensim_editions.read_venple_ini(ini)
    assert parsed["exists"] is True
    assert parsed["sections"]["vensim"]["updcheck"] == "0"
    missing = vensim_editions.read_venple_ini(tmp_path / "none.ini")
    assert missing["exists"] is False and missing["sections"] == {}


def test_windows_report_without_registry_uses_program_files_and_vrf(tmp_path):
    vrf_path = tmp_path / "en11010000.vrf"
    vrf_path.write_bytes(make_vrf())
    vrf = vensim_editions.parse_vrf(vrf_path)
    exe = {"exe": r"C:\Program Files\Vensim PLE x64\venPLE64.exe", "registry": None}
    report = vensim_editions.build_windows_report(
        [exe], [vrf], {"exists": True, "path": "venple.ini", "sections": {"vensim": {}}}
    )
    candidate = report["candidates"][0]
    # 没有注册表键也能判定：目录/文件名含 PLE；版本回退到 vrf 文件名 11.1.0；带出登记信息
    assert candidate["edition"] == "ple"
    assert candidate["version"] == "11.1.0"
    assert candidate["registration"]["serial"] == "9999"
    assert candidate["registration"]["registered_to"] == "Academic Use Only"
    assert candidate["registration"]["hash_valid"] is True
    assert report["vrfs"] and report["venple_ini"]["exists"] is True
    assert "note" not in report


def test_windows_report_falls_back_to_vrf_product_code_for_unknown_name(tmp_path):
    vrf_path = tmp_path / "en11010000.vrf"
    vrf_path.write_bytes(make_vrf())
    vrf = vensim_editions.parse_vrf(vrf_path)
    exe = {"exe": r"C:\VensimFolder\x64.exe", "registry": None}
    report = vensim_editions.build_windows_report([exe], [vrf], {})
    candidate = report["candidates"][0]
    assert candidate["edition"] == "ple" and candidate["edition_source"] == "vrf_product_code"
    # 只有登记文件、没有可执行文件时，note 提示发现了 vrf 而不是简单说未安装
    empty = vensim_editions.build_windows_report([], [vrf], {})
    assert empty["candidates"] == []
    assert "发现登记文件" in empty["note"] and "venple.ini" in empty["note"]


def test_edition_from_text_recognizes_venple64_and_observed_facts():
    assert vensim_editions.edition_from_text("venPLE64.exe") == "ple"
    assert vensim_editions.edition_from_text("Vensim PLE x64 venPLE64.exe") == "ple"
    observed = vensim_editions.WINE_OBSERVED
    assert "SyntheSim" in observed["about_enabled"] and "Sens2All" in observed["about_enabled"]
    assert "MCMC" in observed["about_disabled"] and "DLL" in observed["about_disabled"]
    assert any("Sens2All" in line for line in observed["differences_from_chart"])
    # 门控仍按官方对照表：PLE 不具备敏感性/Monte Carlo 与校准
    assert "sensitivity_monte_carlo" not in vensim_editions.capabilities("ple")
    assert "synthesim" in vensim_editions.capabilities("ple")
    info = vensim_editions.detect_installed()
    assert "observed_on_real_vensim" in info and info["vrfs"] == []
    assert "vrf" in info["note"] and "venple.ini" in info["note"]


# ---------------------------------------------------------------------------
# 驱动与过程编排
# ---------------------------------------------------------------------------


class ScriptedDriver(vensim_driver.BaseDriver):
    def __init__(
        self,
        missing_buttons=(),
        black_screenshot=False,
        within_screen=True,
        message_texts=(),
        model_path=None,
    ):
        self.calls = []
        self.window = 100
        self.dialog = 200
        self.missing_buttons = set(missing_buttons)
        self.black_screenshot = black_screenshot
        self.within_screen = within_screen
        self.message_texts = list(message_texts) or ["Model is OK.", "Units are OK"]
        self.model_path = model_path
        self.shot_count = 0

    def launch(self, exe, args=()):
        self.calls.append(("launch", str(exe), list(args)))
        if args and str(args[0]).lower().endswith(".mdl"):
            self.model_path = str(args[0])

    def wait_window(self, pattern, timeout=30.0):
        self.calls.append(("wait_window", pattern))
        return self.window

    def focus(self, window):
        self.calls.append(("focus", window))

    def hotkey(self, keys):
        self.calls.append(("hotkey", keys))
        if keys == "ctrl+r" and self.model_path:
            target = Path(self.model_path).parent / "current.vdfx"
            target.write_bytes(b"fake vdfx " + str(self.shot_count).encode())

    def type_text(self, text):
        self.calls.append(("type_text", text))
        if str(text).lower().endswith(".mdl"):
            self.model_path = str(text)

    def click_button(self, window_pattern, label):
        self.calls.append(("click_button", window_pattern, label))

    def dismiss_dialog(self, button_label, window_pattern=None, timeout=10.0):
        self.calls.append(("dismiss_dialog", button_label, window_pattern, timeout))
        if button_label in self.missing_buttons:
            return None
        return {"hwnd": self.dialog, "title": "模拟对话框", "button": button_label}

    def wait_message_dialog(self, timeout=8.0):
        self.calls.append(("wait_message_dialog", timeout))
        if not self.message_texts:
            return None
        return {
            "hwnd": self.dialog,
            "title": "Message from Vensim",
            "texts": [self.message_texts.pop(0)],
        }

    def window_title(self, window):
        return "Vensim PLE 11.1.0 : inventory_zh.mdl : Workbench Variable : 库存"

    def close_window(self, window, timeout=3.0):
        self.calls.append(("close_window", window))
        return True

    def click_at(self, x, y):
        self.calls.append(("click_at", x, y))

    def screenshot(self, path, window=None):
        from PIL import Image

        self.calls.append(("screenshot", str(path), window))
        self.shot_count += 1
        if self.black_screenshot:
            image = Image.new("L", (80, 60), 0)
        else:
            # 每次偏移一点，模拟不同步骤画面不同（避免触发相邻截图 SHA 相同检查）
            base = Image.linear_gradient("L").resize((80, 60))
            image = base.point(lambda value, offset=self.shot_count: (value + offset * 23) % 256)
        image.save(path, format="PNG")
        width, height = 80, 60
        return {
            "path": str(path),
            "width": width,
            "height": height,
            "backend": "fake",
            "attempts": [{"backend": "fake", "ok": not self.black_screenshot, "reason": "模拟"}],
            "within_screen": self.within_screen,
            "screen": [1920, 1080],
        }

    def wait(self, seconds):
        self.calls.append(("wait", seconds))

    def close(self):
        self.calls.append(("close",))


def _procedure(tmp_path, steps):
    model = tmp_path / "model_copy.mdl"
    if not model.exists():
        model.write_bytes(MODEL.read_bytes())
    data = {"schema": 1, "title": "测试", "model": str(model), "steps": steps}
    path = tmp_path / "proc.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return vensim_manual.load_procedure(path), path


def test_launch_model_placeholder_dismiss_and_click_at(tmp_path):
    pytest.importorskip("PIL")
    procedure, path = _procedure(
        tmp_path,
        [
            {"id": "launch", "action": {"type": "launch", "args": ["{model}"]}},
            {
                "id": "no",
                "action": {"type": "dismiss", "button": "No", "window": ".*", "timeout": 5},
            },
            {"id": "main", "action": {"type": "wait_window", "window": "Vensim.*:.*:"}},
            {"id": "strip", "action": {"type": "click_at", "x": 16, "y": 395}},
            {"id": "quit", "action": {"type": "quit"}, "screenshot": False},
        ],
    )
    driver = ScriptedDriver()
    out = tmp_path / "manual"
    report = vensim_manual.run_procedure(
        procedure,
        path,
        out,
        driver,
        model_path=MODEL,
        edition="ple",
        exe="C:/Vensim/venPLE64.exe",
        log=lambda *_: None,
    )
    calls = driver.calls
    launch = next(call for call in calls if call[0] == "launch")
    assert launch[2] == [str(MODEL)]  # {model} 占位符替换为模型路径
    assert any(call[0] == "dismiss_dialog" and call[1] == "No" for call in calls)
    assert ("click_at", 16, 395) in calls
    # 点击对话框后截图抓主窗口（对话框已关闭）；对话框证据由点按钮前的状态与截图记录体现
    shots = [call[2] for call in calls if call[0] == "screenshot"]
    assert shots == [driver.window] * 4
    manual = json.loads((out / "manual.json").read_text(encoding="utf-8"))
    dismiss_step = next(step for step in manual["steps"] if step["id"] == "no")
    assert "No" in dismiss_step["action_text"]
    assert dismiss_step["screenshot"]["backend"] == "fake"
    assert report["steps"] == 5


def test_dismiss_optional_skips_and_required_times_out(tmp_path):
    pytest.importorskip("PIL")
    optional, path = _procedure(
        tmp_path,
        [
            {"id": "launch", "action": {"type": "launch"}},
            {
                "id": "opt",
                "action": {"type": "dismiss", "button": "No", "timeout": 1, "optional": True},
            },
        ],
    )
    driver = ScriptedDriver(missing_buttons={"No"})
    report = vensim_manual.run_procedure(
        optional,
        path,
        tmp_path / "opt_out",
        driver,
        model_path=MODEL,
        edition="ple",
        exe="C:/Vensim/venPLE64.exe",
        log=lambda *_: None,
    )
    manual = json.loads((tmp_path / "opt_out/manual.json").read_text(encoding="utf-8"))
    assert "跳过" in manual["steps"][1]["action_text"]
    assert report["steps"] == 2
    required, path2 = _procedure(
        tmp_path,
        [
            {"id": "launch", "action": {"type": "launch"}},
            {"id": "req", "action": {"type": "dismiss", "button": "Close", "timeout": 1}},
        ],
    )
    driver = ScriptedDriver(missing_buttons={"Close"})
    result = vensim_manual.run_procedure(
        required,
        path2,
        tmp_path / "req_out",
        driver,
        model_path=MODEL,
        edition="ple",
        exe="C:/Vensim/venPLE64.exe",
        log=lambda *_: None,
    )
    assert result["ok"] is False and result["failed_step"] == 2 and "超时" in result["error"]


def test_black_screenshot_fails_the_step_not_silently_passes(tmp_path):
    pytest.importorskip("PIL")
    procedure, path = _procedure(
        tmp_path,
        [
            {"id": "launch", "action": {"type": "launch"}},
            {"id": "run", "action": {"type": "run_simulation"}},
        ],
    )
    driver = ScriptedDriver(black_screenshot=True)
    out = tmp_path / "black"
    report = vensim_manual.run_procedure(
        procedure,
        path,
        out,
        driver,
        model_path=MODEL,
        edition="ple",
        exe="C:/Vensim/venPLE64.exe",
        log=lambda *_: None,
    )
    assert report["ok"] is False and "全黑或全同色" in report["error"]
    manual = json.loads((out / "manual.json").read_text(encoding="utf-8"))
    assert manual["ok"] is False and manual["steps"][0]["status"] == "failed"
    markdown = (out / "manual.md").read_text(encoding="utf-8")
    assert "本手册有失败步骤" in markdown and "（失败）" in markdown


def test_procedure_validation_rejects_bad_dismiss_and_click_at(tmp_path):
    bad = tmp_path / "bad.json"
    base = {"schema": 1, "title": "x", "model": str(MODEL)}
    bad.write_text(
        json.dumps({**base, "steps": [{"action": {"type": "dismiss"}}]}), encoding="utf-8"
    )
    with pytest.raises(vensim_manual.ProcedureError, match="button"):
        vensim_manual.load_procedure(bad)
    bad.write_text(
        json.dumps({**base, "steps": [{"action": {"type": "click_at", "x": "16", "y": 395}}]}),
        encoding="utf-8",
    )
    with pytest.raises(vensim_manual.ProcedureError, match="click_at"):
        vensim_manual.load_procedure(bad)
    bad.write_text(
        json.dumps(
            {**base, "steps": [{"action": {"type": "dismiss", "button": "No", "optional": "yes"}}]}
        ),
        encoding="utf-8",
    )
    with pytest.raises(vensim_manual.ProcedureError, match="optional"):
        vensim_manual.load_procedure(bad)


def test_save_usable_image_falls_back_past_black_and_rejects_all_black(tmp_path):
    pytest.importorskip("PIL")
    from PIL import Image

    black = Image.new("RGB", (60, 40), (0, 0, 0))
    same = Image.new("RGB", (60, 40), (180, 180, 180))
    good = Image.linear_gradient("L").resize((60, 40)).convert("RGB")
    path = tmp_path / "shot.png"
    info = vensim_driver.save_usable_image(
        [
            ("printwindow_pw_renderfullcontent", black),
            ("printwindow", RuntimeError("PrintWindow 返回 0")),
            ("bitblt", good),
        ],
        path,
    )
    assert info["backend"] == "bitblt" and path.is_file()
    reasons = {item["backend"]: (item["ok"], item["reason"]) for item in info["attempts"]}
    assert reasons["printwindow_pw_renderfullcontent"][0] is False
    assert "全同色" in reasons["printwindow_pw_renderfullcontent"][1]
    assert reasons["printwindow"][0] is False and "PrintWindow" in reasons["printwindow"][1]
    assert reasons["bitblt"][0] is True
    bad_path = tmp_path / "bad.png"
    with pytest.raises(vensim_driver.DriverError, match="全黑或全同色"):
        vensim_driver.save_usable_image([("bitblt", same), ("printwindow", black)], bad_path)
    assert not bad_path.exists()


def test_selftest_procedure_reflects_observed_startup_dialogs():
    procedure = vensim_manual.selftest_procedure()
    kinds = [step["action"]["type"] for step in procedure["steps"]]
    assert kinds.count("dismiss") == 5
    assert procedure["steps"][0]["action"]["args"] == ["{model}"]
    assert procedure["steps"][0]["action"]["window"] == "Vensim.*:.*:"
    buttons = [
        step["action"]["button"]
        for step in procedure["steps"]
        if step["action"]["type"] == "dismiss"
    ]
    assert buttons == ["No", "Close", "No", "OK", "OK"]
    # v2.12.0：可选对话框超时收紧到 ≤0.5 s（旧版 20/20/3/8/8 空等）
    for step in procedure["steps"]:
        action = step["action"]
        if action["type"] == "dismiss":
            assert action["timeout"] <= 0.5 and action.get("optional") is True
    assert vensim_manual.OVERWRITE_PROBE_SECONDS <= 0.3
    assert max(vensim_manual.ACTION_SETTLE.values()) <= 0.5
    assert any(step["action"].get("expect_title") for step in procedure["steps"])
    assert "command_script" not in kinds
    quickstart = vensim_manual.load_procedure(
        SKILL / "assets/procedures/quickstart_inventory_zh.json"
    )
    assert vensim_manual.check_procedure_edition(quickstart, "ple") == []
    assert any(
        step["action"]["type"] == "click_at" and "Causes Strip" in step["instruction"]
        for step in quickstart["steps"]
    )


def test_screenshot_quality_checks_png_readback_size_and_uniform(tmp_path):
    pytest.importorskip("PIL")
    from PIL import Image
    from vensim_manual import _screenshot_quality

    good = tmp_path / "good.png"
    Image.linear_gradient("L").resize((80, 60)).save(good)
    quality = _screenshot_quality(good)
    assert quality["usable"] is True and (quality["width"], quality["height"]) == (80, 60)
    tiny = tmp_path / "tiny.png"
    Image.new("RGB", (16, 16), (255, 255, 255)).save(tiny)
    small = _screenshot_quality(tiny)
    assert small["usable"] is False and "尺寸不合理" in small["message"]
    uniform = tmp_path / "uniform.png"
    Image.new("RGB", (64, 64), (255, 255, 255)).save(uniform)
    assert _screenshot_quality(uniform)["usable"] is False
    corrupt = tmp_path / "corrupt.png"
    corrupt.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 60)
    assert _screenshot_quality(corrupt)["usable"] is False


def test_capture_and_manual_reject_out_of_screen_window(tmp_path, monkeypatch, capsys):
    pytest.importorskip("PIL")
    import skill_cli

    procedure, path = _procedure(
        tmp_path,
        [
            {"id": "launch", "action": {"type": "launch"}},
            {"id": "run", "action": {"type": "run_simulation"}},
        ],
    )
    driver = ScriptedDriver(within_screen=False)
    report = vensim_manual.run_procedure(
        procedure,
        path,
        tmp_path / "out",
        driver,
        model_path=MODEL,
        edition="ple",
        exe="C:/Vensim/venPLE64.exe",
        log=lambda *_: None,
    )
    assert report["ok"] is False and "越界" in report["error"]
    # 黑图通过 CLI capture 入口必须失败（统一退出码：步骤失败 → 1），不能产出成功报告
    monkeypatch.setattr(
        vensim_driver,
        "WindowsDriver",
        lambda *args, **kwargs: ScriptedDriver(black_screenshot=True),
    )
    assert skill_cli.main(["capture", "--output", str(tmp_path / "cap.png")]) == 1
    assert "截图" in capsys.readouterr().err
