"""
VLW 字库生成器 - 入口 shim
打包: pyinstaller --onefile --windowed --name "VLW字库生成器" setup_ui.py
"""
import sys
from pathlib import Path

# 确保包可导入（兼容在包内或包外执行）
pkg_dir = Path(__file__).resolve().parent
if str(pkg_dir.parent) not in sys.path:
    sys.path.insert(0, str(pkg_dir.parent))

from font_generator.__main__ import main

if __name__ == "__main__":
    main()
