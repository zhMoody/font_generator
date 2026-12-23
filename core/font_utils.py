"""
VLW 字库生成器 - 字体扫描工具
"""
import os
import sys
from pathlib import Path

from PIL import ImageFont

try:
    import winreg
except ImportError:
    winreg = None

_VALID_FONT_SUFFIXES = (".ttf", ".ttc", ".otf")


def system_font_dirs():
    """返回当前平台常见的系统与用户字体目录列表: (path, is_user)"""
    if sys.platform == "win32":
        windir = Path(os.environ.get("WINDIR") or "C:/Windows")
        local_appdata_env = os.environ.get("LOCALAPPDATA")
        local_appdata = (
            Path(local_appdata_env)
            if local_appdata_env
            else Path.home() / "AppData" / "Local"
        )
        return [
            (windir / "Fonts", False),
            (local_appdata / "Microsoft" / "Windows" / "Fonts", True),
        ]
    if sys.platform == "darwin":
        return [
            (Path("/System/Library/Fonts"), False),
            (Path("/System/Library/Fonts/Supplemental"), False),
            (Path("/Library/Fonts"), False),
            (Path.home() / "Library/Fonts", True),
        ]
    return [
        (Path("/usr/share/fonts"), False),
        (Path("/usr/local/share/fonts"), False),
        (Path.home() / ".local/share/fonts", True),
    ]


# 兼容旧内部名称
_system_font_dirs = system_font_dirs

# 用于中文字体置顶的完整关键词子串（禁止逐字符匹配）
CJK_FONT_KEYWORDS = (
    "中文", "宋体", "黑体", "雅黑", "楷体", "仿宋", "明体", "苹方", "霞鹜", "思源", "微软",
    "PingFang", "Hiragino", "STHeiti", "STSong", "STKaiti", "STFangsong",
    "Songti", "Heiti", "Kaiti", "Yuanti", "Lantinghei", "Baoli", "Hannotate",
    "Noto Sans CJK", "Noto Serif CJK", "Noto Sans SC", "Noto Serif SC",
    "Source Han", "WenQuanYi", "LXGW", "Microsoft YaHei", "SimHei", "SimSun",
    "KaiTi", "FangSong", "DengXian",
)
_CJK_FONT_KEYWORDS_CF = tuple(kw.casefold() for kw in CJK_FONT_KEYWORDS)


def _norm_path_key(path_str):
    """规范化路径（解析符号链接）用于跨目录/注册表去重"""
    return os.path.normcase(os.path.realpath(path_str))


def _iter_font_files(directory, recursive=False):
    """安全枚举目录下的字体文件，跳过无权限或已失效的路径"""
    try:
        entries = directory.rglob("*") if recursive else directory.iterdir()
        for entry in entries:
            try:
                if entry.is_file() and entry.suffix.lower() in _VALID_FONT_SUFFIXES:
                    yield entry
            except OSError:
                continue
    except OSError:
        return


def _should_recurse_dir(directory, is_user):
    """按平台规则判定是否递归扫描指定字体目录"""
    if sys.platform.startswith("linux") or sys.platform == "win32":
        return True
    if sys.platform == "darwin":
        return is_user or directory == Path("/Library/Fonts")
    return False


def iter_system_font_files(font_dirs=None):
    """按平台递归规则扫描并产出稳定排序的字体路径: (Path, is_user)"""
    dirs = system_font_dirs() if font_dirs is None else font_dirs
    for directory, is_user in dirs:
        try:
            if not directory.exists():
                continue
        except OSError:
            continue
        recursive = _should_recurse_dir(directory, is_user)
        files = sorted(
            _iter_font_files(directory, recursive=recursive),
            key=lambda p: (str(p).casefold(), str(p)),
        )
        for font_file in files:
            yield font_file, is_user


def _is_cjk_font_name(name):
    """判断字体显示名是否属于常见中文字体（大小写不敏感）"""
    folded = name.casefold()
    return any(kw in folded for kw in _CJK_FONT_KEYWORDS_CF)


def _scan_windows_registry(font_map, seen_paths):
    """从 Windows HKLM / HKCU 注册表补扫字体"""
    if not winreg:
        return
    dirs = system_font_dirs()
    fonts_dir = next((d for d, is_u in dirs if not is_u), Path("C:/Windows/Fonts"))
    user_fonts_dir = next(
        (d for d, is_u in dirs if is_u),
        Path.home() / "AppData/Local/Microsoft/Windows/Fonts",
    )
    reg_path = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"
    roots = (
        (winreg.HKEY_LOCAL_MACHINE, fonts_dir, False),
        (winreg.HKEY_CURRENT_USER, user_fonts_dir, True),
    )
    for hive, base_dir, is_user in roots:
        try:
            with winreg.OpenKey(hive, reg_path) as key:
                i = 0
                while True:
                    try:
                        vn, vd, _ = winreg.EnumValue(key, i)
                    except OSError:
                        break
                    i += 1
                    vp = os.path.expandvars(str(vd).strip())
                    if not vp:
                        continue
                    dn = vn.replace(" (TrueType)", "").replace(" (OpenType)", "").strip()
                    fp = vp if os.path.isabs(vp) else str(base_dir / vp)
                    font_path = Path(fp)
                    if font_path.suffix.lower() not in _VALID_FONT_SUFFIXES:
                        continue
                    norm_fp = _norm_path_key(fp)
                    if norm_fp in seen_paths:
                        continue
                    try:
                        if not font_path.is_file():
                            continue
                    except OSError:
                        continue
                    if _try_add_font(font_path, font_map, user=is_user, preferred_name=dn):
                        seen_paths.add(norm_fp)
        except OSError:
            continue


def scan_system_fonts():
    """扫描系统字体，返回 (sorted_display_names, font_map)"""
    font_map = {}
    seen_paths = set()
    for f, is_user in iter_system_font_files():
        norm_key = _norm_path_key(str(f))
        if norm_key in seen_paths:
            continue
        if _try_add_font(f, font_map, user=is_user):
            seen_paths.add(norm_key)

    _scan_windows_registry(font_map, seen_paths)

    sorted_names = sorted(
        font_map.keys(),
        key=lambda n: (0 if _is_cjk_font_name(n) else 1, n.casefold()),
    )
    return sorted_names, font_map


def get_font_path(display_name, font_map):
    """根据字体显示名获取文件路径"""
    if font_map and display_name in font_map:
        return font_map[display_name]
    return None


def _unique_display_name(family, stem, style, user, font_map):
    """生成不与已有项碰撞的字体显示名，避免静默覆盖"""
    if family not in font_map:
        return family
    tag = style if style else "Regular"
    suffix = f"{tag}, 用户" if user else tag
    cand = f"{family} ({suffix})"
    if cand not in font_map:
        return cand
    cand_stem = f"{family} ({suffix}, {stem})"
    if cand_stem not in font_map:
        return cand_stem
    idx = 2
    while f"{cand_stem} #{idx}" in font_map:
        idx += 1
    return f"{cand_stem} #{idx}"


def _try_add_font(f, font_map, user=False, preferred_name=None):
    """校验字体可读性并加入映射，.ttc 需 index=0"""
    try:
        is_ttc = f.suffix.lower() == ".ttc"
        font = ImageFont.truetype(str(f), 16, index=0) if is_ttc else ImageFont.truetype(str(f), 16)
        family, style = font.getname()
        if not preferred_name and not family:
            return False
        # macOS 以点号开头的系统内部私有字体不展示在列表中
        if sys.platform == "darwin" and family and family.startswith("."):
            return False
        base_name = preferred_name if preferred_name else family
        style_tag = "" if preferred_name else style
        display = _unique_display_name(base_name, f.stem, style_tag, user, font_map)
        font_map[display] = str(f)
        return True
    except (OSError, ValueError):
        return False
