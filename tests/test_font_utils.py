"""字体扫描与排序单元测试"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import font_utils


class _FakeFontObj:
    """仅实现 getname() 的轻量字体对象，用于隔离真实字形解析"""

    def __init__(self, family, style="Regular"):
        self._family = family
        self._style = style

    def getname(self):
        return self._family, self._style


class _FakeRegKey:
    """模拟 winreg.OpenKey 返回的上下文管理器"""

    def __init__(self, entries):
        self._entries = entries

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _FakeWinreg:
    """确定性模拟 Windows winreg 模块"""

    HKEY_LOCAL_MACHINE = "HKLM"
    HKEY_CURRENT_USER = "HKCU"

    def __init__(self, hive_entries):
        self._hive_entries = hive_entries

    def OpenKey(self, hive, _path):
        if hive not in self._hive_entries:
            raise OSError("missing hive")
        return _FakeRegKey(self._hive_entries[hive])

    def EnumValue(self, key, index):
        if index >= len(key._entries):
            raise OSError("no more data")
        vn, vd = key._entries[index]
        return vn, vd, 1


class TestFontUtils(unittest.TestCase):
    def test_cjk_font_keyword_matching_case_insensitive_and_not_char_based(self):
        # 含字母 P/i/n/g/F/a 的英文字体不得被误判为中文字体
        self.assertFalse(font_utils._is_cjk_font_name("Arial"))
        self.assertFalse(font_utils._is_cjk_font_name("Helvetica Neue"))
        self.assertFalse(font_utils._is_cjk_font_name("Fira Code"))
        self.assertFalse(font_utils._is_cjk_font_name(".Aqua Kana"))

        # 常见中文字体及不同大小写组合均应命中
        for name in (
            "PingFang SC",
            "pingfang sc",
            "微软雅黑",
            "Hiragino Sans GB",
            "Noto Sans CJK SC",
            "noto sans cjk",
            "LXGW WENKAI",
            "source han sans",
            "霞鹜文楷",
        ):
            self.assertTrue(font_utils._is_cjk_font_name(name), msg=f"应识别为中文字体: {name}")

    def test_get_font_path_hit_miss_and_empty(self):
        fmap = {"PingFang SC": "/System/Library/Fonts/PingFang.ttc"}
        self.assertEqual(
            font_utils.get_font_path("PingFang SC", fmap),
            "/System/Library/Fonts/PingFang.ttc",
        )
        self.assertIsNone(font_utils.get_font_path("MissingFont", fmap))
        self.assertIsNone(font_utils.get_font_path("PingFang SC", {}))
        self.assertIsNone(font_utils.get_font_path("PingFang SC", None))

    def test_norm_path_key_dedups_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            real_file = Path(tmp) / "origin.ttf"
            real_file.write_bytes(b"ttf")
            link_file = Path(tmp) / "alias.ttf"
            try:
                os.symlink(real_file, link_file)
            except OSError:
                self.skipTest("当前环境不支持创建符号链接")
            self.assertEqual(
                font_utils._norm_path_key(str(real_file)),
                font_utils._norm_path_key(str(link_file)),
            )

    def test_unique_display_name_prevents_silent_overwrite(self):
        font_map = {"TestFont": "/a.ttf"}
        name2 = font_utils._unique_display_name("TestFont", "test_reg", "Regular", False, font_map)
        self.assertEqual(name2, "TestFont (Regular)")
        font_map[name2] = "/b.ttf"

        name3 = font_utils._unique_display_name("TestFont", "test_alt", "Regular", False, font_map)
        self.assertEqual(name3, "TestFont (Regular, test_alt)")
        font_map[name3] = "/c.ttf"

        name4 = font_utils._unique_display_name("TestFont", "test_alt", "Regular", False, font_map)
        self.assertEqual(name4, "TestFont (Regular, test_alt) #2")

    def test_scan_windows_registry_filters_expands_and_dedups(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            sys_dir = base / "sys_fonts"
            user_dir = base / "user_fonts"
            env_dir = base / "env_fonts"
            for d in (sys_dir, user_dir, env_dir):
                d.mkdir()

            rel_ttf = sys_dir / "rel_valid.ttf"
            bad_fon = sys_dir / "legacy.fon"
            bad_pfm = sys_dir / "old.pfm"
            env_ttf = env_dir / "from_env.ttf"
            dup_ttf = user_dir / "already_seen.ttf"
            user_otf = user_dir / "user_valid.otf"
            for p in (rel_ttf, bad_fon, bad_pfm, env_ttf, dup_ttf, user_otf):
                p.write_bytes(b"stub")

            env_ref = (
                "%TEST_FONT_ENV_DIR%/from_env.ttf"
                if os.name == "nt"
                else "$TEST_FONT_ENV_DIR/from_env.ttf"
            )
            fake_reg = _FakeWinreg(
                {
                    _FakeWinreg.HKEY_LOCAL_MACHINE: [
                        ("Legacy Bitmap", "legacy.fon"),
                        ("Old Type1", "old.pfm"),
                        ("Rel Font (TrueType)", "rel_valid.ttf"),
                        ("Env Font (TrueType)", env_ref),
                        ("Missing Font (TrueType)", "does_not_exist.ttf"),
                    ],
                    _FakeWinreg.HKEY_CURRENT_USER: [
                        ("Dup Font (TrueType)", str(dup_ttf)),
                        ("User Font (OpenType)", str(user_otf)),
                    ],
                }
            )

            font_map = {"PreExisting": str(dup_ttf)}
            seen_paths = {font_utils._norm_path_key(str(dup_ttf))}

            def fake_truetype(path_str, _size, **_kwargs):
                return _FakeFontObj(Path(path_str).stem, "Regular")

            with (
                mock.patch.dict(os.environ, {"TEST_FONT_ENV_DIR": str(env_dir)}),
                mock.patch.object(font_utils, "winreg", fake_reg),
                mock.patch.object(
                    font_utils,
                    "system_font_dirs",
                    return_value=[(sys_dir, False), (user_dir, True)],
                ),
                mock.patch.object(font_utils.ImageFont, "truetype", side_effect=fake_truetype),
            ):
                font_utils._scan_windows_registry(font_map, seen_paths)

            self.assertIn("Rel Font", font_map)
            self.assertIn("Env Font", font_map)
            self.assertIn("User Font", font_map)
            self.assertNotIn("Legacy Bitmap", font_map)
            self.assertNotIn("Old Type1", font_map)
            self.assertNotIn("Dup Font", font_map)
            self.assertNotIn("Missing Font", font_map)
            self.assertEqual(font_map["Env Font"], str(env_ttf))
            self.assertIn(font_utils._norm_path_key(str(env_ttf)), seen_paths)

    def test_macos_dot_private_fonts_hidden_deterministically(self):
        with tempfile.TemporaryDirectory() as tmp:
            dot_font = Path(tmp) / "sf_private.ttf"
            pub_font = Path(tmp) / "public_sans.ttf"
            dot_font.write_bytes(b"stub")
            pub_font.write_bytes(b"stub")

            def fake_truetype(path_str, _size, **_kwargs):
                if Path(path_str).name == "sf_private.ttf":
                    return _FakeFontObj(".SF NS", "Regular")
                return _FakeFontObj("Public Sans", "Regular")

            with (
                mock.patch.object(sys, "platform", "darwin"),
                mock.patch.object(font_utils, "winreg", None),
                mock.patch.object(
                    font_utils, "system_font_dirs", return_value=[(Path(tmp), False)]
                ),
                mock.patch.object(font_utils.ImageFont, "truetype", side_effect=fake_truetype),
            ):
                names, fmap = font_utils.scan_system_fonts()

            self.assertEqual(names, ["Public Sans"])
            self.assertNotIn(".SF NS", fmap)

    def test_scan_handles_permission_error(self):
        # 权限异常的目录不应导致扫描崩溃
        bad_dir = mock.MagicMock()
        bad_dir.exists.return_value = True
        bad_dir.iterdir.side_effect = PermissionError("denied")
        bad_dir.rglob.side_effect = PermissionError("denied")
        with mock.patch.object(font_utils, "system_font_dirs", return_value=[(bad_dir, False)]):
            with mock.patch.object(font_utils, "winreg", None):
                names, fmap = font_utils.scan_system_fonts()
                self.assertEqual(names, [])
                self.assertEqual(fmap, {})


if __name__ == "__main__":
    unittest.main()
