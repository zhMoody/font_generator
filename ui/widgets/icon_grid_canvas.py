"""
VLW 字库生成器 - 虚拟多列图标网格画布（布局、安全滚轮、命中测试与合帧渲染）
"""
import sys
import tkinter as tk
import tkinter.font as tkfont

import customtkinter as ctk

from .icon_grid_draw import (
    IconPhotoCache,
    current_palette,
    draw_icon_tile,
    ellipsis_text,
    hit_test_grid,
    tile_text_max_width,
)
from ..theme import INK_3, LINE_STRONG, SURFACE, mono_family, pick, ui_family

try:
    from ...core.icons_data import MDL2_ICONS
except ImportError:
    from core.icons_data import MDL2_ICONS


class IconGridCanvas:
    """基于 Tk Canvas 的自适应多列虚拟图标网格视图"""

    BASE_TILE_H = 56
    BASE_GAP = 8
    BASE_MIN_TILE_W = 190
    PAD_X = 2
    PAD_Y = 4

    def __init__(self, parent, is_selected, on_toggle, on_destroy=None):
        self._parent = parent
        self._is_selected = is_selected
        self._on_toggle = on_toggle
        self._on_destroy_cb = on_destroy

        self._photo_cache = IconPhotoCache(max_size=256)
        self._visible_photos = {}
        self._icon_font_path = None
        self._indices = list(range(len(MDL2_ICONS)))
        self._empty_message = "没有找到匹配的图标"

        self._scale = 1.0
        self._tile_h = self.BASE_TILE_H
        self._gap = self.BASE_GAP
        self._min_tile_w = self.BASE_MIN_TILE_W
        self._scroll_y = 0.0
        self._cols = 4
        self._tile_w = 210.0
        self._hover_idx = None
        self._focus_idx = None
        self._ellipsis_cache = {}
        self._visible_range = (0, -1)

        self._destroyed = False
        self._render_job = None
        self._init_render_job = None

        # 使用负像素尺寸，避免 Windows HiDPI 下正 pt 值与像素卡片尺寸脱节
        self._name_font = tkfont.Font(family=ui_family(), size=-13, weight="bold")
        self._code_font = tkfont.Font(family=mono_family(), size=-10)
        self._placeholder_font = tkfont.Font(family=mono_family(), size=-9, weight="bold")

        self._build_and_bind()

    def _build_and_bind(self):
        grid_wrap = ctk.CTkFrame(self._parent, fg_color="transparent")
        grid_wrap.pack(fill="both", expand=True)
        grid_wrap.rowconfigure(0, weight=1)
        grid_wrap.columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(
            grid_wrap, highlightthickness=0, bd=0, bg=pick(SURFACE), cursor="hand2"
        )
        self._scrollbar = ctk.CTkScrollbar(
            grid_wrap, orientation="vertical", command=self._on_scrollbar,
            button_color=LINE_STRONG, button_hover_color=INK_3,
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self._scrollbar.grid(row=0, column=1, sticky="ns", padx=(4, 0))

        self.canvas.bind("<Configure>", lambda _e: self.schedule_render())
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", lambda _e: self._set_hover(None, redraw=True))
        self.canvas.bind("<Destroy>", self._on_destroy)
        self.canvas.bind("<space>", self._on_space)

        # 以追加模式注册一次全局滚轮监听，绝不调用 unbind_all 以免破坏其他滚动控件
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind_all(seq, self._on_mousewheel, add="+")

    # ---------- 生命周期与合帧调度 ----------
    def _canvas_alive(self):
        try:
            return not self._destroyed and bool(self.canvas.winfo_exists())
        except tk.TclError:
            return False

    def _cancel_job(self, attr):
        job = getattr(self, attr)
        if job is not None:
            setattr(self, attr, None)
            try:
                self.canvas.after_cancel(job)
            except Exception:
                pass

    def _on_destroy(self, event=None):
        if event is not None and event.widget is not self.canvas:
            return
        self._destroyed = True
        self._cancel_job("_render_job")
        self._cancel_job("_init_render_job")
        self._visible_photos.clear()
        self._photo_cache.clear()
        if self._on_destroy_cb is not None:
            self._on_destroy_cb()

    def schedule_initial_render(self, delay_ms=40):
        """安排首次延迟渲染，待外层容器完成布局测量后再绘制"""
        if not self._canvas_alive():
            return
        self._cancel_job("_init_render_job")
        self._init_render_job = self.canvas.after(delay_ms, self._run_initial_render)

    def _run_initial_render(self):
        self._init_render_job = None
        self.render()

    def schedule_render(self):
        """使用 after_idle 合并高频重绘请求（滚轮、窗口缩放）"""
        if not self._canvas_alive() or self._render_job is not None:
            return
        self._render_job = self.canvas.after_idle(self._flush_render)

    def _flush_render(self):
        self._render_job = None
        self.render()

    # ---------- HiDPI 缩放与对外更新 ----------
    def sync_scale(self):
        """同步窗口 HiDPI 缩放系数并按需更新网格尺寸与像素字体"""
        try:
            scale = max(0.75, min(3.0, float(ctk.ScalingTracker.get_widget_scaling(self.canvas))))
        except Exception:
            scale = 1.0
        if abs(scale - self._scale) < 0.02:
            return False
        self._scale = scale
        self._tile_h = round(self.BASE_TILE_H * scale)
        self._gap = max(6, round(self.BASE_GAP * scale))
        self._min_tile_w = round(self.BASE_MIN_TILE_W * scale)
        self._name_font.configure(size=-max(11, round(13 * scale)))
        self._code_font.configure(size=-max(9, round(10 * scale)))
        self._placeholder_font.configure(size=-max(8, round(9 * scale)))
        self._ellipsis_cache.clear()
        if self._icon_font_path:
            self._photo_cache.set_font(self._icon_font_path, scale=scale)
        return True

    def set_preview_font(self, font_path):
        self._icon_font_path = font_path
        self._photo_cache.set_font(font_path, scale=self._scale)
        self.render()

    def refresh_theme(self):
        if not self._canvas_alive():
            return
        self.canvas.configure(bg=pick(SURFACE))
        self._photo_cache.clear()
        self.render()

    def set_items(self, indices, reset_scroll=True, empty_message="没有找到匹配的图标"):
        """更新过滤后的图标索引列表并触发重绘"""
        self._indices = list(indices)
        self._empty_message = empty_message
        if reset_scroll:
            self._scroll_y, self._hover_idx, self._focus_idx = 0.0, None, None
        else:
            total = len(self._indices)
            if self._focus_idx is not None and self._focus_idx >= total:
                self._focus_idx = None
            if self._hover_idx is not None and self._hover_idx >= total:
                self._hover_idx = None
        self.render()
        if not reset_scroll:
            self._sync_hover_from_pointer(redraw=True)

    # ---------- 布局与滚动计算 ----------
    def _recalc_layout(self):
        self.sync_scale()
        w = max(self.canvas.winfo_width(), 220)
        avail = max(180, w - self.PAD_X * 2)
        self._cols = max(1, int((avail + self._gap) // (self._min_tile_w + self._gap)))
        self._tile_w = (avail - self._gap * (self._cols - 1)) / self._cols

    def _total_rows(self):
        return (len(self._indices) + self._cols - 1) // self._cols if self._indices else 0

    def _content_height(self):
        rows = self._total_rows()
        return 0 if rows == 0 else self.PAD_Y * 2 + rows * self._tile_h + (rows - 1) * self._gap

    def _max_scroll(self):
        return max(0.0, self._content_height() - max(1, self.canvas.winfo_height()))

    def _sync_scrollbar(self):
        total_h = self._content_height()
        vis_h = max(1, self.canvas.winfo_height())
        if total_h <= vis_h:
            self._scrollbar.set(0.0, 1.0)
        else:
            self._scrollbar.set(self._scroll_y / total_h, min(1.0, (self._scroll_y + vis_h) / total_h))

    def _set_scroll(self, y):
        if not self._canvas_alive():
            return
        new_y = max(0.0, min(self._max_scroll(), float(y)))
        if abs(new_y - self._scroll_y) < 0.5:
            return
        self._scroll_y = new_y
        self._sync_hover_from_pointer(redraw=False)
        self.schedule_render()

    # ---------- 全局安全滚轮与滚动条 ----------
    def _pointer_in_canvas(self, x_root, y_root):
        """仅当画布可见且指针实际落在本画布上时返回 True，否则放行事件"""
        if not self._canvas_alive():
            return False
        try:
            return bool(self.canvas.winfo_viewable()) and (
                self.canvas.winfo_containing(x_root, y_root) is self.canvas
            )
        except tk.TclError:
            return False

    def _on_mousewheel(self, event):
        if not self._pointer_in_canvas(event.x_root, event.y_root):
            return None
        stride = self._tile_h + self._gap
        if event.num in (4, 5):
            step = -stride * 2 if event.num == 4 else stride * 2
        elif sys.platform == "darwin":
            step = -event.delta * 18
        else:
            step = -(event.delta / 120.0) * stride * 1.6
        self._set_scroll(self._scroll_y + step)
        return "break"

    def _on_scrollbar(self, *args):
        if not self._canvas_alive():
            return
        if args[0] == "moveto":
            self._set_scroll(float(args[1]) * self._content_height())
        elif args[0] == "scroll":
            n = int(args[1])
            delta = n * (self._tile_h + self._gap) if args[2] == "units" else n * self.canvas.winfo_height()
            self._set_scroll(self._scroll_y + delta)

    # ---------- 坐标命中与鼠标/键盘交互 ----------
    def _hit_test(self, x, y):
        return hit_test_grid(
            x, y, self._scroll_y, self.PAD_X, self.PAD_Y,
            self._cols, self._tile_w, self._tile_h, self._gap, len(self._indices),
        )

    def _set_hover(self, new_idx, redraw=True):
        """统一更新悬停卡片索引与鼠标指针形状"""
        if new_idx == self._hover_idx:
            return
        old_idx = self._hover_idx
        self._hover_idx = new_idx
        if self._canvas_alive():
            self.canvas.configure(cursor="hand2" if new_idx is not None else "")
        if redraw:
            if old_idx is not None:
                self.redraw_tile(old_idx)
            if new_idx is not None:
                self.redraw_tile(new_idx)

    def _sync_hover_from_pointer(self, redraw=False):
        """滚动或列表局部变化后用当前指针位置重算 _hover_idx，防止悬停态残留"""
        if not self._canvas_alive():
            return
        try:
            if not self.canvas.winfo_viewable():
                return
            px, py = self.canvas.winfo_pointerxy()
            if self.canvas.winfo_containing(px, py) is not self.canvas:
                return
            new_idx = self._hit_test(px - self.canvas.winfo_rootx(), py - self.canvas.winfo_rooty())
        except tk.TclError:
            return
        self._set_hover(new_idx, redraw=redraw)

    def _on_click(self, event):
        if not self._canvas_alive():
            return
        self.canvas.focus_set()
        idx = self._hit_test(event.x, event.y)
        if idx is not None:
            self._focus_idx = idx
            self._on_toggle(MDL2_ICONS[self._indices[idx]], idx)

    def _on_motion(self, event):
        if self._canvas_alive():
            self._set_hover(self._hit_test(event.x, event.y), redraw=True)

    def _on_space(self, _event=None):
        try:
            if not self._canvas_alive() or not self.canvas.winfo_viewable():
                return None
        except tk.TclError:
            return None
        first_idx, last_idx = self._visible_range
        if self._focus_idx is not None and first_idx <= self._focus_idx <= last_idx and self._focus_idx < len(self._indices):
            self._on_toggle(MDL2_ICONS[self._indices[self._focus_idx]], self._focus_idx)
            return "break"
        return None

    # ---------- 虚拟网格渲染与单卡片局部重绘 ----------
    def _tile_rect(self, idx):
        row, col = divmod(idx, self._cols)
        x1 = self.PAD_X + col * (self._tile_w + self._gap)
        y1 = self.PAD_Y + row * (self._tile_h + self._gap) - self._scroll_y
        return x1, y1, x1 + self._tile_w, y1 + self._tile_h

    def _draw_tile_at(self, idx, pal, text_max_w):
        """绘制指定索引卡片并返回其 PhotoImage 引用（无字形时返回 None）"""
        x1, y1, x2, y2 = self._tile_rect(idx)
        name, code = MDL2_ICONS[self._indices[idx]]
        selected = self._is_selected((name, code))
        photo = self._photo_cache.get(code, selected, scale=self._scale, master=self.canvas)
        draw_icon_tile(
            self.canvas, x1, y1, x2, y2,
            ellipsis_text(name, text_max_w, self._name_font, self._ellipsis_cache),
            code, selected, idx == self._hover_idx,
            photo, pal, self._name_font, self._code_font, self._placeholder_font,
            scale=self._scale, tag=f"tile_{idx}",
        )
        return photo

    def redraw_tile(self, idx):
        """局部重绘视口内单张卡片并维护其 PhotoImage 强引用"""
        if not self._canvas_alive():
            return False
        first_idx, last_idx = self._visible_range
        if idx < first_idx or idx > last_idx or idx >= len(self._indices):
            return False
        self.canvas.delete(f"tile_{idx}")
        photo = self._draw_tile_at(idx, current_palette(), tile_text_max_width(self._tile_w, self._scale))
        if photo is not None:
            self._visible_photos[idx] = photo
        else:
            self._visible_photos.pop(idx, None)
        return True

    def render(self):
        """重绘当前视口内所有可见卡片，并统一持有可见 PhotoImage 引用"""
        if not self._canvas_alive():
            return
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        if w <= 2 or h <= 2:
            return
        self._recalc_layout()
        self._scroll_y = max(0.0, min(self._scroll_y, self._max_scroll()))
        c.delete("all")

        total = len(self._indices)
        if total == 0:
            self._visible_range = (0, -1)
            self._visible_photos.clear()
            c.create_text(w / 2, h / 2, text=self._empty_message, font=self._name_font, fill=pick(INK_3))
            self._sync_scrollbar()
            return

        pal = current_palette()
        stride = self._tile_h + self._gap
        first_row = max(0, int((self._scroll_y - self.PAD_Y) // stride))
        last_row = min(self._total_rows() - 1, int((self._scroll_y + h - self.PAD_Y) // stride) + 1)
        text_max_w = tile_text_max_width(self._tile_w, self._scale)
        first_idx = first_row * self._cols
        last_idx = min(total - 1, (last_row + 1) * self._cols - 1)
        self._visible_range = (first_idx, last_idx)

        visible_count = max(0, last_idx - first_idx + 1)
        self._photo_cache.ensure_capacity(max(256, visible_count * 2))

        visible_photos = {}
        for idx in range(first_idx, last_idx + 1):
            photo = self._draw_tile_at(idx, pal, text_max_w)
            if photo is not None:
                visible_photos[idx] = photo
        self._visible_photos = visible_photos
        self._sync_scrollbar()
