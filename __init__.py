"""
VLW 字库生成器

包结构:
  __init__.py          — 包初始化，对外公开导出核心 API 与内置字库数据
  __main__.py          — python -m font_generator 入口（启动 GUI）
  setup_ui.py          — 独立启动 / PyInstaller 打包入口
  core/                — 纯后端核心与字库数据（零 GUI 依赖）
    generator.py       — find_font, make_bitmap, make_icon_bitmap, generate_font
    vlw_codec.py       — VLW v11 编解码、头文件输出与格式校验（build_vlw）
    font_utils.py      — 跨平台系统字体扫描与中文字体置顶排序
    icons_data.py      — MDL2 图标列表 + 默认中文字符 + 符号表
  ui/                  — GUI 主窗口、任务、面板、主题与预览
    app.py             — FontGeneratorApp（CustomTkinter 主窗口）
    tasks.py           — 参数校验、后台字体扫描与字库生成线程
    panels.py          — 左侧参数设置与底部运行状态条
    workspace.py       — 顶栏与右侧工作区（图标库 / 字符集 / 运行日志）
    theme.py           — 暖纸 / 深墨主题配色与跨平台字体缓存
    preview.py         — 暗屏字库预览弹窗
    widgets/           — 自定义交互控件
      font_picker.py   — 可搜索可滚动系统字体选择器
      icon_list.py     — VirtualIconList 虚拟网格图标选择器
      icon_grid_canvas.py — 虚拟多列图标网格画布
      icon_grid_draw.py   — Canvas 圆角卡片绘制与 LRU 位图缓存

打包:
  python -m PyInstaller --onefile --windowed --paths .. --collect-data customtkinter --name "vlw-font-generator" setup_ui.py
"""

try:
    from .core.generator import (
        build_vlw,
        find_font,
        generate_font,
        make_bitmap,
        make_icon_bitmap,
        validate_font_size,
        validate_offset,
        validate_output_name,
    )
    from .core.icons_data import DEFAULT_CHINESE, MDL2_ICONS, PUNCTUATION
except ImportError:
    from core.generator import (
        build_vlw,
        find_font,
        generate_font,
        make_bitmap,
        make_icon_bitmap,
        validate_font_size,
        validate_offset,
        validate_output_name,
    )
    from core.icons_data import DEFAULT_CHINESE, MDL2_ICONS, PUNCTUATION

__all__ = [
    "DEFAULT_CHINESE",
    "MDL2_ICONS",
    "PUNCTUATION",
    "build_vlw",
    "find_font",
    "generate_font",
    "make_bitmap",
    "make_icon_bitmap",
    "validate_font_size",
    "validate_offset",
    "validate_output_name",
]
