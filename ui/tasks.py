"""
VLW 字库生成器 - 后台任务与参数校验（字体扫描、字库生成线程、队列消费、进度解析、摘要格式化）
"""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

try:
    from ..core.font_utils import scan_system_fonts
    from ..core.generator import (
        FONT_SIZE_MAX,
        FONT_SIZE_MIN,
        find_font,
        generate_font,
        validate_font_size,
        validate_offset,
        validate_output_name,
    )
except ImportError:
    from core.font_utils import scan_system_fonts
    from core.generator import (
        FONT_SIZE_MAX,
        FONT_SIZE_MIN,
        find_font,
        generate_font,
        validate_font_size,
        validate_offset,
        validate_output_name,
    )

DEFAULT_FONT_KEYWORDS = (
    "霞鹜文楷", "LXGW", "微软雅黑", "msyh", "PingFang", "苹方",
    "Hiragino", "Arial Unicode", "SimHei", "黑体", "宋体", "楷体",
)


@dataclass
class GenerateRequest:
    """校验通过后的字库生成请求参数"""
    output_dir: str
    output_name: str
    font_size: int
    effective_fs: int
    icon_size: int | None
    font_path: str | None
    icon_font_path: str | None
    custom_chars: str | None
    include_ascii: bool
    selected_icons: list
    icons_only: bool
    no_icons: bool
    x_adv_offset: int
    dy_offset: int

    @property
    def has_text(self) -> bool:
        return not self.icons_only

    @property
    def need_icons(self) -> bool:
        return bool(self.selected_icons) and (self.icons_only or not self.no_icons)

    def to_generate_kwargs(self) -> dict:
        return {
            "output_dir": self.output_dir,
            "output_name": self.output_name,
            "font_size": self.font_size,
            "font_path": self.font_path,
            "icon_font_path": self.icon_font_path,
            "custom_chars": self.custom_chars,
            "include_ascii": self.include_ascii,
            "selected_icons": self.selected_icons,
            "icons_only": self.icons_only,
            "no_icons": self.no_icons,
            "x_adv_offset": self.x_adv_offset,
            "dy_offset": self.dy_offset,
            "icon_size": self.icon_size,
        }


def compute_centered_geometry(
    sw: int, sh: int, scale: float, target_w: int, target_h: int
) -> tuple[int, int, int, int, int, int]:
    """按 HiDPI 缩放比例换算逻辑宽高、最小尺寸与物理居中坐标"""
    eff_scale = float(scale) if scale and scale > 0 else 1.0
    max_w_logical = max(800, int((sw - 40) / eff_scale))
    max_h_logical = max(600, int((sh - 80) / eff_scale))
    w = min(target_w, max_w_logical)
    h = min(target_h, max_h_logical)
    min_w = min(1040, w)
    min_h = min(700, h)
    pos_x = max(0, (sw - round(w * eff_scale)) // 2)
    pos_y = max(0, (sh - round(h * eff_scale)) // 2)
    return w, h, min_w, min_h, pos_x, pos_y


def safe_int(raw, default=0) -> int:
    """宽松解析整数，失败时回退默认值"""
    try:
        return int(str(raw).strip())
    except Exception:
        return default


def parse_strict_int(raw, label: str, default=0) -> int:
    """严格解析整数，非法输入抛出带字段名的 ValueError"""
    text = str(raw).strip()
    if not text:
        return default
    try:
        return int(text)
    except ValueError as e:
        raise ValueError(f"{label}必须是整数（当前: '{text}'）") from e


def clamp_font_size(raw, default=16) -> int:
    """解析字号并夹紧到合法区间"""
    return max(FONT_SIZE_MIN, min(FONT_SIZE_MAX, safe_int(raw, default)))


def count_unique_printable(text: str) -> int:
    """统计文本中去重后的可打印字符数"""
    cleaned = (c for c in text if c in (" ", "\u3000") or (ord(c) >= 32 and c != "\x7f"))
    return len(set(cleaned))


def format_run_summary(
    base: str,
    out_fs: int,
    mode_text: str,
    icons_only: bool,
    no_icons: bool,
    include_ascii: bool,
    icon_cnt: int,
    max_base_len: int = 24,
) -> str:
    """生成底部运行条摘要，并对过长文件名做展示截断"""
    display_base = base if len(base) <= max_base_len else base[: max_base_len - 1] + "…"
    prefix = f"{display_base}_{out_fs}.vlw + .h  ·  {mode_text}  ·  "
    if no_icons:
        return prefix + ("含 ASCII" if include_ascii else "不含 ASCII")
    if icons_only:
        return prefix + f"{icon_cnt} 个图标"
    ascii_tag = "ASCII + " if include_ascii else ""
    return prefix + f"{ascii_tag}{icon_cnt} 个图标"


def pick_default_text_font(font_map: dict) -> tuple[str, str] | None:
    """按常见中文字体优先级从已扫描系统字体中挑选默认文本字体"""
    for kw in DEFAULT_FONT_KEYWORDS:
        kw_lower = kw.lower()
        for display, path in font_map.items():
            if kw_lower in display.lower() or kw_lower in path.lower():
                return display, path
    return None


def validate_generate_params(
    raw_output_name: str,
    raw_font_size: str,
    raw_icon_size: str,
    raw_x_adv_offset: str,
    raw_dy_offset: str,
) -> tuple[str, int, int | None, int, int]:
    """严格校验文件名、字号、图标字号与偏移量，返回规整后的数值"""
    base_name = validate_output_name(raw_output_name)
    fs = validate_font_size(parse_strict_int(raw_font_size, "字号", 16), "字号")
    raw_icon_sz = parse_strict_int(raw_icon_size, "图标字号", 0)
    icon_size = None if raw_icon_sz == 0 else validate_font_size(raw_icon_sz, "图标字号")
    x_adv_offset = validate_offset(parse_strict_int(raw_x_adv_offset, "间距偏移", 0), "间距偏移")
    dy_offset = validate_offset(parse_strict_int(raw_dy_offset, "基线偏移", 0), "基线偏移")
    return base_name, fs, icon_size, x_adv_offset, dy_offset


def build_generate_request(app, ask_yes_no, show_error) -> GenerateRequest | None:
    """从界面收集并校验生成参数，不提前创建输出目录也不在主线程同步扫盘"""
    try:
        base_name, fs, icon_size, x_adv_offset, dy_offset = validate_generate_params(
            app.output_name_var.get(),
            app.font_size_var.get(),
            app.icon_size_var.get(),
            app.x_adv_offset_var.get(),
            app.dy_offset_var.get(),
        )
    except ValueError as e:
        show_error("参数错误", str(e))
        return None

    icons_only = app.icons_only_var.get()
    no_icons = app.no_icons_var.get()
    selected_icons = app._get_selected_icons()
    if icons_only and not selected_icons:
        show_error("错误", "当前为仅图标模式，请先在图标库中至少选择一个图标")
        return None

    font_path = app.font_path_var.get().strip()
    if not icons_only and font_path and not Path(font_path).is_file():
        if not ask_yes_no("警告", f"文本字体文件不存在:\n{font_path}\n是否尝试自动查找系统字体并继续?"):
            return None
        font_path = ""

    icon_font_path = app.icon_font_path_var.get().strip()
    need_icons = bool(selected_icons) and (icons_only or not no_icons)
    if need_icons and icon_font_path and not Path(icon_font_path).is_file():
        if not ask_yes_no("警告", f"图标字体文件不存在:\n{icon_font_path}\n是否尝试自动查找并继续?"):
            return None
        icon_font_path = ""

    output_dir = app.output_dir_var.get().strip() or str(Path.cwd())
    effective_fs = icon_size if (icons_only and icon_size) else fs
    custom_chars = (
        app.custom_chars_text.get("1.0", "end-1c")
        + app.custom_punct_text.get("1.0", "end-1c")
    )
    return GenerateRequest(
        output_dir=output_dir,
        output_name=f"{base_name}_{effective_fs}",
        font_size=fs,
        effective_fs=effective_fs,
        icon_size=icon_size,
        font_path=font_path or None,
        icon_font_path=icon_font_path or None,
        custom_chars=custom_chars or None,
        include_ascii=app.include_ascii_var.get(),
        selected_icons=selected_icons,
        icons_only=icons_only,
        no_icons=no_icons,
        x_adv_offset=x_adv_offset,
        dy_offset=dy_offset,
    )


def drain_ui_queue(ui_queue: queue.Queue, log_cleared_before: int, gen_token: int) -> dict:
    """一次性消费线程安全队列中的全部事件，按日志序号与任务 token 过滤旧消息"""
    log_batch = []
    latest_progress = None
    done_event = None
    cancelled = False
    error_event = None
    fonts_event = None

    while True:
        try:
            ev = ui_queue.get_nowait()
        except queue.Empty:
            break
        kind = ev[0]
        if kind == "log":
            _, seq, token, ts, msg, tag = ev
            if seq > log_cleared_before and (token is None or token == gen_token):
                log_batch.append((ts, msg, tag))
        elif kind == "progress" and ev[1] == gen_token:
            latest_progress = ev[2] if latest_progress is None else max(latest_progress, ev[2])
        elif kind == "done" and ev[1] == gen_token:
            done_event = ev[2]
        elif kind == "cancelled" and ev[1] == gen_token:
            cancelled = True
        elif kind == "error" and ev[1] == gen_token:
            error_event = ev[2]
        elif kind == "fonts_scanned":
            fonts_event = ev[1:]

    return {
        "logs": log_batch,
        "progress": latest_progress,
        "done": done_event,
        "cancelled": cancelled,
        "error": error_event,
        "fonts": fonts_event,
    }


def parse_progress_ratio(msg: str, has_text: bool, need_icons: bool) -> float | None:
    """按文本/图标两阶段分配权重解析进度条比例，返回 0.05~0.98 或 None"""
    if "图标进度:" in msg and "/" in msg:
        start, span = (0.75, 0.20) if has_text else (0.05, 0.90)
        part = msg.split("图标进度:")[-1]
    elif "进度:" in msg and "/" in msg:
        start, span = (0.05, 0.70) if need_icons else (0.05, 0.90)
        part = msg.split("进度:")[-1]
    else:
        return None
    try:
        done_str, total_str = part.strip().split("/")
        done, total = int(done_str), int(total_str)
        if total > 0:
            return min(0.98, start + (done / total) * span)
    except Exception:
        return None
    return None


def open_directory_in_os(path_str: str) -> None:
    """使用系统文件管理器打开指定目录"""
    if sys.platform == "win32":
        try:
            os.startfile(path_str)
        except OSError:
            subprocess.Popen(["explorer", path_str])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path_str])
    else:
        subprocess.Popen(["xdg-open", path_str])


def open_or_create_output_dir(path_str: str, ask_yes_no, show_error) -> None:
    """打开输出目录；若目录不存在则先询问确认后再创建"""
    target = Path(path_str)
    if not target.exists():
        if not ask_yes_no("目录不存在", f"输出目录不存在:\n{path_str}\n\n是否立即创建并打开？"):
            return
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            show_error("无法创建目录", f"创建输出目录失败:\n{path_str}\n\n{e}")
            return
    elif not target.is_dir():
        show_error("路径错误", f"指定路径不是目录:\n{path_str}")
        return
    try:
        open_directory_in_os(path_str)
    except OSError as e:
        show_error("无法打开目录", f"打开输出目录失败:\n{path_str}\n\n{e}")


def start_font_scan_thread(auto_select: bool, enqueue) -> None:
    """启动后台线程扫描系统字体与默认图标字体，异常时同样确保派发完成事件"""
    def _worker():
        sorted_names, font_map = [], {}
        icon_cand = None
        errors = []
        try:
            sorted_names, font_map = scan_system_fonts()
        except Exception as e:
            errors.append(f"系统字体扫描失败: {e}")
        try:
            if auto_select:
                ic_font = find_font(None, 16, for_icons=True)
                if ic_font is not None:
                    icon_cand = getattr(ic_font, "path", None)
        except Exception as e:
            errors.append(f"默认图标字体探测失败: {e}")
        finally:
            error_msg = "；".join(errors) if errors else None
            enqueue(("fonts_scanned", sorted_names, font_map, auto_select, icon_cand, error_msg))

    threading.Thread(target=_worker, daemon=True).start()


def start_generate_thread(
    token: int,
    req: GenerateRequest,
    cancel_event: threading.Event,
    log_fn,
    enqueue,
) -> None:
    """启动后台字库生成线程，支持取消信号并单调汇报进度"""
    def _worker():
        max_ratio = 0.05

        def _progress(msg: str):
            nonlocal max_ratio
            log_fn(msg, token=token)
            ratio = parse_progress_ratio(msg, req.has_text, req.need_icons)
            if ratio is not None and ratio > max_ratio:
                max_ratio = ratio
                enqueue(("progress", token, ratio))

        try:
            count = generate_font(
                **req.to_generate_kwargs(),
                progress_callback=_progress,
                cancel_event=cancel_event,
            )
            enqueue(("done", token, count))
        except Exception as e:
            if cancel_event is not None and cancel_event.is_set():
                enqueue(("cancelled", token))
            else:
                enqueue(("error", token, str(e)))

    threading.Thread(target=_worker, daemon=True).start()
