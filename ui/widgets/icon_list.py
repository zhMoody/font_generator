"""
VLW 字库生成器 - 图标库面板（搜索、已选筛选与虚拟网格容器）
"""
import tkinter as tk

import customtkinter as ctk

from .icon_grid_canvas import IconGridCanvas
from ..theme import (
    ACCENT_BORDER,
    ACCENT_STRONG,
    BG,
    INK,
    INK_2,
    INK_3,
    LINE,
    SURFACE_2,
    SURFACE_3,
    ui_font,
)

try:
    from ...core.icons_data import MDL2_ICONS
except ImportError:
    from core.icons_data import MDL2_ICONS


class VirtualIconList:
    """右栏「图标库」面板：搜索 + 内联已选筛选 + Canvas 自绘多列圆角卡片虚拟网格"""

    def __init__(self, parent, icon_vars, on_selection_change=None):
        self.parent = parent
        self.icon_vars = icon_vars
        self._on_selection_change = on_selection_change

        self._icon_filtered_indices = list(range(len(MDL2_ICONS)))
        self._show_selected_only = False
        self._last_kw = ""
        self._last_selected_only = False
        self._debounce_id = None
        self._destroyed = False

        self._build_ui()
        self._grid.sync_scale()
        self._update_count()
        self._grid.schedule_initial_render()

    # ---------- 唯一状态同步 ----------
    def _is_selected(self, key):
        var = self.icon_vars.get(key)
        return bool(var.get()) if var is not None else False

    def _set_selected(self, key, value):
        """仅更新 BooleanVar 的值，不替换外部持有的对象引用"""
        value = bool(value)
        if key not in self.icon_vars:
            self.icon_vars[key] = tk.BooleanVar(value=value)
        else:
            self.icon_vars[key].set(value)

    def _selected_items(self):
        return [(n, c) for (n, c), v in self.icon_vars.items() if v.get()]

    def _toggle_key(self, key, idx=None):
        new_val = not self._is_selected(key)
        self._set_selected(key, new_val)
        if self._show_selected_only and not new_val:
            # 「仅显示已选」模式下取消勾选时保留当前滚动位置，由画布自动 clamp
            self._apply_filter(reset_scroll=False, force=True)
        else:
            self._update_count()
            if idx is not None and not self._grid.redraw_tile(idx):
                self._grid.render()
            elif idx is None:
                self._grid.render()
        return new_val

    # ---------- 对外接口 ----------
    def set_preview_font(self, font_path):
        if self._destroyed:
            return
        self._grid.set_preview_font(font_path)

    def refresh_theme(self):
        if self._destroyed:
            return
        self._update_filter_btn_style()
        self._grid.refresh_theme()

    # ---------- 构建 UI ----------
    def _build_ui(self):
        toolbar = ctk.CTkFrame(self.parent, fg_color="transparent")
        toolbar.pack(fill="x", pady=(0, 10))

        # 搜索框：不传 textvariable，保留 CustomTkinter 原生 placeholder_text，并补齐粘贴/剪切事件
        self._search_entry = ctk.CTkEntry(
            toolbar,
            placeholder_text="搜索图标名称或 U+ 码位…",
            height=38, corner_radius=10, border_width=1,
            border_color=LINE, fg_color=SURFACE_2,
            text_color=INK, placeholder_text_color=INK_3, font=ui_font(12),
        )
        self._search_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        for ev in ("<KeyRelease>", "<<Paste>>", "<<Cut>>", "<<Clear>>"):
            self._search_entry.bind(ev, self._on_search_debounced)

        self._selected_filter_btn = ctk.CTkButton(
            toolbar, text="☑  已选 0", width=96, height=38, corner_radius=10,
            border_width=1, border_color=LINE, fg_color=SURFACE_2,
            hover_color=SURFACE_3, text_color=INK_2, font=ui_font(12, "bold"),
            command=self._toggle_selected_filter,
        )
        self._selected_filter_btn.pack(side="left", padx=(0, 6))

        self._clear_btn = ctk.CTkButton(
            toolbar, text="清空", width=46, height=34, corner_radius=8,
            fg_color="transparent", hover_color=SURFACE_3, text_color=INK_3,
            font=ui_font(11), command=self._clear_selection,
        )
        self._clear_btn.pack(side="left")

        # 虚拟多列卡片网格画布
        self._grid = IconGridCanvas(
            self.parent,
            is_selected=self._is_selected,
            on_toggle=self._toggle_key,
            on_destroy=self._on_destroy,
        )
        self.canvas = self._grid.canvas

        # 底部状态条
        ctk.CTkFrame(self.parent, height=1, fg_color=LINE).pack(fill="x", pady=(8, 6))
        footer = ctk.CTkFrame(self.parent, fg_color="transparent")
        footer.pack(fill="x")

        self._result_label = ctk.CTkLabel(
            footer,
            text=f"显示 {len(MDL2_ICONS)} 个图标 · 支持名称 / 码位搜索",
            font=ui_font(11), text_color=INK_3,
        )
        self._result_label.pack(side="left")
        ctk.CTkLabel(
            footer, text="点击卡片切换多选", font=ui_font(11), text_color=INK_3
        ).pack(side="right")

    # ---------- 销毁清理 ----------
    def _cancel_debounce(self):
        if self._debounce_id is not None:
            job = self._debounce_id
            self._debounce_id = None
            try:
                self.parent.after_cancel(job)
            except Exception:
                pass

    def _on_destroy(self):
        self._destroyed = True
        self._cancel_debounce()

    # ---------- 搜索与已选筛选 ----------
    def _on_search_debounced(self, _event=None):
        if self._destroyed:
            return
        self._cancel_debounce()
        self._debounce_id = self.parent.after(120, self._apply_filter)

    def _toggle_selected_filter(self):
        if self._destroyed:
            return
        self._show_selected_only = not self._show_selected_only
        self._apply_filter(reset_scroll=True, force=True)

    def _apply_filter(self, reset_scroll=True, force=False):
        """按搜索关键词和已选筛选条件更新列表；条件未变时直接跳过避免误跳顶"""
        self._cancel_debounce()
        if self._destroyed or not self.canvas.winfo_exists():
            return
        kw = self._search_entry.get().strip().lower()
        if not force and kw == self._last_kw and self._show_selected_only == self._last_selected_only:
            return
        self._last_kw = kw
        self._last_selected_only = self._show_selected_only

        indices = []
        for i, (name, code) in enumerate(MDL2_ICONS):
            if self._show_selected_only and not self._is_selected((name, code)):
                continue
            if not kw or kw in name.lower() or kw in f"0x{code:04x}" or kw in f"u+{code:04x}":
                indices.append(i)
        self._icon_filtered_indices = indices
        empty_msg = "当前尚未选中任何图标" if self._show_selected_only else "没有找到匹配的图标"
        self._update_result_label()
        self._update_count()
        self._grid.set_items(indices, reset_scroll=reset_scroll, empty_message=empty_msg)

    def _update_result_label(self):
        total = len(MDL2_ICONS)
        shown = len(self._icon_filtered_indices)
        if self._show_selected_only:
            msg = f"仅显示已选 · 共 {shown} 个图标"
        elif shown == total:
            msg = f"显示 {total} 个图标 · 支持名称 / 码位搜索"
        else:
            msg = f"匹配 {shown} / {total} 个图标"
        self._result_label.configure(text=msg)

    def _clear_selection(self):
        if self._destroyed:
            return
        selected = self._selected_items()
        if not selected:
            return
        for key in selected:
            self._set_selected(key, False)
        if self._show_selected_only:
            self._show_selected_only = False
            self._apply_filter(reset_scroll=True, force=True)
        else:
            self._update_count()
            self._grid.render()

    def _update_filter_btn_style(self):
        cnt = len(self._selected_items())
        if self._show_selected_only:
            self._selected_filter_btn.configure(
                text=f"← 全部 ({cnt})", fg_color=INK, hover_color=INK_2,
                border_color=INK, text_color=BG,
            )
        elif cnt > 0:
            self._selected_filter_btn.configure(
                text=f"☑  已选 {cnt}", fg_color=SURFACE_2, hover_color=SURFACE_3,
                border_color=ACCENT_BORDER, text_color=ACCENT_STRONG,
            )
        else:
            self._selected_filter_btn.configure(
                text="☑  已选 0", fg_color=SURFACE_2, hover_color=SURFACE_3,
                border_color=LINE, text_color=INK_2,
            )

    def _update_count(self):
        cnt = len(self._selected_items())
        self._update_filter_btn_style()
        self._clear_btn.configure(state="normal" if cnt > 0 else "disabled")
        if self._on_selection_change:
            self._on_selection_change(cnt)
