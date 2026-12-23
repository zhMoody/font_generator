"""
VLW 字库生成器 - 暗屏字库预览弹窗（对齐设计稿 .preview-dialog）
"""
from pathlib import Path
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from .theme import (
    INK,
    INK_2,
    INK_3,
    LINE,
    SURFACE,
    SURFACE_3,
    mono_font,
    ui_font,
)

try:
    from ..core.generator import FONT_SIZE_MAX, FONT_SIZE_MIN, find_font
except ImportError:
    from core.generator import FONT_SIZE_MAX, FONT_SIZE_MIN, find_font

_SCREEN_BG = (17, 21, 16)       # #111510
_SCREEN_FG = (244, 240, 229)    # #F4F0E5
_SCREEN_HEX = "#111510"


def _parse_clamped_size(var, default=16):
    """解析字号并夹紧到合法范围"""
    try:
        val = int(str(var.get()).strip())
    except (tk.TclError, AttributeError, ValueError, TypeError):
        return default
    return max(FONT_SIZE_MIN, min(FONT_SIZE_MAX, val))


def _resolve_icon_preview_size(app, fallback_fs):
    """仅图标模式下优先使用独立图标字号（0 或空时回退主字号）"""
    try:
        raw = str(app.icon_size_var.get()).strip()
        if raw:
            val = int(raw)
            if val > 0:
                return max(FONT_SIZE_MIN, min(FONT_SIZE_MAX, val))
    except (tk.TclError, AttributeError, ValueError, TypeError):
        pass
    return fallback_fs


def _render_preview_image(font, lines, size_px):
    """根据字体真实 bbox 测量并渲染未截断的预览图（含负左偏移保护）"""
    asc, dsc = font.getmetrics()
    pad_x, pad_y = 28, 28
    line_gap = max(12, size_px // 3)

    min_x0 = 0
    max_x1 = 0
    max_above = asc
    max_below = max(0, dsc)
    for line in lines:
        try:
            bbox = font.getbbox(line, anchor="ls")
            if bbox is not None:
                x0, y0, x1, y1 = bbox
                min_x0 = min(min_x0, x0)
                max_x1 = max(max_x1, x1)
                max_above = max(max_above, -y0)
                max_below = max(max_below, y1)
            else:
                max_x1 = max(max_x1, int(font.getlength(line)))
        except (OSError, ValueError):
            max_x1 = max(max_x1, int(font.getlength(line)))

    content_w = max(0, max_x1 - min_x0)
    line_height = max(size_px + 12, int(max_above + max_below) + line_gap)
    img_w = max(440, int(content_w) + pad_x * 2)
    img_h = max(180, pad_y * 2 + int(max_above + max_below) + max(0, len(lines) - 1) * line_height)

    img = Image.new("RGB", (img_w, img_h), _SCREEN_BG)
    draw = ImageDraw.Draw(img)
    draw_x = pad_x - min_x0
    y = pad_y + max_above
    for line in lines:
        draw.text((draw_x, y), line, font=font, fill=_SCREEN_FG, anchor="ls")
        y += line_height
    return img


def _render_icon_preview_image(font, selected_icons, size_px):
    """逐个按独立 bbox 与固定间距渲染图标预览，不依赖图标字体含空格字符"""
    asc, dsc = font.getmetrics()
    pad_x, pad_y = 28, 28
    icon_gap = max(12, size_px // 2)

    items = []
    max_above = asc
    max_below = max(0, dsc)
    for _, code in selected_icons[:10]:
        if isinstance(code, bool) or not isinstance(code, int):
            continue
        if not (0 <= code <= 0x10FFFF) or (0xD800 <= code <= 0xDFFF):
            continue
        ch = chr(code)
        try:
            bbox = font.getbbox(ch, anchor="ls")
        except (OSError, ValueError):
            bbox = None
        if bbox is not None:
            x0, y0, x1, y1 = bbox
            w = max(1, x1 - x0)
            above = -y0
            below = y1
        else:
            x0 = 0
            w = max(1, int(round(font.getlength(ch))) or size_px)
            above = asc
            below = max(0, dsc)
        max_above = max(max_above, above)
        max_below = max(max_below, below)
        items.append((ch, x0, w))

    total_w = sum(item[2] for item in items) + icon_gap * max(0, len(items) - 1)
    content_h = int(max_above + max_below)
    img_w = max(440, int(total_w) + pad_x * 2)
    img_h = max(180, pad_y * 2 + content_h)

    img = Image.new("RGB", (img_w, img_h), _SCREEN_BG)
    draw = ImageDraw.Draw(img)
    cur_x = max(pad_x, (img_w - int(total_w)) // 2)
    baseline_y = max(pad_y + max_above, (img_h - content_h) // 2 + max_above)
    for ch, x0, w in items:
        draw.text((cur_x - x0, baseline_y), ch, font=font, fill=_SCREEN_FG, anchor="ls")
        cur_x += w + icon_gap
    return img


def preview_font(app):
    """按当前字体与字号渲染深墨暗屏预览"""
    try:
        fs = _parse_clamped_size(app.font_size_var, default=16)
        fp = app.font_path_var.get().strip()

        if app.icons_only_var.get():
            render_fs = _resolve_icon_preview_size(app, fs)
            ip = app.icon_font_path_var.get().strip()
            font = find_font(ip, render_fs, for_icons=True)
            if font is None:
                messagebox.showerror("错误", "未找到有效图标字体，请先选择图标字体文件")
                return
            selected = app._get_selected_icons()
            if not selected:
                messagebox.showinfo("提示", "当前为仅图标模式，请先在图标库至少选择一个图标")
                return
            img = _render_icon_preview_image(font, selected, render_fs)
            meta = f"MDL2 Icons / {render_fs}px"
            foot_hint = "预览使用当前的图标字体与图标字号"
        else:
            render_fs = fs
            font = find_font(fp, render_fs)
            if font is None:
                messagebox.showerror("错误", "未找到有效文本字体，请先选择字体文件")
                return
            preview_text = (
                "你好世界，Hello World\n"
                "VLW Smooth Font · 0123456789\n"
                "TFT_eSPI · UTF-8 · GENERATED WITH CARE"
            )
            label = app.system_font_var.get().strip() or (Path(fp).name if fp else "Default")
            meta = f"{label} / {render_fs}px"
            foot_hint = "预览使用当前的文本字体与字号"
            img = _render_preview_image(font, preview_text.split("\n"), render_fs)

        show_preview_window(
            app.root,
            img,
            f"字库预览 - {render_fs}px",
            meta=meta,
            size_px=render_fs,
            foot_hint=foot_hint,
        )
    except Exception as e:
        messagebox.showerror("预览错误", str(e))


def show_preview_window(root, img, title, meta="", size_px=16, foot_hint="预览使用当前的文本字体与字号"):
    """显示暖纸外壳 + 深墨暗屏舞台的字库预览弹窗（单实例）"""
    # 复用单实例：若已有预览窗先关闭，避免无限堆叠
    prev_win = getattr(root, "_preview_win", None)
    if prev_win is not None:
        try:
            if prev_win.winfo_exists():
                prev_win.destroy()
        except tk.TclError:
            pass

    win = ctk.CTkToplevel(root)
    root._preview_win = win
    win.title(title)
    win.transient(root)
    win.configure(fg_color=SURFACE)
    win.bind("<Escape>", lambda _e: win.destroy())

    def _on_destroy(event):
        if event.widget is win and getattr(root, "_preview_win", None) is win:
            root._preview_win = None

    win.bind("<Destroy>", _on_destroy)

    max_w, max_h = 720, 440
    scale_pct = None
    if img.width > max_w or img.height > max_h:
        ratio = min(max_w / img.width, max_h / img.height)
        scale_pct = round(ratio * 100)
        img = img.resize(
            (max(1, int(img.width * ratio)), max(1, int(img.height * ratio))),
            Image.Resampling.LANCZOS,
        )

    ww, wh = max(480, img.width + 64), img.height + 150
    win.update_idletasks()
    try:
        scaling = float(ctk.ScalingTracker.get_window_scaling(root))
    except (AttributeError, KeyError, TypeError, ValueError):
        scaling = 1.0
    if scaling <= 0:
        scaling = 1.0
    phys_w = round(ww * scaling)
    phys_h = round(wh * scaling)

    pw, ph = root.winfo_width(), root.winfo_height()
    px, py = root.winfo_x(), root.winfo_y()
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    pos_x = px + (pw - phys_w) // 2
    pos_y = py + (ph - phys_h) // 2
    # 主窗口位于主屏范围内才夹紧，多屏副屏时直接相对主窗口居中
    if 0 <= px < sw:
        pos_x = max(0, min(pos_x, max(0, sw - phys_w)))
    if 0 <= py < sh:
        pos_y = max(0, min(pos_y, max(0, sh - phys_h)))
    win.geometry(f"{ww}x{wh}+{pos_x}+{pos_y}")
    win.resizable(False, False)

    # 顶栏
    head = ctk.CTkFrame(win, fg_color="transparent")
    head.pack(fill="x", padx=18, pady=(14, 10))
    left = ctk.CTkFrame(head, fg_color="transparent")
    left.pack(side="left")
    ctk.CTkLabel(left, text="字库预览", font=ui_font(14, "bold"), text_color=INK).pack(anchor="w")
    if meta:
        ctk.CTkLabel(left, text=meta, font=mono_font(10), text_color=INK_3).pack(anchor="w")

    ctk.CTkButton(
        head, text="×", width=30, height=30, corner_radius=8,
        border_width=1, border_color=LINE, fg_color="transparent",
        hover_color=SURFACE_3, text_color=INK_2, font=ui_font(15), command=win.destroy,
    ).pack(side="right")

    ctk.CTkFrame(win, height=1, fg_color=LINE).pack(fill="x")

    # 暗屏舞台
    stage = ctk.CTkFrame(win, corner_radius=12, fg_color=_SCREEN_HEX)
    stage.pack(fill="both", expand=True, padx=18, pady=14)
    photo = ImageTk.PhotoImage(img)
    lbl = tk.Label(stage, image=photo, bg=_SCREEN_HEX, bd=0)
    lbl.__dict__["image"] = photo
    lbl.pack(expand=True, padx=8, pady=8)

    # 底部说明
    foot = ctk.CTkFrame(win, fg_color="transparent")
    foot.pack(fill="x", padx=18, pady=(0, 14))
    ctk.CTkLabel(foot, text=foot_hint, font=ui_font(11), text_color=INK_3).pack(side="left")
    badge_text = f"{size_px} PX · SMOOTH · {scale_pct}%" if scale_pct is not None else f"{size_px} PX · SMOOTH"
    ctk.CTkLabel(foot, text=badge_text, font=mono_font(10), text_color=INK_3).pack(side="right")

    win.after(20, win.lift)
