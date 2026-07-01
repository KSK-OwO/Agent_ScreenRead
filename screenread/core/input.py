"""
键盘鼠标输入模拟模块。
键盘使用 Windows SendInput API（兼容 OpenGL/Vulkan 自渲染窗口）。
"""

import time
import ctypes
from ctypes import wintypes
from typing import Optional

import pyautogui

from ..schemas.models import (
    MouseMoveRequest, MouseClickRequest, MouseDragRequest,
    MouseScrollRequest, KeyboardTypeRequest, KeyboardHotkeyRequest,
    ActionResult, Point,
)

# ============================================================
# Windows SendInput 键盘模拟（兼容 Blender/OpenGL 应用）
# ============================================================

# Win32 常量
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008

# 键名 → 虚拟键码
_KEY_NAME_TO_VK = {
    'backspace': 0x08, 'tab': 0x09, 'enter': 0x0D, 'return': 0x0D,
    'shift': 0x10, 'ctrl': 0x11, 'control': 0x11, 'alt': 0x12,
    'pause': 0x13, 'capslock': 0x14, 'esc': 0x1B, 'escape': 0x1B,
    'space': 0x20, 'pageup': 0x21, 'pagedown': 0x22, 'end': 0x23,
    'home': 0x24, 'left': 0x25, 'up': 0x26, 'right': 0x27, 'down': 0x28,
    'printscreen': 0x2C, 'insert': 0x2D, 'delete': 0x2E,
    '0': 0x30, '1': 0x31, '2': 0x32, '3': 0x33, '4': 0x34,
    '5': 0x35, '6': 0x36, '7': 0x37, '8': 0x38, '9': 0x39,
    'a': 0x41, 'b': 0x42, 'c': 0x43, 'd': 0x44, 'e': 0x45,
    'f': 0x46, 'g': 0x47, 'h': 0x48, 'i': 0x49, 'j': 0x4A,
    'k': 0x4B, 'l': 0x4C, 'm': 0x4D, 'n': 0x4E, 'o': 0x4F,
    'p': 0x50, 'q': 0x51, 'r': 0x52, 's': 0x53, 't': 0x54,
    'u': 0x55, 'v': 0x56, 'w': 0x57, 'x': 0x58, 'y': 0x59, 'z': 0x5A,
    'win': 0x5B, 'command': 0x5B, 'apps': 0x5D,
    'f1': 0x70, 'f2': 0x71, 'f3': 0x72, 'f4': 0x73,
    'f5': 0x74, 'f6': 0x75, 'f7': 0x76, 'f8': 0x77,
    'f9': 0x78, 'f10': 0x79, 'f11': 0x7A, 'f12': 0x7B,
    'numlock': 0x90, 'scrolllock': 0x91,
    ';': 0xBA, '=': 0xBB, ',': 0xBC, '-': 0xBD, '.': 0xBE,
    '/': 0xBF, '`': 0xC0, '[': 0xDB, '\\': 0xDC, ']': 0xDD, "'": 0xDE,
}

# 扩展键（需要 KEYEVENTF_EXTENDEDKEY 标志）
# 注意：Ctrl/Alt/Shift 修饰键不使用此标志，它们的扩展属性通过扫描码高位表达
_EXTENDED_KEYS = {
    'left', 'right', 'up', 'down', 'home', 'end', 'pageup', 'pagedown',
    'insert', 'delete', 'printscreen',
    'win', 'command', 'apps', 'numlock',
}

class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]

class _INPUT_UNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("mi", ctypes.c_char * 28)]

class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]

_send_input = ctypes.windll.user32.SendInput
_send_input.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
_send_input.restype = wintypes.UINT

_map_vk_to_scan = ctypes.windll.user32.MapVirtualKeyW
_map_vk_to_scan.argtypes = [wintypes.UINT, wintypes.UINT]
_map_vk_to_scan.restype = wintypes.UINT


def _resolve_vk(key: str) -> int:
    """键名 → 虚拟键码。"""
    k = key.lower().strip()
    if k in _KEY_NAME_TO_VK:
        return _KEY_NAME_TO_VK[k]
    # 单字符键
    if len(k) == 1:
        vk = ord(k.upper())
        if 0x30 <= vk <= 0x5A:
            return vk
    raise ValueError(f"未知键名: {key}")


def _send_key(vk: int, key_up: bool = False, extended: bool = False):
    """通过 SendInput 发送单个按键事件（带扫描码，兼容 GHOST/GLFW）。"""
    flags = KEYEVENTF_SCANCODE  # 优先使用扫描码路径
    if extended:
        flags |= KEYEVENTF_EXTENDEDKEY
    if key_up:
        flags |= KEYEVENTF_KEYUP

    # 通过 MapVirtualKey 获取硬件扫描码
    wScan = _map_vk_to_scan(vk, 0)  # MAPVK_VK_TO_VSC = 0
    if extended:
        wScan |= 0x100

    inp = _INPUT()
    inp.type = INPUT_KEYBOARD
    inp.union.ki.wVk = vk
    inp.union.ki.wScan = wScan
    inp.union.ki.dwFlags = flags
    inp.union.ki.time = 0
    inp.union.ki.dwExtraInfo = None
    _send_input(1, ctypes.byref(inp), ctypes.sizeof(inp))


def _send_key_string(text: str, interval: float = 0.02):
    """逐字符发送文本。非US键盘布局回退 pyautogui 避免符号错乱。"""
    try:
        kl = ctypes.windll.user32.GetKeyboardLayout(0)
        if (kl & 0xFFFF) != 0x0409:  # 非 US English 布局
            pyautogui.typewrite(text, interval=interval)
            return
    except Exception:
        pass
    for ch in text:
        vk = _resolve_vk(ch)
        shift_needed = ch.isupper() or ch in '!@#$%^&*()_+{}|:"<>?~'
        if shift_needed:
            _send_key(0x10)
            time.sleep(interval)
        _send_key(vk)
        time.sleep(interval)
        _send_key(vk, key_up=True)
        if shift_needed:
            _send_key(0x10, key_up=True)
        time.sleep(interval)


# ============================================================
# 安全管理器注入
# ============================================================
_safety_manager: Optional[object] = None
_auto_screenshot_after_action: bool = False


def set_safety_manager(manager: object) -> None:
    """注入安全管理器。"""
    global _safety_manager
    _safety_manager = manager


def set_auto_screenshot(enabled: bool) -> None:
    """设置是否在每次操作后自动截图。"""
    global _auto_screenshot_after_action
    _auto_screenshot_after_action = enabled


def _check_safety() -> Optional[ActionResult]:
    """在执行操作前检查安全状态。"""
    if _safety_manager is None:
        return None

    status = _safety_manager.get_status()
    if status.status in ("paused_by_user", "emergency_stopped"):
        return ActionResult(
            success=False,
            message=f"操作被阻止: 当前状态={status.status}",
            error=status.last_interrupt_reason,
        )
    if not status.control_token_valid:
        return ActionResult(
            success=False,
            error="控制令牌已失效",
        )

    _safety_manager.record_action()
    return None


def _enrich_result(result: ActionResult, target_x: int = None, target_y: int = None) -> ActionResult:
    """丰富操作结果：目标点击坐标、前台窗口、可选截图。"""
    # 优先使用传入的目标坐标（实际点击位置），fallback 到当前鼠标位置
    if target_x is not None and target_y is not None:
        result.actual_position = Point(x=target_x, y=target_y)
    else:
        try:
            pos = pyautogui.position()
            result.actual_position = Point(x=pos.x, y=pos.y)
        except Exception:
            pass

    try:
        from .capture import _get_foreground_title
        result.foreground_window = _get_foreground_title()
    except Exception:
        pass

    # 可选操作后截图
    if _auto_screenshot_after_action:
        try:
            from .capture import capture, CaptureRequest
            cap = capture(CaptureRequest())
            if cap.success and cap.image_path:
                result.after_screenshot = cap.image_path
        except Exception:
            pass

    # 通知安全管理器动作完成
    if _safety_manager:
        try:
            _safety_manager.action_completed()
        except Exception:
            pass

    # 纯文本模式
    from .config import is_text_only
    if is_text_only():
        result.after_screenshot = None

    return result


# ============================================================
# 鼠标操作
# ============================================================

def mouse_move(request: MouseMoveRequest) -> ActionResult:
    """移动鼠标。"""
    safety_check = _check_safety()
    if safety_check:
        return safety_check

    try:
        pyautogui.moveTo(request.x, request.y, duration=request.duration)
        result = ActionResult(success=True, message=f"鼠标已移动到 ({request.x}, {request.y})")
        return _enrich_result(result, target_x=request.x, target_y=request.y)
    except Exception as e:
        return _enrich_result(ActionResult(success=False, error=str(e)))


def mouse_click(request: MouseClickRequest) -> ActionResult:
    """鼠标点击。支持 --element-index (UIA) 和 --verify (点击后确认)。"""
    safety_check = _check_safety()
    if safety_check:
        return safety_check

    try:
        # ---- element_index 优先（UIA 直接定位，不需要截图） ----
        tx, ty = request.x, request.y
        if request.element_index is not None and request.hwnd:
            from .uia import get_center
            pt = get_center(request.hwnd, request.element_index)
            if pt:
                tx, ty = pt
            else:
                return _enrich_result(ActionResult(
                    success=False, error=f"UIA 元素 index={request.element_index} 无坐标"
                ))

        if tx is not None and ty is not None:
            pyautogui.click(x=tx, y=ty, button=request.button,
                            clicks=request.clicks, interval=request.interval)
        else:
            pyautogui.click(button=request.button, clicks=request.clicks,
                            interval=request.interval)

        result = ActionResult(
            success=True,
            message=f"鼠标{request.button}键点击{' x' + str(request.clicks) if request.clicks > 1 else ''}",
        )

        # ---- --verify: 点击后截取附近区域 OCR 验证 ----
        if request.verify and tx is not None and ty is not None:
            try:
                from .capture import capture, CaptureRequest
                from .ocr import ocr, OcrRequest
                sz = 60
                verify_region = type('BBox', (), {
                    'left': max(0, tx - sz), 'top': max(0, ty - sz),
                    'right': tx + sz, 'bottom': ty + sz,
                })()
                cap = capture(CaptureRequest(region=verify_region))
                if cap.success and cap.image_path:
                    from PIL import Image
                    ocr_r = ocr(OcrRequest(image_path=cap.image_path))
                    if ocr_r.success and ocr_r.text.strip():
                        result.message += f" | 验证OCR: {ocr_r.text.strip()[:60]}"
            except Exception:
                pass

        return _enrich_result(result, target_x=tx, target_y=ty)
    except Exception as e:
        return _enrich_result(ActionResult(success=False, error=str(e)))


def mouse_drag(request: MouseDragRequest) -> ActionResult:
    """鼠标拖拽。"""
    safety_check = _check_safety()
    if safety_check:
        return safety_check

    try:
        pyautogui.moveTo(request.from_x, request.from_y)
        pyautogui.drag(
            request.to_x - request.from_x,
            request.to_y - request.from_y,
            duration=request.duration,
            button=request.button,
        )
        result = ActionResult(success=True, message="拖拽完成")
        return _enrich_result(result)
    except Exception as e:
        return _enrich_result(ActionResult(success=False, error=str(e)))


def mouse_scroll(request: MouseScrollRequest) -> ActionResult:
    """鼠标滚轮。"""
    safety_check = _check_safety()
    if safety_check:
        return safety_check

    try:
        pyautogui.scroll(request.clicks)
        direction = "向上" if request.clicks > 0 else "向下"
        result = ActionResult(success=True, message=f"滚轮{direction} {abs(request.clicks)} 刻度")
        return _enrich_result(result)
    except Exception as e:
        return _enrich_result(ActionResult(success=False, error=str(e)))


# ============================================================
# 键盘操作
# ============================================================

def keyboard_type(request: KeyboardTypeRequest) -> ActionResult:
    """键盘输入文本（SendInput 逐字符发送）。"""
    safety_check = _check_safety()
    if safety_check:
        return safety_check

    try:
        _send_key_string(request.text, interval=max(0.02, request.interval))
        result = ActionResult(success=True, message=f"已输入文本: {request.text[:50]}{'...' if len(request.text) > 50 else ''} (SendInput)")
        return _enrich_result(result)
    except Exception as e:
        return _enrich_result(ActionResult(success=False, error=str(e)))


def keyboard_hotkey(request: KeyboardHotkeyRequest) -> ActionResult:
    """按下快捷键。使用 Windows SendInput（兼容 Blender/OpenGL）。"""
    safety_check = _check_safety()
    if safety_check:
        return safety_check

    try:
        # ---- 焦点前置：激活窗口 + 点击目标区域 ----
        if request.focus_hwnd:
            try:
                ctypes.windll.user32.SetForegroundWindow(request.focus_hwnd)
                time.sleep(0.1)
            except Exception:
                pass
        if request.focus_x is not None and request.focus_y is not None:
            pyautogui.click(x=request.focus_x, y=request.focus_y)
            time.sleep(0.15)

        # ---- 用 SendInput 逐键发送 ----
        delay = max(0.02, request.key_delay)
        modifiers = {'ctrl', 'alt', 'shift', 'win', 'command', 'control'}

        mod_keys = [k for k in request.keys if k.lower() in modifiers]
        action_keys = [k for k in request.keys if k.lower() not in modifiers]

        # 按下修饰键
        for k in mod_keys:
            vk = _resolve_vk(k)
            _send_key(vk)
            time.sleep(delay)

        # 按下+释放动作键（带扩展键标志）
        for k in action_keys:
            vk = _resolve_vk(k)
            extended = k.lower() in _EXTENDED_KEYS
            _send_key(vk, extended=extended)
            time.sleep(delay)
            _send_key(vk, key_up=True, extended=extended)
            time.sleep(delay)

        # 释放修饰键
        for k in reversed(mod_keys):
            vk = _resolve_vk(k)
            _send_key(vk, key_up=True)
            time.sleep(delay)

        result = ActionResult(success=True, message=f"已按下快捷键: {'+'.join(request.keys)} (SendInput)")
        return _enrich_result(result)
    except Exception as e:
        return _enrich_result(ActionResult(success=False, error=str(e)))
