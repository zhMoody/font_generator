"""VLW v11 二进制编码与格式校验单元测试"""
import struct
import unittest

from core import vlw_codec


def _make_sample_glyphs():
    """构造一组覆盖正常位图与空位图的确定性测试字形"""
    return [
        # (unicode, raw, bw, bh, x_adv, dy, dx)
        (0x0042, bytes([10, 20, 30, 40]), 2, 2, 12, 11, 1),
        (0x0020, b"", 0, 0, 6, 0, 0),
        (0x0041, bytes([1, 2, 3, 4, 5, 6]), 3, 2, 14, 12, -1),
    ]


def _patch_header(data, **overrides):
    """修改 VLW 24 字节文件头中的指定字段"""
    fields = list(struct.unpack(">iiiiii", data[:24]))
    index_map = {
        "g_cnt": 0,
        "ver": 1,
        "font_size": 2,
        "mbox_y": 3,
        "ascent": 4,
        "descent": 5,
    }
    for key, val in overrides.items():
        fields[index_map[key]] = val
    return struct.pack(">iiiiii", *fields) + data[24:]


def _patch_record(data, glyph_index, **overrides):
    """修改第 glyph_index 条 28 字节字形记录中的指定字段"""
    off = 24 + glyph_index * 28
    fields = list(struct.unpack(">iiiiiii", data[off:off + 28]))
    index_map = {"u": 0, "h": 1, "w": 2, "xa": 3, "dy": 4, "dx": 5, "pad": 6}
    for key, val in overrides.items():
        fields[index_map[key]] = val
    return data[:off] + struct.pack(">iiiiiii", *fields) + data[off + 28:]


class TestBuildVlw(unittest.TestCase):
    def test_exact_binary_layout_and_header_text(self):
        # 故意乱序并包含重复码点 0x0041，验证后加入覆盖前者且按升序输出
        glyphs = _make_sample_glyphs() + [
            (0x0041, bytes([9, 8]), 1, 2, 10, 9, 0),
        ]
        header_text, data = vlw_codec.build_vlw(
            glyphs, font_size=24, ascent=19, descent=5, array_name="demo_font_24"
        )

        # 1. 验证 24 字节文件头
        g_cnt, ver, f_size, mbox_y, asc, dsc = struct.unpack(">iiiiii", data[:24])
        self.assertEqual((g_cnt, ver, f_size, mbox_y, asc, dsc), (3, 11, 24, 0, 19, 5))

        # 2. 验证 3 条 28 字节字形记录：字段顺序 (u, bh, bw, xa, dY, dX, 0)
        rec0 = struct.unpack(">iiiiiii", data[24:52])
        rec1 = struct.unpack(">iiiiiii", data[52:80])
        rec2 = struct.unpack(">iiiiiii", data[80:108])
        self.assertEqual(rec0, (0x0020, 0, 0, 6, 0, 0, 0))
        self.assertEqual(rec1, (0x0041, 2, 1, 10, 9, 0, 0))
        self.assertEqual(rec2, (0x0042, 2, 2, 12, 11, 1, 0))

        # 3. 验证位图拼接区（0 + 2 + 4 = 6 字节）
        bmp_start = 24 + 3 * 28
        bmp_end = bmp_start + 6
        self.assertEqual(data[bmp_start:bmp_end], bytes([9, 8, 10, 20, 30, 40]))

        # 4. 验证 Processing PFont v11 trailer: readUTF(name) + readUTF(psname) + smooth
        expected_name = b"demo_font_24"
        expected_trailer = (
            struct.pack(">H", len(expected_name))
            + expected_name
            + struct.pack(">H", 0)
            + b"\x01"
        )
        self.assertEqual(data[bmp_end:], expected_trailer)

        # 5. 验证 C 头文件声明且完整数据能通过 verify_vlw
        self.assertIn("const uint8_t demo_font_24[] PROGMEM = {", header_text)
        self.assertTrue(vlw_codec.verify_vlw(data, 3, 24, 19, 5, None))

    def test_build_vlw_rejects_invalid_glyphs_and_oversized_name(self):
        # len(raw) != bw * bh
        with self.assertRaises(ValueError):
            vlw_codec.build_vlw([(0x41, b"\x01\x02", 2, 2, 8, 8, 0)], 16, 12, 4, "f1")

        # 负宽、负高、bool 宽高
        for bad_w, bad_h, raw in (
            (-1, 1, b""),
            (1, -1, b""),
            (-2, -2, b"\x00\x00\x00\x00"),
            (True, 1, b"\x01"),
            (1, False, b""),
        ):
            with self.assertRaises(ValueError, msg=f"应拒绝非法尺寸 ({bad_w!r}, {bad_h!r})"):
                vlw_codec.build_vlw([(0x41, raw, bad_w, bad_h, 8, 8, 0)], 16, 12, 4, "f1")

        # 负码点与 bool 码点
        for bad_u in (-1, True, False):
            with self.assertRaises(ValueError, msg=f"应拒绝非法码点 {bad_u!r}"):
                vlw_codec.build_vlw([(bad_u, b"", 0, 0, 8, 0, 0)], 16, 12, 4, "f1")

        # 名称超 65535 字节
        oversized_name = "a" * 65536
        with self.assertRaises(ValueError):
            vlw_codec.build_vlw([(0x41, b"", 0, 0, 8, 0, 0)], 16, 12, 4, oversized_name)


class TestVerifyVlw(unittest.TestCase):
    def setUp(self):
        _, self.valid_data = vlw_codec.build_vlw(
            _make_sample_glyphs(), font_size=16, ascent=13, descent=3, array_name="valid_16"
        )

    def test_valid_data_and_smooth_zero_pass(self):
        logs = []
        self.assertTrue(vlw_codec.verify_vlw(self.valid_data, 3, 16, 13, 3, logs.append))
        self.assertTrue(any("empty" in line for line in logs))
        self.assertTrue(any("non-zero=" in line for line in logs))

        # smooth=0 也属于合法布尔标志
        smooth_zero = self.valid_data[:-1] + b"\x00"
        self.assertTrue(vlw_codec.verify_vlw(smooth_zero, 3, 16, 13, 3, None))

    def test_header_too_short_and_field_mismatches(self):
        self.assertFalse(vlw_codec.verify_vlw(b"\x00" * 23, 0, 16, 13, 3, None))

        cases = [
            ("gCount mismatch", _patch_header(self.valid_data, g_cnt=2)),
            ("negative gCount", _patch_header(self.valid_data, g_cnt=-1)),
            ("version mismatch", _patch_header(self.valid_data, ver=10)),
            ("fontSize mismatch", _patch_header(self.valid_data, font_size=20)),
            ("ascent mismatch", _patch_header(self.valid_data, ascent=99)),
            ("descent mismatch", _patch_header(self.valid_data, descent=99)),
        ]
        for label, mutated in cases:
            with self.subTest(case=label):
                self.assertFalse(vlw_codec.verify_vlw(mutated, 3, 16, 13, 3, None))

    def test_glyph_table_overflow(self):
        # 仅保留 header + 1 条记录，但预期 3 条记录
        truncated_table = self.valid_data[:24 + 28]
        self.assertFalse(vlw_codec.verify_vlw(truncated_table, 3, 16, 13, 3, None))

    def test_negative_dimensions_including_double_negative(self):
        # 单独负宽、单独负高、双负 w=-2, h=-2（乘积为正 +4 不得绕过校验）
        for label, patch in (
            ("neg_w", {"w": -2, "h": 2}),
            ("neg_h", {"w": 2, "h": -2}),
            ("double_neg", {"w": -2, "h": -2}),
        ):
            with self.subTest(case=label):
                mutated = _patch_record(self.valid_data, 2, **patch)
                self.assertFalse(vlw_codec.verify_vlw(mutated, 3, 16, 13, 3, None))

    def test_negative_and_non_strictly_increasing_codepoints(self):
        # 负码点
        neg_u = _patch_record(self.valid_data, 0, u=-5)
        self.assertFalse(vlw_codec.verify_vlw(neg_u, 3, 16, 13, 3, None))

        # 乱序（record 1 的码点大于 record 2）
        unsorted = _patch_record(self.valid_data, 1, u=0x0050)
        self.assertFalse(vlw_codec.verify_vlw(unsorted, 3, 16, 13, 3, None))

        # 重复码点（record 1 与 record 0 相同）
        duplicate = _patch_record(self.valid_data, 1, u=0x0020)
        self.assertFalse(vlw_codec.verify_vlw(duplicate, 3, 16, 13, 3, None))

    def test_bitmap_overflow_early_and_late_glyph(self):
        # 前 5 个字形内位图越界（i < 5 分支）
        early_overflow = _patch_record(self.valid_data, 1, w=100, h=100)
        self.assertFalse(vlw_codec.verify_vlw(early_overflow, 3, 16, 13, 3, None))

        # 第 6 个字形位图越界（i >= 5 分支）
        six_glyphs = [(0x41 + i, b"\xff", 1, 1, 8, 8, 0) for i in range(6)]
        _, six_data = vlw_codec.build_vlw(six_glyphs, 16, 12, 4, "six_16")
        late_overflow = _patch_record(six_data, 5, w=50, h=50)
        self.assertFalse(vlw_codec.verify_vlw(late_overflow, 6, 16, 12, 4, None))

    def test_trailer_corruption_branches(self):
        # 定位 trailer 起始位置（header 24 + 3*28 + 10 字节位图 = 118）
        trailer_pos = 24 + 3 * 28 + 10
        body = self.valid_data[:trailer_pos]

        bad_trailers = {
            "empty_trailer": b"",
            "name_len_truncated": b"\x00",
            "name_body_truncated": struct.pack(">H", 10) + b"short",
            "invalid_name_utf8": struct.pack(">H", 2) + b"\xff\xfe" + struct.pack(">H", 0) + b"\x01",
            "psname_len_truncated": struct.pack(">H", 1) + b"a" + b"\x00",
            "psname_body_truncated": struct.pack(">H", 1) + b"a" + struct.pack(">H", 5) + b"xy",
            "invalid_psname_utf8": (
                struct.pack(">H", 1) + b"a" + struct.pack(">H", 2) + b"\xff\xfe" + b"\x01"
            ),
            "missing_smooth_byte": struct.pack(">H", 1) + b"a" + struct.pack(">H", 0),
            "trailing_extra_bytes": (
                struct.pack(">H", 1) + b"a" + struct.pack(">H", 0) + b"\x01\x00"
            ),
            "invalid_smooth_flag": struct.pack(">H", 1) + b"a" + struct.pack(">H", 0) + b"\x02",
        }
        for label, bad_trailer in bad_trailers.items():
            with self.subTest(case=label):
                self.assertFalse(vlw_codec.verify_vlw(body + bad_trailer, 3, 16, 13, 3, None))


if __name__ == "__main__":
    unittest.main()
