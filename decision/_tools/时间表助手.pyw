#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
时间表助手 —— 不依赖 Obsidian 的桌面小工具

双击本文件（.pyw）即可打开，不需要命令行、不需要开 Obsidian。

它做的事：
  · 左边列出全部 31 周，带完成率
  · 右边显示选中周的勾选清单，点一下就打勾（直接写回 decision/*.md）
  · 底部显示本周进度条 + 累计进度
  · 可以新建某周任务单、回填时间表快照

数据仍然是同一份 Markdown —— 和 Obsidian 共用，不产生第二份真相。
"""

from __future__ import annotations

import json
import math
import os
import re
import sys
import traceback
from datetime import date
from pathlib import Path

sys.dont_write_bytecode = True          # 别在库目录里生成 __pycache__

import tkinter as tk
from tkinter import messagebox, ttk

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import timeline as TL  # noqa: E402

FONT = ("Microsoft YaHei UI", 10)
FONT_B = ("Microsoft YaHei UI", 10, "bold")
FONT_T = ("Microsoft YaHei UI", 18)          # 大标题：大 + 细字重，不用 bold
FONT_H = ("Microsoft YaHei UI", 15)          # 右侧周标题
FONT_NUM = ("Microsoft YaHei UI", 18, "bold")  # 统计数字
FONT_S = ("Microsoft YaHei UI", 9)
FONT_XS = ("Microsoft YaHei UI", 9)
FONT_META = ("Microsoft YaHei UI", 9)
FONT_LABEL = ("Microsoft YaHei UI", 11)

TASK_LINE_RE = re.compile(r"^(\s*)- \[( |x|X)\] (.+)$")
BOXED = re.compile(r"^(\s*)- \[( |x|X)\] (.*)$")

# ---- 配色：苹果极简白的中性色阶 + 一个深绿主色（只用于进度与主按钮）
BG = "#f5f5f7"          # 窗口底（canvas-alt）
BG2 = "#ffffff"         # 卡片底
LINE = "#d2d2d7"        # hairline
INK = "#1d1d1f"         # 主文字（近黑）
INK2 = "#6e6e73"        # 次要文字
INK3 = "#86868b"        # 更弱
ACCENT = "#2f6b4f"      # 主色（深绿）
ACCENT_D = "#23543d"    # 主色按下
ACCENT_BG = "#e8f5ee"   # 主色浅底（bento 浅绿）
WARN_BG = "#fdf0ef"     # 硬节点底（bento 浅橙）
WARN_FG = "#a04a2a"     # 硬节点字
CUR_BG = "#fff7e6"      # 当前周高亮（bento 浅黄）
TILE_BLUE = "#eef2ff"   # 阶段统计卡底（bento 浅蓝）
HOVER = "#fafafa"       # 白底上的 hover

EXAM_DATE = date(2027, 12, 18)      # 初试第一天
STOP_DATE = date(2027, 9, 6)        # 硬切换日：停项目转初试
WEEKDAY = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")

# ---- 设计令牌：像素值一律经 px() 按 DPI 缩放；字号仍用 pt，由 Tk 换算
TOK = {
    "gap4": 4, "gap8": 8, "gap12": 12, "gap16": 16, "gap24": 24, "gap32": 32,
    "radius_card": 10, "radius_btn": 6,
    "row_week": 26, "row_task": 30, "card_h": 78,
}

_SCALE = 1.0


def set_scale(scale: float) -> None:
    global _SCALE
    _SCALE = scale if scale > 0 else 1.0


def px(n: float) -> int:
    """逻辑像素 → 物理像素。半进位，不用 round()（它对 .5 取偶）。"""
    return max(1, int(n * _SCALE + 0.5))


def compute_scale(root) -> float:
    try:
        return root.winfo_fpixels("1i") / 96.0
    except Exception:
        return 1.0


def enable_dpi_awareness() -> None:
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def enable_composited(root) -> None:
    """让 Windows 对整窗做双缓冲合成，消除拉伸/最大化时的逐帧重绘闪烁。"""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        GWL_EXSTYLE = -20
        WS_EX_COMPOSITED = 0x02000000
        hwnd = root.winfo_id()
        for h in {hwnd, user32.GetParent(hwnd)}:
            if not h:
                continue
            style = user32.GetWindowLongW(h, GWL_EXSTYLE)
            user32.SetWindowLongW(h, GWL_EXSTYLE, style | WS_EX_COMPOSITED)
    except Exception:
        pass


def state_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "TimetableHelper" / "ui.json"


def load_geometry(path: Path) -> str | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        geom = data.get("geometry")
        return geom if isinstance(geom, str) and geom else None
    except Exception:
        return None


def save_geometry(path: Path, geom: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"geometry": geom}), encoding="utf-8")
    except Exception:
        pass


GEOM_RE = re.compile(r"^(\d+)x(\d+)([+-]\d+)([+-]\d+)$")


def clamp_geometry(geom: str, sw: int, sh: int,
                   min_w: int = 860, min_h: int = 560) -> str | None:
    """把记忆的窗口几何夹回屏幕内；几乎完全离屏时返回 None，交给默认居中。"""
    m = GEOM_RE.match(geom or "")
    if not m:
        return None
    w = max(min_w, min(int(m.group(1)), sw))
    h = max(min_h, min(int(m.group(2)), sh))
    x, y = int(m.group(3)), int(m.group(4))
    vis_w = min(sw, x + w) - max(0, x)
    vis_h = min(sh, y + h) - max(0, y)
    if vis_w < 80 or vis_h < 40:
        return None
    x = max(0, min(x, sw - w))
    y = max(0, min(y, sh - h))
    return f"{w}x{h}{x:+d}{y:+d}"


# ------------------------------------------------------------------ 数据层

class StaleWeekFile(Exception):
    """磁盘上的周单在本次载入之后被改过，别拿旧快照覆盖它。"""


class WeekFile:
    """一周的任务单：读进来，改勾选，写回去。"""

    def __init__(self, n: int):
        self.n = n
        self.path = TL.week_path(n)
        self.exists = self.path.exists()
        self._mtime: int | None = None
        self.lines: list[str] = []
        self.tasks: list[dict] = []      # 每个任务：{'line': 行号, 'id':..., 'text':..., 'done': bool}
        self.stage = ""
        self.date_range = ""
        self.hours = 0
        self.load()

    # -- 读
    def load(self) -> None:
        self.tasks = []
        self.lines = []
        if not self.exists:
            return
        text = TL.read_text(self.path)
        try:
            self._mtime = self.path.stat().st_mtime_ns
        except OSError:
            self._mtime = None
        self.lines = text.split("\n")
        fm = TL.frontmatter(text)
        self.stage = fm.get("stage", "")
        self.date_range = fm.get("range", "")
        try:
            self.hours = float(fm.get("hours_planned", "0") or 0)
        except ValueError:
            self.hours = 0.0
        for i, line in enumerate(self.lines):
            m = TASK_LINE_RE.match(line)
            if not m:
                continue
            body = m.group(3).strip()
            tid = ""
            mm = re.match(r"^(W\d{2}-[A-Z]?\d+)\s*(.*)$", body)
            if mm:
                tid, body = mm.group(1), mm.group(2).strip()
            hrs = 0.0
            hm = re.search(r"[·•]\s*(\d+(?:\.\d+)?)\s*h\s*$", body)
            if hm:
                hrs = float(hm.group(1))
            self.tasks.append({
                "line": i,
                "id": tid,
                "text": body or "(未命名)",
                "done": m.group(2).lower() == "x",
                "hours": hrs,
            })

    # -- 统计
    @property
    def total(self) -> int:
        return len(self.tasks)

    @property
    def done(self) -> int:
        return sum(1 for t in self.tasks if t["done"])

    @property
    def hours_left(self) -> float:
        return round(sum(t.get("hours") or 0 for t in self.tasks if not t["done"]), 1)

    @property
    def hours_done(self) -> float:
        return round(sum(t.get("hours") or 0 for t in self.tasks if t["done"]), 1)

    # -- 改
    def set_done(self, idx: int, flag: bool) -> None:
        t = self.tasks[idx]
        if t["done"] == flag:
            return
        i = t["line"]
        old = self.lines[i]
        m = BOXED.match(old)
        if not m:
            return
        self.lines[i] = f"{m.group(1)}- [{'x' if flag else ' '}] {m.group(3)}"
        t["done"] = flag
        self.save()

    def is_stale(self) -> bool:
        if not self.exists or self._mtime is None:
            return False
        try:
            return self.path.stat().st_mtime_ns != self._mtime
        except OSError:
            return False

    def save(self) -> None:
        if self.is_stale():
            raise StaleWeekFile(self.path.name)
        TL.backup(self.path)
        TL.write_text(self.path, "\n".join(self.lines))
        try:
            self._mtime = self.path.stat().st_mtime_ns
        except OSError:
            self._mtime = None

    # -- 建
    @staticmethod
    def create(n: int) -> tuple[bool, str]:
        tl = TL.find_timeline()
        weeks = TL.parse_weeks(TL.read_text(tl))
        if n not in weeks:
            return False, f"时间表的逐周表里没有 W{n}"
        p = TL.week_path(n)
        if p.exists():
            return False, "这一周的任务单已经存在了"
        TL.write_text(p, TL.render_week(n, weeks[n], []))
        return True, p.name


# ------------------------------------------------------------------ 自绘组件

def _corner_points(width: float, height: float, r: float) -> list:
    """四个圆角外侧的小三角块（用容器底色盖掉），拼出圆角效果。

    比整块圆角多边形更适合会变尺寸的容器：Canvas 底色就是卡片色，
    放大瞬间新区域先以卡片色出现，不会闪一下容器底色。
    """
    if r <= 0:
        return [[], [], [], []]
    steps = 8

    def arc(cx, cy, to_xy):
        pts = []
        for i in range(steps + 1):
            a = (3.141592653589793 / 2) * i / steps
            pts.extend(to_xy(cx, cy, a))
        return pts

    tl = [0, 0] + arc(r, r, lambda cx, cy, a: [cx - r * math.sin(a),
                                              cy - r * math.cos(a)])
    tr = [width, 0] + arc(width - r, r,
                          lambda cx, cy, a: [cx + r * math.sin(a),
                                             cy - r * math.cos(a)])
    bl = [0, height] + arc(r, height - r,
                           lambda cx, cy, a: [cx - r * math.cos(a),
                                              cy + r * math.sin(a)])
    br = [width, height] + arc(width - r, height - r,
                               lambda cx, cy, a: [cx + r * math.cos(a),
                                                  cy + r * math.sin(a)])
    return [tl, tr, bl, br]


class RoundedBox(tk.Frame):
    """Canvas 画的圆角容器，内容放 .body。

    Tk 没有透明通道：body 比外框内缩 r 像素、底色与外框一致，圆角露在
    外面那一圈同色区域里，合起来就是一张圆角卡片。
    """

    def __init__(self, parent, radius=TOK["radius_card"], fill=BG2,
                 border=None, **kw):
        outer = parent.cget("bg")
        super().__init__(parent, bg=outer, **kw)
        self.pack_propagate(False)
        self.radius = px(radius)
        self.fill = fill
        self._outer = outer
        self.canvas = tk.Canvas(self, bg=fill, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=fill)
        self._win = self.canvas.create_window(
            self.radius, self.radius, window=self.body, anchor="nw")
        self._corners = None
        self._body_pos = (0, 0, 0, 0)
        self.canvas.bind("<Configure>", self._on_resize)

    def body_rect(self, width: int, height: int) -> tuple[int, int, int, int]:
        """body 在盒子里的位置与尺寸。

        只左右内缩 r：圆角只在四个角，body 的上下边落在直边上，不会露出方块角，
        又能把整个高度留给内容（早期上下都缩 r，把卡片说明文字裁没了）。
        """
        r = max(0, min(self.radius, width // 2, height // 2))
        return r, 0, max(1, width - 2 * r), max(1, height)

    def _on_resize(self, e) -> None:
        # 立刻跟上尺寸：body 盖住新露出的区域，否则会先闪一下底色的空档。
        # 圆角图形项复用、只改坐标，所以每帧更新也不贵。
        self.apply_geometry(e.width, e.height)

    def apply_geometry(self, width: int, height: int) -> None:
        """按给定尺寸更新圆角角块与 body；图形项只改坐标，不删了重建。"""
        r = max(0, min(self.radius, width // 2, height // 2))
        if self._corners is None:
            self._corners = [
                self.canvas.create_polygon(0, 0, 0, 0, 0, 0,
                                           fill=self._outer, outline=self._outer)
                for _ in range(4)
            ]
        for poly, pts in zip(self._corners, _corner_points(width, height, r)):
            if pts:
                self.canvas.coords(poly, *pts)
        x, y, w, h = self.body_rect(width, height)
        if (x, y, w, h) != self._body_pos:
            self._body_pos = (x, y, w, h)
            self.canvas.coords(self._win, x, y)
            self.canvas.itemconfigure(self._win, width=w, height=h)


class CheckDot(tk.Canvas):
    """圆形勾选：未完成是空圆，完成是深绿实心加白勾。set() 不触发回调。"""

    def __init__(self, parent, size: int = 14, bg: str = BG2, command=None):
        super().__init__(parent, width=size, height=size, bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self.size = size
        self.command = command
        self._on = False
        self._draw()
        self.bind("<Button-1>", self._clicked)

    def _draw(self) -> None:
        self.delete("all")
        s = self.size
        pad = max(1, s / 12)
        if self._on:
            self.create_oval(pad, pad, s - pad, s - pad, fill=ACCENT,
                             outline=ACCENT)
            self.create_line(s * 0.28, s * 0.52, s * 0.44, s * 0.68,
                             s * 0.72, s * 0.34, fill="white",
                             width=max(2, int(s * 0.12)), capstyle="round",
                             joinstyle="round")
        else:
            self.create_oval(pad, pad, s - pad, s - pad, fill=self.cget("bg"),
                             outline="#c7c7cc")

    def get(self) -> bool:
        return self._on

    def set(self, done: bool) -> None:
        done = bool(done)
        if done == self._on:
            return
        self._on = done
        self._draw()

    def toggle(self) -> None:
        self.set(not self._on)
        if self.command:
            self.command()

    def _clicked(self, _e=None) -> None:
        self.toggle()

    def set_bg(self, bg: str) -> None:
        """换底色（hover 用），空圆要跟着重画。"""
        if bg != self.cget("bg"):
            self.configure(bg=bg)
            self._draw()


class ThinBar(tk.Canvas):
    """5px 圆角进度条。"""

    def __init__(self, parent, height: int = 5, bg: str = BG2,
                 color: str = ACCENT, track: str = "#ececf0", **kw):
        super().__init__(parent, height=height, bg=bg,
                         highlightthickness=0, bd=0, **kw)
        self.height = height
        self.color = color
        self.track = track
        self._value = 0.0
        self._max = 100.0
        self.bind("<Configure>", lambda e: self._draw())

    @property
    def value(self) -> float:
        return self._value

    def set(self, value: float, maximum: float = 100.0) -> None:
        self._max = float(maximum) if maximum else 100.0
        self._value = max(0.0, min(float(value), self._max))
        self._draw()

    def _bar(self, x0: float, x1: float, color: str) -> None:
        h = self.height
        if x1 - x0 < 1:
            return
        if x1 - x0 < h:
            self.create_rectangle(x0, 0, x1, h, fill=color, outline="")
            return
        self.create_oval(x0, 0, x0 + h, h, fill=color, outline="")
        self.create_oval(x1 - h, 0, x1, h, fill=color, outline="")
        self.create_rectangle(x0 + h / 2, 0, x1 - h / 2, h,
                              fill=color, outline="")

    def _draw(self) -> None:
        self.delete("all")
        w = self.winfo_width() or 1
        self._bar(0, w, self.track)
        filled = w * (self._value / self._max if self._max else 0.0)
        if filled > 0:
            self._bar(0, min(w, filled), self.color)


class WeekRow(tk.Frame):
    """左栏的一行周。选中 / hover / 今日 / 未建 是互相独立的三个维度。"""

    def __init__(self, parent, n: int, date_text: str, progress_text: str,
                 state: str, on_click):
        super().__init__(parent, bg=BG, height=px(TOK["row_week"]), cursor="hand2")
        self.pack_propagate(False)
        self.n = n
        self.progress_text = progress_text
        self._state = state
        self._selected = False
        self._hover = False

        self.bar = tk.Frame(self, width=px(3), bg=BG)
        self.bar.pack(side="left", fill="y")
        self.dot = tk.Label(self, text="●" if state == "current" else "",
                            font=FONT_XS, bg=BG, fg=ACCENT, width=1)
        self.dot.pack(side="left", padx=(px(6), 0))
        self.w = tk.Label(self, text=f"W{n:02d}", font=FONT_S, bg=BG,
                          fg=INK, width=4, anchor="w")
        self.w.pack(side="left")
        self.d = tk.Label(self, text=date_text, font=FONT_XS, bg=BG,
                          fg=INK3, anchor="w")
        self.d.pack(side="left", fill="x", expand=True)
        self.p = tk.Label(self, text=progress_text, font=FONT_XS, bg=BG,
                          fg=INK2, width=6, anchor="e")
        self.p.pack(side="right", padx=(0, px(8)))

        for w in (self, self.bar, self.dot, self.w, self.d, self.p):
            w.bind("<Button-1>", lambda e, n=n: on_click(n), add="+")
            w.bind("<Enter>", self._enter, add="+")
            w.bind("<Leave>", self._leave, add="+")
        self._apply()

    def _enter(self, _e=None) -> None:
        self._hover = True
        self._apply()

    def _leave(self, _e=None) -> None:
        self._hover = False
        self._apply()

    def _apply(self) -> None:
        bg = CUR_BG if self._selected else (HOVER if self._hover else BG)
        self.configure(bg=bg)
        for w in (self.dot, self.w, self.d, self.p):
            w.configure(bg=bg)
        self.bar.configure(bg=ACCENT if self._selected else bg)
        if self._state == "none":
            self.w.configure(fg=INK3)
            self.p.configure(fg=INK3)
        else:
            self.w.configure(fg=INK)
            self.p.configure(fg=ACCENT if self._selected else INK2)

    def set_state(self, state: str) -> None:
        self._state = state
        self.dot.configure(text="●" if state == "current" else "")
        self._apply()

    def set_progress(self, text: str) -> None:
        self.progress_text = text
        self.p.configure(text=text)

    def is_selected(self) -> bool:
        return self._selected

    def set_selected(self, flag: bool) -> None:
        flag = bool(flag)
        if flag == self._selected:
            return
        self._selected = flag
        self._apply()


class WeekList(tk.Frame):
    """31 周的自绘列表：轮子、上下键、点击选中。"""

    def __init__(self, parent, on_select):
        super().__init__(parent, bg=BG)
        self.on_select = on_select
        self.rows: dict[int, WeekRow] = {}
        self._selected: int | None = None
        self._sb_visible = False

        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=BG)
        self._win = self.canvas.create_window((0, 0), window=self.inner,
                                              anchor="nw")
        self.inner.bind("<Configure>", lambda e: self._sync())
        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<Up>", lambda e: self._move(-1))
        self.canvas.bind("<Down>", lambda e: self._move(1))
        self.canvas.focus_set()
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind_all(seq, self._on_wheel, add="+")

    @property
    def selected(self):
        return self._selected

    def _on_resize(self, e) -> None:
        self.canvas.itemconfigure(self._win, width=e.width)
        self._sync()

    def _sync(self) -> None:
        if not self.canvas.winfo_exists():
            return
        h = self.inner.winfo_reqheight()
        have = self.canvas.winfo_height()
        taller = h > have
        if taller != self._sb_visible:
            self._sb_visible = taller
            if taller:
                self.sb.pack(side="right", fill="y")
            else:
                self.sb.pack_forget()
                self.canvas.yview_moveto(0)
        self.canvas.configure(scrollregion=(0, 0, self.canvas.winfo_width(),
                                            max(h, have)))

    def _on_wheel(self, e) -> None:
        if not self.canvas.winfo_exists():
            return
        x, y = self.winfo_pointerxy()
        cx, cy = self.canvas.winfo_rootx(), self.canvas.winfo_rooty()
        if not (cx <= x < cx + self.canvas.winfo_width()
                and cy <= y < cy + self.canvas.winfo_height()):
            return
        if getattr(e, "num", None) in (4, 5):
            step = -3 if e.num == 4 else 3
        else:
            step = -3 if e.delta > 0 else 3
        self.canvas.yview_scroll(step, "units")

    def set_weeks(self, weeks: dict, stats: dict, current) -> None:
        for row in self.rows.values():
            row.destroy()
        self.rows.clear()
        self._selected = None
        for n in range(1, TL.TOTAL_WEEKS + 1):
            info = weeks.get(n, {})
            st = stats.get(n)
            if st:
                progress = f"{st['done']}/{st['total']}"
                state = "current" if n == current else "normal"
            else:
                progress = "—"
                state = "none"
            row = WeekRow(self.inner, n, info.get("date", ""), progress,
                          state, self._click)
            row.pack(fill="x")
            self.rows[n] = row
        if current in self.rows:
            self.select(current, notify=False)
        self.after_idle(self._sync)

    def select(self, n: int, notify: bool = True) -> None:
        if n not in self.rows or self._selected == n:
            return
        if self._selected in self.rows:
            self.rows[self._selected].set_selected(False)
        self._selected = n
        self.rows[n].set_selected(True)
        self.see(n)
        if notify:
            # 点了列表就把键盘焦点交给它，否则 ↑/↓ 永远收不到
            self.canvas.focus_set()
            self.on_select(n)

    def update_row(self, n: int, done: int, total: int) -> None:
        row = self.rows.get(n)
        if row:
            row.set_progress(f"{done}/{total}" if total else "0/0")

    def see(self, n: int) -> None:
        row = self.rows.get(n)
        if not row or not self.canvas.winfo_exists():
            return
        self.canvas.update_idletasks()
        total_h = self.inner.winfo_height() or 1
        top = self.canvas.canvasy(0)
        view = self.canvas.winfo_height()
        y = row.winfo_y()
        rh = row.winfo_height()
        if y < top:
            self.canvas.yview_moveto(y / total_h)
        elif y + rh > top + view:
            self.canvas.yview_moveto(max(0, (y + rh - view) / total_h))

    def _click(self, n: int) -> None:
        self.select(n)

    def _move(self, delta: int) -> None:
        base = self._selected or 1
        self.select(min(max(base + delta, 1), TL.TOTAL_WEEKS))


FONT_DONE = ("Microsoft YaHei UI", 10, "overstrike")


class TaskRow(tk.Frame):
    """任务行：圆形勾选 + 自动换行文字，整行可点。"""

    def __init__(self, parent, text: str, done: bool, wraplength: int, on_toggle):
        super().__init__(parent, bg=BG2, cursor="hand2")
        self.text = text
        self._done = bool(done)
        self._hover = False
        self.on_toggle = on_toggle

        self.dot = CheckDot(self, size=px(14), bg=BG2, command=self._toggle)
        self.dot.pack(side="left", padx=(px(2), px(8)), pady=(px(7), 0))
        self.lbl = tk.Label(self, text=text, font=FONT, bg=BG2, fg=INK,
                            anchor="w", justify="left", wraplength=wraplength)
        self.lbl.pack(side="left", fill="x", expand=True,
                      pady=(px(5), px(5)))

        for w in (self, self.lbl):
            w.bind("<Button-1>", lambda e: self._toggle(), add="+")
        for w in (self, self.lbl, self.dot):
            w.bind("<Enter>", self._enter, add="+")
            w.bind("<Leave>", self._leave, add="+")
        self.set_done(done)

    def _toggle(self) -> None:
        self.on_toggle(not self._done)

    def _enter(self, _e=None) -> None:
        self._hover = True
        self._apply()

    def _leave(self, _e=None) -> None:
        self._hover = False
        self._apply()

    def _apply(self) -> None:
        bg = HOVER if self._hover else BG2
        self.configure(bg=bg)
        self.lbl.configure(bg=bg)
        self.dot.set_bg(bg)

    def set_done(self, done: bool) -> None:
        self._done = bool(done)
        self.dot.set(self._done)
        self.lbl.configure(font=FONT_DONE if self._done else FONT,
                           fg=INK3 if self._done else INK)

    def is_done(self) -> bool:
        return self._done


# ------------------------------------------------------------------ 界面层

class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.week: WeekFile | None = None
        self._stats: dict | None = None
        self.current_n = TL.current_week()
        self._buildup_ui()
        self.refresh_weeks()
        self.select_week(self.current_n or 1)

    # ---------------- 构建界面
    def _buildup_ui(self) -> None:
        r = self.root
        r.title("时间表助手 · 2026-2028")
        r.geometry(f"{px(1100)}x{px(650)}")
        r.minsize(px(860), px(560))
        r.configure(bg=BG)

        style = ttk.Style()
        style.theme_use("clam")          # vista 主题改不动滚动条底色，clam 可以
        style.configure("TScrollbar", troughcolor=BG2, background=LINE,
                        borderwidth=0, arrowsize=12, relief="flat")
        style.map("TScrollbar", background=[("active", "#c7c7cc")])

        # ---- 顶栏（第一行只放标题和按钮，副标题单独一行——不然窄屏下按钮会被挤没）
        top = tk.Frame(r, bg=BG)
        top.pack(fill="x", padx=px(20), pady=(px(16), 0))

        line1 = tk.Frame(top, bg=BG)
        line1.pack(fill="x")

        # 按钮先占位（pack 先来先得），标题再吃剩下的
        bar = tk.Frame(line1, bg=BG)
        bar.pack(side="right")
        self.btn_sync = self._mkbtn(bar, "同步", self.on_sync, primary=True)
        self.btn_sync.pack(side="right")
        self.btn_dir = self._mkbtn(bar, "周文件夹", self.open_folder)
        self.btn_dir.pack(side="right", padx=(0, px(6)))
        self.btn_this = self._mkbtn(bar, "本周文件", self.open_week_file)
        self.btn_this.pack(side="right", padx=(0, px(6)))
        self.status = tk.Label(bar, text="", font=FONT_XS, bg=BG, fg=ACCENT)
        self.status.pack(side="right", padx=(0, px(12)))

        tk.Label(line1, text="时间表助手", font=FONT_T, bg=BG, fg=INK).pack(side="left")

        self.sub = tk.Label(top, text="", font=FONT_XS, bg=BG, fg=INK3, anchor="w")
        self.sub.pack(fill="x", pady=(px(6), 0))

        # 顶栏下的分隔线（发丝线固定 1px，不随 DPI 放大）
        tk.Frame(r, bg=LINE, height=1).pack(fill="x", padx=px(20), pady=(px(14), 0))

        # ---- 主体：左列表 + 右详情
        body = tk.Frame(r, bg=BG)
        body.pack(fill="both", expand=True, padx=px(20), pady=(px(14), px(16)))

        left = tk.Frame(body, bg=BG, width=px(316))
        left.pack(side="left", fill="y")
        left.pack_propagate(False)

        lhead = tk.Frame(left, bg=BG)
        lhead.pack(fill="x", pady=(0, px(8)))
        tk.Label(lhead, text="全部 31 周", font=FONT_B, bg=BG, fg=INK2,
                 anchor="w").pack(side="left")
        self.l_sum = tk.Label(lhead, text="", font=FONT_XS, bg=BG, fg=INK3, anchor="e")
        self.l_sum.pack(side="right")

        # 左栏底部：本阶段节奏（时间过了多少 vs 任务做了多少）+ 下一个硬节点
        pacebox = tk.Frame(left, bg=BG)
        pacebox.pack(side="bottom", fill="x", pady=(px(10), 0))
        self.pace: dict[str, tuple[tk.Frame, tk.Label]] = {}
        for key, label, color in (("time", "时间", INK3), ("task", "任务", ACCENT)):
            row = tk.Frame(pacebox, bg=BG)
            row.pack(fill="x", pady=(0, px(5)))
            tk.Label(row, text=label, font=FONT_XS, bg=BG, fg=INK3, width=4,
                     anchor="w").pack(side="left")
            pct = tk.Label(row, text="—", font=FONT_XS, bg=BG, fg=INK2, width=5, anchor="e")
            pct.pack(side="right")
            track = tk.Frame(row, bg="#ececf0", height=px(5))
            track.pack(side="left", fill="x", expand=True, padx=(px(6), px(8)))
            track.pack_propagate(False)
            fill = tk.Frame(track, bg=color, height=px(5))
            fill.place(x=0, y=0, relheight=1, relwidth=0)
            self.pace[key] = (fill, pct)
        self.h_next = tk.Label(pacebox, text="", font=FONT_XS, bg=BG, fg=INK2,
                               anchor="w", justify="left", wraplength=px(292))
        self.h_next.pack(fill="x", pady=(px(3), 0))

        self.week_list = WeekList(left, on_select=self.on_week_selected)
        self.week_list.pack(fill="both", expand=True)

        # ---- 右侧：一张圆角主卡片
        right = RoundedBox(body, radius=TOK["radius_card"], fill=BG2)
        right.pack(side="left", fill="both", expand=True, padx=(px(14), 0))
        rbody = right.body

        head = tk.Frame(rbody, bg=BG2)
        head.pack(fill="x", padx=px(24), pady=(px(20), 0))

        titlerow = tk.Frame(head, bg=BG2)
        titlerow.pack(fill="x")
        # 标题左侧的竖线，充当视觉锚点
        tk.Frame(titlerow, bg=ACCENT, width=px(3), height=px(20)).pack(
            side="left", padx=(0, px(10)))
        self.h_title = tk.Label(titlerow, text="", font=FONT_H,
                                bg=BG2, fg=INK, anchor="w")
        self.h_title.pack(side="left")

        self.h_meta = tk.Label(head, text="", font=FONT_XS, bg=BG2, fg=INK3,
                               anchor="w")
        self.h_meta.pack(fill="x", pady=(px(6), 0))

        self.chips = tk.Frame(head, bg=BG2)
        self.chips.pack(fill="x", pady=(px(6), 0))

        # 三个指标卡（本周 / 阶段 / 全部）：数字大、标签小，一眼看出差多少
        self.cards: dict[str, tuple[tk.Label, tk.Label]] = {}
        cardrow = tk.Frame(head, bg=BG2)
        cardrow.pack(fill="x", pady=(px(10), 0))
        specs = (("week", "本周", ACCENT_BG),
                 ("phase", "本阶段", TILE_BLUE),
                 ("all", "全部", BG))
        for i, (key, label, tint) in enumerate(specs):
            card = RoundedBox(cardrow, radius=8, fill=tint,
                              height=px(TOK["card_h"]))
            card.pack(side="left", fill="x", expand=True,
                      padx=(0, px(8)) if i < len(specs) - 1 else 0)
            num = tk.Label(card.body, text="—", font=FONT_NUM, bg=tint,
                           fg=INK, anchor="w")
            num.pack(fill="x", padx=px(14), pady=(px(4), 0))
            tag = tk.Label(card.body, text=label, font=FONT_LABEL, bg=tint,
                           fg=INK3, anchor="w")
            tag.pack(fill="x", padx=px(14), pady=(0, px(4)))
            self.cards[key] = (num, tag)

        self.h_main = tk.Label(head, text="", font=FONT, bg=BG2, fg=INK2,
                               anchor="w", justify="left", wraplength=px(620))
        self.h_main.pack(fill="x", pady=(px(12), 0))
        self.sect_tasks = tk.Label(head, text="任务", font=FONT_LABEL, bg=BG2,
                                   fg=INK3, anchor="w")
        self.sect_tasks.pack(fill="x", pady=(px(10), 0))

        tk.Frame(rbody, bg=LINE, height=1).pack(fill="x", padx=px(24),
                                                pady=(px(8), 0))

        # 可滚动任务区
        wrap = tk.Frame(rbody, bg=BG2)
        wrap.pack(fill="both", expand=True, padx=px(24), pady=(px(4), px(4)))
        self.canvas = tk.Canvas(wrap, bg=BG2, highlightthickness=0)
        self.sb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=BG2)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self._sync_scroll())
        self.canvas.bind("<Configure>", self._on_canvas_resize)
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind_all(seq, self._on_wheel, add="+")
        self._scroll_need = False
        self._inner_w = -1
        self._wrap_job = None
        self.task_rows: list[TaskRow] = []

        # 底部进度（累计数字在上面的指标卡里，这里只留本周一行）
        # 注意先把它插到 wrap 前面占位，否则 expand 的任务区会把它挤出窗口
        foot = tk.Frame(rbody, bg=BG2)
        foot.pack(side="bottom", fill="x", padx=px(24), pady=(px(6), px(16)),
                  before=wrap)
        self.bar = ThinBar(foot, height=px(5), bg=BG2)
        self.bar.pack(fill="x")
        row = tk.Frame(foot, bg=BG2)
        row.pack(fill="x", pady=(px(6), 0))
        self.p_week = tk.Label(row, text="", font=FONT_XS, bg=BG2, fg=INK2,
                               anchor="w")
        self.p_week.pack(side="left")

        # 空状态：未建周时在可视区居中
        self.empty_state = tk.Frame(rbody, bg=BG2)
        tk.Label(self.empty_state, text="这一周的任务单还没生成", font=FONT,
                 bg=BG2, fg=INK2).pack()
        self.btn_new = self._mkbtn(self.empty_state, "为这一周生成任务单",
                                   self.on_create, primary=True)
        self.btn_new.pack(pady=(px(12), 0))

        r.bind("<Control-r>", lambda e: self.on_sync())
        r.bind("<FocusIn>", self._on_focus_in, add="+")
        r.bind("<Escape>", lambda e: self._on_quit())
        r.protocol("WM_DELETE_WINDOW", self._on_quit)
        r.bind("<Left>", lambda e: self.step(-1))
        r.bind("<Right>", lambda e: self.step(1))

    def _mkbtn(self, parent, text, cmd, primary=False):
        """统一样式的扁平按钮：primary 深绿实底，其余白底描边，都带 hover。"""
        b = tk.Button(parent, text=text,
                      font=FONT_B if primary else FONT,
                      relief="flat", bd=0, cursor="hand2",
                      padx=px(12), pady=px(5),
                      bg=ACCENT if primary else BG2,
                      fg="white" if primary else INK2,
                      activebackground=ACCENT_D if primary else HOVER,
                      activeforeground="white" if primary else INK,
                      highlightthickness=0 if primary else 1,
                      highlightbackground=LINE, highlightcolor=LINE,
                      command=cmd)
        if not primary:
            b.bind("<Enter>", lambda e: b.config(bg=HOVER))
            b.bind("<Leave>", lambda e: b.config(bg=BG2))
        return b

    def _flash(self, msg: str, ms: int = 2600) -> None:
        """在顶栏右侧短暂显示一句提示，替代弹窗。"""
        self.status.config(text=msg)
        if getattr(self, "_flash_job", None):
            try:
                self.root.after_cancel(self._flash_job)
            except Exception:
                pass
        self._flash_job = self.root.after(ms, lambda: self.status.config(text=""))

    # ---------------- 滚动
    def _on_canvas_resize(self, e) -> None:
        if self._inner_w != e.width:
            self._inner_w = e.width
            self.canvas.itemconfigure(self._win, width=e.width)
        self._sync_scroll()

    def _sync_scroll(self) -> None:
        """内容比可视区高才显示滚动条；否则隐藏并把视图钉回顶部。"""
        if not self.canvas.winfo_exists():
            return
        need = self.inner.winfo_reqheight()
        have = self.canvas.winfo_height()
        taller = need > have
        if taller != self._scroll_need:
            self._scroll_need = taller
            if taller:
                self.sb.pack(side="right", fill="y")
            else:
                self.sb.pack_forget()
                self.canvas.yview_moveto(0)
        self.canvas.configure(
            scrollregion=(0, 0, self.canvas.winfo_width(), need if taller else have))
        # 换行宽度跟着窗口走，但去抖：拖拽时每帧重排会让文字一直抖
        if self._wrap_job:
            try:
                self.root.after_cancel(self._wrap_job)
            except Exception:
                pass
        self._wrap_job = self.root.after(60, self._apply_wraplength)

    def _apply_wraplength(self) -> None:
        self._wrap_job = None
        if not self.canvas.winfo_exists():
            return
        wrap = max(px(260), self.canvas.winfo_width()
                   - (px(116) if self._scroll_need else px(96)))
        for row in getattr(self, "task_rows", []):
            if int(row.lbl.cget("wraplength")) != wrap:
                row.lbl.configure(wraplength=wrap)
        hm = max(px(320), self.canvas.winfo_width() - px(8))
        if int(self.h_main.cget("wraplength")) != hm:
            self.h_main.configure(wraplength=hm)

    def _on_wheel(self, e) -> None:
        if not self._scroll_need:
            return
        x, y = self.canvas.winfo_pointerxy()
        cx, cy = self.canvas.winfo_rootx(), self.canvas.winfo_rooty()
        if not (cx <= x < cx + self.canvas.winfo_width()
                and cy <= y < cy + self.canvas.winfo_height()):
            return
        if getattr(e, "num", None) in (4, 5):
            step = -3 if e.num == 4 else 3
        else:
            step = -3 if e.delta > 0 else 3
        self.canvas.yview_scroll(step, "units")

    # ---------------- 左侧列表
    def refresh_weeks(self) -> None:
        self._invalidate_stats()
        stats = self.stats()
        try:
            weeks = TL.parse_weeks(TL.read_text(TL.find_timeline()))
        except SystemExit:
            messagebox.showerror("找不到时间表", "在 decision/ 下没有找到 *全周期时间表*.md")
            self.root.destroy()
            return
        self.weeks = weeks
        self.week_list.set_weeks(weeks, stats, self.current_n)
        tc = date.today()
        d_stop = (STOP_DATE - tc).days
        d_exam = (EXAM_DATE - tc).days
        cd = (f"距停项目 {d_stop} 天　·　距初试 {d_exam} 天" if d_stop > 0
              else f"距初试 {d_exam} 天")
        cur = f"当前 W{self.current_n:02d}" if self.current_n else "不在计划周内"
        self.sub.config(text=f"今天 {tc:%Y-%m-%d} {WEEKDAY[tc.weekday()]}　·　{cur}　·　{cd}")

        built = len(stats)
        tot = sum(s["total"] for s in stats.values())
        dn = sum(s["done"] for s in stats.values())
        self.l_sum.config(text=f"已建 {built}/{TL.TOTAL_WEEKS} 周　·　{tot} 项　·　完成 {dn}")

    # ---------------- 选中某周
    def on_week_selected(self, n: int) -> None:
        if self.week and self.week.n == n:
            return
        self.select_week(n)

    def select_week(self, n: int) -> None:
        self._invalidate_stats()
        self.week = WeekFile(n)
        self.week_list.select(n, notify=False)
        self.render()

    # ---------------- 右侧渲染
    def clear_inner(self) -> None:
        for w in self.inner.winfo_children():
            w.destroy()

    def render(self) -> None:
        self.clear_inner()
        self.task_rows = []
        w = self.week
        assert w is not None
        s, e = TL.week_range(w.n)
        info = self.weeks.get(w.n) or {}
        tbl_stage = info.get("stage", "")
        stage_raw = w.stage or tbl_stage          # 周单还没建时，退回逐周表里的阶段
        stage = TL.STAGE_NAME.get(stage_raw, stage_raw or "—")

        self.h_title.config(text=f"W{w.n:02d}　{s:%Y-%m-%d} ~ {e:%m-%d}")
        plan = w.hours or TL.week_hours(w.n, stage_raw)
        today = date.today()
        if s <= today <= e:
            day_txt = f"本周第 {(today - s).days + 1}/7 天"
        elif today < s:
            day_txt = f"还有 {(s - today).days} 天开始"
        else:
            day_txt = "已过去"
        cnt = f"{len(w.tasks)} 项" if w.exists else "周单未建"
        self.h_meta.config(text=f"{stage}　·　计划 {plan:g}h　·　{cnt}　·　{day_txt}")

        for c in self.chips.winfo_children():
            c.destroy()
        ms = info.get("milestone", "")
        if ms and ms not in ("", "—", "-"):
            tk.Label(self.chips, text=f"硬节点：{ms}", font=FONT_XS, bg=WARN_BG,
                     fg=WARN_FG, padx=px(8), pady=px(2)).pack(side="left")

        if not w.exists:
            self.h_main.config(text="")
            self.bar.set(0)
            self.p_week.config(text="—")
            self.empty_state.place(relx=0.5, rely=0.5, anchor="center")
            self._update_cards()
            self.root.after_idle(self._sync_scroll)
            return

        self.empty_state.place_forget()
        main = info.get("task", "")
        # 逐周表里的 Markdown 粗体标记在 Label 里不解析，露出来很丑，去掉
        self.h_main.config(text=main.replace("**", ""))

        # 任务清单：一列到底，不分组
        wl = max(px(280), self.canvas.winfo_width() - px(96))
        for idx, t in enumerate(w.tasks):
            row = TaskRow(self.inner, t["text"].replace("**", ""), t["done"], wl,
                          on_toggle=lambda done, i=idx: self.on_toggle(i, done))
            row.pack(fill="x")
            self.task_rows.append(row)

        self.update_progress()
        self.root.after_idle(self._sync_scroll)
        # 换周时内容整体重建，视图必须回到顶部，否则会停在上一周的滚动位置
        self.canvas.yview_moveto(0)

    def update_progress(self) -> None:
        w = self.week
        assert w is not None
        t, d = w.total, w.done
        pct = (d / t * 100) if t else 0
        self.bar.set(d, t or 1)
        self.p_week.config(text=f"本周 {d}/{t}　{pct:.0f}%　·　剩 {t - d} 项 ≈{w.hours_left:g}h")
        self._update_cards()

    # ---------------- 统计缓存
    def stats(self) -> dict:
        if self._stats is None:
            self._stats = TL.scan_weeks()
        return self._stats

    def _invalidate_stats(self) -> None:
        self._stats = None

    # ---------------- 指标卡
    def _phase_counts(self, stage: str) -> tuple[int, int]:
        """某个阶段（P0/P1…）下所有已建周的 完成数 / 总数。"""
        if not stage:
            return 0, 0
        stats = self.stats()
        done = tot = 0
        for n, info in self.weeks.items():
            if info.get("stage", "") != stage:
                continue
            st = stats.get(n)
            if not st:
                continue
            done += st["done"]
            tot += st["total"]
        return done, tot

    def _put_card(self, key: str, label: str, d: int, t: int) -> None:
        num, tag = self.cards[key]
        if t:
            num.config(text=f"{d}/{t}")
            tag.config(text=f"{label} · {d / t * 100:.0f}%")
        else:
            num.config(text="—")
            tag.config(text=label)

    def _phase_span(self, stage: str):
        """某个阶段覆盖的起止日期（取该阶段所有周的并集）。"""
        if not stage:
            return None
        ns = [n for n, info in self.weeks.items() if info.get("stage") == stage]
        if not ns:
            return None
        s0, _ = TL.week_range(min(ns))
        _, e1 = TL.week_range(max(ns))
        return s0, e1

    def _set_pace(self, key: str, pct: float) -> None:
        if key not in getattr(self, "pace", {}):
            return
        fill, lab = self.pace[key]
        fill.place_configure(relwidth=max(0.0, min(1.0, pct / 100.0)))
        lab.config(text=f"{pct:.0f}%")

    def _next_milestone(self, from_n: int):
        """从第 from_n 周往后找最近的硬节点。"""
        for n in range(max(1, from_n), TL.TOTAL_WEEKS + 1):
            ms = self.weeks.get(n, {}).get("milestone", "")
            if ms and ms not in ("", "—", "-"):
                s, _ = TL.week_range(n)
                return n, ms, s
        return None

    def _update_cards(self) -> None:
        w = self.week
        if not w:
            return
        info = self.weeks.get(w.n) or {}
        stage_raw = w.stage or info.get("stage", "")
        stats = self.stats()
        all_t = sum(s["total"] for s in stats.values())
        all_d = sum(s["done"] for s in stats.values())
        ph_d, ph_t = self._phase_counts(stage_raw)
        self._put_card("week", "本周", w.done, w.total)
        self._put_card("phase", stage_raw or "本阶段", ph_d, ph_t)
        self._put_card("all", "全部", all_d, all_t)

        # 节奏条：时间过了多少 vs 任务做了多少
        span = self._phase_span(stage_raw)
        if span:
            s0, e1 = span
            total = max(1, (e1 - s0).days)
            passed = max(0, min(total, (date.today() - s0).days))
            t_pct = passed / total * 100
        else:
            t_pct = 0.0
        self._set_pace("time", t_pct)
        self._set_pace("task", (ph_d / ph_t * 100) if ph_t else 0.0)

        # 下一个硬节点
        node = getattr(self, "h_next", None)
        if node is None:
            return
        nm = self._next_milestone(w.n)
        if nm:
            n, ms, s = nm
            days = (s - date.today()).days
            when = f"还有 {days} 天" if days > 0 else "已到"
            node.config(text=f"下一个硬节点：W{n:02d} · {ms} · {when}")
        else:
            node.config(text="")

    # ---------------- 交互
    def _on_focus_in(self, _e=None) -> None:
        self._invalidate_stats()
        w = self.week
        if w and w.exists and w.is_stale():
            self._reload_week(w.n)

    def _reload_week(self, n: int) -> None:
        self._invalidate_stats()
        self.week = WeekFile(n)
        self.render()
        self.refresh_row(n)

    def on_toggle(self, idx: int, done: bool) -> None:
        w = self.week
        assert w is not None
        if idx < 0 or idx >= len(w.tasks) or idx >= len(self.task_rows):
            return
        try:
            w.set_done(idx, bool(done))
        except StaleWeekFile:
            self._reload_week(w.n)
            messagebox.showinfo(
                "文件已更新",
                "这一周的任务单在别处被改过，已重新载入，请再勾一次。")
            return
        except Exception:
            # 写盘失败：从磁盘重载，界面回到真实状态
            try:
                self.week = WeekFile(w.n)
                self.task_rows[idx].set_done(self.week.tasks[idx]["done"])
            except Exception:
                pass
            messagebox.showerror("写回失败", traceback.format_exc(limit=2))
            return
        if idx < len(self.task_rows):
            self.task_rows[idx].set_done(w.tasks[idx]["done"])
        if self._stats is not None:
            self._stats[w.n] = {"total": w.total, "done": w.done, "file": w.path}
        self.update_progress()
        self.refresh_row(w.n)

    def refresh_row(self, n: int) -> None:
        w = self.week
        if not w or w.n != n:
            return
        self.week_list.update_row(n, w.done, w.total)

    def on_create(self) -> None:
        if not self.week:
            return
        n = self.week.n
        ok, msg = WeekFile.create(n)
        if ok:
            self.refresh_weeks()
            self.select_week(n)
            messagebox.showinfo("已生成", f"{msg}")
        else:
            messagebox.showwarning("没生成", msg)

    def save_window_state(self) -> None:
        save_geometry(state_path(), self.root.geometry())

    def restore_window_state(self) -> None:
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        geom = clamp_geometry(load_geometry(state_path()) or "", sw, sh,
                              min_w=px(860), min_h=px(560))
        if geom:
            self.root.geometry(geom)
            return
        self.root.update_idletasks()
        w, h = self.root.winfo_width(), self.root.winfo_height()
        if w <= 1 or h <= 1:
            w, h = px(1100), px(650)
        self.root.geometry(
            f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 2)}")

    def _on_quit(self) -> None:
        try:
            self.save_window_state()
        except Exception:
            pass
        self.root.destroy()

    def on_sync(self) -> None:
        """一次做完两件事：把勾选进度写回时间表页，再重读界面。"""
        n = self.week.n if self.week else 1
        try:
            class A:
                dry = False
            TL.cmd_progress(A())
        except SystemExit:
            self._flash("时间表没找到，回填跳过")
        except Exception:
            messagebox.showerror("回填失败", traceback.format_exc(limit=3))
            return
        self.current_n = TL.current_week()
        self.refresh_weeks()
        self.select_week(n)
        self._flash("已同步 · 时间表「八、实际进度」已更新")

    def step(self, delta: int) -> None:
        base = self.week.n if self.week else 1
        n = min(max(base + delta, 1), TL.TOTAL_WEEKS)
        if n != base:
            self.select_week(n)

    def open_week_file(self) -> None:
        w = self.week
        if not w:
            return
        if not w.exists:
            messagebox.showinfo("还没有", "这一周的任务单还没生成。")
            return
        try:
            os.startfile(str(w.path))  # type: ignore[attr-defined]
        except Exception:
            messagebox.showinfo("路径", str(w.path))

    def open_folder(self) -> None:
        try:
            os.startfile(TL.WEEK_DIR)  # type: ignore[attr-defined]
        except Exception:
            messagebox.showinfo("路径", str(TL.WEEK_DIR))


def _ascii_icon(src: Path) -> Path | None:
    """把图标复制到纯 ASCII 的临时路径再返回。

    Tk 在 Windows 上用 ANSI 接口读 .ico，中文路径会「调用成功但图标不生效」，
    而且不报错——实测标题栏一直是 Tk 默认的羽毛。绕开的办法是先复制一份到
    %TEMP%（路径里只有 ASCII），再从那里加载。
    """
    if not src.exists():
        return None
    try:
        src.name.encode("ascii")
        if str(src).isascii():
            return src
    except UnicodeEncodeError:
        pass
    try:
        import shutil
        dst = Path(os.environ.get("TEMP") or ".") / f"timetable_helper{src.suffix}"
        if not dst.exists() or dst.stat().st_mtime < src.stat().st_mtime:
            shutil.copy2(src, dst)
        return dst
    except Exception:
        return None


def main() -> None:
    # 任务栏分组用独立 ID，否则 Windows 会按 pythonw.exe 分组、显示 Python 的图标
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "Ristt.TimetableHelper.2026")
    except Exception:
        pass
    enable_dpi_awareness()
    root = tk.Tk()
    set_scale(compute_scale(root))
    # 窗口图标：任务栏和 Alt-Tab 都认这个，不然显示成 Tk 的羽毛
    ico = HERE / "时间表助手.ico"
    ico_tk = _ascii_icon(ico)
    if ico_tk is not None:
        # 注意：光用 default= 只改「以后新建窗口」的默认图标，当前窗口不变，
        # 所以必须对当前窗口直接设一次，再补 default 让后续弹窗也用同一个。
        try:
            root.iconbitmap(str(ico_tk))
        except Exception:
            pass
        try:
            root.iconbitmap(default=str(ico_tk))
        except Exception:
            pass
    # 只走 iconbitmap 这一条：iconphoto 的优先级比它高，而 PNG 在 16px 标题栏上
    # 显示不出来，结果反而回落到 Tk 默认的羽毛图标（实测踩过）。
    try:
        app = App(root)
    except Exception:
        messagebox.showerror("启动失败", traceback.format_exc())
        raise
    try:
        app.restore_window_state()
    except Exception:
        pass
    root.update()
    enable_composited(root)
    root.mainloop()


if __name__ == "__main__":
    main()
