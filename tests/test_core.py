"""核心字库生成与 VLW v11 编解码单元测试"""
import os
import struct
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from core import font_utils
from core import generator as core


def _pick_system_ttf():
    """优先选取非等宽比例字体，避免等宽字体导致窄字符前进宽度断言脆弱"""
    _, font_map = font_utils.scan_system_fonts()
    fallback = None
    for path in font_map.values():
        p = Path(path)
        if not (p.is_file() and p.suffix.lower() in (".ttf", ".otf", ".ttc")):
            continue
        font = core.find_font(str(p), 32)
        if font is None:
            continue
        if fallback is None:
            fallback = str(p)
        # 比较 '.' 与 'W' 宽度，优先选择比例字体
        dot_w = font.getlength(".")
        wide_w = font.getlength("W")
        if 0 < dot_w < 16 and wide_w > dot_w * 1.5:
            return str(p)
    return fallback


class TestValidationAndFindFont(unittest.TestCase):
    def test_validate_output_name_accepts_valid_c_identifiers(self):
        self.assertEqual(core.validate_output_name("myfont"), "myfont")
        self.assertEqual(core.validate_output_name("  _font_16 "), "_font_16")

    def test_validate_output_name_rejects_invalid_and_traversal(self):
        for bad in ("", "   ", "my-font", "16px", "字体", "my font", "../evil", "a/b"):
            with self.assertRaises(ValueError, msg=f"应拒绝非法名称: {bad!r}"):
                core.validate_output_name(bad)

    def test_validate_font_size_and_offset_bounds(self):
        self.assertEqual(core.validate_font_size(16), 16)
        for bad_sz in (-10, 0, 7, 129, 9999, True, "16"):
            with self.assertRaises(ValueError):
                core.validate_font_size(bad_sz)

        self.assertEqual(core.validate_offset(-10), -10)
        for bad_off in (-65, 65, False, "0"):
            with self.assertRaises(ValueError):
                core.validate_offset(bad_off)

    def test_filter_printable_chars_keeps_spaces_and_drops_controls(self):
        raw = "A \u3000中\r\n\t\x7f\u0085\u200b\ufeffB"
        self.assertEqual(core._filter_printable_chars(raw), "A \u3000中B")

    def test_load_truetype_rejects_non_positive_size_without_raising(self):
        ttf_path = _pick_system_ttf() or "/nonexistent/font.ttf"
        for bad_size in (0, -1, -16, True, False):
            self.assertIsNone(core._load_truetype(ttf_path, bad_size))

    def test_find_font_returns_none_instead_of_pillow_default(self):
        # 显式传入不存在路径时必须返回 None，不得回退 ImageFont.load_default()
        self.assertIsNone(core.find_font("/path/does/not/exist/missing.ttf", 16))

        # 系统目录为空时自动查找也必须返回 None
        with mock.patch.object(core, "system_font_dirs", return_value=[]):
            self.assertIsNone(core.find_font(None, 16, for_icons=False))
            self.assertIsNone(core.find_font(None, 16, for_icons=True))

    def test_find_font_does_not_pick_non_cjk_noto_font(self):
        arabic = Path("/fake/fonts/NotoSansArabic-Regular.ttf")
        cjk = Path("/fake/fonts/NotoSansCJKsc-Regular.otf")
        loaded_paths = []

        def fake_load(path_str, _size):
            loaded_paths.append(path_str)
            return f"loaded:{Path(path_str).name}"

        with (
            mock.patch.object(
                core, "iter_system_font_files", return_value=[(arabic, False), (cjk, False)]
            ),
            mock.patch.object(core, "_load_truetype", side_effect=fake_load),
        ):
            picked = core.find_font(None, 16, for_icons=False)

        self.assertEqual(picked, "loaded:NotoSansCJKsc-Regular.otf")
        self.assertEqual(loaded_paths, [str(cjk)])

        # 仅有非中文 Noto 字体时必须返回 None
        with (
            mock.patch.object(core, "iter_system_font_files", return_value=[(arabic, False)]),
            mock.patch.object(core, "_load_truetype", side_effect=fake_load),
        ):
            self.assertIsNone(core.find_font(None, 16, for_icons=False))


class TestVlwGeneration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ttf_path = _pick_system_ttf()

    def test_generate_font_dedup_collision_passes_verify(self):
        if not self.ttf_path:
            self.skipTest("当前环境无可用系统字体")
        with tempfile.TemporaryDirectory() as tmp:
            logs = []
            # 文本字符与选中图标共用同一码位 'A'(0x41)，验证去重后 gCount 与校验一致
            count = core.generate_font(
                output_dir=tmp,
                output_name="dedup_test_16",
                font_size=16,
                font_path=self.ttf_path,
                icon_font_path=self.ttf_path,
                custom_chars="A B\n\t\r",
                include_ascii=False,
                selected_icons=[("LetterA", ord("A")), ("LetterA_dup", ord("A"))],
                progress_callback=logs.append,
            )
            # 过滤 \n\t\r 后保留 'A'、' '(空位图)、'B' 共 3 个不重复码位
            self.assertEqual(count, 3)
            vlw_path = Path(tmp) / "dedup_test_16.vlw"
            h_path = Path(tmp) / "dedup_test_16.h"
            self.assertTrue(vlw_path.is_file())
            self.assertTrue(h_path.is_file())
            data = vlw_path.read_bytes()
            g_cnt, ver, f_size, _, _, _ = struct.unpack(">iiiiii", data[:24])
            self.assertEqual(g_cnt, 3)
            self.assertEqual(ver, 11)
            self.assertEqual(f_size, 16)
            self.assertTrue(any("VLW 格式验证通过" in line for line in logs))
            self.assertIn("const uint8_t dedup_test_16[] PROGMEM", h_path.read_text(encoding="utf-8"))

    def test_space_preserved_and_narrow_char_not_over_widened(self):
        if not self.ttf_path:
            self.skipTest("当前环境无可用系统字体")
        font = core.find_font(self.ttf_path, 32)
        self.assertIsNotNone(font)

        space_g = core.make_bitmap(font, " ", 32)
        self.assertIsNotNone(space_g)
        self.assertEqual(space_g[0], ord(" "))
        self.assertEqual(space_g[2], 0)
        self.assertEqual(space_g[3], 0)
        self.assertGreater(space_g[4], 0)

        dot_g = core.make_bitmap(font, ".", 32)
        self.assertIsNotNone(dot_g)
        # 32px 下句点前进宽度不应被强行拉宽到 16px（size // 2）
        if font.getlength(".") < font.getlength("W") * 0.8:
            self.assertLess(dot_g[4], 16)

    def test_offsets_apply_and_clamp_x_adv_at_least_one(self):
        if not self.ttf_path:
            self.skipTest("当前环境无可用系统字体")
        font = core.find_font(self.ttf_path, 24)
        self.assertIsNotNone(font)

        base_g = core.make_bitmap(font, "A", 24, x_adv_offset=0, dy_offset=0)
        shifted_g = core.make_bitmap(font, "A", 24, x_adv_offset=4, dy_offset=3)
        clamped_g = core.make_bitmap(font, "A", 24, x_adv_offset=-64, dy_offset=-2)
        self.assertIsNotNone(base_g)
        self.assertIsNotNone(shifted_g)
        self.assertIsNotNone(clamped_g)

        self.assertEqual(shifted_g[4], base_g[4] + 4)
        self.assertEqual(shifted_g[5], base_g[5] + 3)
        self.assertGreaterEqual(clamped_g[4], 1)
        self.assertEqual(clamped_g[4], 1)
        self.assertEqual(clamped_g[5], base_g[5] - 2)

    def test_icons_only_uses_icon_size_in_vlw_header(self):
        if not self.ttf_path:
            self.skipTest("当前环境无可用系统字体")
        with tempfile.TemporaryDirectory() as tmp:
            count = core.generate_font(
                output_dir=tmp,
                output_name="icons_only_32",
                font_size=16,
                icon_font_path=self.ttf_path,
                selected_icons=[("SampleA", ord("A")), ("SampleB", ord("B"))],
                icons_only=True,
                icon_size=32,
            )
            self.assertEqual(count, 2)
            data = (Path(tmp) / "icons_only_32.vlw").read_bytes()
            _, _, f_size, _, _, _ = struct.unpack(">iiiiii", data[:24])
            self.assertEqual(f_size, 32)

    def test_mixed_mode_empty_text_uses_icon_size_and_metrics(self):
        if not self.ttf_path:
            self.skipTest("当前环境无可用系统字体")
        ic_font = core.find_font(self.ttf_path, 28)
        self.assertIsNotNone(ic_font)
        ic_asc, ic_dsc = ic_font.getmetrics()

        with tempfile.TemporaryDirectory() as tmp:
            count = core.generate_font(
                output_dir=tmp,
                output_name="mixed_icons_only_28",
                font_size=16,
                font_path=self.ttf_path,
                icon_font_path=self.ttf_path,
                custom_chars="",
                include_ascii=False,
                icons_only=False,
                no_icons=False,
                icon_size=28,
                selected_icons=[("SampleA", ord("A"))],
            )
            self.assertEqual(count, 1)
            data = (Path(tmp) / "mixed_icons_only_28.vlw").read_bytes()
            _, _, f_size, _, asc, dsc = struct.unpack(">iiiiii", data[:24])
            self.assertEqual(f_size, 28)
            self.assertEqual(asc, ic_asc)
            self.assertEqual(dsc, ic_dsc)
            self.assertGreater(asc, 0)

    def test_mixed_mode_larger_icon_expands_header_metrics(self):
        if not self.ttf_path:
            self.skipTest("当前环境无可用系统字体")
        text_font = core.find_font(self.ttf_path, 16)
        ic_font = core.find_font(self.ttf_path, 36)
        self.assertIsNotNone(text_font)
        self.assertIsNotNone(ic_font)
        t_asc, t_dsc = text_font.getmetrics()
        ic_asc, ic_dsc = ic_font.getmetrics()

        with tempfile.TemporaryDirectory() as tmp:
            count = core.generate_font(
                output_dir=tmp,
                output_name="mixed_big_icon",
                font_size=16,
                icon_size=36,
                font_path=self.ttf_path,
                icon_font_path=self.ttf_path,
                custom_chars="A",
                include_ascii=False,
                selected_icons=[("BigB", ord("B"))],
            )
            self.assertEqual(count, 2)
            data = (Path(tmp) / "mixed_big_icon.vlw").read_bytes()
            _, _, f_size, _, asc, dsc = struct.unpack(">iiiiii", data[:24])
            self.assertEqual(f_size, 16)
            self.assertEqual(asc, max(t_asc, ic_asc))
            self.assertEqual(dsc, max(t_dsc, ic_dsc))
            self.assertGreaterEqual(asc, ic_asc)
            self.assertGreaterEqual(dsc, ic_dsc)

    def test_cancel_event_before_and_midway_leaves_no_files(self):
        if not self.ttf_path:
            self.skipTest("当前环境无可用系统字体")

        # 1. 预先置位取消事件
        with tempfile.TemporaryDirectory() as tmp:
            ev = threading.Event()
            ev.set()
            with self.assertRaisesRegex(RuntimeError, "已取消生成"):
                core.generate_font(
                    output_dir=tmp,
                    output_name="cancel_pre",
                    font_size=16,
                    font_path=self.ttf_path,
                    custom_chars="ABC",
                    include_ascii=False,
                    no_icons=True,
                    cancel_event=ev,
                )
            self.assertEqual(list(Path(tmp).iterdir()), [])

        # 2. 渲染中途置位取消事件
        with tempfile.TemporaryDirectory() as tmp:
            ev = threading.Event()
            calls = []

            def on_progress(msg):
                calls.append(msg)
                if len(calls) >= 2:
                    ev.set()

            with self.assertRaisesRegex(RuntimeError, "已取消生成"):
                core.generate_font(
                    output_dir=tmp,
                    output_name="cancel_mid",
                    font_size=16,
                    font_path=self.ttf_path,
                    custom_chars="ABCDEF",
                    include_ascii=False,
                    no_icons=True,
                    progress_callback=on_progress,
                    cancel_event=ev,
                )
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_empty_charset_raises_runtime_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError, "没有生成任何字符"):
                core.generate_font(
                    output_dir=tmp,
                    output_name="empty_set",
                    font_size=16,
                    custom_chars="",
                    include_ascii=False,
                    no_icons=True,
                )
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_atomic_write_cleans_temp_files_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            with mock.patch.object(os, "replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    core._atomic_write_outputs(out_dir, "atomic_fail", "// h\n", b"\x00\x01")
            # 异常后不得遗留 .tmp 或半成品文件
            self.assertEqual(list(out_dir.iterdir()), [])

    def test_verify_failure_blocks_disk_write(self):
        if not self.ttf_path:
            self.skipTest("当前环境无可用系统字体")
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(core, "_verify_vlw", return_value=False):
                with self.assertRaises(RuntimeError):
                    core.generate_font(
                        output_dir=tmp,
                        output_name="should_not_write",
                        font_size=16,
                        font_path=self.ttf_path,
                        custom_chars="A",
                        include_ascii=False,
                        no_icons=True,
                    )
            self.assertFalse((Path(tmp) / "should_not_write.vlw").exists())
            self.assertFalse((Path(tmp) / "should_not_write.h").exists())

    def test_invalid_icon_size_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                core.generate_font(
                    output_dir=tmp,
                    output_name="bad_icon_sz",
                    font_size=16,
                    icon_size=-10,
                )


if __name__ == "__main__":
    unittest.main()
