r"""真实 Vensim 实跑抓出的 P0/P1 缺陷回归测试（Z:\…\handoffs\…-实跑-…/REPORT.md）。

覆盖：cp1252 管道下的 UTF-8 输出、显式 --vensim-exe 与版本号规范化、点击按钮只认 Button 类、
focus 不缩小最大化窗口、窗口匹配跳过 Splash/About、黑像素占比 > 50% 判失败、
manual 假阳性防护（连续同图/对话框文本不符/无 .vdfx 结果）、PLE 门控 Ctrl+E、WM_CLOSE 退出、
goal 默认 4K + report 风格。
"""

import io
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/vensim-skill"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

import console  # noqa: E402
import skill_cli  # noqa: E402
import vensim_driver  # noqa: E402
import vensim_editions  # noqa: E402
import vensim_manual  # noqa: E402

MODEL = SKILL / "assets/examples/inventory_zh.mdl"

# ---------------------------------------------------------------------------
# 1. cp1252 管道编码保护
# ---------------------------------------------------------------------------


def test_configure_stdio_survives_cp1252_pipe():
    raw = io.BytesIO()
    pipe = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
    old_stdout = sys.stdout
    try:
        sys.stdout = pipe
        console.configure_stdio()
        assert sys.stdout.encoding.lower().replace("-", "") == "utf8"
        print(json.dumps({"中文": "已修正"}, ensure_ascii=False))
        sys.stdout.flush()
    finally:
        sys.stdout = old_stdout
    assert "已修正".encode() in raw.getvalue()


def test_cli_main_reconfigures_stdio(monkeypatch):
    raw = io.BytesIO()
    pipe = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
    old_stdout = sys.stdout
    try:
        sys.stdout = pipe
        assert skill_cli.main(["--version"]) == 0
        sys.stdout.flush()
    finally:
        sys.stdout = old_stdout
    assert b"vensim-system-dynamics-skill" in raw.getvalue()


# ---------------------------------------------------------------------------
# 2. vensim-info：显式 exe、版本号规范化、About 实测矩阵
# ---------------------------------------------------------------------------


def test_explicit_exe_becomes_candidate_without_contradictory_note():
    exe = r"C:\Program Files\Vensim PLE x64\venPLE64.exe"
    info = {"candidates": [], "note": "未在本机找到 Vensim 安装"}
    edition, candidate = vensim_editions.select_edition(info, None, exe)
    assert edition == "ple" and candidate["source"] == "explicit"
    report = vensim_editions.format_info(info, edition, candidate)
    assert report["selected"]["exe"] == exe
    assert [item["exe"] for item in report["candidates"]] == [exe]
    assert "note" not in report
    # 单独 --edition + --vensim-exe 也保持一致
    edition2, candidate2 = vensim_editions.select_edition(info, "ple", exe)
    report2 = vensim_editions.format_info(info, edition2, candidate2)
    assert report2["selected"]["source"] == "explicit" and "note" not in report2
    # 名称判不出版本类型时，要求同时给 --edition
    with pytest.raises(ValueError, match="--edition"):
        vensim_editions.select_edition(info, None, r"C:\Apps\whatever.exe")


def test_cli_vensim_info_accepts_explicit_exe(capsys):
    exe = r"C:\Program Files\Vensim PLE x64\venPLE64.exe"
    assert skill_cli.main(["vensim-info", "--vensim-exe", exe]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["edition"] == "ple"
    assert report["selected"]["source"] == "explicit"
    assert report["candidates"] and "note" not in report


def test_version_normalization_and_about_matrix_updates():
    assert vensim_editions.normalize_version_text("11,1,0,0") == "11.1.0.0"
    assert vensim_editions.normalize_version_text(" 11 , 1 , 0 , 0 ") == "11.1.0.0"
    caps_ple = vensim_editions.capabilities("ple")
    assert "loop_analysis" not in caps_ple and "xmile" in caps_ple and "ai_companion" in caps_ple
    assert "loop_identification" in caps_ple and "sens2all" in caps_ple
    assert "sensitivity_monte_carlo" not in caps_ple  # 门控仍按官方表
    assert "kalman_filtering" in vensim_editions.FEATURES
    observed = vensim_editions.WINE_OBSERVED
    assert "Loop analysis" in observed["about_disabled"]
    assert {"Reality Check", "AI companion", "XMILE"} <= set(observed["about_enabled"])
    assert any("Loop analysis" in line for line in observed["differences_from_chart"])


# ---------------------------------------------------------------------------
# 3. Win32 行为：focus / 按钮类过滤 / 跳过 Splash
# ---------------------------------------------------------------------------


class FakeUser32:
    def __init__(self, children=None, iconic=False, dialog_hwnd=None):
        self.children = children or {}
        self.iconic = iconic
        self.calls = []
        self.dialog_hwnd = dialog_hwnd
        self.dialog_open = True

    def IsWindow(self, hwnd):
        return not (hwnd == self.dialog_hwnd and not self.dialog_open)

    def IsWindowVisible(self, hwnd):
        return self.IsWindow(hwnd)

    def IsIconic(self, hwnd):
        return self.iconic

    def ShowWindow(self, hwnd, flag):
        self.calls.append(("ShowWindow", hwnd, flag))
        return True

    def BringWindowToTop(self, hwnd):
        self.calls.append(("BringWindowToTop", hwnd))
        return True

    def SetForegroundWindow(self, hwnd):
        self.calls.append(("SetForegroundWindow", hwnd))
        return True

    def EnumChildWindows(self, parent, callback, lparam):
        for hwnd in self.children:
            if not callback(hwnd, lparam):
                break
        return True

    def GetClassNameW(self, hwnd, buffer, size):
        text = self.children[hwnd][0]
        buffer.value = text
        return len(text)

    def GetWindowTextLengthW(self, hwnd):
        return len(self.children[hwnd][1])

    def GetWindowTextW(self, hwnd, buffer, size):
        text = self.children[hwnd][1]
        buffer.value = text
        return len(text)

    def SendMessageW(self, hwnd, message, wparam, lparam):
        self.calls.append(("SendMessageW", hwnd, message))
        if message == 0x00F5 and self.dialog_hwnd is not None:
            self.dialog_open = False  # 模拟点击后对话框消失
        return 0


def _bare_driver(user32):
    driver = object.__new__(vensim_driver.WindowsDriver)
    driver.user32 = user32
    driver.settle_seconds = 0.0
    driver._windows = {}
    driver.wait = lambda seconds: None
    return driver


def test_focus_never_restores_maximized_window():
    fake = FakeUser32(iconic=False)
    driver = _bare_driver(fake)
    driver.focus(101)
    flags = [call[2] for call in fake.calls if call[0] == "ShowWindow"]
    assert flags == [5]  # SW_SHOW 不改尺寸，绝不 SW_RESTORE(9)
    fake_min = FakeUser32(iconic=True)
    driver.user32 = fake_min
    driver.focus(101)
    assert [call[2] for call in fake_min.calls if call[0] == "ShowWindow"] == [9]


def test_click_matches_only_button_class_not_static_text():
    children = {
        11: ("Static", "Model is OK."),
        12: ("Button", "&OK"),
        13: ("wxWindowNR", "OK"),
    }
    fake = FakeUser32(children=children, dialog_hwnd=500)
    driver = _bare_driver(fake)
    found = driver._find_child_button(500, "OK")
    assert found == (12, "Button")
    driver.visible_windows = lambda: [(500, "Message from Vensim")]
    result = driver.dismiss_dialog("OK", None, timeout=0.5)
    assert result["hwnd"] == 500 and result["title"] == "Message from Vensim"
    assert result["button"] == "OK" and result["dismissed"] is True
    clicks = [call for call in fake.calls if call[0] == "SendMessageW"]
    assert clicks == [("SendMessageW", 12, 0x00F5)]  # 发给真 Button，不是 Static 11


def test_dismiss_dialog_refuses_main_window_and_checks_disappearance():
    children = {
        11: ("Static", "inventory_zh"),
        12: ("Button", "Close"),
    }
    main_title = "Vensim® PLE 11.1.0 : inventory_zh.mdl : Workbench Variable : Time"
    fake = FakeUser32(children=children, dialog_hwnd=700)
    driver = _bare_driver(fake)
    driver.visible_windows = lambda: [(700, main_title)]
    # 主窗口含 Close 按钮也必须拒绝（Warm2 旧 Bug：把主窗 Close 当 About 点掉）
    assert driver.dismiss_dialog("Close", ".*", timeout=0.1) is None
    assert not [call for call in fake.calls if call[0] == "SendMessageW"]
    # 允许显式 allow_main 时才可点（默认不用）
    result = driver.dismiss_dialog("Close", None, timeout=0.1, allow_main=True)
    assert result is not None and result["dismissed"] is True
    # 对话框点了但没消失 → dismissed=False（不得假报成功）
    stuck = FakeUser32(children={12: ("Button", "OK")}, dialog_hwnd=800)
    stuck.open = True
    stuck.IsWindow = lambda hwnd: True
    stuck.IsWindowVisible = lambda hwnd: True
    driver2 = _bare_driver(stuck)
    driver2.visible_windows = lambda: [(800, "Message from Vensim")]
    result2 = driver2.dismiss_dialog("OK", None, timeout=0.1)
    assert result2 is not None and result2["dismissed"] is False and "未消失" in result2["reason"]


def test_short_button_labels_do_not_partially_match_other_buttons():
    children = {
        11: ("Static", "Message from Vensim"),
        12: ("Button", "Check Now"),
        13: ("Button", "Open"),
    }
    fake = FakeUser32(children=children)
    driver = _bare_driver(fake)
    # "No" 不得命中 "Check Now" / "Open"；只有真正文字为 No 的按钮才匹配
    assert driver._find_child_button(500, "No") is None
    assert driver._find_child_button(500, "Close") is None
    fake.children[14] = ("Button", "&No")
    assert driver._find_child_button(500, "No") == (14, "Button")
    # 较长标签仍允许包含匹配（如 "Check Now" 匹配 "Check Now"）
    assert driver._find_child_button(500, "Check Now") == (12, "Button")


def test_find_window_skips_splash_and_temporary_window():
    fake = FakeUser32()
    driver = _bare_driver(fake)
    titles = {
        1: "Check for updates",
        2: "Vensim Splash",
        3: "Vensim",
        4: "Vensim® PLE 11.1.0 : inventory_zh.mdl : Workbench Variable : Time",
    }
    driver._titles = lambda: titles
    assert driver.find_window("Vensim", timeout=0.2) == 4
    assert driver.find_window("Splash", timeout=0.2) == 2
    assert driver._is_startup_window("Vensim Splash")
    assert not driver._is_startup_window(titles[4])


# ---------------------------------------------------------------------------
# 4. 截图：黑像素占比 > 50% 判失败
# ---------------------------------------------------------------------------


def test_black_fraction_over_half_is_rejected(tmp_path):
    pytest.importorskip("PIL")
    from PIL import Image

    image = Image.new("RGB", (100, 100), (240, 240, 240))
    for y in range(60):  # 60% 黑：模拟未绘完/被模态框遮住的窗口
        for x in range(100):
            image.putpixel((x, y), (0, 0, 0))
    path = tmp_path / "partial.png"
    with pytest.raises(vensim_driver.DriverError, match="黑像素占比"):
        vensim_driver.save_usable_image([("printwindow_pw_renderfullcontent", image)], path)
    assert not path.exists()


# ---------------------------------------------------------------------------
# 5. manual 假阳性防护与退出/Ctrl+E 行为
# ---------------------------------------------------------------------------


class Scripted(vensim_driver.BaseDriver):
    def __init__(
        self,
        *,
        same_image=False,
        message_texts=None,
        write_vdfx=True,
        model_path=None,
        missing_buttons=(),
    ):
        self.calls = []
        self.window = 100
        self.dialog = 200
        self.same_image = same_image
        self.missing_buttons = set(missing_buttons)
        self.message_texts = (
            list(message_texts) if message_texts is not None else ["Model is OK.", "Units are OK"]
        )
        self.write_vdfx = write_vdfx
        self.model_path = model_path
        self.shots = 0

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
        if keys == "ctrl+r" and self.write_vdfx and self.model_path:
            target = Path(self.model_path).parent / "current.vdfx"
            target.write_bytes(b"fake vdfx")

    def type_text(self, text):
        self.calls.append(("type_text", text))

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

    def screenshot(self, path, window=None):
        from PIL import Image

        self.calls.append(("screenshot", str(path), window))
        self.shots += 1
        offset = 0 if self.same_image else self.shots * 29
        image = (
            Image.linear_gradient("L").resize((80, 60)).point(lambda value: (value + offset) % 256)
        )
        image.save(path, format="PNG")
        return {
            "path": str(path),
            "width": 80,
            "height": 60,
            "backend": "fake",
            "within_screen": True,
        }

    def wait(self, seconds):
        self.calls.append(("wait", seconds))

    def close(self):
        self.calls.append(("close",))


def _model_copy(tmp_path):
    target = tmp_path / "model.mdl"
    if not target.exists():
        target.write_bytes(MODEL.read_bytes())
    return target


def _proc(tmp_path, steps):
    model = _model_copy(tmp_path)
    data = {"schema": 1, "title": "P0 测试", "model": str(model), "steps": steps}
    path = tmp_path / "proc.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return vensim_manual.load_procedure(path), path, model


def _run(tmp_path, steps, driver, outname="out"):
    procedure, path, model = _proc(tmp_path, steps)
    report = vensim_manual.run_procedure(
        procedure,
        path,
        tmp_path / outname,
        driver,
        model_path=model,
        edition="ple",
        exe="C:/Vensim/venPLE64.exe",
        log=lambda *_: None,
    )
    return report, tmp_path / outname


def test_duplicate_consecutive_screenshot_is_rejected(tmp_path):
    pytest.importorskip("PIL")
    driver = Scripted(same_image=True)
    report, out = _run(
        tmp_path,
        [
            {"id": "launch", "action": {"type": "launch"}},
            {"id": "main", "action": {"type": "wait_window", "window": "Vensim"}},
        ],
        driver,
    )
    assert report["ok"] is False
    assert "完全相同" in report["error"]
    manual = json.loads((out / "manual.json").read_text(encoding="utf-8"))
    assert manual["failed_step"] == 2 and manual["steps"][1]["status"] == "failed"


def test_check_model_requires_expected_dialog_text(tmp_path):
    pytest.importorskip("PIL")
    driver = Scripted(message_texts=["Model has 3 errors."])
    report, _ = _run(
        tmp_path,
        [
            {"id": "launch", "action": {"type": "launch"}, "screenshot": False},
            {"id": "check", "action": {"type": "check_model", "timeout": 1}},
        ],
        driver,
    )
    assert report["ok"] is False and "Model is OK" in report["error"]
    driver2 = Scripted(message_texts=[])
    report2, _ = _run(
        tmp_path,
        [
            {"id": "launch", "action": {"type": "launch"}, "screenshot": False},
            {"id": "check", "action": {"type": "check_model", "timeout": 1}},
        ],
        driver2,
        outname="out2",
    )
    assert report2["ok"] is False and "没有出现结果对话框" in report2["error"]


def test_run_simulation_requires_new_result_file_and_handles_overwrite(tmp_path):
    pytest.importorskip("PIL")
    driver = Scripted(write_vdfx=False)
    report, _ = _run(
        tmp_path,
        [
            {
                "id": "launch",
                "action": {"type": "launch", "args": ["{model}"]},
                "screenshot": False,
            },
            {"id": "run", "action": {"type": "run_simulation", "timeout": 0.4}},
        ],
        driver,
    )
    assert report["ok"] is False and ".vdfx/.vdf" in report["error"]
    driver2 = Scripted(write_vdfx=True)
    report2, _ = _run(
        tmp_path,
        [
            {
                "id": "launch",
                "action": {"type": "launch", "args": ["{model}"]},
                "screenshot": False,
            },
            {"id": "run", "action": {"type": "run_simulation", "timeout": 1}},
        ],
        driver2,
        outname="out2",
    )
    assert report2["ok"] is True and report2["result_file"].endswith("current.vdfx")
    # 运行后自动处理覆盖询问（Question from Vensim → Yes）；探测只等 0.3 s（v2.12.0 起非阻塞）
    assert (
        "dismiss_dialog",
        "Yes",
        r"Question from Vensim",
        vensim_manual.OVERWRITE_PROBE_SECONDS,
    ) in driver2.calls


def test_simulation_setup_gated_on_ple_and_quit_uses_wm_close(tmp_path):
    pytest.importorskip("PIL")
    driver = Scripted()
    report, _ = _run(
        tmp_path,
        [
            {"id": "launch", "action": {"type": "launch"}, "screenshot": False},
            {"id": "setup", "action": {"type": "simulation_setup"}},
        ],
        driver,
    )
    assert report["ok"] is False and "Simulation Setup" in report["error"]
    driver2 = Scripted()
    report2, _ = _run(
        tmp_path,
        [
            {"id": "launch", "action": {"type": "launch"}, "screenshot": False},
            {"id": "quit", "action": {"type": "quit"}, "screenshot": False},
        ],
        driver2,
        outname="out2",
    )
    assert report2["ok"] is True
    assert ("close_window", 100) in driver2.calls and ("close",) in driver2.calls
    assert ("hotkey", "alt+f4") not in driver2.calls


# ---------------------------------------------------------------------------
# 6. goal 默认 4K + report 风格
# ---------------------------------------------------------------------------


def test_goal_defaults_to_4k_report_figures(tmp_path):
    pytest.importorskip("matplotlib")
    pytest.importorskip("PIL")
    from PIL import Image

    goal = {
        "title": "默认 4K 报告验收",
        "model": {"molecule": "first_order_decay"},
        "study": {
            "mode": "perturb",
            "variables": ["库存"],
            "parameters": ["衰减时间"],
            "changes": [-0.2, 0.2],
        },
    }
    goal_path = tmp_path / "goal.json"
    goal_path.write_text(json.dumps(goal, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "goal_out"
    stream = io.StringIO()
    with contextlib_redirect(stream):
        assert skill_cli.main(["goal", "run", str(goal_path), "--output-dir", str(out)]) == 0
    summary = json.loads((out / "goal_summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "passed", summary
    figures = sorted((out / "stages/study/figures").glob("*.png"))
    assert figures, list((out / "stages/study/figures").glob("*"))
    for figure in figures:
        with Image.open(figure) as image:
            assert image.size == (3840, 2160), figure.name
    manifest = next((out / "stages/study/figures").glob("*.plot.json"))
    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert data["theme"] == "report" and data["palette"] == "okabe-ito"
    assert data["size"]["width_px"] == 3840 and data["size"]["height_px"] == 2160


def contextlib_redirect(stream):
    import contextlib

    return contextlib.redirect_stdout(stream)


def test_selftest_continues_when_optional_autosave_dialog_is_absent(tmp_path):
    """干净模型目录没有 *.3vmfx 提示时，Step 04 optional dismiss 是 no-op，不得因重复截图拦截。"""
    pytest.importorskip("PIL")
    procedure = vensim_manual.selftest_procedure()
    model = _model_copy(tmp_path)
    procedure_path = tmp_path / "selftest.json"
    procedure_path.write_text(
        json.dumps(procedure, ensure_ascii=False, default=list), encoding="utf-8"
    )
    loader = vensim_manual.load_procedure
    # selftest_procedure() 已含规范化后的步骤，直接复用；用原样数据写盘再经 load 验证
    data = {
        key: procedure[key]
        for key in ("schema", "title", "subtitle", "description", "author", "model")
    }
    data["steps"] = [{k: v for k, v in step.items() if k != "index"} for step in procedure["steps"]]
    procedure_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    loaded = loader(procedure_path)
    driver = Scripted(missing_buttons={"No"}, write_vdfx=True)
    report = vensim_manual.run_procedure(
        loaded,
        procedure_path,
        tmp_path / "selftest_out",
        driver,
        model_path=model,
        edition="ple",
        exe="C:/Vensim/venPLE64.exe",
        log=lambda *_: None,
    )
    assert report["ok"] is True, report.get("error")
    manual = json.loads((tmp_path / "selftest_out/manual.json").read_text(encoding="utf-8"))
    steps = {step["id"]: step for step in manual["steps"]}
    assert steps["dismiss_updates"]["status"] == "ok"
    assert "跳过" in steps["dismiss_updates"]["action_text"]
    assert steps["dismiss_updates"]["screenshot"] is None
    assert steps["dismiss_autosave"]["status"] == "ok"
    assert steps["dismiss_autosave"]["screenshot"] is None
    assert steps["dismiss_about"]["screenshot"] is not None
    assert report["result_file"].endswith("current.vdfx")
    assert all(step["status"] == "ok" for step in manual["steps"])
