"""
HTTP 服务模块。本地 REST API，监听 127.0.0.1:8765。
所有 CLI 命令均有对应 HTTP 端点。
"""

from typing import Optional

from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import JSONResponse
import uvicorn

from .schemas.models import (
    CaptureRequest, CaptureResult,
    OcrRequest, OcrResult,
    FindTextRequest, FindTextResult,
    FindImageRequest, FindImageResult,
    MouseMoveRequest, MouseClickRequest, MouseDragRequest,
    MouseScrollRequest, KeyboardTypeRequest, KeyboardHotkeyRequest,
    ClickTextRequest, WaitForTextRequest, ReadPageTextRequest,
    BatchActionRequest, BatchActionResult,
    ActionResult, SafetyStatus, BBox,
)
from .core.safety import get_safety_manager


def create_app() -> FastAPI:
    """创建 FastAPI 应用。"""
    app = FastAPI(
        title="Agent ScreenRead",
        description="本地屏幕读取与键鼠操作服务 v0.2",
        version="0.3.0",
    )

    safety = get_safety_manager()

    def _ensure_safety_injected():
        from .core import input as input_mod
        input_mod.set_safety_manager(safety)

    # ============================================================
    # 纯文本模式中间件
    # ============================================================

    @app.middleware("http")
    async def text_only_middleware(request, call_next):
        # 检查请求头 X-Text-Only
        text_only = request.headers.get("x-text-only", "").lower() in ("1", "true", "yes")
        if text_only:
            from .core.config import set_text_only
            set_text_only(True)
        else:
            from .core.config import set_text_only
            set_text_only(False)
        response = await call_next(request)
        return response

    # ============================================================
    # 工具
    # ============================================================

    @app.get("/doctor")
    async def api_doctor():
        from .core.doctor import run_doctor
        return run_doctor().to_dict()

    @app.post("/list_windows")
    async def api_list_windows(title: Optional[str] = None, process: Optional[str] = None,
                                hwnd: Optional[int] = None, pid: Optional[int] = None,
                                all: bool = False):
        from .core.windows import list_windows
        wins = list_windows(title_filter=title, process_filter=process,
                            hwnd_filter=hwnd, pid_filter=pid, visible_only=not all)
        return {"success": True, "count": len(wins), "windows": [w.to_dict() for w in wins]}

    @app.post("/list_elements")
    async def api_list_elements(hwnd: int, name: Optional[str] = None, type: Optional[str] = None):
        from .core.uia import list_elements, is_available, get_engine_name
        if not is_available():
            return {"success": False, "error": "UIA 不可用，请 pip install uiautomation"}
        elements = list_elements(hwnd, name_filter=name, type_filter=type)
        if elements and elements[0].get("error"):
            return {"success": False, "error": elements[0]["message"]}
        return {"success": True, "engine": get_engine_name(), "count": len(elements), "elements": elements}

    # ============================================================
    # 截图 / OCR / 查找
    # ============================================================

    @app.post("/capture", response_model=CaptureResult)
    async def api_capture(req: CaptureRequest):
        from .core.capture import capture
        result = capture(req)
        if not result.success:
            raise HTTPException(status_code=500, detail=result.error)
        return result

    @app.post("/ocr", response_model=OcrResult)
    async def api_ocr(req: OcrRequest):
        from .core.ocr import ocr
        result = ocr(req)
        if not result.success:
            raise HTTPException(status_code=500, detail=result.error)
        return result

    @app.post("/find_text", response_model=FindTextResult)
    async def api_find_text(req: FindTextRequest):
        from .core.finder import find_text
        result = find_text(req)
        if not result.success:
            raise HTTPException(status_code=500, detail=result.error)
        return result

    @app.post("/find_image", response_model=FindImageResult)
    async def api_find_image(req: FindImageRequest):
        from .core.finder import find_image
        result = find_image(req)
        if not result.success:
            raise HTTPException(status_code=500, detail=result.error)
        return result

    # ============================================================
    # 高级语义动作 (NEW)
    # ============================================================

    @app.post("/click_text", response_model=ActionResult)
    async def api_click_text(req: ClickTextRequest):
        _ensure_safety_injected()
        from .core.actions import click_text
        result = click_text(req)
        if not result.success:
            raise HTTPException(status_code=404, detail=result.error)
        return result

    @app.post("/wait_for_text")
    async def api_wait_for_text(req: WaitForTextRequest):
        from .core.actions import wait_for_text
        return wait_for_text(req)

    @app.post("/read_page_text", response_model=OcrResult)
    async def api_read_page_text(req: ReadPageTextRequest):
        from .core.actions import read_visible_text
        return read_visible_text(req)

    @app.post("/batch", response_model=BatchActionResult)
    async def api_batch(req: BatchActionRequest):
        _ensure_safety_injected()
        from .core.actions import execute_batch
        return execute_batch(req)

    # ============================================================
    # 鼠标操作
    # ============================================================

    @app.post("/mouse/move", response_model=ActionResult)
    async def api_mouse_move(req: MouseMoveRequest):
        _ensure_safety_injected()
        from .core.input import mouse_move
        result = mouse_move(req)
        if not result.success:
            raise HTTPException(status_code=403, detail=result.error)
        return result

    @app.post("/mouse/click", response_model=ActionResult)
    async def api_mouse_click(req: MouseClickRequest):
        _ensure_safety_injected()
        from .core.input import mouse_click
        result = mouse_click(req)
        if not result.success:
            raise HTTPException(status_code=403, detail=result.error)
        return result

    @app.post("/mouse/drag", response_model=ActionResult)
    async def api_mouse_drag(req: MouseDragRequest):
        _ensure_safety_injected()
        from .core.input import mouse_drag
        result = mouse_drag(req)
        if not result.success:
            raise HTTPException(status_code=403, detail=result.error)
        return result

    @app.post("/mouse/scroll", response_model=ActionResult)
    async def api_mouse_scroll(req: MouseScrollRequest):
        _ensure_safety_injected()
        from .core.input import mouse_scroll
        result = mouse_scroll(req)
        if not result.success:
            raise HTTPException(status_code=403, detail=result.error)
        return result

    # ============================================================
    # 键盘操作
    # ============================================================

    @app.post("/keyboard/type", response_model=ActionResult)
    async def api_keyboard_type(req: KeyboardTypeRequest):
        _ensure_safety_injected()
        from .core.input import keyboard_type
        result = keyboard_type(req)
        if not result.success:
            raise HTTPException(status_code=403, detail=result.error)
        return result

    @app.post("/keyboard/hotkey", response_model=ActionResult)
    async def api_keyboard_hotkey(req: KeyboardHotkeyRequest):
        _ensure_safety_injected()
        from .core.input import keyboard_hotkey
        result = keyboard_hotkey(req)
        if not result.success:
            raise HTTPException(status_code=403, detail=result.error)
        return result

    # ============================================================
    # 安全状态
    # ============================================================

    @app.get("/status", response_model=SafetyStatus)
    async def api_status():
        return safety.get_status()

    @app.post("/resume")
    async def api_resume():
        ok = safety.resume_control()
        return {"success": ok, "message": "已恢复控制" if ok else "无法恢复"}

    @app.post("/reset_emergency")
    async def api_reset_emergency():
        safety.reset_emergency()
        return {"success": True, "message": "紧急停止状态已重置"}

    @app.post("/acquire_control")
    async def api_acquire():
        ok = safety.acquire_control()
        return {"success": ok, "message": "已获得控制权" if ok else "无法获得控制权"}

    @app.post("/release_control")
    async def api_release():
        safety.release_control()
        return {"success": True, "message": "已释放控制权"}

    return app


def run_server(host: str = "127.0.0.1", port: int = 8765):
    """启动 HTTP 服务。"""
    app = create_app()
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    run_server()
