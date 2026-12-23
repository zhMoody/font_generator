"""
VLW 字库生成器 - Canvas 图标卡片网格绘制与 LRU 位图缓存
"""
from collections import OrderedDict
from pathlib import Path
import tkinter as tk

from PIL import Image, ImageDraw, ImageFont, ImageTk

from ..theme import (
    ACCENT,
    ACCENT_BORDER,
    ACCENT_CONTRAST,
    ACCENT_SOFT,
    ACCENT_STRONG,
    INK,
    INK_2,
    INK_3,
    LINE_STRONG,
    SURFACE,
    SURFACE_2,
    pick,
)

# 单张卡片水平布局基准常量（未缩放逻辑像素），作为绘制与文本宽度计算的统一来源
TILE_CB_PAD_X = 11
TILE_CB_SIZE = 16
TILE_CB_TO_BOX = 10
TILE_ICON_BOX = 32
TILE_BOX_TO_TEXT = 10
TILE_TEXT_PAD_RIGHT = 7
TILE_NON_TEXT_W = (
    TILE_CB_PAD_X
    + TILE_CB_SIZE
    + TILE_CB_TO_BOX
    + TILE_ICON_BOX
    + TILE_BOX_TO_TEXT
    + TILE_TEXT_PAD_RIGHT
)


def tile_text_max_width(tile_w, scale=1.0):
    """根据卡片布局常量计算图标名称可用的最大像素宽度"""
    return max(0.0, tile_w - round(TILE_NON_TEXT_W * scale))


def hit_test_grid(x, y, scroll_y, pad_x, pad_y, cols, tile_w, tile_h, gap, count):
    """根据画布坐标与网格几何参数计算命中的卡片索引，未命中返回 None"""
    if count <= 0:
        return None
    content_y = y + scroll_y - pad_y
    content_x = x - pad_x
    if content_y < 0 or content_x < 0:
        return None
    stride = tile_h + gap
    row = int(content_y // stride)
    if content_y - row * stride > tile_h:
        return None
    col_stride = tile_w + gap
    col = int(content_x // col_stride)
    if col < 0 or col >= cols or (content_x - col * col_stride) > tile_w:
        return None
    idx = row * cols + col
    return idx if 0 <= idx < count else None


def ellipsis_text(text, max_px, font, cache):
    """按给定字体像素宽度二分截断文本并缓存结果"""
    bucket = int(max_px)
    if bucket <= 16:
        return "…"
    cache_key = (text, bucket)
    cached = cache.get(cache_key)
    if cached is not None:
        return cached
    if font.measure(text) <= bucket:
        result = text
    else:
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if font.measure(text[:mid] + "…") <= bucket:
                lo = mid
            else:
                hi = mid - 1
        result = text[:lo] + "…"
    if len(cache) > 4096:
        cache.clear()
    cache[cache_key] = result
    return result


class IconPhotoCache:
    """按 glyph bbox 居中渲染的图标 PhotoImage LRU 缓存，限制句柄数量"""

    def __init__(self, max_size=256):
        self._max_size = max(1, int(max_size))
        self._cache = OrderedDict()
        self._font = None
        self._font_path = None
        self._pixel_size = 15

    @staticmethod
    def _calc_pixel_size(scale):
        return max(12, round(15 * scale))

    @staticmethod
    def _calc_box_size(scale):
        return max(18, round(20 * scale))

    def ensure_capacity(self, min_size):
        """按当前视口容量按需扩容 LRU 上限，防止单帧淘汰当前可见图片"""
        min_size = int(min_size)
        if min_size > self._max_size:
            self._max_size = min_size

    def set_font(self, font_path, scale=1.0):
        """切换图标字体或缩放比例时加载字体并清空缓存；参数未变时直接短路"""
        px = self._calc_pixel_size(scale)
        if (
            font_path == self._font_path
            and px == self._pixel_size
            and (self._font is not None or not font_path)
        ):
            return
        self._font_path = font_path
        self._pixel_size = px
        self._font = None
        if font_path and Path(font_path).is_file():
            try:
                self._font = ImageFont.truetype(font_path, px)
            except OSError:
                self._font = None
        self.clear()

    def clear(self):
        self._cache.clear()

    def _put(self, key, value):
        self._cache[key] = value
        self._cache.move_to_end(key)
        while len(self._cache) > self._max_size:
            self._cache.popitem(last=False)

    def get(self, code, selected, scale=1.0, master=None):
        """获取指定码位与选中态的图标 PhotoImage；缺失字形时缓存并返回 None"""
        box = self._calc_box_size(scale)
        expected_px = self._calc_pixel_size(scale)
        if self._font_path and expected_px != self._pixel_size:
            self.set_font(self._font_path, scale=scale)

        hex_c = pick(ACCENT_STRONG) if selected else pick(INK_2)
        key = (code, selected, box, hex_c)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        if self._font is None:
            return None
        try:
            rgb = tuple(int(hex_c[i:i + 2], 16) for i in (1, 3, 5)) + (255,)
            # 在足够大的临时画布渲染后再按真实 bbox 居中贴回，避免图标偏位或切边
            pad = box
            tmp = Image.new("RGBA", (box + pad * 2, box + pad * 2), (0, 0, 0, 0))
            ImageDraw.Draw(tmp).text((pad, pad), chr(code), font=self._font, fill=rgb)
            bbox = tmp.getbbox()
            if bbox is None:
                # 字体缺失该字形或无可见像素时缓存 None，由绘制层回退到十六进制码位占位符
                self._put(key, None)
                return None

            img = Image.new("RGBA", (box, box), (0, 0, 0, 0))
            glyph = tmp.crop(bbox)
            gw, gh = glyph.size
            if gw > box or gh > box:
                ratio = min(box / gw, box / gh)
                glyph = glyph.resize(
                    (max(1, round(gw * ratio)), max(1, round(gh * ratio))),
                    Image.Resampling.LANCZOS,
                )
                gw, gh = glyph.size
            img.paste(glyph, ((box - gw) // 2, (box - gh) // 2), glyph)
            photo = ImageTk.PhotoImage(img, master=master)
            self._put(key, photo)
            return photo
        except Exception:
            return None


def round_rect(canvas, x1, y1, x2, y2, r, **kwargs):
    """在 Tk Canvas 上绘制直边平滑圆角矩形（重复切点保持直边不鼓包）"""
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [
        x1 + r, y1, x1 + r, y1,
        x2 - r, y1, x2 - r, y1,
        x2, y1,
        x2, y1 + r, x2, y1 + r,
        x2, y2 - r, x2, y2 - r,
        x2, y2,
        x2 - r, y2, x2 - r, y2,
        x1 + r, y2, x1 + r, y2,
        x1, y2,
        x1, y2 - r, x1, y2 - r,
        x1, y1 + r, x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(pts, smooth=True, splinesteps=12, **kwargs)


def current_palette():
    """取出当前浅/深色主题下绘制卡片所需的色值字典"""
    return {
        "surf": pick(SURFACE),
        "surf2": pick(SURFACE_2),
        "ink": pick(INK),
        "ink3": pick(INK_3),
        "line_s": pick(LINE_STRONG),
        "acc": pick(ACCENT),
        "acc_s": pick(ACCENT_STRONG),
        "acc_soft": pick(ACCENT_SOFT),
        "acc_bd": pick(ACCENT_BORDER),
        "acc_ct": pick(ACCENT_CONTRAST),
    }


def draw_icon_tile(
    canvas,
    x1,
    y1,
    x2,
    y2,
    name_text,
    code,
    selected,
    hovered,
    photo,
    pal,
    name_font,
    code_font,
    placeholder_font,
    scale=1.0,
    tag=None,
):
    """绘制单张圆角图标卡片（支持 HiDPI 缩放与按 tag 局部重绘）"""
    cy = (y1 + y2) / 2
    tag_kw = {"tags": (tag,)} if tag else {}

    # 1. 圆角卡片背景
    if selected:
        bg, bd = pal["acc_soft"], pal["acc_bd"]
    elif hovered:
        bg, bd = pal["surf"], pal["line_s"]
    else:
        bg, bd = pal["surf2"], pal["surf2"]
    round_rect(canvas, x1, y1, x2, y2, 11 * scale, fill=bg, outline=bd, width=1, **tag_kw)

    # 2. 圆角复选框 (16x16 * scale)
    cb_size = TILE_CB_SIZE * scale
    bx1 = x1 + TILE_CB_PAD_X * scale
    by1 = cy - cb_size / 2
    bx2, by2 = bx1 + cb_size, by1 + cb_size
    if selected:
        round_rect(canvas, bx1, by1, bx2, by2, 5 * scale, fill=pal["acc"], outline=pal["acc"], width=1, **tag_kw)
        canvas.create_line(
            bx1 + 4 * scale, cy,
            bx1 + 7 * scale, cy + 3 * scale,
            bx2 - 3.5 * scale, cy - 3.5 * scale,
            fill=pal["acc_ct"], width=max(1.5, 1.8 * scale),
            capstyle=tk.ROUND, joinstyle=tk.ROUND, **tag_kw,
        )
    else:
        round_rect(canvas, bx1, by1, bx2, by2, 5 * scale, fill=pal["surf"], outline=pal["line_s"], width=1.2, **tag_kw)

    # 3. 图标方盒 (32x32 * scale)
    box_size = TILE_ICON_BOX * scale
    gx1 = bx2 + TILE_CB_TO_BOX * scale
    gy1 = cy - box_size / 2
    gx2, gy2 = gx1 + box_size, gy1 + box_size
    round_rect(canvas, gx1, gy1, gx2, gy2, 8 * scale, fill=pal["surf"], outline="", width=0, **tag_kw)
    if photo:
        canvas.create_image((gx1 + gx2) / 2, cy, image=photo, **tag_kw)
    else:
        canvas.create_text(
            (gx1 + gx2) / 2, cy, text=f"{code:04X}",
            font=placeholder_font, fill=pal["acc_s"] if selected else pal["ink3"], **tag_kw,
        )

    # 4. 图标名称 + 等宽码位（随 scale 调整行距防止 HiDPI 重叠）
    tx = gx2 + TILE_BOX_TO_TEXT * scale
    canvas.create_text(tx, cy - 9 * scale, anchor="w", text=name_text, font=name_font, fill=pal["ink"], **tag_kw)
    canvas.create_text(
        tx, cy + 10 * scale, anchor="w", text=f"U+{code:04X}",
        font=code_font, fill=pal["acc_s"] if selected else pal["ink3"], **tag_kw,
    )
