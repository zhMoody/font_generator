"""
VLW 字库生成器 - 独立启动与 PyInstaller 打包入口
打包: python -m PyInstaller --onefile --windowed --paths .. --collect-data customtkinter --name "vlw-font-generator" setup_ui.py
"""
import sys
from pathlib import Path


def _run_from_ui_app():
    """以顶层子包模式直接导入 ui.app 并启动 GUI"""
    import customtkinter as ctk
    from ui.app import FontGeneratorApp

    ctk.set_appearance_mode("System")
    ctk.set_default_color_theme("blue")
    root = ctk.CTk()
    FontGeneratorApp(root)
    root.mainloop()


def _load_main():
    """加载 GUI 入口函数，兼容 PyInstaller 冻结、包目录 font_generator 与任意目录名"""
    if getattr(sys, "frozen", False):
        try:
            from font_generator.__main__ import main
            return main
        except ImportError:
            # 兼容未携带 font_generator 包名直接打包的冻结产物
            return _run_from_ui_app

    pkg_dir = Path(__file__).resolve().parent
    if pkg_dir.name == "font_generator":
        parent = str(pkg_dir.parent)
        if parent not in sys.path:
            sys.path.insert(0, parent)
        try:
            from font_generator.__main__ import main
            return main
        except ImportError:
            pass

    # 目录名非 font_generator（例如 GitHub Source ZIP 解压目录）或父目录不可访问时直接按顶层子包加载
    pkg_str = str(pkg_dir)
    if pkg_str not in sys.path:
        sys.path.insert(0, pkg_str)
    # 提前验证导入链路可用，使异常在启动阶段尽早暴露
    import ui.app  # noqa: F401
    return _run_from_ui_app


if __name__ == "__main__":
    _load_main()()
