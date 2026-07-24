"""
VLW 字库生成器 - 字体扫描工具
"""
import os
from pathlib import Path

from PIL import ImageFont

try:
    import winreg
except ImportError:
    winreg = None


def scan_system_fonts():
    """扫描系统字体，返回 (sorted_display_names, font_map)"""
    font_map = {}
    fonts_dir = Path("C:/Windows/Fonts")
    if fonts_dir.exists():
        for f in fonts_dir.iterdir():
            if f.suffix.lower() not in (".ttf", ".ttc", ".otf"):
                continue
            _try_add_font(f, font_map)

    user_dir = Path.home() / "AppData/Local/Microsoft/Windows/Fonts"
    if user_dir.exists():
        for f in user_dir.iterdir():
            if f.suffix.lower() not in (".ttf", ".ttc", ".otf"):
                continue
            if str(f) not in font_map.values():
                _try_add_font(f, font_map, user=True)

    # 注册表补漏
    if winreg:
        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                 r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts")
            i = 0
            while True:
                try:
                    vn, vd, _ = winreg.EnumValue(key, i)
                    vp = str(vd)
                    dn = vn.replace(" (TrueType)", "").replace(" (OpenType)", "")
                    fp = str(fonts_dir / vp) if not os.path.isabs(vp) else vp
                    if Path(fp).exists() and fp not in font_map.values():
                        font_map[dn] = fp
                    i += 1
                except WindowsError:
                    break
            winreg.CloseKey(key)
        except Exception:
            pass

    sorted_names = sorted(font_map.keys(),
                          key=lambda n: (0 if any(c in n for c in "中文宋体黑体雅黑楷体仿宋明") else 1, n))
    return sorted_names, font_map


def get_font_path(display_name, font_map):
    """根据字体显示名获取文件路径"""
    if font_map and display_name in font_map:
        return font_map[display_name]
    return None


def _try_add_font(f, font_map, user=False):
    """读取字体并加入映射，.ttc 需 index=0"""
    try:
        is_ttc = f.suffix.lower() == ".ttc"
        font = ImageFont.truetype(str(f), 16, index=0) if is_ttc else ImageFont.truetype(str(f), 16)
        family, style = font.getname()
        display = family
        if display in font_map:
            tag = style if style else "Regular"
            display = f"{display} ({tag}{', 用户' if user else ''})"
        font_map[display] = str(f)
    except Exception:
        pass
