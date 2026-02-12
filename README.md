# WeChat Desktop Chat Archive

macOS 上的微信桌面版聊天记录自动归档工具。通过屏幕 OCR 识别提取聊天列表和消息内容，保存到本地 SQLite 数据库，支持导出为 TXT / JSON / CSV。

## 工作原理

1. 通过 macOS Accessibility API 定位微信窗口
2. 截取侧边栏/聊天区域截图
3. 使用 Apple Vision 框架进行 OCR 文字识别（Swift 编译的本地二进制）
4. 自动滚动翻页，提取完整聊天列表和消息历史
5. 去重后存入 SQLite 数据库

## 系统要求

- **macOS 12 (Monterey)** 或更高版本
- **Python 3.9+**
- **Xcode Command Line Tools**（编译 Swift OCR 组件）
- **微信桌面版**（WeChat for Mac）

## 安装

### 1. 克隆仓库

```bash
git clone https://github.com/netmsglog/wechat.git
cd wechat
```

### 2. 运行安装脚本

```bash
chmod +x setup.sh
./setup.sh
```

脚本会自动完成：
- 检查 Python 3
- 安装 Python 依赖（`pyautogui`, `pyperclip`）
- 编译 Swift OCR 二进制（`ocr_helper_bin`）
- 创建数据目录

### 手动安装（如脚本失败）

```bash
# 安装 Python 依赖
pip3 install -r requirements.txt

# 编译 OCR 组件
swiftc -O -o ocr_helper_bin ocr_helper.swift

# 创建数据目录
mkdir -p data/screenshots
```

### 3. 授权系统权限

打开 **系统设置 > 隐私与安全性**，为你的终端应用（Terminal / iTerm2）授予：

- **屏幕录制** — 截图需要
- **辅助功能** — 模拟鼠标点击和滚动需要

## 使用方法

### 第一步：校准屏幕区域

打开微信桌面版并登录，确保微信窗口可见，然后运行：

```bash
python3 main.py calibrate
```

按提示框选侧边栏和聊天区域。校准结果保存在 `data/calibration.json`，只需做一次（窗口大小改变后需重新校准）。

### 第二步：提取聊天列表

```bash
python3 main.py chatlist
```

自动滚动微信侧边栏，OCR 识别所有聊天名称并去重。

选项：
- `--max-scrolls N` — 最大滚动次数（默认 20）

### 第三步：提取聊天消息

提取单个聊天的消息：

```bash
python3 main.py messages "张三"
```

提取完成后自动导出为 `data/<聊天名>_messages.txt`。

提取所有聊天的消息：

```bash
python3 main.py messages --all
```

选项：
- `--max-scrolls N` — 每个聊天最大翻页次数（默认 20）

### 导出消息

```bash
# 导出为纯文本（默认）
python3 main.py export "张三"

# 导出为 JSON
python3 main.py export "张三" -f json -o messages.json

# 导出为 CSV
python3 main.py export "张三" -f csv -o messages.csv

# 不指定聊天名则列出所有可导出的聊天
python3 main.py export
```

### 其他命令

```bash
# 增量更新（只提取新消息）
python3 main.py update

# 定时自动更新（每 30 分钟）
python3 main.py schedule --interval 30

# 查看数据库统计
python3 main.py stats

# 显示详细日志
python3 main.py -v chatlist
```

## 项目结构

```
wechat/
├── main.py                  # CLI 入口
├── config.py                # 配置常量
├── setup.sh                 # 安装脚本
├── ocr_helper.swift         # Apple Vision OCR 组件源码
├── requirements.txt         # Python 依赖
├── core/
│   ├── window_control.py    # 微信窗口定位与校准
│   ├── screenshot.py        # 屏幕截图
│   ├── ocr_engine.py        # OCR 引擎封装
│   ├── mouse_keyboard.py    # 鼠标键盘模拟
│   └── clipboard.py         # 剪贴板操作
├── extractors/
│   ├── chat_list.py         # 聊天列表提取与去重
│   ├── message_history.py   # 消息历史提取（含翻页）
│   └── message_parser.py    # OCR 结果解析为结构化消息
├── storage/
│   ├── database.py          # SQLite 数据库操作
│   └── models.py            # 数据模型
├── utils/
│   ├── text_processing.py   # 文本清洗与去重
│   └── retry.py             # 重试工具
├── scheduler/
│   └── runner.py            # 定时任务
└── data/                    # 运行时数据（不提交到 Git）
    ├── calibration.json
    ├── wechat_archive.db
    └── screenshots/
```

## 注意事项

- 运行时请勿遮挡微信窗口，工具需要截取屏幕内容
- 首次使用务必先运行 `calibrate`，否则区域定位会出错
- 微信聊天记录是动态加载的，`--max-scrolls` 控制向上翻页次数，避免无限滚动
- 所有数据保存在本地 `data/` 目录，不会上传到任何服务器
- 仅支持 macOS，依赖 Apple Vision 框架进行 OCR

## License

MIT
