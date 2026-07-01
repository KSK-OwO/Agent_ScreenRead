"""
安全管理模块。
提供用户紧急中断和控制权取回机制。

功能：
- 全局紧急停止热键（Esc × 3 或 Ctrl+Alt+Pause）
- 鼠标安全角（移动到屏幕左上角触发停止）
- 物理输入优先（检测用户真实操作时暂停）
- 控制令牌管理
- 最大连续控制时长限制
- 动作队列管理
- 状态查询
"""

import os
import time
import json
import threading
import atexit
from datetime import datetime
from enum import Enum
from typing import Optional, Callable
from dataclasses import dataclass, field

from pynput import keyboard, mouse

from ..schemas.models import SafetyStatus


# ============================================================
# 安全日志
# ============================================================

import tempfile
SAFETY_LOG_PATH = os.path.join(tempfile.gettempdir(), "screenread_safety.log")


def _write_safety_log(message: str) -> None:
    """写入安全日志。"""
    ts = datetime.now().isoformat()
    try:
        with open(SAFETY_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] {message}\n")
    except OSError:
        pass


# ============================================================
# 状态枚举
# ============================================================

class ControlState(str, Enum):
    IDLE = "idle"
    CONTROLLING = "controlling"
    PAUSED_BY_USER = "paused_by_user"
    EMERGENCY_STOPPED = "emergency_stopped"


# ============================================================
# 安全管理器
# ============================================================

@dataclass
class SafetyManager:
    """安全管理器，单例模式。"""

    # 控制状态
    state: ControlState = ControlState.IDLE
    control_token_valid: bool = True
    last_interrupt_reason: Optional[str] = None
    last_interrupt_time: Optional[float] = None

    # 控制时长
    max_control_duration: float = 30.0  # 最大连续控制时长（秒）
    control_start_time: Optional[float] = None

    # 动作队列
    pending_action_count: int = 0
    action_lock: threading.Lock = field(default_factory=threading.Lock)

    # 人机输入检测
    last_human_mouse_move: float = 0.0
    last_human_keypress: float = 0.0
    human_input_cooldown: float = 0.3  # 冷却时间（秒）

    # 热键中断检测
    esc_press_times: list[float] = field(default_factory=list)  # 最近 Esc 按键时间
    esc_interrupt_window: float = 1.5  # Esc × 3 的检测窗口（秒）
    esc_interrupt_count: int = 3

    # 鼠标安全角（可配置）
    safety_corner_enabled: bool = True  # 是否启用安全角
    safety_corner_size: int = 5  # 安全角像素范围
    safety_corner_position: str = "top-left"  # top-left / top-right / both
    mouse_in_safety_corner: bool = False
    safety_corner_dwell_time: float = 0.0
    safety_corner_trigger_duration: float = 0.5  # 在安全角停留多久触发（秒）

    def configure_safety_corner(self, enabled: bool = True, size: int = 5,
                                 position: str = "top-left",
                                 dwell_seconds: float = 0.5) -> None:
        """配置安全角参数。position: top-left / top-right / both"""
        self.safety_corner_enabled = enabled
        self.safety_corner_size = size
        self.safety_corner_position = position
        self.safety_corner_trigger_duration = dwell_seconds

    # 监听器
    _keyboard_listener: Optional[keyboard.Listener] = None
    _mouse_listener: Optional[mouse.Listener] = None
    _running: bool = False
    _lock: threading.Lock = field(default_factory=threading.Lock)

    # 回调
    on_interrupt: Optional[Callable[[str], None]] = None

    def start(self) -> None:
        """启动安全监听。"""
        with self._lock:
            if self._running:
                return
            self._running = True

        _write_safety_log("安全管理器启动")

        # 键盘监听
        self._keyboard_listener = keyboard.Listener(
            on_press=self._on_key_press,
            on_release=self._on_key_release,
        )
        self._keyboard_listener.start()

        # 鼠标监听
        self._mouse_listener = mouse.Listener(
            on_move=self._on_mouse_move,
            on_click=self._on_mouse_click,
        )
        self._mouse_listener.start()

        # 注册退出清理
        atexit.register(self.stop)

    def stop(self) -> None:
        """停止安全监听。"""
        with self._lock:
            if not self._running:
                return
            self._running = False

        _write_safety_log("安全管理器停止")

        if self._keyboard_listener:
            self._keyboard_listener.stop()
        if self._mouse_listener:
            self._mouse_listener.stop()

    # ============================================================
    # 键盘事件处理
    # ============================================================

    def _on_key_press(self, key) -> None:
        """键盘按下事件。"""
        # 检测用户真实按键
        now = time.time()
        self.last_human_keypress = now

        # 检测 Ctrl+Alt+Pause 紧急停止
        try:
            if key == keyboard.Key.pause:
                # 简化实现：直接检测 Pause 键
                self._trigger_emergency_stop("用户按下 Pause 紧急停止键")
                return
        except Exception:
            pass

        # 检测 Esc × 3 紧急停止
        try:
            if key == keyboard.Key.esc:
                self.esc_press_times.append(now)
                # 清理窗口外的旧记录
                cutoff = now - self.esc_interrupt_window
                self.esc_press_times = [t for t in self.esc_press_times if t > cutoff]

                if len(self.esc_press_times) >= self.esc_interrupt_count:
                    self._trigger_emergency_stop(
                        f"用户连续按下 Esc {self.esc_interrupt_count} 次，触发紧急停止"
                    )
                    self.esc_press_times.clear()
        except Exception:
            pass

    def _on_key_release(self, key) -> None:
        """键盘释放事件。"""
        pass

    # ============================================================
    # 鼠标事件处理
    # ============================================================

    def _on_mouse_move(self, x: int, y: int) -> None:
        """鼠标移动事件。"""
        now = time.time()

        # 检测鼠标是否在安全角
        if self.safety_corner_enabled:
            in_corner = False

            if self.safety_corner_position in ("top-left", "both"):
                if x <= self.safety_corner_size and y <= self.safety_corner_size:
                    in_corner = True

            if not in_corner and self.safety_corner_position in ("top-right", "both"):
                import pyautogui
                sw = pyautogui.size().width
                if x >= sw - self.safety_corner_size and y <= self.safety_corner_size:
                    in_corner = True

            if in_corner:
                if not self.mouse_in_safety_corner:
                    self.mouse_in_safety_corner = True
                    self.safety_corner_dwell_time = now
                elif now - self.safety_corner_dwell_time >= self.safety_corner_trigger_duration:
                    self._trigger_emergency_stop("用户将鼠标移至安全角，触发紧急停止")
                    self.mouse_in_safety_corner = False
            else:
                self.mouse_in_safety_corner = False
        else:
            self.mouse_in_safety_corner = False

        # 记录用户鼠标移动
        if now - self.last_human_mouse_move > self.human_input_cooldown:
            self.last_human_mouse_move = now
            self._detect_human_input_contention()

    def _on_mouse_click(self, x: int, y: int, button, pressed: bool) -> None:
        """鼠标点击事件。"""
        if pressed:
            self.last_human_mouse_move = time.time()
            self._detect_human_input_contention()

    # ============================================================
    # 人机输入争用检测
    # ============================================================

    def _detect_human_input_contention(self) -> None:
        """检测用户是否尝试取回控制权。"""
        if self.state == ControlState.CONTROLLING:
            # agent 正在控制时检测到用户输入 → 暂停
            self._pause_for_user("检测到用户键鼠操作，暂停 agent 控制")
        elif self.state == ControlState.EMERGENCY_STOPPED:
            # 已紧急停止，不做额外处理
            pass

    # ============================================================
    # 中断触发
    # ============================================================

    def _trigger_emergency_stop(self, reason: str) -> None:
        """触发紧急停止。"""
        with self._lock:
            self.state = ControlState.EMERGENCY_STOPPED
            self.control_token_valid = False
            self.last_interrupt_reason = reason
            self.last_interrupt_time = time.time()
            self.pending_action_count = 0
            self.control_start_time = None

        _write_safety_log(f"紧急停止: {reason}")

        if self.on_interrupt:
            try:
                self.on_interrupt(reason)
            except Exception:
                pass

    def _pause_for_user(self, reason: str) -> None:
        """因用户输入暂停 agent 控制。"""
        with self._lock:
            self.state = ControlState.PAUSED_BY_USER
            self.control_token_valid = False
            self.last_interrupt_reason = reason
            self.last_interrupt_time = time.time()
            self.pending_action_count = 0
            self.control_start_time = None

        _write_safety_log(f"暂停控制: {reason}")

    # ============================================================
    # 控制令牌
    # ============================================================

    def acquire_control(self) -> bool:
        """获取控制令牌，开始 agent 控制。"""
        with self._lock:
            if self.state == ControlState.EMERGENCY_STOPPED:
                return False
            self.state = ControlState.CONTROLLING
            self.control_token_valid = True
            self.control_start_time = time.time()
            self.pending_action_count = 0
        _write_safety_log("Agent 获得控制权")
        return True

    def release_control(self) -> None:
        """释放控制令牌。"""
        with self._lock:
            self.state = ControlState.IDLE
            self.control_token_valid = False
            self.control_start_time = None
            self.pending_action_count = 0
        _write_safety_log("Agent 释放控制权")

    def resume_control(self) -> bool:
        """用户重新授权后恢复控制。"""
        with self._lock:
            if self.state == ControlState.EMERGENCY_STOPPED:
                return False  # 紧急停止后不允许直接 resume，需显式重置
            if self.state == ControlState.PAUSED_BY_USER:
                self.state = ControlState.CONTROLLING
                self.control_token_valid = True
                self.control_start_time = time.time()
                self.pending_action_count = 0
                _write_safety_log("用户重新授权，Agent 恢复控制")
                return True
            return False

    def reset_emergency(self) -> None:
        """重置紧急停止状态（需要用户显式调用）。"""
        with self._lock:
            self.state = ControlState.IDLE
            self.control_token_valid = True
            self.last_interrupt_reason = None
            self.last_interrupt_time = None
            self.pending_action_count = 0
            self.control_start_time = None
        _write_safety_log("紧急停止状态已重置")

    # ============================================================
    # 动作追踪
    # ============================================================

    def record_action(self) -> None:
        """记录一个待执行动作。"""
        with self.action_lock:
            self.pending_action_count += 1

    def action_completed(self) -> None:
        """标记一个动作完成。"""
        with self.action_lock:
            if self.pending_action_count > 0:
                self.pending_action_count -= 1

    # ============================================================
    # 超时检查
    # ============================================================

    def check_timeout(self) -> bool:
        """检查是否超过最大控制时长。返回 True 表示已超时。"""
        with self._lock:
            if self.state != ControlState.CONTROLLING:
                return False
            if self.control_start_time is None:
                return False
            elapsed = time.time() - self.control_start_time
            if elapsed >= self.max_control_duration:
                self._pause_for_user(
                    f"达到最大控制时长 {self.max_control_duration} 秒，自动释放控制权"
                )
                return True
            return False

    # ============================================================
    # 状态查询
    # ============================================================

    def get_status(self) -> SafetyStatus:
        """获取当前安全状态。"""
        with self._lock:
            elapsed = 0.0
            if self.control_start_time is not None and self.state == ControlState.CONTROLLING:
                elapsed = time.time() - self.control_start_time

            return SafetyStatus(
                status=self.state.value,
                control_token_valid=self.control_token_valid,
                pending_actions=self.pending_action_count,
                last_interrupt_reason=self.last_interrupt_reason,
                max_control_duration=self.max_control_duration,
                control_elapsed=round(elapsed, 2),
            )


# ============================================================
# 全局单例
# ============================================================

_safety_manager: Optional[SafetyManager] = None
_lock = threading.Lock()


def get_safety_manager() -> SafetyManager:
    """获取安全管理器单例。"""
    global _safety_manager
    with _lock:
        if _safety_manager is None:
            _safety_manager = SafetyManager()
            _safety_manager.start()
        return _safety_manager
