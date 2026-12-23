"""
VLW 字库生成器 - 命令行入口

用法:
  python setup_ui.py          # 在仓库根目录启动 GUI
  python -m font_generator    # 在仓库父目录以包方式启动 GUI
"""
import customtkinter as ctk

try:
    from .ui.app import FontGeneratorApp
except ImportError:
    from ui.app import FontGeneratorApp


def main():
    ctk.set_appearance_mode("System")
    ctk.set_default_color_theme("blue")
    root = ctk.CTk()
    FontGeneratorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
