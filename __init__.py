"""
VLW 字库生成器

包结构:
  icons_data.py  — MDL2 图标列表 + 默认中文字符 + 符号表
  core.py        — find_font, make_bitmap, build_vlw, generate_font
  gui.py         — FontGeneratorApp (Tkinter 图形界面)

用法:
  python -m font_generator           # 启动 GUI
  python -c "from font_generator.gui import FontGeneratorApp; ..."

打包:
  pyinstaller --onefile --windowed --name "VLW字库生成器" font_generator/__main__.py
"""

from .core import (build_vlw, find_font, generate_font, make_bitmap,
                   make_icon_bitmap)
from .icons_data import DEFAULT_CHINESE, MDL2_ICONS, PUNCTUATION
