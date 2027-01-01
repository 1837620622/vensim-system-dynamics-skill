"""Vensim 桌面窗口驱动（Windows 真机，标准库 ctypes + Pillow 截图）。

这个模块只负责最基本的窗口操作：启动进程、按标题找窗口、激活窗口、发送快捷键和
Unicode 文字、按按钮文字点击对话框按钮、截取窗口 PNG。完整步骤编排在 vensim_manual.py。

本仓库的测试环境没有 Vensim 和 Windows 桌面，真实驱动没有在真机上执行过；
测试用假驱动（FakeDriver）验证编排、门控、截图文件与手册组装。首次在真机使用时
请先运行 `vensim-selftest`，它会逐步报告哪一步成功、哪一步失败。
"""

from __future__ import annotations

import hashlib
import re
import subprocess  # nosec B404 - 启动本机 Vensim 进程
import sys
import time
from pathlib import Path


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

        callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        self.user32.EnumWindows(callback_type(callback), 0)
        return windows

    def find_window(self, pattern: str, timeout: float = 30.0):
        regex = re.compile(pattern, re.IGNORECASE)
        deadline = time.monotonic() + max(0.0, timeout)
        last_titles = []
        while True:
            found = self._titles()
            last_titles = list(found.values())
            for hwnd, title in found.items():
                if regex.search(title):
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
        self.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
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
        import ctypes

        dialog = self.find_window(window_pattern, timeout=5.0)
        wanted = label.lower()
        clicked = []

        def callback(hwnd, _lparam):
            length = self.user32.GetWindowTextLengthW(hwnd)
            buffer = ctypes.create_unicode_buffer(length + 1)
            if length:
                self.user32.GetWindowTextW(hwnd, buffer, length + 1)
            text = buffer.value.strip().lower()
            if text and (wanted in text or text in wanted):
                clicked.append(hwnd)
            return True

        callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        self.user32.EnumChildWindows(dialog, callback_type(callback), 0)
        if not clicked:
            raise DriverError(f"对话框 /{window_pattern}/ 里没有文字包含 “{label}” 的按钮")
        self.user32.SendMessageW(clicked[0], 0x00F5, 0, 0)  # BM_CLICK
        self.wait(self.settle_seconds)

    # -- 截图 -------------------------------------------------------------
    def screenshot(self, path: Path, window=None) -> dict:
        import ctypes
        from ctypes import wintypes

        try:
            from PIL import Image
        except ImportError as exc:  # pragma: no cover - 取决于可选依赖
            raise DriverUnavailable("窗口截图需要 Pillow（requirements/constraints.txt）") from exc
        if window is None:
            window = self.find_window("Vensim", timeout=5.0)
        hwnd = window if isinstance(window, int) else self.find_window(window)

        rect = wintypes.RECT()
        if not self.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            raise DriverError("GetWindowRect 失败，窗口可能已关闭")
        width, height = rect.right - rect.left, rect.bottom - rect.top
        if width <= 0 or height <= 0:
            raise DriverError(f"窗口尺寸异常: {width}×{height}")

        hdc_window = self.user32.GetWindowDC(hwnd)
        hdc_memory = self.gdi32.CreateCompatibleDC(hdc_window)
        bitmap = self.gdi32.CreateCompatibleBitmap(hdc_window, width, height)
        old = self.gdi32.SelectObject(hdc_memory, bitmap)
        printed = self.user32.PrintWindow(hwnd, hdc_memory, 2)  # PW_RENDERFULLCONTENT
        if not printed:
            self.gdi32.BitBlt(hdc_memory, 0, 0, width, height, hdc_window, 0, 0, 0x00CC0020)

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
        lines = self.gdi32.GetDIBits(hdc_memory, bitmap, 0, height, buffer, ctypes.byref(header), 0)
        self.gdi32.SelectObject(hdc_memory, old)
        self.gdi32.DeleteObject(bitmap)
        self.gdi32.DeleteDC(hdc_memory)
        self.user32.ReleaseDC(hwnd, hdc_window)
        if lines == 0:
            raise DriverError("GetDIBits 没有取到像素")

        image = Image.frombuffer("RGBA", (width, height), buffer, "raw", "BGRA", 0, 1).convert(
            "RGB"
        )
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path, format="PNG")
        data = path.read_bytes()
        return {
            "path": str(path),
            "width": width,
            "height": height,
            "hwnd": int(hwnd),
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
