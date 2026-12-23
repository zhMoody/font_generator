"""
VLW 字库生成器 - 核心字库生成逻辑
"""
import math
import os
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .font_utils import iter_system_font_files, system_font_dirs
from .vlw_codec import (
    build_vlw,
    dedup_sort_glyphs as _dedup_sort_glyphs,
    validate_output_name,
    verify_vlw as _verify_vlw,
)

# 参数合法范围
FONT_SIZE_MIN = 8
FONT_SIZE_MAX = 128
OFFSET_MIN = -64
OFFSET_MAX = 64

# 文本与图标自动查找关键词（按优先级排列）
_CN_FONT_KEYWORDS = (
    "pingfang", "hiragino", "stheiti", "songti", "msyh", "simhei", "simsun",
    "yahei", "deng", "fangsong", "kaiti", "heiti",
    "notosanscjk", "notoserifcjk", "notosanssc", "notoserifsc",
    "noto sans cjk", "noto serif cjk", "noto sans sc", "noto serif sc",
    "wqy", "wenquan", "sourcehan", "lxgw",
)
_ICON_FONT_KEYWORDS = ("segmdl2", "mdl2", "segoeicons")
_EXCLUDED_UNICODE_CATEGORIES = frozenset(("Cc", "Cf", "Cs", "Zl", "Zp", "Zs"))
_GLYPH_CANVAS_PAD = 8


def validate_font_size(size, label="字号"):
    """校验字号是否在安全范围内"""
    if isinstance(size, bool) or not isinstance(size, int):
        raise ValueError(f"{label}必须为整数")
    if not (FONT_SIZE_MIN <= size <= FONT_SIZE_MAX):
        raise ValueError(f"{label}必须在 {FONT_SIZE_MIN}~{FONT_SIZE_MAX} 之间（当前: {size}）")
    return size


def validate_offset(value, label="偏移量"):
    """校验间距/基线偏移是否在合理范围内"""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label}必须为整数")
    if not (OFFSET_MIN <= value <= OFFSET_MAX):
        raise ValueError(f"{label}必须在 {OFFSET_MIN}~{OFFSET_MAX} 之间（当前: {value}）")
    return value


def _load_truetype(path_str, size):
    """安全加载 TrueType/OpenType 字体，失败返回 None"""
    if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
        return None
    try:
        p = Path(path_str)
        if not p.is_file():
            return None
        if p.suffix.lower() == ".ttc":
            return ImageFont.truetype(str(p), size, index=0)
        return ImageFont.truetype(str(p), size)
    except (OSError, ValueError):
        return None


def find_font(font_path, size, for_icons=False):
    """查找并加载有效字体，找不到或损坏时返回 None（不回退 Pillow 默认位图字体）"""
    if font_path:
        return _load_truetype(font_path, size)

    keywords = _ICON_FONT_KEYWORDS if for_icons else _CN_FONT_KEYWORDS
    candidates = []
    seen_names = set()
    for f, _ in iter_system_font_files(system_font_dirs()):
        lower = f.name.lower()
        if lower in seen_names:
            continue
        match_idx = next((idx for idx, kw in enumerate(keywords) if kw in lower), None)
        if match_idx is not None:
            seen_names.add(lower)
            candidates.append((match_idx, lower, str(f)))

    # 按关键词优先级排序后选出第一个可加载字体
    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    for _, _, candidate_path in candidates:
        font = _load_truetype(candidate_path, size)
        if font is not None:
            return font

    return None


def _render_glyph(font, char, size, x_adv_offset=0, dy_offset=0, allow_empty_space=False, fallback_adv=None):
    """统一的基线对齐字形渲染（按真实 bbox 动态分配画布，防止高 ascent 裁切）"""
    gl = font.getlength(char)
    base_adv = int(round(gl)) if gl > 0 else (fallback_adv if fallback_adv is not None else max(1, size // 2))
    x_adv = max(1, base_adv + x_adv_offset)

    raw_bbox = font.getbbox(char, anchor="ls")
    if raw_bbox is None:
        if allow_empty_space and char.isspace():
            return (ord(char), bytearray(), 0, 0, x_adv, 0, 0)
        return None

    bx0 = math.floor(raw_bbox[0])
    by0 = math.floor(raw_bbox[1])
    bx1 = math.ceil(raw_bbox[2])
    by1 = math.ceil(raw_bbox[3])
    if bx1 <= bx0 or by1 <= by0:
        if allow_empty_space and char.isspace():
            return (ord(char), bytearray(), 0, 0, x_adv, 0, 0)
        return None

    asc, dsc = font.getmetrics()
    pad = _GLYPH_CANVAS_PAD
    cursor_x = max(pad, -bx0 + pad)
    baseline_y = max(asc + pad, -by0 + pad)
    cw = max(cursor_x + pad, cursor_x + bx1 + pad, pad * 2 + 1)
    ch = max(baseline_y + pad, baseline_y + by1 + pad, baseline_y + max(0, dsc) + pad)

    img = Image.new("L", (cw, ch), 0)
    draw = ImageDraw.Draw(img)
    draw.text((cursor_x, baseline_y), char, font=font, fill=255, anchor="ls")

    bbox = img.getbbox()
    if not bbox:
        if allow_empty_space and char.isspace():
            return (ord(char), bytearray(), 0, 0, x_adv, 0, 0)
        return None

    x0, y0, x1, y1 = bbox
    bw, bh = x1 - x0, y1 - y0
    if bw <= 0 or bh <= 0:
        return None
    crop = img.crop(bbox)
    raw = bytearray(crop.tobytes())
    dy = baseline_y - y0 + dy_offset
    dx = x0 - cursor_x
    return (ord(char), raw, bw, bh, x_adv, dy, dx)


def make_icon_bitmap(font, char, size, x_adv_offset=0, dy_offset=0):
    """渲染图标字符到 8-bit 灰度位图"""
    return _render_glyph(
        font, char, size,
        x_adv_offset=x_adv_offset,
        dy_offset=dy_offset,
        allow_empty_space=False,
        fallback_adv=size,
    )


def make_bitmap(font, char, size, x_adv_offset=0, dy_offset=0):
    """渲染文本字符到 8-bit 灰度位图 (VLW 格式)"""
    return _render_glyph(
        font, char, size,
        x_adv_offset=x_adv_offset,
        dy_offset=dy_offset,
        allow_empty_space=True,
    )


def _filter_printable_chars(raw_text):
    """过滤控制/格式/代理/分隔符类字符，仅显式保留普通空格与全角空格"""
    return "".join(
        c for c in raw_text
        if c in (" ", "\u3000") or unicodedata.category(c) not in _EXCLUDED_UNICODE_CATEGORIES
    )


def _is_valid_unicode_codepoint(code):
    """校验图标码点是否为合法的非代理区 Unicode 标量值"""
    if isinstance(code, bool) or not isinstance(code, int):
        return False
    return 0 <= code <= 0x10FFFF and not (0xD800 <= code <= 0xDFFF)


def _format_byte_size(num_bytes):
    """格式化字节大小为易读文本"""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    return f"{num_bytes / 1024:.1f} KB"


def _atomic_write_outputs(out_dir, output_name, header_text, bin_data):
    """原子写入 .h 与 .vlw 文件，异常时清理同目录临时文件"""
    out_dir.mkdir(parents=True, exist_ok=True)
    h_path = out_dir / f"{output_name}.h"
    vlw_path = out_dir / f"{output_name}.vlw"
    h_tmp = out_dir / f".{output_name}.h.tmp"
    vlw_tmp = out_dir / f".{output_name}.vlw.tmp"
    try:
        h_tmp.write_text(header_text, encoding="utf-8")
        vlw_tmp.write_bytes(bin_data)
        os.replace(h_tmp, h_path)
        os.replace(vlw_tmp, vlw_path)
    except BaseException:
        for tmp_file in (h_tmp, vlw_tmp):
            try:
                if tmp_file.exists():
                    tmp_file.unlink()
            except OSError:
                pass
        raise


def generate_font(
    output_dir,
    output_name="myfont",
    font_size=16,
    font_path=None,
    icon_font_path=None,
    custom_chars=None,
    include_ascii=True,
    selected_icons=None,
    icons_only=False,
    no_icons=False,
    x_adv_offset=0,
    dy_offset=0,
    icon_size=None,
    progress_callback=None,
    cancel_event=None,
):
    """核心生成函数，支持进度回调与取消事件"""
    output_name = validate_output_name(output_name)
    fs = validate_font_size(font_size, "字号")
    if icon_size is not None:
        icon_size = validate_font_size(icon_size, "图标字号")
    x_adv_offset = validate_offset(x_adv_offset, "间距偏移")
    dy_offset = validate_offset(dy_offset, "基线偏移")

    glyphs = []
    header_fs = fs
    asc_val, dsc_val = 0, 0
    text_rendered = False

    def progress(msg):
        if progress_callback:
            progress_callback(msg)

    def check_cancelled():
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("已取消生成")

    # ---------- 文本字符 ----------
    if not icons_only:
        chars = _filter_printable_chars(custom_chars or "")
        if include_ascii:
            chars += "".join(chr(c) for c in range(32, 127))

        # 去重并保留顺序
        seen = set()
        chars = "".join(c for c in chars if not (c in seen or seen.add(c)))

        if chars:
            progress(f"[字库] 渲染 {len(chars)} 字符 ({fs}px)...")
            font = find_font(font_path, fs)
            if font is None:
                raise RuntimeError("未找到有效文本字体文件，请在界面中选择一个字体")
            text_asc, text_dsc = font.getmetrics()

            n = len(chars)
            rendered_chars = 0
            skipped_chars = 0
            for i, ch in enumerate(chars):
                check_cancelled()
                g = make_bitmap(font, ch, fs, x_adv_offset, dy_offset)
                if g:
                    glyphs.append(g)
                    rendered_chars += 1
                else:
                    skipped_chars += 1
                if n < 200 or (i + 1) % 200 == 0 or i == n - 1:
                    progress(f"  进度: {i + 1}/{n}")
            if rendered_chars > 0:
                text_rendered = True
                asc_val, dsc_val = text_asc, text_dsc
            if skipped_chars > 0:
                progress(f"  ⚠ 跳过 {skipped_chars} 个无法渲染的文本字符")
        else:
            progress("[字库] 未选择任何文本字符")

    # ---------- 图标 ----------
    render_icons = icons_only or (not no_icons)

    if render_icons and selected_icons:
        total_icons = len(selected_icons)
        icon_fs = icon_size if icon_size else fs
        progress(f"[图标] 渲染 MDL2 ({icon_fs}px, {total_icons}个)...")
        ic_font = find_font(icon_font_path, icon_fs, for_icons=True)
        if ic_font is None:
            raise RuntimeError("未找到有效图标字体文件（如 segmdl2.ttf），请手动指定图标字体")
        ic_asc, ic_dsc = ic_font.getmetrics()

        rendered_icons = 0
        skipped_icons = 0
        for idx, (name, code) in enumerate(selected_icons):
            check_cancelled()
            if not _is_valid_unicode_codepoint(code):
                skipped_icons += 1
                progress(f"  ⚠ 跳过非法图标码点: {name} ({code!r})")
                continue
            g = make_icon_bitmap(ic_font, chr(code), icon_fs, x_adv_offset, dy_offset)
            if g:
                glyphs.append(g)
                rendered_icons += 1
            else:
                skipped_icons += 1
            if total_icons > 1 and (idx == total_icons - 1 or (idx + 1) % 100 == 0):
                progress(f"  图标进度: {idx + 1}/{total_icons}")

        if rendered_icons > 0:
            if not text_rendered:
                header_fs = icon_fs
                asc_val, dsc_val = ic_asc, ic_dsc
            else:
                asc_val = max(asc_val, ic_asc)
                dsc_val = max(dsc_val, ic_dsc)
        if skipped_icons > 0:
            progress(f"  ⚠ 跳过 {skipped_icons} 个无效或无法渲染的图标")

    if not glyphs:
        raise RuntimeError("没有生成任何字符，请检查设置")

    # 在构建前完成按码位去重，保证统计、Header 校验与返回值一致
    glyphs = _dedup_sort_glyphs(glyphs)
    header_text, bin_data = build_vlw(glyphs, header_fs, asc_val, dsc_val, output_name)

    # 先验证内存数据，校验通过后再写盘，避免磁盘遗留损坏文件
    progress("\n🔍 验证 VLW 格式...")
    ok = _verify_vlw(bin_data, len(glyphs), header_fs, asc_val, dsc_val, progress)
    if not ok:
        progress("  ⚠ VLW 格式有异常，已取消写入文件")
        raise RuntimeError("VLW 格式验证失败，已取消写入文件")
    progress("  ✅ VLW 格式验证通过!")

    check_cancelled()
    _atomic_write_outputs(Path(output_dir), output_name, header_text, bin_data)

    progress(f"\n✅ 已生成: {output_name}.h + {output_name}.vlw")
    progress(f"   字符: {len(glyphs)}, 大小: {_format_byte_size(len(bin_data))}")

    return len(glyphs)
