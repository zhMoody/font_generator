"""图标网格几何计算、截断与 PhotoImage LRU 缓存无窗口单元测试"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageFont

from ui.widgets import icon_grid_draw as draw_mod


class _StubMeasureFont:
    """按固定单字宽估算像素长度的轻量字体替身"""

    def __init__(self, char_width=10):
        self._cw = char_width

    def measure(self, text):
        return len(text) * self._cw


class TestGridGeometryAndEllipsis(unittest.TestCase):
    def test_tile_text_max_width_scales_and_clamps(self):
        self.assertEqual(draw_mod.tile_text_max_width(200, 1.0), 200 - draw_mod.TILE_NON_TEXT_W)
        self.assertEqual(
            draw_mod.tile_text_max_width(300, 1.5),
            300 - round(draw_mod.TILE_NON_TEXT_W * 1.5),
        )
        # 卡片过窄时返回 0.0 而非负数
        self.assertEqual(draw_mod.tile_text_max_width(20, 1.0), 0.0)

    def test_hit_test_grid_boundaries_and_scroll(self):
        # 网格参数：pad=(10, 20), 3 列, tile=100x40, gap=8, count=5（第 2 行只有 2 张）
        params = dict(pad_x=10, pad_y=20, cols=3, tile_w=100, tile_h=40, gap=8, count=5)

        # 空列表直接返回 None
        self.assertIsNone(draw_mod.hit_test_grid(15, 25, 0, **{**params, "count": 0}))

        # 落在 padding 区域外
        self.assertIsNone(draw_mod.hit_test_grid(9, 25, 0, **params))
        self.assertIsNone(draw_mod.hit_test_grid(15, 19, 0, **params))

        # 命中首张(0)、第 0 行第 2 列(2)、末张(4)
        self.assertEqual(draw_mod.hit_test_grid(10, 20, 0, **params), 0)
        self.assertEqual(draw_mod.hit_test_grid(110, 60, 0, **params), 0)
        self.assertEqual(draw_mod.hit_test_grid(226, 20, 0, **params), 2)
        self.assertEqual(draw_mod.hit_test_grid(120, 70, 0, **params), 4)

        # 命中水平 gap (x=111..117) 与垂直 gap (y=61..67) 返回 None
        self.assertIsNone(draw_mod.hit_test_grid(114, 30, 0, **params))
        self.assertIsNone(draw_mod.hit_test_grid(50, 64, 0, **params))

        # 超出列数或落在最后一行空位（idx=5 >= count）返回 None
        self.assertIsNone(draw_mod.hit_test_grid(350, 30, 0, **params))
        self.assertIsNone(draw_mod.hit_test_grid(230, 70, 0, **params))

        # 滚动 scroll_y=48（恰好一行 stride）后，顶部 y=25 命中第 1 行第 0 列 (idx=3)
        self.assertEqual(draw_mod.hit_test_grid(15, 25, 48, **params), 3)

    def test_ellipsis_text_truncates_and_caches(self):
        font = _StubMeasureFont(char_width=10)
        cache = {}
        self.assertEqual(draw_mod.ellipsis_text("Wifi", 16, font, cache), "…")
        self.assertEqual(draw_mod.ellipsis_text("Wifi", 50, font, cache), "Wifi")
        self.assertEqual(draw_mod.ellipsis_text("VeryLongIconName", 60, font, cache), "VeryL…")
        # 命中缓存后直接复用
        self.assertIn(("VeryLongIconName", 60), cache)


class TestIconPhotoCache(unittest.TestCase):
    def _setup_cache_with_fake_font(self, cache, font_path="/fake/icons.ttf", scale=1.0):
        """使用临时存在的占位路径与默认 Pillow 位图字体初始化缓存，避免依赖系统字体"""
        cache._font_path = font_path
        cache._pixel_size = cache._calc_pixel_size(scale)
        cache._font = ImageFont.load_default()

    def test_missing_glyph_returns_none_and_caches_miss(self):
        cache = draw_mod.IconPhotoCache(max_size=16)
        self._setup_cache_with_fake_font(cache)

        with (
            mock.patch.object(draw_mod, "pick", side_effect=lambda pair: pair[0]),
            mock.patch.object(draw_mod.ImageTk, "PhotoImage") as mock_photo,
            mock.patch.object(Image.Image, "getbbox", return_value=None) as mock_bbox,
        ):
            first = cache.get(0xE701, selected=False, scale=1.0)
            second = cache.get(0xE701, selected=False, scale=1.0)

        self.assertIsNone(first)
        self.assertIsNone(second)
        # 第一次渲染发现 bbox is None 后应缓存 None，第二次直接命中缓存不再渲染
        self.assertEqual(mock_bbox.call_count, 1)
        mock_photo.assert_not_called()

    def test_theme_colors_use_distinct_cache_keys(self):
        cache = draw_mod.IconPhotoCache(max_size=16)
        self._setup_cache_with_fake_font(cache)

        created = []

        def fake_photo(img, master=None):
            token = f"photo_{len(created)}"
            created.append((token, img.size, master))
            return token

        with mock.patch.object(draw_mod.ImageTk, "PhotoImage", side_effect=fake_photo):
            # 浅色主题
            with mock.patch.object(draw_mod, "pick", side_effect=lambda pair: pair[0]):
                light_a = cache.get(ord("A"), selected=False, scale=1.0)
                light_a_again = cache.get(ord("A"), selected=False, scale=1.0)
            # 切换深色主题后颜色变化，应生成新的缓存条目而不复用浅色图片
            with mock.patch.object(draw_mod, "pick", side_effect=lambda pair: pair[1]):
                dark_a = cache.get(ord("A"), selected=False, scale=1.0)
                dark_a_sel = cache.get(ord("A"), selected=True, scale=1.0)

        self.assertEqual(light_a, light_a_again)
        self.assertNotEqual(light_a, dark_a)
        self.assertNotEqual(dark_a, dark_a_sel)
        self.assertEqual(len(created), 3)
        self.assertEqual(len(cache._cache), 3)

    def test_set_font_short_circuits_on_same_params_and_clears_on_change(self):
        cache = draw_mod.IconPhotoCache(max_size=16)
        with tempfile.TemporaryDirectory() as tmp:
            fp1 = str(Path(tmp) / "f1.ttf")
            fp2 = str(Path(tmp) / "f2.ttf")
            Path(fp1).write_bytes(b"stub")
            Path(fp2).write_bytes(b"stub")

            fake_font_obj = ImageFont.load_default()
            with mock.patch.object(
                draw_mod.ImageFont, "truetype", return_value=fake_font_obj
            ) as mock_tt:
                cache.set_font(fp1, scale=1.0)
                self.assertEqual(mock_tt.call_count, 1)

                cache._put(("k",), "val")
                # 同路径同像素尺寸应短路：既不重载字体也不清空缓存
                cache.set_font(fp1, scale=1.0)
                self.assertEqual(mock_tt.call_count, 1)
                self.assertIn(("k",), cache._cache)

                # 缩放变化导致 pixel_size 变化：重新加载并清空缓存
                cache.set_font(fp1, scale=2.0)
                self.assertEqual(mock_tt.call_count, 2)
                self.assertEqual(len(cache._cache), 0)

                # 切换路径：重新加载并清空缓存
                cache._put(("k2",), "val2")
                cache.set_font(fp2, scale=2.0)
                self.assertEqual(mock_tt.call_count, 3)
                self.assertEqual(len(cache._cache), 0)

    def test_ensure_capacity_expands_without_eviction_and_lru_evicts_when_capped(self):
        cache = draw_mod.IconPhotoCache(max_size=2)
        self._setup_cache_with_fake_font(cache)

        seq = iter(f"p{i}" for i in range(10))
        with (
            mock.patch.object(draw_mod, "pick", side_effect=lambda pair: pair[0]),
            mock.patch.object(draw_mod.ImageTk, "PhotoImage", side_effect=lambda _i, master=None: next(seq)),
        ):
            p_a = cache.get(ord("A"), selected=False)
            p_b = cache.get(ord("B"), selected=False)
            self.assertEqual(len(cache._cache), 2)

            # 扩容到 4 后继续写入 2 条，前 2 条都不应被淘汰
            cache.ensure_capacity(4)
            cache.ensure_capacity(1)  # 小于当前上限时不得缩容
            self.assertEqual(cache._max_size, 4)

            p_c = cache.get(ord("C"), selected=False)
            p_d = cache.get(ord("D"), selected=False)
            self.assertEqual(len(cache._cache), 4)
            # 再次访问 A，验证仍在缓存中并刷新其 LRU 位置
            self.assertEqual(cache.get(ord("A"), selected=False), p_a)

            # 写入第 5 条 E，应淘汰最久未使用的 B，保留 A/C/D/E
            p_e = cache.get(ord("E"), selected=False)
            self.assertEqual(len(cache._cache), 4)
            cached_vals = set(cache._cache.values())
            self.assertNotIn(p_b, cached_vals)
            self.assertEqual(cached_vals, {p_a, p_c, p_d, p_e})


if __name__ == "__main__":
    unittest.main()
