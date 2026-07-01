"""
环境自检模块 (screenread doctor)。
检查 OCR 引擎、截图能力、键鼠控制、DPI 信息等。
"""

import sys
import os
import json
from dataclasses import dataclass, field


@dataclass
class CheckResult:
    name: str
    ok: bool
    message: str
    suggestion: str = ""


@dataclass
class DoctorReport:
    checks: list[CheckResult] = field(default_factory=list)
    all_ok: bool = True

    def add(self, name: str, ok: bool, message: str, suggestion: str = ""):
        self.checks.append(CheckResult(name, ok, message, suggestion))
        if not ok:
            self.all_ok = False

    def to_dict(self) -> dict:
        return {
            "all_ok": self.all_ok,
            "python_version": sys.version,
            "checks": [
                {
                    "name": c.name,
                    "ok": c.ok,
                    "message": c.message,
                    "suggestion": c.suggestion,
                }
                for c in self.checks
            ],
        }


def run_doctor() -> DoctorReport:
    """运行完整环境检测。"""
    report = DoctorReport()

    # 1. Python 版本
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if sys.version_info < (3, 10):
        report.add("Python 版本", False, f"当前 {py_ver}",
                   "需要 Python 3.10 或更高版本。")
    else:
        report.add("Python 版本", True, f"当前 {py_ver}")

    # 2. 截图能力 (mss)
    try:
        import mss
        with mss.mss() as sct:
            monitor = sct.monitors[0]
            report.add("截图 (mss)", True, f"检测到 {len(sct.monitors) - 1} 个显示器")
    except ImportError:
        report.add("截图 (mss)", False, "mss 未安装", "pip install mss")
    except Exception as e:
        report.add("截图 (mss)", False, str(e), "检查显卡驱动和显示设置")

    # 3. Pillow
    try:
        from PIL import Image
        report.add("图像处理 (Pillow)", True, f"v{Image.__version__}")
    except ImportError:
        report.add("图像处理 (Pillow)", False, "Pillow 未安装", "pip install Pillow")

    # 4. Tesseract OCR
    tesseract_ok = False
    try:
        import pytesseract
        ver = pytesseract.get_tesseract_version()
        report.add("Tesseract OCR", True, f"v{ver}")
        tesseract_ok = True
    except ImportError:
        report.add("Tesseract OCR", False, "pytesseract 未安装",
                   "pip install pytesseract")
    except Exception as e:
        msg = str(e)[:100]
        report.add("Tesseract OCR", False, msg,
                   "下载安装 Tesseract: https://github.com/UB-Mannheim/tesseract/wiki\n"
                   "安装时勾选中文语言包，确保 tesseract.exe 在 PATH 中")

    # 5. RapidOCR (备选)
    try:
        from rapidocr_onnxruntime import RapidOCR
        report.add("RapidOCR (备用)", True, "可用")
    except ImportError:
        if not tesseract_ok:
            report.add("RapidOCR (备用)", False, "rapidocr-onnxruntime 未安装",
                       "pip install rapidocr-onnxruntime（需 Python 3.10~3.12）")
        else:
            report.add("RapidOCR (备用)", False, "未安装，但 Tesseract 可用",
                       "如需纯 Python OCR: pip install rapidocr-onnxruntime")

    # 6. OpenCV
    try:
        import cv2
        report.add("OpenCV", True, f"v{cv2.__version__}")
    except ImportError:
        report.add("OpenCV", False, "opencv-python 未安装", "pip install opencv-python")

    # 7. pyautogui
    try:
        import pyautogui
        size = pyautogui.size()
        report.add("键鼠控制 (pyautogui)", True, f"屏幕 {size.width}x{size.height}")
    except ImportError:
        report.add("键鼠控制 (pyautogui)", False, "pyautogui 未安装", "pip install pyautogui")

    # 7.5 UIA 无障碍树 (NEW)
    try:
        from .uia import is_available, get_engine_name
        if is_available():
            report.add("UIA 无障碍树", True, f"引擎: {get_engine_name()}")
        else:
            report.add("UIA 无障碍树", False, "引擎不可用",
                       "安装: pip install uiautomation (推荐)\n"
                       "UIA 可无需 OCR 直接读取窗口内按钮/文本等元素")
    except Exception as e:
        report.add("UIA 无障碍树", False, str(e)[:80],
                   "pip install uiautomation")

    # 8. pynput (安全监听)
    try:
        import pynput
        ver = getattr(pynput, '__version__', 'installed')
        report.add("安全监听 (pynput)", True, f"v{ver}")
    except ImportError:
        report.add("安全监听 (pynput)", False, "pynput 未安装", "pip install pynput")

    # 9. FastAPI (HTTP 服务)
    try:
        import fastapi
        ver = getattr(fastapi, '__version__', 'installed')
        report.add("HTTP 服务 (FastAPI)", True, f"v{ver}")
    except ImportError:
        report.add("HTTP 服务 (FastAPI)", False, "FastAPI 未安装",
                   "HTTP 服务功能不可用，CLI 模式正常。pip install fastapi uvicorn")

    # 10. DPI 信息
    try:
        import ctypes
        user32 = ctypes.windll.user32
        dpi = user32.GetDpiForSystem()
        scale = dpi / 96.0
        report.add("DPI 缩放", True, f"DPI={dpi}, 缩放={scale:.1f}x")
    except Exception:
        report.add("DPI 缩放", False, "无法获取 DPI", "Windows 系统 API 调用失败")

    # 11. psutil (窗口进程)
    try:
        import psutil
        ver = getattr(psutil, '__version__', 'installed')
        report.add("系统信息 (psutil)", True, f"v{ver}")
    except ImportError:
        report.add("系统信息 (psutil)", True, "未安装（不影响核心功能）")

    # 12. 安全日志位置
    import tempfile
    log_path = os.path.join(tempfile.gettempdir(), "screenread_safety.log")
    report.add("安全日志", True, f"{log_path}")

    return report
