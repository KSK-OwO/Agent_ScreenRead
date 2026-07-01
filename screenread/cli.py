"""
CLI 命令行入口。24 个子命令，统一 JSON 输出。
常用: capture / ocr / find-text / click-text / click / type / hotkey / batch
诊断: doctor / list-windows / list-elements / status
会话: acquire / release / resume / reset-emergency
服务: server
"""

import sys
import json
import argparse
from typing import Optional

from .schemas.models import (
    CaptureRequest, OcrRequest,
    FindTextRequest, FindImageRequest,
    MouseMoveRequest, MouseClickRequest, MouseDragRequest,
    MouseScrollRequest, KeyboardTypeRequest, KeyboardHotkeyRequest,
    ClickTextRequest, WaitForTextRequest, ReadPageTextRequest,
    BatchActionRequest,
    BBox,
)
from .core.safety import get_safety_manager


def _parse_region(region_str: str) -> Optional[BBox]:
    if not region_str:
        return None
    parts = region_str.split(",")
    if len(parts) != 4:
        print(json.dumps({"success": False, "error": "区域格式: left,top,right,bottom"}))
        sys.exit(1)
    return BBox(left=int(parts[0]), top=int(parts[1]), right=int(parts[2]), bottom=int(parts[3]))


def _to_json(obj) -> str:
    data = obj.model_dump() if hasattr(obj, 'model_dump') else obj
    text = json.dumps(data, ensure_ascii=False, indent=2)
    # GBK 控制台兼容：当前编码无法输出的字符回退 Unicode escape
    enc = getattr(sys.stdout, 'encoding', None) or 'utf-8'
    try:
        text.encode(enc)
        return text
    except (UnicodeEncodeError, LookupError):
        return json.dumps(data, ensure_ascii=True, indent=2)


def _inject_safety():
    from .core.input import set_safety_manager
    set_safety_manager(get_safety_manager())


# ============================================================
# 子命令处理
# ============================================================

def cmd_doctor(args):
    from .core.doctor import run_doctor
    report = run_doctor()
    print(_to_json(report.to_dict()))


def cmd_list_windows(args):
    from .core.windows import list_windows
    windows = list_windows(
        title_filter=args.title,
        process_filter=args.process,
        hwnd_filter=args.hwnd,
        pid_filter=args.pid,
        visible_only=not args.all,
    )
    result = {"success": True, "count": len(windows), "windows": [w.to_dict() for w in windows]}
    print(_to_json(result))


def cmd_list_elements(args):
    from .core.uia import list_elements, is_available, get_engine_name
    if not is_available():
        print(json.dumps({"success": False, "error": "UIA 引擎不可用，请安装: pip install uiautomation"}))
        return
    elements = list_elements(args.hwnd, name_filter=args.name, type_filter=args.type)
    # 检查是否有 error 标记
    if elements and elements[0].get("error"):
        print(json.dumps({"success": False, "error": elements[0]["message"]}))
        return
    result = {"success": True, "engine": get_engine_name(), "count": len(elements), "elements": elements}
    print(_to_json(result))


def cmd_capture(args):
    from .core.capture import capture
    req = CaptureRequest(
        monitor_id=args.monitor,
        region=_parse_region(args.region),
        window_title=args.window,
        window_hwnd=args.hwnd,
        window_pid=args.pid,
        window_process=args.process,
        activate=args.activate,
        output_format="base64" if args.base64 else "file",
    )
    result = capture(req)
    print(_to_json(result))


def cmd_ocr(args):
    from .core.ocr import ocr
    req = OcrRequest(image_path=args.image, region=_parse_region(args.region),
                     language=args.lang or "chi_sim+eng", min_confidence=args.min_conf)
    result = ocr(req)
    print(_to_json(result))


def cmd_find_text(args):
    from .core.finder import find_text
    req = FindTextRequest(text=args.text, region=_parse_region(args.region),
                          exact_match=args.exact, case_sensitive=args.case_sensitive,
                          fuzzy=args.fuzzy, fuzzy_threshold=args.fuzzy_threshold)
    result = find_text(req)
    print(_to_json(result))


def cmd_find_image(args):
    from .core.finder import find_image
    req = FindImageRequest(template_path=args.template, region=_parse_region(args.region), threshold=args.threshold)
    result = find_image(req)
    print(_to_json(result))


def cmd_click_text(args):
    _inject_safety()
    from .core.actions import click_text
    req = ClickTextRequest(text=args.text, region=_parse_region(args.region),
                           exact_match=args.exact, case_sensitive=args.case_sensitive,
                           button=args.button, clicks=2 if args.double else 1,
                           hwnd=args.hwnd, uia_first=not args.no_uia)
    result = click_text(req)
    print(_to_json(result))


def cmd_wait_for_text(args):
    from .core.actions import wait_for_text
    req = WaitForTextRequest(text=args.text, timeout=args.timeout, interval=args.interval,
                             region=_parse_region(args.region), exact_match=args.exact)
    result = wait_for_text(req)
    print(_to_json(result))


def cmd_read_page_text(args):
    from .core.actions import read_visible_text
    req = ReadPageTextRequest(region=_parse_region(args.region),
                              window_title=args.window, language=args.lang or "chi_sim+eng")
    result = read_visible_text(req)
    print(_to_json(result))


def cmd_click(args):
    _inject_safety()
    from .core.input import mouse_click
    req = MouseClickRequest(x=args.x, y=args.y, button=args.button,
                            clicks=2 if args.double else 1,
                            element_index=args.element_index, hwnd=args.hwnd,
                            verify=args.verify)
    result = mouse_click(req)
    print(_to_json(result))


def cmd_move(args):
    _inject_safety()
    from .core.input import mouse_move
    req = MouseMoveRequest(x=args.x, y=args.y, duration=args.duration)
    result = mouse_move(req)
    print(_to_json(result))


def cmd_drag(args):
    _inject_safety()
    from .core.input import mouse_drag
    req = MouseDragRequest(from_x=args.from_x, from_y=args.from_y, to_x=args.to_x, to_y=args.to_y, duration=args.duration)
    result = mouse_drag(req)
    print(_to_json(result))


def cmd_scroll(args):
    _inject_safety()
    from .core.input import mouse_scroll
    req = MouseScrollRequest(clicks=args.clicks)
    result = mouse_scroll(req)
    print(_to_json(result))


def cmd_type(args):
    _inject_safety()
    from .core.input import keyboard_type
    req = KeyboardTypeRequest(text=args.text, interval=args.interval)
    result = keyboard_type(req)
    print(_to_json(result))


def cmd_hotkey(args):
    _inject_safety()
    from .core.input import keyboard_hotkey
    # focus_first: 用当前鼠标位置做焦点点击
    focus_x = args.focus_x
    focus_y = args.focus_y
    if args.focus_first and focus_x is None:
        import pyautogui
        pos = pyautogui.position()
        focus_x, focus_y = pos.x, pos.y
    req = KeyboardHotkeyRequest(keys=args.keys, focus_x=focus_x, focus_y=focus_y,
                                focus_hwnd=args.focus_hwnd,
                                key_delay=args.key_delay)
    result = keyboard_hotkey(req)
    print(_to_json(result))


def cmd_batch(args):
    _inject_safety()
    from .core.actions import execute_batch
    try:
        if args.actions_file:
            actions = json.load(open(args.actions_file, encoding="utf-8"))
        else:
            actions = json.loads(args.actions)
        if isinstance(actions, list):
            req = BatchActionRequest(actions=actions, stop_on_error=not args.continue_on_error)
        elif isinstance(actions, dict) and "actions" in actions:
            req = BatchActionRequest(**actions)
        else:
            print(json.dumps({"success": False, "error": "batch 参数须为动作数组"}))
            sys.exit(1)
    except json.JSONDecodeError as e:
        print(json.dumps({"success": False, "error": f"JSON 解析: {e}"}))
        sys.exit(1)
    result = execute_batch(req)
    print(_to_json(result))


def cmd_status(args):
    safety = get_safety_manager()
    print(_to_json(safety.get_status()))


def cmd_resume(args):
    safety = get_safety_manager()
    ok = safety.resume_control()
    print(json.dumps({"success": ok, "message": "已恢复控制" if ok else "无法恢复（紧急停止状态）"}))


def cmd_reset_emergency(args):
    safety = get_safety_manager()
    safety.reset_emergency()
    print(json.dumps({"success": True, "message": "紧急停止已重置"}))


def cmd_acquire(args):
    safety = get_safety_manager()
    ok = safety.acquire_control()
    print(json.dumps({"success": ok, "message": "已获得控制权" if ok else "无法获得（紧急停止状态）"}))


def cmd_release(args):
    safety = get_safety_manager()
    safety.release_control()
    print(json.dumps({"success": True, "message": "已释放控制权"}))


def cmd_server(args):
    from .server import run_server
    host = args.host or "127.0.0.1"
    port = args.port or 8765
    print(f"启动 HTTP 服务: http://{host}:{port}")
    run_server(host=host, port=port)


# ============================================================
# 主入口
# ============================================================

def main():
    parser = argparse.ArgumentParser(description="Agent ScreenRead v0.3", prog="screenread")
    parser.add_argument("--text-only", action="store_true", help="纯文本模式，输出中省略图片字段")
    subparsers = parser.add_subparsers(dest="command", help="可用命令")

    subparsers.add_parser("doctor", help="环境自检")

    p_lw = subparsers.add_parser("list-windows", help="枚举所有顶层窗口")
    p_lw.add_argument("--title", type=str); p_lw.add_argument("--process", type=str)
    p_lw.add_argument("--hwnd", type=int); p_lw.add_argument("--pid", type=int)
    p_lw.add_argument("--all", action="store_true")

    # -- list-elements (NEW v0.3) --
    p_le = subparsers.add_parser("list-elements", help="读取窗口无障碍树（UIA）")
    p_le.add_argument("--hwnd", type=int, required=True, help="窗口句柄")
    p_le.add_argument("--name", type=str, help="按名称过滤")
    p_le.add_argument("--type", type=str, help="按类型过滤，如 Button/Text/Edit")

    p_cap = subparsers.add_parser("capture", help="截取屏幕")
    p_cap.add_argument("--monitor", type=int); p_cap.add_argument("--region", type=str)
    p_cap.add_argument("--window", type=str); p_cap.add_argument("--hwnd", type=int)
    p_cap.add_argument("--pid", type=int); p_cap.add_argument("--process", type=str)
    p_cap.add_argument("--activate", action="store_true"); p_cap.add_argument("--base64", action="store_true")
    p_cap.add_argument("--text-only", action="store_true", help="纯文本模式，省略 image_path/image_base64")

    p_ocr = subparsers.add_parser("ocr", help="OCR 文字识别")
    p_ocr.add_argument("--region", type=str); p_ocr.add_argument("--image", type=str)
    p_ocr.add_argument("--lang", type=str, default="chi_sim+eng"); p_ocr.add_argument("--min-conf", type=float, default=0.3)
    p_ocr.add_argument("--text-only", action="store_true", help="纯文本模式，省略 image_path")

    p_ft = subparsers.add_parser("find-text", help="按文字查找")
    p_ft.add_argument("text", type=str); p_ft.add_argument("--region", type=str)
    p_ft.add_argument("--exact", action="store_true"); p_ft.add_argument("--case-sensitive", action="store_true")
    p_ft.add_argument("--fuzzy", action="store_true", help="模糊匹配（容错 OCR 错误）")
    p_ft.add_argument("--fuzzy-threshold", type=float, default=0.6)

    p_fi = subparsers.add_parser("find-image", help="按图片模板查找")
    p_fi.add_argument("template", type=str); p_fi.add_argument("--region", type=str)
    p_fi.add_argument("--threshold", type=float, default=0.8)

    p_ct = subparsers.add_parser("click-text", help="找到文字并点击中心")
    p_ct.add_argument("text", type=str); p_ct.add_argument("--region", type=str)
    p_ct.add_argument("--exact", action="store_true"); p_ct.add_argument("--case-sensitive", action="store_true")
    p_ct.add_argument("--button", choices=["left", "right", "middle"], default="left")
    p_ct.add_argument("--double", action="store_true")
    p_ct.add_argument("--hwnd", type=int, help="窗口句柄（用于 UIA 查找）")
    p_ct.add_argument("--no-uia", action="store_true", help="禁用 UIA，仅用 OCR")

    p_wt = subparsers.add_parser("wait-for-text", help="等待文字出现")
    p_wt.add_argument("text", type=str); p_wt.add_argument("--timeout", type=float, default=10.0)
    p_wt.add_argument("--interval", type=float, default=0.5)
    p_wt.add_argument("--region", type=str); p_wt.add_argument("--exact", action="store_true")

    p_rp = subparsers.add_parser("read-page-text", help="读取当前可见文本")
    p_rp.add_argument("--region", type=str); p_rp.add_argument("--window", type=str)
    p_rp.add_argument("--lang", type=str, default="chi_sim+eng")

    p_cl = subparsers.add_parser("click", help="鼠标点击")
    p_cl.add_argument("--x", type=int); p_cl.add_argument("--y", type=int)
    p_cl.add_argument("--button", choices=["left", "right", "middle"], default="left")
    p_cl.add_argument("--double", action="store_true")
    p_cl.add_argument("--element-index", dest="element_index", type=int,
                      help="UIA 元素索引（优先于 --x --y）")
    p_cl.add_argument("--hwnd", type=int, help="窗口句柄（配合 --element-index）")
    p_cl.add_argument("--verify", action="store_true", help="点击后 OCR 验证")

    p_mv = subparsers.add_parser("move", help="移动鼠标")
    p_mv.add_argument("--x", type=int, required=True); p_mv.add_argument("--y", type=int, required=True)
    p_mv.add_argument("--duration", type=float, default=0.5)

    p_dr = subparsers.add_parser("drag", help="鼠标拖拽")
    p_dr.add_argument("--from-x", type=int, required=True); p_dr.add_argument("--from-y", type=int, required=True)
    p_dr.add_argument("--to-x", type=int, required=True); p_dr.add_argument("--to-y", type=int, required=True)
    p_dr.add_argument("--duration", type=float, default=1.0)

    p_sc = subparsers.add_parser("scroll", help="鼠标滚轮")
    p_sc.add_argument("clicks", type=int)

    p_ty = subparsers.add_parser("type", help="键盘输入文本")
    p_ty.add_argument("text", type=str); p_ty.add_argument("--interval", type=float, default=0.05)

    p_hk = subparsers.add_parser("hotkey", help="快捷键")
    p_hk.add_argument("keys", nargs="+")
    p_hk.add_argument("--focus-x", type=int, help="按键前点击的X坐标（获取焦点）")
    p_hk.add_argument("--focus-y", type=int, help="按键前点击的Y坐标（获取焦点）")
    p_hk.add_argument("--focus-first", action="store_true", help="按键前先点击当前鼠标位置")
    p_hk.add_argument("--key-delay", type=float, default=0.05, help="按键间延迟秒数")
    p_hk.add_argument("--focus-hwnd", type=int, help="按键前激活的窗口句柄")

    p_bt = subparsers.add_parser("batch", help="批处理动作序列")
    p_bt.add_argument("actions", type=str, nargs="?", help="JSON 动作数组")
    p_bt.add_argument("--file", dest="actions_file", type=str)
    p_bt.add_argument("--continue-on-error", action="store_true")

    subparsers.add_parser("status", help="查看安全状态")
    subparsers.add_parser("resume", help="恢复控制")
    subparsers.add_parser("reset-emergency", help="重置紧急停止")
    subparsers.add_parser("acquire", help="获取控制权（显式会话）")
    subparsers.add_parser("release", help="释放控制权")

    p_srv = subparsers.add_parser("server", help="启动 HTTP 服务")
    p_srv.add_argument("--host", type=str, default="127.0.0.1"); p_srv.add_argument("--port", type=int, default=8765)

    args = parser.parse_args()

    # 纯文本模式：全局 --text-only 或命令级 --text-only
    if getattr(args, 'text_only', False):
        from .core.config import set_text_only
        set_text_only(True)

    if args.command is None:
        parser.print_help()
        sys.exit(1)

    handlers = {
        "doctor": cmd_doctor, "list-windows": cmd_list_windows,
        "list-elements": cmd_list_elements,
        "capture": cmd_capture, "ocr": cmd_ocr,
        "find-text": cmd_find_text, "find-image": cmd_find_image,
        "click-text": cmd_click_text, "wait-for-text": cmd_wait_for_text,
        "read-page-text": cmd_read_page_text,
        "click": cmd_click, "move": cmd_move, "drag": cmd_drag,
        "scroll": cmd_scroll, "type": cmd_type, "hotkey": cmd_hotkey,
        "batch": cmd_batch,
        "status": cmd_status, "resume": cmd_resume,
        "reset-emergency": cmd_reset_emergency,
        "acquire": cmd_acquire, "release": cmd_release,
        "server": cmd_server,
    }

    handler = handlers.get(args.command)
    if handler:
        handler(args)
    else:
        print(json.dumps({"success": False, "error": f"未知命令: {args.command}"}))
        sys.exit(1)


if __name__ == "__main__":
    main()
