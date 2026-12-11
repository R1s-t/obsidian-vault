import importlib.machinery
import importlib.util
import pathlib
import sys
import tempfile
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


if __name__ == "__main__":
    unittest.main()
