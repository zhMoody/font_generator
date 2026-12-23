"""
VLW 字库生成器 - 顶部栏与右栏工作区面板（图标库 / 字符集 / 深墨终端日志）
"""
import tkinter as tk
import webbrowser

import customtkinter as ctk

from .panels import make_panel, make_secondary_btn
from .theme import (
    ACCENT,
    ACCENT_SOFT,
    ACCENT_STRONG,
    BG,
    INK,
    INK_2,
    INK_3,
    LINE,
    LOG_ACCENT,
    LOG_BG,
    LOG_BORDER,
    LOG_BTN_BORDER,
    LOG_BTN_HOVER,
    LOG_DANGER,
    LOG_MUTED,
    LOG_SUCCESS,
    LOG_TEXT,
    MARK_DOT,
    SURFACE,
    SURFACE_2,
    SURFACE_3,
    mono_font,
    pick,
    ui_font,
)
from .widgets.icon_list import VirtualIconList

try:
    from ..core.icons_data import MDL2_ICONS
except ImportError:
    from core.icons_data import MDL2_ICONS


def build_topbar(parent, app, version, github_url):
    """构建顶部品牌区 + 主题切换 + GitHub 入口"""
    bar = ctk.CTkFrame(parent, fg_color="transparent")

    brand = ctk.CTkFrame(bar, fg_color="transparent")
    brand.pack(side="left")

    mark = ctk.CTkFrame(brand, width=42, height=42, corner_radius=12, fg_color=INK)
    mark.pack(side="left", padx=(0, 12))
    mark.pack_propagate(False)
    ctk.CTkLabel(
        mark, text="V", font=ui_font(20, "bold"), text_color=BG, fg_color="transparent"
    ).place(relx=0.46, rely=0.5, anchor="center")
    ctk.CTkFrame(mark, width=5, height=5, corner_radius=3, fg_color=MARK_DOT).place(x=29, y=29)

    copy = ctk.CTkFrame(brand, fg_color="transparent")
    copy.pack(side="left")
    ctk.CTkLabel(
        copy, text="TFT_ESPI / SMOOTH FONT STUDIO",
        font=mono_font(10, "bold"), text_color=ACCENT_STRONG,
    ).pack(anchor="w")

    title_row = ctk.CTkFrame(copy, fg_color="transparent")
    title_row.pack(anchor="w")
    ctk.CTkLabel(
        title_row, text="VLW 字库生成器", font=ui_font(20, "bold"), text_color=INK
    ).pack(side="left")
    ctk.CTkLabel(
        title_row, text=version, width=0, height=18, corner_radius=5, fg_color=SURFACE_2,
        text_color=INK_3, font=mono_font(9), padx=6, pady=0,
    ).pack(side="left", padx=(8, 0), pady=(2, 0))

    actions = ctk.CTkFrame(bar, fg_color="transparent")
    actions.pack(side="right")

    app.theme_switch = ctk.CTkSegmentedButton(
        actions,
        values=["自动", "浅色", "深色"],
        command=app._on_theme_change,
        height=34,
        corner_radius=10,
        fg_color=SURFACE_2,
        unselected_color=SURFACE_2,
        unselected_hover_color=SURFACE_3,
        selected_color=SURFACE,
        selected_hover_color=SURFACE,
        text_color=INK_2,
        font=ui_font(11, "bold"),
    )
    app.theme_switch.set("自动")
    app.theme_switch.pack(side="left", padx=(0, 10))

    make_secondary_btn(
        actions, "GitHub ↗", lambda: webbrowser.open(github_url), width=84, height=34
    ).pack(side="left")
    return bar


def build_chars_panel(parent, app):
    """构建右栏「字符集」Tab 内容"""
    wrap = ctk.CTkFrame(parent, fg_color="transparent")
    wrap.columnconfigure(0, weight=1)
    wrap.rowconfigure(0, weight=1)
    wrap.rowconfigure(1, weight=1)

    def _char_card(row_idx, kicker, title, reset_cmd, attr_text, attr_count):
        card = ctk.CTkFrame(
            wrap, corner_radius=14, border_width=1, border_color=LINE, fg_color=SURFACE_2
        )
        card.grid(row=row_idx, column=0, sticky="nsew", pady=(0, 10))
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=14, pady=(10, 6))

        left = ctk.CTkFrame(head, fg_color="transparent")
        left.pack(side="left")
        ctk.CTkLabel(left, text=kicker, font=mono_font(9), text_color=INK_3).pack(anchor="w")
        ctk.CTkLabel(left, text=title, font=ui_font(13, "bold"), text_color=INK).pack(anchor="w")

        right = ctk.CTkFrame(head, fg_color="transparent")
        right.pack(side="right")
        cnt_lbl = ctk.CTkLabel(
            right, text="0 字", width=0, height=20, corner_radius=6, fg_color=SURFACE,
            text_color=INK_2, font=mono_font(10), padx=7, pady=0,
        )
        cnt_lbl.pack(side="left", padx=(0, 6))
        setattr(app, attr_count, cnt_lbl)
        ctk.CTkButton(
            right, text="恢复默认", width=62, height=26, corner_radius=7,
            fg_color="transparent", hover_color=SURFACE_3, text_color=INK_3,
            font=ui_font(11), command=reset_cmd,
        ).pack(side="left")

        tb = ctk.CTkTextbox(
            card, corner_radius=8, border_width=0, fg_color="transparent",
            text_color=INK, font=ui_font(12), wrap="word",
        )
        tb.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        for ev in ("<KeyRelease>", "<<Paste>>", "<<Cut>>", "<<Clear>>"):
            tb.bind(
                ev,
                lambda _e, widget=tb: None if app._closing else widget.after(1, app._update_char_counts),
            )
        setattr(app, attr_text, tb)

    _char_card(0, "COLLECTION 01", "自定义汉字 / 文字", app._reset_chars, "custom_chars_text", "char_count_label")
    _char_card(1, "COLLECTION 02", "符号 / 标点", app._reset_punct, "custom_punct_text", "punct_count_label")

    ctk.CTkLabel(
        wrap,
        text="ⓘ  两个文本框会合并去重，再与 ASCII 及所选图标一起写入 VLW 字库。",
        font=ui_font(11), text_color=INK_3, anchor="w",
    ).grid(row=2, column=0, sticky="w", padx=2)
    return wrap


def build_log_panel(parent, app):
    """构建右栏「运行日志」深墨终端 Tab"""
    shell = ctk.CTkFrame(
        parent, corner_radius=14, border_width=1, border_color=LOG_BORDER, fg_color=LOG_BG
    )
    bar = ctk.CTkFrame(shell, height=38, fg_color="transparent")
    bar.pack(fill="x", padx=14, pady=(6, 2))
    bar.pack_propagate(False)

    dots = ctk.CTkFrame(bar, fg_color="transparent")
    dots.pack(side="left")
    for idx, color in enumerate((LOG_ACCENT, LOG_BTN_BORDER, LOG_BTN_BORDER)):
        ctk.CTkFrame(dots, width=7, height=7, corner_radius=4, fg_color=color).pack(
            side="left", padx=(0 if idx == 0 else 4, 0)
        )
    ctk.CTkLabel(bar, text="  build.log", font=mono_font(11), text_color=LOG_MUTED).pack(side="left")

    ctk.CTkButton(
        bar, text="清空日志", width=64, height=24, corner_radius=6,
        fg_color="transparent", hover_color=LOG_BTN_HOVER, text_color=LOG_MUTED,
        font=ui_font(11), command=app._clear_log,
    ).pack(side="right")

    ctk.CTkFrame(shell, height=1, fg_color=LOG_BORDER).pack(fill="x")

    app.log_text = ctk.CTkTextbox(
        shell, corner_radius=0, border_width=0, fg_color="transparent",
        text_color=LOG_TEXT, font=mono_font(11), wrap="word", state="disabled",
    )
    app.log_text.pack(fill="both", expand=True, padx=12, pady=8)
    return shell


def build_library_panel(parent, app):
    """构建右侧工作区卡片（底线 Tab 切换 + 图标库 / 字符集 / 运行日志）"""
    panel = make_panel(parent)

    tab_bar = ctk.CTkFrame(panel, height=52, fg_color="transparent")
    tab_bar.pack(fill="x", padx=18)
    tab_bar.pack_propagate(False)

    tabs_left = ctk.CTkFrame(tab_bar, width=0, height=52, fg_color="transparent")
    tabs_left.pack(side="left", fill="y")

    for key, label, badge_text in (
        ("icons", "图标库", str(len(MDL2_ICONS))),
        ("chars", "字符集", None),
        ("log", "运行日志", "●"),
    ):
        # 显式 width=0 取消 CTkFrame 默认 200px 宽度，使每个 Tab 紧贴内容
        item = ctk.CTkFrame(tabs_left, width=0, height=52, fg_color="transparent", cursor="hand2")
        item.pack(side="left", fill="y", padx=(0, 22))

        btn_row = ctk.CTkFrame(item, width=0, height=30, fg_color="transparent", cursor="hand2")
        btn_row.pack(expand=True, padx=4)

        lbl = ctk.CTkLabel(
            btn_row, text=label, text_color=INK_3, font=ui_font(13, "bold"), cursor="hand2"
        )
        lbl.pack(side="left")

        badge = None
        if badge_text == "●":
            badge = ctk.CTkFrame(
                btn_row, width=7, height=7, corner_radius=4, fg_color=INK_3, cursor="hand2"
            )
            badge.pack(side="left", padx=(6, 0))
            app.log_dot = badge
        elif badge_text is not None:
            badge = ctk.CTkLabel(
                btn_row, text=badge_text, width=0, height=18, corner_radius=5,
                fg_color=ACCENT_SOFT, text_color=ACCENT_STRONG,
                font=mono_font(9, "bold"), padx=5, pady=0, cursor="hand2",
            )
            badge.pack(side="left", padx=(6, 0))

        indicator = ctk.CTkFrame(item, width=0, height=2, corner_radius=1, fg_color="transparent")
        indicator.pack(fill="x", side="bottom")

        # 整个 Tab 容器任意位置均可点击；离开时仅当指针真正移出当前容器才恢复色值，避免内部闪烁
        def _is_inside_item(widget_at_ptr, container=item):
            cur = widget_at_ptr
            while cur is not None:
                if cur == container:
                    return True
                cur = getattr(cur, "master", None)
            return False

        def _on_tab_leave(event, tab=key, tl=lbl, container=item):
            if app._active_tab == tab:
                return
            try:
                under = container.winfo_containing(event.x_root, event.y_root)
            except Exception:
                under = None
            if not _is_inside_item(under, container):
                tl.configure(text_color=INK_3)

        def _bind_tab_events(widget, k=key, text_lbl=lbl):
            widget.bind("<Button-1>", lambda _e, tab=k: app._activate_tab(tab))
            widget.bind("<Enter>", lambda _e, tab=k, tl=text_lbl: (
                tl.configure(text_color=INK) if app._active_tab != tab else None
            ))
            widget.bind("<Leave>", lambda e, tab=k, tl=text_lbl: _on_tab_leave(e, tab, tl))

        for target in (item, btn_row, lbl, indicator, *([badge] if badge is not None else [])):
            _bind_tab_events(target)

        app._tab_widgets[key] = (lbl, badge, indicator)

    ctk.CTkLabel(
        tab_bar, text="MDL2 ASSETS · SMOOTH FONT", font=mono_font(9), text_color=INK_3
    ).pack(side="right")

    ctk.CTkFrame(panel, height=1, fg_color=LINE).pack(fill="x")

    body = ctk.CTkFrame(panel, fg_color="transparent")
    body.pack(fill="both", expand=True, padx=18, pady=(12, 12))
    body.columnconfigure(0, weight=1)
    body.rowconfigure(0, weight=1)

    icons_frame = ctk.CTkFrame(body, fg_color="transparent")
    app.icon_list = VirtualIconList(
        icons_frame, app.icon_vars, on_selection_change=lambda _: app._update_run_summary()
    )
    chars_frame = build_chars_panel(body, app)
    log_frame = build_log_panel(body, app)

    app._tab_panels = {"icons": icons_frame, "chars": chars_frame, "log": log_frame}
    for frame in app._tab_panels.values():
        frame.grid(row=0, column=0, sticky="nsew")
    app._activate_tab("icons")
    return panel


def style_segmented_text(switch, active_color, inactive_color):
    """按选中状态同步 CTkSegmentedButton 按钮文字色"""
    buttons = getattr(switch, "_buttons_dict", None)
    if not isinstance(buttons, dict):
        return
    active_val = switch.get()
    for val, btn in buttons.items():
        btn.configure(text_color=active_color if val == active_val else inactive_color)


def apply_tab_selection(tab_widgets, tab_panels, active_name):
    """更新右侧工作区 Tab 高亮样式并置顶对应面板"""
    for key, (btn, badge, indicator) in tab_widgets.items():
        active = key == active_name
        btn.configure(text_color=INK if active else INK_3)
        indicator.configure(fg_color=ACCENT if active else "transparent")
        if key == "icons" and badge is not None:
            badge.configure(
                fg_color=ACCENT_SOFT if active else SURFACE_3,
                text_color=ACCENT_STRONG if active else INK_2,
            )
    tab_panels[active_name].tkraise()


def sync_log_tag_colors(log_text):
    """按当前浅/深主题刷新终端日志区文本标签颜色"""
    tb = getattr(log_text, "_textbox", None)
    if tb is None:
        return
    tb.tag_config("time", foreground=pick(LOG_MUTED))
    tb.tag_config("success", foreground=pick(LOG_SUCCESS))
    tb.tag_config("accent", foreground=pick(LOG_ACCENT))
    tb.tag_config("error", foreground=pick(LOG_DANGER))


def append_log_batch(log_text, batch):
    """批量向只读日志文本框追加日志并滚动到底部"""
    tb = getattr(log_text, "_textbox", None)
    if tb is None:
        return
    log_text.configure(state="normal")
    try:
        for ts, msg, tag in batch:
            tb.insert(tk.END, f"{ts}  ", "time")
            tb.insert(tk.END, msg + "\n", tag) if tag else tb.insert(tk.END, msg + "\n")
        log_text.see(tk.END)
    finally:
        log_text.configure(state="disabled")


def clear_log_textbox(log_text):
    """清空只读日志文本框内容"""
    log_text.configure(state="normal")
    try:
        log_text.delete("1.0", tk.END)
    finally:
        log_text.configure(state="disabled")
