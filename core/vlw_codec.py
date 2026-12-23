"""
VLW 字库生成器 - VLW v11 二进制编解码与格式校验
"""
import re
import struct

_C_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_MAX_UTF_BYTES = 65535


def validate_output_name(name):
    """校验输出名称是否为合法的 C 标识符且不含路径分隔符"""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("输出文件名不能为空")
    cleaned = name.strip()
    if not _C_IDENT_RE.fullmatch(cleaned):
        raise ValueError(
            f"输出名称 '{cleaned}' 不是合法的 C 标识符（仅允许字母、数字、下划线，且不能以数字开头）"
        )
    return cleaned


def dedup_sort_glyphs(glyphs):
    """按 unicode 去重（后加入覆盖前者）并升序排序"""
    dedup = {g[0]: g for g in glyphs}
    return [dedup[u] for u in sorted(dedup)]


def _validate_glyph_entry(glyph):
    """校验单条 glyph 元组的码点、宽高与位图长度完整性"""
    unicode_val, raw, bw, bh, _xa, _dy, _dx = glyph
    if isinstance(unicode_val, bool) or not isinstance(unicode_val, int) or unicode_val < 0:
        raise ValueError(f"glyph 码点必须为非负整数（当前: {unicode_val!r}）")
    if isinstance(bw, bool) or not isinstance(bw, int) or bw < 0:
        raise ValueError(f"glyph U+0x{unicode_val:04X} 宽度必须为非负整数（当前: {bw!r}）")
    if isinstance(bh, bool) or not isinstance(bh, int) or bh < 0:
        raise ValueError(f"glyph U+0x{unicode_val:04X} 高度必须为非负整数（当前: {bh!r}）")
    expected_len = bw * bh
    if len(raw) != expected_len:
        raise ValueError(
            f"glyph U+0x{unicode_val:04X} 位图长度不匹配: len(raw)={len(raw)}, bw*bh={expected_len}"
        )


def build_vlw(glyphs, font_size, ascent, descent, array_name):
    """构建 VLW v11 二进制与 C 头文件"""
    array_name = validate_output_name(array_name)
    fname = array_name.encode("utf-8")
    if len(fname) > _MAX_UTF_BYTES:
        raise ValueError(f"字体名称 UTF-8 长度超出 65535 字节限制（当前: {len(fname)}）")

    for g in glyphs:
        _validate_glyph_entry(g)

    glyphs = dedup_sort_glyphs(glyphs)

    header = struct.pack(
        ">iiiiii",
        len(glyphs), 11, font_size, 0, ascent, descent,
    )

    records = bytearray()
    bitmaps = bytearray()
    for g in glyphs:
        unicode_val, raw, bw, bh, xa, dy, dx = g
        records.extend(struct.pack(">iiiiiii", unicode_val, bh, bw, xa, dy, dx, 0))
        bitmaps.extend(raw)

    # Processing PFont(InputStream) 在 version >= 10 时使用 DataInputStream.readUTF()
    # 读取 name 和 psname（2 字节 big-endian 长度前缀），version == 11 再读 smooth(1 字节)
    psname = b""
    trailer = (
        struct.pack(">H", len(fname)) + fname
        + struct.pack(">H", len(psname)) + psname
        + b"\x01"
    )

    data = bytes(header + records + bitmaps + trailer)

    lines = [
        f"// VLW: {array_name} ({font_size}px, {len(glyphs)} glyphs)",
        "// 由 font_generator 自动生成",
        "#include <Arduino.h>",
        "",
        f"const uint8_t {array_name}[] PROGMEM = {{",
    ]
    for i in range(0, len(data), 16):
        chunk = data[i:i + 16]
        lines.append("  " + ", ".join(f"0x{b:02X}" for b in chunk) + ",")
    lines.append("};")

    return "\n".join(lines) + "\n", data


def verify_vlw(verify_data, expected_count, expected_fs, expected_asc, expected_dsc, progress):
    """校验内存中的 VLW v11 二进制结构，返回是否通过"""
    log = progress if progress is not None else (lambda _msg: None)

    if len(verify_data) < 24:
        log("  ❌ VLW 文件头不足 24 字节")
        return False

    g_cnt, ver, f_size, _, a_asc, a_dsc = struct.unpack(">iiiiii", verify_data[:24])
    ok = True
    if g_cnt < 0 or g_cnt != expected_count:
        log(f"  ❌ gCount {g_cnt} != {expected_count}")
        ok = False
    if ver != 11:
        log(f"  ❌ version {ver} != 11")
        ok = False
    if f_size != expected_fs:
        log(f"  ❌ fontSize {f_size} != {expected_fs}")
        ok = False
    if a_asc != expected_asc:
        log(f"  ❌ ascent {a_asc} != {expected_asc}")
        ok = False
    if a_dsc != expected_dsc:
        log(f"  ❌ descent {a_dsc} != {expected_dsc}")
        ok = False

    if not ok:
        return False

    bitmap_start = 24 + g_cnt * 28
    if bitmap_start > len(verify_data):
        log("  ❌ VLW glyph 表越界")
        return False

    total_bitmap_bytes = 0
    prev_u = None
    for i in range(g_cnt):
        off = 24 + i * 28
        u, h, w, _xa, _dy, _dx, _pad = struct.unpack(">iiiiiii", verify_data[off:off + 28])

        # 显式阻断负码点与负宽高（避免负负得正绕过位图长度校验）
        if u < 0:
            log(f"  ❌ glyph#{i} 非法码点 u={u}")
            ok = False
            continue
        if w < 0 or h < 0:
            log(f"  ❌ glyph#{i} U+0x{u:04X} 非法尺寸 {w}x{h}")
            ok = False
            continue

        # 校验码点严格升序且无重复
        if prev_u is not None and u <= prev_u:
            log(f"  ❌ glyph#{i} 码点未严格升序或存在重复: U+0x{u:04X} <= U+0x{prev_u:04X}")
            ok = False
        prev_u = u

        bmp_size = w * h
        bitmap_off = bitmap_start + total_bitmap_bytes
        total_bitmap_bytes += bmp_size
        if i < 5:
            if w > 0 and h > 0:
                if bitmap_off + bmp_size <= len(verify_data):
                    px = verify_data[bitmap_off:bitmap_off + bmp_size]
                    non_zero = sum(1 for b in px if b != 0)
                    log(f"  glyph#{i} U+0x{u:04X} {w}x{h} non-zero={non_zero}/{bmp_size}")
                else:
                    log(f"  ❌ glyph#{i} U+0x{u:04X} bitmap overflow")
                    ok = False
            else:
                log(f"  glyph#{i} U+0x{u:04X} empty")
        elif bitmap_off + bmp_size > len(verify_data):
            log(f"  ❌ glyph#{i} U+0x{u:04X} bitmap overflow")
            ok = False

    # 校验 Processing PFont v11 trailer: readUTF(name) + readUTF(psname) + boolean(smooth)
    if ok:
        pos = bitmap_start + total_bitmap_bytes
        try:
            (name_len,) = struct.unpack_from(">H", verify_data, pos)
            pos += 2
            if pos + name_len > len(verify_data):
                raise ValueError("font name truncated")
            verify_data[pos:pos + name_len].decode("utf-8")
            pos += name_len

            (ps_len,) = struct.unpack_from(">H", verify_data, pos)
            pos += 2
            if pos + ps_len > len(verify_data):
                raise ValueError("psname truncated")
            verify_data[pos:pos + ps_len].decode("utf-8")
            pos += ps_len

            if pos + 1 != len(verify_data):
                raise ValueError(f"trailer length mismatch (pos={pos + 1}, len={len(verify_data)})")
            smooth = verify_data[pos]
            if smooth not in (0, 1):
                raise ValueError(f"invalid smooth flag: {smooth}")
        except (struct.error, UnicodeDecodeError, ValueError) as e:
            log(f"  ❌ VLW trailer 异常: {e}")
            ok = False

    return ok
