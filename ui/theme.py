"""
VLW 字库生成器 - 暖纸 / 墨色 / 朱砂橙主题与跨平台样式
"""
import sys
import tkinter as tk
import weakref
from tkinter import font as tkfont

import customtkinter as ctk

# 双主题色板：(浅色暖纸, 深色墨绿灰)，严格对齐设计稿 design tokens
BG = ("#F1EEE6", "#11130F")
SURFACE = ("#FCFBF7", "#1A1E17")
SURFACE_2 = ("#F6F3EC", "#20251D")
SURFACE_3 = ("#EDE8DE", "#282F24")
INK = ("#1C211B", "#F1EFE5")
INK_2 = ("#545C52", "#A8B0A1")
INK_3 = ("#6B7267", "#7E8978")
LINE = ("#E1DBCF", "#2D342A")
LINE_STRONG = ("#CFC7B8", "#444E3E")

ACCENT = ("#B94722", "#F08659")
ACCENT_STRONG = ("#9C3616", "#FF9D72")
ACCENT_SOFT = ("#F4E3D7", "#36251C")
ACCENT_BORDER = ("#DFB6A2", "#6C432F")
ACCENT_CONTRAST = ("#FFFDF8", "#22130C")
MARK_DOT = ("#F08659", "#B94722")

SUCCESS = ("#2A7448", "#7CD59E")
SUCCESS_SOFT = ("#E4F0E7", "#1E3528")
DANGER = ("#B23D33", "#F48579")
DANGER_SOFT = ("#F7E3E1", "#3A201E")

# 深墨终端日志区（浅色/深色模式下均为高对比暗底终端）
LOG_BG = ("#1C211B", "#0C0F0A")
LOG_BORDER = ("#30392B", "#283024")
LOG_TEXT = ("#E8E6DA", "#E8E6DA")
LOG_MUTED = ("#8F9A88", "#74806F")
LOG_SUCCESS = ("#93D9A9", "#8BD9A4")
LOG_ACCENT = ("#FFA078", "#FF9E74")
LOG_DANGER = ("#FF8F82", "#FF8F82")
LOG_BTN_BORDER = ("#465046", "#3E473B")
LOG_BTN_HOVER = ("#2A3227", "#1F261D")

_LINUX_CJK_FAMILIES = (
    "Noto Sans CJK SC",
    "Source Han Sans SC",
    "WenQuanYi Micro Hei",
    "WenQuanYi Zen Hei",
    "Droid Sans Fallback",
)
_cached_ui_family = None
_font_cache = {}
_font_cache_root_ref = None


def ui_family():
    """返回当前平台的界面无衬线字体族（Linux 优先匹配可用 CJK 字体）"""
    global _cached_ui_family
    if _cached_ui_family is not None:
        return _cached_ui_family
    if sys.platform == "darwin":
        _cached_ui_family = "PingFang SC"
    elif sys.platform == "win32":
        _cached_ui_family = "Microsoft YaHei UI"
    else:
        # 尚未初始化 Tk root 时暂不缓存，待 root 就绪后再探测系统 CJK 字体
        if tk._default_root is None:
            return "DejaVu Sans"
        try:
            avail = set(tkfont.families())
        except RuntimeError:
            return "DejaVu Sans"
        except Exception:
            avail = set()
        picked = "DejaVu Sans"
        for fam in _LINUX_CJK_FAMILIES:
            if fam in avail:
                picked = fam
                break
        _cached_ui_family = picked
    return _cached_ui_family


def mono_family():
    """返回当前平台的等宽字体族"""
    if sys.platform == "darwin":
        return "Menlo"
    if sys.platform == "win32":
        return "Consolas"
    return "DejaVu Sans Mono"


# 兼容旧内部名称
_ui_family = ui_family
_mono_family = mono_family


def _get_cached_font(kind, family, size, weight):
    """按 Tk root 生命周期与字体规格缓存复用 CTkFont"""
    global _font_cache_root_ref
    root = tk._default_root
    cached_root = _font_cache_root_ref() if _font_cache_root_ref is not None else None
    if root is not cached_root:
        _font_cache.clear()
        _font_cache_root_ref = weakref.ref(root) if root is not None else None
    key = (kind, size, weight)
    cached = _font_cache.get(key)
    if cached is None:
        cached = ctk.CTkFont(family=family, size=size, weight=weight)
        _font_cache[key] = cached
    return cached


def ui_font(size=13, weight="normal"):
    return _get_cached_font("ui", ui_family(), size, weight)


def mono_font(size=11, weight="normal"):
    return _get_cached_font("mono", mono_family(), size, weight)


def is_dark_mode():
    """返回当前生效外观是否为深色模式"""
    return ctk.get_appearance_mode().lower() == "dark"


def pick(pair):
    """按当前浅/深模式取出对应色值"""
    return pair[1] if is_dark_mode() else pair[0]
