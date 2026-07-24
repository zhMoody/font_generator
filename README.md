# VLW 字库生成器

为 **TFT_eSPI** 生成中文字库（平滑字体 Smooth Font）的 GUI 工具。支持 **VLW 格式**、中英文混排、MDL2 图标。

---

## 功能

- ✅ **系统字体扫描** — 自动检测 Windows 已安装字体，下拉列表选择
- ✅ **可选手动字体文件** — 也支持浏览选择 `.ttf` / `.ttc` / `.otf`
- ✅ **完整 MDL2 图标库** — 1382 个 Segoe MDL2 Assets 图标，带 glyph 预览
- ✅ **虚拟列表** — 只渲染可见行，支持搜索过滤，流畅不卡
- ✅ **高度自定义** — 字号、自定义文字、ASCII/标点开关、仅图标模式
- ✅ **间距/基线微调** — `x_adv_offset` 和 `dy_offset` 可微调字符间距和基线位置
- ✅ **独立图标字号** — 图标可使用与文本不同的字号
- ✅ **输出 `.h` + `.vlw`** — 可直接 `#include` 到 Arduino 项目

---

## 启动

### 图形界面

```bash
python -m font_generator
python font_generator_gui.py       # 兼容旧入口
```

### 命令行（直接生成）

```bash
# 16px 字库，含中文 + ASCII + MDL2 图标
python -m font_generator.core --size 16 --output myfont

# 32px 仅中文（无图标）
python -m font_generator.core --size 32 --output font32 --no-icons

# 仅生成图标字库
python -m font_generator.core --size 16 --output icons16 --icons-only
```

---

## 包结构

```
font_generator/
  __init__.py       — 包初始化，导出 core + icons_data
  __main__.py       — python -m font_generator 入口（启动 GUI）
  core.py           — 核心生成逻辑（generate_font, build_vlw, make_bitmap）
  gui.py            — FontGeneratorApp Tkinter 图形界面
  icon_list.py      — VirtualIconList 虚拟列表控件（MDL2 图标选择）
  icons_data.py     — 1382 个 MDL2 图标 + 默认中文字符 + 符号表
  font_utils.py     — 系统字体扫描工具
  preview.py        — 字体预览窗口
```

---

## GUI 使用指南

### 基本设置

| 控件 | 说明 |
|------|------|
| 输出文件名 | 生成的 `.h` / `.vlw` 文件名（不含扩展名） |
| 字号 (px) | 字库像素大小，常见值 14/16/24/32 |
| 文本字体 | 下拉框选择系统字体，或手动浏览字体文件 |
| 图标字体 | 选择 MDL2 字体文件（如 `segmdl2.ttf`） |
| 输出目录 | 生成文件的保存位置，默认当前目录 |

### 选项

| 选项 | 说明 |
|------|------|
| ASCII | 包含英文字母、数字、常见符号（32-126） |
| 仅图标 | 只生成图标字库，不含文本字符 |
| 无图标 | 只生成文本字库，不含图标 |
| 间距 | x_advance 偏移量（正数增大字距） |
| 基线 | dY 偏移量（正数下移基线） |
| 图标字号 | 图标使用独立的字号（0 表示与文本相同） |

### 图标选择

右侧面板可浏览和搜索 1382 个 MDL2 图标：

- **点击行** — 切换选中/取消
- **搜索框** — 按图标名称或 Unicode 码位搜索
- **🛒 已选 N** — 查看已勾选的图标列表

### 自定义文字

- **自定义汉字/文字** — 填写需要包含的中文字符
- **符号/标点** — 填写符号、标点等特殊字符
- 两框内容会合并去重
- ASCII 选项自动添加英文字母/数字

---

## 生成流程

1. 选择字体文件（或从系统列表选择）
2. 设定字号和输出文件名
3. 填写自定义文字（预填了常用中文字符 + 标点）
4. 选择需要的 MDL2 图标（可选）
5. 点击 **🚀 生成字库**
6. 在输出目录获取 `.h` 和 `.vlw` 文件

---

## 在 Arduino 中使用

```cpp
#include <TFT_eSPI.h>

#include "myfont.h"     // 生成的字库头文件

TFT_eSPI tft = TFT_eSPI();

void setup() {
  tft.init();
  tft.setRotation(1);
  tft.fillScreen(TFT_BLACK);

  // 加载字库
  tft.loadFont(myfont);

  // 显示中文
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.setCursor(20, 50);
  tft.println("你好世界");

  // 显示图标
  tft.drawGlyph(0xE702);  // WiFi 图标

  // 释放字库
  tft.unloadFont();
}
```

---

## 关键参数说明

| 参数 | 值 | 说明 |
|------|-----|------|
| `anchor='ls'` | Pillow 基线定位 | 否则渲染位置错乱 |
| `x_advance` | `font.getlength(char) + 1` | 字符前进宽度，影响字距 |
| VLW 记录顺序 | `unicode → Height → Width` | 不是 Width→Height，注意顺序 |
| 每行字符数 | ≤ 15 个 (16px) | 240px 以内避免自动换行 |
| 行距 | 22px | 常用行距值 |

---

## 打包

```bash
pyinstaller --onefile --windowed --name "VLW字库生成器" font_generator/__main__.py
```

或使用 spec 文件：
```bash
pyinstaller "VLW字库生成器.spec"
```

---

## 常见问题

**Q: 编译报错 `font14.h: No such file or directory`**
A: 子文件夹中的 `.ino` 文件需要用相对路径引用上级目录的字库：
```cpp
#include "../font14.h"
```

**Q: 字库文件太大**
A: 只生成需要的字符。GUI 中删除不需要的汉字/符号可大幅减小体积。

**Q: 字符渲染位置偏移**
A: 调整 **间距**（x_adv_offset）和 **基线**（dy_offset）微调。
