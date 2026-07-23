"""
VLW 字库生成器 - 虚拟图标列表 (Frame 池 + 原生 Checkbutton)
"""
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from PIL import Image, ImageDraw, ImageFont, ImageTk

from .icons_data import MDL2_ICONS


class VirtualIconList:
    """虚拟图标列表 — Frame 控件池 + 原生 Checkbutton"""
    ROW_HEIGHT = 26

    def __init__(self, parent, icon_vars):
        self.parent = parent
        self.icon_vars = icon_vars
        self._icon_preview_font = None
        self._icon_photo_cache = {}
        self._photo_refs = []
        self._icon_filtered_indices = list(range(len(MDL2_ICONS)))
        self._debounce_id = None
        self._scroll_offset = 0
        self._pool = []  # 控件池
        self._build_ui()

    # ---------- 构建 UI ----------
    def _build_ui(self):
        top = ttk.Frame(self.parent)
        top.pack(fill=tk.X, pady=(0, 5))
        self._icon_count_label = ttk.Label(
            top, text=f"共计 {len(MDL2_ICONS)} 个")
        self._icon_count_label.pack(side=tk.LEFT, padx=2)
        self._icon_selected_label = tk.Label(
            top, text="🛒 已选 0",
            fg="#0078D4", cursor="hand2",
            font=("Microsoft YaHei", 9, "bold"))
        self._icon_selected_label.pack(side=tk.RIGHT, padx=(0, 8))
        self._icon_selected_label.bind("<Button-1>", self._show_selected_icons)

        search_f = ttk.Frame(self.parent)
        search_f.pack(fill=tk.X, pady=(0, 5))
        ttk.Label(search_f, text="🔍").pack(side=tk.LEFT, padx=(0, 2))
        self._search_var = tk.StringVar()
        search_entry = ttk.Entry(search_f, textvariable=self._search_var)
        search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Canvas — 只做容器
        self.canvas = tk.Canvas(self.parent, width=300, height=400,
                                highlightthickness=0, bg="white")
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Scrollbar
        self._scrollbar = ttk.Scrollbar(
            self.parent, orient=tk.VERTICAL, command=self._on_scrollbar)
        self._scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind("<Button-4>", self._on_mousewheel_alt)
        self.canvas.bind("<Button-5>", self._on_mousewheel_alt)
        self.canvas.bind("<Configure>", self._on_configure)
        self.canvas.bind("<Enter>", lambda e: self.canvas.focus_set())

        self._search_var.trace_add("write", self._on_search_debounced)
        search_entry.insert(0, "搜索图标名称或U+码位...")
        search_entry.bind("<FocusIn>", lambda e: (
            search_entry.delete(0, tk.END)
            if search_entry.get() == "搜索图标名称或U+码位..." else None))
        search_entry.bind("<FocusOut>", lambda e: (
            search_entry.insert(0, "搜索图标名称或U+码位...")
            if not search_entry.get() else None))

        self.parent.after(50, self._init_render)

    # ---------- 控件池 ----------
    def _create_slot_widgets(self):
        """创建一个行控件（Frame + Checkbutton + 图标 + 名称 + 码位）"""
        frame = tk.Frame(self.canvas, bg="white", height=self.ROW_HEIGHT)
        frame.pack_propagate(False)

        cb_var = tk.BooleanVar(value=False)
        cb = ttk.Checkbutton(frame, variable=cb_var)
        cb.pack(side=tk.LEFT, padx=(4, 2))

        glyph = tk.Label(frame, text="  ", width=3, bg="white",
                         font=("Segoe MDL2 Assets", 12), foreground="#444")
        glyph.pack(side=tk.LEFT, padx=(0, 2))

        name_lbl = tk.Label(frame, text="", anchor=tk.W, bg="white",
                            font=("Microsoft YaHei", 9))
        name_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 2))

        code_lbl = tk.Label(frame, text="", fg="gray", bg="white",
                            width=10, anchor=tk.W, font=("Consolas", 8))
        code_lbl.pack(side=tk.LEFT)

        slot = {"frame": frame, "cb_var": cb_var, "glyph": glyph,
                "name_lbl": name_lbl, "code_lbl": code_lbl,
                "_name": None, "_code": None}

        # 点击整行切换勾选 — 同步到 icon_vars
        def _toggle_cb(event=None):
            n, c = slot["_name"], slot["_code"]
            if n is not None and c is not None:
                key = (n, c)
                if key not in self.icon_vars:
                    self.icon_vars[key] = tk.BooleanVar(value=False)
                self.icon_vars[key].set(not self.icon_vars[key].get())
                cb_var.set(self.icon_vars[key].get())
                self._update_count()
        for click_target in (frame, glyph, name_lbl, code_lbl):
            click_target.bind("<Button-1>", _toggle_cb, "+")

        # 滚轮冒泡
        for child in (frame, cb, glyph, name_lbl, code_lbl):
            child.bind("<MouseWheel>", self._on_mousewheel_prop)
            child.bind("<Button-4>", self._on_mousewheel_alt_prop)
            child.bind("<Button-5>", self._on_mousewheel_alt_prop)

        return slot

    def _ensure_pool(self, need):
        while len(self._pool) < need:
            self._pool.append(self._create_slot_widgets())

    def _on_mousewheel_prop(self, event):
        self._on_mousewheel(event)
        return "break"

    def _on_mousewheel_alt_prop(self, event):
        self._on_mousewheel_alt(event)
        return "break"

    # ---------- 初始化 ----------
    def _init_render(self):
        self.canvas.update_idletasks()
        self._sync_scrollbar()
        self._render()

    def _total_rows(self):
        return len(self._icon_filtered_indices)

    def _content_height(self):
        return self._total_rows() * self.ROW_HEIGHT

    def _max_offset(self):
        return max(0, self._content_height() - self.canvas.winfo_height())

    def _on_configure(self, event):
        self._scroll_offset = min(self._scroll_offset, self._max_offset())
        self._sync_scrollbar()
        self._render()

    # ---------- 滚动 ----------
    def _on_mousewheel(self, event):
        delta = (event.delta // 120)
        self._scroll_offset = max(0, min(self._max_offset(),
                                   self._scroll_offset - delta * self.ROW_HEIGHT))
        self._sync_scrollbar()
        self._render()
        return "break"

    def _on_mousewheel_alt(self, event):
        step = 3 * self.ROW_HEIGHT
        if event.num == 4:
            self._scroll_offset = max(0, self._scroll_offset - step)
        elif event.num == 5:
            self._scroll_offset = min(self._max_offset(), self._scroll_offset + step)
        self._sync_scrollbar()
        self._render()
        return "break"

    def _on_scrollbar(self, *args):
        if args[0] == "moveto":
            frac = float(args[1])
            self._scroll_offset = int(frac * self._content_height())
            self._scroll_offset = max(0, min(self._max_offset(), self._scroll_offset))
        elif args[0] == "scroll":
            _, n, what = args
            n = int(n)
            if what == "units":
                self._scroll_offset += n * self.ROW_HEIGHT
            else:
                self._scroll_offset += n * self.canvas.winfo_height()
            self._scroll_offset = max(0, min(self._max_offset(), self._scroll_offset))
            self._sync_scrollbar()
        self._render()

    def _sync_scrollbar(self):
        total_h = self._content_height()
        vis_h = self.canvas.winfo_height()
        if total_h <= vis_h:
            self._scrollbar.set(0, 1)
        else:
            first = self._scroll_offset / total_h
            last = (self._scroll_offset + vis_h) / total_h
            self._scrollbar.set(first, last)

    # ---------- 图片缓存 ----------
    def _get_photo(self, code):
        if code in self._icon_photo_cache:
            return self._icon_photo_cache[code]
        if not self._icon_preview_font:
            return None
        try:
            img = Image.new("RGBA", (18, 18), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            draw.text((1, 0), chr(code), font=self._icon_preview_font,
                      fill=(60, 60, 60, 255))
            photo = ImageTk.PhotoImage(img)
            self._icon_photo_cache[code] = photo
            self._photo_refs.append(photo)
            return photo
        except Exception:
            return None

    def set_preview_font(self, font_path):
        self._icon_preview_font = None
        if font_path and Path(font_path).exists():
            try:
                self._icon_preview_font = ImageFont.truetype(font_path, 14)
            except Exception:
                pass
        self._icon_photo_cache.clear()
        self._photo_refs.clear()
        self._render()

    # ---------- 搜索 ----------
    def _on_search_debounced(self, *args):
        if self._debounce_id:
            self.parent.after_cancel(self._debounce_id)
        self._debounce_id = self.parent.after(120, self._do_search)

    def _do_search(self):
        self._debounce_id = None
        kw = self._search_var.get().strip().lower()
        PLACEHOLDER = "搜索图标名称或u+码位..."
        if not kw or kw == PLACEHOLDER:
            self._icon_filtered_indices = list(range(len(MDL2_ICONS)))
        else:
            self._icon_filtered_indices = [
                i for i, (name, code) in enumerate(MDL2_ICONS)
                if kw in name.lower()
                or f"0x{code:04x}" in kw
                or f"u+{code:04x}" in kw
            ]
        self._scroll_offset = 0
        self._sync_scrollbar()
        self._render()

    # ---------- 核心渲染 ----------
    def _render(self):
        c = self.canvas
        if not c.winfo_width() or not c.winfo_height():
            return
        total = self._total_rows()
        vis_h = c.winfo_height()

        if total == 0:
            for s in self._pool:
                s["frame"].place_forget()
            self._update_count()
            return

        scroll_px = self._scroll_offset
        first = max(0, scroll_px // self.ROW_HEIGHT - 1)
        last = min(total - 1, (scroll_px + vis_h) // self.ROW_HEIGHT + 1)
        n_visible = last - first + 1
        slot_w = c.winfo_width() - 14

        self._ensure_pool(n_visible)

        for i, data_idx in enumerate(range(first, last + 1)):
            s = self._pool[i]
            real_idx = self._icon_filtered_indices[data_idx]
            name, code = MDL2_ICONS[real_idx]
            y_pos = data_idx * self.ROW_HEIGHT - scroll_px

            s["frame"].place(x=0, y=y_pos, width=slot_w, height=self.ROW_HEIGHT)
            s["frame"].lift()

            # 同步勾选状态
            if (name, code) not in self.icon_vars:
                self.icon_vars[(name, code)] = tk.BooleanVar(value=False)
            s["cb_var"].set(self.icon_vars[(name, code)].get())

            # 更新关联
            def _on_check(n=name, c=code, cv=s["cb_var"]):
                self.icon_vars[(n, c)] = cv
                self._update_count()
            s["frame"].cb_ident = (name, code)
            s["_name"], s["_code"] = name, code
            # 重新绑定 command
            s["frame"].children["!checkbutton"].config(command=_on_check)

            # 图标
            photo = self._get_photo(code)
            if photo:
                s["glyph"].config(image=photo, text="", width=18)
                s["glyph"].image = photo
            else:
                s["glyph"].config(image="", text="  ", width=3)

            s["name_lbl"].config(text=name)
            s["code_lbl"].config(text=f"U+{code:04X}")

        # 隐藏多余的
        for s in self._pool[n_visible:]:
            s["frame"].place_forget()

        self._update_count()

    # ---------- 计数 ----------
    def _update_count(self):
        cnt = sum(1 for v in self.icon_vars.values() if v.get())
        self._icon_selected_label.config(text=f"🛒 已选 {cnt}")

    # ---------- 已选弹窗 ----------
    def _show_selected_icons(self, event=None):
        self._update_count()
        sel = [(n, c) for (n, c), v in self.icon_vars.items() if v.get()]
        if not sel:
            messagebox.showinfo(
                "已选图标", "当前未选中任何图标\n\n请在右侧勾选需要的图标")
            return

        win = tk.Toplevel(self.parent.winfo_toplevel())
        win.title(f"已选图标 ({len(sel)} 个)")
        win.transient(self.parent.winfo_toplevel())
        win.grab_set()
        rt = self.parent.winfo_toplevel()
        win.update_idletasks()
        pw, ph = rt.winfo_width(), rt.winfo_height()
        px, py = rt.winfo_x(), rt.winfo_y()
        ww, wh = min(520, pw - 40), min(560, ph - 60)
        win.geometry(
            f"{ww}x{wh}+{px + (pw - ww) // 2}+{py + (ph - wh) // 2}")
        win.minsize(300, 200)
        win.columnconfigure(0, weight=1)
        win.rowconfigure(1, weight=1)

        ttk.Label(
            win, text=f"🛒 已选中 {len(sel)} 个图标，取消勾选即可移除：",
            font=("Microsoft YaHei", 10)
        ).grid(row=0, column=0, sticky=tk.W, padx=8, pady=4)

        cv = tk.Canvas(win, highlightthickness=0, bg="white")
        sb = ttk.Scrollbar(win, orient=tk.VERTICAL, command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        cv.grid(row=1, column=0, sticky=tk.NSEW, padx=(8, 0), pady=(0, 4))
        sb.grid(row=1, column=1, sticky=tk.NS, pady=(0, 4))
        inner = ttk.Frame(cv)
        iid = cv.create_window((0, 0), window=inner, anchor=tk.NW)
        cv.bind("<Configure>", lambda e: (
            cv.itemconfig(iid, width=e.width),
            cv.configure(scrollregion=cv.bbox("all"))
            if cv.bbox("all") else None))
        inner.bind("<Configure>", lambda e: cv.configure(
            scrollregion=cv.bbox("all")))

        for name, code in sorted(sel, key=lambda x: x[0]):
            row = ttk.Frame(inner)
            row.pack(fill=tk.X, padx=4, pady=1)
            ckv = tk.BooleanVar(value=True)
            ttk.Checkbutton(row, variable=ckv).pack(side=tk.LEFT, padx=(2, 0))
            gl = tk.Label(row, text="  ", width=3, bg="white",
                          font=("Segoe MDL2 Assets", 12), fg="#444")
            gl.pack(side=tk.LEFT, padx=(0, 4))
            ph = self._get_photo(code)
            if ph:
                gl.config(image=ph, text="", width=18)
                gl.image = ph
            name_lbl = ttk.Label(row, text=name, anchor=tk.W)
            name_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
            code_lbl = ttk.Label(row, text=f"U+{code:04X}",
                                 foreground="gray", anchor=tk.W)
            code_lbl.pack(side=tk.LEFT)

            # 点击文字/图标切换勾选
            def _toggle(n=name, c=code, cv=ckv):
                cv.set(not cv.get())
                if not cv.get() and (n, c) in self.icon_vars:
                    self.icon_vars[(n, c)].set(False)
                else:
                    self.icon_vars[(n, c)] = cv
                self._update_count()
                self._render()
            for w in (gl, name_lbl, code_lbl):
                w.bind("<Button-1>", lambda e, t=_toggle: t(), "+")

            def _on_uncheck(n=name, c=code, cv=ckv):
                if not cv.get() and (n, c) in self.icon_vars:
                    self.icon_vars[(n, c)].set(False)
                    self._update_count()
                    self._render()
            ckv.trace_add(
                "write",
                lambda *a, n=name, c=code, cv=ckv: _on_uncheck(n, c, cv))

        ttk.Button(win, text="关闭", command=win.destroy).grid(
            row=2, column=0, columnspan=2, pady=4)
        cv.bind("<MouseWheel>", lambda e: cv.yview_scroll(
            -1 * (e.delta // 120), "units"))
        win.protocol(
            "WM_DELETE_WINDOW",
            lambda: (self._update_count(), self._render(), win.destroy()))
        win.after(30, lambda: cv.configure(
            scrollregion=cv.bbox("all")) if cv.bbox("all") else None)
