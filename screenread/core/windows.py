"""
Windows 窗口枚举模块。
提供进程名、PID、句柄、窗口类名等详细窗口信息。
"""

import ctypes
from ctypes import wintypes
from dataclasses import dataclass, field
from typing import Optional


# Windows API
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
psapi = ctypes.windll.psapi


@dataclass
class WindowInfo:
    """窗口详细信息。"""
    hwnd: int
    title: str
    class_name: str
    process_name: str
    pid: int
    left: int
    top: int
    right: int
    bottom: int
    width: int
    height: int
    is_visible: bool
    is_minimized: bool
    is_foreground: bool

    def to_dict(self) -> dict:
        return {
            "hwnd": self.hwnd,
            "title": self.title,
            "class_name": self.class_name,
            "process_name": self.process_name,
            "pid": self.pid,
            "rect": {"left": self.left, "top": self.top, "right": self.right, "bottom": self.bottom},
            "width": self.width,
            "height": self.height,
            "is_visible": self.is_visible,
            "is_minimized": self.is_minimized,
            "is_foreground": self.is_foreground,
        }


def _get_process_name(pid: int) -> str:
    """通过 PID 获取进程名。"""
    try:
        process_handle = kernel32.OpenProcess(0x0400 | 0x0010, False, pid)
        if process_handle:
            buf = ctypes.create_unicode_buffer(260)
            psapi.GetModuleBaseNameW(process_handle, None, buf, 260)
            kernel32.CloseHandle(process_handle)
            return buf.value
    except Exception:
        pass
    return ""


def _get_pid(hwnd: int) -> int:
    """获取窗口所属进程 PID。"""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def _get_class_name(hwnd: int) -> str:
    """获取窗口类名。"""
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _is_minimized(hwnd: int) -> bool:
    """检查窗口是否最小化。"""
    return bool(user32.IsIconic(hwnd))


def _get_foreground_hwnd() -> int:
    """获取前台窗口句柄。"""
    return user32.GetForegroundWindow()


def list_windows(
    title_filter: Optional[str] = None,
    process_filter: Optional[str] = None,
    hwnd_filter: Optional[int] = None,
    pid_filter: Optional[int] = None,
    visible_only: bool = True,
) -> list[WindowInfo]:
    """
    枚举所有顶层窗口。
    """
    windows: list[WindowInfo] = []
    foreground = _get_foreground_hwnd()

    def enum_callback(hwnd, _lparam):
        if hwnd_filter is not None and hwnd != hwnd_filter:
            return True

        if visible_only and not user32.IsWindowVisible(hwnd):
            return True

        # 获取标题
        length = user32.GetWindowTextLengthW(hwnd)
        if length == 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value

        if not title.strip():
            return True

        # 标题过滤
        if title_filter and title_filter.lower() not in title.lower():
            return True

        # 获取进程信息
        pid = _get_pid(hwnd)
        process_name = _get_process_name(pid)

        # 进程过滤
        if process_filter:
            filter_lower = process_filter.lower()
            if filter_lower not in process_name.lower():
                # 也检查是否以 .exe 结尾匹配
                if not process_name.lower().endswith(filter_lower) and \
                   not filter_lower.endswith(process_name.lower()):
                    return True

        # PID 过滤
        if pid_filter is not None and pid != pid_filter:
            return True

        # 获取位置
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))

        class_name = _get_class_name(hwnd)
        minimized = _is_minimized(hwnd)

        windows.append(WindowInfo(
            hwnd=hwnd,
            title=title,
            class_name=class_name,
            process_name=process_name,
            pid=pid,
            left=rect.left,
            top=rect.top,
            right=rect.right,
            bottom=rect.bottom,
            width=rect.right - rect.left,
            height=rect.bottom - rect.top,
            is_visible=True,
            is_minimized=minimized,
            is_foreground=(hwnd == foreground),
        ))
        return True

    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_int, ctypes.c_int)
    user32.EnumWindows(WNDENUMPROC(enum_callback), 0)
    return windows


def activate_window(hwnd: int) -> bool:
    """
    激活（置前并恢复）指定窗口。
    """
    try:
        # 如果最小化，先恢复
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        else:
            user32.ShowWindow(hwnd, 5)  # SW_SHOW

        # 置前
        user32.SetForegroundWindow(hwnd)
        # 等待窗口切换
        import time
        time.sleep(0.3)
        return True
    except Exception:
        return False


def get_window_by_hwnd(hwnd: int) -> Optional[WindowInfo]:
    """通过句柄获取单个窗口信息。"""
    wins = list_windows(hwnd_filter=hwnd)
    return wins[0] if wins else None
