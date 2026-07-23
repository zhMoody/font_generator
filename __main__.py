"""
VLW 字库生成器 - 命令行入口

用法:
  python -m font_generator    # 启动 GUI
"""
import tkinter as tk

from font_generator.gui import FontGeneratorApp


def main():
    root = tk.Tk()
    app = FontGeneratorApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
