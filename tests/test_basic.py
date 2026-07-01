"""
基础功能测试。
"""

import json
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from screenread.schemas.models import (
    BBox, Point, CaptureRequest, OcrRequest,
    FindTextRequest, FindImageRequest,
    MouseClickRequest, KeyboardTypeRequest,
    SafetyStatus,
)
from screenread.core.safety import get_safety_manager


def test_bbox():
    """测试坐标模型。"""
    bbox = BBox(left=10, top=20, right=110, bottom=120)
    assert bbox.width == 100
    assert bbox.height == 100
    assert bbox.center.x == 60
    assert bbox.center.y == 70
    assert bbox.to_list() == [10, 20, 110, 120]
    print("✅ BBox 模型测试通过")


def test_capture_request():
    """测试截图请求模型。"""
    req = CaptureRequest(region=BBox(left=0, top=0, right=800, bottom=600))
    d = req.model_dump()
    assert d["region"]["left"] == 0
    print("✅ CaptureRequest 模型测试通过")


def test_ocr_request():
    """测试 OCR 请求模型。"""
    req = OcrRequest(language="chi_sim+eng", min_confidence=0.5)
    d = req.model_dump()
    assert d["language"] == "chi_sim+eng"
    print("✅ OcrRequest 模型测试通过")


def test_find_text_request():
    """测试查找文字请求模型。"""
    req = FindTextRequest(text="确定", exact_match=True)
    d = req.model_dump()
    assert d["text"] == "确定"
    assert d["exact_match"] is True
    print("✅ FindTextRequest 模型测试通过")


def test_safety_manager():
    """测试安全管理器。"""
    safety = get_safety_manager()

    # 初始状态
    status = safety.get_status()
    assert status.status in ("idle", "controlling")
    print(f"   初始状态: {status.status}")

    # 获取控制权
    ok = safety.acquire_control()
    print(f"   获取控制权: {ok}")
    status = safety.get_status()
    assert status.control_token_valid

    # 暂停
    safety._pause_for_user("测试暂停")
    status = safety.get_status()
    assert status.status == "paused_by_user"

    # 恢复
    ok = safety.resume_control()
    assert ok

    # 释放
    safety.release_control()
    status = safety.get_status()
    assert status.status == "idle"

    # 紧急停止
    safety._trigger_emergency_stop("测试紧急停止")
    status = safety.get_status()
    assert status.status == "emergency_stopped"
    assert not status.control_token_valid

    # 紧急停止后无法获取控制权
    ok = safety.acquire_control()
    assert not ok

    # 重置
    safety.reset_emergency()
    status = safety.get_status()
    assert status.status == "idle"

    print("✅ 安全管理器测试通过")


def test_json_serialization():
    """测试 JSON 序列化。"""
    status = SafetyStatus(
        status="idle",
        control_token_valid=True,
        pending_actions=0,
        max_control_duration=30.0,
        control_elapsed=0.0,
    )
    json_str = json.dumps(status.model_dump(), ensure_ascii=False)
    assert "idle" in json_str
    parsed = json.loads(json_str)
    assert parsed["status"] == "idle"
    print("✅ JSON 序列化测试通过")


if __name__ == "__main__":
    print("=" * 50)
    print("Agent ScreenRead 基础测试")
    print("=" * 50)
    test_bbox()
    test_capture_request()
    test_ocr_request()
    test_find_text_request()
    test_safety_manager()
    test_json_serialization()
    print("=" * 50)
    print("所有测试通过！✅")
