import importlib.machinery
import importlib.util
import pathlib
import sys
import tempfile
import tkinter as tk
import unittest

TOOLS = pathlib.Path(__file__).resolve().parents[1]


def load_helper():
    name = "schedule_helper"
    if name in sys.modules:
        return sys.modules[name]
    loader = importlib.machinery.SourceFileLoader(name, str(TOOLS / "时间表助手.pyw"))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    loader.exec_module(mod)
    return mod


mod = load_helper()


class TokenTests(unittest.TestCase):
    def tearDown(self):
        mod.set_scale(1.0)

    def test_px_rounds_scaled(self):
        mod.set_scale(1.5)
        self.assertEqual(mod.px(10), 15)
        self.assertEqual(mod.px(3), 5)

    def test_px_never_zero(self):
        mod.set_scale(0.5)
        self.assertEqual(mod.px(1), 1)

    def test_clamp_keeps_visible_geometry(self):
        self.assertEqual(mod.clamp_geometry("1100x650+100+80", 1920, 1080),
                         "1100x650+100+80")

    def test_clamp_offscreen_returns_none(self):
        self.assertIsNone(mod.clamp_geometry("1100x650+5000+3000", 1920, 1080))

    def test_clamp_pulls_back_partial(self):
        self.assertEqual(mod.clamp_geometry("1100x650+1500+900", 1920, 1080),
                         "1100x650+820+430")

    def test_geometry_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "ui.json"
            mod.save_geometry(p, "1000x700+10+20")
            self.assertEqual(mod.load_geometry(p), "1000x700+10+20")

    def test_load_geometry_missing_is_none(self):
        self.assertIsNone(
            mod.load_geometry(pathlib.Path(tempfile.gettempdir()) / "no_such_ui.json"))


_ROOT = None


class TkCase(unittest.TestCase):
    """所有 Tk 用例共用一个根窗口：反复建/销根会让 ttk 主题事件报错。"""

    @classmethod
    def setUpClass(cls):
        global _ROOT
        if _ROOT is None:
            try:
                _ROOT = tk.Tk()
                _ROOT.withdraw()
            except tk.TclError:
                raise unittest.SkipTest("Tk unavailable")
        cls.root = _ROOT

    def tearDown(self):
        for w in self.root.winfo_children():
            w.destroy()
        self.root.update_idletasks()


class PrimitiveTests(TkCase):
    def test_checkdot_toggle_calls_command_once(self):
        calls = []
        d = mod.CheckDot(self.root, command=lambda: calls.append(len(calls)))
        self.assertFalse(d.get())
        d.toggle()
        self.assertTrue(d.get())
        self.assertEqual(calls, [0])

    def test_checkdot_set_is_idempotent(self):
        calls = []
        d = mod.CheckDot(self.root, command=lambda: calls.append(1))
        d.set(True)
        d.set(True)
        self.assertTrue(d.get())
        self.assertEqual(calls, [])

    def test_thinbar_clamps_value(self):
        b = mod.ThinBar(self.root)
        b.set(150)
        self.assertEqual(b.value, 100.0)
        b.set(-5)
        self.assertEqual(b.value, 0.0)

    def test_rounded_box_has_body(self):
        box = mod.RoundedBox(self.root, radius=mod.TOK["radius_card"])
        self.assertIsInstance(box.body, tk.Frame)
        self.assertTrue(box.winfo_exists())


class WeekListTests(TkCase):
    def make(self):
        picked = []
        wl = mod.WeekList(self.root, on_select=picked.append)
        weeks = {n: {"date": f"12.{n:02d}-12.{n:02d}", "stage": "P0",
                     "task": "", "milestone": ""} for n in range(1, 5)}
        stats = {1: {"total": 2, "done": 1}, 3: {"total": 4, "done": 4}}
        wl.set_weeks(weeks, stats, current=2)
        wl.pack()
        self.root.update_idletasks()
        return wl, picked

    def test_rows_created_for_every_week(self):
        wl, _ = self.make()
        self.assertEqual(len(wl.rows), mod.TL.TOTAL_WEEKS)

    def test_unbuilt_week_shows_dash(self):
        wl, _ = self.make()
        self.assertEqual(wl.rows[2].progress_text, "—")

    def test_select_moves_highlight_and_notifies(self):
        wl, picked = self.make()
        wl.select(3)
        self.assertEqual(wl.selected, 3)
        self.assertTrue(wl.rows[3].is_selected())
        self.assertFalse(wl.rows[2].is_selected())
        self.assertEqual(picked, [3])

    def test_select_same_week_does_not_notify(self):
        wl, picked = self.make()
        wl.select(2)
        self.assertEqual(picked, [])

    def test_update_row_refreshes_text(self):
        wl, _ = self.make()
        wl.update_row(1, 2, 2)
        self.assertEqual(wl.rows[1].progress_text, "2/2")


TIMELINE_MD = """---
version: 1
status: current
---
| 周 | 日期 | 阶段 | 主任务 | 硬节点 |
| --- | --- | --- | --- | --- |
| W5 | 12.07–12.13 | P0 | C++ 表达式求值器 | — |
"""

WEEK_MD = """---
week: 5
range: 2026-12-07 ~ 2026-12-13
stage: P0
hours_planned: 3
---
# W05
- [ ] W05-01 词法分析器 · 1h
- [x] W05-02 环境 · 1h
- [ ] W05-03 测试 · 1h
"""


class AppFixture(TkCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        tmp = pathlib.Path(self.tmp.name)
        ts = tmp / "schedule"
        ts.mkdir()
        (ts / "2026-2028 全周期时间表.md").write_text(TIMELINE_MD, encoding="utf-8")
        (ts / "W05 任务单（2026-12-07~12-13）.md").write_text(WEEK_MD,
                                                               encoding="utf-8")
        self._saved = (mod.TL.TS_DIR, mod.TL.WEEK_DIR, mod.TL.BACKUP_DIR,
                       mod.TL.current_week, mod.state_path)
        mod.TL.TS_DIR = ts
        mod.TL.WEEK_DIR = ts
        mod.TL.BACKUP_DIR = tmp / "backup"
        mod.TL.current_week = lambda *a: 5
        mod.state_path = lambda: tmp / "ui.json"
        self.app = mod.App(self.root)

    def tearDown(self):
        super().tearDown()
        (mod.TL.TS_DIR, mod.TL.WEEK_DIR, mod.TL.BACKUP_DIR,
         mod.TL.current_week, mod.state_path) = self._saved
        self.tmp.cleanup()


class AppRenderTests(AppFixture):
    def test_header_and_cards(self):
        self.assertIn("W05", self.app.h_title.cget("text"))
        self.assertEqual(self.app.cards["week"][0].cget("text"), "1/3")
        self.assertEqual(self.app.cards["all"][0].cget("text"), "1/3")

    def test_task_rows_match_file(self):
        self.assertEqual(len(self.app.task_rows), 3)
        self.assertTrue(self.app.task_rows[1].is_done())

    def test_stats_cached(self):
        calls = []
        orig = mod.TL.scan_weeks

        def counting():
            calls.append(1)
            return orig()

        mod.TL.scan_weeks = counting
        try:
            self.app._invalidate_stats()
            self.app.stats()
            self.app.stats()
        finally:
            mod.TL.scan_weeks = orig
        self.assertEqual(len(calls), 1)

    def test_empty_week_shows_empty_state(self):
        self.app.select_week(5)
        self.assertFalse(self.app.empty_state.place_info())
        self.app.select_week(6)
        self.assertTrue(self.app.empty_state.place_info())


class ToggleBehaviorTests(AppFixture):
    def test_toggle_updates_in_place(self):
        def boom():
            raise AssertionError("render() must not run on toggle")

        self.app.render = boom
        self.app.on_toggle(0, True)
        text = mod.TL.week_path(5).read_text(encoding="utf-8")
        self.assertIn("- [x] W05-01", text)
        self.assertTrue(self.app.task_rows[0].is_done())
        self.assertEqual(self.app.cards["week"][0].cget("text"), "2/3")
        self.assertEqual(self.app.cards["all"][0].cget("text"), "2/3")

    def test_toggle_twice_same_value_stays_done(self):
        self.app.on_toggle(0, True)
        self.app.on_toggle(0, True)
        text = mod.TL.week_path(5).read_text(encoding="utf-8")
        self.assertEqual(text.count("- [x] W05-01"), 1)

    def test_toggle_failure_reverts(self):
        orig = mod.TL.write_text
        mod.TL.write_text = lambda *a, **k: (_ for _ in ()).throw(OSError("locked"))
        errors = []
        orig_err = mod.messagebox.showerror
        mod.messagebox.showerror = lambda *a, **k: errors.append(a)
        try:
            self.app.on_toggle(0, True)
        finally:
            mod.TL.write_text = orig
            mod.messagebox.showerror = orig_err
        self.assertFalse(self.app.task_rows[0].is_done())
        self.assertEqual(len(errors), 1)


class WindowStateTests(AppFixture):
    def test_quit_saves_geometry(self):
        saved = []
        orig = mod.save_geometry
        mod.save_geometry = lambda p, g: saved.append(g)
        try:
            self.app.save_window_state()
        finally:
            mod.save_geometry = orig
        self.assertEqual(len(saved), 1)

    def test_select_week_invalidates_stats(self):
        calls = []
        orig = mod.TL.scan_weeks

        def counting():
            calls.append(1)
            return orig()

        mod.TL.scan_weeks = counting
        try:
            self.app._invalidate_stats()
            self.app.stats()          # 第一次扫描
            self.app.select_week(5)   # 失效后 render 重扫一次
            self.app.stats()          # 走缓存，不再扫
        finally:
            mod.TL.scan_weeks = orig
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
