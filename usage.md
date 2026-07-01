# Agent ScreenRead 使用手册 v0.3

## 概述

Agent ScreenRead 是一个本地命令行工具，让 AI agent 能够：

- 📷 **看屏幕** — 截屏、识别文字、匹配图片、枚举窗口
- 🖱️ **操作** — 移动/点击鼠标、输入文本、按快捷键
- 🔒 **安全可控** — 用户随时中断、状态可见、日志可查

### 适用场景

| agent 类型 | 推荐方式 | 说明 |
|-----------|---------|------|
| **纯文本 agent** | CLI + `--text-only` | 全部 JSON 输出，自动省略图片字段，省 token 不报错 |
| **多模态 agent** | CLI + base64 | 看图理解布局，用工具获取精确坐标 |
| **常驻 agent** | HTTP API | 减少冷启动开销，长连接复用状态 |
| **复杂任务** | Batch | 一次执行多步操作，减少往返 |

---

## 快速开始

### 环境要求

- **Windows 10/11**
- **Python 3.10+**（含 3.13，已验证）

### 安装

```powershell
# 1. 进入项目目录
cd Agent_ScreenRead

# 2. 安装所有依赖
pip install -r requirements.txt

# 3. （可选）安装 Tesseract OCR 以获得更好中文识别
#    下载: https://github.com/UB-Mannheim/tesseract/wiki
#    安装后确保 tesseract.exe 在 PATH 中

# 4. 安装 screenread 命令
pip install -e .

# 5. 验证环境
screenread doctor
```

`screenread doctor` 会检查 13 项环境指标并给出修复建议：

```
Python 版本      → 3.10+ 推荐
截图 (mss)       → 状态
Tesseract OCR    → 状态（可选）
RapidOCR (备用)  → 状态（纯Python，自动回退）
UIA 无障碍树     → 引擎状态
键鼠控制         → 状态
安全监听         → 状态
DPI 缩放         → 显示当前缩放比例
... 等 13 项
```

---

## 🧵 纯文本模式（Text-Only Mode）

**纯文本 agent 不会因收到图片字段而报错**（`image_base64` 本质是 JSON 内的文本字符串）。但如果想进一步节省 token、减少干扰，可以启用纯文本模式：

### 方式一：CLI 参数
```powershell
# 全局 --text-only（放在命令前面）
screenread --text-only capture
screenread --text-only ocr

# 或命令级 --text-only
screenread capture --text-only
screenread ocr --text-only
```

### 方式二：环境变量
```powershell
$env:SCREENREAD_TEXT_ONLY=1
screenread capture   # 自动省略图片字段
```

### 方式三：HTTP 请求头
```powershell
curl -X POST http://127.0.0.1:8765/capture -H "X-Text-Only: true"
```

### 效果对比
```json
// 正常模式                           // 纯文本模式
{                                     {
  "success": true,                      "success": true,
  "image_path": "C:\\...\\screen.png",  // ← 省略
  "image_base64": "iVBOR...",           // ← 省略
  "screen_width": 1920,                 "screen_width": 1920,
  "region": {...},                      "region": {...},
  "foreground_window": "Chrome"         "foreground_window": "Chrome"
}                                     }
```

被省略的字段：`CaptureResult` → `image_path`, `image_base64`；`ActionResult` → `after_screenshot`。  
所有结构化文本数据（`text`、`blocks`、`bbox`、`confidence` 等）不受影响。

---

## 命令参考（全部 22 个）

### 📋 环境与信息

#### `screenread doctor`
环境自检。检查 Python 版本、截图、OCR、键鼠、安全等 12 项。

#### `screenread list-windows`
枚举所有顶层窗口，返回详细信息。

```powershell
# 全部窗口
screenread list-windows

# 找 Chrome
screenread list-windows --process chrome.exe

# 按标题模糊搜索
screenread list-windows --title "DeepSeek"
```

输出示例：
```json
{
  "count": 1,
  "windows": [{
    "hwnd": 123456,
    "title": "DeepSeek - Google Chrome",
    "class_name": "Chrome_WidgetWin_1",
    "process_name": "chrome.exe",
    "pid": 1234,
    "rect": {"left":0, "top":0, "right":1920, "bottom":1080},
    "width": 1920, "height": 1080,
    "is_visible": true,
    "is_minimized": false,
    "is_foreground": true
  }]
}
```

#### `screenread list-elements` ⚠️ v0.3 新增

通过 Windows UI Automation 直接读取窗口内所有 UI 元素（按钮、文本框、列表项等），
**不依赖截图也不依赖 OCR**。

```powershell
screenread list-elements --hwnd 123456
screenread list-elements --hwnd 123456 --name "确定"
screenread list-elements --hwnd 123456 --type Button
```

输出示例：
```json
{"success":true,"engine":"uiautomation","count":156,
 "elements":[{"index":12,"name":"确定","type":"Button","center":{"x":500,"y":300}}]}
```

> 需要 `pip install uiautomation`（推荐）或 `pip install comtypes`。
>
> ⚠️ **自渲染窗口**：OpenGL/Vulkan/DirectX 窗口（Blender/游戏/3D软件）的 UIA 元素极少（≤10个），
> 返回结果首条会含 `"warning": true` 提示。对此类窗口，UIA 只能读标题栏，操作 3D 视图需用坐标点击 + hotkey。

---

### 📷 截屏

#### `screenread capture`
```powershell
screenread capture                           # 全屏
screenread capture --region 0,0,800,600      # 指定区域
screenread capture --window "Chrome"         # 按标题（多候选返回列表）
screenread capture --process chrome.exe      # 按进程名
screenread capture --hwnd 123456             # 按窗口句柄
screenread capture --pid 1234                # 按进程 PID
screenread capture --process chrome.exe --activate  # 激活窗口再截
screenread capture --base64                  # 返回 base64 编码
screenread capture --text-only               # 纯文本模式，省略图片字段
```

输出：
```json
{
  "success": true,
  "image_path": "C:\\Users\\...\\Temp\\screenread_screenshots\\screen_20260701_120000_000000.png",
  "screen_width": 1920,
  "screen_height": 1080,
  "scale": 1.0,
  "region": {"left": 0, "top": 0, "right": 1920, "bottom": 1080},
  "warning_occlusion": false,
  "foreground_window": "Chrome"
}
```

> ⚠️ `warning_occlusion: true` 表示目标窗口不在前台，截图可能被遮挡。建议使用 `--activate`。

---

### 🔤 OCR 文字识别

#### `screenread ocr`
```powershell
screenread ocr                                    # 全屏 OCR
screenread ocr --region 100,200,800,600            # 区域 OCR
screenread ocr --image C:\temp\screenshot.png      # 已有截图
screenread ocr --lang chi_sim+eng --min-conf 0.5   # 语言 + 置信度
```

输出：
```json
{
  "success": true,
  "text": "完整识别的文本内容...",
  "blocks": [
    {"text": "确定", "bbox": [100, 200, 180, 232], "confidence": 0.94},
    {"text": "取消", "bbox": [200, 200, 280, 232], "confidence": 0.91}
  ]
}
```

> OCR 引擎优先级：Tesseract（需安装）→ RapidOCR（纯 Python，自动回退）。
> 所有截图识别前自动做灰度化+自适应阈值二值化+降噪预处理，提升复杂背景识别率。
> 如果都没有，返回明确的安装指导。

---

### 🔍 查找元素

#### `screenread find-text`
按文字查找屏幕元素，返回坐标。支持模糊匹配容错 OCR 错误。
```powershell
screenread find-text "确定"
screenread find-text "OK" --exact --case-sensitive
screenread find-text "登录" --region 0,0,500,300
screenread find-text "网格" --fuzzy --fuzzy-threshold 0.6    # 模糊匹配
```

#### `screenread find-image`
按图片模板匹配查找（自动灰度化+直方图均衡化+NMS去重）。
```powershell
screenread find-image C:\icons\search.png --threshold 0.85
```

---

### 🎯 高级语义动作（推荐优先使用）

这些命令将"查找→定位→操作"合并为一步，**显著减少 agent 操作步骤**。

#### `screenread click-text` ⭐⭐
找到文字并自动点击其中心点。

```powershell
screenread click-text "用量信息"
screenread click-text "确定" --region 0,0,800,600
screenread click-text "OK" --exact --button right
screenread click-text "提交" --double
```

一步替代传统三步：
```
❌ screenread find-text "用量信息" → 解析 JSON → click --x ... --y ...
✅ screenread click-text "用量信息"     ← 一步到位
```

#### `screenread wait-for-text` ⭐
等待屏幕上出现指定文字（轮询模式）。

```powershell
screenread wait-for-text "加载完成" --timeout 15 --interval 0.5
```

返回找到的文字块和耗时。

#### `screenread read-page-text` ⭐
一键读取当前屏幕/窗口的可见文本。

```powershell
screenread read-page-text
screenread read-page-text --region 0,0,800,600
screenread read-page-text --window "Chrome" --lang eng
```

等价于 `capture` + `ocr` 两步，简化 agent 调用。

#### `screenread batch` ⭐⭐
一次执行多个动作，避免每次 CLI 冷启动开销。

```powershell
# 方式1: 命令行 JSON 字符串
screenread batch '[{"type":"click-text","text":"登录"},{"type":"type","text":"admin"},{"type":"hotkey","keys":["enter"]}]'

# 方式2: 从 JSON 文件读取
screenread batch --file actions.json --continue-on-error
```

支持的 batch 动作类型：

| type | 参数 | 说明 |
|------|------|------|
| `click-text` | text, region, exact, button | 找文字并点击 |
| `click` | x, y, button, double | 鼠标点击 |
| `move` | x, y, duration | 鼠标移动 |
| `hotkey` | keys | 快捷键 |
| `scroll` | clicks | 滚轮 |
| `type` | text, interval | 输入文本 |
| `sleep` | seconds | 等待 |

---

### 🖱️ 鼠标操作

```powershell
screenread move --x 500 --y 300                     # 移动
screenread click --x 500 --y 300                    # 单击
screenread click --x 500 --y 300 --double           # 双击
screenread click --x 500 --y 300 --button right     # 右键
screenread click --element-index 12 --hwnd 123456   # UIA 元素直点（不截图）
screenread click --x 500 --y 300 --verify           # 点击后 OCR 验证
screenread drag --from-x 100 --from-y 100 --to-x 500 --to-y 400  # 拖拽
screenread scroll 3                                  # 向上滚 3 格
screenread scroll -5                                 # 向下滚 5 格
```

每个操作结果附带操作后信息：
```json
{
  "success": true,
  "message": "鼠标left键点击",
  "actual_position": {"x": 500, "y": 300},
  "foreground_window": "Chrome"
}
```

---

### ⌨️ 键盘操作

```powershell
screenread type "hello world"                # 输入文本
screenread type "hello" --interval 0.1       # 慢速输入
screenread hotkey ctrl c                     # 复制
screenread hotkey alt tab                    # 切换窗口
screenread hotkey ctrl shift s               # 另存为
screenread hotkey enter                      # 按回车

# v0.3 新增：按键前先点击获取焦点（解决 Blender 等自渲染窗口的焦点问题）
screenread hotkey shift a --focus-x 960 --focus-y 540
screenread hotkey shift a --focus-first       # 点击当前鼠标位置再发按键
screenread hotkey shift a --focus-hwnd 123456 # SetForegroundWindow 激活 → 再按键
screenread hotkey ctrl z --key-delay 0.1     # 加大按键间隔
```

> ⚠️ **焦点问题**：OpenGL/Vulkan 自渲染窗口 (如 Blender、游戏) 需要先 `click` 到工作区再 `hotkey`。用 `--focus-x/--focus-y` 或 `--focus-first`。
>
> 💡 键盘使用 Windows **SendInput API + 硬件扫描码** (`MapVirtualKey`)，兼容 GHOST/GLFW 等底层窗口系统。

---

### 🔒 安全控制

```powershell
screenread status              # 查看当前安全状态
screenread acquire             # 获取控制权，开始会话
screenread release             # 释放控制权
screenread resume              # 暂停后恢复
screenread reset-emergency     # 紧急停止后重置
```

---

## HTTP API

启动常驻服务：

```powershell
screenread server
# 默认 http://127.0.0.1:8765
screenread server --port 9999
```

### API 端点一览

| 分类 | 端点 | 方法 |
|------|------|------|
| **诊断** | `/doctor` | GET |
| **窗口** | `/list_windows` | POST |
| **截图** | `/capture` | POST |
| **OCR** | `/ocr` | POST |
| **查找** | `/find_text` | POST |
| **查找** | `/find_image` | POST |
| **高级** | `/click_text` | POST |
| **高级** | `/wait_for_text` | POST |
| **高级** | `/read_page_text` | POST |
| **批量** | `/batch` | POST |
| **鼠标** | `/mouse/move` | POST |
| **鼠标** | `/mouse/click` | POST |
| **鼠标** | `/mouse/drag` | POST |
| **鼠标** | `/mouse/scroll` | POST |
| **键盘** | `/keyboard/type` | POST |
| **键盘** | `/keyboard/hotkey` | POST |
| **安全** | `/status` | GET |
| **安全** | `/acquire_control` | POST |
| **安全** | `/release_control` | POST |
| **安全** | `/resume` | POST |
| **安全** | `/reset_emergency` | POST |

所有请求体使用 JSON，格式见 `screenread/schemas/models.py`。

---

## 安全机制

### 紧急中断方式

| 方式 | 操作 | 说明 |
|------|------|------|
| **Esc × 3** | 1.5 秒内连续按 3 次 Esc | 最推荐的热键方式 |
| **Pause 键** | 按下 Pause/Break 键 | 一次即可触发 |
| **鼠标安全角** | 移到屏幕左上/右上角停留 0.5 秒 | 手不离开鼠标 |
| **物理输入优先** | agent 控制时用户动鼠标或键盘 | 自动暂停，无需按键 |

### 安全状态说明

| 状态 | 含义 | 能否操作 |
|------|------|----------|
| `idle` | 空闲 | ✅ 可 acquire |
| `controlling` | agent 正在控制 | ✅ 可操作键鼠 |
| `paused_by_user` | 用户操作导致暂停 | ❌ 需 resume |
| `emergency_stopped` | 紧急停止 | ❌ 需 reset-emergency |

### 安全特性

- 🔒 服务只监听 `127.0.0.1`，不暴露到网络
- ⏱️ 最大连续控制 30 秒，超时自动释放
- 🧹 紧急停止后清空所有排队动作
- 📝 所有操作记录安全日志（`%TEMP%\screenread_safety.log`）
- ⚙️ 安全角可配置位置（`top-left` / `top-right` / `both`）

---

## 典型工作流

### 场景：打开 Chrome 标签页读取 DeepSeek 用量

**旧方式（v0.1，约 15+ 步）：**
```
capture → ocr → find-text → click → capture → ... 循环
```

**新方式（v0.2，约 5 步）：**
```powershell
# 1. 找 Chrome 窗口
screenread list-windows --process chrome.exe

# 2. 激活并截图
screenread capture --hwnd 123456 --activate

# 3. 在页面找"用量信息"并直接点击
screenread click-text "用量信息"

# 4. 等待数据加载
screenread wait-for-text "模型用量" --timeout 15

# 5. 读取页面文本
screenread read-page-text
```

### 场景：登录流程

```powershell
# 使用 batch 一次性完成
screenread batch '[
  {"type":"click-text","text":"登录"},
  {"type":"type","text":"my_username"},
  {"type":"hotkey","keys":["tab"]},
  {"type":"type","text":"my_password"},
  {"type":"hotkey","keys":["enter"]},
  {"type":"wait-for-text","text":"欢迎回来","timeout":10}
]'
```

---

## 数据格式

所有坐标使用**全局屏幕坐标系**：

| 字段 | 格式 | 示例 |
|------|------|------|
| `x, y` | 点坐标 | `500, 300` |
| `bbox` | `[left, top, right, bottom]` | `[100, 200, 180, 232]` |
| `center` | 自动计算 | `(left+right)//2, (top+bottom)//2` |

> ⚠️ **坐标语义**：所有 `click --x --y`、`move --x --y` 使用**屏幕绝对坐标**。
> `capture --hwnd` 返回的 `region`、`list-windows` 返回的 `rect`、
> `list-elements` 返回的 `center`，均为屏幕绝对坐标，可直接用于 click。
> **不是窗口内相对坐标**——不需要手动加窗口偏移。

完整模型定义见 `screenread/schemas/models.py`。

---

## 依赖说明

| 包 | 用途 | 必需 | 安装方式 |
|----|------|------|----------|
| `mss` | 屏幕截图 | ✅ | `pip install mss` |
| `Pillow` | 图像处理 | ✅ | `pip install Pillow` |
| `pyautogui` | 键鼠模拟 | ✅ | `pip install pyautogui` |
| `pynput` | 安全监听 | ✅ | `pip install pynput` |
| `pydantic` | 数据模型 | ✅ | `pip install pydantic` |
| `opencv-python` | 图片模板匹配 | ✅ | `pip install opencv-python` |
| `pytesseract` | OCR（推荐） | ❌ | + 安装 Tesseract |
| `rapidocr-onnxruntime` | OCR 备用 | ❌ | 纯Python引擎 |
| `fastapi` + `uvicorn` | HTTP 服务 | ❌ | `pip install fastapi uvicorn` |

---

## 常见问题

### OCR 识别失败？

```powershell
screenread doctor
# 查看 OCR 引擎状态
```

修复方案：
- **方案 A**（推荐）：安装 Tesseract https://github.com/UB-Mannheim/tesseract/wiki
- **方案 B**（纯 Python）：`pip install rapidocr-onnxruntime`

### 截图截到了错误的窗口？

```powershell
# 先用 list-windows 找到正确的窗口句柄
screenread list-windows --process chrome.exe

# 用 hwnd 精确截图，并激活
screenread capture --hwnd 123456 --activate
```

### agent 控制被暂停了？

```powershell
screenread status        # 查看状态
screenread resume        # 恢复控制
# 如果是 emergency_stopped，先执行:
screenread reset-emergency
```

---

## 项目结构

```
Agent_ScreenRead/
├── readme.md                  # 项目说明
├── requirements.txt           # Python 依赖
├── setup.py                   # pip 安装配置
├── usage.md                   # 本使用手册
├── agent_feedback.md          # 实测反馈与改进记录
├── screenread/
│   ├── __init__.py            # 版本号 + Python 检查
│   ├── cli.py                 # 22 个 CLI 子命令
│   ├── server.py              # FastAPI HTTP 服务
│   ├── core/
│   │   ├── capture.py         # 截图
│   │   ├── config.py          # 全局配置
│   │   ├── ocr.py             # OCR
│   │   ├── uia.py             # UIA 无障碍树
│   │   ├── finder.py          # 查找
│   │   ├── input.py           # 键鼠
│   │   ├── windows.py         # 窗口枚举
│   │   ├── safety.py          # 安全/中断
│   │   ├── actions.py         # 高级语义动作
│   │   └── doctor.py          # 环境自检
│   └── schemas/
│       ├── models.py          # 数据模型
│       └── __init__.py
└── tests/
    └── test_basic.py
```
