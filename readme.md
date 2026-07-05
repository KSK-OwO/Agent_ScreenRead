# Agent ScreenRead v0.3

**让 AI agent 读取屏幕内容、查找元素、执行键鼠操作的本地工具。**

纯文本 agent 和多模态 agent 均可使用。所有接口输出结构化 JSON，无需直接访问操作系统底层能力。

这段话是人类写的： 这是我用codex写了一天写出来的程序，没什么技术含量，而且OCR识别准确度低的感人。 主要是解决了无障碍树skill没法识别一些东西的问题，并且纯文本更符合中国宝宝体质（指ds模型）。 但正如我前文所说，OCR识别准确度低的感人，所以应用场景也就那样吧。但也不能说完全没用。

---

## 一句话概括

```
screenread doctor          # 环境自检
screenread list-windows    # 看看桌面上有哪些窗口
screenread list-elements --hwnd 123456  # 读窗口无障碍树（UIA）
screenread capture         # 截个图
screenread ocr             # 认一下屏幕上的字
screenread find-text "确定" # 找到"确定"按钮在哪
screenread click-text "提交" # 看到"提交"直接点
screenread click --x 500 --y 300  # 点这里
screenread type "hello"    # 打几个字
screenread hotkey ctrl s   # Ctrl+S (SendInput+扫描码)
screenread click --element-index 12 --hwnd 123456  # UIA直接点
screenread hotkey shift a --focus-x 960 --focus-y 540  # 先点→再按键
screenread status          # 安全状态怎么样
screenread server          # 启动 HTTP 服务
```

所有 `screenread` 命令输出 JSON，agent 直接解析。

> 💡 **纯文本 agent 专属优化**：添加 `--text-only` 参数或设置环境变量 `SCREENREAD_TEXT_ONLY=1`，输出中将自动省略 `image_path`、`image_base64`、`after_screenshot` 等图片字段，节省 token 且不会报错。

---

## 架构一览

```
┌─ Agent (LLM) ─────────────────────────────────────┐
│  CLI: screenread <命令> [参数]     ← JSON 输出     │
│  HTTP: POST http://127.0.0.1:8765/<端点>          │
│  Batch: screenread batch '[{"type":"click-text"...}]' │
└──────────────────────┬───────────────────────────┘
                       │
┌─ ScreenRead ─────────┴───────────────────────────┐
│  capture.py     → mss 截图                        │
│  config.py      → 全局配置（纯文本模式等）         │
│  ocr.py         → Tesseract / RapidOCR            │
│  uia.py          → Windows UI Automation 无障碍树  │
│  finder.py      → 文字查找 / OpenCV 模板匹配       │
│  input.py       → SendInput 键鼠模拟(含扫描码)     │
│  windows.py     → Win32 API 窗口枚举/激活          │
│  safety.py      → pynput 安全监听 + 紧急中断        │
│  actions.py     → click-text / wait-for-text / batch│
│  doctor.py      → 环境自检(含UIA检查)             │
│  schemas/       → Pydantic 统一数据模型             │
└───────────────────────────────────────────────────┘
```

---

## 提供的核心能力

### 1️⃣ 屏幕读取

| 方法 | 命令 |
|------|------|
| 全屏截图 | `screenread capture` |
| 指定区域 | `screenread capture --region 0,0,800,600` |
| 指定窗口(标题) | `screenread capture --window "Chrome"` |
| 指定窗口(进程) | `screenread capture --process chrome.exe --activate` |
| 指定窗口(句柄) | `screenread capture --hwnd 123456` |
| 返回 base64 | `screenread capture --base64` |

返回内容：截图路径/base64、屏幕尺寸、DPI 缩放、截图区域坐标。  
多窗口匹配时返回候选列表 + 遮挡警告。

### 2️⃣ 文字识别 (OCR)

| 方法 | 命令 |
|------|------|
| 全屏 OCR | `screenread ocr` |
| 区域 OCR | `screenread ocr --region 100,200,500,400` |
| 已有截图 OCR | `screenread ocr --image C:\temp\shot.png` |

```json
{
  "text": "全部识别文字",
  "blocks": [
    {"text": "确定", "bbox": [100,200,180,232], "confidence": 0.94}
  ]
}
```

OCR 引擎：优先 Tesseract → 回退 RapidOCR。识别前自动做灰度化+自适应二值化预处理，提升复杂背景识别率。

### 2.5️⃣ 无障碍树读取（UIA）⚠️ v0.3 新增，不依赖 OCR

通过 Windows UI Automation 直接读取窗口内所有 UI 元素：

| 方法 | 命令 |
|------|------|
| 枚举窗口元素 | `screenread list-elements --hwnd 123456` |
| 按名称过滤 | `screenread list-elements --hwnd 123456 --name "确定"` |
| 按类型过滤 | `screenread list-elements --hwnd 123456 --type Button` |

```json
{"index":12, "name":"确定", "type":"Button", "center":{"x":500,"y":300}, ...}
```

UIA 不需要截图也不依赖 OCR，直接拿到每个按钮/文本框/列表项的**名称、类型、坐标**。

### 3️⃣ 查找元素

| 方法 | 命令 |
|------|------|
| 按文字查找 | `screenread find-text "确定" [--exact] [--case-sensitive] [--fuzzy]` |
| 按图片模板 | `screenread find-image C:\icon.png [--threshold 0.85]` |

`--fuzzy` 启用 difflib 模糊匹配，容错 OCR 个别字符错误。
find_image 自动灰度+直方图均衡化 + IoU NMS 去重。
返回文字块和对应的全局屏幕坐标 `bbox: [left, top, right, bottom]`。

### 4️⃣ 高级语义动作（v0.2 新增）

这些是 agent **最应该优先使用**的命令，减少"截图→猜坐标→点击→确认"循环：

| 方法 | 说明 | 命令示例 |
|------|------|----------|
| `click-text` | 找文字并点中心 | `screenread click-text "用量信息"` |
| `wait-for-text` | 等文字出现 | `screenread wait-for-text "加载完成" --timeout 15` |
| `read-page-text` | 一键读当前文本 | `screenread read-page-text` |
| `batch` | 一次执行多个动作 | `screenread batch '[{"type":"click-text","text":"登录"},{"type":"type","text":"admin"}]'` |

### 5️⃣ 键鼠操作

键盘使用 Windows **SendInput API + 硬件扫描码**，兼容 Blender/游戏等自渲染窗口。

| 方法 | 命令 |
|------|------|
| 移动鼠标 | `screenread move --x 500 --y 300` |
| 单击 | `screenread click --x 500 --y 300` |
| UIA 元素点击 | `screenread click --element-index 12 --hwnd 123456` |
| 双击 | `screenread click --x 500 --y 300 --double` |
| 右键 | `screenread click --x 500 --y 300 --button right` |
| 拖拽 | `screenread drag --from-x 100 --from-y 100 --to-x 500 --to-y 400` |
| 滚轮 | `screenread scroll 3` |
| 输入文本 | `screenread type "hello"` |
| 快捷键 | `screenread hotkey ctrl c` |
| 快捷键+焦点 | `screenread hotkey shift a --focus-x 960 --focus-y 540 --key-delay 0.1` |
| 快捷键+窗口激活 | `screenread hotkey shift a --focus-hwnd 123456` |

每个操作结果附带：`actual_position`（实际鼠标位置）、`foreground_window`（当前前台窗口）。

### 6️⃣ 窗口管理（v0.2 新增）

```powershell
# 看看桌面上所有窗口
screenread list-windows

# 按进程名过滤（只找 Chrome）
screenread list-windows --process chrome.exe

# 按标题过滤
screenread list-windows --title "DeepSeek"
```

```json
{
  "count": 3,
  "windows": [
    {"hwnd": 123456, "title": "...", "process_name": "chrome.exe",
     "pid": 1234, "rect": {"left":0,"top":0,"right":1920,"bottom":1080},
     "is_foreground": true, "is_minimized": false}
  ]
}
```

### 7️⃣ 环境自检（v0.2 新增）

```powershell
screenread doctor
```

检查：Python 版本、截图引擎、OCR 引擎（Tesseract/RapidOCR）、OpenCV、键鼠模拟、安全监听、DPI 缩放等 12 项。

### 8️⃣ 安全与紧急中断

| 中断方式 | 操作说明 |
|----------|----------|
| 🔴 Esc × 3 | 1.5 秒内连续按 3 次 Esc |
| 🔴 Pause 键 | 按下键盘 Pause 键 |
| 🟡 鼠标安全角 | 鼠标移到屏幕左上/右上角停留 0.5 秒 |
| 🟢 物理输入优先 | agent 控制时检测到用户操作自动暂停 |

```powershell
screenread status          # 查看状态 (idle/controlling/paused/emergency)
screenread acquire          # 获取控制权（开始会话）
screenread release          # 释放控制权
screenread resume           # 暂停后恢复
screenread reset-emergency  # 紧急停止后重置
```

安全特性：
- 服务只监听 `127.0.0.1`
- 最大连续控制 30 秒，超时自动释放
- 所有操作记录安全日志到临时目录
- 安全角位置可配置（`top-left` / `top-right` / `both`）

---

## 接口形态

### CLI（推荐纯文本 agent 使用）

```powershell
screenread <命令> [参数]
# 所有命令输出 JSON
```

### HTTP API（推荐常驻使用）

```powershell
screenread server
# 启动后监听 http://127.0.0.1:8765
```

### Batch（推荐多步操作）

```powershell
screenread batch '[{"type":"click-text","text":"登录"},{"type":"type","text":"admin"},{"type":"hotkey","keys":["enter"]}]'
```

### 后续规划

- MCP Server 适配层
- Chrome/Edge DOM 读取
- Windows UI Automation 控件树
- 操作前后自动截图对比

---

## 项目结构

```
Agent_ScreenRead/
├── readme.md                  ← 本文件（项目说明）
├── requirements.txt           ← Python 依赖
├── setup.py                   ← pip 安装配置
├── usage.md                   ← 详细使用手册
├── agent_feedback.md          ← 实测反馈与改进记录
├── screenread/
│   ├── __init__.py            ← 版本号 + Python 版本检查
│   ├── cli.py                 ← 命令行入口（22个子命令）
│   ├── server.py              ← FastAPI HTTP 服务
│   ├── core/
│   │   ├── capture.py         ← 屏幕截图（mss）
│   │   ├── config.py          ← 全局配置（纯文本模式等）
│   │   ├── config.py          ← 全局配置（纯文本模式等）
│   │   ├── ocr.py             ← OCR 识别（Tesseract/RapidOCR）
│   │   ├── uia.py             ← UIA 无障碍树（无需OCR/截图）
│   │   ├── finder.py          ← 文字/图片模板查找
│   │   ├── input.py           ← 键鼠模拟（pyautogui）
│   │   ├── windows.py         ← Windows 窗口枚举/激活（Win32 API）
│   │   ├── safety.py          ← 安全监听、紧急中断（pynput）
│   │   ├── actions.py         ← 高级语义动作（click-text/wait-for-text/batch）
│   │   └── doctor.py          ← 环境自检
│   └── schemas/
│       ├── models.py          ← Pydantic 统一数据模型
│       └── __init__.py
└── tests/
    └── test_basic.py          ← 基础功能测试
```

---

## 环境要求

- **Windows 10/11**
- **Python 3.10+**（含 3.13，已验证）

快速安装：

```powershell
pip install -r requirements.txt
pip install -e .
screenread doctor   # 验证环境
```

详细用法见 [`usage.md`](usage.md)。
