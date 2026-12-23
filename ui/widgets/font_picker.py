"""
VLW 字库生成器 - 可搜索可滚动的系统字体选择器（替代不可滚动的 CTkComboBox 菜单）
"""
import tkinter as tk

import customtkinter as ctk

from ..theme import (
    ACCENT,
    ACCENT_CONTRAST,
    INK,
    INK_2,
    INK_3,
    LINE,
    LINE_STRONG,
    SURFACE,
    SURFACE_2,
    SURFACE_3,
    pick,
    ui_font,
)


class SearchableFontPicker(ctk.CTkFrame):
    """外观与输入栏一致的字体选择控件，点击弹出带搜索过滤与滚动条的列表"""

    def __init__(self, parent, variable, command=None, height=32):
        super().__init__(
            parent,
            height=height,
            corner_radius=9,
            border_width=1,
            border_color=LINE,
            fg_color=SURFACE_2,
        )
        self.pack_propagate(False)
        self._variable = variable
        self._command = command
        self._values = []
        self._filtered = []
        self._scanning = True
        self._destroyed = False

        self._popup = None
        self._listbox = None
        self._search_entry = None
        self._count_lbl = None
        self._populate_job = None
        self._focus_job = None

        self._btn = ctk.CTkButton(
            self, text="", height=height - 4, corner_radius=7, border_width=0,
            fg_color="transparent", hover_color=SURFACE_3, text_color=INK,
            anchor="w", font=ui_font(12), command=self._toggle_popup,
        )
        self._btn.pack(side="left", fill="both", expand=True, padx=(2, 0), pady=2)

        self._arrow = ctk.CTkButton(
            self, text="▾", width=26, height=height - 4, corner_radius=7, border_width=0,
            fg_color="transparent", hover_color=SURFACE_3, text_color=INK_2,
            font=ui_font(12), command=self._toggle_popup,
        )
        self._arrow.pack(side="right", padx=(0, 2), pady=2)

        self._trace_id = self._variable.trace_add("write", self._on_var_write)
        self._sync_label()

    # ---------- 对外接口 ----------
    def set_values(self, values):
        self._values = list(values or [])
        self._sync_label()
        if self._popup_alive():
            self._populate_popup()

    def set_scanning(self, scanning: bool):
        """更新字体扫描状态，空列表时按状态区分扫描中与未检测到字体"""
        self._scanning = bool(scanning)
        self._sync_label()
        if self._popup_alive():
            self._populate_popup()

    def refresh_theme(self):
        """主题切换时同步更新打开中弹窗原生 Listbox 的配色"""
        if self._popup_alive() and self._listbox is not None:
            self._listbox.configure(
                bg=pick(SURFACE_2),
                fg=pick(INK),
                selectbackground=pick(ACCENT),
                selectforeground=pick(ACCENT_CONTRAST),
            )

    def configure(self, require_redraw=False, **kwargs):
        if "values" in kwargs:
            self.set_values(kwargs.pop("values"))
        if kwargs:
            super().configure(require_redraw=require_redraw, **kwargs)

    def destroy(self):
        self._destroyed = True
        if self._trace_id is not None:
            try:
                self._variable.trace_remove("write", self._trace_id)
            except Exception:
                pass
            self._trace_id = None
        self._close_popup()
        super().destroy()

    # ---------- 内部状态与弹窗生命周期 ----------
    def _on_var_write(self, *_args):
        if not self._destroyed:
            self._sync_label()

    def _popup_alive(self):
        try:
            return (
                not self._destroyed
                and self._popup is not None
                and bool(self._popup.winfo_exists())
            )
        except tk.TclError:
            return False

    def _sync_label(self):
        if self._destroyed:
            return
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        cur = self._variable.get().strip()
        if cur:
            text = cur if len(cur) <= 26 else cur[:25] + "…"
            self._btn.configure(text=text, text_color=INK)
        else:
            if self._values:
                placeholder = "选择系统字体…"
            elif self._scanning:
                placeholder = "正在扫描系统字体…"
            else:
                placeholder = "未检测到系统字体"
            self._btn.configure(text=placeholder, text_color=INK_3)

    def _cancel_popup_jobs(self):
        for attr in ("_populate_job", "_focus_job"):
            job = getattr(self, attr)
            if job is not None:
                setattr(self, attr, None)
                try:
                    self.after_cancel(job)
                except Exception:
                    pass

    def _clear_popup_refs(self):
        self._popup = None
        self._listbox = None
        self._search_entry = None
        self._count_lbl = None

    def _close_popup(self):
        self._cancel_popup_jobs()
        popup = self._popup
        self._clear_popup_refs()
        if popup is not None:
            try:
                if popup.winfo_exists():
                    popup.destroy()
            except Exception:
                pass

    def _on_popup_destroy(self, event):
        if event.widget is self._popup:
            self._cancel_popup_jobs()
            self._clear_popup_refs()

    def _toggle_popup(self):
        if self._popup_alive():
            self._close_popup()
            return
        self._open_popup()

    # ---------- 弹窗定位、填充与交互 ----------
    def _schedule_populate(self, _event=None):
        if not self._popup_alive():
            return
        if self._populate_job is not None:
            try:
                self.after_cancel(self._populate_job)
            except Exception:
                pass
        self._populate_job = self.after(1, self._populate_popup)

    def _populate_popup(self):
        self._populate_job = None
        if not self._popup_alive() or self._listbox is None or self._search_entry is None:
            return
        lb = self._listbox
        kw = self._search_entry.get().strip().lower()
        self._filtered = [v for v in self._values if not kw or kw in v.lower()]
        lb.delete(0, tk.END)
        for item in self._filtered:
            lb.insert(tk.END, item)
        if not self._values:
            status = "正在扫描系统字体…" if self._scanning else "未检测到系统字体"
        else:
            status = f"共 {len(self._filtered)} / {len(self._values)} 个字体 · 单击或回车选择"
        if self._count_lbl is not None:
            self._count_lbl.configure(text=status)
        cur = self._variable.get().strip()
        if cur in self._filtered:
            idx = self._filtered.index(cur)
            lb.selection_clear(0, tk.END)
            lb.selection_set(idx)
            lb.activate(idx)
            lb.see(idx)

    def _focus_search_entry(self):
        self._focus_job = None
        if not self._popup_alive() or self._search_entry is None:
            return
        try:
            self._search_entry.focus_set()
        except tk.TclError:
            pass

    def _choose_current(self, _event=None):
        if not self._popup_alive() or self._listbox is None:
            return
        sel = self._listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        if not (0 <= idx < len(self._filtered)):
            return
        picked = self._filtered[idx]
        self._variable.set(picked)
        self._close_popup()
        if self._command:
            self._command(picked)

    def _on_search_down(self, _event=None):
        if not self._popup_alive() or self._listbox is None:
            return "break"
        lb = self._listbox
        lb.focus_set()
        if self._filtered:
            lb.selection_clear(0, tk.END)
            lb.selection_set(0)
            lb.activate(0)
            lb.see(0)
        return "break"

    def _on_search_return(self, _event=None):
        if not self._popup_alive() or self._listbox is None:
            return "break"
        lb = self._listbox
        if not lb.curselection() and self._filtered:
            lb.selection_clear(0, tk.END)
            lb.selection_set(0)
            lb.activate(0)
        self._choose_current()
        return "break"

    def _on_listbox_release(self, event):
        """仅当鼠标释放在 Listbox 内且真实命中某项行矩形时才触发选择"""
        if not self._popup_alive() or self._listbox is None or not self._filtered:
            return
        lb = self._listbox
        if not (0 <= event.x < lb.winfo_width() and 0 <= event.y < lb.winfo_height()):
            return
        idx = lb.nearest(event.y)
        if not (0 <= idx < len(self._filtered)):
            return
        bbox = lb.bbox(idx)
        if bbox is None:
            return
        _bx, by, _bw, bh = bbox
        if not (by <= event.y < by + bh):
            return
        lb.selection_clear(0, tk.END)
        lb.selection_set(idx)
        lb.activate(idx)
        self._choose_current()

    def _open_popup(self):
        self._close_popup()
        root = self.winfo_toplevel()
        popup = ctk.CTkToplevel(root)
        self._popup = popup
        popup.title("选择系统字体")
        popup.transient(root)
        popup.configure(fg_color=SURFACE)
        popup.resizable(True, True)
        popup.protocol("WM_DELETE_WINDOW", self._close_popup)
        popup.bind("<Destroy>", self._on_popup_destroy)

        # 使用窗口缩放系数区分逻辑尺寸与物理像素，避免 HiDPI 下弹窗偏移或过宽
        try:
            scale = float(ctk.ScalingTracker.get_window_scaling(root))
            scale = max(0.75, min(3.0, scale))
        except Exception:
            scale = 1.0
        pw_logical = max(320, round(self.winfo_width() / scale) + 80)
        ph_logical = 360
        pw_phys = round(pw_logical * scale)
        ph_phys = round(ph_logical * scale)

        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        rx = self.winfo_rootx()
        ry = self.winfo_rooty() + self.winfo_height() + 4
        if ry + ph_phys > sh - 40:
            ry = max(20, self.winfo_rooty() - ph_phys - 4)
        rx = max(0, min(rx, max(0, sw - pw_phys)))
        popup.geometry(f"{pw_logical}x{ph_logical}+{rx}+{ry}")

        # 顶部搜索框
        top = ctk.CTkFrame(popup, fg_color="transparent")
        top.pack(fill="x", padx=12, pady=(10, 8))
        search_entry = ctk.CTkEntry(
            top, placeholder_text="输入关键词过滤字体…", height=34, corner_radius=8,
            border_width=1, border_color=LINE, fg_color=SURFACE_2,
            text_color=INK, placeholder_text_color=INK_3, font=ui_font(12),
        )
        search_entry.pack(side="left", fill="x", expand=True)
        self._search_entry = search_entry

        # 中间原生可滚动列表（支持 600+ 项流畅滚轮与键盘导航）
        list_wrap = ctk.CTkFrame(
            popup, corner_radius=10, border_width=1, border_color=LINE, fg_color=SURFACE_2
        )
        list_wrap.pack(fill="both", expand=True, padx=12, pady=(0, 10))
        list_wrap.rowconfigure(0, weight=1)
        list_wrap.columnconfigure(0, weight=1)

        lb = tk.Listbox(
            list_wrap, activestyle="none", borderwidth=0, highlightthickness=0,
            bg=pick(SURFACE_2), fg=pick(INK), selectbackground=pick(ACCENT),
            selectforeground=pick(ACCENT_CONTRAST), font=ui_font(12), exportselection=False,
        )
        sb = ctk.CTkScrollbar(
            list_wrap, orientation="vertical", command=lb.yview,
            button_color=LINE_STRONG, button_hover_color=INK_3,
        )
        lb.configure(yscrollcommand=sb.set)
        lb.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=6)
        sb.grid(row=0, column=1, sticky="ns", padx=(2, 4), pady=6)
        self._listbox = lb

        count_lbl = ctk.CTkLabel(popup, text="", font=ui_font(10), text_color=INK_3)
        count_lbl.pack(anchor="w", padx=14, pady=(0, 8))
        self._count_lbl = count_lbl

        for ev in ("<KeyRelease>", "<<Paste>>", "<<Cut>>"):
            search_entry.bind(ev, self._schedule_populate)
        search_entry.bind("<Return>", self._on_search_return)
        search_entry.bind("<Down>", self._on_search_down)
        lb.bind("<ButtonRelease-1>", self._on_listbox_release)
        lb.bind("<Return>", self._choose_current)
        popup.bind("<Escape>", lambda _e: self._close_popup())

        self._populate_popup()
        self._focus_job = self.after(30, self._focus_search_entry)
