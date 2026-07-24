"""
VLW 字库生成器 - 图形界面
"""
import os
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from .core import generate_font
from .font_utils import get_font_path, scan_system_fonts
from .icon_list import VirtualIconList
from .icons_data import DEFAULT_CHINESE, PUNCTUATION
from .preview import preview_font, show_preview_window

# GUI 应用
# ====================================================================

class FontGeneratorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("VLW 字库生成器 - ESP32 TFT 平滑字体工具 By Moody")
        # 先隐藏窗口，计算好位置后再显示，避免闪现
        self.root.withdraw()

        self.root.geometry("1420x1020")
        self.root.minsize(800, 650)
        # 居中
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        wx = (sw - 1420) // 2
        wy = (sh - 1020) // 2
        self.root.geometry(f"1420x1020+{wx}+{wy}")
        self.root.deiconify()

        # 图标选择状态
        self.icon_vars = {}
        # 预览图片
        self.preview_image = None

        self._build_ui()
        # 预填默认中文字符 + 标点，分开两个框
        self.custom_chars_text.insert(1.0, DEFAULT_CHINESE)
        self.custom_punct_text.insert(1.0, PUNCTUATION)
        self._detect_default_fonts()

    def _build_ui(self):
        # 主容器
        main_frame = ttk.Frame(self.root, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # ========== 左侧：基本设置 ==========
        left_frame = ttk.LabelFrame(main_frame, text="基本设置", padding=10)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # 输出文件名
        ttk.Label(left_frame, text="输出文件名:").grid(row=0, column=0, sticky=tk.W, pady=2)
        self.output_name_var = tk.StringVar(value="myfont")
        ttk.Entry(left_frame, textvariable=self.output_name_var, width=20).grid(
            row=0, column=1, padx=5, pady=2, sticky=tk.W)

        # 字号
        ttk.Label(left_frame, text="字号 (px):").grid(row=1, column=0, sticky=tk.W, pady=2)
        self.font_size_var = tk.IntVar(value=16)
        fs_spin = ttk.Spinbox(left_frame, from_=8, to=128, textvariable=self.font_size_var,
                              width=8)
        fs_spin.grid(row=1, column=1, padx=5, pady=2, sticky=tk.W)

        # ====== 文本字体 (系统选择 + 手动) ======
        ttk.Label(left_frame, text="文本字体:").grid(row=2, column=0, sticky=tk.W, pady=2)

        # 系统字体下拉框
        font_sel_frame = ttk.Frame(left_frame)
        font_sel_frame.grid(row=2, column=1, columnspan=2, sticky=tk.EW, padx=5, pady=2)
        font_sel_frame.columnconfigure(0, weight=1)

        self.system_font_var = tk.StringVar()
        self.system_font_combo = ttk.Combobox(
            font_sel_frame, textvariable=self.system_font_var,
            state="readonly", width=50)
        self.system_font_combo.grid(row=0, column=0, sticky=tk.EW, padx=(0, 5))
        self.system_font_combo.bind("<<ComboboxSelected>>", self._on_system_font_selected)

        ttk.Button(font_sel_frame, text="刷新字体列表",
                   command=self._scan_system_fonts, width=12).grid(row=0, column=1)

        # 手动路径
        self.font_path_var = tk.StringVar(value="")
        ttk.Entry(left_frame, textvariable=self.font_path_var, width=20).grid(
            row=3, column=1, padx=5, pady=2, sticky=tk.EW)
        ttk.Button(left_frame, text="选择文件...", command=self._browse_font).grid(
            row=3, column=2, padx=5, pady=2)

        # 图标字体路径
        ttk.Label(left_frame, text="图标字体:").grid(row=4, column=0, sticky=tk.W, pady=2)
        self.icon_font_path_var = tk.StringVar(value="")
        ttk.Entry(left_frame, textvariable=self.icon_font_path_var, width=20).grid(
            row=4, column=1, padx=5, pady=2, sticky=tk.EW)
        ttk.Button(left_frame, text="选择文件...", command=self._browse_icon_font).grid(
            row=4, column=2, padx=5, pady=2)

        # 分隔线
        ttk.Separator(left_frame, orient=tk.HORIZONTAL).grid(
            row=5, column=0, columnspan=3, sticky=tk.EW, pady=8)

        # ========== 选项区域 ==========
        opt_frame = ttk.LabelFrame(left_frame, text="选项", padding=6)
        opt_frame.grid(row=6, column=0, columnspan=3, sticky=tk.EW, pady=4)

        opt_row = ttk.Frame(opt_frame)
        opt_row.pack(fill=tk.X)

        self.include_ascii_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt_row, text="ASCII",
                        variable=self.include_ascii_var).pack(side=tk.LEFT, padx=3)

        self.icons_only_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt_row, text="仅图标",
                        variable=self.icons_only_var, command=self._on_icons_only_change
                        ).pack(side=tk.LEFT, padx=3)

        self.no_icons_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt_row, text="无图标",
                        variable=self.no_icons_var, command=self._on_no_icons_change
                        ).pack(side=tk.LEFT, padx=3)

        ttk.Separator(opt_row, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=6)

        ttk.Label(opt_row, text="间距:").pack(side=tk.LEFT, padx=(0, 0))
        self.x_adv_offset_var = tk.IntVar(value=0)
        ttk.Spinbox(opt_row, from_=-5, to=10, textvariable=self.x_adv_offset_var,
                    width=5).pack(side=tk.LEFT, padx=1)

        ttk.Label(opt_row, text="基线:").pack(side=tk.LEFT, padx=(4, 0))
        self.dy_offset_var = tk.IntVar(value=0)
        ttk.Spinbox(opt_row, from_=-10, to=10, textvariable=self.dy_offset_var,
                    width=5).pack(side=tk.LEFT, padx=1)

        ttk.Label(opt_row, text="图标字号:").pack(side=tk.LEFT, padx=(4, 0))
        self.icon_size_var = tk.IntVar(value=0)
        ttk.Spinbox(opt_row, from_=0, to=128, textvariable=self.icon_size_var,
                    width=5).pack(side=tk.LEFT, padx=1)
        ttk.Label(opt_row, text="(0=同文本)", foreground="gray").pack(side=tk.LEFT, padx=1)

        # ========== 自定义文字（两个框：正文 + 符号）==========
        ttk.Label(left_frame, text="自定义汉字/文字:").grid(
            row=7, column=0, columnspan=3, sticky=tk.W, pady=(8, 2))

        self.custom_chars_text = tk.Text(left_frame, height=4, width=30, wrap=tk.WORD)
        self.custom_chars_text.grid(row=8, column=0, columnspan=3, pady=2, sticky=tk.NSEW)

        ttk.Label(left_frame, text="符号/标点:").grid(
            row=9, column=0, columnspan=3, sticky=tk.W, pady=(4, 2))

        self.custom_punct_text = tk.Text(left_frame, height=4, width=30, wrap=tk.WORD)
        self.custom_punct_text.grid(row=10, column=0, columnspan=3, pady=2, sticky=tk.NSEW)

        # 提示
        tip_label = ttk.Label(left_frame,
                              text="💡 上方填汉字/英文，下方填符号标点（已预填默认）。\n"
                                    "💡 ASCII 选项自动添加英文字母/数字；间距/基线微调字符位置。",
                              foreground="gray", justify=tk.LEFT)
        tip_label.grid(row=11, column=0, columnspan=3, sticky=tk.W, pady=(0, 4))

        # 输出目录（可编辑，自动创建）
        dir_frame = ttk.Frame(left_frame)
        dir_frame.grid(row=12, column=0, columnspan=3, sticky=tk.EW, pady=(4, 0))
        dir_frame.columnconfigure(1, weight=1)
        ttk.Label(dir_frame, text="输出目录:").grid(row=0, column=0, sticky=tk.W)
        self.output_dir_var = tk.StringVar(value=str(Path.cwd()))
        dir_entry = ttk.Entry(dir_frame, textvariable=self.output_dir_var, width=25)
        dir_entry.grid(row=0, column=1, sticky=tk.EW, padx=4)
        ttk.Button(dir_frame, text="📂 打开", command=self._open_output_dir,
                   width=6).grid(row=0, column=2, padx=4)

        left_frame.columnconfigure(1, weight=1)
        left_frame.rowconfigure(8, weight=1)
        left_frame.rowconfigure(10, weight=1)

        # ========== 右侧：图标选择 (虚拟列表) ==========
                # ========== 右侧：图标选择 (虚拟列表) ==========
        right_frame = ttk.LabelFrame(main_frame, text="图标选择", padding=10)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        self.icon_list = VirtualIconList(right_frame, self.icon_vars)

        # ========== 底部：操作按钮 + 日志 ==========
        bottom_frame = ttk.Frame(self.root, padding=(10, 0, 10, 10))
        bottom_frame.pack(fill=tk.X)

        # 按钮
        btn_frame = ttk.Frame(bottom_frame)
        btn_frame.pack(fill=tk.X, pady=(0, 5))

        self.generate_btn = ttk.Button(
            btn_frame, text="🚀 生成字库", command=self._start_generate)
        self.generate_btn.pack(side=tk.LEFT, padx=5)

        self.preview_btn = ttk.Button(
            btn_frame, text="👁 预览字体", command=self._preview_font)
        self.preview_btn.pack(side=tk.LEFT, padx=5)

        # 版本 + 署名 + GitHub
        info_frame = ttk.Frame(btn_frame)
        info_frame.pack(side=tk.RIGHT, padx=5)
        self._build_info_bar(info_frame)

        self.clear_btn = ttk.Button(
            btn_frame, text="清空日志", command=self._clear_log)
        self.clear_btn.pack(side=tk.RIGHT, padx=5)

        # 进度条
        self.progress_var = tk.DoubleVar(value=0)
        self.progress_bar = ttk.Progressbar(
            bottom_frame, variable=self.progress_var, mode='determinate')
        self.progress_bar.pack(fill=tk.X, pady=(0, 5))

        # 日志区域
        log_label = ttk.Label(bottom_frame, text="输出日志:")
        log_label.pack(anchor=tk.W)

        self.log_text = scrolledtext.ScrolledText(
            bottom_frame, height=8, width=100, wrap=tk.WORD,
            font=("Consolas", 9))
        self.log_text.pack(fill=tk.X)

        # 配置颜色
        self.log_text.tag_config("info", foreground="black")
        self.log_text.tag_config("success", foreground="green")
        self.log_text.tag_config("error", foreground="red")
        self.log_text.tag_config("warn", foreground="orange")

    def _log(self, msg, tag="info"):
        self.log_text.insert(tk.END, msg + "\n", tag)
        self.log_text.see(tk.END)
        self.root.update_idletasks()

    def _clear_log(self):
        self.log_text.delete(1.0, tk.END)

    def _build_info_bar(self, parent):
        """版本号 + 署名 + GitHub 按钮"""
        VERSION = "v1.0.0"
        GITHUB_URL = "https://github.com/zhMoody"

        ttk.Label(parent, text=VERSION, foreground="gray",
                  font=("Consolas", 9)).pack(side=tk.LEFT, padx=(0, 6))

        ttk.Label(parent, text="by zhMoody", foreground="gray",
                  font=("Microsoft YaHei", 9)).pack(side=tk.LEFT, padx=(0, 6))

        github_btn = tk.Label(parent, text="🌟 GitHub",
                              fg="#0078D4", cursor="hand2",
                              font=("Microsoft YaHei", 9, "bold"))
        github_btn.pack(side=tk.LEFT)
        github_btn.bind("<Button-1>", lambda e: self._open_github())
        github_btn.bind("<Enter>", lambda e: github_btn.config(fg="#0056A0"))
        github_btn.bind("<Leave>", lambda e: github_btn.config(fg="#0078D4"))

    def _open_github(self):
        import webbrowser
        webbrowser.open("https://github.com/zhMoody")

    def _open_output_dir(self):
        """一键打开输出目录"""
        d = self.output_dir_var.get().strip() or str(Path.cwd())
        if not Path(d).exists():
            Path(d).mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(d)
        except Exception:
            subprocess.Popen(["explorer", d])

    def _browse_font(self):
        f = filedialog.askopenfilename(
            title="选择文本字体文件",
            filetypes=[("TrueType 字体", "*.ttf *.ttc"), ("所有文件", "*.*")])
        if f:
            self.font_path_var.set(f)

    def _browse_icon_font(self):
        f = filedialog.askopenfilename(
            title="选择图标字体文件 (如 segmdl2.ttf)",
            filetypes=[("TrueType 字体", "*.ttf *.ttc"), ("所有文件", "*.*")])
        if f:
            self.icon_font_path_var.set(f)
            self.icon_list.set_preview_font(f)
            self._log(f"✓ 已选择图标字体: {Path(f).name}", "success")
    def _on_icons_only_change(self):
        if self.icons_only_var.get():
            self.no_icons_var.set(False)

    def _on_no_icons_change(self):
        if self.no_icons_var.get():
            self.icons_only_var.set(False)

    def _get_selected_icons(self):
        return [(name, code) for (name, code), var in self.icon_vars.items() if var.get()]

    def _start_generate(self):
        """在后台线程中执行生成"""
        # 基本验证
        output_dir = self.output_dir_var.get().strip() or str(Path.cwd())
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        output_name = self.output_name_var.get().strip()
        if not output_name:
            messagebox.showerror("错误", "请输入输出文件名")
            return

        # 检查字体
        if not self.icons_only_var.get():
            fp = self.font_path_var.get().strip()
            if fp and not Path(fp).exists():
                if not messagebox.askyesno("警告",
                                            f"字体文件不存在:\n{fp}\n是否尝试自动查找? / 继续?"):
                    return

        if self._get_selected_icons():
            ip = self.icon_font_path_var.get().strip()
            if ip and not Path(ip).exists():
                if not messagebox.askyesno("警告",
                                            f"图标字体文件不存在:\n{ip}\n是否尝试自动查找? / 继续?"):
                    return

        # 文件名自动追加字号: xxx → xxx_16
        fs = self.font_size_var.get()
        output_name = f"{output_name}_{fs}"

        # 禁用按钮
        self.generate_btn.config(state=tk.DISABLED)
        self.progress_var.set(5)
        self._clear_log()
        self._log("🚀 开始生成字库...\n", "info")
        self._log(f"  文件名: {output_name}")
        self._log(f"  字号: {fs}px")
        self._log(f"  输出目录: {output_dir}")

        custom_chars = (self.custom_chars_text.get(1.0, tk.END).strip()
                        + self.custom_punct_text.get(1.0, tk.END).strip())

        # 启动后台线程
        thread = threading.Thread(target=self._generate_thread, args=(
            output_dir, output_name,
            self.font_size_var.get(),
            self.font_path_var.get().strip() or None,
            self.icon_font_path_var.get().strip() or None,
            custom_chars or None,
            self.include_ascii_var.get(),
            self._get_selected_icons(),
            self.icons_only_var.get(),
            self.no_icons_var.get(),
            self.x_adv_offset_var.get(),
            self.dy_offset_var.get(),
            self.icon_size_var.get() or None,
        ), daemon=True)
        thread.start()

    def _generate_thread(self, *args):
        """后台执行生成"""
        # 进度回调：写日志 + 更新进度条
        total_chars = 0
        def _progress(msg, self_ref=self):
            self_ref._log(msg)
            nonlocal total_chars
            # 解析 "  进度: 200/1000" 或 "  图标进度: 5/100"
            if "进度:" in msg and "/" in msg:
                try:
                    part = msg.split("进度:")[-1].strip()
                    done, total = part.split("/")
                    done, total = int(done), int(total)
                    total_chars = total
                    if total > 0:
                        pct = min(98, 5 + int(done / total * 90))
                        # 线程安全地更新进度条
                        self_ref.root.after(0, self_ref.progress_var.set, pct)
                except Exception:
                    pass

        try:
            count = generate_font(
                output_dir=args[0],
                output_name=args[1],
                font_size=args[2],
                font_path=args[3],
                icon_font_path=args[4],
                custom_chars=args[5],
                include_ascii=args[6],
                selected_icons=args[7],
                icons_only=args[8],
                no_icons=args[9],
                x_adv_offset=args[10],
                dy_offset=args[11],
                icon_size=args[12],
                progress_callback=_progress,
            )
            self.root.after(0, self._on_generate_success, count)
        except Exception as e:
            self.root.after(0, self._on_generate_error, str(e))

    def _on_generate_success(self, count):
        self.progress_var.set(100)
        self.generate_btn.config(state=tk.NORMAL)
        self._log(f"\n🎉 生成完成! 共 {count} 个字符", "success")
        self.progress_var.set(0)

    def _on_generate_error(self, error_msg):
        self.progress_var.set(0)
        self.generate_btn.config(state=tk.NORMAL)
        self._log(f"\n❌ 错误: {error_msg}", "error")
        messagebox.showerror("生成失败", error_msg)


    def _preview_font(self):
        """预览字体渲染效果"""
        preview_font(self)

    def _show_preview_window(self, img, title):
        """显示预览图片在新窗口，居中于主窗口"""
        show_preview_window(self.root, img, title)

    def _detect_default_fonts(self):
        """自动检测系统字体"""
        sorted_names, font_map = scan_system_fonts()
        if sorted_names:
            self._log(f"✓ 已扫描到 {len(sorted_names)} 个系统字体", "success")
        self.system_font_combo["values"] = sorted_names
        self._font_map = font_map

        # 中文优先选中
        cn_keywords = ["霞鹜文楷", "LXGW", "微软雅黑", "msyh", "SimHei", "黑体", "宋体", "楷体"]
        for kw in cn_keywords:
            for display, path in font_map.items():
                if kw.lower() in display.lower() or kw.lower() in path.lower():
                    self.font_path_var.set(path)
                    self.system_font_var.set(display)
                    self._log(f"✓ 自动选择文本字体: {display}", "success")
                    break
            if self.font_path_var.get():
                break

        # 图标字体
        icon_path = "C:/Windows/Fonts/segmdl2.ttf"
        if Path(icon_path).exists():
            self.icon_font_path_var.set(icon_path)
            self._log(f"✓ 自动检测到图标字体: segmdl2.ttf", "success")
            self.icon_list.set_preview_font(icon_path)

    def _on_system_font_selected(self, event=None):
        """从系统字体下拉列表选择后自动填入路径"""
        display_name = self.system_font_var.get()
        path = get_font_path(display_name, self._font_map if hasattr(self, '_font_map') else None)
        if path:
            self.font_path_var.set(path)
            self._log(f"✓ 已选择字体: {display_name}", "success")

    def _scan_system_fonts(self):
        """刷新系统字体列表"""
        self._detect_default_fonts()
