"""
VLW 字库生成器 - 暖纸 / 墨色 / 朱砂橙现代桌面界面
"""
import datetime
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
from customtkinter.windows.widgets.appearance_mode import AppearanceModeTracker

from . import tasks
from . import theme as th
from . import workspace as ws
from .panels import build_runbar, build_settings_panel, update_runbar_state
from .preview import preview_font

try:
    from ..core.font_utils import get_font_path
    from ..core.generator import FONT_SIZE_MAX, FONT_SIZE_MIN
    from ..core.icons_data import DEFAULT_CHINESE, PUNCTUATION
except ImportError:
    from core.font_utils import get_font_path
    from core.generator import FONT_SIZE_MAX, FONT_SIZE_MIN
    from core.icons_data import DEFAULT_CHINESE, PUNCTUATION

VERSION = "v1.1.0"
GITHUB_URL = "https://github.com/zhMoody/font_generator"
_FONT_FILETYPES = [("字体文件", "*.ttf *.ttc *.otf"), ("所有文件", "*.*")]


class FontGeneratorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("VLW 字库生成器")
        self.root.configure(fg_color=th.BG)
        self._center_window(1360, 860)

        self.icon_vars = {}
        self._font_map = {}
        self._active_tab = None
        self._tab_widgets = {}
        self._tab_panels = {}

        # 线程安全队列、单调日志序号、任务防重入与关闭标记
        self._ui_queue = queue.Queue()
        self._closing = False
        self._poll_job = None
        self._log_lock = threading.Lock()
        self._log_seq = 0
        self._log_cleared_before = 0
        self._gen_token = 0
        self._is_generating = False
        self._cancel_event = None
        self._scanning_fonts = False
        self._last_dark_mode = th.is_dark_mode()

        self._init_vars()
        self._build_ui()
        AppearanceModeTracker.add(self._on_appearance_updated, self.root)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._sync_log_tag_colors()
        self._style_theme_switch()

        self.custom_chars_text.insert("1.0", DEFAULT_CHINESE)
        self.custom_punct_text.insert("1.0", PUNCTUATION)
        self._update_char_counts()
        self._update_run_summary()
        self._poll_ui_queue()
        self._scan_system_fonts(auto_select=True)

    def _center_window(self, target_w, target_h):
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        try:
            scale = float(ctk.ScalingTracker.get_window_scaling(self.root))
        except Exception:
            scale = 1.0
        w, h, min_w, min_h, pos_x, pos_y = tasks.compute_centered_geometry(sw, sh, scale, target_w, target_h)
        self.root.minsize(min_w, min_h)
        self.root.geometry(f"{w}x{h}+{pos_x}+{pos_y}")

    def _on_close(self):
        if self._is_generating:
            if not messagebox.askyesno("正在生成字库", "当前正在生成字库，确定要中止生成并退出吗？"):
                return
            if self._cancel_event is not None:
                self._cancel_event.set()
        self._closing = True
        if self._poll_job is not None:
            try:
                self.root.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None
        try:
            AppearanceModeTracker.remove(self._on_appearance_updated)
        except Exception:
            pass
        self.root.destroy()

    def _init_vars(self):
        # 数值字段使用 StringVar，避免清空或输入负号时触发 Tkinter IntVar TclError
        self.output_name_var = tk.StringVar(value="myfont")
        self.font_size_var = tk.StringVar(value="16")
        self.system_font_var = tk.StringVar()
        self.font_path_var = tk.StringVar(value="")
        self.icon_font_path_var = tk.StringVar(value="")
        self.output_dir_var = tk.StringVar(value=str(Path.cwd()))
        self.include_ascii_var = tk.BooleanVar(value=True)
        self.icons_only_var = tk.BooleanVar(value=False)
        self.no_icons_var = tk.BooleanVar(value=False)
        self.x_adv_offset_var = tk.StringVar(value="0")
        self.dy_offset_var = tk.StringVar(value="0")
        self.icon_size_var = tk.StringVar(value="0")

        for var in (self.output_name_var, self.font_size_var, self.icon_size_var):
            var.trace_add("write", lambda *_: self._update_run_summary())

    # ---------- 顶层布局 ----------
    def _build_ui(self):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)
        ws.build_topbar(self.root, self, VERSION, GITHUB_URL).grid(
            row=0, column=0, sticky="ew", padx=24, pady=(16, 12)
        )
        workspace = ctk.CTkFrame(self.root, fg_color="transparent")
        workspace.grid(row=1, column=0, sticky="nsew", padx=24)
        workspace.columnconfigure(0, weight=0, minsize=392)
        workspace.columnconfigure(1, weight=1)
        workspace.rowconfigure(0, weight=1)
        build_settings_panel(workspace, self).grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        ws.build_library_panel(workspace, self).grid(row=0, column=1, sticky="nsew")
        build_runbar(self.root, self).grid(row=2, column=0, sticky="ew", padx=24, pady=(12, 16))

    def _activate_tab(self, name):
        if name == self._active_tab:
            return
        prev_tab = self._active_tab
        self._active_tab = name
        # 切离图标库时将焦点移回主窗口，避免隐藏的图标画布继续响应空格键
        if prev_tab == "icons":
            self.root.focus_set()
        ws.apply_tab_selection(self._tab_widgets, self._tab_panels, name)

    # ---------- 主题与样式同步 ----------
    def _style_mode_switch(self):
        ws.style_segmented_text(self.mode_switch, th.BG, th.INK_2)

    def _style_theme_switch(self):
        if hasattr(self, "theme_switch"):
            ws.style_segmented_text(self.theme_switch, th.INK, th.INK_3)

    def _sync_log_tag_colors(self):
        ws.sync_log_tag_colors(self.log_text)

    def _on_appearance_updated(self, _mode=None):
        """响应 CustomTkinter 实际外观切换，并去重避免 System 模式下重复全量重绘"""
        if self._closing:
            return
        dark = th.is_dark_mode()
        if dark == self._last_dark_mode:
            return
        self._last_dark_mode = dark
        self._sync_log_tag_colors()
        self._style_mode_switch()
        self._style_theme_switch()
        self.system_font_combo.refresh_theme()
        self.icon_list.refresh_theme()

    def _on_theme_change(self, value):
        target = {"自动": "System", "浅色": "Light", "深色": "Dark"}.get(value, "System")
        before = th.is_dark_mode()
        ctk.set_appearance_mode(target)
        self._style_theme_switch()
        if target == "System" and before == th.is_dark_mode():
            self.root.after(60, self._on_appearance_updated)

    # ---------- 模式、字符集与状态摘要 ----------
    def _on_mode_change(self, value):
        self.icons_only_var.set(value == "仅图标")
        self.no_icons_var.set(value == "仅文本")
        self._style_mode_switch()
        self._update_run_summary()

    def _step_font_size(self, delta):
        cur = self._safe_int(self.font_size_var, 16)
        self.font_size_var.set(str(max(FONT_SIZE_MIN, min(FONT_SIZE_MAX, cur + delta))))

    def _update_char_counts(self):
        if self._closing:
            return
        c1 = tasks.count_unique_printable(self.custom_chars_text.get("1.0", "end-1c"))
        c2 = tasks.count_unique_printable(self.custom_punct_text.get("1.0", "end-1c"))
        self.char_count_label.configure(text=f"{c1} 字")
        self.punct_count_label.configure(text=f"{c2} 字")

    def _reset_textbox(self, widget, text):
        widget.delete("1.0", tk.END)
        widget.insert("1.0", text)
        self._update_char_counts()

    def _reset_chars(self):
        self._reset_textbox(self.custom_chars_text, DEFAULT_CHINESE)

    def _reset_punct(self):
        self._reset_textbox(self.custom_punct_text, PUNCTUATION)

    def _effective_output_size(self):
        fs = tasks.clamp_font_size(self.font_size_var.get(), 16)
        if self.icons_only_var.get():
            icon_sz = self._safe_int(self.icon_size_var, 0)
            if FONT_SIZE_MIN <= icon_sz <= FONT_SIZE_MAX:
                return icon_sz
        return fs

    def _update_run_summary(self):
        if not hasattr(self, "run_meta_label"):
            return
        base = self.output_name_var.get().strip() or "myfont"
        mode_text = self.mode_switch.get() if hasattr(self, "mode_switch") else "文本＋图标"
        summary = tasks.format_run_summary(
            base, self._effective_output_size(), mode_text,
            self.icons_only_var.get(), self.no_icons_var.get(),
            self.include_ascii_var.get(), len(self._get_selected_icons()),
        )
        self.run_meta_label.configure(text=summary)

    def _set_run_state(self, state, title, pct_text=None):
        update_runbar_state(self, state, title, pct_text)

    # ---------- 主线程队列消费与只读日志写入 ----------
    def _enqueue(self, item):
        if not self._closing:
            self._ui_queue.put(item)

    def _poll_ui_queue(self):
        if self._closing:
            return
        events = tasks.drain_ui_queue(self._ui_queue, self._log_cleared_before, self._gen_token)
        if events["logs"]:
            self._append_log_batch(events["logs"])
        if events["progress"] is not None:
            self.progress_bar.set(events["progress"])
            self.progress_pct_label.configure(text=f"{int(events['progress'] * 100)}%")
        if events["fonts"] is not None:
            self._apply_scanned_fonts(*events["fonts"])
        if events["done"] is not None:
            self._on_generate_success(events["done"])
        elif events["cancelled"]:
            self._on_generate_cancelled()
        elif events["error"] is not None:
            self._on_generate_error(events["error"])

        if not self._closing:
            self._poll_job = self.root.after(40, self._poll_ui_queue)

    def _append_log_batch(self, batch):
        ws.append_log_batch(self.log_text, batch)

    def _log(self, msg, tag=None, token=None):
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        with self._log_lock:
            self._log_seq += 1
            seq = self._log_seq
        self._enqueue(("log", seq, token, ts, msg, tag))

    def _clear_log(self):
        # 仅过滤清空时刻及之前的旧序号，不吞掉当前运行任务后续产生的新日志
        with self._log_lock:
            self._log_cleared_before = self._log_seq
        ws.clear_log_textbox(self.log_text)

    # ---------- 文件、目录与字体同步 ----------
    def _browse_output_dir(self):
        initial = self.output_dir_var.get().strip() or str(Path.cwd())
        d = filedialog.askdirectory(title="选择输出目录", initialdir=initial if Path(initial).exists() else None)
        if d:
            self.output_dir_var.set(d)

    def _open_output_dir(self):
        d = self.output_dir_var.get().strip() or str(Path.cwd())
        tasks.open_or_create_output_dir(d, messagebox.askyesno, messagebox.showerror)

    def _browse_font(self):
        f = filedialog.askopenfilename(title="选择文本字体文件", filetypes=_FONT_FILETYPES)
        if f:
            self.font_path_var.set(f)
            self.system_font_var.set("")
            self._log(f"已选择文本字体文件: {Path(f).name}", "accent")

    def _browse_icon_font(self):
        f = filedialog.askopenfilename(title="选择图标字体文件 (如 segmdl2.ttf)", filetypes=_FONT_FILETYPES)
        if f:
            self.icon_font_path_var.set(f)
            self.icon_list.set_preview_font(f)
            self._log(f"已选择图标字体: {Path(f).name}", "success")

    def _on_font_path_edited(self, _event=None):
        """手动编辑文本字体路径后，若与当前系统字体不符则清空下拉选中名"""
        path = self.font_path_var.get().strip()
        sys_name = self.system_font_var.get().strip()
        if sys_name and path != (get_font_path(sys_name, self._font_map) or ""):
            self.system_font_var.set("")
        self._update_run_summary()

    def _on_icon_font_path_edited(self, _event=None):
        """手动编辑图标字体路径后同步刷新图标库预览字体"""
        self.icon_list.set_preview_font(self.icon_font_path_var.get().strip() or None)

    def _get_selected_icons(self):
        return [(name, code) for (name, code), var in self.icon_vars.items() if var.get()]

    def _scan_system_fonts(self, auto_select=False):
        if self._scanning_fonts:
            return
        self._scanning_fonts = True
        self.system_font_combo.set_scanning(True)
        tasks.start_font_scan_thread(auto_select, self._enqueue)

    def _apply_scanned_fonts(self, sorted_names, font_map, auto_select, icon_cand, error_msg=None):
        self._scanning_fonts = False
        self.system_font_combo.set_scanning(False)
        self._font_map = font_map
        self.system_font_combo.configure(values=sorted_names)
        if error_msg:
            self._log(error_msg, "error")
        if sorted_names:
            self._log(f"已扫描到 {len(sorted_names)} 个系统字体", "success")

        if auto_select and not self.font_path_var.get().strip():
            picked = tasks.pick_default_text_font(font_map)
            if picked:
                self.font_path_var.set(picked[1])
                self.system_font_var.set(picked[0])
                self._log(f"自动选择文本字体: {picked[0]}", "accent")

        if auto_select and not self.icon_font_path_var.get().strip() and icon_cand:
            self.icon_font_path_var.set(icon_cand)
            self.icon_list.set_preview_font(icon_cand)
            self._log(f"自动检测到图标字体: {Path(icon_cand).name}", "success")

    def _on_system_font_selected(self, display_name=None):
        name = display_name or self.system_font_var.get()
        path = get_font_path(name, self._font_map)
        if path:
            self.font_path_var.set(path)
            self._log(f"已选择字体: {name}", "accent")

    # ---------- 字库生成与回调 ----------
    def _safe_int(self, var, default=0):
        return tasks.safe_int(var.get(), default)

    def _start_generate(self):
        if self._is_generating:
            return
        req = tasks.build_generate_request(self, messagebox.askyesno, messagebox.showerror)
        if req is None:
            return

        self._gen_token += 1
        token = self._gen_token
        self._is_generating = True
        self._cancel_event = threading.Event()
        self.generate_btn.configure(state="disabled")
        self.progress_bar.set(0.05)
        self._set_run_state("running", "正在生成字库…", "5%")
        self._activate_tab("log")
        self._clear_log()
        self._log(f"开始生成: {req.output_name} ({req.effective_fs}px) -> {req.output_dir}", "accent", token=token)
        tasks.start_generate_thread(token, req, self._cancel_event, self._log, self._enqueue)

    def _finish_generate(self):
        self._is_generating = False
        self._cancel_event = None
        self.generate_btn.configure(state="normal")

    def _on_generate_success(self, count):
        self._finish_generate()
        self.progress_bar.set(1.0)
        self._set_run_state("done", f"生成完成 · 共 {count} 个字符", "100%")
        self._log(f"生成完成，共 {count} 个字符", "success")

    def _on_generate_cancelled(self):
        self._finish_generate()
        self.progress_bar.set(0)
        self._set_run_state("idle", "已取消生成", "0%")
        self._log("已取消生成", "accent")

    def _on_generate_error(self, error_msg):
        self._finish_generate()
        self.progress_bar.set(0)
        self._set_run_state("error", "生成失败，请查看运行日志", "0%")
        self._log(f"错误: {error_msg}", "error")
        self._activate_tab("log")
        messagebox.showerror("生成失败", error_msg)

    def _preview_font(self):
        preview_font(self)
