"""
全局配置模块。
控制程序行为：纯文本模式、日志级别等。
"""

import os

_text_only: bool = False


def is_text_only() -> bool:
    """检查是否启用纯文本模式。"""
    global _text_only
    # 环境变量覆盖
    env_val = os.environ.get("SCREENREAD_TEXT_ONLY", "").strip().lower()
    if env_val in ("1", "true", "yes", "on"):
        return True
    return _text_only


def set_text_only(enabled: bool) -> None:
    """设置纯文本模式。"""
    global _text_only
    _text_only = enabled
