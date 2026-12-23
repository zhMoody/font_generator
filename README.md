# VLW 字库生成器

为 **TFT_eSPI** 生成中文字库（平滑字体 Smooth Font）的桌面 GUI 工具。支持 **VLW v11 格式**、中英文混排、Segoe MDL2 图标与浅/深双主题界面。

---

## 功能

- ✅ **跨平台系统字体扫描** — 自动扫描 Windows / macOS / Linux 已安装字体（含 Windows 注册表过滤与符号链接去重），支持关键词搜索与滚动选择
- ✅ **可选手动字体文件** — 支持浏览或直接编辑 `.ttf` / `.ttc` / `.otf` 路径，实时同步预览
- ✅ **完整 MDL2 图标库** — 1386 个 Segoe MDL2 Assets 图标，自适应多列虚拟卡片网格 + 实时预览与已选筛选
- ✅ **间距/基线微调** — `x_adv_offset` 和 `dy_offset` 可微调字符间距和基线位置
- ✅ **独立图标字号** — 图标可使用与文本不同的字号，混排自动合并字形高度指标
- ✅ **暗屏预览 + 安全输出 `.h` + `.vlw`** — 生成前支持暗屏预览（自动标注缩放比例），生成时先校验 VLW v11 二进制结构再原子写盘，支持中途取消防损坏

---

## 启动

```bash
# 安装依赖
pip install -r requirements.txt

# 在仓库根目录启动 GUI（兼容任意目录名，如源码压缩包解压目录）
python setup_ui.py

# 或在仓库父目录以包方式启动
python -m font_generator
```

---

## 项目结构

```
font_generator/
  setup_ui.py              — 独立启动入口与 PyInstaller 打包入口
  __init__.py              — 包初始化，对外公开导出核心 API 与内置字库数据
  __main__.py              — python -m font_generator 入口（启动 GUI）
  core/                    — 纯后端核心与字库数据（零 GUI 依赖）
    __init__.py            — 聚合导出核心常用符号
    generator.py           — 核心字库生成与参数校验（generate_font, make_bitmap, find_font）
    vlw_codec.py           — VLW v11 格式编解码、头文件输出与字形校验（build_vlw）
    font_utils.py          — 跨平台系统字体扫描与中文字体置顶排序
    icons_data.py          — 1386 个 MDL2 图标 + 默认中文字符 + 符号表
  ui/                      — GUI 主窗口、任务、面板、主题与预览
    __init__.py            — 导出 FontGeneratorApp
    app.py                 — FontGeneratorApp（CustomTkinter 主窗口）
    tasks.py               — 参数解析校验、后台字体扫描与字库生成线程
    panels.py              — 左栏生成设置与底部运行状态条
    workspace.py           — 顶栏与右栏工作区（图标库 / 字符集 / 深墨终端日志）
    theme.py               — 暖纸 / 深墨主题配色与跨平台字体缓存
    preview.py             — 深墨暗屏字库预览弹窗
    widgets/               — 自定义交互控件
      __init__.py          — 导出 SearchableFontPicker, VirtualIconList
      font_picker.py       — 可搜索可滚动的系统字体选择弹窗
      icon_list.py         — VirtualIconList 虚拟卡片网格图标选择器
      icon_grid_canvas.py  — 自适应多列虚拟图标网格画布
      icon_grid_draw.py    — Canvas 圆角卡片绘制与 LRU 位图缓存
  tests/                   — 单元测试（unittest）
    test_core.py           — 核心生成、渲染、过滤、取消与原子写盘测试
    test_vlw_codec.py      — VLW v11 编解码与格式校验全分支测试
    test_font_utils.py     — 跨平台字体扫描、注册表过滤与去重测试
    test_icons_data.py     — MDL2 图标与内置汉字/符号数据测试
    test_icon_grid_draw.py — 虚拟网格布局与图标位图缓存测试
```

---

## GUI 使用指南

### 基本设置

| 控件 | 说明 |
|------|------|
| 文件名 | 输出文件基础名（需为合法 C 标识符，自动拼接字号后缀如 `myfont_16`） |
| 字号 (px) | 字库像素大小（`8~128`），常见值 14/16/24/32 |
| 系统字体 | 点击打开可搜索可滚动的系统字体列表 |
| 文本字体文件 | 手动浏览选择 `.ttf` / `.ttc` / `.otf` |
| 图标字体 | 选择 MDL2 字体文件（Windows 自动检测 `segmdl2.ttf`） |
| 输出目录 | 生成文件的保存位置，支持浏览与打开目录 |

### 字符策略

| 选项 | 说明 |
|------|------|
| 模式切换 | `文本＋图标` / `仅文本` / `仅图标` |
| 包含 ASCII | 包含英文字母、数字、常见符号（32–126） |
| 间距 | `x_adv_offset` 偏移量（`-64~64`，正数增大字距） |
| 基线 | `dy_offset` 偏移量（`-64~64`，正数上移字形） |
| 图标字号 | 图标独立字号（`0` 表示沿用上方文本字号，否则 `8~128`） |

### 图标库与字符集

- **图标库**：支持按名称或 `U+` 码位搜索、点击卡片多选、一键切换「已选」筛选。
- **字符集**：自定义汉字与标点符号两个文本框会自动过滤控制字符并合并去重。

---

## 在 Arduino 中使用

```cpp
#include <TFT_eSPI.h>

#include "myfont_16.h"   // 生成的字库头文件（文件名自动带字号后缀）

TFT_eSPI tft = TFT_eSPI();

void setup() {
  tft.init();
  tft.setRotation(1);
  tft.fillScreen(TFT_BLACK);

  // 加载字库
  tft.loadFont(myfont_16);

  // 显示中文
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.setCursor(20, 50);
  tft.println("你好世界");

  // 显示图标
  tft.drawGlyph(0xE701);  // WiFi 图标（0xE702 为 Bluetooth）

  // 释放字库
  tft.unloadFont();
}
```

---

## 测试与打包

### 运行单元测试

```bash
python -m unittest discover -s tests -v
```

### 语法检查

```bash
python -m py_compile __init__.py __main__.py setup_ui.py core/*.py ui/*.py ui/widgets/*.py tests/*.py
```

### PyInstaller 打包

```bash
python -m PyInstaller --onefile --windowed --paths .. --collect-data customtkinter --name "vlw-font-generator" setup_ui.py
```

---

## 常见问题

**Q: 编译报错 `font14.h: No such file or directory`**
A: 子文件夹中的 `.ino` 文件需要用相对路径引用上级目录的字库：
```cpp
#include "../font14.h"
```

**Q: 字库文件太大**
A: 只生成需要的字符。在「字符集」Tab 中删除不需要的汉字/符号可大幅减小体积。

**Q: 字符渲染位置偏移**
A: 调整 **间距**（`x_adv_offset`）和 **基线**（`dy_offset`）微调。
