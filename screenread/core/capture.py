"""
屏幕截图模块。
支持全屏、指定显示器、指定窗口（按标题/句柄/进程/PID）、指定坐标区域截图。
"""

import os
import base64
import tempfile
from datetime import datetime
from typing import Optional

import mss
import mss.tools
from PIL import Image

from ..schemas.models import CaptureRequest, CaptureResult, BBox
from .windows import (
    list_windows, activate_window, get_window_by_hwnd,
    WindowInfo,
)


# 截图保存目录
SCREENSHOT_DIR = os.path.join(tempfile.gettempdir(), "screenread_screenshots")


def _ensure_dir() -> None:
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)


def _get_monitor_info(monitor_id: Optional[int] = None) -> dict:
    """获取显示器信息。"""
    with mss.mss() as sct:
        monitors = sct.monitors
        if monitor_id is not None and 0 <= monitor_id < len(monitors):
            return monitors[monitor_id]
        return monitors[1]


def _resolve_window(request: CaptureRequest) -> tuple[Optional[WindowInfo], Optional[list[dict]], Optional[str]]:
    """
    解析窗口定位参数，返回 (目标窗口, 候选列表, 错误消息)。
    """
    candidates: list[WindowInfo] = []

    # 按句柄
    if request.window_hwnd is not None:
        win = get_window_by_hwnd(request.window_hwnd)
        if win is None:
            return None, None, f"未找到窗口句柄: {request.window_hwnd}"
        return win, None, None

    # 按 PID
    if request.window_pid is not None:
        candidates = list_windows(pid_filter=request.window_pid)
        if not candidates:
            return None, None, f"未找到 PID={request.window_pid} 的窗口"
        if len(candidates) == 1:
            return candidates[0], None, None
        # 多候选：优先返回前台窗口
        for c in candidates:
            if c.is_foreground:
                return c, [w.to_dict() for w in candidates], None
        return candidates[0], [w.to_dict() for w in candidates], None

    # 按进程名
    if request.window_process:
        candidates = list_windows(process_filter=request.window_process)
        if not candidates:
            return None, None, f"未找到进程 '{request.window_process}' 的窗口"
        if len(candidates) == 1:
            return candidates[0], None, None
        for c in candidates:
            if c.is_foreground:
                return c, [w.to_dict() for w in candidates], None
        return candidates[0], [w.to_dict() for w in candidates], None

    # 按标题
    if request.window_title:
        candidates = list_windows(title_filter=request.window_title)
        if not candidates:
            return None, None, f"未找到标题包含 '{request.window_title}' 的窗口"
        if len(candidates) == 1:
            return candidates[0], None, None
        for c in candidates:
            if c.is_foreground:
                return c, [w.to_dict() for w in candidates], None
        # 多候选情况：返回候选列表给调用者判断
        return None, [w.to_dict() for w in candidates], (
            f"标题 '{request.window_title}' 匹配到 {len(candidates)} 个窗口，"
            f"请用 --process 或 --hwnd 进一步筛选。候选列表见 candidates 字段。"
        )

    return None, None, None  # 无窗口定位


def _get_foreground_title() -> str:
    """获取当前前台窗口标题。"""
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buf = ctypes.create_unicode_buffer(length + 1)
            ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
            return buf.value
    except Exception:
        pass
    return ""


def capture(request: CaptureRequest) -> CaptureResult:
    """
    执行截图。
    """
    _ensure_dir()

    try:
        region: Optional[BBox] = None
        candidates = None
        warning_occlusion = False
        window_info: Optional[WindowInfo] = None

        # 1. 解析窗口定位
        if any([request.window_title, request.window_hwnd,
                request.window_pid, request.window_process]):
            window_info, candidates, err = _resolve_window(request)

            if err and candidates is None:
                return CaptureResult(
                    success=False,
                    screen_width=0, screen_height=0,
                    scale=1.0,
                    error=err,
                )

            if candidates is not None:
                # 多候选情况 - 返回候选列表让调用者选择
                return CaptureResult(
                    success=False,
                    screen_width=0, screen_height=0,
                    scale=1.0,
                    candidates=candidates,
                    error=err or f"匹配到 {len(candidates)} 个候选窗口",
                )

            if window_info is not None:
                # 激活窗口（如果需要）
                if request.activate:
                    if not activate_window(window_info.hwnd):
                        return CaptureResult(
                            success=False,
                            screen_width=0, screen_height=0,
                            scale=1.0,
                            error=f"无法激活窗口: {window_info.title}",
                        )

                # 获取窗口区域
                region = BBox(
                    left=window_info.left,
                    top=window_info.top,
                    right=window_info.right,
                    bottom=window_info.bottom,
                )

                # 检查遮挡：如果窗口不在前台且未激活，标记警告
                if not window_info.is_foreground and not request.activate:
                    warning_occlusion = True

        elif request.region:
            region = request.region

        # 2. 执行截图
        with mss.mss() as sct:
            if region is not None:
                # 确保区域坐标为正（窗口可能在屏幕外）
                monitor = {
                    "left": max(0, region.left),
                    "top": max(0, region.top),
                    "width": region.width,
                    "height": region.height,
                }
            else:
                monitor = _get_monitor_info(request.monitor_id)

            sct_img = sct.grab(monitor)
            pil_img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")

            # 生成文件名
            ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            filename = f"screen_{ts}.png"
            filepath = os.path.join(SCREENSHOT_DIR, filename)
            pil_img.save(filepath, "PNG")

            capture_region = BBox(
                left=monitor["left"],
                top=monitor["top"],
                right=monitor["left"] + monitor["width"],
                bottom=monitor["top"] + monitor["height"],
            )

            result = CaptureResult(
                success=True,
                image_path=filepath,
                screen_width=monitor["width"],
                screen_height=monitor["height"],
                scale=1.0,
                region=capture_region,
                candidates=candidates,
                warning_occlusion=warning_occlusion,
                foreground_window=_get_foreground_title(),
            )

            if request.output_format == "base64":
                with open(filepath, "rb") as f:
                    result.image_base64 = base64.b64encode(f.read()).decode("utf-8")

            # 纯文本模式：移除图片字段，纯文本 agent 无需处理
            from .config import is_text_only
            if is_text_only():
                result.image_path = None
                result.image_base64 = None

            return result

    except Exception as e:
        return CaptureResult(
            success=False,
            screen_width=0, screen_height=0,
            scale=1.0,
            error=str(e),
        )

