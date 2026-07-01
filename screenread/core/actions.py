"""
高级语义动作模块。
click-text, wait-for-text, read-visible-text, batch 等。
减少 agent 的 "截图-猜坐标-点击-确认" 循环。
"""

import time
from typing import Optional

from ..schemas.models import (
    ClickTextRequest, ActionResult,
    WaitForTextRequest, WaitForTextResult,
    ReadPageTextRequest, OcrResult,
    BatchActionRequest, BatchActionResult,
    BBox,
)
from .finder import find_text, FindTextRequest
from .ocr import ocr, OcrRequest
from .input import (
    mouse_click, mouse_move, mouse_scroll,
    keyboard_type, keyboard_hotkey,
    set_safety_manager,
    MouseClickRequest, MouseMoveRequest,
    KeyboardHotkeyRequest,
)


# ============================================================
# click-text: 找到文字并点击
# ============================================================

def click_text(request: ClickTextRequest) -> ActionResult:
    """
    在屏幕上查找文字并点击中心点。
    v0.3: UIA 优先（更快更准），OCR 回退。
    """
    cx = cy = None
    source = ""

    # 1. 优先 UIA 查找（如果提供了 hwnd）
    if request.uia_first and request.hwnd:
        from .uia import is_available, list_elements
        if is_available():
            elements = list_elements(request.hwnd, name_filter=request.text)
            valid = [e for e in elements if not e.get("error") and e.get("center")]
            if valid:
                el = valid[0]
                cx, cy = el["center"]["x"], el["center"]["y"]
                source = f"UIA({el['type']}, index={el['index']})"

    # 2. OCR 回退
    if cx is None:
        find_req = FindTextRequest(
            text=request.text, region=request.region,
            exact_match=request.exact_match, case_sensitive=request.case_sensitive,
        )
        find_result = find_text(find_req)
        if not find_result.success:
            return ActionResult(success=False, error=f"查找失败: {find_result.error}")
        if not find_result.found:
            return ActionResult(success=False, message=f"未找到文字 '{request.text}'")
        match = find_result.matches[0]
        bbox = match.bbox
        cx = (bbox[0] + bbox[2]) // 2
        cy = (bbox[1] + bbox[3]) // 2
        source = f"OCR(conf={match.confidence:.2f})"

    # 3. 点击
    click_req = MouseClickRequest(x=cx, y=cy, button=request.button, clicks=request.clicks)
    result = mouse_click(click_req)

    if result.success:
        result.message = f"已点击 '{request.text}' ({cx},{cy}) via {source}"
    return result


def click_element_by_index(hwnd: int, index: int, button: str = "left") -> ActionResult:
    """通过 UIA 元素索引点击（无需截图/OCR）。"""
    from .uia import get_center
    pt = get_center(hwnd, index)
    if pt is None:
        return ActionResult(success=False, error=f"UIA 元素 index={index} 无坐标")
    return mouse_click(MouseClickRequest(x=pt[0], y=pt[1], button=button))


# ============================================================
# wait-for-text: 等待文字出现
# ============================================================

def wait_for_text(request: WaitForTextRequest) -> WaitForTextResult:
    """
    轮询等待屏幕上出现指定文字。
    """
    start = time.time()

    while True:
        elapsed = time.time() - start
        if elapsed >= request.timeout:
            return WaitForTextResult(
                success=True,
                found=False,
                elapsed=round(elapsed, 2),
                error=f"等待超时 ({request.timeout}s): 未找到 '{request.text}'",
            )

        find_req = FindTextRequest(
            text=request.text,
            region=request.region,
            exact_match=request.exact_match,
        )
        find_result = find_text(find_req)

        if find_result.success and find_result.found:
            return WaitForTextResult(
                success=True,
                found=True,
                elapsed=round(elapsed, 2),
                match=find_result.matches[0],
            )

        time.sleep(request.interval)


# ============================================================
# read-visible-text: 读取当前可见文本
# ============================================================

def read_visible_text(request: ReadPageTextRequest) -> OcrResult:
    """
    读取当前屏幕/窗口的可见文本。
    这是 agent 获取页面内容的首选方式。
    """
    ocr_req = OcrRequest(
        region=request.region,
        language=request.language,
    )
    return ocr(ocr_req)


# ============================================================
# batch: 批处理动作序列
# ============================================================

# 支持的动作类型映射
_ACTION_MAP = {
    "click": lambda p: mouse_click(MouseClickRequest(**p)),
    "click-element": lambda p: click_element_by_index(**p),
    "move": lambda p: mouse_move(MouseMoveRequest(**p)),
    "hotkey": lambda p: keyboard_hotkey(KeyboardHotkeyRequest(**p)),
    "scroll": lambda p: mouse_scroll(__import__('screenread.schemas.models', fromlist=['MouseScrollRequest']).MouseScrollRequest(**p)),
    "click-text": lambda p: click_text(ClickTextRequest(**p)),
    "sleep": lambda p: (time.sleep(p.get("seconds", 1)), ActionResult(success=True, message=f"等待 {p.get('seconds', 1)}s"))[1],
}


def execute_batch(request: BatchActionRequest) -> BatchActionResult:
    """
    执行批处理动作序列。
    在一次调用中完成多个动作，减少 CLI 冷启动开销。
    """
    results: list[ActionResult] = []
    completed = 0

    for i, action_desc in enumerate(request.actions):
        action_type = action_desc.get("type", "")
        params = {k: v for k, v in action_desc.items() if k != "type"}

        handler = _ACTION_MAP.get(action_type)
        if handler is None:
            err = ActionResult(success=False, error=f"未知动作类型: {action_type}")
            results.append(err)
            if request.stop_on_error:
                break
            continue

        try:
            result = handler(params)
            results.append(result)
            if result.success:
                completed += 1
            elif request.stop_on_error:
                break
        except Exception as e:
            err = ActionResult(success=False, error=str(e))
            results.append(err)
            if request.stop_on_error:
                break

    all_ok = all(r.success for r in results)
    return BatchActionResult(
        success=all_ok,
        results=results,
        completed=completed,
        total=len(request.actions),
        error=None if all_ok else f"{completed}/{len(request.actions)} 个动作成功",
    )
