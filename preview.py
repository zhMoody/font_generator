"""
VLW 字库生成器 - 字体预览
"""
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageDraw, ImageFont, ImageTk

from .core import find_font


def preview_font(app):
    """预览字体渲染效果"""
    try:
        fs = app.font_size_var.get()
        fp = app.font_path_var.get().strip()

        if app.icons_only_var.get():
            # 预览图标
            ip = app.icon_font_path_var.get().strip()
            font = find_font(ip, fs, for_icons=True)
            if font is None:
                messagebox.showerror("错误", "未找到图标字体")
                return
            selected = app._get_selected_icons()
            n = min(len(selected), 8)
            preview_text = "".join(chr(code) for _, code in selected[:n])
        else:
            font = find_font(fp, fs)
            if font is None:
                messagebox.showerror("错误", "未找到文本字体")
                return
            preview_text = ("Hello World · UTF8 Generator\n"
                            "—— by Moody ——\n"
                            "你好世界 ABC 123 预览")

        # 渲染预览
        asc, dsc = font.getmetrics()  # type: ignore[attr-defined]
        line_height = fs + 8
        pad = 10
        lines = preview_text.split("\n") if "\n" in preview_text else [preview_text]
        img_w = min(600, max(300, fs * len(max(lines, key=len)) + pad * 2))
        img_h = len(lines) * line_height + pad * 2

        img = Image.new("L", (img_w, img_h), 255)
        draw = ImageDraw.Draw(img)
        y = pad + asc
        for line in lines:
            draw.text((pad, y), line, font=font, fill=0, anchor='ls')
            y += line_height

        # 显示预览窗口
        app._show_preview_window(img, f"字体预览 - {fs}px")

    except Exception as e:
        messagebox.showerror("预览错误", str(e))

def show_preview_window(root, img, title):
    """显示预览图片在新窗口，居中于主窗口"""
    preview_win = tk.Toplevel(root)
    preview_win.title(title)
    preview_win.transient(root)

    # 调整预览图大小以适应屏幕
    max_w, max_h = 800, 500
    if img.width > max_w or img.height > max_h:
        ratio = min(max_w / img.width, max_h / img.height)
        new_w = int(img.width * ratio)
        new_h = int(img.height * ratio)
        img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    ww, wh = img.width + 40, img.height + 80
    preview_win.geometry(f"{ww}x{wh}")

    # 居中于主窗口
    preview_win.update_idletasks()
    pw, ph = root.winfo_width(), root.winfo_height()
    px, py = root.winfo_x(), root.winfo_y()
    wx = px + (pw - ww) // 2
    wy = py + (ph - wh) // 2
    preview_win.geometry(f"{ww}x{wh}+{wx}+{wy}")

    photo = ImageTk.PhotoImage(img)
    label = ttk.Label(preview_win, image=photo)
    # 保持引用防 GC：挂在 label 的实例 __dict__ 上
    label.__dict__["image"] = photo
    label.pack(padx=10, pady=10)

    ttk.Button(preview_win, text="关闭", command=preview_win.destroy).pack(pady=5)