"""2.12.0：提速 3×（事件驱动 wait_ready、收紧超时、惰性截图、截图重试）、诚实 dismiss_dialog、
doctor 识别 venPLE64.exe、CLI/MCP 纯 JSON 契约与统一退出码、跨架构运行时 probe/manifest。"""

import ctypes
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/vensim-skill"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

import skill_cli  # noqa: E402
import vensim_driver  # noqa: E402
import vensim_editions  # noqa: E402
import vensim_manual  # noqa: E402

MODEL = SKILL / "assets/examples/inventory_zh.mdl"
MAIN_TITLE = "Vensim® PLE 11.1.0 : inventory_zh.mdl : Workbench Variable : Time"


def load_probe():
    path = SKILL / "runtime/probe.py"
    spec = importlib.util.spec_from_file_location("vensim_runtime_probe_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_manifest():
    return json.loads((SKILL / "runtime/manifest.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# 最小 Win32 假对象：顶层窗口 + 子控件 + BM_CLICK 关窗（可绑定 on_click）
# ---------------------------------------------------------------------------


class FakeWin32:
    def __init__(self, windows):
        self.windows = windows
        self.clicks = []

    def _win(self, hwnd):
        for window in self.windows:
            if window["hwnd"] == hwnd:
                return window
        return None

    def _child(self, hwnd):
        for window in self.windows:
            for child in window.get("children", []):
                if child["hwnd"] == hwnd:
                    return window, child
        return None, None

    def IsWindow(self, hwnd):
        return self._win(hwnd) is not None

    def IsWindowVisible(self, hwnd):
        window = self._win(hwnd)
        return bool(window and window.get("visible", True))

    def EnumWindows(self, callback, lparam):
        for window in list(self.windows):
            if window.get("visible", True) and not callback(window["hwnd"], lparam):
                break
        return True

    def EnumChildWindows(self, parent_hwnd, callback, lparam):
        window = self._win(parent_hwnd)
        if window:
            for child in list(window.get("children", [])):
                if not callback(child["hwnd"], lparam):
                    break
        return True

    def GetWindowTextLengthW(self, hwnd):
        window = self._win(hwnd)
        if window is not None:
            return len(window["title"])
        _parent, child = self._child(hwnd)
        return len(child["text"]) if child else 0

    def GetWindowTextW(self, hwnd, buffer, size):
        window = self._win(hwnd)
        if window is not None:
            text = window["title"]
        else:
            _parent, child = self._child(hwnd)
            text = child["text"] if child else ""
        buffer.value = text
        return len(text)

    def GetClassNameW(self, hwnd, buffer, size):
        window = self._win(hwnd)
        if window is not None:
            name = window.get("class", "wxWindowNR")
        else:
            _parent, child = self._child(hwnd)
            name = child["class"] if child else ""
        buffer.value = name
        return len(name)

    def SendMessageW(self, hwnd, message, wparam, lparam):
        self.clicks.append((hwnd, message, self._window_for_child(hwnd)))
        if message == 0x00F5:
            window = self._window_for_child(hwnd)
            if window is not None:
                hook = window.get("on_click")
                if callable(hook):
                    hook(window)
                else:
                    window["visible"] = False
        return 0

    def _window_for_child(self, hwnd):
        parent, child = self._child(hwnd)
        if parent is not None:
            return parent
        return self._win(hwnd)

    def GetWindowRect(self, hwnd, rect_ptr):
        rect = ctypes.cast(rect_ptr, ctypes.POINTER(ctypes.c_long * 4)).contents
        rect[0], rect[1], rect[2], rect[3] = 0, 0, 100, 80
        return True

    def GetSystemMetrics(self, index):
        return 0


def make_driver(windows):
    fake = FakeWin32(windows)
    driver = object.__new__(vensim_driver.WindowsDriver)
    driver.user32 = fake
    driver.gdi32 = fake
    driver.settle_seconds = 0.0
    driver._windows = {}
    driver.wait = lambda seconds: None
    return driver, fake


def _button(hwnd, text, cls="Button"):
    return {"hwnd": hwnd, "class": cls, "text": text}


# ---------------------------------------------------------------------------
# wait_ready / dismiss_dialog
# ---------------------------------------------------------------------------


def test_wait_ready_dismisses_startup_dialogs_and_waits_for_workbench():
    main = {"hwnd": 100, "title": "Vensim", "class": "wxWindowNR"}
    splash = {
        "hwnd": 200,
        "title": "Vensim Splash",
        "class": "wxWindowNR",
        "children": [_button(201, "Close")],
    }
    updates = {
        "hwnd": 300,
        "title": "Check for updates",
        "class": "#32770",
        "children": [_button(301, "&No"), _button(302, "&Yes")],
    }

    def after_splash_closed(window):
        splash["visible"] = False
        main["title"] = MAIN_TITLE

    splash["on_click"] = after_splash_closed
    driver, fake = make_driver([main, splash, updates])
    result = driver.wait_ready(model_name="inventory_zh.mdl", timeout=3)
    assert result["main_hwnd"] == 100
    assert "Workbench Variable" in result["title"]
    dismissed = {item["title"] for item in result["dismissed"]}
    assert "Check for updates" in dismissed and "Vensim Splash" in dismissed
    clicked = [call[0] for call in fake.clicks]
    assert 301 in clicked and 201 in clicked and 302 not in clicked
    assert all(call[1] == 0x00F5 for call in fake.clicks)


def test_wait_ready_answers_question_dialogs_by_text():
    main = {"hwnd": 100, "title": "Vensim"}
    backup = {
        "hwnd": 400,
        "title": "Question from Vensim",
        "class": "#32770",
        "children": [
            _button(401, "Open the automatic backup file?", cls="Static"),
            _button(402, "&No"),
            _button(403, "&Yes"),
        ],
    }

    def after_backup(window):
        backup["visible"] = False
        main["title"] = MAIN_TITLE

    backup["on_click"] = after_backup
    driver, fake = make_driver([main, backup])
    result = driver.wait_ready(model_name="inventory_zh.mdl", timeout=3)
    assert result["main_hwnd"] == 100
    assert [call[0] for call in fake.clicks] == [402]  # 自动备份问句点 No
    assert vensim_driver.startup_dialog_action(
        "Question from Vensim", "Overwrite current results?"
    ) == (
        "Yes",
        "overwrite",
    )
    assert vensim_driver.startup_dialog_action(
        "Question from Vensim", "Open automatic backup?"
    ) == (
        "No",
        "autosave",
    )
    assert vensim_driver.startup_dialog_action("Message from Vensim", "Model is OK.") is None


def test_wait_ready_times_out_with_visible_titles():
    driver, _fake = make_driver([{"hwnd": 100, "title": "Vensim"}])
    with pytest.raises(vensim_driver.WindowNotFound, match="wait_ready 超时"):
        driver.wait_ready(model_name="inventory_zh.mdl", timeout=0.2)


def test_dismiss_dialog_never_clicks_main_window_but_allow_main_can():
    main = {
        "hwnd": 100,
        "title": MAIN_TITLE,
        "class": "wxWindowNR",
        "children": [_button(101, "Close")],
    }
    driver, fake = make_driver([main])
    assert driver.dismiss_dialog("Close", ".*", timeout=0.1) is None
    assert fake.clicks == []
    result = driver.dismiss_dialog("Close", None, timeout=0.1, allow_main=True)
    assert result["dismissed"] is True and fake.clicks[0][0] == 101
    # 标准对话框类 #32770 即使标题不在已知列表也按对话框处理
    dialog = {
        "hwnd": 500,
        "title": "Custom Dialog",
        "class": "#32770",
        "children": [_button(501, "OK")],
    }
    driver2, fake2 = make_driver([dialog])
    result2 = driver2.dismiss_dialog("OK", ".*", timeout=0.1)
    assert result2["dismissed"] is True and fake2.clicks[0][0] == 501


def test_dismiss_dialog_reports_not_dismissed_when_window_stays():
    dialog = {
        "hwnd": 500,
        "title": "Message from Vensim",
        "class": "#32770",
        "children": [_button(501, "OK")],
        "on_click": lambda window: None,  # 点了不关（模拟卡住）
    }
    driver, _fake = make_driver([dialog])
    result = driver.dismiss_dialog("OK", None, timeout=0.1)
    assert result["dismissed"] is False and "未消失" in result["reason"]


def test_dismiss_action_fails_when_dialog_did_not_close(tmp_path):
    pytest.importorskip("PIL")
    procedure, path = _procedure(
        tmp_path,
        [
            {"id": "launch", "action": {"type": "launch"}, "screenshot": False},
            {
                "id": "close",
                "action": {"type": "dismiss", "button": "OK", "optional": True, "timeout": 0.5},
            },
        ],
    )
    driver = BaseFake(
        dismiss_result={"hwnd": 1, "title": "Message", "button": "OK", "dismissed": False}
    )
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
    assert report["ok"] is False and "未关闭" in report["error"]


# ---------------------------------------------------------------------------
# 惰性截图后端
# ---------------------------------------------------------------------------


def test_screenshot_backends_stop_at_first_usable(tmp_path):
    pytest.importorskip("PIL")
    from PIL import Image

    windows = [{"hwnd": 100, "title": MAIN_TITLE, "class": "wxWindowNR"}]

    def check(black_flags):
        driver, _fake = make_driver(windows)
        calls = []
        good = Image.linear_gradient("L").resize((100, 80)).convert("RGB")

        def grab(hwnd, width, height, flag):
            calls.append(flag)
            if black_flags.get(flag, False):
                return Image.new("RGB", (100, 80), (0, 0, 0))
            return good.copy()

        driver._grab_window_image = grab
        info = driver.screenshot(tmp_path / "shot.png", window=100)
        return info, calls

    info, calls = check({})
    assert info["backend"] == "printwindow_pw_renderfullcontent"
    assert calls == [2]  # 首个后端可用即停，不再渲染 PrintWindow(0)/BitBlt
    assert len(info["attempts"]) == 1
    info2, calls2 = check({2: True})
    assert info2["backend"] == "printwindow" and calls2 == [2, 0]
    reasons = [item["ok"] for item in info2["attempts"]]
    assert reasons == [False, True]


def test_screenshot_quality_retries_until_paint_finishes(tmp_path):
    pytest.importorskip("PIL")
    procedure, path = _procedure(
        tmp_path,
        [
            {"id": "launch", "action": {"type": "launch"}, "screenshot": False},
            {"id": "main", "action": {"type": "wait_window", "window": "Vensim"}},
        ],
    )
    driver = BaseFake(black_shots=1)  # 第一张全黑，第二张正常
    report = vensim_manual.run_procedure(
        procedure,
        path,
        tmp_path / "retry",
        driver,
        model_path=MODEL,
        edition="ple",
        exe="C:/Vensim/venPLE64.exe",
        log=lambda *_: None,
    )
    assert report["ok"] is True, report.get("error")
    shot = report["screenshots"][0]
    assert shot["screenshot_attempts"] == 2


# ---------------------------------------------------------------------------
# 纯 JSON 契约 / 统一退出码
# ---------------------------------------------------------------------------


class BaseFake(vensim_driver.BaseDriver):
    def __init__(self, black_shots=0, dismiss_result=None, launch_sleep=0.0):
        self.calls = []
        self.window = 10
        self.dialog = 20
        self.shots = 0
        self.black_shots = black_shots
        self.dismiss_result = dismiss_result
        self.launch_sleep = launch_sleep
        self.model_path = None
        self.message_texts = ["Model is OK.", "Units are OK"]

    def launch(self, exe, args=()):
        self.calls.append(("launch", str(exe), list(args)))
        if self.launch_sleep:
            # 让整体超时确定性触发（Windows 上 time.monotonic() 分辨率约 15.6 ms）
            import time

            time.sleep(self.launch_sleep)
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
            (Path(self.model_path).parent / "current.vdfx").write_bytes(
                b"fake vdfx " + str(self.shots).encode()
            )

    def type_text(self, text):
        self.calls.append(("type_text", text))

    def click_button(self, window_pattern, label):
        self.calls.append(("click_button", window_pattern, label))

    def dismiss_dialog(self, button_label, window_pattern=None, timeout=10.0):
        self.calls.append(("dismiss_dialog", button_label, window_pattern, timeout))
        if self.dismiss_result is not None:
            return self.dismiss_result
        return {
            "hwnd": self.dialog,
            "title": "模拟对话框",
            "button": button_label,
            "dismissed": True,
        }

    def wait_message_dialog(self, timeout=8.0):
        self.calls.append(("wait_message_dialog", timeout))
        text = self.message_texts.pop(0) if self.message_texts else "Model is OK."
        return {"hwnd": self.dialog, "title": "Message from Vensim", "texts": [text]}

    def window_title(self, window):
        return MAIN_TITLE

    def close_window(self, window, timeout=3.0):
        return True

    def click_at(self, x, y):
        self.calls.append(("click_at", x, y))

    def screenshot(self, path, window=None):
        from PIL import Image

        self.calls.append(("screenshot", str(path), window))
        self.shots += 1
        if self.shots <= self.black_shots:
            image = Image.new("L", (80, 60), 0)
        else:
            base = Image.linear_gradient("L").resize((80, 60))
            image = base.point(lambda value, offset=self.shots: (value + offset * 23) % 256)
        image.save(path, format="PNG")
        return {
            "path": str(path),
            "width": 80,
            "height": 60,
            "backend": "fake",
            "attempts": [{"backend": "fake", "ok": True, "reason": "模拟"}],
            "within_screen": True,
            "screen": [1920, 1080],
        }

    def wait(self, seconds):
        self.calls.append(("wait", seconds))

    def close(self):
        self.calls.append(("close",))


def _procedure(tmp_path, steps, name="proc.json"):
    model = tmp_path / "model_copy.mdl"
    if not model.exists():
        model.write_bytes(MODEL.read_bytes())
    data = {"schema": 1, "title": "2.12.0 测试", "model": str(model), "steps": steps}
    path = tmp_path / name
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return vensim_manual.load_procedure(path), path


def test_selftest_stdout_is_single_json_and_logs_go_to_stderr(tmp_path, monkeypatch, capsys):
    pytest.importorskip("PIL")
    monkeypatch.setattr(vensim_driver, "WindowsDriver", lambda *a, **k: BaseFake())
    out_dir = tmp_path / "selftest"
    rc = skill_cli.main(
        [
            "vensim-selftest",
            "--output-dir",
            str(out_dir),
            "--edition",
            "ple",
            "--vensim-exe",
            r"C:\Vensim\venPLE64.exe",
            "--out-json",
            str(tmp_path / "st.json"),
        ]
    )
    assert rc == 0
    captured = capsys.readouterr()
    payload = json.loads(captured.out)  # stdout 是单一纯 JSON 对象
    assert payload["pass"] is True
    assert payload["summary"]["steps_total"] == 11
    assert payload["summary"]["steps_passed"] == 11
    assert "[PASS]" in captured.err and "[01]" in captured.err  # 进度与明细走 stderr
    assert json.loads((tmp_path / "st.json").read_text(encoding="utf-8")) == payload
    # --quiet：只留 stdout 的 JSON
    out2 = tmp_path / "quiet"
    rc2 = skill_cli.main(
        [
            "vensim-selftest",
            "--output-dir",
            str(out2),
            "--edition",
            "ple",
            "--vensim-exe",
            r"C:\Vensim\venPLE64.exe",
            "--quiet",
        ]
    )
    assert rc2 == 0
    captured2 = capsys.readouterr()
    assert json.loads(captured2.out)["pass"] is True
    assert captured2.err == ""


def test_selftest_timeout_returns_exit_code_5(tmp_path, monkeypatch, capsys):
    pytest.importorskip("PIL")
    monkeypatch.setattr(vensim_driver, "WindowsDriver", lambda *a, **k: BaseFake(launch_sleep=0.08))
    rc = skill_cli.main(
        [
            "vensim-selftest",
            "--output-dir",
            str(tmp_path / "slow"),
            "--edition",
            "ple",
            "--vensim-exe",
            r"C:\Vensim\venPLE64.exe",
            "--timeout",
            "0.02",
            "--quiet",
        ]
    )
    assert rc == 5
    payload = json.loads(capsys.readouterr().out)
    assert payload["pass"] is False and payload["timed_out"] is True
    assert "ProcedureTimeout" in payload["error"]


def test_manual_progress_goes_to_stderr_not_stdout(tmp_path, monkeypatch, capsys):
    pytest.importorskip("PIL")
    procedure, path = _procedure(
        tmp_path,
        [
            {"id": "launch", "action": {"type": "launch"}, "screenshot": False},
            {"id": "quit", "action": {"type": "quit"}, "screenshot": False},
        ],
    )
    monkeypatch.setattr(vensim_driver, "WindowsDriver", lambda *a, **k: BaseFake())
    rc = skill_cli.main(
        [
            "manual",
            str(path),
            "--output-dir",
            str(tmp_path / "manual_out"),
            "--edition",
            "ple",
            "--vensim-exe",
            r"C:\Vensim\venPLE64.exe",
        ]
    )
    assert rc == 0
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert report["ok"] is True
    assert "[01]" in captured.err


def test_exit_code_contract_mapping():
    assert skill_cli.exit_code_for_exception(vensim_driver.DriverUnavailable("x")) == 4
    assert skill_cli.exit_code_for_exception(vensim_driver.StepFailed("x")) == 1
    assert skill_cli.exit_code_for_exception(vensim_driver.WindowNotFound("x")) == 1
    assert skill_cli.exit_code_for_exception(vensim_driver.DriverError("x")) == 1
    assert skill_cli.exit_code_for_exception(vensim_editions.EditionError("x")) == 3
    assert skill_cli.exit_code_for_exception(vensim_manual.ProcedureTimeout("x")) == 5
    assert skill_cli.exit_code_for_exception(vensim_manual.ProcedureError("x")) == 2
    assert skill_cli.exit_code_for_exception(KeyboardInterrupt()) == 130
    assert skill_cli.exit_code_for_exception(ValueError("x")) == 2


def test_default_drive_settle_env_override(monkeypatch):
    assert vensim_driver.default_drive_settle() == vensim_driver.DEFAULT_DRIVE_SETTLE == 0.25
    monkeypatch.setenv("VENSIM_SKILL_DRIVE_SETTLE", "0.1")
    assert vensim_driver.default_drive_settle() == 0.1
    monkeypatch.setenv("VENSIM_SKILL_DRIVE_SETTLE", "abc")
    assert vensim_driver.default_drive_settle() == 0.25
    monkeypatch.setenv("VENSIM_SKILL_DRIVE_SETTLE", "99")
    assert vensim_driver.default_drive_settle() == 0.25


def test_launch_action_calls_wait_ready_with_model_name(tmp_path):
    calls = []

    class ReadyFake(BaseFake):
        def wait_ready(self, model_name=None, timeout=30.0):
            calls.append((model_name, timeout))
            return {
                "main_hwnd": 10,
                "title": MAIN_TITLE,
                "dismissed": [
                    {"hwnd": 1, "title": "Vensim Splash", "button": "Close", "dismissed": True}
                ],
                "elapsed": 0.1,
            }

    procedure, path = _procedure(
        tmp_path,
        [
            {
                "id": "launch",
                "action": {"type": "launch", "args": ["{model}"]},
                "screenshot": False,
            },
            {"id": "quit", "action": {"type": "quit"}, "screenshot": False},
        ],
    )
    driver = ReadyFake()
    report = vensim_manual.run_procedure(
        procedure,
        path,
        tmp_path / "ready_out",
        driver,
        model_path=MODEL,
        edition="ple",
        exe="C:/Vensim/venPLE64.exe",
        log=lambda *_: None,
    )
    assert report["ok"] is True
    assert calls and calls[0][0] == "inventory_zh.mdl" and calls[0][1] <= 30.0


# ---------------------------------------------------------------------------
# doctor：venPLE64.exe + runtime 段
# ---------------------------------------------------------------------------


def test_doctor_detects_venple64_exe_via_shared_detection(tmp_path, monkeypatch):
    install = tmp_path / "Vensim PLE x64"
    install.mkdir()
    exe = install / "venPLE64.exe"
    exe.write_bytes(b"MZ")
    monkeypatch.setenv("ProgramFiles", str(tmp_path))
    monkeypatch.delenv("ProgramFiles(x86)", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    found = skill_cli._native_vensim("nt")
    assert any(str(item["path"]).endswith("venPLE64.exe") for item in found), found


def test_doctor_report_includes_runtime_section():
    report = skill_cli.doctor_report()
    runtime = report["runtime"]
    assert "error" not in runtime
    assert "facts" in runtime and "recommendation" in runtime
    assert runtime["facts"]["arch"] in {"x86_64", "aarch64"} or runtime["facts"]["arch"]


# ---------------------------------------------------------------------------
# 跨架构 probe 矩阵与 manifest schema
# ---------------------------------------------------------------------------


def _facts(**overrides):
    base = {
        "os": "Linux",
        "arch": "x86_64",
        "pagesize": 4096,
        "kernel": "6.12.123",
        "ntsync": False,
        "ulimit_n": 1024,
        "tmp": {"path": "/tmp", "free_bytes": 128 * 1024 * 1024, "fstype": "tmpfs"},
        "headless": {"display": None, "wayland_display": None, "xvfb": "/usr/bin/Xvfb"},
        "wine": {"binary": "/usr/bin/wine", "version": "wine-11.23"},
        "distro": {"id": "ubuntu", "version_id": "24.04"},
    }
    base.update(overrides)
    return base


def test_probe_recommends_x86_64_wine_and_notes_ntsync():
    probe = load_probe()
    rec = probe.recommend(_facts(), load_manifest())
    assert rec["plan"] == "x86_64_linux_wine"
    assert rec["env"]["WINEDEBUG"] == "-all"
    assert rec["env"]["WINEDLLOVERRIDES"] == "mscoree,mshtml="
    assert any("ntsync" in note for note in rec["notes"])
    with_ntsync = probe.recommend(_facts(ntsync=True), load_manifest())
    assert not any("ntsync" in note for note in with_ntsync["notes"])
    assert rec["fallback_chain"][0]["step"] == 1


def test_probe_arm64_4k_16k_64k_matrix():
    probe = load_probe()
    manifest = load_manifest()
    rec4k = probe.recommend(_facts(arch="aarch64", pagesize=4096), manifest)
    assert rec4k["plan"] == "arm64_hangover_fex" and rec4k["pagesize_ok"] is True
    assert rec4k["runtime"] == "hangover-12.0-rc3"
    assert rec4k["asset"]["name"] == "hangover_12.0-rc3_ubuntu2404_noble_arm64.tar"
    hops = [item["env"].get("HODLL64") for item in rec4k["fallback_chain"] if "env" in item]
    assert hops[0] == "libarm64ecfex.dll" and hops[1] == "box64ec.dll"
    assert rec4k["env"]["HODLL64"] == "libarm64ecfex.dll"
    assert any("ARM64 未在本仓库验证环境实跑" in note for note in rec4k["notes"])
    for pagesize in (16384, 65536):
        risky = probe.recommend(_facts(arch="aarch64", pagesize=pagesize), manifest)
        assert risky["plan"] == "arm64_hangover_fex_16k_pagesize_risk"
        assert risky["pagesize_ok"] is False
        assert any(str(pagesize) in warning for warning in risky["warnings"])


def test_probe_arm64_distro_asset_matching():
    probe = load_probe()
    manifest = load_manifest()
    rec = probe.recommend(
        _facts(arch="aarch64", pagesize=4096, distro={"id": "ubuntu", "version_id": "25.10"}),
        manifest,
    )
    assert rec["runtime"] == "hangover-11.16"
    assert rec["asset"]["name"] == "hangover_11.16_ubuntu2510_questing_arm64.tar"
    unknown = probe.recommend(
        _facts(arch="aarch64", pagesize=4096, distro={"id": "alpine", "version_id": "3.20"}),
        manifest,
    )
    assert unknown["asset"] is None
    assert any("未在 Hangover manifest 里匹配" in note for note in unknown["notes"])
    deb13 = probe.recommend(
        _facts(arch="aarch64", pagesize=4096, distro={"id": "debian", "version_id": "13"}),
        manifest,
    )
    assert deb13["asset"]["name"] == "hangover_12.0-rc3_debian13_trixie_arm64.tar"


def test_probe_other_platforms_and_warnings():
    probe = load_probe()
    manifest = load_manifest()
    assert probe.recommend(_facts(os="Windows"), manifest)["plan"] == "windows_native"
    assert probe.recommend(_facts(os="Darwin"), manifest)["plan"] == "unsupported_os"
    assert probe.recommend(_facts(arch="riscv64"), manifest)["plan"] == "unsupported_arch"
    warn = probe.recommend(
        _facts(
            tmp={"path": "/tmp", "free_bytes": 1024 * 1024, "fstype": "tmpfs"},
            headless={"xvfb": None},
            wine={"binary": None, "version": None},
        ),
        manifest,
    )
    joined = " ".join(warn["warnings"])
    assert "/tmp" in joined and "Xvfb" in joined and "wine" in joined


def test_probe_runtime_and_install_plan_cli_smoke(capsys):
    probe = load_probe()
    assert probe.main(["--probe", "--compact", "--no-vensim"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema"] == 1 and "facts" in payload and "recommendation" in payload
    assert probe.main(["--install-plan"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["vensim_installer"]["size"] == 135615984
    assert plan["vensim_installer"]["sha256"].startswith("43e2a9b0")
    assert any("不联网" in note for note in plan["notes"])
    rec = probe.recommend(_facts(arch="aarch64", pagesize=4096), load_manifest())
    assert rec["asset"]["sha256"] == (
        "e174d6493796dd1a79b2e373700176a3c1a8ee43d0dfaf2e40a1786bda493911"
    )
    # ARM64 安装清单：匹配发行版的 hangover 资产 + Box64 回落 zip，都带 sha256sum 校验命令
    arm_plan = probe.install_plan(facts=_facts(arch="aarch64", pagesize=4096))
    assert arm_plan["plan"] == "arm64_hangover_fex"
    names = [item.get("name") for item in arm_plan["downloads"]]
    assert "hangover_12.0-rc3_ubuntu2404_noble_arm64.tar" in names
    assert any(item.get("release") == "box64-v0.4.6" for item in arm_plan["downloads"])
    first = arm_plan["downloads"][0]
    assert first["verify"].startswith("curl -fL '") and "sha256sum -c -" in first["verify"]


def test_runtime_manifest_schema_and_no_binaries():
    manifest = load_manifest()
    assert manifest["schema"] == 1
    installer = manifest["vensim"]["installer"]
    assert installer["size"] == 135615984
    assert installer["sha256"] == (
        "43e2a9b0e3a866fe828f35c411b7f92ca769622619652e269b6c28d3341634b6"
    )
    reference = manifest["vensim"]["installed_exe_reference"]
    assert reference["size"] == 47150048 and len(reference["sha256"]) == 64
    expected_assets = {
        "hangover-12.0-rc3": 6,
        "hangover-11.16": 7,
        "box64-v0.4.6": 5,
        "FEX-2612.1": 0,
    }
    assert {name: len(entry["assets"]) for name, entry in manifest["runtimes"].items()} == (
        expected_assets
    )
    for name, entry in manifest["runtimes"].items():
        assert entry["release_url"].startswith("https://github.com/"), name
        assert entry["license"] in {"LGPL-2.1", "MIT"}
        for asset in entry["assets"]:
            assert asset["url"].startswith("https://github.com/")
            assert isinstance(asset["size"], int) and asset["size"] > 0
            assert len(asset["sha256"]) == 64
            int(asset["sha256"], 16)
            assert asset["name"].endswith(".zip") or asset["name"].endswith(".tar")
    runtime_dir = SKILL / "runtime"
    names = sorted(path.name for path in runtime_dir.rglob("*") if path.is_file())
    assert names == ["manifest.json", "probe.py", "wine-run.sh"]
    for path in runtime_dir.rglob("*"):
        if path.is_file():
            assert path.suffix in {".json", ".py", ".sh"}
            assert path.stat().st_size < 100_000


def test_wine_run_sh_contract_and_syntax():
    script = SKILL / "runtime/wine-run.sh"
    text = script.read_text(encoding="utf-8")
    for needle in (
        "WINEDEBUG",
        "WINEDLLOVERRIDES",
        "wineserver",
        "flock",
        "Xvfb",
        "--kill-server",
        "BOX64_DYNAREC_STRONGMEM",
        "libarm64ecfex.dll",
        "box64ec.dll",
    ):
        assert needle in text, needle
    bash = shutil.which("bash")
    if bash:
        result = subprocess.run([bash, "-n", str(script)], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr


# ---------------------------------------------------------------------------
# 2.12.1：便携布局 probe（VENSIM_SKILL_WINE_ROOT）与发布包排除仿真产物
# ---------------------------------------------------------------------------


def test_probe_portable_wine_root_layout_uses_root_prefix_and_sysroot_xvfb(tmp_path, monkeypatch):
    probe = load_probe()
    monkeypatch.setattr(probe.platform, "system", lambda: "Linux")
    monkeypatch.setattr(probe, "_which", lambda name: None)
    root = tmp_path / "wine-runtime"
    wine = root / "wine" / "wine-11.23-amd64-wow64" / "bin" / "wine"
    wine.parent.mkdir(parents=True)
    wine.write_text("#!/bin/sh\necho wine-11.23\n", encoding="utf-8")
    wine.chmod(0o755)
    prefix = root / "prefix"
    prefix.mkdir()
    (prefix / "system.reg").write_text("WINE REGISTRY Version 2\n", encoding="utf-8")
    xvfb = root / "sysroot" / "usr" / "bin" / "Xvfb-patched"
    xvfb.parent.mkdir(parents=True)
    xvfb.write_text("#!/bin/sh\n", encoding="utf-8")
    xvfb.chmod(0o755)
    env = {"VENSIM_SKILL_WINE_ROOT": str(root), "PATH": "/usr/bin:/bin"}
    facts = probe.collect_facts(env=env, include_vensim=False)
    assert facts["wine"]["binary"] == str(wine)
    assert facts["prefix"]["path"] == str(prefix)
    assert facts["prefix"]["exists"] is True
    assert facts["prefix"]["system_reg"] is True
    assert facts["headless"]["xvfb"] == str(xvfb)
    rec = probe.recommend(facts, load_manifest())
    assert not any("未找到 Xvfb" in warning for warning in rec["warnings"])
    # 显式 WINEPREFIX 仍然优先于便携根目录默认值
    explicit = tmp_path / "explicit-prefix"
    facts2 = probe.collect_facts(env={**env, "WINEPREFIX": str(explicit)}, include_vensim=False)
    assert facts2["prefix"]["path"] == str(explicit)
    # 便携 sysroot 里只有普通 Xvfb 时也能识别
    plain = root / "sysroot" / "usr" / "bin" / "Xvfb"
    xvfb.rename(plain)
    facts3 = probe.collect_facts(env=env, include_vensim=False)
    assert facts3["headless"]["xvfb"] == str(plain)


def test_package_release_excludes_and_rejects_simulation_artifacts(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "tools"))
    import package_release

    for name in ("current.vdfx", "run.vdf", "state.3vmfx", "table.out", "debug.log", "x.tmp"):
        assert package_release.is_excluded(Path(name)), name
    relative = {path.relative_to(SKILL).as_posix() for path in package_release.release_files()}
    assert "assets/examples/current.vdfx" not in relative
    assert not any(
        name.lower().endswith((".vdfx", ".vdf", ".3vmfx", ".out", ".log", ".tmp"))
        for name in relative
    )
    fake_skill = tmp_path / "vensim-skill"
    (fake_skill / "assets/examples").mkdir(parents=True)
    (fake_skill / "SKILL.md").write_text("ok", encoding="utf-8")
    (fake_skill / "assets/examples/current.vdfx").write_bytes(b"vdfx")
    (fake_skill / "assets/examples/ok.mdl").write_text("ok", encoding="utf-8")
    monkeypatch.setattr(package_release, "SKILL", fake_skill)
    monkeypatch.setattr(package_release, "ROOT", tmp_path)
    names = sorted(
        path.relative_to(fake_skill).as_posix() for path in package_release.release_files()
    )
    assert names == ["SKILL.md", "assets/examples/ok.mdl"]
    with pytest.raises(SystemExit, match="禁止收录"):
        package_release.verify_release_members([fake_skill / "assets/examples/current.vdfx"])
