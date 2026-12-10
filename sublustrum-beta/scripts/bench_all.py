"""Очередь вариантов замера: bench_run.py по списку, лог — bench/run_all.log.

  py -3 scripts/bench_all.py sessions/<id> [варианты...]   (без списка — order из bench_variants.json, кроме base)
"""
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sess = Path(sys.argv[1]).resolve()
names = sys.argv[2:] or [n for n in json.loads((HERE / "bench_variants.json").read_text(encoding="utf-8"))["order"] if n != "base"]
log = (sess / "bench" / "run_all.log").open("a", encoding="utf-8")
for n in names:
    t0 = time.time()
    r = subprocess.run([sys.executable, str(HERE / "bench_run.py"), str(sess), n], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
    log.write(f"{time.strftime('%H:%M:%S')} {n} код {r.returncode} за {time.time() - t0:.0f} с\n{r.stdout[-1500:]}{r.stderr[-1500:]}\n")
    log.flush()
# в конце — игру закрыть, настройки вернуть к base
subprocess.run([sys.executable, "-c", "import bench_run; bench_run.close_game()"], cwd=str(HERE))
subprocess.run([sys.executable, str(HERE / "bench_prefs.py"), "variant", str(HERE / "bench_variants.json"), "base"])
log.write("готово\n")
