"""
Agent ScreenRead - 让 AI agent 读取屏幕内容并执行键鼠操作。
"""

import sys

__version__ = "0.3.0"

# Python 版本检查（3.10+ 均可用，3.13 已验证通过）
if sys.version_info < (3, 10):
    raise RuntimeError("Agent ScreenRead 需要 Python 3.10 或更高版本")
