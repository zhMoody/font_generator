"""内置图标列表与默认字符集数据完整性单元测试"""
import unicodedata
import unittest

from core import icons_data


class TestIconsData(unittest.TestCase):
    def test_mdl2_icons_valid_pua_range_and_unique_codes(self):
        codes = set()
        for name, code in icons_data.MDL2_ICONS:
            self.assertIsInstance(name, str)
            self.assertTrue(name.strip(), "图标名不能为空")
            # 确保不存在旧版粘连的畸形名称
            self.assertNotIn("F61B", name)
            self.assertTrue(0xE000 <= code <= 0xF8FF, f"图标 {name} 码位越界: 0x{code:04X}")
            self.assertNotIn(code, codes, f"存在重复图标码位: 0x{code:04X} ({name})")
            codes.add(code)

    def test_fixed_sim_and_asticker2_entries(self):
        by_code = {code: name for name, code in icons_data.MDL2_ICONS}
        self.assertEqual(by_code.get(0xF4AA), "ASticker2")
        self.assertNotIn(0xFF4A, by_code)
        self.assertEqual(by_code.get(0xF61A), "SIMLock")
        self.assertEqual(by_code.get(0xF61B), "eSIM")
        self.assertEqual(by_code.get(0xF61C), "eSIMNoProfile")
        self.assertEqual(by_code.get(0xF61D), "eSIMLocked")
        self.assertEqual(by_code.get(0xF61E), "eSIMBusy")

    def test_default_chinese_has_no_duplicates(self):
        self.assertEqual(len(icons_data.DEFAULT_CHINESE), len(set(icons_data.DEFAULT_CHINESE)))

    def test_punctuation_has_no_duplicates_and_no_control_chars(self):
        punct = icons_data.PUNCTUATION
        self.assertEqual(len(punct), len(set(punct)), "PUNCTUATION 不应包含重复字符")
        forbidden_categories = {"Cc", "Cf", "Cs", "Zl", "Zp"}
        for ch in punct:
            cat = unicodedata.category(ch)
            self.assertNotIn(
                cat,
                forbidden_categories,
                f"PUNCTUATION 包含控制或不可见格式字符: U+{ord(ch):04X} ({cat})",
            )


if __name__ == "__main__":
    unittest.main()
