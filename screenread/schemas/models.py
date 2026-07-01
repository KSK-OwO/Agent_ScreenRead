"""
统一输入输出数据模型。
"""

from typing import Optional, Literal
from pydantic import BaseModel, Field


# ============================================================
# 坐标与区域
# ============================================================

class Point(BaseModel):
    """屏幕坐标点。"""
    x: int = Field(..., description="X 坐标（全局屏幕坐标系）")
    y: int = Field(..., description="Y 坐标（全局屏幕坐标系）")


class BBox(BaseModel):
    """矩形边界框 [left, top, right, bottom]。"""
    left: int
    top: int
    right: int
    bottom: int

    @property
    def center(self) -> Point:
        return Point(
            x=(self.left + self.right) // 2,
            y=(self.top + self.bottom) // 2,
        )

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    def to_list(self) -> list[int]:
        return [self.left, self.top, self.right, self.bottom]


# ============================================================
# 截图相关
# ============================================================

class CaptureRequest(BaseModel):
    """截图请求。"""
    monitor_id: Optional[int] = Field(None, description="显示器编号，None 表示主显示器")
    region: Optional[BBox] = Field(None, description="截图区域，None 表示全屏")
    window_title: Optional[str] = Field(None, description="按窗口标题截图（模糊匹配）")
    window_hwnd: Optional[int] = Field(None, description="按窗口句柄截图")
    window_pid: Optional[int] = Field(None, description="按进程 PID 截图")
    window_process: Optional[str] = Field(None, description="按进程名截图，如 chrome.exe")
    activate: bool = Field(False, description="截图前先激活/置前目标窗口")
    output_format: Literal["file", "base64"] = Field("file", description="输出格式")


class CaptureResult(BaseModel):
    """截图结果。"""
    success: bool
    image_path: Optional[str] = Field(None, description="截图文件路径")
    image_base64: Optional[str] = Field(None, description="Base64 编码图像")
    screen_width: int = Field(..., description="屏幕宽度")
    screen_height: int = Field(..., description="屏幕高度")
    scale: float = Field(1.0, description="DPI 缩放比例")
    region: Optional[BBox] = Field(None, description="截图区域在全局坐标中的位置")
    candidates: Optional[list[dict]] = Field(None, description="匹配到多个窗口时的候选列表")
    warning_occlusion: bool = Field(False, description="目标窗口可能被遮挡")
    foreground_window: Optional[str] = Field(None, description="当前前台窗口标题")
    error: Optional[str] = Field(None, description="错误信息")


# ============================================================
# OCR 相关
# ============================================================

class OcrRequest(BaseModel):
    """OCR 请求。"""
    image_path: Optional[str] = Field(None, description="已有截图路径，None 则实时截取")
    region: Optional[BBox] = Field(None, description="OCR 区域，None 表示全图")
    language: str = Field("chi_sim+eng", description="OCR 语言")
    min_confidence: float = Field(0.3, description="最低置信度阈值")


class TextBlock(BaseModel):
    """OCR 识别出的文本块。"""
    text: str = Field(..., description="文本块内容")
    bbox: list[int] = Field(..., description="边界框 [left, top, right, bottom]")
    confidence: float = Field(..., description="置信度")


class OcrResult(BaseModel):
    """OCR 结果。"""
    success: bool
    text: str = Field("", description="全部识别文本")
    blocks: list[TextBlock] = Field(default_factory=list, description="文本块列表")
    error: Optional[str] = Field(None, description="错误信息")


# ============================================================
# 查找相关
# ============================================================

class FindTextRequest(BaseModel):
    """按文字查找请求。"""
    text: str = Field(..., description="要查找的文字")
    region: Optional[BBox] = Field(None, description="搜索区域，None 表示全屏")
    exact_match: bool = Field(False, description="是否精确匹配")
    case_sensitive: bool = Field(False, description="是否区分大小写")
    fuzzy: bool = Field(False, description="启用模糊匹配（容错 OCR 识别错误）")
    fuzzy_threshold: float = Field(0.5, description="模糊匹配相似度阈值 0~1")


class FindTextResult(BaseModel):
    """按文字查找结果。"""
    success: bool
    found: bool = Field(False, description="是否找到")
    matches: list[TextBlock] = Field(default_factory=list, description="匹配的文本块")
    error: Optional[str] = Field(None, description="错误信息")


class FindImageRequest(BaseModel):
    """按图片查找请求。"""
    template_path: str = Field(..., description="模板图片路径")
    region: Optional[BBox] = Field(None, description="搜索区域")
    threshold: float = Field(0.8, description="匹配阈值 0~1")


class FindImageResult(BaseModel):
    """按图片查找结果。"""
    success: bool
    found: bool = Field(False)
    matches: list[BBox] = Field(default_factory=list, description="匹配区域列表")
    error: Optional[str] = Field(None)


# ============================================================
# 键鼠操作相关
# ============================================================

class MouseMoveRequest(BaseModel):
    """鼠标移动请求。"""
    x: int = Field(..., description="目标 X 坐标")
    y: int = Field(..., description="目标 Y 坐标")
    duration: float = Field(0.5, description="移动耗时（秒）")


class MouseClickRequest(BaseModel):
    """鼠标点击请求。"""
    x: Optional[int] = Field(None, description="点击 X 坐标")
    y: Optional[int] = Field(None, description="点击 Y 坐标")
    button: Literal["left", "right", "middle"] = "left"
    clicks: int = Field(1, description="点击次数")
    interval: float = Field(0.1, description="双击间隔（秒）")
    element_index: Optional[int] = Field(None, description="UIA 元素索引（优先于 x,y）")
    hwnd: Optional[int] = Field(None, description="目标窗口句柄（配合 element_index）")
    verify: bool = Field(False, description="点击后验证：截取附近区域 OCR 确认")


class MouseDragRequest(BaseModel):
    """鼠标拖拽请求。"""
    from_x: int
    from_y: int
    to_x: int
    to_y: int
    button: Literal["left", "right", "middle"] = "left"
    duration: float = Field(1.0, description="拖拽耗时（秒）")


class MouseScrollRequest(BaseModel):
    """鼠标滚轮请求。"""
    clicks: int = Field(..., description="滚轮刻度数，正数向上，负数向下")


class KeyboardTypeRequest(BaseModel):
    """键盘输入请求。"""
    text: str = Field(..., description="要输入的文本")
    interval: float = Field(0.05, description="字符间隔（秒）")


class KeyboardHotkeyRequest(BaseModel):
    """快捷键请求。"""
    keys: list[str] = Field(..., description="按键组合，如 ['ctrl', 'c']")
    focus_x: Optional[int] = Field(None, description="按键前先点击此坐标获取焦点")
    focus_y: Optional[int] = Field(None, description="按键前先点击此坐标获取焦点")
    focus_hwnd: Optional[int] = Field(None, description="按键前激活此窗口句柄")
    key_delay: float = Field(0.05, description="每个按键之间的延迟（秒），避免时序问题")


class ActionResult(BaseModel):
    """操作结果。"""
    success: bool
    dry_run: bool = Field(False, description="是否为预演模式")
    message: str = Field("", description="结果描述")
    actual_position: Optional[Point] = Field(None, description="操作后鼠标实际位置")
    foreground_window: Optional[str] = Field(None, description="操作后前台窗口标题")
    after_screenshot: Optional[str] = Field(None, description="操作后自动截图路径")
    error: Optional[str] = Field(None)


# ============================================================
# 窗口枚举
# ============================================================

class WindowInfoModel(BaseModel):
    """窗口信息。"""
    hwnd: int
    title: str
    class_name: str
    process_name: str
    pid: int
    rect: dict
    width: int
    height: int
    is_visible: bool
    is_minimized: bool
    is_foreground: bool


class ListWindowsRequest(BaseModel):
    """窗口枚举请求。"""
    title: Optional[str] = Field(None, description="按标题过滤")
    process: Optional[str] = Field(None, description="按进程名过滤")
    hwnd: Optional[int] = Field(None, description="按句柄过滤")
    pid: Optional[int] = Field(None, description="按 PID 过滤")
    visible_only: bool = Field(True)


class ListWindowsResult(BaseModel):
    """窗口枚举结果。"""
    success: bool
    windows: list[WindowInfoModel] = Field(default_factory=list)
    error: Optional[str] = Field(None)


# ============================================================
# 高级语义动作
# ============================================================

class ClickTextRequest(BaseModel):
    """按文字点击请求。"""
    text: str = Field(..., description="要点击的文字")
    region: Optional[BBox] = Field(None)
    exact_match: bool = Field(False)
    case_sensitive: bool = Field(False)
    button: Literal["left", "right", "middle"] = "left"
    clicks: int = Field(1)
    hwnd: Optional[int] = Field(None, description="目标窗口句柄（启用 UIA 查找）")
    uia_first: bool = Field(True, description="优先使用 UIA 查找（更快更准），失败回退 OCR")


class WaitForTextRequest(BaseModel):
    """等待文字出现请求。"""
    text: str = Field(..., description="等待出现的文字")
    timeout: float = Field(10.0, description="超时时间（秒）")
    interval: float = Field(0.5, description="检查间隔（秒）")
    region: Optional[BBox] = Field(None)
    exact_match: bool = Field(False)


class WaitForTextResult(BaseModel):
    """等待文字出现结果。"""
    success: bool
    found: bool = False
    elapsed: float = 0.0
    match: Optional[TextBlock] = Field(None)
    error: Optional[str] = Field(None)


class ReadPageTextRequest(BaseModel):
    """读取页面可见文本请求。"""
    region: Optional[BBox] = Field(None)
    window_title: Optional[str] = Field(None)
    language: str = Field("chi_sim+eng")


class BatchActionRequest(BaseModel):
    """批处理动作请求。"""
    actions: list[dict] = Field(..., description="动作列表，每个动作为 {type, ...params}")
    stop_on_error: bool = Field(True, description="遇错停止")


class BatchActionResult(BaseModel):
    """批处理结果。"""
    success: bool
    results: list[ActionResult] = Field(default_factory=list)
    completed: int = Field(0)
    total: int = Field(0)
    error: Optional[str] = Field(None)


# ============================================================
# UIA 无障碍树
# ============================================================

class ListElementsRequest(BaseModel):
    """UIA 元素枚举请求。"""
    hwnd: int = Field(..., description="目标窗口句柄")
    name_filter: Optional[str] = Field(None, description="按名称过滤")
    type_filter: Optional[str] = Field(None, description="按类型过滤，如 Button/Text/Edit")


class ElementInfo(BaseModel):
    """单个 UIA 元素。"""
    index: int
    name: str
    type: str
    type_id: int
    rect: Optional[dict] = None
    center: Optional[dict] = None
    is_enabled: bool = True
    is_offscreen: bool = False
    depth: int = 0
    children: list["ElementInfo"] = Field(default_factory=list)


class ListElementsResult(BaseModel):
    """UIA 元素列表。"""
    success: bool
    count: int = 0
    engine: Optional[str] = Field(None, description="使用的 UIA 引擎")
    elements: list[dict] = Field(default_factory=list)
    error: Optional[str] = Field(None)


# ============================================================
# 会话管理
# ============================================================

class SessionInfo(BaseModel):
    """会话信息。"""
    session_id: str
    status: str  # idle / controlling / paused
    created_at: float
    action_count: int = 0


# ============================================================
# 安全状态
# ============================================================

class SafetyStatus(BaseModel):
    """安全/控制状态。"""
    status: Literal["idle", "controlling", "paused_by_user", "emergency_stopped"] = "idle"
    control_token_valid: bool = Field(True, description="控制令牌是否有效")
    pending_actions: int = Field(0, description="排队中的动作数")
    last_interrupt_reason: Optional[str] = Field(None, description="上一次中断原因")
    max_control_duration: float = Field(30.0, description="最大连续控制时长（秒）")
    control_elapsed: float = Field(0.0, description="当前已控制时长（秒）")
