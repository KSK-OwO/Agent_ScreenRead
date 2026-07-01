"""
OCR 文字识别模块。
优先使用 pytesseract，失败时回退到 RapidOCR。
识别前自动做图像预处理（灰度/二值化/降噪）。
"""

import os
from typing import Optional

import numpy as np
from PIL import Image

from ..schemas.models import OcrRequest, OcrResult, TextBlock


def _preprocess(image: Image.Image) -> Image.Image:
    """
    图像预处理管线：锐化 → 自动对比度 → 灰度化 → 自适应阈值 → 降噪。
    提升 RapidOCR 对网页平滑字体的识别率。
    """
    try:
        import cv2
        from PIL import ImageFilter, ImageOps
        # 锐化
        image = image.filter(ImageFilter.SHARPEN)
        # 自动对比度拉伸
        image = ImageOps.autocontrast(image)
        # 灰度化
        img = np.array(image.convert("RGB"))
        gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        # 自适应阈值二值化
        thresh = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                        cv2.THRESH_BINARY, 15, 8)
        # 中值滤波降噪
        denoised = cv2.medianBlur(thresh, 3)
        return Image.fromarray(denoised)
    except ImportError:
        return image


def _ocr_tesseract(image: Image.Image, request: OcrRequest) -> Optional[OcrResult]:
    """使用 pytesseract 执行 OCR。"""
    try:
        import pytesseract

        # 获取详细数据（包含位置信息）
        data = pytesseract.image_to_data(
            image,
            lang=request.language,
            output_type=pytesseract.Output.DICT,
        )

        blocks: list[TextBlock] = []
        full_text_parts: list[str] = []
        current_block_text: list[str] = []
        current_block_num = -1

        for i in range(len(data["text"])):
            text = data["text"][i].strip()
            if not text:
                continue

            conf = int(data["conf"][i])
            if conf < request.min_confidence * 100:
                continue

            block_num = data["block_num"][i]
            x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]

            if block_num != current_block_num:
                if current_block_text:
                    block_content = " ".join(current_block_text)
                    full_text_parts.append(block_content)
                current_block_num = block_num
                current_block_text = [text]
            else:
                current_block_text.append(text)

            blocks.append(TextBlock(
                text=text,
                bbox=[x, y, x + w, y + h],
                confidence=conf / 100.0,
            ))

        # 最后一个块
        if current_block_text:
            full_text_parts.append(" ".join(current_block_text))

        return OcrResult(
            success=True,
            text="\n".join(full_text_parts),
            blocks=blocks,
        )

    except ImportError:
        return None
    except Exception as e:
        return OcrResult(success=False, error=f"Tesseract OCR 错误: {e}")


def _ocr_rapidocr(image: Image.Image, request: OcrRequest) -> OcrResult:
    """使用 RapidOCR 执行 OCR（纯 Python 实现，无需安装 Tesseract）。"""
    try:
        from rapidocr_onnxruntime import RapidOCR

        engine = RapidOCR()

        import tempfile
        tmp_path = os.path.join(tempfile.gettempdir(), "_screenread_ocr_temp.png")
        image.save(tmp_path)

        result, elapse = engine(tmp_path)

        try:
            os.remove(tmp_path)
        except OSError:
            pass

        if result is None:
            return OcrResult(success=True, text="", blocks=[])

        blocks: list[TextBlock] = []
        full_lines: list[str] = []

        for item in result:
            box, text, conf = item
            blocks.append(TextBlock(
                text=text,
                bbox=[int(box[0][0]), int(box[0][1]), int(box[2][0]), int(box[2][1])],
                confidence=conf,
            ))
            full_lines.append(text)

        return OcrResult(
            success=True,
            text="\n".join(full_lines),
            blocks=blocks,
        )

    except ImportError:
        return OcrResult(
            success=False,
            error=(
                "OCR 引擎均不可用。请选择以下任一方案:\n"
                "  方案A: 安装 Tesseract OCR → https://github.com/UB-Mannheim/tesseract/wiki\n"
                "         然后 pip install pytesseract\n"
                "  方案B: pip install rapidocr-onnxruntime (纯 Python，无需系统安装)\n"
                "  运行 'screenread doctor' 查看完整环境状态。"
            ),
        )
    except Exception as e:
        return OcrResult(success=False, error=f"RapidOCR 错误: {e}")


def ocr(request: OcrRequest) -> OcrResult:
    """
    执行 OCR 识别。
    优先使用 pytesseract，不可用时回退到 RapidOCR。
    """
    try:
        # 加载图像
        came_from_capture = False
        if request.image_path and os.path.exists(request.image_path):
            image = Image.open(request.image_path)
        else:
            # 实时截屏（内部操作不受 text-only 影响）
            came_from_capture = True
            from .capture import capture, CaptureRequest
            from .config import is_text_only, set_text_only
            was_text_only = is_text_only()
            if was_text_only:
                set_text_only(False)
            cap_result = capture(CaptureRequest(region=request.region))
            if was_text_only:
                set_text_only(True)
            if not cap_result.success or not cap_result.image_path:
                return OcrResult(success=False, error=f"截图失败: {cap_result.error}")
            image = Image.open(cap_result.image_path)

        # region 裁切：capture 已按 region 截好 → 跳过；外部图片 → 需裁
        if request.region and not came_from_capture:
            l = min(request.region.left, image.width - 1)
            t = min(request.region.top, image.height - 1)
            r = min(request.region.right, image.width)
            b = min(request.region.bottom, image.height)
            if r > l and b > t:
                image = image.crop((l, t, r, b))

        # 图像预处理（灰度/二值化/降噪）
        image = _preprocess(image)

        # 优先使用 Tesseract
        result = _ocr_tesseract(image, request)
        if result is not None and result.success:
            return result

        # 回退到 RapidOCR
        return _ocr_rapidocr(image, request)

    except Exception as e:
        return OcrResult(success=False, error=str(e))
