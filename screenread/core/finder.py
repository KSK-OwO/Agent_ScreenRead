"""
屏幕元素查找模块。
支持按文字查找（模糊匹配）、按图片模板匹配查找。
"""

import os
import difflib
from typing import Optional

import cv2
import numpy as np
from PIL import Image

from ..schemas.models import (
    FindTextRequest, FindTextResult, TextBlock,
    FindImageRequest, FindImageResult, BBox,
)
from .capture import capture, CaptureRequest
from .ocr import ocr, OcrRequest


# ============================================================
# 按文字查找
# ============================================================

def _fuzzy_match(text: str, target: str, threshold: float = 0.6) -> bool:
    """模糊匹配（基于 difflib 序列相似度）。"""
    similarity = difflib.SequenceMatcher(None, text, target).ratio()
    return similarity >= threshold


def find_text(request: FindTextRequest) -> FindTextResult:
    """
    在屏幕上查找指定文字，返回匹配位置列表。
    支持模糊匹配（默认模糊阈值 0.6）。
    """
    try:
        ocr_req = OcrRequest(region=request.region)
        ocr_result = ocr(ocr_req)

        if not ocr_result.success:
            return FindTextResult(success=False, error=ocr_result.error)

        search_text = request.text
        if not request.case_sensitive:
            search_text = search_text.lower()

        # 模糊匹配阈值
        fuzzy_threshold = getattr(request, 'fuzzy_threshold', 0.6)
        use_fuzzy = getattr(request, 'fuzzy', False)

        matches: list[TextBlock] = []
        for block in ocr_result.blocks:
            block_text = block.text
            if not request.case_sensitive:
                block_text = block_text.lower()

            if request.exact_match:
                if block_text == search_text:
                    matches.append(block)
            elif use_fuzzy:
                # 先尝试子串匹配，再尝试模糊匹配
                if search_text in block_text:
                    matches.append(block)
                elif _fuzzy_match(block_text, search_text, fuzzy_threshold):
                    matches.append(block)
            else:
                if search_text in block_text:
                    matches.append(block)

        return FindTextResult(
            success=True,
            found=len(matches) > 0,
            matches=matches,
        )

    except Exception as e:
        return FindTextResult(success=False, error=str(e))


# ============================================================
# 按图片模板匹配
# ============================================================

def find_image(request: FindImageRequest) -> FindImageResult:
    """
    在当前屏幕上查找模板图片，返回匹配区域。
    使用 OpenCV 模板匹配。
    """
    try:
        if not os.path.exists(request.template_path):
            return FindImageResult(
                success=False,
                error=f"模板图片不存在: {request.template_path}",
            )

        # 截取屏幕
        cap_req = CaptureRequest(region=request.region)
        cap_result = capture(cap_req)

        if not cap_result.success or not cap_result.image_path:
            return FindImageResult(
                success=False,
                error=f"截图失败: {cap_result.error}",
            )

        # 读取图像并预处理：转灰度 + 直方图均衡化
        screen = cv2.imread(cap_result.image_path, cv2.IMREAD_GRAYSCALE)
        template = cv2.imread(request.template_path, cv2.IMREAD_GRAYSCALE)

        if screen is None:
            return FindImageResult(success=False, error="无法读取截图")
        if template is None:
            return FindImageResult(success=False, error="无法读取模板图片")

        # 直方图均衡化增强对比度
        screen = cv2.equalizeHist(screen)
        template = cv2.equalizeHist(template)

        # 模板匹配
        result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)

        h, w = template.shape[:2]
        # 使用 NMS 去重：抑制重叠度过高的重复框
        loc = np.where(result >= request.threshold)
        pts = list(zip(*loc[::-1]))
        # 按匹配得分降序
        scores = [result[pt[1], pt[0]] for pt in pts]
        pts = [p for _, p in sorted(zip(scores, pts), key=lambda x: -x[0])]

        offset_x = cap_result.region.left if cap_result.region else 0
        offset_y = cap_result.region.top if cap_result.region else 0

        matches: list[BBox] = []
        used = []
        for pt in pts:
            # NMS: 与已有框的 IoU > 0.5 则跳过
            box = (pt[0], pt[1], pt[0] + w, pt[1] + h)
            overlap = False
            for ub in used:
                x1 = max(box[0], ub[0]); y1 = max(box[1], ub[1])
                x2 = min(box[2], ub[2]); y2 = min(box[3], ub[3])
                if x2 > x1 and y2 > y1:
                    iou = ((x2 - x1) * (y2 - y1)) / (w * h)
                    if iou > 0.5:
                        overlap = True
                        break
            if overlap:
                continue
            used.append(box)
            matches.append(BBox(
                left=pt[0] + offset_x, top=pt[1] + offset_y,
                right=pt[0] + w + offset_x, bottom=pt[1] + h + offset_y,
            ))

        return FindImageResult(
            success=True,
            found=len(matches) > 0,
            matches=matches,
        )

    except Exception as e:
        return FindImageResult(success=False, error=str(e))
