"""Vensim 桌面窗口驱动（Windows 真机，标准库 ctypes + Pillow 截图）。

这个模块只负责最基本的窗口操作：启动进程、按标题找窗口、激活窗口、发送快捷键和
Unicode 文字、按按钮文字点击对话框按钮、截取窗口 PNG。完整步骤编排在 vensim_manual.py。

已核对的事实（2027-01-01）：真实 Vensim PLE 11.1.0 x64 曾在便携 Wine 11.23 前缀里跑通
「命令行带 .mdl 打开 → Ctrl+T/U/R → Causes Strip → 图窗口 Ctrl+S 存 PNG」，并确认每次启动约 4–8 秒后
固定弹出更新检查提示（Yes/No）与 About（Close），Wine 下 Windows 侧 ImageGrab 抓到的是全黑。
真实 Windows 桌面环境尚未验证；本仓库 CI 用假驱动（FakeDriver）验证编排、门控、截图判定与手册组装。
首次在真机使用时请先运行 `vensim-selftest`，它会逐步报告哪一步成功、哪一步失败。
"""

from __future__ import annotations

import ctypes
import hashlib
import re
import subprocess  # nosec B404 - 启动本机 Vensim 进程
import sys
import time
from pathlib import Path

_WINFUNCTYPE = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)


class DriverError(RuntimeError):
    """驱动层错误基类。"""


class DriverUnavailable(DriverError):
    """当前平台不能使用真实窗口驱动（非 Windows 或缺少 Pillow）。"""


class WindowNotFound(DriverError):
    """在超时时间内没有找到标题匹配的窗口。"""


class StepFailed(DriverError):
    """过程步骤执行失败。"""


def image_is_uniform(path: Path, tolerance: int = 3) -> tuple[bool, str]:
    """检查 PNG 是否全黑/全同色（无交互桌面的 CI 主机上截图可能如此）。

    返回 (是否可用, 说明)。Pillow 缺失时抛 DriverUnavailable。
    """
    try:
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - 取决于可选依赖
        raise DriverUnavailable("检查截图需要 Pillow（requirements/constraints.txt）") from exc
    with Image.open(path) as image:
        gray = image.convert("L")
        low, high = gray.getextrema()
        width, height = image.size
    if low == high:
        return False, f"截图全部是同一灰度值 {low}（{width}×{height}）"
    if high - low <= tolerance and high <= 8:
        return False, f"截图接近全黑（灰度 {low}–{high}，{width}×{height}）"
    return True, f"截图有内容（灰度 {low}–{high}，{width}×{height}）"


def save_usable_image(candidates, path: Path, tolerance: int = 3) -> dict:
    """按顺序接纳截图结果 [(backend, PIL.Image 或 Exception)]，跳过全黑/全同色，写出第一张可用图像。

    全部候选都不可用时抛 DriverError：全黑或全同色的图像不能当成功截图。
    """
    try:
        from PIL import Image  # noqa: F401 - 确认依赖可用
    except ImportError as exc:  # pragma: no cover - 取决于可选依赖
        raise DriverUnavailable("窗口截图需要 Pillow（requirements/constraints.txt）") from exc
    path = Path(path)
    attempts = []
    for backend, payload in candidates:
        if isinstance(payload, Exception):
            attempts.append(
                {"backend": backend, "ok": False, "reason": f"{type(payload).__name__}: {payload}"}
            )
            continue
        gray = payload.convert("L")
        low, high = gray.getextrema()
        width, height = payload.size
        if width < 32 or height < 32 or width > 30000 or height > 30000:
            attempts.append(
                {
                    "backend": backend,
                    "ok": False,
                    "reason": f"图像尺寸不合理（{width}×{height}）",
                }
            )
            continue
        if low == high:
            attempts.append(
                {
                    "backend": backend,
                    "ok": False,
                    "reason": f"图像全同色（灰度 {low}，{width}×{height}）",
                }
            )
            continue
        if high - low <= tolerance and high <= 8:
            attempts.append(
                {
                    "backend": backend,
                    "ok": False,
                    "reason": f"图像接近全黑（灰度 {low}–{high}，{width}×{height}）",
                }
            )
            continue
        # 半成品窗口/被模态框遮住的目标窗口会出现大片黑色：黑像素占比 > 50% 判不可用
        histogram = gray.histogram()
        total = width * height
        black_pixels = sum(histogram[:24])  # 灰度 0–23 视为黑
        black_fraction = black_pixels / total if total else 1.0
        unique_colors = sum(1 for count in histogram if count)
        if black_fraction > 0.5:
            attempts.append(
                {
                    "backend": backend,
                    "ok": False,
                    "reason": (
                        f"黑像素占比 {black_fraction:.1%} 超过 50%"
                        f"（窗口可能未绘完或被模态框遮挡，{width}×{height}）"
                    ),
                }
            )
            continue
        if unique_colors < 8:
            attempts.append(
                {
                    "backend": backend,
                    "ok": False,
                    "reason": f"灰度级只有 {unique_colors} 种（图像近乎空白，{width}×{height}）",
                }
            )
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        payload.save(path, format="PNG")
        attempts.append(
            {
                "backend": backend,
                "ok": True,
                "reason": (
                    f"灰度 {low}–{high}，{unique_colors} 级，"
                    f"黑像素 {black_fraction:.1%}，{width}×{height}"
                ),
                "black_fraction": round(black_fraction, 4),
                "unique_colors": unique_colors,
            }
        )
        return {
            "backend": backend,
            "width": width,
            "height": height,
            "black_fraction": round(black_fraction, 4),
            "unique_colors": unique_colors,
            "attempts": attempts,
        }
    raise DriverError(
        "没有可用的截图（全黑或全同色的图像不能当成功截图）："
        + "；".join(f"{item['backend']}: {item['reason']}" for item in attempts)
    )


class BaseDriver:
    """驱动接口说明；真实驱动与测试假驱动都实现这些方法。"""

    platform_note = ""

    def launch(self, exe: str, args=()) -> None:  # pragma: no cover - 接口
        raise NotImplementedError

    def wait_window(self, pattern: str, timeout: float = 30.0):  # pragma: no cover
        raise NotImplementedError

    def focus(self, window) -> None:  # pragma: no cover
        raise NotImplementedError

    def hotkey(self, keys: str) -> None:  # pragma: no cover
        raise NotImplementedError

    def type_text(self, text: str) -> None:  # pragma: no cover
        raise NotImplementedError

    def click_button(self, window_pattern: str, label: str) -> None:  # pragma: no cover
        raise NotImplementedError

    def screenshot(self, path: Path, window=None) -> dict:  # pragma: no cover
        raise NotImplementedError

    def dismiss_dialog(self, button_label: str, window_pattern=None, timeout: float = 10.0):
        """等待标题匹配 window_pattern（None 表示任意窗口）且含指定按钮的对话框并点击它。

        返回 {"hwnd", "title", "button"}；超时未出现返回 None。
        """
        raise NotImplementedError

    def click_at(self, x: int, y: int) -> None:  # pragma: no cover
        """在屏幕坐标 (x, y) 处单击左键（用于工具栏按钮等没有文字按钮的界面）。"""
        raise NotImplementedError

    def window_title(self, window) -> str:  # pragma: no cover
        return ""

    def close_window(self, window, timeout: float = 3.0) -> bool:  # pragma: no cover
        """向窗口发 WM_CLOSE 并等待消失；返回窗口是否已关闭。"""
        return False

    def dialog_texts(self, window) -> list[str]:  # pragma: no cover
        """返回对话框里的文本控件内容（Static 等），供自检核对「Model is OK.」之类的结果。"""
        return []

    def wait_message_dialog(self, timeout: float = 8.0):  # pragma: no cover
        """等待 Vensim 的结果/询问对话框（Message from Vensim 等），返回 {hwnd,title,texts} 或 None。"""
        return None

    def wait(self, seconds: float) -> None:  # pragma: no cover
        time.sleep(max(0.0, seconds))


# ---------------------------------------------------------------------------
# Windows 实现（ctypes）
# ---------------------------------------------------------------------------

_VK = {
    "ctrl": 0x11,
    "control": 0x11,
    "shift": 0x10,
    "alt": 0x12,
    "win": 0x5B,
    "enter": 0x0D,
    "return": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "tab": 0x09,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "del": 0x2E,
    "insert": 0x2D,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pgup": 0x21,
    "pagedown": 0x22,
    "pgdn": 0x22,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "f1": 0x70,
    "f2": 0x71,
    "f3": 0x72,
    "f4": 0x73,
    "f5": 0x74,
    "f6": 0x75,
    "f7": 0x76,
    "f8": 0x77,
    "f9": 0x78,
    "f10": 0x79,
    "f11": 0x7A,
    "f12": 0x7B,
}


class WindowsDriver(BaseDriver):
    """用 ctypes 调用 user32/gdi32 驱动 Vensim 窗口并截图。

    只支持 Windows（os.name == "nt"）；其他平台构造时抛出 DriverUnavailable。
    """

    platform_note = "Windows 真机窗口驱动（ctypes user32/gdi32 + Pillow）"

    def __init__(self, settle_seconds: float = 0.6):
        if os_name() != "nt":
            raise DriverUnavailable(
                f"真实 Vensim 窗口驱动只支持 Windows（当前平台 {sys.platform}）；"
                "本机只能做 --check 静态校验或用 --edition 查看门控结果"
            )
        self.settle_seconds = settle_seconds
        self._process = None
        self._windows = {}  # hwnd -> title
        self._enable_dpi_awareness()
        self.user32, self.gdi32, self.kernel32 = _load_windlls()

    # -- 基础工具 ---------------------------------------------------------
    def _enable_dpi_awareness(self):
        import ctypes

        def try_enable(function):
            try:
                function()
                return True
            except Exception:  # noqa: BLE001 - 旧版 Windows 没有该 API
                return False

        # PER_MONITOR_AWARE_V2 = -4，保证高分屏上窗口矩形与截图都是物理像素；旧版 Windows 依次退回
        attempts = (
            lambda: ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)),
            lambda: ctypes.windll.shcore.SetProcessDpiAwareness(2),
            lambda: ctypes.windll.user32.SetProcessDPIAware(),
        )
        for attempt in attempts:
            if try_enable(attempt):
                return

    def launch(self, exe: str, args=()) -> None:
        exe_path = Path(exe)
        if not exe_path.is_file():
            raise DriverError(f"Vensim 可执行文件不存在: {exe}")
        command = [str(exe_path), *[str(item) for item in args]]
        self._process = subprocess.Popen(command)  # noqa: S603  # nosec B603 - 命令为列表，路径由调用者/检测提供
        self.wait(self.settle_seconds)

    def _titles(self) -> dict:
        import ctypes

        windows = {}

        def callback(hwnd, _lparam):
            if not self.user32.IsWindowVisible(hwnd):
                return True
            length = self.user32.GetWindowTextLengthW(hwnd)
            if length == 0:
                return True
            buffer = ctypes.create_unicode_buffer(length + 1)
            self.user32.GetWindowTextW(hwnd, buffer, length + 1)
            title = buffer.value.strip()
            if title:
                windows[hwnd] = title
            return True

        callback_type = _WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        self.user32.EnumWindows(callback_type(callback), 0)
        return windows

    def visible_windows(self) -> list[tuple[int, str]]:
        """当前所有可见顶层窗口 [(hwnd, 标题)]，包括标题为空的对话框。"""
        import ctypes

        windows = []

        def callback(hwnd, _lparam):
            if not self.user32.IsWindowVisible(hwnd):
                return True
            length = self.user32.GetWindowTextLengthW(hwnd)
            buffer = ctypes.create_unicode_buffer(length + 1)
            if length:
                self.user32.GetWindowTextW(hwnd, buffer, length + 1)
            windows.append((int(hwnd), buffer.value.strip()))
            return True

        callback_type = _WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        self.user32.EnumWindows(callback_type(callback), 0)
        return windows

    def _window_class(self, hwnd: int) -> str:
        import ctypes

        buffer = ctypes.create_unicode_buffer(256)
        self.user32.GetClassNameW(hwnd, buffer, 256)
        return buffer.value

    def _find_child_button(self, parent_hwnd: int, wanted: str):
        """在顶层窗口的子窗口里按按钮文字找 Button 类控件（去掉 & 助记符；精确相等优先）。

        只在 class 含 Button 的控件里找，避免点到 Static 文本（Wine 实测「Model is OK.」
        对话框里的 Static 会被子串匹配命中，BM_CLICK 发给它关不掉对话框）。
        """
        import ctypes

        wanted_clean = wanted.strip().lower().replace("&", "")
        exact, partial = [], []

        def callback(hwnd, _lparam):
            class_name = self._window_class(hwnd)
            if "button" not in class_name.lower():
                return True
            length = self.user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buffer = ctypes.create_unicode_buffer(length + 1)
            self.user32.GetWindowTextW(hwnd, buffer, length + 1)
            text_clean = buffer.value.strip().lower().replace("&", "")
            if text_clean == wanted_clean:
                exact.append((int(hwnd), class_name))
                return False
            # 包含匹配只用于较长标签（≥4 字符），避免 "No" 误命中 "Check Now"/"Open" 之类的按钮
            if (
                len(wanted_clean) >= 4
                and text_clean
                and (wanted_clean in text_clean or text_clean in wanted_clean)
            ):
                partial.append((int(hwnd), class_name))
            return True

        callback_type = _WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        self.user32.EnumChildWindows(parent_hwnd, callback_type(callback), 0)
        chosen = exact or partial
        return chosen[0] if chosen else None

    def child_texts(self, hwnd: int) -> list[str]:
        """返回窗口子控件的文本（Static / Button 等），按出现顺序去重。"""
        import ctypes

        texts = []

        def callback(child, _lparam):
            length = self.user32.GetWindowTextLengthW(child)
            if length > 0:
                buffer = ctypes.create_unicode_buffer(length + 1)
                self.user32.GetWindowTextW(child, buffer, length + 1)
                value = buffer.value.strip()
                if value and value not in texts:
                    texts.append(value)
            return True

        callback_type = _WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        self.user32.EnumChildWindows(hwnd, callback_type(callback), 0)
        return texts

    def dialog_texts(self, window) -> list[str]:
        hwnd = window if isinstance(window, int) else self.find_window(window)
        return self.child_texts(hwnd)

    def window_title(self, window) -> str:
        import ctypes

        hwnd = window if isinstance(window, int) else self.find_window(window)
        if not self.user32.IsWindow(hwnd):
            return ""
        length = self.user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(length + 1)
        self.user32.GetWindowTextW(hwnd, buffer, length + 1)
        return buffer.value

    def wait_message_dialog(
        self,
        timeout: float = 8.0,
        title_pattern: str = r"Message from Vensim|Units Checking|Question from Vensim",
    ):
        """等待 Vensim 的结果/询问对话框并读取其中文本（静态文本 + 按钮文字）。"""
        regex = re.compile(title_pattern, re.IGNORECASE)
        deadline = time.monotonic() + max(0.0, timeout)
        while True:
            for hwnd, title in self.visible_windows():
                if regex.search(title or ""):
                    return {"hwnd": hwnd, "title": title, "texts": self.child_texts(hwnd)}
            if time.monotonic() >= deadline:
                return None
            self.wait(0.25)

    def dismiss_dialog(self, button_label: str, window_pattern=None, timeout: float = 10.0):
        """扫描可见顶层窗口（按需过滤标题），找含 button_label 的按钮并 BM_CLICK。

        每次启动 Vensim 会弹「更新检查 Yes/No」与「About Close」，打开带 *.3vmfx 的模型还会弹自动备份询问；
        对话框标题随版本/语言变化，所以默认扫描所有可见窗口，只按按钮文字识别。
        """
        import re as _re

        regex = _re.compile(window_pattern, _re.IGNORECASE) if window_pattern else None
        deadline = time.monotonic() + max(0.0, timeout)
        while True:
            for hwnd, title in self.visible_windows():
                if regex is not None and not regex.search(title or ""):
                    continue
                button = self._find_child_button(hwnd, button_label)
                if button is not None:
                    self.user32.SendMessageW(button[0], 0x00F5, 0, 0)  # BM_CLICK
                    self.wait(self.settle_seconds)
                    return {"hwnd": hwnd, "title": title or "", "button": button_label}
            if time.monotonic() >= deadline:
                return None
            self.wait(0.4)

    def click_at(self, x: int, y: int) -> None:
        """把鼠标移到屏幕坐标 (x, y) 并单击左键（Vensim 工具栏图标如 Causes Strip 没有文字按钮）。"""
        self.user32.SetCursorPos(int(x), int(y))
        self.wait(0.15)
        self.user32.mouse_event(0x0002, 0, 0, 0, 0)  # LEFTDOWN
        self.user32.mouse_event(0x0004, 0, 0, 0, 0)  # LEFTUP
        self.wait(self.settle_seconds)

    @staticmethod
    def _is_startup_window(title: str) -> bool:
        """启动时的 Splash/About、更新提示、结果消息框等不是主窗口。"""
        value = (title or "").lower()
        return any(
            marker in value
            for marker in (
                "vensim splash",
                "about vensim",
                "check for updates",
                "message from vensim",
                "question from vensim",
                "units checking",
                "save graph",
                "name of model",
            )
        )

    def find_window(self, pattern: str, timeout: float = 30.0):
        regex = re.compile(pattern, re.IGNORECASE)
        deadline = time.monotonic() + max(0.0, timeout)
        last_titles = []
        wants_dialog = bool(re.search(r"splash|about|updates|message|question", pattern, re.I))
        while True:
            found = self._titles()
            last_titles = list(found.values())
            for hwnd, title in found.items():
                if not regex.search(title):
                    continue
                # 泛化的 "Vensim" 会先命中先后出现的 Splash/About，这里默认跳过它们
                if not wants_dialog and self._is_startup_window(title):
                    continue
                if title.strip().lower() == "vensim":
                    # 启动初期标题只有 "Vensim" 的临时窗口（未加载完），继续等真正的标题
                    continue
                self._windows[hwnd] = title
                return hwnd
            if time.monotonic() >= deadline:
                preview = " | ".join(last_titles[:15])
                raise WindowNotFound(
                    f"等待窗口匹配 /{pattern}/ 超时（{timeout:g} 秒）；"
                    f"当前可见窗口标题: {preview or '（无）'}"
                )
            self.wait(0.3)

    def wait_window(self, pattern: str, timeout: float = 30.0):
        hwnd = self.find_window(pattern, timeout)
        self.focus(hwnd)
        return hwnd

    def focus(self, window) -> None:
        hwnd = window if isinstance(window, int) else self.find_window(window)
        # 只在最小化时恢复；已最大化/正常窗口不能被 SW_RESTORE 缩回 800×600（Wine 实测）
        if self.user32.IsIconic(hwnd):
            self.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        else:
            self.user32.ShowWindow(hwnd, 5)  # SW_SHOW 不改尺寸
        self.user32.BringWindowToTop(hwnd)
        self.user32.SetForegroundWindow(hwnd)
        self.wait(self.settle_seconds)

    # -- 键盘与文字 -------------------------------------------------------
    def _send_inputs(self, events):
        import ctypes
        from ctypes import wintypes

        ulong_ptr = ctypes.c_size_t

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [
                ("wVk", wintypes.WORD),
                ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD),
                ("dwExtraInfo", ulong_ptr),
            ]

        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [
                ("dx", wintypes.LONG),
                ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD),
                ("dwExtraInfo", ulong_ptr),
            ]

        class _INPUT_UNION(ctypes.Union):
            _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]

        class INPUT(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]

        array = (INPUT * len(events))()
        for index, (scan_or_vk, flags) in enumerate(events):
            array[index].type = 1  # INPUT_KEYBOARD
            array[index].union.ki.wVk = scan_or_vk if not (flags & 0x0004) else 0
            array[index].union.ki.wScan = scan_or_vk if flags & 0x0004 else 0
            array[index].union.ki.dwFlags = flags
            array[index].union.ki.time = 0
            array[index].union.ki.dwExtraInfo = 0
        sent = self.user32.SendInput(len(events), array, ctypes.sizeof(INPUT))
        if sent != len(events):
            raise DriverError(f"SendInput 只发送了 {sent}/{len(events)} 个键盘事件")

    def hotkey(self, keys: str) -> None:
        parts = [item.strip().lower() for item in keys.replace(" ", "").split("+") if item.strip()]
        if not parts:
            raise ValueError("hotkey 不能为空")
        codes = []
        for part in parts:
            if part in _VK:
                codes.append(_VK[part])
            elif len(part) == 1 and part.isalnum():
                codes.append(ord(part.upper()))
            else:
                raise ValueError(f"无法识别的按键名: {part}")
        events = [(code, 0) for code in codes]
        events += [(code, 2) for code in reversed(codes)]
        self._send_inputs(events)
        self.wait(self.settle_seconds)

    def type_text(self, text: str) -> None:
        events = []
        for char in text:
            encoded = char.encode("utf-16-le")
            for index in range(0, len(encoded), 2):
                code = int.from_bytes(encoded[index : index + 2], "little")
                events.append((code, 0x0004))  # KEYEVENTF_UNICODE 按下
                events.append((code, 0x0004 | 0x0002))  # 抬起
        if events:
            self._send_inputs(events)
        self.wait(self.settle_seconds)

    def click_button(self, window_pattern: str, label: str) -> None:
        dialog = self.find_window(window_pattern, timeout=5.0)
        found = self._find_child_button(dialog, label)
        if found is None:
            raise DriverError(f"对话框 /{window_pattern}/ 里没有文字匹配 “{label}” 的按钮控件")
        self.user32.SendMessageW(found[0], 0x00F5, 0, 0)  # BM_CLICK
        self.wait(self.settle_seconds)

    def close_window(self, window, timeout: float = 3.0) -> bool:
        """发 WM_CLOSE 并等待窗口消失（Wine 下 Alt+F4 不可靠）。"""
        if isinstance(window, int):
            hwnd = window
        else:
            try:
                hwnd = self.find_window(window, timeout=1.0)
            except WindowNotFound:
                return True
        if not self.user32.IsWindow(hwnd):
            return True
        self.user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
        deadline = time.monotonic() + max(0.0, timeout)
        while time.monotonic() < deadline:
            if not self.user32.IsWindow(hwnd) or not self.user32.IsWindowVisible(hwnd):
                return True
            self.wait(0.2)
        return not (self.user32.IsWindow(hwnd) and self.user32.IsWindowVisible(hwnd))

    # -- 截图 -------------------------------------------------------------
    def _grab_window_image(self, hwnd: int, width: int, height: int, print_flag):
        """用 PrintWindow（PW_RENDERFULLCONTENT / 0）或 BitBlt 抓取窗口像素，返回 PIL 图像。"""
        import ctypes
        from ctypes import wintypes

        from PIL import Image

        hdc_window = self.user32.GetWindowDC(hwnd)
        hdc_memory = self.gdi32.CreateCompatibleDC(hdc_window)
        bitmap = self.gdi32.CreateCompatibleBitmap(hdc_window, width, height)
        old = self.gdi32.SelectObject(hdc_memory, bitmap)
        try:
            if print_flag is not None:
                printed = self.user32.PrintWindow(hwnd, hdc_memory, print_flag)
                if not printed:
                    raise DriverError(f"PrintWindow(flag={print_flag}) 返回 0")
            else:
                if not self.gdi32.BitBlt(
                    hdc_memory, 0, 0, width, height, hdc_window, 0, 0, 0x00CC0020
                ):
                    raise DriverError("BitBlt 失败")

            class BITMAPINFOHEADER(ctypes.Structure):
                _fields_ = [
                    ("biSize", wintypes.DWORD),
                    ("biWidth", wintypes.LONG),
                    ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD),
                    ("biBitCount", wintypes.WORD),
                    ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD),
                    ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG),
                    ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD),
                ]

            header = BITMAPINFOHEADER()
            header.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            header.biWidth = width
            header.biHeight = -height  # 负值表示自上而下
            header.biPlanes = 1
            header.biBitCount = 32
            header.biCompression = 0  # BI_RGB
            buffer = ctypes.create_string_buffer(width * height * 4)
            lines = self.gdi32.GetDIBits(
                hdc_memory, bitmap, 0, height, buffer, ctypes.byref(header), 0
            )
            if lines == 0:
                raise DriverError("GetDIBits 没有取到像素")
            return Image.frombuffer("RGBA", (width, height), buffer, "raw", "BGRA", 0, 1).convert(
                "RGB"
            )
        finally:
            self.gdi32.SelectObject(hdc_memory, old)
            self.gdi32.DeleteObject(bitmap)
            self.gdi32.DeleteDC(hdc_memory)
            self.user32.ReleaseDC(hwnd, hdc_window)

    def screenshot(self, path: Path, window=None) -> dict:
        """截图并返回元数据：优先 PrintWindow(PW_RENDERFULLCONTENT)，其次 PrintWindow(0)、BitBlt。

        每个候选都做像素判定（全黑/全同色即丢弃），全部不可用时抛 DriverError，不写出坏图。
        返回值带 backend（实际使用的后端）与 attempts（每个候选的判定结果）。
        """
        import ctypes
        from ctypes import wintypes

        if window is None:
            window = self.find_window("Vensim", timeout=5.0)
        hwnd = window if isinstance(window, int) else self.find_window(window)

        rect = wintypes.RECT()
        if not self.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            raise DriverError("GetWindowRect 失败，窗口可能已关闭")
        width, height = rect.right - rect.left, rect.bottom - rect.top
        if width <= 0 or height <= 0:
            raise DriverError(f"窗口尺寸异常: {width}×{height}")
        # 虚拟屏幕范围（多显示器合并）：窗口完全落在屏幕外说明句柄/坐标异常，不应当成成功截图
        screen_left = self.user32.GetSystemMetrics(76)
        screen_top = self.user32.GetSystemMetrics(77)
        screen_width = self.user32.GetSystemMetrics(78)
        screen_height = self.user32.GetSystemMetrics(79)
        within_screen = True
        if screen_width > 0 and screen_height > 0:
            tolerance_px = 4
            within_screen = (
                rect.left >= screen_left - tolerance_px
                and rect.top >= screen_top - tolerance_px
                and rect.right <= screen_left + screen_width + tolerance_px
                and rect.bottom <= screen_top + screen_height + tolerance_px
            )
        candidates = []
        for backend, flag in (
            ("printwindow_pw_renderfullcontent", 2),
            ("printwindow", 0),
            ("bitblt", None),
        ):
            try:
                image = self._grab_window_image(hwnd, width, height, flag)
                from PIL import Image  # noqa: F401 - 确认依赖

                candidates.append((backend, image))
            except Exception as exc:  # noqa: BLE001 - 记录失败原因后尝试下一个后端
                candidates.append((backend, exc))
        path = Path(path)
        info = save_usable_image(candidates, path)
        data = path.read_bytes()
        return {
            "path": str(path),
            "width": info["width"],
            "height": info["height"],
            "hwnd": int(hwnd),
            "title": self.window_title(int(hwnd)),
            "backend": info["backend"],
            "attempts": info["attempts"],
            "black_fraction": info.get("black_fraction"),
            "unique_colors": info.get("unique_colors"),
            "within_screen": within_screen,
            "screen": [screen_width, screen_height] if screen_width > 0 else None,
            "sha256": hashlib.sha256(data).hexdigest(),
        }

    def close(self) -> None:
        if self._process is not None and self._process.poll() is None:
            try:
                self._process.terminate()
            except OSError:
                pass


_WINDLLS = None


def os_name() -> str:
    import os

    return os.name


def _load_windlls():
    global _WINDLLS
    if _WINDLLS is None:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        # 64 位下句柄是 64 位指针，必须写清楚 argtypes/restype，否则 ctypes 按 c_int 截断
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsWindowVisible.restype = wintypes.BOOL
        user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        user32.GetWindowTextLengthW.restype = ctypes.c_int
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowTextW.restype = ctypes.c_int
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.ShowWindow.restype = wintypes.BOOL
        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        user32.SetForegroundWindow.restype = wintypes.BOOL
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.GetWindowRect.restype = wintypes.BOOL
        user32.GetWindowDC.argtypes = [wintypes.HWND]
        user32.GetWindowDC.restype = wintypes.HDC
        user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        user32.ReleaseDC.restype = ctypes.c_int
        user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.c_uint]
        user32.PrintWindow.restype = wintypes.BOOL
        user32.SendMessageW.argtypes = [
            wintypes.HWND,
            ctypes.c_uint,
            ctypes.c_size_t,
            ctypes.c_ssize_t,
        ]
        user32.SendMessageW.restype = ctypes.c_ssize_t
        user32.EnumChildWindows.argtypes = [
            wintypes.HWND,
            ctypes.c_void_p,
            ctypes.c_ssize_t,
        ]
        user32.EnumChildWindows.restype = wintypes.BOOL
        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetClassNameW.restype = ctypes.c_int
        user32.IsIconic.argtypes = [wintypes.HWND]
        user32.IsIconic.restype = wintypes.BOOL
        user32.BringWindowToTop.argtypes = [wintypes.HWND]
        user32.BringWindowToTop.restype = wintypes.BOOL
        user32.IsWindow.argtypes = [wintypes.HWND]
        user32.IsWindow.restype = wintypes.BOOL
        user32.PostMessageW.argtypes = [
            wintypes.HWND,
            ctypes.c_uint,
            ctypes.c_size_t,
            ctypes.c_ssize_t,
        ]
        user32.PostMessageW.restype = wintypes.BOOL
        user32.GetSystemMetrics.argtypes = [ctypes.c_int]
        user32.GetSystemMetrics.restype = ctypes.c_int
        user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
        user32.SetCursorPos.restype = wintypes.BOOL
        user32.mouse_event.argtypes = [
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.c_size_t,
        ]
        user32.mouse_event.restype = None
        gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
        gdi32.CreateCompatibleDC.restype = wintypes.HDC
        gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
        gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
        gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        gdi32.SelectObject.restype = wintypes.HGDIOBJ
        gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        gdi32.DeleteObject.restype = wintypes.BOOL
        gdi32.DeleteDC.argtypes = [wintypes.HDC]
        gdi32.DeleteDC.restype = wintypes.BOOL
        gdi32.BitBlt.argtypes = [
            wintypes.HDC,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.HDC,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.DWORD,
        ]
        gdi32.BitBlt.restype = wintypes.BOOL
        gdi32.GetDIBits.argtypes = [
            wintypes.HDC,
            wintypes.HBITMAP,
            ctypes.c_uint,
            ctypes.c_uint,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_uint,
        ]
        gdi32.GetDIBits.restype = ctypes.c_int
        _WINDLLS = (user32, gdi32, kernel32)
    return _WINDLLS
