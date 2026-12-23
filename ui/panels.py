"""
VLW 字库生成器 - 暖纸/墨色面板构建（左栏生成设置与底部 Runbar）
"""
import customtkinter as ctk

from .widgets.font_picker import SearchableFontPicker
from .theme import (
    ACCENT,
    ACCENT_CONTRAST,
    ACCENT_SOFT,
    ACCENT_STRONG,
    DANGER,
    DANGER_SOFT,
    INK,
    INK_2,
    INK_3,
    LINE,
    LINE_STRONG,
    SUCCESS,
    SUCCESS_SOFT,
    SURFACE,
    SURFACE_2,
    SURFACE_3,
    mono_font,
    ui_font,
)

_RUN_STATE_STYLES = {
    "running": (ACCENT_SOFT, ACCENT, ACCENT, ACCENT),
    "error": (DANGER_SOFT, DANGER, DANGER, DANGER),
    "done": (SUCCESS_SOFT, SUCCESS, SUCCESS, SUCCESS),
    "idle": (SUCCESS_SOFT, SUCCESS, ACCENT, INK_3),
}


def make_panel(parent):
    """创建主圆角面板（对应设计稿 .panel）"""
    return ctk.CTkFrame(
        parent, corner_radius=18, border_width=1, border_color=LINE, fg_color=SURFACE
    )


def make_input(parent, variable, width=None, height=36, justify="left", font=None):
    """创建暖纸风输入框"""
    kwargs = dict(
        textvariable=variable,
        height=height,
        corner_radius=9,
        border_width=1,
        border_color=LINE,
        fg_color=SURFACE_2,
        text_color=INK,
        justify=justify,
        font=font or ui_font(12),
    )
    if width is not None:
        kwargs["width"] = width
    return ctk.CTkEntry(parent, **kwargs)


def make_secondary_btn(parent, text, command, width=64, height=36):
    """创建描边次级按钮（对应 .btn-secondary）"""
    return ctk.CTkButton(
        parent,
        text=text,
        width=width,
        height=height,
        corner_radius=9,
        border_width=1,
        border_color=LINE,
        fg_color="transparent",
        hover_color=SURFACE_3,
        text_color=INK_2,
        font=ui_font(12, "bold"),
        command=command,
    )


def _section_header(parent, cn_title, en_tag, top_pad=0):
    if top_pad:
        ctk.CTkFrame(parent, height=1, fg_color=LINE).pack(fill="x", pady=(top_pad, 8))
    row = ctk.CTkFrame(parent, height=18, fg_color="transparent")
    row.pack(fill="x", pady=(0, 6))
    ctk.CTkLabel(
        row, text=cn_title, height=18, font=ui_font(11, "bold"), text_color=INK_2
    ).pack(side="left")
    ctk.CTkFrame(row, height=1, fg_color=LINE).pack(side="left", fill="x", expand=True, padx=8)
    ctk.CTkLabel(
        row, text=en_tag, height=18, font=mono_font(9), text_color=INK_3
    ).pack(side="right")


def _field_label(parent, left_text, right_text=None):
    row = ctk.CTkFrame(parent, height=18, fg_color="transparent")
    row.pack(fill="x", pady=(0, 3))
    ctk.CTkLabel(
        row, text=left_text, height=18, font=ui_font(11), text_color=INK_2
    ).pack(side="left")
    if right_text:
        ctk.CTkLabel(
            row, text=right_text, height=18, font=mono_font(10), text_color=INK_3
        ).pack(side="right")


def build_settings_panel(parent, app):
    """构建左侧「01 生成设置」完整面板（使用 CTkScrollableFrame 承载表单，避免小屏截断）"""
    panel = make_panel(parent)
    btn_w = 58
    ctrl_h = 32

    # 顶栏：01 徽章 + 生成设置 + 即时生效（与右栏 tab_bar 同高 52px，左右分割线精确齐平）
    head = ctk.CTkFrame(panel, height=52, fg_color="transparent")
    head.pack(fill="x", padx=18)
    head.grid_propagate(False)
    head.rowconfigure(0, weight=1)
    head.columnconfigure(1, weight=1)

    head_left = ctk.CTkFrame(head, width=0, fg_color="transparent")
    head_left.grid(row=0, column=0, sticky="w")
    ctk.CTkLabel(
        head_left, text="01", width=26, height=22, corner_radius=6,
        fg_color=ACCENT_SOFT, text_color=ACCENT_STRONG, font=mono_font(10, "bold"),
    ).pack(side="left", padx=(0, 8))
    ctk.CTkLabel(
        head_left, text="生成设置", height=22, font=ui_font(15, "bold"), text_color=INK
    ).pack(side="left")

    head_right = ctk.CTkFrame(head, width=0, fg_color="transparent")
    head_right.grid(row=0, column=1, sticky="e")
    ctk.CTkFrame(head_right, width=6, height=6, corner_radius=3, fg_color=SUCCESS).pack(
        side="left", padx=(0, 6)
    )
    ctk.CTkLabel(
        head_right, text="即时生效", height=18, font=ui_font(11), text_color=INK_3
    ).pack(side="left")

    ctk.CTkFrame(panel, height=1, fg_color=LINE).pack(fill="x")

    # 主体表单：使用可滚动容器，避免小屏或 Windows HiDPI 缩放下底部设置被截断
    body = ctk.CTkScrollableFrame(
        panel,
        fg_color="transparent",
        scrollbar_button_color=LINE_STRONG,
        scrollbar_button_hover_color=INK_3,
    )
    body.pack(fill="both", expand=True, padx=(12, 6), pady=(8, 10))

    # --- 1. 输出文件 ---
    _section_header(body, "输出文件", "OUTPUT")

    row1 = ctk.CTkFrame(body, fg_color="transparent")
    row1.pack(fill="x", pady=(0, 8))
    row1.columnconfigure(0, weight=1)
    row1.columnconfigure(1, weight=0, minsize=104)

    name_col = ctk.CTkFrame(row1, width=0, fg_color="transparent")
    name_col.grid(row=0, column=0, sticky="ew", padx=(0, 8))
    _field_label(name_col, "文件名")
    make_input(name_col, app.output_name_var, width=10, height=ctrl_h).pack(fill="x")

    size_col = ctk.CTkFrame(row1, width=104, fg_color="transparent")
    size_col.grid(row=0, column=1, sticky="ew")
    _field_label(size_col, "字号", "px")
    stepper = ctk.CTkFrame(
        size_col, width=104, height=ctrl_h, corner_radius=9,
        border_width=1, border_color=LINE, fg_color=SURFACE_2,
    )
    stepper.pack(fill="x")
    stepper.pack_propagate(False)
    ctk.CTkButton(
        stepper, text="−", width=28, height=ctrl_h - 4, corner_radius=7,
        fg_color="transparent", hover_color=SURFACE_3, text_color=INK_2,
        font=ui_font(15, "bold"), command=lambda: app._step_font_size(-1),
    ).pack(side="left", padx=(2, 0), pady=2)
    ctk.CTkEntry(
        stepper, textvariable=app.font_size_var, width=42, height=ctrl_h - 6,
        border_width=0, fg_color="transparent", text_color=INK,
        justify="center", font=mono_font(12, "bold"),
    ).pack(side="left", fill="x", expand=True, pady=2)
    ctk.CTkButton(
        stepper, text="+", width=28, height=ctrl_h - 4, corner_radius=7,
        fg_color="transparent", hover_color=SURFACE_3, text_color=INK_2,
        font=ui_font(15, "bold"), command=lambda: app._step_font_size(1),
    ).pack(side="right", padx=(0, 2), pady=2)

    _field_label(body, "输出目录")
    dir_row = ctk.CTkFrame(body, fg_color="transparent")
    dir_row.pack(fill="x")
    make_input(dir_row, app.output_dir_var, height=ctrl_h).pack(
        side="left", fill="x", expand=True, padx=(0, 6)
    )
    make_secondary_btn(dir_row, "浏览", app._browse_output_dir, width=48, height=ctrl_h).pack(
        side="left", padx=(0, 6)
    )
    make_secondary_btn(dir_row, "打开", app._open_output_dir, width=48, height=ctrl_h).pack(
        side="right"
    )

    # --- 2. 字体来源 ---
    _section_header(body, "字体来源", "TYPEFACES", top_pad=10)

    _field_label(body, "系统字体")
    sys_row = ctk.CTkFrame(body, fg_color="transparent")
    sys_row.pack(fill="x", pady=(0, 8))
    app.system_font_combo = SearchableFontPicker(
        sys_row,
        variable=app.system_font_var,
        command=app._on_system_font_selected,
        height=ctrl_h,
    )
    app.system_font_combo.pack(side="left", fill="x", expand=True, padx=(0, 8))
    make_secondary_btn(sys_row, "刷新", app._scan_system_fonts, width=btn_w, height=ctrl_h).pack(
        side="right"
    )

    _field_label(body, "文本字体文件")
    fp_row = ctk.CTkFrame(body, fg_color="transparent")
    fp_row.pack(fill="x", pady=(0, 8))
    font_entry = make_input(fp_row, app.font_path_var, height=ctrl_h)
    font_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
    font_entry.bind("<FocusOut>", app._on_font_path_edited)
    font_entry.bind("<Return>", app._on_font_path_edited)
    make_secondary_btn(fp_row, "浏览", app._browse_font, width=btn_w, height=ctrl_h).pack(
        side="right"
    )

    _field_label(body, "图标字体", "Segoe MDL2")
    ip_row = ctk.CTkFrame(body, fg_color="transparent")
    ip_row.pack(fill="x")
    icon_entry = make_input(ip_row, app.icon_font_path_var, height=ctrl_h)
    icon_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
    icon_entry.bind("<FocusOut>", app._on_icon_font_path_edited)
    icon_entry.bind("<Return>", app._on_icon_font_path_edited)
    make_secondary_btn(ip_row, "浏览", app._browse_icon_font, width=btn_w, height=ctrl_h).pack(
        side="right"
    )

    # --- 3. 字符策略 ---
    _section_header(body, "字符策略", "CHARSET", top_pad=10)

    app.mode_switch = ctk.CTkSegmentedButton(
        body,
        values=["文本＋图标", "仅文本", "仅图标"],
        command=app._on_mode_change,
        height=32,
        corner_radius=10,
        fg_color=SURFACE_2,
        unselected_color=SURFACE_2,
        unselected_hover_color=SURFACE_3,
        selected_color=INK,
        selected_hover_color=INK,
        text_color=INK_2,
        font=ui_font(11, "bold"),
    )
    app.mode_switch.set("文本＋图标")
    app.mode_switch.pack(fill="x", pady=(0, 8))
    app._style_mode_switch()

    ctk.CTkCheckBox(
        body,
        text="包含 ASCII  (32 — 126)",
        variable=app.include_ascii_var,
        command=app._update_run_summary,
        font=ui_font(12),
        text_color=INK_2,
        checkbox_width=17,
        checkbox_height=17,
        corner_radius=5,
        border_width=1,
        border_color=LINE_STRONG,
        fg_color=ACCENT,
        hover_color=ACCENT_STRONG,
        checkmark_color=ACCENT_CONTRAST,
    ).pack(anchor="w", pady=(0, 8))

    mini = ctk.CTkFrame(body, fg_color="transparent")
    mini.pack(fill="x", pady=(0, 6))
    for col, (lbl, unit, var) in enumerate((
        ("间距", "px", app.x_adv_offset_var),
        ("基线", "px", app.dy_offset_var),
        ("图标字号", "0=继承", app.icon_size_var),
    )):
        mini.columnconfigure(col, weight=1, uniform="mini")
        cell = ctk.CTkFrame(mini, width=0, fg_color="transparent")
        cell.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 5, 0 if col == 2 else 5))
        head_row = ctk.CTkFrame(cell, width=0, height=18, fg_color="transparent")
        head_row.pack(fill="x", padx=2, pady=(0, 3))
        ctk.CTkLabel(
            head_row, text=lbl, width=0, height=18, font=ui_font(11), text_color=INK_2
        ).pack(side="left")
        ctk.CTkLabel(
            head_row, text=unit, width=0, height=18, font=mono_font(9), text_color=INK_3
        ).pack(side="left", padx=(4, 0), pady=(1, 0))
        make_input(cell, var, width=10, height=30, justify="center", font=mono_font(11, "bold")).pack(fill="x")

    ctk.CTkLabel(
        body,
        text="ⓘ  图标字号设为 0 时沿用上方文本字号；偏移量可为负数。",
        height=18,
        font=ui_font(10),
        text_color=INK_3,
        anchor="w",
        justify="left",
    ).pack(fill="x", pady=(2, 0))
    return panel


def build_runbar(parent, app):
    """构建底部悬浮操作条（对应 .runbar）"""
    bar = ctk.CTkFrame(
        parent, height=72, corner_radius=16, border_width=1, border_color=LINE, fg_color=SURFACE
    )
    bar.pack_propagate(False)

    # 右侧操作按钮与中间进度区优先占位，防止左侧长文件名挤掉控件
    actions = ctk.CTkFrame(bar, fg_color="transparent")
    actions.pack(side="right", padx=(12, 16))

    app.preview_btn = make_secondary_btn(actions, "预览字体", app._preview_font, width=96, height=38)
    app.preview_btn.pack(side="left", padx=(0, 8))

    app.generate_btn = ctk.CTkButton(
        actions,
        text="生成字库  →",
        width=136,
        height=40,
        corner_radius=10,
        fg_color=ACCENT,
        hover_color=ACCENT_STRONG,
        text_color=ACCENT_CONTRAST,
        font=ui_font(13, "bold"),
        command=app._start_generate,
    )
    app.generate_btn.pack(side="left")

    prog_box = ctk.CTkFrame(bar, fg_color="transparent", width=220)
    prog_box.pack(side="right", fill="y", padx=16, pady=16)
    prog_box.pack_propagate(False)

    prog_head = ctk.CTkFrame(prog_box, fg_color="transparent")
    prog_head.pack(fill="x", pady=(2, 6))
    app.progress_label = ctk.CTkLabel(prog_head, text="生成进度", font=ui_font(10), text_color=INK_3)
    app.progress_label.pack(side="left")
    app.progress_pct_label = ctk.CTkLabel(prog_head, text="0%", font=mono_font(10, "bold"), text_color=INK_2)
    app.progress_pct_label.pack(side="right")

    app.progress_bar = ctk.CTkProgressBar(
        prog_box, height=6, corner_radius=3, fg_color=SURFACE_3, progress_color=ACCENT
    )
    app.progress_bar.set(0)
    app.progress_bar.pack(fill="x")

    # 左侧状态圆点 + 标题 + 摘要最后布局，占用剩余空间
    left = ctk.CTkFrame(bar, fg_color="transparent")
    left.pack(side="left", fill="both", expand=True, padx=(16, 12), pady=12)

    app.run_orb_outer = ctk.CTkFrame(left, width=34, height=34, corner_radius=17, fg_color=SUCCESS_SOFT)
    app.run_orb_outer.pack(side="left", padx=(0, 12))
    app.run_orb_outer.pack_propagate(False)
    app.run_orb_inner = ctk.CTkFrame(app.run_orb_outer, width=8, height=8, corner_radius=4, fg_color=SUCCESS)
    app.run_orb_inner.place(relx=0.5, rely=0.5, anchor="center")

    copy_box = ctk.CTkFrame(left, fg_color="transparent")
    copy_box.pack(side="left", fill="x", expand=True)
    app.run_title_label = ctk.CTkLabel(
        copy_box, text="准备生成", font=ui_font(13, "bold"), text_color=INK, anchor="w"
    )
    app.run_title_label.pack(fill="x", anchor="w")
    app.run_meta_label = ctk.CTkLabel(
        copy_box,
        text="myfont_16.vlw + .h · 文本＋图标 · 0 个图标",
        width=260,
        font=mono_font(10),
        text_color=INK_3,
        anchor="w",
        justify="left",
    )
    app.run_meta_label.pack(fill="x", anchor="w")
    return bar


def update_runbar_state(app, state, title, pct_text=None):
    """同步底部 Runbar 与日志指示点的状态色、标题及进度百分比"""
    app.run_title_label.configure(text=title)
    orb_outer, orb_inner, bar_color, dot_color = _RUN_STATE_STYLES.get(state, _RUN_STATE_STYLES["idle"])
    app.run_orb_outer.configure(fg_color=orb_outer)
    app.run_orb_inner.configure(fg_color=orb_inner)
    app.progress_bar.configure(progress_color=bar_color)
    app.log_dot.configure(fg_color=dot_color)
    if pct_text is not None:
        app.progress_pct_label.configure(text=pct_text)
