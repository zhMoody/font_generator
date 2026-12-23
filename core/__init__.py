"""
VLW 字库生成器 - 纯后端核心与字库数据（零 GUI 依赖）
"""
from .font_utils import (
    get_font_path,
    iter_system_font_files,
    scan_system_fonts,
    system_font_dirs,
)
from .generator import (
    FONT_SIZE_MAX,
    FONT_SIZE_MIN,
    OFFSET_MAX,
    OFFSET_MIN,
    find_font,
    generate_font,
    make_bitmap,
    make_icon_bitmap,
    validate_font_size,
    validate_offset,
)
from .icons_data import DEFAULT_CHINESE, MDL2_ICONS, PUNCTUATION
from .vlw_codec import (
    build_vlw,
    dedup_sort_glyphs,
    validate_output_name,
    verify_vlw,
)

__all__ = [
    "DEFAULT_CHINESE",
    "FONT_SIZE_MAX",
    "FONT_SIZE_MIN",
    "MDL2_ICONS",
    "OFFSET_MAX",
    "OFFSET_MIN",
    "PUNCTUATION",
    "build_vlw",
    "dedup_sort_glyphs",
    "find_font",
    "generate_font",
    "get_font_path",
    "iter_system_font_files",
    "make_bitmap",
    "make_icon_bitmap",
    "scan_system_fonts",
    "system_font_dirs",
    "validate_font_size",
    "validate_offset",
    "validate_output_name",
    "verify_vlw",
]
