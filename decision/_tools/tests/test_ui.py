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


class TkCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
            cls.root.withdraw()
        except tk.TclError:
            raise unittest.SkipTest("Tk unavailable")

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()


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


if __name__ == "__main__":
    unittest.main()
