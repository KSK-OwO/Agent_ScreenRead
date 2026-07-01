"""
Windows UI Automation (UIA) 无障碍树读取模块。

无需 OCR 即可获取窗口内所有 UI 元素（类型/名称/坐标）。
引擎优先级: uiautomation → comtypes → 无(返回安装指引)
"""

from dataclasses import dataclass, field
from typing import Optional

CONTROL_TYPE_NAMES = {
    50000:"Button",50001:"Calendar",50002:"CheckBox",50003:"ComboBox",
    50004:"Edit",50005:"Hyperlink",50006:"Image",50007:"ListItem",
    50008:"List",50009:"Menu",50010:"MenuBar",50011:"MenuItem",
    50012:"ProgressBar",50013:"RadioButton",50014:"ScrollBar",
    50015:"Slider",50016:"Spinner",50017:"StatusBar",50018:"Tab",
    50019:"TabItem",50020:"Text",50021:"ToolBar",50022:"ToolTip",
    50023:"Tree",50024:"TreeItem",50025:"Custom",50026:"Group",
    50027:"Thumb",50028:"DataGrid",50029:"DataItem",50030:"Document",
    50031:"SplitButton",50032:"Window",50033:"Pane",50034:"Header",
    50035:"HeaderItem",50036:"Table",50037:"TitleBar",50038:"Separator",
    50039:"SemanticZoom",50040:"AppBar",
}

def _tname(tid): return CONTROL_TYPE_NAMES.get(tid, f"Unknown({tid})")

@dataclass
class UIAElement:
    index: int; name: str; control_type: str; control_type_id: int
    rect: Optional[dict]; is_enabled: bool; is_offscreen: bool; depth: int
    children: list["UIAElement"] = field(default_factory=list)

    def to_dict(self):
        c = None
        if self.rect:
            c = {"x":(self.rect["left"]+self.rect["right"])//2, "y":(self.rect["top"]+self.rect["bottom"])//2}
        return {"index":self.index,"name":self.name,"type":self.control_type,
                "type_id":self.control_type_id,"rect":self.rect,"center":c,
                "is_enabled":self.is_enabled,"is_offscreen":self.is_offscreen,
                "depth":self.depth,
                "children":[ch.to_dict() for ch in self.children]}

    def flatten(self):
        r=[self.to_dict()]
        for ch in self.children:
            r.extend(UIAElement(ch.index,ch.name,ch.control_type,ch.control_type_id,
                ch.rect,ch.is_enabled,ch.is_offscreen,ch.depth,ch.children).flatten())
        return r

def _uiautomation_engine(hwnd):
    import uiautomation as uia
    ctrl=uia.ControlFromHandle(hwnd)
    if not ctrl: return []
    idx=[0]
    def w(c,d):
        i=idx[0];idx[0]+=1
        try:
            n=c.Name or ""
        except Exception:
            n = ""
        try:
            tid=c.ControlType
        except Exception:
            tid = 0
        try:r=c.BoundingRectangle;rect={"left":r.left,"top":r.top,"right":r.right,"bottom":r.bottom}
        except:rect=None
        try:
            en=bool(c.IsEnabled)
        except Exception:
            en = True
        try:
            off=bool(c.IsOffscreen)
        except Exception:
            off = False
        ch=[]
        try:
            for cc in c.GetChildren():ch.append(w(cc,d+1))
        except:pass
        return UIAElement(i,n,_tname(tid),tid,rect,en,off,d,ch)
    return [w(ctrl,0)]

def _comtypes_engine(hwnd):
    import comtypes.client
    from comtypes.gen.UIAutomationClient import IUIAutomation, TreeScope_Children
    uia=comtypes.client.CreateObject("{FF48DBA4-60EF-4201-AA87-54103EEF594E}",interface=IUIAutomation)
    el=uia.ElementFromHandle(hwnd)
    if not el: return []
    tc=uia.CreateTrueCondition(); idx=[0]
    def w(e,d):
        i=idx[0];idx[0]+=1
        try:
            n=e.CurrentName or ""
        except Exception:
            n = ""
        try:
            tid=e.CurrentControlType
        except Exception:
            tid = 0
        try:r=e.CurrentBoundingRectangle;rect={"left":r.left,"top":r.top,"right":r.right,"bottom":r.bottom}
        except:rect=None
        try:
            en=bool(e.CurrentIsEnabled)
        except Exception:
            en = True
        try:
            off=bool(e.CurrentIsOffscreen)
        except Exception:
            off = False
        ch=[]
        try:
            arr=e.FindAll(TreeScope_Children,tc)
            for ci in range(arr.Length):ch.append(w(arr.GetElement(ci),d+1))
        except:pass
        return UIAElement(i,n,_tname(tid),tid,rect,en,off,d,ch)
    return [w(el,0)]

_eng=None;_eng_name=None

def _detect():
    global _eng,_eng_name
    if _eng is not None: return
    try:import uiautomation as _;_eng=_uiautomation_engine;_eng_name="uiautomation";return
    except:pass
    try:import comtypes.client as _;_eng=_comtypes_engine;_eng_name="comtypes";return
    except:pass

def is_available():
    _detect();return _eng is not None

def get_engine_name():
    _detect();return _eng_name

SELF_RENDERED_THRESHOLD = 15  # <= 此数量判定为自渲染窗口（可调）

def list_elements(hwnd:int,name_filter:Optional[str]=None,type_filter:Optional[str]=None)->list[dict]:
    _detect()
    if _eng is None:
        return [{"error":True,"message":"UIA 引擎不可用。安装: pip install uiautomation (推荐) 或 pip install comtypes"}]
    try:tree=_eng(hwnd)
    except Exception as e:return [{"error":True,"message":f"UIA 枚举失败: {e}"}]
    if not tree:return []
    flat=tree[0].flatten()
    # 自渲染窗口检测：元素极少说明窗口内部由OpenGL/Vulkan自绘
    if len(flat) <= SELF_RENDERED_THRESHOLD:
        flat.insert(0,{"warning":True,"message":(
            f"UIA 仅返回 {len(flat)} 个元素，窗口可能是自渲染窗口"
            "(OpenGL/Vulkan/DirectX)。UIA 在此类窗口中能力有限，"
            "建议使用坐标点击 + hotkey 操作或 OCR 识别。"
        )})
    if name_filter:
        nf=name_filter.lower();flat=[e for e in flat if nf in (e.get("name")or"").lower()]
    if type_filter:
        tf=type_filter.lower();flat=[e for e in flat if tf==(e.get("type")or"").lower()]
    return flat

def get_element_by_index(hwnd:int,index:int)->Optional[dict]:
    for e in list_elements(hwnd):
        if e.get("index")==index:return e
    return None

def get_center(hwnd:int,index:int)->Optional[tuple]:
    el=get_element_by_index(hwnd,index)
    if el and el.get("center"):return el["center"]["x"],el["center"]["y"]
    return None
