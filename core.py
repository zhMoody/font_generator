"""
VLW 字库生成器 - 核心字库生成逻辑
"""
import struct
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .icons_data import DEFAULT_CHINESE, MDL2_ICONS, PUNCTUATION

# 核心函数 (从 generate_font.py 移植)
# ====================================================================

def find_font(font_path, size, for_icons=False):
    """查找并加载字体"""
    if font_path and Path(font_path).exists():
        return ImageFont.truetype(font_path, size)

    # 自动在系统目录中扫描可用的中文字体
    cand_dirs = [
        Path("C:/Windows/Fonts"),
        Path.home() / "AppData/Local/Microsoft/Windows/Fonts",
    ]
    # 常见中文字体关键词 (文件名或字族名)
    cn_keywords = ["msyh", "simhei", "simsun", "yahei", "deng", "fangso",
                   "kaiti", "songti", "heiti", "noto", "wqy", "wenquan"]
    icon_keywords = ["segmdl2", "mdl2"]

    keywords = icon_keywords if for_icons else cn_keywords
    scanned = {}
    for d in cand_dirs:
        if not d.exists():
            continue
        for f in d.iterdir():
            if f.suffix.lower() not in (".ttf", ".ttc", ".otf"):
                continue
            lower = f.name.lower()
            for kw in keywords:
                if kw in lower:
                    scanned[f.name] = str(f)
                    break
    # 优先选一个
    if scanned:
        picked = sorted(scanned.keys())[0]
        return ImageFont.truetype(scanned[picked], size)

    # 实在找不到才用默认
    return ImageFont.load_default()


def make_icon_bitmap(font, char, size, x_adv_offset=0, dy_offset=0):
    """渲染图标字符到 8-bit 灰度位图"""
    img = Image.new("L", (size * 3, size * 3), 0)
    draw = ImageDraw.Draw(img)
    draw.text((size, 0), char, font=font, fill=255)
    bbox = img.getbbox()
    if not bbox:
        return None
    x0, y0, x1, y1 = bbox
    bw, bh = x1 - x0, y1 - y0
    if bw <= 0 or bh <= 0:
        return None
    crop = img.crop(bbox)
    raw = bytearray(crop.tobytes())
    unicode = ord(char)
    x_adv = max(int(font.getlength(char) + 1), size)
    dY = size + dy_offset
    dX = x0 - size
    x_adv = max(x_adv + x_adv_offset, size // 2)
    return (unicode, raw, bw, bh, x_adv, dY, dX)


def make_bitmap(font, char, size, x_adv_offset=0, dy_offset=0):
    """渲染文本字符到 8-bit 灰度位图 (VLW 格式)"""
    asc, dsc = font.getmetrics()
    cw = size * 4
    ch = size * 4
    img = Image.new("L", (cw, ch), 0)
    draw = ImageDraw.Draw(img)
    baseline_y = ch // 2 + asc
    cursor_x = size
    draw.text((cursor_x, baseline_y), char, font=font, fill=255, anchor='ls')
    bbox = img.getbbox()
    if not bbox:
        return None
    x0, y0, x1, y1 = bbox
    bw, bh = x1 - x0, y1 - y0
    if bw <= 0 or bh <= 0:
        return None
    crop = img.crop(bbox)
    raw = bytearray(crop.tobytes())
    unicode = ord(char)
    gl = font.getlength(char)
    adv = int(gl + 1)
    x_adv = max(adv, size // 2)
    dY = baseline_y - y0 + dy_offset
    dX = x0 - cursor_x
    x_adv = max(x_adv + x_adv_offset, size // 2)
    return (unicode, raw, bw, bh, x_adv, dY, dX)


def build_vlw(glyphs, font_size, ascent, descent, array_name):
    """构建 VLW 二进制 + C 头文件"""
    glyphs.sort(key=lambda g: g[0])

    header = struct.pack(">iiiiii",
                         len(glyphs), 11, font_size, 0, ascent, descent)

    records = b""
    bitmaps = b""
    for g in glyphs:
        unicode, raw, bw, bh, xa, dY, dX = g
        records += struct.pack(">iiiiiii", unicode, bh, bw, xa, dY, dX, 0)
        bitmaps += raw

    fname = array_name.encode()
    trailer = bytes([len(fname)]) + fname + b"\x00\x00\x01"

    data = header + records + bitmaps + trailer

    lines = [
        f"// VLW: {array_name} ({font_size}px, {len(glyphs)} glyphs)",
        f"// 由 generate_font.py 自动生成",
        "#include <Arduino.h>",
        "",
        f"const uint8_t {array_name}[] PROGMEM = {{",
    ]
    for i in range(0, len(data), 16):
        chunk = data[i:i + 16]
        lines.append("  " + ", ".join(f"0x{b:02X}" for b in chunk) + ",")
    lines.append("};")

    return "\n".join(lines) + "\n", data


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
):
    """核心生成函数，支持回调报告进度"""
    glyphs = []
    fs = font_size
    asc_val, dsc_val = 0, 0

    def progress(msg):
        if progress_callback:
            progress_callback(msg)

    # ---------- 文本字符 ----------
    if not icons_only:
        chars = custom_chars or ""

        if include_ascii:
            chars += "".join(chr(c) for c in range(32, 127))

        # 去重
        seen = set()
        chars = "".join(c for c in chars if not (c in seen or seen.add(c)))

        if chars:
            progress(f"[字库] 渲染 {len(chars)} 字符 ({fs}px)...")
            font = find_font(font_path, fs)
            if not isinstance(font, ImageFont.FreeTypeFont):
                raise RuntimeError("未选择有效字体文件，请在界面中选择一个字体")
            asc_val, dsc_val = font.getmetrics()

            for i, ch in enumerate(chars):
                g = make_bitmap(font, ch, fs, x_adv_offset, dy_offset)
                if g:
                    glyphs.append(g)
                n = len(chars)
                if n < 200 or (i + 1) % 200 == 0 or i == n - 1:
                    progress(f"  进度: {i + 1}/{n}")
        else:
            progress("[字库] 未选择任何文本字符")
    else:
        asc_val, dsc_val = fs, 0

    # ---------- 图标 ----------
    render_icons = False
    if icons_only:
        render_icons = True
    elif not no_icons:
        render_icons = True

    if render_icons and selected_icons:
        total_icons = len(selected_icons)
        icon_fs = icon_size if icon_size else fs
        progress(f"[图标] 渲染 MDL2 ({icon_fs}px, {total_icons}个)...")
        ic_font = find_font(icon_font_path, icon_fs, for_icons=True)
        if ic_font is None:
            raise RuntimeError("未找到图标字体文件 (segmdl2.ttf)")
        for idx, (name, code) in enumerate(selected_icons):
            g = make_icon_bitmap(ic_font, chr(code), icon_fs, x_adv_offset, dy_offset)
            if g:
                glyphs.append(g)
            if total_icons > 1 and (idx == total_icons - 1 or (idx + 1) % 100 == 0):
                progress(f"  图标进度: {idx + 1}/{total_icons}")

    if not glyphs:
        raise RuntimeError("没有生成任何字符，请检查设置")

    header_text, bin_data = build_vlw(glyphs, fs, asc_val, dsc_val, output_name)

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{output_name}.h").write_text(header_text, encoding="utf-8")
    (out_dir / f"{output_name}.vlw").write_bytes(bin_data)

    progress(f"\n✅ 已生成: {output_name}.h + {output_name}.vlw")
    progress(f"   字符: {len(glyphs)}, 大小: {len(bin_data) // 1024} KB")

    # 验证
    progress("\n🔍 验证 VLW 格式...")
    verify_data = bin_data
    gCnt, ver, fSize, _, aAsc, aDsc = struct.unpack(">iiiiii", verify_data[:24])
    ok = True
    if gCnt != len(glyphs):
        progress(f"  ❌ gCount {gCnt} != {len(glyphs)}")
        ok = False
    if ver != 11:
        progress(f"  ❌ version {ver} != 11")
        ok = False
    if fSize != fs:
        progress(f"  ❌ fontSize {fSize} != {fs}")
        ok = False
    if aAsc != asc_val:
        progress(f"  ❌ ascent {aAsc} != {asc_val}")
        ok = False
    if aDsc != dsc_val:
        progress(f"  ❌ descent {aDsc} != {dsc_val}")
        ok = False

    if ok:
        for i in range(min(5, gCnt)):
            off = 24 + i * 28
            u, h, w, xa, dy, dx, pad = struct.unpack(">iiiiiii", verify_data[off:off + 28])
            if w > 0 and h > 0:
                bitmap_off = 24 + gCnt * 28
                for j in range(i):
                    _, _, wj, hj, _, _, _ = struct.unpack(
                        ">iiiiiii", verify_data[24 + j * 28:24 + j * 28 + 28])
                    bitmap_off += max(0, wj * hj)
                if bitmap_off + w * h <= len(verify_data):
                    px = verify_data[bitmap_off:bitmap_off + w * h]
                    non_zero = sum(1 for b in px if b != 0)
                    progress(f"  glyph#{i} U+0x{u:04X} {w}x{h} non-zero={non_zero}/{w * h}")
                else:
                    progress(f"  ❌ glyph#{i} U+0x{u:04X} bitmap overflow")
                    ok = False
            else:
                progress(f"  glyph#{i} U+0x{u:04X} empty")
        if ok:
            progress("  ✅ VLW 格式验证通过!")
    else:
        progress("  ⚠ VLW 格式有异常, 请检查")

    return len(glyphs)


# ====================================================================
