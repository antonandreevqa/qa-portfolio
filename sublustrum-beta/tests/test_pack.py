# -*- coding: utf-8 -*-
"""Тесты пака на эталонных данных: без игры, без сети, без железа.

  python3 -m unittest discover -s tests -v        (из sublustrum-beta)

Данные — tests/fixtures (tests/make_fixtures.py), ожидаемые ответы — tests/expected (сняты с кода до
переноса правила заиканий в frames.py 09.12 и совпали с ним байт в байт). Тест audio_hitch пропускается
без numpy.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

os.environ["TZ"] = "Asia/Nicosia"  # имена pmcap и MangoHud в эталонах — местное время этой зоны
time.tzset()

TESTS = Path(__file__).resolve().parent
BETA = TESTS.parent
FIX = TESTS / "fixtures"
EXP = TESTS / "expected"
sys.path.insert(0, str(BETA / "scripts"))

import frames as fr  # noqa: E402
import linux_session  # noqa: E402
import linux_smoke  # noqa: E402
import validate_bugs  # noqa: E402

try:
    import numpy  # noqa: F401
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False


def run_main(module, argv):
    old = sys.argv
    sys.argv = [module.__name__] + [str(a) for a in argv]
    try:
        from contextlib import redirect_stdout
        from io import StringIO
        with redirect_stdout(StringIO()):
            return module.main()
    finally:
        sys.argv = old


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="sublustrum-test-"))

    def tearDown(self):
        shutil.rmtree(str(self.tmp), ignore_errors=True)


class FramesRule(unittest.TestCase):
    def test_threshold(self):
        self.assertEqual(fr.threshold(5.0), 25.0)
        self.assertEqual(fr.threshold(10.0), 30.0)

    def test_window_counts_frames_strictly_above_threshold(self):
        ms = [10.0] * 597 + [30.0, 31.0, 31.0]  # 30 — ровно порог, не заикание
        s = fr.window_stats(ms)
        self.assertEqual(s["frames"], 600)
        self.assertEqual(s["max_ms"], 31.0)
        self.assertAlmostEqual(s["hitches_per_min"], 2 / (sum(ms) / 60000), places=1)

    def test_window_needs_ten_frames(self):
        self.assertIsNone(fr.window_stats([10.0] * 9))

    def test_merge_events(self):
        t0 = datetime(2026, 12, 9, 12, 0, 0).astimezone()
        items = [{"wall": t0 + timedelta(seconds=s)} for s in (0, 0.5, 1.4, 3.0)]
        self.assertEqual([len(g) for g in fr.merge_events(items)], [3, 1])


class Hitches(Tmp):
    def test_session_events_match_expected(self):
        import hitches
        shutil.copytree(str(FIX / "session"), str(self.tmp / "s"))
        self.assertEqual(run_main(hitches, [self.tmp / "s"]), 0)
        got = json.loads((self.tmp / "s" / "video" / "hitches.json").read_text(encoding="utf-8"))
        self.assertEqual(got, json.loads((EXP / "hitches.json").read_text(encoding="utf-8")))
        sm = got["summary"]
        self.assertEqual((sm["events"], sm["events_load"]), (4, 1))
        self.assertEqual(sm["play_causes"], {"cpu": 2, "gpu": 1})
        self.assertEqual(sm["play_worst_ms"], [120.0, 40.0, 35.0])  # 30 + 35 мс подряд — одно событие


@unittest.skipUnless(HAVE_NUMPY, "нет numpy")
class AudioHitch(unittest.TestCase):
    def test_hitch_times_skip_load(self):
        import audio_hitch
        frames = fr.load_frames(FIX / "session" / "video")
        res = audio_hitch.hitch_times(frames, [])
        self.assertEqual([r["ms"] for r in res], [40.0, 35.0, 120.0])
        f12 = [frames[0]["wall"] + timedelta(seconds=30)]
        self.assertEqual([r["ms"] for r in audio_hitch.hitch_times(frames, f12)], [40.0, 35.0])


class Bench(Tmp):
    def test_report_matches_expected(self):
        import bench_report
        shutil.copytree(str(FIX / "bench"), str(self.tmp / "b"))
        run_main(bench_report, [self.tmp / "b", "--etl-tool", self.tmp / "нет.exe"])
        got = json.loads((self.tmp / "b" / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(got, json.loads((EXP / "bench_report.json").read_text(encoding="utf-8")))
        ph = got["base"]["phases"]
        self.assertEqual((ph["still"]["hitches_per_min"], ph["pan"]["hitches_per_min"]), (0.0, 120.0))


class MangoHud(Tmp):
    def test_linux_numbers_equal_windows(self):
        """Те же кадры через MangoHud → convert_mangohud дают те же цифры фаз, что PresentMon."""
        src = next((FIX / "mangohud").glob("*.csv"))
        out, n = linux_session.convert_mangohud(src, self.tmp)
        self.assertEqual(out.name, "pmcap-mangohud-261202-182443.csv")
        linux_frames = fr.load_frames(self.tmp)
        win_frames = fr.load_frames(FIX / "bench" / "base")
        self.assertEqual(n, len(win_frames))
        phases = json.loads((FIX / "smoke_phases.json").read_text(encoding="utf-8"))
        a, b = linux_smoke.phase_stats(linux_frames, phases), linux_smoke.phase_stats(win_frames, phases)
        for name in ("still", "pan", "walk"):
            for key in ("fps", "hitches_per_min", "max_ms"):
                self.assertAlmostEqual(a[name][key], b[name][key], places=1, msg=name + " " + key)


class SmokeVerdict(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        phases = json.loads((FIX / "smoke_phases.json").read_text(encoding="utf-8"))
        cls.base = linux_smoke.phase_stats(fr.load_frames(FIX / "bench" / "base"), phases)

    def changed(self, phase, **kw):
        cur = json.loads(json.dumps(self.base))
        cur[phase].update(kw)
        return cur

    def test_same_is_pass(self):
        self.assertEqual(linux_smoke.verdict(self.base, self.base, set())[0], "PASS")

    def test_fps_drop(self):
        fps = self.base["still"]["fps"]
        self.assertEqual(linux_smoke.verdict(self.changed("still", fps=fps * 0.9), self.base, set())[0], "WARN")
        self.assertEqual(linux_smoke.verdict(self.changed("still", fps=fps * 0.8), self.base, set())[0], "FAIL")

    def test_more_stutters_on_pan(self):
        h = self.base["pan"]["hitches_per_min"]
        self.assertEqual(linux_smoke.verdict(self.changed("pan", hitches_per_min=h * 1.3), self.base, set())[0], "WARN")
        self.assertEqual(linux_smoke.verdict(self.changed("pan", hitches_per_min=h * 1.6), self.base, set())[0], "FAIL")

    def test_small_absolute_change_on_clean_phase_passes(self):
        self.assertEqual(linux_smoke.verdict(self.changed("still", hitches_per_min=4.0), self.base, set())[0], "PASS")

    def test_new_exception_fails(self):
        v, why = linux_smoke.verdict(self.base, self.base, {"NullReferenceException"})
        self.assertEqual(v, "FAIL")
        self.assertIn("NullReferenceException", why[0])

    def test_no_baseline(self):
        v, why = linux_smoke.verdict(self.base, None, set())
        self.assertEqual(v, "PASS")
        self.assertIn("базовой линии нет", why[-1])


class Bugs(Tmp):
    def good(self, **kw):
        b = {"id": "SL-001", "aspect": "performance", "title": "Пример тикета", "severity": "major",
             "steps": ["Пресет high, 1920x1080, наушники.", "Шаг воспроизведения."],
             "expected": "Ровные кадры", "actual": "Длинные кадры", "evidence": ["shots/a.png"],
             "regression_of": "", "anton_yes": False,
             "reviews": {"sonnet_log": "", "opus_draft": "", "grok": "", "luna": "", "neon": ""}}
        b.update(kw)
        return b

    def check(self, *bugs, files=False):
        if files:
            (self.tmp / "shots").mkdir(exist_ok=True)
            (self.tmp / "shots" / "a.png").write_bytes(b"png")
        return validate_bugs.validate(list(bugs), validate_bugs.aspects(), self.tmp if files else None)

    def test_good(self):
        self.assertEqual(self.check(self.good(), files=True), [])

    def test_example_schema_fields_are_known(self):
        ex = json.loads((BETA / "schema" / "bug.example.json").read_text(encoding="utf-8"))[0]
        errs = validate_bugs.validate([dict(ex, id="SL-999")], validate_bugs.aspects())
        self.assertEqual(errs, [])

    def assertOne(self, errs, needle):
        self.assertEqual(len(errs), 1, errs)
        self.assertIn(needle, errs[0])

    def test_rules(self):
        self.assertOne(self.check(self.good(anton_yes="yes")), "anton_yes")
        self.assertOne(self.check(self.good(severity="critical")), "severity")
        self.assertOne(self.check(self.good(aspect="graphics")), "aspect")
        self.assertOne(self.check(self.good(id="BUG-1")), "id")
        self.assertOne(self.check(self.good(steps=[])), "steps")
        self.assertOne(self.check(self.good(actual="Ровные кадры")), "совпадают")
        self.assertOne(self.check(self.good(), self.good()), "повторяется")
        self.assertOne(self.check(self.good(evidence=["shots/нет.png"]), files=True), "файла нет")
        self.assertOne(self.check(self.good(evidence=["../x.png"]), files=True), "относительно")
        self.assertOne(self.check(self.good(anton_yes=True)), "reviews.luna")


class SelfCheck(unittest.TestCase):
    def test_self_check(self):
        import self_check
        from contextlib import redirect_stdout
        from io import StringIO
        with redirect_stdout(StringIO()) as out:
            code = self_check.main()
        self.assertEqual(code, 0, out.getvalue())


if __name__ == "__main__":
    unittest.main()
