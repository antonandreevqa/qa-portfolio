"""Связаны ли заикания с началом звуков: проверка по записи системного звука.

Гипотеза: игра на каждый звук FMOD и каждую частицу пишет в Player.log строку со стеком вызовов,
и это тормозит главный поток. Тогда заикания должны чаще случаться рядом с началом звуков.

Вход: sessions/<id>/video/pmcap-*.csv, marks.jsonl, clock.json -> audio (+ audio.json рядом).
Начала звуков — спектральный поток (рост энергии по частотам) по окнам 10 мс с порогом
медиана + 12 * MAD за ±1 с (при k=4 начал ~200 в минуту, любое
мгновение оказывается «рядом со звуком», проверка теряет смысл). Заикание — кадр по тем же правилам, что в hitches.py
(без событий ±1 с от нажатий F12 и без событий длиннее 500 мс).

Проверки:
  1. Доля заиканий, у которых начало звука в окне ±200 мс, против той же доли
     для случайно сдвинутых (на 5–120 с по кругу) моментов заиканий — 1000 сдвигов, p-значение.
  2. Гистограмма сдвигов «начало звука минус заикание» по 50 мс от -1 до +1 с.
  3. Частота заиканий в 5-секундных окнах по квартилям плотности начал звуков.
Выход: video/audio_hitch.json и печать сводки.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from frames import LOAD_MS, load_frames, merge_events, rolling_hitches

HOP = 0.010  # с
WIN = 1024


def onsets(pcm: Path, rate: int, ch: int, k: float):
    hop = int(rate * HOP)
    raw = np.memmap(pcm, dtype="<i2", mode="r")
    n = len(raw) // ch
    flux = []
    window = np.hanning(WIN).astype(np.float32)
    prev = None
    step = hop * 20000  # кусками, чтобы не держать весь файл во float
    for s0 in range(0, n - WIN, step):
        s1 = min(n, s0 + step + WIN)
        mono = raw[s0 * ch: s1 * ch].reshape(-1, ch).astype(np.float32).mean(axis=1) / 32768
        idx = np.arange(0, len(mono) - WIN, hop)
        idx = idx[idx < step]
        frames = np.lib.stride_tricks.sliding_window_view(mono, WIN)[::hop][: len(idx)] * window
        mag = np.log1p(100 * np.abs(np.fft.rfft(frames, axis=1)))
        if prev is not None:
            mag_prev = np.vstack([prev[None, :], mag[:-1]])
        else:
            mag_prev = np.vstack([mag[:1], mag[:-1]])
        flux.append(np.maximum(mag - mag_prev, 0).sum(axis=1))
        prev = mag[-1]
    flux = np.concatenate(flux)
    # адаптивный порог: медиана + k * MAD за ±1 с
    w = int(1 / HOP)
    pad = np.pad(flux, w, mode="edge")
    view = np.lib.stride_tricks.sliding_window_view(pad, 2 * w + 1)[:: 1][: len(flux)]
    # медиана по окну дорогая — считаем на прореженной сетке и растягиваем
    sub = view[::25]
    med = np.median(sub, axis=1)
    mad = np.median(np.abs(sub - med[:, None]), axis=1)
    med = np.repeat(med, 25)[: len(flux)]
    mad = np.repeat(mad, 25)[: len(flux)]
    peak = (flux > med + k * np.maximum(mad, 1e-6)) & (flux >= np.roll(flux, 1)) & (flux >= np.roll(flux, -1))
    t = np.nonzero(peak)[0]
    # не чаще одного начала за 50 мс
    keep, last = [], -10**9
    for i in t:
        if i - last >= 5:
            keep.append(i)
            last = i
    return np.array(keep) * HOP, len(flux) * HOP


def hitch_times(frames, f12_walls):
    # события: ближе 1 с — одно; отбрасываем загрузки (>500 мс) и ±1 с от F12
    events = merge_events([frames[j] for j, _ in rolling_hitches(frames)])
    res = []
    for ev in events:
        worst = max(ev, key=lambda x: x["ms"])
        if worst["ms"] > LOAD_MS:
            continue
        if any(abs((ev[0]["wall"] - w).total_seconds()) <= 1.5 for w in f12_walls):
            continue
        # момент начала остановки: предыдущий Present = wall - ms
        res.append({"t": worst["wall"] - timedelta(milliseconds=worst["ms"]), "ms": worst["ms"]})
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("session")
    ap.add_argument("--k", type=float, default=12.0, help="порог начала звука: медиана + k*MAD")
    ap.add_argument("--near", type=float, default=0.2, help="окно «рядом», с")
    args = ap.parse_args()
    video = Path(args.session) / "video"
    clock = json.loads((video / "clock.json").read_text(encoding="utf-8-sig"))
    pcm = Path(clock["audio"])
    meta = json.loads(pcm.with_name("audio.json").read_text(encoding="utf-8-sig"))
    a0 = datetime.fromisoformat(meta["started_at"])

    on, dur = onsets(pcm, meta["rate"], meta["channels"], args.k)
    marks = [json.loads(l) for l in (video / "marks.jsonl").read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    f12 = [datetime.fromisoformat(m["wall"]) for m in marks if m.get("source") == "f12"]
    frames = load_frames(video)
    hs = hitch_times(frames, f12)
    # всё во времени звука, только там, где есть и звук, и кадры
    f_lo = max(0.0, (frames[0]["wall"] - a0).total_seconds())
    f_hi = min(dur, (frames[-1]["wall"] - a0).total_seconds())
    on = on[(on >= f_lo) & (on <= f_hi)]
    groups = {"all": hs, "25-50ms": [h for h in hs if h["ms"] <= 50],
              "50-100ms": [h for h in hs if 50 < h["ms"] <= 100], "over100ms": [h for h in hs if h["ms"] > 100]}
    rng = np.random.default_rng(1)
    span = f_hi - f_lo

    def near_frac(times):
        k = np.searchsorted(on, times)
        d = np.full(len(times), np.inf)
        for off in (-1, 0):
            kk = np.clip(k + off, 0, len(on) - 1)
            d = np.minimum(d, np.abs(on[kk] - times))
        return float(np.mean(d <= args.near)) if len(times) else None

    result = {"onsets": int(len(on)), "onsets_per_min": round(len(on) / span * 60, 1),
              "span_min": round(span / 60, 1), "near_s": args.near, "groups": {}}
    for name, g in groups.items():
        t = np.array([(h["t"] - a0).total_seconds() for h in g])
        t = t[(t >= f_lo) & (t <= f_hi)]
        if not len(t):
            continue
        obs = near_frac(t)
        null = []
        for _ in range(1000):
            shift = rng.uniform(5, 120) * rng.choice([-1, 1])
            null.append(near_frac(f_lo + (t - f_lo + shift) % span))
        null = np.array(null)
        result["groups"][name] = {
            "n": int(len(t)), "near_onset": round(obs, 3), "random_mean": round(float(null.mean()), 3),
            "random_p95": round(float(np.percentile(null, 95)), 3),
            "p": round(float((np.sum(null >= obs) + 1) / (len(null) + 1)), 4),
        }
        if name == "all":
            lags = []
            for x in t:
                lo, hi = np.searchsorted(on, [x - 1, x + 1])
                lags.extend((on[lo:hi] - x).tolist())
            hist, edges = np.histogram(lags, bins=np.arange(-1.0, 1.0001, 0.05))
            result["lag_hist"] = {f"{edges[i]:+.2f}": int(v) for i, v in enumerate(hist)}
            # частота заиканий по плотности звуков в 5-секундных окнах
            bins = np.arange(f_lo, f_hi, 5.0)
            on_c, _ = np.histogram(on, bins=bins)
            h_c, _ = np.histogram(t, bins=bins)
            q = np.quantile(on_c, [0.25, 0.5, 0.75])
            rows = {}
            for qi, (lo_, hi_) in enumerate([(-1, q[0]), (q[0], q[1]), (q[1], q[2]), (q[2], 1e9)], 1):
                m = (on_c > lo_) & (on_c <= hi_)
                if m.sum():
                    rows[f"Q{qi}"] = {"windows": int(m.sum()), "onsets_per_5s": round(float(on_c[m].mean()), 1),
                                      "hitches_per_min": round(float(h_c[m].sum() / (m.sum() * 5) * 60), 2)}
            result["density_quartiles"] = rows
    (video / "audio_hitch.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
